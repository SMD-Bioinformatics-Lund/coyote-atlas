"""Reference importers select explicit knowledgebase and audit destinations."""

import argparse

from coyote_atlas.importers.publication import add_common_arguments


def test_importer_prefers_knowledgebase_uri_over_primary(monkeypatch):
    monkeypatch.setenv("COYOTE4_MONGO_URI", "mongodb://app:27017")
    monkeypatch.setenv("KNOWLEDGEBASE_MONGO_URI", "mongodb://kb:27017")
    parser = argparse.ArgumentParser()
    add_common_arguments(parser)
    assert parser.parse_args(["--release", "synthetic"]).mongo_uri == "mongodb://kb:27017"
    assert (
        parser.parse_args(
            ["--release", "synthetic", "--mongo-uri", "mongodb://maintenance:27017"]
        ).mongo_uri
        == "mongodb://maintenance:27017"
    )
