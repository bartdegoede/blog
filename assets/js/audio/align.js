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
