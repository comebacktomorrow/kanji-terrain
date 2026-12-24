"""T7: the atlas. Fixed 2-D maps of every subject, one per way of saying what "near" means,
each cut into named regions at several levels (BRIEF.md T7).

The build computes no map. `python -m atlas cut` (atlas/README.md) cuts one from a built terrain
file, once: the positions (t-SNE), the regions (in the source space, never in the picture: Ward
on the meaning vectors; communities of the relation graph, merged by the links between them),
and the check that each level of regions earns its place. It writes an atlas file, which
sources.lock.json pins like the meaning vectors. This module holds that file's schema, its
writer and reader, and what the build does with it:

- **Every subject the cut placed keeps its position and its region.** Nothing the cut made
  moves, whatever WaniKani adds or hides. A deliberate re-cut is a new atlas version.
- **A subject new since the cut is placed** at its nearest cut subjects in the map's source
  space. On `meaning`, the cut subjects whose primary meaning is among its primary meaning's
  nearest in the vectors file (the model's cosines, as `close_meaning` uses them) decide both
  its region and its point. On a relation map, each from what that part was made from: its
  region from the cut subjects the map's relation types link it to (the regions are
  communities of those links), its point from the cut subjects whose links overlap its own
  most (the rows the picture was drawn from: a new word lands among the words that share its
  kanji). Its finest region is the one its neighbours weigh most in, its position their
  weighted mean within that region, moved just far enough that no two subjects share a point.
  Placed rows say so (`placed = 1`).
- **A subject WaniKani has since hidden** (or that the account's levels no longer reach) is
  left out; its place stays taken, so no placement depends on it having gone.

A position is for drawing, and a region for drawing and grouping. Neither is a relation: two
subjects near on a map are not thereby confusable, and a consumer that wants to know reads
`relation` (FORMAT.md).
"""

import hashlib
import json
import math
import os
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .text import normalize_meaning

