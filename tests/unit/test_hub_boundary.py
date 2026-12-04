"""E10 public data boundary and E01 links under the Pages project prefix."""

import io
import posixpath
import re
import shutil
import zipfile
from pathlib import Path

import pytest

from engines.workbench import hubpack

REPO = Path(__file__).resolve().parents[2]
SITE = REPO / "site"
SEED = "ZZ-SEED-PRIVATE-7731"
PREFIX = "/azure-ai-architect-os/"


def _rewrite(path: Path, edit) -> None:
    with zipfile.ZipFile(path) as source:
        parts = {n: source.read(n) for n in source.namelist()}
    edit(parts)
    with zipfile.ZipFile(path, "w") as out:
        for name, raw in parts.items():
            out.writestr(name, raw)


def test_the_built_site_holds_no_internal_marker_local_path_or_personal_address():
    assert hubpack.scan_site(SITE, [SEED]) == []


@pytest.mark.parametrize(
    "where",
    ["json", "docx_comment", "xlsx_hidden_sheet", "pptx_notes", "svg", "zip_in_zip", "pages_text"],
)
def test_the_scan_finds_a_seeded_marker_wherever_it_hides(tmp_path, where):
    site = tmp_path / "site"
    shutil.copytree(SITE, site)
    pack = site / "tools" / "pack"
    if where == "json":
        (site / "tools" / "data" / "extra.json").write_text(f'{{"note": "{SEED}"}}', encoding="utf-8")
    elif where == "docx_comment":
        _rewrite(pack / "solution-proposal.docx", lambda p: p.update({"word/comments.xml": f"<c>{SEED}</c>".encode()}))
    elif where == "xlsx_hidden_sheet":
        _rewrite(
            pack / "estimate-and-resource-plan.xlsx",
            lambda p: p.update({"xl/sharedStrings2.xml": f"<s>{SEED}</s>".encode()}),
        )
    elif where == "pptx_notes":
        _rewrite(
            pack / "proposal-deck.pptx",
            lambda p: p.update({"ppt/notesSlides/notesSlide99.xml": f"<n>{SEED}</n>".encode()}),
        )
    elif where == "svg":
        (pack / "delivery-infographic.svg").write_text(
            f"<svg xmlns='http://www.w3.org/2000/svg'><!-- {SEED} --></svg>", encoding="utf-8"
        )
    elif where == "zip_in_zip":
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as z:
            z.writestr("deep.txt", SEED)
        outer = io.BytesIO()
        with zipfile.ZipFile(outer, "w") as z:
            z.writestr("inner.zip", inner.getvalue())
        _rewrite(pack / "sample-bid-pack.zip", lambda p: p.update({"nested.zip": outer.getvalue()}))
    else:
        (site / "evidence.html").write_text(SEED, encoding="utf-8")
    found = hubpack.scan_site(site, [SEED])
    assert any(SEED.lower() in f for f in found), found


def test_a_local_path_and_a_personal_address_are_found(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "a.txt").write_text(r"saved at E:\azure-ai-architect-os\engagements\hub-case", encoding="utf-8")
    (site / "b.txt").write_text("write to someone@gmail.com", encoding="utf-8")
    assert len(hubpack.scan_site(site, [])) == 2


def test_the_built_site_holds_no_restricted_figure_when_the_local_snapshot_exists():
    try:
        from engines.workbench.hubdata import load_snapshot

        snap, _ = load_snapshot("hub-case", "SNAP-002")
    except FileNotFoundError:
        pytest.skip("the local hub-case engagement is not present")
    assert hubpack.scan_site(SITE, [SEED], snap) == []


# ----- E01: the site is served under /azure-ai-architect-os/, so no link may start at the domain root -----
def _pages() -> list[Path]:
    return sorted(SITE.rglob("*.html"))


def _targets(page: Path) -> list[str]:
    text = page.read_text(encoding="utf-8")
    refs = re.findall(r'\b(?:href|src)="([^"]+)"', text)
    if page.parent.name == "tools":
        for script in re.findall(r'<script src="([^"]+)"', text):
            refs += re.findall(r'fetch\("([^"]+)"', (page.parent / script).read_text(encoding="utf-8"))
    return refs


def test_no_link_starts_at_the_domain_root_and_every_local_target_exists():
    checked = 0
    for page in _pages():
        for ref in _targets(page):
            if ref.startswith(("https://", "mailto:", "#", "data:")):
                continue
            assert not ref.startswith("/"), f"{page.relative_to(SITE)}: {ref} would leave {PREFIX}"
            path = ref.split("#")[0].split("?")[0]
            if not path:
                continue
            url = posixpath.normpath(posixpath.join(PREFIX, page.parent.relative_to(SITE).as_posix(), path))
            assert url.startswith(PREFIX), f"{page.relative_to(SITE)}: {ref} leaves the project folder"
            target = SITE / url[len(PREFIX) :]
            if target.is_dir():
                target = target / "index.html"
            assert target.is_file(), f"{page.relative_to(SITE)}: {ref} does not exist"
            checked += 1
    assert checked > 60


def test_the_tool_stylesheet_and_scripts_use_no_absolute_paths():
    for name in ("tools.css", "checker.js", "claims.js", "explorer.js", "pack.js", "staffing-core.js"):
        text = (SITE / "tools" / name).read_text(encoding="utf-8")
        assert not re.search(r"url\(\s*[\"']?/", text), name
        assert not re.search(r"fetch\(\s*[\"']/", text), name
