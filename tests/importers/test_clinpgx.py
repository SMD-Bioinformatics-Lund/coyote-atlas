"""ClinPGx CLI supplies audit ownership and always closes its selected client."""

from contextlib import contextmanager
from unittest.mock import MagicMock, Mock

import mongomock
import pytest
from coyote_atlas.importers import clinpgx


def test_missing_audit_destination_prevents_connection(tmp_path, monkeypatch):
    archive = tmp_path / "genes.zip"
    archive.write_bytes(b"synthetic")
    monkeypatch.delenv("IDENTITY_DB", raising=False)
    connect = Mock()
    monkeypatch.setattr(clinpgx, "MongoClient", connect)
    with pytest.raises(ValueError, match="IDENTITY_DB"):
        clinpgx.main(
            ["--zip", str(archive), "--mongo-uri", "mongodb://kb.test", "--db", "synthetic"]
        )
    connect.assert_not_called()


@pytest.mark.parametrize("fail", [False, True])
def test_import_uses_explicit_audit_context_and_closes_client(tmp_path, monkeypatch, fail):
    archive = tmp_path / "genes.zip"
    archive.write_bytes(b"synthetic")
    monkeypatch.setenv("IDENTITY_DB", "synthetic_identity")
    monkeypatch.setenv("IDENTITY_MONGO_URI", "mongodb://identity.test")
    monkeypatch.setenv("ENV_NAME", "test")
    expected_context = clinpgx.audit_context(clinpgx.os.environ)
    connection = MagicMock()
    connection.__enter__.return_value = mongomock.MongoClient()
    factory = Mock(return_value=connection)
    monkeypatch.setattr(clinpgx, "MongoClient", factory)
    maintenance = []

    @contextmanager
    def journal(database, **kwargs):
        maintenance.append(kwargs)
        yield

    monkeypatch.setattr(clinpgx, "audit_maintenance", journal)

    def ingest(repository, path):
        assert repository.audit_context == expected_context
        assert repository.get_collection().database.name == "synthetic"
        assert path == archive
        if fail:
            raise ValueError("synthetic source error")
        return {"total": 1, "matched": 0, "modified": 0, "upserted": 1}

    monkeypatch.setattr(clinpgx.ClinPgxPublicRepository, "import_gene_zip", ingest)
    args = ["--zip", str(archive), "--mongo-uri", "mongodb://kb.test", "--db", "synthetic"]
    if fail:
        with pytest.raises(ValueError, match="synthetic source error"):
            clinpgx.main(args)
    else:
        assert clinpgx.main(args) == 0
    factory.assert_called_once_with("mongodb://kb.test", serverSelectionTimeoutMS=10000)
    connection.__exit__.assert_called_once()
    assert maintenance[0]["context"] == expected_context
    assert maintenance[0]["operation"] == "create_indexes"
