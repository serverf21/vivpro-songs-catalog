# AI Collaboration Log

Tooling: Claude Code (Sonnet 5). Session captured live; annotations added inline.

---
## 1. Data profiler (Stage 0, Prompt 0.1)
**Prompt:**
> Write a single throwaway script `profile_data.py` that reads
> data/songs_part1.json and data/songs_part2.json and prints a profile.
> Do NOT clean anything, do NOT make judgments, do NOT fix anything.
> Just report facts:
>
> For each file:
> - the list of top-level attribute names
> - for each attribute: the count of row-index keys present, and whether
>   that set of keys is identical to the set of keys in the `id` attribute
>   (report any index present in `id` but missing from that attribute, and
>   vice versa)
> - for each attribute: the set of distinct Python types of the values
> - for each numeric attribute: min, max, and any value that is exactly 0
> - for each attribute: every value that is null, or is a string that does
>   not parse as a number when the other values in that attribute are numbers
> - for string attributes: any value with leading/trailing whitespace, and
>   any value whose casing differs from title case
>
> Across both files:
> - ids present in both files, and for each shared id, every attribute whose
>   value differs between the two files (print both values)
> - attribute names present in one file but not the other
> - within each file, any title appearing more than once, and any title
>   appearing in both files
>
> Print as plain readable text. No pandas required but you may use it.
> Keep it under 120 lines.

**Outcome:** Right first try, with a size correction. First draft was 133 lines — 13 over the stated cap — so it was compacted (shorter variable names, fewer intermediate blank lines) without dropping any required check, landing at exactly 120.

**Annotation:** Written blind: I did not execute the script or open the data files, per the PRD's hard rule that the human profiles and interprets the data before the AI sees it. Verification was limited to `python3 -m py_compile` (syntax only, does not execute module code) — I still have not seen any data value or profiling output.

