"""Estimate stage: validate inputs, run the existing engines, check the result independently, keep the evidence.

The scheduler, validator and pricing are the existing deterministic engines in engines.pipeline. This module adds the
before/after hooks, background runs, a failure path that keeps earlier estimates, an index linking cost lines to work
packages, and manual consumption and third-party lines (unpriced scope stays visible).
"""

import json
import re
import shutil
import threading
import traceback
from decimal import Decimal, InvalidOperation
from pathlib import Path

from engines import pipeline
from engines.scheduling import SolverSettings, validate_schedule
from engines.storage.jsonio import parse_strict
from engines.workbench.hooks import HookBlocked, Hooks
from engines.workbench.workspace import Workspace, now

_LOCKS: dict[str, threading.Lock] = {}
INTERVALS = ("one-off", "monthly", "annual")
LINE_KINDS = ("consumption", "third-party")


def default_hooks(hooks: Hooks) -> Hooks:
    def check_inputs(ctx: dict) -> None:
        ws: Workspace = ctx["workspace"]
        problems = precheck(ws)
        if problems:
            raise HookBlocked("; ".join(problems))

    def check_result(ctx: dict) -> None:
        ws: Workspace = ctx["workspace"]
        data = pipeline.load_estimate(ws.repo_root, ws.store)  # re-validates the stored schedule independently
        violations, _ = validate_schedule(data.problem, data.schedule)
        if violations:
            raise HookBlocked(f"the independent validator rejected the schedule: {violations[:3]}")
        costs = sum(Decimal(str(p.cost)) for p in data.summary.positions)
        if costs != Decimal(str(data.summary.delivery_cost)):
            raise HookBlocked("position costs do not add up to the delivery cost")

    def flag_edit(ctx: dict) -> None:
        ws: Workspace = ctx["workspace"]
        what = ctx["what"]
        if what != "claim verdict":  # a claim verdict changes the documents, not the schedule or the price
            ws.flag("estimate", what, f"{what} changed after the last estimate: run the estimate again")
        ws.flag("review", what, f"{what} changed: review decisions, assumptions and any earlier approval")

    hooks.on("before_estimate", "inputs-complete", check_inputs)
    hooks.on("after_estimate", "independent-validator", check_result)
    hooks.on("on_material_edit", "flag-affected", flag_edit)
    return hooks


def precheck(ws: Workspace) -> list[str]:
    """Actionable reasons the estimate cannot run. An empty list means the inputs are complete."""
    problems = []
    try:
        ws.store.load_current()
    except Exception:
        return ["the engagement has no canonical version yet"]
    try:
        assumptions, spec, _ = pipeline.load_inputs(ws.repo_root, ws.engagement_id)
    except Exception as error:
        return [f"the pack snapshot is not valid: {type(error).__name__}"]
    if assumptions.status != "confirmed":
        problems.append("the commercial assumptions are not confirmed; a person must confirm them (APR reference)")
    rates = {r.role for r in assumptions.day_rates}
    missing = sorted({t.role for t in spec.tasks} - rates)
    if missing:
        problems.append(f"no day rate for: {', '.join(missing)}")
    if assumptions.calendar.target_end_date <= assumptions.calendar.mobilisation_date:
        problems.append("the target end date is not after the mobilisation date")
    if assumptions.calendar.mobilisation_date.weekday() != 0:
        problems.append("the mobilisation date must be a Monday")
    return problems


def changed_input(note: str) -> str:
    """The first sentence of a scenario note. A full stop inside a number ("factor 0.70") does not end it."""
    return re.split(r"\.(?:\s|$)", note, maxsplit=1)[0]


