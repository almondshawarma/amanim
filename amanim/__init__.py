"""
amanim — brand-agnostic Manim technique (aman + manim).

Genuinely-calculated fields, equipotentials, charged-particle trajectories,
Feynman diagrams (lines, a builder, motion), a post pass for the look (bloom), waves with a real wavelength, natural motion, and a
Blender/Resolve compositing bridge. Never imports brand tokens; every colour and
font is an argument, so the look stays yours while the technique is shareable.
"""

from .fields import (
    coulomb_field, gravity_field, coulomb_potential, quadrupole_field,
    vector_field_arrows, field_lines, ring_seeds, charge_seeds, equipotentials,
    surface_crossings, net_crossings, contour_paths,
)
from .glow import glow, halo, depth_plate, fader, pulse, pulse_factor, breathe
from .waves import sine_path, wave_packet
from .scattering import compton_lambda, compton_recoil, compton_energies, compton_steps
from .reaction import react, energy_held, flare_envelope, shake_offset, hum_wave, Flare
from .feynman import (
    fermion, photon, boson, gluon, scalar, vertex, diagram, Diagram, Edge, line_for, label_spot, ride, spark, flash,
)
from .motion import (
    bounce_out, bounce_y, motion_trail, roll_in_potential, lorentz_path, house_ease, settle,
)
from .compositing import world_point_track, project_world_point, smoothstep
from .threed import (
    View, view_direction, view_from, project, nudge, apparent_angle, facing, oblique_view, edge_on_view, clear_view,
    orbit_to,
    plane_basis, plane_patch, line_through, right_angle_3d, vec3, axes_3d, split_parallelogram, wireframe,
    height_wireframe, vector_field_3d, grid_points,
)
from .palette import contrast_ratio, delta_e, confusable, luminance, simulate_cvd, cvd_delta_e
from .circuits import resistor, cell, wire, flow_dots, branch_currents
from .plots import plot_axes, live_graph, rk4, phase_portrait, mathieu_trace, mathieu_stable, mathieu_diagram

__version__ = "0.4.0"

# Manim plugin hook: nothing to auto-inject (import what you need explicitly).
__all__ = [
    "coulomb_field", "gravity_field", "coulomb_potential", "quadrupole_field",
    "vector_field_arrows", "field_lines", "ring_seeds", "charge_seeds", "equipotentials",
    "surface_crossings", "net_crossings", "contour_paths",
    "glow", "halo", "depth_plate", "fader", "pulse", "pulse_factor", "breathe", "sine_path", "wave_packet",
    "compton_lambda", "compton_recoil", "compton_energies", "compton_steps",
    "react", "energy_held", "flare_envelope", "shake_offset", "hum_wave", "Flare",
    "fermion", "photon", "boson", "gluon", "scalar", "vertex", "diagram", "Diagram", "Edge", "line_for", "label_spot",
    "ride", "spark", "flash",
    "bounce_out", "bounce_y", "motion_trail", "roll_in_potential", "lorentz_path", "house_ease", "settle",
    "world_point_track", "project_world_point", "smoothstep",
    "View", "view_direction", "view_from", "project", "nudge", "apparent_angle", "facing", "oblique_view", "edge_on_view",
    "clear_view",
    "orbit_to", "plane_basis", "plane_patch", "line_through", "right_angle_3d", "vec3", "axes_3d", "split_parallelogram",
    "wireframe", "height_wireframe", "vector_field_3d", "grid_points",
    "contrast_ratio", "delta_e", "confusable", "luminance", "simulate_cvd", "cvd_delta_e",
    "resistor", "cell", "wire", "flow_dots", "branch_currents",
    "plot_axes", "live_graph", "rk4", "phase_portrait", "mathieu_trace", "mathieu_stable", "mathieu_diagram",
]
