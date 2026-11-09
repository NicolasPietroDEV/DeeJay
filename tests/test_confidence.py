from server.confidence import confidence


def test_exact_title_artist_and_duration_scores_100():
    score = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android", "Radiohead", 383)
    assert score == 100


def test_duration_weight_is_dropped_when_unknown():
    with_duration = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android live", "Radiohead", 500)
    without = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android live", "Radiohead", None)
    assert with_duration < without


def test_duration_gap_stays_between_exact_and_far_and_never_below_zero():
    exact = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android", "Radiohead", 383)
    mid = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android", "Radiohead", 391)
    far = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android", "Radiohead", 483)
    assert exact > mid > far >= 0


def test_unknown_query_duration_drops_weight_like_unknown_candidate():
    with_duration = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android live", "Radiohead", 500)
    unknown_query = confidence("Paranoid Android", "Radiohead", None, "Paranoid Android live", "Radiohead", 500)
    unknown_candidate = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android live", "Radiohead", None)
    assert unknown_query == unknown_candidate
    assert with_duration < unknown_query


def test_blank_artist_gets_no_weight_but_title_only_artist_does():
    titled = "Paranoid Android Radiohead"
    in_title = confidence(titled, "Radiohead", 383, titled, "A Channel", 383)
    blank = confidence(titled, "", 383, titled, "A Channel", 383)
    assert in_title == 100
    assert blank < in_title
