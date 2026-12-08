"""Basel Muenster (Basler Muenster), Basel — mid-1944 intact exterior.

Author: Iron Skies contributors
Anchor: OSM way/137472252 (Basler Muenster, OBB 74.347 x 45.354 m, heading
        46 deg, OBB frame).
Derived from pinned OSM way/137472252 + building:parts way/407464919
(Georgsturm, 64.2 m N) & way/407464920 (Martinsturm, 62.7 m S):
  - Rich red Vosges/Buntsandstein sandstone double-aisled Gothic basilica
    with flying buttresses, patinated green copper aisle roofs, north & south
    transepts, and 5/8 polygonal east choir with radiating buttresses over the
    Pfalz Rhine terrace.
  - Iconic patterned glazed tile roof: genuine diagonal green/ochre glazed
    diamond fields laid over the terracotta ground tiles on nave, transept
    and choir slopes (wave 18A), with a stone ridge crest.
  - Twin unequal openwork Gothic spires: Georgsturm (N, 64.2 m) and
    Martinsturm (S, 62.7 m) with square lower stages, two balustrade galleries,
    octagonal belfry lanterns with 4 corner pinnacles, crocketed ribs and
    slender stone spires, plus the east choir ridge fleche (~42 m).
  - Articulated Galluspforte / west portal archivolts and wheel window,
    arcaded south cloister walk and Pfalz terrace retaining masonry.
Intact neutral mid-1944 state: plain architectural exterior.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_mesh as lm  # noqa: E402

SIZE = (74.347, 45.354)
GRADE = (-10.0, 0.0)
BASE = -11.0


def _oct_ring(cx: float, cy: float, r: float, z: float,
              rot_deg: float = 22.5) -> list[tuple[float, float, float]]:
    return [(cx + r * math.cos(math.radians(rot_deg + i * 45.0)),
             cy + r * math.sin(math.radians(rot_deg + i * 45.0)), z)
            for i in range(8)]


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def _quad(m: lm.Mesh, pts, mat, outward) -> None:
    """Single quad with the face normal forced along `outward`."""
    u = (pts[1][0] - pts[0][0], pts[1][1] - pts[0][1], pts[1][2] - pts[0][2])
    v = (pts[2][0] - pts[0][0], pts[2][1] - pts[0][1], pts[2][2] - pts[0][2])
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
         u[0] * v[1] - u[1] * v[0])
    face = (0, 1, 2, 3) if (n[0] * outward[0] + n[1] * outward[1] +
                            n[2] * outward[2]) > 0 else (3, 2, 1, 0)
    m.add(list(pts), [face], mat)


def _slope_normal(e0, e1, r0):
    u = (e1[0] - e0[0], e1[1] - e0[1], e1[2] - e0[2])
    v = (r0[0] - e0[0], r0[1] - e0[1], r0[2] - e0[2])
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
         u[0] * v[1] - u[1] * v[0])
    ln = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) or 1.0
    n = (n[0] / ln, n[1] / ln, n[2] / ln)
    return n if n[2] >= 0.0 else (-n[0], -n[1], -n[2])


def _diamond_slope(m: lm.Mesh, e0, e1, r0, r1, mats, lod: int,
                   *, du: float = 1.95, dv: float = 1.12,
                   margin: float = 0.28) -> None:
    """Glazed diamond checker laid diagonally over one roof slope.

    e0/e1 are the eave corners, r0/r1 the matching ridge corners.  The base
    terracotta roof is already built; each glazed diamond is a single quad
    lifted 0.045 m off it, so no two layers share a plane.
    """
    if lod >= 2:
        return
    width = math.dist(e0, e1)
    height = math.dist(e0, r0)
    if width < 1.2 or height < 0.9:
        return
    n = _slope_normal(e0, e1, r0)
    lift = 0.045 if lod == 0 else 0.035

    def at(cu, cv):
        p = _lerp(_lerp(e0, e1, cu / width), _lerp(r0, r1, cu / width),
                  cv / height)
        return (p[0] + n[0] * lift, p[1] + n[1] * lift, p[2] + n[2] * lift)

    lo_u, hi_u = margin + du / 2, width - margin - du / 2
    lo_v, hi_v = margin + dv / 2, height - margin - dv / 2
    if hi_u <= lo_u or hi_v <= lo_v:
        return
    reach = int((width + height) / min(du, dv)) + 4
    green, ochre = mats["tile_green"], mats["tile_gold"]
    for i in range(-reach, reach + 1):
        for j in range(-reach, reach + 1):
            cu = (i + j) * du / 2
            cv = (i - j) * dv / 2
            if not (lo_u <= cu <= hi_u and lo_v <= cv <= hi_v):
                continue
            pts = [at(cu + du / 2, cv), at(cu, cv + dv / 2),
                   at(cu - du / 2, cv), at(cu, cv - dv / 2)]
            _quad(m, pts, green if (i + j) % 2 else ochre, n)


def _hip_slope_quads(eave, top):
    """Yield (e0, e1, r0, r1) quads for a polygonal hip roof, skipping tris."""
    for k in range(len(eave)):
        a, b = eave[k], eave[(k + 1) % len(eave)]
        c, d = top[k % len(top)], top[(k + 1) % len(top)]
        if math.dist(a, b) < 0.2:
            continue
        if math.dist(c, d) < 0.2:
            # triangle facet: approximate a narrow quad along the ridge point
            c = d = ((c[0] + d[0]) * 0.5, (c[1] + d[1]) * 0.5, c[2])
        yield a, b, c, d


def _ridge_crest(m: lm.Mesh, a, b, mat, *, w: float = 0.34, h: float = 0.30) -> None:
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * w / 2, dx / ln * w / 2
    m.prism([(a[0] - nx, a[1] - ny, a[2]), (b[0] - nx, b[1] - ny, b[2]),
             (b[0] + nx, b[1] + ny, b[2]), (a[0] + nx, a[1] + ny, a[2])],
            [(a[0] - nx, a[1] - ny, a[2] + h), (b[0] - nx, b[1] - ny, b[2] + h),
             (b[0] + nx, b[1] + ny, b[2] + h), (a[0] + nx, a[1] + ny, a[2] + h)],
            mat)


def _crockets(m: lm.Mesh, cx: float, cy: float, z0: float, z1: float,
              r0: float, r1: float, mat, lod: int, *, levels: int = 6) -> None:
    """Small outward/upward stone hooks on the eight spire edges (LOD0)."""
    if lod != 0:
        return
    for k in range(8):
        a = math.radians(22.5 + k * 45.0)
        ca, sa = math.cos(a), math.sin(a)
        px, py = -sa, ca
        for i in range(levels):
            t = (i + 0.6) / (levels + 0.4)
            z = z0 + (z1 - z0) * t
            r = r0 + (r1 - r0) * t
            bx, by = cx + r * ca, cy + r * sa
            m.beam((bx, by, z - 0.16),
                   (bx + px * 0.30 + ca * 0.10, by + py * 0.30 + sa * 0.10, z + 0.34),
                   0.19, mat, sides=4, end_width=0.06)


def _finial(m: lm.Mesh, cx: float, cy: float, z0: float, apex: float,
            mat_stone, mat_gold) -> None:
    h = apex - z0
    m.prism(_oct_ring(cx, cy, 0.34, z0, 22.5),
            _oct_ring(cx, cy, 0.10, z0 + h * 0.45, 22.5), mat_stone)
    m.beam((cx, cy, z0 + h * 0.42), (cx, cy, apex), 0.09, mat_gold, sides=6)
    m.beam((cx - 0.30, cy, z0 + h * 0.72), (cx + 0.30, cy, z0 + h * 0.72),
           0.08, mat_gold, sides=4)


def _archivolts_x(m: lm.Mesh, x_face: float, y: float, z0: float,
                  w: float, h: float, stone, dark, lod: int, *, orders: int = 3,
                  splay: float = -1.0) -> None:
    """Nested pointed portal orders on a west-facing (-X) wall face."""
    hw, spring = w * 0.5, z0 + h - w * 0.62
    face = (0, 1, 2, 3, 4) if splay > 0 else (4, 3, 2, 1, 0)
    m.add([(x_face + splay * 0.02, y - hw, z0),
           (x_face + splay * 0.02, y + hw, z0),
           (x_face + splay * 0.02, y + hw, spring),
           (x_face + splay * 0.02, y, z0 + h),
           (x_face + splay * 0.02, y - hw, spring)], [face], dark)
    for k in range(orders):
        inset = 0.18 + k * 0.20
        xk = x_face + splay * (0.10 + k * 0.14)
        hwk = hw + inset
        zsk = z0 - inset * 0.2
        ztop = z0 + h + inset * 0.55
        m.beam((xk, y - hwk, zsk), (xk, y - hwk, spring + inset * 0.2),
               0.20, stone, sides=4)
        m.beam((xk, y + hwk, zsk), (xk, y + hwk, spring + inset * 0.2),
               0.20, stone, sides=4)
        steps = 5 if lod == 0 else 3
        prev = (xk, y - hwk, spring + inset * 0.2)
        for i in range(1, steps + 1):
            t = i / steps
            ang = math.pi * t
            px = y - hwk * math.cos(ang)
            pz = spring + inset * 0.2 + (ztop - spring - inset * 0.2) * math.sin(ang)
            nxt = (xk, px, pz)
            m.beam(prev, nxt, 0.20, stone, sides=4)
            prev = nxt
    if lod == 0:
        # jamb shafts with capitals either side of the outer order
        for sy in (-1.0, 1.0):
            m.beam((x_face + splay * 0.05, y + sy * (hw + 0.44), z0),
                   (x_face + splay * 0.05, y + sy * (hw + 0.44), spring + 0.25),
                   0.22, stone, sides=6)
            m.block(x_face + splay * 0.05, y + sy * (hw + 0.44), spring + 0.25,
                    0.34, 0.34, 0.26, stone)


def _wheel_x(m: lm.Mesh, x_face: float, y: float, z: float, r: float,
             stone, dark, lod: int, *, spokes: int = 12,
             splay: float = -1.0) -> None:
    """Wheel (rose) window with rim, hub and radial spokes on a -X wall."""
    segs = (24, 12, 8)[lod]
    ring = [(x_face + splay * 0.03, y + r * math.cos(math.tau * i / segs),
             z + r * math.sin(math.tau * i / segs)) for i in range(segs)]
    back = [(x_face + splay * 0.16, p[1], p[2]) for p in ring]
    m.prism(ring, back, stone)
    inner = [(x_face + splay * 0.05, y + (r - 0.22) * math.cos(math.tau * i / segs),
              z + (r - 0.22) * math.sin(math.tau * i / segs)) for i in range(segs)]
    m.add(inner, [tuple(reversed(range(segs))) if splay < 0 else tuple(range(segs))],
          dark)
    if lod < 2:
        for i in range(spokes):
            a = math.tau * i / spokes
            m.beam((x_face + splay * 0.08, y + 0.30 * math.cos(a),
                    z + 0.30 * math.sin(a)),
                   (x_face + splay * 0.08, y + (r - 0.30) * math.cos(a),
                    z + (r - 0.30) * math.sin(a)), 0.10, stone, sides=4)
        for rr, wdt in ((0.30, 0.11), (r * 0.62, 0.09)):
            seg = 10
            pts = [(x_face + splay * 0.08, y + rr * math.cos(math.tau * i / seg),
                    z + rr * math.sin(math.tau * i / seg)) for i in range(seg + 1)]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, wdt, stone, sides=4)


def _string_course(m: lm.Mesh, x0: float, x1: float, y: float, z: float,
                   mat, *, depth: float = 0.14, h: float = 0.18) -> None:
    m.block(0.5 * (x0 + x1), y, z, x1 - x0, depth, h, mat)


def _build_spire_tower(mesh: lm.Mesh, mats: dict, x0: float, x1: float,
                       y0: float, y1: float, apex_h: float, lod: int) -> None:
    red = mats["red"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    dark = mats["dark"]
    gold = mats["gold"]

    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    w, l = x1 - x0, y1 - y0
    belfry_z = 34.4
    stone_apex = apex_h - 0.6
    oct_top = stone_apex - 17.5

    # Retaining base + 3 square red sandstone tower stages
    mesh.block(cx, cy, BASE, w, l, -BASE, plinth)
    mesh.block(cx, cy, 0.0, w, l, belfry_z, red)

    # Two bold overhanging balustrade galleries (z=19.2 and z=34.2)
    for gz in (19.2, belfry_z - 0.2):
        mesh.block(cx, cy, gz, w + 0.75, l + 0.75, 1.0, trim)
        if lod == 0:
            # miniature balustrade posts along the gallery edge
            n = max(4, int(max(w, l) / 1.25))
            for i in range(n):
                t = (i + 0.5) / n
                for sx, sy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    px = cx + sx * (w * 0.5 + 0.28) if sx else cx + (t - 0.5) * w
                    py = cy + sy * (l * 0.5 + 0.28) if sy else cy + (t - 0.5) * l
                    mesh.block(px, py, gz + 1.0, 0.16, 0.16, 0.42, trim)

    # String courses and blind lancet bands on the lower stages
    if lod < 2:
        for gz in (7.4, 13.2, 25.8, 30.4):
            mesh.block(cx, cy, gz, w + 0.24, l + 0.24, 0.22, trim)
        for z_a, z_b in ((8.3, 12.0), (14.0, 18.4), (21.0, 26.5), (27.8, 33.4)):
            for dx in (-w * 0.5, w * 0.5):
                mesh.block(cx + dx, cy, z_a, 0.24, 1.6, z_b - z_a, dark)
                mesh.block(cx + dx * 1.01, cy, z_a - 0.22, 0.16, 2.1, 0.2, trim)
            for dy in (-l * 0.5, l * 0.5):
                mesh.block(cx, cy + dy, z_a, 1.6, 0.24, z_b - z_a, dark)
                mesh.block(cx, cy + dy * 1.01, z_a - 0.22, 2.1, 0.16, 0.2, trim)

    # Octagonal Gothic belfry lantern (34.4..oct_top) + 4 corner pinnacles
    r_oct = min(w, l) * 0.43
    mesh.prism(_oct_ring(cx, cy, r_oct, belfry_z + 0.8),
               _oct_ring(cx, cy, r_oct * 0.94, oct_top), red)
    mesh.prism(_oct_ring(cx, cy, r_oct * 1.04, oct_top),
               _oct_ring(cx, cy, r_oct * 1.04, oct_top + 0.8), trim)
    if lod < 2:
        for i in range(8):
            a = math.radians(i * 45.0 + 22.5)
            wx, wy = cx + r_oct * 0.92 * math.cos(a), cy + r_oct * 0.92 * math.sin(a)
            mesh.block(wx, wy, belfry_z + 2.0,
                       0.85 if abs(math.sin(a)) > 0.5 else 0.4,
                       0.85 if abs(math.cos(a)) > 0.5 else 0.4,
                       oct_top - belfry_z - 3.2, dark)
        # slender gallery parapet and eight crocketed corner pinnacles
        mesh.prism(_oct_ring(cx, cy, r_oct * 1.02, oct_top + 0.8),
                   _oct_ring(cx, cy, r_oct * 0.90, oct_top + 1.55), trim)
        for i in range(8):
            a = math.radians(i * 45.0)
            px = cx + r_oct * 0.93 * math.cos(a)
            py = cy + r_oct * 0.93 * math.sin(a)
            mesh.prism(_oct_ring(px, py, 0.34, oct_top + 1.0),
                       _oct_ring(px, py, 0.20, oct_top + 3.4), trim)
            if lod == 0:
                _crockets(mesh, px, py, oct_top + 1.2, oct_top + 3.2,
                          0.34, 0.20, trim, lod, levels=2)
        # gabled lucarnes on four cardinal faces of the lantern
        if lod == 0:
            for i in range(4):
                a = math.radians(i * 90.0)
                gx = cx + r_oct * 0.82 * math.cos(a)
                gy = cy + r_oct * 0.82 * math.sin(a)
                mesh.block(gx, gy, belfry_z + 6.2, 1.5, 1.5, 0.35, trim)
                mesh.prism([(gx - 1.0, gy - 1.0, belfry_z + 6.55),
                            (gx + 1.0, gy - 1.0, belfry_z + 6.55),
                            (gx + 1.0, gy + 1.0, belfry_z + 6.55),
                            (gx - 1.0, gy + 1.0, belfry_z + 6.55)],
                           [(gx - 1.0, gy - 1.0, belfry_z + 8.1),
                            (gx + 1.0, gy - 1.0, belfry_z + 8.1),
                            (gx + 1.0, gy + 1.0, belfry_z + 8.1),
                            (gx - 1.0, gy + 1.0, belfry_z + 8.1)], trim)

    # Slender octagonal perforated stone Gothic spire to the stone apex
    mesh.prism(_oct_ring(cx, cy, r_oct * 0.92, oct_top + 0.8),
               _oct_ring(cx, cy, 0.16, stone_apex), red)
    if lod < 2:
        _crockets(mesh, cx, cy, oct_top + 1.0, stone_apex - 0.3,
                  r_oct * 0.92, 0.18, trim, lod)
        # eight arris ribs reading through the openwork silhouette
        for k in range(8):
            a = math.radians(22.5 + k * 45.0)
            ca, sa = math.cos(a), math.sin(a)
            mesh.beam((cx + r_oct * 0.88 * ca, cy + r_oct * 0.88 * sa,
                       oct_top + 1.2),
                      (cx + 0.17 * ca, cy + 0.17 * sa, stone_apex - 0.2),
                      0.16, trim, sides=4)
    _finial(mesh, cx, cy, stone_apex - 0.1, apex_h, trim, gold)


def _patterned_pitched_roof(mesh: lm.Mesh, x0: float, x1: float, y0: float, y1: float,
                            z_eave: float, z_ridge: float, mats: dict, lod: int,
                            *, hip_east: float = 0.0) -> None:
    """Steep pitched roof: terracotta ground tiles + glazed diamond slopes."""
    yc = 0.5 * (y0 + y1)
    mesh.prism([(x0, y0, z_eave), (x1, y0, z_eave), (x1, y1, z_eave), (x0, y1, z_eave)],
               [(x0, yc - 0.2, z_ridge), (x1 - hip_east, yc - 0.2, z_ridge),
                (x1 - hip_east, yc + 0.2, z_ridge), (x0, yc + 0.2, z_ridge)],
               mats["tile_red"])
    _diamond_slope(mesh, (x0, y0, z_eave), (x1, y0, z_eave),
                   (x0, yc - 0.2, z_ridge), (x1 - hip_east, yc - 0.2, z_ridge),
                   mats, lod)
    _diamond_slope(mesh, (x0, y1, z_eave), (x1, y1, z_eave),
                   (x0, yc + 0.2, z_ridge), (x1 - hip_east, yc + 0.2, z_ridge),
                   mats, lod)
    _ridge_crest(mesh, (x0, yc, z_ridge + 0.03),
                 (x1 - hip_east, yc, z_ridge + 0.03), mats["trim"])


def _cloister_wing_detail(m: lm.Mesh, mats: dict, lod: int) -> None:
    """Arcading and masonry relief on the existing SE cloister range.

    The range is already part of the south-transept mass (x 2.6..15.5,
    y -21.9..-4.5); this only cuts/recesses detail into its faces so the
    pinned footprint is unchanged.
    """
    red, trim, dark = mats["red"], mats["trim"], mats["dark"]
    x0, x1, y_s = 2.6, 15.5, -21.9
    # stone plinth and coping on the cloister face
    m.block(0.5 * (x0 + x1), y_s - 0.04, 0.0, x1 - x0, 0.22, 0.55, trim)
    m.block(0.5 * (x0 + x1), y_s - 0.03, 5.55, x1 - x0, 0.20, 0.22, trim)
    if lod >= 2:
        return
    # five blind pointed arches with a dark garth recess
    n = 5 if lod == 0 else 3
    bay = (x1 - x0) / n
    for i in range(n):
        cx = x0 + (i + 0.5) * bay
        w, z0, h = min(1.75, bay * 0.60), 1.0, 3.9
        r = w * 0.5
        m.block(cx, y_s + 0.02, z0, w, 0.20, h - r * 1.4, dark)
        steps = 4 if lod == 0 else 3
        pts = [(cx + r * math.cos(math.pi * 0.5 * j / steps),
                y_s + 0.02, z0 + h - r * 1.4 +
                r * 1.4 * math.sin(math.pi * 0.5 * j / steps))
               for j in range(steps + 1)]
        mirror = [(2 * cx - p[0], p[1], p[2]) for p in reversed(pts[:-1])]
        for p, q in zip(pts + mirror, (pts + mirror)[1:]):
            m.beam(p, q, 0.17, trim, sides=4)
        if i < n - 1:
            m.block(x0 + (i + 1) * bay, y_s + 0.04, 0.0, 0.34, 0.26, 5.2, trim)
    if lod == 0:
        # narrow garth-side lancets on the west return
        for j, z0 in enumerate((1.2, 4.0)):
            m.block(x0 + 0.02, -19.4 + j * 3.4, z0, 0.16, 1.1, 2.1, dark)
            m.block(x0 + 0.10, -19.4 + j * 3.4, z0 + 2.1, 0.18, 1.4, 0.18, trim)


def _south_choir_bay(m: lm.Mesh, mats: dict, lod: int) -> None:
    """Low bay between the south transept and the choir (ring sliver)."""
    red, trim, copper = mats["red"], mats["trim"], mats["copper"]
    x0, x1, y0, y1 = 15.6, 20.4, -11.55, -4.6
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), BASE, x1 - x0, y1 - y0,
            12.6 - BASE, red)
    m.prism([(x0, y0, 12.6), (x1, y0, 12.6), (x1, y1, 17.4), (x0, y1, 17.4)],
            [(x0, y1, 17.4), (x1, y1, 17.4), (x1, y1, 17.6), (x0, y1, 17.6)],
            copper)
    if lod < 2:
        for bx in (16.4, 18.4):
            m.block(bx, y0 - 0.12, 0.0, 0.45, 0.35, 11.2, trim)
            m.block(bx, y0 - 0.08, 11.2, 0.40, 0.30, 1.2, trim)
        m.block(18.0, y0 - 0.02, 0.0, 3.6, 0.18, 0.45, trim)


def _pfalz_terrace(m: lm.Mesh, mats: dict, lod: int) -> None:
    """Pfalz terrace courses and blind arcade on the choir's retaining wall."""
    plinth, trim, dark = mats["plinth"], mats["trim"], mats["dark"]
    choir = [(20.5, -12.0), (27.4, -10.1), (32.5, -4.4), (33.4, -3.2),
             (33.5, 6.0), (32.5, 6.8), (27.4, 12.3), (20.5, 14.3)]
    cx = sum(x for x, _ in choir) / len(choir)
    cy = sum(y for _, y in choir) / len(choir)

    def ring(scale):
        return [(cx + (x - cx) * scale, cy + (y - cy) * scale) for x, y in choir]

    # battered courses read as stepped masonry without widening the plan
    for z0, z1, s in ((0.0, 0.55, 1.0), (0.55, 1.05, 0.995), (1.05, 1.5, 0.99)):
        r = ring(s)
        m.prism([(x, y, z0) for x, y in r], [(x, y, z1) for x, y in r], plinth)
    m.prism([(x, y, 1.5) for x, y in ring(0.985)],
            [(x, y, 1.72) for x, y in ring(0.985)], trim)
    if lod >= 2:
        return
    # blind arches cut into the east and south faces (inside the wall plane)
    for yy, zz, hh in ((-6.0, 0.45, 1.1), (-1.0, 0.45, 1.2), (4.0, 0.45, 1.1)):
        m.block(33.62, yy, zz, 0.10, 2.2, hh, dark)
    for xx in (23.0, 27.0, 31.0):
        m.block(xx, -11.15, 0.45, 2.2, 0.10, 1.1, dark)
    for i in range(4):
        m.block(29.2 + i * 3.3, -11.05, 0.30, 0.32, 0.22, 1.9, trim)


