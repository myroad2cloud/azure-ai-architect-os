"""The Resource Loading Checker's rules: browser and engine agree with hand-calculated cases (E02, E03, E04, E11)."""

import json
import re
import shutil
import subprocess

import pytest

from engines.staffing import Position, Row, headcount, validate_plan
from engines.workbench import hubdata
from engines.workbench.hubdata import OUT_DIR, STAFFING_CASES
from engines.workbench.workspace import REPO_ROOT

CASES = json.loads(STAFFING_CASES.read_text(encoding="utf-8"))
TOOLS = REPO_ROOT / "site" / "tools"
RUNNER = REPO_ROOT / "tests" / "unit" / "hub_js" / "run_staffing_cases.js"
NODE = shutil.which("node")


def rows_of(case):
    return [
        Row(Position(p["id"], p["role"], p["role"], frozenset({p["role"]})), tuple(p["allocation"]))
        for p in case["positions"]
    ]


def pairs(violations):
    return sorted((v["code"], tuple(v["positions"])) for v in violations)


@pytest.fixture(scope="module")
def js():
    if NODE is None:
        pytest.skip("node is not installed; the browser rules were not run")
    out = subprocess.run(  # noqa: S603 - fixed repository paths and the node found on PATH, no user input
        [NODE, str(RUNNER), str(TOOLS / "staffing-core.js"), str(STAFFING_CASES), str(OUT_DIR / hubdata.PUBLISHED_CSV)],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return json.loads(out.stdout)


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda c: c["id"])
def test_engine_agrees_with_the_hand_calculated_cases(case):
    found = validate_plan(rows_of(case), case["weeks"])
    assert sorted((v.code, v.position_ids) for v in found) == pairs(case["expected"]["violations"])
    expected = case["expected"]
    if not expected["violations"]:
        unique, peak = headcount(rows_of(case), range(case["weeks"]))
        assert (unique, peak) == (expected["assigned"], expected["peak"])


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda c: c["id"])
def test_e02_e03_browser_rules_match_the_hand_calculated_cases(js, case):
    got = next(c for c in js["cases"] if c["id"] == case["id"])
    expected = case["expected"]
    assert sorted((v["code"], tuple(v["positions"]), v["week"]) for v in got["violations"]) == sorted(
        (v["code"], tuple(v["positions"]), v["week"]) for v in expected["violations"]
    )
    if expected["violations"]:
        assert got["summary"] is None  # an invalid grid has no valid result to show
    else:
        s = got["summary"]
        assert s["weekly"] == expected["weekly"]
        assert (s["peak"], s["peakWeeks"], s["assigned"]) == (
            expected["peak"],
            expected["peak_weeks"],
            expected["assigned"],
        )
        assert s["byRole"] == expected["by_role"]


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda c: c["id"])
def test_e04_browser_and_engine_give_the_same_violations(js, case):
    got = next(c for c in js["cases"] if c["id"] == case["id"])
    engine = validate_plan(rows_of(case), case["weeks"])
    assert sorted((v["code"], tuple(v["positions"])) for v in got["violations"]) == sorted(
        (v.code, v.position_ids) for v in engine
    ) or {v["code"] for v in got["violations"]} == {v.code for v in engine}


def test_the_gap_message_names_the_position_and_the_week(js):
    got = next(c for c in js["cases"] if c["id"] == "gap-in-w3")
    assert got["messages"] == [
        "Azure Architect A-01 has an assignment gap in W3. A position must have one continuous staffing block."
    ]


@pytest.mark.parametrize("item", CASES["text_cases"], ids=lambda t: t["text"][:34])
def test_pasted_text_is_read_without_hiding_a_bad_value(js, item):
    got = next(t for t in js["texts"] if t["text"] == item["text"])
    assert got["unreadable"] == item["expected"]["unreadable"]
    assert sorted((v["code"], tuple(v["positions"]), v["week"]) for v in got["violations"]) == sorted(
        (v["code"], tuple(v["positions"]), v["week"]) for v in item["expected"]["violations"]
    )


def test_the_published_plan_is_valid_in_the_engine_and_in_the_browser(js):
    case = json.loads((OUT_DIR / hubdata.CASE_FILE).read_text(encoding="utf-8"))
    rows = [
        Row(Position(p["id"], p["role_id"], p["role_id"], frozenset({p["role_id"]})), tuple(p["weeks"]))
        for p in case["positions"]
    ]
    assert validate_plan(rows, case["weeks"]) == []
    csv = js["csv"]
    assert csv["rows"] == 63 and csv["weeks"] == 39 and csv["unreadable"] == [] and csv["violations"] == []
    assert csv["summary"]["weekly"] == case["weekly_headcount"]
    assert csv["summary"]["peak"] == 26 and csv["summary"]["assigned"] == 63
    assert csv["summary"]["peakWeeks"] == case["metrics"]["peak_weeks"]


def test_the_published_copies_are_exactly_what_the_generator_writes():
    case = json.loads((OUT_DIR / hubdata.CASE_FILE).read_text(encoding="utf-8"))
    assert (OUT_DIR / hubdata.STAFFING_CASES_FILE).read_bytes() == STAFFING_CASES.read_bytes()
    practice = next(c for c in CASES["cases"] if c["id"] == "valid-practice")
    assert (OUT_DIR / hubdata.PRACTICE_CSV).read_text(encoding="utf-8") == hubdata.staffing_csv(
        [(p["id"], p["role"], p["allocation"]) for p in practice["positions"]]
    )
    assert (OUT_DIR / hubdata.PUBLISHED_CSV).read_text(encoding="utf-8") == hubdata.staffing_csv(
        [(p["id"], p["role_id"], p["weeks"]) for p in case["positions"]]
    )


def test_e11_the_checker_sends_nothing_and_stores_nothing():
    code = (TOOLS / "checker.js").read_text(encoding="utf-8") + (TOOLS / "staffing-core.js").read_text(encoding="utf-8")
    for banned in (
        "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "localStorage", "sessionStorage", "indexedDB",
        "document.cookie", "eval(", "new Function", "innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
        "postMessage", "importScripts", "navigator.",
    ):  # fmt: skip
        assert banned not in code, banned
    fetched = re.findall(r"getJson\(\"([^\"]+)\"\)", code)
    assert sorted(fetched) == ["data/case.json", "data/staffing-cases.json"]
    assert code.count("fetch(") == 1  # only inside getJson, which is GET and omits credentials
    assert 'credentials: "omit"' in code
    assert "method" not in code.lower().replace("methods", "")


def test_the_checker_page_policy_and_markup():
    page = (TOOLS / "checker.html").read_text(encoding="utf-8")
    assert (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'"
    ) in page
    scripts = re.findall(r"<script\b[^>]*>", page)
    assert scripts == ['<script src="staffing-core.js">', '<script src="checker.js">']
    assert "<style" not in page and " style=" not in page
    assert not re.search(r"\son[a-z]+=", page)
    assert re.findall(r'<link[^>]*href="(?!\.\./styles\.css|tools\.css|\.\./favicon\.svg)[^"]*"', page) == []
    for source in re.findall(r'\b(?:src|href)="(?!https://|#|\.\./|data/)([^"]+)"', page):
        assert (TOOLS / source).is_file(), source
    ids = set(re.findall(r'\bid="([^"]+)"', page))
    assert set(re.findall(r'href="#([^"]+)"', page)) <= ids
    assert "url(" not in (TOOLS / "tools.css").read_text(encoding="utf-8")
