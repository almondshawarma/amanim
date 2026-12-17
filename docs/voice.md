# Using your voice

You write the script inside the scene, record yourself reading it, and the scene renders again at your pace. The decay example goes through all of it.

You need uv, LaTeX and [FFmpeg](https://ffmpeg.org/), plus [Kairos](https://github.com/almondshawarma/kairos) to find when you said each word.

## 1. Write the lines where you'll say them

```python
self.line("It starts out busy, and then it thins out.")
self.play(Create(curve), run_time=self.room(2.0))
```

`self.line` starts a line of the script. `self.room(2.0)` is however much time that line has left, or 2 seconds if it's less than that. Before there's a recording, amanim guesses how long each line takes to say.

Anything physical should run on `self.clock()`. It always ticks at the same rate, so a charge doesn't speed up because you talked faster.

## 2. Render it once

```
uv run --extra sound python -m amanim.render examples/decay/decay.py Decay --themes neutral --quality ql --out renders/decay --kit renders/decay --prefix DEMO
```

This also writes your script to `renders/decay/decay-read.md`.

## 3. Record it

Read it however feels natural, and save it as `take.wav`. If you mess up a line, pause and say the whole line again, since it keeps the last full try. It keeps your pauses too, because you probably meant them.

## 4. Fit the scene to it

```
uv run --extra sound python -m amanim.retime examples/decay/decay.py Decay --voice take.wav --log renders/decay/neutral-ql.log --themes neutral --quality qh --out renders/decay --kit renders/decay --prefix DEMO
```

Add `--check` the first time. It skips the render and tells you if it couldn't find a line, or if there's a cough to listen to.

If you don't have Kairos, any list of words with times works. Save it beside the recording as `take.words.json`, like `[{"text": "Here", "start": 0.41, "end": 0.63}, ...]`.

## What you get

| File | What it's for |
|---|---|
| `decay-preview.mp4` | Watch this first. It has your voice, the sound and the captions |
| `decay-voice-captions.srt` | Captions, spelled the way your script is |
| `decay-mix.wav` | Your voice, the effects and the music together |
| `decay-timeline.fcpxml` | The whole edit for DaVinci Resolve (File > Import > Timeline) |

## What the messages mean

| It says | What to do |
|---|---|
| `RETAKE` | Usually nothing. You said a line twice, and it kept the last one |
| `NOT HEARD` or `EXTRA` | Some words are missing, or aren't in the script. Listen there |
| `PAUSE` | There's a pause over 2 seconds. Leave it if you meant it, or add `--longest-pause 1` |
| `NOISE` | There's a cough or a page turning in a pause |
| `CHECK CUT` | It cut somewhere that wasn't quiet. Make sure no word got clipped |
| `... past the voice` | The picture needed longer than the line did. Shorten that animation if it bothers you |

## Rendering somewhere else

If another computer does the rendering, run step 4 with `--check` first, and it writes `decay-lines.json`. Render there with `AMANIM_VOICE` set to that file, copy the output back, and run step 4 again with `--rendered` instead of `--check`.
