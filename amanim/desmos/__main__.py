"""``python -m amanim.desmos SOURCE [--code | --history]``: SOURCE is a Desmos link, a hash, or a file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from amanim import desmos


def _state(source: str) -> dict:
    if source == "-":
        return desmos.load(sys.stdin.read())
    if Path(source).exists():
        return desmos.load(Path(source))
    return desmos.fetch(source)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Translate a Desmos graph into Python for a Manim scene.")
    ap.add_argument("source", help="a Desmos link or hash, a file holding the state, or - for stdin")
    ap.add_argument("--code", action="store_true", help="print the code block instead of the brief")
    ap.add_argument("--history", action="store_true", help="list the graphs this one was saved from")
    ap.add_argument("--save", type=Path, help="also write the fetched state here (keep it beside the scene)")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    if a.history:
        for g in desmos.history(a.source):
            print(f"{g['hash']}  {g.get('created', '')[:10]}  {g.get('title', '')}")
        return 0
    raw = _state(a.source)
    if a.save:
        a.save.write_text(json.dumps(raw, ensure_ascii=False, indent=0), encoding="utf-8")
    state = raw.get("state", raw)
    if "cells" in state:
        nb = desmos.read_notebook(raw)
        print(f"# {nb.title}\n")
        print("\n\n".join(nb.prose))
        for cid, g in nb.cells.items():
            print(f"\n\n---- graph cell {cid} ----\n")
            print(g.code if a.code else desmos.brief(g))
        return 0
    g = desmos.read(raw)
    sys.stdout.write(g.code if a.code else desmos.brief(g))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
