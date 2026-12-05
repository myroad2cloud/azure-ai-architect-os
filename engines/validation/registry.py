"""Schemas and loaders for the YAML registries and the routing definition."""

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
CommitSha = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]
HttpsUrl = Annotated[str, StringConstraints(pattern=r"^https://\S+$")]


class _Model(BaseModel):
    # YAML supplies dates and lists, so these are validated without strict mode.
    model_config = ConfigDict(extra="forbid", frozen=True)


class Advisory(_Model):
    id: Annotated[str, StringConstraints(pattern=r"^GHSA(-[0-9a-z]{4}){3}$")]
    severity: Literal["low", "medium", "high", "critical"]
    patched_version: Text


class Repository(_Model):
    id: Annotated[str, StringConstraints(pattern=r"^[0-9]{2}$")]
    name: Text
    url: HttpsUrl
    capability: Text
    kind: Literal["plugin", "skill-collection", "marketplace", "cli", "library", "framework", "monitoring", "reference"]
    reviewed_commit: CommitSha
    commit_date: date
    latest_release: str | None
    license: Text
    classification: Literal[
        "essential",
        "recommended",
        "optional",
        "deferred",
        "redundant",
        "security-review-required",
        "rejected",
        "reference-only",
        "not-needed",
    ]
    reason: Text
    advisories: tuple[Advisory, ...] = ()
    skill_urls: tuple[HttpsUrl, ...] = ()
    approval_status: Literal["not-approved", "approved"]
    installation_status: Literal["not-installed", "installed", "pre-existing"]

    @model_validator(mode="after")
    def _no_unapproved_install(self) -> "Repository":
        if self.installation_status == "installed" and self.approval_status != "approved":
            raise ValueError(f"{self.id} is installed without approval")
        return self


class RepositoryRegistry(_Model):
    review_date: date
    review_method: Text
    repositories: tuple[Repository, ...]

    @model_validator(mode="after")
    def _unique(self) -> "RepositoryRegistry":
        for field in ("id", "url"):
            values = [getattr(r, field) for r in self.repositories]
            if len(values) != len(set(values)):
                raise ValueError(f"duplicate repository {field}")
        return self


class Source(_Model):
    name: Text
    url: HttpsUrl
    access: Literal["read", "partial", "unavailable"]
    observed: Text
    license: Text
    reuse: Literal["inspiration-only", "approved-template"]
    adopted: tuple[Text, ...] = ()


class SourceRegistry(_Model):
    access_date: date
    sources: tuple[Source, ...]

    @model_validator(mode="after")
    def _unavailable_adopts_nothing(self) -> "SourceRegistry":
        for source in self.sources:
            if source.access == "unavailable" and source.adopted:
                raise ValueError(f"{source.name}: nothing can be adopted from an unread source")
        return self


class Package(_Model):
    name: Text
    version: Text
    license: Text
    release: Text
    status: Literal["approved", "planned"]


class VersionRegistry(_Model):
    review_date: date
    python: Text
    packages: tuple[Package, ...]


class Route(_Model):
    command: Annotated[str, StringConstraints(pattern=r"^/[a-z][a-z-]+$")]
    scope: Text
    specialists: tuple[Text, ...] = Field(min_length=1)
    target_release: Literal["0.2", "0.3", "0.4", "0.5", "1.0"]
    status: Literal["proposed", "implemented"]
    manual_only: bool
    approval_gates: tuple[Text, ...] = ()


class RoutingTable(_Model):
    routes: tuple[Route, ...]

    @model_validator(mode="after")
    def _unique(self) -> "RoutingTable":
        commands = [r.command for r in self.routes]
        if len(commands) != len(set(commands)):
            raise ValueError("duplicate command")
        return self


# Amounts are quoted strings in YAML so they reach Decimal without passing through float.
Amount = Annotated[str, StringConstraints(pattern=r"^[0-9]+(\.[0-9]+)?$")]


class Freeze(_Model):
    start: date
    end: date
    applies_to: Text


