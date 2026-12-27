"""Openings through which the pilot sees the world where there is no glass.

A sight line is fine when it meets the cockpit, the hull below the glass sill, or a window pane.
Anything else is a hole. The hull above the sill does not count as closed: the game draws the inner
hull face (``AircraftVisual.HullLiner.cs``) only below the lower edge of the glazing.

A line that has passed beneath the nose deck (config ``[see_through] deck_objects``) runs inside the
nose. Views above the horizon are left out: a seam beside a pane shows the same sky. In the nose only cockpit parts close it: neither the lower edge of a side window nor the hull skin
does (Me 262, 2026-12-25: fields were visible through the nose while both were in the way).
"""

from __future__ import annotations

import fnmatch
import math

import numpy as np

from .mesh import Mesh

HULL = ("FuselageFront", "FuselageCenter", "FuselageRear", "ExteriorSkin", "ExteriorStatic")
PANES = ("HoodPane*", "QuarterPane*", "ArmourPane*")
NOT_DRAWN = ("CabinShadow*",)
CLEAR_MATERIALS = ("*Glass*", "*ArmourEdge*", "*ReflectorEdge*")
# Head positions (right, forward, up) in metres: straight, and leaning to each side.
HEADS = ((0.0, 0.0, 0.0), (0.10, 0.0, 0.0), (-0.10, 0.0, 0.0))
# Extended forward/upward head positions (right, forward, up) in metres, matching the
# --cockpit-audit forward/up leans (17-lean-fwd-up = (0, +0.14, +0.08), plus pure forward,
# pure up, and diagonal forward-up leans inside tight canopies).
EXTENDED_HEADS = (
    (0.0, 0.14, 0.0),
    (0.0, 0.0, 0.08),
    (0.0, 0.14, 0.08),
    (-0.10, 0.10, 0.06),
    (0.10, 0.10, 0.06),
)
HEAD_WALL_MARGIN_M = 0.02
SILL_SAMPLES = 48


def _named(name: str, patterns) -> bool:
    return any(fnmatch.fnmatchcase(name.lower(), pattern.lower()) for pattern in patterns)


def opaque_part(mesh: Mesh) -> Mesh | None:
    """The mesh without its see-through triangles."""
    if _named(mesh.name, NOT_DRAWN) or _named(mesh.name, PANES):
        return None
    clear = [i for i, name in enumerate(mesh.materials) if _named(name, CLEAR_MATERIALS)]
    keep = ~np.isin(mesh.material_indices, clear)
    if not keep.any():
        return None
    return Mesh(mesh.name, mesh.vertices, mesh.triangles[keep], mesh.materials, mesh.material_indices[keep],
                mesh.normals[keep] if mesh.normals is not None else None)


def glazing_sill(panes: list[Mesh]) -> tuple[np.ndarray, np.ndarray]:
    """Lower edge of the glass along the aircraft, sampled as the game does: (stations y, heights z)."""
    points = np.concatenate([p.vertices[p.triangles].reshape(-1, 3) for p in panes])
    stations = np.linspace(points[:, 1].min(), points[:, 1].max(), SILL_SAMPLES)
    step = max(stations[1] - stations[0], 1e-6)  # a window square to the aircraft has no length
    sill = np.full(SILL_SAMPLES, np.inf)
    for pane in panes:
        corners = pane.vertices[pane.triangles]
        for start, end in ((0, 1), (1, 2), (2, 0)):
            a, b = corners[:, start], corners[:, end]
            count = 2 + int(2.0 * np.abs(b[:, 1] - a[:, 1]).max() / step)
            for t in np.linspace(0.0, 1.0, count):
                p = a + (b - a) * t
                index = np.clip(np.rint((p[:, 1] - stations[0]) / step).astype(int), 0, SILL_SAMPLES - 1)
                np.minimum.at(sill, index, p[:, 2])
    # The game fills a sample without glass from its neighbour towards the nose.
    for i in range(SILL_SAMPLES - 2, -1, -1):
        if np.isinf(sill[i]):
            sill[i] = sill[i + 1]
    return stations, sill


def _closed_by_hull(skin, origin: np.ndarray, direction: np.ndarray, stations: np.ndarray, sill: np.ndarray) -> bool:
    reach = skin.ray_distance(origin, direction)
    if not math.isfinite(reach):
        return False
    point = origin + direction * reach
    # Outside the glazed length the liner is never clipped.
    return bool(not stations[0] <= point[1] <= stations[-1] or point[2] < np.interp(point[1], stations, sill))


def _passes_beneath(deck, bounds: np.ndarray, origin: np.ndarray, direction: np.ndarray, reach: float) -> bool:
    """Whether the first ``reach`` metres of a sight line run below the deck (1 cm steps)."""
    lower, upper = bounds
    if direction[1] <= 1e-6:
        return False
    first = max(0.0, (lower[1] - origin[1]) / direction[1])
    last = min(reach, (upper[1] - origin[1]) / direction[1])
    for distance in np.arange(first, last, 0.01):
        point = origin + direction * distance
        if lower[0] < point[0] < upper[0] and point[2] < upper[2] \
                and math.isfinite(deck.ray_distance(point, (0.0, 0.0, 1.0))):
            return True
    return False


