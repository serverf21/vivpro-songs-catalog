"""Stage 2: FastAPI app over backend/songs.json.

Contract (see notes.md "Prompt 2.1 - Finalizing contracts" for the full spec):
- GET  /songs         paginated, sortable list
- GET  /songs/search  title lookup, always a list, 404 on zero matches
- POST /songs/{id}/rating  rate by id, persists to ratings.json
"""
import json
import math
import unicodedata
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

SONGS_PATH = Path(__file__).parent / "songs.json"
RATINGS_PATH = Path(__file__).parent / "ratings.json"


def load_songs():
    with open(SONGS_PATH) as f:
        return json.load(f)


def load_ratings():
    if not RATINGS_PATH.exists():
        return {}
    with open(RATINGS_PATH) as f:
        return json.load(f)


def save_ratings(ratings):
    with open(RATINGS_PATH, "w") as f:
        json.dump(ratings, f, indent=2)


def normalize_title(value):
    """casefold + whitespace strip + accent strip, for exact-after-normalize matching."""
    decomposed = unicodedata.normalize("NFKD", value)
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return without_accents.strip().casefold()


def sort_rows(rows, sort_by, order):
    """Sort the FULL dataset (never a page slice). Nulls last, regardless of direction."""
    present = [r for r in rows if r.get(sort_by) is not None]
    missing = [r for r in rows if r.get(sort_by) is None]
    present.sort(key=lambda r: r[sort_by], reverse=(order == "desc"))
    return present + missing


def with_rating(row, ratings):
    merged = dict(row)
    merged["rating"] = ratings.get(row["id"])
    return merged


# Loaded once at startup into module state (not a mutable default argument).
SONGS = load_songs()
RATINGS = load_ratings()
SONGS_BY_ID = {row["id"]: row for row in SONGS}
SORT_FIELDS = sorted({k for row in SONGS for k in row} - {"data_quality_flags"})


class Song(BaseModel):
    id: str
    title: str
    danceability: Optional[float] = None
    acousticness: Optional[float] = None
    energy: Optional[float] = None
    tempo: Optional[float] = None
    duration_ms: Optional[float] = None
    valence: Optional[float] = None
    mood: Optional[float] = None
    num_sections: Optional[float] = None
    num_segments: Optional[float] = None
    raw_duration_ms: Optional[float] = None
    data_quality_flags: List[str] = []
    rating: Optional[int] = None


class SongListResponse(BaseModel):
    items: List[Song]
    page: int
    size: int
    total: int
    total_pages: int


class RatingRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)


app = FastAPI(title="Songs Catalog API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/songs", response_model=SongListResponse)
def list_songs(
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    sort_by: str = Query("title"),
    order: str = Query("asc"),
):
    if sort_by not in SORT_FIELDS:
        raise HTTPException(422, f"sort_by must be one of: {', '.join(SORT_FIELDS)}")
    if order not in ("asc", "desc"):
        raise HTTPException(422, "order must be 'asc' or 'desc'")

    # Sort spans the entire dataset; the page is sliced from the sorted result.
    sorted_rows = sort_rows(SONGS, sort_by, order)
    total = len(sorted_rows)
    total_pages = max(1, math.ceil(total / size))
    start = (page - 1) * size
    page_rows = sorted_rows[start:start + size]

    return SongListResponse(
        items=[with_rating(r, RATINGS) for r in page_rows],
        page=page,
        size=size,
        total=total,
        total_pages=total_pages,
    )


@app.get("/songs/search", response_model=List[Song])
def search_songs(title: str = Query(..., min_length=1)):
    target = normalize_title(title)
    matches = [r for r in SONGS if normalize_title(r.get("title", "")) == target]
    if not matches:
        raise HTTPException(404, f"No song found matching '{title}'")
    return [with_rating(r, RATINGS) for r in matches]


@app.post("/songs/{song_id}/rating", response_model=Song)
def rate_song(song_id: str, body: RatingRequest):
    song = SONGS_BY_ID.get(song_id)
    if song is None:
        raise HTTPException(404, f"Song with id '{song_id}' not found")
    RATINGS[song_id] = body.rating
    save_ratings(RATINGS)
    return with_rating(song, RATINGS)
