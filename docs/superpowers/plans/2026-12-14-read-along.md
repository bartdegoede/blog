# Read-along Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Highlight the sentence and word being narrated, follow along, and play from a clicked word, with an off switch.

**Architecture:** The build publishes each post's existing `words.json`. On first play the browser matches its words to the page's text (`align.js`, pure) and colours ranges with the CSS Custom Highlight API (`readalong.js`, DOM). The post's HTML never changes.

**Tech Stack:** Hugo asset pipeline, plain ES modules, `node --test`, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-14-read-along-design.md`

---

## Files

- Create `assets/js/audio/align.js`: matching, sentences, word lookup. No DOM.
- Create `assets/js/audio/readalong.js`: everything that touches the page.
- Create `tests/js/audio-align.test.mjs`, `tests/e2e/readalong.e2e.mjs`.
- Modify `layouts/_default/single.html` (module script at the end), `assets/css/extended/custom.css` (after `.tts-time`), `CLAUDE.md`.

### Task 1: Matching logic

- [ ] **Step 1: Write the failing test**, `tests/js/audio-align.test.mjs`

```js file=tests/js/audio-align.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { matchWords, normalize, sentencesOf, wordAt } from "../../assets/js/audio/align.js";

const w = (s) => s.split(" ");
const match = (narrated, page) => matchWords(w(narrated), w(page));

test("normalize keeps letters and digits of any script", () => {
  assert.equal(normalize("“Don’t!”"), "dont");
  assert.equal(normalize("Café,"), "café");
  assert.equal(normalize("—"), "");
});

test("identical texts match word for word, whatever the punctuation", () => {
  assert.deepEqual(match('Hello, "big" world.', "hello big World"), [0, 1, 2]);
});

test("a narrated word that isn't on the page is null, and the rest still match", () => {
  assert.deepEqual(match("1. Retrieve the best passages", "Retrieve the best passages"),
    [null, 0, 1, 2, 3]);
});

test("page text that isn't narrated is skipped", () => {
  assert.deepEqual(match("before it after the table", "before it x y z w v after the table"),
    [0, 1, 7, 8, 9]);
});

test("an edited passage is null, and matching picks up after it", () => {
  assert.deepEqual(match("one two old words here three four five", "one two brand new three four five"),
    [0, 1, null, null, null, 4, 5, 6]);
});

test("a repeated phrase never sends the match backwards", () => {
  const page = "the cat sat down then the cat sat up";
  assert.deepEqual(match("the cat sat down then the cat sat up", page), [0, 1, 2, 3, 4, 5, 6, 7, 8]);
});

test("one shared word isn't enough to resume a match", () => {
  // "the" appears early in the unnarrated part; three words in a row don't.
  assert.deepEqual(match("start the quick brown fox", "start aside the other thing the quick brown fox"),
    [0, 5, 6, 7, 8]);
});

test("the last words match even though fewer than three are left", () => {
  assert.deepEqual(match("one two the end", "one two extra the end"), [0, 1, 3, 4]);
});

test("words with no letters or digits are null", () => {
  assert.deepEqual(match("a — b c", "a b c"), [0, null, 1, 2]);
});

test("sentences end at punctuation, also inside quotes and brackets", () => {
  const words = w('One two. "Three?" (Four!) five: six');
  assert.deepEqual(sentencesOf(words, words.map(() => 0)), [0, 0, 1, 2, 3, 4]);
});

test("decimals, abbreviations and list numbers don't end a sentence", () => {
  const words = w("1. Use 3.5 of it, e.g. this one. Next");
  assert.deepEqual(sentencesOf(words, words.map(() => 0)), [0, 0, 0, 0, 0, 0, 0, 0, 1]);
});

test("a sentence never continues into another block", () => {
  assert.deepEqual(sentencesOf(w("no full stop new paragraph"), [1, 1, 1, 2, 2]), [0, 0, 0, 1, 1]);
  assert.deepEqual(sentencesOf(w("a b c"), [1, null, 1]), [0, 0, 0]);
});

