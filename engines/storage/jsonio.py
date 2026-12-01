"""Strict JSON reading and atomic JSON writing."""

import hashlib
import json
import os
import tempfile
from pathlib import Path


class StorageError(Exception):
    """Stored data is missing, inconsistent or cannot be written safely."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise StorageError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _no_constant(name: str) -> None:
    raise StorageError(f"non-standard JSON number {name}")


def parse_strict(data: bytes) -> object:
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys, parse_constant=_no_constant)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise StorageError(f"invalid JSON: {error}") from error


def canonical_bytes(value: object) -> bytes:
    """Deterministic encoding, so equal content always has an equal hash."""
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    return (text + "\n").encode("utf-8")


def write_atomic(path: Path, data: bytes, *, overwrite: bool) -> None:
    """Write a complete file or nothing.

    With overwrite=False the destination is created exclusively through a hard link,
    which fails if the name already exists (NTFS and POSIX file systems).
    """
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, path)
        else:
            try:
                os.link(temporary, path)
            except FileExistsError as error:
                raise StorageError(f"refusing to overwrite {path.name}") from error
    finally:
        temporary.unlink(missing_ok=True)
