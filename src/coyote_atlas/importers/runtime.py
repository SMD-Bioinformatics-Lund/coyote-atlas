# SPDX-FileCopyrightText: 2026 Ram Nanduri
# SPDX-License-Identifier: GPL-3.0-only

"""Explicit deployment identity for operator-invoked reference imports."""

from collections.abc import Mapping
from typing import Any

from coyote.config.policy import get_runtime_environment
from coyote_mongo.config.endpoints import MongoEndpoint, mongo_uri
from coyote_mongo.config.settings import AuditContext


def audit_context(config: Mapping[str, Any]) -> AuditContext:
    """Resolve audit ownership from supplied deployment settings before any write.

    Missing identity routing is an error, never a fallback to an unrelated target.
    This function does not read environment files or open a database connection.
    """
    database = str(config.get("IDENTITY_DB") or "").strip()
    if not database:
        raise ValueError("IDENTITY_DB must be configured for transactional audit routing")
    return AuditContext.for_endpoint(
        get_runtime_environment(config), MongoEndpoint(mongo_uri(config, "identity"), database)
    )
