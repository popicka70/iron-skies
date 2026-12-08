"""Alexander-Svirsky Monastery — mid-June 1944 (spec 0010 R31 companion).

Anchor: relation/19278225 (amenity=monastery) in the pinned north-western
federal district extract (northwestern-fed-district-261204.osm.pbf).
Oriented envelope: 274.442 x 662.669 m, +X bearing 316.9424 deg (NW), +Y SW,
Z up; placement origin H0 = 27.00 m MSL on the Roshchinskoye lakeside ridge.

Mid-June 1944 state (just before the 21 June 1944 Svir-Petrozavodsk offensive):
Twin monastic cloisters stood in stone along the ridge overlooking Lake
Roshchinskoye:
  - Trinity (Troitsky) Cloister (-Y knoll): five-domed Trinity Cathedral (1697),
    iconic 1646 Three-Tented Belfry (Zvonitsa), Intercession Church & Refectory
    (1536), St. John of Damascus Church, and four 2-storey whitewashed cell
    quadrangle ranges.
  - Transfiguration (Preobrazhensky) Cloister (+Y ridge): monumental
    single-domed Transfiguration Cathedral (1641), SS. Zechariah & Elizabeth
    Church, Holy Gate & domed Church of St. Nicholas (1791) flanked by the
    Abbot's/Eastern cell wings, Brethren wing, 1903-04 Bell Tower, Labourers'
    House, and lakeside chapels.
Weathered limewash walls with muted verdigris/oxidized sheet-metal domes and
slate-green pitched roofs (1941-44 wartime state, plain finials/crosses only,
no regime insignia).

Ground: GLO-90 terrain across the 663 m parcel spans dz = -10.81..+6.71 m.
Every building embeds its sampled GLO-90 dz with deep masonry footings
descending 3.5 m below its lowest footprint corner so nothing floats on the
ridge slopes; a hidden fit-check island slab sits at z = -15.0..-14.2 m
(below all terrain) so no apron shows in-game.
"""

import math
import sys
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (274.442, 662.669)
CURRENT_LOD = 0

# Outer monastery boundary (relation/19278225) in model frame (x, y).
OUTER_RING = [
    (55.46, 331.33), (46.96, 327.93), (22.86, 318.30), (-29.95, 297.17),
    (-26.19, 286.00), (-31.19, 284.38), (-137.22, 250.19), (-120.48, 185.07),
    (-111.01, 22.31), (-96.96, 0.10), (-83.82, -20.69), (-55.23, -51.52),
    (-102.65, -47.34), (-132.98, -106.18), (-137.22, -114.39), (-130.31, -120.62),
    (-125.12, -123.58), (-119.82, -125.95), (-106.88, -129.71), (-94.00, -133.78),
    (-83.59, -137.86), (-73.65, -142.78), (-67.35, -146.81), (-62.28, -150.47),
    (-60.18, -152.77), (-56.52, -156.23), (-61.08, -165.02), (-65.88, -174.76),
    (-78.48, -201.28), (-79.26, -203.04), (-79.95, -204.67), (-108.24, -270.80),
    (-110.91, -275.66), (-113.22, -278.11), (-121.69, -287.57), (-118.52, -308.17),
    (-114.97, -331.33), (-86.89, -328.34), (-74.43, -328.54), (-38.84, -329.11),
    (-28.45, -315.50), (85.33, -330.63), (86.16, -326.24), (86.99, -321.74),
    (88.26, -315.01), (89.79, -304.15), (91.67, -294.67), (105.30, -225.35),
    (105.51, -224.45), (108.60, -209.18), (113.31, -185.85), (121.78, -145.12),
    (115.50, -141.73), (108.64, -137.68), (102.69, -133.80), (94.89, -127.09),
    (82.42, -111.79), (78.16, -106.72), (71.88, -93.26), (68.16, -83.89),
    (67.52, -77.25), (68.98, -70.30), (76.29, -59.78), (92.35, -46.58),
    (105.38, -36.25), (116.70, -26.04), (126.62, -11.60), (130.46, 2.59),
    (131.52, 18.53), (131.83, 40.50), (135.40, 58.31), (137.22, 78.18),
    (136.91, 112.17), (133.74, 147.54), (131.03, 160.41), (126.62, 174.40),
    (114.13, 200.11), (92.43, 236.36), (77.94, 261.20), (66.94, 285.16),
]


def _circle_pts(r, z, n, cx=0.0, cy=0.0):
    return [
        (cx + r * math.cos(2.0 * math.pi * i / n), cy + r * math.sin(2.0 * math.pi * i / n), z)
        for i in range(n)
    ]


