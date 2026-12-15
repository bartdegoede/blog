# Read-along: highlight the post while it's narrated

**Date:** 2026-12-14
**Status:** Approved
**Author:** Bart (with Claude)

## Goal

While a post's narration plays, the page highlights the sentence and the word being
read. Clicking a word plays from there. A blog post describes how it works.

This is the second of the two projects in `2026-12-13-audio-search-design.md`. It uses
the word timings made there (`assets/audio/<stem>.words.json`) and needs no new
rendering, alignment or model.

## What we measured first (2026-12-14)

- **Narrated words found on the page:** 99.5% to 100% per post, over 19 posts. This
  compared lowercased words without punctuation, using a Python prototype on the built
  HTML. The misses are list numbers ("1."), which the browser draws itself, plus a
  handful of others.
- **Word length:** median 0.27 s; 10% are under 0.09 s.
- **Sentence length:** median 4.2 s; 90% are under 10.2 s.
- **Size:** 15 KB gzipped for the 2021 search engine post (1,825 words).

## Decisions

1. **Sentence and word together.** Words alone go by too fast to read along with.
2. **CSS Custom Highlight API.** Ranges over the existing text, coloured by
   `::highlight()`. The HTML doesn't change and no elements are added. Browsers
   without it get today's player and don't download the timings.
3. **Match in the browser**, on first play. The build only publishes the timings.
4. **Only the post's own narration**: the player whose `data-track` equals the post's
   file stem. Demo clips in a post never highlight.
5. **Timings must belong to the audio being played.** The MP3's URL contains its
   SHA-256, so `audio.currentSrc` must contain `audio_sha256`. This also keeps the
   feature off when a browser falls back to an `.ogg`: those are older recordings with
   different timing (855 s against 405 s for the Lunr post).
6. **On by default, with an off switch** in the player. The choice is remembered
   across posts. Off means all of it: highlighting, scrolling and click to play.

## Components

### 1. Publishing the timings: `layouts/_default/single.html`

If `assets/audio/<post stem>.words.json` exists, publish it fingerprinted and pass its
URL to the read-along module. This goes next to the existing `jump.js` script, not in
`extend_footer.html`, which is cached across pages. Posts without timings get nothing.

### 2. Pure logic: `assets/js/audio/align.js`

No DOM, unit-tested with `node --test`.

- `normalize(word)`: lowercase, letters and digits only (Unicode aware).
- `matchWords(narrated, page)`: for each narrated word, the index of its page word or
  `null`. Walks both lists forward. On a mismatch it looks ahead a bounded distance
  for the nearest place where several consecutive words agree, then continues there.
  It never goes backwards, so a repeated phrase can't send the highlight up the page.
- `sentences(words)`: groups narrated words into sentences, ending at `.`, `!`, `?` or
  `:` plus closing quotes or brackets. A sentence also ends where the matched page
  words move to another block, so a highlight never spans two paragraphs.
- `wordAt(words, time)`: binary search for the last word that started at or before
  `time`. The word stays current through short pauses. Words with `null` times are
  skipped.

### 3. Page: `assets/js/audio/readalong.js`

- **Collecting words.** Walk the text nodes of `.post-content`, skipping `pre`,
  `script`, `style`, `svg`, `figure`, `.tts-player`, heading anchors, footnote
  references and the footnotes section. Block boundaries end a word, because minified
  HTML has no whitespace between paragraphs. A word may span text nodes
  (`<b>bold</b>,`), so each stores its start and end node and offset.
- **Loading.** On the first `play`, fetch the timings, check them against
  `currentSrc`, match, and start. On any failure, log one console warning and leave
  the player as it is.
- **Highlighting.** While playing, a `requestAnimationFrame` loop reads `currentTime`;
  `timeupdate` fires only about four times a second, too coarse for words. Ranges
  change only when the word does. Pausing keeps the highlight, seeking updates it, and
  the end of the audio clears it. An unmatched word shows only its sentence, and a
  sentence with no matched words shows nothing.
