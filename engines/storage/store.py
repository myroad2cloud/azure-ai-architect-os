"""Engagement-scoped storage.

A store object is bound to exactly one engagement. It refuses paths outside that
engagement and records that belong to another one. This is an application-level
control only: it does NOT stop another process, script or user from reading the
files. See SECURITY.md.
"""

import re
from pathlib import Path

from pydantic import ValidationError

from engines.model.records import (
    SCHEMA_VERSION,
    Approval,
    ApprovalDecision,
    CanonicalVersion,
    LifecycleState,
    Manifest,
    VersionRef,
)
from engines.storage.jsonio import StorageError, canonical_bytes, parse_strict, sha256_bytes, write_atomic

ENGAGEMENT_ID = re.compile(r"[a-z0-9][a-z0-9-]{2,63}")
RESERVED = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?", re.IGNORECASE)
AREAS = ("inputs", "canonical", "evidence", "approvals", "validation", "outputs/internal", "outputs/customer")


class AccessDenied(StorageError):
    """A path or record falls outside the engagement this store is bound to."""


class EngagementStore:
    def __init__(self, engagements_root: Path, engagement_id: str) -> None:
        if not ENGAGEMENT_ID.fullmatch(engagement_id) or RESERVED.fullmatch(engagement_id):
            raise AccessDenied(f"invalid engagement id {engagement_id!r}")
        base = Path(engagements_root).resolve()
        root = base / engagement_id
        if root.exists() and root.resolve() != root:
            raise AccessDenied("engagement directory is a link to another location")
        self.engagement_id = engagement_id
        self.root = root

    def resolve(self, relative: str) -> Path:
        """Return the absolute path for a relative path inside this engagement."""
        parts = relative.split("/")
        for part in parts:
            if (
                part in ("", ".", "..")
                or "\\" in part
                or ":" in part  # drive letters and NTFS alternate data streams
                or part != part.rstrip(". ")
                or RESERVED.fullmatch(part)
            ):
                raise AccessDenied(f"unsafe path {relative!r}")
        target = self.root.joinpath(*parts).resolve()
        # resolve() follows symlinks and junctions, so a link that escapes is caught here.
        if not target.is_relative_to(self.root):
            raise AccessDenied(f"path leaves the engagement: {relative!r}")
        return target

    def initialise(self) -> Manifest:
        manifest_path = self.resolve("manifest.json")
        if manifest_path.exists():
            raise StorageError("engagement already initialised")
        for area in AREAS:
            self.resolve(area).mkdir(parents=True, exist_ok=True)
        manifest = Manifest(
            schema_version=SCHEMA_VERSION,
            engagement_id=self.engagement_id,
            state=LifecycleState.DRAFT,
            current=None,
        )
        write_atomic(manifest_path, canonical_bytes(manifest.model_dump(mode="json")), overwrite=False)
        return manifest

    def _read(self, relative: str) -> bytes:
        try:
            return self.resolve(relative).read_bytes()
        except FileNotFoundError as error:
            raise StorageError(f"missing file {relative}") from error

    def manifest(self) -> Manifest:
        data = self._read("manifest.json")
        parse_strict(data)
        try:
            manifest = Manifest.model_validate_json(data)
        except ValidationError as error:
            raise StorageError(f"invalid manifest: {error}") from error
        if manifest.engagement_id != self.engagement_id:
            raise AccessDenied("manifest belongs to another engagement")
        return manifest

    @staticmethod
    def _version_path(version: int) -> str:
        return f"canonical/v{version:04d}.json"

    def _parse_version(self, data: bytes) -> CanonicalVersion:
        parse_strict(data)
        try:
            snapshot = CanonicalVersion.model_validate_json(data)
        except ValidationError as error:
            raise StorageError(f"invalid canonical version: {error}") from error
        if snapshot.engagement.id != self.engagement_id:
            raise AccessDenied("canonical version belongs to another engagement")
        return snapshot

    def load_current(self) -> CanonicalVersion:
        current = self.manifest().current
        if current is None:
            raise StorageError("no canonical version yet")
        data = self._read(self._version_path(current.version))
        if sha256_bytes(data) != current.sha256:
            raise StorageError("canonical file does not match the manifest hash")
        snapshot = self._parse_version(data)
        if snapshot.version != current.version:
            raise StorageError("canonical version number does not match the manifest")
        self._verify_evidence_files(snapshot)
        return snapshot

    def _verify_evidence_files(self, snapshot: CanonicalVersion) -> None:
        for item in snapshot.evidence:
            if item.kind == "input-file" and sha256_bytes(self._read(item.locator)) != item.sha256:
                raise StorageError(f"{item.id}: input file changed since it was recorded")

    def commit(self, snapshot: CanonicalVersion) -> VersionRef:
        """Save the next immutable version and advance the manifest."""
        # Revalidate: model_copy/model_construct can bypass validators.
        snapshot = self._parse_version(canonical_bytes(snapshot.model_dump(mode="json", warnings="error")))
        manifest = self.manifest()
        expected = 1 if manifest.current is None else manifest.current.version + 1
        parent = None if manifest.current is None else manifest.current.sha256
        if snapshot.version != expected or snapshot.parent_sha256 != parent:
            raise StorageError(f"stale write: expected version {expected} based on the current hash")
        self._verify_evidence_files(snapshot)
        data = canonical_bytes(snapshot.model_dump(mode="json"))
        # Exclusive creation means only one writer can claim a version number.
        write_atomic(self.resolve(self._version_path(expected)), data, overwrite=False)
        return self._advance(manifest, VersionRef(version=expected, sha256=sha256_bytes(data)))

    def _advance(self, manifest: Manifest, ref: VersionRef) -> VersionRef:
        # A new version always returns to draft: earlier approvals no longer apply.
        updated = Manifest(
            schema_version=manifest.schema_version,
            engagement_id=manifest.engagement_id,
            state=LifecycleState.DRAFT,
            current=ref,
        )
        write_atomic(self.resolve("manifest.json"), canonical_bytes(updated.model_dump(mode="json")), overwrite=True)
        return ref

    def recover(self) -> VersionRef:
        """Adopt a version file written just before an interrupted manifest update."""
        manifest = self.manifest()
        expected = 1 if manifest.current is None else manifest.current.version + 1
        parent = None if manifest.current is None else manifest.current.sha256
        data = self._read(self._version_path(expected))
        snapshot = self._parse_version(data)
        if snapshot.version != expected or snapshot.parent_sha256 != parent:
            raise StorageError("orphaned version does not follow the current version; inspect it manually")
        self._verify_evidence_files(snapshot)
        return self._advance(manifest, VersionRef(version=expected, sha256=sha256_bytes(data)))


def approval_is_current(approval: Approval, manifest: Manifest) -> bool:
    """True only for an approval of exactly the current content of this engagement."""
    return (
        manifest.current is not None
        and approval.decision == ApprovalDecision.APPROVED
        and approval.engagement_id == manifest.engagement_id
        and approval.canonical_version == manifest.current.version
        and approval.content_sha256 == manifest.current.sha256
    )