test("wordAt is the last word that has started", () => {
  const starts = [0.5, 1, 2];
  assert.equal(wordAt(starts, 0), -1);
  assert.equal(wordAt(starts, 0.5), 0);
  assert.equal(wordAt(starts, 1.9), 1); // also in the pause before the next word
  assert.equal(wordAt(starts, 99), 2);
  assert.equal(wordAt([], 1), -1);
});
```

- [ ] **Step 2:** `node --test tests/js/audio-align.test.mjs`. Expected: FAIL, cannot find `align.js`.
- [ ] **Step 3: Implement**, `assets/js/audio/align.js`

```js file=assets/js/audio/align.js
/**
 * Which word on the page is being read aloud. No DOM here.
 *
 * The narration is the post's text minus what a narrator skips (code, footnotes) and
 * plus a few things the page doesn't hold as text (list numbers), so the two word
 * lists are nearly the same, in the same order.
 */

const RUN = 3; // this many words in a row must agree to resume after a difference
const MAX_PAGE_SKIP = 400;
const MAX_NARRATED_SKIP = 60;

export function normalize(word) {
  return word.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
}

/** For each narrated word, the index of the same word on the page, or null. */
export function matchWords(narrated, page) {
  const matches = new Array(narrated.length).fill(null);
  const indexed = (words) => words.map((w, at) => ({ at, key: normalize(w) })).filter((w) => w.key);
  const a = indexed(narrated);
  const b = indexed(page);

  // At the very end of the narration fewer than RUN words are left to agree.
  const agrees = (i, j) => {
    const n = Math.min(RUN, a.length - i);
    for (let k = 0; k < n; k++) if (a[i + k].key !== b[j + k]?.key) return false;
    return n > 0;
  };
  // The nearest place where both agree again, as [narrated words, page words] to skip.
  const resume = (i, j) => {
    for (let total = 1; total <= MAX_PAGE_SKIP + MAX_NARRATED_SKIP; total++) {
      const most = Math.min(total, MAX_NARRATED_SKIP, a.length - i - 1);
      for (let skip = Math.max(0, total - MAX_PAGE_SKIP); skip <= most; skip++) {
        if (agrees(i + skip, j + total - skip)) return [skip, total - skip];
      }
    }
    return [1, 0];
  };

  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i].key === b[j].key) {
      matches[a[i++].at] = b[j++].at;
    } else {
      const [skipA, skipB] = resume(i, j);
      i += skipA;
      j += skipB;
    }
  }
  return matches;
}

const SENTENCE_END = /[.!?:]["'”’)\]]*$/;
const ABBREVIATION = /^\W*(?:e\.g|i\.e|vs|etc)\.$/i;
const LIST_NUMBER = /^\d+\.$/;

/**
 * The sentence number of each narrated word.
 * @param blocks the page block (paragraph, list item) of each word, null if unmatched
 */
export function sentencesOf(words, blocks) {
  const result = [];
  let sentence = 0;
  let first = true; // the next word starts a sentence
  let block = null;
  words.forEach((word, i) => {
    if (blocks[i] !== null) {
      if (block !== null && blocks[i] !== block && !first) {
        sentence++;
        first = true;
      }
      block = blocks[i];
    }
    result.push(sentence);
    const ends = SENTENCE_END.test(word) && !ABBREVIATION.test(word) && !(first && LIST_NUMBER.test(word));
    if (ends) sentence++;
    first = ends;
  });
  return result;
}

/** Index of the last word that started at or before `time`, or -1. `starts` ascends. */
export function wordAt(starts, time) {
  let low = 0;
  let high = starts.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (starts[middle] <= time) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}
```

- [ ] **Step 4:** `node --test tests/js/audio-align.test.mjs`. Expected: all pass.
- [ ] **Step 5:** `git add assets/js/audio/align.js tests/js/audio-align.test.mjs && git commit -m "Read-along: match narrated words to the page"`

### Task 2: The page

- [ ] **Step 1: Write the failing browser test**, `tests/e2e/readalong.e2e.mjs`

```js file=tests/e2e/readalong.e2e.mjs
// Play every narrated post and check that the words on the page light up.
//   hugo server --port 1314
//   BASE_URL=http://localhost:1314 node tests/e2e/readalong.e2e.mjs
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { chromium } from "playwright";
import { normalize } from "../../assets/js/audio/align.js";

const BASE = (process.env.BASE_URL ?? "http://localhost:1314").replace(/\/$/, "");
const posts = readdirSync("assets/audio").filter((f) => f.endsWith(".words.json")).map((f) => {
  const stem = f.replace(".words.json", "");
  const slug = /^slug:\s*"?([^"\n]+)/m.exec(readFileSync(`content/post/${stem}.md`, "utf8"))[1].trim();
  const words = JSON.parse(readFileSync(`assets/audio/${f}`, "utf8")).words.filter((w) => w[1] !== null);
  return { slug, words };
});
assert.ok(posts.length > 0);

