"""Compare what a speech model heard with what the narrator was given.

Finds words Kokoro added, skipped or garbled (it once read every "##" as "hash").
A difference is only a lead: the speech model mishears things too, so listen before
changing anything.
"""

import re
import unicodedata
from difflib import SequenceMatcher

from num2words import num2words

_TOKEN = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+")
_SYMBOLS = {"%": " percent ", "&": " and ", "+": " plus ", "=": " equals ", "@": " at "}
# "index.json" may come back as "index dot JSON", so "dot" says nothing either way.
_SILENT = {"dot"}
_SAME = {"vs": "versus", "jason": "json", "pie": "py"}
# British to American: the posts mix both, the speech model writes American.
_SPELLING = [(r"is(e|es|ed|ing)$", r"iz\1"), (r"our", "or"), (r"ll(ed|ing)$", r"l\1")]


def _sounds(text: str) -> list[str]:
    """Lowercase words without punctuation, numbers spelled out."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"['’]", "", text)
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    text = re.sub(r"(?<![\w.])[-−](?=\d)", " minus ", text)
    for symbol, word in _SYMBOLS.items():
        text = text.replace(symbol, word)
    out = []
    for token in _TOKEN.findall(text):
        if token[0].isdigit():
            out += re.findall(r"[a-z]+", num2words(float(token) if "." in token else int(token)))
        elif token not in _SILENT:
            for pattern, replacement in _SPELLING:
                token = re.sub(pattern, replacement, token)
            out.append(_SAME.get(token, token))
    return out


def differences(words, transcript) -> list[tuple[int, str, str]]:
    """(position in `words`, what the post says, what was heard). `words` is
    [[original, spoken], ...] from a narration record."""
    script = [(s, i) for i, (_, spoken) in enumerate(words) for s in _sounds(spoken)]
    heard = _sounds(transcript)
    matcher = SequenceMatcher(None, [s for s, _ in script], heard, autojunk=False)
    found = []
    for op, a, b, c, d in matcher.get_opcodes():
        # "M L X" / "MLX" and "tool shed" / "toolshed" differ only in their spaces.
        if op == "equal" or "".join(s for s, _ in script[a:b]) == "".join(heard[c:d]):
            continue
        at = script[a][1] if a < len(script) else len(words) - 1
        positions = sorted({i for _, i in script[a:b]})
        post = " ".join(words[i][0].strip('.,:;!?()"') for i in positions)
        # Spoken as "pie torch", heard as "PyTorch": exactly right.
        if "".join(_sounds(post)) == "".join(heard[c:d]):
            continue
        found.append((at, post, " ".join(heard[c:d])))
    return found
