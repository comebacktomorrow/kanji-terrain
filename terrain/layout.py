"""T6: where each kanji's parts sit, from KanjiVG, and the relations that follow.

KanjiVG draws each kanji as a tree of groups (`<g>`). A group can name an element
(`kvg:element`, a character: 土, 或, 攵) and its place in its parent (`kvg:position`: left,
right, top, bottom, or an enclosure kind: kamae and kamaec, tare and tarec, nyo and nyoc). Its
strokes are the paths under it, numbered in writing order. WaniKani's component lists record
neither where a part sits nor the visual parts themselves (域 is 一 + 口 + 土 + 戈 there, with no
或), which is what this adds.

- **A position path** runs from the top of the tree to a group: `right`, `left/top`. A group
  with no `kvg:position` is `-` in the path: its strokes interleave with its siblings' (両 is 一,
  冂 and 山, placed nowhere) or it fills its parent. **A slot is a path with no `-` in it**, and
  only slots count for the relations: an element in an unplaced group has no place to share.
- **An element split in parts** (`kvg:part`: 或's 戈 goes round 口 and 一) is one element: its
  parts at the same path are merged, their strokes kept as several ranges.
- **`layout`**: every group of every WaniKani kanji, in KanjiVG's order.
- **`layout_element`**: each element, the WaniKani kanji and radical written with the same
  character, and how many WaniKani kanji contain it at any depth and at the top level: its
  rarity, for weighting.
- **`same_slot_part`** (visual): two kanji with the same element in the same slot. The evidence
  keeps only the outermost such elements: when both have 攵 on the right, 攵's own parts
  (𠂉 at right/top, 乂 at right/bottom) say nothing more.
- **`similar_part`**, a table between elements: two elements that look alike. Where both are
  WaniKani kanji, by the whole-character relations already built (`visually_similar`,
  `shape_neighbour`), whose evidence it carries. For parts that are not kanji, from a reviewed
  list, `curated/look_alike_parts.json` (source `curated_parts`: 氵 and 冫, 礻 and 衤...), each
  entry checked at every build. A geometric measure over KanjiVG's strokes is proposed, not
  built (T6-REPORT.md).
- **`similar_slot_part`** (visual): two kanji with look-alike elements in the same slot (吟 and
  冷: 今 and 令 on the right).
- **`stroke`** (T6.1): each stroke of every WaniKani kanji as KanjiVG draws it: its number in
  writing order, its form (`kvg:type`: ㇐, ㇑, ㇒…), its path exactly as KanjiVG gives it (`d`, in
  the 109 × 109 viewBox), and the path flattened to points, so a reader needs no SVG path parser.
  The sink draws the model under a writing with it, and measures each part of `layout` against
  the writer's strokes (japanese-apps docs/SUMI-KANJI-LIFE.md).
"""

import gzip
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass

from .relations import Relation

SOURCE = "kanjivg"
WANIKANI = "wanikani"
LISTED = "curated_parts"  # curated/look_alike_parts.json
LOOK_ALIKE_TYPES = (LISTED, "shape_neighbour", "visually_similar")
KVG = "{http://kanjivg.tagaini.net}"
UNPLACED = "-"
STROKE_ID = re.compile(r"kvg:[0-9a-f]+-s(\d+)")
PATH_TOKEN = re.compile(r"[a-zA-Z]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?")
CURVE_STEPS = 8  # points per curve segment when a path is flattened


@dataclass(frozen=True)
class Group:
    element: str | None  # kvg:element; None for a group that only places its children
    path: tuple  # positions from the top; UNPLACED where a group has none
    strokes: tuple  # stroke numbers, in writing order
    parts: tuple  # kvg:part numbers merged into this group; () for a whole element
    original: str | None  # kvg:original: the character this form stands for (攵 for 攴)

    @property
    def depth(self):
        return len(self.path)

    @property
    def placed(self):
        return UNPLACED not in self.path

    def ranges(self):
        """Strokes as [first, last] runs: several for an element split in parts."""
        out = []
        for n in self.strokes:
            if out and n == out[-1][1] + 1:
                out[-1][1] = n
            else:
                out.append([n, n])
        return out


