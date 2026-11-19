"""Packaged source commands forward arguments without opening services for help."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from coyote_atlas import cli


@pytest.mark.parametrize("source", list(cli.IMPORTERS))
def test_source_help_does_not_connect_or_download(source, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("Help must not contact services")

    import httpx
    import pymongo

    monkeypatch.setattr(httpx.Client, "send", forbidden)
    monkeypatch.setattr(httpx, "get", forbidden)
    monkeypatch.setattr(pymongo, "MongoClient", forbidden)
    with pytest.raises(SystemExit) as result:
        cli.main(["update", source, "--help"])
    assert result.value.code == 0
    assert "usage:" in capsys.readouterr().out


def test_source_arguments_reach_the_selected_importer(monkeypatch):
    command = Mock(return_value=0)
    loader = Mock(return_value=SimpleNamespace(main=command))
    monkeypatch.setattr(cli, "import_module", loader)
    assert cli.main(["update", "hgnc", "--hgnc", "input.tsv", "--output", "output.json"]) == 0
    loader.assert_called_once_with("coyote_atlas.importers.hgnc")
    command.assert_called_once_with(["--hgnc", "input.tsv", "--output", "output.json"])


def test_missing_importer_dependencies_explain_installation(monkeypatch, capsys):
    def missing(name):
        raise ModuleNotFoundError("missing driver", name="pymongo")

    monkeypatch.setattr(cli, "import_module", missing)
    with pytest.raises(SystemExit) as result:
        cli.main(["update", "hgnc", "--help"])
    assert result.value.code == 2
    assert "coyote-atlas[importers]" in capsys.readouterr().err
