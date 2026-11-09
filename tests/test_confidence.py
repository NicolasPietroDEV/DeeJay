from server.confidence import confidence


def test_exact_title_artist_and_duration_scores_100():
    score = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android", "Radiohead", 383)
    assert score == 100


def test_duration_weight_is_dropped_when_unknown():
    with_duration = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android live", "Radiohead", 500)
    without = confidence("Paranoid Android", "Radiohead", 383, "Paranoid Android live", "Radiohead", None)
    assert with_duration < without
