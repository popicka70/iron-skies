"""Panathenaic Stadium (Kallimarmaro), Athens — mid-1944 state (spec 0010 R26, greece-1944).

Ancient stadium of Lycurgus (330 BC) & Herodes Atticus (144 AD), completely
reconstructed in Pentelic marble by Anastasios Metaxas in 1895-1896 for the
first modern Olympic Games; stood completely intact throughout mid-1944 (no
modern Olympic rings or temporary grandstands).

OSM anchor: relation/19023844 ("Panathenaic Stadium", 35,950.4 m2,
279.42 x 138.75 m envelope, bearing 131.41 deg: +X SE toward the curved
sphendone end, -X NW open entrance facing Stadium Square / Vasilissis Olgas).

Non-folding horseshoe geometry:
  Swept monotonically along a U-shaped spine (straight NE wing -> semicircular
  SE sphendone centered at x = +70.0 m with strictly positive inner radius
  r_in = 21.5 m to outer radius r_out = 68.5 m -> straight SW wing). Every
  cross-section station has identical non-intersecting radial distance ordering
  (inner track curb -> lower tiered marble cavea -> central diazoma walkway ->
  upper tiered marble cavea -> upper parapet -> outer retaining wall down to
  BASE = -14.0 m).

Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_origin = 93.05 m
MSL, ravine rises from 86.8 m at NW entrance to 100.0 m at SE track end and
108.9 m along the outer Ardittos rim). The track floor sits at z = +6.5 m
(99.55 m MSL, clear of the ravine floor), the marble rim rises to z = +24.8 m
(117.85 m MSL, clear of the flanking hills), and outer retaining walls +
stepped NW entrance forecourt descend to BASE = -14.0 m (79.05 m MSL).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (279.42, 138.75)
BASE = -14.0


def make_materials():
    # Warm off-white Pentelic marble (rebuilt 1895-1904) calibrated against noon
    # capture; warm reddish-brown crushed-brick/cinder running track.
    return {
        "marble": material("StadMarble", (0.42, 0.355, 0.255), 0.84),
        "marble_hi": material("StadTrim", (0.48, 0.41, 0.30), 0.82),
        "riser": material("StadRiser", (0.28, 0.23, 0.16), 0.89),
        "outer": material("StadOuterWall", (0.32, 0.265, 0.19), 0.90),
        "track": material("StadCinderTrack", (0.17, 0.11, 0.075), 0.95),
        "infield": material("StadInfield", (0.20, 0.15, 0.105), 0.94),
    }


def _horseshoe_stations(lod):
    """Monotonic U-shaped spine: list of (px, py, nx, ny) at inner curb r_in = 21.5 m."""
    x_open = -136.0
    x_curve = 69.5
    r_in = 21.5
    n_straight = (12, 8, 4)[lod]
    n_arc = (28, 18, 10)[lod]

    stations = []
    # 1. Straight NE wing (+Y side, x from x_open to x_curve)
    for k in range(n_straight):
        t = k / n_straight
        x = x_open + (x_curve - x_open) * t
        stations.append((x, r_in, 0.0, 1.0))

    # 2. Semicircular SE sphendone (angle +pi/2 -> -pi/2 inclusive)
    for k in range(n_arc + 1):
        a = 0.5 * math.pi - math.pi * (k / n_arc)
        ca, sa = math.cos(a), math.sin(a)
        stations.append((x_curve + r_in * ca, r_in * sa, ca, sa))

    # 3. Straight SW wing (-Y side, x from x_curve back to x_open)
    for k in range(1, n_straight + 1):
        t = k / n_straight
        x = x_curve + (x_open - x_curve) * t
        stations.append((x, -r_in, 0.0, -1.0))

    return stations


def _cavea_profile(z_track, lod):
    """Non-self-intersecting closed 2D radial profile (d, z, mat_key) for the seating bowl.

    d = 0 is inner marble track curb (r = 21.5 m); d = 47.0 is outer wall (r = 68.5 m).
    """
    n_low = (10, 5, 2)[lod]
    n_hi = (10, 5, 2)[lod]

    pts = []
    # Bottom of inner curb footing -> top of inner podium wall (d = 0)
    pts.append((0.0, BASE, "outer"))
    pts.append((0.0, z_track + 1.85, "marble_hi"))
    pts.append((1.1, z_track + 1.85, "marble_hi"))

    # Lower seating tier (d = 1.1 .. 22.0, z = z_track + 1.85 .. z_track + 9.85)
    d0, z0 = 1.1, z_track + 1.85
    d1, z1 = 22.0, z_track + 9.85
    for k in range(n_low):
        t0 = k / n_low
        t1 = (k + 1) / n_low
        da = d0 + (d1 - d0) * t0
        db = d0 + (d1 - d0) * t1
        za = z0 + (z1 - z0) * t0
        zb = z0 + (z1 - z0) * t1
        pts.append((da, zb, "riser"))
        pts.append((db, zb, "marble"))

    # Central horizontal diazoma walkway + marble parapet wall (d = 22.0 .. 25.2)
    pts.append((24.6, z1, "marble_hi"))
    pts.append((24.6, z1 + 1.15, "marble_hi"))
    pts.append((25.4, z1 + 1.15, "marble_hi"))

    # Upper seating tier (d = 25.4 .. 44.2, z = z1 + 1.15 .. z_track + 17.65)
    d2, z2 = 25.4, z1 + 1.15
    d3, z3 = 44.2, z_track + 17.65
    for k in range(n_hi):
        t0 = k / n_hi
        t1 = (k + 1) / n_hi
        da = d2 + (d3 - d2) * t0
        db = d2 + (d3 - d2) * t1
        zb = z2 + (z3 - z2) * t1
        pts.append((da, zb, "riser"))
        pts.append((db, zb, "marble"))

    # Upper perimeter promenade + marble parapet crown + outer retaining wall down to BASE
    pts.append((46.0, z3, "marble_hi"))
    pts.append((46.0, z3 + 1.15, "marble_hi"))
    pts.append((47.0, z3 + 1.15, "marble_hi"))
    pts.append((47.0, BASE, "outer"))
    return pts


def build(m, lod):
    mats = make_materials()
    z_track = 5.80  # 98.85 m MSL — clears GLO-90 SW Ardittos hill slope (~98.2 m at track edge)

    stations = _horseshoe_stations(lod)
    profile = _cavea_profile(z_track, lod)
    n_st = len(stations)
    n_pr = len(profile)

    # --- 1. Swept Pentelic Marble Horseshoe Cavea (guaranteed manifold, zero folding) ---
    # Generate grid of vertices: ring[s][p]
    ring_starts = []
    for px, py, nx, ny in stations:
        ring_starts.append(len(m.verts))
        for d, z, _ in profile:
            m.verts.append((px + nx * d, py + ny * d, z))

    # Connect adjacent stations with clean outward-facing quads per material
    # (along NE wing: r0->r1 is +X, p->q is +Y/+Z, so (r0+p, r1+p, r1+q, r0+q) has outward +Z/-Y normal!)
    for s in range(n_st - 1):
        r0 = ring_starts[s]
        r1 = ring_starts[s + 1]
        for p in range(n_pr):
            q = (p + 1) % n_pr
            mat_key = profile[q][2] if q != 0 else "outer"
            m.add_faces(0, [(r0 + p, r1 + p, r1 + q, r0 + q)], mats[mat_key])

    # Cap the two open NW wing ends (s = 0 at NE wing, s = n_st - 1 at SW wing) with solid 1.5 m marble end-walls
    for end_idx in (0, n_st - 1):
        px, py, nx, ny = stations[end_idx]
        top_pts = [(d, z) for d, z, _ in profile[1:-1]]
        for k in range(len(top_pts) - 1):
            da, za = top_pts[k]
            db, zb = top_pts[k + 1]
            if abs(db - da) < 1e-4:
                continue
            y0, y1 = py + ny * da, py + ny * db
            if y0 > y1:
                y0, y1 = y1, y0
                za, zb = zb, za
            lo_e = [(px - 1.4, y0, BASE), (px + 0.2, y0, BASE),
                    (px + 0.2, y1, BASE), (px - 1.4, y1, BASE)]
            hi_e = [(px - 1.4, y0, za), (px + 0.2, y0, za),
                    (px + 0.2, y1, zb), (px - 1.4, y1, zb)]
            m.prism(lo_e, hi_e, mats["marble"])

    # --- 2. Monumental NW Entrance Wing Piers / Propylaea Buttresses (x = -136 .. -139.2) ---
    for sy in (-1.0, 1.0):
        # Projecting marble end-wing buttress wall at the open entrance (stadium_cc0.jpg)
        m.block(-137.4, sy * 44.5, BASE, 3.4, 46.5, -BASE + z_track + 2.2, mats["outer"])
        # Inner marble pier framing the stadium entrance mouth (y = ±21.5)
        m.block(-137.4, sy * 22.8, BASE, 3.6, 4.2, -BASE + z_track + 5.8, mats["marble_hi"])
        m.block(-137.4, sy * 22.8, z_track + 5.8, 4.0, 4.6, 0.65, mats["marble_hi"])
        # Sloping outer wing-end marble cornice balustrade
        m.beam((-136.6, sy * 23.0, z_track + 2.4),
               (-136.6, sy * 67.5, z_track + 18.8),
               1.8, mats["marble_hi"], depth=1.1, sides=4)

    # Low marble entrance parapet & stepped forecourt descending to NW plaza (x = -139.2 .. -136.0)
    m.block(-137.4, 0.0, BASE, 3.6, 43.2, -BASE + z_track, mats["outer"])
    # Low stone entrance balustrade across the mouth (stadium_cc0.jpg; open central gate)
    m.block(-137.6, -13.5, z_track, 1.1, 14.0, 1.5, mats["marble_hi"])
    m.block(-137.6, +13.5, z_track, 1.1, 14.0, 1.5, mats["marble_hi"])

    # --- 3. Dark Cinder U-Shaped Running Track & Central Infield (z = z_track) ---
    x_open = -136.0
    x_curve = 69.5
    r_in = 21.8  # slight overlap into inner podium wall so zero gap
    n_arc_t = (24, 16, 10)[lod]

    # Straight track slab (x in [-136.0 .. +69.5], y in [-21.8 .. +21.8])
    m.block(0.5 * (x_open + x_curve), 0.0, BASE, x_curve - x_open, 2.0 * r_in,
            -BASE + z_track, mats["track"])
    # Semicircular sphendone track floor (CCW winding -pi/2 -> +pi/2 so top faces +Z!)
    arc_pts = [(x_curve + r_in * math.cos(-0.5 * math.pi + math.pi * k / n_arc_t),
                r_in * math.sin(-0.5 * math.pi + math.pi * k / n_arc_t))
               for k in range(n_arc_t + 1)]
    m.prism([(x, y, BASE) for x, y in arc_pts],
            [(x, y, z_track) for x, y in arc_pts], mats["track"])

    # Subtle paler central infield oval + white marble turning curb (LOD0/1)
    if lod < 2:
        r_inf = 11.2
        m.block(-32.0, 0.0, z_track + 0.04, 186.0, 2.0 * r_inf, 0.08, mats["infield"])
        inf_arc = [(61.0 + r_inf * math.cos(-0.5 * math.pi + math.pi * k / 12),
                    r_inf * math.sin(-0.5 * math.pi + math.pi * k / 12))
                   for k in range(13)]
        m.prism([(x, y, z_track + 0.04) for x, y in inf_arc],
                [(x, y, z_track + 0.12) for x, y in inf_arc], mats["infield"])
        # Pale marble oval track lane curb
        m.block(-32.0, +r_inf + 0.3, z_track + 0.06, 186.0, 0.45, 0.14, mats["marble_hi"])
        m.block(-32.0, -r_inf - 0.3, z_track + 0.06, 186.0, 0.45, 0.14, mats["marble_hi"])

    # --- 4. Radial Marble Stair Aisles (Klimakes) Dividing Cavea Wedges (LOD0) ---
    if lod == 0:
        for s_idx in range(1, n_st - 1, 2):
            px, py, nx, ny = stations[s_idx]
            # Radial stair strip rising cleanly over lower and upper seating slopes
            p0 = (px + nx * 1.2, py + ny * 1.2, z_track + 2.05)
            p1 = (px + nx * 22.0, py + ny * 22.0, z_track + 10.05)
            m.beam(p0, p1, 0.95, mats["marble_hi"], depth=0.35, sides=4)
            p2 = (px + nx * 25.4, py + ny * 25.4, z_track + 11.20)
            p3 = (px + nx * 44.2, py + ny * 44.2, z_track + 17.85)
            m.beam(p2, p3, 0.95, mats["marble_hi"], depth=0.35, sides=4)


if __name__ == "__main__":
    export("panathenaic-stadium", SIZE, build)
