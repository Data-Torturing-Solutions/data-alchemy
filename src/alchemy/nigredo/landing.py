"""The raw landing zone: immutable files plus an append-only manifest.

Layout (``cfg.raw_dir``)::

    data/raw/<source>/<run_id>/<file>
    data/raw/<source>/manifest.jsonl     one JSON line per landed file

Manifest line keys (CONTRACT.md): ``run_id, source, url, params, fetched_at, status,
sha256, bytes, path, etag, last_modified`` plus optional ``note``/``from_cache``/``rows``.
``path`` is relative to the raw dir (``<source>/<run_id>/<file>``).

Downstream stages must read raw data only through :func:`latest_run` /
:func:`read_bytes` - never from the network and never from the snapshot directly.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

MANIFEST = "manifest.jsonl"


def new_run_id(now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    return now.strftime("%Y%m%dT%H%M%SZ")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_name(name: str) -> str:
    keep = "-_.=+"
    return "".join(c if c.isalnum() or c in keep else "_" for c in name)


class Landing:
    """Writes files for one (source, run) and appends manifest lines."""

    def __init__(self, raw_dir: Path, source: str, run_id: str | None = None) -> None:
        self.raw_dir = Path(raw_dir)
        self.source = source
        self.run_id = run_id or new_run_id()
        self.run_dir = self.raw_dir / source / self.run_id
        self.manifest_path = self.raw_dir / source / MANIFEST
        self.records: list[dict[str, Any]] = []

    def _record(
        self,
        dest: Path,
        sha: str,
        size: int,
        *,
        url: str,
        params: dict[str, Any] | None,
        status: int | str,
        etag: str | None,
        last_modified: str | None,
        fetched_at: str | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        rec = {
            "run_id": self.run_id,
            "source": self.source,
            "url": url,
            "params": params or {},
            "fetched_at": fetched_at or utc_now_iso(),
            "status": status,
            "sha256": sha,
            "bytes": size,
            "path": dest.relative_to(self.raw_dir).as_posix(),
            "etag": etag,
            "last_modified": last_modified,
        }
        rec.update({k: v for k, v in extra.items() if v is not None})
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.manifest_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=False) + "\n")
        self.records.append(rec)
        return rec

    def _dest(self, name: str) -> Path:
        dest = self.run_dir / safe_name(name)
        if dest.exists():
            raise FileExistsError(f"raw files are immutable; {dest} already exists")
        dest.parent.mkdir(parents=True, exist_ok=True)
        return dest

    def write(self, name: str, content: bytes, **meta: Any) -> dict[str, Any]:
        dest = self._dest(name)
        tmp = dest.with_name(dest.name + ".tmp")
        tmp.write_bytes(content)
        os.replace(tmp, dest)
        os.chmod(dest, 0o444)
        return self._record(dest, sha256_bytes(content), len(content), **meta)

    def adopt(self, name: str, src: Path, **meta: Any) -> dict[str, Any]:
        """Move an already-written temp file (e.g. a streamed filter output) into the run."""
        dest = self._dest(name)
        shutil.move(str(src), dest)
        os.chmod(dest, 0o444)
        return self._record(dest, sha256_file(dest), dest.stat().st_size, **meta)


# -- reading ----------------------------------------------------------------

def read_manifest(raw_dir: Path, source: str) -> list[dict[str, Any]]:
    p = Path(raw_dir) / source / MANIFEST
    if not p.exists():
        return []
    out = []
    with open(p, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


@dataclass
class Run:
    source: str
    run_id: str
    records: list[dict[str, Any]]
    raw_dir: Path

    def path(self, rec: dict[str, Any]) -> Path:
        return self.raw_dir / rec["path"]

    def files(self) -> Iterator[tuple[dict[str, Any], Path]]:
        for rec in self.records:
            yield rec, self.path(rec)

    def find(self, kind: str) -> list[dict[str, Any]]:
        return [r for r in self.records if r.get("kind") == kind]


def runs(raw_dir: Path, source: str) -> list[str]:
    seen: dict[str, None] = {}
    for rec in read_manifest(raw_dir, source):
        seen.setdefault(rec["run_id"], None)
    return sorted(seen)


def latest_run(raw_dir: Path, source: str, *, complete_only: bool = True) -> Run | None:
    """The newest run for ``source``. A run is complete when it has a ``_run`` record
    (written last by every fetcher); ``complete_only=False`` also returns partial runs."""
    recs = read_manifest(raw_dir, source)
    by_run: dict[str, list[dict[str, Any]]] = {}
    for r in recs:
        by_run.setdefault(r["run_id"], []).append(r)
    for run_id in sorted(by_run, reverse=True):
        rs = by_run[run_id]
        done = any(r.get("kind") == "_run" for r in rs)
        if done or not complete_only:
            files = [r for r in rs if r.get("kind") != "_run"]
            # if a file was landed twice in a run (shouldn't happen) keep the last line
            dedup: dict[str, dict[str, Any]] = {}
            for r in files:
                dedup[r["path"]] = r
            return Run(source, run_id, list(dedup.values()), Path(raw_dir))
    return None


def read_bytes(raw_dir: Path, rec: dict[str, Any]) -> bytes:
    return (Path(raw_dir) / rec["path"]).read_bytes()


def finish_run(landing: Landing, summary: dict[str, Any]) -> dict[str, Any]:
    """Append the ``_run`` marker line that makes a run 'complete'."""
    rec = {
        "run_id": landing.run_id,
        "source": landing.source,
        "kind": "_run",
        "finished_at": utc_now_iso(),
        "files": len(landing.records),
        "bytes": sum(r["bytes"] for r in landing.records),
        **summary,
    }
    with open(landing.manifest_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec
