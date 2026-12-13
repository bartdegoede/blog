---
title: "Teaching my blog to listen to itself"
date: 2026-12-14T09:00:00-05:00
draft: true
slug: "search-blog-audio-word-timestamps"
categories: ["machine learning", "ai", "search", "text-to-speech"]
keywords: ["forced alignment", "speech recognition", "cohere transcribe", "kokoro", "text-to-speech", "word timestamps", "audio search", "semantic search", "hugo"]
description: "Search results on this blog can now jump to the right second of the narration, using forced alignment with the new Cohere Transcribe 2 Nano model on my laptop. It also turned out my narrator had been saying weird stuff for five months."
related:
  - narrating-your-blog-with-kokoro-a-local-opensource-model
  - use-google-cloud-text-to-speech-to-create-an-audio-version-of-your-blog-posts
---

{{<audio src="/audio/2026-12-14-teaching-my-blog-to-listen-to-itself.mp3" type="mp3">}}

Every post on this blog has [a narrated version](/narrating-your-blog-with-kokoro-a-local-opensource-model/), read by a small text-to-speech model that runs on my 2020 laptop (MacBook Air M1). Every post is also in [a search index](/semantic-search-in-your-browser/) that runs in your browser. Those two things didn't know about each other, which is kind of a waste. If search can find the paragraph you're looking for, and there's a recording of someone (something?) reading that paragraph, you should be able to press play right there.

So now you can. Search for something on [the homepage](/), and results come with a little play button that takes you to the second where that passage is read:

![Search results for "pronunciation of jargon", with a play button reading 3:42 under the first result](/img/2026-12-14-teaching-my-blog-to-listen-to-itself/search.png)

When I did some QA by clicking on a couple of those buttons to see if they worked, turns out it was happily reading out "hashtag" a lot.<!-- more -->

