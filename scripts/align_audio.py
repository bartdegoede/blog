# /// script
# requires-python = ">=3.12"
# dependencies = ["transformers[torch,audio]>=5.27.0", "accelerate", "click", "num2words"]
# ///
"""Time every word of the blog's narration with Cohere Transcribe 2 Nano.

    uv run --script scripts/align_audio.py assets/audio/foo.mp3
    uv run --script scripts/align_audio.py --all
    uv run --script scripts/align_audio.py --proofread --all

Forced alignment: the model gets the audio *and* the text, and says when each word
is spoken. The text comes from foo.narration.json, saved when the MP3 was rendered,
never from the Markdown: given text that was edited since, the model still times
every word and reports no problem.

--proofread does the opposite: the model writes down what it hears, without seeing the
text, and the differences are listed. That catches words the narrator adds or garbles.

Standalone script because it needs PyTorch and nothing else here does.
"""

import json
from pathlib import Path

import click
import torch
from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

from tts.proofread import differences
from tts.timings import BadAlignment, check_error, merge, sha256, sidecar, voiced, write_json

AUDIO_DIR = Path("assets/audio")
MODEL = "CohereLabs/cohere-transcribe-2.0-nano"
REVISION = "bb5db01cc62986c11ea68c7e141ca95a262cc35b"


class Aligner:
    def __init__(self):
        mps = torch.backends.mps.is_available()
        self.device = "mps" if mps else "cpu"
        self.processor = AutoProcessor.from_pretrained(MODEL, revision=REVISION)
        self.model = (
            AutoModelForSpeechSeq2Seq.from_pretrained(
                MODEL, revision=REVISION, dtype=torch.float16 if mps else torch.float32
            )
            .to(self.device)
            .eval()
        )

    def _inputs(self, mp3, **options):
        inputs = self.processor.apply_transcription_request(str(mp3), language="en", **options)
        return inputs.to(self.device, dtype=self.model.dtype)

    def transcribe(self, mp3) -> str:
        inputs = self._inputs(mp3, transcript_mode="verbatim")
        with torch.inference_mode():
            output = self.model.generate(**inputs)
        return self.processor.decode(
            output, skip_special_tokens=True, audio_chunk_index=inputs["audio_chunk_index"]
        )[0]

    def __call__(self, mp3, text):
        """[(word, start, end), ...] for a known transcript."""
        inputs = self._inputs(mp3)
        features, mask = inputs["input_features"], inputs["attention_mask"]
        with torch.inference_mode():
            encoded = self.model.model.encoder(
                features, attention_mask=mask, output_hidden_states=True
            )
            logits = self.model.get_alignment_logits(encoded, features, mask)
        result = self.processor.align_word_timestamps(
            text, logits, mask, language="en", audio_chunk_index=inputs["audio_chunk_index"]
        )
        if result.get("unaligned_words"):
            raise BadAlignment(result.get("alignment_error") or "some words were not aligned")
        return [(w["text"], *(round(float(t), 2) for t in w["timestamp"])) for w in result["chunks"]]


def narration_record(mp3) -> dict:
    record_path = sidecar(mp3, "narration")
    if not record_path.exists():
        raise BadAlignment("no narration record; re-render with scripts/text_to_speech.py")
    record = json.loads(record_path.read_text())
    if record["audio_sha256"] != sha256(mp3):
        raise BadAlignment("the narration record is for a different MP3; re-render")
    return record


def align(mp3, aligner) -> str:
    record = narration_record(mp3)
    text = " ".join(w for _, spoken in record["words"] for w in voiced(spoken))
    aligned = aligner(mp3, text)
    words = merge(record["words"], aligned)
    median, worst = check_error(record["chunk_starts"], aligned)
    write_json(
        sidecar(mp3, "words"),
        {"audio_sha256": record["audio_sha256"], "model": f"{MODEL}@{REVISION}", "words": words},
    )
    return (
        f"{len(aligned)} words, {len(record['chunk_starts'])} chunk starts: "
        f"median {median * 1000:.0f} ms, worst {worst * 1000:.0f} ms"
    )


def proofread(mp3, aligner) -> str:
    record = narration_record(mp3)
    words = record["words"]
    timings = json.loads(sidecar(mp3, "words").read_text())["words"]
    lines = []
    for at, post, heard in differences(words, aligner.transcribe(mp3)):
        start = next((t[1] for t in timings[at:] if t[1] is not None), 0)
        context = " ".join(w for w, _ in words[max(0, at - 4) : at + 4])
        lines.append(
            f"  {int(start // 60)}:{int(start % 60):02d}  "
            f"{post or '(nothing)'} -> {heard or '(nothing)'}   [{context}]"
        )
    return "\n".join([f"{len(lines)} differences", *lines])


@click.command()
@click.argument("mp3", required=False, type=click.Path(exists=True, path_type=Path))
@click.option("--all", "all_posts", is_flag=True, help="Every MP3 with a narration record.")
@click.option("--proofread", "proofreading", is_flag=True, help="List where the audio differs from the text.")
def main(mp3, all_posts, proofreading):
    if bool(mp3) == all_posts:
        raise click.UsageError("Provide an MP3 or use --all.")
    mp3s = [mp3] if mp3 else [
        p for p in sorted(AUDIO_DIR.glob("*.mp3")) if sidecar(p, "narration").exists()
    ]
    aligner, failed = Aligner(), 0
    for path in mp3s:
        try:
            click.echo(f"{path.stem}: {(proofread if proofreading else align)(path, aligner)}")
        except BadAlignment as exc:
            failed += 1
            click.echo(f"{path.stem}: FAILED, {exc}", err=True)
        if aligner.device == "mps":
            torch.mps.empty_cache()
    if failed:
        raise SystemExit(f"{failed} of {len(mp3s)} failed")


if __name__ == "__main__":
    main()
