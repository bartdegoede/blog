"""Word timings: reading, checking and searching them.

Standard library only. scripts/align_audio.py imports this from its own
environment, which has PyTorch but not the rest of the TTS pipeline.
"""

import hashlib
import json
import os
import re
import statistics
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


def merge(words, aligned) -> list[list]:
    """Times for the post's own words. `words` is [[original, spoken], ...],
    `aligned` is [(text, start, end), ...] for each voiced spoken word."""
    expected = [w for _, spoken in words for w in voiced(spoken)]
    got = [text for text, _, _ in aligned]
    if got != expected:
        raise BadAlignment(f"aligner returned {len(got)} words, expected {len(expected)}, or they differ")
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
