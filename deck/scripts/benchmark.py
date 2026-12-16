"""Measure a clean `make replay` the way the cost slide quotes it.

Removes the generated layers (data/raw, data/silver, data/gold; the Iceberg warehouse is kept so
its run history survives), runs `make replay` pinned to 2 CPUs when `taskset` exists (to mimic a
2 vCPU VM), and writes deck/data/benchmark.json with wall time and peak RSS of the largest child.

    uv run python deck/scripts/benchmark.py        # from the repo root (or: make deck-benchmark)
"""
from __future__ import annotations

import json
import os
import platform
import resource
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "deck" / "data" / "benchmark.json"


def main() -> int:
    for layer in ("raw", "silver", "gold"):
        shutil.rmtree(ROOT / "data" / layer, ignore_errors=True)
    cmd = ["make", "replay"]
    cpus = os.cpu_count()
    if shutil.which("taskset") and (os.cpu_count() or 1) >= 2:
        cmd = ["taskset", "-c", "0,1", *cmd]
        cpus = 2
    t0 = time.monotonic()
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    wall = time.monotonic() - t0
    peak_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    peak_mb = peak_kb / 1024 if sys.platform != "darwin" else peak_kb / 1024 / 1024
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout[-3000:] + proc.stderr[-3000:])
        print(f"make replay failed with exit {proc.returncode}", file=sys.stderr)
        return proc.returncode

    def du(p: Path) -> int:
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0

    out = {
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": " ".join(cmd),
        "cpus": cpus,
        "wall_seconds": round(wall, 1),
        "peak_rss_mb": round(peak_mb),
        "python": platform.python_version(),
        "platform": f"{platform.system()} {platform.machine()}",
        "bytes": {k: du(ROOT / "data" / k) for k in ("snapshot", "raw", "silver", "gold", "warehouse")},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
