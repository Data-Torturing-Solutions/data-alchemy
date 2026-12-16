"""``alchemy`` command line.

Nigredo commands are implemented here. Later stages are dispatched by convention
(see docs/CONTRACT.md, "CLI dispatch"): ``alchemy <stage> [args...]`` imports
``alchemy.<module>`` and calls ``run(cfg, argv) -> int | None`` with any extra args.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from alchemy import __version__
from alchemy import config as config_mod

app = typer.Typer(add_completion=False, no_args_is_help=True,
                  help="Data Alchemy: turn lead (messy UK open data) into gold.")
console = Console(stderr=True)

PASSTHROUGH = {"allow_extra_args": True, "ignore_unknown_options": True}

# command name -> (module, description)
STAGES = {
    "albedo": ("alchemy.albedo", "normalise dates, names, addresses, units -> silver"),
    "citrinitas": ("alchemy.citrinitas", "dedupe + link records across sources"),
    "rubedo": ("alchemy.rubedo", "Parquet + Iceberg + DuckDB + dbt -> gold"),
    "assay": ("alchemy.assay", "test our numbers against official statistics"),
    "explore": ("alchemy.rubedo.explore", "open DuckDB UI / shell on the gold tables"),
    "export-worker-content": ("alchemy.export_worker_content", "write worker/content/activities.json"),
}
PIPELINE = ["albedo", "citrinitas", "rubedo", "assay", "export-worker-content"]


def _log(msg: str) -> None:
    console.print(msg, markup=False, highlight=False)


def _cfg(mode: str | None = None):
    if mode:
        os.environ["ALCHEMY_MODE"] = mode
    return config_mod.load()


def _dispatch(stage: str, argv: list[str]) -> int:
    module, _ = STAGES[stage]
    try:
        mod = importlib.import_module(module)
    except ModuleNotFoundError as e:
        if e.name and module.startswith(e.name):
            _log(f"[{stage}] not implemented yet ({module} missing)")
            return 2
        raise
    run = getattr(mod, "run", None)
    if run is None:
        _log(f"[{stage}] {module} has no run(cfg, argv)")
        return 2
    rc = run(_cfg(), argv)
    return int(rc or 0)


def _make_stage_cmd(stage: str, help_text: str):
    def cmd(ctx: typer.Context) -> None:
        raise typer.Exit(_dispatch(stage, list(ctx.args)))
    cmd.__doc__ = help_text
    app.command(stage, context_settings=PASSTHROUGH, help=help_text)(cmd)


for _name, (_mod, _help) in STAGES.items():
    _make_stage_cmd(_name, _help)


@app.command()
def version() -> None:
    """Print the package version."""
    print(__version__)


@app.command()
def nigredo(
    mode: str = typer.Option(None, "--mode", "-m", help="live | replay (default: $ALCHEMY_MODE or replay)"),
    source: Optional[list[str]] = typer.Option(None, "--source", "-s", help="limit to source(s); repeatable"),
) -> None:
    """Land raw data: live = polite scrape, replay = materialise data/snapshot (offline)."""
    from alchemy import nigredo as ng

    cfg = _cfg(mode)
    mode = cfg.mode
    if mode == "live":
        res = ng.run_live(cfg, source, log=_log)
    else:
        res = ng.run_replay(cfg, source, log=_log)
    _summary_table(res, f"nigredo ({mode})")
    if any("error" in v for v in res.values()):
        raise typer.Exit(1)


@app.command()
def snapshot(
    source: Optional[list[str]] = typer.Option(None, "--source", "-s", help="limit to source(s); repeatable"),
) -> None:
    """Refresh data/snapshot from the latest complete live run of each source."""
    from alchemy import nigredo as ng

    idx = ng.snapshot(_cfg(), source, log=_log)
    print(json.dumps({k: {kk: v[kk] for kk in ("run_id", "files", "raw_bytes", "gz_bytes")}
                      for k, v in idx["sources"].items()} | {"total_gz_bytes": idx["total_gz_bytes"]}, indent=2))


@app.command("all")
def all_(mode: str = typer.Option(None, "--mode", "-m", help="live | replay")) -> None:
    """Run the whole pipeline: nigredo -> albedo -> citrinitas -> rubedo -> assay -> export-worker-content."""
    from alchemy import nigredo as ng

    cfg = _cfg(mode)
    res = ng.run_live(cfg, log=_log) if cfg.mode == "live" else ng.run_replay(cfg, log=_log)
    if any("error" in v for v in res.values()):
        _log("[all] nigredo had failures; continuing with what landed")
    for stage in PIPELINE:
        _log(f"[all] === {stage} ===")
        rc = _dispatch(stage, [])
        if rc:
            _log(f"[all] {stage} exited {rc}; stopping")
            raise typer.Exit(rc)


def _summary_table(res: dict, title: str) -> None:
    t = Table(title=title)
    for col in ("source", "run_id", "files", "detail"):
        t.add_column(col)
    for k, v in res.items():
        detail = v.get("error") or ", ".join(
            f"{kk}={vv}" for kk, vv in v.items()
            if kk not in ("run_id", "files", "parts", "authorities", "crimes_street_rows_by_month", "months")
            and not isinstance(vv, (dict, list)))
        t.add_row(k, str(v.get("run_id", "")), str(v.get("files", "")), detail)
    console.print(t)


def main() -> None:
    app()


if __name__ == "__main__":
    sys.exit(main())
