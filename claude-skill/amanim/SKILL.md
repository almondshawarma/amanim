---
name: amanim
description: Make a Manim video with the amanim library in any brand (light or dark, your own or an organisation's) - a scene that checks its own layout, stills and motion, picks its colours from a brand file by name, re-times itself to a recorded voice, makes its own sound effects and music, and ends with a captioned preview and a DaVinci Resolve kit. Use whenever someone wants an animation, explainer or course video, or a Manim scene built with amanim - "animate this problem", "render it in the dark theme", "set up a brand for X", "is this palette colour-blind safe", "make the Resolve kit", "write the voiceover script", "I recorded it, now what", "fit the animation to my voice", "add sound" - and when they ask how a Manim scene should move or look.
---

# amanim

amanim is a Manim technique library: computed physics (fields, orbits, scattering, circuits), the look (glow,
post-processing), the scene machinery that checks every render, and the brand system. Repo:
github.com/almondshawarma/amanim; below, `<amanim>` is wherever you cloned it. Read its `docs/modules.md` for the module list,
and `TASTE.md` for *why* things look and move the way they do (dissected findings, cited).

**Technique is public, tokens are private.** amanim never holds a brand's colours; a project's `brand_<name>.py`
does. Never hard-code a colour in a scene: ask the brand (`BRAND.color("flow")`).

## From an idea to a finished video

| Step | What you do | What you have after |
|---|---|---|
| 1. Idea | One sentence: "After this, someone can ___" | The thing every beat is judged against |
| 2. Script | One `self.line("...")` per sentence someone will say, in spoken words | The scene's skeleton; the silence and the pace come from it |
| 3. Picture | Fill each line with a move (below), look at stills, then at motion | A draft at `-ql` with estimated timing |
| 4. Sound | `self.rain`, `self.sound`, `self.music` on the events already there | Effects that are data, music that stays under the voice |
| 5. Kit | `python -m amanim.render ... --kit` | `<slug>-read.md`, the script laid out for reading aloud |
| 6. Record | One take, any pace. A slip: pause, say the whole line again | `take.wav` |
| 7. Follow the voice | `python -m amanim.retime ...` | The scene at the speaker's pace, captioned, mixed: `<slug>-preview.mp4` |
| 8. Edit, review | Open `<slug>-timeline.fcpxml` in Resolve, or publish the preview as it is | The video |

Steps 1 and 2 decide whether it's any good, so don't start at 3. **What makes one worth watching** (TASTE.md has the
evidence): ask before you tell (a question, or a prediction the viewer makes, §23); one apparatus carried all the way
through (§21) and one knob turned slowly with every view linked to it (§6, §22); real numbers, so the surprise is
nature's; something always alive (§2); the physics heard as well as seen (`rain`). Cut a beat that does none of these.

`examples/decay/decay.py` in the repo does all eight steps in about 130 lines. Read it before a first scene.

## The shape of every scene

```python
from manim import *
from amanim import coulomb_field, field_lines, fader          # computed things
from amanim.brands import use_brand
from amanim.scene import CheckedScene                          # or CheckedScene3D, CheckedZoomScene

BRAND = use_brand()                  # AMANIM_BRAND=dark picks brand_dark.py beside the scene
CLIP = {"title": "Dealing with dq: a ring of charge", "credits": ["University Physics, 15th ed., ch. 21"]}

class RingField(CheckedScene):
    look = BRAND.look(log_prefix="VID")      # colours, sizes, TeX template, the prefix on every report line

    def construct(self):
        self.line("Take a ring of charge.")  # a spoken line; everything until the next one fills it
        ring = Circle(radius=2, color=BRAND.color("muted"))
        self.play(Create(ring), run_time=self.room(1.6))     # as long as the line takes, 1.6 s at the least
        self.next_section("one piece")       # a still, a chapter, a marker, and a layout check
        ...
```

Switching brand is the environment variable or the one `use_brand("…")` line, nothing else. A name you ask for must
exist (a typo raises); `neutral` is amanim's own look and needs no file, and a missing unnamed `brand.py` falls back to it. Render every theme the project
has (light and dark, say) before calling it done; a colour that reads on one canvas can vanish on the other. If a
theme's brand file isn't there, say so instead of skipping it silently.

```powershell
$env:AMANIM_BRAND = "light"; uv run --with manim==0.21.0 --with-editable <amanim> python -m manim render -ql --save_sections --media_dir media scene.py RingField 2>&1 | Tee-Object render.log
```

```bash
AMANIM_BRAND=light uv run --with manim==0.21.0 --with-editable <amanim> \
  python -m manim render -ql --save_sections --media_dir media scene.py RingField 2>&1 | tee render.log
```

Use `--with-editable` (plain `--with <path>` installs a cached copy and misses new code). `-ql` (480p15) while
iterating, `-qh` (1080p60) for the edit. The video lands in `media/videos/<scene file stem>/<480p15|1080p60>/`,
each section in its `sections/` folder. Never run two renders at once against the same `--media_dir`, and avoid
parallel LaTeX renders at all on Windows: MiKTeX can fail mid-package.

Each section's still (its last frame):

```bash
for f in media/videos/scene/480p15/sections/*.mp4; do ffmpeg -v error -y -sseof -0.05 -i "$f" -update 1 -frames:v 1 "${f%.mp4}.png"; done
```

## Read every report line, then look

A render prints `<PREFIX>-LAYOUT` and `<PREFIX>-MOTION` lines. **Done means zero of them**, in every theme.

| Line | Means | Fix |
|---|---|---|
| `off the frame` | text past the safe margin | move it in, or `place()` it |
| `text overlaps text` / `a kept-clear shape` | collision, as drawn | `place(text, at, toward=, avoid=)`; `keep_clear(shape)` |
| `below the SMALL floor` | text drawn under ~32 px at 720p (zoom counts) | bigger, or less text |
| `the still is nearly empty` / `ends on a fade-out` | the section's last frame is bad | `clean()` at the **start** of the next section |
| `the camera is still turning` / `move back to where it began` | 3D still is a blur or misses the view | stop ambient rotation before the section ends |
| `MOTION … froze a … that was moving` | FadeIn/FadeOut paused a live mobject's updaters | fade it through a tracker: `fader`, or `bring_in` |

**The checker reads text, not shapes.** It can't see a circuit hanging off the frame, a hold where nothing moves, or a last third with
nothing left to happen (a first-time reader of this page got 0 lines with all three). So pull stills (each section's last frame) **and** watch the motion: the frames at
25/50/75% of each move, or the video itself. A run of good stills can hide a jerk, a dead hold, or a move that
eases when it should glide.

## The calls you'll use

| Call | What it does |
|---|---|
| `self.tex(*parts, size=, color=)`, `self.words(text, ...)`, `self.backed(m)` | math / words in the brand's face and ink; `backed` puts a ground-coloured plate behind |
| `self.place(text_or_mob, at, toward=None, avoid=(), plate=False, size=look.small)` | a label at the first clear spot around `at`; **returns it unshown**: `self.play(FadeIn(lab))` |
| `self.note(text)` | the one caption line at the bottom (silent videos only; voiced ones use `say`) |
| `self.keep_clear(*shapes)` | text may not cross these (checked) |
| `self.clean(*keep)` | fade out everything else; call at the **start** of a section |
| `self.bring_in(build, anim=FadeIn, **play_kw)` | animate a snapshot of `always_redraw(build)`, then swap the live one in |
| `c = self.clock()` | tracker whose value is the drawn frame's time; drive physics from `c.get_value()` |
| `self.line(text)` | a spoken line. Waits out the one before, then lasts as long as it takes to say: an estimate until there's a recording, the speaker's own time after |
| `self.room(at_least)`, `self.beats((anims, secs), ...)`, `self.finish_line()` | fill the line: one move as long as it, several spread over it, or hold till it's said (then any `wait` after is yours) |
| `self.sound(name, db=, at=, pan=)`, `self.rain(times, db=, pitches=)`, `self.music(spec, db=)` | an effect, one small sound per event of the physics, the music (see Sound) |
| `self.say(text)`, `self.mark(label)`, `self.cue(label, kind=, strength=)`, `self.tone(name, fn)` | a spoken line without the waiting, editor marker, sound moment, computed pitch (all into the kit; nothing on screen) |
| `self.next_section(name)` | still + chapter + marker + layout check |
| `fader(mob, gain)`, `pulse(mob, clock, rate=, depth=, gain=)` | `mob.add_updater(...)`: fade or breathe a live mobject through a tracker, never FadeIn. `pulse` reads the opacity when it's made, so add it once the mobject is fully shown |
| `plot_axes((0, 8), (0, 5), x_length=, labels=("t", "V"))` from `amanim` | axes without the clutter; plot on them with `.plot(f)` and `.c2p(x, y)` |
| `vector_field_arrows(charges=[((x, y), q)], color=, center=, spacing=)`, `field_lines(...)`, `coulomb_field(...)` | computed fields; arrows come ordered from the grid's centre, so for a wavefront from an off-centre charge, sort by distance from the charge yourself |
| `lorentz_path(q_over_m, E=, B=, r0=, v0=)`, `amanim.magnetostatics.biot_savart(...)` | real trajectories (Boris) and real B fields |
| `settle`, `smooth`, `BRAND.magnitude(t)`, `BRAND.color(role)` | easing; colour by value; colour by role |

Read `amanim/scene.py`'s docstrings for the rest; it's written to be read.

## Motion (the part stills hide)

- **Ease what you present, integrate what's physical.** A transform, a reveal, a camera move eases
  (`smooth`, or `settle` for an arrival: fast out, long settle). A particle, a field line, a phase follows its
  equation of motion on `self.clock()`, often linear in time. Never put `smooth` on physics.
- **One clock.** Drive everything that moves physically from `c = self.clock()` (the drawn frame's own time).
  A `dt` counter repeats a frame at every play and drifts.
- **Entrances never stop the world.** Anything with an updater comes in through a tracker (`fader`) or
  `bring_in`; a plain FadeIn freezes it, then it snaps (the checker reports it).
- **An updater runs only on a mobject the scene holds.** After `LaggedStart(*(FadeIn(a) for a in group))` the scene
  holds each member, not `group`, so an updater on `group` never runs and nothing reports it. `self.add(group)` first.
- **Three tempos, by job** (measured on a set of published explainer clips; TASTE.md §31): a move that only restates (shrink a
  formula to its corner, recolour, slide aside) lands in **0.8–1.5 s**; a transform that *is* the explanation runs
  **1.5–3 s**; a parameter sweep where the understanding happens (Faraday's 6 s twist, Helmholtz's spacing) runs
  **3–7 s** with eased ends, every linked view driven by one tracker.
- **`settle` starts at full speed.** From rest it lurches (Laplace's tilt) and looks done at half its run time, so
  keep it ≤ 1.5 s, and for an arrival from rest use `smooth` or give it a short ease-in.
- **Always alive, hold the subject.** No hold over 3 s where almost nothing changes. Ambient motion only counts if
  it's visible: at least ~1% of the frame moving, or a ~20% brightness swing. Something at 12% opacity behind a
  panel doesn't count (Faraday's 5.8 s text card). In a voiced video the ambient motion is calm (slow drifts, not
  shimmer) so it doesn't compete with the voice.
- **No frame is ever empty, no shot change is a cut to black.** Overlap every transition 0.3–0.5 s:
  `LaggedStart(FadeOut(old), build(new), lag_ratio=0.35)`. A formula that's still needed shrinks to a corner box
  instead of leaving.
- **Never `ReplacementTransform` between different shapes** (sticks to a curve, N dots to one line): Manim pairs
  points and sprays lines across the frame for a frame (Fourier 3.7 s, the worst frame in the set). Morph through a
  tracker inside `always_redraw`, or `FadeTransform`.
- **Discrete steps** (partial sums, N pieces → 2N) either morph over 0.2–0.3 s or land as deliberate beats ≥ 0.8 s
  apart. Faster hard switches read as stutter.
- **The hero spans ≥ 30% of the frame width** while its key event happens (Compton's absorption was 9%: 35 px on a
  phone). **Readouts and labels take their final place before they fade in.**
- **Equations build term by term with the voice**, never a wall that sits there: `MathTex` parts, one
  `Write`/`TransformMatchingTex` per spoken idea. An equation students copy holds 5–8 s, with the picture alive
  beside it.
- **The camera move is the explanation** in 3D, and it overlaps the reveal it explains (heights rise *while* the
  grid tilts, not after). Holds keep a slow orbit (≤ 2°/s). Compute views with `amanim.threed`, never guess angles.
- **Voiced videos don't burn in sentences.** `note()` captions duplicate the voice and block the timeline for
  0.6 s; use `say()` (real captions come from it) and keep on screen only a key term or two.
- More, with evidence: TASTE.md §2 (alive), §3 (shape of a move), §10 (pacing), §12 (physics never waits), §16
  (overlap transitions), §18–19 (entrances, one clock), §31 (measured on our own clips).

## Colour and type

- **One colour means one thing for the whole video**, at most about five meanings on screen. The brand's
  `accent flow good bad second` are the five; `series` are the same five for plots. Three brand colours is a
  title-card rule, not a scene rule.
- **One glow per beat.** On a dark brand `post` blooms everything bright, so dim supporting strokes
  (`BRAND.opacity["dim"]`). A light brand has `look_name == "none"`: glow only adds light, and white can't take it.
  For anything shown through a course site, a lecture-capture player or a projector, prefer the `soft` look: ETHEREAL's grain compresses
  badly and its vignette pulled a muted caption to 3.3:1. Strokes thicker than you think (≥ 3 px) for back rows.
- Amber and blue are never *adjacent*; with background between them they're fine.
- Magnitude is colour from the brand's ramp: `BRAND.magnitude(t)` (0 recedes into the background, on either canvas),
  `BRAND.diverging(t)` for signed values.
- **Math stays in LaTeX in the brand's face.** `self.tex(...)` / `self.words(...)` use the brand's TeX template
  (a serif brand might use Cochineal with newtxmath). Don't use `Text()` for anything next to math.

## Brands

A brand is a module `brand_<name>.py` on the scene's path: `PALETTE` (roles `bg ink muted accent flow warm struct`,
plus `caption panel rule glow good bad second`), and optionally `MODE`, `SERIES`, `RAMPS`, `TEX_PREAMBLE`,
`POST_LOOK`, `OFFICIAL`, `NOTES`. Keep brand files in the project that uses them, not in amanim. If a brand file
is generated from a token source, edit the source, never the output.

Making or changing one:
1. Third-party colours (a university, a client) go in exactly as published, listed in `OFFICIAL`, and every colour
   you add is marked derived in `NOTES`. Cite where the official values came from in the docstring.
2. Search for derived colours instead of picking by eye: fix the official ones, then search LCH for the rest so
   the set clears the check with margin (a red-green viewer loses exactly the red that separates blue from violet).
3. `python -c "from amanim.brands import load_brand, report; print(report(load_brand('dark', fallback=None)))"`
   must show no FAIL. Its two WARNs for a fill-only `struct` are expected.

## The voice leads

Write the script as lines, and let each line own its time:

```python
self.line("Cut the charge into small pieces.")
self.play(Create(pieces), run_time=self.room(1.0))                    # one move, as long as the line

self.line("Each one pushes on P, and most of it cancels.")
self.beats(([GrowArrow(v)], 0.8), ([Rotate(v, PI)], 2.0))             # two moves, spread over the line

self.line("What's left points straight out.")                         # nothing: the picture holds until it's said
```

- **Physics is never stretched.** What presents (a Create, a camera move) fills the line. What's physical runs on
  `self.clock()` at its real rate, so a slow speaker just watches more of it. A move with `rate_func=linear` is treated as physics too.
- **An older scene** with hand-set run_times: use `say` beside each play and set `voice_stretch = True` on the class.
  Its eased moves and waits then scale to each line, within 0.6 to 1.6 times. Check the motion again afterwards.
- **Write for the ear.** Short sentences, one idea each, and nothing anyone would trip over. Write symbols as symbols
  (`λ₀ cos θ`): the reading sheet says them ("lambda naught cosine theta") and the captions keep them.
- **A line is found by its words,** so once a take exists, change a line only if you'll record it again.

## Render, and the kit

One command renders every theme and writes the kit:

```powershell
uv run --with manim==0.21.0 --with-editable "<amanim>[sound]" python -m amanim.render scene.py RingField --themes light dark --quality qh --out renders\ring --kit ..\editing\ring --slug ring --title "Dealing with dq" --prefix VID --brand-path <brand folder>
```

Each theme renders into `renders\ring\media_<theme>` with its log beside it (`<theme>-qh.log`), one render at a time on
the machine (the lock is `<brand folder>\.render.lock`, or `--lock`; if it says it's waiting, another render is on and it will
start by itself), and prints `<theme>: exit 0, 0 LAYOUT/MOTION
lines`. Done means 0 in every theme. Anything after a bare `--` goes to manim. `--themes neutral` needs no brand file.
The part before the first `next_section` is a section too, called Start. The kit comes from the first theme:

| File | For |
|---|---|
| `ring-read.md` | reading aloud: numbered lines, a breath a row, symbols as words |
| `ring-script.md` | checking the timing; a line marked **long** needs more picture or fewer words |
| `ring-timeline.fcpxml` | Resolve: File › Import › Timeline. Picture, every stem on its own track, every cue a marker |
| `ring-sfx-*.wav`, `ring-tone-*.wav`, `ring-fx.wav`, `ring-music.wav` | the sound, one stem per kind, all starting at the timeline's start |
| `ring-captions.srt`, `ring-chapters.txt`, `ring-markers.edl` | draft captions (replaced once there's a voice), chapters, markers alone |

Review at `--quality qh` (1080p60) and deliver at `--quality qk` (4K60) if they want it: four times the pixels, so start it and
walk away. Make the final kit from the same render you deliver: timecodes are in the video's own frame rate. `python -m amanim.cues render.log --video
Scene.mp4 --out ... --slug ring --fcpxml` rebuilds it from a saved log. The look pass, for a dark brand:
`python -m amanim.post in.mp4 out.mp4 --look ethereal`.

## After the voice is recorded

One command does the rest. `--log` is any log of this scene with the same lines in it, which is how they're found:

```powershell
uv run --with manim==0.21.0 --with-editable "<amanim>[sound]" python -m amanim.retime scene.py RingField --voice take.wav --log renders\ring\light-qh.log --themes light dark --quality qh --out renders\ring --kit ..\editing\ring --slug ring --title "Dealing with dq" --prefix VID --brand-path <brand folder>
```

**The speaker's pauses are kept.** Someone reading a script pauses on purpose, so nothing is trimmed. Pauses over 2 s are listed
(`PAUSE`): ask whether each was meant, and add `--longest-pause 1` only if they say it wasn't.
Add `--check` first: in about a minute, with no rendering, it says whether the take is usable. Kairos
(github.com/almondshawarma/kairos; its `setup.md` installs the command) times every word. Without it, any tool's
`take.words.json` beside the take works: a list of `{"text", "start", "end"}` in seconds. `retime` uses that file
whenever it's newer than the take, so make it yourself when the voice isn't English or you have the exact words:
`kairos index take.wav --language fr --script script.txt`, then `kairos words take.wav`. If one word is timed wrong,
fix its times in the file and run `retime` again; nothing else needs redoing.

You get the whole kit again at the voice's pace, plus `ring-voice.wav`, `ring-voice-captions.srt` (the script's
spelling at the voice's times), `ring-mix.wav` (voice, effects and music at -14 LUFS) and `ring-preview.mp4` to watch, with the
captions as a track the player turns on. YouTube and most course sites want the `.srt` uploaded beside the video as well.

| It prints | Do |
|---|---|
| `RETAKE` | Nothing, usually: a line said twice, and the last whole try was kept |
| `NOT HEARD`, `EXTRA` | Words missing from the take, or not in the script. Listen there |
| `NOISE` | A cough or a page in a pause, which is kept whole. Listen there; silence it in the take or record again |
| `CHECK CUT` | A cut landed on sound. Listen for a clipped word: the one mistake that can't ship |
| `<PREFIX>-VOICE ... past the voice` | The picture needed longer than the line. Under a second is a pause; over, shorten that move |

**Rendering on another computer** (a server, a lab machine), for several videos, both themes or 4K. Time one render there first:
a server can be no faster per video, and the gain is running two at once with the laptop free.
1. `retime ... --check` here. It also writes `<slug>-lines.json`, the recording's timing.
2. Send the scene's folder, `amanim/`, the brand files and that lines file. There, set `AMANIM_VOICE` to the lines file and run
   `python -m amanim.render scene.py RingField --themes light --quality qh --out out --prefix VID --brand-path brand --lock light.lock`.
   Themes can run side by side on Linux if each has its own `--lock` (the shared lock is for MiKTeX on Windows).
3. Copy back `out/light-qh.log` and `out/media_light/videos/`, keeping those paths under `--out` here, and run the `retime`
   command with `--rendered`. It skips the render and does everything else.

The `manimcommunity/manim` Docker image works with nothing installed: match the version, and put `amanim/`'s folder on
`PYTHONPATH`. Its LaTeX is small, so check the brand's fonts first. Missing packages can go in a folder named by `TEXMFHOME` (then
`updmap-user` for their font maps). Compare one equation's SVG from both machines before trusting it. Watch the free memory, not the cores,
when choosing how many to run: each takes about 1 GB at 1080p, and a 3D or 4K scene may take more.

**A voice that's already someone's edit** (the cut can't change): `python -m amanim.voice render.log --voice take.wav
--video Scene.mp4 --out ... --slug ring` keeps the picture and lays each line on its marker instead.
**A narration that isn't the script:** write the lines by hand and pass `--lines lines.json` in place of `--log`. If less than
about two thirds of it describes your picture, don't stretch one to fit the other. Record a new one.

Course and university video usually **must be captioned** (accessibility rules).

## Sound

Every sound is synthesized, so there's nothing to license. All of it needs the `sound` extra.

- **Sound the events, not the edits.** `self.rain(times)` puts one small sound at each event of the simulation (a decay, a
  particle lost, a photon counted), so the rhythm is data. That's the first one to reach for.
- `self.sound("whoosh", db=-16)` for a moment; the names and what each is for are the docstrings in `amanim/sound.py`
  (`pop`, `tick`, `bell`, `thud`, `riser`, `stamp`, `hum`, ...). Two or three kinds per video. `boom` once, or never.
- `self.music({"style": "ambient", "chords": [[38, 57, 62, 66], ...], "chord_s": 7, "layers": {"pad": [(0, 1)], "drone": [(0, 0.8)]}}, db=-18)`,
  called once at the end. Held chords kept low, so they sit under both the voice and the effects. Each video gets its own key.
- Levels are dB against the voice, and everything dips while someone talks. In a class video, stay quiet: -20 or below for
  effects under speech, and it's fine to have no music.
- You can't hear it. Say that the sound is unjudged, and ask for a listen.

## Harvest

A helper that a second scene wants moves into amanim with a test (mark it `# harvest:` first). A finding about how
something should look or move goes into TASTE.md with its evidence. Commit only when the user asks; otherwise end with the
changed files and a suggested message.
