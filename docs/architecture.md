# Architecture

Atlas owns reference resources, release metadata and integrity verification.
The core owns HGNC/VEP collection contracts and VEP interpretation policy.
The server owns authorization, installation provenance, target selection and
deployment orchestration. The Mongo adapter owns persistence and reference
publication records.

The base distribution depends on `coyote-core` and HTTPX. Neither offline verification nor HTTP installation imports
the server or Mongo adapter. The `api` extra supplies `coyote-server` for the
optional route factory, whose host imports occur only when that factory is loaded.
The `importers` extra supplies the selected server, MongoDB driver and source parsing
dependencies for `coyote_atlas.importers`. The base CLI loads these modules only for
an explicit `update` command. Importers do not import API configuration or discover a
parent application checkout. Core retains reference contracts and interpretation policy;
the Mongo adapter retains mappings, transaction primitives and audit delivery.

`ReferenceBundle` reads a checked manifest and validates snapshots using core
models. It returns fresh decoded records without changing their values. The
host applies its existing installation stamps and normalization before storage.
Binary diagrams use the existing content-addressed core contract.

Application assay groups, query-rule publications and clinical query seeds remain
server installation resources. RBAC catalogs and VEP interpretation policy remain
core resources. Atlas does not claim ownership of either category.

Installation proceeds from a reviewed manifest digest to administrator
authorization, host collection checks, existing installation behavior, then
installation results and audit/publication evidence. Resource integrity detects
changed bytes; it is not a cryptographic signature or evidence of clinical approval.
