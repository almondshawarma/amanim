# Taste

When an animation really gets me, I've been trying to take it apart and figure out why. I say what I think is working first, then measure it frame by frame (Claude helped with the measuring), and finally write down what I found and which part of amanim does it.

Everything here is cited with a link and a time, and none of the frames are copied into this repo, since the work belongs to the people who made it. Where it says "my clips," I mean some short animations I make for studying via [another project](https://github.com/almondshawarma/mnemosyne-public).

I'm usually after something glowing and a bit spacey, where everything flows. 3Blue1Brown is still who I look to for clarity, timing and the camera.

The numbers stay the same when I add things, because the code and the Claude skill point to them.

## 1. Glow that adds light

Bright lines on near-black get a white-hot center and a soft halo that spills past the line. Only one or two colors glow, with a little color fringing at the edges, as if you're seeing it through a lens. Your eye goes to whatever glows, so it also tells you what matters.

Arithmetes does this in [*The Riemann Hypothesis is Barely True*](https://youtu.be/JJp_g5d-KEQ?t=192) (3:12 and 5:25). In their [clip of Willan's formula](https://www.reddit.com/r/manim/comments/1vqljml/little_something_im_working_on_for_my_youtube/), one orange term glows and the rest stays white. They say it's "entirely custom ManimGL", so it's done with shaders.

**In amanim:** `post.ETHEREAL` for the whole frame, `halo` behind one line, and `spark` for a point of light.

**Watch out for:** enough bloom to make a thin line glow will also smear small text. I tuned ETHEREAL (threshold 0.68, gain 2.2) so that small numbers stay sharp.

## 2. Keep something moving, and hold the subject still

A field streams, the camera drifts, a particle breathes. Whatever I'm talking about stays still while I explain it. When everything stops, it starts to feel like a slide.

How much of the time nothing moves:

- 3Blue1Brown, *Linear transformations* ([1:20 to 2:10](https://youtu.be/kYB8IZa5AuE?t=80)): 63%, with a typical hold of 2.3 s, to leave room for the narration
- Arithmetes' Willan clip: 13%
- Knowable's Griffiths Reels ([a metal ball in a field](https://www.instagram.com/reel/DexJQjtuiL6/)): 0%, with hundreds of streamlines flowing the whole time

**In amanim:** `Diagram.flow`, `ride`, `breathe`, or a slow drift on an updater.

## 3. How a move speeds up and slows down

3Blue1Brown's moves ease in and out evenly. Motion designers tend to start fast and settle slowly. I pick based on what the move means.

- In *Linear transformations*, every move is fastest near its middle (0.41 to 0.64 of the way through), which is Manim's `smooth`.
- The Willan clip jumps up quickly, then takes seconds to settle.
- In [*Laplace Transform*](https://youtu.be/j0wJBEZdwLs?t=425), the tilt down into 3D (7:05) starts fast and settles for about 5 s, like arriving somewhere. The tilt back (7:21) speeds up into its landing.

**In amanim:** `settle` for arriving. Manim's own `smooth` works for changing one thing into another, and `rush_into` for going back.

## 4. Let the camera do the explaining

From straight above, a surface is just a flat map of colors. Tilt the camera and the same thing turns into a landscape, with the poles rising out of it.

That's what happens at 7:05 in [*Laplace Transform*](https://youtu.be/j0wJBEZdwLs?t=425). Color is the phase of F(s) and height is its size, so one object shows two things, and a grid on the surface makes the tilt easy to read. The word "poles" shows up while the camera is still moving.

**In amanim:** `threed.oblique_view` and `orbit_to` work out the views, `plane_patch` adds the grid, and `height_wireframe` draws the surface.

## 5. Keep one part still and change one thing

From 7:00 to 7:35 in the Laplace video, f(t) on the left never moves while F(s) changes on the right. Knowable's Reels keep the picture in the top 55% and the equations in a darker area below.

**In amanim:** `keep_clear` and `place` save space for the part that stays.

## 6. Several pictures from one number

At [10:59](https://youtu.be/j0wJBEZdwLs?t=659) in the Laplace video, a point slides across the s-plane while smaller pictures show cos(t)e^(−st) and the path of its integral, all redrawing together. It moves for 17 s without stopping, and the camera never does.

**In amanim:** one ValueTracker feeding several `always_redraw`s, like `plots.live_graph`.

## 7. Colors that mean something

Knowable's [dielectric ball](https://www.instagram.com/reel/De0QslkuvCY/) goes from amber to blue with its surface charge, σ ∝ cos θ. The Laplace surface is colored by phase. Most of the frame is usually dark: 76 to 85% in the 3Blue1Brown parts I measured, and 91% in the Willan clip.

**In amanim:** pick colors by their job, like `BRAND.color("flow")`.

## 8. A quiet background, or none

There doesn't have to be anything behind the action. If there is, I keep it faint, out of focus and away from where things happen, and I don't repeat what's in front. My first Compton clip had the formula behind the collision and again in front of it. It was cluttered, so I took it out.

Arithmetes puts big tilted equations far behind the action, out of focus. 3Blue1Brown also changes the background to say "this is an aside," with the math on black and the asides on a warm gray.

**In amanim:** `depth_plate`. The layout checks know to skip it.

## 9. Dim everything else

To point at part of a formula, fade the rest. At 7:35 in the Laplace video, F(s) = ∫ is there but everything other than f(t)e^(−st) has faded, with a box around what's left.

**In Manim:** `set_opacity` on the rest, and `SurroundingRectangle` around the part.

## 10. Pacing

3Blue1Brown rarely cuts: 3.6 times a minute in *Linear transformations*, with a typical shot of 12.8 s. In [*But what is a neural network?*](https://youtu.be/aircAruvnKk?t=220), the 28×28 grid unrolls into a column of 784 neurons in one move.

Knowable opens fast, with 1.6 s each on salt, glass, benzene, silicon and water, and then explains in one long shot of about 50 s.

## 11. Draw a photon as a packet

A photon that's going somewhere looks better as a short packet than as an endless wave. Its speed is calculated, too. In my Compton clip, the electron leaves at 0.66 of the photon's speed because that's what the math gives.

**In amanim:** `wave_packet`, and `compton_lambda` and the others in `scattering.py`.

## 12. Physics doesn't wait for the animation

Light especially. If something moves physically, it moves on its own clock, and the end of an animation or a new caption shouldn't stop it.

My first Compton clip got this wrong twice. At 3.7 s, the photon reached the electron, sat there while a caption faded in, and then vanished in one frame. At 6.8 s, the scattered photon stopped dead. Now an updater moves them, and they leave the frame on their own.

**In amanim:** `self.clock()`. In plain Manim, use a ValueTracker with `add_updater(lambda m, dt: m.increment_value(v * dt))`.

## 13. Tie together things that touch

A wave that meets something should be tied to it at a node, like a rope on a wall, and a packet should flow into whatever absorbs it. In my first Compton clip, the ends of the photons flapped around at the vertices.

**In amanim:** `sine_path(pin=)`, and `wave_packet(absorb_at=, emit_from=)`.

## 14. Different amounts of glow

In my Faraday rotation clip, the light is brightest. The electrons are in between, and pulse out of step with each other so they shimmer instead of blinking. The field lines are dim and steady. The one number you should read, the final polarization, pulses slowly so you keep coming back to it. Text never glows much.

**In amanim:** `halo` with different `max_op`, and `pulse(mob, clock, phase=)`.

## 15. Work out where a rotation should start

If something turns, pick a starting angle that keeps it readable the whole way. The polarization in the Faraday clip turns 88°. Starting from vertical, it would have ended up edge-on to the camera. Starting from −78° keeps it facing the camera (at least 0.70 out of 1) the entire time, and the scene checks that.

**In amanim:** `threed.facing`, tried over a range of starting angles.

## 16. Overlap the transitions

Start building the next thing while the last one fades. My first Compton clip had 0.8 s of nothing before its diagrams.

**In Manim:** `LaggedStart(FadeOut(old), build(new), lag_ratio=0.3)`.

## 17. To show something turning, look along its axis

From the side, a rotation looks like something changing size. I watched my first Faraday clip and asked, "it does look like the wave got bigger, is that the intended effect??" It wasn't. The 88.5° turn was showing up as a 16° swing and a 28% change in length.

From ahead of the beam and a little to the side (φ 63°, θ −38°), the same turn shows up as 108°, and the length stays within 18%. I'd picked the first view with a check that the plane never goes edge-on. It passed, and you still couldn't see the turn. So now I check the thing a person has to see, over the whole motion.

**In amanim:** `threed.project`, at each step of the motion.

## 18. Don't freeze things while they fade in

Manim pauses something's updaters while it's being animated. So if a moving wave comes in with `FadeIn`, it stands still for the whole fade, then jumps to where it should have been. I saw that at 0:01, 0:07 and 0:18 in the first Faraday clip. Once I knew what to look for, it was in other clips too.

**In amanim:** `fader(mob, show.get_value)` and `pulse(..., gain=)` fade without pausing anything. `CheckedScene` reports anything that froze.

## 19. One clock for everything

The usual way to make a clock is to add up dt in an updater. Manim gives the first frame of every animation dt = 0, though, so that clock loses a frame each time. One clip had about 25 of these tiny hitches.

`self.clock()` reads the time from the renderer instead. Its updater still has to take `dt`, even though it ignores it, because Manim draws a `wait()` as one frozen frame unless something has an updater that uses time. I learned that after every wait in four clips froze.

## From FloatHeadPhysics

Sections 20 to 28 come from [*I finally understand the Pauli exclusion principle!*](https://youtu.be/S5TCzvfJntA) by FloatHeadPhysics. Before measuring anything, I picked out what stood out to me: the smooth zooms, the see-through objects, the spacey background, the icons and the sound effects.

The channel doesn't say how it's made, so this is a guess from the frames. The diagrams look like Manim, with its default math font and arrow tips, and moves of about 1.2 s. The rest looks like it was done in a video editor: the zooms, the presenter's card, the motion blur and the footage. So maybe what makes it feel so different is everything around the diagrams: a look of its own, and one experiment that it stays with for half an hour.

## 20. One color for each symbol, everywhere

A₁ is blue, A₂ is magenta and the total is gold: on the arrows, the labels, the equations, and even the numbers, like the 0.6 and 0.1 in "A_T = 0.6 + 0.1". You can match the equation to the picture without searching for anything.

See [21:16](https://youtu.be/S5TCzvfJntA?t=1276) and [25:53](https://youtu.be/S5TCzvfJntA?t=1553). In the spiral at [13:27](https://youtu.be/S5TCzvfJntA?t=807), each little arrow has the color of its path.

**In amanim:** choose a color for each symbol once, and give the same `t2c` map to every equation.

## 21. Stay with one experiment

The same two sources, two scatterers and two detectors carry the argument from 2:19 to 29:06, and each step changes one thing. When only part of it is running, the rest dims to about 20% and stays where it was ([6:10](https://youtu.be/S5TCzvfJntA?t=370)). You only have to learn the picture once.

## 22. Put the cases side by side, then change a number

The climax is a table ([25:53](https://youtu.be/S5TCzvfJntA?t=1553)). Each column is a case (not identical, symmetric, antisymmetric), and each row is a step. Then one input changes, from 36% and 1% to 16% and 16%, and every column updates. By the time you see 0%, you already trust the table.

At [27:55](https://youtu.be/S5TCzvfJntA?t=1675), though, one column has the new arrows with the old equation for a moment. That's easy to do when numbers are typed in by hand.

**In Manim:** make a function that builds a column from its inputs, and calculate the text from them too.

## 23. Leave the wrong answer up

The answer you'd guess (37%) gets worked out completely and marked with a red ✗. It stays on screen, and later it turns into a green ✓ for the one case where it's right ([4:33](https://youtu.be/S5TCzvfJntA?t=273)). Your own guess ends up being part of the argument.

**In amanim:** the `bad` and `good` colors.

## 24. Separate the content from the camera

The content moves to a beat. The gears for spin turn for about 1.2 s, once every 2.1 s ([42:44 to 44:30](https://youtu.be/S5TCzvfJntA?t=2564)). Since they stop between turns, you can count them.

The camera does its own thing: it zooms in to about 1.6× in 0.8 s, holds for 1.7 s and comes back ([20:20](https://youtu.be/S5TCzvfJntA?t=1220)). I think the zooms feel smooth because they're short and always return to the whole picture.

**In amanim:** `CheckedZoomScene`. Peek, hold, and come back.

## 25. Draw a probability as a cloud of points

The orbitals are thousands of faint dots, drawn again every frame, so the cloud shimmers ([32:55](https://youtu.be/S5TCzvfJntA?t=1975)). Where two clouds with the same spin overlap, it glows red.

**I'd like to add** a `density_cloud` that samples the dots from the real |ψ|².

## 26. Icons that belong with the drawing

The detectors, the phone, the candle and the gears are all line drawings with a glowing outline and a see-through fill of the same color, about 20 to 30%. Their lines are as thick as the arrows, so it all looks like one drawing ([43:17](https://youtu.be/S5TCzvfJntA?t=2597)).

**I'd like to add** a small set of these: a detector, a source, an antenna, a laser cavity.

## 27. Start from something real

At [33:11](https://youtu.be/S5TCzvfJntA?t=1991), there's footage of a finger getting close to a wall. The cuts get faster (3.5 s, 0.7 s, 0.4 s) as it dives down to the electron clouds. The belt trick ([41:28](https://youtu.be/S5TCzvfJntA?t=2488)) is filmed, too, because the real belt is more convincing than a drawing.

I'd like to try this with something from a lab, like a Helmholtz coil.

## 28. The same background every time

Every animated shot is navy in the middle and nearly black at the corners, with a soft violet glow at the upper right and some faint specks. I think that does a lot to make it recognizable.

ETHEREAL has the dark corners and the cool tint. I haven't decided about a colored glow.

## 29. Show what a particle absorbs

When a particle takes in energy, it gets brighter, whiter and a little bigger, and it gets pushed the way the momentum came in. While it's holding the energy, it hums. When it lets go, it calms down. The brightness follows the energy it has, so you can watch energy being conserved.

In my Compton clip, the electron flares as the photon flows in, and leaves with about a third of that glow at 60°. There's no extra delay, because Compton scattering doesn't have one. An atom does hold on to the energy for a while, so that delay should come from an exponential.

**In amanim:** `react`, `energy_held`, `Flare` and `compton_steps`. Every flare is also a good place for a sound.

## 30. Draw a Feynman diagram in the order things happen

While making the Compton clip, I asked, "should it be drawn along the time axis, so the electron and photon both travel together to a point, hit, then both travel away at the same time?" Drawn that way, the two diagrams look different. In the s-channel, the electron absorbs the photon and then emits one. In the u-channel, it emits the new photon while the first is still on its way, and that's why the photon lines cross.

There's a lot this picture leaves out, so I try to say so:

- Each diagram is one term of the amplitude. The two get added before squaring.
- Read in time, each is also only one of two orderings. The other one makes a pair and annihilates it.
- The electron in the middle is virtual. "The electron holds the energy" (section 29) is a way of reading the s-channel, and nobody can measure it.

**In amanim:** `Diagram.unfold(clock, start=, speed=)`.

## 31. What I found in my own clips

On 2026-12-12 I measured eight of my own. A "hold" means less than 0.2% of the pixels were changing. Here are six of them:

| Clip | Time spent holding |
|---|---|
| Compton | 0% |
| Faraday rotation | 26% |
| Gauss's law | 64% |
| Fourier | 79% |
| Laplace | 80% |
| Helmholtz | 81% |

The ones that feel alive to me hold for less than a third of the time. The best moments were all several things following one number, like the coils sliding apart while the uniform region changes shape (Helmholtz, 17.5 to 24 s). Simple changes took 0.8 to 1.5 s.

What didn't work, and what I do now:

- **Turning sticks into a curve** with `ReplacementTransform` sprayed lines everywhere for a frame. I use a tracker when the shapes are that different.
- **Switching Fourier sums every 0.4 to 0.8 s** stuttered. Changes should take 0.2 to 0.3 s, or be at least 0.8 s apart.
- **Moving things behind a panel that's 82% solid** looked like a still picture. If it's supposed to feel alive, you have to be able to see it move.
- **The Laplace camera** lurched at the start, and tilted before the surface had any height, so the move didn't explain anything. Then it didn't move for about 30 s.
- **The Compton collision** only filled 9 to 22% of the frame's width. The main thing should fill at least 30% while it's happening.
- **Captions** faded into each other in the same spot and came in seconds late, and the vignette made them hard to read (about 3.3 to 1).
- **Things overlapped:** numbers on a formula, field lines through a caption.

The motion rules in [the skill](claude-skill/amanim/SKILL.md) come from this list.

## What I'm still wondering

- **Is regular Manim enough?** ManimGL has real shaders and a GPU camera. I'd want to remake a clip in it before deciding to switch.
- **Which fonts?** FloatHeadPhysics uses a serif that looks like Garamond with Manim's usual math font, and I think a serif goes with the math better.
- **Do their sounds land exactly on the moves?** I'd like to plot the two together and see. In my Compton clip, the photon scattered at 60° sounds a perfect fifth below the one that came in, and that's just the ratio of their frequencies!
