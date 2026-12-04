"""The sample pack: the shipped folder passes its release check, and the check refuses each known problem."""

import io
import json
import re
import shutil
import zipfile
from pathlib import Path

import pytest

from engines.workbench import hubpack

TOOLS = Path(__file__).resolve().parents[2] / "site" / "tools"
PACK = TOOLS / "pack"


def test_the_shipped_pack_passes_the_release_check():
    assert hubpack.check_dir(PACK) == []


def test_the_pack_is_a_draft_with_no_approval():
    manifest = json.loads((PACK / "pack.json").read_text(encoding="utf-8"))
    assert manifest["approval"] is None
    assert manifest["status"].startswith("DRAFT")
    assert manifest["withheld"] == []
    assert "not opened in Office" in manifest["office_note"]


@pytest.fixture
def copy(tmp_path):
    target = tmp_path / "pack"
    shutil.copytree(PACK, target)
    return target


def _rewrite(path: Path, edit) -> None:
    with zipfile.ZipFile(path) as source:
        parts = {n: source.read(n) for n in source.namelist()}
    edit(parts)
    with zipfile.ZipFile(path, "w") as out:
        for name, raw in parts.items():
            out.writestr(name, raw)


def test_a_changed_file_is_refused(copy):
    (copy / "delivery-infographic.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    assert any("differs from the manifest" in p for p in hubpack.check_dir(copy))


def test_an_approval_in_the_manifest_is_refused(copy):
    manifest = json.loads((copy / "pack.json").read_text(encoding="utf-8"))
    manifest["approval"] = {"approver": "someone"}
    (copy / "pack.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert any("approval" in p for p in hubpack.check_dir(copy))


def test_an_extra_file_is_refused(copy):
    (copy / "notes.txt").write_text("x", encoding="utf-8")
    assert any("differ" in p for p in hubpack.check_dir(copy))


def test_a_personal_name_in_file_properties_is_refused(tmp_path):
    path = tmp_path / "a.pptx"
    shutil.copy(PACK / "proposal-deck.pptx", path)
    _rewrite(
        path,
        lambda p: p.update({"docProps/core.xml": p["docProps/core.xml"].replace(b"synthetic draft", b"Some Person")}),
    )
    assert any("not the synthetic draft label" in x for x in hubpack.structure_problems(path))


def test_a_nested_archive_is_refused(tmp_path):
    path = tmp_path / "a.docx"
    shutil.copy(PACK / "solution-proposal.docx", path)
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("secret.txt", "x")
    _rewrite(path, lambda p: p.update({"word/embeddings/payload.zip": inner.getvalue()}))
    assert any("embedded object or archive" in x for x in hubpack.structure_problems(path))


def test_a_hidden_sheet_and_a_comment_part_are_refused(tmp_path):
    path = tmp_path / "a.xlsx"
    shutil.copy(PACK / "estimate-and-resource-plan.xlsx", path)

    def edit(parts):
        parts["xl/workbook.xml"] = re.sub(rb"<sheet ", b'<sheet state="hidden" ', parts["xl/workbook.xml"], count=1)
        parts["xl/comments1.xml"] = b"<comments/>"

    _rewrite(path, edit)
    found = hubpack.structure_problems(path)
    assert any("hidden sheet" in x for x in found)
    assert any("comments part" in x for x in found)


def test_an_external_link_is_refused(tmp_path):
    path = tmp_path / "a.docx"
    shutil.copy(PACK / "solution-proposal.docx", path)
    rel = (
        b'<Relationships><Relationship Id="rId9" Type="x" Target="https://example.invalid/" '
        b'TargetMode="External"/></Relationships>'
    )
    _rewrite(path, lambda p: p.update({"word/_rels/extra.xml.rels": rel}))
    assert any("external link" in x for x in hubpack.structure_problems(path))


def test_a_script_in_the_picture_is_refused(tmp_path):
    path = tmp_path / "a.svg"
    path.write_text("<svg xmlns='http://www.w3.org/2000/svg'><script>1</script></svg>", encoding="utf-8")
    assert hubpack.structure_problems(path)


def test_the_zip_holds_exactly_the_listed_files():
    manifest = json.loads((PACK / "pack.json").read_text(encoding="utf-8"))
    with zipfile.ZipFile(PACK / hubpack.ZIP_NAME) as bundle:
        names = sorted(bundle.namelist())
    assert names == sorted([f["name"] for f in manifest["files"]] + ["manifest.json"])


def test_the_pack_page_reads_only_the_manifest_and_stores_nothing():
    code = (TOOLS / "pack.js").read_text(encoding="utf-8")
    for banned in (
        "XMLHttpRequest",
        "sendBeacon",
        "localStorage",
        "sessionStorage",
        "document.cookie",
        "eval(",
        "innerHTML",
        "document.write",
    ):
        assert banned not in code, banned
    assert re.findall(r'fetch\("([^"]+)"', code) == ["pack/pack.json"]
    page = (TOOLS / "pack.html").read_text(encoding="utf-8")
    assert "script-src 'self'" in page and "<style" not in page and " style=" not in page
    assert re.findall(r"<script[^>]*>", page) == ['<script src="pack.js">']


def test_git_must_not_convert_the_bytes_of_the_hashed_pack():
    rules = (Path(__file__).resolve().parents[2] / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "site/tools/pack/** -text" in rules