const browser = await chromium.launch();
const newPage = async (options) => {
  const context = await browser.newContext(options);
  const page = await context.newPage();
  page.errors = [];
  page.timings = 0;
  page.on("pageerror", (e) => page.errors.push(e.message));
  page.on("request", (r) => { if (r.url().includes(".words.")) page.timings++; });
  return page;
};
const lit = (page, name) => page.evaluate((n) => {
  const range = [...(CSS.highlights.get(n) ?? [])][0];
  return range ? range.toString() : null;
}, name);
const open = (page, slug) => page.goto(`${BASE}/${slug}/`, { waitUntil: "load" });
const ready = (page) => page.waitForFunction(() => document.querySelector(".tts-player").dataset.matched);
const play = async (page) => { await page.locator(".tts-play").first().click(); await ready(page); };
const pause = (page) => page.evaluate(() => document.querySelector(".tts-audio").pause());
const seek = (page, t) => page.evaluate((time) => new Promise((done) => {
  const audio = document.querySelector(".tts-audio");
  audio.addEventListener("seeked", () => setTimeout(done, 50), { once: true });
  audio.currentTime = time;
}), t);
const time = (page) => page.evaluate(() => document.querySelector(".tts-audio").currentTime);

try {
  // Every post: the words are found, and the HTML isn't touched.
  for (const { slug, words } of posts) {
    const page = await newPage();
    await open(page, slug);
    const html = () => page.evaluate(() => {
      const copy = document.querySelector(".post-content").cloneNode(true);
      copy.querySelectorAll(".tts-player, script").forEach((e) => e.remove());
      return copy.innerHTML;
    });
    const before = await html();
    await play(page);
    const [matched, total] = (await page.locator(".tts-player").first().getAttribute("data-matched")).split("/").map(Number);
    assert.equal(total, words.length);
    assert.ok(matched / total >= 0.99, `${slug}: only ${matched} of ${total} words found`);
    await pause(page);
    for (const at of [0.25, 0.5, 0.9]) {
      const [text, start, end] = words[Math.floor(words.length * at)];
      await seek(page, (start + end) / 2);
      const shown = await lit(page, "tts-word");
      if (shown !== null) assert.equal(normalize(shown), normalize(text), slug);
    }
    assert.equal(await html(), before, `${slug}: the post's HTML changed`);
    assert.deepEqual(page.errors, [], slug);
    console.log(`ok  ${matched}/${total}  ${slug}`);
    await page.context().close();
  }

  // Details, on one post.
  const { slug, words } = posts.find((p) => p.slug === "search-blog-audio-word-timestamps");
  const page = await newPage();
  await open(page, slug);
  const toggle = page.locator(".tts-read-along");
  assert.equal(await toggle.count(), 1, "only the post's own player has the switch");
  assert.equal(await toggle.getAttribute("aria-pressed"), "true");
  assert.equal(page.timings, 0, "nothing is downloaded before play");
  await play(page);
  await page.waitForFunction(() => CSS.highlights.get("tts-word")?.size === 1);
  assert.ok((await lit(page, "tts-sentence")).includes(await lit(page, "tts-word")));

  // Following: a far-off sentence is scrolled to, unless the reader scrolled away.
  const middle = words[Math.floor(words.length / 2)][1];
  const inView = () => {
    const range = [...(CSS.highlights.get("tts-sentence") ?? [])][0];
    const top = range?.getBoundingClientRect().top;
    return top > 0 && top < innerHeight;
  };
  await seek(page, middle);
  await page.waitForFunction(inView);
  await page.waitForTimeout(800); // let the smooth scroll finish
  await page.mouse.move(600, 400);
  await page.mouse.wheel(0, -100000);
  await page.waitForFunction(() => scrollY === 0);
  const sentence = await lit(page, "tts-sentence");
  await page.waitForFunction((old) => [...CSS.highlights.get("tts-sentence")][0]?.toString() !== old, sentence, { timeout: 30000 });
  await page.waitForTimeout(500);
  assert.equal(await page.evaluate(() => scrollY), 0, "doesn't pull the reader back");
  await page.evaluate(() => {
    const top = [...CSS.highlights.get("tts-sentence")][0].getBoundingClientRect().top;
    window.scrollTo({ top: scrollY + top - innerHeight * 0.4, behavior: "instant" });
  });
  const back = await page.evaluate(() => scrollY);
  // Far enough that following must have scrolled again by itself.
  await page.evaluate(() => { document.querySelector(".tts-audio").playbackRate = 8; });
  await page.waitForFunction((y) => scrollY > y + 100, back, { timeout: 30000 });
  await page.evaluate(() => { document.querySelector(".tts-audio").playbackRate = 1; });
  await pause(page);

  // Clicking a word plays from there; a link and a selection don't.
  const target = await page.evaluate(() => {
    const p = [...document.querySelectorAll(".post-content > p")].find((e) => e.textContent.startsWith("There’s a catch"));
    p.scrollIntoView({ block: "center", behavior: "instant" });
    const range = document.createRange();
    const at = p.firstChild.data.indexOf("catch");
    range.setStart(p.firstChild, at);
    range.setEnd(p.firstChild, at + 5);
    const r = range.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2, left: r.left - 120 };
  });
  const expected = words.find((w, i) => /^catch/.test(w[0]) && words[i - 1][0] === "a" && /^There/.test(words[i - 2][0]))[1];
  const paused = await time(page);
  await page.mouse.move(target.x, target.y);
  await page.mouse.down();
  await page.mouse.move(target.x + 150, target.y, { steps: 5 });
  await page.mouse.up();
  assert.equal(await time(page), paused, "selecting text doesn't jump");
  await page.evaluate(() => getSelection().removeAllRanges());
  await page.evaluate(() => {
    const link = document.querySelector(".post-content p a");
    link.addEventListener("click", (e) => e.preventDefault(), { once: true });
    link.click();
  });
  assert.equal(await time(page), paused, "a link doesn't jump");
  await page.mouse.click(target.x, target.y);
  await page.waitForFunction(() => !document.querySelector(".tts-audio").paused);
  const now = await time(page);
  assert.ok(now >= expected - 0.05 && now < expected + 2, `${now} should be just after ${expected}`);

  // The switch: off mid-play, remembered, and on again.
  await toggle.click();
  assert.equal(await toggle.getAttribute("aria-pressed"), "false");
  assert.equal(await lit(page, "tts-word"), null);
  assert.equal(await lit(page, "tts-sentence"), null);
  assert.equal(await page.locator(".tts-hint").isVisible(), false);
  assert.equal(await page.evaluate(() => document.querySelector(".tts-audio").paused), false, "keeps playing");
  await page.reload({ waitUntil: "load" });
  page.timings = 0;
  assert.equal(await toggle.getAttribute("aria-pressed"), "false", "remembered");
  await page.locator(".tts-play").first().click();
  await page.waitForFunction(() => document.querySelector(".tts-audio").currentTime > 1);
  assert.equal(page.timings, 0, "off means no download");
  assert.equal(await lit(page, "tts-word"), null);
  await toggle.click();
  await page.waitForFunction(() => CSS.highlights.get("tts-word")?.size === 1);
  assert.deepEqual(page.errors, []);
  await page.context().close();

  // Missing or mismatched timings: a normal player, without the switch.
  for (const reply of [
    { status: 404, body: "" },
    { status: 200, json: { audio_sha256: "0".repeat(64), words: [["So", 0, 1]] } },
  ]) {
    const broken = await newPage();
    await broken.route("**/*.words.*.json", (route) => route.fulfill(reply));
    await open(broken, slug);
    await broken.locator(".tts-play").first().click();
    await broken.locator(".tts-read-along").waitFor({ state: "hidden" });
    await broken.waitForFunction(() => document.querySelector(".tts-audio").currentTime > 0.5);
    assert.equal(await lit(broken, "tts-word"), null);
    assert.deepEqual(broken.errors, []);
    await broken.context().close();
  }

  // A browser without the highlight API keeps the plain player.
  const old = await newPage();
  await old.addInitScript(() => { delete window.Highlight; });
  await open(old, slug);
  await old.locator(".tts-play").first().click();
  await old.waitForFunction(() => document.querySelector(".tts-audio").currentTime > 0.5);
  assert.equal(await old.locator(".tts-read-along").count(), 0);
  assert.equal(old.timings, 0);
  assert.deepEqual(old.errors, []);
  console.log(`ok: ${posts.length} posts, following, clicking, the switch and failures`);
} finally {
  await browser.close();
}
```

- [ ] **Step 2:** With `hugo server --port 1314` running, `BASE_URL=http://localhost:1314 node tests/e2e/readalong.e2e.mjs`. Expected: FAIL, timeout waiting for `data-matched`.
- [ ] **Step 3: Implement**, `assets/js/audio/readalong.js`

