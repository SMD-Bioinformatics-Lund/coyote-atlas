# Reference

## Commands

| Command | Operation |
| --- | --- |
| `coyote-atlas inspect` | Read manifest metadata without reading snapshot contents. |
| `coyote-atlas validate` | Check complete inventory, hashes, contracts and diagram references. |
| `coyote-atlas plan` | Return validated bundle identity and target record counts. |
| `coyote-atlas install --expected-manifest-sha256 SHA256` | Submit that reviewed identity to the configured API. |
| `coyote-atlas update SOURCE --help` | Show one source importer's arguments. |

Sources are `hgnc`, `vep-metadata`, `vep-diagrams`, `brca-exchange`, `civic`,
`tp53`, `cosmic` and `clinpgx`. These commands require the `importers` extra.
VEP updates download upstream data unless `--input-dir` is supplied. Database
updates are explicitly selected; `clinpgx` writes when invoked and has no dry run.

The equivalent module entry point is `python -m coyote_atlas.cli`.

## Raw input paths and formats

Pass source files explicitly; Atlas does not search the application checkout.
These are upstream reference exports, not MongoDB BSON dumps or arbitrary JSON.

| Source | Path parameter | Accepted raw format |
| --- | --- | --- |
| HGNC | `--hgnc FILE --biomart FILE` | Uncompressed UTF-8 HGNC complete-set TSV and BioMart CSV, including their header rows. |
| BRCA Exchange | `--input FILE` | Uncompressed UTF-8 full-release TSV; comma-delimited exports with the same headers are also parsed. |
| CIViC | `--features FILE --variants FILE` | Uncompressed UTF-8 FeatureSummaries and VariantSummaries TSV from the same release; CSV with identical headers is also parsed. |
| NCI TP53 | `--input FILE` | Uncompressed UTF-8 MutationView functional/structural TSV or CSV. The official `MutationView_r21.csv` is tab-delimited. |
| COSMIC | `--directory DIR --product PRODUCT` | Official product archives selected by product, release and assembly: `.tar` containing VCF/TSV (optionally gzip-compressed), or the supported signature `.zip` files. See the [product table](knowledgebase-updates.md#cosmic). |
| ClinPGx | `--zip FILE` | ZIP containing the public `genes.tsv` export. |
| VEP metadata | `--input-dir DIR` | `manifest.json` plus per-release raw Perl table, HTML tables and JPEG, PNG or restricted SVG diagram. See the [directory layout](vep-metadata-updates.md#local-raw-files). |
| VEP diagrams | `--input-dir DIR` | The same manifest and per-release JPEG, PNG or restricted SVG files; table files are unnecessary. `--releases 113 114` limits the selection; otherwise all bundled releases are required. |

Text inputs may include a UTF-8 BOM. Plain-text importers do not decompress ZIP or
gzip files; unpack those exports first. Keep the provider's headers and data shape.
File extension alone does not establish compatibility. Each parser validates the
source before publication. Use `coyote-atlas update SOURCE --help` for required
release, assembly, review-output and database options.

## Python API

```python
from coyote_atlas.bundle import ReferenceBundle

bundle = ReferenceBundle.packaged()
plan = bundle.plan()
records = bundle.load_documents()
diagrams = bundle.load_diagrams()
```

`load_documents()` returns fresh `hgnc_genes` and `vep_metadata` lists; it does
not stamp records or write them. `load_diagrams()` returns validated binary
documents for `vep_diagrams`. `plan()` identifies the checked manifest and records.

## Dataset identity

`data/reference/manifest.json` records bundle version independently of package
version and identifies dataset content by SHA-256. The retained gene snapshot
contains 44,084 records. Its original upstream release and acquisition date are
not recorded, so Atlas does not assign an invented upstream date.

The VEP snapshot contains 19 releases, 98 through 116, with three distinct
diagram assets. Source URLs and hashes are retained in
`vep_metadata.sources.json`; the original release 103 exception is explained
in the reference notice. Dataset versions identify the exact compressed bytes.

## Host integration

The `coyote.reference_bundles` entry point `atlas` calls
`coyote_atlas.bundle:ReferenceBundle.packaged`. The `coyote.api.routers` entry
point `atlas` calls `coyote_atlas.api:routers`.

| Endpoint | Result |
| --- | --- |
| `GET /api/v1/admin/references/plan` | `plan` with manifest/dataset identities and `pending` logical collections. |
| `POST /api/v1/admin/references/apply` | Per-collection statuses and the validated `plan`. |

Apply accepts only `expected_manifest_sha256` and optional `force`. It rejects
stale plans with HTTP 409. Client paths, record content and installer identities
are not accepted. The host's administrator policy and mutation audit apply.