SOURCE = "atlas"
PLACE_NEAREST = 10  # on `meaning`, a new subject's nearest cut subjects
SEARCH = 60  # how far, in half gaps, a placement looks for a free point
# T7.2's placement on the maps whose regions touch (`recipe.regions.touching`), fixed before the
# first placement was measured: neighbours spread more than SCATTER (map units) from their mean
# are scattered; then the largest group of them that sit together (each within GROUP of another
# of the group) decides the point, or the nearest alone; the region is the one most of the
# MAP_NEAREST cut subjects nearest the point are in.
SCATTER = 0.1
GROUP = 0.05
MAP_NEAREST = 8

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE map (map TEXT PRIMARY KEY, recipe TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE level (
    map TEXT NOT NULL REFERENCES map (map),
    level INTEGER NOT NULL,
    name TEXT NOT NULL,
    regions INTEGER NOT NULL,
    description TEXT NOT NULL,
    PRIMARY KEY (map, level)
) WITHOUT ROWID;
CREATE TABLE region (
    map TEXT NOT NULL REFERENCES map (map),
    region INTEGER NOT NULL,
    level INTEGER NOT NULL,
    parent INTEGER,
    name TEXT NOT NULL,
    linked INTEGER NOT NULL CHECK (linked IN (0, 1)),
    x REAL NOT NULL,
    y REAL NOT NULL,
    radius REAL NOT NULL,
    members INTEGER NOT NULL,
    pieces INTEGER,
    PRIMARY KEY (map, region)
) WITHOUT ROWID;
CREATE TABLE border (
    map TEXT NOT NULL REFERENCES map (map),
    level INTEGER NOT NULL,
    a INTEGER NOT NULL,
    b INTEGER NOT NULL,
    touching INTEGER NOT NULL,
    PRIMARY KEY (map, level, a, b),
    CHECK (a < b)
) WITHOUT ROWID;
CREATE TABLE source (
    map TEXT NOT NULL REFERENCES map (map),
    subject INTEGER NOT NULL,
    digest TEXT NOT NULL,
    near TEXT NOT NULL,
    PRIMARY KEY (map, subject)
) WITHOUT ROWID;
CREATE TABLE position (
    map TEXT NOT NULL REFERENCES map (map),
    subject INTEGER NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    PRIMARY KEY (map, subject)
) WITHOUT ROWID;
CREATE TABLE member (
    map TEXT NOT NULL REFERENCES map (map),
    subject INTEGER NOT NULL,
    region INTEGER NOT NULL,
    PRIMARY KEY (map, subject)
) WITHOUT ROWID;
"""


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class MapCut:
    """One map as the cut made it."""
    name: str
    recipe: dict
    levels: list  # {"level", "name", "regions", "description"}, coarsest first
    regions: dict  # region id -> {"level", "parent", "name", "linked", "x", "y", "radius",
                   #                "members"}
    positions: dict  # subject -> (x, y)
    members: dict  # subject -> its region at the finest level
    # T7.2: which regions border which, per level: [(level, a, b, touching)], a < b; and what each
    # subject's place was made from, to tell later builds when it has changed: subject -> (digest
    # of its source, [its nearest cut subjects in the source space, nearest first]). Empty in an
    # atlas cut before T7.2.
    borders: list = field(default_factory=list)
    sources: dict = field(default_factory=dict)

    @property
    def finest(self):
        return self.levels[-1]["level"]

    def unlinked_region(self):
        """The finest region of the subjects no relation of the map's types reached, if any."""
        for region, r in sorted(self.regions.items()):
            if not r["linked"] and r["level"] == self.finest:
                return region
        return None


@dataclass(frozen=True)
class Atlas:
    version: str
    meta: dict
    maps: dict  # name -> MapCut


def write(path, atlas):
    """Write an atlas file at `path` (replacing it atomically), through an in-memory database
    and VACUUM INTO, so the same atlas always gives the same bytes from the same SQLite."""
    path = Path(path)
    db = sqlite3.connect(":memory:")
    try:
        db.execute("PRAGMA page_size = 4096")
        with db:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO meta VALUES (?, ?)",
                           sorted((k, canonical(v)) for k, v in atlas.meta.items()))
            for name in sorted(atlas.maps):
                cut = atlas.maps[name]
                db.execute("INSERT INTO map VALUES (?, ?)", (name, canonical(cut.recipe)))
                db.executemany("INSERT INTO level VALUES (?, ?, ?, ?, ?)", [
                    (name, v["level"], v["name"], v["regions"], v["description"])
                    for v in sorted(cut.levels, key=lambda v: v["level"])])
                db.executemany("INSERT INTO region VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
                    (name, region, r["level"], r["parent"], r["name"], int(r["linked"]),
                     float(r["x"]), float(r["y"]), float(r["radius"]), r["members"],
                     r.get("pieces"))
                    for region, r in sorted(cut.regions.items())])
                db.executemany("INSERT INTO border VALUES (?, ?, ?, ?, ?)", [
                    (name, level, a, b, touching) for level, a, b, touching in sorted(cut.borders)])
                db.executemany("INSERT INTO source VALUES (?, ?, ?, ?)", [
                    (name, sid, digest, canonical(near))
                    for sid, (digest, near) in sorted(cut.sources.items())])
                db.executemany("INSERT INTO position VALUES (?, ?, ?, ?)", [
                    (name, sid, float(x), float(y))
                    for sid, (x, y) in sorted(cut.positions.items())])
                db.executemany("INSERT INTO member VALUES (?, ?, ?)", [
                    (name, sid, region) for sid, region in sorted(cut.members.items())])
        tmp = path.with_name(path.name + ".tmp")
        if tmp.exists():
            tmp.unlink()
        db.execute("VACUUM INTO ?", (str(tmp),))
    finally:
        db.close()
    os.replace(tmp, path)
    return path


