"""
A graph by its link: Desmos serves any saved graph's state as JSON when asked with
``Accept: application/json`` (found 2026-11-04). Saving creates a new hash whose
``parent_hash`` is the graph it came from, so a graph's history is a chain of fetches.

Network, so authoring time only (a Claude Code session, the CLI): the render sandbox has
none, which is why a scene keeps the state it was built from next to it.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

PRODUCTS = {"calculator": "calculator", "3d": "3d", "geometry": "geometry", "notebook": "notebook"}
_LINK = re.compile(r"desmos\.com/(calculator|3d|geometry|notebook)/([A-Za-z0-9]+)")


def parse_link(link: str) -> tuple[str | None, str]:
    """(product, hash) from a Desmos link; product None for a bare hash."""
    m = _LINK.search(link)
    if m:
        return m.group(1), m.group(2)
    if re.fullmatch(r"[A-Za-z0-9]{6,}", link.strip()):
        return None, link.strip()
    raise ValueError(f"not a Desmos link or hash: {link!r}")


def fetch(link: str, timeout: float = 20.0) -> dict:
    """The graph's JSON ({hash, title, created, parent_hash, state, …}). A bare hash is
    tried as a 2D graph, then 3D, then a notebook."""
    product, h = parse_link(link)
    tries = [product] if product else ["calculator", "3d", "notebook", "geometry"]
    last: Exception | None = None
    for prod in tries:
        req = urllib.request.Request(f"https://www.desmos.com/{prod}/{h}",
                                     headers={"Accept": "application/json", "User-Agent": "amanim-desmos"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:  # a fixed https host
                data = json.loads(r.read().decode("utf-8"))
            data.setdefault("product", prod)
            return data
        except (urllib.error.HTTPError, json.JSONDecodeError) as why:
            last = why
    raise LookupError(f"Desmos has no graph {h} (tried {', '.join(tries)}): {last}")


def history(link: str, limit: int = 20) -> list[dict]:
    """The graph and the graphs it was saved from, newest first (following ``parent_hash``)."""
    out = [fetch(link)]
    while out[-1].get("parent_hash") and len(out) < limit:
        try:
            out.append(fetch(out[-1]["parent_hash"]))
        except LookupError:
            break
    return out