```js file=assets/js/audio/readalong.js
import { matchWords, normalize, sentencesOf, wordAt } from "./align.js";

/**
 * Highlight the post while its narration plays, follow it down the page, and play
 * from a clicked word. Uses the CSS Custom Highlight API, so the post's HTML stays
 * exactly as it was; without that API this does nothing.
 */

const SENTENCE = "tts-sentence";
const WORD = "tts-word";
const PREFERENCE = "tts-read-along";
// Not narrated, or not part of the post's text.
const SKIP = "pre, script, style, svg, figure, video, audio, iframe, button, select, .tts-player, .anchor, .footnote-ref, .footnotes";
const BLOCKS = "address, article, aside, blockquote, dd, details, div, dl, dt, figure, h1, h2, h3, h4, h5, h6, hr, li, ol, p, pre, section, summary, table, tbody, td, th, thead, tr, ul";
const CONTROLS = "a, button, input, select, textarea, label, summary, " + SKIP;
const SCROLL_KEYS = new Set(["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " "]);

/** The post's words in reading order. A word can span elements: "<b>bold</b>,". */
function collectWords(root) {
  const words = [];
  let word = null;
  let block = 0;
  const endWord = () => {
    if (word && normalize(word.text)) words.push(word);
    word = null;
  };
  const boundary = () => {
    endWord();
    block++;
  };
  const walk = (parent) => {
    for (const node of parent.childNodes) {
      if (node.nodeType === Node.TEXT_NODE) {
        for (const m of node.data.matchAll(/\s+|\S+/g)) {
          if (/^\s/.test(m[0])) {
            endWord();
            continue;
          }
          word ??= { text: "", block, pieces: [] };
          word.text += m[0];
          word.pieces.push({ node, start: m.index, end: m.index + m[0].length });
        }
      } else if (node.nodeType === Node.ELEMENT_NODE) {
        // Minified HTML has no whitespace between paragraphs.
        const isBlock = node.matches(BLOCKS);
        if (isBlock) boundary();
        else if (node.localName === "br") endWord();
        if (!node.matches(SKIP)) walk(node);
        if (isBlock) boundary();
      }
    }
  };
  walk(root);
  endWord();
  return words;
}

function rangeOf(first, last = first) {
  const range = document.createRange();
  const from = first.pieces[0];
  const to = last.pieces.at(-1);
  range.setStart(from.node, from.start);
  range.setEnd(to.node, to.end);
  return range;
}

function caretAt(x, y) {
  if (document.caretPositionFromPoint) {
    const p = document.caretPositionFromPoint(x, y);
    return p && { node: p.offsetNode, offset: p.offset };
  }
  const r = document.caretRangeFromPoint?.(x, y);
  return r && { node: r.startContainer, offset: r.startOffset };
}

/** The word under the pointer. The caret snaps to the nearest text, so check its box. */
function wordUnder(words, x, y) {
  const caret = caretAt(x, y);
  if (!caret) return -1;
  const at = words.findIndex((w) =>
    w.pieces.some((p) => p.node === caret.node && p.start <= caret.offset && caret.offset <= p.end));
  if (at < 0) return -1;
  const hit = [...rangeOf(words[at]).getClientRects()].some(
    (r) => x >= r.left && x <= r.right && y >= r.top && y <= r.bottom);
  return hit ? at : -1;
}

/** Everything needed while playing; all arrays are per timed narrated word. */
function buildScript(timings, content) {
  const words = collectWords(content);
  const narrated = timings.filter(([, start]) => start !== null);
  const matches = matchWords(narrated.map(([text]) => text), words.map((w) => w.text));
  const sentences = sentencesOf(
    narrated.map(([text]) => text), matches.map((m) => (m === null ? null : words[m].block)));
  const bounds = new Map(); // sentence -> [first, last] word on the page
  matches.forEach((m, i) => {
    if (m === null) return;
    bounds.set(sentences[i], [bounds.get(sentences[i])?.[0] ?? m, m]);
  });
  return { words, starts: narrated.map(([, start]) => start), matches, sentences, bounds };
}

function readPreference() {
  try {
    return localStorage.getItem(PREFERENCE) !== "off";
  } catch {
    return true;
  }
}

function savePreference(on) {
  try {
    localStorage.setItem(PREFERENCE, on ? "on" : "off");
  } catch {
    // Storage is blocked: the choice lasts until the page is left.
  }
}

export function readAlong({ track, timings }) {
  const player = document.querySelector(`.tts-player[data-track="${CSS.escape(track)}"]`);
  const content = document.querySelector(".post-content");
  if (!player || !content || !window.Highlight || !CSS.highlights) return;
  const audio = player.querySelector(".tts-audio");

  const button = document.createElement("button");
  button.type = "button";
  button.className = "tts-read-along";
  button.textContent = "Read along";
  player.querySelector(".tts-speed").before(button);
  const hint = document.createElement("span");
  hint.className = "tts-hint";
  hint.textContent = "Click a word to play from there";
  hint.hidden = true;
  player.querySelector(".listen").append(hint);

  const highlights = { [SENTENCE]: new Highlight(), [WORD]: new Highlight() };
  highlights[WORD].priority = 1;
  for (const [name, highlight] of Object.entries(highlights)) CSS.highlights.set(name, highlight);

  let enabled = readPreference();
  let started = false; // play has been pressed at least once
  let script = null;
  let loading = null;
  let following = true;
  let word = -1;
  let sentence = -1;
  let frame = 0;

  const track_event = (name, params) => {
    if (typeof gtag === "function") gtag("event", name, { audio_track: track, ...params });
  };

  function paint(name, range) {
    highlights[name].clear();
    if (range) highlights[name].add(range);
  }

  function clear() {
    word = sentence = -1;
    paint(WORD, null);
    paint(SENTENCE, null);
  }

  function follow(range) {
    const { top, bottom } = range.getBoundingClientRect();
    const comfortable = top >= innerHeight * 0.1 && bottom <= innerHeight * 0.8;
    if (comfortable) {
      following = true; // also when the reader scrolled away and came back
    } else if (following) {
      const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
      window.scrollTo({ top: scrollY + top - innerHeight * 0.3, behavior: still ? "instant" : "smooth" });
    }
  }

  function show() {
    if (!enabled || !script || audio.ended) return;
    // The margin covers a seek that lands a hair before the word it aimed for.
    const at = wordAt(script.starts, audio.currentTime + 0.02);
    if (at === word) return;
    word = at;
    const onPage = script.matches[at] ?? null;
    paint(WORD, onPage === null ? null : rangeOf(script.words[onPage]));
    const next = at < 0 ? -1 : script.sentences[at];
    if (next === sentence) return;
    sentence = next;
    const bounds = script.bounds.get(sentence);
    const range = bounds ? rangeOf(script.words[bounds[0]], script.words[bounds[1]]) : null;
    paint(SENTENCE, range);
    if (range && !audio.paused) follow(range);
  }

  // timeupdate fires about four times a second: too coarse for words.
  function run() {
    cancelAnimationFrame(frame);
    show();
    if (enabled && script && !audio.paused && !audio.ended) frame = requestAnimationFrame(run);
  }

  function update() {
    button.setAttribute("aria-pressed", String(enabled));
    hint.hidden = !(enabled && script);
  }

  async function load() {
    const response = await fetch(timings);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    // The MP3's URL contains its hash. This also rules out the .ogg fallbacks, which
    // are older recordings.
    if (!audio.currentSrc.includes(data.audio_sha256)) throw new Error("the timings are for another recording");
    script = buildScript(data.words, content);
    player.dataset.matched = `${script.matches.filter((m) => m !== null).length}/${script.matches.length}`;
  }

  function start() {
    if (!enabled || !started) return;
    following = true;
    loading ??= load().catch((error) => {
      console.warn("Read-along is off:", error.message);
      button.hidden = true;
    });
    loading.then(() => {
      update();
      run();
    });
  }

  audio.addEventListener("play", () => {
    started = true;
    start();
  });
  audio.addEventListener("seeked", () => {
    if (!audio.paused) following = true;
    show();
  });
  audio.addEventListener("ended", clear);

  button.addEventListener("click", () => {
    enabled = !enabled;
    savePreference(enabled);
    track_event("audio_read_along", { enabled });
    update();
    if (enabled) start();
    else clear();
  });

  const letGo = () => { following = false; };
  window.addEventListener("wheel", (e) => { if (e.deltaY) letGo(); }, { passive: true });
  window.addEventListener("touchmove", letGo, { passive: true });
  window.addEventListener("keydown", (e) => {
    if (SCROLL_KEYS.has(e.key) && !e.target.closest?.("button, input, select, textarea")) letGo();
  });

  content.addEventListener("click", (e) => {
    if (!enabled || !script || e.defaultPrevented || e.button) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (e.target.closest(CONTROLS) || !getSelection().isCollapsed) return;
    const onPage = wordUnder(script.words, e.clientX, e.clientY);
    const at = onPage < 0 ? -1 : script.matches.indexOf(onPage);
    if (at < 0) return;
    audio.currentTime = script.starts[at];
    audio.play();
    track_event("audio_word_click");
  });

  update();
  if (!audio.paused) {
    started = true;
    start();
  }
}
```

