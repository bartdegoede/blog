// Search, follow the "listen from" link, and check that the player is there.
//   hugo server --port 1314
//   BASE_URL=http://localhost:1314 node tests/e2e/audio.e2e.mjs
import assert from "node:assert/strict";
import { chromium } from "playwright";

const BASE = (process.env.BASE_URL ?? "http://localhost:1314").replace(/\/$/, "");
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));

  await page.goto(`${BASE}/`);
  await page.focus("#searchInput");
  await page.fill("#searchInput", "pronunciation of jargon");
  const link = page.locator("#searchResults .audio-jump").first();
  await link.waitFor();
  const target = Number((await link.getAttribute("href")).split("#t=")[1]);
  assert.ok(target > 0);

  const position = () => page.evaluate(() => document.querySelector(".tts-audio").currentTime);
  const at = (t) => page.waitForFunction(
    (want) => Math.abs((document.querySelector(".tts-audio")?.currentTime ?? NaN) - want) < 0.05, t);

  const [button, card] = [await link.boundingBox(), await page.locator("#searchResults article").first().boundingBox()];
  assert.ok(button.height < 45 && button.width < card.width / 2, "the link is a small button, not the whole card");
  await link.click(); // a real click: fails if the card's full-size link covers it
  await page.waitForURL(/narrating-your-blog.*#t=/);
  await at(target);
  assert.equal(await page.evaluate(() => document.querySelector(".tts-audio").paused), true);
  assert.equal(await page.evaluate(() => document.activeElement.className), "tts-play");

  await page.evaluate(() => { location.hash = "#t=10"; });
  await at(10);
  await page.evaluate(() => { location.hash = "#dealing-with-jargon"; });
  await page.waitForTimeout(200);
  assert.equal(await position(), 10);
  await page.evaluate(() => { location.hash = "#t=99999"; });
  await page.waitForFunction(() => {
    const a = document.querySelector(".tts-audio");
    return Math.abs(a.currentTime - a.duration) < 0.5;
  });

  assert.deepEqual(errors, []);
  console.log(`ok: jumped to ${target}s`);
} finally {
  await browser.close();
}
