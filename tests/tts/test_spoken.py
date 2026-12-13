from pathlib import Path

import numpy as np
import pytest

from tts.cli import LEXICON_PATH, POSTS_DIR, narration_chunks
from tts.extract import to_narration
from tts.lexicon import load_lexicon
from tts.spoken import chunk_starts, spoken_words, strip_phonemes

LEX = {"MLX": "M L X", "Qwen3": "[Qwen](/kwˈɛn/) three", "±": " approximately "}


def test_pairs_each_word_with_what_is_read():
    assert spoken_words("Use MLX, or ±250 ## Qwen3.", LEX) == [
        ("Use", "Use"),
        ("MLX,", "M L X,"),
        ("or", "or"),
        ("±250", "approximately 250"),
        ("##", "##"),
        ("Qwen3.", "Qwen three."),
    ]


def test_applies_the_pronunciation_rules():
    assert spoken_words("Lunr.js ~88", {}) == [
        ("Lunr.js", "Lunr J S"),
        ("~88", "approximately 88"),
    ]


@pytest.mark.parametrize("post", sorted(POSTS_DIR.glob("*.md")), ids=lambda p: p.stem)
def test_matches_the_text_kokoro_gets(post):
    lexicon = load_lexicon(LEXICON_PATH)
    pairs = spoken_words(to_narration(Path(post).read_text()), lexicon)
    ours = " ".join(s for _, s in pairs).split()
    theirs = strip_phonemes(" ".join(narration_chunks(post, lexicon))).split()
    assert ours == theirs


def test_chunk_starts_count_voiced_words_and_skip_silence():
    quiet, loud = np.zeros(240, np.float32), np.full(2160, 0.5, np.float32)
    segment = np.concatenate([quiet, loud])  # 0.1 s, sound begins at 0.01 s
    starts = chunk_starts(["## One two.", "##", "Three."], [segment] * 3, 24000)
    # "##" is never spoken: not counted as a word, and no start of its own.
    assert starts == [[0, 0.01], [2, 0.21]]


def test_chunk_starts_survive_an_all_silent_segment():
    assert chunk_starts(["One."], [np.zeros(2400, np.float32)], 24000) == [[0, 0.0]]