def build(mesh: lm.Mesh, lod: int) -> None:
    mats = {
        "red": lm.material("VosgesRedSandstone", (0.41, 0.24, 0.19), 0.88),
        "trim": lm.material("SandstoneTrimLight", (0.48, 0.29, 0.23), 0.85),
        "plinth": lm.material("PfalzBaseStone", (0.29, 0.18, 0.15), 0.92),
        "tile_red": lm.material("GlazedTileRed", (0.31, 0.14, 0.10), 0.72),
        "tile_green": lm.material("GlazedTileGreen", (0.14, 0.29, 0.17), 0.65),
        "tile_gold": lm.material("GlazedTileOchre", (0.45, 0.35, 0.15), 0.65),
        "copper": lm.material("AisleCopperGreen", (0.15, 0.31, 0.24), 0.60, metallic=0.15),
        "dark": lm.material("GothicLancetDark", (0.045, 0.045, 0.05), 0.95),
        "gold": lm.material("GildedFinial", (0.64, 0.50, 0.16), 0.34, metallic=0.80),
    }

    # 1. Twin Unequal West Spires (way/407464919 Georgsturm N, way/407464920 Martinsturm S)
    _build_spire_tower(mesh, mats, -35.87, -28.62, 7.12, 14.32, 64.2, lod)   # Georgsturm N
    _build_spire_tower(mesh, mats, -35.98, -29.02, -11.64, -4.19, 62.7, lod)  # Martinsturm S

    # 2. Central Basilica Nave & West Portal Bay (X=[-35.95..+21.0], Y=[-4.5..+7.3])
    mesh.block(-32.45, 1.4, BASE, 7.1, 11.4, -BASE + 22.8, mats["red"])
    mesh.block(-3.9, 1.4, BASE, 50.0, 12.2, -BASE + 22.8, mats["red"])
    mesh.block(-3.9, 1.4, 22.4, 50.4, 12.6, 0.7, mats["trim"])
    _patterned_pitched_roof(mesh, -35.6, 21.1, -4.8, 7.6, 23.0, 32.2, mats, lod)

    # 3. Inner & Outer North Aisles (X=[-35.8..+21.0], Y=[+7.2..+20.3])
    mesh.block(-7.4, 13.8, BASE, 56.8, 13.1, -BASE + 12.8, mats["red"])
    # Copper lean-to aisle roof (Y=20.4 eave 12.8 -> Y=7.2 inner 18.2)
    mesh.prism([(-35.9, 20.4, 12.8), (21.1, 20.4, 12.8), (21.1, 7.2, 18.2), (-35.9, 7.2, 18.2)],
               [(-35.9, 7.2, 18.2), (21.1, 7.2, 18.2), (21.1, 7.2, 18.4), (-35.9, 7.2, 18.4)],
               mats["copper"])

    # 4. Inner & Outer South Aisles (X=[-35.8..+15.6], Y=[-17.2..-4.5])
    mesh.block(-10.1, -10.85, BASE, 51.4, 12.7, -BASE + 12.8, mats["red"])
    mesh.prism([(-35.9, -17.3, 12.8), (15.7, -17.3, 12.8), (15.7, -4.5, 18.2), (-35.9, -4.5, 18.2)],
               [(-35.9, -4.5, 18.2), (15.7, -4.5, 18.2), (15.7, -4.5, 18.4), (-35.9, -4.5, 18.4)],
               mats["copper"])

    # 5. North & South Transepts + Cloister Wing Projection
    # North transept (X=[+2.5..+16.5], Y=[+7.2..+20.3]) + gable
    mesh.block(9.5, 13.8, BASE, 13.8, 12.6, -BASE + 22.4, mats["red"])
    _patterned_pitched_roof(mesh, 2.5, 16.5, 7.2, 20.0, 22.4, 30.8, mats, lod)
    # South transept & cloister wing (X=[+2.6..+15.5], Y=[-21.9..-4.5])
    mesh.block(9.05, -13.2, BASE, 12.9, 17.4, -BASE + 22.4, mats["red"])
    mesh.prism([(2.6, -21.9, 22.4), (15.5, -21.9, 22.4), (15.5, -4.5, 22.4), (2.6, -4.5, 22.4)],
               [(8.8, -21.5, 30.8), (9.3, -21.5, 30.8), (9.3, -4.5, 30.8), (8.8, -4.5, 30.8)],
               mats["tile_red"])
    if lod < 2:
        # glazed chevron on the two long south-transept slopes
        _diamond_slope(mesh, (2.6, -21.9, 22.4), (2.6, -4.5, 22.4),
                       (8.8, -21.5, 30.8), (8.8, -4.5, 30.8), mats, lod)
        _diamond_slope(mesh, (15.5, -21.9, 22.4), (15.5, -4.5, 22.4),
                       (9.3, -21.5, 30.8), (9.3, -4.5, 30.8), mats, lod)
        _ridge_crest(mesh, (9.05, -21.5, 30.83), (9.05, -4.5, 30.83), mats["trim"])

    # 5b. South choir bay filling the ring sliver east of the south transept
    _south_choir_bay(mesh, mats, lod)

    # 6. Polygonal 5/8 East Choir & Ambulatory over Pfalz Terrace (X=[+20.5..+33.5])
    choir_pts = [(20.5, -12.0), (27.4, -10.1), (32.5, -4.4), (33.4, -3.2),
                 (33.5, 6.0), (32.5, 6.8), (27.4, 12.3), (20.5, 14.3)]
    mesh.prism([(x, y, BASE) for x, y in choir_pts], [(x, y, 0.0) for x, y in choir_pts], mats["plinth"])
    mesh.prism([(x, y, 0.0) for x, y in choir_pts], [(x, y, 22.4) for x, y in choir_pts], mats["red"])
    # Hipped/conical patterned choir roof (22.4 -> 31.8)
    c_top = [(21.0, -0.2, 31.8), (24.5, -0.2, 31.8), (27.2, -0.2, 31.8), (27.8, 0.0, 31.8),
             (27.8, 2.2, 31.8), (27.2, 2.4, 31.8), (24.5, 2.4, 31.8), (21.0, 2.4, 31.8)]
    mesh.prism([(x, y, 22.4) for x, y in choir_pts], c_top, mats["tile_red"])
    if lod < 2:
        for e0, e1, r0, r1 in _hip_slope_quads(
                [(x, y, 22.4) for x, y in choir_pts], c_top):
            _diamond_slope(mesh, e0, e1, r0, r1, mats, lod, du=1.6, dv=1.0)
    # Slender east choir ridge fleche (ref3_wehrli_pd, ~42.5 m)
    mesh.prism(_oct_ring(25.0, 1.1, 1.3, 30.5), _oct_ring(25.0, 1.1, 1.15, 34.5), mats["trim"])
    mesh.prism(_oct_ring(25.0, 1.1, 1.25, 34.5), _oct_ring(25.0, 1.1, 0.12, 42.5), mats["copper"])
    if lod == 0:
        _crockets(mesh, 25.0, 1.1, 34.7, 41.9, 1.2, 0.18, mats["copper"], lod, levels=4)
        mesh.beam((25.0, 1.1, 42.4), (25.0, 1.1, 42.9), 0.10, mats["gold"], sides=6)

    # Pfalz terrace masonry
    _pfalz_terrace(mesh, mats, lod)

    # Radiating east buttress piers & flying buttresses along N/S walls
    if lod <= 1:
        # Two radiating NE & SE polygonal choir buttress spurs connected cleanly into apse
        mesh.block(33.8, 6.9, BASE, 6.2, 1.2, -BASE + 19.5, mats["trim"])
        mesh.block(33.8, -4.3, BASE, 6.2, 1.2, -BASE + 19.5, mats["trim"])
        # Side chapel buttress piers along N (Y=20.6) & S (Y=-17.6)
        for bx in (-27.8, -22.0, -16.3, -12.0, -6.3, -2.0):
            mesh.block(bx, 20.7, BASE, 0.9, 1.2, -BASE + 14.5, mats["trim"])
            mesh.block(bx, -17.7, BASE, 0.9, 1.2, -BASE + 14.5, mats["trim"])
            if lod == 0:
                # stepped weathering and crocketed pinnacle on every pier
                mesh.block(bx, 20.6, 14.5, 0.86, 1.06, 0.55, mats["trim"])
                mesh.block(bx, -17.6, 14.5, 0.86, 1.06, 0.55, mats["trim"])
                mesh.prism(_oct_ring(bx, 20.6, 0.34, 15.05),
                           _oct_ring(bx, 20.6, 0.10, 17.4), mats["trim"])
                mesh.prism(_oct_ring(bx, -17.6, 0.34, 15.05),
                           _oct_ring(bx, -17.6, 0.10, 17.4), mats["trim"])
                _crockets(mesh, bx, 20.6, 15.2, 17.2, 0.30, 0.12, mats["trim"], lod, levels=2)
                _crockets(mesh, bx, -17.6, 15.2, 17.2, 0.30, 0.12, mats["trim"], lod, levels=2)
                # flyer back to the clerestory
                mesh.beam((bx, 19.9, 13.6), (bx, 7.8, 19.4), 0.55, mats["trim"], sides=4)
                mesh.beam((bx, 19.9, 11.4), (bx, 7.8, 16.2), 0.34, mats["trim"], sides=4)
        # Clerestory & aisle lancets + west rose/portal
        for wx in (-24.5, -19.0, -13.5, -8.0, -2.5, 3.0):
            mesh.block(wx, 7.6, 19.2, 1.2, 0.3, 2.6, mats["dark"])
            mesh.block(wx, -4.6, 19.2, 1.2, 0.3, 2.6, mats["dark"])
            if lod == 0:
                mesh.block(wx, 7.68, 21.8, 1.5, 0.34, 0.22, mats["trim"])
                mesh.block(wx, -4.68, 21.8, 1.5, 0.34, 0.22, mats["trim"])
        for wx in (-25.0, -19.2, -14.2, -9.2, -4.2):
            mesh.block(wx, 20.4, 4.2, 1.4, 0.3, 5.8, mats["dark"])
            mesh.block(wx, -17.3, 4.2, 1.4, 0.3, 5.8, mats["dark"])
            if lod == 0:
                # pointed stone window heads
                for yy in (20.35, -17.35):
                    mesh.block(wx, yy, 10.0, 1.7, 0.32, 0.25, mats["trim"])
                    mesh.beam((wx - 0.75, yy, 9.9), (wx, yy, 10.9), 0.20, mats["trim"], sides=4)
                    mesh.beam((wx + 0.75, yy, 9.9), (wx, yy, 10.9), 0.20, mats["trim"], sides=4)
        # West main portal & central rose window (X=-35.9)
        _archivolts_x(mesh, -35.95, 1.4, 0.4, 3.8, 7.4,
                      mats["trim"], mats["dark"], lod, orders=3)
        _wheel_x(mesh, -35.98, 1.4, 16.9, 2.35, mats["trim"], mats["dark"], lod,
                 spokes=12)
        # East apse lancets
        mesh.block(33.5, 1.4, 8.5, 0.35, 2.0, 10.5, mats["dark"])
        if lod == 0:
            mesh.block(33.55, 1.4, 8.3, 0.30, 2.5, 0.25, mats["trim"])

    # Existing SE cloister range relief (no footprint change)
    _cloister_wing_detail(mesh, mats, lod)


if __name__ == "__main__":
    lm.export("basel-munster", SIZE, build, grade=GRADE)
