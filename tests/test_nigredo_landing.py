"""Landing zone, snapshot and replay round trip, plus integrity of the committed snapshot."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from alchemy import config, nigredo
from alchemy.nigredo.landing import Landing, finish_run, latest_run, read_manifest

REPO = Path(__file__).resolve().parents[1]


def _force_remove(func, path, _exc):
    """rmtree helper: Windows will not delete a read-only file, so make it writable and retry."""
    os.chmod(path, 0o666)
    func(path)
MANIFEST_KEYS = {"run_id", "source", "url", "params", "fetched_at", "status", "sha256", "bytes", "path",
                 "etag", "last_modified"}


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    (tmp_path / "alchemy.toml").write_text('[paths]\nraw = "raw"\nsnapshot = "snap"\ncache = "cache"\n')
    monkeypatch.delenv("ALCHEMY_MODE", raising=False)
    return config.load(tmp_path / "alchemy.toml")


def test_landing_writes_immutable_files_and_manifest(cfg):
    land = Landing(cfg.raw_dir, "demo", run_id="20260101T000000Z")
    rec = land.write("a b.json", b'{"x": 1}', url="https://example.invalid/a", params={"q": 1},
                     status=200, etag='"e"', last_modified=None, kind="thing")
    assert MANIFEST_KEYS <= rec.keys()
    assert rec["path"] == "demo/20260101T000000Z/a_b.json"
    assert rec["sha256"] == hashlib.sha256(b'{"x": 1}').hexdigest()
    with pytest.raises(FileExistsError):
        land.write("a b.json", b"again", url="u", params={}, status=200, etag=None, last_modified=None)
    # not complete until the _run marker is written
    assert latest_run(cfg.raw_dir, "demo") is None
    finish_run(land, {"summary": {}})
    run = latest_run(cfg.raw_dir, "demo")
    assert run and run.run_id == "20260101T000000Z" and len(run.records) == 1


def test_snapshot_and_replay_round_trip(cfg, monkeypatch):
    for rid, body in (("20260101T000000Z", b"old"), ("20260102T000000Z", b"new" * 1000)):
        land = Landing(cfg.raw_dir, "fsa", run_id=rid)
        land.write("f.xml", body, url="https://example.invalid/f", params={}, status=200, etag=None,
                   last_modified=None, kind="establishments_xml")
        finish_run(land, {"summary": {"n": 1}})
    idx = nigredo.snapshot(cfg, ["fsa"], log=lambda m: None)
    assert idx["sources"]["fsa"]["run_id"] == "20260102T000000Z"
    gz = cfg.snapshot_dir / "fsa" / "20260102T000000Z" / "f.xml.gz"
    assert gzip.decompress(gz.read_bytes()) == b"new" * 1000

    # wipe raw; replay must rebuild it from the snapshot without network
    shutil.rmtree(cfg.raw_dir, onexc=_force_remove)  # replay makes landed files read-only
    res = nigredo.run_replay(cfg, ["fsa"], log=lambda m: None)
    assert res["fsa"]["written"] == 1
    again = nigredo.run_replay(cfg, ["fsa"], log=lambda m: None)
    assert again["fsa"]["written"] == 0  # idempotent
    lines = read_manifest(cfg.raw_dir, "fsa")
    assert sum(1 for line in lines if line.get("kind") != "_run") == 1
    run = nigredo.current_run(cfg, "fsa", "replay")
    assert run.run_id == "20260102T000000Z"
    rec, path = next(run.files())
    assert path.read_bytes() == b"new" * 1000

    # snapshot budget is enforced
    with pytest.raises(RuntimeError):
        nigredo.snapshot(cfg, ["fsa"], log=lambda m: None, budget=10)


def test_replay_detects_tampering(cfg):
    land = Landing(cfg.raw_dir, "companies_house", run_id="20260101T000000Z")
    land.write("t.csv", b"real", url="u", params={}, status=200, etag=None, last_modified=None)
    finish_run(land, {})
    nigredo.snapshot(cfg, ["companies_house"], log=lambda m: None)
    shutil.rmtree(cfg.raw_dir, onexc=_force_remove)  # replay makes landed files read-only
    (cfg.snapshot_dir / "companies_house" / "20260101T000000Z" / "t.csv.gz").write_bytes(gzip.compress(b"fake"))
    with pytest.raises(RuntimeError, match="checksum"):
        nigredo.run_replay(cfg, ["companies_house"], log=lambda m: None)


# -- the committed snapshot ----------------------------------------------------------

SNAP = REPO / "data" / "snapshot"


@pytest.mark.skipif(not (SNAP / "SNAPSHOT.json").exists(), reason="no committed snapshot")
def test_committed_snapshot_is_complete_small_and_consistent():
    idx = json.loads((SNAP / "SNAPSHOT.json").read_text())
    assert set(idx["sources"]) == {"fsa", "companies_house"}
    total = sum(p.stat().st_size for p in SNAP.rglob("*") if p.is_file())
    assert total < 40_000_000
    for source in idx["sources"]:
        recs = read_manifest(SNAP, source)
        assert any(r.get("kind") == "_run" for r in recs), source
        files = [r for r in recs if r.get("kind") != "_run"]
        assert files and len({r["run_id"] for r in files}) == 1
        for r in files:
            assert MANIFEST_KEYS <= r.keys()
            data = gzip.decompress((SNAP / r["snapshot_path"]).read_bytes())
            assert hashlib.sha256(data).hexdigest() == r["sha256"], r["snapshot_path"]
            assert len(data) == r["bytes"]
