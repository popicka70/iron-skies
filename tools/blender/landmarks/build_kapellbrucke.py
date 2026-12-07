"""Kapellbruecke & Wasserturm, Lucerne — mid-1944 intact pre-1993 exterior.

Author: Iron Skies contributors
Anchor: OSM way/396669328 (Kapellbruecke, OBB 200.447 x 20.429 m, heading
        32 deg). Models the intact pre-1993 covered timber diagonal bridge
        across the Reuss (with 1835 south embankment alignment, A-frame timber
        pile bents, open gallery posts, weathered terracotta-brown shingle roof,
        north Kapellplatz pavilion, and connecting spur) together with the
        octagonal stone Wasserturm (way/35862663, 34.5 m) whose generic
        townhouse record is suppressed via precincts.tres.
Intact neutral mid-1944 state: plain timber and stone exterior, no banners.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_mesh as lm  # noqa: E402

SIZE = (200.447, 20.429)
GRADE = (0.0, 0.0)
BASE = -6.0


def _ccw(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    area2 = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        area2 += x0 * y1 - x1 * y0
    return pts if area2 >= 0.0 else list(reversed(pts))


def _bridge_span(mesh: lm.Mesh, ax: float, ay: float, bx: float, by: float,
                 width: float, z_deck: float, mats: dict, lod: int,
                 *, n_bents: int) -> None:
    """Build one straight covered wooden bridge span from (ax, ay) to (bx, by)."""
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    vx, vy = -uy, ux
    mx, my = 0.5 * (ax + bx), 0.5 * (ay + by)

    def span_prism(u0: float, u1: float, v0: float, v1: float,
                   z0: float, z1: float, mat, *, inset_v: float = 0.0) -> None:
        lo = [(mx + u * ux + v * vx, my + u * uy + v * vy, z0)
              for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        hi = [(mx + u * ux + v * vx, my + u * uy + v * vy, z1)
              for u, v in ((u0, v0 + inset_v), (u1, v0 + inset_v),
                           (u1, v1 - inset_v), (u0, v1 - inset_v))]
        mesh.prism(lo, hi, mat)

    hl = length * 0.5
    hw = width * 0.5
    # Deck & side wooden balustrade
    span_prism(-hl, hl, -hw, hw, z_deck - 0.55, z_deck, mats["wood"])
    span_prism(-hl, hl, -hw, -hw + 0.22, z_deck, z_deck + 0.95, mats["wood"])
    span_prism(-hl, hl, hw - 0.22, hw, z_deck, z_deck + 0.95, mats["wood"])
    # Dark shaded gallery interior strip (visible between posts)
    if lod <= 1:
        span_prism(-hl + 0.2, hl - 0.2, -hw * 0.65, hw * 0.65,
                   z_deck, z_deck + 2.2, mats["dark"])

    # Pitched shingle/terracotta roof (eave z_deck+2.15 -> ridge z_deck+4.45)
    eave_z = z_deck + 2.15
    ridge_z = z_deck + 4.45
    over_w = hw + 0.45
    span_prism(-hl - 0.15, hl + 0.15, -over_w, over_w,
               eave_z, ridge_z, mats["roof"], inset_v=over_w - 0.14)

    # Timber gallery posts + river pile bents down to BASE
    if lod <= 1:
        bents = n_bents if lod == 0 else max(3, n_bents // 2)
        for i in range(bents):
            u = -hl + 1.5 + i * (length - 3.0) / max(1, bents - 1)
            # Outer wooden gallery posts
            for pv in (-hw + 0.15, hw - 0.15):
                span_prism(u - 0.14, u + 0.14, pv - 0.14, pv + 0.14,
                           z_deck + 0.95, eave_z + 0.05, mats["wood"])
            # River pile bents (2 legs down to BASE)
            for pv in (-hw * 0.72, hw * 0.72):
                span_prism(u - 0.24, u + 0.24, pv - 0.24, pv + 0.24,
                           BASE, z_deck - 0.55, mats["pile"])


def _build_wasserturm(mesh: lm.Mesh, mats: dict, lod: int) -> None:
    """Octagonal medieval stone Water Tower (way/35862663, 34.5 m)."""
    ring = _ccw([(-35.56, -8.63), (-32.81, -9.32), (-29.38, -14.04), (-30.02, -20.17),
                 (-34.75, -23.98), (-41.11, -23.35), (-44.95, -18.29), (-44.18, -11.84),
                 (-42.63, -10.57), (-39.34, -8.3)])
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)

    def scaled(s: float) -> list[tuple[float, float]]:
        return [(cx + (x - cx) * s, cy + (y - cy) * s) for x, y in ring]

    # Submerged river masonry + rough limestone shaft (BASE..18.5 m)
    mesh.prism([(x, y, BASE) for x, y in ring], [(x, y, 0.5) for x, y in ring], mats["pile"])
    mesh.prism([(x, y, 0.5) for x, y in ring], [(x, y, 18.5) for x, y in ring], mats["stone"])
    # Overhanging dark timber hoarding gallery (18.5..20.8 m)
    hoard = scaled(1.09)
    mesh.prism([(x, y, 18.5) for x, y in ring], [(x, y, 19.0) for x, y in hoard], mats["wood"])
    mesh.prism([(x, y, 19.0) for x, y in hoard], [(x, y, 20.8) for x, y in hoard], mats["wood"])
    # Steep octagonal weathered terracotta roof (20.8..34.2 m) + small finial to 35.0 m
    roof_base = scaled(1.13)
    roof_top = scaled(0.06)
    mesh.prism([(x, y, 20.8) for x, y in roof_base],
               [(x, y, 34.2) for x, y in roof_top], mats["roof"])
    mesh.prism([(x, y, 34.0) for x, y in scaled(0.04)],
               [(x, y, 35.2) for x, y in scaled(0.01)], mats["wood"])

    if lod <= 1:
        # Upper arrow-slit windows below hoarding (z=14.5..17.2)
        for i in range(4):
            a = math.radians(20.0 + i * 90.0)
            mesh.block(cx + 7.2 * math.cos(a), cy + 7.2 * math.sin(a),
                       14.6, 0.7, 0.7, 2.5, mats["dark"])


def build(mesh: lm.Mesh, lod: int) -> None:
    mats = {
        "stone": lm.material("WasserturmStone", (0.35, 0.34, 0.30), 0.92),
        "wood": lm.material("KapellTimber", (0.17, 0.125, 0.09), 0.88),
        "pile": lm.material("RiverTimberPile", (0.12, 0.10, 0.08), 0.93),
        "roof": lm.material("KapellClayRoof", (0.24, 0.125, 0.085), 0.84),
        "dark": lm.material("GalleryShadow", (0.04, 0.04, 0.045), 0.95),
    }

    z_deck = 2.6  # ~436.1 m MSL (~2.6 m above Reuss surface, flush with bank quays).

    # 1. South Quay Entrance Spur ((-98.5, -3.2) -> (-88.8, +6.9))
    _bridge_span(mesh, -98.5, -3.1, -88.5, 7.0, 4.8, z_deck, mats, lod, n_bents=3)

    # 2. West-South-West Covered Bridge Leg ((-88.8, +6.9) -> (-34.8, -6.1))
    _bridge_span(mesh, -88.8, 6.9, -34.8, -6.1, 4.7, z_deck, mats, lod, n_bents=9)

    # 3. East-North-East Main Covered Bridge Leg ((-35.0, -6.1) -> (+96.0, +6.8))
    _bridge_span(mesh, -35.0, -6.1, 96.0, 6.8, 4.7, z_deck, mats, lod, n_bents=18)

    # 4. North Kapellplatz Hipped Entrance Pavilion (+94.0..+100.1, +4.6..+11.0)
    pav_ring = _ccw([(94.18, 8.85), (95.29, 11.01), (100.15, 9.23), (97.86, 4.6)])
    mesh.prism([(x, y, BASE) for x, y in pav_ring], [(x, y, z_deck) for x, y in pav_ring], mats["pile"])
    mesh.prism([(x, y, z_deck) for x, y in pav_ring], [(x, y, z_deck + 2.2) for x, y in pav_ring], mats["wood"])
    pxc = sum(p[0] for p in pav_ring) / 4.0
    pyc = sum(p[1] for p in pav_ring) / 4.0
    mesh.prism([(x, y, z_deck + 2.2) for x, y in pav_ring],
               [(pxc + (x - pxc) * 0.15, pyc + (y - pyc) * 0.15, z_deck + 4.9) for x, y in pav_ring],
               mats["roof"])

    # 5. Short Covered Link Gallery to Wasserturm ((-48.07..-39.34, -10.57..-5.25))
    _bridge_span(mesh, -45.5, -5.6, -42.5, -10.2, 4.2, z_deck, mats, lod, n_bents=2)

    # 6. Octagonal Stone Wasserturm (way/35862663)
    _build_wasserturm(mesh, mats, lod)


if __name__ == "__main__":
    lm.export("kapellbrucke", SIZE, build, grade=GRADE)
