"""A stand-in for T7's atlas, so that the build's tests and the format fixture need no cut.

It is not a cut. Each position is a hash of the subject's id, and the regions go by rule: the
fine region is the id's hash in eight, two fine regions make a middle one, two middle ones a
broad one. T7.2's parts, by rule too: every linked region in one piece, neighbouring fine regions
bordering, and on `meaning` one subject (STALE) whose source the cut recorded differently from
what the build now has, so the build marks it stale. It has the shape of a real atlas file: the three maps, `shape` without a broad level
and with a region for the subjects no relation of its types reaches, a subject the cut placed
that the build no longer has (LEFT_OUT), and two subjects the build has that the cut never
placed (NEW), so the build places them.
"""

import hashlib

from terrain import atlas
from terrain import relations as rel

VERSION = "atlas-fixture"
NEW = (21690, 21810)  # 抹 and 大人: placed by the build
LEFT_OUT = 99991  # placed by the cut, not in the build: hidden since, say
UNLINKED = 99992  # the cut's one subject no relation of `shape`'s types reached
GAP = 0.05
SHAPE_TYPES = ["has_component", "same_slot_part", "shape_neighbour", "shared_component",
               "similar_slot_part", "visually_similar"]
SPACES = {"meaning": {"kind": "meaning_vectors", "model": "fixture-trigrams",
                      "of": "each subject's primary meaning, normalized by the meaning rule"},
          "shape": {"kind": "relations", "types": SHAPE_TYPES},
          "graph": {"kind": "relations", "types": "every type the fixture's relations have"}}
NAMES = {1: "broad", 2: "middle", 3: "fine"}
STALE_DIGEST = "0000000000000000"  # no meaning hashes to this: the first subject is stale


def _unit(sid, salt):
    h = hashlib.sha256(f"{sid}:{salt}".encode()).digest()
    return round(int.from_bytes(h[:4], "big") / 2 ** 32 * 2 - 1, 4)


def _fine(sid, name):
    return hashlib.sha256(f"{sid}:{name}:region".encode()).digest()[0] % 8


def map_cut(name, ids, graph_types):
    levels = (2, 3) if name == "shape" else (1, 2, 3)
    space = dict(SPACES[name])
    if name == "graph":
        space["types"] = graph_types
    positions = {sid: (_unit(sid, name + "x"), _unit(sid, name + "y")) for sid in ids}
    groups = {sid: _fine(sid, name) for sid in ids}
    regions, number = {}, {}
    for level in levels:
        width = {1: 4, 2: 2, 3: 1}[level]  # fine regions per region at this level
        for k in range(8 // width):
            number[(level, k)] = len(number) + 1
    for (level, k), region in sorted(number.items(), key=lambda kv: kv[1]):
        width = {1: 4, 2: 2, 3: 1}[level]
        inside = [sid for sid in ids if groups[sid] // width == k]
        coarser = [lv for lv in levels if lv < level]
        parent = number[(coarser[-1], k * width // {1: 4, 2: 2}[coarser[-1]])] if coarser else None
        xs = [positions[s][0] for s in inside] or [0.0]
        ys = [positions[s][1] for s in inside] or [0.0]
        regions[region] = {"level": level, "parent": parent,
                           "name": f"fixture {NAMES[level]} region {k + 1}", "linked": True,
                           "x": round(sum(xs) / len(xs), 4), "y": round(sum(ys) / len(ys), 4),
                           "radius": 0.5, "members": len(inside), "pieces": 1}
    members = {sid: number[(3, groups[sid])] for sid in ids}
    if name == "shape":
        # The unlinked region, a region of its own at each level, below the map.
        parent = None
        for level in levels:
            region = len(regions) + 1
            regions[region] = {"level": level, "parent": parent, "name": "no relation of this "
                               "map's types", "linked": False, "x": 0.0, "y": -1.2,
                               "radius": 0.0, "members": 1}
            parent = region
        positions[UNLINKED] = (0.0, -1.2)
        members[UNLINKED] = parent
    levels_rows = [{"level": lv, "name": NAMES[lv],
                    "regions": sum(1 for r in regions.values() if r["level"] == lv
                                   and r["linked"]),
                    "description": f"The fixture's {NAMES[lv]} level: regions by rule, not a "
                                   "cut."} for lv in levels]
    recipe = {"map": name, "atlas": VERSION, "source_space": space,
              "layout": {"method": "a hash of each id: a test stand-in, not a cut",
                         "separation": {"gap": GAP}},
              "regions": {"method": "by rule: a hash of each id in eight",
                          "touching": name != "shape"}}
    fine = sorted(number[(3, k)] for k in range(8))
    borders = [(3, a, b, 2) for a, b in zip(fine, fine[1:])]
    sources = {ids[0]: (STALE_DIGEST, [])} if name == "meaning" else {}
    return atlas.MapCut(name, recipe, levels_rows, regions, positions, members, borders, sources)


def atlas_of(subjects):
    """The stand-in atlas over `subjects` (their ids, less NEW, plus LEFT_OUT)."""
    ids = sorted({s.id for s in subjects} - set(NEW)) + [LEFT_OUT]
    maps = {name: map_cut(name, ids, sorted(rel.TYPES)) for name in SPACES}
    return atlas.Atlas(VERSION, {"version": VERSION, "note": "tests/fixture_atlas.py"}, maps)


def record(cut):
    digest = hashlib.sha256(atlas.canonical(
        {name: [sorted(m.positions.items()), sorted(m.members.items())]
         for name, m in sorted(cut.maps.items())}).encode()).hexdigest()
    return {"key": atlas.SOURCE, "name": "Atlas stand-in, for kanji-terrain's tests",
            "version": "fixture", "sha256": digest,
            "licence": "ours: written for these tests; positions and regions by rule",
            "licence_checked": "2026-09-28", "redistributable": False,
            "path": "tests/fixture_atlas.py"}
