import hashlib
from datetime import UTC, datetime

import pytest

from engines.storage import EngagementStore

NOW = datetime(2026, 12, 1, tzinfo=UTC).isoformat()


@pytest.fixture
def store(tmp_path):
    store = EngagementStore(tmp_path, "test-client-a")
    store.initialise()
    store.resolve("inputs/source.txt").write_bytes(b"synthetic requirement\n")
    return store


def snapshot_data(engagement_id="test-client-a", version=1, parent=None):
    """A valid canonical version as plain JSON-compatible data."""
    common = {
        "engagement_id": engagement_id,
        "owner": "tester",
        "classification": "internal",
        "evidence_ids": ["EVD-001"],
        "created_at": NOW,
        "updated_at": NOW,
    }
    return {
        "schema_version": "0.1.0",
        "engagement": {
            "id": engagement_id,
            "title": "Test",
            "customer_label": "Fictional",
            "classification": "internal",
            "data_origin": "synthetic",
        },
        "version": version,
        "parent_sha256": parent,
        "created_at": NOW,
        "change_reason": "test",
        "evidence": [
            {
                "id": "EVD-001",
                "engagement_id": engagement_id,
                "title": "source",
                "kind": "input-file",
                "locator": "inputs/source.txt",
                "sha256": hashlib.sha256(b"synthetic requirement\n").hexdigest(),
                "accessed_at": NOW,
            }
        ],
        "requirements": [
            {
                **common,
                "id": "REQ-001",
                "verbatim": "synthetic requirement",
                "location": "inputs/source.txt",
                "mandatory": True,
                "status": "clarification-required",
            }
        ],
    }
