"""The local web application boundary: token, host and origin checks, size limits, safe errors and the upload path."""

import json
from urllib.parse import quote

import pytest

from engines.workbench import fixtures
from engines.workbench.server import MAX_BODY, App
from engines.workbench.service import create_engagement

PORT = 8791


@pytest.fixture
def app(tmp_path):
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    create_engagement("api-test", "API test", repo_root=repo)
    return App(repo_root=repo, token="t0ken", port=PORT)  # noqa: S106 - a fixed test token


def call(app, method, path, body=b"", **extra):
    headers = {"Host": f"127.0.0.1:{PORT}", "X-Workbench-Token": "t0ken", **extra}
    status, _, data = app.handle(method, path, headers, body)
    return status, (json.loads(data) if data[:1] in (b"{", b"[") else data)


def test_static_page_carries_the_token_and_no_script_inline(app):
    status, _, page = app.handle("GET", "/", {"Host": f"127.0.0.1:{PORT}"})
    assert status == 200 and b"t0ken" in page and b"__TOKEN__" not in page and b"<script>" not in page
    assert app.handle("GET", "/app.js", {"Host": f"localhost:{PORT}"})[0] == 200
    assert app.handle("GET", "/../server.py", {"Host": f"127.0.0.1:{PORT}"})[0] == 404
    assert app.handle("GET", "/static/app.js", {"Host": f"127.0.0.1:{PORT}"})[0] == 404


def test_requests_without_token_or_with_foreign_host_or_origin_are_refused(app):
    assert app.handle("GET", "/api/engagements", {"Host": f"127.0.0.1:{PORT}"})[0] == 401
    assert app.handle("GET", "/api/engagements", {"Host": f"127.0.0.1:{PORT}", "X-Workbench-Token": "wrong"})[0] == 401
    assert (
        app.handle("GET", "/api/engagements", {"Host": "evil.example", "X-Workbench-Token": "t0ken"})[0] == 403
    )  # DNS rebinding
    assert call(app, "GET", "/api/engagements", Origin="http://evil.example")[0] == 403
    assert call(app, "GET", "/api/engagements", Origin=f"http://127.0.0.1:{PORT}")[0] == 200


def test_unknown_engagement_and_bad_ids(app):
    assert call(app, "GET", "/api/e/missing-eng/home")[0] == 404
    assert call(app, "GET", "/api/e/..%2f..%2fetc/home")[0] == 404
    assert call(app, "GET", "/api/e/API_TEST/home")[0] == 404


def test_chat_upload_review_and_commit_through_the_api(app, tmp_path):
    files = fixtures.build(tmp_path / "bundle")
    status, chat = call(
        app, "POST", "/api/e/api-test/chat", json.dumps({"text": fixtures.CHAT_BRIEF, "origin": "customer"}).encode()
    )
    assert status == 200 and chat["accepted"]
    rfp = files["rfp"]
    status, up = call(
        app,
        "POST",
        "/api/e/api-test/upload",
        rfp.read_bytes(),
        **{"X-Filename": quote(rfp.name), "X-Origin": "customer"},
    )
    assert status == 200 and up["source"]["status"] == "ok"
    status, view = call(app, "GET", "/api/e/api-test/intake")
    candidate = next(c for c in view["candidates"] if c["type"] == "requirement")
    assert (
        call(app, "POST", f"/api/e/api-test/candidates/{candidate['id']}", json.dumps({"action": "accept"}).encode())[0]
        == 200
    )
    status, commit = call(app, "POST", "/api/e/api-test/commit", b"{}")
    assert status == 200 and commit["version"] == 2
    assert call(app, "GET", "/api/e/api-test/home")[1]["counts"]["requirements"] == 1


def test_bad_requests_get_clear_messages_not_stack_traces(app):
    status, body = call(app, "POST", "/api/e/api-test/upload", b"data")
    assert status == 400 and "X-Filename" in body["error"]
    status, body = call(app, "POST", "/api/e/api-test/upload", b"MZ", **{"X-Filename": "evil.exe"})
    assert status == 200 and body["accepted"] is False and "not supported" in body["reason"]
    assert call(app, "POST", "/api/e/api-test/chat", b"not json")[0] == 400
    assert call(app, "POST", "/api/e/api-test/candidates/CAN-999", json.dumps({"action": "accept"}).encode())[0] == 400
    assert call(app, "POST", "/api/e/api-test/estimate", json.dumps({"time_limit": 1}).encode())[0] == 400
    assert call(app, "GET", "/api/nothing")[0] == 404


def test_oversized_body_is_refused(app):
    status, _, _ = app.handle(
        "POST",
        "/api/e/api-test/upload",
        {"Host": f"127.0.0.1:{PORT}", "X-Workbench-Token": "t0ken", "X-Filename": "a.txt"},
        b"a" * (MAX_BODY + 1),
    )
    assert status == 413


