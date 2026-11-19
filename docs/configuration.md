# Configuration

Offline commands read only the selected bundle directory. Atlas does not discover
or load application `.env` files.

| Setting | CLI option | Environment variable |
| --- | --- | --- |
| API origin and optional deployment prefix | `--api-url` | `COYOTE_ATLAS_API_URL` |
| Existing administrator session token | `--token-env NAME` selects a variable | `COYOTE_ATLAS_TOKEN` by default |
| Trusted private certificate authority | `--ca-bundle` | `COYOTE_ATLAS_CA_BUNDLE` |
| Reviewed package identity | `--expected-manifest-sha256` required | None |
| Controlled bundled repair | `--force` | None |

Explicit CLI settings override environment values. Selecting a missing token
variable fails rather than falling back to another credential. The token is read
from the environment and is never printed or accepted as a command-line value.
API URLs may include a deployment prefix, but cannot contain credentials, query
parameters or fragments. HTTPS certificate verification remains enabled.

Host database URIs, physical collection names, credentials and audit configuration
belong to the server and its adapters. Atlas's standalone commands do not need
those settings. Installing the optional API integration uses the already configured
server; it does not create another runtime or load a second environment file.

## Reference importers

Install the reviewed Coyote server wheel and Atlas with its `importers` extra from
the selected release artifacts. Coyote packages are not assumed to exist on PyPI.
Source parsing and help require these optional dependencies but do not open MongoDB.

- Target: `KNOWLEDGEBASE_MONGO_URI` and `KNOWLEDGEBASE_DB`; snapshot importers also
  accept `--mongo-uri` and `--database` (`clinpgx` uses `--db`).
- Audit ownership: `ENV_NAME`, `IDENTITY_DB` and `IDENTITY_MONGO_URI`, or the explicitly
  shared `COYOTE4_MONGO_URI`. Missing routing prevents writes.
- HGNC and VEP commands accept `--env-file`; exported environment variables override
  that file. Other importers use exported environment settings and explicit arguments.
- Collection names come from the selected server's mapping. Snapshot updaters
  accept a reviewed override through `--collections-config`.

Targets must support transactions. Imports stage audit receipts with their data;
the application worker delivers those receipts to the central audit destination.
Collection swaps, drops and index changes have linked maintenance intent/outcome
records and are not part of one database-wide transaction. Preserve source outboxes
in backups and run the matching application worker to deliver pending receipts.
