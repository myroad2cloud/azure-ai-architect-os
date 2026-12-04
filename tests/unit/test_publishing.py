"""The public website, wiki source and publishing workflow stay self-contained and honest."""

import re

import pytest

from engines.validation.__main__ import REPO_ROOT
from engines.validation.registry import load_yaml

SITE = REPO_ROOT / "site"
WIKI = REPO_ROOT / "docs" / "wiki"
REPOSITORY = "https://github.com/myroad2cloud/azure-ai-architect-os"
PAGE = (SITE / "index.html").read_text(encoding="utf-8")
PAGES = {name: (SITE / name).read_text(encoding="utf-8") for name in ("index.html", "evidence.html")}


def test_site_contains_only_publishable_files():
    names = sorted(p.name for p in SITE.iterdir())
    assert names == [
        "evidence.html",
        "favicon.svg",
        "index.html",
        "staffing.svg",
        "step-design.webp",
        "step-estimate.webp",
        "step-export.webp",
        "step-intake.webp",
        "styles.css",
        "system-overview.svg",
        "tools",
    ]


def test_tools_folder_contains_only_the_reviewed_files():
    found = sorted(p.relative_to(SITE).as_posix() for p in (SITE / "tools").rglob("*") if p.is_file())
    assert found == [
        "tools/checker.html",
        "tools/checker.js",
        "tools/claims.html",
        "tools/claims.js",
        "tools/data/case.json",
        "tools/data/claims.json",
        "tools/data/practice-example.csv",
        "tools/data/published-staffing.csv",
        "tools/data/staffing-cases.json",
        "tools/explorer.html",
        "tools/explorer.js",
        "tools/index.html",
        "tools/pack.html",
        "tools/pack.js",
        "tools/pack/delivery-infographic.svg",
        "tools/pack/estimate-and-resource-plan.xlsx",
        "tools/pack/pack.json",
        "tools/pack/proposal-deck.pptx",
        "tools/pack/sales-visual-aids.pptx",
        "tools/pack/sample-bid-pack.zip",
        "tools/pack/solution-proposal.docx",
        "tools/staffing-core.js",
        "tools/tools.css",
    ]


@pytest.mark.parametrize("name", sorted(PAGES))
def test_page_loads_nothing_external_and_has_no_script_or_inline_style(name):
    page = PAGES[name]
    assert "<script" not in page and " style=" not in page and "<style" not in page
    assert re.findall(r'<link[^>]*href="(?!styles\.css|favicon\.svg")[^"]*"', page) == []
    sources = re.findall(r'\bsrc="([^"]*)"', page)
    assert all((SITE / source).is_file() for source in sources)


def test_main_page_shows_the_four_workbench_screens_and_the_stylesheet_loads_nothing():
    shots = re.findall(r'\bsrc="(step-[a-z]+\.webp)"', PAGE)
    # Hero: Estimate. "See it": all four in order. The three role tabs reuse Export, Estimate and Design.
    assert shots == [
        "step-estimate.webp",
        "step-intake.webp",
        "step-design.webp",
        "step-estimate.webp",
        "step-export.webp",
        "step-export.webp",
        "step-estimate.webp",
        "step-design.webp",
    ]
    assert "url(" not in (SITE / "styles.css").read_text(encoding="utf-8")
    for drawing in SITE.glob("*.svg"):
        text = drawing.read_text(encoding="utf-8")
        assert "<script" not in text and not re.search(r'href="(?!#)', text)


def test_published_overview_matches_documentation_copy():
    assert (SITE / "system-overview.svg").read_bytes() == (REPO_ROOT / "docs/assets/system-overview.svg").read_bytes()


@pytest.mark.parametrize("name", sorted(PAGES))
def test_site_anchors_resolve(name):
    page = PAGES[name]
    ids = set(re.findall(r'id="([^"]+)"', page))
    assert set(re.findall(r'href="#([^"]+)"', page)) <= ids


def test_site_states_its_limits():
    for phrase in ("Not production ready", "Synthetic data only", "Not affiliated with or endorsed by Microsoft"):
        assert phrase in PAGE


@pytest.mark.parametrize("page", sorted(WIKI.glob("*.md")), ids=lambda p: p.stem)
def test_wiki_links_resolve(page):
    for target in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf-8")):
        if target.startswith(f"{REPOSITORY}/blob/main/"):
            assert (REPO_ROOT / target.removeprefix(f"{REPOSITORY}/blob/main/")).is_file(), target
        elif not target.startswith("https://"):
            assert (WIKI / f"{target}.md").is_file(), target


def test_workflow_actions_pinned_and_publishes_site_only():
    path = REPO_ROOT / ".github" / "workflows" / "pages.yml"
    jobs = load_yaml(path)["jobs"]
    steps = [step for job in jobs.values() for step in job["steps"]]
    assert all(re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", step["uses"]) for step in steps)
    assert [s["with"]["path"] for s in steps if "upload-pages-artifact" in s["uses"]] == ["site"]
