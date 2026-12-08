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

Round 12 (model-only polish, wave 22A): the open gallery gains knee braces,
planked walkway parapets with a top rail, exposed roof gables and purlin
ends; the river bents become cutwater stone piers with timber posts; the
Wasserturm carries rubble-masonry courses, a battered waterline plinth, a
corbelled timber machicolation gallery and splayed eaves with hip ridges; and
stepped masonry abutments seat the bridge deck at the Bahnhofstrasse and
Rathausquai embankments. Footprint, heading, pivot and `size_m` are unchanged.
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
Z_DECK = 2.6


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

    def at(u: float, v: float, z: float) -> tuple[float, float, float]:
        return (mx + u * ux + v * vx, my + u * uy + v * vy, z)

    def span_prism(u0: float, u1: float, v0: float, v1: float,
                   z0: float, z1: float, mat, *, inset_v: float = 0.0) -> None:
        lo = [at(u, v, z0) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        hi = [at(u, v, z1) for u, v in ((u0, v0 + inset_v), (u1, v0 + inset_v),
                                        (u1, v1 - inset_v), (u0, v1 - inset_v))]
        mesh.prism(lo, hi, mat)

    def plan_prism(plan: list[tuple[float, float]], z0: float, z1: float, mat) -> None:
        r = _ccw(plan)
        mesh.prism([at(u, v, z0) for u, v in r],
                   [at(u, v, z1) for u, v in r], mat)

    hl = length * 0.5
    hw = width * 0.5
    # Deck & planked side parapets (two planks with a shadow reveal, top rail).
    span_prism(-hl, hl, -hw, hw, z_deck - 0.55, z_deck, mats["wood"])
    for side in (-1.0, 1.0):
        v0, v1 = (-hw, -hw + 0.22) if side < 0 else (hw - 0.22, hw)
        span_prism(-hl, hl, v0, v1, z_deck + 0.02, z_deck + 0.46, mats["plank"])
        span_prism(-hl, hl, v0, v1, z_deck + 0.54, z_deck + 0.94, mats["plank"])
        span_prism(-hl, hl, v0, v1, z_deck + 0.94, z_deck + 1.03, mats["wood"])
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

    if lod <= 1:
        # Exposed gable ends: dark truss infill, collar beam and purlin ends.
        for end in (-1.0, 1.0):
            u = end * (hl + 0.08)
            tri_a = [at(u - 0.05, -over_w + 0.05, eave_z),
                     at(u - 0.05, over_w - 0.05, eave_z),
                     at(u - 0.05, 0.0, ridge_z - 0.05)]
            tri_b = [(x + end * 0.10 * ux, y + end * 0.10 * uy, z)
                     for x, y, z in tri_a]
            mesh.prism(tri_a, tri_b, mats["plank"])
            mesh.beam(at(u, -over_w + 0.1, eave_z + 0.12),
                      at(u, over_w - 0.1, eave_z + 0.12), 0.14, mats["wood"])
        # Roof purlins along both slopes (inside the roof plan).
        for side in (-1.0, 1.0):
            for v in (1.1, 1.9):
                mesh.beam(at(-hl + 0.2, side * v, eave_z + (ridge_z - eave_z) * (v / over_w)),
                          at(hl - 0.2, side * v, eave_z + (ridge_z - eave_z) * (v / over_w)),
                          0.10, mats["roof"], depth=0.06)
        # Knee braces from the deck edge to the roof plate, per bay.
        bents = n_bents if lod == 0 else max(3, n_bents // 2)
        for i in range(bents - 1):
            u0 = -hl + 1.5 + i * (length - 3.0) / max(1, bents - 1)
            u1 = -hl + 1.5 + (i + 1) * (length - 3.0) / max(1, bents - 1)
            for side in (-1.0, 1.0):
                pv = side * (hw - 0.15)
                if i % 2:
                    mesh.beam(at(u0, pv, z_deck + 0.15),
                              at(u1, pv, eave_z - 0.05), 0.12, mats["wood"])
                else:
                    mesh.beam(at(u1, pv, z_deck + 0.15),
                              at(u0, pv, eave_z - 0.05), 0.12, mats["wood"])
        # Timber gallery posts + cutwater stone river bents down to BASE.
        for i in range(bents):
            u = -hl + 1.5 + i * (length - 3.0) / max(1, bents - 1)
            for pv in (-hw + 0.15, hw - 0.15):
                span_prism(u - 0.14, u + 0.14, pv - 0.14, pv + 0.14,
                           z_deck + 0.95, eave_z + 0.05, mats["wood"])
            for side in (-1.0, 1.0):
                pv = side * (hw - 0.55)
                plan = [(u - 0.32, pv), (u, pv - side * 0.55),
                        (u + 0.32, pv), (u, pv + side * 0.55)]
                plan_prism(plan, BASE, -2.2, mats["stone_dark"])
                plan = [(u - 0.26, pv), (u, pv - side * 0.45),
                        (u + 0.26, pv), (u, pv + side * 0.45)]
                plan_prism(plan, -2.2, z_deck - 0.55, mats["stone"])
                span_prism(u - 0.22, u + 0.22, pv - 0.30, pv + 0.30,
                           z_deck - 0.55, z_deck - 0.45, mats["stone_dark"])
                # Short timber post from the pier cap to the deck underside.
                span_prism(u - 0.12, u + 0.12, pv - 0.12, pv + 0.12,
                           z_deck - 0.45, z_deck - 0.05, mats["wood"])
    else:
        for i in range(max(3, n_bents // 2)):
            u = -hl + 1.5 + i * (length - 3.0) / max(1, max(3, n_bents // 2) - 1)
            for pv in (-hw + 0.15, hw - 0.15):
                span_prism(u - 0.14, u + 0.14, pv - 0.14, pv + 0.14,
                           z_deck + 0.95, eave_z + 0.05, mats["wood"])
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

    # Submerged rough foundation and battered waterline plinth.
    mesh.prism([(x, y, BASE) for x, y in scaled(0.96)],
               [(x, y, 0.5) for x, y in ring], mats["stone_dark"])
    mesh.prism([(x, y, 0.5) for x, y in ring], [(x, y, 2.2) for x, y in ring],
               mats["stone"])
    # Rubble-masonry courses up the shaft: alternate courses sit 0.05 m back.
    course = (18.5 - 2.2) / 9.0
    for i in range(9):
        z0 = 2.2 + i * course
        z1 = z0 + course
        s = 0.994 if i % 2 else 1.0
        mesh.prism([(x, y, z0) for x, y in scaled(s)],
                   [(x, y, z1) for x, y in scaled(s)],
                   mats["stone_course"] if i % 2 else mats["stone"])
    # Overhanging dark timber hoarding gallery (18.5..20.8 m).
    hoard = scaled(1.09)
    mesh.prism([(x, y, 18.5) for x, y in ring], [(x, y, 19.0) for x, y in hoard],
               mats["wood"])
    mesh.prism([(x, y, 19.0) for x, y in hoard], [(x, y, 20.8) for x, y in hoard],
               mats["wood"])
    if lod <= 1:
        # Corbel brackets under the hoarding and vertical timber slats.  The
        # tower is an irregular ten-sided ring, not a circle: anchor every
        # bracket on the actual shaft/hoarding vertices so none can float.
        for i in range(len(ring)):
            inner = scaled(1.0)[i]
            outer = hoard[i]
            mesh.beam((inner[0], inner[1], 18.2), (outer[0], outer[1], 19.0),
                      0.20, mats["wood"], depth=0.22)
            slat = scaled(1.092)[i]
            mesh.beam((slat[0], slat[1], 19.1), (slat[0], slat[1], 20.6),
                      0.18, mats["plank"], depth=0.16)
        # Stone string course under the hoard.
        mesh.prism([(x, y, 18.1) for x, y in scaled(1.06)],
                   [(x, y, 18.5) for x, y in scaled(1.06)], mats["stone_dark"])
    # Steep octagonal weathered terracotta roof (20.8..34.2 m) + small finial to 35.0 m
    roof_base = scaled(1.10)
    roof_top = scaled(0.06)
    mesh.prism([(x, y, 20.8) for x, y in roof_base],
               [(x, y, 34.2) for x, y in roof_top], mats["roof"])
    if lod <= 1:
        # Splayed eave lip and hip ridges.
        mesh.prism([(x, y, 20.8) for x, y in scaled(1.10)],
                   [(x, y, 21.15) for x, y in scaled(1.10)], mats["wood"])
        # Hip ridges run along the actual cone edges: the roof cone scales
        # linearly from 1.10 at 20.8 m to 0.06 at 34.2 m, so sample that scale
        # at both ridge ends instead of using a fixed (and far too large) radius.
        roof_z0, roof_z1 = 20.8, 34.2
        ridge_base_z, ridge_top_z = 21.0, 34.1
        s_base = 1.10 + (0.06 - 1.10) * (ridge_base_z - roof_z0) / (roof_z1 - roof_z0)
        s_top = 1.10 + (0.06 - 1.10) * (ridge_top_z - roof_z0) / (roof_z1 - roof_z0)
        ridge_base = scaled(s_base)
        ridge_top = scaled(s_top)
        for i in range(len(ring)):
            mesh.beam((ridge_base[i][0], ridge_base[i][1], ridge_base_z),
                      (ridge_top[i][0], ridge_top[i][1], ridge_top_z),
                      0.13, mats["roof_dark"], depth=0.10)
    mesh.prism([(x, y, 34.0) for x, y in scaled(0.04)],
               [(x, y, 35.2) for x, y in scaled(0.01)], mats["wood"])

    if lod <= 1:
        # Upper arrow-slit windows below hoarding (z=14.5..17.2)
        for i in range(4):
            a = math.radians(20.0 + i * 90.0)
            mesh.block(cx + 7.2 * math.cos(a), cy + 7.2 * math.sin(a),
                       14.6, 0.7, 0.7, 2.5, mats["dark"])


def _abutment(mesh: lm.Mesh, ax: float, ay: float, bx: float, by: float,
              width: float, mats: dict, *, at_start: bool) -> None:
    """Stepped masonry abutment seating a bridge end on the embankment."""
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    vx, vy = -uy, ux
    u0 = 0.0 if at_start else length - 3.4
    u1 = u0 + 3.4
    hw = width * 0.5

    def quad(u0, u1, v0, v1, z0, z1, inset=0.0):
        lo = [(ax + u * ux + v * vx, ay + u * uy + v * vy, z0)
              for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        hi = [(ax + u * ux + v * vx, ay + u * uy + v * vy, z1)
              for u, v in ((u0 + inset, v0 + inset), (u1 - inset, v0 + inset),
                           (u1 - inset, v1 - inset), (u0 + inset, v1 - inset))]
        mesh.prism(lo, hi, mats["stone"])

    quad(u0, u1, -hw + 0.10, hw - 0.10, BASE, 0.9)
    quad(u0 + 0.15, u1 - 0.15, -hw + 0.22, hw - 0.22, 0.9, 1.8, inset=0.04)
    quad(u0 + 0.30, u1 - 0.30, -hw + 0.35, hw - 0.35, 1.8, Z_DECK - 0.02,
         inset=0.05)


def build(mesh: lm.Mesh, lod: int) -> None:
    mats = {
        "stone": lm.material("WasserturmStone", (0.35, 0.34, 0.30), 0.92),
        "stone_dark": lm.material("RiverPierStone", (0.24, 0.235, 0.215), 0.94),
        "stone_course": lm.material("WasserturmCourse", (0.305, 0.295, 0.265), 0.93),
        "wood": lm.material("KapellTimber", (0.17, 0.125, 0.09), 0.88),
        "plank": lm.material("KapellPlank", (0.205, 0.155, 0.105), 0.90),
        "pile": lm.material("RiverTimberPile", (0.12, 0.10, 0.08), 0.93),
        "roof": lm.material("KapellClayRoof", (0.24, 0.125, 0.085), 0.84),
        "roof_dark": lm.material("KapellRoofRidge", (0.15, 0.08, 0.055), 0.86),
        "dark": lm.material("GalleryShadow", (0.04, 0.04, 0.045), 0.95),
    }

    z_deck = Z_DECK  # ~436.1 m MSL (~2.6 m above Reuss surface, flush with bank quays).

    # 1. South Quay Entrance Spur ((-98.5, -3.2) -> (-88.8, +6.9))
    _abutment(mesh, -98.5, -3.1, -88.5, 7.0, 4.8, mats, at_start=True)
    _bridge_span(mesh, -98.5, -3.1, -88.5, 7.0, 4.8, z_deck, mats, lod, n_bents=3)

    # 2. West-South-West Covered Bridge Leg ((-88.8, +6.9) -> (-34.8, -6.1))
    _bridge_span(mesh, -88.8, 6.9, -34.8, -6.1, 4.7, z_deck, mats, lod, n_bents=9)

    # 3. East-North-East Main Covered Bridge Leg ((-35.0, -6.1) -> (+96.0, +6.8))
    _bridge_span(mesh, -35.0, -6.1, 96.0, 6.8, 4.7, z_deck, mats, lod, n_bents=18)

    # 4. North Kapellplatz Hipped Entrance Pavilion (+94.0..+100.1, +4.6..+11.0)
    pav_ring = _ccw([(94.18, 8.85), (95.29, 11.01), (100.15, 9.23), (97.86, 4.6)])
    mesh.prism([(x, y, BASE) for x, y in pav_ring], [(x, y, 0.9) for x, y in pav_ring], mats["stone_dark"])
    mesh.prism([(x, y, 0.9) for x, y in pav_ring], [(x, y, z_deck) for x, y in pav_ring], mats["stone"])
    mesh.prism([(x, y, z_deck) for x, y in pav_ring], [(x, y, z_deck + 2.2) for x, y in pav_ring], mats["wood"])
    pxc = sum(p[0] for p in pav_ring) / 4.0
    pyc = sum(p[1] for p in pav_ring) / 4.0
    mesh.prism([(x, y, z_deck + 2.2) for x, y in pav_ring],
               [(pxc + (x - pxc) * 0.15, pyc + (y - pyc) * 0.15, z_deck + 4.9) for x, y in pav_ring],
               mats["roof"])
    if lod <= 1:
        mesh.prism([(x, y, z_deck) for x, y in pav_ring],
                   [(x, y, z_deck + 0.18) for x, y in pav_ring], mats["stone_dark"])

    # 5. Short Covered Link Gallery to Wasserturm ((-48.07..-39.34, -10.57..-5.25))
    _bridge_span(mesh, -45.5, -5.6, -42.5, -10.2, 4.2, z_deck, mats, lod, n_bents=2)

    # 6. Octagonal Stone Wasserturm (way/35862663)
    _build_wasserturm(mesh, mats, lod)


if __name__ == "__main__":
    lm.export("kapellbrucke", SIZE, build, grade=GRADE)
