"""Nigredo: polite, reproducible scraping into an immutable raw landing zone.

Public API used by the CLI and by later stages:

* :func:`run_live`   fetch every (or selected) source politely into ``data/raw``;
* :func:`run_replay` materialise ``data/snapshot`` into ``data/raw`` (no network);
* :func:`snapshot`   refresh ``data/snapshot`` from the latest complete live runs;
* :func:`current_run` the run a downstream stage should read for a source
  (replay mode -> the snapshot's run; live mode -> newest complete run).
"""

from __future__ import annotations

import gzip
import importlib
import io
import json
import os
import shutil
import traceback
from dataclasses import dataclass
from typing import Any, Callable

from alchemy.config import Config
from alchemy.nigredo.landing import (
    MANIFEST,
    Landing,
    Run,
    finish_run,
    latest_run,
    read_manifest,
    sha256_bytes,
    utc_now_iso,
)
from alchemy.nigredo.polite import PoliteClient
from alchemy.nigredo.sources import SOURCES

SNAPSHOT_BUDGET_BYTES = 40_000_000
SNAPSHOT_INDEX = "SNAPSHOT.json"


@dataclass
class FetchContext:
    cfg: Config
    client: PoliteClient
    landing: Landing
    settings: dict[str, Any]
    log: Callable[[str], None]


def _resolve(sources: list[str] | None) -> list[str]:
    if not sources:
        return list(SOURCES)
    bad = [s for s in sources if s not in SOURCES]
    if bad:
        raise ValueError(f"unknown source(s) {bad}; choose from {SOURCES}")
    return sources


def run_live(cfg: Config, sources: list[str] | None = None, log: Callable[[str], None] = print,
             client: PoliteClient | None = None) -> dict[str, Any]:
    results: dict[str, Any] = {}
    own = client is None
    client = client or PoliteClient.from_config(cfg, log=log)
    try:
        for key in _resolve(sources):
            mod = importlib.import_module(f"alchemy.nigredo.sources.{key}")
            landing = Landing(cfg.raw_dir, key)
            ctx = FetchContext(cfg, client, landing, cfg.source(key), log)
            log(f"[nigredo] {key}: run {landing.run_id}")
            try:
                summary = mod.fetch(ctx)
            except Exception as e:  # keep other sources going; partial run stays incomplete
                log(f"[nigredo] {key}: FAILED: {e!r}")
                log(traceback.format_exc())
                results[key] = {"error": repr(e), "run_id": landing.run_id}
                continue
            finish_run(landing, {"summary": summary, "mode": "live"})
            results[key] = {"run_id": landing.run_id, "files": len(landing.records),
                            "bytes": sum(r["bytes"] for r in landing.records), **summary}
    finally:
        if own:
            log(f"[nigredo] http stats: {client.stats}")
            client.close()
    return results


# -- snapshot ------------------------------------------------------------------

