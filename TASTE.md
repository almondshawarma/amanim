# Taste

What makes an explanatory animation look and feel right, learned by taking apart work Aman admires. Each finding
says what it is, why it works, where it was seen (credited, timestamped), and how amanim does it. It grows one
dissection at a time (the loop is in mnemosyne's `mnemosyne-clips` skill: he says what he thinks works first, then
the study measures it).

Started 2026-10-24 from the first studies. Evidence is cited by link and timestamp, never by committed frames: the
frames stay in mnemosyne's gitignored `.watch/` folders, and the work belongs to its creators. If this repo is ever
public, keep it that way.

**The direction:** glowing, flowing, spacey and ethereal, rather than 3Blue1Brown's flat look (Aman, 2026-10-24).
3b1b remains the reference for clarity, timing, and the camera.

## 1. Light that adds

Bright lines on near-black get a white-hot core and a soft halo that spills past the stroke. Only one or two accent
colours glow, and slight colour fringing at the edges makes it read as light through a lens.
- **Why it works:** it looks like light, not ink. The eye goes to what glows, so glow *is* the hierarchy.
- **Evidence:**
  - Arithmetes, [*The Riemann Hypothesis is Barely True*](https://youtu.be/JJp_g5d-KEQ?t=192), 3:12 and 5:25:
    zigzag curves with heavy bloom and red/blue fringing.
  - Arithmetes' [r/manim clip](https://www.reddit.com/r/manim/comments/1vqljml/little_something_im_working_on_for_my_youtube/)
    of Willan's formula: one orange term glows, the rest stays white.
  - The creator says it's "entirely custom ManimGL", so shaders, not After Effects.
- **In amanim:**
  - `post.ETHEREAL` is the bloom, fringe, vignette, grain, and lifted blacks; mnemosyne clips ask for it with
    `"look": "ethereal"`.
  - `halo` puts glow behind a stroke inside the scene, and `spark` makes a point of light.
- **Measured limit:** bloom strong enough to make thin lines glow also smears small text. ETHEREAL's threshold
  (0.68) and gain (2.2) were tuned on the Compton clip so a SMALL readout stays crisp.

## 2. Always alive, but hold the subject

Something keeps moving through every hold: a field streaming, a camera drifting, a particle breathing. What the
narration is about stays still while it's explained.
- **Why it works:** a frozen frame reads as a slide. Ambient motion keeps it a world, and holding the subject keeps
  it readable.
- **Evidence (the share of time spent holding):**
  - 3b1b's *Linear transformations* ([1:20-2:10](https://youtu.be/kYB8IZa5AuE?t=80)) holds 63%, with a median hold
    of 2.3 s: holds for narration.
  - Arithmetes' Willan clip holds 13%.
  - Knowable's Griffiths Reels ([metal ball in a field](https://www.instagram.com/reel/DexJQjtuiL6/)) hold 0%:
    hundreds of streamlines flow throughout.
- **In amanim:** `Diagram.flow`, `ride`, `breathe`, and slow drifts on an updater.

## 3. The shape of a move

3b1b moves with a symmetric ease in and out. Motion design moves fast and settles slowly. Which one is a choice about
what the move means.
- **Evidence:**
  - Every move in 3b1b's *Linear transformations* span peaks mid-move (peak_at 0.41-0.64, shape about 0.45):
    Manim's `smooth`.
  - The Willan clip's moves rise steeply and decay over seconds.
  - In 3b1b's [*Laplace Transform*](https://youtu.be/j0wJBEZdwLs?t=425) (7:05-7:10), the tilt down into 3D starts
    fast and settles for about 5 s: an arrival.
  - The tilt back to face-on (7:21-7:24) speeds up into its landing: a return to the reading view.
- **In amanim:** `settle` (fast out, long settle) for arrivals; Manim's `smooth` for a balanced transform;
  `rush_into` for a return.

## 4. The camera move is the explanation

Looked at from directly above, a surface is a 2D colour map. Tilt the camera and the same object becomes a landscape,
and the thing to see (the poles) rises out of it.
- **Evidence:** 3b1b, [*Laplace Transform*](https://youtu.be/j0wJBEZdwLs?t=425), 7:05-7:09.
  - The s-plane is drawn with domain colouring (hue = phase of F(s)) and height (|F(s)|): two channels, one object.
  - A grid on the surface makes every tilt readable.
  - "Poles" appears during the move, not after it.
- **In amanim:** `threed.oblique_view` and `orbit_to` compute the views, `plane_patch` adds the grid, and
  `height_wireframe` handles the surface.

## 5. Anchor, then change one thing

One part of the frame stays put while one part changes.
- **Evidence:**
  - In the Laplace transform 7:00-7:35, the f(t) panel on the left never moves while F(s) changes on the right.
  - Knowable's Reels split the frame: the picture in the top 55%, the equations in a darker zone below.
- **In mnemosyne:** `keep_clear` and `place` keep the anchor's space free.

## 6. Linked views

One parameter drives several pictures at once, and the camera stays still. The motion is the data changing.
- **Evidence:** 3b1b, [*Laplace Transform*, "Where we're going"](https://youtu.be/j0wJBEZdwLs?t=659), 10:59-11:16.
  - A point slides across the s-plane, while insets show cos(t)e^(−st) and its integral's path redrawing in step.
  - The span has 17 s of continuous motion and no holds.
- **In amanim:** one ValueTracker feeding several `always_redraw`s (`plots.live_graph` is one).

## 7. Colour carries physics

The colours mean something, and there are few of them.
- **Evidence:**
  - Knowable's [dielectric ball](https://www.instagram.com/reel/De0QslkuvCY/) is shaded amber to blue by its
    surface charge, σ ∝ cos θ.
  - The Laplace transform colours by phase.
  - Backgrounds dominate: 76-85% near-black in the 3b1b spans, 91% in the Willan clip.
- **In mnemosyne:** the palette roles (`ACCENT`, `FLOW`, ...) are Aman's tokens. Pick by meaning, never by hex.

## 8. Backgrounds are optional, and sparing

There doesn't have to be anything behind the action (Aman, 2026-10-24). When there is:
- It's faint, out of focus, and away from where things happen.
- It never repeats what's in the foreground.
- It's best where the frame would otherwise be empty.

Background *brightness* can also signal a change of mode.
- **Evidence:**
  - Arithmetes puts large tilted math, out of focus, deep behind the action.
  - 3b1b's Laplace transform puts the math on pure black (L\* 1) and asides on warm grey (L\* 16).
  - Mnemosyne's first Compton remake put the Compton formula behind the collision and the same formula in front.
    It was cluttered and redundant, so it was removed.
- **In amanim:** `depth_plate` (vector blur; layout checks skip it).

## 9. Focus by dimming

To point at part of a formula, dim the rest rather than adding arrows.
- **Evidence:** 3b1b, *Laplace Transform* 7:35: F(s) = ∫ with everything but f(t)e^(−st) faded, and the integrand
  boxed.
- **In Manim:** `set_opacity` on the rest, and `SurroundingRectangle` on the part.

## 10. Pacing

- **3b1b cuts rarely** (3.6 a minute in *Linear transformations*; median shot 12.8 s) and prefers continuous
  transforms. In *But what is a neural network?* ([3:40](https://youtu.be/aircAruvnKk?t=220)), the 28×28 grid
  unrolls into a column of 784 neurons in one move, with no cut.
- **Knowable's hooks cut fast:** 1.6 s per case (salt, glass, benzene, silicon, water), then one long explaining
  shot (about 50 s).

## 11. Particles are packets

A photon that travels is a packet with flat ends, not an endless wave, so it reads as a thing that goes somewhere.
Its speed is computed: in mnemosyne's Compton clip, the recoiling electron moves at β = 0.66 of the photon's speed.
- **In amanim:** `wave_packet` and `scattering.compton_*`.

## 12. Physics never waits for the animation

Things that move physically (light above all) move on a clock at their own speed. The end of an animation never
stops them, and a caption never freezes them.
- **Evidence:** study mode on mnemosyne's first `compton-light` showed both failures.
  - At 3.7 s the photon reached the electron, sat on it while a caption faded in, and vanished in one frame.
  - At 6.8 s the scattered photon stopped dead at the end of its linear move.

  The fixed version drives `travel` with an updater and lets things leave the frame.
- **In Manim:** a ValueTracker with `add_updater(lambda m, dt: m.increment_value(v * dt))`, then waits and notes
  around it.

## 13. Bind what touches

A wave that meets something is tied to it at a node, like a rope tied to a wall. A packet flows *into* what absorbs
it and *out of* what emits it, never overlapping and disappearing.
- **Evidence:** Aman, watching the first Compton remake: the photons' ends flapped at the vertices.
- **In amanim:** `sine_path(pin=)` and photons in a `diagram` (pinned only at vertices), and
  `wave_packet(absorb_at=, emit_from=)`.

## 14. Glow by role, and pulse the thing to watch

Glow sets the hierarchy, so it varies by role:
- **The subject (the light) is brightest,** with a full halo.
- **Actors (electrons) are medium,** pulsing out of phase with each other, so the group shimmers instead of blinking.
- **Structure (field lines, the column) is dim and steady.**
- **The one quantity to read (the exit polarization) pulses,** so the eye goes back to it.
- **Text never blooms hard.**
- **Evidence:** the Faraday clip.
- **In amanim:** `halo` at different `max_op`, `pulse(mob, clock, phase=)`, and ETHEREAL's threshold.

## 15. Compute the start state for the view, not only the view

When a thing turns, choose where it starts so it stays readable the whole way.
- **Evidence:** the Faraday clip's polarization plane turns 88°.
  - From the chosen camera, a vertical start would go edge-on (facing under 0.01) by the exit.
  - The start tilt is computed (−78°) to keep facing ≥ 0.70 throughout, and the scene asserts it.
- **In amanim:** `threed.facing`, and a scan of the start angle in the scene.

## 16. Overlap transitions

The next shot builds while the last one fades: no empty frame between ideas.
- **Evidence:** the first Compton remake had 0.8 s of nothing before its diagrams.
- **In Manim:** `LaggedStart(FadeOut(old), build(new), lag_ratio≈0.3)`.

## 17. To show a turn, look along its axis

A rotation about an axis that lies in the screen plane draws as a change of size, not a turn. Look partly down
the axis, so the turn draws as a turn.
- **Evidence:** the first Faraday clip. Viewed from the side of the beam, the plane's 88.5° twist drew as a 16°
  swing and a 28% change in length. Aman: "it does look like the wave got bigger, is that the intended effect??"
  - From ahead of the beam and to its side (φ 63°, θ −38°), the same twist draws as a 108° swing with the length
    within 18%.
  - The first view had been chosen by a stand-in (the plane never goes edge-on). It passed that test and still hid
    the effect.
- **Rule:** choose a view by what the viewer must perceive (here the drawn angle and length over the whole motion,
  sampled finely), then assert it.
- **In amanim:** `threed.project` per sample; the scan is in mnemosyne's `scenes/plasma/faraday.py`.

## 18. Entrances never stop the world

Anything that moves keeps moving while it fades in or out.
- **Evidence:** Aman's notes on the first Faraday clip: snaps at 0:01, 0:07 and 0:18. The wave, the phasors and the
  electrons were each brought in with `FadeIn`. Manim pauses an animated mobject's updaters until the animation ends
  (`Animation.begin`/`finish`), so each one stood still for the fade, then jumped to where its clock said.
- A sweep of every scene with mnemosyne's new check found the same freeze in the Compton clip (the label riding the
  photon froze while the photon moved on) and in the gallery demos that new clips copy.
- **In amanim:** `fader(mob, show.get_value)` and `pulse(..., gain=)` fade through a tracker. In mnemosyne,
  `MN-MOTION` reports any play that froze something that was moving.

## 19. One clock, ticking per frame

A clock that adds dt in an updater stalls for one frame at every play, because Manim gives each play's first frame
dt = 0.
- **Evidence:** study mode on the second Faraday draft. Once the snaps were fixed, a one-frame dip remained at every
  play, wait and caption (1.6, 2.2, 7.2, 8.4, 9.0 s, ...): about 25 hitches in a clip, each losing 1/fps of physics
  time.
- **In mnemosyne:** `self.clock()` reads the renderer's own frame time, which advances exactly 1/fps per frame.
- **Its updater still takes dt** (and ignores it). Manim renders a `wait()` as one frozen frame unless some mobject
  has a time-based updater. The first version of this clock had none, so every wait in four clips froze. Study
  mode showed the dead spans, and the frames inside one wait were identical.

## Open questions

- **Engine:** is ManimCE with the post pass enough, or is ManimGL (real shaders, depth of field, a GPU camera)
  worth a port? The test is mnemosyne's `compton-light` and `four-subspaces-3d-glow` against the originals.
- **Fonts:** deferred.
- **Blender:** for hero shots only.
