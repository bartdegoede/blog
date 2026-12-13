# Search that jumps into the audio: design

**Date:** 2026-12-13
**Status:** Approved; revised the same day after the feasibility check (step 0)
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
   mention alignment. The aligner is a standalone uv script with its own locked
   dependencies, so narration and index builds don't need PyTorch. The model is
   pinned by revision.
5. **Semantic and hybrid results only.** Keyword results match whole posts, so
   they have no passage to jump to.

## Step 0: feasibility check (done 2026-12-13: go)

One freshly rendered post (379 s, 1,055 spoken words, 18 Kokoro chunks), aligned on
the M1 with 16 GB:

| | GPU (fp16) | CPU (fp32) |
|---|---|---|
| Align time | 9.0 s | 14.8 s |
| Median error at chunk starts | 31 ms | 31 ms |
| Worst error | 51 ms | 51 ms |

Every spoken word was timed. The gate was 95% aligned and 250 ms median.

**It also broke an assumption.** The first version of this spec relied on unaligned
words to reveal a post edited since it was narrated. They don't. With a chunk
deleted from the text, or chunks of another post inserted, Nano still timed every
word and reported no error. So the text must be *known* to match the audio: the
renderer now saves what it read (component 1), and the aligner uses that, never the
current Markdown. Every post is re-rendered once to create these files.

## Components

### 1. Narration record: `scripts/tts/spoken.py`, written by `render_post`

Rendering a post also writes `assets/audio/<stem>.narration.json`:

    {"audio_sha256": "...",
     "words": [["MLX", "M L X"], ["is", "is"], ...],
     "chunk_starts": [[0, 0.33], [64, 24.09], ...]}

- `words` pairs each word of the post with what Kokoro was given for it, with
  phoneme overrides reduced to their word (`[Qwen](/kwˈɛn/) three` -> `Qwen three`).
  A test asserts that, for every post, the spoken side equals the rendered text.
- `chunk_starts` is the answer key: for each Kokoro chunk, the index of its first
  spoken word and when its sound really starts.

### 2. Aligner: `scripts/align_audio.py`

A standalone uv script with its own pinned dependencies. For one post or `--all`, it
aligns the MP3 with the recorded spoken words, merges them back to the post's words
and writes `assets/audio/<stem>.words.json`:

    {"audio_sha256": "...", "model": "...@<revision>",
     "words": [["Seven", 0.31, 0.58], ["##", null, null], ...]}

Symbols that are never spoken get `null` times. It writes nothing and reports the
post when: there is no narration record, the record is for a different MP3, any
spoken word is missing, or the median error against `chunk_starts` is over 250 ms.

### 3. Passage times: `scripts/build_search_index.py`

After building the index, find where each search chunk starts in its post's
narration, and take the time of that word (or the next timed word within the
passage). Both texts come from `to_prose`, so the chunk's first eight words are
matched exactly, after applying the narration's own clean-up to the chunk. On the
current posts this finds 451 of 491 chunks; the other 40 are all footnotes. A
passage edited since the render doesn't match, so it simply gets no link. Repeated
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

- **Timing accuracy, no labels needed:** every render records its true chunk starts,
  so the aligner reports its own error on every post. This measures clean synthetic
  speech in one voice, and the post says so.
- **Python unit tests:** lexicon mapping, merging, refusing bad alignments, passage
  lookup (overlap, repeats, footnotes), stale-hash handling. None load the model;
  `align_audio.py --all` exercises it on every post.
- **JS unit tests:** time formatting, `#t=` parsing, optional audio file handling.
- **Browser check:** search, click the link, confirm the player's position.
- **By ear:** Bart listens to about ten jumps across different posts.

## The post

- Opens with the demo.
- Says early on that Bart works at Cohere, and that this is a fun experiment, not
  a benchmark.
- Covers: aligning instead of transcribing, the "M L X" problem, an aligner that
  happily times words nobody said, checking timings
  against Kokoro's own clock, and the search bug found along the way.
- Uses only numbers we measured, or ones attributed to the model card.
- Ends by pointing to the read-along.
- Normal publishing steps apply: `--check`, narration, and related posts confirmed
  by Bart.

## Out of scope

Read-along UI, searching other people's audio, live transcription, WER or model
comparisons, audio links in keyword mode, audio links on `/ask/`.
