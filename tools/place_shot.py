"""Open a Place of the Index Locorum on a throwaway copy of a real save
and save a picture of it, offscreen with sounds and motion off.

    uv run python tools/place_shot.py "Sagas › Saga › Character › Abilities"
    uv run python tools/place_shot.py "Sagas › Saga › Character › Ars Fabulosa" --kind dialog
    uv run python tools/place_shot.py --under "Sagas › Saga › Character"

A Trail's crumbs are split on "›" (or ">"); --kind picks one of two
Places that share a Trail. With --under, every Place below that Trail is
opened in turn and each one that fails is listed with its step. Pictures
go to --out (by default the current folder); --saga picks the save (by
default the first). Take one before a change and one after it to show
what the change does to that Place.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_kit  # before any ars_magica_manager import
from place_driver import open_place

from ars_magica_manager import index_locorum as il
from ars_magica_manager import place_recipes as pr


def trail_of(words: str) -> tuple[str, ...]:
    """A Trail written with "›" or ">" between its crumbs."""
    return tuple(crumb.strip() for crumb in re.split(r"›|>", words) if crumb.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open a Place and save its picture.")
    parser.add_argument("trail", nargs="?", help="the Place's Trail")
    kinds = (il.PAGE, il.TAB, il.SECTION, il.DIALOG)
    parser.add_argument("--kind", choices=kinds, help="where two Places share it")
    parser.add_argument("--under", help="open every Place below this Trail")
    parser.add_argument("--saga", help="the save's id (default: the first)")
    parser.add_argument("--out", type=Path, default=Path.cwd())
    parser.add_argument("--theme", default=0, help="a theme's name or number")
    args = parser.parse_args(argv)
    if bool(args.trail) == bool(args.under):
        parser.error("give a Trail or --under, not both")
    args.out.mkdir(parents=True, exist_ok=True)
    if args.under:
        return _every(trail_of(args.under), args)
    try:
        place = il.find(trail_of(args.trail), args.kind)
    except KeyError as why:
        print(f"FAILED {why.args[0]}: write its Trail as the Index Locorum does")
        return 1
    theme = int(args.theme) if str(args.theme).isdigit() else args.theme
    with probe_kit.temp_saga(args.saga) as saga_id:
        probe_kit.desktop(theme)
        try:
            png = open_place(place, saga_id, args.out)
        except pr.RecipeFailed as why:
            print(f"FAILED {why}")
            return 1
    print(f"wrote {png.resolve()}")
    return 0


def _every(top: tuple[str, ...], args: argparse.Namespace) -> int:
    """Open each Place below `top`, each in a process of its own (many
    windows in one process garble the fonts)."""
    places = [p for p in il.PLACES if p.trail[: len(top)] == top]
    failed: list[str] = []
    for place in places:
        command = [sys.executable, __file__, il.trail_text(place.trail)]
        command += ["--kind", place.kind, "--out", str(args.out)]
        command += ["--theme", str(args.theme)]
        command += ["--saga", args.saga] if args.saga else []
        done = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", check=False
        )
        lines = (done.stdout + done.stderr).strip().splitlines()
        if done.returncode:
            said = lines[-1] if lines else "no output"
            if not said.startswith("FAILED"):
                # A crash: name the Place its last line came from.
                where = f"{il.trail_text(place.trail)} ({place.kind})"
                said = f"FAILED {where}: {said}"
            failed.append(said)
    for line in failed:
        print(line)
    print(f"{len(places) - len(failed)} of {len(places)} Places opened")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
