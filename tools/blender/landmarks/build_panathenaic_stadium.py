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
  SE sphendone centered at x = +69.5 m with strictly positive inner radius
  R_IN = 21.5 m to outer face 47.0 m -> straight SW wing). Every cross-section
  station has an identical non-intersecting radial distance ordering (inner
  podium wall -> stepped lower cavea -> diazoma walkway with marble parapet ->
  stepped upper cavea -> top promenade and parapet -> projecting cornice ->
  outer retaining wall down to BASE = -14.0 m).

Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_origin = 93.05 m
MSL, ravine rises from 86.8 m at NW entrance to 100.0 m at SE track end and
108.9 m along the outer Ardittos rim). The track floor sits at z = +5.8 m
(99.55 m MSL), the marble rim at z = +24.4 m (117.45 m MSL), and the outer
retaining walls descend to BASE = -14.0 m (79.05 m MSL).

Wave 43G (model-only): the unchanged swept cavea and placement frame gain
individual marble seat rows with moulded podium and diazoma parapet, radial
stair aisles (klimakes) with kerbs, a diazoma balustrade/pedestal line, the
sphendone vaulted tunnel portal, carved propylaea entrance piers with a Doric
colonnade and herm posts, outer-wall buttress pilasters and a projecting
cornice, and a dark cinder track with pale marble kerbs. Pentelic marble stays
<= 0.43 linear RGB; 0 textures.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (279.424, 138.754)
BASE = -14.0

X_OPEN = -136.0
X_CURVE = 69.5
R_IN = 21.5
D_OUT = 47.0


def make_materials():
    # Pentelic marble: warm off-white capped at <= 0.43 linear so noon sun
    # never clips; the cinder track is deliberately dark.
    return {
        "marble": material("StadMarble", (0.425, 0.395, 0.325), 0.86),
        "marble_hi": material("StadTrim", (0.43, 0.405, 0.345), 0.82),
        "marble_dark": material("StadPlinth", (0.315, 0.285, 0.23), 0.90),
        "riser": material("StadRiser", (0.365, 0.33, 0.26), 0.89),
        "outer": material("StadOuterWall", (0.33, 0.30, 0.245), 0.91),
        "track": material("StadCinderTrack", (0.135, 0.088, 0.058), 0.95),
        "infield": material("StadInfield", (0.215, 0.145, 0.09), 0.94),
        "void": material("StadPortalVoid", (0.022, 0.020, 0.018), 0.97),
    }


def _horseshoe_stations(lod):
    """Monotonic U-shaped spine: list of (px, py, nx, ny) at inner face R_IN."""
    n_straight = (14, 9, 3)[lod]
    n_arc = (36, 22, 9)[lod]

    stations = []
    # 1. Straight NE wing (+Y side, x from X_OPEN to X_CURVE)
    for k in range(n_straight):
        t = k / n_straight
        x = X_OPEN + (X_CURVE - X_OPEN) * t
        stations.append((x, R_IN, 0.0, 1.0))

    # 2. Semicircular SE sphendone (angle +pi/2 -> -pi/2 inclusive)
    for k in range(n_arc + 1):
        a = 0.5 * math.pi - math.pi * (k / n_arc)
        ca, sa = math.cos(a), math.sin(a)
        stations.append((X_CURVE + R_IN * ca, R_IN * sa, ca, sa))

    # 3. Straight SW wing (-Y side, x from X_CURVE back to X_OPEN)
    for k in range(1, n_straight + 1):
        t = k / n_straight
        x = X_CURVE + (X_OPEN - X_CURVE) * t
        stations.append((x, -R_IN, 0.0, -1.0))

    return stations, n_straight, n_arc


