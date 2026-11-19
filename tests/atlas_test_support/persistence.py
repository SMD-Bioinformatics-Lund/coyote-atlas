"""Synthetic routing and fake writes; these do not prove transaction durability."""

import logging

from coyote_mongo.config.settings import AuditContext
from coyote_mongo.runtime_adapter import MongoRuntime
from pymongo.collection import Collection


def audit_context():
    return AuditContext(environment="test", route="synthetic-atlas-tests")


def mongo_runtime():
    return MongoRuntime(
        config={}, logger=logging.getLogger("synthetic-atlas"), audit=audit_context()
    )


def fake_write(collection, operation, *args, context=None, record_ids=True, actor=None, **options):
    if isinstance(collection, Collection):
        raise AssertionError("Offline importer tests must never use a real MongoDB collection")
    return getattr(collection, operation)(*args, **options)
