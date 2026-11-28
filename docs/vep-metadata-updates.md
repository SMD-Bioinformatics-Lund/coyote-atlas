# VEP metadata updates

`vep_metadata` lives in `KNOWLEDGEBASE_DB`, reached through
`KNOWLEDGEBASE_MONGO_URI`. Each document describes one major Ensembl release.
It supplies variant-class labels, consequence descriptions, impact ratings and
the logical consequence groups used by the application. It also records published
human cache versions. These reference versions do not replace the pipeline's
`samples.database_versions` provenance.

Users can inspect the installed definitions and diagrams in the
VEP reference library in the Coyote application.

## Sources and release scope

`coyote-atlas update vep-metadata` reads the official Ensembl GitHub sources for:

| Data | Official source |
| --- | --- |
| Consequence terms, descriptions, SO accessions and impacts | `ConsequenceTable.pm`, which renders the [calculated consequences page](https://jun2026.archive.ensembl.org/info/genome/variation/prediction/predicted_data.html) |
| Variant classes, definitions and SO accessions | Release-specific [classification HTML](https://jun2026.archive.ensembl.org/info/genome/variation/prediction/classification.html) |
| GRCh37 and GRCh38 cache versions | Release-specific [VEP cache documentation](https://jun2026.archive.ensembl.org/info/docs/tools/vep/script/vep_cache.html) |

Every release branch is resolved to a Git commit before downloading. The script
retains the original source files and a SHA-256 manifest. Source code is parsed
as literal data, never executed. The consequence renderer is in `public-plugins`
for releases 98 and 99 and `ensembl-webcode` from release 100 onward.
The metadata's three reference URL fields point to human-readable Ensembl archive
pages, not raw source files. `coyote_atlas/importers/ensembl_archives.json` records the reviewed
release-to-archive dates from the [Ensembl archive listing](https://jun2026.archive.ensembl.org/info/website/archives/index.html)
and historical release announcements. Review this mapping when adding a release;
unknown dates stop the import. Retired external archives may no longer serve their
original pages. The local reference and pinned source manifest remain available.

The bundled seed covers major releases 98 through 116. Release 103 is protected:
the importer neither downloads nor replaces it. The software version 116.2 belongs
to major release 116; this importer does not create a separate metadata document
for every VEP software patch.

The website tables contain 36 consequences through release 109 and 41 from
release 110. They are documentation snapshots, not an exhaustive extraction of
the executable VEP engine. In particular, internal variation constants may contain
terms absent from a historical website table and may assign different impacts.
The importer deliberately uses the website table requested for this reference,
not the internal constants. It does not reannotate variants or change their raw
VEP consequences.

## Local raw files

Use `--input-dir` to validate saved raw sources without any upstream requests.
Missing files never trigger a download. The directory is the output of a previous
online metadata download, or an equivalent reviewed source archive:

```text
raw-vep/
  manifest.json
  113/
    ConsequenceTable.pm
    classification.html
    vep_cache.html
    consequences.svg
```

Each release needs UTF-8 table files and exactly one `consequences.svg`,
`consequences.png` or `consequences.jpg` (maximum 2 MB). SVGs undergo the same
restricted-content validation as online downloads. The manifest maps release
numbers to filenames, with `url` and `sha256` for every file. URLs must be original
Ensembl raw GitHub URLs pinned to full commit hashes. Retain the manifest produced
by the online command; do not replace its hashes to accept unexpected source changes.
Checksums detect changes relative to that manifest; they do not establish its
authenticity. Source approval remains an operator responsibility.

```bash
coyote-atlas update vep-metadata \
  --input-dir ./raw-vep --from-release 113 --to-release 113 \
  --actor reference-maintainer --output-dir ./vep-review

coyote-atlas update vep-diagrams \
  --input-dir ./raw-vep --releases 113 --output ./vep-diagrams-review.json
```

These commands create review output without connecting to MongoDB. Metadata output
must use a different directory; diagram output must be outside the raw directory.
Local metadata review output contains validated documents and provenance, not a
second copy of the raw files. Add the existing `--apply` and `--backup` options only
after review and destination configuration. Release 103 metadata remains protected;
its diagram may be updated separately. Updating a subset of diagrams preserves all
other release definitions and assets in a newly drafted bundle.

## Ownership and installation

The compressed `vep_metadata.seed.ndjson.gz`, its provenance manifest and the
content-addressed `vep_diagrams/` files belong to the Atlas reference pack under
`coyote_atlas/data/reference/`. The authoritative installed location is
`coyote_atlas.bundle.ReferenceBundle.packaged().directory`. Core owns the metadata
contracts, release interpretation and Coyote grouping policy; it does not own a
database connection or automatically install references.

The server's first-installation workflow loads the bundled snapshot into an empty
knowledgebase through the Mongo adapter. Subsequent updates are explicit maintenance
operations. Redeploying a wheel preserves installed references. Imported per-variant
`anno_vep` evidence belongs to the application database and is separate from this pack.

## Storage and grouping

The existing document fields are retained: `vep_id`, creation provenance, source
URLs, `db_info`, `variant_class_translations`, `conseq_translations` and
`consequence_groups`. MongoDB `_id` values survive replacement of existing releases.
The optional `consequence_diagram` field stores only MIME type, dimensions,
owning release, source URL and SHA-256 digest. The digest references `_id` in
`vep_diagrams`, configured through `vep_diagrams_collection` in the knowledgebase
collection mapping. Each asset contains `data` as BSON binary subtype 0 and
`mime_type`. Identical images are stored once across releases. No base64 image
string is stored in `vep_metadata` or the image collection. JPEG, PNG and validated
SVG images are supported. SVG scripts, event handlers, entity declarations and
external content references are rejected. The browser renders SVG as an image,
not inline executable markup.

| Field | Meaning |
| --- | --- |
| `conseq_translations.<term>.so_term` | Sequence Ontology accession, not the consequence name |
| `conseq_translations.<term>.impact` | Ensembl website impact rating for this release |
| `conseq_translations.<term>.group` | Coyote4 logical filter group |
| `consequence_groups` | The same membership expressed as group-to-term lists |
| `db_info.<build>.published_sources` | Complete cache-table source labels and values, including MANE and separate gnomAD sources |
| `db_info.<build>.gnomad` | Published gnomAD sources combined with explicit exome/genome labels |
| `db_info.<build>.assembly_accession` | RefSeq accession explicitly present for the matching assembly in the cache table; empty when unavailable |

Empty cache fields mean the source did not publish that value. They do not mean
the pipeline omitted that database. The importer does not infer missing versions
from another release. The Ensembl database version template marker is resolved
from the pinned release in both `published_sources` and `ensembl_version`.

`core/src/coyote/config/vep_metadata_policy.json` owns application labels and logical groups.
Every imported consequence must occur in exactly one reviewed group. Unknown
terms and duplicate assignments stop the import before database writes.
Groups absent from a release are omitted, not filled with newer terms.

| Group | Included findings |
| --- | --- |
| `splicing` | Acceptor, donor, splice-region and supported extended splice-site terms |
| `stop_gained`, `frameshift`, `stop_lost`, `start_lost` | Their corresponding consequence terms |
| `inframe_indel` | Inframe insertions and deletions |
| `missense` | Missense and protein-altering variants |
| `other_coding` | Coding-sequence and supported coding-transcript variants |
| `synonymous` | Synonymous, retained start/stop and incomplete terminal codon variants |
| `transcript_structure` | Transcript ablation and amplification |
| `UTR`, `miRNA`, `NMD` | UTR, mature miRNA and NMD-transcript terms |
| `non_coding`, `intronic`, `intergenic` | Noncoding transcripts, introns, upstream/downstream and intergenic terms |
| `regulatory` | Regulatory-region and transcription-factor binding-site terms |
| `feature_elon_trunc` | Feature elongation and truncation |
| `other` | Generic `sequence_variant`, when present in the release table |

These groups are application filtering categories, not new clinical severity
classifications. Existing sample-specific queries continue to request that sample's
VEP release. Unversioned configuration options select the numerically latest release.

## Importer policy files

The grouping and label policy is packaged with core and loaded through
`coyote.config.vep_reference`. The reviewed Ensembl archive locations remain beside
`coyote_atlas/importers/vep_metadata.py` as importer configuration. Neither file belongs to the
editable center directory. Changing them requires
reviewing the resulting reference data; editing the files alone does not update
installed MongoDB metadata.

| File / key | Structure and meaning | Requirement / omission behavior |
| --- | --- | --- |
| Core `vep_metadata_policy.json` / `consequence_groups` | Object mapping group names to arrays of consequence terms | Required; every imported term needs exactly one reviewed group. Duplicate membership fails import. |
| `consequence_labels.<term>.short` | Short consequence label | Supply for each imported term; no label is generated by the importer. |
| `consequence_labels.<term>.display` | Full consequence label | Supply for each imported term. An unreviewed term fails import. |
| `variant_labels.<term>.short` | Short variant-class label | Supply for each imported class; unknown/duplicate classes fail import. |
| `variant_labels.<term>.displayname` | Full variant-class label | Supply for each imported class. Note the distinct `displayname` spelling. |
| `ensembl_archives.json` / release-number key | String release number mapped to a reviewed archive token, for example `"98": "sep2019"` | Requested releases must have an entry. Missing entries fail rather than falling back to a current website. |

Descriptions, Sequence Ontology accessions and impacts come from the selected
release's source, not center-authored fallback text. The importer validates source
completeness and rejects unsupported terms before publication. See
standard JSON file-format conventions for JSON syntax.

## Download and inspect

Run from an environment with Atlas and its importers dependencies installed with the project's Python environment:

```bash
coyote-atlas update vep-metadata \
  --from-release 98 --to-release 116 --cpus 4 \
  --actor "$USER" --output-dir /tmp/vep-reference-review
```

The default command makes no database or seed writes. It downloads and validates
all requested releases except 103, then writes `documents.json`, `manifest.json`
and per-release original sources beneath the output directory. `--cpus` controls
concurrent release downloads. A failed download or validation aborts the whole
batch; no incomplete release is installed.

Review changes to terms, ontology accessions, impacts, groups and cache versions
before applying. Historical website corrections can change displayed reference
information for existing samples. Reports already stored are not rewritten.

## Install and update the seed

Pause competing reference importers. Use a maintenance connection with write
permission on the knowledgebase database; normal application access can remain
read-only. A replica set, including a single-member replica set, is required.

```bash
coyote-atlas update vep-metadata \
  --from-release 98 --to-release 116 --cpus 4 \
  --actor "$USER" --output-dir /tmp/vep-reference-install \
  --env-file .knowledgebase-maintenance.env \
  --apply --backup /secure/backups/vep-before-update.bson
```

The private environment file must define `KNOWLEDGEBASE_MONGO_URI` and
`KNOWLEDGEBASE_DB`. Shell environment variables override file values. Never commit
the file. Create the backup parent directory beforehand; the backup file must not
already exist. Its permissions are set to owner read/write only.

The importer backs up all existing documents in the requested range except 103,
then replaces or inserts that range in one MongoDB transaction. It refuses to
continue if those records changed after backup. Other releases, collections,
samples, findings, annotations and reports are untouched. Keep the backup and
source manifest with the maintenance record. Existing release IDs must be unique.

After review, add `--update-seed --output-bundle /path/to/new-reference-pack
--bundle-version REVIEWED_VERSION` to create a separate Atlas review copy. The
output directory must not exist, and the bundle version must differ from the
installed pack. Its inventory, source manifest, dataset hashes and counts are
regenerated and validated together. Installed package files are never changed.
This operation can run without `--apply`; release 103 and other unrequested seed
records remain unchanged. Validate the output with
`coyote-atlas --bundle /path/to/new-reference-pack validate`, then review and
publish the intended package artifact through the normal release process.
First-run bootstrap still imports references only into an empty collection;
deploying a new image does not silently replace an existing collection.

For a future release, set `--from-release` and `--to-release` to that major version.
New terms require an explicit policy review before import. Restart API and worker
processes after deployment so they run the numeric-release selection code.

## Diagram-only updates, including release 103

New metadata imports also download the diagram linked by each release's
`predicted_data.html`. To add or refresh diagrams without replacing definitions:

```bash
coyote-atlas update vep-diagrams \
  --output /tmp/vep-diagrams.json --cpus 4
```

The diagram command downloads images for releases present in the bundled seed,
including 103. Add `--update-seed`, `--output-bundle` and `--bundle-version` to
create a checked review pack as above, and use the following flags
for a database update:

```bash
coyote-atlas update vep-diagrams \
  --output /tmp/vep-diagrams.json --cpus 4 \
  --env-file .knowledgebase-maintenance.env \
  --apply --backup /secure/backups/vep-before-diagrams.bson
```

All requested releases must already exist in the database. The command backs up
their complete documents, inserts content-addressed binary assets and sets only
`consequence_diagram` in one transaction on the same knowledgebase connection.
It does not alter consequence definitions, groups, creation provenance or IDs.
Release 103 remains protected from the metadata importer; its diagram can be
updated independently. Image provenance is retained inside each diagram document.

The seed stores original binary files under
`coyote_atlas/data/reference/vep_diagrams/<sha256>`. Atlas validates hashes
and installs these into the configured image collection before metadata. Keep
this directory with the reference seed when copying a seed pack to another center.
The downloader's review output may contain base64 as JSON transport data; import
separates this into BSON binary before writing either collection.
