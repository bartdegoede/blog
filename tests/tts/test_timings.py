import pytest

from tts.timings import BadAlignment, check_error, merge

WORDS = [["Use", "Use"], ["##", "##"], ["MLX,", "M L X,"]]
ALIGNED = [("Use", 0.1, 0.3), ("M", 0.5, 0.6), ("L", 0.6, 0.7), ("X,", 0.7, 0.9)]


def test_merge_spans_all_spoken_words():
    assert merge(WORDS, ALIGNED) == [["Use", 0.1, 0.3], ["##", None, None], ["MLX,", 0.5, 0.9]]


@pytest.mark.parametrize(
    "aligned", [ALIGNED[:-1], ALIGNED + [("extra", 1, 2)], [("Uses", 0.1, 0.3)] + ALIGNED[1:]]
)
def test_merge_refuses_a_different_word_sequence(aligned):
    with pytest.raises(BadAlignment):
        merge(WORDS, aligned)


def test_check_error_returns_median_and_worst():
    assert check_error([[0, 0.1], [1, 0.4], [3, 0.7]], ALIGNED) == pytest.approx((0.0, 0.1))


def test_check_error_refuses_bad_timing():
    with pytest.raises(BadAlignment, match="median"):
        check_error([[0, 5.0], [1, 9.0]], ALIGNED)
