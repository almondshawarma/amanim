---
name: amanim
description: Make a Manim video with the amanim library in any brand (light or dark, your own or an organisation's) - a scene that checks its own layout, stills and motion, picks its colours from a brand file by name, and ends with a DaVinci Resolve kit (markers, computed sound stems, a timed voiceover script, draft captions, chapters). Use whenever someone wants an animation, explainer or course video, or a Manim scene built with amanim - "animate this problem", "render it in the dark theme", "set up a brand for X", "is this palette colour-blind safe", "make the Resolve kit", "write the voiceover script" - and when they ask how a Manim scene should move or look.
---

# amanim

amanim is a Manim technique library: computed physics (fields, orbits, scattering, circuits), the look (glow,
post-processing), the scene machinery that checks every render, and the brand system. Repo:
github.com/almondshawarma/amanim; below, `<amanim>` is wherever you cloned it. Read its README for the module list,
and `TASTE.md` for *why* things look and move the way they do (dissected findings, cited).

**Technique is public, tokens are private.** amanim never holds a brand's colours; a project's `brand_<name>.py`
does. Never hard-code a colour in a scene: ask the brand (`BRAND.color("flow")`).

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
        self.say("Take a ring of charge.")   # voiceover, timed to the play below it
        ring = Circle(radius=2, color=BRAND.color("muted"))
        self.play(Create(ring), run_time=1.6)
        self.next_section("one piece")       # a still, a chapter, a marker, and a layout check
        ...
```

Switching brand is the environment variable or the one `use_brand("…")` line, nothing else. A name you ask for must
exist (a typo raises); only a missing unnamed `brand.py` falls back to a neutral look. Render every theme the project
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

The checker can't see ugly. Then pull stills (each section's last frame) **and** watch the motion: the frames at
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
| `self.say(text)`, `self.mark(label)`, `self.cue(label, kind=, strength=)`, `self.tone(name, fn)` | voiceover line, editor marker, sound moment, computed pitch (all into the kit; nothing on screen) |
| `self.next_section(name)` | still + chapter + marker + layout check |
| `fader(mob, gain)`, `pulse(mob, clock, rate=, depth=, gain=)` | `mob.add_updater(...)`: fade or breathe a live mobject through a tracker, never FadeIn |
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

## The Resolve kit (every video that gets edited)

In the scene: `self.say("…")` beside the play it narrates, `self.mark("punch in")` for the editor, `self.cue(label,
kind="hit", strength=)` for a sound moment, `self.tone(name, fn)` for a computed pitch. Sections, captions and
cards cue themselves. After the final render:

```powershell
uv run --with-editable <amanim> python -m amanim.cues render.log --video media\videos\<scene file stem>\1080p60\RingField.mp4 --out ..\editing\ring --slug ring --title "Dealing with dq" --prefix VID
```

It writes `ring-markers.edl` (Timeline › Import › Timeline Markers from EDL, onto a timeline starting 01:00:00:00),
`ring-tone-*.wav` stems (drop at the timeline start), `ring-script.md` (the voiceover, timed; a line's room runs
to the next `say` or section break, at ~156 words a minute, and a line flagged **long** needs more picture or fewer
words: fix the scene, not the voice), `ring-captions.srt` (a draft: replace it
with captions from the recorded voice, keep it as the spelling reference), and `ring-chapters.txt`.
Make the kit from the final `-qh` render: timecodes are in the probed video's frame rate (15 fps after `-ql`).
Course and university video usually **must be captioned** (accessibility rules). The look pass, for a dark brand:
`python -m amanim.post in.mp4 out.mp4 --look ethereal`.

## After the voiceover is recorded

Kairos (github.com/almondshawarma/kairos) times every word of the take, and `amanim.voice` lays each line on its
marker. Don't drag lines by hand, and don't time captions by hand.

1. In Kairos's repo, with its models environment (its `setup.md`): `python -m kairos.transcribe take.wav`, which
   writes `take.words.json` beside the take.
2. `uv run --with-editable <amanim> python -m amanim.voice render.log --voice take.wav --video Scene.mp4 --out ..\editing\ring --slug ring`

It writes `ring-voice.wav` (drop it at the timeline start, like a stem) and `ring-voice-captions.srt` (the script's
spelling at the voice's times; this replaces the draft captions). Use the same render's log and video the script came
from. Read every line it prints: `NOT HEARD`, `TOO LONG`, `LATE`, `EXTRA` and `CHECK CUT` each need a person.

## Harvest

A helper that a second scene wants moves into amanim with a test (mark it `# harvest:` first). A finding about how
something should look or move goes into TASTE.md with its evidence. Commit only when the user asks; otherwise end with the
changed files and a suggested message.
