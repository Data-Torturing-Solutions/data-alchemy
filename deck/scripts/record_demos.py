"""Record every live demo as a real terminal session (asciicast v2), as a fallback for the talk.

Runs the same commands the Makefile targets run, from the repo root, captures stdout+stderr
with real timing, and writes deck/public/demos/<name>.cast. The deck plays them with
asciinema-player (DemoRecording.vue); deck/scripts/render_demos.mjs turns them into MP4s.

Each recording starts with a prompt, the `make` command typed out, then the recipe lines make
would echo, then the real output. Nothing is edited afterwards except an optional cap on long
idle gaps (IDLE_CAP seconds), which the player would otherwise sit through.

    uv run --frozen python deck/scripts/record_demos.py            # all demos
    uv run --frozen python deck/scripts/record_demos.py assay      # just one
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "deck" / "public" / "demos"
COLS, ROWS = 110, 32
IDLE_CAP = 10.0  # seconds; only longer silent gaps are shortened, so timings stay real
TYPE_DELAY = 0.045
UV = ["uv", "run", "--frozen"]
HISTORY_ARGS = ["--table", "mart_food_hygiene_by_company", "--last", "3"]  # Makefile default
EXPLORE_SQL = "select * from mart_registered_offices limit 5"

PROMPT = "\x1b[1;32mdata-alchemy\x1b[0m \x1b[1;34m$\x1b[0m "


class Cast:
    def __init__(self, title: str) -> None:
        self.title = title
        self.events: list[tuple[float, str]] = []
        self.t = 0.0
        self.last_real: float | None = None

    def emit(self, text: str, gap: float = 0.0) -> None:
        self.t += gap
        self.events.append((round(self.t, 3), text))

    def emit_live(self, text: str) -> None:
        now = time.monotonic()
        gap = 0.0 if self.last_real is None else min(now - self.last_real, IDLE_CAP)
        self.last_real = now
        self.emit(text, gap)

    def type_cmd(self, cmd: str) -> None:
        self.emit(PROMPT, 0.4)
        self.emit("", 0.6)
        for ch in cmd:
            self.emit(ch, TYPE_DELAY)
        self.emit("\r\n", 0.5)

    def run(self, argv: list[str], env_extra: dict[str, str] | None = None) -> int:
        env = dict(os.environ, FORCE_COLOR="1", PYTHONUNBUFFERED="1", COLUMNS=str(COLS),
                   LINES=str(ROWS), TERM="xterm-256color", PYTHONIOENCODING="utf-8",
                   **(env_extra or {}))
        env.pop("NO_COLOR", None)
        self.last_real = time.monotonic()
        p = subprocess.Popen(argv, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, bufsize=0)
        assert p.stdout is not None
        pending = b""
        while True:
            chunk = p.stdout.read1(4096) if hasattr(p.stdout, "read1") else p.stdout.read(4096)
            if not chunk:
                break
            pending += chunk
            try:
                text = pending.decode("utf-8")
                pending = b""
            except UnicodeDecodeError:
                continue  # wait for the rest of a multi-byte character
            for root in (str(ROOT) + "\\", ROOT.as_posix() + "/", str(ROOT)):
                text = text.replace(root, "")  # repo-relative paths, not this laptop's home folder
            text = re.sub(r"(?<!\r)\n", "\r\n", text)
            self.emit_live(text)
        return p.wait()

    def echo(self, line: str) -> None:
        self.emit(line + "\r\n", 0.05)

    def finish(self, name: str) -> Path:
        self.emit(PROMPT, 0.6)
        self.emit("", 2.0)
        OUT.mkdir(parents=True, exist_ok=True)
        path = OUT / f"{name}.cast"
        header = {"version": 2, "width": COLS, "height": ROWS, "title": self.title,
                  "timestamp": int(time.time()), "env": {"TERM": "xterm-256color", "SHELL": "bash"}}
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(header) + "\n")
            for t, text in self.events:
                f.write(json.dumps([t, "o", text], ensure_ascii=False) + "\n")
        print(f"record_demos: wrote {path.relative_to(ROOT)} ({self.t:.1f} s, {len(self.events)} events)")
        return path


def make_line(cast: Cast, recipe: str) -> None:
    """The recipe line make echoes before running it."""
    cast.echo(recipe)


def demo_replay() -> None:
    c = Cast("make replay")
    c.type_cmd("make replay")
    make_line(c, "ALCHEMY_MODE=replay uv run --frozen alchemy all --mode replay")
    rc = c.run(UV + ["alchemy", "all", "--mode", "replay"], {"ALCHEMY_MODE": "replay"})
    assert rc == 0, f"replay exit {rc}"
    c.finish("replay")


def demo_time_travel() -> None:
    c = Cast("make demo-time-travel")
    c.type_cmd("make demo-time-travel")
    q = {"ALCHEMY_DBT_QUIET": "1"}
    for args in (["citrinitas", "--threshold", "0.9"], ["rubedo"], ["citrinitas"], ["rubedo"]):
        make_line(c, "ALCHEMY_DBT_QUIET=1 uv run --frozen alchemy " + " ".join(args))
        assert c.run(UV + ["alchemy", *args], q) == 0
    make_line(c, "uv run --frozen alchemy rubedo --history " + " ".join(HISTORY_ARGS))
    assert c.run(UV + ["alchemy", "rubedo", "--history", *HISTORY_ARGS]) == 0
    c.finish("demo-time-travel")


def demo_history() -> None:
    c = Cast("make history")
    c.type_cmd("make history")
    make_line(c, "uv run --frozen alchemy rubedo --history " + " ".join(HISTORY_ARGS))
    assert c.run(UV + ["alchemy", "rubedo", "--history", *HISTORY_ARGS]) == 0
    c.finish("history")


def demo_explore() -> None:
    c = Cast("make explore")
    c.type_cmd(f'make explore SQL="{EXPLORE_SQL}"')
    make_line(c, f'uv run --frozen alchemy explore --sql "{EXPLORE_SQL}"')
    assert c.run(UV + ["alchemy", "explore", "--sql", EXPLORE_SQL]) == 0
    c.finish("explore")


def demo_assay() -> None:
    c = Cast("make assay")
    c.type_cmd("make assay")
    make_line(c, "uv run --frozen alchemy assay")
    assert c.run(UV + ["alchemy", "assay"]) == 0
    c.finish("assay")


def demo_assay_fail() -> None:
    """Same steps as the Makefile's demo-assay-fail recipe (its lines are @-silenced, so make echoes nothing)."""
    c = Cast("make demo-assay-fail")
    c.type_cmd("make demo-assay-fail")
    cfg = ROOT / ".alchemy.demo-fail.toml"
    src = (ROOT / "alchemy.toml").read_text(encoding="utf-8")
    new, n = re.subn(r"(?m)^min_link_recall = .*$", "min_link_recall = 0.80  # demo-assay-fail", src)
    assert n == 1
    cfg.write_text(new, encoding="utf-8", newline="\n")
    try:
        rc = c.run(UV + ["alchemy", "assay", "--out", "deck/dist/assay-demo-fail"],
                   {"ALCHEMY_CONFIG": cfg.name})
    finally:
        cfg.unlink(missing_ok=True)
    c.emit_live(f"alchemy assay exit code: {rc} (expected 1)\r\n")
    assert rc == 1, f"demo-assay-fail exit {rc}"
    c.finish("demo-assay-fail")


# Order matters: time travel adds the Iceberg runs that `history` then shows.
DEMOS = {
    "replay": demo_replay,
    "demo-time-travel": demo_time_travel,
    "history": demo_history,
    "explore": demo_explore,
    "assay": demo_assay,
    "demo-assay-fail": demo_assay_fail,
}

if __name__ == "__main__":
    wanted = sys.argv[1:] or list(DEMOS)
    for name in wanted:
        DEMOS[name]()
