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
