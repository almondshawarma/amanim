# The modules

Everything that's in here, grouped by what you'd want it for. Each file's docstrings have the details. Every color and font is an argument, so nothing assumes my brand.

## Fields and charges

**`fields.py`** draws fields from their sources. `coulomb_field`, `gravity_field` and `quadrupole_field` give you a function of position, and then:

- `vector_field_arrows` draws a grid of arrows, longer and brighter where the field is stronger
- `field_lines` follows the field with RK4, starting from `ring_seeds` or `charge_seeds`
- `coulomb_potential` and `equipotentials` draw equipotentials, flat or lifted up into a surface (this one needs `--extra contours`)
- `surface_crossings` and `net_crossings` count field lines through a closed surface, for Gauss's law

**`magnetostatics.py`** adds up the Biot-Savart law over the pieces of a coil: `loop`, `helmholtz`, `biot_savart`, `loop_axis_field`, `uniform_region`.

**`particles.py`** moves charges with the Boris pusher (`boris`), and has the ideal Penning trap: `penning_E`, `penning_frequencies`, `penning_modes`.

**`motion.py`** has `lorentz_path`, the path of a charge in any E and B, including ones that change with time. It also has `roll_in_potential`, `bounce_y`, `motion_trail`, and `settle`, for a move that starts fast and lands slowly.

**`circuits.py`** has `resistor`, `cell` and `wire`, solves the network for you (`branch_currents`), and moves dots along each wire at a speed that follows its current (`flow_dots`).

## Waves, plasma and particles

**`waves.py`** has `sine_path`, a wave with an exact wavelength that can be tied to a point, and `wave_packet`, a photon that can flow into or out of whatever absorbs or emits it.

**`spectral.py`** does Fourier series as projections (`fourier_coefficients`, `partial_sum`), and the spectrum of a signal (`spectrum`, `peak_frequencies`).

**`plasma.py`** has waves in a cold plasma along B, from Chen section 4.18: `plasma_frequency`, `cyclotron_frequency`, `n_rl`, `cutoffs`, and Faraday rotation, both exact (`faraday_angle`) and for short wavelengths (`rotation`).

**`scattering.py`** has Compton scattering: `compton_lambda`, `compton_recoil`, `compton_energies`.

**`reaction.py`** makes a particle show the energy it's holding. `react` flares it when it absorbs something and calms it down when it lets go.

**`feynman.py`** draws Feynman diagrams. `diagram` builds one from its vertices and edges, or you can use the lines by themselves: `fermion`, `photon`, `boson`, `gluon`, `scalar`. `Diagram.unfold` draws it in the order things happen, and `Diagram.flow` sends light along the lines.

## Graphs and 3D

**`plots.py`** has `plot_axes`, `live_graph` (a graph that redraws as its parameters change), `phase_portrait`, and the Mathieu stability diagram for a Paul trap (`mathieu_diagram`).

**`threed.py`** works out where the camera should go. `oblique_view` shows a plane as a plane, `edge_on_view` shows a right angle as 90 degrees, `clear_view` keeps vectors from hiding behind each other, and `orbit_to` turns until it gets there. Its shapes (`vec3`, `plane_patch`, `axes_3d`, `wireframe`) are much faster to render than Manim's own. An `Arrow3D` took about 400 times as long as `vec3`.

**`desmos/`** reads a Desmos graph and turns its math into numpy, so a graph you've already made can become a scene:

```
uv run python -m amanim.desmos <link>
```

Add `--code` for something to paste into a scene. It keeps the sliders, folders, notes and camera, and tries to guess what the graph is showing.

## The look

**`glow.py`** has `glow`, `halo`, `pulse`, `breathe`, `fader` (fades something without freezing it) and `depth_plate` (a blurred background).

**`post.py`** goes over a finished video and adds bloom, a little color fringing, a vignette and grain: `uv run python -m amanim.post in.mp4 out.mp4 --look ethereal`. There's a calmer `soft` look, too.

**`brands.py`** loads and checks a set of colors. See [Making a brand](brands.md).

**`palette.py`** has the math behind those checks: `contrast_ratio`, `delta_e` for how different two colors look, and `simulate_cvd` for color blindness.

**`compositing.py`** has `world_point_track`, which saves where a point is on screen in every frame, so something from Blender can be lined up with it.

## Making the video

**`scene.py`** has `CheckedScene`, a Manim scene that tells you when text overlaps or runs off the frame, when a still comes out empty, and when an animation freezes something that should be moving. `CheckedScene3D` and `CheckedZoomScene` do the same for a moving camera.

**`render.py`** renders a scene in every theme, one at a time. **`voice.py`** and **`retime.py`** fit it to a recording. See [Using your voice](voice.md).

**`sound.py`** makes sound effects, quiet music and the final mix, all from code (this one needs `--extra sound`). `rain` plays one small sound for each event in a simulation, so you're hearing the data.

**`cues.py`**, **`sfx.py`** and **`fcpxml.py`** write what an editor needs: markers, captions, chapters, sound on separate tracks, and a timeline for DaVinci Resolve.

## How the physics is checked

Each of these is tested against something I can work out another way:

| Module | Checked against |
|---|---|
| `motion.py` | The parabola in a uniform field, a velocity selector, and the cyclotron radius |
| `particles.py` | Energy conservation, the cyclotron frequency, and the Brown-Gabrielse invariance theorem |
| `magnetostatics.py` | The field on a loop's axis, the center of a Helmholtz pair, and zero divergence |
| `spectral.py` | Orthogonality, 4/(πk) for a square wave, Parseval's theorem, and the Gibbs overshoot |
| `plasma.py` | 8.98√n Hz, 28.0 GHz per tesla, the cutoffs and the resonance, and about 21° for a far-infrared beam through a tokamak |
| `scattering.py` | Energy and momentum conservation, at five angles and three wavelengths |
| `plots.py` | The known series for the edges of the Mathieu diagram |
| `threed.py` | Manim's own 3D camera |
| `desmos/` | 167 values that Desmos computed, over 38 of my graphs |

To run the tests:

```
uv run --extra contours --extra dev pytest
```

## What I'd like to add

- Dipole fields, and a Paul trap's field as it oscillates (`lorentz_path` can already use one)
- Feynman diagrams with loops and momentum arrows
- Orbits, pendulums and springs
- Blur that depends on distance, and a faster bloom
- Matching Manim's camera to Blender's
