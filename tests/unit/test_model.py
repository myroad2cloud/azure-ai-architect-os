"""Invalid schema and missing evidence are rejected (part of mandatory scenario 22)."""

import json

import pytest
from conftest import NOW, snapshot_data
from pydantic import ValidationError

from engines.model import CanonicalVersion, ValidationResult


def parse(data):
    return CanonicalVersion.model_validate_json(json.dumps(data))


def rejected(data, message):
    with pytest.raises(ValidationError, match=message):
        parse(data)


def test_valid_snapshot_accepted():
    assert parse(snapshot_data()).requirements[0].id == "REQ-001"


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d.update(unexpected=1), "Extra inputs"),
        (lambda d: d.update(schema_version="9.9.9"), "schema_version"),
        (lambda d: d.update(version="1"), "valid integer"),
        (lambda d: d["requirements"][0].update(mandatory="yes"), "valid boolean"),
        (lambda d: d["requirements"][0].update(evidence_ids=[]), "at least one evidence"),
        (lambda d: d["requirements"][0].update(evidence_ids=["EVD-999"]), "missing evidence"),
        (lambda d: d.update(evidence=[]), "missing evidence"),
        (lambda d: d["evidence"][0].update(sha256=None), "requires sha256"),
        (lambda d: d["requirements"].append(dict(d["requirements"][0])), "duplicate record id"),
        (lambda d: d["requirements"][0].update(engagement_id="test-client-b"), "another engagement"),
        (lambda d: d["requirements"][0].update(status="compliant"), "needs a proposed response"),
        (lambda d: d["requirements"][0].update(created_at="2026-02-30T00:00:00Z"), "created_at"),
        (lambda d: d["requirements"][0].update(created_at="2026-12-01T00:00:00"), "timezone"),
        (lambda d: d["requirements"][0].update(updated_at="2025-01-01T00:00:00Z"), "earlier than"),
        (lambda d: d["engagement"].update(data_origin="customer"), "data_origin"),
        (lambda d: d["engagement"].update(classification="confidential"), "synthetic data is permitted"),
        (lambda d: d.update(version=2), "require parent_sha256"),
        (
            lambda d: d.update(
                clarifications=[
                    {
                        **{
                            k: d["requirements"][0][k]
                            for k in (
                                "engagement_id",
                                "owner",
                                "classification",
                                "evidence_ids",
                                "created_at",
                                "updated_at",
                            )
                        },
                        "id": "CLR-001",
                        "question": "?",
                        "requirement_ids": ["REQ-999"],
                        "state": "open",
                    }
                ]
            ),
            "missing requirements",
        ),
    ],
)
def test_invalid_snapshot_rejected(mutate, message):
    data = snapshot_data()
    mutate(data)
    rejected(data, message)


@pytest.mark.parametrize(
    "fields",
    [
        {"status": "PASS"},
        {"status": "FAIL"},
        {"status": "NOT APPLICABLE"},
    ],
)
def test_gate_status_rules(fields):
    payload = {"id": "VAL-001", "engagement_id": "test-client-a", "gate": "g", **fields}
    with pytest.raises(ValidationError):
        ValidationResult.model_validate_json(json.dumps(payload))


def test_executed_and_unexecuted_results():
    base = {"id": "VAL-001", "engagement_id": "test-client-a", "gate": "g"}
    ValidationResult.model_validate_json(json.dumps({**base, "status": "NOT RUN"}))
    ValidationResult.model_validate_json(json.dumps({**base, "status": "PASS", "executed_at": NOW}))
