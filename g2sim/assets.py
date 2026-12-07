"""Fetch AgiBot's G2 files at pinned commits and check each one's sha256.

The files are not committed to this repository (see NOTICE.md). The lock file
`assets.lock.json` names every file, the commit it comes from, its size and its
sha256. `fetch` writes a file into place only after its bytes match the lock.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import urllib.request
from typing import Any, Callable, Iterable

LOCK_PATH = pathlib.Path(__file__).parent.parent / "assets.lock.json"
URLS = {
    "huggingface-dataset": "https://huggingface.co/datasets/{repo}/resolve/{commit}/{src}",
    "github": "https://raw.githubusercontent.com/{repo}/{commit}/{src}",
}
# This repository's layer over AgiBot's robot.usda (an adaptation of it, so CC BY-NC-SA
# 4.0): it makes base_link the articulation root. It must sit beside the
# G2_crsB_omnipicker folder.
WRAPPER_NAME = "g2_base_root.usda"
WRAPPER_SOURCE = pathlib.Path(__file__).parent / "data" / WRAPPER_NAME
_COMMIT = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_CHUNK = 1 << 20


class LockError(ValueError):
    """The lock file is not something this module will download from."""


class ChecksumError(RuntimeError):
    """A download did not match the size or sha256 in the lock."""


def load_lock(path: os.PathLike | str = LOCK_PATH) -> dict[str, Any]:
    lock = json.loads(pathlib.Path(path).read_text())
    validate_lock(lock)
    return lock


def validate_lock(lock: dict[str, Any]) -> None:
    seen: set[str] = set()
    for name, source in lock.get("sources", {}).items():
        if source.get("kind") not in URLS:
            raise LockError(f"{name}: kind must be one of {sorted(URLS)}")
        if not _COMMIT.fullmatch(str(source.get("commit", ""))):
            raise LockError(f"{name}: commit must be a full 40-character sha, not a branch or tag")
        for entry in source.get("files", []):
            dest = str(entry.get("dest", ""))
            parts = pathlib.PurePosixPath(dest).parts
            if not dest or "\\" in dest or dest.startswith("/") or ".." in parts:
                raise LockError(f"{name}: dest {dest!r} must be a relative path inside the asset folder")
            if dest in seen:
                raise LockError(f"{name}: dest {dest!r} is listed twice")
            seen.add(dest)
            if not _SHA256.fullmatch(str(entry.get("sha256", ""))):
                raise LockError(f"{name}: {dest}: sha256 must be 64 lowercase hex characters")
            if not isinstance(entry.get("size"), int) or entry["size"] <= 0:
                raise LockError(f"{name}: {dest}: size must be a positive number of bytes")


def url_for(source: dict[str, Any], entry: dict[str, Any]) -> str:
    return URLS[source["kind"]].format(repo=source["repo"], commit=source["commit"], src=entry["src"])


def _problem(path: pathlib.Path, entry: dict[str, Any]) -> str | None:
    if not path.is_file():
        return "missing"
    size = path.stat().st_size
    if size != entry["size"]:
        return f"size {size}, lock says {entry['size']}"
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(_CHUNK), b""):
            digest.update(block)
    if digest.hexdigest() != entry["sha256"]:
        return f"sha256 {digest.hexdigest()}, lock says {entry['sha256']}"
    return None


def _selected(lock: dict[str, Any], sources: Iterable[str] | None):
    names = list(lock["sources"]) if sources is None else list(sources)
    unknown = [n for n in names if n not in lock["sources"]]
    if unknown:
        raise LockError(f"unknown source {unknown}; the lock has {sorted(lock['sources'])}")
    for name in names:
        for entry in lock["sources"][name]["files"]:
            yield lock["sources"][name], entry


def verify(
    lock: dict[str, Any], root: os.PathLike | str, sources: Iterable[str] | None = None
) -> list[tuple[str, str]]:
    """(dest, what is wrong) for every file that is missing or differs from the lock."""
    validate_lock(lock)
    root = pathlib.Path(root)
    problems = []
    for _, entry in _selected(lock, sources):
        problem = _problem(root / entry["dest"], entry)
        if problem:
            problems.append((entry["dest"], problem))
    return problems


def fetch(
    lock: dict[str, Any],
    root: os.PathLike | str,
    open_url: Callable[[str], Any] = urllib.request.urlopen,
    sources: Iterable[str] | None = None,
) -> list[tuple[str, str]]:
    """Download what is missing or wrong. Returns (dest, "present" | "downloaded")."""
    validate_lock(lock)
    root = pathlib.Path(root)
    done = []
    for source, entry in list(_selected(lock, sources)):
        target = root / entry["dest"]
        if _problem(target, entry) is None:
            done.append((entry["dest"], "present"))
            continue
        created = []
        for parent in reversed(target.parents):
            if not parent.exists():
                parent.mkdir()
                created.append(parent)
        part = target.with_name(target.name + ".part")
        try:
            digest, size = hashlib.sha256(), 0
            with open_url(url_for(source, entry)) as response, part.open("wb") as out:
                for block in iter(lambda: response.read(_CHUNK), b""):
                    digest.update(block)
                    size += len(block)
                    out.write(block)
            if size != entry["size"]:
                raise ChecksumError(f"{entry['dest']}: downloaded size {size}, lock says {entry['size']}")
            if digest.hexdigest() != entry["sha256"]:
                raise ChecksumError(
                    f"{entry['dest']}: downloaded sha256 {digest.hexdigest()}, lock says {entry['sha256']}"
                )
            os.replace(part, target)
        except BaseException:
            part.unlink(missing_ok=True)
            for parent in reversed(created):  # leave no empty folders behind
                try:
                    parent.rmdir()
                except OSError:
                    break
            raise
        done.append((entry["dest"], "downloaded"))
    return done


def install_wrapper(root: os.PathLike | str) -> pathlib.Path:
    """Copy the wrapper layer into the asset folder, beside AgiBot's robot folder."""
    target = pathlib.Path(root) / WRAPPER_NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(WRAPPER_SOURCE.read_text())
    return target
