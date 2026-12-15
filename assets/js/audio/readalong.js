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

  const sendEvent = (name, params) => {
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
    sendEvent("audio_read_along", { enabled });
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

  let pressed = null;
  content.addEventListener("pointerdown", (e) => { pressed = { x: e.clientX, y: e.clientY }; });
  content.addEventListener("click", (e) => {
    if (!enabled || !script || e.defaultPrevented || e.button) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (e.target.closest(CONTROLS) || !getSelection().isCollapsed) return;
    if (pressed && Math.hypot(e.clientX - pressed.x, e.clientY - pressed.y) > 5) return; // a drag
    const onPage = wordUnder(script.words, e.clientX, e.clientY);
    const at = onPage < 0 ? -1 : script.matches.indexOf(onPage);
    if (at < 0) return;
    audio.currentTime = script.starts[at];
    audio.play().catch(() => {}); // rejects if paused before it gets going
    sendEvent("audio_word_click");
  });

  update();
  if (!audio.paused) {
    started = true;
    start();
  }
}