- **Scrolling.** When a new sentence starts outside the comfortable part of the
  viewport, scroll it to the upper third. `wheel`, `touchmove` or a scrolling key
  turns following off. It turns back on when a spoken sentence starts comfortably
  inside the viewport again (so resuming never yanks the page), or when the listener presses play or jumps. With `prefers-reduced-motion` the scroll is
  instant. Our own scrolling must not count as the reader's.
- **Click to play.** After the first play, clicking a matched word seeks to its start
  and plays. Ignored: clicks on links, buttons and other controls, clicks with a
  modifier key, and clicks that end a text selection. The word is found with
  `caretPositionFromPoint`, or `caretRangeFromPoint` in browsers that lack it. A
  click in empty space does nothing.

- **Off switch.** A "Read along" button in the player's controls, next to the speed
  menu, with `aria-pressed` and a visible on/off state that doesn't rely on colour
  alone. The module adds it, not the shortcode, so it stays out of RSS and the page's
  plain text. It appears on the post's own player when the browser supports highlights and the post has timings. It's there
  before the first play, so it can be turned off in advance, and then the timings
  aren't downloaded. Turning it off clears the highlight and the hint at once, and the
  audio keeps playing. Turning it on during playback loads the timings if needed and
  highlights the current word. If the timings fail to load or don't match the audio,
  the button is hidden again. The choice is stored in `localStorage` as
  `tts-read-along`; if storage is unavailable, it lasts for the page.

The word highlight is visual only and isn't announced to screen readers. The player
gets a short hint on its title line saying that a word can be clicked, shown while the feature is
active. Keyboard users keep the existing controls.

### 4. Styles: `assets/css/extended/custom.css`

`::highlight(tts-sentence)` and `::highlight(tts-word)`, the word with higher priority.
Background and text colours only, with values for both themes and readable contrast
over normal text, links and inline code.

### 5. Analytics

Two GA4 events, guarded on `gtag` like the player's others: `audio_word_click`, and
`audio_read_along` with `enabled` when the switch is used.

## Testing

- **Unit (`tests/js/audio-align.test.mjs`):** normalizing, exact matches, narrated
  words missing from the page, page text that isn't narrated, repeated phrases,
  edited passages, sentence grouping, and `wordAt` at boundaries and in gaps.
- **Browser (`tests/e2e/readalong.e2e.mjs`):**
  - on every post with timings, at least 99% of spoken words match;
  - on one post, seeking to known times highlights the expected word and sentence;
  - clicking a word seeks to it, while links and selections behave normally;
  - scrolling away stops following, and scrolling back resumes it;
  - mismatched or missing timings leave a working player, no highlight and no switch;
  - switching off mid-play clears the highlight without pausing, stops scrolling and
    click to play, and survives a reload without downloading timings; switching back
    on highlights the current word;
  - `.post-content`'s HTML is the same before and after.
- **By hand:** both themes, Safari and Firefox, a phone, and 2x speed.

## The post

Written after the feature works, so it describes what happened. It's a short follow-up
to "Teaching my blog to listen to itself", and its own narration is the demo.

- Covers: timings we already had, why word-only highlighting flickers, matching spoken
  words to the page, highlighting without touching the HTML, and what went wrong.
- Uses only numbers we measured. Says again that Bart works at Cohere.
- The usual steps apply: `--check`, render, align, proofread, search index, parity
  fixture. Bart edits it and confirms the related posts, and decides when to publish.

## Documentation

`CLAUDE.md` gets a short read-along section: the files, the browser check, and that a
re-rendered post must be re-aligned or its highlighting switches off.

## Out of scope

Highlighting in browsers without the Custom Highlight API, reading code blocks aloud,
new `.ogg` files, separate settings for highlighting, scrolling and click to play, read-along for demo clips.
