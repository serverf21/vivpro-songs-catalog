"""Stage 3, Prompt 3.1 — api.py tests. Uses the real generated songs.json
via backend.api's own module state."""
import pytest
from fastapi.testclient import TestClient

from backend.api import RATINGS_PATH, SONGS, app

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_ratings_file():
    """Any rating written during a test is a test artifact, not real data."""
    yield
    if RATINGS_PATH.exists():
        RATINGS_PATH.unlink()


def test_sorting_spans_the_full_dataset():
    # danceability has no nulls in this dataset, so ordering is unambiguous.
    total = len(SONGS)
    size = 10
    last_page = -(-total // size)  # ceil division

    page1 = client.get(f"/songs?sort_by=danceability&order=desc&page=1&size={size}")
    last = client.get(f"/songs?sort_by=danceability&order=desc&page={last_page}&size={size}")

    page1_values = [r["danceability"] for r in page1.json()["items"]]
    last_values = [r["danceability"] for r in last.json()["items"]]

    # This is the test that fails if sorting is applied per-page: a per-page
    # sort would make every page internally descending but say nothing about
    # page1 vs the last page, so the cross-page inequality below would break.
    assert min(page1_values) >= max(last_values)


def test_pagination_boundaries():
    expected_first_title = min(SONGS, key=lambda r: r["title"])["title"]
    total = len(SONGS)
    size = 10
    last_page = -(-total // size)
    remainder = total - (last_page - 1) * size

    page1 = client.get(f"/songs?page=1&size={size}")
    assert page1.json()["items"][0]["title"] == expected_first_title

    final = client.get(f"/songs?page={last_page}&size={size}")
    final_items = final.json()["items"]
    assert len(final_items) == remainder

    second = client.get(f"/songs?page={last_page - 1}&size={size}")
    assert {r["id"] for r in final_items}.isdisjoint({r["id"] for r in second.json()["items"]})


def test_title_lookup_returns_multiple_matches_case_and_space_insensitive():
    counts = {}
    for row in SONGS:
        counts[row["title"]] = counts.get(row["title"], 0) + 1
    duplicated_title = next(title for title, count in counts.items() if count > 1)

    response = client.get("/songs/search", params={"title": f"  {duplicated_title.upper()}  "})
    assert response.status_code == 200
    matches = response.json()
    assert len(matches) >= 2
    assert {m["title"] for m in matches} == {duplicated_title}


def test_rating_validation():
    song_id = SONGS[0]["id"]

    for bad_rating in (0, 6, "three"):
        response = client.post(f"/songs/{song_id}/rating", json={"rating": bad_rating})
        assert response.status_code == 422

    response = client.post(f"/songs/{song_id}/rating", json={"rating": 3})
    assert response.status_code == 200
    assert response.json()["rating"] == 3

    response = client.post("/songs/does-not-exist/rating", json={"rating": 3})
    assert response.status_code == 404