def load(path):
    """The Atlas of an atlas file."""
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        meta = {k: json.loads(v) for k, v in db.execute("SELECT key, value FROM meta")}
        maps = {}
        for name, recipe in db.execute("SELECT map, recipe FROM map ORDER BY map").fetchall():
            levels = [{"level": lv, "name": n, "regions": c, "description": d}
                      for lv, n, c, d in db.execute(
                          "SELECT level, name, regions, description FROM level WHERE map = ? "
                          "ORDER BY level", (name,))]
            # An atlas cut before T7.2 has no pieces, borders or sources: they read as absent.
            new = "pieces" in {c[1] for c in db.execute("PRAGMA table_info(region)")}
            regions = {}
            for row in db.execute(
                    "SELECT region, level, parent, name, linked, x, y, radius, members"
                    + (", pieces" if new else ", NULL") + " FROM region WHERE map = ? ORDER BY region",
                    (name,)):
                region, lv, parent, n, linked, x, y, radius, members, pieces = row
                regions[region] = {"level": lv, "parent": parent, "name": n, "linked": bool(linked),
                                   "x": x, "y": y, "radius": radius, "members": members}
                if new and pieces is not None:
                    regions[region]["pieces"] = pieces
            positions = {sid: (x, y) for sid, x, y in db.execute(
                "SELECT subject, x, y FROM position WHERE map = ? ORDER BY subject", (name,))}
            members = dict(db.execute(
                "SELECT subject, region FROM member WHERE map = ? ORDER BY subject", (name,)))
            borders, sources_ = [], {}
            if new:
                borders = [tuple(r) for r in db.execute(
                    "SELECT level, a, b, touching FROM border WHERE map = ? ORDER BY level, a, b",
                    (name,))]
                sources_ = {sid: (digest, json.loads(near)) for sid, digest, near in db.execute(
                    "SELECT subject, digest, near FROM source WHERE map = ? ORDER BY subject",
                    (name,))}
            maps[name] = MapCut(name, json.loads(recipe), levels, regions, positions, members,
                                borders, sources_)
    finally:
        db.close()
    return Atlas(meta["version"], meta, maps)


# What a subject's place was made from (T7.2): its primary meaning on `meaning`, its links of
# the map's types on a relation map. The cut stores a digest of it; a later build compares, and a
# subject whose source has changed is stale (its position does not move). A reworded mnemonic
# changes neither, so it changes nothing.

def source_digest(space, primary_text, linked_ids):
    if space["kind"] == "meaning_vectors":
        text = primary_text or ""
    else:
        text = ",".join(str(i) for i in sorted(linked_ids))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# Placing the subjects new since the cut.

def _primary(subject):
    for m in subject.meanings:
        if m.type == "primary":
            return normalize_meaning(m.text)
    return None


