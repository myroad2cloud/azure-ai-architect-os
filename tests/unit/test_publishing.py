"""The public website, wiki source and publishing workflow stay self-contained and honest."""

import re

import pytest

from engines.validation.__main__ import REPO_ROOT
from engines.validation.registry import load_yaml

SITE = REPO_ROOT / "site"
WIKI = REPO_ROOT / "docs" / "wiki"
REPOSITORY = "https://github.com/myroad2cloud/azure-ai-architect-os"
PAGE = (SITE / "index.html").read_text(encoding="utf-8")


def test_site_contains_only_publishable_files():
    names = sorted(p.name for p in SITE.iterdir())
    assert names == ["favicon.svg", "index.html", "staffing.svg", "styles.css", "system-overview.svg"]


def test_site_loads_nothing_external_and_runs_no_script():
    assert "<script" not in PAGE
    assert re.findall(r'<link[^>]*href="(?!styles\.css|favicon\.svg")[^"]*"', PAGE) == []
    sources = re.findall(r'\bsrc="([^"]*)"', PAGE)
    assert sources and all((SITE / source).is_file() for source in sources)
    assert "url(" not in (SITE / "styles.css").read_text(encoding="utf-8")
    for drawing in SITE.glob("*.svg"):
        text = drawing.read_text(encoding="utf-8")
        assert "<script" not in text and not re.search(r'href="(?!#)', text)


def test_published_overview_matches_documentation_copy():
    assert (SITE / "system-overview.svg").read_bytes() == (REPO_ROOT / "docs/assets/system-overview.svg").read_bytes()


def test_site_anchors_resolve():
    ids = set(re.findall(r'id="([^"]+)"', PAGE))
    assert set(re.findall(r'href="#([^"]+)"', PAGE)) <= ids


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
