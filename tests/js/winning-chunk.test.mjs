// Search results must show the passage that matched, not the post's first one.
// Runs the shipped reader against the real index in static/search.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

globalThis.fetch = async (url) =>
  new Response(await readFile(new URL(`../../static${url}`, import.meta.url)));

const { loadIndex, searchSemantic, searchHybrid } =
  await import("../../assets/js/semantic/index.js");
const { cosineScores } = await import("../../assets/js/semantic/search.js");
const { embedQuery } = await import("../../assets/js/semantic/embed.js");

const QUERY = "pronunciation of jargon";

async function bestRowByPost(query) {
  const idx = await loadIndex();
  const { dims, n_chunks } = idx.manifest;
  const v = embedQuery(idx.wp.encode(query), idx.tokens, idx.scales, dims);
  const scores = cosineScores(v, idx.docs, n_chunks, dims);
  const best = {};
  idx.chunks.forEach((c, i) => {
    if (best[c.post] === undefined || scores[i] > scores[best[c.post]]) best[c.post] = i;
  });
  return { best, chunks: idx.chunks };
}

test("semantic results carry the row of the winning chunk", async () => {
  const { best, chunks } = await bestRowByPost(QUERY);
  const ranked = await searchSemantic(QUERY);
  assert.ok(ranked.length > 0);
  for (const [post, , row] of ranked) assert.equal(row, best[post]);
  // Guards the guard: at least one winner isn't simply the post's first chunk.
  assert.ok(ranked.some(([post, , row]) => row !== chunks.findIndex((c) => c.post === post)));
});

test("hybrid results carry it too, even for posts below the semantic floor", async () => {
  const { best } = await bestRowByPost(QUERY);
  const posts = Object.keys(best);
  // A floor of 1 filters out every semantic result, leaving only keyword ones.
  const ranked = await searchHybrid(QUERY, posts, { minScore: 1 });
  assert.deepEqual(ranked.map(([post]) => post), posts);
  for (const [post, , row] of ranked) assert.equal(row, best[post]);
});

test("a hybrid result for an out-of-vocabulary query has no winning chunk", async () => {
  const ranked = await searchHybrid("", ["some-post"]);
  assert.equal(ranked.length, 1);
  assert.equal(ranked[0][2], undefined);
});
