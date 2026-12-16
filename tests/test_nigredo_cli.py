"""CLI: stage dispatch convention and offline replay command."""

from __future__ import annotations

import sys
import types

from typer.testing import CliRunner

from alchemy import cli


def test_stage_dispatch_passes_extra_args(monkeypatch):
    seen = {}

    def run(cfg, argv):
        seen["argv"] = argv
        seen["cfg"] = cfg
        return 3

    fake = types.ModuleType("alchemy.citrinitas")
    fake.run = run
    monkeypatch.setitem(sys.modules, "alchemy.citrinitas", fake)
    res = CliRunner().invoke(cli.app, ["citrinitas", "--threshold", "0.9", "extra"])
    assert res.exit_code == 3
    assert seen["argv"] == ["--threshold", "0.9", "extra"]
    assert seen["cfg"].path.name == "alchemy.toml"


def test_version():
    res = CliRunner().invoke(cli.app, ["version"])
    assert res.exit_code == 0 and res.stdout.strip()
