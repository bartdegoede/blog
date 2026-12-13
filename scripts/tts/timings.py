"""Word timings: reading, checking and searching them.

Standard library only. scripts/align_audio.py imports this from its own
environment, which has PyTorch but not the rest of the TTS pipeline.
"""

import hashlib
import json
import os
import re
import statistics
import unicodedata
from itertools import zip_longest
from pathlib import Path


def voiced(text: str) -> list[str]:
    """The words that make a sound. "##" and "-" are in the text but never read,
    and the aligner leaves them out."""
    return [w for w in text.split() if re.search(r"\w", w)]


def sidecar(mp3, kind: str) -> Path:
    """foo.mp3 -> foo.<kind>.json"""
    return Path(mp3).with_suffix(f".{kind}.json")


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, data) -> None:
    """Atomic, so `hugo server` never sees half a file."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    os.replace(tmp, path)


MAX_MEDIAN_ERROR = 0.25  # seconds


class BadAlignment(Exception):
    pass


def _nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def merge(words, aligned) -> list[list]:
    """Times for the post's own words. `words` is [[original, spoken], ...],
    `aligned` is [(text, start, end), ...] for each voiced spoken word."""
    expected = [w for _, spoken in words for w in voiced(spoken)]
    got = [text for text, _, _ in aligned]
    for n, (want, have) in enumerate(zip_longest(expected, got)):
        # The aligner normalizes its input: "Things™" comes back as "ThingsTM".
        if want is None or have is None or _nfkc(want) != _nfkc(have):
            raise BadAlignment(f"word {n}: expected {want!r}, got {have!r}")
    out, i = [], 0
    for original, spoken in words:
        n = len(voiced(spoken))
        out.append([original, aligned[i][1], aligned[i + n - 1][2]] if n else [original, None, None])
        i += n
    return out


def check_error(chunk_starts, aligned) -> tuple[float, float]:
    """(median, worst) seconds between aligned and true chunk starts."""
    errors = [abs(aligned[word][1] - start) for word, start in chunk_starts]
    median, worst = statistics.median(errors), max(errors)
    if median > MAX_MEDIAN_ERROR:
        raise BadAlignment(f"median error {median:.2f}s against the true chunk starts")
    return median, worst


# Words of a passage that must match in a row. Enough to be unique in a post.
_PREFIX = 8


def _normalized(words) -> list[tuple[int, str]]:
    cleaned = ((i, re.sub(r"\W", "", w).lower()) for i, w in enumerate(words))
    return [(i, w) for i, w in cleaned if w]


def locate(words, passages) -> list[float | None]:
    """When each passage starts, or None if it isn't narrated. Passages must be in
    reading order: each is searched for after the start of the one before, which
    allows overlap and tells repeated phrases apart."""
    index = _normalized(w for w, _, _ in words)
    sequence = [w for _, w in index]
    found, cursor = [], 0
    for passage in passages:
        want = [w for _, w in _normalized(passage.split())][:_PREFIX]
        hit = next(
            (i for i in range(cursor, len(sequence) - len(want) + 1) if sequence[i : i + len(want)] == want),
            None,
        ) if want else None
        if hit is None:
            found.append(None)
            continue
        cursor = hit + 1
        span = range(index[hit][0], index[hit + len(want) - 1][0] + 1)
        found.append(next((words[i][1] for i in span if words[i][1] is not None), None))
    return found
