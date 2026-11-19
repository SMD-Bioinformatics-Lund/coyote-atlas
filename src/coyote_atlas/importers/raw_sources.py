# SPDX-FileCopyrightText: 2026 Ram Nanduri
# SPDX-License-Identifier: GPL-3.0-only

"""Read retained Ensembl sources without downloading or executing them."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


def release_manifest(directory: Path, release: int) -> dict[str, dict[str, str]]:
    """Read a release's source inventory from the retained JSON manifest.

    Missing or malformed inventories fail before any database publication.
    Checksums establish consistency with this manifest, not independent authenticity.
    """
    payload = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    inventory = payload.get(str(release)) if isinstance(payload, dict) else None
    if not isinstance(inventory, dict) or not inventory:
        raise ValueError(f"Missing source manifest for VEP release {release}")
    return inventory


def read_source(
    directory: Path, release: int, name: str, inventory: dict[str, dict[str, str]]
) -> tuple[bytes, str]:
    """Read one local file after checking its path, pinned URL and SHA-256.

    Files live under ``DIRECTORY/RELEASE/NAME``. Paths resolving outside DIRECTORY,
    missing provenance, unpinned URLs and checksum mismatches raise ValueError.
    """
    if Path(name).name != name:
        raise ValueError("Source names must be filenames")
    entry = inventory.get(name)
    if not isinstance(entry, dict):
        raise ValueError(f"Missing provenance for VEP {release}/{name}")
    url, expected = entry.get("url"), entry.get("sha256")
    if not isinstance(url, str) or not isinstance(expected, str):
        raise ValueError(f"Missing URL or SHA-256 for VEP {release}/{name}")
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "raw.githubusercontent.com"
        or parsed.query
        or parsed.fragment
        or re.fullmatch(r"/Ensembl/(?:public-plugins|ensembl-webcode)/[0-9a-f]{40}/.+", parsed.path)
        is None
        or parsed.path.rsplit("/", 1)[-1] != name
    ):
        raise ValueError(f"Expected a commit-pinned Ensembl URL for VEP {release}/{name}")
    path = (directory / str(release) / name).resolve()
    if not path.is_relative_to(directory.resolve()):
        raise ValueError("Source file resolves outside the input directory")
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for VEP {release}/{name}")
    return content, url