def _strokes(g):
    return [int(STROKE_ID.fullmatch(p.get("id")).group(1)) for p in g.iter("path")]


def _groups(top):
    """The groups under a kanji's top group, in document order, parts merged."""
    out, merged = [], {}

    def walk(g, path):
        for child in g.findall("g"):
            here = path + (child.get(KVG + "position") or UNPLACED,)
            element, part = child.get(KVG + "element"), child.get(KVG + "part")
            strokes = _strokes(child)
            key = (element, here)
            if element and part and key in merged:
                i = merged[key]
                prev = out[i]
                out[i] = Group(element, here, tuple(sorted(prev.strokes + tuple(strokes))),
                               prev.parts + (int(part),), prev.original)
            else:
                if element and part:
                    merged[key] = len(out)
                out.append(Group(element, here, tuple(strokes),
                                 (int(part),) if part else (), child.get(KVG + "original")))
            walk(child, here)

    walk(top, ())
    return out


def parse(data):
    """{kanji: [Group]} from KanjiVG's combined XML (bytes)."""
    root = ET.fromstring(data)
    out = {}
    for kanji in root.findall("kanji"):
        character = chr(int(kanji.get("id")[len("kvg:kanji_"):], 16))
        out[character] = _groups(kanji.find("g"))
    return out


def load(path):
    with open(path, "rb") as f:
        return parse(gzip.decompress(f.read()))


def _path(path):
    return "/".join(path)


@dataclass(frozen=True)
class Layout:
    """What T6 adds: the file's rows, and the relations."""
    layout: list
    elements: list
    similar_parts: list
    relations: list
    covered: list  # the WaniKani kanji KanjiVG has (one with no parts has no layout rows)
    not_covered: list  # the WaniKani kanji it does not


def derive(subjects, kanjivg, look_alike, notes, listed=()):
    """T6's rows and relations for WaniKani's kanji. `look_alike` is the relations the build
    already has between kanji (`visually_similar`, `shape_neighbour`); `listed` is the pairs of
    curated/look_alike_parts.json."""
    kanji = {s.characters: s.id for s in subjects if s.type == "kanji" and s.characters}
    radical = {s.characters: s.id for s in subjects if s.type == "radical" and s.characters}
    covered, not_covered = {}, []
    for character, sid in sorted(kanji.items(), key=lambda kv: kv[1]):
        if character in kanjivg:
            covered[sid] = kanjivg[character]
        else:
            not_covered.append(sid)
            notes.add("kanji_not_in_kanjivg", [sid, character])

    rows = []
    for sid, groups in sorted(covered.items()):
        for position, g in enumerate(groups):
            rows.append({"subject": sid, "position": position, "element": g.element,
                         "path": _path(g.path), "depth": g.depth, "strokes": g.ranges(),
                         "parts": list(g.parts) or None, "original": g.original})

    any_depth, top_level, at_slot = Counter(), Counter(), Counter()
    slots = defaultdict(set)  # (element, path) -> kanji ids with it there
    for sid, groups in covered.items():
        named = [g for g in groups if g.element]
        any_depth.update({g.element for g in named})
        top_level.update({g.element for g in named if g.depth == 1})
        for g in named:
            if g.placed:
                slots[(g.element, g.path)].add(sid)
    for key, members in slots.items():
        at_slot[key] = len(members)
    elements = [{"element": e, "kanji": kanji.get(e), "radical": radical.get(e),
                 "in_kanji": any_depth[e], "in_kanji_top_level": top_level[e]}
                for e in sorted(any_depth)]

    relations = _same_slot(slots, at_slot, any_depth, top_level)
    similar = _similar_parts(any_depth, kanji, look_alike, listed, slots, notes)
    relations += _similar_slot(slots, at_slot, similar)
    return Layout(rows, elements, similar, relations, sorted(covered), not_covered)


def _outermost(via):
    """Drop an entry whose slot lies inside another entry's: it says nothing more."""
    paths = {v["path"] for v in via}
    return [v for v in via
            if not any(v["path"].startswith(p + "/") for p in paths)]


