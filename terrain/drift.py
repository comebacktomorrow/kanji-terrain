"""T7.2's drift table: how far a terrain file's atlas has drifted from its cut (BRIEF.md T7.2,
item 9). Printed by `terrain diff` and after every `bin/build --api`, so it is never invisible.

Per map: the subjects placed since the cut, the cut's subjects whose source has changed (stale:
their position does not move), and the placed ones flagged (they landed in a region other than
the one their source neighbours chose); and, per published level, the cut's worst region against
its random groups (the margin, not only pass or fail) and the share of members off their region's
main piece on the map. The level figures are the cut's: rechecking them on the live subjects
needs the atlas's own tools (`python -m atlas review`, monthly).

"Re-cut due" is a threshold fixed before the first real update was measured (2026-10-04): more
than FLAGGED_DUE of a map's subjects flagged. It starts a person's decision, never a re-cut.
"""

import json

from . import store

FLAGGED_DUE = 0.02


def drift(path):
    """The drift table of one terrain file, as lines (none where it has no atlas)."""
    db = store.open_readonly(path)
    try:
        columns = {c[1] for c in db.execute("PRAGMA table_info(atlas_position)")}
        if "stale" not in columns:
            return ["atlas drift: this file's atlas predates T7.2 (no stale or flagged columns)"]
        version = db.execute("SELECT value FROM meta WHERE key = 'atlas_version'").fetchone()
        if version is None:
            return ["atlas drift: no atlas"]
        out = [f"atlas drift ({version[0]}): placed since the cut, stale (source changed, position "
               "kept), flagged (placed into another region than its source neighbours')",
               f"{'map':<9}{'subjects':>9}{'placed':>8}{'stale':>8}{'flagged':>9}  verdict"]
        levels = []
        for name, recipe in db.execute("SELECT map, recipe FROM atlas_map ORDER BY map").fetchall():
            n, placed, stale, flagged = db.execute(
                "SELECT count(*), sum(placed), sum(stale), sum(flagged) FROM atlas_position "
                "WHERE map = ?", (name,)).fetchone()
            due = (flagged or 0) / n > FLAGGED_DUE
            out.append(f"{name:<9}{n:>9}{placed or 0:>8}{stale or 0:>8}{flagged or 0:>9}  "
                       + (f"RE-CUT DUE: flagged above {FLAGGED_DUE:.0%} (a person's decision)"
                          if due else "as cut"))
            for f in json.loads(recipe).get("regions", {}).get("levels", []):
                w = f.get("worst_region") or {}
                levels.append(f"  {name} {f.get('name')} ({f.get('regions')}): worst region "
                              f"{w.get('members')} members, beats {w.get('random_groups_beaten')} "
                              f"of 100, {w.get('alike')} against an edge of "
                              f"{w.get('random_groups_edge')}"
                              + (f"; {f['off_main_piece']:.1%} of members off their region's "
                                 "main piece" if "off_main_piece" in f else ""))
        return out + ["levels, as cut:"] + levels
    finally:
        db.close()
