"""Release importer validation, protected records, backups, and seed integrity."""

import base64
import copy
import gzip
import hashlib
import json

import mongomock
import pytest
from atlas_test_support.persistence import audit_context
from bson import decode_all, json_util
from coyote.contracts.schemas.variant_annotations import (
    VepMetadataDoc,
)
from coyote_atlas.importers import vep_metadata as importer

pytestmark = pytest.mark.usefixtures("publication_writes")


@pytest.fixture
def policy():
    """Load the reviewed application labels and group membership."""
    return importer.load_vep_metadata_policy()


@pytest.fixture
def document():
    """Use a bundled reference document without connecting to MongoDB."""
    with gzip.open(importer.SEED, "rt") as stream:
        row = next(row for row in map(json.loads, stream) if row["vep_id"] == "113")
    diagram = row["consequence_diagram"]
    content = (importer.SEED.parent / "vep_diagrams" / diagram["sha256"]).read_bytes()
    diagram["data_base64"] = base64.b64encode(content).decode()
    return row


def source_table(document):
    """Generate literal source rows with the website renderer's scalar syntax."""
    rows = []
    for term, entry in document["conseq_translations"].items():
        fields = {
            "term": term,
            "desc": entry["desc"],
            "acc": entry["so_term"][3:],
            "impact": entry["impact"],
        }
        rows.append(
            "{" + ",".join(f"'{key}' => {json.dumps(value)}" for key, value in fields.items()) + "}"
        )
    return "my $data = [" + ",".join(rows) + "];"


def test_consequence_parser_preserves_groups_ontology_and_quotes(document, policy):
    translated, groups = importer.consequences(source_table(document), policy)
    assert translated == document["conseq_translations"]
    assert groups == document["consequence_groups"]
    assert "3'" in translated["splice_acceptor_variant"]["desc"]


@pytest.mark.parametrize("mutation", ["unknown", "duplicate", "missing", "impact", "ontology"])
def test_consequence_parser_rejects_invalid_source(document, policy, mutation):
    text = source_table(document)
    if mutation == "unknown":
        text = text.replace('"stop_gained"', '"unknown_term"')
    elif mutation == "duplicate":
        policy["consequence_groups"]["other"].append("stop_gained")
    elif mutation == "missing":
        text = text.replace("'desc'", "'removed'")
    elif mutation == "impact":
        text = text.replace('"HIGH"', '"SEVERE"')
    else:
        text = text.replace('"0001587"', '"invalid"')
    with pytest.raises(ValueError):
        importer.consequences(text, policy)


def test_incomplete_source_rejected(policy):
    with pytest.raises(ValueError):
        importer.consequences("<html>Access denied</html>", policy)
    with pytest.raises(ValueError):
        importer.variant_classes("<html>Access denied</html>", policy)


def test_variant_class_parser_uses_only_ontology_rows(document, policy):
    rows = "".join(
        f"<tr><td></td><td>{term}</td><td>{entry['desc']}</td><td>{entry['so_term']}</td></tr>"
        for term, entry in document["variant_class_translations"].items()
    )
    assert (
        importer.variant_classes("<table>" + rows + "</table>", policy)
        == document["variant_class_translations"]
    )
    with pytest.raises(ValueError, match="duplicate"):
        importer.variant_classes("<table>" + rows + rows + "</table>", policy)


