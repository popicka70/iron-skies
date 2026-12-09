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
                base_plan = [(u - 0.30, pv), (u, pv - side * 0.52),
                             (u + 0.30, pv), (u, pv + side * 0.52)]

                def pier_plan(s: float):
                    return [(u + (x - u) * s, pv + (y - pv) * s)
                            for x, y in base_plan]

                # battered cutwater pier with three coursed stone stages
                plan_prism(pier_plan(0.94), BASE, -2.2, mats["stone_dark"])
                plan_prism(pier_plan(0.97), -2.2, -0.9, mats["stone_dark"])
                plan_prism(pier_plan(1.00), -0.9, 0.7, mats["stone"])
                plan_prism(pier_plan(0.98), 0.7, z_deck - 0.55, mats["stone_course"])
                plan_prism(pier_plan(1.06), -0.18, 0.12, mats["stone_dark"])
                plan_prism(pier_plan(1.15), z_deck - 0.65, z_deck - 0.46,
                           mats["stone_course"])
                # oak pile cluster braced alongside each stone cutwater
                for pv2 in (-hw * 0.84, hw * 0.84):
                    span_prism(u - 0.13, u + 0.13, pv2 - 0.13, pv2 + 0.13,
                               BASE, z_deck - 0.60, mats["pile"])
                # Short timber post from the pier cap to the deck underside.
                span_prism(u - 0.12, u + 0.12, pv - 0.12, pv + 0.12,
                           z_deck - 0.45, z_deck - 0.05, mats["wood"])

        # Exposed oak pile bent cross-bracing under the deck.
        for i in range(bents - 1):
            u0 = -hl + 1.5 + i * (length - 3.0) / max(1, bents - 1)
            u1 = -hl + 1.5 + (i + 1) * (length - 3.0) / max(1, bents - 1)
            for s in (-1.0, 1.0):
                mesh.beam(at(u0, -s * hw * 0.84, BASE + 0.9),
                          at(u1, s * hw * 0.84, z_deck - 0.75), 0.11, mats["wood"])
                mesh.beam(at(u1, -s * hw * 0.84, BASE + 0.9),
                          at(u0, s * hw * 0.84, z_deck - 0.75), 0.11, mats["wood"])

        # Planked walkway parapets: closely spaced posts, top rail and capitals.
        n_posts = max(6, int(length / (2.2 if lod == 0 else 3.6)))
        for i in range(n_posts + 1):
            u = -hl + 0.35 + i * (length - 0.7) / n_posts
            for pv in (-hw + 0.13, hw - 0.13):
                span_prism(u - 0.085, u + 0.085, pv - 0.085, pv + 0.085,
                           z_deck, z_deck + 1.03, mats["plank"])
                span_prism(u - 0.15, u + 0.15, pv - 0.15, pv + 0.15,
                           z_deck + 0.90, z_deck + 1.04, mats["wood"])
        for pv in (-hw + 0.13, hw - 0.13):
            # longitudinal top plate and a mid rail read as a covered gallery
            span_prism(-hl + 0.2, hl - 0.2, pv - 0.10, pv + 0.10,
                       z_deck + 1.02, z_deck + 1.16, mats["wood"])
            span_prism(-hl + 0.2, hl - 0.2, pv - 0.07, pv + 0.07,
                       z_deck + 0.50, z_deck + 0.60, mats["plank"])

        # Open timber gallery: posts, capitals, architrave and tie beams.
        for i in range(bents):
            u = -hl + 1.5 + i * (length - 3.0) / max(1, bents - 1)
            for pv in (-hw + 0.15, hw - 0.15):
                span_prism(u - 0.135, u + 0.135, pv - 0.135, pv + 0.135,
                           z_deck + 0.95, eave_z + 0.05, mats["wood"])
                span_prism(u - 0.22, u + 0.22, pv - 0.22, pv + 0.22,
                           eave_z - 0.34, eave_z - 0.18, mats["plank"])
            span_prism(u - 0.10, u + 0.10, -hw + 0.15, hw - 0.15,
                       z_deck + 2.10, z_deck + 2.28, mats["wood"])
            # exposed rafter pair under the roof slopes
            for side in (-1.0, 1.0):
                mesh.beam(at(u, 0.0, ridge_z - 0.06),
                          at(u, side * (over_w - 0.05), eave_z + 0.02),
                          0.10, mats["roof_dark"])
        for pv in (-hw + 0.15, hw - 0.15):
            span_prism(-hl + 0.2, hl - 0.2, pv - 0.12, pv + 0.12,
                       eave_z - 0.42, eave_z - 0.20, mats["wood"])

        # Weathered terracotta shingle courses, ridge cap and purlin rows.
        for side in (-1.0, 1.0):
            for f, mat in ((0.16, mats["roof_dark"]), (0.32, mats["roof"]),
                           (0.48, mats["roof_dark"]), (0.64, mats["roof"]),
                           (0.80, mats["roof_dark"])):
                vv = side * over_w * (1.0 - f)
                zz = eave_z + (ridge_z - eave_z) * ((over_w - abs(vv)) / (over_w - 0.14))
                span_prism(-hl + 0.15, hl - 0.15, vv - 0.07, vv + 0.07,
                           zz - 0.045, zz + 0.045, mat)
            for f, mat in ((0.22, mats["roof"]), (0.44, mats["roof"]),
                           (0.66, mats["roof"]), (0.86, mats["roof"])):
                vv = side * over_w * (1.0 - f)
                zz = eave_z + (ridge_z - eave_z) * ((over_w - abs(vv)) / (over_w - 0.14))
                mesh.beam(at(-hl + 0.3, vv, zz), at(hl - 0.3, vv, zz),
                          0.075, mats["roof_dark"], depth=0.055)
        span_prism(-hl - 0.1, hl + 0.1, -0.10, 0.10,
                   ridge_z - 0.02, ridge_z + 0.10, mats["roof_dark"])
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

        # Rubble-coursed masonry joints: short vertical beds on selected courses.
        for ci in (1, 3, 5, 7, 8):
            z0 = 2.2 + ci * course
            z1 = z0 + course
            s = 0.994 if ci % 2 else 1.0
            for vi in range(0, len(ring), 2):
                px, py = scaled(s)[vi]
                mesh.beam((px, py, z0 + 0.06), (px, py, z1 - 0.06),
                          0.055, mats["stone_dark"], depth=0.055, sides=4)

        # Narrow stone-framed water/window openings on two faces.
        for vi, z0, h in ((1, 8.7, 1.7), (6, 12.0, 1.4)):
            p0, p1 = ring[vi], ring[(vi + 1) % len(ring)]
            mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
            mesh.beam((mx, my, z0), (mx, my, z0 + h), 0.48, mats["dark"],
                      depth=0.25, sides=4)
            mesh.beam((mx, my, z0 - 0.12), (mx, my, z0 + 0.04), 0.72,
                      mats["stone_course"], depth=0.30, sides=4)
            mesh.beam((mx, my, z0 + h - 0.04), (mx, my, z0 + h + 0.14), 0.72,
                      mats["stone_course"], depth=0.30, sides=4)
        # Water gate at the base of the river face.
        p0, p1 = ring[8], ring[9]
        mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
        mesh.beam((mx, my, 0.95), (mx, my, 3.05), 1.05, mats["dark"],
                  depth=0.28, sides=4)
        mesh.beam((mx, my, 3.05), (mx, my, 3.28), 1.45, mats["stone_course"],
                  depth=0.34, sides=4)

        # Second, shorter row of corbels under the timber hoarding.
        for i in range(len(ring)):
            p = scaled(1.04)[i]
            q = scaled(0.98)[i]
            mesh.beam((q[0], q[1], 17.75), (p[0], p[1], 18.25),
                      0.16, mats["wood"], depth=0.18)

        # Weathered shingle courses following the conical roof (separate
        # facet ticks so every piece stays welded to the roof surface).
        roof_z0, roof_z1 = 20.8, 34.2
        for fi, f in enumerate((0.14, 0.30, 0.46, 0.62, 0.78)):
            s = 1.10 + (0.06 - 1.10) * f
            zz = roof_z0 + (roof_z1 - roof_z0) * f
            ring_f = scaled(s)
            mat = mats["roof_dark"] if fi % 2 else mats["roof"]
            for i in range(len(ring_f)):
                a = ring_f[i]
                b = ring_f[(i + 1) % len(ring_f)]
                t0, t1 = 0.18, 0.82
                p = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0, zz)
                q = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1, zz)
                mesh.beam(p, q, 0.085, mat, depth=0.095, sides=4)

        # Gilded finial rod and cross above the shingled pyramid.
        mesh.beam((cx, cy, 34.15), (cx, cy, 35.2), 0.075, mats["roof_dark"],
                  sides=6)
        mesh.beam((cx, cy - 0.45, 34.95), (cx, cy + 0.45, 34.95), 0.07,
                  mats["roof_dark"], sides=4)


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
    # projecting coping course and low kerb at the deck seat
    quad(u0 + 0.08, u1 - 0.08, -hw + 0.01, hw - 0.01, Z_DECK - 0.20,
         Z_DECK - 0.04)
    quad(u0 + 0.20, u1 - 0.20, -hw + 0.01, hw - 0.01, BASE, 0.55)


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
        # open corner posts and a framed entrance bay
        for x, y in pav_ring:
            mesh.beam((x, y, z_deck), (x, y, z_deck + 2.2), 0.22, mats["wood"],
                      depth=0.22, sides=4)
        p0, p1 = pav_ring[3], pav_ring[0]
        mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
        mesh.beam((mx, my, z_deck + 0.10), (mx, my, z_deck + 1.75), 1.05,
                  mats["dark"], depth=0.16, sides=4)
        # shingle courses on the hipped pavilion roof
        for f, mat in ((0.22, mats["roof"]), (0.44, mats["roof_dark"]),
                       (0.66, mats["roof"])):
            s = 1.0 - (1.0 - 0.15) * f
            zz = z_deck + 2.2 + 2.7 * f
            rp = [(pxc + (x - pxc) * s, pyc + (y - pyc) * s) for x, y in pav_ring]
            for i in range(4):
                a, b = rp[i], rp[(i + 1) % 4]
                p = (a[0] + (b[0] - a[0]) * 0.15, a[1] + (b[1] - a[1]) * 0.15, zz)
                q = (a[0] + (b[0] - a[0]) * 0.85, a[1] + (b[1] - a[1]) * 0.85, zz)
                mesh.beam(p, q, 0.08, mat, depth=0.09, sides=4)
        mesh.beam((pxc, pyc, z_deck + 4.85), (pxc, pyc, z_deck + 5.45), 0.08,
                  mats["wood"], sides=6)
        mesh.beam((pxc - 0.30, pyc, z_deck + 5.18),
                  (pxc + 0.30, pyc, z_deck + 5.18), 0.07, mats["wood"], sides=4)

    # 5. Short Covered Link Gallery to Wasserturm ((-48.07..-39.34, -10.57..-5.25))
    _bridge_span(mesh, -45.5, -5.6, -42.5, -10.2, 4.2, z_deck, mats, lod, n_bents=2)

    # 6. Octagonal Stone Wasserturm (way/35862663)
    _build_wasserturm(mesh, mats, lod)


if __name__ == "__main__":
    lm.export("kapellbrucke", SIZE, build, grade=GRADE)
