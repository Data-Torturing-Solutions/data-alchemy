"""Shared fixtures. Every test runs offline. Tests that need the committed snapshot or the
outputs of `make replay` (data/silver, data/gold) skip when those are absent."""

from __future__ import annotations

import copy
import gzip
import shutil
from pathlib import Path

import pytest

from alchemy import config as config_mod

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data" / "snapshot"


@pytest.fixture(scope="session")
def cfg():
    return config_mod.load(ROOT / "alchemy.toml")


def cfg_with(cfg, **overrides):
    """A Config copy with dotted keys overridden, e.g. cfg_with(cfg, **{"paths.reports": "/tmp/x"})."""
    data = copy.deepcopy(cfg.data)
    for dotted, value in overrides.items():
        cur = data
        *parents, last = dotted.split(".")
        for p in parents:
            cur = cur.setdefault(p, {})
        cur[last] = value
    return config_mod.Config(path=cfg.path, data=data)


def snapshot_file(pattern: str) -> Path:
    hits = sorted(SNAPSHOT.glob(pattern))
    if not hits:
        pytest.skip(f"snapshot file {pattern} not present")
    return hits[-1]


@pytest.fixture(scope="session")
def ungz(tmp_path_factory):
    """Decompress a snapshot .gz into a temp dir and return the path."""
    out_dir = tmp_path_factory.mktemp("snap")

    def _ungz(pattern: str) -> Path:
        src = snapshot_file(pattern)
        dst = out_dir / src.name.removesuffix(".gz")
        if not dst.exists():
            with gzip.open(src, "rb") as f, open(dst, "wb") as g:
                shutil.copyfileobj(f, g)
        return dst

    return _ungz


def need(path: Path) -> Path:
    if not path.exists():
        pytest.skip(f"{path.relative_to(ROOT)} missing: run `make replay` first")
    return path
