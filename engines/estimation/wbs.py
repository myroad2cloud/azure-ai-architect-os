"""Work breakdown: quantities and benchmarks in, hours per task out."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from engines.estimation.effort import adjusted_effort, base_effort, blended_complexity
from engines.validation.registry import Assumptions


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TaskSpec(_Model):
    id: str = Field(pattern=r"^WBS-[0-9]{3}$")
    phase: str
    tower: str
    project_code: str
    description: str
    role: str
    benchmark: str
    quantity: int = Field(ge=0)
    depends_on: tuple[str, ...]
    max_people: int = Field(ge=1)
    deliverable: str
    acceptance: str
    weekly_limit_unit: Literal["vm", "application", "database"] | None
    cutover: bool
    # Runs alongside the named tasks but may not finish before them (for example programme testing).
    finish_after: tuple[str, ...] = ()


class Retained(_Model):
    role: str
    count: int = Field(ge=1)


class WorkBreakdownSpec(_Model):
    engagement_id: str
    retained_roles: tuple[Retained, ...]
    position_pool: dict[str, int]
    tasks: tuple[TaskSpec, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _references(self) -> "WorkBreakdownSpec":
        ids = [t.id for t in self.tasks]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate task id")
        done: set[str] = set()
        pending = {t.id: set(t.depends_on) for t in self.tasks}
        for task_id, needs in pending.items():
            if needs - set(ids):
                raise ValueError(f"{task_id} depends on unknown tasks")
        for task in self.tasks:
            if set(task.finish_after) - set(ids) or task.id in task.finish_after:
                raise ValueError(f"{task.id} has an invalid finish_after reference")
        while pending:
            ready = [k for k, needs in pending.items() if needs <= done]
            if not ready:
                raise ValueError("task dependencies contain a cycle")
            done.update(ready)
            for k in ready:
                del pending[k]
        for role in [t.role for t in self.tasks] + [r.role for r in self.retained_roles]:
            if self.position_pool.get(role, 0) < 1:
                raise ValueError(f"no candidate positions for role {role}")
        for retained in self.retained_roles:
            if retained.count > self.position_pool[retained.role]:
                raise ValueError(f"more retained positions than candidates for {retained.role}")
        return self


@dataclass(frozen=True)
class Task:
    spec: TaskSpec
    hours: Decimal
    weekly_limit_hours: Decimal | None


@dataclass(frozen=True)
class WorkBreakdown:
    spec: WorkBreakdownSpec
    tasks: tuple[Task, ...]

    @property
    def total_hours(self) -> Decimal:
        return sum((t.hours for t in self.tasks), Decimal(0))


def build_work_breakdown(
    spec: WorkBreakdownSpec, assumptions: Assumptions, quantity_factor: Decimal = Decimal(1)
) -> WorkBreakdown:
    """Complexity is applied once, here, and only where the benchmark says it applies."""
    if assumptions.status != "confirmed":
        raise ValueError("assumptions are not confirmed; nothing may be calculated from them")
    benchmarks = {b.id: b for b in assumptions.benchmarks}
    blend = blended_complexity((Decimal(c.demo_share), Decimal(c.factor)) for c in assumptions.complexity)
    tasks = []
    for item in spec.tasks:
        if item.benchmark not in benchmarks:
            raise ValueError(f"{item.id} uses unknown benchmark {item.benchmark}")
        benchmark = benchmarks[item.benchmark]
        quantity = item.quantity
        if benchmark.unit != "package":  # scope changes scale countable units only
            quantity = int((quantity * quantity_factor).to_integral_value(rounding=ROUND_HALF_UP))
        factor = blend if benchmark.complexity_applies else Decimal(1)
        hours_per_unit = adjusted_effort(Decimal(benchmark.hours), factor)
        limit = None
        if item.weekly_limit_unit:
            limit = assumptions.weekly_concurrency_limits[item.weekly_limit_unit] * hours_per_unit
        scoped = item.model_copy(update={"quantity": quantity})
        tasks.append(Task(scoped, base_effort(quantity, hours_per_unit), limit))
    return WorkBreakdown(spec, tuple(tasks))
