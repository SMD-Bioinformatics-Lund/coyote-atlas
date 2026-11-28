# Development

Atlas uses a standard `src/coyote_atlas` package with package-owned `tests/`,
documentation, license notices and coverage settings. Editable installation
makes Python source changes available without rebuilding a wheel:

```bash
uv venv
uv pip install -e '.[test]'
```

From this package directory, using the activated development environment:

```bash
python -m pytest -m smoke -q
python -m pytest tests/unit tests/smoke -q
python -m pytest --cov=coyote_atlas --cov-report=term-missing
```

For the API suite, first install the selected Coyote server and its dependencies
from the application's reviewed wheel set. The API suite uses a synthetic FastAPI
host and mocked persistence. It requires
the optional API dependencies and explicit synthetic host configuration; it
never needs a running MongoDB. Package tests do not import another package's
test helpers. Coverage includes all Atlas production source and uses the
package's own floor.

Build from this directory or a copied standalone source archive:

```bash
python -m pip install build
python -m build
```

The build needs no repository-parent files. Dependencies must be available from
the configured package source. Wheels include the checked resources, diagrams
and source notices; source distributions additionally include package docs and
tests. Validate a built wheel's bundle from outside the checkout before release.

Reference updates require reviewed source evidence, a new dataset identity and
updated manifest counts and hashes. Preserve upstream notices and core clinical
contracts. Do not edit installed package resources or fetch new references during
application startup. Package upgrades alone do not replace stored references.

Maintainer workflows can use `coyote_atlas.authoring.draft_bundle(output, version)`
as a context manager. It copies packaged resources to a new directory, lets the
caller update reviewed data there, then regenerates and validates the inventory.
An exception leaves an unapproved review copy. This operation neither publishes
a package nor installs database records. Atlas's VEP import commands use
this workflow with explicit `--output-bundle` and `--bundle-version` arguments.

## Importer tests

Install the selected server wheel and optional `importers`/`test` dependencies before
running the source-format, backup, endpoint and CLI checks:

```bash
python -m pytest tests/importers tests/unit tests/smoke -q
```

These suites use synthetic files and mocked persistence/transports. They do not
connect to databases or download reference data. `tests/database` retains the
publication rollback and batch tests moved from the application. Those tests are
separate, require explicit service authorization and accept only fresh loopback
replicas created by the application's disposable transaction runner. Do not point
them at an existing deployment or forwarded database port.

After moving importers, adopt Atlas and the matching server together. The application
must pin the reviewed Atlas commit and rebuild its retained artifact before deployment;
an unpublished local checkout is not a replacement for that release selection.

## Releases

Create an issue and a focused branch from `dev`; open the change PR into `dev`.
After reviewing reference provenance and validating the built artifact against the
selected application, open a release PR from `dev` into `main`. Merge only after
explicit release approval. Tag that merged commit and create its GitHub release.
Use immutable `vMAJOR.MINOR.PATCH` tags and retain the wheel checksum. Publication
to PyPI is not part of the workflow. The application adopts a reviewed full Atlas
Git commit and records it in its lockfile and external artifact metadata.
