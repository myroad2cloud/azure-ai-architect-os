"""Sample pack for the Pre-Sales Tools Hub: copy the saved customer-view drafts and check them before they are served.

    python -m engines.workbench.hubpack build --engagement hub-case --export-dir <folder> [--out site/tools/pack]
    python -m engines.workbench.hubpack check [--dir site/tools/pack]

Synthetic data only. The files are the existing draft exports of one saved snapshot (customer view). Nothing is
regenerated here. The release check refuses the whole pack if any file fails; it never edits a file to make it pass.
Word and PowerPoint themselves are never opened: files are checked structurally (they open with python-docx,
python-pptx and openpyxl) and no Office application is involved.
"""

import argparse
import hashlib
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

from engines.workbench import export
from engines.workbench.workspace import REPO_ROOT

OUT_DIR = REPO_ROOT / "site" / "tools" / "pack"
CASE_JSON = REPO_ROOT / "site" / "tools" / "data" / "case.json"
PACK_VERSION = 1
MANIFEST = "pack.json"
ZIP_NAME = "sample-bid-pack.zip"
OFFICE = (".docx", ".xlsx", ".pptx")
KIND_INFO = {
    "proposal": ("Solution proposal", "Word (.docx)", "The written proposal: scope, approach, decisions and plan."),
    "estimate": (
        "Resource-loading estimate",
        "Excel (.xlsx)",
        "Work packages, weekly staffing and the price reconciliation.",
    ),
    "deck": ("Customer presentation", "PowerPoint (.pptx)", "The proposal as slides."),
    "infographic": (
        "Delivery infographic",
        "Picture (.svg)",
        "One-page view of the delivery plan. Has a text description.",
    ),
    "visuals": ("Sales visual aids", "PowerPoint (.pptx)", "Picture slides for a sales conversation."),
}
ORDER = ["proposal", "estimate", "deck", "infographic", "visuals"]
EXTERNAL_TARGET = re.compile(
    rb'Target="(?:https?:|ftp:|file:|\\\\)[^"]*"[^>]*TargetMode="External"|TargetMode="External"[^>]*Target="[^"]*"'
)
CHECKS = [
    "every file opens as its own format",
    "the manifest sizes and SHA-256 values match the files",
    "every file carries the snapshot id and the draft status",
    "no restricted figure, day rate or internal wording, including inside comments, notes and properties",
    "no hidden sheet, hidden slide, comment, tracked change or macro",
    "no embedded object and no archive inside an Office file",
    "no external link",
    "file properties name only the synthetic draft",
    "the ZIP holds exactly the listed files and nothing else, and they are byte-identical to the downloads",
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _template_parts() -> dict[str, bytes]:
    """Binary parts of python-pptx's own default template: known and harmless, so they are the only binaries allowed."""
    import pptx

    template = Path(pptx.__file__).parent / "templates" / "default.pptx"
    with zipfile.ZipFile(template) as archive:
        return {n: archive.read(n) for n in archive.namelist() if n.endswith(".bin")}


def structure_problems(path: Path) -> list[str]:
    """Parts a reader does not see: hidden sheets and slides, comments, tracked changes, macros, embeds, links."""
    problems: list[str] = []
    if path.suffix == ".svg":
        text = path.read_text(encoding="utf-8")
        if re.search(r"<script|href=\"https?:|xlink:href=\"https?:|<foreignObject|onload=", text, re.I):
            problems.append(f"{path.name}: the picture has a script, a link or foreign content")
        return problems
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        template = _template_parts()
        for name in names:
            low = name.lower()
            if low.endswith(".bin") and name in template and archive.read(name) == template[name]:
                continue
            if (
                low.endswith((".zip", ".7z", ".rar", ".gz", ".tar", ".jar"))
                or "embeddings/" in low
                or low.endswith(".bin")
            ):
                problems.append(f"{path.name}: an embedded object or archive ({name})")
            if "vbaproject" in low or low.endswith((".exe", ".dll", ".js")):
                problems.append(f"{path.name}: a macro or program part ({name})")
            if ("comments" in low and low.endswith(".xml")) or low.startswith(("xl/threadedcomments", "ppt/comments")):
                problems.append(f"{path.name}: a comments part ({name})")
            if low.endswith(".rels") and EXTERNAL_TARGET.search(archive.read(name)):
                problems.append(f"{path.name}: an external link in {name}")
        body = b" ".join(archive.read(n) for n in names if n.endswith(".xml"))
        if re.search(rb"<w:(ins|del|moveFrom|moveTo)\b", body):
            problems.append(f"{path.name}: tracked changes")
        if re.search(rb'<sheet [^>]*state="(hidden|veryHidden)"', body):
            problems.append(f"{path.name}: a hidden sheet")
        if re.search(rb'<p:sld [^>]*show="0"', body):
            problems.append(f"{path.name}: a hidden slide")
        core = archive.read("docProps/core.xml").decode("utf-8", "replace") if "docProps/core.xml" in names else ""
        for tag in ("dc:creator", "cp:lastModifiedBy"):
            for value in re.findall(rf"<{tag}>([^<]*)</{tag}>", core):
                if "synthetic" not in value.lower() and value.strip():
                    problems.append(f"{path.name}: the property {tag} is not the synthetic draft label")
    return problems


def check_dir(folder: Path, snap: dict | None = None) -> list[str]:
    """All release checks on a built pack folder. Returns problems; empty means the pack may be served."""
    problems: list[str] = []
    manifest_path = folder / MANIFEST
    if not manifest_path.is_file():
        return [f"{MANIFEST} is missing"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("pack_version") != PACK_VERSION or manifest.get("kind") != "pack-data":
        return ["the pack manifest is not a version this check can read"]
    case = json.loads(CASE_JSON.read_text(encoding="utf-8"))
    if (
        manifest["snapshot_sha256"] != case["source"]["snapshot_sha256"]
        or manifest["snapshot"] != case["source"]["snapshot_id"]
    ):
        problems.append("the pack is not built from the snapshot behind the public case data")
    if manifest.get("approval") is not None:
        problems.append("the manifest carries an approval; a sample pack is never approved")
    if not str(manifest.get("status", "")).startswith("DRAFT"):
        problems.append("the manifest status is not DRAFT")
    listed = {f["name"] for f in manifest["files"]} | {ZIP_NAME}
    present = {p.name for p in folder.iterdir() if p.is_file()} - {MANIFEST}
    if listed != present:
        problems.append(f"files and manifest differ: {sorted(listed ^ present)}")
    for entry in manifest["files"]:
        path = folder / entry["name"]
        if not path.is_file():
            continue
        raw = path.read_bytes()
        if sha256(raw) != entry["sha256"] or len(raw) != entry["size"]:
            problems.append(f"{entry['name']}: size or SHA-256 differs from the manifest")
        failed = export.opens(path)
        if failed:
            problems.append(f"{entry['name']}: {failed}")
            continue
        problems += structure_problems(path)
        text = export.artifact_text(path)
        for must in (manifest["snapshot"], manifest["status"].split(":")[0]):
            if must not in text:
                problems.append(f"{entry['name']}: '{must}' is missing")
        if snap is not None:
            problems += export.leaks(text, snap, entry["name"])
    zip_path = folder / ZIP_NAME
    if zip_path.is_file():
        with zipfile.ZipFile(zip_path) as bundle:
            members = {i.filename: bundle.read(i) for i in bundle.infolist()}
        expected = {f["name"] for f in manifest["files"]} | {"manifest.json"}
        if set(members) != expected:
            problems.append(f"the ZIP holds {sorted(set(members) ^ expected)} that differ from the list")
        for name, raw in members.items():
            if name == "manifest.json":
                continue
            outside = folder / name
            if not outside.is_file() or outside.read_bytes() != raw:
                problems.append(f"the ZIP copy of {name} differs from the download")
            if raw[:2] == b"PK" and not name.endswith(OFFICE):
                problems.append(f"the ZIP holds an archive that is not an Office file: {name}")
    return problems


def build(engagement: str, export_dir: Path, out: Path, snap: dict) -> list[str]:
    source = json.loads((export_dir / "manifest.json").read_text(encoding="utf-8"))
    if source["audience"] != "customer" or source["snapshot_sha256"] != snap["sha256"] or source.get("partial"):
        return ["the export is not a complete customer-view export of this snapshot"]
    if source.get("approval") is not None:
        return ["the source export carries an approval record; this pack never claims one"]
    files = []
    staging = out.parent / (out.name + ".new")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    by_kind = {f["kind"]: f for f in source["files"]}
    for kind in ORDER:
        entry = by_kind.get(kind)
        if not entry or not entry["ok"]:
            return [f"the {kind} file is missing or failed its own export checks"]
        raw = (export_dir / entry["name"]).read_bytes()
        (staging / entry["name"]).write_bytes(raw)
        title, fmt, what = KIND_INFO[kind]
        files.append(
            {
                "kind": kind,
                "name": entry["name"],
                "title": title,
                "format": fmt,
                "what": what,
                "size": len(raw),
                "sha256": sha256(raw),
            }
        )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
        for f in files:
            bundle.write(staging / f["name"], f["name"])
        bundle.writestr("manifest.json", json.dumps(_inner(source, files), indent=2) + "\n")
    (staging / ZIP_NAME).write_bytes(buffer.getvalue())
    manifest = {
        "pack_version": PACK_VERSION,
        "kind": "pack-data",
        "snapshot": source["snapshot"],
        "snapshot_sha256": source["snapshot_sha256"],
        "status": source["status"],
        "approval": None,
        "audience": "customer view, draft",
        "generated_at": source["generated_at"],
        "files": files,
        "zip": {
            "name": ZIP_NAME,
            "size": len(buffer.getvalue()),
            "sha256": sha256(buffer.getvalue()),
            "what": "All five files and a manifest.",
        },
        "withheld": [],
        "issue_blockers": source["issue_blockers"],
        "checks": CHECKS,
        "office_note": (
            "Word and PowerPoint were not opened in Office. "
            "The files were checked structurally and with open-source libraries."
        ),
        "synthetic": "Synthetic engagement. Every name, figure and date is made up.",
    }
    (staging / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    problems = check_dir_with(staging, snap)
    if problems:
        shutil.rmtree(staging, ignore_errors=True)
        return problems
    shutil.rmtree(out, ignore_errors=True)
    staging.rename(out)
    return []


def check_dir_with(folder: Path, snap: dict) -> list[str]:
    return check_dir(folder, snap)


def _inner(source: dict, files: list[dict]) -> dict:
    return {
        "snapshot": source["snapshot"],
        "snapshot_sha256": source["snapshot_sha256"],
        "status": source["status"],
        "approval": None,
        "files": [{"name": f["name"], "size": f["size"], "sha256": f["sha256"]} for f in files],
    }


# ----- public data boundary: the whole built site, including inside archives and Office files -----
TEXT_SUFFIXES = (
    ".html",
    ".css",
    ".js",
    ".json",
    ".csv",
    ".svg",
    ".txt",
    ".md",
    ".yaml",
    ".yml",
    ".xml",
    ".rels",
    ".vml",
)
LOCAL_TRACES = re.compile(
    r"[A-Za-z]:[\\/]+(?:Users|azure)"
    r"|/home/[a-z]"
    r"|engagements[\\/]+(?!synthetic-demo)[a-z0-9]"
    r"|@(?:gmail|outlook|hotmail)\.",
    re.I,
)


def _texts(name: str, raw: bytes, depth: int = 0):
    """Yield (path, text) for a file and for everything inside any archive in it, however deeply nested."""
    if depth > 6:
        yield name, "[archive nested too deeply]"
        return
    if raw[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
                for info in bundle.infolist():
                    yield from _texts(f"{name}!{info.filename}", bundle.read(info), depth + 1)
        except zipfile.BadZipFile:
            yield name, "[unreadable archive]"
        return
    if name.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".ico", ".emf")):
        return
    text = raw.decode("utf-8", "replace")
    if name.lower().endswith((".xml", ".rels", ".vml")):
        text = re.sub(r"<[^>]+>", " ", text)
    yield name, text


def scan_site(site: Path, markers: list[str], snap: dict | None = None) -> list[str]:
    """Files and archive members that hold a seeded or internal marker, a restricted figure or a local trace."""
    from engines.workbench import bidpack_data as data
    from engines.workbench.guards import INTERNAL_MARKERS

    found: list[str] = []
    wanted = [m.lower() for m in list(markers) + list(INTERNAL_MARKERS)]
    restricted = data.restricted(snap) if snap else {"amounts": set(), "rates": set()}
    allowed = {data.money(snap["labour"]["target_price"])} if snap else set()
    for path in sorted(p for p in site.rglob("*") if p.is_file()):
        rel = path.relative_to(site).as_posix()
        for name, text in _texts(rel, path.read_bytes()):
            low = text.lower()
            found += [f"{name}: marker '{m}'" for m in wanted if m in low]
            if LOCAL_TRACES.search(text):
                found.append(f"{name}: a local path, private engagement name or personal address")
            squashed = re.sub(r"[\s,]", "", text)
            for amount in {a for a in restricted["amounts"] - allowed if len(a) > 6}:
                if amount in text or (len(amount) > 6 and amount.replace(",", "") in squashed):
                    found.append(f"{name}: a restricted figure ({amount[:3]}...)")
            for rate in restricted["rates"]:
                if re.search(rf"(?:USD|\$)\s*{rate}(?:\.00)?\b", text):
                    found.append(f"{name}: a day rate")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--engagement", required=True)
    b.add_argument("--export-dir", type=Path, required=True)
    b.add_argument("--snapshot", default="SNAP-002")
    b.add_argument("--out", type=Path, default=OUT_DIR)
    z = sub.add_parser("scan-site")
    z.add_argument("--site", type=Path, default=REPO_ROOT / "site")
    z.add_argument("--engagement")
    z.add_argument("--snapshot", default="SNAP-002")
    z.add_argument("--marker", action="append", default=[])
    c = sub.add_parser("check")
    c.add_argument("--dir", type=Path, default=OUT_DIR)
    c.add_argument("--engagement")
    c.add_argument("--snapshot", default="SNAP-002")
    args = parser.parse_args(argv)
    snap = None
    if args.command != "scan-site" and (args.command == "build" or args.engagement):
        from engines.workbench.hubdata import load_snapshot

        snap, _ = load_snapshot(args.engagement, args.snapshot)
    if args.command == "scan-site":
        from engines.workbench.hubdata import load_snapshot

        snap = load_snapshot(args.engagement, args.snapshot)[0] if args.engagement else None
        problems = scan_site(args.site, args.marker, snap)
    elif args.command == "build":
        problems = build(args.engagement, args.export_dir, args.out, snap)
    else:
        problems = check_dir(args.dir, snap)
    if problems:
        print("FAIL")
        for p in problems:
            print("  -", p)
        return 1
    label = "public bundle scan" if args.command == "scan-site" else "sample pack checks"
    note = "" if snap else " (without the figure scan, which needs the local snapshot)"
    print(f"PASS  {label}{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