- [ ] **Step 4: Load it.** In `layouts/_default/single.html`, replace the `{{- if .HasShortcode "audio" }}` block at the end with:

```go-html-template
{{- if .HasShortcode "audio" }}
{{- $opts := dict "minify" true "target" "es2017" "format" "esm" }}
{{- $jump := resources.Get "js/audio/jump.js" | js.Build $opts | fingerprint }}
<script type="module" data-cf-async="false">
import { followTimeHash } from "{{ $jump.RelPermalink }}";
followTimeHash();
</script>
{{- /* Word timings exist for the post's own narration only (scripts/align_audio.py). */ -}}
{{- with resources.Get (printf "audio/%s.words.json" .File.ContentBaseName) }}
{{- $timings := . | fingerprint }}
{{- $readAlong := resources.Get "js/audio/readalong.js" | js.Build $opts | fingerprint }}
<script type="module" data-cf-async="false">
import { readAlong } from "{{ $readAlong.RelPermalink }}";
readAlong({ track: "{{ $.File.ContentBaseName }}", timings: "{{ $timings.RelPermalink }}" });
</script>
{{- end }}
{{- end }}
```

- [ ] **Step 5: Style it.** In `assets/css/extended/custom.css`, after the `.tts-time` rule, add the following, and change the two rules `.tts-play, .tts-speed` and `.tts-play:hover, .tts-speed:hover` to include `.tts-read-along`. Drop `margin-left: auto` from `.tts-speed` only where the switch precedes it, as below.

