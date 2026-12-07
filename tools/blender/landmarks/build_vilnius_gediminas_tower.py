"""Gediminas Castle Tower (Gedimino pilies bokstas) — Vilnius, Lithuania (spec 0010 R20a, baltics-1944).

Surviving three-storey octagonal Gothic red-brick western tower of the Upper
Castle of Vilnius atop Gediminas Hill (rebuilt in brick by Grand Duke Vytautas
in 1409; restored in 1933 by Polish architect Jan Borowski; ~20 m tower height
standing ~48 m above Cathedral Square).

Mid-1944 state: standing intact after the 1933 restoration (the post-war 1948-60
restoration repaired minor July 1944 battle scars while preserving the same
three-storey octagonal brick silhouette). Plain architectural exterior only: no
flags or flagpoles.

OSM anchor: way/24569542 (Gedimino pilis, historic=castle) in
lithuania-261204.osm.pbf; oriented envelope 13.451 x 13.823 m, bearing
124.5612 deg.

Height source: europe-30m-tiles-1944 (tile 56,15; H0 = 127.53 m MSL, ring
range 124.78..129.70 m MSL on the steep Castle Hill crown). Placed with
ground_fit = "max_skirt" and deep -10.0 m fieldstone rubble footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (13.451, 13.823)
BASE = -10.0

# Exact OSM octagonal footprint of way/24569542 in model-local metres
OCT_RING = [
    (+2.35, -6.91), (+6.72, -2.75), (+6.67, +2.96), (+2.52, +6.91),
    (-3.08, +6.73), (-6.72, +3.15), (-6.72, -3.12), (-2.52, -6.91),
]


def make_materials():
    return {
        # Deep Baltic Gothic red-brown brick (linear RGB calibrated from in-game noon capture)
        "brick": material("GediminasBrick", (0.195, 0.038, 0.019), 0.91),
        "brick_trim": material("GediminasBrickTrim", (0.145, 0.030, 0.016), 0.93),
        # Dark glacial-boulder fieldstone rubble base plinth
        "rubble": material("GediminasFieldstone", (0.135, 0.120, 0.100), 0.96),
        "deck": material("GediminasDeck", (0.115, 0.105, 0.095), 0.95),
        "dark": material("GediminasWindow", (0.032, 0.035, 0.042), 0.82),
    }


def scale_ring(ring, s, z):
    return [(x * s, y * s, z) for x, y in ring]


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    trim = mats["brick_trim"]
    rubble = mats["rubble"]
    deck = mats["deck"]
    dark = mats["dark"]

    # Ensure CCW winding for outward normals
    area2 = sum(OCT_RING[i][0] * OCT_RING[(i + 1) % 8][1] - OCT_RING[(i + 1) % 8][0] * OCT_RING[i][1]
                for i in range(8))
    ring = OCT_RING if area2 > 0 else list(reversed(OCT_RING))

    # 1. Battered fieldstone rubble foundation & lower plinth (-10.0 .. +3.2 m)
    m.prism(scale_ring(ring, 1.07, BASE), scale_ring(ring, 1.02, 0.0), rubble)
    m.prism(scale_ring(ring, 1.02, 0.0), scale_ring(ring, 1.00, 3.2), rubble)

    # 2. Three-storey octagonal red-brick tower shaft (3.2 .. 19.4 m) with brick stringcourses
    m.prism(scale_ring(ring, 1.00, 3.2), scale_ring(ring, 0.99, 8.6), brick)
    m.prism(scale_ring(ring, 1.025, 8.6), scale_ring(ring, 1.025, 9.15), trim)
    m.prism(scale_ring(ring, 0.985, 9.15), scale_ring(ring, 0.975, 14.2), brick)
    m.prism(scale_ring(ring, 1.015, 14.2), scale_ring(ring, 1.015, 14.75), trim)
    m.prism(scale_ring(ring, 0.97, 14.75), scale_ring(ring, 0.965, 18.8), brick)

    # 3. Corbelled brick top cornice & flat observation parapet (18.8 .. 20.2 m, NO flag!)
    m.prism(scale_ring(ring, 0.965, 18.8), scale_ring(ring, 1.02, 19.35), trim)
    # Hollow parapet rim around recessed viewing deck (z = 19.35 .. 20.25 m)
    outer_top = scale_ring(ring, 1.02, 19.35)
    inner_top = scale_ring(ring, 0.84, 19.35)
    m.prism(scale_ring(ring, 0.86, 18.8), scale_ring(ring, 0.86, 19.15), deck)
    for i in range(8):
        j = (i + 1) % 8
        lo = [outer_top[i], outer_top[j], inner_top[j], inner_top[i]]
        hi = [(p[0], p[1], 20.25) for p in lo]
        m.prism(lo, hi, brick)

    # 4. Recessed Gothic arched windows & entrance portal across all 8 faces
    if lod < 2:
        for i in range(8):
            p0, p1 = ring[i], ring[(i + 1) % 8]
            mx, my = (p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            L = math.hypot(dx, dy)
            nx, ny = dy / L, -dx / L  # Outward normal for CCW ring
            # Ensure outward
            if nx * mx + ny * my < 0:
                nx, ny = -nx, -ny
            tx, ty = -ny, nx
            # Ground-floor portal on face 0 & 4, arched windows on 2nd and 3rd storeys
            levels = [(4.4, 1.25, 2.5), (10.2, 1.15, 2.3), (15.6, 1.05, 1.9)]
            if i in (0, 4):
                levels[0] = (0.4, 1.85, 3.6)
            for z0, w, h in levels:
                if lod == 1 and z0 == 15.6:
                    continue
                hw = w / 2.0
                scale_f = 1.025 if z0 < 3.0 else 0.995
                ox, oy = nx * 0.14, ny * 0.14
                pts = [
                    (mx * scale_f - tx * hw + ox, my * scale_f - ty * hw + oy, z0),
                    (mx * scale_f + tx * hw + ox, my * scale_f + ty * hw + oy, z0),
                    (mx * scale_f + tx * hw + ox, my * scale_f + ty * hw + oy, z0 + h * 0.72),
                    (mx * scale_f + ox, my * scale_f + oy, z0 + h),
                    (mx * scale_f - tx * hw + ox, my * scale_f - ty * hw + oy, z0 + h * 0.72),
                ]
                m.add(pts, [tuple(range(len(pts)))], dark)


if __name__ == "__main__":
    export("vilnius-gediminas-tower", SIZE, build)
