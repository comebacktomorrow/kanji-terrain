"""What changed between two terrain files: meta, sources, subjects, relations per type, and
the other tables.

Relations are matched on their key (type, a, b), which is stable across builds; row order and
file bytes are not compared. A change is any difference in dimension, directedness, evidence
or sources. Changes to hub counts alone are counted apart: one new word containing 人 changes
the group_size of every relation that runs through 人, and says nothing new about those pairs.
The other tables (T2's alignment, T3's kanji facts, T3a's answer lists, T4a's dictionary
English and meaning vectors) are matched on their primary keys, and a table an older file does
not have counts as empty. A vector counts as changed when a single bit of it has.
"""

import json
from pathlib import Path

from . import drift, store

COLUMNS = ("dimension", "directed", "evidence", "sources")
HUB_KEYS = {"group_size", "component_of_count"}


def without_hub_counts(value):
    if isinstance(value, dict):
        return {k: without_hub_counts(v) for k, v in value.items() if k not in HUB_KEYS}
    if isinstance(value, list):
        return [without_hub_counts(v) for v in value]
    return value


def _has_table(db, schema, table):
    return db.execute(f"SELECT 1 FROM {schema}.sqlite_master WHERE type = 'table' AND name = ?",
                      (table,)).fetchone() is not None


def _table_changes(db, table):
    """(old rows, new rows, added, removed, changed) for one table, by its primary key."""
    present = {s: _has_table(db, s, table) for s in ("old", "main")}
    count = {s: db.execute(f"SELECT count(*) FROM {s}.{table}").fetchone()[0] if present[s]
             else 0 for s in present}
    if not (present["old"] and present["main"]):
        return count["old"], count["main"], count["main"], count["old"], 0
    keys = [k.strip() for k in store.ORDER[table].split(",")]
    columns = [c[1] for c in db.execute(f"PRAGMA main.table_info({table})")]
    shared = set(c[1] for c in db.execute(f"PRAGMA old.table_info({table})"))
    on = " AND ".join(f"o.{k} = n.{k}" for k in keys)
    added = db.execute(f"SELECT count(*) FROM main.{table} n LEFT JOIN old.{table} o ON {on} "
                       f"WHERE o.{keys[0]} IS NULL").fetchone()[0]
    removed = db.execute(f"SELECT count(*) FROM old.{table} o LEFT JOIN main.{table} n ON {on} "
                         f"WHERE n.{keys[0]} IS NULL").fetchone()[0]
    differs = " OR ".join(f"n.{c} IS NOT o.{c}" for c in columns
                          if c in shared and c not in keys) or "0"
    changed = db.execute(f"SELECT count(*) FROM main.{table} n JOIN old.{table} o ON {on} "
                         f"WHERE {differs}").fetchone()[0]
    return count["old"], count["main"], added, removed, changed


def _label(db, schema, sid):
    row = db.execute(f"SELECT characters FROM {schema}.subject WHERE id = ?", (sid,)).fetchone()
    return f"{sid} {row[0]}" if row and row[0] else str(sid)


