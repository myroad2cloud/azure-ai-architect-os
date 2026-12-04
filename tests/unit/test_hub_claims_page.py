"""Safety checks for the Azure Claim Review Demo page: one same-origin read, no storage, strict page policy."""

import re
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "site" / "tools"


def test_the_explorer_reads_only_the_case_file_and_stores_nothing():
    code = (TOOLS / "explorer.js").read_text(encoding="utf-8")
    for banned in (
        "XMLHttpRequest",
        "sendBeacon",
        "localStorage",
        "sessionStorage",
        "document.cookie",
        "eval(",
        "innerHTML",
        "insertAdjacentHTML",
        "document.write",
        "navigator.",
    ):
        assert banned not in code, banned
    assert re.findall(r"fetch\(\"([^\"]+)\"", code) == ["data/case.json"]
    assert 'credentials: "omit"' in code


def test_explorer_and_directory_pages_policy():
    policy = (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'"
    )
    for name, scripts in (("explorer.html", ['<script src="explorer.js">']), ("index.html", [])):
        page = (TOOLS / name).read_text(encoding="utf-8")
        assert policy in page
        assert re.findall(r"<script[^>]*>", page) == scripts
        assert "<style" not in page and " style=" not in page
        ids = set(re.findall(r'id="([^"]+)"', page))
        assert set(re.findall(r'href="#([^"]+)"', page)) <= ids
        for target in re.findall(r'href="([a-z]+\.html)"', page):
            assert (TOOLS / target).is_file(), target


def test_the_claims_page_sends_nothing_and_stores_nothing():
    code = (TOOLS / "claims.js").read_text(encoding="utf-8")
    for banned in (
        "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "localStorage", "sessionStorage", "indexedDB",
        "document.cookie", "eval(", "new Function", "innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
        "postMessage", "importScripts", "navigator.",
    ):  # fmt: skip
        assert banned not in code, banned
    assert re.findall(r"fetch\(\"([^\"]+)\"", code) == ["data/claims.json"]
    assert code.count("fetch(") == 1
    assert 'credentials: "omit"' in code
    assert "method" not in code.lower().replace("methods", "")


def test_the_claims_page_policy_and_markup():
    page = (TOOLS / "claims.html").read_text(encoding="utf-8")
    assert (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'"
    ) in page
    assert re.findall(r"<script[^>]*>", page) == ['<script src="claims.js">']
    assert "<style" not in page and " style=" not in page
    assert not re.search(r"\son[a-z]+=", page)
    ids = set(re.findall(r'id="([^"]+)"', page))
    assert set(re.findall(r'href="#([^"]+)"', page)) <= ids
    assert "AI-assisted draft" in page


def test_the_claims_page_links_out_only_to_learn():
    code = (TOOLS / "claims.js").read_text(encoding="utf-8")
    assert 'indexOf("https://learn.microsoft.com/") === 0' in code