def _same_slot(slots, at_slot, any_depth, top_level):
    shared = defaultdict(list)
    for (element, path), members in sorted(slots.items()):
        ordered = sorted(members)
        for i, a in enumerate(ordered):
            for b in ordered[i + 1:]:
                shared[(a, b)].append({
                    "element": element, "path": _path(path), "depth": len(path),
                    "kanji_at_path": at_slot[(element, path)],
                    "kanji_any_depth": any_depth[element],
                    "kanji_top_level": top_level[element]})
    out = []
    for (a, b), via in shared.items():
        via = sorted(_outermost(via), key=lambda v: (v["depth"], v["path"], v["element"]))
        out.append(Relation(a, b, "same_slot_part", {"via": via}, (SOURCE, WANIKANI)))
    return out


def _listed_problem(entry, elements, kanji, slots):
    """Why an entry of the reviewed list does not hold in this build's data, if it does not."""
    x, y = entry["parts"]
    missing = [p for p in (x, y) if p not in elements]
    if missing:
        return f"no WaniKani kanji has {' or '.join(missing)}"
    p, q = (kanji.get(c) for c in entry["example"])
    if p is None or q is None:
        return "an example is not a WaniKani kanji"
    if not any((p in slots.get((x, path), ()) and q in slots.get((y, path), ()))
               for (element, path) in slots if element == x):
        return "the example does not have the two parts in one slot"
    return None


def _similar_parts(elements, kanji, look_alike, listed=(), slots=None, notes=None):
    """Pairs of elements that look alike: those that are both WaniKani kanji and that a
    whole-character relation already calls alike, with each relation's evidence and every
    source behind it; and the pairs of the reviewed list, each checked first."""
    subject_of = {sid: character for character, sid in kanji.items()}
    found = {}

    def entry_for(x, y):
        a, b = sorted((x, y))
        return found.setdefault((a, b), {"a": a, "b": b, "evidence": {
            "a_subject": kanji.get(a), "b_subject": kanji.get(b)}, "sources": set()})

    for r in look_alike:
        x, y = subject_of.get(r.a), subject_of.get(r.b)
        if x in elements and y in elements:
            entry = entry_for(x, y)
            entry["evidence"][r.type] = r.evidence
            entry["sources"].update(r.sources)
    for listed_entry in listed:
        problem = _listed_problem(listed_entry, elements, kanji, slots or {})
        if problem:
            notes.add("listed_look_alike_parts_left_out",
                      {"parts": listed_entry["parts"], "problem": problem})
            continue
        entry = entry_for(*listed_entry["parts"])
        entry["evidence"][LISTED] = {"note": listed_entry["note"],
                                     "example": listed_entry["example"]}
        entry["sources"].add(LISTED)
    out = []
    for (a, b), entry in sorted(found.items()):
        entry["evidence"]["found_by"] = sorted(t for t in LOOK_ALIKE_TYPES
                                               if t in entry["evidence"])
        out.append({"a": a, "b": b, "evidence": entry["evidence"],
                    "sources": sorted(entry["sources"])})
    return out


def _similar_slot(slots, at_slot, similar):
    by_path = defaultdict(dict)  # path -> element -> kanji ids
    for (element, path), members in slots.items():
        by_path[path][element] = members
    shared = defaultdict(list)
    for part in similar:
        x, y = part["a"], part["b"]
        for path, here in by_path.items():
            if x not in here or y not in here:
                continue
            for p in here[x]:
                for q in here[y]:
                    if p == q:
                        continue
                    a, b = min(p, q), max(p, q)
                    a_el, b_el = (x, y) if a == p else (y, x)
                    shared[(a, b)].append({
                        "a_element": a_el, "b_element": b_el, "path": _path(path),
                        "depth": len(path), "found_by": part["evidence"]["found_by"],
                        "a_kanji_at_path": at_slot[(a_el, path)],
                        "b_kanji_at_path": at_slot[(b_el, path)],
                        "_sources": part["sources"]})
    out = []
    for (a, b), via in shared.items():
        via = sorted(_outermost(via), key=lambda v: (v["depth"], v["path"], v["a_element"],
                                                     v["b_element"]))
        # Every source behind the look-alike judgements kept, as well as KanjiVG's layout.
        sources = {SOURCE, WANIKANI}.union(*(v.pop("_sources") for v in via))
        out.append(Relation(a, b, "similar_slot_part", {"via": via}, tuple(sorted(sources))))
    return out


