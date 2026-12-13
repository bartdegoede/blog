# Audio Search Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Homepage search results link to the moment in a post's narration where the matching passage is read.

**Architecture:** The renderer records what Kokoro read; a standalone script aligns that with the MP3 using Cohere Transcribe 2 Nano; the index build turns word times into one start time per search chunk. The browser loads those times as an optional file, shows "▶ 3:42" links, and the post's player seeks to `#t=`.

**Tech Stack:** Python 3.12+ / uv, Kokoro via mlx-audio (existing), transformers + PyTorch (aligner only), Hugo, plain ES modules, `node --test`, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-13-audio-search-design.md`. Branch: `audio-search`.

**Ground rules:** no Claude attribution in commits. Never run `hugo --cleanDestinationDir`. Never `git add public`. Nothing is pushed or deployed until Task 9.

## Files

| File | Responsibility |
|---|---|
| `scripts/tts/spoken.py` (new) | post word -> spoken words; build the narration record |
| `scripts/tts/timings.py` (new, stdlib only) | merge aligned words, check them, locate passages |
| `scripts/align_audio.py` (new) | run Nano, write `words.json` |
| `scripts/audio_times.py` (new) | chunk start times, added to the search index |
| `scripts/tts/cli.py`, `scripts/build_search_index.py` | call the above |
| `assets/js/audio/time.js`, `assets/js/audio/jump.js` (new) | time format/parsing; player seek |
| `assets/js/semantic/index.js` | `getAudioTimes()` |
| `layouts/partials/extend_footer.html`, `assets/css/extended/custom.css` | links, styling, loading `jump.js` |

---

### Task 1: Spoken-word map

**Files:** Create `scripts/tts/spoken.py`; Test `tests/tts/test_spoken.py`

- [ ] **Step 1: Write the failing test**

```python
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
```

- [ ] **Step 2:** Run `uv run pytest tests/tts/test_spoken.py -q`. Expected: `ModuleNotFoundError: No module named 'tts.spoken'`.

- [ ] **Step 3: Implement**

```python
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
```

- [ ] **Step 4:** Run the same command. Expected: all pass.
- [ ] **Step 5:** `git add scripts/tts/spoken.py tests/tts/test_spoken.py && git commit -m "TTS: map each post word to what the narrator reads"`

---

### Task 2: Save a narration record with every render

**Files:** Modify `scripts/tts/spoken.py`, `scripts/tts/cli.py` (`render_post`); Test `tests/tts/test_cli.py`, `tests/tts/test_spoken.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/tts/test_spoken.py`:

```python
import numpy as np

from tts.spoken import chunk_starts


def test_chunk_starts_count_voiced_words_and_skip_silence():
    quiet, loud = np.zeros(240, np.float32), np.full(2160, 0.5, np.float32)
    segment = np.concatenate([quiet, loud])  # 0.1 s, sound begins at 0.01 s
    starts = chunk_starts(["## One two.", "##", "Three."], [segment] * 3, 24000)
    # "##" is never spoken: not counted as a word, and no start of its own.
    assert starts == [[0, 0.01], [2, 0.21]]


def test_chunk_starts_survive_an_all_silent_segment():
    assert chunk_starts(["One."], [np.zeros(2400, np.float32)], 24000) == [[0, 0.0]]