def _ring_strip(mesh, r0, r1, mat, *, smooth=True):
    n = len(r0)
    s = len(mesh.verts)
    mesh.verts.extend(r0)
    mesh.verts.extend(r1)
    faces = [
        (s + i, s + (i + 1) % n, s + n + (i + 1) % n, s + n + i)
        for i in range(n)
    ]
    mesh.add_faces(0, faces, mat, smooth=smooth)


def _cap_disc(mesh, pts, mat, *, up=True):
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    cz = sum(p[2] for p in pts) / n
    ci = len(mesh.verts)
    mesh.verts.append((cx, cy, cz))
    s = len(mesh.verts)
    mesh.verts.extend(pts)
    faces = [
        (ci, s + i, s + (i + 1) % n) if up else (ci, s + (i + 1) % n, s + i)
        for i in range(n)
    ]
    mesh.add_faces(0, faces, mat, smooth=False)


def _hall_box(mesh, cx, cy, angle_deg, u, v, w, d, z0, z1, mat):
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def pt(uu, vv):
        return (cx + uu * ca - vv * sa, cy + uu * sa + vv * ca)

    pts = [pt(u - w * 0.5, v - d * 0.5), pt(u + w * 0.5, v - d * 0.5),
           pt(u + w * 0.5, v + d * 0.5), pt(u - w * 0.5, v + d * 0.5)]
    mesh.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _oriented_hall(mesh, cx, cy, length, width, angle_deg, z_bot, z_eaves, z_ridge,
                   wall_mat, roof_mat, plinth_mat, window_mat, *,
                   hip_end=0.0, z_plinth=None, windows=0, floors=2, detail=None):
    if detail is None:
        detail = (CURRENT_LOD == 0)
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def pt(u, v):
        return (cx + u * ca - v * sa, cy + u * sa + v * ca)

    hl, hw = length * 0.5, width * 0.5
    foot = [pt(-hl, -hw), pt(hl, -hw), pt(hl, hw), pt(-hl, hw)]
    if z_plinth is not None and z_plinth > z_bot:
        mesh.prism([(x, y, z_bot) for x, y in foot], [(x, y, z_plinth) for x, y in foot], plinth_mat)
        mesh.prism([(x, y, z_plinth) for x, y in foot], [(x, y, z_eaves) for x, y in foot], wall_mat)
    else:
        mesh.prism([(x, y, z_bot) for x, y in foot], [(x, y, z_eaves) for x, y in foot], wall_mat)

    if z_ridge > z_eaves + 0.05:
        oh = 0.40
        r_hl, r_hw = hl + oh, hw + oh
        r_base = [pt(-r_hl, -r_hw), pt(r_hl, -r_hw), pt(r_hl, r_hw), pt(-r_hl, r_hw)]
        rh = max(0.25, r_hl - hip_end)
        r_top = [pt(-rh, 0.0), pt(rh, 0.0), pt(rh, 0.0), pt(-rh, 0.0)]
        mesh.prism([(x, y, z_eaves) for x, y in r_base], [(x, y, z_ridge) for x, y in r_top], roof_mat)

    if windows > 0 and z_plinth is not None:
        base_w = z_plinth + 0.8
        for f in range(floors):
            wz0 = base_w + f * 3.0
            wz1 = wz0 + 1.5
            if wz1 >= z_eaves - 0.3:
                break
            for side in (-1.0, 1.0):
                for k in range(windows):
                    u = -hl * 0.82 + k * (hl * 1.64 / max(1, windows - 1))
                    wx, wy = pt(u, side * (hw + 0.03))
                    wpts = [
                        (wx - 0.55 * ca - 0.14 * sa, wy - 0.55 * sa + 0.14 * ca),
                        (wx + 0.55 * ca - 0.14 * sa, wy + 0.55 * sa + 0.14 * ca),
                        (wx + 0.55 * ca + 0.14 * sa, wy + 0.55 * sa - 0.14 * ca),
                        (wx - 0.55 * ca + 0.14 * sa, wy - 0.55 * sa - 0.14 * ca),
                    ]
                    mesh.prism([(x, y, wz0) for x, y in wpts], [(x, y, wz1) for x, y in wpts], window_mat)
                    if detail:
                        v = side * (hw + 0.05)
                        # Recessed architrave: jambs, sill and stepped head.
                        for s in (-1.0, 1.0):
                            _hall_box(mesh, cx, cy, angle_deg, u + s * 0.70,
                                      v, 0.22, 0.14, wz0 - 0.10, wz1 + 0.12,
                                      plinth_mat)
                        _hall_box(mesh, cx, cy, angle_deg, u, v, 1.62, 0.14,
                                  wz0 - 0.22, wz0 - 0.08, plinth_mat)
                        _hall_box(mesh, cx, cy, angle_deg, u, v, 1.62, 0.14,
                                  wz1 + 0.08, wz1 + 0.20, plinth_mat)
                        _hall_box(mesh, cx, cy, angle_deg, u, v, 1.20, 0.14,
                                  wz1 + 0.20, wz1 + 0.32, plinth_mat)
                        _hall_box(mesh, cx, cy, angle_deg, u, v, 0.80, 0.14,
                                  wz1 + 0.32, wz1 + 0.42, plinth_mat)
            if detail:
                # String course across the facade at each floor level.
                for side in (-1.0, 1.0):
                    _hall_box(mesh, cx, cy, angle_deg, 0.0,
                              side * (hw + 0.04), hl * 1.92, 0.16,
                              wz0 - 0.30, wz0 - 0.20, plinth_mat)
        if detail:
            # Wall pilasters between the window bays on both long faces.
            n = windows + 1
            for side in (-1.0, 1.0):
                for k in range(n):
                    u = -hl * 0.90 + k * (hl * 1.80 / max(1, n - 1))
                    _hall_box(mesh, cx, cy, angle_deg, u,
                              side * (hw + 0.04), 0.42, 0.16,
                              base_w - 0.2, z_eaves - 0.35, plinth_mat)


