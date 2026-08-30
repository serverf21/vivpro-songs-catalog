# Decisions

This file records what was decided during normalization and API design, and why. It does not record who typed the code — see PROMPTS.md for that.

---

## 1. Data reconciliation

### 1.1 Merge key & duplicate definition
- **Decision:** Use `id` as the primary stable merge key. Titles cannot be used as unique keys due to collisions (e.g., "Perfect" appears twice in `songs_part2.json`).
- **Why:** Row indices are file-local starting at `0` and are unstable. `id` uniquely identifies tracks across pipelines, whereas titles can be shared by entirely different entities or duplicate tracks.
- **Rejected alternative & why:** 
  - *Positional index zipping:* Rejected because `songs_part1` has a sparse attribute map (`energy` is missing at row index `2`), which would silently misalign all subsequent rows.
  - *Title matching:* Rejected due to non-unique titles (e.g., multiple songs named "Perfect" with different IDs).

---

### 1.2 Conflict resolution between the two exports
- **Default rule (which file wins by default, and why):** `songs_part2.json` wins by default, as it represents a later pipeline run with schema extensions (like `valence`) and attempted type normalization.
- **Assumption I am making, and the evidence for it (or lack of it):** Assuming Pipeline 2 is more recent and authoritative. Evidence includes the presence of newer attributes (`valence`) and fewer string-typed numeric pollution issues, though it introduced its own anomalies (like the unit mismatch in `duration_ms`).
- **Scope of the rule — field-by-field or row-wholesale:** Field-by-field, to capture the highest fidelity data from both runs where possible.
- **Per-conflict overrides (verified against the actual raw rows for all 4 shared ids, not just the one caught in Stage 0 profiling):**

| id | field | default pick | actual pick | why |
| :--- | :--- | :---: | :---: | :--- |
| `4uLU6hMCjMI75M1A2tKUQC` | `danceability` | `0.74` (part2) | `0.74` (default confirmed) | `part1=0.727` vs `part2=0.74` — both values are valid (in-range, non-null); the override rule only fires when the preferred source's value is *invalid*, which isn't the case here, so the default stands. Not an override, a confirmation. |

The other 3 shared ids (`2takcwOaAZWiXQijPHIx7B`, `6DCZcSspjsKoFjzjrWoCEA`, `7qiZfU4dY1lWllzX7mPBI3`) have **no field disagreements** between the two files — the only difference for each is `valence` being absent from `part1` entirely, which is the one-file-only-attribute case (§1.5), not a conflict. Confirmed by diffing every column of every shared id's raw row, not assumed from the Stage 0 sample alone.

---

### 1.3 Bad values — rule per defect class

