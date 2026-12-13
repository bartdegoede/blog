import json

from audio_times import add_to_index, chunk_times
from tts.timings import sha256, sidecar, write_json

POST = '---\nslug: "hello"\n---\n\nOne two three. Four five six.[^n]\n\n[^n]: A note.\n'


def _site(tmp_path, stale=False):
    posts, audio = tmp_path / "post", tmp_path / "audio"
    posts.mkdir()
    audio.mkdir()
    (posts / "2020-hello.md").write_text(POST)
    mp3 = audio / "2020-hello.mp3"
    mp3.write_bytes(b"sound")
    words = [[w, i + 0.25, i + 0.9] for i, w in enumerate("One two three. Four five six.".split())]
    write_json(
        sidecar(mp3, "words"),
        {"audio_sha256": "old" if stale else sha256(mp3), "model": "m", "words": words},
    )
    return posts, audio


CHUNKS = [
    {"post": "hello", "snippet": "One two three."},
    {"post": "hello", "snippet": "Four five six.[^n]"},
    {"post": "hello", "snippet": "[^n]: A note."},
    {"post": "silent", "snippet": "One two three."},
]


def test_times_per_chunk(tmp_path):
    posts, audio = _site(tmp_path)
    times, problems = chunk_times(CHUNKS, sorted(posts.glob("*.md")), audio)
    assert times == [0.25, 3.25, None, None]
    assert problems == []


def test_stale_timings_are_dropped_and_reported(tmp_path):
    posts, audio = _site(tmp_path, stale=True)
    times, problems = chunk_times(CHUNKS, sorted(posts.glob("*.md")), audio)
    assert times == [None] * 4
    assert problems == ["2020-hello: timings are for a different MP3"]


def test_missing_timings_are_reported(tmp_path):
    posts, audio = _site(tmp_path)
    sidecar(audio / "2020-hello.mp3", "words").unlink()
    times, problems = chunk_times(CHUNKS, sorted(posts.glob("*.md")), audio)
    assert times == [None] * 4
    assert problems == ["2020-hello: no word timings"]


def test_add_to_index_lists_a_hashed_file(tmp_path):
    manifest = {"files": {"docs": "docs.bin"}}
    add_to_index(tmp_path, manifest, [0.25, None])
    name = manifest["files"]["audio"]
    assert name.startswith("audio.") and name.endswith(".json")
    assert json.loads((tmp_path / name).read_text()) == [0.25, None]
    assert json.loads((tmp_path / "manifest.json").read_text()) == manifest