class Occupied:
    """The points taken on one map, on a grid of cells one gap wide."""

    def __init__(self, gap, points=()):
        self.gap = gap
        self.cells = defaultdict(list)
        for p in points:
            self.add(p)

    def _cell(self, x, y):
        return (int(x // self.gap), int(y // self.gap))

    def add(self, p):
        self.cells[self._cell(*p)].append(p)

    def free(self, x, y):
        cx, cy = self._cell(x, y)
        limit = self.gap * self.gap
        for i in (cx - 1, cx, cx + 1):
            for j in (cy - 1, cy, cy + 1):
                for px, py in self.cells.get((i, j), ()):
                    if (px - x) * (px - x) + (py - y) * (py - y) < limit:
                        return False
        return True


# Offsets on a grid of half gaps, nearest first: where a placement looks for a free point. Plain
# arithmetic, no trigonometry, so every platform finds the same one.
OFFSETS = sorted(((i, j) for i in range(-SEARCH, SEARCH + 1) for j in range(-SEARCH, SEARCH + 1)),
                 key=lambda o: (o[0] * o[0] + o[1] * o[1], o[0], o[1]))


def free_point(occupied, x, y):
    step = occupied.gap / 2
    for i, j in OFFSETS:
        px, py = x + i * step, y + j * step
        if occupied.free(px, py):
            return (px, py)
    return (x, y)  # nowhere free within reach: a shared point rather than no point


class _Sources:
    """A new subject's neighbours among the cut's subjects, in each kind of source space."""

    def __init__(self, subjects, relations, emb, anchors):
        self.anchors = anchors  # the cut's subjects in this build
        self.primary = {s.id: _primary(s) for s in subjects}
        self.holders = defaultdict(list)  # primary meaning -> the cut subjects that have it
        for sid in sorted(anchors):
            if self.primary.get(sid):
                self.holders[self.primary[sid]].append(sid)
        self.emb = emb
        self.linked = defaultdict(lambda: defaultdict(set))  # type -> subject -> others
        self._by_types = {}
        for r in relations:
            self.linked[r.type][r.a].add(r.b)
            self.linked[r.type][r.b].add(r.a)

    def by_meaning(self, sid, k=PLACE_NEAREST):
        """[(cut subject, the model's cosine)]: the cut subjects with the same primary meaning,
        then those whose primary meaning is among its nearest, nearest first, up to k."""
        text = self.primary.get(sid)
        if not text or self.emb is None:
            return []
        out = [(other, 1.0) for other in self.holders.get(text, ())
               if other != sid and other in self.anchors]
        for near, cosine in self.emb.neighbours.get(text, ()):
            if len(out) >= k:
                break
            out.extend((other, cosine) for other in self.holders.get(near, ())
                       if other != sid and other in self.anchors)
        return out[:k]

    def _links(self, types):
        """subject -> the subjects any of `types` links it to (made once per set of types)."""
        key = tuple(sorted(types))
        if key not in self._by_types:
            union = defaultdict(set)
            for t in key:
                for subject, others in self.linked[t].items():
                    union[subject] |= others
            self._by_types[key] = union
        return self._by_types[key]

    def by_relations(self, sid, types, k=PLACE_NEAREST):
        """[(cut subject, cosine)]: the cut subjects nearest it in the space the map was drawn
        from, each subject's row of the adjacency matrix. Two rows' cosine is how much the two
        subjects' links, each counting itself, overlap: |A & B| / sqrt(|A| |B|). So a new word
        is nearest the words that share its kanji, as t-SNE placed them, and then its kanji.
        Candidates are the subjects within two links; up to k, nearest first, ties by id."""
        links = self._links(types)
        mine = {sid} | (links.get(sid, set()) & self.anchors)
        if len(mine) == 1:
            return []
        candidates = set()
        for other in mine:
            candidates |= links.get(other, set())
        candidates = (candidates | mine) & self.anchors
        candidates.discard(sid)
        scored = []
        for other in candidates:
            theirs = {other} | (links.get(other, set()) & (self.anchors | {sid}))
            shared = len(mine & theirs)
            if shared:
                scored.append((-shared / math.sqrt(len(mine) * len(theirs)), other))
        return [(other, -c) for c, other in sorted(scored)[:k]]

    def linked_to(self, sid, types):
        """[(cut subject, 1.0)]: the cut subjects any of `types` links it to, by id."""
        return [(other, 1.0) for other in sorted(self._links(types).get(sid, set())
                                                 & self.anchors)]

    def neighbours(self, sid, space):
        """(for the region, for the position): each from the source space that part of the map
        was made from. On `meaning`, both the nearest meanings. On a relation map, the region
        from the subjects it is linked to (the regions are communities of links), and the point
        from the nearest rows (the picture was drawn from them)."""
        if space["kind"] == "meaning_vectors":
            nearest = self.by_meaning(sid)
            return nearest, nearest
        return self.linked_to(sid, space["types"]), self.by_relations(sid, space["types"])


def _choose(neighbours, members):
    """The finest region the neighbours weigh most in (ties: the one met first)."""
    weight, first = defaultdict(float), {}
    for i, (other, w) in enumerate(neighbours):
        region = members[other]
        weight[region] += w
        first.setdefault(region, i)
    return max(weight, key=lambda r: (weight[r], -first[r]))


def _target(neighbours, region, cut):
    """The neighbours' mean position within the chosen region, weighted."""
    sx = sy = sw = 0.0
    for other, w in neighbours:
        if cut.members[other] == region:
            x, y = cut.positions[other]
            sx, sy, sw = sx + w * x, sy + w * y, sw + w
    return (sx / sw, sy / sw)


def locate(cut, sid, sources, other_space=None):
    """(finest region, target point, how it was found) for a subject the cut did not place,
    before any spreading; None if nothing anchors it."""
    space = cut.recipe["source_space"]
    for_region, for_point = sources.neighbours(sid, space)
    how = "neighbours"
    if not for_region and space["kind"] == "relations" and cut.unlinked_region() is not None:
        region = cut.unlinked_region()
        r = cut.regions[region]
        return region, (r["x"], r["y"]), "unlinked"
    if not for_region and other_space is not None:
        (for_region, for_point), how = sources.neighbours(sid, other_space), "other_space"
    if not for_region:
        return None
    region = _choose(for_region, cut.members)
    if not any(cut.members[other] == region for other, _ in for_point):
        for_point = for_region  # none of the nearest rows is in the region: its links are
    return region, _target(for_point, region, cut), how


def _spread(points):
    """The farthest any of `points` lies from their mean."""
    mx = sum(x for x, _ in points) / len(points)
    my = sum(y for _, y in points) / len(points)
    return max(math.hypot(x - mx, y - my) for x, y in points)


def _together(neighbours, cut):
    """The largest group of the neighbours that sit together on the map (single linkage at
    GROUP), as [(other, weight)]; ties: the heavier, then the one holding the nearest."""
    pos = [cut.positions[o] for o, _ in neighbours]
    group = list(range(len(neighbours)))

    def root(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i
    for i in range(len(pos)):
        for j in range(i + 1, len(pos)):
            if math.hypot(pos[i][0] - pos[j][0], pos[i][1] - pos[j][1]) <= GROUP:
                group[root(i)] = root(j)
    groups = defaultdict(list)
    for i in range(len(pos)):
        groups[root(i)].append(i)
    best = max(groups.values(), key=lambda g: (len(g), sum(neighbours[i][1] for i in g), -min(g)))
    return [neighbours[i] for i in sorted(best)]


def _region_on_map(cut, point, regions_of):
    """The finest region most of the MAP_NEAREST cut subjects nearest `point` are in (ties: the
    region of the nearest of them)."""
    near = sorted((math.hypot(x - point[0], y - point[1]), sid)
                  for sid, (x, y) in cut.positions.items() if sid in regions_of)[:MAP_NEAREST]
    votes = defaultdict(int)
    for _, sid in near:
        votes[regions_of[sid]] += 1
    order = {regions_of[sid]: i for i, (_, sid) in reversed(list(enumerate(near)))}
    return max(votes, key=lambda r: (votes[r], -order[r]))


def place_touching(cut, found, for_point):
    """T7.2: (region, target, flagged) on a map whose regions touch, from locate()'s answer and
    the neighbours for the point. Neighbours that sit together are averaged; scattered ones are
    not: the largest group of them that sit together, or the nearest alone. The region is the one
    the point lands in among its map neighbours; flagged where that is not the region its source
    neighbours chose."""
    region, target, how = found
    pts = [(o, w) for o, w in for_point if o in cut.positions]
    if pts:
        positions = [cut.positions[o] for o, _ in pts]
        if _spread(positions) > SCATTER:
            group = _together(pts, cut)
            pts = group if len(group) >= 2 else pts[:1]
        sw = sum(w for _, w in pts)
        target = (sum(w * cut.positions[o][0] for o, w in pts) / sw,
                  sum(w * cut.positions[o][1] for o, w in pts) / sw)
    landed = _region_on_map(cut, target, cut.members)
    return landed, target, landed != region


def _stale(cut, sid, sources, space):
    """(stale, source_shift) for a subject the cut placed: whether what its place was made from
    has changed since (T7.2), and the share of its nearest at the cut no longer among them."""
    record = cut.sources.get(sid)
    if record is None:
        return 0, None
    digest, near_then = record
    links = () if space["kind"] == "meaning_vectors" else sources._links(space["types"]).get(sid, ())
    if source_digest(space, sources.primary.get(sid), links) == digest:
        return 0, None
    if space["kind"] == "meaning_vectors":
        near_now = {o for o, _ in sources.by_meaning(sid, k=max(1, len(near_then)))}
    else:
        near_now = {o for o, _ in sources.by_relations(sid, space["types"], k=max(1, len(near_then)))}
    gone = sum(1 for o in near_then if o not in near_now)
    return 1, round(gone / len(near_then), 4) if near_then else None


@dataclass
class Placed:
    """The atlas tables of one build, and what the manifest records."""
    maps: list = field(default_factory=list)
    levels: list = field(default_factory=list)
    regions: list = field(default_factory=list)
    positions: list = field(default_factory=list)
    members: list = field(default_factory=list)
    borders: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)


# Where a map's own source space anchors nothing, the other kind is tried: a subject with no
# meaning vector yet is placed by its relations, and one no relation reaches by its meaning.
FALLBACK = {"meaning_vectors": {"kind": "relations", "types": None},
            "relations": {"kind": "meaning_vectors"}}


def place(atlas, subjects, relations, emb, notes):
    """The atlas tables for this build's subjects (see the module's docstring)."""
    out = Placed()
    if atlas is None:
        return out
    present = {s.id for s in subjects}
    all_types = sorted({r.type for r in relations})
    for name in sorted(atlas.maps):
        cut = atlas.maps[name]
        anchors = present & set(cut.positions)
        sources = _Sources(subjects, relations, emb, anchors)
        space = cut.recipe["source_space"]
        other = dict(FALLBACK[space["kind"]])
        if other.get("kind") == "relations":
            other["types"] = all_types
        gap = cut.recipe["layout"]["separation"]["gap"]
        # Every point the cut made stays taken, whether or not its subject is in this build.
        occupied = Occupied(gap, (cut.positions[sid] for sid in sorted(cut.positions)))
        touching = bool(cut.recipe.get("regions", {}).get("touching"))
        status = {sid: _stale(cut, sid, sources, space) for sid in anchors}
        positions = {sid: (cut.positions[sid], 0) for sid in anchors}
        members = {sid: cut.members[sid] for sid in anchors}
        flagged = {}
        counts = {"from_the_cut": len(anchors), "placed": 0,
                  "left_out": len(set(cut.positions) - present), "not_placed": 0,
                  "placed_in_the_unlinked_region": 0, "placed_by_the_other_space": 0,
                  "stale": sum(1 for st, _ in status.values() if st), "flagged": 0}
        for sid in sorted(present - anchors):
            found = locate(cut, sid, sources, other)
            if found is None:
                counts["not_placed"] += 1
                notes.add("atlas_subject_not_placed", [name, sid])
                continue
            region, (x, y), how = found
            if touching and how != "unlinked":
                _, for_point = sources.neighbours(sid, space if how == "neighbours" else other)
                region, (x, y), flag = place_touching(cut, found, for_point or [])
                flagged[sid] = int(flag)
                counts["flagged"] += int(flag)
            point = free_point(occupied, x, y)
            occupied.add(point)
            positions[sid] = (point, 1)
            members[sid] = region
            counts["placed"] += 1
            if how == "unlinked":
                counts["placed_in_the_unlinked_region"] += 1
            elif how == "other_space":
                counts["placed_by_the_other_space"] += 1
                notes.add("atlas_placed_by_the_other_space", [name, sid])
        size = defaultdict(int)
        for region in members.values():
            while region is not None:
                size[region] += 1
                region = cut.regions[region]["parent"]
        out.maps.append({"map": name, "recipe": cut.recipe})
        out.levels.extend(dict(v, map=name) for v in cut.levels)
        out.regions.extend(dict(r, map=name, region=region, members=size.get(region, 0))
                           for region, r in sorted(cut.regions.items()))
        out.positions.extend({"map": name, "subject": sid, "x": p[0], "y": p[1], "placed": placed,
                              "stale": status.get(sid, (0, None))[0],
                              "source_shift": status.get(sid, (0, None))[1],
                              "flagged": flagged.get(sid, 0)}
                             for sid, (p, placed) in sorted(positions.items()))
        out.borders.extend({"map": name, "level": level, "a": a, "b": b, "touching": touching_pairs}
                           for level, a, b, touching_pairs in sorted(cut.borders))
        out.members.extend({"map": name, "subject": sid, "region": region}
                           for sid, region in sorted(members.items()))
        counts["positions"] = len(positions)
        counts["regions"] = {str(v["level"]): v["regions"] for v in cut.levels}
        out.counts[name] = counts
    return out


def leave_one_out(atlas, name, subjects, relations, emb, sample):
    """For each subject in `sample` (all placed by the cut): where the build would put it if the
    cut had not placed it. {subject: (finest region, (x, y), how)}, before spreading; None where
    nothing anchors it. The placement's own check against the cut (atlas/README.md)."""
    cut = atlas.maps[name]
    present = {s.id for s in subjects}
    space = cut.recipe["source_space"]
    other = dict(FALLBACK[space["kind"]])
    if other.get("kind") == "relations":
        other["types"] = sorted({r.type for r in relations})
    # One index serves every subject in the sample: a subject is never its own neighbour.
    sources = _Sources(subjects, relations, emb, present & set(cut.positions))
    touching = bool(cut.recipe.get("regions", {}).get("touching"))
    out = {}
    for sid in sample:
        found = locate(cut, sid, sources, other)
        if found is not None and touching and found[2] != "unlinked":
            _, for_point = sources.neighbours(sid, space if found[2] == "neighbours" else other)
            # The subject's own place and region must not answer for it.
            held = {k: v for k, v in cut.members.items() if k != sid}
            region, target, _ = place_touching(_Without(cut, sid, held), found,
                                               [(o, w) for o, w in (for_point or []) if o != sid])
            found = (region, target, found[2])
        out[sid] = found
    return out


class _Without:
    """A cut seen without one subject (leave-one-out): its position and membership hidden."""

    def __init__(self, cut, sid, members):
        self.positions = {k: v for k, v in cut.positions.items() if k != sid}
        self.members = members
