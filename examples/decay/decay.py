"""A hundred and ninety-six atoms decay, and you hear each one go. The example for voice-led timing and computed sound.

Render it on its own, and each line gets an estimate of how long it takes to say:

    uv run --with manim==0.21.0 --with-editable ".[sound]" python -m amanim.render examples/decay/decay.py Decay \\
        --themes neutral --quality ql --out renders/decay --kit renders/decay --prefix DEMO

Then read ``renders/decay/decay-read.md`` aloud, save it as ``take.wav``, and the scene follows you:

    uv run --with manim==0.21.0 --with-editable ".[sound]" python -m amanim.retime examples/decay/decay.py Decay \\
        --voice take.wav --log renders/decay/neutral-ql.log --themes neutral --quality qh \\
        --out renders/decay --kit renders/decay --prefix DEMO

Read it slowly and then quickly. What fills a line (the grid arriving, the curve being drawn) takes as long as the line.
The decay doesn't: its half-life is three seconds of the video however you read, so a slow reading simply watches more
of it. The ticks are the decay times themselves (``self.rain``), so the rhythm you hear thinning out is the physics.
"""

import numpy as np
from manim import (DL, DOWN, LEFT, RIGHT, UP, Create, DashedVMobject, DecimalNumber, Dot, FadeIn, LaggedStart, VGroup,
                   VMobject, always_redraw, interpolate_color, linear)

from amanim import plot_axes
from amanim.brands import use_brand
from amanim.scene import CheckedScene

# No brand file: amanim's neutral colours. Yours would be brand_<name>.py beside this file, and AMANIM_BRAND=<name>.
BRAND = use_brand()

N, HALF_LIFE, SPAN = 196, 3.0, 24.0        # atoms, seconds, and the seconds the graph has room for


class Decay(CheckedScene):
    look = BRAND.look(log_prefix="DEMO")

    def construct(self) -> None:
        live, spark, gone = BRAND.color("flow"), BRAND.color("accent"), BRAND.color("muted")
        clock = self.clock()
        # When each atom goes: exponential waiting times, one draw, nothing tuned. Until the decay starts, never.
        wait = np.random.default_rng(1).exponential(HALF_LIFE / np.log(2), N)
        start = [np.inf]

        def age() -> float:
            return max(clock.get_value() - start[0], 0.0)

        atoms = VGroup(*(Dot(radius=0.1, color=live) for _ in range(N))).arrange_in_grid(14, 14, buff=0.18)
        atoms.to_edge(LEFT, buff=0.8).shift(0.45 * UP)

        def recolour(group: VGroup) -> None:
            since = age() - wait                       # seconds since each atom went; negative while it's still there
            for dot, s in zip(group, since, strict=True):
                if s < 0:
                    dot.set_fill(live, 1.0)
                else:                                  # a flash that cools and shrinks into a faint dot
                    k = float(np.exp(-s / 0.22))
                    dot.set_fill(interpolate_color(gone, spark, k), 0.22 + 0.78 * k)
                    dot.set(width=0.2 * (0.6 + 1.5 * k))

        self.line("Here are a hundred and ninety-six radioactive atoms. Any one of them could go next, and nobody can say "
                  "which.")
        self.play(LaggedStart(*(FadeIn(a, scale=0.3) for a in atoms), lag_ratio=0.02), run_time=self.room(2.0))
        self.add(atoms)                                # the plays added each dot; an updater needs its group there
        atoms.add_updater(recolour)

        axes = plot_axes([0, SPAN, HALF_LIFE], [0, N, N / 4], x_length=5.8, y_length=4.2, color=gone, labels=None)
        axes.to_edge(RIGHT, buff=0.6).match_y(atoms)
        lab_n = self.words("atoms left", size=34, color=live).next_to(axes, UP, buff=0.2).align_to(axes, LEFT)
        lab_t = self.words("time, 3 s a mark", size=34, color=gone).next_to(axes, DOWN, buff=0.2).align_to(axes, RIGHT)
        count = DecimalNumber(N, num_decimal_places=0, font_size=72, color=live).next_to(atoms, DOWN, buff=0.45)
        count.add_updater(lambda m: m.set_value(int((wait > age()).sum())).next_to(atoms, DOWN, buff=0.45))

        def steps() -> VMobject:                       # the real count: down by one at each decay
            t = np.sort(wait[wait <= min(age(), SPAN)])
            x = np.concatenate([[0.0], np.repeat(t, 2), [min(age(), SPAN)]])
            y = N - np.concatenate([[0.0], np.repeat(np.arange(len(t)), 2)[1:], [len(t)] * 2])[: len(x)]
            line = VMobject(stroke_color=live, stroke_width=5)
            return line.set_points_as_corners([axes.c2p(a, b) for a, b in zip(x, y, strict=True)])

        self.line("Listen. Every sound you hear is one atom decaying.")
        self.play(FadeIn(axes, lab_n, lab_t, count), run_time=0.7)
        start[0] = self.renderer.time                  # from here it runs at its own rate, whoever is talking
        trace = always_redraw(steps)
        self.add(trace)
        self.finish_line()

        self.next_section("half of what's left")
        self.line("It starts out busy, and then it thins out. Every three seconds, about half of what's left is gone.")
        drops = VGroup(*(DashedVMobject(VMobject(stroke_color=gone, stroke_width=2.5).set_points_as_corners(
            [axes.c2p(0, N / 2**k), axes.c2p(k * HALF_LIFE, N / 2**k), axes.c2p(k * HALF_LIFE, 0)]), num_dashes=24)
            for k in (1, 2, 3)))
        self.play(LaggedStart(*(Create(d) for d in drops), lag_ratio=0.5), run_time=self.room(2.0), rate_func=linear)

        self.line("So you can't predict one atom. But with this many, the count stays close to this curve, and you can "
                  "work that out before you start.")
        curve = axes.plot(lambda t: N * 2 ** (-t / HALF_LIFE), x_range=[0, SPAN], color=spark, stroke_width=4)
        law = self.tex(r"N = N_0\, 2^{-t/T}", color=spark, size=44).next_to(axes.c2p(2.6 * HALF_LIFE, 0.62 * N), RIGHT,
                                                                             buff=0.1)
        self.beats(([Create(curve)], 2.5), ([FadeIn(law, shift=0.2 * DL)], 0.8))
        self.finish_line()
        self.wait(1.2)

        end = self.renderer.time - 0.3
        self.rain(start[0] + wait[wait < end - start[0]], db=-13, pitches=(587.3, 659.3, 880.0, 987.8, 1174.7))
        self.music({"style": "ambient", "chords": [[38, 57, 62, 66], [35, 54, 59, 62]], "chord_s": 7.0,
                    "layers": {"pad": [(0, 0.6), (end, 1)], "drone": [(0, 0.8)], "air": [(0, 0.7)]}}, db=-19)
