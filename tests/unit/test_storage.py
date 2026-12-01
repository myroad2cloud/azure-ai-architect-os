"""Atomic versioned storage, stale-write handling and cross-engagement rejection."""

import json
import os
import subprocess

import pytest
from conftest import NOW, snapshot_data

from engines.model import Approval, CanonicalVersion
from engines.storage import AccessDenied, EngagementStore, StorageError, approval_is_current, jsonio


def parse(data):
    return CanonicalVersion.model_validate_json(json.dumps(data))


def commit_first(store):
    return store.commit(parse(snapshot_data()))


def test_commit_and_load(store):
    ref = commit_first(store)
    assert ref.version == 1
    assert store.load_current().version == 1
    assert store.manifest().state == "draft"


def test_second_version_chains_to_first(store):
    first = commit_first(store)
    second = store.commit(parse(snapshot_data(version=2, parent=first.sha256)))
    assert second.version == 2
    assert store.resolve("canonical/v0001.json").exists()


@pytest.mark.parametrize(("version", "parent"), [(1, None), (3, "0" * 64), (2, "0" * 64)])
def test_stale_or_skipped_write_rejected(store, version, parent):
    commit_first(store)
    with pytest.raises(StorageError, match="stale write"):
        store.commit(parse(snapshot_data(version=version, parent=parent)))
    assert store.manifest().current.version == 1


def test_existing_version_is_never_overwritten(store):
    path = store.resolve("canonical/v0001.json")
    path.write_bytes(b"sentinel")
    with pytest.raises(StorageError, match="refusing to overwrite"):
        commit_first(store)
    assert path.read_bytes() == b"sentinel"
    assert store.manifest().current is None


def test_interrupted_write_leaves_manifest_intact(store, monkeypatch):
    first = commit_first(store)
    before = store.resolve("manifest.json").read_bytes()

    def fail(*_args):
        raise OSError("simulated crash")

    monkeypatch.setattr(jsonio.os, "replace", fail)
    with pytest.raises(OSError, match="simulated crash"):
        store.commit(parse(snapshot_data(version=2, parent=first.sha256)))
    monkeypatch.undo()
    assert store.resolve("manifest.json").read_bytes() == before
    assert not list(store.root.rglob(".tmp-*"))
    assert store.recover().version == 2
    assert store.load_current().version == 2


def test_recover_rejects_orphan_with_wrong_parent(store):
    commit_first(store)
    orphan = jsonio.canonical_bytes(snapshot_data(version=2, parent="0" * 64))
    store.resolve("canonical/v0002.json").write_bytes(orphan)
    with pytest.raises(StorageError, match="does not follow"):
        store.recover()


def test_tampered_canonical_file_detected(store):
    commit_first(store)
    path = store.resolve("canonical/v0001.json")
    path.write_bytes(path.read_bytes().replace(b'"Test"', b'"Edited"'))
    with pytest.raises(StorageError, match="manifest hash"):
        store.load_current()


def test_changed_evidence_file_detected(store):
    commit_first(store)
    store.resolve("inputs/source.txt").write_bytes(b"changed\n")
    with pytest.raises(StorageError, match="input file changed"):
        store.load_current()


def test_missing_evidence_file_rejected(store):
    store.resolve("inputs/source.txt").unlink()
    with pytest.raises(StorageError, match="missing file"):
        commit_first(store)


@pytest.mark.parametrize("locator", ["../test-client-b/inputs/source.txt", "inputs/../../x", "C:/Windows/win.ini"])
def test_evidence_cannot_point_outside_engagement(store, locator):
    data = snapshot_data()
    data["evidence"][0]["locator"] = locator
    with pytest.raises(AccessDenied):
        store.commit(parse(data))


@pytest.mark.parametrize(
    "path",
    [
        "../test-client-b/manifest.json",
        "inputs/../../test-client-b/manifest.json",
        "/etc/passwd",
        "C:/Windows/win.ini",
        "inputs\\..\\..\\x",
        "inputs/file.txt:stream",
        "inputs/NUL",
        "inputs/trailing. ",
        "",
    ],
)
def test_unsafe_paths_rejected(store, path):
    with pytest.raises(AccessDenied):
        store.resolve(path)


@pytest.mark.parametrize("engagement_id", ["..", "a/b", "A-UPPER", "con", "x", "..\\other"])
def test_unsafe_engagement_ids_rejected(tmp_path, engagement_id):
    with pytest.raises(AccessDenied):
        EngagementStore(tmp_path, engagement_id)


def test_other_clients_data_rejected(store):
    with pytest.raises(AccessDenied, match="another engagement"):
        store.commit(parse(snapshot_data(engagement_id="test-client-b")))


def test_copied_manifest_from_other_client_rejected(store, tmp_path):
    other = EngagementStore(tmp_path, "test-client-b")
    other.initialise()
    store.resolve("manifest.json").write_bytes(other.resolve("manifest.json").read_bytes())
    with pytest.raises(AccessDenied):
        store.manifest()


@pytest.mark.skipif(os.name != "nt", reason="NTFS junction test")
def test_junction_to_other_client_rejected(store, tmp_path):
    other = EngagementStore(tmp_path, "test-client-b")
    other.initialise()
    link = store.root / "inputs" / "link"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(other.root)], check=True, capture_output=True)  # noqa: S603, S607
    with pytest.raises(AccessDenied):
        store.resolve("inputs/link/manifest.json")


@pytest.mark.parametrize("payload", [b'{"a":1,"a":2}', b'{"a":NaN}', b"{", b"\xff"])
def test_strict_json(payload):
    with pytest.raises(StorageError):
        jsonio.parse_strict(payload)


def test_approval_binds_to_exact_content(store):
    first = commit_first(store)
    approval = Approval.model_validate_json(
        json.dumps(
            {
                "id": "APV-001",
                "engagement_id": "test-client-a",
                "approval_type": "requirements",
                "decision": "approved",
                "approver": "test approver",
                "scope": "test only",
                "canonical_version": 1,
                "content_sha256": first.sha256,
                "decided_at": NOW,
                "evidence": "test fixture",
            }
        )
    )
    assert approval_is_current(approval, store.manifest())
    store.commit(parse(snapshot_data(version=2, parent=first.sha256)))
    assert not approval_is_current(approval, store.manifest())