def _kokoshnik(mesh, cx, cy, r, theta, z0, width, height, mat, *, depth=0.22):
    """Semicircular/pointed gable ornament applied around a drum base."""
    ux, uy = -math.sin(theta), math.cos(theta)
    nx, ny = math.cos(theta), math.sin(theta)

    def pt(u, v, z):
        return (cx + ux * u + nx * v, cy + uy * u + ny * v, z)

    outline = ((-width * 0.5, 0.0), (width * 0.5, 0.0), (0.0, height))
    outline = tuple(reversed(outline))
    lower = [pt(u, r - 0.04, z0 + dz) for u, dz in outline]
    upper = [pt(u, r - 0.04 + depth, z0 + dz) for u, dz in outline]
    mesh.prism(lower, upper, mat)


def _onion_dome(mesh, cx, cy, z_base, drum_r, drum_h, dome_r, dome_h,
                wall_mat, dome_mat, finial_mat, window_mat, segs, *,
                with_slits=False, finial_h=2.8, ribs=None, kokoshnik=False,
                rib_mat=None):
    if ribs is None:
        ribs = (CURRENT_LOD == 0)
    """Orthodox cylindrical drum + bulbous cupola + slender finial rod."""
    d0 = _circle_pts(drum_r, z_base, segs, cx=cx, cy=cy)
    d1 = _circle_pts(drum_r, z_base + drum_h, segs, cx=cx, cy=cy)
    d2 = _circle_pts(drum_r * 1.08, z_base + drum_h + 0.35, segs, cx=cx, cy=cy)
    _ring_strip(mesh, d0, d1, wall_mat, smooth=True)
    _ring_strip(mesh, d1, d2, wall_mat, smooth=False)

    z_d0 = z_base + drum_h + 0.35
    profile = [
        (drum_r * 0.96, z_d0),
        (dome_r * 1.08, z_d0 + dome_h * 0.25),
        (dome_r * 0.92, z_d0 + dome_h * 0.55),
        (dome_r * 0.45, z_d0 + dome_h * 0.80),
        (dome_r * 0.16, z_d0 + dome_h),
    ]
    prev = _circle_pts(profile[0][0], profile[0][1], segs, cx=cx, cy=cy)
    for pr, pz in profile[1:]:
        nxt = _circle_pts(pr, pz, segs, cx=cx, cy=cy)
        _ring_strip(mesh, prev, nxt, dome_mat, smooth=True)
        prev = nxt
    _cap_disc(mesh, prev, dome_mat, up=True)

    if finial_h > 0.0:
        z_top = z_d0 + dome_h
        mesh.beam((cx, cy, z_top - 0.1), (cx, cy, z_top + finial_h), 0.10, finial_mat, depth=0.10, sides=4)

    if with_slits and drum_h > 2.0:
        for i in range(4):
            ang = i * math.pi * 0.5
            sx = cx + (drum_r + 0.04) * math.cos(ang)
            sy = cy + (drum_r + 0.04) * math.sin(ang)
            mesh.block(sx, sy, z_base + drum_h * 0.3, 0.55, 0.55, drum_h * 0.45, window_mat)

    if ribs:
        rib_mat = rib_mat or dome_mat
        for i in range(segs):
            ang = math.tau * i / segs
            ca, sa = math.cos(ang), math.sin(ang)
            pts = [(cx + (pr + 0.04) * ca, cy + (pr + 0.04) * sa, pz)
                   for pr, pz in profile]
            for a, b in zip(pts, pts[1:]):
                mesh.beam(a, b, 0.10, rib_mat, depth=0.08, sides=4)

    if kokoshnik:
        kr = max(1.0, drum_r)
        n = 8
        for i in range(n):
            ang = math.tau * (i + 0.5) / n
            _kokoshnik(mesh, cx, cy, kr, ang, z_base - 0.15,
                       2.0 * math.pi * kr / n * 0.90, kr * 0.52, wall_mat)