def _gzip_bytes(data: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as gz:
        gz.write(data)
    return buf.getvalue()


def snapshot(cfg: Config, sources: list[str] | None = None, log: Callable[[str], None] = print,
             budget: int = SNAPSHOT_BUDGET_BYTES) -> dict[str, Any]:
    """Copy the latest complete run of each source into data/snapshot as gzip + manifest."""
    snap = cfg.snapshot_dir
    snap.mkdir(parents=True, exist_ok=True)
    index_path = snap / SNAPSHOT_INDEX
    index = json.loads(index_path.read_text()) if index_path.exists() else {"sources": {}}
    staged: dict[str, tuple[Run, list[tuple[dict[str, Any], bytes]], dict[str, Any] | None]] = {}
    for key in _resolve(sources):
        run = latest_run(cfg.raw_dir, key)
        if run is None:
            log(f"[snapshot] {key}: no complete run in {cfg.raw_dir}; keeping existing snapshot")
            continue
        marker = next((r for r in read_manifest(cfg.raw_dir, key)
                       if r.get("run_id") == run.run_id and r.get("kind") == "_run"), None)
        files = []
        for rec, path in run.files():
            files.append((rec, _gzip_bytes(path.read_bytes())))
        staged[key] = (run, files, marker)

    # size check before touching anything committed
    total = 0
    for key, info in index.get("sources", {}).items():
        if key not in staged:
            total += info.get("gz_bytes", 0)
    for key, (_, files, _) in staged.items():
        total += sum(len(gz) for _, gz in files)
    if total > budget:
        raise RuntimeError(f"snapshot would be {total/1e6:.1f} MB > budget {budget/1e6:.1f} MB; trim config")

    for key, (run, files, marker) in staged.items():
        sdir = snap / key
        if sdir.exists():
            shutil.rmtree(sdir)
        sdir.mkdir(parents=True)
        lines = []
        for rec, gz in files:
            rel = rec["path"] + ".gz"  # <source>/<run_id>/<file>.gz
            out = snap / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(gz)
            lines.append({**rec, "snapshot_path": rel, "snapshot_bytes": len(gz)})
        if marker:
            lines.append(marker)
        with open(sdir / MANIFEST, "w", encoding="utf-8") as fh:
            for line in lines:
                fh.write(json.dumps(line) + "\n")
        index["sources"][key] = {
            "run_id": run.run_id,
            "files": len(files),
            "raw_bytes": sum(r["bytes"] for r, _ in files),
            "gz_bytes": sum(len(gz) for _, gz in files),
            "fetched_from": min((r["fetched_at"] for r, _ in files), default=None),
            "fetched_to": max((r["fetched_at"] for r, _ in files), default=None),
            "summary": (marker or {}).get("summary"),
        }
        log(f"[snapshot] {key}: run {run.run_id}, {len(files)} files, "
            f"{index['sources'][key]['raw_bytes']/1e6:.1f} MB raw -> {index['sources'][key]['gz_bytes']/1e6:.2f} MB gz")
    index["total_gz_bytes"] = sum(v["gz_bytes"] for v in index["sources"].values())
    index["updated_at"] = utc_now_iso()
    index["budget_bytes"] = budget
    index_path.write_text(json.dumps(index, indent=2) + "\n")
    log(f"[snapshot] total {index['total_gz_bytes']/1e6:.2f} MB (budget {budget/1e6:.0f} MB)")
    return index


# -- replay --------------------------------------------------------------------

def snapshot_run_id(cfg: Config, source: str) -> str | None:
    recs = read_manifest(cfg.snapshot_dir, source)
    marker = [r for r in recs if r.get("kind") == "_run"]
    return marker[-1]["run_id"] if marker else (recs[-1]["run_id"] if recs else None)


def run_replay(cfg: Config, sources: list[str] | None = None, log: Callable[[str], None] = print) -> dict[str, Any]:
    """Materialise the committed snapshot into the raw landing zone. Idempotent; no network."""
    results: dict[str, Any] = {}
    for key in _resolve(sources):
        recs = read_manifest(cfg.snapshot_dir, key)
        if not recs:
            log(f"[replay] {key}: not in snapshot, skipped")
            continue
        run_id = snapshot_run_id(cfg, key)
        already = {r["path"] for r in read_manifest(cfg.raw_dir, key) if r.get("run_id") == run_id and "path" in r}
        has_marker = any(r.get("kind") == "_run" and r.get("run_id") == run_id for r in read_manifest(cfg.raw_dir, key))
        manifest = cfg.raw_dir / key / MANIFEST
        manifest.parent.mkdir(parents=True, exist_ok=True)
        written = 0
        with open(manifest, "a", encoding="utf-8") as fh:
            for rec in recs:
                if rec.get("kind") == "_run":
                    continue
                dest = cfg.raw_dir / rec["path"]
                if not dest.exists():
                    data = gzip.decompress((cfg.snapshot_dir / rec["snapshot_path"]).read_bytes())
                    if sha256_bytes(data) != rec["sha256"]:
                        raise RuntimeError(f"snapshot checksum mismatch for {rec['snapshot_path']}")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                    os.chmod(dest, 0o444)
                    written += 1
                if rec["path"] not in already:
                    line = {k: v for k, v in rec.items() if k not in ("snapshot_path", "snapshot_bytes")}
                    line["replayed_at"] = utc_now_iso()
                    fh.write(json.dumps(line) + "\n")
            if not has_marker:
                marker = next((r for r in recs if r.get("kind") == "_run"), {"run_id": run_id, "source": key, "kind": "_run"})
                fh.write(json.dumps({**marker, "mode": "replay", "replayed_at": utc_now_iso()}) + "\n")
        n = sum(1 for r in recs if r.get("kind") != "_run")
        results[key] = {"run_id": run_id, "files": n, "written": written}
        log(f"[replay] {key}: run {run_id}: {n} files ({written} newly materialised)")
    return results


def current_run(cfg: Config, source: str, mode: str | None = None) -> Run | None:
    """The run downstream stages should read. Replay -> the snapshot's run (materialised
    in data/raw by :func:`run_replay`); live -> the newest complete run."""
    mode = mode or cfg.mode
    if mode == "replay":
        rid = snapshot_run_id(cfg, source)
        if rid is None:
            return None
        recs = [r for r in read_manifest(cfg.raw_dir, source) if r.get("run_id") == rid and r.get("kind") != "_run"]
        if not recs:
            raise RuntimeError(f"{source}: snapshot run {rid} not materialised; run `alchemy nigredo --mode replay`")
        dedup = {r["path"]: r for r in recs}
        return Run(source, rid, list(dedup.values()), cfg.raw_dir)
    return latest_run(cfg.raw_dir, source)
