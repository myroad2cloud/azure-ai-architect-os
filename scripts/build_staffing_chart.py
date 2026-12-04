"""Draw site/staffing.svg from a saved estimate. Synthetic demo data only.

Usage: .venv/Scripts/python.exe scripts/build_staffing_chart.py [estimate.json] [out.svg]
Bands come from the accepted synthetic RL profile and are checked against registry/role-bands.yaml.
They are labels: nothing here changes effort, schedule or cost.
"""

# ruff: noqa: E501  (SVG markup lines)

import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engines.staffing.bands import demo_band, load_rules, validate_band  # noqa: E402

ESTIMATE = ROOT / "engagements/synthetic-demo/outputs/internal/estimate-v0002-e42df140.json"
OUT = ROOT / "site/staffing.svg"

# prefix in the position id -> (estimate role id, label used when no owner role is listed, colour)
ROLES = [
    ("PROJ", "project-manager", "Project manager", "#f2b84b"),
    ("AZUR", "azure-architect", "Azure architects", "#7c9cff"),
    ("TERR", "terraform-engineer", "Terraform engineers", "#b18cff"),
    ("INFR", "infrastructure-engineer", "Infrastructure engineers", "#4fd1c5"),
    ("APPL", "application-engineer", "Application engineers", "#f78fb3"),
    ("DATA", "database-engineer", "Database engineers", "#7ee08a"),
    ("MIGR", "migration-engineer", "Migration engineers", "#5ec8ff"),
    ("DELI", "delivery-director", "Delivery director", "#ffd479"),
    ("NETW", "network-architect", "Network architects", "#9fb4ff"),
    ("SECU", "security-architect", "Security architects", "#ff9e7a"),
    ("TEST", "test-engineer", "Test engineers", "#a5e66f"),
    ("TRAN", "transition-manager", "Transition manager", "#d9a7ff"),
    ("TECH", "technical-writer", "Technical writers", "#7fe0d2"),
]
WEEK, X0, PITCH, BAR, GAP, TOP = 20, 268, 16, 10, 14, 40


def build(estimate: Path = ESTIMATE) -> str:
    rules = load_rules()
    positions = json.loads(estimate.read_text(encoding="utf-8"))["schedule"]["positions"]
    weeks = len(positions[0]["weeks"])
    out, y = [], TOP
    total = 0
    problems = []
    for prefix, role_id, plain_label, colour in ROLES:
        rows = sorted(
            (p for p in positions if p["position_id"].startswith(prefix + "-") and sum(p["weeks"]) > 0),
            key=lambda p: p["position_id"],
        )
        if not rows:
            continue
        owner_role = rules.demo_roles.get(role_id)
        band = demo_band(role_id)
        label = f"{owner_role} ({len(rows)})" if owner_role else f"{plain_label} ({len(rows)})"
        group_top = y
        for row in rows:
            if owner_role:
                problems += validate_band(row["position_id"], owner_role, band, rules)
            first = row["weeks"].index(1)
            length = sum(row["weeks"])
            if "".join(map(str, row["weeks"])).strip("0") != "1" * length:
                raise ValueError(f"{row['position_id']} is not one continuous block")
            out.append(
                f'<rect x="{X0 + 1 + WEEK * first}" y="{y}" width="{WEEK * length - 2}" height="{BAR}" rx="4" fill="{colour}"/>'
            )
            out.append(
                f'<text x="{X0 - 12}" y="{y + 9}" font-size="12" font-weight="700" fill="#e7e9f7" text-anchor="end">{escape(band or "-")}</text>'
            )
            y += PITCH
            total += 1
        mid = (group_top + y - PITCH + BAR) / 2 + 4
        out.append(f'<text x="18" y="{mid}" font-size="13" fill="#e7e9f7">{escape(label)}</text>')
        y += GAP
    if problems:
        raise ValueError("; ".join(p.detail for p in problems))
    grid = []
    for i in range(weeks + 1):
        x = X0 + WEEK * i
        grid.append(f'<path d="M{x} 34V{y - GAP + 6}" stroke="#1f2750"/>')
        if i < weeks and i % 2 == 0:
            grid.append(f'<text x="{x + 10}" y="26" font-size="12" fill="#9aa3c7" text-anchor="middle">W{i + 1}</text>')
    width = X0 + WEEK * weeks + 24
    legend = "  |  ".join(f"{c} {n}" for c, n in rules.bands)
    height = y + 72
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-labelledby="t d" font-family="Segoe UI, system-ui, sans-serif">\n'
        f'<title id="t">Synthetic staffing plan by role and band, {weeks} weeks</title>\n'
        f'<desc id="d">One bar per position, with its band tag. {total} assigned positions in {len({r[0] for r in ROLES})} roles, each with one continuous block. Made-up demonstration data.</desc>\n'
        f'<rect width="{width}" height="{height}" fill="#0e1330"/>\n'
        f'<text x="{X0 - 12}" y="26" font-size="12" font-weight="700" fill="#9aa3c7" text-anchor="end">Band</text>\n'
    )
    foot = (
        f'<text x="18" y="{y + 8}" font-size="12" fill="#9aa3c7">Bands: {escape(legend)}.</text>\n'
        f'<text x="18" y="{y + 28}" font-size="12" fill="#9aa3c7">A dash means no band is listed for that role yet.</text>\n'
        f'<text x="18" y="{y + 48}" font-size="12" fill="#9aa3c7">Made-up data. Bands are labels and do not change cost. Plan found by the scheduler; not proven optimal and not commercially approved.</text></svg>\n'
    )
    return head + "\n".join(grid + out) + "\n" + foot


if __name__ == "__main__":
    estimate = Path(sys.argv[1]) if len(sys.argv) > 1 else ESTIMATE
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    target.write_text(build(estimate), encoding="utf-8", newline="\n")
    print(f"wrote {target}")
