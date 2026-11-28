"""Opt-in publication recovery checks for explicitly owned disposable replicas."""

import os
from uuid import uuid4

import pytest
from atlas_test_support.persistence import audit_context
from coyote_atlas.importers.publication import CollectionSpec, publish_release
from pymongo import MongoClient
from pymongo.uri_parser import parse_uri


@pytest.fixture
def database():
    uri = os.getenv("LIFECYCLE_TEST_MONGO_URI")
    if os.getenv("COYOTE4_RUN_DISPOSABLE_TESTS") != "1" or not uri:
        pytest.skip(
            "Requires explicit authorization and the application's disposable replica runner"
        )
    parsed = parse_uri(uri)
    assert all(host == "127.0.0.1" for host, _ in parsed["nodelist"])
    assert parsed["options"].get("replicaSet", "").startswith("coyote-validation-")
    with MongoClient(uri, serverSelectionTimeoutMS=3000) as client:
        db = client[f"coyote_atlas_test_{uuid4().hex}"]
        try:
            yield db, None, uri
        finally:
            client.drop_database(db.name)


def test_publish_release_replaces_collection_and_records_manifest(database) -> None:
    database, _, _ = database
    database.civic_genes.insert_one({"gene_id": 1, "name": "OLD"})
    spec = CollectionSpec(
        name="civic_genes",
        documents=lambda: iter(({"gene_id": 2, "name": "TP53"},)),
        indexes=(((("gene_id", 1),), {"name": "gene_id_1", "unique": True}),),
    )

    report = publish_release(
        database,
        source="civic",
        release="2026-09-01",
        files=[{"name": "features.tsv", "sha256": "abc", "size_bytes": 12}],
        specs=[spec],
        drop_previous=False,
        context=audit_context(),
    )

    assert report["status"] == "active"
    assert database.civic_genes.find_one({"gene_id": 2})["name"] == "TP53"
    assert database.versions.find_one({"source": "civic"})["status"] == "active"
    assert any(
        name.startswith("__kb_previous__civic_genes") for name in database.list_collection_names()
    )


def test_publish_release_restores_every_collection_when_second_swap_fails(
    database, monkeypatch
) -> None:
    database, _, _ = database
    database.first.insert_one({"value": "old-first"})
    database.second.insert_one({"value": "old-second"})
    specs = [
        CollectionSpec("first", lambda: iter(({"value": "new-first"},)), ()),
        CollectionSpec("second", lambda: iter(({"value": "new-second"},)), ()),
    ]
    collection_type = type(database.first)
    original_rename = collection_type.rename

    def fail_second_stage(self, new_name, **kwargs):
        if self.name.startswith("__kb_stage__second"):
            raise RuntimeError("simulated publication failure")
        return original_rename(self, new_name, **kwargs)

    monkeypatch.setattr(collection_type, "rename", fail_second_stage)

    with pytest.raises(RuntimeError, match="simulated publication failure"):
        publish_release(
            database,
            source="test_source",
            release="one",
            files=[],
            specs=specs,
            drop_previous=False,
            context=audit_context(),
        )

    assert database.first.find_one()["value"] == "old-first"
    assert database.second.find_one()["value"] == "old-second"
    assert not any(name.startswith("__kb_stage__") for name in database.list_collection_names())
    assert database.versions.find_one({"source": "test_source"})["status"] == "failed"


def test_publish_release_uses_parallel_batch_workers(database) -> None:
    database, _, _ = database
    spec = CollectionSpec(
        name="large_reference",
        documents=lambda: ({"record_key": str(index)} for index in range(12_001)),
        indexes=(((("record_key", 1),), {"name": "record_key_1", "unique": True}),),
    )

    report = publish_release(
        database,
        source="parallel_source",
        release="one",
        files=[],
        specs=[spec],
        drop_previous=False,
        cpus=3,
        context=audit_context(),
    )

    assert report["collections"][0]["documents"] == 12_001
    assert database.large_reference.count_documents({}) == 12_001
    assert database.versions.find_one({"source": "parallel_source"})["import_cpus"] == 3