def _cavea_profile(z_track, lod):
    """Closed (d, z, material) radial profile of the seating bowl.

    d = 0 is the inner podium face at r = R_IN; d = 47.0 is the outer wall.
    """
    n_low = (14, 6, 2)[lod]
    n_hi = (12, 5, 2)[lod]

    pts = []
    # Inner podium wall: plinth course, marble face and moulded coping.
    pts.append((0.0, BASE, "outer"))
    pts.append((0.0, z_track + 0.45, "outer"))
    pts.append((0.0, z_track + 1.05, "marble_dark"))
    pts.append((0.80, z_track + 1.05, "marble_hi"))
    pts.append((0.80, z_track + 1.30, "marble_hi"))

    # Lower cavea: individual seat rows (riser + tread).
    d0, z0 = 0.95, z_track + 1.30
    d1, z1 = 21.6, z_track + 9.55
    rise = (z1 - z0) / n_low
    tread = (d1 - d0) / n_low
    for k in range(n_low):
        d = d0 + tread * k
        z = z0 + rise * (k + 1)
        pts.append((d, z, "riser"))
        pts.append((d + tread, z, "marble"))

    # Diazoma walkway with marble parapet (balteus).
    pts.append((24.7, z1, "marble"))
    pts.append((24.7, z1 + 0.85, "marble_hi"))
    pts.append((25.35, z1 + 0.85, "marble_hi"))
    pts.append((25.35, z1 + 1.05, "riser"))

    # Upper cavea.
    d2, z2 = 25.5, z1 + 1.05
    d3, z3 = 44.0, z_track + 17.55
    rise2 = (z3 - z2) / n_hi
    tread2 = (d3 - d2) / n_hi
    for k in range(n_hi):
        d = d2 + tread2 * k
        z = z2 + rise2 * (k + 1)
        pts.append((d, z, "riser"))
        pts.append((d + tread2, z, "marble"))

    # Top promenade, parapet crown, projecting cornice, outer retaining wall.
    pts.append((45.9, z3, "marble"))
    pts.append((45.9, z3 + 1.00, "marble_hi"))
    pts.append((46.55, z3 + 1.00, "marble_hi"))
    pts.append((46.55, z3 + 0.80, "marble_dark"))
    pts.append((47.30, z3 + 0.60, "marble_hi"))
    pts.append((47.30, z3 - 0.30, "marble_dark"))
    pts.append((47.00, z3 - 0.75, "outer"))
    pts.append((47.00, BASE, "outer"))
    return pts


def _radial_block(m, st, d, s, z0, dz, depth, width, mat):
    """Axis box in the station frame: d along the radial normal, s along tangent."""
    px, py, nx, ny = st
    tx, ty = -ny, nx
    cx = px + nx * d + tx * s
    cy = py + ny * d + ty * s

    def ring(z):
        return [
            (cx + nx * a * depth / 2 + tx * b * width / 2,
             cy + ny * a * depth / 2 + ty * b * width / 2, z)
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]

    m.prism(ring(z0), ring(z0 + dz), mat)


def _newell(verts, face):
    nx = ny = nz = 0.0
    n = len(face)
    for i in range(n):
        a = verts[face[i]]
        b = verts[face[(i + 1) % n]]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return nx, ny, nz


def _solid(m, verts, faces, mat, interior=None):
    """Append a closed solid, orienting every face away from its interior."""
    if interior is None:
        interior = tuple(sum(v[i] for v in verts) / len(verts) for i in range(3))
    start = len(m.verts)
    m.verts.extend(verts)
    fixed = []
    for face in faces:
        nx, ny, nz = _newell(verts, face)
        cx = sum(verts[i][0] for i in face) / len(face)
        cy = sum(verts[i][1] for i in face) / len(face)
        cz = sum(verts[i][2] for i in face) / len(face)
        if nx * (cx - interior[0]) + ny * (cy - interior[1]) + nz * (cz - interior[2]) < 0:
            face = tuple(reversed(face))
        fixed.append(tuple(start + i for i in face))
    m.add_faces(0, fixed, mat)


def _plate(m, verts, faces, mat, outward):
    """Append thin applied faces whose normal points along `outward`."""
    start = len(m.verts)
    m.verts.extend(verts)
    fixed = []
    for face in faces:
        nx, ny, nz = _newell(verts, face)
        if nx * outward[0] + ny * outward[1] + nz * outward[2] < 0:
            face = tuple(reversed(face))
        fixed.append(tuple(start + i for i in face))
    m.add_faces(0, fixed, mat)


def _end_slab(m, st, profile, x0, x1, mat):
    """Solid end wall filling the cavea cross-section between x0 and x1."""
    px, py, nx, ny = st
    n = len(profile)

    def at(i, x):
        d, z, _ = profile[i]
        return (x, py + ny * d, z)

    verts = [at(i, x0) for i in range(n)] + [at(i, x1) for i in range(n)]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, j + n, i + n))
    interior = (0.5 * (x0 + x1), py + ny * 23.5, 0.5 * (BASE + 6.0))
    _solid(m, verts, faces, mat, interior)


