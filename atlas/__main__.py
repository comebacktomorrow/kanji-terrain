"""atlas/.venv/bin/python -m atlas <command>. See atlas/README.md."""

import argparse
import json
import sys
from pathlib import Path

import atlas  # noqa: F401  (fixes the thread counts before numpy is imported)
from terrain import atlas as atlas_file
from terrain import build as terrain_build
from terrain import sources


def newest_terrain():
    found = sorted(terrain_build.DEFAULT_OUT.glob("terrain-v*.sqlite"),
                   key=lambda p: p.stat().st_mtime)
    if not found:
        raise SystemExit("no terrain file in dist/; build one first")
    return found[-1]


def _cut(args):
    from . import cut
    result = cut.cut(args.terrain or newest_terrain(), maps=args.maps or None)
    if args.out:
        atlas_file.write(args.out, result)
        print(f"wrote {args.out} (not pinned)")
    else:
        cut.write_and_pin(result)


def _compare(a, b):
    """The differences between two atlases' content, as lines."""
    lines = []
    for name in sorted(set(a.maps) | set(b.maps)):
        if name not in a.maps or name not in b.maps:
            lines.append(f"{name}: in one atlas only")
            continue
        x, y = a.maps[name], b.maps[name]
        for what in ("positions", "members", "regions", "levels", "borders", "sources"):
            if getattr(x, what) != getattr(y, what):
                lines.append(f"{name}: {what} differ")
        rx, ry = x.recipe, y.recipe
        if rx != ry:
            lines.append(f"{name}: recipe differs in {sorted(k for k in rx if rx[k] != ry.get(k))}")
    return lines


def _verify(args):
    """Cut the pinned atlas again from the terrain file it names, and compare."""
    from . import cut
    path, _ = sources.require(cut.KEY)
    pinned = atlas_file.load(path)
    terrain = terrain_build.DEFAULT_OUT / pinned.meta["input"]["file"]
    if not terrain.exists():
        raise SystemExit(f"{terrain} is gone: the cut cannot be repeated without it")
    # The cut read its sources' nearest from the vectors file it records, not today's pin.
    again = cut.cut(terrain, vectors=pinned.meta.get("vectors"))
    if again.version != pinned.version:
        print(f"the cut's identity differs: {pinned.version} -> {again.version} (a library or a "
              "parameter changed)")
    differences = _compare(pinned, again)
    keep = path.with_name(path.stem + ".verify.sqlite")  # left for inspection when they differ
    written = atlas_file.write(keep, again)
    same_bytes = written.read_bytes() == path.read_bytes()
    if same_bytes:
        keep.unlink()
    for line in differences:
        print(line)
    print(f"{pinned.version}: {'the same' if not differences else 'DIFFERENT'} positions, "
          f"regions and recipes; the file is {'byte for byte the same' if same_bytes else 'not byte for byte the same'}")
    return 0 if not differences else 1


def _sweep_levels(args):
    from . import sweep
    from . import cut
    rows, chosen = sweep.levels(args.terrain)
    print(sweep.level_table(rows))
    if chosen:
        print(f"T7.2's rule: David's counts pass on every file: {', '.join(map(str, chosen))}")
    else:
        print(f"T7.2's rule: David's counts ({', '.join(map(str, cut.LEVELS))}) do NOT pass on "
              "every file; nothing chosen")
    print(f"(T7.1's rule, the smallest that passes, would give "
          f"{', '.join(map(str, sweep.smallest(rows)))})")
    if args.json:
        Path(args.json).write_text(json.dumps({"rows": rows, "chosen": chosen}, indent=1))


def _sweep_gaps(args):
    from . import sweep
    rows, chosen = sweep.gaps(args.terrain or newest_terrain())
    print(sweep.gap_table(rows))
    print("the rule chooses " + ", ".join(f"{name} {gap}" for name, gap in chosen.items()))
    if args.json:
        Path(args.json).write_text(json.dumps({"rows": rows, "chosen": chosen}, indent=1))


def _match(args):
    from . import lifecycle
    old, new = atlas_file.load(args.old), atlas_file.load(args.new)
    rows, counts = lifecycle.match(old, new)
    print(f"{old.version} -> {new.version}")
    for (name, level), c in sorted(counts.items()):
        print(f"  {name} level {level}: " + ", ".join(f"{c.get(k, 0)} {k}" for k in
                                                     ("continued", "split", "merged", "new")))
    if args.json:
        Path(args.json).write_text(json.dumps({"rows": rows, "counts": {
            f"{n} {lv}": c for (n, lv), c in counts.items()}}, indent=1, ensure_ascii=False))


def _review(args):
    from . import lifecycle
    lines, due = lifecycle.review(args.terrain or newest_terrain())
    print("\n".join(lines))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m atlas")
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("cut", help="cut the atlas from a built terrain file and pin it")
    p.add_argument("terrain", nargs="?", help="default: the newest file in dist/")
    p.add_argument("--maps", nargs="*", help="only these maps (with --out, for trying things)")
    p.add_argument("--out", help="write here and do not pin")
    p.set_defaults(run=_cut)

    p = commands.add_parser("verify", help="cut the pinned atlas again and compare")
    p.set_defaults(run=_verify)

    p = commands.add_parser("sweep-levels", help="BRIEF.md T7.1: every candidate level count, "
                                                 "checked on these terrain files, and the rule")
    p.add_argument("terrain", nargs="+")
    p.add_argument("--json", help="also write the rows here")
    p.set_defaults(run=_sweep_levels)

    p = commands.add_parser("sweep-gaps", help="BRIEF.md T7.1: the relation maps spread at each "
                                               "candidate gap, and the rule")
    p.add_argument("terrain", nargs="?", help="default: the newest file in dist/")
    p.add_argument("--json", help="also write the rows here")
    p.set_defaults(run=_sweep_gaps)

    p = commands.add_parser("match", help="BRIEF.md T7.2: each new region against the old "
                                          "atlas's, by members")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--json", help="also write every region's row here")
    p.set_defaults(run=_match)

    p = commands.add_parser("review", help="BRIEF.md T7.2: the monthly review of a terrain file's "
                                           "atlas: drift, the live check, placement as if new")
    p.add_argument("terrain", nargs="?", help="default: the newest file in dist/")
    p.set_defaults(run=_review)

    args = parser.parse_args(argv)
    return args.run(args) or 0


if __name__ == "__main__":
    sys.exit(main())
