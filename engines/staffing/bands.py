"""Employee bands: which bands a role may hold. A label only: it never changes effort, schedule or cost.

Synthetic demo data from registry/role-bands.yaml. A band can not be used to get around the split rule,
because that rule looks at role, tower and skills only.
"""

# ruff: noqa: E501  (user-facing messages)

from dataclasses import dataclass
from pathlib import Path

import yaml

REGISTRY = Path(__file__).resolve().parents[2] / "config" / "registry" / "role-bands.yaml"
RL_PROFILE = Path(__file__).resolve().parents[2] / "config" / "registry" / "synthetic-rl-profile.yaml"


@dataclass(frozen=True)
class BandRules:
    bands: tuple[tuple[str, str], ...]  # (code, name), junior to senior
    roles: dict[str, tuple[str, ...]]  # role -> allowed band codes
    demo_roles: dict[str, str]  # estimate role id -> owner role

    @property
    def codes(self) -> tuple[str, ...]:
        return tuple(code for code, _ in self.bands)


@dataclass(frozen=True)
class BandViolation:
    code: str
    position_id: str
    detail: str


def load_rules(path: Path = REGISTRY) -> BandRules:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    bands = tuple((b["code"], b["name"]) for b in data["bands"])
    codes = [c for c, _ in bands]
    if len(codes) != len(set(codes)):
        raise ValueError("duplicate band code")
    roles = {}
    for role, allowed in data["roles"].items():
        unknown = [a for a in allowed if a not in codes]
        if unknown:
            raise ValueError(f"role {role} lists unknown bands {unknown}")
        roles[role] = tuple(sorted(set(allowed), key=codes.index))
    demo = dict(data["demo_roles"])
    missing = [r for r in demo.values() if r not in roles]
    if missing:
        raise ValueError(f"demo roles map to unknown roles {missing}")
    return BandRules(bands, roles, demo)


def validate_band(position_id: str, role: str, band: str | None, rules: BandRules) -> list[BandViolation]:
    """A role in the table needs a band from its allowed list. A role that is not in the table is not checked."""
    if role not in rules.roles:
        return []
    allowed = rules.roles[role]
    names = dict(rules.bands)
    if band is None or band == "":
        return [
            BandViolation(
                "BAND_MISSING",
                position_id,
                f"Position {position_id}: role {role} needs a band (allowed: {', '.join(names[a] for a in allowed)}).",
            )
        ]
    if band not in rules.codes:
        return [BandViolation("BAND_UNKNOWN", position_id, f"Position {position_id}: {band} is not a known band.")]
    if band not in allowed:
        return [
            BandViolation(
                "BAND_NOT_ALLOWED",
                position_id,
                f"Position {position_id}: band {names[band]} is not allowed for role {role} (allowed: {', '.join(names[a] for a in allowed)}).",
            )
        ]
    return []


def demo_band(demo_role: str, profile: Path = RL_PROFILE) -> str | None:
    """The demo band of an estimate role is its level in the accepted synthetic RL profile (APR-012)."""
    roles = yaml.safe_load(profile.read_text(encoding="utf-8"))["roles"]
    entry = roles.get(demo_role)
    return None if entry is None else entry["level"]
