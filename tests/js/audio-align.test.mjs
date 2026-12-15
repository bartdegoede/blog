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