```

Append to `tests/tts/test_cli.py`:

```python
def test_render_post_records_what_was_read(tmp_path):
    import hashlib
    import json

    md = tmp_path / "p.md"
    md.write_text("We ship int8 vectors.")
    out = render_post(md, "af_heart", 1.0, {"int8": "int eight"}, _fake_synth, audio_dir=tmp_path)
    record = json.loads((tmp_path / "p.narration.json").read_text())
    assert record["audio_sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    assert record["words"][2] == ["int8", "int eight"]
    assert record["chunk_starts"] == [[0, 0.0]]
```

- [ ] **Step 2:** Run `uv run pytest tests/tts -m "not slow" -q`. Expected: import error for `chunk_starts`, and a missing `p.narration.json`.

- [ ] **Step 3: Implement.** Add to `scripts/tts/spoken.py` (imports at the top):

```python
import numpy as np

from tts.timings import voiced

# Samples quieter than this don't count as speech (float32, full scale 1.0).
_SILENCE = 0.02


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
```

Create `scripts/tts/timings.py`:

```python
"""Word timings: reading, checking and searching them.

Standard library only. scripts/align_audio.py imports this from its own
environment, which has PyTorch but not the rest of the TTS pipeline.
"""

import hashlib
import json
import os
import re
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
```

In `scripts/tts/cli.py` add imports:

```python
from tts.spoken import chunk_starts, spoken_words
from tts.timings import sha256, sidecar, write_json
```

and in `render_post`, between `write_peaks(out)` and `return out`:

```python
    # What was read, and when each chunk really starts. scripts/align_audio.py
    # needs the exact text: given the wrong one it still times every word.
    write_json(
        sidecar(out, "narration"),
        {
            "audio_sha256": sha256(out),
            "words": spoken_words(to_narration(md_path.read_text()), lexicon),
            "chunk_starts": chunk_starts(chunks, segments, SAMPLE_RATE),
        },
    )
```

- [ ] **Step 4:** Run `uv run pytest tests/tts -m "not slow" -q`. Expected: all pass.
- [ ] **Step 5:** `git add scripts/tts tests/tts && git commit -m "TTS: save what was read next to each MP3"`

---

### Task 3: Merge and check aligned words

**Files:** Modify `scripts/tts/timings.py`; Test `tests/tts/test_timings.py`

- [ ] **Step 1: Write the failing test**

```python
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
```

- [ ] **Step 2:** Run `uv run pytest tests/tts/test_timings.py -q`. Expected: import error.

- [ ] **Step 3: Implement** (append to `timings.py`; add `import statistics`)

```python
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
```

- [ ] **Step 4:** Run the same command. Expected: 6 passed.
- [ ] **Step 5:** `git add scripts/tts/timings.py tests/tts/test_timings.py && git commit -m "TTS: merge and check word timings"`

---

### Task 4: The aligner, then re-render and align everything

**Files:** Create `scripts/align_audio.py`, `scripts/align_audio.py.lock`; Generate `assets/audio/*.{mp3,peaks.json,narration.json,words.json}`

- [ ] **Step 1: Write the script**

```python
# /// script
# requires-python = ">=3.12"
# dependencies = ["transformers[torch,audio]>=5.27.0", "accelerate", "click"]
# ///
"""Time every word of the blog's narration with Cohere Transcribe 2 Nano.

    uv run --script scripts/align_audio.py assets/audio/foo.mp3
    uv run --script scripts/align_audio.py --all

Forced alignment: the model gets the audio *and* the text, and says when each word
is spoken. The text comes from foo.narration.json, saved when the MP3 was rendered,
never from the Markdown: given text that was edited since, the model still times
every word and reports no problem.

Standalone script because it needs PyTorch and nothing else here does.
"""

import json
from pathlib import Path

import click
import torch
from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

from tts.timings import BadAlignment, check_error, merge, sha256, sidecar, voiced, write_json

AUDIO_DIR = Path("assets/audio")
MODEL = "CohereLabs/cohere-transcribe-2.0-nano"
REVISION = "bb5db01cc62986c11ea68c7e141ca95a262cc35b"


class Aligner:
    def __init__(self):
        mps = torch.backends.mps.is_available()
        self.device = "mps" if mps else "cpu"
        self.processor = AutoProcessor.from_pretrained(MODEL, revision=REVISION)
        self.model = (
            AutoModelForSpeechSeq2Seq.from_pretrained(
                MODEL, revision=REVISION, dtype=torch.float16 if mps else torch.float32
            )
            .to(self.device)
            .eval()
        )

    def __call__(self, mp3, text):
        """[(word, start, end), ...] for a known transcript."""
        inputs = self.processor.apply_transcription_request(str(mp3), language="en")
        inputs = inputs.to(self.device, dtype=self.model.dtype)
        features, mask = inputs["input_features"], inputs["attention_mask"]
        with torch.inference_mode():
            encoded = self.model.model.encoder(
                features, attention_mask=mask, output_hidden_states=True
            )
            logits = self.model.get_alignment_logits(encoded, features, mask)
        result = self.processor.align_word_timestamps(
            text, logits, mask, language="en", audio_chunk_index=inputs["audio_chunk_index"]
        )
        if result.get("unaligned_words"):
            raise BadAlignment(result.get("alignment_error") or "some words were not aligned")
        return [(w["text"], *(round(float(t), 2) for t in w["timestamp"])) for w in result["chunks"]]


def align(mp3, aligner) -> str:
    record_path = sidecar(mp3, "narration")
    if not record_path.exists():
        raise BadAlignment("no narration record; re-render with scripts/text_to_speech.py")
    record = json.loads(record_path.read_text())
    digest = sha256(mp3)
    if record["audio_sha256"] != digest:
        raise BadAlignment("the narration record is for a different MP3; re-render")
    text = " ".join(w for _, spoken in record["words"] for w in voiced(spoken))
    aligned = aligner(mp3, text)
    words = merge(record["words"], aligned)
    median, worst = check_error(record["chunk_starts"], aligned)
    write_json(
        sidecar(mp3, "words"),
        {"audio_sha256": digest, "model": f"{MODEL}@{REVISION}", "words": words},
    )
    return (
        f"{len(aligned)} words, {len(record['chunk_starts'])} chunk starts: "
        f"median {median * 1000:.0f} ms, worst {worst * 1000:.0f} ms"
    )


@click.command()
@click.argument("mp3", required=False, type=click.Path(exists=True, path_type=Path))
@click.option("--all", "all_posts", is_flag=True, help="Every MP3 with a narration record.")
def main(mp3, all_posts):
    if bool(mp3) == all_posts:
        raise click.UsageError("Provide an MP3 or use --all.")
    mp3s = [mp3] if mp3 else [
        p for p in sorted(AUDIO_DIR.glob("*.mp3")) if sidecar(p, "narration").exists()
    ]
    aligner, failed = Aligner(), 0
    for path in mp3s:
        try:
            click.echo(f"{path.stem}: {align(path, aligner)}")
        except BadAlignment as exc:
            failed += 1
            click.echo(f"{path.stem}: FAILED, {exc}", err=True)
        if aligner.device == "mps":
            torch.mps.empty_cache()
    if failed:
        raise SystemExit(f"{failed} of {len(mp3s)} failed")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2:** `uv lock --script scripts/align_audio.py`. Expected: writes `scripts/align_audio.py.lock`.
- [ ] **Step 3:** `uv run python scripts/text_to_speech.py --check --all`. Expected: "no unknown words". If it lists words, add them to `scripts/tts_lexicon.yaml` and repeat.
- [ ] **Step 4:** Try one: `uv run python scripts/text_to_speech.py content/post/2019-07-12-use-output-format-for-index-generation.md && uv run --script scripts/align_audio.py assets/audio/2019-07-12-use-output-format-for-index-generation.mp3`. Expected: a median in the tens of milliseconds.
- [ ] **Step 5:** Commit the code: `git add scripts/align_audio.py scripts/align_audio.py.lock scripts/tts_lexicon.yaml && git commit -m "Align narration with Cohere Transcribe 2 Nano"`
- [ ] **Step 6:** Re-render everything, in the background (roughly 20 minutes): `uv run python scripts/text_to_speech.py --all`. Expected: `rendered 18, skipped 0, failed 0`.
- [ ] **Step 7:** `uv run --script scripts/align_audio.py --all | tee reports/alignment.txt` (about 4 minutes; `reports/` is untracked). Expected: 18 posts, no failures. These are the post's numbers.
- [ ] **Step 8:** Check that only narration files changed (`git status --short assets/audio`; the `-google.mp3` clip must not appear), then `git add assets/audio && git commit -m "Re-render all narration, with word timings"`

---

### Task 5: Start times in the search index

**Files:** Modify `scripts/tts/timings.py`, `scripts/build_search_index.py`; Create `scripts/audio_times.py`; Test `tests/tts/test_timings.py`, `tests/test_audio_times.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/tts/test_timings.py`:

```python
from tts.timings import locate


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
```

Create `tests/test_audio_times.py`:

```python
import json

from audio_times import add_to_index, chunk_times
from tts.timings import sha256, sidecar, write_json

POST = '---\nslug: "hello"\n---\n\nOne two three. Four five six.[^n]\n\n[^n]: A note.\n'


def _site(tmp_path, stale=False):
    posts, audio = tmp_path / "post", tmp_path / "audio"
    posts.mkdir()
    audio.mkdir()
    (posts / "2020-hello.md").write_text(POST)
    mp3 = audio / "2020-hello.mp3"
    mp3.write_bytes(b"sound")
    words = [[w, i + 0.25, i + 0.9] for i, w in enumerate("One two three. Four five six.".split())]
    write_json(
        sidecar(mp3, "words"),
        {"audio_sha256": "old" if stale else sha256(mp3), "model": "m", "words": words},
    )
    return posts, audio


CHUNKS = [
    {"post": "hello", "snippet": "One two three."},
    {"post": "hello", "snippet": "Four five six.[^n]"},
    {"post": "hello", "snippet": "[^n]: A note."},
    {"post": "silent", "snippet": "One two three."},
]


def test_times_per_chunk(tmp_path):
    posts, audio = _site(tmp_path)
    times, problems = chunk_times(CHUNKS, sorted(posts.glob("*.md")), audio)
    assert times == [0.25, 3.25, None, None]
    assert problems == []


def test_stale_timings_are_dropped_and_reported(tmp_path):
    posts, audio = _site(tmp_path, stale=True)
    times, problems = chunk_times(CHUNKS, sorted(posts.glob("*.md")), audio)
    assert times == [None] * 4
    assert problems == ["2020-hello: timings are for a different MP3"]


def test_missing_timings_are_reported(tmp_path):
    posts, audio = _site(tmp_path)
    sidecar(audio / "2020-hello.mp3", "words").unlink()
    times, problems = chunk_times(CHUNKS, sorted(posts.glob("*.md")), audio)
    assert times == [None] * 4
    assert problems == ["2020-hello: no word timings"]


def test_add_to_index_lists_a_hashed_file(tmp_path):
    manifest = {"files": {"docs": "docs.bin"}}
    add_to_index(tmp_path, manifest, [0.25, None])
    name = manifest["files"]["audio"]
    assert name.startswith("audio.") and name.endswith(".json")
    assert json.loads((tmp_path / name).read_text()) == [0.25, None]
    assert json.loads((tmp_path / "manifest.json").read_text()) == manifest
```

- [ ] **Step 2:** Run `uv run pytest tests/tts/test_timings.py tests/test_audio_times.py -q`. Expected: import errors.

- [ ] **Step 3: Implement.** Append to `scripts/tts/timings.py`:

```python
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
```

Create `scripts/audio_times.py`:

```python
"""When each search chunk is read aloud, for the homepage's "listen from" links."""

import hashlib
import json
from pathlib import Path

from publishable import front_matter
from tts.extract import to_narration
from tts.timings import locate, sha256, sidecar


def chunk_times(chunks, posts, audio_dir) -> tuple[list[float | None], list[str]]:
    """(start seconds or None per chunk, problems worth printing)."""
    times: list[float | None] = [None] * len(chunks)
    problems = []
    for post in posts:
        mp3 = Path(audio_dir) / f"{post.stem}.mp3"
        if not mp3.exists():
            continue
        timings_path = sidecar(mp3, "words")
        if not timings_path.exists():
            problems.append(f"{post.stem}: no word timings")
            continue
        timings = json.loads(timings_path.read_text())
        if timings["audio_sha256"] != sha256(mp3):
            problems.append(f"{post.stem}: timings are for a different MP3")
            continue
        slug = front_matter(post)["slug"]
        rows = [i for i, c in enumerate(chunks) if c["post"] == slug]
        # The narration's own clean-up, so footnote markers don't break the match.
        passages = [to_narration(chunks[i]["snippet"]) for i in rows]
        for row, start in zip(rows, locate(timings["words"], passages), strict=True):
            times[row] = start
    return times, problems


def add_to_index(outdir, manifest, times) -> None:
    """Write audio.<hash>.json and list it in the manifest."""
    outdir = Path(outdir)
    body = json.dumps(times, separators=(",", ":")) + "\n"
    name = f"audio.{hashlib.sha256(body.encode()).hexdigest()[:12]}.json"
    (outdir / name).write_text(body)
    manifest["files"]["audio"] = name
    (outdir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
```

In `scripts/build_search_index.py`, add `import json`, `from audio_times import add_to_index, chunk_times` and `AUDIO = Path("assets/audio")`, then directly before `prune_stale(OUTDIR, manifest)`:

```python
    chunks = json.loads((OUTDIR / manifest["files"]["chunks"]).read_text())
    times, problems = chunk_times(chunks, split_posts(CORPUS)[0], AUDIO)
    add_to_index(OUTDIR, manifest, times)
    for problem in problems:
        print(f"no audio links for {problem}")
    print(f"{sum(t is not None for t in times)} of {len(times)} chunks have an audio time")
```

- [ ] **Step 4:** Run `uv run pytest tests -m "not slow" -q`. Expected: all pass.
- [ ] **Step 5:** `uv run python scripts/build_search_index.py`. Expected: `451 of 491 chunks have an audio time` and no "no audio links" lines. Run it twice: the second run must leave `git status static/search` unchanged.
- [ ] **Step 6:** `uv run python scripts/gen_parity_fixture.py && node --test`. Expected: all pass (the fixture pins the manifest's file list).
- [ ] **Step 7:** `git add scripts tests static/search && git commit -m "Search index: when each passage is read aloud"`

---

### Task 6: Times in the browser

**Files:** Create `assets/js/audio/time.js`; Modify `assets/js/semantic/index.js`; Test `tests/js/audio-time.test.mjs`, `tests/js/audio-times-index.test.mjs`

- [ ] **Step 1: Write the failing tests**

`tests/js/audio-time.test.mjs`:

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { formatTime, parseTimeHash, timeHash } from "../../assets/js/audio/time.js";

test("formatTime", () => {
  assert.equal(formatTime(0), "0:00");
  assert.equal(formatTime(222.9), "3:42");
  assert.equal(formatTime(3605), "60:05");
});

test("a link's time survives the round trip and never starts late", () => {
  assert.equal(timeHash(222.49), "#t=222.4");
  assert.equal(parseTimeHash(timeHash(222.49)), 222.4);
  assert.equal(parseTimeHash("#t=0"), 0);
});

test("anything else is ignored", () => {
  for (const h of ["", "#", "#t=", "#t=abc", "#t=-5", "#t=1e9", "#t=5x", "#dealing-with-jargon"]) {
    assert.equal(parseTimeHash(h), null, h);
  }
});
```

`tests/js/audio-times-index.test.mjs`:

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

// Each case needs its own module instance: the index and times are memoized.
async function reader(name, override = {}) {
  globalThis.fetch = async (url) => {
    for (const [part, make] of Object.entries(override)) if (url.includes(part)) return make();
    return new Response(await readFile(new URL(`../../static${url}`, import.meta.url)));
  };
  return import(`../../assets/js/semantic/index.js?${name}`);
}

test("one time per chunk", async () => {
  const { getAudioTimes, getChunks } = await reader("ok");
  const times = await getAudioTimes();
  assert.equal(times.length, (await getChunks()).length);
  assert.ok(times.some((t) => t > 0));
});

for (const [name, response] of Object.entries({
  "a 404": () => new Response("", { status: 404 }),
  "bad JSON": () => new Response("<html>"),
  "the wrong length": () => new Response("[1,2]"),
  "a network error": () => { throw new TypeError("offline"); },
})) {
  test(`${name} means no audio links, and search still works`, async () => {
    const { getAudioTimes, searchSemantic } = await reader(encodeURIComponent(name), { "/audio.": response });
    assert.deepEqual(await getAudioTimes(), []);
    assert.ok((await searchSemantic("bloom filters")).length > 0);
  });
}
```

- [ ] **Step 2:** Run `node --test tests/js/audio-time.test.mjs tests/js/audio-times-index.test.mjs`. Expected: both fail.

- [ ] **Step 3: Implement.** `assets/js/audio/time.js`:

```js
/** Times in the narration player: how they're shown, and how links carry them. */

export function formatTime(seconds) {
  const s = Math.floor(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Rounded down, so a link never starts after the first word. */
export function timeHash(seconds) {
  return `#t=${Math.floor(seconds * 10) / 10}`;
}

/** @returns {number|null} null for any other fragment, such as a heading's */
export function parseTimeHash(hash) {
  const m = /^#t=(\d{1,6}(?:\.\d+)?)$/.exec(hash);
  return m ? Number(m[1]) : null;
}
```

Append to `assets/js/semantic/index.js`:

```js
export { formatTime, timeHash } from "../audio/time.js";

let audioTimesPromise = null;

async function fetchAudioTimes(base) {
  const { manifest } = await loadIndex(base);
  if (!manifest.files.audio) return [];
  const res = await fetch(`${base}/${manifest.files.audio}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const times = await res.json();
  assertLength(times.length, manifest.n_chunks, "audio.json");
  return times;
}

/**
 * When each chunk is read aloud, in seconds, by row; null if it isn't. Optional
 * extra: any failure gives an empty list, so results just have no audio links.
 * @returns {Promise<Array<number|null>>}
 */
export function getAudioTimes(base = "/search") {
  if (!audioTimesPromise) {
    audioTimesPromise = fetchAudioTimes(base).catch((err) => {
      console.warn("no audio links in search results:", err);
      return [];
    });
  }
  return audioTimesPromise;
}
```

- [ ] **Step 4:** Run `node --test`. Expected: all pass.
- [ ] **Step 5:** `git add assets/js tests/js && git commit -m "Search: load when each passage is read aloud"`

---

### Task 7: Links, and a player that follows them

**Files:** Create `assets/js/audio/jump.js`, `tests/e2e/audio.e2e.mjs`; Modify `layouts/partials/extend_footer.html`, `assets/css/extended/custom.css`

- [ ] **Step 1: Write the failing browser check**, `tests/e2e/audio.e2e.mjs`:

```js
// Search, follow the "listen from" link, and check that the player is there.
//   hugo server --port 1314
//   BASE_URL=http://localhost:1314 node tests/e2e/audio.e2e.mjs
import assert from "node:assert/strict";
import { chromium } from "playwright";

const BASE = (process.env.BASE_URL ?? "http://localhost:1314").replace(/\/$/, "");
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));

  await page.goto(`${BASE}/`);
  await page.focus("#searchInput");
  await page.fill("#searchInput", "pronunciation of jargon");
  const link = page.locator("#searchResults .audio-jump").first();
  await link.waitFor();
  const target = Number((await link.getAttribute("href")).split("#t=")[1]);
  assert.ok(target > 0);

  const position = () => page.evaluate(() => document.querySelector(".tts-audio").currentTime);
  const at = (t) => page.waitForFunction(
    (want) => Math.abs(document.querySelector(".tts-audio").currentTime - want) < 0.05, t);

  await link.click(); // a real click: fails if the card's full-size link covers it
  await page.waitForURL(/narrating-your-blog.*#t=/);
  await at(target);
  assert.equal(await page.evaluate(() => document.querySelector(".tts-audio").paused), true);
  assert.equal(await page.evaluate(() => document.activeElement.className), "tts-play");

  await page.evaluate(() => { location.hash = "#t=10"; });
  await at(10);
  await page.evaluate(() => { location.hash = "#dealing-with-jargon"; });
  await page.waitForTimeout(200);
  assert.equal(await position(), 10);
  await page.evaluate(() => { location.hash = "#t=99999"; });
  await page.waitForFunction(() => {
    const a = document.querySelector(".tts-audio");
    return Math.abs(a.currentTime - a.duration) < 0.5;
  });

  assert.deepEqual(errors, []);
  console.log(`ok: jumped to ${target}s`);
} finally {
  await browser.close();
}
```

- [ ] **Step 2:** Start `hugo server --port 1314 --renderToMemory` in the background, then run `BASE_URL=http://localhost:1314 node tests/e2e/audio.e2e.mjs`. Expected: times out waiting for `.audio-jump`.

- [ ] **Step 3: Implement.** `assets/js/audio/jump.js`:

```js
import { parseTimeHash } from "./time.js";

/**
 * Cue the page's narration at the time in the URL (#t=222.4). It doesn't start
 * playing: browsers often block that after a page load.
 */
export function followTimeHash() {
  const player = document.querySelector(".tts-player"); // the first is the post's own
  if (!player) return;
  const audio = player.querySelector(".tts-audio");
  let wanted = null;

  function seek() {
    if (wanted === null || audio.readyState < HTMLMediaElement.HAVE_METADATA) return;
    audio.currentTime = Math.min(wanted, audio.duration);
    wanted = null;
  }

  function follow() {
    const time = parseTimeHash(location.hash);
    if (time === null) return;
    wanted = time;
    seek();
    player.scrollIntoView({ block: "center" });
    player.querySelector(".tts-play").focus({ preventScroll: true });
  }

  // iOS loads no metadata until play is pressed; the jump then happens here.
  audio.addEventListener("loadedmetadata", seek);
  window.addEventListener("hashchange", follow);
  follow();
}
```

In `layouts/partials/extend_footer.html`:

1. Add `getAudioTimes, formatTime, timeHash` to the `import { ... }` list from `$js.RelPermalink`.
2. In `renderSemanticHtml`, replace `const chunks = await getChunks();` with

```js
        const [chunks, times] = await Promise.all([getChunks(), getAudioTimes()]);
```

3. After the `const snippet = ...` line in that function:

```js
            const time = times[row];
            const listen = typeof time === 'number'
                ? `<a class="audio-jump" aria-label="Listen to ${esc(chunk.title)} from ${formatTime(time)}" href="${chunk.href}${timeHash(time)}">&#9654; ${formatTime(time)}</a>`
                : '';
```

4. In that function's template, add `${listen}` on its own line directly after the `entry-link` line.
5. At the end of the file:

```html
{{- if .HasShortcode "audio" }}
{{- $jump := resources.Get "js/audio/jump.js" | js.Build (dict "minify" true "target" "es2017" "format" "esm") | fingerprint }}
<script type="module" data-cf-async="false">
import { followTimeHash } from "{{ $jump.RelPermalink }}";
followTimeHash();
</script>
{{- end }}
```

In `assets/css/extended/custom.css`, before `/* Responsive adjustments for audio player */`:

```css
/* "Listen from 3:42" on a search result. Sits above .entry-link, which covers the card. */
.audio-jump {
    position: relative;
    z-index: 1;
    display: inline-block;
    margin-top: 0.75rem;
    padding: 0.3rem 0.85rem;
    font-size: 0.85rem;
    border: 1px solid var(--border);
    border-radius: 999px;
    color: var(--secondary);
}

.audio-jump:hover,
.audio-jump:focus-visible {
    color: var(--primary);
    border-color: var(--primary);
}
```

- [ ] **Step 4:** Run the browser check again. Expected: `ok: jumped to ...s`. Then run `node --test`.
- [ ] **Step 5:** Take screenshots of a results page in light and dark mode at 1200 px and 390 px wide, look at them, and fix any spacing problems. Stop the Hugo server.
- [ ] **Step 6:** `git add assets layouts tests && git commit -m "Search results link to the moment in the narration"`

---

### Task 8: Docs and full check

**Files:** Modify `CLAUDE.md`

- [ ] **Step 1:** In `CLAUDE.md`, after the "Generate audio versions" bullets, add:

````markdown
### Word timings for audio search

```bash
uv run --script scripts/align_audio.py assets/audio/<post>.mp3   # or --all
```

Search results link to the moment a passage is read. For a new or re-rendered post,
in this order: render the audio, align it, then run `build_search_index.py` and
`gen_parity_fixture.py`. Commit the `.narration.json` and `.words.json` files.

- Rendering saves the exact text read in `<post>.narration.json`. Alignment uses that,
  never the Markdown: Cohere Transcribe 2 Nano times every word of *any* text you give
  it, so a mismatch goes unnoticed.
- The aligner checks itself against Kokoro's real chunk starts and refuses to write
  timings with a median error over 250 ms.
- The index build prints "no audio links for ..." when timings are missing or stale.
- Browser check: `hugo server --port 1314`, then
  `BASE_URL=http://localhost:1314 node tests/e2e/audio.e2e.mjs`.
````

- [ ] **Step 2:** `git add CLAUDE.md && git commit -m "Document audio search"`
- [ ] **Step 3:** Run `uv run pytest -m "not slow" -q`, then `DRY_RUN=1 ./deploy.sh`. Expected: everything passes and nothing is published. (The dry run does rebuild `public/` locally.)
- [ ] **Step 4:** Give Bart a list of ten jump links across ten posts (`http://localhost:1314/<slug>/#t=...`, with the sentence each should start on) to check by ear. **Stop until Bart has listened.**

---

### Task 9: The post

**Files:** Create `content/post/<date>-<slug>.md`

- [ ] **Step 1:** Agree on a title, slug and date with Bart, and whether the feature ships before the post or with it.
- [ ] **Step 2:** Draft it with `draft: true`, in the voice of the Kokoro post and with few em dashes. Sections: the demo; a note that Bart works at Cohere and this isn't a benchmark; why align instead of transcribe; the "M L X" problem; checking timings against Kokoro's own clock, with numbers from `reports/alignment.txt`; the aligner that times words nobody said (the mismatch results are in the spec); the search bug; a teaser for the read-along.
- [ ] **Step 3:** Bart edits. Then run `suggest_related.py` and get Bart's OK on the slugs.
- [ ] **Step 4:** Set `draft: false`, run `--check`, render, align, rebuild the index and the parity fixture, and commit.
- [ ] **Step 5:** Open a PR. Merging and deploying wait for Bart's go-ahead.
