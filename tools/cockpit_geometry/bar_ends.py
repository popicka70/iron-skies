"""Ends of the canopy bars, and the braces of the windscreen bow compared with photos.

``floating_parts`` accepts a bar that touches anything with one end, or that ends on the glass. The pilot
does not: a bar that stops in the middle of a pane hangs in the air (Bf 109 F-2, 2026-12-26). Here both
ends of every bar of ``[bar_ends] bars`` must reach another solid part.

``[bar_ends.bow_brace]`` describes the pair of struts across the upper corners of the bow, in fractions of
the bow measured on photos: ``inset`` is the distance of the upper end from the centre line / half the
bow width, ``drop`` the distance of the lower end below the bow top / bow height.
"""

from __future__ import annotations

import numpy as np

from .mesh import Mesh
from .see_through import _named, opaque_part

LIMIT_M = 0.008
TIP_M = 0.003  # vertices this close to the extreme point belong to the end face


def _base(name: str) -> str:
    return name.split(".")[0]


def _ends(mesh: Mesh) -> list[np.ndarray]:
    centred = mesh.vertices - mesh.vertices.mean(axis=0)
    along = centred @ np.linalg.eigh(centred.T @ centred)[1][:, 2]
    return [mesh.vertices[along <= along.min() + TIP_M], mesh.vertices[along >= along.max() - TIP_M]]


def _braces(parts: list[Mesh], settings: dict) -> list[str]:
    bows = [p for p in parts if _named(p.name, settings["bow_objects"])]
    if not bows:
        return [f"no part matches bow_objects {settings['bow_objects']}"]
    bow = max(bows, key=lambda p: p.vertices[:, 1].max()).vertices  # the foremost: the hood has bows too
    half, top, height = np.abs(bow[:, 0]).max(), bow[:, 2].max(), np.ptp(bow[:, 2])
    problems = []
    for side, label in ((-1, "port"), (1, "starboard")):
        found = [p for p in parts if _named(p.name, settings["objects"]) and p.vertices[:, 0].mean() * side > 0]
        if len(found) != 1:
            problems.append(f"{label}: {len(found)} bow braces, expected 1")
            continue
        low, high = sorted((end.mean(axis=0) for end in _ends(found[0])), key=lambda p: p[2])
        for key, value in (("inset", abs(high[0]) / half), ("drop", (top - low[2]) / height)):
            smallest, largest = settings[key]
            if not smallest <= value <= largest:
                problems.append(f"{label}: {key} {value:.2f}, on photos {smallest} to {largest}")
    return problems


def measure(parts: list[Mesh], config: dict, bvh_factory) -> dict:
    settings = config["bar_ends"]
    # ShadowOnly proxy meshes (e.g. ``Canopy shadow *`` split out of ``CabinShadowCanopy``)
    # are never drawn in-game and must never count as either bars or structural supports.
    details = [
        *settings.get("not_a_support", []),
        *config.get("floating", {}).get("detail_objects", []),
        "*shadow*",
    ]
    bar_excludes = [
        *details,
        *settings.get("exclude", []),
        *config.get("frames", {}).get("excluded_objects", []),
    ]
    bars = [
        p for p in parts
        if _named(p.name, settings["bars"])
        and not _named(p.name, bar_excludes)
        and opaque_part(p) is not None
    ]
    if not bars:
        return {"available": False, "reason": f"no part matches bars {settings['bars']}"}
    solids = [(p.name, p.vertices.min(axis=0), p.vertices.max(axis=0), bvh_factory(p))
              for p in map(opaque_part, parts) if p is not None and not _named(p.name, details)]
    free = []
    for bar in bars:
        # A tab or bolt that is named after the bar moves with it and holds nothing.
        others = [s for s in solids if s[0] != bar.name and not _base(s[0]).startswith(_base(bar.name) + " ")]
        for end in _ends(bar):
            lower, upper = end.min(axis=0) - LIMIT_M, end.max(axis=0) + LIMIT_M
            near = [tree for _, low, high, tree in others if (low <= upper).all() and (high >= lower).all()]
            if min((float(tree.distances(end).min()) for tree in near), default=np.inf) > LIMIT_M:
                free.append({"part": bar.name, "end_m": end.mean(axis=0).round(3).tolist()})
    braces = _braces(parts, settings["bow_brace"]) if "bow_brace" in settings else []
    return {"available": True, "problems": len(free) + len(braces), "bars": len(bars), "free_ends": free,
            "bow_brace": braces}
