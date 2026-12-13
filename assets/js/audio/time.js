/** Times in the narration player: how they're shown, and how links carry them. */

export function formatTime(seconds) {
  const s = Math.floor(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Rounded down, so a link never starts after the first word. */
export function timeHash(seconds) {
  return `#t=${Math.floor(seconds * 10) / 10}`;
}

/** @returns {number|null} null for any other fragment, such as a heading's */
export function parseTimeHash(hash) {
  const m = /^#t=(\d{1,6}(?:\.\d+)?)$/.exec(hash);
  return m ? Number(m[1]) : null;
}
