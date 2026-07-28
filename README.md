# amanim

Brand-agnostic **technique** for physics animation in [Manim](https://www.manim.community/):
genuinely-calculated fields, equipotentials, Feynman-diagram primitives, natural
motion, and a Blender/Resolve compositing bridge.

`amanim` = aman + manim. Distribution and import name are both `amanim`.
> Check PyPI before publishing (`manim-physics` is a *different*, pre-existing project).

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
| Tokens (colours, fonts, timings) | `brand.py` (private, per project) | — |
| **Technique** (this repo) | `amanim/` | **No** |
| Glue (`BaseScene`, binds tokens → technique) | `theme.py` (per project) | Yes |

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

**Shipped (v0.1):**

- **`fields.py`** — `coulomb_field`, `gravity_field`, `coulomb_potential`,
  `quadrupole_field`; visualizers `vector_field_arrows` (grid, length+opacity ∝ |E|),
  `field_lines` (RK4-integrated streamlines), `ring_seeds`, `equipotentials`
  (matplotlib contours, flat *or* lifted to height for the "map = surface skeleton"
  reveal).
- **`glow.py`** — `glow` (tunable `spread`: fat bloom for a spark, thin rim for a
  planet), `breathe` (dt-updater pulse that runs through other plays).
- **`feynman.py`** — `fermion`, `boson` (sine propagator), `vertex`.
- **`motion.py`** — `bounce_out`, `bounce_y` (analytic gravity+restitution),
  `motion_trail`, `roll_in_potential` (numeric damped descent on any V).
- **`compositing.py`** — the Blender/Resolve bridge. `world_point_track` exports the
  per-frame screen position + apparent size of a fixed world point across a
  `MovingCamera` move to CSV, so a Blender plate can be tracked onto a Manim render.
  amanim writes the handoff; a pipeline (mbr) reads it — no code dependency.

**Planned (the eventual extent):**

- `fields.py` → `dipole_field`/`multipole`, `potential_surface` (Surface coloured
  by value), field-magnitude heatmap, a **time-dependent field** wrapper (the
  oscillating RF quadrupole), and a **Lorentz tracer** integrating `q(E + v×B)`
  (cyclotron + trap orbits — straight to TAMUTRAP).
- `feynman.py` → `gluon` (coil), distinct `photon`, dashed ghost, a
  **`FeynmanDiagram`** layout builder (vertices + legs + auto-labels + momentum
  arrows), and presets (`beta_decay`, Compton, …).
- `motion.py` → `drop_in` (squash-and-stretch bouncer), `orbit` (Kepler),
  `pendulum`, `spring`, `along_path` with easing.
- `compositing.py` → add Manim↔Blender camera-pose matching (export the scene's
  camera to a `scene_spec.yaml` camera block) alongside the shipped `world_point_track`.
- `scene_bases.py` → un-branded titled/eyebrow scene mixins (font/colour as args),
  a `face_on → tilt` 3D-reveal helper, HUD-fixed-to-frame helpers for
  `MovingCameraScene`.
- `plots.py` → stylised `Axes` presets, phase-space, and a **Mathieu stability
  diagram** (the a–q plane) — accelerator-specific.

## Install

```bash
pip install -e ".[contours]"     # editable; contours extra pulls matplotlib
```

## Migration note (honest)

Harvest, don't architect. The Paul-trap video scenes keep their local copies of
these helpers until each module here is stable; move a scene onto `amanim` only
once its function has settled. Don't let packaging eat the deadline.

## License

MIT — technique should be free to reuse.