def report(old_path, new_path, examples=5):
    db = store.open_readonly(new_path)
    try:
        db.execute("ATTACH DATABASE ? AS old",
                   (Path(old_path).resolve().as_uri() + "?mode=ro",))
        out = [f"old: {old_path}", f"new: {new_path}", ""]

        changed_meta = db.execute(
            "WITH k AS (SELECT key FROM main.meta UNION SELECT key FROM old.meta) "
            "SELECT k.key, o.value, n.value FROM k LEFT JOIN main.meta n ON n.key = k.key "
            "LEFT JOIN old.meta o ON o.key = k.key "
            "WHERE n.value IS NOT o.value ORDER BY k.key").fetchall()
        out.append("meta:" + ("" if changed_meta else " unchanged"))
        for key, before, after in changed_meta:
            out.append(f"  {key}: {before!r} -> {after!r}")

        changed_sources = db.execute(
            "WITH k AS (SELECT key FROM main.source UNION SELECT key FROM old.source) "
            "SELECT k.key, o.version, n.version FROM k "
            "LEFT JOIN main.source n ON n.key = k.key LEFT JOIN old.source o ON o.key = k.key "
            "WHERE n.sha256 IS NOT o.sha256 OR n.licence IS NOT o.licence "
            "OR n.licence_checked IS NOT o.licence_checked ORDER BY k.key").fetchall()
        out.append("sources:" + ("" if changed_sources else " unchanged"))
        for key, before, after in changed_sources:
            out.append(f"  {key}: {before} -> {after}")

        for label, sql in (
            ("subjects added", "SELECT n.id FROM main.subject n LEFT JOIN old.subject o "
                               "ON o.id = n.id WHERE o.id IS NULL ORDER BY n.id"),
            ("subjects removed", "SELECT o.id FROM old.subject o LEFT JOIN main.subject n "
                                 "ON n.id = o.id WHERE n.id IS NULL ORDER BY o.id"),
            ("subjects changed", "SELECT n.id FROM main.subject n JOIN old.subject o "
                                 "ON o.id = n.id WHERE n.type IS NOT o.type "
                                 "OR n.level IS NOT o.level OR n.characters IS NOT o.characters "
                                 "OR n.component_of_count IS NOT o.component_of_count "
                                 "ORDER BY n.id"),
        ):
            ids = [r[0] for r in db.execute(sql)]
            schema = "old" if "removed" in label else "main"
            shown = ", ".join(_label(db, schema, i) for i in ids[:examples])
            out.append(f"{label}: {len(ids)}" + (f"  e.g. {shown}" if ids else ""))

        out.append("")
        out.append(f"{'relation type':<24}{'old':>9}{'new':>9}{'added':>9}{'removed':>9}"
                   f"{'changed':>9}{'hubs only':>11}")
        types = [r[0] for r in db.execute(
            "SELECT type FROM main.relation UNION SELECT type FROM old.relation ORDER BY 1")]
        differs = " OR ".join(f"n.{c} IS NOT o.{c}" for c in COLUMNS)
        details = []
        for rtype in types:
            count = {s: db.execute(f"SELECT count(*) FROM {s}.relation WHERE type = ?",
                                   (rtype,)).fetchone()[0] for s in ("old", "main")}
            added = db.execute(
                "SELECT n.a, n.b FROM main.relation n LEFT JOIN old.relation o "
                "ON o.type = n.type AND o.a = n.a AND o.b = n.b "
                "WHERE n.type = ? AND o.a IS NULL ORDER BY n.a, n.b", (rtype,)).fetchall()
            removed = db.execute(
                "SELECT o.a, o.b FROM old.relation o LEFT JOIN main.relation n "
                "ON n.type = o.type AND n.a = o.a AND n.b = o.b "
                "WHERE o.type = ? AND n.a IS NULL ORDER BY o.a, o.b", (rtype,)).fetchall()
            changed, hubs_only = [], 0
            for row in db.execute(
                    "SELECT n.a, n.b, o.evidence, n.evidence, "
                    "o.dimension IS n.dimension AND o.directed IS n.directed "
                    "AND o.sources IS n.sources FROM main.relation n "
                    "JOIN old.relation o ON o.type = n.type AND o.a = n.a AND o.b = n.b "
                    f"WHERE n.type = ? AND ({differs}) ORDER BY n.a, n.b", (rtype,)):
                a, b, before, after, same_columns = row
                if same_columns and (without_hub_counts(json.loads(before))
                                     == without_hub_counts(json.loads(after))):
                    hubs_only += 1
                else:
                    changed.append((a, b, before, after))
            out.append(f"{rtype:<24}{count['old']:>9}{count['main']:>9}{len(added):>9}"
                       f"{len(removed):>9}{len(changed):>9}{hubs_only:>11}")
            for kind, rows, schema in (("added", added, "main"), ("removed", removed, "old")):
                for a, b in rows[:examples]:
                    details.append(f"  {rtype} {kind}: {_label(db, schema, a)} / "
                                   f"{_label(db, schema, b)}")
            for a, b, before, after in changed[:examples]:
                details.append(f"  {rtype} changed: {_label(db, 'main', a)} / "
                               f"{_label(db, 'main', b)}\n    was {before}\n    now {after}")
        out.append("")
        out.append(f"{'table':<24}{'old':>9}{'new':>9}{'added':>9}{'removed':>9}{'changed':>9}")
        for table in store.TABLES:
            if table in ("meta", "source", "subject", "relation"):
                continue
            old_rows, new_rows, added, removed, changed = _table_changes(db, table)
            out.append(f"{table:<24}{old_rows:>9}{new_rows:>9}{added:>9}{removed:>9}{changed:>9}")
        if details:
            out += ["", "examples:"] + details
        out.append("")
        out.extend(drift.drift(new_path))
        return "\n".join(out) + "\n"
    finally:
        db.close()
