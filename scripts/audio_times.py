"""When each search chunk is read aloud, for the homepage's "listen from" links."""

import hashlib
import json
from pathlib import Path

from publishable import front_matter
from tts.extract import to_narration
from tts.timings import locate, sha256, sidecar


def chunk_times(chunks, posts, audio_dir) -> tuple[list[float | None], list[str]]:
    """(start seconds or None per chunk, problems worth printing)."""
    times: list[float | None] = [None] * len(chunks)
    problems = []
    for post in posts:
        mp3 = Path(audio_dir) / f"{post.stem}.mp3"
        if not mp3.exists():
            continue
        timings_path = sidecar(mp3, "words")
        if not timings_path.exists():
            problems.append(f"{post.stem}: no word timings")
            continue
        timings = json.loads(timings_path.read_text())
        if timings["audio_sha256"] != sha256(mp3):
            problems.append(f"{post.stem}: timings are for a different MP3")
            continue
        slug = front_matter(post)["slug"]
        rows = [i for i, c in enumerate(chunks) if c["post"] == slug]
        # The narration's own clean-up, so footnote markers don't break the match.
        passages = [to_narration(chunks[i]["snippet"]) for i in rows]
        for row, start in zip(rows, locate(timings["words"], passages), strict=True):
            times[row] = start
    return times, problems


def add_to_index(outdir, manifest, times) -> None:
    """Write audio.<hash>.json and list it in the manifest."""
    outdir = Path(outdir)
    body = json.dumps(times, separators=(",", ":")) + "\n"
    name = f"audio.{hashlib.sha256(body.encode()).hexdigest()[:12]}.json"
    (outdir / name).write_text(body)
    manifest["files"]["audio"] = name
    (outdir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
