import pytest

from tts.timings import BadAlignment, check_error, locate, merge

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


def _times(text):
    return [[w, float(i), i + 0.5] for i, w in enumerate(text.split())]


def test_locate_ignores_case_and_punctuation():
    assert locate(_times("Intro. Hello, big world again"), ["hello big World"]) == [1.0]


def test_locate_moves_forward_through_repeats_and_overlap():
    words = _times("a b c a b d")
    assert locate(words, ["a b", "a b", "b d"]) == [0.0, 3.0, 4.0]


def test_locate_gives_none_for_text_not_narrated_and_carries_on():
    assert locate(_times("a b c"), ["x y", "", "b c"]) == [None, None, 1.0]


def test_locate_uses_the_next_timed_word():
    assert locate([["~", None, None], ["a", None, None], ["b", 2.0, 2.5]], ["a b"]) == [2.0]


def test_merge_allows_the_aligners_unicode_normalization():
    # It hands "Things™" back as "ThingsTM".
    assert merge([["Things™", "Things™"]], [("ThingsTM", 1.0, 2.0)]) == [["Things™", 1.0, 2.0]]


def test_merge_names_the_first_difference():
    with pytest.raises(BadAlignment, match="word 1: expected 'M', got 'N'"):
        merge([["a", "a"], ["M", "M"]], [("a", 0, 1), ("N", 1, 2)])
