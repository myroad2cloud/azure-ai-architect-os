"""Mandatory scenario 19: workbook generation, controlled import and stale handling, end to end."""

import json
import shutil
from pathlib import Path

import pytest
import yaml
from openpyxl import load_workbook

from engines import pipeline
from engines.excel import ImportRejected
from engines.model import Approval, CanonicalVersion
from engines.scheduling import SolverSettings
from engines.storage import EngagementStore, approval_is_current

REPO = Path(__file__).resolve().parents[2]
SETTINGS = SolverSettings(deterministic_time_per_stage=10, wall_time_per_stage=20)
ID = "test-client-a"
NOW = "2026-12-01T00:00:00Z"


def task(number, role, benchmark, quantity, depends_on):
    return {
        "id": f"WBS-{number:03d}",
        "phase": "migration" if depends_on else "landing-zone",
        "tower": "t",
        "project_code": "T-1",
        "description": "test",
        "role": role,
        "benchmark": benchmark,
        "quantity": quantity,
        "depends_on": depends_on,
        "max_people": 2,
        "deliverable": "d",
        "acceptance": "a",
        "weekly_limit_unit": "vm" if depends_on else None,
        "cutover": bool(depends_on),
    }


@pytest.fixture
def workspace(tmp_path):
    (tmp_path / "config" / "registry").mkdir(parents=True)
    shutil.copy(REPO / pipeline.ASSUMPTIONS, tmp_path / pipeline.ASSUMPTIONS)
    spec = {
        "engagement_id": ID,
        "retained_roles": [{"role": "project-manager", "count": 1}],
        "position_pool": {"project-manager": 1, "terraform-engineer": 2, "migration-engineer": 2},
        "tasks": [
            task(1, "terraform-engineer", "BM-001", 60, []),
            task(2, "migration-engineer", "BM-002", 20, ["WBS-001"]),
        ],
    }
    (tmp_path / pipeline.WBS).write_text(yaml.safe_dump(spec), encoding="utf-8")
    store = EngagementStore(tmp_path / "engagements", ID)
    (tmp_path / "engagements").mkdir()
    store.initialise()
    store.commit(
        CanonicalVersion.model_validate_json(
            json.dumps(
                {
                    "schema_version": "0.1.0",
                    "version": 1,
                    "parent_sha256": None,
                    "created_at": NOW,
                    "change_reason": "t",
                    "engagement": {
                        "id": ID,
                        "title": "t",
                        "customer_label": "fictional",
                        "classification": "internal",
                        "data_origin": "synthetic",
                    },
                }
            )
        )
    )
    assumptions, _, _ = pipeline.load_inputs(tmp_path, ID)
    assert pipeline.prepare(store, assumptions) == 2
    result = pipeline.estimate(tmp_path, store, SETTINGS, scenarios=False)
    return tmp_path, store, result


def edit(source: Path, target: Path, sheet: str, cell: str, value) -> Path:
    book = load_workbook(source)
    book[sheet][cell] = value
    book.save(target)
    return target


def test_workbook_and_artifact_record(workspace):
    _, _, result = workspace
    book = load_workbook(result["workbook"])
    assert book.sheetnames == [
        "ReadMe",
        "Summary",
        "Inputs",
        "WBS",
        "Loading",
        "Weekly",
        "Pricing",
        "Scenarios",
        "Validation",
        "Meta",
    ]
    assert book["Loading"]["D5"].value.startswith("=IF(COUNT(") and "_xlfn.XMATCH" in book["Loading"]["D5"].value
    assert book["Pricing"]["B2"].value.startswith("=SUM(")
    assert all(sheet.sheet_state == "visible" for sheet in book.worksheets)
    record = result["workbook"].with_suffix(".artifact.json")
    artifact = json.loads(record.read_text(encoding="utf-8"))
    assert (artifact["audience"], artifact["canonical_version"]) == ("internal", 2)


def test_estimate_writes_only_inside_the_ignored_output_folder(workspace):
    # Regression: an artifact record outside outputs/ was committed and blocked estimates in a fresh clone.
    _, store, _ = workspace
    written = {p.relative_to(store.root).as_posix() for p in store.root.rglob("*") if p.is_file()}
    outside = {n for n in written if not n.startswith(("outputs/internal/", "canonical/", "inputs/"))}
    assert outside == {"manifest.json"}


def test_existing_estimate_not_overwritten(workspace):
    repo, store, _ = workspace
    with pytest.raises(pipeline.PipelineError, match="already exists"):
        pipeline.estimate(repo, store, SETTINGS, scenarios=False)


def test_unchanged_workbook_imports_nothing(workspace, tmp_path):
    repo, store, result = workspace
    copy = edit(result["workbook"], tmp_path / "same.xlsx", "Inputs", "B3", 0.1)  # B3 is contingency, unchanged
    assert pipeline.import_workbook(repo, store, copy) is None
    assert store.manifest().current.version == 2


def test_valid_change_creates_new_version_and_stales_approval(workspace, tmp_path):  # scenario 19
    repo, store, result = workspace
    before = store.manifest()
    approval = Approval.model_validate_json(
        json.dumps(
            {
                "id": "APV-001",
                "engagement_id": ID,
                "approval_type": "commercial",
                "decision": "approved",
                "approver": "test",
                "scope": "fixture",
                "canonical_version": 2,
                "content_sha256": before.current.sha256,
                "decided_at": NOW,
                "evidence": "fixture",
            }
        )
    )
    assert approval_is_current(approval, before)
    old_cost = result["data"].commercial.rates[1].cost
    edited = edit(result["workbook"], tmp_path / "edited.xlsx", "Inputs", "B9", 1234.5)

    assert pipeline.import_workbook(repo, store, edited) == 3

    current = store.load_current()
    assert current.commercial.rates[1].cost == "1234.5" != old_cost
    assert store.resolve("canonical/v0002.json").exists()
    assert not approval_is_current(approval, store.manifest())
    with pytest.raises(pipeline.PipelineError, match="no estimate"):
        pipeline.load_estimate(repo, store)
    # The old workbook cannot be applied again: its base version is no longer current.
    with pytest.raises(pipeline.PipelineError):
        pipeline.import_workbook(repo, store, edited)


