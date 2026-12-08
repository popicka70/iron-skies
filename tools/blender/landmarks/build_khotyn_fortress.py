"""Khotyn Fortress (Inner Medieval Citadel on the Dniester) — mid-1944 state (spec 0010).

14th–16th c. Moldavian-Ruthenian stone citadel perched on the rocky right bank
of the Dniester River: soaring 30–40 m warm buff-limestone walls inlaid with
characteristic Moldavian red-brick geometric ornament bands and deep rectangular
battlements, five steeply roofed dark-shingle towers (massive square Northern
Keep, slender round Western/Commandant's Tower, stout round SW Tower, broad
square South Entrance Gatehouse with wooden moat bridge, and tall square
Dniester-side Eastern Tower), plus the inner Commandant's Palace, Castle Church,
Garrison Barracks, and Castle Well Pavilion.

1944 state: Khotyn was liberated on 3 April 1944; the massive medieval stone
citadel survived WW2 standing on the Dniester bluff with its walls and towers
intact.

OSM anchor: way/199498120 ("Північна башта" / Northern Tower, 573.1 m²,
size 25.478 x 24.468 m, heading 135.0692°, GLO-90 H_env_c = 126.69 m MSL).
Following playbook section 7 (Smolensk / Bruges anchor pattern), the Northern
Keep anchors the model while the mesh places the complete medieval citadel
(walls, 5 towers, inner buildings, wooden entrance bridge) at exact OSM local
coordinates and GLO-90 bluff elevations (125..145 m MSL, ~20 m river-to-moat
slope) with deep battered foundations down to z = -15 m (111.7 m MSL) so no
wall or tower floats on the Dniester slope.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (25.478, 24.468)
Z_FOOT = -15.0  # 111.7 m MSL — deep below Dniester bank & ravine floor

# ── Exact OSM polygons (local metres in way/199498120 frame, +X SE, +Y Dniester NE) ──
POLY_NORTH_TOWER = [
    (11.97, -10.50), (6.72, -11.00), (-6.42, -12.23), (-9.08, -11.15),
    (-11.16, -9.04), (-12.74, -4.39), (-12.11, 11.78), (6.89, 12.23),
    (12.74, 12.23),
]
POLY_SOUTH_GATE = [
    (136.49, -22.40), (128.31, -20.87), (123.60, -20.01),
    (125.98, -7.33), (129.34, -7.95), (138.86, -9.72),
]
POLY_EAST_TOWER = [
    (79.02, 10.94), (79.29, 18.91), (70.95, 19.17), (70.67, 11.21),
]

# ── Curtain wall centrelines: (width_m, z_top, red_ornament, points[(x,y)]) ──
# West wall curving from Northern Tower -> Western Tower -> SW Tower (soaring 35-40m bluff face)
WALL_NW = [
    (9.5, -10.8), (11.5, -15.0), (15.0, -21.0), (19.0, -24.8), (23.5, -26.8), (27.5, -27.2),
]
WALL_WEST_CURVE = [
    (34.5, -31.8), (43.0, -35.5), (53.2, -39.1), (68.4, -42.7),
    (79.0, -43.5), (88.3, -43.2), (96.5, -41.2), (102.5, -39.5),
]
# South entrance curtain: SW Tower -> SE corner -> Gate Tower
WALL_SOUTH_W = [
    (111.5, -39.2), (122.8, -42.0), (124.2, -31.0), (126.0, -20.2),
]
# South-east curtain: Gate Tower -> Dniester river bluff (way/199498162)
WALL_SOUTH_E = [
    (127.6, -7.6), (128.9, 4.0), (130.2, 15.8),
]
# Dniester riverbank curtain: Northern Tower -> Castle Church -> Eastern Tower -> SE wall
WALL_RIVER = [
    (7.0, 11.0), (34.0, 12.2), (59.5, 12.6), (71.0, 14.5),
    (79.0, 14.0), (101.0, 11.5), (129.8, 15.2),
]


def _quad(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def _tri(m, a, b, c, mat):
    m.add([a, b, c], [(0, 1, 2)], mat)


def _arch_outline(w, h, n_arc=5):
    """Round-arched opening outline in (u, z), CCW so the +n cap faces outward."""
    r = w * 0.5
    spring = max(0.05, h - r)
    pts = [(-r, 0.0), (r, 0.0), (r, spring)]
    for i in range(1, n_arc):
        a = math.pi * i / n_arc
        pts.append((r * math.cos(a), spring + r * math.sin(a)))
    pts.append((-r, spring))
    return pts


def _oriented_prism(m, inner, outer, t, n, off, mat):
    """Prism whose cap at the outward end faces outward for either normal sign."""
    rn = (t[1], -t[0])
    sign = 1.0 if off >= 0 else -1.0
    outward_is_outer = sign > 0
    out_ring = outer if outward_is_outer else inner
    other = inner if outward_is_outer else outer
    need_rn = (rn[0] * n[0] + rn[1] * n[1]) * sign > 0
    if need_rn:
        m.prism(out_ring, other, mat)
    else:
        m.prism(other, out_ring, mat)


def add_arch_slab(m, cx, cy, t, n, off, z0, w, h, off0, off1, mat, n_arc=5):
    pts = _arch_outline(w, h, n_arc)
    inner = [(cx + t[0] * u + n[0] * (off + off0),
              cy + t[1] * u + n[1] * (off + off0), z0 + z) for u, z in pts]
    outer = [(cx + t[0] * u + n[0] * (off + off1),
              cy + t[1] * u + n[1] * (off + off1), z0 + z) for u, z in pts]
    _oriented_prism(m, inner, outer, t, n, off, mat)


def add_face_beam(m, cx, cy, t, n, u, off, z0, z1, half_u, width, mat):
    """Wall-aligned block whose long axis follows the wall tangent."""
    a = (cx + t[0] * (u - half_u) + n[0] * off,
         cy + t[1] * (u - half_u) + n[1] * off, 0.5 * (z0 + z1))
    b = (cx + t[0] * (u + half_u) + n[0] * off,
         cy + t[1] * (u + half_u) + n[1] * off, 0.5 * (z0 + z1))
    m.beam(a, b, width, mat, depth=z1 - z0)


def add_arrow_loop(m, cx, cy, t, n, off, z0, w, h, stone, dark, lod):
    """Recessed-looking splayed arrow loop with a pale limestone surround."""
    if lod > 0:
        return
    add_arch_slab(m, cx, cy, t, n, off, z0, w + 0.30, h + 0.16, -0.12, 0.02,
                  stone, 4 if lod else 5)
    add_arch_slab(m, cx, cy, t, n, off, z0, w, h, -0.12, 0.055, dark,
                  4 if lod else 5)
    if lod == 0:
        add_face_beam(m, cx, cy, t, n, 0.0, off - 0.03, z0 - 0.14, z0,
                      w * 0.5 + 0.20, 0.20, stone)


def add_diamond(m, cx, cy, t, n, off, z, hu, hz, mat):
    """Projecting lozenge of the Moldavian red-brick geometric frieze."""
    pts = [(0.0, -hz), (hu, 0.0), (0.0, hz), (-hu, 0.0)]
    inner = [(cx + t[0] * u + n[0] * (off - 0.05),
              cy + t[1] * u + n[1] * (off - 0.05), z + vz) for u, vz in pts]
    outer = [(cx + t[0] * u + n[0] * (off + 0.07),
              cy + t[1] * u + n[1] * (off + 0.07), z + vz) for u, vz in pts]
    _oriented_prism(m, inner, outer, t, n, off, mat)


def _ensure_ccw(pts):
    area = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        area += x0 * y1 - x1 * y0
    return list(pts) if area >= 0 else list(reversed(pts))


def _poly_centroid(pts):
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def add_frustum(m, cx, cy, r0, r1, z0, z1, segs, mat, cap_top=True):
    b, t = [], []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        b.append((cx + ca * r0, cy + sa * r0, z0))
        t.append((cx + ca * r1, cy + sa * r1, z1))
    for i in range(segs):
        j = (i + 1) % segs
        _quad(m, b[i], b[j], t[j], t[i], mat)
    if cap_top and r1 > 1e-4:
        c = (cx, cy, z1)
        for i in range(segs):
            j = (i + 1) % segs
            _tri(m, c, t[i], t[j], mat)


def add_cone(m, cx, cy, r, z0, z1, segs, mat):
    apex = (cx, cy, z1)
    ring = [(cx + math.cos(2.0 * math.pi * i / segs) * r,
             cy + math.sin(2.0 * math.pi * i / segs) * r, z0) for i in range(segs)]
    for i in range(segs):
        j = (i + 1) % segs
        _tri(m, ring[i], ring[j], apex, mat)


def add_extruded_poly(m, pts, z0, z1, mat, cap_top=True, taper_bot=1.0, taper_top=1.0):
    pts = _ensure_ccw(pts)
    cx, cy = _poly_centroid(pts)
    n = len(pts)
    bot = [(cx + (x - cx) * taper_bot, cy + (y - cy) * taper_bot, z0) for x, y in pts]
    top = [(cx + (x - cx) * taper_top, cy + (y - cy) * taper_top, z1) for x, y in pts]
    for i in range(n):
        j = (i + 1) % n
        _quad(m, bot[i], bot[j], top[j], top[i], mat)
    if cap_top:
        c = (cx, cy, z1)
        for i in range(n):
            j = (i + 1) % n
            _tri(m, c, top[i], top[j], mat)


def add_pyramidal_roof(m, pts, z_eave, z_peak, mat, overhang=1.4, flared=True,
                       *, lod=0, shingle_light=None):
    """Steep overhanging Moldavian wooden-shingle roof over a polygonal tower."""
    pts = _ensure_ccw(pts)
    cx, cy = _poly_centroid(pts)
    n = len(pts)
    shingle_light = shingle_light or mat
    eave = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1.0
        eave.append((x + dx / d * overhang, y + dy / d * overhang, z_eave))
    if flared:
        z_mid = z_eave + (z_peak - z_eave) * 0.22
        mid = [(cx + (p[0] - cx) * 0.72, cy + (p[1] - cy) * 0.72, z_mid) for p in eave]
        for i in range(n):
            j = (i + 1) % n
            _quad(m, eave[i], eave[j], mid[j], mid[i], mat)
        apex = (cx, cy, z_peak)
        for i in range(n):
            j = (i + 1) % n
            _tri(m, mid[i], mid[j], apex, mat)
        # Overlapping shingle courses and arris ribs.
        if lod <= 1:
            for frac in (0.50, 0.74):
                zc = z_eave + (z_peak - z_eave) * frac
                if frac < 0.22:
                    continue
                s = max(0.10, 1.0 - (frac - 0.22) / 0.78)
                s2 = max(0.06, s - 0.10)
                ring0 = [(cx + (x - cx) * s * 1.01, cy + (y - cy) * s * 1.01, zc)
                         for x, y, _ in eave]
                ring1 = [(cx + (x - cx) * s2 * 1.01, cy + (y - cy) * s2 * 1.01,
                          zc + 0.30) for x, y, _ in eave]
                m.prism(ring0, ring1, shingle_light)
            if lod == 0:
                for x, y, _ in eave:
                    m.beam((x, y, z_eave - 0.1), (cx, cy, z_peak - 0.15),
                           0.10, shingle_light, depth=0.10, sides=4)
    else:
        apex = (cx, cy, z_peak)
        for i in range(n):
            j = (i + 1) % n
            _tri(m, eave[i], eave[j], apex, mat)


def add_poly_course(m, pts, z0, z1, mat, taper=1.0, out=0.14):
    """Solid projecting ashlar cordon that bites into the polygon wall face."""
    pts = _ensure_ccw(pts)
    cx, cy = _poly_centroid(pts)
    zc = 0.5 * (z0 + z1)
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        a = (cx + (x0 - cx) * taper, cy + (y0 - cy) * taper, zc)
        b = (cx + (x1 - cx) * taper, cy + (y1 - cy) * taper, zc)
        m.beam(a, b, 2.0 * out, mat, depth=z1 - z0)


def add_poly_loops(m, pts, z, w, h, stone, dark, lod, per_edge=1, taper=1.0):
    pts = _ensure_ccw(pts)
    cx0, cy0 = _poly_centroid(pts)
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        x0 = cx0 + (x0 - cx0) * taper
        y0 = cy0 + (y0 - cy0) * taper
        x1 = cx0 + (x1 - cx0) * taper
        y1 = cy0 + (y1 - cy0) * taper
        ex, ey = x1 - x0, y1 - y0
        L = math.hypot(ex, ey)
        if L < 2.0:
            continue
        t = (ex / L, ey / L)
        n = (ey / L, -ex / L)  # outward normal for a CCW polygon
        for k in range(per_edge):
            u = (k + 1.0) / (per_edge + 1.0) * L
            cx = x0 + t[0] * u
            cy = y0 + t[1] * u
            add_arrow_loop(m, cx, cy, t, n, 0.0, z, w, h, stone, dark, lod)


def add_pitched_building(m, cx, cy, length, width, yaw_deg, z_bot, z_eave, roof_h,
                         wall_mat, roof_mat, dark_mat, lod, trim=None,
                         stone_light=None, arcade=0, timber=None):
    rad = math.radians(yaw_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    trim = trim or wall_mat
    stone_light = stone_light or wall_mat

    def to_w(lx, ly, z):
        return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, z)

    hl, hw = length * 0.5, width * 0.5
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    bot = [to_w(x, y, z_bot) for x, y in corners]
    top = [to_w(x, y, z_eave) for x, y in corners]
    for i in range(4):
        j = (i + 1) % 4
        _quad(m, bot[i], bot[j], top[j], top[i], wall_mat)

    # Projecting stone plinth course.
    if lod <= 1:
        pb = [to_w(x * 1.035, y * 1.035, z_bot) for x, y in corners]
        pt = [to_w(x * 1.02, y * 1.02, z_bot + 0.55) for x, y in corners]
        for i in range(4):
            j = (i + 1) % 4
            _quad(m, pb[i], pb[j], pt[j], pt[i], stone_light)
        _quad(m, pb[3], pb[2], pb[1], pb[0], stone_light)

    # Dressed corner quoins.
    if lod <= 1:
        for sx in (-1, 1):
            for sy in (-1, 1):
                for k in range(5):
                    z0 = z_bot + 0.6 + k * (z_eave - z_bot - 1.2) / 5
                    z1 = z0 + (z_eave - z_bot - 1.2) / 5
                    mat = stone_light if k % 2 == 0 else trim
                    q = [to_w(sx * hl - sx * 0.45, sy * hw - sy * 0.45, z0),
                         to_w(sx * hl + sx * 0.05, sy * hw - sy * 0.45, z0),
                         to_w(sx * hl + sx * 0.05, sy * hw + sy * 0.05, z0),
                         to_w(sx * hl - sx * 0.45, sy * hw + sy * 0.05, z0)]
                    q1 = [(x, y, z1) for x, y, _ in q]
                    m.prism(q, q1, mat)

    oh = 0.65
    rl = max(0.6, hl - hw * 0.52)
    e0 = to_w(-hl - oh, -hw - oh, z_eave - 0.25)
    e1 = to_w(hl + oh, -hw - oh, z_eave - 0.25)
    e2 = to_w(hl + oh, hw + oh, z_eave - 0.25)
    e3 = to_w(-hl - oh, hw + oh, z_eave - 0.25)
    r0 = to_w(-rl, 0.0, z_eave + roof_h)
    r1 = to_w(rl, 0.0, z_eave + roof_h)
    _quad(m, e0, e1, r1, r0, roof_mat)
    _quad(m, e2, e3, r0, r1, roof_mat)
    _tri(m, e1, e2, r1, roof_mat)
    _tri(m, e3, e0, r0, roof_mat)
    # Ridge course, eave fascia boards and cross seams.
    if lod <= 1:
        m.beam((r0[0], r0[1], r0[2] - 0.02), (r1[0], r1[1], r1[2] - 0.02),
               0.32, roof_mat, depth=0.24)
        for a, b in ((e0, e1), (e2, e3), (e1, e2), (e3, e0)):
            m.beam(a, b, 0.18, timber or roof_mat, depth=0.24)
        if lod == 0 and length > 10.0:
            n_seam = max(2, int(length // 3.5))
            for k in range(n_seam):
                f = (k + 0.5) / n_seam
                xa = -hl + length * f
                pa = to_w(xa, -hw - oh + 0.05, z_eave - 0.2)
                pb = to_w(xa * (rl / hl) if hl else 0.0, 0.0, z_eave + roof_h - 0.05)
                m.beam(pa, pb, 0.10, roof_mat, depth=0.10)
                pa = to_w(xa, hw + oh - 0.05, z_eave - 0.2)
                m.beam(pa, pb, 0.10, roof_mat, depth=0.10)

    if lod == 0 and length > 10.0:
        n_win = max(2, int(length // 4.8))
        for tier_off in (3.2, 7.0):
            wz0 = z_eave - tier_off - 1.7
            wz1 = z_eave - tier_off
            if wz0 < 12.0:
                continue
            for side in (-1.0, 1.0):
                wy = side * (hw + 0.09)
                for k in range(n_win):
                    wx = -hl + (k + 0.5) * (length / n_win)
                    # Pale stone surround behind the dark opening.
                    s0 = to_w(wx - 0.80, wy + side * 0.02, wz0 - 0.14)
                    s1 = to_w(wx + 0.80, wy + side * 0.02, wz0 - 0.14)
                    s2 = to_w(wx + 0.80, wy + side * 0.02, wz1 + 0.16)
                    s3 = to_w(wx - 0.80, wy + side * 0.02, wz1 + 0.16)
                    if side < 0:
                        _quad(m, s0, s1, s2, s3, stone_light)
                    else:
                        _quad(m, s1, s0, s3, s2, stone_light)
                    p0 = to_w(wx - 0.55, wy, wz0)
                    p1 = to_w(wx + 0.55, wy, wz0)
                    p2 = to_w(wx + 0.55, wy, wz1)
                    p3 = to_w(wx - 0.55, wy, wz1)
                    if side < 0:
                        _quad(m, p0, p1, p2, p3, dark_mat)
                    else:
                        _quad(m, p1, p0, p3, p2, dark_mat)
                    # Sill.
                    q0 = to_w(wx - 0.72, wy + side * 0.02, wz0 - 0.30)
                    q1 = to_w(wx + 0.72, wy + side * 0.02, wz0 - 0.30)
                    q2 = to_w(wx + 0.72, wy + side * 0.10, wz0 - 0.12)
                    q3 = to_w(wx - 0.72, wy + side * 0.10, wz0 - 0.12)
                    if side < 0:
                        _quad(m, q0, q1, q2, q3, trim)
                    else:
                        _quad(m, q1, q0, q3, q2, trim)

    # Courtyard arcade (Commandant's Palace) on the +y long face.
    if arcade and lod == 0:
        face_y = hw + 0.06
        span = length - 3.0
        bay = span / arcade
        tn = (-ca, -sa)  # tangent giving an outward (+y local) arch normal
        nn = (-sa, ca)
        for k in range(arcade):
            uu = -hl + 1.5 + (k + 0.5) * bay
            wx, wy, _ = to_w(uu, face_y, 0.0)
            add_arch_slab(m, wx, wy, tn, nn, 0.0, z_bot + 0.15,
                          bay - 0.62, 3.15, -0.05, 0.06, dark_mat, 6)
            # Pale jambs and arch surround.
            for s in (-1, 1):
                jx = uu + s * (bay - 0.5) * 0.5
                q = [to_w(jx - 0.16, face_y, z_bot + 0.05),
                     to_w(jx + 0.16, face_y, z_bot + 0.05),
                     to_w(jx + 0.16, face_y - 0.10, z_bot + 0.05),
                     to_w(jx - 0.16, face_y - 0.10, z_bot + 0.05)]
                q1 = [(x, y, z_bot + 3.5) for x, y, _ in q]
                m.prism(q, q1, stone_light)
            # Pier capital.
            add_face_beam(m, *to_w(uu + (bay - 0.2) * 0.5, face_y - 0.06, 0.0)[:2],
                          tn, nn, 0.0, 0.0, z_bot + 3.15, z_bot + 3.45,
                          0.36, 0.22, trim)


def add_citadel_wall(m, pts, wall_w, z_top, ornament_side, lod,
                     stone, stone_dark, brick_orn, dark, postern_end=False,
                     stone_light=None, timber=None, hourd=False,
                     brick_light=None, brick_dark=None):
    """Build towering battered Khotyn citadel wall with battlements & red-brick bands.

    ornament_side: -1 (outer right / SW ravine face), +1 (left), 0 (none).
    """
    hw_top = wall_w * 0.5
    hw_bot = hw_top + 1.5
    hw_split = hw_top + 0.5
    z_split = 4.0
    merlon_h = 2.0
    stone_light = stone_light or stone
    timber = timber or stone_dark
    brick_light = brick_light or brick_orn
    brick_dark = brick_dark or brick_orn

    def face_off(z):
        """Outward offset of the (gently battered) wall face at height z."""
        if z <= z_split:
            f = (z - Z_FOOT) / (z_split - Z_FOOT)
            return hw_bot + (hw_split - hw_bot) * f
        f = (z - z_split) / max(1.0, z_top - z_split)
        return hw_split + (hw_top - hw_split) * f

    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        dx, dy = x1 - x0, y1 - y0
        seg = math.hypot(dx, dy)
        if seg < 0.8:
            continue
        ux, uy = dx / seg, dy / seg
        nx, ny = -uy, ux
        ov = min(1.0, hw_top * 0.65)
        ax, ay = x0 - ux * ov, y0 - uy * ov
        bx, by = x1 + ux * ov, y1 + uy * ov
        t = (ux, uy)
        n = (nx, ny)

        for side in (-1.0, 1.0):
            b0 = (ax + nx * hw_bot * side, ay + ny * hw_bot * side, Z_FOOT)
            b1 = (bx + nx * hw_bot * side, by + ny * hw_bot * side, Z_FOOT)
            s0 = (ax + nx * hw_split * side, ay + ny * hw_split * side, z_split)
            s1 = (bx + nx * hw_split * side, by + ny * hw_split * side, z_split)
            t0 = (ax + nx * hw_top * side, ay + ny * hw_top * side, z_top)
            t1 = (bx + nx * hw_top * side, by + ny * hw_top * side, z_top)
            if side < 0:
                _quad(m, b0, b1, s1, s0, stone_dark)
                _quad(m, s0, s1, t1, t0, stone)
            else:
                _quad(m, b1, b0, s0, s1, stone_dark)
                _quad(m, s1, s0, t0, t1, stone)

        # Wall-walk top (+z normal)
        _quad(m, (ax - nx * hw_top, ay - ny * hw_top, z_top),
              (bx - nx * hw_top, by - ny * hw_top, z_top),
              (bx + nx * hw_top, by + ny * hw_top, z_top),
              (ax + nx * hw_top, ay + ny * hw_top, z_top), stone_dark)

        # End caps
        _quad(m, (ax + nx * hw_top, ay + ny * hw_top, Z_FOOT), (ax - nx * hw_top, ay - ny * hw_top, Z_FOOT),
              (ax - nx * hw_top, ay - ny * hw_top, z_top), (ax + nx * hw_top, ay + ny * hw_top, z_top), stone)
        _quad(m, (bx - nx * hw_top, by - ny * hw_top, Z_FOOT), (bx + nx * hw_top, by + ny * hw_top, Z_FOOT),
              (bx + nx * hw_top, by + ny * hw_top, z_top), (bx - nx * hw_top, by - ny * hw_top, z_top), stone)

        # Battered plinth: projecting ashlar cordons and boulder courses.
        if lod <= 1:
            for zc in (0.8, 2.4, 3.9):
                off = face_off(zc)
                for side in (-1.0, 1.0):
                    add_face_beam(m, 0.5 * (ax + bx), 0.5 * (ay + by), t, n, 0.0,
                                  side * (off - 0.03), zc, zc + 0.18,
                                  seg * 0.5 - 0.05, 0.24, stone_light)
            if lod == 0:
                u = 0.9
                k = seed_i = 0
                while u < seg - 0.6:
                    for side in (-1.0, 1.0):
                        zc = 0.4 + 0.95 * ((k + i) % 3)
                        off = face_off(zc)
                        add_face_beam(m, 0.5 * (ax + bx), 0.5 * (ay + by), t, n,
                                      u - seg * 0.5, side * (off - 0.02), zc, zc + 0.55,
                                      0.55, 0.34, stone_dark if k % 2 else stone)
                    u += 2.7
                    k += 1

        # Recessed arrow loops on the tall wall faces.
        if lod <= 1:
            for k, zc in enumerate((9.0, 18.6)):
                if zc + 1.2 > z_top - 2.0:
                    continue
                for side in (-1.0, 1.0):
                    uu = ((k * 0.31 + 0.18) if side < 0 else (k * 0.31 + 0.68)) * seg
                    cx = ax + ux * uu
                    cy = ay + uy * uu
                    add_arrow_loop(m, cx, cy, t, n, side * face_off(zc), zc, 0.36, 1.15,
                                   stone_light, dark, lod)

        # Rectangular battlements (merlons) along outer edge (LOD0/LOD1)
        if lod <= 1:
            outer = -1.0 if ornament_side <= 0 else 1.0
            mw = 0.85
            step = 3.6 if lod == 0 else 5.2
            n_m = max(1, int(seg // step))
            for k in range(n_m):
                f0 = (k + 0.15) / n_m
                f1 = (k + 0.72) / n_m
                mx0, my0 = x0 + dx * f0, y0 + dy * f0
                mx1, my1 = x0 + dx * f1, y0 + dy * f1
                o_out = hw_top * outer
                o_in = (hw_top - mw) * outer
                p00 = (mx0 + nx * o_out, my0 + ny * o_out, z_top)
                p10 = (mx1 + nx * o_out, my1 + ny * o_out, z_top)
                p11 = (mx1 + nx * o_out, my1 + ny * o_out, z_top + merlon_h)
                p01 = (mx0 + nx * o_out, my0 + ny * o_out, z_top + merlon_h)
                q00 = (mx0 + nx * o_in, my0 + ny * o_in, z_top)
                q10 = (mx1 + nx * o_in, my1 + ny * o_in, z_top)
                q11 = (mx1 + nx * o_in, my1 + ny * o_in, z_top + merlon_h)
                q01 = (mx0 + nx * o_in, my0 + ny * o_in, z_top + merlon_h)
                if outer < 0:
                    _quad(m, p00, p10, p11, p01, stone)
                    _quad(m, q10, q00, q01, q11, stone)
                    _quad(m, p01, p11, q11, q01, stone)
                    _quad(m, q00, p00, p01, q01, stone)
                    _quad(m, p10, q10, q11, p11, stone)
                else:
                    _quad(m, p10, p00, p01, p11, stone)
                    _quad(m, q00, q10, q11, q01, stone)
                    _quad(m, q01, q11, p11, p01, stone)
                    _quad(m, p00, q00, q01, p01, stone)
                    _quad(m, q10, p10, p11, q11, stone)

        # Corbel table under the wall-walk on the outer face.
        if lod <= 1:
            outer = -1.0 if ornament_side <= 0 else 1.0
            n_corb = max(2, int(seg // 2.2))
            for k in range(n_corb):
                uu = (k + 0.5) / n_corb * seg
                cx = ax + ux * uu
                cy = ay + uy * uu
                add_face_beam(m, cx, cy, t, n, 0.0,
                              outer * (face_off(z_top - 0.6) + 0.02), z_top - 0.95, z_top - 0.15,
                              0.30, 0.55, stone_light if lod == 0 else stone)
            add_face_beam(m, 0.5 * (ax + bx), 0.5 * (ay + by), t, n, 0.0,
                          outer * (face_off(z_top - 0.2) + 0.02), z_top - 0.30, z_top,
                          seg * 0.5, 0.40, stone_dark)

        # Signature Moldavian red-brick geometric ornament bands.
        if ornament_side != 0 and lod <= 1:
            side = float(ornament_side)
            n_bands = ((12.5, 1.5), (16.6, 2.0), (21.0, 1.5))
            for bi, (z_band, h_band) in enumerate(n_bands):
                if z_band + h_band >= z_top - 2.4:
                    continue
                # Solid red-brick geometric field framed by ashlar-free borders.
                add_face_beam(m, 0.5 * (ax + bx), 0.5 * (ay + by), t, n, 0.0,
                              side * (face_off(z_band + h_band * 0.5) + 0.01), z_band + 0.16, z_band + h_band - 0.16,
                              seg * 0.5 + 0.18, 0.20, brick_dark)
                for zb in (z_band, z_band + h_band - 0.30):
                    add_face_beam(m, 0.5 * (ax + bx), 0.5 * (ay + by), t, n, 0.0,
                                  side * (face_off(zb + 0.15) + 0.03), zb, zb + 0.30,
                                  seg * 0.5 + 0.18, 0.30, brick_orn)
                # Projecting lozenges / stepped geometric plaques.
                n_pl = max(2, int(seg // 2.4)) if lod == 0 else 0
                for k in range(n_pl):
                    uu = (k + 0.5) / n_pl * seg
                    cx = ax + ux * uu
                    cy = ay + uy * uu
                    add_diamond(m, cx, cy, t, n, side * (face_off(z_band + h_band * 0.5) + 0.10),
                                z_band + h_band * 0.5, min(0.78, seg / n_pl * 0.40),
                                h_band * 0.46, brick_light)

        # Timber hourd gallery (projecting boarded parapet) on selected stretches.
        if hourd and lod == 0 and i % 2 == 0:
            outer = -1.0 if ornament_side <= 0 else 1.0
            f0, f1 = 0.15, 0.85
            hx0, hy0 = ax + ux * seg * f0, ay + uy * seg * f0
            hx1, hy1 = ax + ux * seg * f1, ay + uy * seg * f1
            proj = 0.95
            # Corbels carrying the hourd floor.
            n_cb = max(2, int((f1 - f0) * seg // 1.6))
            for k in range(n_cb):
                f = f0 + (f1 - f0) * (k + 0.5) / n_cb
                cx = ax + ux * seg * f
                cy = ay + uy * seg * f
                a = (cx + nx * hw_top * outer, cy + ny * hw_top * outer, z_top - 1.25)
                b = (cx + nx * (hw_top + proj) * outer,
                     cy + ny * (hw_top + proj) * outer, z_top - 0.15)
                m.beam(a, b, 0.24, timber, depth=0.30, sides=4)
            # Boarded floor and outer parapet with embrasure gaps.
            add_face_beam(m, 0.5 * (hx0 + hx1), 0.5 * (hy0 + hy1), t, n, 0.0,
                          outer * (hw_top + proj * 0.55), z_top - 0.15, z_top + 0.10,
                          seg * (f1 - f0) * 0.5, proj + 0.5, timber)
            add_face_beam(m, 0.5 * (hx0 + hx1), 0.5 * (hy0 + hy1), t, n, 0.0,
                          outer * (hw_top + proj), z_top + 0.05, z_top + 1.35,
                          seg * (f1 - f0) * 0.5, 0.22, timber)
            n_board = max(3, int((f1 - f0) * seg // 1.1))
            for k in range(n_board):
                f = f0 + (f1 - f0) * (k + 0.5) / n_board
                cx = ax + ux * seg * f
                cy = ay + uy * seg * f
                if k % 3 == 1:
                    # embrasure gap: leave the parapet low here
                    continue
                add_face_beam(m, cx, cy, t, n, 0.0,
                              outer * (hw_top + proj), z_top + 1.35, z_top + 1.95,
                              (f1 - f0) * seg / n_board * 0.38, 0.16, timber)
            # Shed roof over the hourd.
            r0 = (hx0 + nx * hw_top * outer * 0.6, hy0 + ny * hw_top * outer * 0.6,
                  z_top + 2.15)
            r1 = (hx1 + nx * hw_top * outer * 0.6, hy1 + ny * hw_top * outer * 0.6,
                  z_top + 2.15)
            e0 = (hx0 + nx * (hw_top + proj) * outer,
                  hy0 + ny * (hw_top + proj) * outer, z_top + 1.95)
            e1 = (hx1 + nx * (hw_top + proj) * outer,
                  hy1 + ny * (hw_top + proj) * outer, z_top + 1.95)
            _quad(m, e0, e1, r1, r0, timber)

        # Riverside postern archway at end of SE wall (visible in ref_05 right)
        if postern_end and i == len(pts) - 2:
            mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            for side in (-1.0, 1.0):
                off = (hw_top + 0.35) * side
                g0 = (mx - ux * 1.8 + nx * off, my - uy * 1.8 + ny * off, 12.0)
                g1 = (mx + ux * 1.8 + nx * off, my + uy * 1.8 + ny * off, 12.0)
                g2 = (mx + ux * 1.8 + nx * off, my + uy * 1.8 + ny * off, 17.0)
                g3 = (mx - ux * 1.8 + nx * off, my - uy * 1.8 + ny * off, 17.0)
                if side < 0:
                    _quad(m, g0, g1, g2, g3, dark)
                else:
                    _quad(m, g1, g0, g3, g2, dark)


def add_round_khotyn_tower(m, cx, cy, r, z_top, spire_h, lod,
                           stone, stone_dark, roof_shingle, dark, iron,
                           brick_orn=None, stone_light=None, shingle_light=None,
                           brick_light=None, brick_dark=None):
    segs = 18 if lod == 0 else (12 if lod == 1 else 8)
    stone_light = stone_light or stone
    shingle_light = shingle_light or roof_shingle
    brick_light = brick_light or brick_orn
    brick_dark = brick_dark or brick_orn
    add_frustum(m, cx, cy, r * 1.16, r * 1.04, Z_FOOT, 4.0, segs, stone_dark, cap_top=False)
    add_frustum(m, cx, cy, r * 1.04, r * 0.98, 4.0, z_top, segs, stone, cap_top=True)

    def tower_face(z):
        f = (z - 4.0) / max(1.0, z_top - 4.0)
        return r * (1.04 + (0.98 - 1.04) * f)

    # Ashlar plinth cordons and limestone string courses.
    if lod <= 1:
        for zc in (0.9, 2.5, 3.9):
            add_frustum(m, cx, cy, r * (1.13 - zc * 0.012), r * (1.11 - zc * 0.012),
                        zc, zc + 0.18, segs, stone_light, cap_top=False)
        for zc in (9.0, 17.0, 25.0):
            if zc < z_top - 3.0:
                rf = tower_face(zc)
                add_frustum(m, cx, cy, rf + 0.02, rf + 0.02, zc, zc + 0.16,
                            segs, stone_light, cap_top=False)

    # Optional red-brick ornament belt (Western / Commandant's Tower in ref_00/01)
    if brick_orn is not None and lod <= 1:
        for zb, hb in ((13.0, 1.4), (17.2, 1.6)):
            if zb + hb < z_top - 2.0:
                rf = tower_face(zb + hb * 0.5)
                add_frustum(m, cx, cy, rf + 0.01, rf + 0.01, zb, zb + hb, segs,
                            brick_dark, cap_top=False)
                for zb2 in (zb, zb + hb - 0.26):
                    add_frustum(m, cx, cy, tower_face(zb2 + 0.13) + 0.05,
                                tower_face(zb2 + 0.13) + 0.05, zb2, zb2 + 0.26,
                                segs, brick_orn, cap_top=False)
                if lod == 0:
                    for k in range(8):
                        a = math.tau * (k + 0.5) / 8
                        ca, sa = math.cos(a), math.sin(a)
                        add_diamond(m, cx, cy, (-sa, ca), (ca, sa), tower_face(zb + hb * 0.5),
                                    zb + hb * 0.5, 0.58, hb * 0.44, brick_light)

    # Recessed arrow loops at three heights around the shaft.
    if lod <= 1:
        n_emb = 5 if lod == 0 else 4
        for k in range(n_emb):
            ang = 2.0 * math.pi * k / n_emb + 0.2
            ca, sa = math.cos(ang), math.sin(ang)
            t = (-sa, ca)
            nrm = (ca, sa)
            for zc, hh, ww in ((8.0, 1.15, 0.34), (21.0, 1.05, 0.32)):
                if zc + hh > z_top - 2.4:
                    continue
                add_arrow_loop(m, cx, cy, t, nrm, tower_face(zc), zc, ww, hh,
                               stone_light, dark, lod)

    # Corbelled machicolation / parapet frieze under the eaves.
    if lod <= 1:
        n_corb = 14 if lod == 0 else 8
        for k in range(n_corb):
            ang = 2.0 * math.pi * k / n_corb
            ca, sa = math.cos(ang), math.sin(ang)
            rf = tower_face(z_top - 0.8)
            px = cx + ca * rf
            py = cy + sa * rf
            m.beam((px, py, z_top - 1.05), (px + ca * 0.32, py + sa * 0.32, z_top - 0.30),
                   0.20, stone_light, depth=0.28)
        add_frustum(m, cx, cy, tower_face(z_top - 0.2) + 0.05, tower_face(z_top - 0.2) + 0.12, z_top - 0.34, z_top - 0.08,
                    segs, stone, cap_top=False)

    # Flared overhanging conical dark wooden-shingle roof with overlapping courses.
    z_mid = z_top + spire_h * 0.22
    z_apex = z_top + spire_h
    add_frustum(m, cx, cy, r * 1.32, r * 0.90, z_top - 0.35, z_mid, segs,
                roof_shingle, cap_top=False)
    add_cone(m, cx, cy, r * 0.90, z_mid, z_apex, segs, roof_shingle)
    # Overlapping shingle bands and radial arris ribs.
    if lod <= 1:
        for frac, rr in ((0.36, 0.74), (0.66, 0.50)):
            zc = z_top + spire_h * frac
            add_frustum(m, cx, cy, rr * 1.025, rr * 0.985, zc, zc + 0.34, segs,
                        shingle_light, cap_top=False)
        if lod == 0:
            for k in range(8):
                ang = math.tau * k / 8
                ca, sa = math.cos(ang), math.sin(ang)
                m.beam((cx + ca * r * 1.30, cy + sa * r * 1.30, z_top - 0.30),
                       (cx + ca * r * 0.08, cy + sa * r * 0.08, z_apex - 0.2),
                       0.10, shingle_light, depth=0.10, sides=4)

    if lod <= 1:
        add_frustum(m, cx, cy, 0.14, 0.05, z_apex - 0.2, z_apex + 3.0, 6, iron)


def add_entrance_bridge(m, lod, timber, stone_dark, timber_light=None):
    """Wooden entrance bridge crossing the dry moat into South Gate Tower (way/199498096)."""
    x0, y0, z0 = 136.0, -18.0, 15.0
    x1, y1, z1 = 160.5, -22.6, 17.6
    dx, dy = x1 - x0, y1 - y0
    seg = math.hypot(dx, dy)
    ux, uy = dx / seg, dy / seg
    nx, ny = -uy, ux
    hw = 2.2
    deck_t = 0.6
    timber_light = timber_light or timber

    # Bridge deck box
    for side in (-1.0, 1.0):
        b0 = (x0 + nx * hw * side, y0 + ny * hw * side, z0 - deck_t)
        b1 = (x1 + nx * hw * side, y1 + ny * hw * side, z1 - deck_t)
        t0 = (x0 + nx * hw * side, y0 + ny * hw * side, z0)
        t1 = (x1 + nx * hw * side, y1 + ny * hw * side, z1)
        r0 = (x0 + nx * hw * side, y0 + ny * hw * side, z0 + 1.2)
        r1 = (x1 + nx * hw * side, y1 + ny * hw * side, z1 + 1.2)
        if side < 0:
            _quad(m, b0, b1, t1, t0, timber)
            _quad(m, t0, t1, r1, r0, timber)
        else:
            _quad(m, b1, b0, t0, t1, timber)
            _quad(m, t1, t0, r0, r1, timber)
    _quad(m, (x0 - nx * hw, y0 - ny * hw, z0), (x1 - nx * hw, y1 - ny * hw, z1),
          (x1 + nx * hw, y1 + ny * hw, z1), (x0 + nx * hw, y0 + ny * hw, z0), timber)

    # Three stone-footed timber trestle piers down into moat
    if lod <= 1:
        for frac in (0.25, 0.55, 0.82):
            px = x0 + dx * frac
            py = y0 + dy * frac
            pz = z0 + (z1 - z0) * frac
            add_frustum(m, px, py, 1.4, 1.1, 4.0, pz - deck_t, 6, stone_dark, cap_top=True)
            # Diagonal timber struts from the pier head to the deck.
            for side in (-1.0, 1.0):
                a = (px - nx * hw * 0.9, py - ny * hw * 0.9, 4.4)
                b = (px + nx * hw * side, py + ny * hw * side, pz - deck_t)
                m.beam(a, b, 0.22, timber, depth=0.26, sides=4)

    # Boarded parapet rails: posts, top rail and cross planks.
    if lod == 0:
        n_post = max(4, int(seg // 2.4))
        for side in (-1.0, 1.0):
            for k in range(n_post + 1):
                f = k / n_post
                px = x0 + dx * f
                py = y0 + dy * f
                pz = z0 + (z1 - z0) * f
                a = (px + nx * hw * side, py + ny * hw * side, pz + 0.15)
                b = (a[0], a[1], a[2] + 1.05)
                m.beam(a, b, 0.16, timber, depth=0.16, sides=4)
            a0 = (x0 + nx * hw * side, y0 + ny * hw * side, z0 + 1.22)
            a1 = (x1 + nx * hw * side, y1 + ny * hw * side, z1 + 1.22)
            m.beam(a0, a1, 0.16, timber_light, depth=0.16, sides=4)
        for k in range(int(seg // 0.75)):
            f = (k + 0.5) / (seg // 0.75)
            px = x0 + dx * f
            py = y0 + dy * f
            pz = z0 + (z1 - z0) * f
            a = (px - nx * (hw - 0.02), py - ny * (hw - 0.02), pz + 0.03)
            b = (px + nx * (hw - 0.02), py + ny * (hw - 0.02), pz + 0.03)
            m.beam(a, b, 0.06, timber_light, depth=0.06, sides=4)


def build(m, lod):
    # Warm golden-buff Dniester limestone (linear RGB tuned for midday Godot PBR sun)
    stone        = material("DniesterLimestone",  (0.32, 0.26, 0.17), roughness=0.92)
    stone_light  = material("DniesterDressedStone", (0.39, 0.33, 0.23), roughness=0.90)
    stone_dark   = material("BluffFootStone",     (0.22, 0.18, 0.12), roughness=0.95)
    brick_orn    = material("MoldavianBrickBand", (0.28, 0.11, 0.06), roughness=0.90)
    brick_light  = material("MoldavianBrickFace", (0.52, 0.46, 0.36), roughness=0.89)
    brick_dark   = material("MoldavianBrickField", (0.19, 0.065, 0.034), roughness=0.92)
    stucco       = material("PalaceStucco",       (0.48, 0.46, 0.41), roughness=0.88)
    roof_shingle = material("DarkWoodShingle",    (0.075, 0.065, 0.055), roughness=0.86)
    shingle_light = material("WeatheredShingleBand", (0.16, 0.132, 0.105), roughness=0.87)
    roof_warm    = material("WeatheredShingle",   (0.12, 0.09, 0.07), roughness=0.86)
    timber       = material("BridgeTimber",       (0.14, 0.098, 0.062), roughness=0.90)
    timber_light = material("TimberRail",         (0.19, 0.135, 0.082), roughness=0.88)
    dark         = material("PortalEmbrasure",    (0.03, 0.025, 0.025), roughness=0.95)
    iron         = material("FinialIron",         (0.09, 0.09, 0.10), metallic=0.45, roughness=0.55)

    # 1. Massive Northern Keep (way/199498120, anchor at origin)
    add_extruded_poly(m, POLY_NORTH_TOWER, Z_FOOT, 4.0, stone_dark, cap_top=False, taper_bot=1.08, taper_top=1.01)
    add_extruded_poly(m, POLY_NORTH_TOWER, 4.0, 32.5, stone, cap_top=True, taper_bot=1.01, taper_top=0.98)
    # Ashlar cordons, a red-brick band and arrow loops on the keep.
    def kt(z):
        return 1.01 + (0.98 - 1.01) * (z - 4.0) / (32.5 - 4.0)

    if lod <= 1:
        for zc in (5.0, 11.4, 23.4, 29.6):
            add_poly_course(m, POLY_NORTH_TOWER, zc, zc + 0.20, stone_light,
                            taper=kt(zc + 0.1))
        add_poly_course(m, POLY_NORTH_TOWER, 16.4, 17.8, brick_orn, taper=kt(17.1))
        add_poly_loops(m, POLY_NORTH_TOWER, 7.6, 0.36, 1.2, stone_light, dark,
                       lod, per_edge=1, taper=kt(7.6))
        add_poly_loops(m, POLY_NORTH_TOWER, 20.4, 0.34, 1.1, stone_light, dark,
                       lod, per_edge=1, taper=kt(20.4))
        # Corbelled machicolation band under the hoarding.
        kx, ky = _poly_centroid(POLY_NORTH_TOWER)
        for i in range(len(POLY_NORTH_TOWER)):
            x0, y0 = POLY_NORTH_TOWER[i]
            x1, y1 = POLY_NORTH_TOWER[(i + 1) % len(POLY_NORTH_TOWER)]
            sc = kt(30.4)
            x0 = kx + (x0 - kx) * sc
            y0 = ky + (y0 - ky) * sc
            x1 = kx + (x1 - kx) * sc
            y1 = ky + (y1 - ky) * sc
            ex, ey = x1 - x0, y1 - y0
            L = math.hypot(ex, ey)
            if L < 1.0:
                continue
            ux, uy = ex / L, ey / L
            nx, ny = uy, -ux
            n_cb = max(2, int(L // 1.6))
            for k in range(n_cb):
                uu = (k + 0.5) / n_cb * L
                px = x0 + ux * uu
                py = y0 + uy * uu
                m.beam((px, py, 30.0), (px + nx * 0.34, py + ny * 0.34, 30.85),
                       0.22, stone_light, depth=0.26)
    # Recessed dark timber hoarding band under massive pyramidal roof
    add_extruded_poly(m, POLY_NORTH_TOWER, 30.2, 32.3, dark, cap_top=False, taper_bot=0.995, taper_top=0.995)
    add_pyramidal_roof(m, POLY_NORTH_TOWER, 32.0, 47.0, roof_shingle, overhang=2.2,
                       flared=True, lod=lod, shingle_light=shingle_light)
    if lod <= 1:
        add_frustum(m, 0.0, 0.0, 0.16, 0.06, 46.8, 50.0, 6, iron)

    # 2. Western (Commandant's) Round Tower (way/235176312, (30.3, -30.2), r=6.3 m)
    add_round_khotyn_tower(m, 30.3, -30.2, 6.3, 34.5, 10.2, lod,
                           stone, stone_dark, roof_shingle, dark, iron,
                           brick_orn=brick_orn, stone_light=stone_light,
                           shingle_light=shingle_light, brick_light=brick_light,
                           brick_dark=brick_dark)

    # 3. South-Western Round Tower (way/235176316, (106.8, -36.2), r=6.9 m)
    add_round_khotyn_tower(m, 106.8, -36.2, 6.9, 33.5, 12.0, lod,
                           stone, stone_dark, roof_shingle, dark, iron,
                           brick_orn=None, stone_light=stone_light,
                           shingle_light=shingle_light, brick_light=brick_light,
                           brick_dark=brick_dark)

    # 4. South (Entrance Gate) Tower (way/199498151, (132.3, -16.5))
    add_extruded_poly(m, POLY_SOUTH_GATE, Z_FOOT, 12.0, stone_dark, cap_top=False, taper_bot=1.06, taper_top=1.01)
    add_extruded_poly(m, POLY_SOUTH_GATE, 12.0, 27.2, stone, cap_top=True, taper_bot=1.01, taper_top=0.99)
    add_pyramidal_roof(m, POLY_SOUTH_GATE, 26.8, 35.2, roof_warm, overhang=1.4,
                       flared=True, lod=lod, shingle_light=shingle_light)
    if lod <= 1:
        def st(z):
            return 1.01 + (0.99 - 1.01) * (z - 12.0) / (27.2 - 12.0)
        for zc in (13.2, 18.8, 24.2):
            add_poly_course(m, POLY_SOUTH_GATE, zc, zc + 0.18, stone_light,
                            taper=st(zc + 0.1))
        add_poly_loops(m, POLY_SOUTH_GATE, 15.0, 0.34, 1.15, stone_light, dark,
                       lod, per_edge=1, taper=st(15.0))
    # Large arched entrance portal on SE face (+X) toward moat bridge
    gx, gy = 137.9, -17.6
    tn = (-0.94, 0.34)
    nn = (0.34, 0.94)
    add_arch_slab(m, gx, gy, tn, nn, 0.0, 13.6, 3.1, 6.0, -0.5, 0.14, dark, 7)
    if lod == 0:
        # Voussoir ring, jambs and a raised keystone.
        for k in range(10):
            a0 = math.pi * k / 10
            a1 = math.pi * (k + 1) / 10
            r = 1.55
            p0 = (gx + tn[0] * r * math.cos(a0) + nn[0] * 0.10,
                  gy + tn[1] * r * math.cos(a0) + nn[1] * 0.10, 16.8 + r * math.sin(a0))
            p1 = (gx + tn[0] * r * math.cos(a1) + nn[0] * 0.10,
                  gy + tn[1] * r * math.cos(a1) + nn[1] * 0.10, 16.8 + r * math.sin(a1))
            p2 = (p1[0] + nn[0] * 0.16, p1[1] + nn[1] * 0.16, p1[2])
            p3 = (p0[0] + nn[0] * 0.16, p0[1] + nn[1] * 0.16, p0[2])
            m.add([p0, p1, p2, p3], [(0, 1, 2, 3)], stone_light)
        for sy in (-1.0, 1.0):
            px = gx + tn[0] * sy * 1.62
            py = gy + tn[1] * sy * 1.62
            m.beam((px, py, 13.4), (px, py, 16.9), 0.34, stone_light, depth=0.40)
        m.beam((gx, gy, 18.35), (gx + nn[0] * 0.24, gy + nn[1] * 0.24, 18.35),
               0.55, stone_light, depth=0.55)
    if lod <= 1:
        add_frustum(m, 131.5, -15.6, 0.13, 0.05, 35.0, 37.6, 6, iron)

    # 5. Eastern Dniester-side Square Tower (way/235176318, (74.9, +14.0))
    add_extruded_poly(m, POLY_EAST_TOWER, Z_FOOT, 4.0, stone_dark, cap_top=False, taper_bot=1.08, taper_top=1.01)
    add_extruded_poly(m, POLY_EAST_TOWER, 4.0, 33.5, stone, cap_top=True, taper_bot=1.01, taper_top=0.98)
    if lod <= 1:
        def et(z):
            return 1.01 + (0.98 - 1.01) * (z - 4.0) / (33.5 - 4.0)
        for zc in (6.2, 13.2, 20.4, 27.6):
            add_poly_course(m, POLY_EAST_TOWER, zc, zc + 0.20, stone_light,
                            taper=et(zc + 0.1))
        add_poly_loops(m, POLY_EAST_TOWER, 9.0, 0.34, 1.15, stone_light, dark,
                       lod, per_edge=1, taper=et(9.0))
        add_poly_loops(m, POLY_EAST_TOWER, 23.0, 0.32, 1.05, stone_light, dark,
                       lod, per_edge=1, taper=et(23.0))
    add_extruded_poly(m, POLY_EAST_TOWER, 31.0, 33.2, dark, cap_top=False, taper_bot=0.995, taper_top=0.995)
    add_pyramidal_roof(m, POLY_EAST_TOWER, 33.0, 43.2, roof_shingle, overhang=1.5,
                       flared=True, lod=lod, shingle_light=shingle_light)
    if lod <= 1:
        add_frustum(m, 75.0, 15.0, 0.13, 0.05, 43.0, 45.8, 6, iron)

    # 6. Soaring citadel curtain walls with Moldavian red-brick bands on west face & battlements
    add_citadel_wall(m, WALL_NW, 4.4, 31.5, ornament_side=-1, lod=lod,
                     stone=stone, stone_dark=stone_dark, brick_orn=brick_orn, dark=dark,
                     stone_light=stone_light, timber=timber, brick_light=brick_light,
                     brick_dark=brick_dark)
    add_citadel_wall(m, WALL_WEST_CURVE, 5.0, 31.8, ornament_side=-1, lod=lod,
                     stone=stone, stone_dark=stone_dark, brick_orn=brick_orn, dark=dark,
                     stone_light=stone_light, timber=timber, hourd=True,
                     brick_light=brick_light, brick_dark=brick_dark)
    add_citadel_wall(m, WALL_SOUTH_W, 4.5, 28.2, ornament_side=0, lod=lod,
                     stone=stone, stone_dark=stone_dark, brick_orn=brick_orn, dark=dark,
                     stone_light=stone_light, timber=timber, brick_light=brick_light,
                     brick_dark=brick_dark)
    add_citadel_wall(m, WALL_SOUTH_E, 3.8, 27.5, ornament_side=0, lod=lod,
                     stone=stone, stone_dark=stone_dark, brick_orn=brick_orn, dark=dark,
                     stone_light=stone_light, timber=timber, postern_end=True,
                     brick_light=brick_light, brick_dark=brick_dark)
    add_citadel_wall(m, WALL_RIVER, 4.2, 28.5, ornament_side=0, lod=lod,
                     stone=stone, stone_dark=stone_dark, brick_orn=brick_orn, dark=dark,
                     stone_light=stone_light, timber=timber, brick_light=brick_light,
                     brick_dark=brick_dark)

    # 7. Inner courtyard buildings (separate wings with steep dark shingle hipped roofs)
    # Commandant's Palace (way/199498123) + annex (way/235176320)
    add_pitched_building(m, 35.5, -16.8, 22.0, 11.8, -86.0, 2.0, 25.0, 7.8,
                         stucco, roof_shingle, dark, lod, trim=stone_light,
                         stone_light=stone_light, arcade=5, timber=timber)
    add_pitched_building(m, 45.8, -11.8, 9.5, 9.5, -4.0, 2.0, 22.0, 5.0,
                         stucco, roof_warm, dark, lod, trim=stone_light,
                         stone_light=stone_light, timber=timber)
    # Castle Church (way/235176311) — tall steep dark hipped roof beside Eastern Tower
    add_pitched_building(m, 65.0, 0.5, 24.5, 11.2, 88.0, 2.0, 25.5, 9.2,
                         stucco, roof_shingle, dark, lod, trim=stone_light,
                         stone_light=stone_light, timber=timber)
    # Garrison Barracks (way/235176314) — long range along east/SE courtyard
    add_pitched_building(m, 86.0, 2.0, 29.5, 17.0, -2.0, 2.0, 22.8, 6.8,
                         stucco, roof_warm, dark, lod, trim=stone_light,
                         stone_light=stone_light, timber=timber)
    # Courtyard Well Pavilion (way/199498129)
    add_pitched_building(m, 85.5, -22.3, 7.8, 7.5, -2.0, 8.0, 17.5, 4.2,
                         stone, roof_warm, dark, lod, trim=stone_light,
                         stone_light=stone_light, timber=timber)
    # Small guard annex inside SW corner (way/235176319)
    add_pitched_building(m, 105.2, -26.0, 8.5, 5.8, -5.0, 10.0, 19.5, 3.4,
                         stone, roof_warm, dark, lod, trim=stone_light,
                         stone_light=stone_light, timber=timber)

    # 8. Wooden moat entrance bridge
    add_entrance_bridge(m, lod, timber, stone_dark, timber_light)


if __name__ == "__main__":
    export("khotyn-fortress", SIZE, build)
