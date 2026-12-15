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
  page.on("pageerror", (e) => {
    // WebKit: play() rejects when it's paused right away, as this test does.
    if (!/AbortError|operation was aborted/.test(`${e.name} ${e.message}`)) page.errors.push(e.message);
  });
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
  while (await page.evaluate(() => scrollY) > 0) { // Firefox caps how far one turn goes
    await page.mouse.wheel(0, -3000);
    await page.waitForTimeout(100);
  }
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
  await page.waitForFunction(() => { // a smooth scroll may still be running
    const still = window.lastY === scrollY;
    window.lastY = scrollY;
    return still;
  }, null, { polling: 200 });

  // Clicking a word plays from there; a link and a selection don't.
  const target = await page.evaluate(() => {
    const p = [...document.querySelectorAll(".post-content > p")].find((e) => e.textContent.startsWith("There’s a catch"));
    p.scrollIntoView({ block: "center", behavior: "instant" });
    const range = document.createRange();
    const at = p.firstChild.data.indexOf("catch");
    range.setStart(p.firstChild, at);
    range.setEnd(p.firstChild, at + 5);
    const r = range.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  });
  const expected = words.find((w, i) => /^catch/.test(w[0]) && words[i - 1][0] === "a" && /^There/.test(words[i - 2][0]))[1];
  const paused = await time(page);
  await page.mouse.move(target.x, target.y);
  await page.mouse.down();
  await page.mouse.move(target.x + 150, target.y, { steps: 5 });
  await page.mouse.up();
  assert.ok((await page.evaluate(() => getSelection().toString())).length > 5, "the drag selected text");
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
