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

## From FloatHeadPhysics (2026-10-25)

Studied: FloatHeadPhysics, [*I finally understand the Pauli exclusion principle!*](https://youtu.be/S5TCzvfJntA)
(47:55; license not stated, so assume all rights reserved). Seven spans: 0:00, 6:05, 8:10, 12:40, 18:45, 32:55, and
42:30. Before seeing any measurement, Aman picked out the smooth zooms, the translucence, the spacey background, the
icons, a keyframing system, and the sound effects.

**How it's made (inferred from frames; the channel doesn't say):**
- The diagrams look like Manim:
  - Computer Modern MathTex, Manim's default arrow tips, and head-to-tail vector builds.
  - Nearly every diagram move is a symmetric ease (`smooth`, peak_at about 0.5) of about 1.2 s.
- Everything else is keyframed in a video editor on the rendered frames: the zooms, the presenter's picture-in-picture
  card, motion blur on fast slides, live footage, and a few flat illustrations.
- So the "original" feel isn't a new engine:
  - a brand of his own (the backdrop, a serif face, glow);
  - one apparatus carried for half an hour;
  - two layers: content made in Manim, camera and layout made in the editor.

## 20. One symbol, one colour, everywhere

A₁ is blue, A₂ magenta, and the total A_T gold: on the arrows, on their labels, in every equation, and in the
numbers that come from them (0.6 in blue and 0.1 in magenta, in "A_T = 0.6 + 0.1"). The colour is the symbol's
identity, so an equation can be read against the picture without hunting.
- **Evidence:** [21:16](https://youtu.be/S5TCzvfJntA?t=1276), [25:53](https://youtu.be/S5TCzvfJntA?t=1553). The
  path-sum spiral at [13:27](https://youtu.be/S5TCzvfJntA?t=807) colours each little arrow like its path.
- **In mnemosyne:** pick roles once per scene (`FLOW` for A₁, `WARN` for A₂, `ACCENT` for the total) and pass the
  same map to every `tex` (`t2c`). A scene-level symbol map in mn_style would make it automatic (proposed).

## 21. One apparatus, carried

The same two sources, two scatterers, and two detectors carry the whole argument, from 2:19 to 29:06. Each step
changes one thing: identical particles, swap them, bring the detectors together, then make the two probabilities
equal. When only part of it is live, the rest isn't cleared; it's dimmed to about 20% and stays in place
([6:10](https://youtu.be/S5TCzvfJntA?t=370)). In that shot one sub-experiment runs live, firing electrons one at a
time, inside the ghost of the others.
- **Why it works:** the viewer builds one spatial memory and then reads every new step as a change to it.
- **Builds on:** 5 (anchor, then change one thing) and 9 (focus by dimming), applied to a whole earlier state:
  ghost it, don't clear it.

## 22. Cases side by side, then turn the knob

The climax is a table. The cases are columns (not identical, symmetric, antisymmetric) and the stages are rows
(apparatus, phasors, A_T, P), so each cell is a shrunk earlier scene
([25:53](https://youtu.be/S5TCzvfJntA?t=1553)). Then one input changes, 36% and 1% becoming 16% and 16%, and every
column recomputes. The "0% !!" isn't announced; it falls out of a table the viewer already trusts.
- **A hazard, measured:** at [27:55](https://youtu.be/S5TCzvfJntA?t=1675) the antisymmetric column shows the new
  0.4/0.4 arrows under the old equation "A_T = 0.6 − 0.1 = 0.5, P = 25%" while the narration moves on. Typed
  numbers go stale.
- **In Manim:** build a column as a function of its inputs, `col(p1, p2, sign)`, and `Transform(col(old), col(new))`.
  Derived text comes from the same inputs (`DecimalNumber`, or `always_redraw` on a tracker), so it can't lag.
  This is mnemosyne's "compute every number" rule paying off.

## 23. The wrong answer stays on screen

The intuitive answer (37%, then 0.7) is worked out in full and crossed with a red ✗. It isn't erased. It becomes
the baseline column of the final table, and it flips to a green ✓ for the case where it is right (particles that
aren't identical, [4:33](https://youtu.be/S5TCzvfJntA?t=273)).
- **Why it works:** the viewer's own guess is part of the argument, and its failure carries information.
- **In mnemosyne:** `BAD` for the trap and `GOOD` for the answer. The same move is the canon's M-Error trap card
  (Situation → Trap → Fix).

## 24. Two layers: beats for content, a camera for reading

Content moves on a metronome. The spin gears turn in about 1.2 s eases, one every 2.1 s (26 of 37 moves are ease
in-out with peak_at near 0.5; [42:44–44:30](https://youtu.be/S5TCzvfJntA?t=2564)). The camera is a separate layer:
- a punch-in to a detail of the board (about 1.6× in 0.8 s, holding about 1.7 s, then back out over 0.8 s;
  [20:20](https://youtu.be/S5TCzvfJntA?t=1220));
- a quicker 0.5 s push that makes room for the presenter card
  ([6:27](https://youtu.be/S5TCzvfJntA?t=387));
- slow push-ins on live footage.

The zooms feel smooth because they are short, eased, and always come back to the context.
- **Discrete beats make counting possible:** a gear that steps (move, rest, move) lets you count one turn, two, or
  half of one. A continuous spin would hide the count. When the quantity is a count, beat it; otherwise stay
  alive (2).
- **In mnemosyne:** `MnZoomScene` does the camera in-scene, vector-sharp. The rule is peek, hold, return; never
  wander. A `peek(target, scale, hold)` helper is a harvest candidate.

## 25. Density as a cloud of points

Orbitals are thousands of faint dots drawn afresh each frame, so the cloud shimmers and never fully holds (3% holds
over [32:55–34:10](https://youtu.be/S5TCzvfJntA?t=1975)). Where two same-spin clouds are pushed together, the
overlap glows red, and an energy-level inset beside it shows the cost.
- **Why it works:** a point cloud *is* a probability density. The shimmer says "sampled", and the red says
  "forbidden".
- **In amanim (proposed):** `density_cloud(pdf, n, clock)`, sampled from the computed |ψ|² (rejection sampling,
  tested against ⟨r⟩), not drawn as a decorative blob. Calculate what you teach.

## 26. Glass objects and a family of icons

Things are line art: detectors, an electron source, a router, a phone, a candle, gears. Each has a glowing outline
and a translucent fill (about 20–30%) of the same hue. The icons use the same stroke weight as the paths and arrows,
so they belong to the diagram instead of sitting on it. Colour separates roles: the particles' gears are gold, and
the amplitude's gear is white ([43:17](https://youtu.be/S5TCzvfJntA?t=2597)).
- **In amanim (proposed):** a small icon set (detector, source, antenna, phone, laser cavity) drawn in Manim at the
  house stroke weight, with `halo` and a fill at about 0.25 opacity.

## 27. Ground it in footage, then dive

The abstraction starts from something real:
- At [33:11](https://youtu.be/S5TCzvfJntA?t=1991), live footage of a finger nearing a wall, with a slow push-in, then
  faster and faster cuts (3.5 s, 0.7 s, 0.4 s) down through illustrated scales to the electron clouds.
- The belt trick ([41:28](https://youtu.be/S5TCzvfJntA?t=2488)) is filmed, not animated: the real object convinces
  where a drawing wouldn't.

Mnemosyne clips have no footage. This matters for Aman's own videos, and for any clip where a lab object (the
Helmholtz rig, the trap) could open it.

## 28. One backdrop, always

Every animated shot sits on the same ground:
- navy (L\* about 10) at the centre, falling to near-black corners;
- a soft violet bloom at the upper right;
- faint specks.

It fills about 85% of the frame. That consistency is most of what makes it read as "his". Ours is `GROUND` plus
ETHEREAL's vignette and cool lift. What we lack is the coloured, off-centre bloom. It would be a change to the look
(the tokens stay the same), so it waits for Aman.

## 29. What absorbs, shows it

A particle that takes energy in should look like it: brighter, whiter, bigger, jolted the way the momentum came.
While it holds energy it's restless (a hum). When it gives energy back, it calms down. The glow is the energy
bookkeeping, not decoration: it follows the energy held, as a fraction of a reference energy.
- **Why it works:** the viewer *sees* conservation. In Compton the electron flares to E₀ as the packet flows in,
  then leaves glowing at T_e/E₀ (a third at 60°). During the angle sweep the resting electron glows brighter toward
  backscatter, where it keeps the most.
- **Be honest about time:**
  - In Compton there is no waiting beyond the packet's own length.
  - An atom really does hold the energy for a lifetime, so draw that delay from an exponential.
- **Evidence:** Aman's idea (2026-10-25), first used in mnemosyne's `compton-light`. Study mode on the first draft
  found a 0.25 s dead hold between the packet vanishing and emission starting; the hum fills it.
- **In amanim:**
  - `react(mob, clock, level, at=, flares=, hum=, gain=)` with `energy_held(steps)`, `Flare(at, strength,
    direction)`, and `compton_steps(theta, lam0, ...)`.
  - It owns position, size, colour, and opacity, so pass the position and the fade to it.
- **Sync points:** every flare is also a moment for a sound.

## 30. Draw a diagram along its time axis, and say what it is

A Feynman diagram drawn in time is a "now" sweeping along the time axis. Lines into a vertex arrive together, lines
out of it leave together, and each vertex flashes as now reaches it. Drawn that way, Compton's two diagrams read
differently:
- **The s-channel** absorbs, then emits.
- **The u-channel** emits γ′ at its first vertex while γ is still on its way to the second, which is why its photon
  lines cross. The crossing is not an interaction.
- **Why it works:** the order of events is the content, so the order of drawing should be the order of events. Drawing
  edge by edge (electron, then photon) says nothing about time.
- **Honest about what it is:**
  - A diagram is one term of the amplitude, and the two terms add before squaring.
  - Read in time, each diagram is also only one of its two vertex orderings. The other makes and annihilates a pair:
    a positron running backward on the internal line.
  - The line between the vertices is a virtual electron, off its mass shell. So "the electron holds E₀" (entry 29)
    is the s-channel's reading, not a measurable state.
- **Evidence:** Aman, on the Compton clip (2026-10-26): "should it be drawn along the time axis, so the electron and
  photon both travel together to a point, hit, then both travel away at the same time?"
- **In amanim:** `Diagram.unfold(clock, start=, speed=)`: updaters on the clock, so waves travel while they draw and
  nothing snaps when `flow()` adds sparks. `reveal()` drew with Create, which paused the waves until they jumped.

## 31. Measured on our own clips

The first study of mnemosyne's own published renders (2026-12-12), timed from per-frame differences: a "hold" is
under 0.2% of pixels changing (160 px wide, a 4-level threshold that ignores grain and keyframes), a "snap" is over
0.4% jumping 40+ levels in one frame. Exports: faraday-1080p60 and compton-light-1080p60 (ETHEREAL); raw 720p30
renders of Fourier, GaussFlux, Helmholtz, Compton, PenningTrap and LaplaceLandscape.
- **Held:** compton-light 0% inside the scene; Faraday 26% (title, text card, end card); Gauss 64%; Fourier 79%;
  Laplace 80% (a 6.3 s hold); Helmholtz 81%. The clips that feel alive hold under a third. The two exports have
  zero snaps: §18 and §19 hold up.
- **Best moments are linked sweeps:** Faraday 28–34 s (one 6 s tracker drives ribbon, exit bar, inset and the ψ
  readout while the wave keeps travelling); Helmholtz 17.5–24 s (coils slide, the 1%-flat region reshapes live);
  compton-light 6.8–8.7 s (absorb, flare, emit, timed from the geometry). Plain transforms land in 0.8–1.5 s.
- **What failed, and the rule it gives:**
  - Fourier 3.7 s: `ReplacementTransform(sticks, curve)` sprays lines for a frame (18% of pixels at once). Never
    replace across topologies; morph through a tracker.
  - Fourier 28–33 s: partial sums switching every 0.4–0.8 s stutter. Morph 0.2–0.3 s, or beats ≥ 0.8 s apart.
  - Faraday 43.5–49.3 s: "alive" at 12% behind an 82% panel is a static card. Ambient motion must be visible.
  - Laplace: `settle` peaks on its first frame (a lurch from rest) and is done by 1.3 s of 2.5 s; the grid tilts
    before the heights rise, so the move explains nothing (§4), then ~30 s without a camera move.
  - compton-light 4–11 s: the event spans 9–22% of the frame width. Heroes ≥ 30% while their event happens.
  - `note()` blocks 0.6 s and cross-dissolves two sentences in one spot; captions lag the picture by seconds;
    ETHEREAL's vignette dims a muted caption to ~3.3:1.
  - Readouts fading in on top of a formula, field lines through a caption, streamlines stopping at an invisible box.
- **In amanim:** the skill's motion rules (`claude-skill/amanim/SKILL.md`) are these, written as checks. Scripts and
  sheets stayed in the session's scratch folder; rerun them from the exports to measure a new clip.

## Open questions

- **Engine:** is ManimCE with the post pass enough, or is ManimGL (real shaders, depth of field, a GPU camera)
  worth a port? The test is mnemosyne's `compton-light` and `four-subspaces-3d-glow` against the originals.
  FloatHeadPhysics suggests the engine matters less than the layers around it.
- **Fonts:** deferred. Evidence for when they're chosen: FloatHeadPhysics pairs a Garamond-like serif (titles, and
  italic for qualifiers such as "(mutually exclusive)") with Computer Modern math. A serif sits with TeX better
  than a sans.
- **Sound:** /watch clips stay silent. Exported videos get sound, which Aman adds in Resolve (regal, sunlike,
  buzzing). Mnemosyne's `render.py --publish` hands him a marker at every cue and a WAV per computed tone. In
  Compton the scattered photon sounds a perfect fifth below the incoming one at 60°: calculate what you hear, too.
  Still open: study mode can't hear, so audio onsets plotted under the motion curve would show whether
  FloatHeadPhysics' sounds really land on the moves.
- **Blender:** for hero shots only.