def _resolve_head_origin(
    eye: np.ndarray,
    offset: tuple[float, float, float] | np.ndarray,
    solid,
    glass,
    margin: float = HEAD_WALL_MARGIN_M,
) -> tuple[np.ndarray, np.ndarray, bool]:
    """Keep a candidate head offset inside the cockpit solids and canopy glass."""
    vec = np.asarray(offset, dtype=float)
    dist = float(np.linalg.norm(vec))
    if dist <= 1e-9:
        return eye.copy(), vec, False
    direction = vec / dist
    limit = min(float(solid.ray_distance(eye, direction)), float(glass.ray_distance(eye, direction)))
    if math.isfinite(limit) and limit < dist + margin:
        actual = direction * max(0.0, limit - margin)
        return eye + actual, actual, True
    return eye + vec, vec, False


def _scan_head(
    origin: np.ndarray,
    solid,
    glass,
    skin,
    deck,
    bounds: np.ndarray | None,
    stations: np.ndarray,
    sill: np.ndarray,
    step_deg: float,
    yaw_deg: float,
    pitch_deg: tuple[float, float],
) -> tuple[float, list[tuple[float, float]]]:
    """Scan sight lines from one head origin and return `(area_deg2, sample_holes)`."""
    area, holes = 0.0, []
    for pitch in np.arange(pitch_deg[0], pitch_deg[1] + 1e-6, step_deg):
        cos_pitch = math.cos(math.radians(pitch))
        for yaw in np.arange(-yaw_deg, yaw_deg + 1e-6, step_deg):  # positive yaw looks to starboard
            direction = np.array((math.sin(math.radians(yaw)) * cos_pitch,
                                  math.cos(math.radians(yaw)) * cos_pitch, math.sin(math.radians(pitch))))
            if math.isfinite(solid.ray_distance(origin, direction)):
                continue
            to_glass = glass.ray_distance(origin, direction)
            beneath = deck is not None and _passes_beneath(deck, bounds, origin, direction, to_glass)
            if not beneath and (math.isfinite(to_glass)
                                or _closed_by_hull(skin, origin, direction, stations, sill)):
                continue
            area += step_deg * step_deg * cos_pitch
            holes.append((float(yaw), float(pitch)))
    return round(area, 2), holes[:400]


def measure(cockpit: list[Mesh], exterior: list[Mesh], parts: list[Mesh], config: dict, bvh_factory,
            step_deg: float = 0.5,
            yaw_deg: float = 150.0, pitch_deg: tuple[float, float] = (-85.0, 0.0),
            include_extended: bool | None = None) -> dict:
    """Solid angle of the holes in square degrees (worst head position), and where they are.

    Baseline ``area_deg2`` covers ``HEADS`` (nominal eye and +/-10 cm lateral). When
    ``include_extended`` (or ``[see_through].include_extended_heads``, default true) is enabled,
    additional forward and upward head positions (``EXTENDED_HEADS`` or
    ``[see_through].extended_heads``) are also measured and reported in ``extended_area_deg2``
    and ``extended_views``. Set ``[see_through].require_extended_heads = true`` to fold those
    extended positions into ``area_deg2`` once the fleet slits are closed.
    """
    panes = [m for m in cockpit if _named(m.name, PANES)]
    hull = [m for m in exterior if m.name in HULL]
    if not panes or not hull:
        return {"available": False, "reason": "no separate window panes" if not panes else "no hull skin"}
    st_cfg = config.get("see_through", {})
    patterns = st_cfg.get("deck_objects", [])
    deck_parts = [m for m in parts if _named(m.name, patterns)]
    if patterns and not deck_parts:
        return {"available": False, "reason": f"no part matches deck_objects {patterns}"}
    deck, bounds = None, None
    if deck_parts:
        points = np.concatenate([m.vertices for m in deck_parts])
        deck, bounds = bvh_factory(deck_parts), np.array((points.min(axis=0), points.max(axis=0)))
    solid = bvh_factory([part for part in map(opaque_part, cockpit) if part is not None])
    glass, skin = bvh_factory(panes), bvh_factory(hull)
    stations, sill = glazing_sill(panes)
    eye = np.asarray(config["pilot"]["eye_m"], dtype=float)
    views = []
    for head in HEADS:
        origin = eye + np.asarray(head)
        area, holes = _scan_head(origin, solid, glass, skin, deck, bounds, stations, sill,
                                 step_deg, yaw_deg, pitch_deg)
        views.append({"head_m": list(head), "area_deg2": area, "holes_yaw_pitch_deg": holes})
    baseline_area = max(v["area_deg2"] for v in views)

    use_extended = bool(st_cfg.get("include_extended_heads", True)) if include_extended is None else include_extended
    require_extended = bool(st_cfg.get("require_extended_heads", False))
    result = {
        "available": True,
        "area_deg2": baseline_area,
        "baseline_area_deg2": baseline_area,
        "views": views,
    }
    if use_extended:
        raw_ext = st_cfg.get("extended_heads", EXTENDED_HEADS)
        ext_heads = tuple(tuple(float(c) for c in h) for h in raw_ext)
        extended_views = []
        for req in ext_heads:
            origin, actual, clamped = _resolve_head_origin(eye, req, solid, glass)
            area, holes = _scan_head(origin, solid, glass, skin, deck, bounds, stations, sill,
                                     step_deg, yaw_deg, pitch_deg)
            extended_views.append({
                "head_m": [round(float(c), 4) for c in actual],
                "requested_head_m": list(req),
                "clamped": clamped,
                "area_deg2": area,
                "holes_yaw_pitch_deg": holes,
            })
        extended_area = max((v["area_deg2"] for v in extended_views), default=0.0)
        all_area = max(baseline_area, extended_area)
        result["extended_area_deg2"] = extended_area
        result["all_heads_area_deg2"] = all_area
        result["extended_views"] = extended_views
        if require_extended:
            result["area_deg2"] = all_area
    return result