def test_engagement_isolation_through_the_api(app):
    create_engagement("other-eng", "Other", repo_root=app.repo_root)
    call(
        app,
        "POST",
        "/api/e/api-test/chat",
        json.dumps({"text": "The Supplier shall protect PRIVATE-MARKER-77.", "origin": "customer"}).encode(),
    )
    other = call(app, "GET", "/api/e/other-eng/intake")[1]
    assert other["candidates"] == [] and "PRIVATE-MARKER-77" not in json.dumps(other)
    assert "PRIVATE-MARKER-77" not in json.dumps(call(app, "GET", "/api/e/other-eng/design")[1])


def test_estimate_view_reports_missing_estimate_and_precheck(app):
    status, body = call(app, "GET", "/api/e/api-test/estimate")
    assert status == 200 and body["estimate"]["state"] == "none" and body["precheck"] == []
    assert body["commercial"]["labour"] is None


def test_export_and_research_routes_need_the_token_and_refuse_unknown_files(app):
    for path in (
        "/api/e/api-test/export",
        "/api/e/api-test/research",
        "/api/e/api-test/export/EXP-001/download/x.docx",
    ):
        assert app.handle("GET", path, {"Host": f"127.0.0.1:{PORT}"})[0] == 401
    assert call(app, "GET", "/api/e/api-test/export")[0] == 200
    status, body = call(app, "GET", "/api/e/api-test/export/EXP-001/download/solution-proposal.docx")
    assert status == 400 and "no such file" in body["error"]
    status, _ = call(app, "GET", "/api/e/api-test/export/EXP-001/download/..%2F..%2Fcanonical")
    assert status in (400, 404)
    status, body = call(
        app,
        "POST",
        "/api/e/api-test/export/run",
        json.dumps({"snapshot": "SNAP-001", "audience": "customer", "outputs": ["deck"]}).encode(),
    )
    assert status == 400 and "unknown snapshot" in body["error"]
    status, body = call(app, "POST", "/api/e/api-test/export/snapshot")
    assert status == 400 and "no current estimate" in body["error"]
    status, body = call(app, "POST", "/api/e/api-test/research/claims/CLM-001/review", b"{}")
    assert status == 400


def test_review_routes_refuse_bad_input_and_unknown_files(app):
    base = "/api/e/api-test/review"
    for path in (f"{base}/checklist", f"{base}/request"):
        assert app.handle("POST", path, {"Host": f"127.0.0.1:{PORT}"}, b"{}")[0] == 401
        bad = ({}, {"snapshot": "SNAP-001", "audience": "customer"}, {"snapshot": "SNAP-001", "audience": "x"})
        for payload in bad:
            status, body = call(app, "POST", path, json.dumps(payload).encode())
            assert status == 400 and "error" in body
    assert app.handle("GET", f"{base}/file/review-x.md", {"Host": f"127.0.0.1:{PORT}"})[0] == 401
    status, body = call(app, "GET", f"{base}/file/review-api-test-snap-001-customer.md")
    assert status == 400 and "no such review file" in body["error"]
    for name in ("..%2F..%2Fcanonical%2Fmanifest.json", "REQUEST-..%2Fx.yaml", "review-x.exe"):
        assert call(app, "GET", f"{base}/file/{name}")[0] in (400, 404)


def test_attested_flag_comes_only_from_a_true_boolean_and_is_recorded(app):
    from engines.workbench.fakes import FakeLearn
    from engines.workbench.research import LearnClient

    bench = app.bench("api-test")
    bench.intake.add_chat("Azure Firewall provides central egress filtering in the hub network.", "architect")
    bench.research.client = LearnClient(bench.ws, bench.hooks, FakeLearn())
    bench.research.audit_claims()
    claim = next(c for c in bench.research.claims() if "central egress" in c["original_claim"])
    url = f"/api/e/api-test/research/claims/{claim['id']}/review"
    base = {"verdict": "Verified with conditions", "reviewer": "R", "reviewer_kind": "human", "conditions": "subnet"}
    for flag in (None, False, "true", 1, "yes"):
        payload = base if flag is None else {**base, "attested": flag}
        status, body = call(app, "POST", url, json.dumps(payload).encode())
        assert status == 400 and "attested" in body["error"], flag
    status, body = call(app, "POST", url, json.dumps({**base, "attested": True}).encode())
    assert status == 200 and body["disposition"]["attested"] is True
    status, body = call(
        app, "POST", url, json.dumps({**base, "reviewer_kind": "ai-assistant", "attested": True}).encode()
    )
    assert status == 200 and body["disposition"]["attested"] is False