@pytest.mark.parametrize(
    ("sheet", "cell", "value", "message"),
    [
        ("Pricing", "B2", "=1", "protected"),
        ("Pricing", "B2", 5, "protected"),
        ("Loading", "P5", 0.5, "protected"),
        ("Inputs", "A8", "other-role", "protected"),
        ("Inputs", "H1", 1, "protected"),
        ("Meta", "B2", 1, "stale or foreign"),
        ("Meta", "B1", "test-client-b", "stale or foreign"),
        ("Inputs", "B8", -1, "non-negative"),
        ("Inputs", "B8", "900", "must be a number"),
        ("Inputs", "B8", None, "must be a number"),
        ("Inputs", "B8", "=1+1", "must be a number"),
        ("Inputs", "B8", 1.005, "decimal places"),
        ("Inputs", "B4", 1, "invalid input values"),
    ],
)
def test_unsafe_workbook_rejected(workspace, tmp_path, sheet, cell, value, message):
    repo, store, result = workspace
    edited = edit(result["workbook"], tmp_path / "bad.xlsx", sheet, cell, value)
    with pytest.raises(ImportRejected, match=message):
        pipeline.import_workbook(repo, store, edited)
    assert store.manifest().current.version == 2


def test_not_a_workbook_rejected(workspace, tmp_path):
    repo, store, _ = workspace
    path = tmp_path / "x.xlsx"
    path.write_bytes(b"not a zip")
    with pytest.raises(ImportRejected, match="not a readable"):
        pipeline.import_workbook(repo, store, path)


def test_changed_assumptions_make_estimate_stale(workspace):
    repo, store, _ = workspace
    path = repo / pipeline.ASSUMPTIONS
    path.write_text(path.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    with pytest.raises(pipeline.PipelineError, match="stale"):
        pipeline.load_estimate(repo, store)


def test_changed_inputs_give_a_second_estimate_without_overwriting(workspace):
    repo, store, first = workspace
    before = first["workbook"].read_bytes()
    path = repo / pipeline.ASSUMPTIONS
    path.write_text(path.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    second = pipeline.estimate(repo, store, SETTINGS, scenarios=False)
    assert second["workbook"] != first["workbook"]
    assert first["workbook"].read_bytes() == before
    assert pipeline.load_estimate(repo, store).inputs_sha256 == second["data"].inputs_sha256


def test_resource_loading_workbook(workspace):
    repo, store, _ = workspace
    shutil.copy(REPO / pipeline.RL_PROFILE, repo / pipeline.RL_PROFILE)
    result = pipeline.resource_loading(repo, store)
    book = load_workbook(result["workbook"])
    assert book.sheetnames == ["RL", "Scope & Assumptions", "Checks", "Meta"]
    sheet = book["RL"]
    layout = result["layout"]
    ids = [sheet.cell(row=r, column=1).value for r in range(layout["first_resource"], layout["last_resource"] + 1)]
    assert len(ids) == len(set(ids)) and all(ids)
    # Allocation cells hold only 1 or nothing, and each position is one continuous block.
    for r in range(layout["first_resource"], layout["last_resource"] + 1):
        flags = [1 if sheet.cell(row=r, column=6 + w).value == 1 else 0 for w in range(layout["weeks"])]
        assert set(flags) <= {0, 1} and "".join(map(str, flags)).strip("0").count("0") == 0
    assert sheet.cell(row=layout["total_row"], column=6).value.startswith("=SUM(")
    text = " ".join(str(c.value) for row in book["Scope & Assumptions"].iter_rows() for c in row if c.value)
    assert "Effort only" in text and "USD" not in text and "Rates" not in text.split("C01")[0]
    with pytest.raises(pipeline.PipelineError, match="already exists"):
        pipeline.resource_loading(repo, store)


def test_solution_deck_matches_the_estimate(workspace):
    from pptx import Presentation

    repo, store, result = workspace
    shutil.copy(REPO / pipeline.RL_PROFILE, repo / pipeline.RL_PROFILE)
    made = pipeline.solution_deck(repo, store)
    deck = Presentation(str(made["deck"]))
    assert len(deck.slides) == made["slides"] >= 18
    assert all(slide.shapes.title is not None and slide.shapes.title.text_frame.text.strip() for slide in deck.slides)
    assert {layout.name for layout in deck.slide_layouts} >= {"Cover", "Divider", "Content", "Dark content"}
    from engines.deck.checks import check_all

    assert check_all(made["deck"]) == []
    texts = []
    for slide in deck.slides:
        assert slide.notes_slide.notes_text_frame.text.count("Source:") == 1
        for shape in slide.shapes:
            if shape.has_text_frame:
                texts.append(shape.text_frame.text)
            if shape.has_table:
                texts.extend(cell.text for row in shape.table.rows for cell in row.cells)
    text = " ".join(texts)
    data = result["data"]
    weeks = sum(sum(s.weeks) for s in data.schedule.positions)
    assert f"{weeks} allocated person-weeks" in text
    assert "USD" not in text and "$" not in text  # effort only
    with pytest.raises(pipeline.PipelineError, match="already exists"):
        pipeline.solution_deck(repo, store)
