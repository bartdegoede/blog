import { parseTimeHash } from "./time.js";

/**
 * Cue the page's narration at the time in the URL (#t=222.4). It doesn't start
 * playing: browsers often block that after a page load.
 */
export function followTimeHash() {
  const player = document.querySelector(".tts-player"); // the first is the post's own
  if (!player) return;
  const audio = player.querySelector(".tts-audio");
  let wanted = null;

  function seek() {
    if (wanted === null || audio.readyState < HTMLMediaElement.HAVE_METADATA) return;
    audio.currentTime = Math.min(wanted, audio.duration);
    wanted = null;
  }

  function follow() {
    const time = parseTimeHash(location.hash);
    if (time === null) return;
    wanted = time;
    seek();
    player.scrollIntoView({ block: "center" });
    player.querySelector(".tts-play").focus({ preventScroll: true });
  }

  // iOS loads no metadata until play is pressed; the jump then happens here.
  audio.addEventListener("loadedmetadata", seek);
  window.addEventListener("hashchange", follow);
  follow();
}
