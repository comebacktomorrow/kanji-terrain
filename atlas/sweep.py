"""BRIEF.md T7.1's two sweeps, each by a rule fixed before cutting (atlas/README.md).

- **Levels**: every candidate's three counts (`cut.levels_for`), cut and checked on every map of
  every terrain file given, as the cut would (on `meaning` and `graph`, T7.2's touching rule, on
  each file's own picture): passed, and the worst region against its random groups. T7.2's rule:
  the broad count David chose (`cut.CHOSEN_BROAD`), if every level of `meaning` and `graph`
  passes on every file; if not, the sweep says so and chooses nothing (T7.1's rule, the smallest
  that passes, is printed beside it).
- **Gaps**: the relation maps spread at each of `cut.GAP_CANDIDATES`. The rule: on each map, the
  largest gap at which the median subject moves no more than 0.5% of the map's width.
"""

import time

from . import cut

RULE_MAPS = ("meaning", "graph")
FALLBACK = (12, 48, 200)
GAP_MAPS = ("shape", "graph")
MOVE_LIMIT = 0.005  # of the map's width


def levels(paths, log=print):
    """(rows, the counts the rule chooses)."""
    rows = []
    for path in paths:
        terrain = cut.Terrain(path)
        for name, space in cut.definitions(terrain).items():
            started = time.time()
            if name in cut.TOUCHING_MAPS:
                _, xy, _ = cut.placed_layout(terrain, name, space)
                tree = cut.Tree(terrain, space, min(cut.BROAD_CANDIDATES), xy=xy, touching=True)
            else:
                tree = cut.Tree(terrain, space, min(cut.BROAD_CANDIDATES))
            for broad in cut.BROAD_CANDIDATES + ("chosen",):
                counts = cut.LEVELS if broad == "chosen" else cut.levels_for(broad)
                cuttable = [k for k in counts if k <= tree.start]
                for level, (count, f) in enumerate(zip(counts, tree.check(cuttable))):
                    rows.append({"terrain": terrain.version, "broad": broad, "map": name,
                                 "level": cut.LEVEL_NAMES[level], "regions": count,
                                 "passed": f["earns_its_place"],
                                 "whole_level": f["more_alike_than_every_random_draw"],
                                 "regions_beyond": f["regions_more_alike_than_random_groups_"
                                                     "of_their_size"],
                                 "worst": f["worst_region"]})
                for count in counts[len(cuttable):]:
                    rows.append({"terrain": terrain.version, "broad": broad, "map": name,
                                 "level": cut.LEVEL_NAMES[counts.index(count)],
                                 "regions": count, "passed": False, "whole_level": None,
                                 "regions_beyond": None, "worst": None,
                                 "cannot": f"the tree starts from {tree.start} regions"})
            log(f"{terrain.version} {name}: tree from {tree.start}, "
                f"{time.time() - started:.0f} s")
    return rows, choose(rows)


def passes(rows, broad):
    return all(r["passed"] for r in rows if r["broad"] == broad and r["map"] in RULE_MAPS)


def choose(rows):
    """T7.2: David's counts (`cut.LEVELS`) if every level passes on every file, else None (and the
    caller says so)."""
    return cut.LEVELS if passes(rows, "chosen") else None


def smallest(rows):
    """T7.1's rule, for comparison: the smallest broad count that passes; else T7's."""
    for broad in cut.BROAD_CANDIDATES:
        if passes(rows, broad):
            return cut.levels_for(broad)
    return FALLBACK


def gaps(path, log=print):
    """(rows, the gap the rule chooses for each relation map)."""
    terrain = cut.Terrain(path)
    rows, chosen = [], {}
    for name, space in cut.definitions(terrain).items():
        if name not in GAP_MAPS:
            continue
        _, picture = cut.layout(terrain, space)
        for gap in cut.GAP_CANDIDATES:
            _, moved = cut.separate(picture, gap)
            rows.append({"map": name, "gap": gap, **moved})
            log(f"{name} gap {gap}: median {moved['moved_median_share_of_width']:.3%} of the "
                f"width, 90th percentile {moved['moved_90th_percentile']:.5f}")
        within = [r["gap"] for r in rows if r["map"] == name
                  and r["moved_median_share_of_width"] <= MOVE_LIMIT]
        chosen[name] = max(within) if within else None
    return rows, chosen


def level_table(rows, labels=None):
    """Markdown: one row per candidate, map and level; two columns per terrain file: published,
    and the worst region (its members, how many of its 100 random groups it beats, and its
    likeness against the random groups' edge)."""
    files = list(dict.fromkeys(r["terrain"] for r in rows))
    labels = labels or {}
    by = {(r["broad"], r["map"], r["level"], r["terrain"]): r for r in rows}
    lines = ["| broad | map | level | regions | " + " | ".join(
                 f"{labels.get(v, v)} | worst region" for v in files) + " |",
             "|---|---|---|---|" + "---|---|" * len(files)]
    for broad in cut.BROAD_CANDIDATES + ("chosen",):
        for name in ("meaning", "shape", "graph"):
            for level in cut.LEVEL_NAMES:
                cells = []
                for v in files:
                    r = by.get((broad, name, level, v))
                    if r is None:
                        cells += ["", ""]
                    elif r.get("cannot"):
                        cells += ["cannot be cut", r["cannot"]]
                    else:
                        w = r["worst"]
                        cells += ["yes" if r["passed"] else "**no**",
                                  f"{w['members']:,} · {w['random_groups_beaten']} · "
                                  f"{w['alike']:.4f} / {w['random_groups_edge']:.4f}"]
                count = next(r["regions"] for r in rows
                             if (r["broad"], r["map"], r["level"]) == (broad, name, level))
                lines.append(f"| {broad} | `{name}` | {level} | {count} | " + " | ".join(cells)
                             + " |")
    return "\n".join(lines)


def gap_table(rows):
    lines = ["| map | gap | median move | as a share of the width | 90th percentile | "
             "moved to a free point |", "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| `{r['map']}` | {r['gap']} | {r['moved_median']:.4f} | "
                     f"{r['moved_median_share_of_width']:.2%} | {r['moved_90th_percentile']:.4f} "
                     f"| {r['moved_to_a_free_point']} |")
    return "\n".join(lines)