class EstimateService:
    def __init__(self, ws: Workspace, hooks: Hooks) -> None:
        self.ws, self.hooks = ws, default_hooks(hooks)

    # ----- running -----
    def run(self, time_limit: float = 60.0, scenarios: bool = True) -> dict:
        lock = _LOCKS.setdefault(self.ws.engagement_id, threading.Lock())
        if not lock.acquire(blocking=False):
            return {"state": "failed", "error": "an estimate is already running for this engagement"}
        job = {
            "id": self.ws.next_id("JOB", [p.stem for p in self.ws.path("jobs").glob("JOB-*.json")]),
            "kind": "estimate",
            "state": "running",
            "started_at": now(),
            "time_limit": time_limit,
            "scenarios": scenarios,
        }
        self.ws.path("jobs").mkdir(parents=True, exist_ok=True)
        self._save(job)
        try:
            self.hooks.fire("before_estimate", {"workspace": self.ws})
            current = self.ws.store.load_current()
            if current.commercial is None:
                assumptions, _, _ = pipeline.load_inputs(self.ws.repo_root, self.ws.engagement_id)
                pipeline.prepare(self.ws.store, assumptions)
                self.hooks.fire("on_material_edit", {"workspace": self.ws, "what": "commercial inputs"})
            settings = SolverSettings(deterministic_time_per_stage=time_limit, wall_time_per_stage=time_limit * 1.5)
            result = pipeline.estimate(self.ws.repo_root, self.ws.store, settings, scenarios=scenarios)
            self.hooks.fire("after_estimate", {"workspace": self.ws})
            self.ws.clear_flags("estimate")
            index = self._index(result["data"])
            job.update({"state": "done", "finished_at": now(), "estimate": index["stem"]})
        except HookBlocked as blocked:
            job.update({"state": "failed", "finished_at": now(), "error": str(blocked)})
        except Exception as error:
            self._quarantine_partial()
            job.update(
                {"state": "failed", "finished_at": now(), "error": f"{type(error).__name__}: {str(error)[:300]}"}
            )
            self.ws.audit(
                "estimate_failed", error=type(error).__name__, trace=traceback.format_exc()[-300:].count("\n")
            )
        finally:
            lock.release()
        self._save(job)
        self.ws.audit("estimate_run", job=job["id"], state=job["state"])
        return job

    def start(self, time_limit: float = 60.0, scenarios: bool = True) -> dict:
        """Run in the background and return the job record straight away."""
        job_id = (
            self.ws.next_id("JOB", [p.stem for p in self.ws.path("jobs").glob("JOB-*.json")])
            if self.ws.path("jobs").exists()
            else "JOB-001"
        )
        thread = threading.Thread(target=self.run, args=(time_limit, scenarios), daemon=True, name=f"estimate-{job_id}")
        thread.start()
        return {"state": "starting", "message": "estimate started; poll the job list"}

    def _save(self, job: dict) -> None:
        self.ws.write(f"jobs/{job['id']}.json", job)

    def jobs(self) -> list[dict]:
        folder = self.ws.path("jobs")
        return [parse_strict(p.read_bytes()) for p in sorted(folder.glob("JOB-*.json"))] if folder.exists() else []

    def _quarantine_partial(self) -> None:
        """Move any half-written output (a workbook without its record) aside; never delete and never overwrite."""
        out = self.ws.store.resolve("outputs/internal")
        for book in out.glob("estimate-v*.xlsx"):
            if book.name.endswith(".calculated.xlsx") or (out / f"{book.stem}.json").exists():
                continue
            failed = out / "failed"
            failed.mkdir(exist_ok=True)
            shutil.move(str(book), str(failed / f"{book.stem}-{now().replace(':', '')}.xlsx"))

    # ----- reading -----
    def _index(self, data) -> dict:
        wbs_of: dict[str, dict] = {}
        for p in data.schedule.positions:
            hours: dict[str, float] = {}
            for (task, _week), units in p.work.items():
                hours[task] = hours.get(task, 0.0) + units / 10
            wbs_of[p.position_id] = hours
        positions = []
        for line in data.summary.positions:
            hours = wbs_of.get(line.position_id, {})
            positions.append(
                {
                    "position_id": line.position_id,
                    "role": line.role,
                    "first_week": line.first_week + 1,
                    "last_week": line.last_week + 1,
                    "committed_days": line.committed_days,
                    "paid_hours": str(line.paid_hours),
                    "productive_hours": str(line.productive_hours),
                    "assigned_hours": str(line.assigned_hours),
                    "unused_hours": str(line.unused_hours),
                    "cost_rate": str(line.cost_rate),
                    "bill_rate": str(line.bill_rate),
                    "cost": str(line.cost),
                    "work_packages": sorted(hours),
                    "hours_by_work_package": {k: round(v, 1) for k, v in hours.items()},
                }
            )
        assumptions, _, inputs_hash = pipeline.load_inputs(self.ws.repo_root, self.ws.engagement_id)
        stem = pipeline.estimate_stem(data.version, inputs_hash)
        index = {
            "stem": stem,
            "canonical_version": data.version,
            "inputs_sha256": inputs_hash,
            "created_at": now(),
            "rate_source": f"{assumptions.id}, status {assumptions.status}, "
            f"confirmed by {assumptions.confirmed_by_approval}; "
            f"{data.commercial.source}",
            "positions": positions,
        }
        self.ws.write("estimate_index.json", index)
        return index

    def latest(self) -> dict | None:
        """The current estimate, its metrics and its scenarios. Stale when inputs or canonical content changed."""
        try:
            data = pipeline.load_estimate(self.ws.repo_root, self.ws.store)
        except pipeline.PipelineError as error:
            return {"state": "stale" if "stale" in str(error) else "none", "message": str(error)}
        assumptions, _, inputs_hash = pipeline.load_inputs(self.ws.repo_root, self.ws.engagement_id)
        record = parse_strict(
            self.ws.store.resolve(
                f"outputs/internal/{pipeline.estimate_stem(data.version, inputs_hash)}.json"
            ).read_bytes()
        )
        s, report = data.summary, data.schedule.report
        per_day = Decimal(str(assumptions.calendar.paid_hours_per_day))
        efforts = [
            {
                "id": t.spec.id,
                "description": t.spec.description,
                "role": t.spec.role,
                "quantity": t.spec.quantity,
                "hours": float(t.hours),
            }
            for t in data.work.tasks
        ]
        return {
            "state": "current",
            "canonical_version": data.version,
            "inputs_sha256": inputs_hash,
            "solver_status": data.schedule.status,
            "run": {k: v for k, v in report.items() if k != "stages"},
            "stages": report.get("stages", []),
            "proof": report.get("proof"),
            "metrics": {
                "total_positions": s.unique_positions,
                "peak_concurrent_staffing": s.peak_headcount,
                "committed_days": s.committed_days,
                "paid_hours": str(Decimal(s.committed_days) * per_day),
                "productive_hours": str(s.productive_hours),
                "assigned_hours": str(s.assigned_hours),
                "paid_idle_hours": str(s.unused_hours),
                "idle_cost": str(s.idle_cost),
                "holiday_treatment": assumptions.policy.public_holidays,
                "leave_treatment": assumptions.policy.approved_leave,
                "last_week": s.last_week + 1,
            },
            "labour": {
                "delivery_cost": str(s.delivery_cost),
                "contingency": str(s.contingency),
                "cost_with_contingency": str(s.total_cost),
                "target_price": str(s.target_price),
                "target_margin": str(s.target_price_margin),
                "currency": "USD",
                "price_basis": "target gross margin on cost with contingency (margin on price, not markup)",
                "rounding": assumptions.policy.rounding,
                "rate_source": f"{assumptions.id}, confirmed by {assumptions.confirmed_by_approval}",
            },
            "effort": efforts,
            "weekly_headcount": list(s.weekly_headcount),
            "scenarios": [
                {
                    "scenario": r["scenario"],
                    "status": r["status"],
                    "method": r.get("method", "not recorded (older estimate)"),
                    "changed_input": changed_input(r["note"]),
                    "gap": r.get("gap"),
                    "total_cost": r.get("total_cost"),
                    "run": r.get("run"),
                }
                for r in record["scenarios"]
            ],
            "unverified": record["unverified"][:5],
        }

    # ----- consumption and third-party lines -----
    def lines(self) -> list[dict]:
        return self.ws.read("consumption.json", [])

    def add_line(self, line: dict) -> dict:
        kind = line.get("kind", "consumption")
        if kind not in LINE_KINDS:
            raise ValueError("kind must be consumption or third-party")
        if line.get("billing_interval") not in INTERVALS:
            raise ValueError(f"billing interval must be one of {INTERVALS}")
        for field in ("service", "region", "sku_or_meter", "unit", "usage_assumption"):
            if not str(line.get(field, "")).strip():
                raise ValueError(f"{field} is required")
        try:
            quantity = Decimal(str(line["quantity"]))
            if quantity <= 0:
                raise ValueError("quantity must be above zero")
        except (InvalidOperation, KeyError) as error:
            raise ValueError("quantity must be a number") from error
        rate = line.get("rate")
        if rate not in (None, ""):
            try:
                if Decimal(str(rate)) < 0:
                    raise ValueError("rate cannot be negative")
            except InvalidOperation as error:
                raise ValueError("rate must be a number") from error
            if not str(line.get("rate_source", "")).strip() or not str(line.get("rate_date", "")).strip():
                raise ValueError("a priced line needs its rate source and the rate date")
        lines = self.lines()
        record = {
            "id": self.ws.next_id("CON", [x["id"] for x in lines]),
            "kind": kind,
            "service": line["service"].strip(),
            "region": line["region"].strip(),
            "sku_or_meter": line["sku_or_meter"].strip(),
            "quantity": str(quantity),
            "unit": line["unit"].strip(),
            "usage_assumption": line["usage_assumption"].strip(),
            "billing_interval": line["billing_interval"],
            "rate": None if rate in (None, "") else str(Decimal(str(rate))),
            "rate_source": str(line.get("rate_source", "")).strip(),
            "rate_date": str(line.get("rate_date", "")).strip(),
            "currency": "USD",
            "added_at": now(),
        }
        lines.append(record)
        self.ws.write("consumption.json", lines)
        self.ws.audit("consumption_line_added", line=record["id"], priced=record["rate"] is not None)
        self.hooks.fire("on_material_edit", {"workspace": self.ws, "what": "consumption"})
        return record

    def commercial_summary(self) -> dict:
        """Labour, consumption, third-party, contingency and sell price kept apart. Unpriced scope stays listed."""
        latest = self.latest()
        totals: dict[str, dict[str, Decimal]] = {k: {i: Decimal(0) for i in INTERVALS} for k in LINE_KINDS}
        unpriced = []
        for line in self.lines():
            if line["rate"] is None:
                unpriced.append(
                    {
                        "id": line["id"],
                        "service": line["service"],
                        "sku_or_meter": line["sku_or_meter"],
                        "region": line["region"],
                    }
                )
                continue
            totals[line["kind"]][line["billing_interval"]] += (
                Decimal(line["quantity"]) * Decimal(line["rate"])
            ).quantize(Decimal("0.01"))
        labour = latest.get("labour") if latest and latest.get("state") == "current" else None
        return {
            "currency": "USD",
            "labour": labour,
            "consumption": {k: str(v) for k, v in totals["consumption"].items()},
            "third_party": {k: str(v) for k, v in totals["third-party"].items()},
            "unpriced_lines": unpriced,
            "note": "Consumption and third-party totals are per billing interval and are not added to labour or "
            "the sell price: "
            "no term, discount or margin has been set for them.",
            "estimate_state": latest["state"] if latest else "none",
        }


def to_json(value) -> str:
    return json.dumps(value, indent=2, default=str)


__all__ = ["EstimateService", "Path", "precheck"]
