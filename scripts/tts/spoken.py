"""Which words Kokoro reads for each word of a post.

The lexicon rewrites text before synthesis ("MLX" -> "M L X"), so the words in the
audio aren't the words on the page. This keeps the two paired up, which lets a
timestamp for "M L X" be traced back to "MLX".

Substitution runs one whitespace-separated word at a time. That gives the same
result as running it on the whole text because no lexicon key or rule spans a
space; tests/tts/test_spoken.py checks it against every post.
"""

import re

from tts.lexicon import apply_lexicon, apply_pronunciation_rules

# misaki's inline override, "[Qwen](/kwˈɛn/)": read as, and aligned as, "Qwen".
_PHONEMES = re.compile(r"\[([^\]]+)\]\(/[^)]*/\)")


def strip_phonemes(text: str) -> str:
    return _PHONEMES.sub(r"\1", text)


def spoken_words(narration: str, lexicon: dict[str, str]) -> list[tuple[str, str]]:
    pairs = []
    for word in narration.split():
        spoken = apply_pronunciation_rules(apply_lexicon(word, lexicon))
        pairs.append((word, " ".join(strip_phonemes(spoken).split())))
    return pairs
