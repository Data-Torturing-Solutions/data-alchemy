"""Measure a clean `make replay` the way the cost slide quotes it.

Removes the generated layers (data/raw, data/silver, data/gold; the Iceberg warehouse is kept so
its run history survives), runs `make replay` pinned to 2 CPUs when `taskset` exists (to mimic a
2 vCPU VM), and writes deck/data/benchmark.json with wall time and peak RSS of the largest child.

On Windows (no make, taskset or resource module) it runs `uv run alchemy all --mode replay`, pins
itself and its children to CPUs 0 and 1 with SetProcessAffinityMask, and reads the peak memory of
the largest process from a job object (peak committed memory, which is close to but not RSS).

    uv run python deck/scripts/benchmark.py        # from the repo root (or: make deck-benchmark)
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "deck" / "data" / "benchmark.json"


def _windows_job(n_cpus: int):
    """Put this process (and so every child it starts) in a job object and pin it to the first n CPUs."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k32.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    job = k32.CreateJobObjectW(None, None)
    me = k32.GetCurrentProcess()
    if not job or not k32.AssignProcessToJobObject(job, me):
        raise OSError(ctypes.get_last_error(), "could not create or join a job object")
    cpus = min(n_cpus, os.cpu_count() or 1)
    if not k32.SetProcessAffinityMask(me, (1 << cpus) - 1):
        cpus = os.cpu_count()
    return job, cpus


def _windows_peak_bytes(job) -> int:
    import ctypes
    from ctypes import wintypes

    class IO(ctypes.Structure):
        _fields_ = [(f, ctypes.c_ulonglong) for f in ("r", "w", "o", "rb", "wb", "ob")]

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_longlong), ("b", ctypes.c_longlong), ("flags", wintypes.DWORD),
                    ("minws", ctypes.c_size_t), ("maxws", ctypes.c_size_t), ("procs", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("prio", wintypes.DWORD), ("sched", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", IO), ("proc_limit", ctypes.c_size_t), ("job_limit", ctypes.c_size_t),
                    ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]

    info = Extended()
    q = ctypes.WinDLL("kernel32").QueryInformationJobObject
    q.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    ok = q(job, 9, ctypes.byref(info), ctypes.sizeof(info), None)
    if not ok:
        raise OSError("QueryInformationJobObject failed")
    return int(info.peak_process)


def main() -> int:
    for layer in ("raw", "silver", "gold"):
        shutil.rmtree(ROOT / "data" / layer, ignore_errors=True)
    cmd = ["make", "replay"] if shutil.which("make") else ["uv", "run", "--frozen", "alchemy", "all", "--mode", "replay"]
    cpus = os.cpu_count()
    win = sys.platform == "win32"
    job = None
    if win:
        job, cpus = _windows_job(2)
    elif shutil.which("taskset") and (os.cpu_count() or 1) >= 2:
        cmd = ["taskset", "-c", "0,1", *cmd]
        cpus = 2
    t0 = time.monotonic()
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    wall = time.monotonic() - t0
    if win:
        peak_mb = _windows_peak_bytes(job) / 1e6
    else:
        import resource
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
        "command": " ".join(cmd) + (f" (affinity: {cpus} CPUs)" if win else ""),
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
