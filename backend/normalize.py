"""Stage 1: pivot the two column-oriented exports, clean per-row defects,
reconcile shared ids across files, and emit backend/songs.json.

Rules implemented (see notes.md for the human-authored spec):
1. Merge key = id (row indices are file-local, not stable).
2. Same id = same song; same title/different id = distinct entities (this
   falls out naturally from merging on id, no special-case code needed).
3. Conflict resolution: field-by-field, part2 wins by default, EXCEPT a
   valid value beats an invalid (null) one from the preferred source.
4. Per-defect rules: numeric-as-string coercion, sentinel-string nulling,
   tempo=0 nulling, probability range clipping, duration unit fix, title
   whitespace trim.
5. Flagging: data_quality_flags list per row; raw_duration_ms sidecar for
   the unit fix.
6. Unit fix: duration_ms < 1000 is treated as seconds, multiplied by 1000.
7. One-file-only attributes (e.g. valence): kept, defaulting to None for
   rows from the file that lacks them.
"""
import json
from collections import Counter
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
OUT_PATH = Path(__file__).parent / "songs.json"
PART1, PART2 = "songs_part1.json", "songs_part2.json"

ID_COL, TITLE_COL = "id", "title"
SKIP_COLS = {ID_COL, TITLE_COL, "data_quality_flags"}
PROBABILITY_COLS = ("danceability", "acousticness")
TEMPO_COL = "tempo"
DURATION_COL = "duration_ms"
DURATION_UNIT_THRESHOLD = 1000


def load(path):
    with open(path) as f:
        return json.load(f)


def pivot(data, all_columns):
    """Build rows by looking up each attribute by id's index keys.
    Attribute maps are sparse — never zip columns positionally."""
    id_map = data.get(ID_COL, {})
    rows = []
    for idx in sorted(id_map, key=int):
        rows.append({col: data.get(col, {}).get(idx) for col in all_columns})
    return rows


def coerce_numeric_strings(row):
    row = dict(row)
    for k, v in row.items():
        if k in SKIP_COLS or not isinstance(v, str):
            continue
        try:
            row[k] = float(v)
        except ValueError:
            pass
    return row, []


def null_invalid_numeric_strings(row):
    row, flags = dict(row), []
    for k, v in row.items():
        if k in SKIP_COLS or not isinstance(v, str):
            continue
        row[k] = None
        flags.append(f"{k}_invalid_value_nulled")
    return row, flags


def null_tempo_sentinel(row):
    row, flags = dict(row), []
    if row.get(TEMPO_COL) == 0:
        row[TEMPO_COL] = None
        flags.append(f"{TEMPO_COL}_sentinel_nulled")
    return row, flags


def clip_probability_range(row):
    row, flags = dict(row), []
    for col in PROBABILITY_COLS:
        v = row.get(col)
        if not isinstance(v, (int, float)):
            continue
        if v < 0:
            row[col] = 0.0
            flags.append(f"{col}_clipped_to_range")
        elif v > 1:
            row[col] = 1.0
            flags.append(f"{col}_clipped_to_range")
    return row, flags


def fix_duration_unit(row):
    row, flags = dict(row), []
    v = row.get(DURATION_COL)
    if isinstance(v, (int, float)) and v < DURATION_UNIT_THRESHOLD:
        row["raw_duration_ms"] = v
        row[DURATION_COL] = v * 1000
        flags.append("duration_unit_corrected")
    return row, flags


def trim_title(row):
    row, flags = dict(row), []
    v = row.get(TITLE_COL)
    if isinstance(v, str) and v.strip() != v:
        row[TITLE_COL] = v.strip()
        flags.append("title_whitespace_trimmed")
    return row, flags


def clean_row(row):
    flags = []
    for rule in (coerce_numeric_strings, null_invalid_numeric_strings,
                 null_tempo_sentinel, clip_probability_range,
                 fix_duration_unit, trim_title):
        row, new_flags = rule(row)
        flags.extend(new_flags)
    row["data_quality_flags"] = flags
    return row


def merge_by_id(rows1, rows2, all_columns):
    """part2 wins by default, field-by-field; a valid value beats an
    invalid (null) one from the preferred source."""
    by_id1 = {r[ID_COL]: r for r in rows1}
    by_id2 = {r[ID_COL]: r for r in rows2}
    shared = set(by_id1) & set(by_id2)

    merged_rows, overrides = [], []
    for sid in sorted(shared):
        r1, r2 = by_id1[sid], by_id2[sid]
        merged = {}
        for col in all_columns:
            v1, v2 = r1.get(col), r2.get(col)
            if v2 is None and v1 is not None:
                merged[col] = v1
                overrides.append({"id": sid, "field": col,
                                   "default_pick": v2, "actual_pick": v1,
                                   "why": "part2 value missing/invalid; part1 had a valid value"})
            else:
                merged[col] = v2
        merged["data_quality_flags"] = sorted(
            set(r1.get("data_quality_flags", [])) | set(r2.get("data_quality_flags", []))
        )
        merged_rows.append(merged)

    for sid, r in by_id1.items():
        if sid not in shared:
            merged_rows.append(r)
    for sid, r in by_id2.items():
        if sid not in shared:
            merged_rows.append(r)

    return merged_rows, overrides, len(shared)


def main():
    data1, data2 = load(DATA_DIR / PART1), load(DATA_DIR / PART2)
    all_columns = sorted(set(data1) | set(data2))

    rows1 = [clean_row(r) for r in pivot(data1, all_columns)]
    rows2 = [clean_row(r) for r in pivot(data2, all_columns)]
    merged_rows, overrides, shared_count = merge_by_id(rows1, rows2, all_columns)

    with open(OUT_PATH, "w") as f:
        json.dump(merged_rows, f, indent=2)

    print(f"rows in from {PART1}: {len(rows1)}")
    print(f"rows in from {PART2}: {len(rows2)}")
    print(f"rows merged on shared id: {shared_count}")
    print(f"rows out: {len(merged_rows)}")

    flag_counts = Counter(f for row in merged_rows for f in row["data_quality_flags"])
    print("\nflag counts:")
    for flag, count in sorted(flag_counts.items()):
        print(f"  {flag}: {count}")

    if overrides:
        print("\ncross-file field overrides (part1 used instead of default part2):")
        for o in overrides:
            print(f"  id={o['id']} field={o['field']} "
                  f"default(part2)={o['default_pick']!r} chosen(part1)={o['actual_pick']!r} "
                  f"— {o['why']}")


if __name__ == "__main__":
    main()