def _ring_band(m, cx, cy, r0, r1, a0, a1, segs, z0, z1, mat):
    """Closed annular band (sector) between radii r0/r1 and heights z0/z1."""
    verts = []
    for r, z in ((r0, z0), (r1, z0), (r1, z1), (r0, z1)):
        for k in range(segs + 1):
            a = a0 + (a1 - a0) * k / segs
            verts.append((cx + r * math.cos(a), cy + r * math.sin(a), z))
    stride = segs + 1
    faces = []
    for loop in range(4):
        nxt = (loop + 1) % 4
        for k in range(segs):
            i = loop * stride + k
            j = nxt * stride + k
            faces.append((i, i + 1, j + 1, j))
    faces.append((0, stride, 2 * stride, 3 * stride))
    end = segs
    faces.append((end, end + 3 * stride, end + 2 * stride, end + stride))
    am = 0.5 * (a0 + a1)
    interior = (cx + 0.5 * (r0 + r1) * math.cos(am),
                cy + 0.5 * (r0 + r1) * math.sin(am), 0.5 * (z0 + z1))
    _solid(m, verts, faces, mat, interior)


def _arch_portal(m, x_face, cy, cz, r, segs, mat_stone, mat_void, mat_key):
    """Vaulted tunnel portal applied to the sphendone outer wall face."""
    # Recessed dark opening (arch-shaped fan), just inside the wall face.
    pts = [(x_face + 0.02, cy, cz)]
    for i in range(segs + 1):
        a = math.pi * i / segs
        pts.append((x_face + 0.02, cy + r * math.cos(a), cz + r * math.sin(a)))
    faces = [(0, i + 1, i + 2) for i in range(segs)]
    _plate(m, pts, faces, mat_void, (-1.0, 0.0, 0.0))

    # Voussoir ring around the opening (a half-annulus solid).
    x0, x1 = x_face - 0.10, x_face + 0.30
    for i in range(segs):
        a0 = math.pi * i / segs
        a1 = math.pi * (i + 1) / segs
        i0 = (cy + r * math.cos(a0), cz + r * math.sin(a0))
        i1 = (cy + r * math.cos(a1), cz + r * math.sin(a1))
        o0 = (cy + (r + 0.55) * math.cos(a0), cz + (r + 0.55) * math.sin(a0))
        o1 = (cy + (r + 0.55) * math.cos(a1), cz + (r + 0.55) * math.sin(a1))
        verts = [(x0, i0[0], i0[1]), (x0, o0[0], o0[1]),
                 (x0, o1[0], o1[1]), (x0, i1[0], i1[1]),
                 (x1, i0[0], i0[1]), (x1, o0[0], o0[1]),
                 (x1, o1[0], o1[1]), (x1, i1[0], i1[1])]
        faces = [(0, 1, 2, 3), (4, 7, 6, 5),
                 (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        am = 0.5 * (a0 + a1)
        _solid(m, verts, faces, mat_stone,
               (0.5 * (x0 + x1), cy + (r + 0.27) * math.cos(am),
                cz + (r + 0.27) * math.sin(am)))
    # Impost blocks and keystone.
    for s in (-1.0, 1.0):
        m.block(x_face - 0.15, cy + s * (r + 0.75), cz - 0.9, 0.55, 1.5, 1.8,
                mat_key)
    m.block(x_face - 0.15, cy, cz + r + 0.62, 0.55, 1.1, 1.35, mat_key)


def _doric_column(m, cx, cy, z0, height, r, mat_s, mat_t, lod, sides):
    section(m, cx, cy, [(z0, r * 1.20), (z0 + 0.30, r * 1.05),
                        (z0 + height * 0.72, r * 0.82),
                        (z0 + height - 0.45, r * 0.95)], mat_s, sides)
    m.block(cx, cy, z0 + height - 0.45, r * 2.3, r * 2.3, 0.45, mat_t)
    m.block(cx, cy, z0 - 0.14, r * 2.55, r * 2.55, 0.30, mat_t)
    if lod == 0:
        # six shallow flutes implied by alternating narrow shadow strips
        for i in range(6):
            a = math.tau * i / 6.0 + math.pi / 6.0
            px = cx + math.cos(a) * r * 0.92
            py = cy + math.sin(a) * r * 0.92
            m.beam((px, py, z0 + 0.7), (px, py, z0 + height - 0.65),
                   0.075, mat_t, sides=4)


def build(m, lod):
    mats = make_materials()
    z_track = 5.80

    stations, n_straight, n_arc = _horseshoe_stations(lod)
    profile = _cavea_profile(z_track, lod)
    n_st = len(stations)
    n_pr = len(profile)

    # --- 1. Swept Pentelic marble horseshoe cavea ---
    ring_starts = []
    for px, py, nx, ny in stations:
        ring_starts.append(len(m.verts))
        for d, z, _ in profile:
            m.verts.append((px + nx * d, py + ny * d, z))

    for s in range(n_st - 1):
        r0 = ring_starts[s]
        r1 = ring_starts[s + 1]
        for p in range(n_pr):
            q = (p + 1) % n_pr
            mat_key = profile[p][2] if p != n_pr - 1 else "outer"
            m.add_faces(0, [(r0 + p, r1 + p, r1 + q, r0 + q)], mats[mat_key])

    # Solid marble end walls at the two open NW wing ends.
    for end_idx in (0, n_st - 1):
        px, py, nx, ny = stations[end_idx]
        _end_slab(m, stations[end_idx], profile, px - 0.90, px - 0.03,
                  mats["marble"])

    # --- 2. Radial stair aisles (klimakes) over both seat flights ---
    if lod == 0:
        aisles = list(range(2, n_st - 2, 3))
        n_low, n_hi = 14, 12
        d0, z0 = 0.95, z_track + 1.30
        d1, z1 = 21.6, z_track + 9.55
        rise = (z1 - z0) / n_low
        tread = (d1 - d0) / n_low
        d2, z2 = 25.5, z1 + 1.05
        d3, z3 = 44.0, z_track + 17.55
        rise2 = (z3 - z2) / n_hi
        tread2 = (d3 - d2) / n_hi
        for idx in aisles:
            st = stations[idx]
            for k in range(n_low):
                d = d0 + tread * k
                z = z0 + rise * k
                _radial_block(m, st, d + tread / 2, 0.0, z + rise - 0.06,
                              rise + 0.20, tread + 0.10, 1.02, mats["marble_hi"])
            for k in range(n_hi):
                d = d2 + tread2 * k
                z = z2 + rise2 * k
                _radial_block(m, st, d + tread2 / 2, 0.0, z + rise2 - 0.06,
                              rise2 + 0.20, tread2 + 0.10, 1.02, mats["marble_hi"])

    # --- 3. Diazoma parapet pedestals (balustraded walkway line) ---
    z_walk = z_track + 9.55
    if lod == 0:
        for idx in range(1, n_st - 1, 4):
            _radial_block(m, stations[idx], 25.15, 0.0, z_walk + 0.85, 0.62,
                          0.42, 0.58, mats["marble_hi"])
    elif lod == 1:
        for idx in range(2, n_st - 2, 7):
            _radial_block(m, stations[idx], 25.15, 0.0, z_walk + 0.85, 0.55,
                          0.40, 0.55, mats["marble_hi"])

    # --- 4. NW entrance: propylaea piers, Doric colonnade and herm posts ---
    # Retaining wall closing the mouth under the track ends and forecourt.
    m.block(-137.4, 0.0, BASE + 1.0, 3.6, 43.2, -BASE + z_track - 1.2,
            mats["outer"])
    for sy in (-1.0, 1.0):
        # Raised entrance terrace carrying each wing's Doric stoa.
        base_z = z_track + 2.2
        m.block(-137.2, sy * 34.0, z_track, 3.0, 20.4, base_z - z_track,
                mats["outer"])
        # Carved pylon pier framing the stadium mouth (y = +-21.5).
        m.block(-137.2, sy * 22.8, BASE + 1.5, 3.4, 4.6,
                -BASE + z_track - 0.1, mats["outer"])
        m.block(-137.0, sy * 22.8, z_track + 1.4, 4.2, 5.0, 6.4, mats["marble"])
        m.block(-136.8, sy * 22.8, z_track + 7.8, 4.6, 5.4, 0.65,
                mats["marble_hi"])
        m.block(-136.7, sy * 22.8, z_track + 8.45, 3.4, 3.9, 0.70,
                mats["marble_hi"])

        # Doric colonnade standing on the entrance terrace.
        for k in range(3):
            cy = sy * (26.5 + 6.6 * k)
            _doric_column(m, -137.2, cy, base_z, 5.4, 0.55,
                          mats["marble"], mats["marble_hi"], lod, (12, 8, 6)[lod])
        # Entablature and triglyph frieze over the colonnade.
        m.block(-137.96, sy * 33.1, base_z + 5.35, 2.08, 20.6, 0.80,
                mats["marble_hi"])
        m.block(-137.96, sy * 33.1, base_z + 6.15, 2.08, 21.0, 0.70,
                mats["marble"])
        if lod == 0:
            for k in range(1, 7):
                m.block(-139.12, sy * (24.2 + 2.9 * k), base_z + 6.22,
                        0.34, 0.5, 0.52, mats["marble_dark"])

        # Herm posts flanking the central gate mouth.
        for k in range(4):
            hy = sy * (14.0 + 2.6 * k)
            m.block(-137.9, hy, z_track - 0.45, 1.0, 1.0, 4.35,
                    mats["marble"])
            m.block(-137.9, hy, z_track + 3.4, 1.25, 1.25, 0.55, mats["marble_hi"])

    # Low entrance balustrade across the mouth with a central gate opening.
    m.block(-137.7, -13.8, z_track - 0.3, 1.0, 13.6, 1.8, mats["marble_hi"])
    m.block(-137.7, +13.8, z_track - 0.3, 1.0, 13.6, 1.8, mats["marble_hi"])
    if lod == 0:
        for s in (-1.0, 1.0):
            for k in range(5):
                m.block(-137.7, s * (7.6 + 2.55 * k), z_track + 0.9, 0.75, 0.8,
                        0.55, mats["marble"])

    # --- 5. Sphendone vaulted tunnel portal on the outer face ---
    x_face = X_CURVE + R_IN + D_OUT + 0.28
    _arch_portal(m, x_face, 0.0, z_track + 1.15, 2.55, (11, 7, 5)[lod],
                 mats["marble_hi"], mats["void"], mats["marble_dark"])

    # --- 6. Outer-wall buttress pilasters on the straight wings ---
    if lod < 2:
        z_hi = z_track + 17.55
        for wing_first, wing_last in ((0, n_straight - 1),
                                      (n_st - n_straight, n_st - 1)):
            for idx in range(wing_first, wing_last, 2 if lod == 0 else 3):
                st = stations[idx]
                _radial_block(m, st, 47.05, 0.0, z_track - 4.5,
                              z_hi - (z_track - 4.5) - 1.2, 0.42, 0.95,
                              mats["marble_dark"])
                _radial_block(m, st, 47.05, 0.0, z_hi - 1.05, 0.55, 0.55, 1.25,
                              mats["marble_hi"])

    # --- 7. Dark cinder track, infield and pale marble kerbs ---
    x_curve = X_CURVE
    r_track = 21.8
    n_arc_t = (36, 24, 12)[lod]

    m.block(0.5 * (X_OPEN + x_curve), 0.0, BASE + 0.5, x_curve - X_OPEN,
            2.0 * r_track, -BASE + z_track - 0.5, mats["track"])
    arc_pts = [(x_curve + r_track * math.cos(-0.5 * math.pi + math.pi * k / n_arc_t),
                r_track * math.sin(-0.5 * math.pi + math.pi * k / n_arc_t))
               for k in range(n_arc_t + 1)]
    m.prism([(x, y, BASE + 0.5) for x, y in arc_pts],
            [(x, y, z_track) for x, y in arc_pts], mats["track"])

    if lod < 2:
        r_inf = 11.2
        m.block(-32.0, 0.0, z_track + 0.04, 186.0, 2.0 * r_inf, 0.08,
                mats["infield"])
        inf_arc = [(61.0 + r_inf * math.cos(-0.5 * math.pi + math.pi * k / 12),
                    r_inf * math.sin(-0.5 * math.pi + math.pi * k / 12))
                   for k in range(13)]
        m.prism([(x, y, z_track + 0.04) for x, y in inf_arc],
                [(x, y, z_track + 0.12) for x, y in inf_arc], mats["infield"])
        # Pale marble infield kerbs on both straights and the sphendone curve.
        m.block(-32.0, +r_inf + 0.32, z_track + 0.04, 186.0, 0.46, 0.15,
                mats["marble_hi"])
        m.block(-32.0, -r_inf - 0.32, z_track + 0.04, 186.0, 0.46, 0.15,
                mats["marble_hi"])
        _ring_band(m, 61.0, 0.0, r_inf + 0.10, r_inf + 0.55,
                   -0.5 * math.pi, 0.5 * math.pi, 12,
                   z_track + 0.04, z_track + 0.19, mats["marble_hi"])
        # Podium-wall plinth kerb around the track (inner cavea footing).
        for s in (-1.0, 1.0):
            m.block(0.5 * (X_OPEN + x_curve), s * (r_track - 0.28),
                    z_track + 0.05, x_curve - X_OPEN, 0.5, 0.22,
                    mats["marble_dark"])


if __name__ == "__main__":
    export("panathenaic-stadium", SIZE, build)
