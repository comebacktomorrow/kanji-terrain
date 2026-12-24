"""T7.2's lifecycle: old regions to new (`match`), and the monthly review (`review`).

- **match** (BRIEF.md T7.2 item 6): each new region against the old atlas's at the same level, by
  members: *continued* (most of it from one old region, and most of that old region in it),
  *split* (most of it from one old region, which went to more than it), *merged* (it holds most
  of an old region but is not mostly any one), *new* (none of these). Region ids mean nothing
  across atlas versions; this is how anything stored against one carries over.
- **review** (item 10, monthly, with the build that takes WaniKani's update): the drift table, and
  on the live subjects of a terrain file, each published level's check (as the cut's) and how
  whole its regions are, and the placement as if new of a sample of the cut's subjects. It may
  say "no re-cut"; a re-cut stays a person's decision.
"""

from collections import defaultdict

import numpy as np

from terrain import atlas as atlas_file
from terrain import drift as drift_table
from terrain import embeddings, sources, store

from . import cut

LOO_SAMPLE = 1000


def _at_level(m, level):
    """{region at `level`: set of subjects} for a MapCut."""
    up = {}
    for sid, region in m.members.items():
        r = region
        while r is not None and m.regions[r]["level"] > level:
            r = m.regions[r]["parent"]
        if r is not None and m.regions[r]["level"] == level:
            up.setdefault(r, set()).add(sid)
    return up


def match(old, new):
    """Rows {map, level, region, name, members, kind, from: [(old region, shared)]}, and counts."""
    rows, counts = [], defaultdict(lambda: defaultdict(int))
    for name in sorted(set(old.maps) & set(new.maps)):
        o, n = old.maps[name], new.maps[name]
        for lv in sorted({v["level"] for v in o.levels} & {v["level"] for v in n.levels}):
            before, after = _at_level(o, lv), _at_level(n, lv)
            for region, members in sorted(after.items()):
                shared = sorted(((len(members & m), r) for r, m in before.items() if members & m),
                                reverse=True)
                best, top = (shared[0][1], shared[0][0]) if shared else (None, 0)
                mostly = top >= 0.5 * len(members)
                kept = best is not None and top >= 0.5 * len(before[best])
                holds_most = any(k >= 0.5 * len(before[r]) for k, r in shared)
                kind = ("continued" if mostly and kept else "split" if mostly
                        else "merged" if holds_most else "new")
                counts[(name, lv)][kind] += 1
                rows.append({"map": name, "level": lv, "region": region,
                             "name": n.regions[region]["name"], "members": len(members),
                             "kind": kind, "from": [(r, k) for k, r in shared[:3]]})
    return rows, {k: dict(v) for k, v in counts.items()}


def review(terrain_path, log=print):
    """The monthly review of one terrain file's atlas, as lines, and whether a re-cut is due."""
    lines = list(drift_table.drift(terrain_path))
    reasons = [line for line in lines if "RE-CUT DUE" in line]
    t = cut.Terrain(terrain_path)
    db = store.open_readonly(terrain_path)
    try:
        recipes = {m: r for m, r in db.execute("SELECT map, recipe FROM atlas_map")}
        positions = defaultdict(dict)
        for name, sid, x, y in db.execute("SELECT map, subject, x, y FROM atlas_position"):
            positions[name][sid] = (x, y)
        finest = defaultdict(dict)
        for name, sid, region in db.execute("SELECT map, subject, region FROM atlas_member"):
            finest[name][sid] = region
        regions = defaultdict(dict)
        for name, region, level, parent, linked in db.execute(
                "SELECT map, region, level, parent, linked FROM atlas_region"):
            regions[name][region] = (level, parent, linked)
    finally:
        db.close()
    import json
    defs = cut.definitions(t)
    rng = np.random.default_rng(cut.SEED)
    lines.append("")
    lines.append("on the live subjects:")
    for name in sorted(recipes):
        recipe = json.loads(recipes[name])
        space = defs[name]
        linked, pairs = cut.source(t, space)
        similarity = (cut.Similarity(vectors=t.vectors) if pairs is None
                      else cut.Similarity(pairs=t.pairs(space["types"]), n=len(t.ids)))
        xy = np.array([positions[name].get(sid, (np.nan, np.nan)) for sid in t.ids])
        touching = bool(recipe["regions"].get("touching"))
        for f in recipe["regions"]["levels"]:
            lv = f["level"]
            labels = np.full(len(t.ids), -1)
            for i, sid in enumerate(t.ids):
                r = finest[name].get(sid)
                while r is not None and regions[name][r][0] > lv:
                    r = regions[name][r][1]
                if r is not None and regions[name][r][2]:
                    labels[i] = r
            counted = np.array([i for i in linked if labels[i] >= 0])
            figures = cut.check(similarity, labels, counted, rng)
            whole, _, _ = cut.wholeness(None, xy, counted, labels, touching)
            ok = figures["earns_its_place"]
            w = figures["worst_region"]
            lines.append(f"  {name} {f['name']}: {'passes' if ok else 'FAILS'} the check "
                         f"({figures['regions_more_alike_than_random_groups_of_their_size']} of "
                         f"{figures['regions_checked']} regions; worst {w['members']} members, beats "
                         f"{w['random_groups_beaten']}, {w['alike']} against {w['random_groups_edge']})"
                         f"; {whole['off_main_piece']:.1%} off the main piece"
                         + (f", {whole['regions_in_more_than_one_piece_with_the_bridges']} regions "
                            "in more than one piece with the bridges" if touching else ""))
            if not ok:
                reasons.append(f"{name} {f['name']} no longer passes the check")
            if touching and whole["regions_in_more_than_one_piece_with_the_bridges"]:
                reasons.append(f"{name} {f['name']}: regions are no longer whole")
    # Placement as if new: a sample of the cut's subjects, each placed by the build's own rule as
    # though the cut had not placed it.
    pinned = atlas_file.load(sources.require(atlas_file.SOURCE)[0])
    emb = embeddings.load(sources.require(embeddings.SOURCE)[0])
    subjects, relations = cut.build_inputs(t)
    pick = np.random.default_rng(cut.SEED)
    for name in sorted(pinned.maps):
        m = pinned.maps[name]
        ids = sorted(set(m.positions) & set(t.ids))
        sample = sorted(pick.choice(ids, size=min(LOO_SAMPLE, len(ids)), replace=False).tolist())
        found = atlas_file.leave_one_out(pinned, name, subjects, relations, emb, sample)
        back = sum(1 for s in sample if found[s] is not None and found[s][0] == m.members[s])
        moves = sorted(np.hypot(found[s][1][0] - m.positions[s][0], found[s][1][1] - m.positions[s][1])
                       for s in sample if found[s] is not None)
        width = np.ptp([p[0] for p in m.positions.values()])
        lines.append(f"  {name}: placed as if new, {back} of {len(sample)} back in their own fine "
                     f"region; median move {np.median(moves) / width:.1%} of the map's width")
    lines.append("")
    lines.append("verdict: " + ("RE-CUT DUE (a person's decision): " + "; ".join(reasons)
                                if reasons else "no re-cut"))
    return lines, bool(reasons)