def test_cache_fields_are_release_specific_and_preserve_additional_sources():
    rows = [
        ["Source", "Version (GRCh38)", "Version (GRCh37)"],
        ["Ensembl database version", "116", "116"],
        ["Genome assembly", "GRCh38.p14", "GRCh37.p13"],
        ["PolyPhen", "2.2.3", "2.2.2"],
        ["gnomAD exomes", "v4.1", "v4.1"],
        ["gnomAD genomes", "v4.1", "v4.1"],
        ["MANE Version", "v1.5", "n/a"],
    ]
    text = (
        "<table>"
        + "".join("<tr>" + "".join(f"<td>{value}</td>" for value in row) + "</tr>" for row in rows)
        + "</table>"
    )
    result = importer.cache_metadata(text, 116)
    assert result["GRCh38"]["polyphen"] == "2.2.3"
    assert result["GRCh38"]["nhlbi_esp"] == ""
    assert result["GRCh38"]["assembly_accession"] == ""
    assert result["GRCh38"]["published_sources"]["MANE Version"] == "v1.5"
    assert result["GRCh37"]["gnomad"] == "gnomAD exomes: v4.1; gnomAD genomes: v4.1"
    templated = importer.cache_metadata(
        text.replace("<td>116</td>", "<td>[[SPECIESDEFS::ENSEMBL_VERSION]]</td>"), 116
    )
    for build in ("GRCh37", "GRCh38"):
        assert templated[build]["published_sources"]["Ensembl database version"] == "116"
    with pytest.raises(ValueError, match="release mismatch"):
        importer.cache_metadata(text, 115)
    with pytest.raises(ValueError, match="assembly mismatch"):
        importer.cache_metadata(text.replace("GRCh38.p14", "GRCh37.p14"), 116)


def test_seed_merge_preserves_103_and_untouched_releases(tmp_path, document):
    path = tmp_path / "seed.gz"
    protected = {**document, "vep_id": "103"}
    path.write_bytes(gzip.compress((json.dumps(protected) + "\n").encode()))
    importer.merge_seed([document], path)
    with gzip.open(path, "rt") as stream:
        rows = list(map(json.loads, stream))
    assert rows[0] == protected
    assert rows[1]["vep_id"] == "113"
    assert "_id" not in rows[1]
    with pytest.raises(ValueError, match="protected"):
        importer.merge_seed([protected], path)


def test_review_output_preserves_package_and_rebuilds_complete_atlas_manifest(tmp_path, document):
    original = importer.ReferenceBundle.packaged()
    before = original.plan()
    output = tmp_path / "reference-review"
    importer.write_reference_bundle([document], {"synthetic_review": {}}, output, "review-2")
    reviewed = importer.ReferenceBundle(output)
    assert reviewed.plan().collections == before.collections
    assert reviewed.inspect().bundle_version == "review-2"
    assert original.plan() == before
    originals = original.load_documents()["vep_metadata"]
    revisions = reviewed.load_documents()["vep_metadata"]
    assert next(row for row in revisions if row["vep_id"] == "103") == next(
        row for row in originals if row["vep_id"] == "103"
    )


def test_update_seed_requires_new_bundle_arguments_before_download(monkeypatch):
    arguments = [
        "--to-release",
        "116",
        "--actor",
        "synthetic-reviewer",
        "--output-dir",
        "unused-atlas-review",
        "--update-seed",
    ]

    def request(*args, **kwargs):
        pytest.fail("Configuration error must precede downloads")

    monkeypatch.setattr(importer.httpx, "Client", request)
    with pytest.raises(SystemExit) as error:
        importer.main(arguments)
    assert error.value.code == 2


def test_install_backs_up_preserves_ids_and_protected_release(tmp_path, document, monkeypatch):
    collection = mongomock.MongoClient().kb.vep_metadata
    original = {**document, "_id": "existing"}
    protected = {**document, "vep_id": "103", "_id": "protected"}
    collection.insert_many([copy.deepcopy(original), copy.deepcopy(protected)])
    monkeypatch.setattr(importer, "run_transaction", lambda client, operation: operation(None))
    new = {**document, "created_by": "reference-test"}
    backup = tmp_path / "backup.bson"
    importer.install(collection, [new], backup, context=audit_context())
    assert decode_all(backup.read_bytes()) == [original]
    assert collection.find_one({"vep_id": "113"})["_id"] == "existing"
    assert collection.find_one({"vep_id": "103"}) == protected
    with pytest.raises(FileExistsError):
        importer.install(collection, [new], backup, context=audit_context())
    with pytest.raises(ValueError):
        importer.install(
            collection, [protected], tmp_path / "forbidden.bson", context=audit_context()
        )


