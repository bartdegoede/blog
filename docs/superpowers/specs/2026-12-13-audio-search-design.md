# Search that jumps into the audio: design

**Date:** 2026-12-13
**Status:** Design approved in conversation; spec awaiting review
**Author:** Bart (with Claude)

## Goal

A homepage search result links to the moment in the post's narration where the
matching passage is read ("▶ 3:42"). A blog post describes how it was built with
Cohere Transcribe 2 Nano.

This is the first of two posts. The second adds a read-along (words highlight as
they are spoken, click a word to jump). This project stores word-level timings so
the second one doesn't have to redo the alignment, but builds none of its UI.

## Decisions

1. **Align, don't transcribe.** We know the text Kokoro read, so we use Nano as a
   forced aligner: audio + known text in, start/end time per word out.
2. **Nano, not the 2B.** Cohere's model card reports equal alignment accuracy
   (FA-Bench F1 at 20 ms: 71.4 Nano, 71.0 2B).
3. **Build time only.** Visitors download timings, never a speech model.
4. **`transformers` + PyTorch** for alignment, as documented on the model card
   (`transformers[torch,audio]>=5.27.0`). The MLX conversion's page doesn't
   mention alignment. These go in a separate `align` dependency group so normal
   narration and index builds don't need them. If they can't be resolved alongside
   `mlx-audio`, the aligner becomes a standalone uv script with its own
   dependencies. The model is pinned by revision.
5. **Semantic and hybrid results only.** Keyword results match whole posts, so
   they have no passage to jump to.

## Step 0: feasibility check (go / no-go)

Before any other code, align one post on the M1 (16 GB) and record wall time, peak
memory, unaligned words and timing error (method under Testing).

**Go** if it completes on the laptop, at least 95% of words align, and the median
error at chunk starts is at most 250 ms. Otherwise stop and discuss. The fallback
is timings from Kokoro's own chunk lengths, recorded while rendering. That needs a
re-render of every post, only gives chunk-level times, and changes the post's story.

## Components

### 1. Spoken-text map: `scripts/tts/spoken.py`

`apply_lexicon` and `apply_pronunciation_rules` rewrite text without recording what
changed. This module produces, for a post, the list of original narration words,
each with the spoken words that replace it:

- `MLX` -> `M L X`; `int8` -> `int eight`
- Phoneme overrides count as their bracketed word: `[Qwen](/kwˈɛn/) three` -> `Qwen three`

Joined, the spoken words must equal what `narration_chunks` sends to Kokoro, with
phoneme markup reduced to its word. A test asserts this for every published post.

### 2. Aligner: `scripts/tts/align.py`

Runs on one post or `--all`. For each post it aligns the MP3 with the spoken words,
merges them back to original words (first start, last end), and writes
`assets/audio/<stem>.words.json`:

    {"audio_sha256": "...", "model": "...@<revision>",
     "words": [["Seven", 0.31, 0.58], ["years", 0.58, 0.80], ...]}

Words that fail to align keep their place with `null` times. If more than 5% fail,
the script reports the post and writes nothing for it. The likely cause is a post
or lexicon edited since the audio was rendered; the fix is to re-render.

### 3. Passage times: `scripts/build_search_index.py`

After building the index, find where each search chunk starts in its post's
narration, and take the time of that word (or the next timed word within the
passage). Both texts come from `to_prose`, so this is a word-sequence match, not a
fuzzy one, after applying the narration's own clean-up to the chunk. Repeated
phrases resolve by searching forward in chunk order, allowing for chunk overlap.

The result is `static/search/audio.<hash>.json`: an array with one entry per chunk
row, seconds or `null`, listed in the manifest as `files.audio`. `chunks.json` is
left alone because its filename is a hash of its contents.

A chunk gets `null` when it isn't narrated (footnotes), when the post has no
`words.json`, or when `audio_sha256` doesn't match the current MP3. The build prints
how many chunks have times, and names posts with missing or stale timings.

### 4. Search results: `extend_footer.html`, `semantic/index.js`

Done already, as a separate commit: results show the passage that matched rather
than the post's first one. `searchSemantic` and `searchHybrid` return its row.

To add: the reader loads `files.audio` if the manifest lists it. Any failure
(missing, wrong length, network) means no audio links, and never a broken search.
A result whose row has a time shows a "▶ m:ss" link to `/<slug>/#t=<seconds>`. It
must be a real link, keyboard reachable, with a label such as "Listen from 3:42",
and sit above the card's full-size link so both can be clicked.

### 5. Player: `extend_footer.html`

On page load and on `hashchange`, `#t=<seconds>` moves the page's first player to
that time, scrolls it into view and focuses its play button. It doesn't autoplay;
browsers often block that. Values are clamped to the audio's length, and malformed
ones are ignored. Pages without a player do nothing. Seeking waits for metadata.

## Order of work for a new post

Render audio -> align -> build the search index. `CLAUDE.md` gets updated to match.

## Testing

- **Timing accuracy, no labels needed:** render one post to a scratch folder and add
  up Kokoro's chunk lengths to get each chunk's true start. Trim leading silence,
  since a chunk's first word starts after it. Align that render and report median
  and 95th-percentile error. This measures clean synthetic speech in one voice, and
  the post says so.
- **Python unit tests:** lexicon mapping, merging, the 5% limit, passage lookup
  (overlap, repeats, footnotes), stale-hash handling. The model is stubbed; a real
  alignment sits behind the existing `slow` marker.
- **JS unit tests:** time formatting, `#t=` parsing, optional audio file handling.
- **Browser check:** search, click the link, confirm the player's position.
- **By ear:** Bart listens to about ten jumps across different posts.

## The post

- Opens with the demo.
- Says early on that Bart works at Cohere, and that this is a fun experiment, not
  a benchmark.
- Covers: aligning instead of transcribing, the "M L X" problem, checking timings
  against Kokoro's own clock, and the search bug found along the way.
- Uses only numbers we measured, or ones attributed to the model card.
- Ends by pointing to the read-along.
- Normal publishing steps apply: `--check`, narration, and related posts confirmed
  by Bart.

## Out of scope

Read-along UI, searching other people's audio, live transcription, WER or model
comparisons, audio links in keyword mode, audio links on `/ask/`.