# ── T6.1: the strokes themselves ─────────────────────────────────────────────

def flatten(d, steps=CURVE_STEPS):
    """A KanjiVG path (`d`) as [[x, y], ...] in its viewBox, each curve cut into `steps` straight
    pieces. KanjiVG uses M/m, C/c and S/s; the rest of the grammar is here so nothing is skipped
    silently (a command it does not know raises)."""
    tokens = PATH_TOKEN.findall(d)
    out, i, cmd = [], 0, ""
    x = y = sx = sy = 0.0
    lcx = lcy = None  # the last curve's second control point, for S

    def num():
        nonlocal i
        i += 1
        return float(tokens[i - 1])

    def cubic(x1, y1, x2, y2, ex, ey):
        nonlocal x, y, lcx, lcy
        for k in range(1, steps + 1):
            t = k / steps
            m = 1 - t
            out.append([m * m * m * x + 3 * m * m * t * x1 + 3 * m * t * t * x2 + t * t * t * ex,
                        m * m * m * y + 3 * m * m * t * y1 + 3 * m * t * t * y2 + t * t * t * ey])
        lcx, lcy, x, y = x2, y2, ex, ey

    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
        rel = cmd.islower()
        ox, oy = (x, y) if rel else (0.0, 0.0)
        c = cmd.lower()
        if c == "m":
            x, y = ox + num(), oy + num()
            sx, sy = x, y
            out.append([x, y])
            cmd, lcx = ("l" if rel else "L"), None
        elif c == "l":
            x, y = ox + num(), oy + num()
            out.append([x, y])
            lcx = None
        elif c == "h":
            x = ox + num()
            out.append([x, y])
            lcx = None
        elif c == "v":
            y = oy + num()
            out.append([x, y])
            lcx = None
        elif c == "c":
            a = [num() for _ in range(6)]
            cubic(ox + a[0], oy + a[1], ox + a[2], oy + a[3], ox + a[4], oy + a[5])
        elif c == "s":
            a = [num() for _ in range(4)]
            x1, y1 = (x, y) if lcx is None else (2 * x - lcx, 2 * y - lcy)
            cubic(x1, y1, ox + a[0], oy + a[1], ox + a[2], oy + a[3])
        elif c == "z":
            x, y = sx, sy
            out.append([x, y])
            lcx = None
        else:
            raise ValueError(f"KanjiVG path command {cmd!r} is not handled: {d}")
    return [[round(px, 1), round(py, 1)] for px, py in out]


def parse_strokes(data):
    """{kanji: [(number, kvg:type, d)]} from KanjiVG's combined XML (bytes), in writing order."""
    root = ET.fromstring(data)
    out = {}
    for kanji in root.findall("kanji"):
        character = chr(int(kanji.get("id")[len("kvg:kanji_"):], 16))
        paths = [(int(STROKE_ID.fullmatch(p.get("id")).group(1)), p.get(KVG + "type"), p.get("d"))
                 for p in kanji.iter("path") if p.get("d")]
        out[character] = sorted(paths)
    return out


def load_strokes(path):
    with open(path, "rb") as f:
        return parse_strokes(gzip.decompress(f.read()))


def stroke_rows(subjects, kanjivg_strokes, notes=None):
    """The `stroke` table's rows: every stroke of every WaniKani kanji KanjiVG draws. A kanji whose
    stroke numbers are not 1..n in order is left out and noted, so a reader can trust the numbers
    to match `layout.strokes` and a writer's stroke order."""
    rows = []
    for s in sorted(subjects, key=lambda s: s.id):
        if s.type != "kanji" or not s.characters or s.characters not in kanjivg_strokes:
            continue
        paths = kanjivg_strokes[s.characters]
        if [n for n, _, _ in paths] != list(range(1, len(paths) + 1)):
            if notes is not None:
                notes.add("kanjivg_strokes_not_numbered_in_order", [s.id, s.characters])
            continue
        for n, form, d in paths:
            rows.append({"subject": s.id, "stroke": n, "type": form, "path": d, "points": flatten(d)})
    return rows