def test_install_refuses_concurrent_replacement(tmp_path, document, monkeypatch):
    collection = mongomock.MongoClient().kb.vep_metadata
    collection.insert_one(copy.deepcopy(document))

    def concurrent_change(client, operation):
        """Simulate another importer committing after this importer's backup."""
        collection.update_one({"vep_id": "113"}, {"$set": {"created_by": "another-writer"}})
        operation(None)

    monkeypatch.setattr(importer, "run_transaction", concurrent_change)
    with pytest.raises(RuntimeError, match="changed after backup"):
        importer.install(collection, [document], tmp_path / "backup.bson", context=audit_context())
    assert collection.find_one()["created_by"] == "another-writer"


def test_all_seed_releases_have_exhaustive_nonoverlapping_groups():
    with gzip.open(importer.SEED, "rt") as stream:
        documents = list(map(json.loads, stream))
    assert {int(row["vep_id"]) for row in documents} == set(range(98, 117))
    for row in documents:
        VepMetadataDoc.model_validate(row)
        assigned = [term for terms in row["consequence_groups"].values() for term in terms]
        assert len(assigned) == len(set(assigned))
        assert set(assigned) == set(row["conseq_translations"])
        for group, terms in row["consequence_groups"].items():
            assert all(row["conseq_translations"][term]["group"] == group for term in terms)
        assert {info["ensembl_version"] for info in row["db_info"].values()} == {int(row["vep_id"])}


def test_seed_provenance_records_every_downloaded_release():
    manifest = json.loads(importer.SEED.with_name("vep_metadata.sources.json").read_text())
    assert (
        manifest.pop("policy_sha256")
        == hashlib.sha256(importer.VEP_METADATA_POLICY_PATH.read_bytes()).hexdigest()
    )
    assert set(map(int, manifest)) == set(range(98, 117)) - {103}
    for release, sources in manifest.items():
        assert {"ConsequenceTable.pm", "classification.html", "vep_cache.html"} <= set(sources)
        assert set(sources) <= {
            "ConsequenceTable.pm",
            "classification.html",
            "vep_cache.html",
            "consequences.jpg",
            "consequences.png",
            "consequences.svg",
        }
        for source in sources.values():
            assert source["url"].startswith("https://raw.githubusercontent.com/Ensembl/")
            assert len(source["sha256"]) == 64
        assert ("/ensembl/modules/" in sources["ConsequenceTable.pm"]["url"]) == (
            int(release) < 100
        )


@pytest.fixture
def raw_sources(tmp_path, document, monkeypatch):
    """Create synthetic upstream files and forbid network/database access."""
    from coyote_atlas.importers import vep_diagrams

    def unexpected(*args, **kwargs):
        pytest.fail("Local source validation must not access a service")

    monkeypatch.setattr(importer.httpx, "Client", unexpected)
    monkeypatch.setattr(importer.httpx, "get", unexpected)
    monkeypatch.setattr(importer, "MongoClient", unexpected)
    monkeypatch.setattr(vep_diagrams, "MongoClient", unexpected)
    directory = tmp_path / "raw"
    release = directory / "113"
    release.mkdir(parents=True)
    classes = "".join(
        f"<tr><td></td><td>{term}</td><td>{entry['desc']}</td><td>{entry['so_term']}</td></tr>"
        for term, entry in document["variant_class_translations"].items()
    )
    cache = [
        ["Source", "Version (GRCh38)", "Version (GRCh37)"],
        ["Ensembl database version", "113", "113"],
        ["Genome assembly", "GRCh38.p14", "GRCh37.p13"],
    ]
    files = {
        "ConsequenceTable.pm": source_table(document).encode(),
        "classification.html": ("<table>" + classes + "</table>").encode(),
        "vep_cache.html": (
            "<table>"
            + "".join(
                "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in cache
            )
            + "</table>"
        ).encode(),
        "consequences.svg": b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 40"><rect width="80" height="40"/></svg>',
    }
    inventory = {}
    for name, content in files.items():
        (release / name).write_bytes(content)
        inventory[name] = {
            "url": f"https://raw.githubusercontent.com/Ensembl/public-plugins/{'a' * 40}/test/{name}",
            "sha256": hashlib.sha256(content).hexdigest(),
        }
    (directory / "manifest.json").write_text(json.dumps({"113": inventory}))
    return directory


