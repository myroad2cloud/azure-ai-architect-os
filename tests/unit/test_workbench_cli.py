"""The verbs behind the slash commands: setup, intake, review, outcome, reset and the refusals."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from engines.workbench import cli, fixtures
from engines.workbench.service import Workbench

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    return repo


@pytest.fixture
def bundle(tmp_path):
    return fixtures.build(tmp_path / "bundle")


def run(repo, *argv):
    return cli.main(list(argv), repo_root=repo)


def stock(repo, bundle):
    (repo / "inputs" / "rfp").mkdir(parents=True, exist_ok=True)
    (repo / "inputs" / "supporting").mkdir(parents=True, exist_ok=True)
    shutil.copy(bundle["rfp"], repo / "inputs" / "rfp")
    shutil.copy(bundle["inventory"], repo / "inputs" / "supporting")


def test_every_verb_without_an_engagement_says_to_run_setup(repo, capsys):
    for verb in ("status", "intake", "estimate", "review", "export", "outcome"):
        assert run(repo, verb, "--id", "nope") == 2
    assert "Run setup first" in capsys.readouterr().out


def test_setup_creates_the_folders_and_the_engagement_once(repo, bundle, capsys):
    stock(repo, bundle)
    (repo / "inputs" / "supporting" / "notes.exe").write_bytes(b"x")
    assert run(repo, "setup", "--id", "bid-one") == 0
    out = capsys.readouterr().out
    assert "Created engagement 'bid-one'" in out and "Synthetic data only" in out
    assert "type .exe is not supported" in out
    assert (repo / "inputs" / "templates").is_dir()
    assert run(repo, "setup", "--id", "bid-one") == 0
    assert "already exists" in capsys.readouterr().out


def test_intake_reads_files_once_and_suggests_but_accepts_nothing(repo, bundle, capsys):
    stock(repo, bundle)
    run(repo, "setup", "--id", "bid-one")
    capsys.readouterr()
    assert run(repo, "intake", "--id", "bid-one") == 0
    out = capsys.readouterr().out
    assert "Suggestions:" in out and "Nothing is accepted yet" in out
    bench = Workbench("bid-one", repo)
    assert len(bench.intake.sources()) == 2
    assert all(c["status"] in ("suggested", "deferred") for c in bench.intake.candidates())
    run(repo, "intake", "--id", "bid-one")
    assert "skipped (already read)" in capsys.readouterr().out
    assert len(Workbench("bid-one", repo).intake.sources()) == 2


def test_an_unsupported_file_is_refused_not_read(repo, capsys):
    run(repo, "setup", "--id", "bid-one")
    (repo / "inputs" / "rfp" / "payload.exe").write_bytes(b"MZ")
    capsys.readouterr()
    assert run(repo, "intake", "--id", "bid-one") == 1
    assert "REFUSED" in capsys.readouterr().out
    assert Workbench("bid-one", repo).intake.sources() == []


def test_a_person_accepts_or_rejects_by_id_and_commit_writes_a_version(repo, bundle, capsys):
    stock(repo, bundle)
    run(repo, "setup", "--id", "bid-one")
    run(repo, "intake", "--id", "bid-one")
    capsys.readouterr()
    ids = [c["id"] for c in Workbench("bid-one", repo).intake.candidates() if c["type"] != "claim"]
    assert len(ids) >= 3
    assert run(repo, "intake", "--id", "bid-one", "--accept", ids[0], "--reject", ids[1]) == 0
    status = {c["id"]: c["status"] for c in Workbench("bid-one", repo).intake.candidates()}
    assert status[ids[0]] == "accepted" and status[ids[1]] == "rejected" and status[ids[2]] != "accepted"
    assert run(repo, "intake", "--id", "bid-one", "--commit") == 0
    assert Workbench("bid-one", repo).ws.store.load_current().version >= 2


def test_an_unknown_candidate_id_is_reported(repo, capsys):
    run(repo, "setup", "--id", "bid-one")
    capsys.readouterr()
    assert run(repo, "intake", "--id", "bid-one", "--accept", "CAN-999") == 1
    assert "not changed" in capsys.readouterr().out


# ----- outcome -----
@pytest.fixture
def with_snapshot(repo):
    run(repo, "setup", "--id", "bid-one")
    bench = Workbench("bid-one", repo)
    bench.ws.write("exports/SNAP-001.json", {"id": "SNAP-001", "sha256": "ab" * 32})
    bench.ws.write(
        "exports.json", [{"id": "EXP-001", "snapshot": "SNAP-001", "files": [{"name": "a.docx", "ok": True}]}]
    )
    return bench


def test_an_outcome_is_recorded_against_a_snapshot(repo, with_snapshot, capsys):
    capsys.readouterr()
    args = ("outcome", "--id", "bid-one", "--snapshot", "SNAP-001", "--result", "won", "--note", "Sponsor chose us.")
    assert run(repo, *args) == 0
    assert "changes no estimate" in capsys.readouterr().out
    record = Workbench("bid-one", repo).ws.read("outcomes.json", None)
    assert record["outcome_version"] == 1
    item = record["outcomes"][0]
    assert (item["id"], item["snapshot"], item["result"], item["files"]) == ("OUT-001", "SNAP-001", "won", ["a.docx"])
    assert item["snapshot_sha256"] == "ab" * 32
    run(repo, "outcome", "--id", "bid-one", "--snapshot", "SNAP-001", "--result", "lost")
    assert run(repo, "outcome", "--id", "bid-one", "--list") == 0
    assert "OUT-002" in capsys.readouterr().out


@pytest.mark.parametrize(
    "extra",
    [
        ["--snapshot", "SNAP-009", "--result", "won"],
        ["--snapshot", "../x", "--result", "won"],
        ["--snapshot", "SNAP-001", "--result", "approved"],
        ["--result", "won"],
        ["--snapshot", "SNAP-001", "--result", "won", "--note", "x" * 501],
    ],
)
def test_a_bad_outcome_is_refused_and_nothing_is_written(repo, with_snapshot, extra):
    assert run(repo, "outcome", "--id", "bid-one", *extra) == 2
    assert Workbench("bid-one", repo).ws.read("outcomes.json", {"outcomes": []})["outcomes"] == []


def test_an_outcome_never_changes_the_snapshot_or_the_canonical_version(repo, with_snapshot):
    before = (
        with_snapshot.ws.path("exports/SNAP-001.json").read_bytes(),
        with_snapshot.ws.store.load_current().version,
    )
    run(repo, "outcome", "--id", "bid-one", "--snapshot", "SNAP-001", "--result", "lost")
    after = (with_snapshot.ws.path("exports/SNAP-001.json").read_bytes(), with_snapshot.ws.store.load_current().version)
    assert before == after


# ----- reset -----
def test_reset_inputs_lists_first_then_needs_the_typed_phrase(repo, bundle, capsys):
    stock(repo, bundle)
    (repo / "inputs" / "README.md").write_text("keep", encoding="utf-8")
    (repo / "inputs" / "rfp" / ".gitkeep").write_text("", encoding="utf-8")
    assert run(repo, "reset", "--what", "inputs") == 2
    out = capsys.readouterr().out
    assert "This would delete 2 item(s)" in out and "Nothing was deleted" in out
    assert run(repo, "reset", "--what", "inputs", "--confirm", "yes") == 2
    assert len(list((repo / "inputs" / "rfp").iterdir())) == 2
    assert run(repo, "reset", "--what", "inputs", "--confirm", "reset inputs") == 0
    assert [p.name for p in (repo / "inputs" / "rfp").iterdir()] == [".gitkeep"]
    assert (repo / "inputs" / "README.md").read_text(encoding="utf-8") == "keep"


def test_reset_engagement_needs_its_own_phrase_and_clears_only_that_engagement(repo, capsys):
    run(repo, "setup", "--id", "bid-one")
    run(repo, "setup", "--id", "bid-two")
    assert run(repo, "reset", "--what", "engagement", "--id", "bid-one", "--confirm", "reset inputs") == 2
    assert (repo / "engagements" / "bid-one").is_dir()
    assert run(repo, "reset", "--what", "engagement", "--id", "bid-one", "--confirm", "reset engagement bid-one") == 0
    assert not (repo / "engagements" / "bid-one").exists() and (repo / "engagements" / "bid-two").is_dir()


def test_reset_refuses_the_tracked_demo_and_paths_that_escape(repo, capsys):
    (repo / "engagements" / "synthetic-demo").mkdir()
    assert (
        run(
            repo,
            "reset",
            "--what",
            "engagement",
            "--id",
            "synthetic-demo",
            "--confirm",
            "reset engagement synthetic-demo",
        )
        == 2
    )
    assert (repo / "engagements" / "synthetic-demo").is_dir()
    assert run(repo, "reset", "--what", "engagement", "--id", "../..", "--confirm", "reset engagement ../..") == 2
    assert "not a valid engagement id" in capsys.readouterr().out
    assert repo.is_dir()


def test_reset_refuses_a_link(repo, tmp_path, capsys):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep", encoding="utf-8")
    (repo / "inputs" / "rfp").mkdir(parents=True)
    link = repo / "inputs" / "rfp" / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("this account cannot create symbolic links")
    assert run(repo, "reset", "--what", "inputs", "--confirm", "reset inputs") == 2
    assert (outside / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_reset_refuses_a_file_tracked_by_git(tmp_path):
    repo = tmp_path / "repo"
    (repo / "inputs" / "rfp").mkdir(parents=True)
    (repo / "engagements").mkdir()
    tracked = repo / "inputs" / "rfp" / "tracked.txt"
    tracked.write_text("x", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)  # noqa: S607
    subprocess.run(["git", "add", "-f", "inputs/rfp/tracked.txt"], cwd=repo, check=True)  # noqa: S607
    assert run(repo, "reset", "--what", "inputs", "--confirm", "reset inputs") == 2
    assert tracked.is_file()


def test_the_module_entry_point_dispatches_the_verbs(repo):
    done = subprocess.run(
        [sys.executable, "-m", "engines.workbench", "status", "--id", "nope"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 2 or "Run setup first" in done.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are a Windows feature")
def test_reset_refuses_a_junction_and_leaves_its_target_alone(repo, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep", encoding="utf-8")
    (repo / "inputs" / "rfp").mkdir(parents=True)
    junction = repo / "inputs" / "rfp" / "linked"
    made = subprocess.run(  # noqa: S603
        ["cmd", "/c", "mklink", "/J", str(junction), str(outside)],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )
    assert made.returncode == 0, made.stderr
    try:
        assert run(repo, "reset", "--what", "inputs", "--confirm", "reset inputs") == 2
        assert (outside / "keep.txt").read_text(encoding="utf-8") == "keep"
    finally:
        subprocess.run(["cmd", "/c", "rmdir", str(junction)], check=False)  # noqa: S603, S607  removes the link only


def test_review_without_a_snapshot_says_to_export_first(repo, capsys):
    run(repo, "setup", "--id", "bid-one")
    capsys.readouterr()
    assert run(repo, "review", "--id", "bid-one") == 2
    assert "Run export first" in capsys.readouterr().out
    assert run(repo, "review", "--id", "bid-one", "--snapshot", "SNAP-001") == 2


# ----- start (guided first run) -----
@pytest.fixture
def start_repo(repo):
    shutil.copytree(ROOT / "config" / "packs", repo / "config" / "packs")
    return repo


@pytest.fixture
def stubbed_stages(monkeypatch):
    """Record the estimate and export calls so the solver does not run."""
    calls = []
    monkeypatch.setattr(cli, "estimate", lambda root, args: calls.append(("estimate", args.id, args.time_limit)) or 0)
    monkeypatch.setattr(cli, "export", lambda root, args: calls.append(("export", args.id, args.audience)) or 0)
    return calls


def test_start_stops_before_creating_anything_when_a_check_fails(repo, capsys):
    assert run(repo, "start") == 2  # this repository has no packs folder
    out = capsys.readouterr().out
    assert "FAIL solution pack present" in out and "Nothing was created" in out
    assert not (repo / "engagements" / "first-run").exists()


def test_start_runs_the_made_up_bundle_through_the_stages_and_leaves_inputs_alone(start_repo, stubbed_stages, capsys):
    mine = start_repo / "inputs" / "rfp"
    mine.mkdir(parents=True)
    (mine / "mine.txt").write_text("ZZ-SEED-START-1", encoding="utf-8")
    assert run(start_repo, "start") == 0
    out = capsys.readouterr().out
    assert "Created the throwaway engagement 'first-run'" in out
    assert "For this demo only, all were marked accepted by the script" in out
    assert "needs-ocr" in out  # the scanned file is reported, not read
    assert stubbed_stages == [("estimate", "first-run", 15.0), ("export", "first-run", "internal")]
    assert Workbench("first-run", start_repo).intake.view()["sources"]
    assert [p.name for p in mine.iterdir()] == ["mine.txt"]
    assert (mine / "mine.txt").read_text(encoding="utf-8") == "ZZ-SEED-START-1"
    assert "ZZ-SEED-START-1" not in out


def test_start_never_changes_an_engagement_that_already_exists(start_repo, stubbed_stages, capsys):
    assert run(start_repo, "start") == 0
    before = sorted(p.name for p in (start_repo / "engagements" / "first-run").rglob("*"))
    stubbed_stages.clear()
    capsys.readouterr()
    assert run(start_repo, "start") == 2
    assert "already exists, so nothing was changed" in capsys.readouterr().out
    assert stubbed_stages == []
    assert sorted(p.name for p in (start_repo / "engagements" / "first-run").rglob("*")) == before


def test_start_refuses_the_tracked_demo_id(start_repo, stubbed_stages):
    assert run(start_repo, "start", "--id", "synthetic-demo") == 2
    assert stubbed_stages == []
