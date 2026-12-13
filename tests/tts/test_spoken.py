from pathlib import Path

import pytest

from tts.cli import LEXICON_PATH, POSTS_DIR, narration_chunks
from tts.extract import to_narration
from tts.lexicon import load_lexicon
from tts.spoken import spoken_words, strip_phonemes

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