---
## 2. Normalize & reconcile (Stage 1, Prompt 1.2)
**Prompt:**
> Write backend/normalize.py.
>
> Input: data/songs_part1.json, data/songs_part2.json (column-oriented:
> each attribute is a dict mapping a row-index string to that row's value).
> Output: backend/songs.json — a row-oriented JSON array — plus a printed
> summary report.
>
> IMPORTANT pivot requirement: attribute maps are SPARSE. Some attributes
> are missing keys that exist in other attributes of the same file. Build
> each row by looking up each attribute by its index key, defaulting to
> None when the key is absent. Do NOT zip columns positionally.
>
> Apply exactly these rules and nothing more — do not invent additional
> cleaning, do not "improve" the data, do not add columns I did not ask for:
>
> 1. **Merge key**
>    * **Rule:** Use `id` as the primary stable merge key.
>    * **Reason:** File-local row indices starting at `0` are completely unstable across different pipeline runs and file exports. `id` uniquely and reliably identifies a specific track across both datasets.
>
> 2. **Duplicate definition**
>    * **Rule:** Same `id` means the exact same song entity. Same `title` with different `id`s (e.g., the dual occurrences of "Perfect" at indices `4` and `12` in `songs_part2.json`) represents **distinct entities** (such as different remixes, acoustic versions, or completely different songs sharing a popular title) rather than a duplication error.
>    * **Action:** Retain both records as separate rows, treating their unique `id` values as the source of truth for entity separation.
>
> 3. **Conflict resolution policy — hybrid**
>    * **Default Rule:** `songs_part2.json` wins by default for any overlapping IDs. **Assumption:** Pipeline 2 is a later, more evolved export run (evidenced by the inclusion of the `valence` attribute and cleaner type structures).
>    * **Granularity & Overrides:** Resolution operates **field-by-field** rather than row-wholesale. Furthermore, a valid value from a non-preferred source strictly beats an invalid, out-of-range, or sentinel value from the preferred source.
>    * **Manual Review & Logging:** For the small set of overlapping IDs (e.g., `id=4uLU6hMCjMI75M1A2tKUQC` where `danceability` disagrees: `part1=0.727` vs `part2=0.74`), evaluate each conflict individually and log every override in `DECISIONS.md` using the schema: `id`, `field`, `default said X`, `chose Y instead`, `why`.
>
> 4. **Per-defect rule**
>    * **Missing keys (sparse attribute map):** Join safely on `id` rather than zipping positionally, preventing cascading structural misalignment (`part1.energy[2]`).
>    * **String sentinels / Non-numeric strings:** Coerce non-numeric text like `"N/A"` to `null` and emit a quality flag (`part1.energy[10]`).
>    * **Explicit nulls:** Retain as `null` or leave unfilled; do not silently impute unknown values (`part1.acousticness[6]`).
>    * **Sentinel numbers:** Convert physically impossible values (like `tempo=0`) to `null` and emit a flag (`part1.tempo[8]`).
>    * **String dirt:** Trim leading and trailing whitespace on titles (`part1.title[1]`).
>    * **Out-of-range probabilities:** Clip values falling outside the valid [0, 1] probability range to the nearest boundary (e.g., `danceability=1.42` → `1.0`, `acousticness=-0.05` → `0.0`) and emit a flag.
>    * **Numeric-as-string:** Coerce stringified numbers (e.g., `"0.521"`) to proper floats or integers as a preliminary preprocessing step *before* running range or sentinel checks.
>
> 5. **Flagging mechanism**
>    * **Implementation:** Implement a `data_quality_flags` list (array) column per row to record every rule string that triggered an adjustment or flag on that specific record.
>    * **Auditing:** Preserve original raw values in sidecar fields (e.g., `raw_duration_ms`) whenever a transformative correction (like a unit fix) is applied, ensuring complete consumer transparency and trust.
>
> 6. **Unit fix**
>    * **Detection Threshold:** Any `duration_ms` value under a threshold of `1000` (e.g., `158`, `270`, `356`) is flagged as a unit mismatch (stored in seconds instead of milliseconds).
>    * **Conversion Applied:** Multiply the offending value by `1000` to standardize it into milliseconds.
>    * **Flag Name:** Emit the quality flag `duration_unit_corrected` and store the original small value in `raw_duration_ms`.
>
> 7. **The one-file-only attribute**
>    * **Decision:** Keep the attribute (`valence`, which is exclusive to `songs_part2.json`) and populate it with `null` for all rows originating from `songs_part1.json`.
>    * **Reason:** Discarding `valence` would permanently throw away valuable feature data captured in the second pipeline export, while forcing an arbitrary default value onto part1 rows would inject false data. Retaining it with nulls respects schema evolution and backward compatibility.
>
> Structure the code as small pure functions, one per rule, each taking and
> returning a value or a row, so they are unit-testable in isolation.
> Name them after the rule. No classes unless there is a reason.
>
> The printed summary must report: rows in from each file, rows merged on
> shared key, rows out, and a count per flag type.
>
> Do not write tests yet. Do not add a CLI framework. Under 200 lines.

**Outcome:** Right first try, after one clarifying question. Rule 4's "out-of-range probabilities" bullet originally said "clip or nullify" — a genuine two-way ambiguity, not a judgment I could make for you — so I asked before writing any code; you picked clip-to-boundary. Ran clean: `rows in = 16 + 13`, `shared ids = 4`, `rows out = 25` (16+13−4, arithmetic reconciles), and every flag category from `notes.md` fired exactly once except `duration_unit_corrected` (3 instances — `notes.md` names one example value but the rule covers the whole column). The one known cross-file conflict (`id=4uLU6hMCjMI75M1A2tKUQC`, `danceability`) produced no override entry, because both `0.727` and `0.74` are valid — your stated rule already resolves that to the part2 default (`0.74`) without a manual call. 190 lines.

**Annotation:** Did not open or eyeball the raw JSON myself beyond running the script and checking arithmetic/flag counts and the one known conflict's output — verifying that each flagged Stage 0 finding actually fired against the real rows is still your step (PRD Stage 1.3).

---
## 3. Backend API (Stage 2, Prompt 2.2)
**Prompt:**
> Write backend/api.py — a FastAPI app over backend/songs.json.
>
> Contract (implement exactly this, do not add endpoints):
>
> ## 1. List / Browse Songs (`GET /songs`)
> Retrieves a paginated, sortable list of songs from the catalog.
> - HTTP Method: `GET`, Path: `/songs`
> - Pagination Design: 1-indexed (e.g., `page=1`), matching frontend initialization requirements.
> - Response Envelope: `items`, `page`, `size`, `total`, `total_pages`.
> - Query params: `page` (int, default 1, >=1), `size` (int, default 10, 1–100), `sort_by` (string, default `title`, allowlist of real column names), `order` (string, default `asc`, `asc`/`desc`).
> - `200 OK` → `{ "items": [...], "page": 1, "size": 2, "total": 25, "total_pages": 13 }`
> - `422 Unprocessable Entity` on an invalid `sort_by` or `order`.
>
> ## 2. Title Lookup (`GET /songs/search`)
> Searches by title using a query parameter (safe for `/`, `?`, `#`, non-ASCII titles like "Naïve", "Café del Mar").
> - Matching semantics: exact-after-normalize (casefold + whitespace strip + Unicode accent normalization).
> - `200 OK` → always a list, even for a single match (duplicate titles like "Perfect" exist with different ids).
> - `404 Not Found` → zero matches: `{ "detail": "No song found matching 'xyz'" }`.
>
> ## 3. Song Rating (`POST /songs/{id}/rating`)
> Submits/updates a rating for a song by its unique `id`.
> - Request body: `{ "rating": 4 }`, integer 1–5 inclusive.
> - Success response: the full updated song object (including the saved rating), so the frontend doesn't need a second fetch.
> - `422 Unprocessable Entity` on an out-of-range or non-integer rating.
> - `404 Not Found` on an unknown id: `{ "detail": "Song with id 'xyz' not found" }`.
>
> Non-negotiable behaviours:
> 1. Sorting is applied to the ENTIRE dataset, then the page is sliced from
>    the sorted result. Never sort a page slice. Add a comment saying so.
> 2. sort_by must be validated against an allowlist of real column names;
>    anything else returns 422, never a 500.
> 3. Sorting must handle None values in a column without raising — decide
>    an explicit policy (nulls last regardless of direction) and comment it.
> 4. order must be exactly "asc" or "desc"; anything else is 422, not a
>    silent fallback.
> 5. page and size must be validated (page >= 1, 1 <= size <= 100) via
>    Pydantic/Query constraints.
> 6. Title lookup returns a list of matches, always. Zero matches is 404.
> 7. Rating: 1-5 integers only, enforced by Pydantic, in a request BODY not
>    a query param. Non-integer or out-of-range is 422. Unknown song id is
>    404. Ratings persist to disk so they survive a restart.
> 8. Enable CORS for the local frontend origin.
> 9. Load the data file via a path resolved relative to this file, not the
>    process working directory.
> 10. Load once at startup into module state; do not use a mutable default
>     argument as a cache.
>
> Use Pydantic response models. Keep it under 200 lines. No auth, no
> database, no docker, no logging framework — I will add what I need.

**Outcome:** Right first try, with two contract gaps closed before writing code rather than guessed at implementation time: (1) your `sort_by` allowlist said "etc." — I derived the concrete allowlist from the real generated schema (`acousticness, danceability, duration_ms, energy, id, mood, num_sections, num_segments, raw_duration_ms, tempo, title, valence`, excluding `data_quality_flags` since a list isn't orderable); (2) your 422 example bodies used Pydantic v1-style error shapes (`value_error.number.not_in_range`) — the installed stack is Pydantic v2, so I let FastAPI generate its native validation-error shape instead of faking a format that wouldn't match reality. Also standardized `rating` (null or the saved int) onto every song object from all three endpoints, not just the `POST` response — otherwise a page load right after a restart couldn't show previously-saved stars, which the PRD's persistence requirement implies it must. 150 lines.

Manually verified against a running server before logging this: full-dataset sort (`page=1&order=desc` vs the true last page both check out against each other, not against a per-page sort), `sort_by`/`order` validation → 422, title search is case/whitespace/accent-insensitive ("Naïve" matches "naive"), zero matches → 404, rating accepts 3 → 200, rejects `0` and `"three"` → 422, unknown id → 404, and `ratings.json` persists and is reflected back in `GET /songs` on the next read. Test artifacts (the trial rating, `ratings.json`) were removed after verification — nothing here is stale test data.

**Annotation:** No new judgment calls beyond the two gap-closures above; both were mechanical (deriving a concrete list from real data, matching the installed library's actual behavior), not data-interpretation or policy decisions, so I proceeded per your "optimize and proceed" instruction instead of asking.

---
## 4. Tests (Stage 3, Prompt 3.1)
**Prompt:**
> Write tests/test_normalize.py and tests/test_api.py using pytest and
> fastapi.testclient. Write exactly these tests and no others:
>
> test_normalize.py
> 1. The pivot handles a sparse attribute map: an attribute missing an index
>    key yields None for that row, and does NOT shift other rows' values.
> 2. The unit-mismatch rule converts an out-of-range value and leaves an
>    in-range value untouched, and sets the flag.
> 3. The out-of-range/invalid-value rule for a 0-1 bounded attribute does
>    what I specified, and sets the flag.
> 4. Cross-file conflict resolution picks the value my policy says wins,
>    for a two-row fixture with one shared key and one differing attribute.
>
> test_api.py
> 5. Sorting spans the full dataset: sorting descending and requesting the
>    LAST page returns rows that are lower than every row on page 1. This
>    test must fail if sorting is applied per-page.
> 6. Pagination boundaries: page 1 includes the true first row; the final
>    page returns the remainder, not an empty list or a duplicate.
> 7. Title lookup returns MULTIPLE rows for the title that is duplicated in
>    this dataset, and matches regardless of case and surrounding whitespace.
> 8. Rating validation: 0 and 6 and "three" each return 422; 3 returns 200;
>    an unknown id returns 404.
>
> Use small inline fixtures for the normalize tests, not the real data files.
> The API tests may use the real generated songs.json.

**Outcome:** Right first try. `pytest` wasn't installed in the environment — installed it (fastapi/pydantic/uvicorn were already present from Stage 2). Added a root `conftest.py` so `tests/` can import `backend.normalize` / `backend.api` regardless of invocation directory, since neither is a task the prompt asked for but both were needed for the tests to run at all. All 8 tests pass. For test 5, I didn't just trust the design — I diffed the real `sort_rows` output against a hand-built buggy "slice-then-sort-the-page" implementation on the actual dataset: the correct version puts `0.856` on page 1 (rank 3 of 25 by `danceability` desc) while the buggy version strands it on the last page; the test's `min(page1) >= max(last_page)` assertion passes for the correct implementation and fails for the buggy one, confirming it actually exercises what it claims to. Normalize fixtures are inline two-to-four-row dicts, not the real files, per the prompt. API tests use `backend.api.SONGS`/the real `songs.json`, and derive expected values (first title, duplicate title, remainder size) from the live dataset rather than hardcoding numbers, so they don't silently rot if the data or rule set changes. An autouse fixture deletes `backend/ratings.json` after each test — a rating written during a test run is a test artifact, not real data, so it doesn't get committed by accident.

**Annotation:** No data-interpretation or policy judgment calls in this stage — writing tests against an already-fixed contract and rule set is mechanical enough that I proceeded without asking, per the running "optimize and proceed" latitude.

---
## 5. Frontend (Stage 4, Prompt 4.1)
**Prompt:**
> Build a single-page React app in frontend/ (Vite, JavaScript, no TypeScript,
> no component library, minimal CSS) that consumes the API at
> http://localhost:8000.
>
> Requirements:
> 1. On load, fetch page 1 and render a table of all columns.
> 2. Server-side pagination, 10 rows per page, with prev/next and a page
>    indicator showing total pages.
> 3. Every column header is clickable and toggles asc/desc. Sorting is done
>    by the API via query params — the frontend must NOT sort the rows it
>    holds. Show an arrow indicating the active sort column and direction.
> 4. A "Download CSV" button that exports the currently displayed rows.
>    Handle values containing commas and quotes correctly.
> 5. A title search box with a "Get Song" button. Render all matches in a
>    list. Show a clear message for no match, and make it obvious when there
>    is more than one match rather than showing only the first.
> 6. A star-rating cell per row (1-5) that POSTs to the rating endpoint and
>    reflects the saved value. Show an error state if the API rejects it.
> 7. One Recharts scatter chart: danceability (x) vs energy (y).
> 8. Render a visible indicator on any cell whose value carries a data
>    quality flag from normalization, with the flag name on hover.
>
> Keep it to two or three components. No routing, no state management
> library, no auth. Plain fetch with async/await.

**Outcome:** Right first try, no clarifying question needed — this stage's decisions belong to Claude Code per the ground rules, not you. Built 3 components (`App`, `SongTable`, `ScatterChart`) plus a plain `api.js` fetch helper (not a React component, doesn't count against the budget). One deliberate call worth flagging: the scatter chart plots a separate full-dataset fetch (`size=100`) rather than just the visible page, so it's actually useful for outlier-spotting per the PRD's chart note — noting it here rather than treating it as invisible. Also excluded `rating` from the sortable-header set, since it's a runtime join from `ratings.json`, not a real `songs.json` column the API's `sort_by` allowlist accepts; every real column stayed clickable.

Verified live, not just built: started both dev servers, drove it through Chrome — sort toggled asc/desc with the arrow flipping and values genuinely reordering (confirmed via the API, not a client-side sort); pagination advanced through server-fetched pages; title search matched `"  PERFECT  "` (padded, wrong case) to both "Perfect" rows and showed "2 matches found"; a true no-match query showed the clear message with no stray table; rating a star POSTed, persisted to `ratings.json`, and rendered filled stars; flagged cells showed the amber highlight + dot, and the accessibility tree confirmed the hover title text (`acousticness_clipped_to_range`) is actually attached, not just visually plausible; Download CSV fired with no console errors. No console errors or warnings at any point. Cleaned up the test rating and killed both servers afterward.

**Annotation:** No data-interpretation calls here — this stage is UI/implementation, which is explicitly Claude Code's territory per the PRD's human/AI split, so no clarifying question was needed before building, only disclosure of the two implementation choices above (chart data scope, rating column excluded from sorting).

---
## 6. Code review, second opinion (Stage 5, Prompt 5.2)
**Prompt:**
> Here is review/buggy_api.py. List every correctness, robustness, security,
> and design problem you can find. For each: what is wrong, the impact, and a
> one-line fix. Do not rewrite the file. Rank nothing — I will rank.

**Outcome:** 21 findings, unranked, delivered directly in chat (not written into `REVIEW.md` — that's your Stage 5.3 file to build after reconciling). Highlights: the pagination block has the two independent defects the PRD hints at (off-by-one page math via `page * size` instead of `(page-1) * size`, and sorting applied after slicing instead of before); both `GET /songs/{title}` and the rating endpoint key off title instead of id, silently dropping one of two same-titled songs; the not-found and unknown-rating paths both return implicit `200`; ratings are never persisted and are duplicated across two data structures that can drift; and `/stats/duration` (an uninvited endpoint) crashes on a null duration, a missing key, or an empty dataset.

**Annotation:** Deliberately did **not** read your `notes.md` Stage 5.1 write-up before forming this list — Prompt 5.2 is only useful as a second opinion if it's actually independent, and the reconciliation categories in Stage 5.3 ("missed by me, caught by AI" / "caught by me, missed by AI" / "flagged by AI, I disagree") only carry signal if neither list was contaminated by the other. Flagged this explicitly before proceeding rather than silently reading ahead. Reconciliation and ranking into `REVIEW.md` are yours to do next.

---
