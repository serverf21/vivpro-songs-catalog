# Songs Catalog

A pipeline that reconciles two messy, column-oriented JSON exports of song metadata into one clean, row-oriented dataset, serves it through a FastAPI backend with sorting, pagination, title lookup, and rating, and displays it in a minimal React frontend with CSV export and a danceability/energy scatter chart.

**Status:** backend, frontend, and tests are in place (Stages 0–4). Code review (`REVIEW.md`) and write-ups are next.

## Project layout
- `data/` — raw source exports (`songs_part1.json`, `songs_part2.json`)
- `profile_data.py` — throwaway script that reports facts about the raw data (no cleaning)
- `backend/normalize.py` — pivots, cleans, and reconciles the two exports into `backend/songs.json`
- `backend/api.py` — FastAPI app over `backend/songs.json`, with rating persisted to `backend/ratings.json`
- `frontend/` — Vite + React UI
- `tests/` — pytest suite (`test_normalize.py`, `test_api.py`)
- `review/buggy_api.py` — a small API under code review (see `REVIEW.md`)

## Requirements
Python 3.11+, Node 18+

## Run the backend
```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python3 backend/normalize.py     # regenerates backend/songs.json from data/*.json
uvicorn backend.api:app --reload --port 8000
```
Serves on http://localhost:8000 — interactive docs at http://localhost:8000/docs

## Run the frontend
```bash
cd frontend
npm install
npm run dev
```
Opens on http://localhost:5173 — the backend must already be running on port 8000.

## Run the tests
```bash
pytest
```

## What each file is
- `backend/normalize.py` — Stage 1: pivot the sparse column-oriented exports, clean per-row defects, reconcile shared ids across files
- `backend/api.py` — Stage 2: list/sort/paginate, title lookup, rating endpoints
- `backend/songs.json` — generated artifact, committed
- `backend/ratings.json` — generated at runtime, not committed (gitignored)
- `frontend/` — table with sortable columns, pagination, title search, star ratings, CSV export, scatter chart
- `tests/` — one test per named trap (sparse pivot, unit fix, range clipping, conflict resolution, full-dataset sort, pagination boundaries, duplicate-title lookup, rating validation)