def _hidden_fit_slab(mesh, mat):
    """Subterranean fit-check slab covering relation/19278225 at z = -15.0..-14.2 m."""
    loops = [[Vector((x, y)) for x, y in OUTER_RING]]
    raw_tris = tessellate_polygon(loops)
    tris = []
    for i0, i1, i2 in raw_tris:
        ax, ay = OUTER_RING[i0]
        bx, by = OUTER_RING[i1]
        cx, cy = OUTER_RING[i2]
        if (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) < 0.0:
            tris.append((i0, i2, i1))
        else:
            tris.append((i0, i1, i2))
    n = len(OUTER_RING)
    s_bot = len(mesh.verts)
    mesh.verts.extend([(x, y, -15.0) for x, y in OUTER_RING])
    mesh.add_faces(s_bot, [(a, c, b) for a, b, c in tris], mat, smooth=False)
    s_top = len(mesh.verts)
    mesh.verts.extend([(x, y, -14.2) for x, y in OUTER_RING])
    mesh.add_faces(s_top, tris, mat, smooth=False)
    faces_side = [
        (s_bot + i, s_bot + (i + 1) % n, s_top + (i + 1) % n, s_top + i)
        for i in range(n)
    ]
    mesh.add_faces(0, faces_side, mat, smooth=False)


def _balustrade(mesh, cx, cy, length, width, angle_deg, z, post_mat, rail_mat, *,
                height=0.95, spacing=1.15):
    """Cornice balustrade with posts and top/bottom rails around a rectangle."""
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    hl, hw = length * 0.5, width * 0.5

    def pt(u, v, zz):
        return (cx + u * ca - v * sa, cy + u * sa + v * ca, zz)

    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    for (u0, v0), (u1, v1) in zip(corners, corners[1:] + corners[:1]):
        for zz in (z + height * 0.15, z + height):
            mesh.beam(pt(u0, v0, zz), pt(u1, v1, zz), 0.14, rail_mat,
                      depth=0.14, sides=4)
    perimeter = 2.0 * (length + width)
    n = max(4, int(perimeter / spacing))
    legs = [(corners[0], corners[1], length), (corners[1], corners[2], width),
            (corners[2], corners[3], length), (corners[3], corners[0], width)]
    for i in range(n):
        d = perimeter * (i + 0.5) / n
        for (u0, v0), (u1, v1), seg in legs:
            seg_len = math.hypot(u1 - u0, v1 - v0)
            if d <= seg_len:
                t = d / seg_len
                u, v = u0 + (u1 - u0) * t, v0 + (v1 - v0) * t
                mesh.block(cx + u * ca - v * sa, cy + u * sa + v * ca, z + 0.16,
                           0.15, 0.15, height * 0.80, post_mat)
                break
            d -= seg_len


def _ridge_cap(mesh, cx, cy, length, width, angle_deg, z, mat):
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    hl = length * 0.5
    hl = max(0.5, hl - width * 0.5)
    mesh.beam((cx - hl * ca, cy - hl * sa, z),
              (cx + hl * ca, cy + hl * sa, z), 0.30, mat, depth=0.30, sides=4)


def _pediment(mesh, cx, cy, angle_deg, width, height, v_base, z0, side, depth, mat):
    """Triangular pediment applied to a facade at local v = v_base."""
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def pt(u, v, z):
        return (cx + u * ca - v * sa, cy + u * sa + v * ca, z)

    outline = ((-width * 0.5, 0.0), (width * 0.5, 0.0), (0.0, height))
    outline = tuple(reversed(outline))
    lower = [pt(u, v_base, z0 + dz) for u, dz in outline]
    upper = [pt(u, v_base + side * depth, z0 + dz) for u, dz in outline]
    mesh.prism(lower, upper, mat)


