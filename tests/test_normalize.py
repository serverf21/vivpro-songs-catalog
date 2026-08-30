"""Stage 3, Prompt 3.1 — normalize.py tests. Small inline fixtures only,
no real data files."""
from backend.normalize import clip_probability_range, fix_duration_unit, merge_by_id, pivot


def test_pivot_handles_sparse_attribute_map():
    # "energy" is missing key "0" — id and title have it. A positional zip
    # would shift energy["0"]=0.9 into row 0; the correct pivot leaves row 0
    # with energy=None and does not disturb row 1's value.
    data = {
        "id": {"0": "a", "1": "b"},
        "title": {"0": "First", "1": "Second"},
        "energy": {"1": 0.9},
    }
    rows = pivot(data, all_columns=["id", "title", "energy"])

    assert rows[0] == {"id": "a", "title": "First", "energy": None}
    assert rows[1] == {"id": "b", "title": "Second", "energy": 0.9}


def test_unit_mismatch_rule_converts_out_of_range_and_leaves_in_range_alone():
    seconds_row = {"duration_ms": 158}
    fixed, flags = fix_duration_unit(seconds_row)
    assert fixed["duration_ms"] == 158000
    assert fixed["raw_duration_ms"] == 158
    assert flags == ["duration_unit_corrected"]

    ms_row = {"duration_ms": 213573}
    unchanged, flags = fix_duration_unit(ms_row)
    assert unchanged["duration_ms"] == 213573
    assert "raw_duration_ms" not in unchanged
    assert flags == []


def test_out_of_range_probability_rule_clips_and_flags():
    too_high, flags = clip_probability_range({"danceability": 1.42, "acousticness": 0.5})
    assert too_high["danceability"] == 1.0
    assert flags == ["danceability_clipped_to_range"]

    too_low, flags = clip_probability_range({"danceability": 0.5, "acousticness": -0.05})
    assert too_low["acousticness"] == 0.0
    assert flags == ["acousticness_clipped_to_range"]

    in_range, flags = clip_probability_range({"danceability": 0.5, "acousticness": 0.5})
    assert in_range == {"danceability": 0.5, "acousticness": 0.5}
    assert flags == []


def test_cross_file_conflict_resolution_picks_the_policy_winner():
    # One shared id, one differing attribute (danceability). Default policy:
    # part2 wins field-by-field when both values are valid.
    row1 = {"id": "x", "title": "Song", "danceability": 0.5, "data_quality_flags": []}
    row2 = {"id": "x", "title": "Song", "danceability": 0.9, "data_quality_flags": []}

    merged_rows, overrides, shared_count = merge_by_id(
        [row1], [row2], all_columns=["id", "title", "danceability"]
    )

    assert shared_count == 1
    assert merged_rows[0]["danceability"] == 0.9
    assert overrides == []