class Calendar(_Model):
    mobilisation_date: date
    target_end_date: date
    working_weekdays: tuple[Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"], ...] = Field(min_length=1)
    paid_hours_per_day: Amount
    productivity_factor: Amount
    public_holidays: tuple[date, ...]
    change_freezes: tuple[Freeze, ...]

    @model_validator(mode="after")
    def _ranges(self) -> "Calendar":
        if self.target_end_date <= self.mobilisation_date:
            raise ValueError("target end date must follow mobilisation")
        if any(f.end < f.start for f in self.change_freezes):
            raise ValueError("change freeze ends before it starts")
        if not 0 < Decimal(self.productivity_factor) <= 1:
            raise ValueError("productivity factor must be above 0 and at most 1")
        return self


class Policy(_Model):
    minimum_assignment_working_days: int = Field(ge=1)
    public_holidays: Text
    approved_leave: Text
    rounding: Text
    reconciliation_tolerance: Amount
    target_gross_margin: Amount
    minimum_gross_margin: Amount
    contingency_rate: Amount
    fx: Text
    time_and_materials_basis: Text

    @model_validator(mode="after")
    def _margins(self) -> "Policy":
        if not Decimal(self.minimum_gross_margin) <= Decimal(self.target_gross_margin) < 1:
            raise ValueError("margins must satisfy minimum <= target < 1")
        return self


class DayRate(_Model):
    role: Text
    location: Literal["onshore", "offshore"]
    cost: Amount
    bill: Amount


class Benchmark(_Model):
    id: Annotated[str, StringConstraints(pattern=r"^BM-[0-9]{3}$")]
    activity: Text
    unit: Literal["vm", "application", "database", "package"]
    hours: Amount
    includes: Text
    complexity_applies: bool


class Complexity(_Model):
    level: Literal["low", "medium", "high"]
    factor: Amount
    demo_share: Amount


class Scenario(_Model):
    id: Text
    change: Text


class Assumptions(_Model):
    id: Text
    status: Literal["proposed", "confirmed"]
    confirmed_by_approval: Annotated[str, StringConstraints(pattern=r"^APR-[0-9]{3}$")] | None
    source: Text
    confidence: Literal["none", "low", "medium", "high"]
    currency: Literal["USD"]
    calendar: Calendar
    policy: Policy
    day_rates: tuple[DayRate, ...]
    benchmarks: tuple[Benchmark, ...]
    complexity: tuple[Complexity, ...]
    weekly_concurrency_limits: dict[Literal["vm", "application", "database"], Annotated[int, Field(ge=1)]]
    scenarios: tuple[Scenario, ...]
    excluded: tuple[Text, ...]

    @model_validator(mode="after")
    def _consistency(self) -> "Assumptions":
        if (self.status == "confirmed") != (self.confirmed_by_approval is not None):
            raise ValueError("confirmed values, and only those, name the confirming approval")
        for label, keys in (
            ("day rate", [(r.role, r.location) for r in self.day_rates]),
            ("benchmark", [b.id for b in self.benchmarks]),
        ):
            if len(keys) != len(set(keys)):
                raise ValueError(f"duplicate {label}")
        if sum(Decimal(c.demo_share) for c in self.complexity) != 1:
            raise ValueError("complexity shares must total 1")
        return self


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode) -> dict:
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node)
        if key in seen:
            raise ValueError(f"duplicate YAML key {key!r} at line {key_node.start_mark.line + 1}")
        seen.add(key)
    return loader.construct_mapping(node)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


def load_yaml(path: Path) -> object:
    # _UniqueKeyLoader subclasses SafeLoader, so no arbitrary objects are constructed.
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)  # noqa: S506


Colour = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]


class RoleProfile(_Model):
    label: Text
    service_line: Text
    level: Literal["SM", "M", "SA", "A"]


class PhaseProfile(_Model):
    id: Text
    name: Text
    colour: Colour
    light_text: bool = False


class RlProfile(_Model):
    """Presentation labels for the resource loading workbook. They never change effort or cost."""

    status: Literal["proposed", "confirmed"]
    confirmed_by_approval: Annotated[str, StringConstraints(pattern=r"^APR-[0-9]{3}$")] | None
    source: Text
    service_lines: tuple[Text, ...] = Field(min_length=1)
    governance_label: Text
    roles: dict[Text, RoleProfile]
    phases: tuple[PhaseProfile, ...] = Field(min_length=1)
    labels: dict[Text, Text]

    @model_validator(mode="after")
    def _consistency(self) -> "RlProfile":
        if (self.status == "confirmed") != (self.confirmed_by_approval is not None):
            raise ValueError("confirmed labels, and only those, name the confirming approval")
        if len({p.id for p in self.phases}) != len(self.phases):
            raise ValueError("duplicate phase id")
        for role, item in self.roles.items():
            if item.service_line not in self.service_lines:
                raise ValueError(f"{role}: unknown service line {item.service_line}")
        return self


REGISTRIES: dict[str, type[BaseModel]] = {
    "config/registry/github-repositories.yaml": RepositoryRegistry,
    "config/registry/presentation-sources.yaml": SourceRegistry,
    "config/registry/estimation-sources.yaml": SourceRegistry,
    "config/registry/approved-versions.yaml": VersionRegistry,
    "config/registry/illustrative-assumptions.yaml": Assumptions,
    "config/registry/synthetic-rl-profile.yaml": RlProfile,
    "config/workflows/routing.yaml": RoutingTable,
}


def load_registry(repo_root: Path, relative: str) -> BaseModel:
    return REGISTRIES[relative].model_validate(load_yaml(repo_root / relative))