def build(mesh, lod):
    global CURRENT_LOD
    CURRENT_LOD = lod
    # Materials (1941-44 weathered exterior palette, linear PBR)
    wall_white = material("monastery_limewash", (0.42, 0.39, 0.34), 0.88)
    plinth_weathered = material("weathered_plaster_brick", (0.32, 0.29, 0.255), 0.90)
    roof_verdigris = material("roof_slate_verdigris", (0.12, 0.19, 0.16), 0.68, metallic=0.18)
    dome_weathered = material("dome_oxidized_iron", (0.15, 0.21, 0.18), 0.56, metallic=0.28)
    roof_dark_iron = material("roof_dark_sheet", (0.18, 0.19, 0.18), 0.72, metallic=0.22)
    finial_dark = material("finial_wrought_iron", (0.13, 0.13, 0.13), 0.45, metallic=0.70)
    window_dark = material("window_recess", (0.04, 0.04, 0.05), 0.28, metallic=0.10)

    # Hidden subterranean fit-check slab (z = -15.0..-14.2 m, under all GLO-90 terrain)
    _hidden_fit_slab(mesh, plinth_weathered)

    segs_hi = 12 if lod == 0 else (8 if lod == 1 else 6)
    segs_lo = 8 if lod <= 1 else 6

    # =========================================================================
    # A. TRINITY (TROITSKY) CLOISTER (-Y uphill knoll, dz ~ -1.5..+6.7 m)
    # =========================================================================

    # 1. Trinity Cathedral (rel/19278222, c=(43.7, -236.4), ang=81, dz=+1.0..+5.0 m)
    # Ref z = +3.2 m, footing down to -2.5 m
    _oriented_hall(
        mesh, 43.0, -235.5, 29.0, 26.5, 81.0, -2.5, 17.5, 19.8,
        wall_white, roof_dark_iron, plinth_weathered, window_dark,
        hip_end=3.5, z_plinth=4.2, windows=3 if lod == 0 else 0, floors=2,
    )
    # Western vestibule/porch + Eastern triple-apse projection
    _oriented_hall(
        mesh, 46.5, -217.0, 14.0, 14.0, 81.0, -1.5, 11.5, 13.8,
        wall_white, roof_verdigris, plinth_weathered, window_dark,
        hip_end=2.0, z_plinth=3.8,
    )
    _oriented_hall(
        mesh, 39.5, -252.5, 11.0, 20.0, 81.0, -1.5, 13.0, 15.2,
        wall_white, roof_verdigris, plinth_weathered, window_dark,
        hip_end=2.5, z_plinth=4.2,
    )
    # Five domes on Trinity Cathedral (central tall drum + 4 corner cupolas)
    _onion_dome(mesh, 43.0, -235.5, 18.8, 3.3, 4.8, 3.6, 5.2,
                wall_white, dome_weathered, finial_dark, window_dark, segs_hi,
                with_slits=(lod == 0), finial_h=3.2, kokoshnik=(lod == 0))
    if lod <= 1:
        for dx, dy in ((-8.2, -7.8), (8.2, -7.8), (8.2, 7.8), (-8.2, 7.8)):
            _onion_dome(mesh, 43.0 + dx, -235.5 + dy, 18.2, 1.5, 2.8, 1.8, 2.8,
                        wall_white, dome_weathered, finial_dark, window_dark, segs_lo,
                        finial_h=2.0)

    # 2. Iconic Three-Tented Belfry (Zvonitsa, 1646, rel/19278217, c=(9.4, -248.8), dz=+6.5 m)
    # Footing +2.0..+6.5 m, lower masonry block to +17.5 m, 3 open belfry bays + 3 tall tents!
    _oriented_hall(
        mesh, 9.4, -248.8, 14.8, 11.2, 171.9, 2.0, 17.2, 17.3,
        wall_white, wall_white, plinth_weathered, window_dark, z_plinth=7.2,
    )
    if lod == 0:
        # Cornice band and balustrade below the three open belfry bays.
        _hall_box(mesh, 9.4, -248.8, 171.9, 0.0, 0.0, 15.6, 12.0,
                  16.80, 17.20, wall_white)
        _balustrade(mesh, 9.4, -248.8, 14.8, 11.2, 171.9, 16.80,
                    wall_white, wall_white, height=0.38, spacing=1.6)
    ba = math.radians(171.9)
    bca, bsa = math.cos(ba), math.sin(ba)
    for off in (-4.4, 0.0, 4.4):
        tx = 9.4 + off * bca
        ty = -248.8 + off * bsa
        # Open arched belfry pier/chamber (z = 17.2..21.2 m)
        mesh.block(tx, ty, 17.2, 3.1, 4.2, 4.0, window_dark if lod <= 1 else wall_white)
        if lod <= 1:
            mesh.block(tx - 1.55 * bca, ty - 1.55 * bsa, 17.2, 0.9, 4.4, 4.0, wall_white)
            mesh.block(tx + 1.55 * bca, ty + 1.55 * bsa, 17.2, 0.9, 4.4, 4.0, wall_white)
        if lod == 0:
            # Architrave and arched head of each open bay.
            for s in (-1.0, 1.0):
                _hall_box(mesh, tx, ty, 171.9, s * 1.85, 0.0, 0.24, 4.45,
                          17.05, 21.20, wall_white)
            for j in range(5):
                phi = math.pi * (j + 0.5) / 5
                _hall_box(mesh, tx, ty, 171.9, 1.30 * math.cos(phi), 0.0,
                          0.44, 4.45, 20.55 + 1.30 * math.sin(phi) - 0.10,
                          20.55 + 1.30 * math.sin(phi) + 0.10, wall_white)
        # Tall slender octagonal tent spire (z = 21.2..30.8 m) + small cupola finial
        t_segs = 8 if lod <= 1 else 6
        t0 = _circle_pts(2.15, 21.1, t_segs, cx=tx, cy=ty)
        t1 = _circle_pts(0.42, 29.8, t_segs, cx=tx, cy=ty)
        _ring_strip(mesh, t0, t1, roof_verdigris, smooth=False)
        _cap_disc(mesh, t1, roof_verdigris, up=True)
        _onion_dome(mesh, tx, ty, 29.7, 0.45, 0.7, 0.65, 1.1,
                    wall_white, dome_weathered, finial_dark, window_dark, 6, finial_h=1.8)

    # 3. Intercession Church & Refectory (1536, way/503429613, c=(-11.7, -223.4), dz=+4.0 m)
    _oriented_hall(
        mesh, -14.5, -216.0, 26.0, 17.5, -9.2, -1.0, 11.0, 15.2,
        wall_white, roof_dark_iron, plinth_weathered, window_dark,
        hip_end=2.5, z_plinth=4.5, windows=3 if lod == 0 else 0,
    )
    _oriented_hall(
        mesh, -11.5, -233.5, 21.0, 15.0, -9.2, -1.0, 13.5, 16.2,
        wall_white, roof_verdigris, plinth_weathered, window_dark,
        hip_end=2.0, z_plinth=4.5,
    )
    _onion_dome(mesh, -13.5, -235.0, 15.6, 2.2, 3.4, 2.4, 3.2,
                wall_white, dome_weathered, finial_dark, window_dark, segs_lo, finial_h=2.2)

    # 4. St. John of Damascus Church (rel/19284624, c=(85.9, -223.5), dz=+1.2 m)
    _oriented_hall(
        mesh, 85.9, -223.5, 16.5, 14.5, -100.9, -2.0, 9.8, 12.6,
        wall_white, roof_verdigris, plinth_weathered, window_dark,
        hip_end=2.2, z_plinth=2.0,
    )
    _onion_dome(mesh, 85.9, -223.5, 12.0, 1.8, 2.6, 2.0, 2.8,
                wall_white, dome_weathered, finial_dark, window_dark, segs_lo, finial_h=2.0)

    # 5. Four 2-storey Trinity Cell Quadrangle Wings
    # East Brethren Cells (rel/19278224, 149 m long along Y=-304, dz=+2.9 m)
    _oriented_hall(
        mesh, 15.0, -304.0, 148.0, 13.5, -7.8, -1.5, 10.6, 13.4,
        wall_white, roof_dark_iron, plinth_weathered, window_dark,
        hip_end=2.5, z_plinth=3.5, windows=12 if lod == 0 else 0,
    )
    # South Brethren Cells (rel/19278218, 86 m along X=-55, dz=+1.9 m)
    _oriented_hall(
        mesh, -55.0, -253.0, 84.0, 13.0, 86.6, -2.5, 9.6, 12.2,
        wall_white, roof_dark_iron, plinth_weathered, window_dark,
        hip_end=2.5, z_plinth=2.5, windows=7 if lod == 0 else 0,
    )
    # Archbishop's Cells (rel/19278219, c=(-18, -196), ang=-158.5 -> ~14 deg, dz=+0.3 m)
    _oriented_hall(
        mesh, -18.0, -196.0, 74.0, 13.0, 15.0, -3.5, 8.2, 10.8,
        wall_white, roof_dark_iron, plinth_weathered, window_dark,
        hip_end=2.5, z_plinth=1.2, windows=6 if lod == 0 else 0,
    )
    # West Brethren Cells (rel/19278223, c=(62, -189), dz=-0.3 m)
    _oriented_hall(
        mesh, 62.0, -189.4, 83.0, 13.5, -8.5, -3.5, 7.6, 10.2,
        wall_white, roof_dark_iron, plinth_weathered, window_dark,
        hip_end=2.5, z_plinth=0.8, windows=7 if lod == 0 else 0,
    )

    # =========================================================================
    # B. TRANSFIGURATION (PREOBRAZHENSKY) CLOISTER (+Y ridge, dz ~ -3.0..+1.9 m)
    # =========================================================================

    # 6. Transfiguration Cathedral (1641, rel/19285142, c=(73.7, 200.9), dz=-0.5 m)
    # Cubic white sanctuary (25 x 22 m, eaves 15.0 m) + central giant drum & dome (~30 m apex)
    _oriented_hall(
        mesh, 74.0, 201.5, 25.5, 22.0, -81.1, -4.5, 14.8, 17.6,
        wall_white, roof_verdigris, plinth_weathered, window_dark,
        hip_end=3.5, z_plinth=1.0, windows=3 if lod == 0 else 0, floors=2,
    )
    _onion_dome(mesh, 74.0, 201.5, 16.8, 4.4, 6.2, 5.1, 6.8,
                wall_white, dome_weathered, finial_dark, window_dark, segs_hi,
                with_slits=(lod == 0), finial_h=3.4, kokoshnik=(lod == 0))

    # 7. Church of SS. Zechariah & Elizabeth (rel/19285141, c=(53.6, 194.7), dz=+0.8 m)
    _oriented_hall(
        mesh, 53.6, 194.7, 23.0, 15.5, 99.5, -3.0, 10.5, 13.8,
        wall_white, roof_verdigris, plinth_weathered, window_dark,
        hip_end=2.5, z_plinth=1.8,
    )
    _onion_dome(mesh, 53.6, 194.7, 13.2, 1.9, 2.8, 2.2, 3.0,
                wall_white, dome_weathered, finial_dark, window_dark, segs_lo, finial_h=2.0)

    # 8. Holy Gate & Church of St. Nicholas (1791, rel/19284625, c=(54.0, 110.7), dz=+1.7 m)
    # Rounded/square gate church rising into a wide ribbed green dome + lantern (see ref photos!)
    _oriented_hall(
        mesh, 54.0, 110.7, 17.5, 16.5, -9.0, -2.0, 11.2, 11.4,
        wall_white, roof_verdigris, plinth_weathered, window_dark, z_plinth=2.6,
    )
    # Classical triangular portico pediments & dark Holy Gate archway on S/N faces
    if lod <= 1:
        _oriented_hall(
            mesh, 54.0, 110.7, 11.0, 17.8, -9.0, 2.2, 11.2, 13.4,
            wall_white, wall_white, plinth_weathered, window_dark, hip_end=0.0,
        )
        _oriented_hall(
            mesh, 54.0, 110.7, 4.6, 18.2, -9.0, -1.5, 6.2, 6.2,
            window_dark, window_dark, window_dark, window_dark,
        )
    if lod == 0:
        # Triangular pediments and cornice over both Holy Gate faces.
        for side in (-1.0, 1.0):
            _hall_box(mesh, 54.0, 110.7, -9.0, 0.0, side * 8.95,
                      11.6, 0.55, 10.9, 11.35, wall_white)
            _pediment(mesh, 54.0, 110.7, -9.0, 10.0, 2.35,
                      side * 8.9, 11.35, side, 0.45, wall_white)
            _pediment(mesh, 54.0, 110.7, -9.0, 7.6, 1.75,
                      side * 9.25, 11.55, side, 0.16, plinth_weathered)
    # Wide hemispherical dome over St. Nicholas Gate Church (z = 11.2..17.6 m) + lantern + cupola
    g_segs = 12 if lod <= 1 else 8
    gp0 = _circle_pts(7.2, 11.2, g_segs, cx=54.0, cy=110.7)
    gp1 = _circle_pts(5.8, 14.5, g_segs, cx=54.0, cy=110.7)
    gp2 = _circle_pts(2.4, 17.3, g_segs, cx=54.0, cy=110.7)
    _ring_strip(mesh, gp0, gp1, dome_weathered, smooth=True)
    _ring_strip(mesh, gp1, gp2, dome_weathered, smooth=True)
    _cap_disc(mesh, gp2, dome_weathered, up=True)
    _onion_dome(mesh, 54.0, 110.7, 17.2, 1.6, 2.2, 1.4, 2.1,
                wall_white, dome_weathered, finial_dark, window_dark, 8, finial_h=2.2)

    # Flanking Abbot's & Eastern Cell Wings (rel/19284626 + rel/19279747)
    _oriented_hall(
        mesh, 23.4, 114.8, 44.2, 12.6, -8.5, -2.0, 9.6, 12.0,
        wall_white, roof_verdigris, plinth_weathered, window_dark,
        hip_end=1.8, z_plinth=2.4, windows=6 if lod == 0 else 0,
    )
    _oriented_hall(
        mesh, 82.7, 105.7, 40.7, 12.2, -8.9, -3.5, 9.2, 11.6,
        wall_white, roof_verdigris, plinth_weathered, window_dark,
        hip_end=1.8, z_plinth=1.8, windows=6 if lod == 0 else 0,
    )
    if lod == 0:
        # Flanking roof ridges and eaves caps beside the Holy Gate.
        _ridge_cap(mesh, 23.4, 114.8, 44.2, 12.6, -8.5, 12.0, plinth_weathered)
        _ridge_cap(mesh, 82.7, 105.7, 40.7, 12.2, -8.9, 11.6, plinth_weathered)

    # 9. Transfiguration Brethren Wing (rel/19285140, c=(8.5, 164.8), dz=+1.0 m)
    _oriented_hall(
        mesh, 8.5, 164.8, 88.0, 14.0, -85.5, -2.5, 9.0, 11.8,
        wall_white, roof_dark_iron, plinth_weathered, window_dark,
        hip_end=2.0, z_plinth=2.0, windows=9 if lod == 0 else 0,
    )

    # 10. 1903-04 Tall Bell Tower (way/300266758, c=(22.6, 250.6), dz=-0.4 m)
    # Square 3-stage brick/whitewash tower (z=-3..19 m) + octagonal belfry (19..25 m) + tent & spire (34 m)
    _oriented_hall(
        mesh, 22.6, 250.6, 11.6, 11.6, 10.9, -3.0, 13.5, 13.7,
        wall_white, wall_white, plinth_weathered, window_dark, z_plinth=0.8,
    )
    _oriented_hall(
        mesh, 22.6, 250.6, 8.8, 8.8, 10.9, 13.5, 21.5, 21.7,
        wall_white, wall_white, plinth_weathered, window_dark,
    )
    if lod == 0:
        # Cornice balustrades on both stages.
        _balustrade(mesh, 22.6, 250.6, 11.6, 11.6, 10.9, 13.45,
                    wall_white, wall_white, height=0.85, spacing=1.1)
        _balustrade(mesh, 22.6, 250.6, 8.8, 8.8, 10.9, 21.45,
                    wall_white, wall_white, height=0.60, spacing=1.0)
    t_b0 = _circle_pts(4.2, 21.5, 8, cx=22.6, cy=250.6)
    t_b1 = _circle_pts(3.8, 25.8, 8, cx=22.6, cy=250.6)
    t_b2 = _circle_pts(0.5, 31.5, 8, cx=22.6, cy=250.6)
    _ring_strip(mesh, t_b0, t_b1, window_dark if lod <= 1 else wall_white, smooth=False)
    _ring_strip(mesh, t_b1, t_b2, roof_verdigris, smooth=False)
    _cap_disc(mesh, t_b2, roof_verdigris, up=True)
    mesh.beam((22.6, 250.6, 31.4), (22.6, 250.6, 34.5), 0.14, finial_dark, depth=0.14, sides=4)
    if lod == 0:
        # Open octagonal belfry: posts, head band and sill band.
        for k in range(8):
            ang = math.tau * k / 8
            px = 22.6 + 4.02 * math.cos(ang)
            py = 250.6 + 4.02 * math.sin(ang)
            mesh.block(px, py, 21.65, 0.48, 0.48, 3.85, wall_white)
        _ring_strip(mesh, _circle_pts(4.16, 21.55, 8, cx=22.6, cy=250.6),
                    _circle_pts(4.18, 21.80, 8, cx=22.6, cy=250.6),
                    wall_white, smooth=False)
        _ring_strip(mesh, _circle_pts(3.90, 25.35, 8, cx=22.6, cy=250.6),
                    _circle_pts(3.92, 25.65, 8, cx=22.6, cy=250.6),
                    wall_white, smooth=False)

    # 11. Auxiliary buildings & chapels (Labourers' House, East Annex, Well & Apparition Chapels)
    _oriented_hall(
        mesh, -6.2, 272.7, 25.5, 14.0, -158.3, -3.0, 6.2, 9.0,
        wall_white, roof_dark_iron, plinth_weathered, window_dark,
        hip_end=2.0, z_plinth=0.5,
    )
    if lod <= 1:
        _oriented_hall(
            mesh, 102.4, 125.1, 22.0, 14.0, 170.1, -6.0, 4.5, 7.2,
            wall_white, roof_dark_iron, plinth_weathered, window_dark,
            hip_end=2.0, z_plinth=-0.5,
        )
        # Well Chapel (cx=28.6, cy=82.2, dz=+0.6 m)
        wc0 = _circle_pts(4.6, -2.0, 8, cx=28.6, cy=82.2)
        wc1 = _circle_pts(4.5, 4.8, 8, cx=28.6, cy=82.2)
        wc2 = _circle_pts(0.5, 8.2, 8, cx=28.6, cy=82.2)
        _ring_strip(mesh, wc0, wc1, wall_white, smooth=False)
        _ring_strip(mesh, wc1, wc2, dome_weathered, smooth=True)
        _cap_disc(mesh, wc2, dome_weathered, up=True)
        # Trinity Apparition Chapel (cx=71.7, cy=125.8, dz=+0.8 m)
        _oriented_hall(
            mesh, 71.7, 125.8, 9.6, 7.6, -10.8, -2.0, 5.2, 7.4,
            wall_white, roof_verdigris, plinth_weathered, window_dark, hip_end=1.2,
        )


export("alexander-svirsky-monastery", SIZE, build)