Before we get into it: I recently joined [Cohere](https://cohere.com), and the transcription model used in this post is [one we just released](https://cohere.com/blog/transcribe-2). This isn't a benchmark, I didn't do any comparisons with anything else; the idea is a fun, maybe slightly pointless thing to do with a speech model that happens to run on my laptop.

## Align, don't transcribe

The model is [Transcribe 2 Nano](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano), an open weight (Apache 2.0) speech recognition model with 450 million parameters. The plan is to transcribe the [audio generated with Kokoro](/narrating-your-blog-with-kokoro-a-local-opensource-model/), extract word timestamps, and index the result.

We don't really need a transcript, because we already have the text (I _wrote_ it, after all). What's new is _when_ each word is said. That's a different problem called [forced alignment](https://en.wikipedia.org/wiki/Speech_segmentation): you give the model the audio and the words, and it tells you where each of those words goes. It can't mishear anything, because it isn't guessing what was said.

Nano does both. Condensed, the alignment looks something like this:

```python
inputs = processor.apply_transcription_request("post.mp3", language="en")
encoded = model.model.encoder(
    inputs["input_features"],
    attention_mask=inputs["attention_mask"],
    output_hidden_states=True,  # the timing is read from layers 9 and 19, not the last one
)
logits = model.get_alignment_logits(
    encoded, inputs["input_features"], inputs["attention_mask"]
)
words = processor.align_word_timestamps(
    text, logits, inputs["attention_mask"],
    language="en", audio_chunk_index=inputs["audio_chunk_index"],
)
# {'text': 'Seven', 'timestamp': (0.31, 0.58)}, ...
```

On my M1 MacBook, doing this on a six minute post takes about nine seconds. All of this happens at build time, so your browser doesn't download a speech model; it gets a 3kb file with a start time for every passage in the search index.

## M L X

There's a catch: the words in the audio aren't _exactly_ the words on the page. Kokoro, the text-to-speech model, doesn't really know how to pronounce a lot of jargon, so there's [a lexicon](https://github.com/bartdegoede/blog/blob/main/scripts/tts_lexicon.yaml) that rewrites it first. `MLX` becomes "M L X", `int8` becomes "int eight". The aligner needs the version that was read out loud, but search needs the version I wrote.

So now the rendering script writes down both, as pairs, right next to the MP3. Align the spoken side, take the start of the first word and the end of the last one, and "M L X" turns back into `MLX`.

## Is it any good?

In the old days you'd need someone to listen to the audio and write down when every word starts. But this audio was _generated_. Kokoro reads a post in chunks of a few sentences, and I know exactly how long each of those chunks is, so I know when each one starts. Free answer key! [^free]

Across the 18 posts I had at time of writing (159 minutes of audio, 26,184 words) there are 471 of those starting points. The alignment is off by **27 milliseconds** in the average case, 95% are within 65 milliseconds, and the worst one is off by 113. That's way more precise than a play button needs to be. Do keep in mind that this is about the easiest audio imaginable: one voice, no background noise, no "uhm"s.

## It'll align anything

My plan for catching mistakes was pretty simple: if I edit a post and forget to render the audio again, some words won't be in the recording, the aligner will fail to place them, and I'll get an error.

Unfortunately, it doesn't work like that. I removed a few sentences from the text and it placed every remaining word, stretching one of them over almost twelve seconds. I pasted in a piece of a completely different post, and it found a spot for every one of those words too. No errors, no warnings. It only complained when I gave it the text of an entirely different post, and even then it managed to place the first 697 words.

In hindsight that's when I (re)learned what the _forced_ in forced alignment means. You tell it these words are in there, and it believes you (it doesn't really have a reason not to). So now the aligner only gets the text that was saved when the audio was rendered, never the post itself, and it checks itself against that answer key.

## Hash

With everything in place I was clicking through some search results to check them by ear. One of them jumps to a section in [the toolshed post](/toolshed-mcp-servers-for-claude-code-and-codex/) called "Secrets go in the keychain". There was something right before "secrets".

{{<audio src="/audio/2026-12-14-teaching-my-blog-to-listen-to-itself-hash.mp3" type="mp3">}}

"_Hash_ secrets go in the keychain."

In Markdown, that heading is `## Secrets go in the keychain`. I strip a lot of Markdown before narrating a post, but I apparently missed the `#`, and Kokoro dutifully read it out loud. There are a bunch of headings on this blog (137), and I've been publishing these recordings since July. It also read emoji by their full names, like "upside-down face" (🙃).

I'd love to say that I noticed this earlier. I guess we now know who listens to my blog. [^mom]

The aligner never said a word about it, of course. It was told that "Secrets" comes after "command.", so it filed the "hash" under "Secrets" and moved on. But this model can do the other thing too. So I had it transcribe the same recording, without telling it what was supposed to be in there:

> ...to the new command. Hash secrets go in the keychain.

Same model, same audio. One way it trusts me, the other way it just writes down what it hears.

## Proofreading/listening?

That was too useful to use once. After rendering a post I can now run

```bash
uv run --script scripts/align_audio.py --proofread assets/audio/some-post.mp3
```

This will transcribe the audio and lists everything that doesn't match what the narrator was supposed to say. The first run over the whole blog came up with 243 differences. Most of those are fine (I write "summarise", the model writes "summarize"), but there was some good stuff in there:

- "reindex" was pronounced "ray index". That one was brand new, from a batch of pronunciation fixes I'd just added.
- `GoReleaser`, the tool that builds toolshed, came out as "gorillaser" [^gorilla]
- In the Kokoro post I crossed out a word as a joke. The narrator read it anyway.
- It said the name of this website, `bart.degoe.de`, as "bart dot degoo dot D E". The whole point of that domain is that it spells my last name[^goede].

It's not an oracle, the model mishears things too. It turned "PITA" into "PETA", which is a very different complaint. But reading a short list and listening to a few seconds of audio beats listening to two and a half hours of myself, as read by a robot.

## Next

The search only uses the first word of every passage, but I have timings for all of them. A fun next step is to highlight the words in the post while they're being read, and to click on a word to start listening from there. Maybe next time.

The code is [on GitHub](https://github.com/bartdegoede/blog/tree/main/scripts), and the aligner is [a single script](https://github.com/bartdegoede/blog/blob/main/scripts/align_audio.py). If you have audio and you know what's being said in it, try it. And maybe listen to it once before you publish.

[^free]: Free is my favorite price.

[^mom]: Not even my mom 😔

[^gorilla]: Personally, I like the idea of a gorilla with a laser ngl

[^goede]: "De Goede", it's Dutch, and the g is a sound English doesn't have. The narrator now says something like "duh hoo-duh", which is as close as it gets with an American accent. This is always a hoot at Starbucks.
