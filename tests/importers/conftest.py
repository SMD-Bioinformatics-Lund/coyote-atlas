"""Fake publication boundary for source-format and backup tests."""

import pytest
from atlas_test_support.persistence import fake_write
from coyote_mongo.repositories import knowledgebase_publications


@pytest.fixture
def publication_writes(monkeypatch):
    monkeypatch.setattr(knowledgebase_publications, "write_with_audit", fake_write)
