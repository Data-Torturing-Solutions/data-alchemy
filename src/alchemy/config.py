"""Configuration: reads ``alchemy.toml`` and resolves paths.

Lookup order for the config file: ``$ALCHEMY_CONFIG``, then ``alchemy.toml`` in the
current directory or any parent, then the repo root next to ``src/``.

Mode: ``$ALCHEMY_MODE`` (``live`` or ``replay``); default ``replay`` so that the
on-stage path never touches the network unless asked to.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from alchemy import __version__

MODES = ("live", "replay")


def _find_config() -> Path:
    env = os.environ.get("ALCHEMY_CONFIG")
    if env:
        return Path(env).resolve()
    here = Path.cwd().resolve()
    for d in (here, *here.parents):
        if (d / "alchemy.toml").is_file():
            return d / "alchemy.toml"
    repo = Path(__file__).resolve().parents[2]
    return repo / "alchemy.toml"


@dataclass
class Config:
    path: Path
    data: dict[str, Any]
    root: Path = field(init=False)

    def __post_init__(self) -> None:
        self.root = self.path.parent

    # -- generic access -------------------------------------------------
    def get(self, dotted: str, default: Any = None) -> Any:
        cur: Any = self.data
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def source(self, key: str) -> dict[str, Any]:
        return dict(self.data.get("sources", {}).get(key, {}))

    def path_for(self, key: str) -> Path:
        p = Path(self.get(f"paths.{key}", f"data/{key}"))
        return p if p.is_absolute() else self.root / p

    # -- common paths ---------------------------------------------------
    @property
    def raw_dir(self) -> Path:
        return self.path_for("raw")

    @property
    def snapshot_dir(self) -> Path:
        return self.path_for("snapshot")

    @property
    def cache_dir(self) -> Path:
        return self.path_for("cache")

    @property
    def user_agent(self) -> str:
        ua = self.get("project.user_agent", "data-alchemy-demo/{version}")
        return ua.format(version=__version__)

    @property
    def mode(self) -> str:
        m = os.environ.get("ALCHEMY_MODE", "replay").strip().lower()
        if m not in MODES:
            raise ValueError(f"ALCHEMY_MODE must be one of {MODES}, got {m!r}")
        return m


def load(path: str | os.PathLike[str] | None = None) -> Config:
    p = Path(path).resolve() if path else _find_config()
    with open(p, "rb") as fh:
        data = tomllib.load(fh)
    return Config(path=p, data=data)