```css file=snippet.css
/* Read-along: assets/js/audio/readalong.js */
.tts-read-along {
    margin-left: auto;
}

.tts-read-along + .tts-speed {
    margin-left: 0;
}

.tts-read-along[hidden] + .tts-speed {
    margin-left: auto;
}

.tts-read-along::before {
    content: "\25CB\00A0" / "";
}

.tts-read-along[aria-pressed="true"]::before {
    content: "\25CF\00A0" / "";
}

.tts-hint {
    color: var(--secondary);
    font-weight: 400;
}

.tts-hint::before {
    content: "\00A0\00B7 ";
}

/* Literal colours: not every browser resolves var() in ::highlight(). */
::highlight(tts-sentence) {
    background-color: #fff3c4;
}

::highlight(tts-word) {
    background-color: #ffd54a;
    color: #1e1e1e;
}

.dark ::highlight(tts-sentence) {
    background-color: #453c1c;
}

.dark ::highlight(tts-word) {
    background-color: #e6b93c;
    color: #1e1e1e;
}
```

- [ ] **Step 6:** Run the Step 2 command again, plus `node --test tests/js/*.test.mjs` and `BASE_URL=http://localhost:1314 node tests/e2e/audio.e2e.mjs`. Expected: all pass.
- [ ] **Step 7:** Screenshot light, dark and phone width while playing; fix what looks wrong.
- [ ] **Step 8:** Commit: `git commit -m "Read-along: highlight, follow and click to play, with an off switch"`

### Task 3: Documentation and deploy check

- [ ] **Step 1:** Add a "Read-along" section to `CLAUDE.md` after "Word timings for audio search": the two modules, the re-align requirement, the browser check.
- [ ] **Step 2:** Run `uv run pytest -m "not slow"`, and check `scripts/prune_public.py` keeps the published `.words.<hash>.json` files.
- [ ] **Step 3:** Commit: `git commit -m "Document read-along"`

### Task 4: The post (after Bart has tried the feature)

- [ ] Draft it with `draft: true`, in the voice of the existing posts, using measured numbers only.
- [ ] Run `uv run python scripts/suggest_related.py <slug>` and have Bart confirm `related:`.
- [ ] After Bart's edits: `--check`, render, align, proofread, search index, parity fixture. Bart publishes.
