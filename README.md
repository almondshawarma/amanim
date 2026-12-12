# amanim

Brand-agnostic **technique** for physics animation in [Manim](https://www.manim.community/):
genuinely-calculated fields, equipotentials, trajectories and scattering kinematics,
Feynman diagrams that move, a post pass for a glowing look (bloom), natural motion, and
a Blender/Resolve compositing bridge.

`amanim` = aman + manim. Distribution and import name are both `amanim`.
> Check PyPI before publishing (`manim-physics` is a *different*, pre-existing project).

**[TASTE.md](TASTE.md)** is the other half: what makes this work look right, learned by taking apart animations
Aman admires (credited, timestamped), and which amanim function does each thing.

## Why this exists

Two principles:

1. **Technique is public, tokens are private.** A field-arrow engine or a Feynman
   builder is reusable *technique*; your palette and fonts are *tokens*. They live
   in different places. This library takes every colour and font as an **argument**
   and never imports a brand module — so the look stays yours while the method is
   shareable.
2. **Calculate what you teach; fake the set dressing.** The field, its lines, the
   equipotentials, the particle's path — computed. The glow, the haze, a planet's
   spin — faked, because nobody learns physics from a halo.

### The layering

| Layer | Lives in | Brand-coupled? |
|---|---|---|
| Tokens (colours, fonts, timings) | `brand.py`, `brand_<name>.py` (private, per project) | — |
| **Technique** (this repo) | `amanim/` | **No** |
| **What a brand is, and whether it reads** | `amanim/brands.py` | **No**: roles, not values |
| Glue (binds tokens → technique) | `theme.py`, mnemosyne's `mn_style.py`, or one `use_brand()` line | Yes |

`amanim.brands` knows the *shape* of a brand (the roles `bg ink muted accent flow warm struct`, teaching semantics,
two ramps, five series, fonts and a LaTeX preamble, dark or light) and checks one (text 4.5:1, lines 3:1, series
CIEDE2000 ≥ 20 apart and ≥ 10 for protan and deutan viewers, a third party's official colours unmodified). It never
holds a brand's values: those stay in the project's token files. Switching brands is one name:

```python
from amanim.brands import use_brand
from amanim.scene import CheckedScene

BRAND = use_brand()            # AMANIM_BRAND=dark, or use_brand("light"); finds brand_dark.py

class RingField(CheckedScene):
    look = BRAND.look(log_prefix="VID")   # colours, sizes, the TeX template, how reports are labelled
```

A scene imports both and passes tokens into technique:

```python
from amanim import coulomb_field, vector_field_arrows, glow
from theme import THEME                       # your private tokens

E = coulomb_field([([-1.5, 0], +1), ([1.5, 0], +1),   # the four-rod
                   ([0, 1.5], -1), ([0, -1.5], -1)])   # Paul-trap quadrupole
arrows = vector_field_arrows(E, color=THEME.flow, skip=[((1.5, 0), 0.3)])
```

## The genuinely-calculated payoff

One field function, every scene. Sources are an argument, so the *same* engine
draws a lone charge, a dipole, gravity, and the quadrupole — and the quadrupole's
field **is** the Paul-trap saddle (verified: `E_x` restoring, `E_y` anti-restoring
near the axis). The gravity-analogy scene and the trap core stop being separate
code.

## Modules

**Shipped (v0.3):**

- **`fields.py`** — `coulomb_field`, `gravity_field`, `coulomb_potential`,
  `quadrupole_field`; visualizers `vector_field_arrows` (grid, length+opacity ∝ |E|),
  `field_lines` (RK4-integrated streamlines), `ring_seeds`, `equipotentials`; Gauss counting with
  `surface_crossings` / `net_crossings` (signed crossings of a closed surface) and `contour_paths`
- **`scene.py`** — scenes that check themselves (moved from mnemosyne's `mn_style.py`, 2026-12-12). `CheckedScene`
  reports text off the frame, on text, on a kept-clear shape or under the size floor; stills that are empty or end
  on a fade; and plays that freeze something moving (`<PREFIX>-LAYOUT`, `-MOTION` lines). It places labels clear
  before drawing them (`place`), keeps one caption (`note`), and runs on the drawn frame's clock (`clock`).
  `CheckedScene3D` and `CheckedZoomScene` do the same through a tilted or zooming camera. The look (colours, sizes,
  log prefix, TeX template) is a `Look`, usually `brand.look()`.
- **`brands.py`** — `Brand`, `load_brand` / `use_brand` (by name or `AMANIM_BRAND`), `check_brand`, `report`,
  `magnitude` and `diverging` colour from the brand's ramps (reversed on a light canvas, so 0 always recedes).
- **`cues.py`** — the Resolve kit (moved from mnemosyne's `scripts/cues.py`). A scene's `cue`, `tone`, `say`
  (voiceover) and `mark` (editor's note) lines become a marker EDL, WAV stems of computed pitches, a timed voiceover
  script that flags lines the picture has no room for, a draft SRT, and chapters:
  `python -m amanim.cues render.log --video Scene.mp4 --out exports/`.
  (matplotlib contours, flat *or* lifted to height for the "map = surface skeleton"
  reveal).
- **`glow.py`** — `glow` (tunable `spread`: fat bloom for a spark, thin rim for a
  planet), `halo` (a glow around any stroke: wider, fainter copies behind it),
  `depth_plate` (a background layer out of focus, in vectors: faint copies spread over a
  disc, for deep-space parallax), `pulse(mob, clock)` (a brightness pulse that keeps each
  layer's share; out-of-phase pulses make a group shimmer; `gain=` fades it), `pulse_factor`
  (the same factor, for inside an always_redraw), `fader(mob, gain)` (fade a *moving* mobject
  through a tracker: FadeIn would freeze its updaters, TASTE 18), `breathe` (dt-updater size
  pulse).
- **`post.py`** — the look, as a pass over finished frames: multi-scale **bloom** (bright
  parts count as brighter than white, `gain`, so thin strokes glow), lateral chromatic
  aberration, vignette, film grain, and a cool lift of the blacks. Looks: `ETHEREAL`, `SOFT`,
  `NONE`. `python -m amanim.post in.mp4 out.mp4 --look ethereal` (or a PNG); about 0.1 s a
  frame at 720p. Pure numpy, tested on synthetic frames. Cairo can't add light, so this is
  where the glow of ManimGL-shader work (Arithmetes) comes from here; a scene asks for it
  with `"look": "ethereal"` in mnemosyne's CLIP block.
- **`feynman.py`** — lines: `fermion` (arrow at the *middle*, textbook-style;
  `antiparticle=True` reverses it), `photon` (wiggle snapped to whole half-waves), `boson`
  (sine by cycle count), `gluon` (a coil: a prolate trochoid, both ends on the axis for any
  `phase`), `scalar` (dashed: the Higgs), `vertex`. A builder: **`diagram`** (named vertices
  and edges; external legs labelled past their free ends, internal lines on the outside),
  with `reveal()` (drawn in time order, each line from its earlier end, a `flash` at each
  vertex as it's reached) and `flow(clock)` (sparks ride fermion lines forward in time,
  antiparticles too, and photon/gluon lines travel), all on one ValueTracker. `ride` and
  `spark` for points of light along any path.
- **`waves.py`** — `sine_path`: a sine along any segment with a *physical* wavelength
  (`snap=False` keeps it exact, e.g. a Compton λ′ = 1.6 λ₀ is drawn 1.6× longer), and a
  `phase` to animate it travelling. `wave_packet`: a photon as a packet (a sine under a
  Gaussian envelope, crests fixed to it), so light that travels reads as a thing going
  somewhere.
- **`scattering.py`** — Compton kinematics in units of λ_C: `compton_lambda` (λ′),
  `compton_recoil` (φ and |p_e|/|p₀|), `compton_energies`. Tested against conservation of
  energy and momentum at five angles and three wavelengths. Harvested from mnemosyne's
  Compton clip.
- **`plasma.py`** — cold-plasma waves along B (Chen §4.18): `plasma_frequency`,
  `cyclotron_frequency`, `n_rl` / `n_squared_rl` (R and L indices), `cutoffs`;
  **Faraday rotation** exact (`faraday_angle`) and in the λ² limit (`faraday_angle_hf`,
  `rotation`, `C_RM` = 2.63×10⁻¹³ from CODATA); fields as half R plus half L
  (`linear_from_phases`, `accumulated_phase` through vacuum → plasma → vacuum,
  `circular_parts`). Tested against the textbook anchors (8.98√n_e Hz, 28.0 GHz/T), the
  cutoffs and resonance, the λ² limit, a tokamak FIR beam (≈21°), and against
  `lorentz_path` for which way the electrons gyrate. Mnemosyne's Faraday clip runs on it.
- **`magnetostatics.py`** — B from currents by the **Biot–Savart** law, summed over a coil's
  straight pieces (midpoint rule): `loop`, `helmholtz`, `biot_savart`, `loop_axis_field`,
  `uniform_region`. Tested against a loop's on-axis field, the Helmholtz centre field, its
  144/125 fourth-order droop, second-order convergence, and ∇·B = 0. Mnemosyne's Helmholtz
  clip runs on it.
- **`spectral.py`** — Fourier analysis as **projection**: `inner` (trapezoid), `basis`,
  `fourier_coefficients` (each one an inner product), `partial_sum`, `square_wave`; and for
  sampled signals `hann`, `spectrum` (windowed, zero-padded FFT), `peak_frequencies`
  (parabolic refinement between bins). Tested against orthogonality, 4/(πk), Parseval, and
  the Gibbs constant. Mnemosyne's Fourier clip runs on it; the winter-break DFT builds on it.
- **`particles.py`** — the **Boris pusher** (`boris`: |v| exact in a magnetic field for any
  step) and the ideal **Penning trap** (`penning_E`, `penning_frequencies`, `penning_modes`:
  the motion as three eigenmotions). Tested against energy conservation, the cyclotron
  frequency and sense, the Brown–Gabrielse invariance theorem, the three frequencies
  recovered from a Boris trajectory's spectrum, and the modes' sum against Boris.
  Mnemosyne's Penning clip runs on it.
- Waves are **tied to what they touch**: `sine_path(pin=)` puts a node at a pinned end (a
  rope tied to a wall), and `wave_packet(absorb_at=, emit_from=)` lets a packet flow into or
  out of a point.
- **`motion.py`** — `bounce_out`, `bounce_y` (analytic gravity+restitution), `settle` (fast out, long
  settle: the motion-design ease, against 3b1b's symmetric `smooth`),
  `motion_trail`, `roll_in_potential` (numeric damped descent on any V), and
  **`lorentz_path`**: a charged particle's trajectory from dv/dt = (q/m)(E + v×B),
  RK4, with fields constant, f(r), or f(r, t) — velocity selectors, cyclotron orbits,
  beam bending. Tested against the analytic parabola, E/B selection, and the
  cyclotron radius (`tests/test_physics.py`).
- **`threed.py`** — 3D views you compute instead of guess: `oblique_view(normal)` (a plane shows
  as a plane), `edge_on_view(normal, line_dir)` (the one view where their right angle is drawn
  as 90°), `oblique_view(normal, show=[...])` (and these vectors drawn clearly), `clear_view(*vectors)`
  (no two stacked on one screen line), `orbit_to` (an orbit that stops on a computed view), `nudge`
  (move a facing label on screen), `apparent_angle`, `facing`. Cheap
  VMobject shapes for a moving 3D camera: `plane_patch` (with the grid that makes a tilt read),
  `line_through`, `right_angle_3d`, `vec3` (a Line with a crossed tip: ~1/440 of Arrow3D's render
  cost), `axes_3d`, `split_parallelogram`, `wireframe`/`height_wireframe` (instead of a Surface),
  `vector_field_3d`. Tested as geometry against ManimCE's ThreeDCamera (`tests/test_threed.py`).
- **`palette.py`** — `contrast_ratio` (WCAG), `delta_e` (CIEDE2000, tested against Sharma et al.),
  `confusable`: which colour roles can carry different things on screen; `simulate_cvd` / `cvd_delta_e`
  (Machado 2009 protan, deutan, tritan): whether a colour-blind viewer can still tell them apart.
- **`circuits.py`** — `resistor`, `cell` (harvested from mnemosyne's mesh-matrix clip), `wire`,
  `branch_currents` (solve a resistor network from its incidence matrix: AᵀCA x = AᵀCb), and
  `flow_dots` (dots that move along a wire at a speed ∝ the current through it).
- **`plots.py`** — `plot_axes` (a quiet Axes preset with its labels), `live_graph` (f(x, *params) redrawn
  from ValueTrackers), `rk4` and `phase_portrait` (solved trajectories, not sketches), and the **Mathieu
  stability diagram**: `mathieu_trace`/`mathieu_stable` (Floquet: |trace| < 2 over one drive period, a whole
  grid integrated at once) and `mathieu_diagram` (the stable region as filled polygons). Tested against the
  series for the region's edges (q ≈ 0.908 at a = 0; a0, b1 in q) and 2 cos(π√a) with no drive.
- **`desmos/`** — a Desmos graph's math as numpy, and what the graph is doing. `read(source)` takes a link
  or hash (fetched from Desmos), `Calc.getState()`, or the quoted string the console prints, and writes every
  `name = number` as a parameter on `p` (bind a ValueTracker and everything follows), every definition as a
  function (one that reads an undefined variable is a function of it, as in Desmos), every drawn thing as a
  `Drawn` (point, curve, surface, polar, vector, polygon, implicit, tone, readout), and a 3D graph's camera as a
  `View`. Σ, Π, ∫, `f'`, list comprehensions, chained inequalities, `P.x`, `×` and `·` on points follow
  Desmos's grammar (Σ reaches one product term; ∫ ends at its `dx`; the first `for` variable runs fastest).
  Labels with `${}` live values, folders (hidden ones are optional layers), notes, and images are kept, and
  notebooks read cell by cell with their shared sliders. `storyboard(graph)` names the moves the graph makes
  (morph, reveal, clock, cases, drag, readout, anchor, sound) as sections, captions and questions, and flags
  typed constants that are near but not a CODATA value (1.6·10⁻¹⁹). `python -m amanim.desmos <link>` prints the
  brief; `--code` the block to paste into a scene; `--history` the graphs it was forked from; `--save` keeps
  the state. Tested against 38 of the graphs in Aman's account: 167 values Desmos itself computed
  (`tests/fixtures/desmos/corpus/_oracle.json`), its grammar, and its drawing of the axes.
- **`compositing.py`** — the Blender/Resolve bridge. `world_point_track` exports the
  per-frame screen position + apparent size of a fixed world point across a
  `MovingCamera` move to CSV, so a Blender plate can be tracked onto a Manim render.
  amanim writes the handoff; a pipeline (mbr) reads it — no code dependency.

**Planned (the eventual extent):**

- `fields.py` → `dipole_field`/`multipole`, `potential_surface` (Surface coloured
  by value), field-magnitude heatmap, a **time-dependent field** wrapper (the
  oscillating RF quadrupole) — which `lorentz_path` already accepts as f(r, t), so
  RF trap orbits are one field function away.
- `feynman.py` → curved propagators (loops, a self-energy bubble), momentum arrows, ghost lines, and
  presets (`beta_decay`, Compton, pair annihilation, …).
- `post.py` → depth of field from a depth layer, and a faster bloom (it's numpy; a GPU or
  ManimGL shader route is the bigger step).
- `motion.py` → `drop_in` (squash-and-stretch bouncer), `orbit` (Kepler),
  `pendulum`, `spring`, `along_path` with easing.
- `compositing.py` → add Manim↔Blender camera-pose matching (export the scene's
  camera to a `scene_spec.yaml` camera block) alongside the shipped `world_point_track`.
- `scene_bases.py` → un-branded titled/eyebrow scene mixins (font/colour as args),
  a `face_on → tilt` 3D-reveal helper, HUD-fixed-to-frame helpers for
  `MovingCameraScene`.
- `plots.py` → the Paul trap's combined diagram (radial and axial (a, q) both stable, a_z = −2a_r,
  q_z = −2q_r), and a Bode plot.

## How it's used

amanim is the technique layer of Aman's clips. mnemosyne renders scenes in a sandbox on his Obelisk and publishes
them on `/watch` (its `mnemosyne-clips` skill, and `docs/learn-and-make.md` for the whole loop).
- **Scenes import amanim** for everything calculated. A render records amanim's commit.
- **`"look": "ethereal"`** in a scene's CLIP block puts the render through `post.ETHEREAL`.
- **Reusable code grows here.** A scene marks a helper `# harvest:`; once it settles, it moves into amanim with a
  test. Compton's kinematics went that way.
- **Taste grows in [TASTE.md](TASTE.md).** Each dissection of a video he admires adds a finding, and the function
  that does it.

Tests: `uv run --no-project --python 3.12 --with manim==0.21.0 --with pytest --with matplotlib python -m pytest`.

## Install

```bash
git clone https://github.com/almondshawarma/amanim
cd amanim
uv sync --extra contours --extra dev     # or: pip install -e ".[contours]"
uv run pytest                            # about 230 tests, under a minute
```

The `contours` extra adds matplotlib, which the equipotentials need. You don't need a `theme.py` to try it: every
function takes plain colours, so the quadrupole above works with `color="#7fd4ff"` in place of `THEME.flow`.

## Migration note (honest)

Harvest, don't architect. The Paul-trap video scenes keep their local copies of
these helpers until each module here is stable; move a scene onto `amanim` only
once its function has settled. Don't let packaging eat the deadline.

## License

MIT — technique should be free to reuse.
