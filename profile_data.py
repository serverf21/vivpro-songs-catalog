"""Throwaway data profiler for Stage 0. Reports facts only — no cleaning,
no judgments, no fixes. Run it yourself and read the output."""
import json
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
FILES = ["songs_part1.json", "songs_part2.json"]


def load(path):
    with open(path) as f:
        return json.load(f)


def is_numeric_string(s):
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


def profile_file(name, data):
    print(f"\n=== {name} ===")
    attrs = list(data.keys())
    print(f"Top-level attributes ({len(attrs)}): {attrs}")
    id_keys = set(data.get("id", {}).keys())

    for attr in attrs:
        values = data[attr]
        keys = set(values.keys())
        print(f"\n--- {attr} ---")
        print(f"  row-index keys present: {len(keys)}")
        if attr != "id":
            missing, extra = id_keys - keys, keys - id_keys
            if missing:
                print(f"  in id but missing here: {sorted(missing, key=int)}")
            if extra:
                print(f"  here but missing from id: {sorted(extra, key=int)}")
            if not missing and not extra:
                print("  key set matches id exactly")

        types = sorted({type(v).__name__ for v in values.values()})
        print(f"  distinct value types: {types}")

        nums = {k: v for k, v in values.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)}
        if nums:
            vals = list(nums.values())
            print(f"  numeric min/max: {min(vals)} / {max(vals)}")
            zeros = [k for k, v in nums.items() if v == 0]
            if zeros:
                print(f"  value exactly 0 at: {sorted(zeros, key=int)}")

        nulls = [k for k, v in values.items() if v is None]
        if nulls:
            print(f"  null at indices: {sorted(nulls, key=int)}")

        if nums and len(nums) < len(values):
            bad = [(k, v) for k, v in values.items()
                   if v is not None and not isinstance(v, (int, float))
                   and not is_numeric_string(v)]
            if bad:
                print(f"  non-numeric values in mostly-numeric column: {bad}")

        strs = {k: v for k, v in values.items() if isinstance(v, str)}
        if strs:
            ws = [k for k, v in strs.items() if v != v.strip()]
            if ws:
                print(f"  leading/trailing whitespace at: {sorted(ws, key=int)}")
            nt = [k for k, v in strs.items() if v.strip() != v.strip().title()]
            if nt:
                print(f"  not title-case at: {nt}")


def cross_file(name1, data1, name2, data2):
    print(f"\n=== Cross-file: {name1} vs {name2} ===")
    attrs1, attrs2 = set(data1.keys()), set(data2.keys())
    only1, only2 = attrs1 - attrs2, attrs2 - attrs1
    if only1:
        print(f"  attributes only in {name1}: {sorted(only1)}")
    if only2:
        print(f"  attributes only in {name2}: {sorted(only2)}")

    idx1 = {v: k for k, v in data1.get("id", {}).items()}
    idx2 = {v: k for k, v in data2.get("id", {}).items()}
    shared_ids = set(idx1) & set(idx2)
    print(f"  shared ids across files: {len(shared_ids)}")

    for sid in sorted(shared_ids, key=str):
        for attr in attrs1 & attrs2:
            v1, v2 = data1[attr].get(idx1[sid]), data2[attr].get(idx2[sid])
            if v1 != v2:
                print(f"  id={sid} attr={attr}: {name1}={v1!r} vs {name2}={v2!r}")

    def title_dupes(name, data):
        seen = {}
        for i, t in data.get("title", {}).items():
            seen.setdefault(t, []).append(i)
        dupes = {t: i for t, i in seen.items() if len(i) > 1}
        if dupes:
            print(f"  duplicate titles within {name}: {dupes}")

    title_dupes(name1, data1)
    title_dupes(name2, data2)

    both = set(data1.get("title", {}).values()) & set(data2.get("title", {}).values())
    if both:
        print(f"  titles in both files: {sorted(both)}")


def main():
    datasets = {f: load(DATA_DIR / f) for f in FILES}
    for f in FILES:
        profile_file(f, datasets[f])
    cross_file(FILES[0], datasets[FILES[0]], FILES[1], datasets[FILES[1]])


if __name__ == "__main__":
    main()
