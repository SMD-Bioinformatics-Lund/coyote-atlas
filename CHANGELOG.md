# Changelog

## v1.0.0

- Own the knowledgebase source importers and their tests through `coyote-atlas update`,
  with optional database dependencies, explicit raw-file paths, offline VEP source
  validation and transactional audit.

- Maintain Atlas in its own repository with a reviewed Core Git dependency,
  standalone package checks and explicit application adoption.

- Use HTTPX directly for authenticated reference publication without installing
  the independent Python client.

- Own versioned HGNC/VEP resources, source notices and diagram assets.
- Validate resource hashes and core collection contracts offline.
- Plan reference installation and apply an explicitly reviewed bundle through the
  authenticated server workflow.
