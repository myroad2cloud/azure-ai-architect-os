"""The repository guards catch schema drift and internal content in the public demo, and pass on the real repository."""

import shutil
from pathlib import Path

from engines.workbench import guards

REPO = Path(__file__).resolve().parents[2]


def test_real_repository_passes_every_guard():
    assert guards.check_all(REPO) == []


def test_internal_marker_and_foreign_engagement_in_public_files_are_found(tmp_path):
    (tmp_path / "site").mkdir()
    page = tmp_path / "site" / "index.html"
    page.write_text(
        "<p>Supplier margin target 35 percent</p><p>see engagements/contoso-bid/outputs</p>", encoding="utf-8"
    )
    findings = guards.public_leaks(tmp_path)
    assert any("Supplier margin target" in f for f in findings)
    assert any("contoso-bid" in f for f in findings)
    page.write_text("<p>Made-up demo. See engagements/synthetic-demo/outputs.</p>", encoding="utf-8")
    assert guards.public_leaks(tmp_path) == []


def test_fixture_hidden_content_is_the_marker_the_guard_looks_for():
    from engines.workbench import fixtures

    assert fixtures.CHAT_BRIEF  # the bundle exists
    assert "Supplier margin target" in Path(fixtures.__file__).read_text(encoding="utf-8")


def test_schema_drift_is_reported(tmp_path):
    shutil.copytree(REPO / "config" / "schemas", tmp_path / "config" / "schemas")
    (tmp_path / "config" / "schemas" / "manifest.schema.json").write_text("{}", encoding="utf-8")
    assert any("manifest.schema.json" in f for f in guards.schema_drift(tmp_path))


def test_broken_pack_is_reported(tmp_path):
    shutil.copytree(REPO / "config" / "schemas", tmp_path / "config" / "schemas")
    pack_dir = tmp_path / "config" / "packs" / "azure-landing-zone-migration" / "1.0.0"
    shutil.copytree(REPO / "config" / "packs" / "azure-landing-zone-migration" / "1.0.0", pack_dir)
    (pack_dir / "wbs.yaml").write_text("engagement_id: x\ntasks: []\n", encoding="utf-8")
    # load_pack reads the shared PACKS_ROOT; a broken copy is reported through the same call by path
    from engines.workbench import pack as packs

    original = packs.PACKS_ROOT
    packs.PACKS_ROOT = tmp_path / "config" / "packs"
    try:
        findings = guards.schema_drift(tmp_path)
    finally:
        packs.PACKS_ROOT = original
    assert any("pack azure-landing-zone-migration" in f for f in findings)


def test_price_check_accepts_a_spreadsheet_number_with_a_trailing_zero(tmp_path):
    """Regression: a price of 3,237,111.40 is stored in a workbook as 3237111.4 and must still reconcile."""
    import xlsxwriter

    from engines.workbench import export

    path = tmp_path / "estimate.xlsx"
    book = xlsxwriter.Workbook(str(path))
    sheet = book.add_worksheet("Summary")
    sheet.write_string(0, 0, "SNAP-001 DRAFT 3 Dec 2026 39 weeks")
    sheet.write_number(1, 0, 3237111.40)
    book.close()
    snap = {"labour": {"target_price": "3237111.40"}}
    view = {"headline": {"weeks": 39}}
    meta = {"snapshot": "SNAP-001", "date": "3 Dec 2026", "status": "DRAFT: not approved"}
    ctx = {"path": path, "meta": meta, "snapshot": snap, "view": view, "audience": "internal", "kind": "estimate"}
    assert export.check_artifact(ctx) == []
