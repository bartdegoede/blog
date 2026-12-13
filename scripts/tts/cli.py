"""Command line for local Kokoro narration.

    uv run python scripts/text_to_speech.py content/post/foo.md   # one post
    uv run python scripts/text_to_speech.py --all                 # whole catalogue
    uv run python scripts/text_to_speech.py --check content/post/foo.md  # unknown words, no render

Batch mode backs up existing audio first (copy, never move/delete) and shows a
tqdm progress bar. Output MP3s are named by the markdown file stem, matching the
existing assets/audio convention.
"""

import logging
from pathlib import Path
import shutil

import click
from tqdm import tqdm

from tts.chunk import sentence_chunks
from tts.extract import to_narration
from tts.lexicon import apply_lexicon, apply_pronunciation_rules, load_lexicon
from tts.peaks import write_peaks
from tts.spoken import chunk_starts, spoken_words
from tts.stitch import stitch_to_mp3
from tts.timings import sha256, sidecar, write_json

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

AUDIO_DIR = Path("assets/audio")
POSTS_DIR = Path("content/post")
BACKUP_DIR = Path("backups/audio-google-2026-07")
LEXICON_PATH = Path(__file__).resolve().parent.parent / "tts_lexicon.yaml"
SAMPLE_RATE = 24000


def narration_chunks(md_path, lexicon):
    """Exactly the text chunks Kokoro will read for a post (shared by render and --check)."""
    prose = apply_lexicon(to_narration(Path(md_path).read_text()), lexicon)
    return sentence_chunks(apply_pronunciation_rules(prose))


def render_post(md_path, voice, speed, lexicon, synth_fn, audio_dir=AUDIO_DIR):
    """Render one markdown post to MP3. Returns the output path, or None if the
    post has no narratable prose."""
    md_path = Path(md_path)
    chunks = narration_chunks(md_path, lexicon)
    if not chunks:
        return None
    segments = [synth_fn(c, voice=voice, speed=speed) for c in chunks]
    out = Path(audio_dir) / (md_path.stem + ".mp3")
    stitch_to_mp3(segments, out, sample_rate=SAMPLE_RATE)
    write_peaks(out)
    # What was read, and when each chunk really starts. scripts/align_audio.py
    # needs the exact text: given the wrong one it still times every word.
    write_json(
        sidecar(out, "narration"),
        {
            "audio_sha256": sha256(out),
            "words": spoken_words(to_narration(md_path.read_text()), lexicon),
            "chunk_starts": chunk_starts(chunks, segments, SAMPLE_RATE),
        },
    )
    return out


def backup_existing_audio(audio_dir=AUDIO_DIR, backup_dir=BACKUP_DIR):
    """Copy every existing mp3/ogg into the backup dir. Never overwrites an
    existing backup, so re-runs are safe and preserve the first snapshot."""
    audio_dir = Path(audio_dir)
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    for f in sorted(audio_dir.glob("*.mp3")) + sorted(audio_dir.glob("*.ogg")):
        dest = backup_dir / f.name
        if not dest.exists():
            shutil.copy2(f, dest)


@click.command()
@click.argument("filename", required=False, type=click.Path(exists=True, path_type=Path))
@click.option("--all", "all_posts", is_flag=True, help="Re-render every post in content/post.")
@click.option("--peaks", "peaks_only", is_flag=True, help="(Re)generate waveform peaks for every MP3 in assets/audio, without synthesizing.")
@click.option("--check", "check_only", is_flag=True, help="List words Kokoro can't pronounce (after the lexicon) without rendering; exits 1 if any.")
@click.option("--voice", default="af_heart", show_default=True, help="Kokoro voice preset.")
@click.option("--speed", default=1.0, show_default=True, type=float)
def main(filename, all_posts, peaks_only, check_only, voice, speed):
    if peaks_only:
        mp3s = sorted(AUDIO_DIR.glob("*.mp3"))
        for mp3 in tqdm(mp3s, desc="Peaks", unit="file"):
            write_peaks(mp3)
        click.echo(f"wrote peaks for {len(mp3s)} files")
        return

    if check_only:
        from tts.check import make_g2p, unknown_words

        if not filename and not all_posts:
            raise click.UsageError("Provide a FILENAME or use --all with --check.")
        lexicon = load_lexicon(LEXICON_PATH)
        g2p = make_g2p()
        posts = sorted(POSTS_DIR.glob("*.md")) if all_posts else [Path(filename)]
        found = False
        for post in posts:
            words = unknown_words(narration_chunks(post, lexicon), g2p)
            if words:
                found = True
                click.echo(f"{post.name}: {', '.join(words)}")
        if found:
            raise SystemExit("add these to scripts/tts_lexicon.yaml (plain spellings, or [word](/phonemes/))")
        click.echo("no unknown words")
        return

    from tts.synth import preload, synth as synth_fn

    lexicon = load_lexicon(LEXICON_PATH)

    if all_posts:
        try:
            preload()  # fail once, up front, not once per post
        except Exception as exc:
            raise click.ClickException(f"could not load the Kokoro model: {exc}")
        backup_existing_audio(AUDIO_DIR, BACKUP_DIR)
        posts = sorted(POSTS_DIR.glob("*.md"))
        rendered = skipped = failed = 0
        for post in tqdm(posts, desc="Narrating posts", unit="post"):
            try:
                out = render_post(post, voice, speed, lexicon, synth_fn, audio_dir=AUDIO_DIR)
                if out:
                    rendered += 1
                else:
                    skipped += 1
            except Exception as exc:  # keep going; one bad post must not abort
                failed += 1
                logging.error("failed %s: %s", post.name, exc)
        click.echo(f"rendered {rendered}, skipped {skipped}, failed {failed}")
        return

    if filename is None:
        raise click.UsageError("Provide a FILENAME or use --all.")
    out = render_post(filename, voice, speed, lexicon, synth_fn, audio_dir=AUDIO_DIR)
    click.echo(f"wrote {out}" if out else "nothing to render (empty prose)")
