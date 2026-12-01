"""Core canonical records. See specifications/11-canonical-data-model.md.

Release 0.1 covers engagement, evidence, requirement, clarification, assumption, risk,
approval, artifact and validation result. Work, staffing and commercial records are
added in release 0.2 together with the engines that use them.
"""

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

SCHEMA_VERSION = "0.1.0"

EngagementId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{2,63}$")]
RecordId = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,5}-[0-9]{3,6}$")]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# Relative, forward-slash path. The storage layer re-checks containment on disk.
RelativePath = Annotated[
    str, StringConstraints(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_. -]*(/[A-Za-z0-9_][A-Za-z0-9_. -]*)*$")
]


class StrictModel(BaseModel):
    """Unknown fields, silent type coercion and mutation are all rejected."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Classification(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class ApprovalType(StrEnum):
    TECHNICAL_AUTHORIZATION = "technical-authorization"
    REQUIREMENTS = "requirements"
    ARCHITECTURE = "architecture"
    DELIVERY = "delivery"
    SECURITY = "security"
    COMMERCIAL = "commercial"
    LEGAL = "legal"
    RELEASE = "release"


class ApprovalDecision(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


class GateStatus(StrEnum):
    PASS = "PASS"  # noqa: S105 - a gate status, not a password
    FAIL = "FAIL"
    BLOCKED = "BLOCKED"
    NOT_RUN = "NOT RUN"
    NOT_APPLICABLE = "NOT APPLICABLE"


class LifecycleState(StrEnum):
    DRAFT = "draft"
    DISCOVERY = "discovery"
    REQUIREMENTS_VALIDATED = "requirements-validated"
    ARCHITECTURE_PROPOSED = "architecture-proposed"
    ARCHITECTURE_APPROVED = "architecture-approved"
    ESTIMATE_DRAFTED = "estimate-drafted"
    STAFFING_VALIDATED = "staffing-validated"
    COMMERCIAL_REVIEW = "commercial-review"
    COMMERCIAL_APPROVED = "commercial-approved"
    DOCUMENTS_GENERATED = "documents-generated"
    QUALITY_REVIEW = "quality-review"
    RELEASE_APPROVED = "release-approved"
    RELEASED = "released"
    SUPERSEDED = "superseded"


class Record(StrictModel):
    """Fields shared by every engagement record."""

    id: RecordId
    engagement_id: EngagementId
    owner: Text
    classification: Classification
    evidence_ids: tuple[RecordId, ...] = ()
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def _time_order(self) -> "Record":
        if self.updated_at < self.created_at:
            raise ValueError("updated_at is earlier than created_at")
        return self


class Evidence(StrictModel):
    id: RecordId
    engagement_id: EngagementId
    title: Text
    kind: Literal["input-file", "official-documentation", "user-statement", "test-output"]
    locator: Text
    sha256: Sha256 | None = None
    accessed_at: AwareDatetime

    @model_validator(mode="after")
    def _file_needs_hash(self) -> "Evidence":
        if self.kind == "input-file" and self.sha256 is None:
            raise ValueError("input-file evidence requires sha256")
        return self


class Requirement(Record):
    verbatim: Text
    location: Text
    mandatory: bool
    status: Literal[
        "compliant",
        "partial",
        "conditional",
        "non-compliant",
        "not-applicable",
        "clarification-required",
    ]
    proposed_response: str | None = None
    acceptance_criteria: tuple[Text, ...] = ()

    @model_validator(mode="after")
    def _evidenced(self) -> "Requirement":
        if not self.evidence_ids:
            raise ValueError("a requirement needs at least one evidence reference")
        if self.status in ("compliant", "partial", "conditional") and not (self.proposed_response or "").strip():
            raise ValueError("a compliance claim needs a proposed response")
        return self


class Clarification(Record):
    question: Text
    requirement_ids: tuple[RecordId, ...] = ()
    state: Literal["open", "answered", "withdrawn"]
    answer: str | None = None

    @model_validator(mode="after")
    def _answered(self) -> "Clarification":
        if self.state == "answered" and not (self.answer or "").strip():
            raise ValueError("an answered clarification needs an answer")
        return self


class Assumption(Record):
    statement: Text
    provisional: bool
    commercial_impact: Text


class Risk(Record):
    description: Text
    likelihood: Literal["low", "medium", "high"]
    impact: Literal["low", "medium", "high", "critical"]
    mitigation: Text
    state: Literal["open", "mitigated", "accepted", "closed"]


class Approval(StrictModel):
    """A recorded human decision. It is bound to one exact canonical content hash."""

    id: RecordId
    engagement_id: EngagementId
    approval_type: ApprovalType
    decision: ApprovalDecision
    approver: Text
    scope: Text
    canonical_version: Annotated[int, Field(ge=1)]
    content_sha256: Sha256
    decided_at: AwareDatetime
    conditions: tuple[Text, ...] = ()
    evidence: Text


class Artifact(StrictModel):
    id: RecordId
    engagement_id: EngagementId
    path: RelativePath
    audience: Literal["internal", "customer"]
    canonical_version: Annotated[int, Field(ge=1)]
    content_sha256: Sha256
    artifact_sha256: Sha256
    tool_version: Text
    classification: Classification
    created_at: AwareDatetime
    validation_ids: tuple[RecordId, ...] = ()


class ValidationResult(StrictModel):
    id: RecordId
    engagement_id: EngagementId
    gate: Text
    status: GateStatus
    detail: str = ""
    executed_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _status_rules(self) -> "ValidationResult":
        if self.status in (GateStatus.PASS, GateStatus.FAIL) and self.executed_at is None:
            raise ValueError("PASS and FAIL require executed_at; unexecuted checks are NOT RUN")
        if self.status == GateStatus.NOT_APPLICABLE and not self.detail.strip():
            raise ValueError("NOT APPLICABLE requires a reason")
        return self


class Engagement(StrictModel):
    id: EngagementId
    title: Text
    customer_label: Text
    classification: Classification
    # Approval decision D (APR-001): only synthetic data until isolation is in place.
    data_origin: Literal["synthetic"]

    @model_validator(mode="after")
    def _synthetic_classification(self) -> "Engagement":
        if self.classification not in (Classification.PUBLIC, Classification.INTERNAL):
            raise ValueError("only public or internal synthetic data is permitted")
        return self


# Money and ratios are strings, so they reach Decimal without passing through float.
Amount = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,9}(\.[0-9]{1,2})?$")]
Ratio = Annotated[str, StringConstraints(pattern=r"^[0-9](\.[0-9]{1,4})?$")]


class RoleRate(StrictModel):
    role: Text
    cost: Amount
    bill: Amount


class CommercialInputs(StrictModel):
    """Editable commercial parameters. Changing any of them creates a new canonical version."""

    currency: Literal["USD"]
    provisional: bool
    source: Text
    rates: tuple[RoleRate, ...] = Field(min_length=1)
    contingency_rate: Ratio
    target_gross_margin: Ratio
    minimum_gross_margin: Ratio

    @model_validator(mode="after")
    def _consistency(self) -> "CommercialInputs":
        roles = [r.role for r in self.rates]
        if len(roles) != len(set(roles)):
            raise ValueError("duplicate role rate")
        if not Decimal(self.minimum_gross_margin) <= Decimal(self.target_gross_margin) < 1:
            raise ValueError("margins must satisfy minimum <= target < 1")
        if Decimal(self.contingency_rate) > 1:
            raise ValueError("contingency rate cannot exceed 1")
        return self


class CanonicalVersion(StrictModel):
    """One immutable, self-consistent snapshot of an engagement."""

    schema_version: Literal["0.1.0", "0.2.0"]
    engagement: Engagement
    version: Annotated[int, Field(ge=1)]
    parent_sha256: Sha256 | None
    created_at: AwareDatetime
    change_reason: Text
    evidence: tuple[Evidence, ...] = ()
    requirements: tuple[Requirement, ...] = ()
    clarifications: tuple[Clarification, ...] = ()
    assumptions: tuple[Assumption, ...] = ()
    risks: tuple[Risk, ...] = ()
    commercial: CommercialInputs | None = None

    @model_validator(mode="after")
    def _integrity(self) -> "CanonicalVersion":
        if self.commercial is not None and self.schema_version == "0.1.0":
            raise ValueError("commercial inputs require schema version 0.2.0")
        if (self.version == 1) != (self.parent_sha256 is None):
            raise ValueError("version 1 has no parent; later versions require parent_sha256")

        records = (*self.requirements, *self.clarifications, *self.assumptions, *self.risks)
        everything = (*self.evidence, *records)

        seen: set[str] = set()
        for item in everything:
            if item.id in seen:
                raise ValueError(f"duplicate record id {item.id}")
            seen.add(item.id)
            if item.engagement_id != self.engagement.id:
                raise ValueError(f"{item.id} belongs to another engagement")

        evidence_ids = {e.id for e in self.evidence}
        for record in records:
            missing = sorted(set(record.evidence_ids) - evidence_ids)
            if missing:
                raise ValueError(f"{record.id} references missing evidence {missing}")

        requirement_ids = {r.id for r in self.requirements}
        for clarification in self.clarifications:
            missing = sorted(set(clarification.requirement_ids) - requirement_ids)
            if missing:
                raise ValueError(f"{clarification.id} references missing requirements {missing}")
        return self


class VersionRef(StrictModel):
    version: Annotated[int, Field(ge=1)]
    sha256: Sha256


class Manifest(StrictModel):
    schema_version: Literal["0.1.0"]
    engagement_id: EngagementId
    state: LifecycleState
    current: VersionRef | None
