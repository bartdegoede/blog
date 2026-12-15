---
title: "Reading along with the robot"
date: 2026-12-14T17:00:00-05:00
draft: true
slug: "highlight-words-while-audio-plays"
categories: ["javascript", "css", "text-to-speech"]
keywords: ["css custom highlight api", "read along", "karaoke", "word timestamps", "forced alignment", "text-to-speech", "accessibility", "hugo"]
description: "Posts on this blog now highlight the words while the narrator reads them, and you can click a word to start listening there. It uses the CSS Custom Highlight API, so it doesn't add a single element to the text."
related: []
---

[In the last post](/search-blog-audio-word-timestamps/) I had a speech model work out word timestamps on the text-to-speech outputs for each post, and then used that for a play button in the search results. That only needs the first word of every passage, so the other 26,000ish timestamps sat there mostly ignored.

If you press play on this post you'll see what the rest are for. The sentence that's being read lights up, and so does the exact word. The page scrolls along, and if you click on a word, the narrator continues from there.<!-- more -->

If that drives you up the wall there's a "Read along" button in the player that turns it off, and it'll stay off.

(Same disclaimer as last time: I work at [Cohere](https://cohere.com), and the timestamps come from [a model we made](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano). There's no machine learning in this post though, all of that was already done.)

## Words are short

The obvious version of this is karaoke: highlight the word that's being said. But the median word on this blog takes 0.27 seconds to say, and one in ten is gone in less than 0.09 seconds. That's very jerky and not great product UX.

Sentences are a lot calmer, with a median of 4.2 seconds needed to read aloud. So the sentence gets a soft background that tells you where you are, and the word gets a brighter one on top that tells you how far along it is.

It also means you can't use [the `timeupdate` event](https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/timeupdate_event) that audio players normally use to move their progress bar. That one fires about four times a second, which is slower than the narrator is talking. So while the audio is playing, the page checks the time on every frame instead, and only does something if the word has changed.

## Finding the words

I have [a list of words with timestamps](https://github.com/bartdegoede/blog/blob/main/assets/audio/2026-12-13-teaching-my-blog-to-listen-to-itself.words.json), and I have a page with words on it. Those should be the same words, because the narration was made from the post.

Mostly. The narrator skips code blocks and footnotes, and says a few things that aren't really there, like the "1." in front of a list item (your browser makes those up, they're not in the text). So the script walks through both lists at the same time. If two words are the same, great, next. If they're not, it looks for the closest spot where three words in a row agree again, and continues from there. It only ever moves forward, so using the same phrase twice doesn't send you back to the top of the page.

My first attempt at measuring this found somewhere between 91% and 97% of the words, depending on the post. The ones that were missing looked like this:

```
"them. Because"
"Pages. In"
"configurable. There"
```

That's the last word of a paragraph and the first word of the next one. Hugo minifies the HTML, so there's no whitespace between `</p>` and `<p>`, and if you just take the text you get `them.Because`, which is not a word. With that fixed it finds 26,625 of 26,663 words over 19 posts. What's left is mostly list numbers, and [one formula](/building-a-semantic-search-engine-in-250-lines-of-python/) that MathJax has turned into something else by the time you press play.

## No spans

The way I'd have done this a few years ago is to wrap every word in a `<span>`, and move a class around. That's almost 2,900 extra elements for my longest post, in between the links and the bold bits, for something most people won't use.

Turns out browsers have a thing for this now, the [CSS Custom Highlight API](https://developer.mozilla.org/en-US/docs/Web/API/CSS_Custom_Highlight_API). You point at a piece of text, give it a name, and style that name in CSS:

```javascript
const range = new Range();
range.setStart(textNode, 12);
range.setEnd(textNode, 20);

CSS.highlights.set("tts-word", new Highlight(range));
```

```css
::highlight(tts-word) {
  background-color: #ffd54a;
}
```

That's it. It's the same kind of thing as selecting text with your mouse: the page doesn't change, it just gets painted differently. A range can start in the middle of a link and end in the paragraph around it, and nobody has to care. If your browser doesn't support it, you get the player you had yesterday.

## Don't grab the wheel

Scrolling along is nice until you want to look at something else and the page keeps dragging you back. So as soon as you scroll, it lets go. When the narrator gets to a sentence that's comfortably on your screen, it picks up again.

Clicking has a similar problem, because people click on text for all kinds of reasons [^select]. Links still work like links, selecting text doesn't make the narrator jump, and none of it does anything until you've pressed play once.

## The other recordings

There was one more surprise. A bunch of older posts have a second audio file, an `.ogg`, for browsers that can't play MP3s. When I [switched narrators](/narrating-your-blog-with-kokoro-a-local-opensource-model/) I replaced all the MP3s, and forgot about those. So the [post about Lunr](/searching-your-hugo-site-with-lunr/) has an MP3 that's almost seven minutes long, and a fallback that's over fourteen. Same post, different robot, and all of the timestamps would be wrong.

I learned last time that [timings for the wrong audio look perfectly fine](/search-blog-audio-word-timestamps/#itll-align-anything), so this time I check. The timestamps come with a hash of the recording they were made from, and that same hash is already in the URL of the MP3 (that's how I make sure you don't get an old version from your cache). If the two don't match, no highlights.

## Try it

You already have, if you pressed play. The code is on GitHub: [one file](https://github.com/bartdegoede/blog/blob/main/assets/js/audio/align.js) that matches the words, and [one](https://github.com/bartdegoede/blog/blob/main/assets/js/audio/readalong.js) that does everything on the page. If you have word timestamps for something, that's most of what you need.

[^select]: I select text while I'm reading, for no reason whatsoever.
