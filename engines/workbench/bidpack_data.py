"""One saved snapshot of an engagement, and the two views of it that outputs are built from.

The snapshot holds everything an output may repeat: scope, dates, quantities, decisions, staffing, costs, claims and
evidence. The *customer view* is an explicit allowlist: a field is in a customer output only if it is named here.
Internal rates, margins, contingency, idle cost, working notes and the hidden fixture content never are.
"""

import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal

from engines import pipeline
from engines.workbench import pack as packs
from engines.workbench.workspace import Workspace, now

CUSTOMER_VERDICTS = ("Verified", "Verified with conditions")


def money(value) -> str:
    return f"{Decimal(str(value)):,.2f}"


def long_date(value: date | str) -> str:
    d = date.fromisoformat(str(value)) if not isinstance(value, date) else value
    return f"{d.day} {d.strftime('%b %Y')}"


def label(text: str) -> str:
    return text.replace("-", " ").capitalize()


def content_hash(content: dict) -> str:
    body = {k: v for k, v in content.items() if k not in ("id", "sha256", "created_at")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def collect(ws: Workspace, bench) -> dict:
    """Everything the outputs need, read once from the engagement. Raises if there is no current estimate."""
    estimate = bench.estimate.latest()
    if not estimate or estimate.get("state") != "current":
        raise ValueError("there is no current estimate: run the estimate on the latest inputs before exporting")
    current = ws.store.load_current()
    manifest = ws.store.manifest()
    assumptions, _spec, inputs_hash = pipeline.load_inputs(ws.repo_root, ws.engagement_id)
    data = pipeline.load_estimate(ws.repo_root, ws.store)
    mobilisation = assumptions.calendar.mobilisation_date
    tasks = {t.spec.id: t.spec for t in data.work.tasks}
    weeks_of: dict[str, set[int]] = {}
    for position in data.schedule.positions:
        for (task, week), _ in position.work.items():
            weeks_of.setdefault(task, set()).add(week)
    work_packages = [
        {
            "id": tid,
            "description": tasks[tid].description,
            "phase": tasks[tid].phase,
            "role": tasks[tid].role,
            "quantity": tasks[tid].quantity,
            "deliverable": tasks[tid].deliverable,
            "acceptance": tasks[tid].acceptance,
            "first_week": min(w) + 1,
            "last_week": max(w) + 1,
            "start": (mobilisation + timedelta(weeks=min(w))).isoformat(),
            "end": (mobilisation + timedelta(weeks=max(w), days=4)).isoformat(),
            "hours": next((float(t.hours) for t in data.work.tasks if t.spec.id == tid), 0.0),
        }
        for tid, w in sorted(weeks_of.items(), key=lambda kv: (min(kv[1]), kv[0]))
    ]
    phases = []
    for wp in work_packages:
        phase = next((p for p in phases if p["id"] == wp["phase"]), None)
        if phase is None:
            phases.append(
                {
                    "id": wp["phase"],
                    "name": label(wp["phase"]),
                    "first_week": wp["first_week"],
                    "last_week": wp["last_week"],
                }
            )
        else:
            phase["first_week"] = min(phase["first_week"], wp["first_week"])
            phase["last_week"] = max(phase["last_week"], wp["last_week"])
    for p in phases:
        p["start"] = (mobilisation + timedelta(weeks=p["first_week"] - 1)).isoformat()
        p["end"] = (mobilisation + timedelta(weeks=p["last_week"] - 1, days=4)).isoformat()
    pack = packs.snapshot_pack(ws)
    decisions = []
    chosen = {d["point"]: d for d in bench.design.decisions() if d["state"] != "superseded"}
    for point in pack["decision_points"]:
        d = chosen.get(point["id"])
        if d:
            option = next(o for o in point["options"] if o["id"] == d["option"])
            decisions.append(
                {
                    "id": d["id"],
                    "point": point["title"],
                    "option": option["label"],
                    "summary": option["summary"],
                    "controls": list(option["controls"]),
                    "rationale": d["rationale"],
                    "state": d["state"],
                    "unpriced": bool(option["unpriced"]),
                }
            )
    scope = ws.read("scope.json", {})
    scope_areas = [
        {
            "id": a["id"],
            "name": a["name"],
            "included": scope.get(a["id"], {}).get("included", a["included"]),
            "reason": scope.get(a["id"], {}).get("reason", ""),
        }
        for a in pack["scope_areas"]
    ]
    requirements = [
        {
            "id": r.id,
            "text": r.verbatim,
            "location": r.location,
            "mandatory": r.mandatory,
            "status": r.status,
        }
        for r in current.requirements
    ]
    claims = [
        {
            "id": c["id"],
            "original": c["original_claim"],
            "locator": c["locator"],
            "verdict": c["verdict"],
            "conditions": c.get("conditions", ""),
            "correction": c["disposition"]["proposed_correction"],
            "reviewer_kind": c["disposition"]["reviewer_kind"],
            "attested": bool(c["disposition"].get("attested")),
            "applicability": c["applicability"],
            "evidence": [
                {k: e[k] for k in ("title", "url", "section", "retrieved_at", "extract", "fetched")}
                for e in c["evidence"]
                if e["fetched"]
            ],
            "affects": c["impact"],
        }
        for c in ws.read("claims.json", [])
    ]
    labour = estimate["labour"]
    content = {
        "created_at": now(),
        "engagement": {
            "id": ws.engagement_id,
            "title": current.engagement.title,
            "customer_label": current.engagement.customer_label,
        },
        "canonical": {"version": current.version, "sha256": manifest.current.sha256},
        "estimate": {
            "stem": pipeline.estimate_stem(data.version, inputs_hash),
            "inputs_sha256": inputs_hash,
            "solver_status": estimate["solver_status"],
            "metrics": estimate["metrics"],
            "weekly_headcount": estimate["weekly_headcount"],
            "scenarios": estimate["scenarios"],
        },
        "pack": {"id": pack["id"], "version": pack["version"]},
        "calendar": {
            "mobilisation": mobilisation.isoformat(),
            "target_end": assumptions.calendar.target_end_date.isoformat(),
            "paid_hours_per_day": str(assumptions.calendar.paid_hours_per_day),
        },
        "labour": labour,
        "policy": {
            "holiday": assumptions.policy.public_holidays,
            "leave": assumptions.policy.approved_leave,
            "rounding": assumptions.policy.rounding,
            "contingency_rate": str(assumptions.policy.contingency_rate),
            "target_gross_margin": str(assumptions.policy.target_gross_margin),
        },
        "rates": [
            {"role": r.role, "location": r.location, "cost": str(r.cost), "bill": str(r.bill)}
            for r in assumptions.day_rates
        ],
        "assumptions_status": f"{assumptions.id}, {assumptions.status}, {assumptions.confirmed_by_approval}",
        "excluded": list(assumptions.excluded),
        "scope_areas": scope_areas,
        "drivers": {
            k: {"value": v["value"], "unit": v["unit"], "source": v["source"]} for k, v in bench.design.drivers().items()
        },
        "requirements": requirements,
        "decisions": decisions,
        "unpriced": bench.design.unpriced(),
        "nfrs": pack["nfrs"],
        "gates": [
            {"id": g["id"], "name": g["name"], "approver": g["approver_role"], "exit": g["exit_criteria"]}
            for g in pack["gates"]
        ],
        "owners": ws.read("owners.json", {}),
        "phases": phases,
        "work_packages": work_packages,
        "positions": [
            {k: p[k] for k in ("position_id", "role", "first_week", "last_week", "committed_days", "paid_hours",
                               "productive_hours", "unused_hours", "cost", "work_packages")}
            for p in ws.read("estimate_index.json", {}).get("positions", [])
        ],
        "consumption": bench.estimate.lines(),
        "claims": claims,
        "guidance": [
            {"area": g["area"], "framework": g["framework"], "url": g["url"], "status": g["status"],
             "retrieved": g["retrieved"], "title": (g["evidence"] or {}).get("title", ""),
             "reviewer_kind": (g["evidence"] or {}).get("reviewer_kind", "")}
            for g in bench.design.guidance()
        ],
        "open_gaps": [g for g in bench.design.gaps()],
        "answered_questions": [
            {"question": q["question"], "answer": q.get("answer", "")}
            for q in ws.read("questions.json", [])
            if q["state"] == "answered"
        ],
    }  # fmt: skip
    return content


def customer_view(snap: dict) -> dict:
    """The allowlist. Nothing outside this dictionary can reach a customer-facing output."""
    sell = snap["labour"]["target_price"]
    claims = []
    for c in snap["claims"]:
        if c["verdict"] in CUSTOMER_VERDICTS:
            claims.append({**_claim_fields(c), "statement": c["correction"] or c["original"], "stated_as": "confirmed"})
        elif c["verdict"] == "Contradicted":
            claims.append({**_claim_fields(c), "statement": c["correction"], "stated_as": "corrected"})
    unsafe_wording = {c["original"] for c in snap["claims"] if c["verdict"] not in CUSTOMER_VERDICTS}
    to_confirm = [
        c["original"] for c in snap["claims"] if c["verdict"] in ("Unverified", "Needs customer confirmation")
    ]
    return {
        "engagement": {"title": snap["engagement"]["title"], "customer_label": snap["engagement"]["customer_label"]},
        "version": snap["canonical"]["version"],
        "calendar": {"mobilisation": snap["calendar"]["mobilisation"], "target_end": snap["calendar"]["target_end"]},
        "headline": {
            "weeks": snap["estimate"]["metrics"]["last_week"],
            "peak_team": snap["estimate"]["metrics"]["peak_concurrent_staffing"],
            "price": money(sell),
            "currency": snap["labour"]["currency"],
        },
        "scope_areas": [{k: a[k] for k in ("name", "included", "reason")} for a in snap["scope_areas"]],
        "drivers": {k: {"value": v["value"], "unit": v["unit"]} for k, v in snap["drivers"].items()},
        "requirements": [
            {k: r[k] for k in ("id", "text", "mandatory")}
            for r in snap["requirements"]
            if r["text"] not in unsafe_wording  # a Microsoft claim that failed review is not a customer requirement
        ],
        "decisions": [{k: d[k] for k in ("point", "option", "summary", "controls")} for d in snap["decisions"]],
        "gates": [{k: g[k] for k in ("id", "name", "approver", "exit")} for g in snap["gates"]],
        "phases": [{k: p[k] for k in ("name", "start", "end", "first_week", "last_week")} for p in snap["phases"]],
        "work_packages": [
            {
                k: w[k]
                for k in (
                    "id",
                    "description",
                    "phase",
                    "deliverable",
                    "acceptance",
                    "start",
                    "end",
                    "first_week",
                    "last_week",
                )
            }
            for w in snap["work_packages"]
        ],
        "roles": sorted({w["role"] for w in snap["work_packages"]}),
        "weekly_headcount": snap["estimate"]["weekly_headcount"],
        "consumption": [
            {k: c[k] for k in ("service", "region", "quantity", "unit", "usage_assumption", "billing_interval")}
            for c in snap["consumption"]
        ],
        "unpriced": [{"point": u["point"], "option": u["option"]} for u in snap["unpriced"]],
        "claims": claims,
        "to_confirm": to_confirm,
        "excluded": snap["excluded"],
        "owners": snap["owners"],
        "answered": snap["answered_questions"],
        "price_basis": "Fixed price for labour. Azure consumption is charged at cost and is shown separately.",
    }


def _claim_fields(c: dict) -> dict:
    return {
        "id": c["id"],
        "verdict": c["verdict"],
        "conditions": c["conditions"],
        "evidence": [{k: e[k] for k in ("title", "url", "section", "retrieved_at")} for e in c["evidence"]],
    }


def restricted(snap: dict) -> dict:
    """What must not appear in a customer output: internal figures and rates, and internal wording."""
    labour = snap["labour"]
    amounts = {money(labour[k]) for k in ("delivery_cost", "contingency", "cost_with_contingency", "target_margin")} | {
        money(snap["estimate"]["metrics"]["idle_cost"])
    }
    rates = {Decimal(r[k]).quantize(Decimal(1)) for r in snap["rates"] for k in ("cost", "bill")}
    positions_cost = {money(p["cost"]) for p in snap["positions"]}
    return {
        "amounts": amounts | positions_cost,
        "rates": {str(r) for r in rates},
        "words": ["contingency", "gross margin", "markup", "cost rate", "bill rate", "day rate", "delivery cost",
                  "idle cost", "supplier margin", "our margin"],
    }  # fmt: skip
