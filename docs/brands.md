# Making a brand

A scene asks for a color by its job, like `BRAND.color("flow")` for a field. The actual colors live in a small file next to the scene, so the same scene can render in a light theme, a dark one, or your school's.

## 1. Write the file

Save this as `brand_night.py`, next to your scene:

```python
MODE = "dark"
PALETTE = {
    "bg": "#0B1020",        # the background
    "ink": "#F2EEE6",       # text
    "muted": "#A9B0C0",     # captions and axes
    "accent": "#FFB454",    # the one thing to look at
    "flow": "#5CC8FF",      # fields, and anything that moves
    "warm": "#FF8A5C",
    "struct": "#3A4358",    # the quiet parts of a drawing
    "good": "#7BD88F",      # the answer, or outward
    "bad": "#FF6B81",       # the mistake, or inward
    "second": "#C9A0FF",    # a second charge, or a second vector
}
```

You can also set `FONTS`, `TEX_PREAMBLE` (LaTeX packages, so the math matches your text), `SERIES` for plot lines, and `RAMPS` for colors that show how strong something is.

## 2. Check it

```
uv run python -c "from amanim.brands import load_brand, report; print(report(load_brand('night')))"
```

It checks that:

- text has a contrast of at least 4.5 to 1 with the background, and lines at least 3 to 1
- plot colors look different from each other, including to someone with red-green color blindness
- official colors are exactly the published ones, if you list them in `OFFICIAL`

It can't tell you if it's pretty, so render something and look.

## 3. Use it

```python
from amanim.brands import use_brand
from amanim.scene import CheckedScene

BRAND = use_brand("night")

class MyScene(CheckedScene):
    look = BRAND.look(log_prefix="VID")
```

With `use_brand()` and nothing inside, the scene uses whatever `AMANIM_BRAND` is set to. That's how one file renders in every theme:

```
uv run python -m amanim.render scene.py MyScene --themes night day --quality qh --out renders --prefix VID --brand-path .
```

Keep brand files with your project instead of in this repo.
