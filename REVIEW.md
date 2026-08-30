# Code Review — review/buggy_api.py

**Verdict:** Request changes. The pagination bug alone corrupts the primary listing endpoint on every default call — page 1 skips the first 10 rows entirely, and "sorting" only reorders whatever arbitrary slice landed on a page instead of the full dataset.

## Blockers

### B1. Pagination is structurally broken (`get_songs`, lines 35–39)
- **What's wrong:** `start = page * size` computes the wrong offset for a 1-indexed `page` (should be `(page - 1) * size`), and `sorted(page_items, ...)` is applied *after* the page has already been sliced from the raw, unsorted list.
- **Impact:** With `page=1, size=10`, rows 0–9 are permanently unreachable through any valid page number — every call to the primary listing endpoint returns the wrong window of data, and "sorted" results are only ever ordered within whatever arbitrary slice landed on that page, never across the full dataset.
- **Fix:** `start = (page - 1) * size`; sort the full `songs` list first, then slice the page from the sorted result.

### B2. Identity is title, not id — silently wrong for data that actually exists in this dataset (`get_song_by_title` lines 43–49, `rate_song` lines 55–62)
- **What's wrong:** Both lookup and rating key off `title`, and the lookup loop returns only the *first* row matching that title with no way to see or reach the others.
- **Impact:** This dataset contains two songs titled "Perfect" with different ids — a lookup for "Perfect" silently drops one of them, and rating "Perfect" always applies to whichever one happens to be first in file order, with no way to rate the other. The caller has no indication any data was dropped.
- **Fix:** Key both endpoints by `id`; have the lookup endpoint return a list of all title matches.

## Should fix before merge

### S1. No input validation on `sort_by`, `order`, `page`, `size`, or `stars`
- **What's wrong:** None of these are range- or allowlist-checked.
- **Impact:** An unknown `sort_by` raises `KeyError`, a `None` in the sort column raises `TypeError` (both unhandled 500s); an invalid `order` silently falls back to ascending instead of erroring; negative `page`/`size` produce bizarre wraparound slices via Python's negative-index behavior instead of a clean error; `stars` accepts any integer with no 1–5 bound.
- **Fix:** Validate `sort_by` against an allowlist, `order` against `{"asc","desc"}`, `page`/`size` via `Query(ge=1, ...)`, and `stars` via a Pydantic body model with `ge=1, le=5` — all returning 422 on failure.

### S2. Error paths return HTTP 200 instead of 404
- **What's wrong:** `get_song_by_title` returns `{"error": "not found"}` with an implicit `200`; `rate_song` silently no-ops and still returns `200` when the title doesn't match any song.
- **Impact:** A caller checking only the status code sees success on both a missed lookup and a rating that was never actually applied.
- **Fix:** `raise HTTPException(404, ...)` in both cases.

### S3. Ratings are never persisted and are duplicated across two data structures
- **What's wrong:** `ratings = {}` is in-memory only; `rate_song` also separately mutates `song["rating"]` on the cached row.
- **Impact:** Every rating is lost on restart, and the two representations (`ratings` dict vs. the mutated cache) can drift — only the first title-matching row gets the in-place mutation while `ratings` records it under the title regardless.
- **Fix:** Persist ratings to disk (or a real store) and derive the rating shown on a song from a single source of truth.

### S4. Lazy cache initialization isn't concurrency-safe
- **What's wrong:** `load_songs(_cache=[])` checks `if _cache:` and populates it on a cache miss, with no lock.
- **Impact:** Two requests arriving before the cache is warm can both see an empty cache and both append the full file's rows, duplicating every row in memory for the process's lifetime.
- **Fix:** Load the data once at startup (module-level or a startup event), not lazily inside the request path.

### S5. File path is resolved against the process's working directory
- **What's wrong:** `open("songs.json")` is a bare relative path.
- **Impact:** The server crashes with `FileNotFoundError` on the first request unless launched from the exact directory containing that file.
- **Fix:** `Path(__file__).parent / "songs.json"`.

### S6. No CORS configured
- **What's wrong:** No `CORSMiddleware` (or equivalent) is set up.
- **Impact:** Any browser-based frontend on a different origin/port is blocked outright by the browser, regardless of whether the API itself works.
- **Fix:** Add `CORSMiddleware` with the frontend's origin allowed.

### S7. Title-as-path-segment breaks for special or non-ASCII characters
- **What's wrong:** `/songs/{title}` takes the raw title as a single path segment with no normalization or encoding handling.
- **Impact:** Titles containing `/`, `?`, `#`, or non-ASCII characters (e.g. "Naïve", "Café del Mar" — both present in this dataset) either fail to route at all or require the caller to know exactly how to encode them; even plain ASCII titles fail on case or whitespace differences since the match is a raw `==`.
- **Fix:** Take the title as a query parameter, not a path segment, and normalize (casefold + strip + accent-fold) both sides before comparing.

### S8. `/stats/duration` crashes on null, missing, or empty data
- **What's wrong:** `s["duration_ms"] / 1000` and `total / len(songs)` have no guards.
- **Impact:** A `None` duration raises `TypeError`, a row missing the key raises `KeyError`, and an empty dataset raises `ZeroDivisionError` — all unhandled 500s.
- **Fix:** Skip or default null/missing values before aggregating; guard the division with a dataset-empty check.

## Nits
- N1. `/stats/duration` wasn't part of any requested contract — scope the AI added unasked; worth removing regardless of whether its bugs are fixed.
- N2. No Pydantic request/response models anywhere in the file — the root cause behind several of the validation gaps above; adopting them would get most of S1's fixes for free via FastAPI's own validation.

## Notes on the AI-assisted pass
- **Missed by me, caught by AI pass:** the rating endpoint's unknown-title path is *also* a silent no-op that still returns `200` — I'd only caught this for the lookup endpoint, not the symmetric case in `rate_song`.
- **Missed by me, caught by AI pass:** `/stats/duration` being unrequested scope is a design problem in its own right, separate from the crash bugs I found inside it.
- **Caught by me, missed by AI:** `/songs/{title}` breaks or needs complex URL-encoding for special or non-ASCII titles as a raw path segment — the AI pass only flagged case/whitespace normalization, not the structural problem of putting an arbitrary title in a path segment at all.
- **Flagged by AI that I disagree with:** none — every issue the AI pass raised held up under my own read; the only differences were grouping and granularity (it split several of my categories into finer sub-points), not substance.