def test_local_sources_produce_valid_metadata_without_services(raw_sources, tmp_path, document):
    output = tmp_path / "review"
    before = {
        p.relative_to(raw_sources): p.read_bytes() for p in raw_sources.rglob("*") if p.is_file()
    }
    assert (
        importer.main(
            [
                "--input-dir",
                str(raw_sources),
                "--from-release",
                "113",
                "--to-release",
                "113",
                "--actor",
                "synthetic-reviewer",
                "--output-dir",
                str(output),
            ]
        )
        == 0
    )
    rows = json_util.loads((output / "documents.json").read_text())
    assert len(rows) == 1
    row = rows[0]
    assert row["vep_id"] == "113"
    assert row["created_by"] == "synthetic-reviewer"
    assert row["conseq_translations"] == document["conseq_translations"]
    assert row["db_info"]["GRCh38"]["genome_assembly"] == "GRCh38.p14"
    assert row["consequence_diagram"]["width"] == 80
    assert {
        p.relative_to(raw_sources): p.read_bytes() for p in raw_sources.rglob("*") if p.is_file()
    } == before


@pytest.mark.parametrize(
    "fault",
    ["missing", "corrupt", "unpinned", "wrong_release", "invalid_content", "outside_directory"],
)
def test_invalid_local_sources_fail_before_publication(raw_sources, tmp_path, policy, fault):
    file = raw_sources / "113" / "classification.html"
    manifest = json.loads((raw_sources / "manifest.json").read_text())
    if fault == "missing":
        file.unlink()
    elif fault == "corrupt":
        file.write_text("altered source")
    elif fault == "unpinned":
        manifest["113"]["classification.html"]["url"] = (
            "https://raw.githubusercontent.com/Ensembl/public-plugins/main/classification.html"
        )
    elif fault == "wrong_release":
        manifest["114"] = manifest.pop("113")
    elif fault == "invalid_content":
        file.write_text("<html>Access denied</html>")
        manifest["113"]["classification.html"]["sha256"] = hashlib.sha256(
            file.read_bytes()
        ).hexdigest()
    else:
        outside = tmp_path / "outside.html"
        file.rename(outside)
        file.symlink_to(outside)
    (raw_sources / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises((ValueError, FileNotFoundError)):
        importer.load_release(raw_sources, 113, policy, "synthetic-reviewer")


def test_local_diagram_subset_preserves_other_releases(raw_sources, tmp_path):
    from coyote_atlas.importers import vep_diagrams

    bundle = tmp_path / "new-bundle"
    output = tmp_path / "diagrams.json"
    assert (
        vep_diagrams.main(
            [
                "--input-dir",
                str(raw_sources),
                "--releases",
                "113",
                "--output",
                str(output),
                "--update-seed",
                "--output-bundle",
                str(bundle),
                "--bundle-version",
                "local-review",
            ]
        )
        == 0
    )
    assert set(json_util.loads(output.read_text())) == {"113"}
    reviewed = importer.ReferenceBundle(bundle)
    reviewed.plan()
    before = importer.ReferenceBundle.packaged().load_documents()["vep_metadata"]
    after = reviewed.load_documents()["vep_metadata"]
    assert [row for row in after if row["vep_id"] != "113"] == [
        row for row in before if row["vep_id"] != "113"
    ]
    assert (
        next(row for row in after if row["vep_id"] == "113")["consequence_diagram"]["width"] == 80
    )


def test_local_metadata_output_cannot_overwrite_raw_manifest(raw_sources):
    before = (raw_sources / "manifest.json").read_bytes()
    with pytest.raises(SystemExit) as error:
        importer.main(
            [
                "--input-dir",
                str(raw_sources),
                "--output-dir",
                str(raw_sources),
                "--from-release",
                "113",
                "--to-release",
                "113",
                "--actor",
                "reviewer",
            ]
        )
    assert error.value.code == 2
    assert (raw_sources / "manifest.json").read_bytes() == before
