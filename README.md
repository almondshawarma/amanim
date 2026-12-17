# amanim

**Physics animations in [Manim](https://www.manim.community/), where the motion is calculated and the timing follows your voice.**

I kept writing the same pieces every time I animated something, whether the arrows of a field, the path of a charge, a photon wiggling its way along a line. Now, I put them here once they work, so the next animation can start a just a little bit further along. The name is just Aman (my name) + Manim.

![Two readings of one script side by side, one slow and one quick. In each, a grid of 196 atoms decays and a graph counts them. The pictures change with each voice, and both graphs fall at the same rate.](examples/decay/decay.gif)

*I read the same script twice, slowly and then quickly. The animation waits for me, but the atoms keep their half-life of three seconds both times.*

## Try it

You need [uv](https://docs.astral.sh/uv/) and LaTeX ([MiKTeX](https://miktex.org/) on Windows, or TeX Live).

```
git clone https://github.com/almondshawarma/amanim
cd amanim
uv run --extra sound manim -pql examples/decay/decay.py Decay
```

It takes a couple of minutes, and then those atoms will open in your video player.

To start your own, save this as `four_charges.py`:

```python
from manim import BLUE, Create, Scene
from amanim import coulomb_field, vector_field_arrows

class FourCharges(Scene):
    def construct(self):
        field = coulomb_field([([-1.5, 0], +1), ([1.5, 0], +1), ([0, 1.5], -1), ([0, -1.5], -1)])
        self.play(Create(vector_field_arrows(field, color=BLUE)))
```

and run `uv run manim -pql four_charges.py FourCharges`. Every arrow comes from Coulomb's law. Near the middle, it's the same saddle shape a Paul trap uses to hold an ion!

## How the voice part works

Take one line from the decay video, "Every sound you hear is one atom decaying."

1. In the scene, I write `self.line("Every sound you hear is one atom decaying.")` where I want to say it.
2. I read the whole script out loud and record it. [Kairos](https://github.com/almondshawarma/kairos) then writes down when each word starts and ends.
3. amanim finds that line in the recording, and renders the scene again with the line lasting as long as I took to say it.
4. Drawing a graph stretches to fill that time. The decay runs on its own clock, so it keeps its real speed.

You also get captions, sound effects made from the same numbers, and a timeline for [DaVinci Resolve](https://www.blackmagicdesign.com/products/davinciresolve).

## What isn't working yet

- I've only tried the voice timing with my own voice.
- I haven't opened the timeline in Resolve yet, only checked the file.
- The Feynman diagrams can't draw loops.

## Where to go next

| If you want to | Start with |
|---|---|
| Fit an animation to your voice | [Using your voice](docs/voice.md) |
| Use your own colors and fonts | [Making a brand](docs/brands.md) |
| See everything that's in here | [The modules](docs/modules.md) |
| Think about why some animations feel right | [Taste](TASTE.md) |
| Make a video with Claude | [The skill](claude-skill/amanim/SKILL.md) |

## Thanks

This is all built on [Manim Community](https://www.manim.community/), which grew out of the library Grant Sanderson wrote for 3Blue1Brown. Claude was used to write some of the code and the tests.

## License

[MIT](LICENSE)