| # | Attribute / location | Defect observed | Rule applied | Flag emitted | Why not the alternative |
| :- | :--- | :--- | :--- | :--- | :--- |
| **1** | `part1.energy[2]` | missing key (sparse map) | join on `id`, not row index | n/a — structural fix | Positional zip would misalign every row after this point. |
| **2** | `part1.energy[10]` | "N/A" string sentinel | coerce to null | `energy_invalid_value_nulled` | Preserves the "we don't know" signal rather than fabricating a number. |
| **3** | `part1.acousticness[6]` | explicit null | keep as null, no imputation | *(none — retaining an existing null isn't a correction)* | Maintains data integrity without making unfounded assumptions; a flag would imply we altered something we didn't. |
| **4** | `part1.tempo[8]` | 0 (sentinel, not real) | convert to null | `tempo_sentinel_nulled` | A tempo of 0 BPM isn't physically real for a song. |
| **5** | `part1.title[1]` | leading/trailing whitespace | trim | `title_whitespace_trimmed` | Breaks exact-match lookup and joins otherwise; flagged because the stored value now differs from the source. |
| **6** | `part1.danceability[3]` | 1.42, out of 0–1 range | clip to `1.0` | `danceability_clipped_to_range` | Chose clip over null: preserves a usable value and the *direction* of the error (still "very danceable"), vs. discarding the signal entirely. |
| **7** | `part2.acousticness[7]` | -0.05, out of 0–1 range | clip to `0.0` | `acousticness_clipped_to_range` | Same reasoning as #6 — clip, not null, to keep the value usable. |
| **8** | numeric-as-string (multiple) | value is numeric but typed as string | coerce to float before range/sentinel checks | n/a (preprocessing) | Must run first, otherwise stringy "0" slips past the tempo-sentinel rule. |
| **9** | `part2.duration_ms` (min=158) | unit mismatch — seconds, not ms | detect below threshold, $\times 1000$ | `duration_unit_corrected` | See section 1.4 below. |
| **10** | `part2.title[4]` / `[12]` | duplicate title within one file ("Perfect" $\times 2$) | check IDs — distinct entities, keep both | n/a | Confirms these are two different songs, not a duplication error. |

*(Flag names above are exactly what `backend/normalize.py` emits into `data_quality_flags` — verified against the real `backend/songs.json`, not transcribed from memory.)*

---

### 1.4 The unit mismatch
- **How detected:** `duration_ms` values with implausibly small magnitude (`158`, `270`, `356` — i.e., under ~1000) cannot be milliseconds for a real song; they are plausible as seconds.
- **Threshold used:** `< 1000` (values less than 1 second or 1000 milliseconds).
- **Conversion applied:** Multiply values below the threshold by `1000`.
- **What's kept from the original:** Original raw value preserved alongside the corrected one in a metadata column (`raw_duration_ms`).
- **Failure mode of this heuristic:** A genuinely very short track or sound effect (< 1 second) would be misflagged and incorrectly inflated to several minutes.

---

### 1.5 Attribute present in only one export (`valence`, part2 only)
- **Decision:** Keep the attribute, filling with `null` for all rows originating from `songs_part1.json`.
- **Why:** Discarding `valence` throws away useful feature data from part2, while forcing a default value onto part1 rows would fabricate false data. Keeping it with nulls maintains backward compatibility and schema evolution.

---

### 1.6 How a consumer knows a value was repaired
- **Mechanism:** Include a `data_quality_flags: []` array property per row object, listing every data quality rule string that fired and modified or flagged that specific row during processing.

---

### 1.7 A defect visible on the frontend's scatter chart
- **Observation:** "21 Guns" (`id=64yrDBpcdwEdNY9loyEGbX`) plots at `danceability=1.0` exactly — the right-hand boundary of the chart. That's not an organic value; it's the row from §1.3 item 6, clipped down from a raw `1.42`. Anyone looking at the chart would see a point sitting precisely on the axis edge rather than distributed like the rest of the cloud — a plus, per the brief, not a problem: the chart itself surfaces the defect rather than hiding it.
- **A second thing the chart doesn't show:** "Yesterday" (`id=3AJwUDP919kvQ9QcozQPxg`) has `energy=null` after the N/A-sentinel fix, so the frontend's scatter filters it out of the plot entirely (there's no coordinate to place it at). It's flagged and visible in the table, just silently absent from the chart — worth knowing rather than assuming the chart shows every row.

---

## 2. API design

### 2.1 Endpoint shapes
- **List/paginate:** `GET /songs?page=&size=&sort_by=&order=` — all query params, 1-indexed `page`.
- **Title lookup:** `GET /songs/search?title=` — title as a **query param**, not a path segment.
- **Rating:** `POST /songs/{id}/rating` — `id` in the path, rating in the request body.
- **Why these shapes:** `id` values are short, safe, URL-friendly tokens, so putting `id` in a path segment is fine. Titles are not — this dataset has titles with accents ("Naïve", "Café del Mar") and no guarantee against `/`, `?`, or `#` showing up in a real title. Putting an arbitrary title in a path segment (as `review/buggy_api.py` does) either breaks the router outright or forces the caller to know exactly how to encode it; `REVIEW.md` §S7 is this exact mistake caught in someone else's code, which is the concrete evidence behind choosing a query param here instead. Rating goes in the body, not a query param, because "1–5 integer" is a validated, structured input the client shouldn't be able to bypass by hand-editing a URL.

### 2.2 Non-unique titles
- **How the contract handles it:** Lookup always returns a list, even for a single match, and zero matches is `404` rather than an empty `200` list. Confirmed necessary, not theoretical — "Perfect" is duplicated within `songs_part2.json` itself (`id=0tgVpDi06FyKpA1z0VMD4v` and `id=7dNsHhGeGU5MV01r06O8gK`), and both survive as separate rows after merging on `id` (§1.1). A bare-object response here — the trap the brief calls out explicitly — would have silently thrown one of them away.

### 2.3 Sorting across the full dataset
- **How enforced:** `backend/api.py`'s `sort_rows()` sorts the entire in-memory dataset first (nulls always last, regardless of direction), and the page is sliced from the already-sorted result — never the reverse. Commented in the code as a non-negotiable per the brief.
- **How a regression would be caught:** `tests/test_api.py::test_sorting_spans_the_full_dataset`. Not just written and trusted — it was empirically checked against a hand-built buggy "slice-then-sort-the-page" implementation on the real dataset to confirm it actually fails under that bug rather than merely looking like it would (logged in `PROMPTS.md` entry 4).

### 2.4 Rating identity
- **Rate by id, not title — why:** Same root cause as §2.2 — two songs share the title "Perfect" in this dataset. Rating by title is not a hypothetical ambiguity here, it's a guaranteed collision: `review/buggy_api.py` does exactly this (`POST /songs/{title}/rating`) and it's `REVIEW.md`'s Blocker B2 — rating "Perfect" always lands on whichever of the two rows happens to be first in file order, silently, with no way to rate the other. Rating by `id` makes that collision structurally impossible.

### 2.5 Persistence choice
- **Choice:** Flat file (`backend/ratings.json`), a JSON object mapping `id → rating`. Loaded into memory once at startup, rewritten in full on every successful `POST`.
- **Trade-off accepted:** Not safe under genuinely concurrent writes (no file lock — a race is possible, mirroring `REVIEW.md` §S3/S4's critique of the reference file, just at much lower odds since writes are infrequent and the dataset is small) and doesn't scale past a single process. Accepted because the brief explicitly allows "in-memory, file, or DB — pick the smallest thing that persists," and a flat file is the smallest thing that survives a restart, which is the actual requirement, for a single-user local take-home. A real deployment would need a DB (or at least a file lock) the moment more than one worker process or concurrent user exists.

---

## 3. Deliberately left out

| What | Why | What I'd do with more time |
|---|---|---|
| SQLite or any real database | The brief explicitly allows file-based persistence for "persists across requests"; a flat JSON file is the smallest thing that satisfies it. | Move `ratings.json` (and `songs.json`) into SQLite the moment more than one process needs to see the same ratings, or writes become frequent enough for the no-lock race in §2.5 to matter in practice. |
| A file lock / DB transaction around rating writes | Same reasoning as above — single local process, infrequent writes, race window is real but narrow. | Add a lock (or move to a DB with real transactions) before this runs behind more than one worker. |
| Any endpoint beyond the three specified (no `/stats`, no bulk export, no auth) | Prompt 2.2 explicitly said "implement exactly this contract... do not add endpoints" — `review/buggy_api.py`'s uninvited `/stats/duration` (and its crash bugs) is the cautionary example for exactly why. | Add a stats endpoint only if a real consumer asks for one, with the same validation rigor as the other three. |
| Substring / fuzzy title search | Chose exact-after-normalize (casefold + whitespace strip + accent-fold) over substring matching for a tighter, more predictable contract. | Add a separate, explicitly-named "search" mode (vs. "lookup") if partial-title matching turns out to be a real user need. |
| Sorting/pagination on the search-results table in the frontend | `/songs/search` doesn't accept `sort_by`/`order` in the contract, so the frontend disables header-sorting there rather than faking a client-side sort (which §3 of Prompt 4.1 explicitly forbids for the main table anyway). | Extend the search contract to accept sorting if result sets ever grow large enough to need it. |
| A placeholder or visible marker for chart points with a null coordinate | "Yesterday" (`energy=null`, §1.7) is silently dropped from the scatter plot rather than shown with a substitute value, since a substitute would be fabricated data. | Add a small "N rows excluded (missing energy/danceability)" caption under the chart so the omission is visible, not just true. |