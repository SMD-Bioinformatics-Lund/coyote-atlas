# SPDX-FileCopyrightText: 2026 Ram Nanduri
# SPDX-License-Identifier: GPL-3.0-only

"""Download Ensembl diagrams for installed VEP releases, including release 103."""

from __future__ import annotations

import argparse
import gzip
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from bson import BSON, json_util
from coyote_mongo.config.collections import load_collection_section
from coyote_mongo.config.settings import AuditContext
from coyote_mongo.repositories.knowledgebase_publications import (
    record_reference_publication,
)
from coyote_mongo.transactions import run_transaction
from dotenv import dotenv_values
from pymongo import MongoClient

from coyote_atlas.authoring import draft_bundle
from coyote_atlas.importers.diagram_storage import seed_diagram, store_diagram
from coyote_atlas.importers.raw_sources import release_manifest
from coyote_atlas.importers.runtime import audit_context
from coyote_atlas.importers.vep_metadata import SEED, fetch_diagram, load_diagram


def download(release: str, sha: str) -> dict:
    """Download a release-pinned Ensembl diagram without sending local data.

    Args:
        release: Major Ensembl release identifier.
        sha: Public-plugins commit belonging to that release.

    Returns:
        Validated diagram with source provenance.
    """
    return fetch_diagram(int(release), sha)[0]


def install(collection, diagrams: dict[str, dict], backup: Path, *, context: AuditContext) -> None:
    """Store binary assets and compact descriptors, preserving reference definitions.

    Args:
        collection: Knowledgebase VEP collection with maintenance write access.
        diagrams: Validated diagrams keyed by existing release identifier.
        backup: New owner-only BSON file containing original complete documents.

    Raises:
        ValueError: A requested release is not installed.
        RuntimeError: Another writer changed reference records after the backup.

    Notes:
        Binary assets and descriptors, including release 103, share one transaction.
    """
    query = {"vep_id": {"$in": list(diagrams)}}
    original = list(collection.find(query))
    if {row["vep_id"] for row in original} != set(diagrams):
        raise ValueError("All requested VEP releases must already be installed")
    with backup.open("xb") as stream:
        os.chmod(backup, 0o600)
        for row in original:
            stream.write(BSON.encode(row))

    def update(session):
        """Check original reference records and write diagrams in the supplied session."""
        current = list(collection.find(query, session=session))
        if sorted(current, key=lambda r: r["vep_id"]) != sorted(
            original, key=lambda r: r["vep_id"]
        ):
            raise RuntimeError("VEP metadata changed after backup")
        for release, diagram in diagrams.items():
            descriptor = store_diagram(collection.database, diagram, session)
            collection.update_one(
                {"vep_id": release}, {"$set": {"consequence_diagram": descriptor}}, session=session
            )
            record_reference_publication(
                collection.database,
                context=context,
                source="vep_diagrams",
                release=release,
                session=session,
            )

    run_transaction(collection.database.client, update)


def main(argv: list[str] | None = None) -> int:
    """Download diagrams for seed releases; write database/seed only when requested.

    Returns:
        Zero after successful downloads and requested updates.
    """
    parser = argparse.ArgumentParser(prog="coyote-atlas update vep-diagrams", description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--input-dir",
        type=Path,
        help="Local raw sources: manifest.json and RELEASE/consequences.jpg|png|svg. No downloads.",
    )
    parser.add_argument(
        "--releases",
        type=int,
        nargs="+",
        help="Only these bundled releases; default: all bundled releases.",
    )
    parser.add_argument("--cpus", type=int, default=4)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--update-seed", action="store_true")
    parser.add_argument("--output-bundle", type=Path)
    parser.add_argument("--bundle-version")
    args = parser.parse_args(argv)
    if args.update_seed and (not args.output_bundle or not args.bundle_version):
        parser.error("--update-seed requires --output-bundle and --bundle-version")
    if not args.update_seed and (args.output_bundle or args.bundle_version):
        parser.error("Bundle output options require --update-seed")
    if args.output_bundle and args.output_bundle.exists():
        parser.error("--output-bundle must be a new directory")
    if args.cpus < 1 or (args.apply and not args.backup):
        parser.error("Positive --cpus and --backup for --apply are required")
    with gzip.open(SEED, "rt") as stream:
        documents = list(map(json.loads, stream))
    releases = {row["vep_id"] for row in documents}
    if args.releases:
        selected = {str(release) for release in args.releases}
        if selected - releases:
            parser.error("--releases must identify bundled VEP releases")
        releases = selected
    if args.input_dir:
        if args.output.resolve().is_relative_to(args.input_dir.resolve()):
            parser.error("--output must be outside --input-dir to preserve raw sources")
        diagrams = {
            release: load_diagram(
                args.input_dir, int(release), release_manifest(args.input_dir, int(release))
            )
            for release in sorted(releases, key=int)
        }
    else:
        response = httpx.get(
            "https://api.github.com/repos/Ensembl/public-plugins/git/matching-refs/heads/release/",
            timeout=60,
        )
        response.raise_for_status()
        refs = {row["ref"].rsplit("/", 1)[1]: row["object"]["sha"] for row in response.json()}
        with ThreadPoolExecutor(max_workers=args.cpus) as pool:
            futures = {
                release: pool.submit(download, release, refs[release])
                for release in sorted(releases, key=int)
            }
            diagrams = {release: future.result() for release, future in futures.items()}
    args.output.write_text(json_util.dumps(diagrams))
    if args.apply:
        config = {**(dotenv_values(args.env_file) if args.env_file else {}), **os.environ}
        with MongoClient(
            config["KNOWLEDGEBASE_MONGO_URI"], serverSelectionTimeoutMS=10000
        ) as client:
            name = load_collection_section("knowledgebase")["vep_metadata_collection"]
            install(
                client[config["KNOWLEDGEBASE_DB"]][name],
                diagrams,
                args.backup,
                context=audit_context(config),
            )
    if args.update_seed:
        with draft_bundle(args.output_bundle, args.bundle_version):
            for row in documents:
                if row["vep_id"] not in diagrams:
                    continue
                row["consequence_diagram"] = seed_diagram(
                    diagrams[row["vep_id"]], args.output_bundle
                )
            (args.output_bundle / SEED.name).write_bytes(
                gzip.compress(
                    ("".join(json.dumps(row) + "\n" for row in documents)).encode(), mtime=0
                )
            )
    print(f"Validated {len(diagrams)} release-specific diagrams")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
