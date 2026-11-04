"""
desmos — a Desmos graph's math, as numpy a Manim scene (or a web page) can drive.

Desmos is where an idea gets prototyped: sliders, a parametric surface, a grid that
deforms. This reads the graph's state (a link, ``Calc.getState()``, or the quoted string
the console prints) and writes the same math as Python:

- every ``name = number`` becomes a parameter on ``p`` (a ``Params``). Bind one to a
  ValueTracker (``p.beta = ValueTracker(0.6)``) and everything that reads it follows;
- every other definition becomes a function. A definition that uses a variable it never
  defines (``s`` in ``[1/(s^2+1), ...]``) is a function of that variable, as in Desmos;
- every drawn thing (point, curve, surface, vector, polygon, implicit or polar curve,
  tone, readout) is an ``Item`` with its function, domain, colour, folder and label;
- a 3D graph's camera becomes a ``View``;
- the storyboard names the moves the graph makes (morph, reveal, clock, cases, drag,
  readout, anchor, sound) and lays it out as sections, captions and questions.

Translation is the cheap half: the story is the scene's. The output is a block of math
to paste into a scene (the sandbox renders one file) plus a brief. Anything it can't
translate is listed, never dropped.

    python -m amanim.desmos https://www.desmos.com/3d/dn2q9xaoit        # the brief
    python -m amanim.desmos graph.json --code                           # the block for a scene
    python -m amanim.desmos <link> --history                            # the graphs it was forked from

Checked against Desmos itself (tests/test_desmos*.py): values Desmos computed for every
graph in Aman's account, its grammar (comprehension order, how far Σ reaches), and the
camera as Desmos draws it.
"""

from .fetch import fetch, history, parse_link
from .graph import (DRAWABLE, Definition, Drawn, Folder, Graph, Image, Item, Label, Note, Notebook, Slider, brief,
                    desmos_screen, desmos_view, load, read, read_notebook)
from .latex import CONSTANTS, FUNCS, NotTranslated, Parser, Scope, Tok, emit, ident, names_in, parse, tokenize, walk
from .runtime import (RUNTIME, Params, Point, Polygon, Tone, Vector, _arctan, _coord, _cot, _cross, _csc, _deriv,
                      _factorial, _integral, _length, _max, _min, _ncr, _prod, _sec, _sqrt, _stdev, _sum, comp,
                      distance, drange, idx, join, lst, midpoint, polygon, pt, tone, vector)
from .storyboard import Move, Section, Storyboard, render, storyboard

__all__ = [
    "CONSTANTS", "DRAWABLE", "FUNCS", "RUNTIME", "Definition", "Drawn", "Folder", "Graph", "Image", "Item", "Label",
    "Move", "Note", "Notebook", "NotTranslated", "Params", "Parser", "Point", "Polygon", "Scope", "Section", "Slider",
    "Storyboard", "Tok", "Tone", "Vector", "_arctan", "_coord", "_cot", "_cross", "_csc", "_deriv", "_factorial",
    "_integral", "_length", "_max", "_min", "_ncr", "_prod", "_sec", "_sqrt", "_stdev", "_sum", "brief", "comp",
    "desmos_screen", "desmos_view", "distance", "drange", "emit", "fetch", "history", "ident", "idx", "join", "load",
    "lst", "midpoint", "names_in", "parse", "parse_link", "polygon", "pt", "read", "read_notebook", "render",
    "storyboard", "tokenize", "tone", "vector", "walk",
]
