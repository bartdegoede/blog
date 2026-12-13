"""Which words Kokoro reads for each word of a post.

The lexicon rewrites text before synthesis ("MLX" -> "M L X"), so the words in the
audio aren't the words on the page. This keeps the two paired up, which lets a
timestamp for "M L X" be traced back to "MLX".

Substitution runs one whitespace-separated word at a time. That gives the same
result as running it on the whole text because no lexicon key or rule spans a
space; tests/tts/test_spoken.py checks it against every post.
"""

import re

import numpy as np

from tts.lexicon import apply_lexicon, apply_pronunciation_rules
from tts.timings import voiced

# misaki's inline override, "[Qwen](/kwˈɛn/)": read as, and aligned as, "Qwen".
_PHONEMES = re.compile(r"\[([^\]]+)\]\(/[^)]*/\)")
# Samples quieter than this don't count as speech (float32, full scale 1.0).
_SILENCE = 0.02


def strip_phonemes(text: str) -> str:
    return _PHONEMES.sub(r"\1", text)


def spoken_words(narration: str, lexicon: dict[str, str]) -> list[tuple[str, str]]:
    pairs = []
    for word in narration.split():
        spoken = apply_pronunciation_rules(apply_lexicon(word, lexicon))
        pairs.append((word, " ".join(strip_phonemes(spoken).split())))
    return pairs


def chunk_starts(chunks, segments, sample_rate: int) -> list[list]:
    """[index of first spoken word, seconds] for each chunk: where its sound really
    starts, known from synthesis. The aligner is checked against this."""
    starts, word, sample = [], 0, 0
    for chunk, segment in zip(chunks, segments, strict=True):
        n_words = len(voiced(strip_phonemes(chunk)))
        if n_words:
            loud = np.flatnonzero(np.abs(segment) > _SILENCE)
            onset = sample + (int(loud[0]) if loud.size else 0)
            starts.append([word, round(onset / sample_rate, 3)])
        word += n_words
        sample += len(segment)
    return starts
