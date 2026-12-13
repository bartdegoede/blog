import { test } from "node:test";
import assert from "node:assert/strict";
import { formatTime, parseTimeHash, timeHash } from "../../assets/js/audio/time.js";

test("formatTime", () => {
  assert.equal(formatTime(0), "0:00");
  assert.equal(formatTime(222.9), "3:42");
  assert.equal(formatTime(3605), "60:05");
});

test("a link's time survives the round trip and never starts late", () => {
  assert.equal(timeHash(222.49), "#t=222.4");
  assert.equal(parseTimeHash(timeHash(222.49)), 222.4);
  assert.equal(parseTimeHash("#t=0"), 0);
});

test("anything else is ignored", () => {
  for (const h of ["", "#", "#t=", "#t=abc", "#t=-5", "#t=1e9", "#t=5x", "#dealing-with-jargon"]) {
    assert.equal(parseTimeHash(h), null, h);
  }
});
