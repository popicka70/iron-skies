"""Fraumuenster, Zurich — mid-1944 intact exterior.

Author: Iron Skies contributors
Anchor: OSM way/89967877 (Fraumuenster, OBB 62.308 x 31.297 m, heading 87 deg,
        OBB frame).
Derived from pinned OSM way/89967877 + building:part way/1181160880:
  - Gothic three-aisled basilica nave (X=[-30.5..+0.6]) with stepped aisle
    buttresses, clerestory lancets, and pitched dark slate roof.
  - North & South Transepts (X=[+0.6..+19.4], Y=[-15.5..+14.3]) with tall
    traceried transept windows.
  - Flat-ended Romanesque East Choir (X=[+19.3..+30.3]) with three tall
    round-arched east lancet windows and hipped roof overlooking the Limmat.
  - Square North Choir/Transept Tower (way/1181160880, X=[12.16..19.38],
    Y=[6.94..14.42]): 39.5 m Molasse sandstone shaft, four steep clock gables
    with 1732 dark/gold clock faces, octagonal transition collar, four dormer
    lucarnes, and slender 85.0 m green copper spire.
Intact neutral mid-1944 state: plain architectural exterior, no banners.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_mesh as lm  # noqa: E402

SIZE = (62.308, 31.297)
GRADE = (0.0, -10.0)
BASE = -9.0


def _face_basis(axis: str, sign: int):
    if axis == "x":
        return ((sign, 0.0, 0.0), (0.0, sign, 0.0), (0.0, 0.0, 1.0))
    return ((0.0, sign, 0.0), (-sign, 0.0, 0.0), (0.0, 0.0, 1.0))


def _plane(m: lm.Mesh, origin, u, v, points, mat) -> None:
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
         u[0] * v[1] - u[1] * v[0])
    verts = [(origin[0] + a * u[0] + b * v[0],
              origin[1] + a * u[1] + b * v[1],
              origin[2] + a * u[2] + b * v[2]) for a, b in points]
    for i in range(len(verts) - 2):
        p0, p1, p2 = verts[i], verts[i + 1], verts[i + 2]
        cx = ((p1[1] - p0[1]) * (p2[2] - p0[2]) -
              (p1[2] - p0[2]) * (p2[1] - p0[1]))
        cy = ((p1[2] - p0[2]) * (p2[0] - p0[0]) -
              (p1[0] - p0[0]) * (p2[2] - p0[2]))
        cz = ((p1[0] - p0[0]) * (p2[1] - p0[1]) -
              (p1[1] - p0[1]) * (p2[0] - p0[0]))
        if cx * n[0] + cy * n[1] + cz * n[2] > 1e-12:
            break
    else:
        raise ValueError("inward winding on a wall plane")
    m.add(verts, [tuple(range(len(verts)))], mat)


def _round_points(z0: float, width: float, height: float, segs: int):
    r = 0.5 * width
    h = height - r
    pts = [(-r, z0), (r, z0), (r, z0 + h)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((r * math.cos(a), z0 + h + r * math.sin(a)))
    pts += [(-r, z0 + h), (-r, z0)]
    return pts


def _pointed_points(z0: float, width: float, height: float, segs: int = 4):
    r = 0.5 * width
    h = height - 1.732 * r
    if h < 0.25:
        h = 0.25
    pts = [(-r, z0), (r, z0), (r, z0 + h)]
    for i in range(1, segs + 1):
        a = (math.pi / 3.0) * i / segs
        pts.append((-r + width * math.cos(a), z0 + h + width * math.sin(a)))
    for i in range(1, segs + 1):
        a = 2.0 * math.pi / 3.0 + (math.pi / 3.0) * i / segs
        pts.append((r + width * math.cos(a), z0 + h + width * math.sin(a)))
    pts += [(-r, z0 + h), (-r, z0)]
    return pts


def _panel(m: lm.Mesh, axis: str, sign: int, face: float, cu: float,
           z0: float, width: float, height: float, mat, *,
           depth: float = 0.02, pointed: bool = False, segs: int = 6) -> None:
    n, u, v = _face_basis(axis, sign)
    origin = ((face + sign * depth, cu, 0.0) if axis == "x"
              else (cu, face + sign * depth, 0.0))
    pts = (_pointed_points(z0, width, height, max(3, segs - 2)) if pointed
           else _round_points(z0, width, height, segs))
    _plane(m, origin, u, v, pts, mat)


def _ring(m: lm.Mesh, axis: str, sign: int, face: float, cu: float,
          z0: float, width: float, height: float, thickness: float, mat, *,
          depth: float = 0.04, pointed: bool = False, segs: int = 6) -> None:
    n, u, v = _face_basis(axis, sign)
    if pointed:
        outer = _pointed_points(z0 - thickness, width + 2 * thickness,
                                height + thickness, max(3, segs - 2))
        inner = _pointed_points(z0, width, height, max(3, segs - 2))
    else:
        outer = _round_points(z0 - thickness, width + 2 * thickness,
                              height + thickness, segs)
        inner = _round_points(z0, width, height, segs)
    origin = ((face + sign * depth, cu, 0.0) if axis == "x"
              else (cu, face + sign * depth, 0.0))
    count = len(outer)
    verts = []
    for a, b in outer:
        verts.append((origin[0] + a * u[0] + b * v[0],
                      origin[1] + a * u[1] + b * v[1],
                      origin[2] + a * u[2] + b * v[2]))
    for a, b in inner:
        verts.append((origin[0] + a * u[0] + b * v[0],
                      origin[1] + a * u[1] + b * v[1],
                      origin[2] + a * u[2] + b * v[2]))
    start = len(m.verts)
    m.verts.extend(verts)
    slot = m.materials.setdefault(mat, len(m.materials))
    for i in range(count):
        j = (i + 1) % count
        quad = (i, j, count + j, count + i)
        p0, p1, p2 = verts[quad[0]], verts[quad[1]], verts[quad[2]]
        cx = ((p1[1] - p0[1]) * (p2[2] - p0[2]) -
              (p1[2] - p0[2]) * (p2[1] - p0[1]))
        cy = ((p1[2] - p0[2]) * (p2[0] - p0[0]) -
              (p1[0] - p0[0]) * (p2[2] - p0[2]))
        cz = ((p1[0] - p0[0]) * (p2[1] - p0[1]) -
              (p1[1] - p0[1]) * (p2[0] - p0[0]))
        if cx * n[0] + cy * n[1] + cz * n[2] < 0:
            quad = (j, i, count + i, count + j)
        m.faces.append(tuple(start + k for k in quad))
        m.slots.append(slot)


def _face_box(m: lm.Mesh, axis: str, sign: int, face: float, inner: float,
              u0: float, u1: float, z0: float, z1: float, mat) -> None:
    if axis == "x":
        m.block(0.5 * (face + inner), 0.5 * (u0 + u1), z0,
                abs(inner - face), u1 - u0, z1 - z0, mat)
    else:
        m.block(0.5 * (u0 + u1), 0.5 * (face + inner), z0,
                u1 - u0, abs(inner - face), z1 - z0, mat)


def _window(m: lm.Mesh, axis: str, sign: int, face: float, cu: float,
            z0: float, width: float, height: float, mats, *,
            pointed: bool = True, mullions: int = 2, transom: bool = False,
            louvres: bool = False, segs: int = 6) -> None:
    stone, dark = mats["trim"], mats["dark"]
    _panel(m, axis, sign, face, cu, z0, width, height, dark,
           depth=0.015, pointed=pointed, segs=segs)
    _ring(m, axis, sign, face, cu, z0, width, height, 0.13, stone,
          depth=0.035, pointed=pointed, segs=segs)
    _face_box(m, axis, sign, face, face + sign * 0.07, cu - width * 0.62,
              cu + width * 0.62, z0 - 0.14, z0, stone)
    # Mullions and optional transom.
    if mullions > 0:
        r = 0.5 * width
        for i in range(1, mullions + 1):
            mu = cu - r + width * i / (mullions + 1)
            _face_box(m, axis, sign, face, face + sign * 0.10, mu - 0.055,
                      mu + 0.055, z0, z0 + height * 0.72, stone)
    if transom:
        _face_box(m, axis, sign, face, face + sign * 0.10,
                  cu - width * 0.46, cu + width * 0.46,
                  z0 + height * 0.48, z0 + height * 0.48 + 0.10, stone)
    if louvres:
        for i in range(6):
            z = z0 + (height * 0.68) * (i + 0.5) / 6.0
            _face_box(m, axis, sign, face, face + sign * 0.10,
                      cu - width * 0.38, cu + width * 0.38, z - 0.035,
                      z + 0.035, stone)


def _gable(m: lm.Mesh, x0: float, x1: float, y0: float, y1: float,
           z0: float, z1: float, mat) -> None:
    ym = 0.5 * (y0 + y1)
    lower = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    upper = [(x0, ym - 0.03, z1), (x1, ym - 0.03, z1),
             (x1, ym + 0.03, z1), (x0, ym + 0.03, z1)]
    m.prism(lower, upper, mat)


def _tri(m: lm.Mesh, a, b, c, normal, mat) -> None:
    start = len(m.verts)
    m.verts.extend([a, b, c])
    p0, p1, p2 = a, b, c
    cx = ((p1[1] - p0[1]) * (p2[2] - p0[2]) -
          (p1[2] - p0[2]) * (p2[1] - p0[1]))
    cy = ((p1[2] - p0[2]) * (p2[0] - p0[0]) -
          (p1[0] - p0[0]) * (p2[2] - p0[2]))
    cz = ((p1[0] - p0[0]) * (p2[1] - p0[1]) -
          (p1[1] - p0[1]) * (p2[0] - p0[0]))
    if cx * normal[0] + cy * normal[1] + cz * normal[2] < 0:
        m.add_faces(start, [(0, 2, 1)], mat)
    else:
        m.add_faces(start, [(0, 1, 2)], mat)


def _pyramid(m: lm.Mesh, cx: float, cy: float, hw: float, z0: float,
             z1: float, mat) -> None:
    """Sloped pyramid behind the four vertical clock gables."""
    apex = (cx, cy, z1)
    _tri(m, (cx + hw, cy + hw, z0), (cx - hw, cy + hw, z0), apex,
         (0, 1, 0), mat)
    _tri(m, (cx - hw, cy - hw, z0), (cx + hw, cy - hw, z0), apex,
         (0, -1, 0), mat)
    _tri(m, (cx + hw, cy - hw, z0), (cx + hw, cy + hw, z0), apex,
         (1, 0, 0), mat)
    _tri(m, (cx - hw, cy + hw, z0), (cx - hw, cy - hw, z0), apex,
         (-1, 0, 0), mat)


def _oct_ring(cx: float, cy: float, r: float, z: float,
              rot_deg: float = 22.5) -> list[tuple[float, float, float]]:
    return [(cx + r * math.cos(math.radians(rot_deg + i * 45.0)),
             cy + r * math.sin(math.radians(rot_deg + i * 45.0)), z)
            for i in range(8)]


def _pinnacle(m: lm.Mesh, cx: float, cy: float, z0: float, z1: float,
              r: float, mat, tip_mat) -> None:
    levels = [(z0, r), (z0 + 0.55 * (z1 - z0), 0.62 * r),
              (z1 - 0.35, 0.16), (z1, 0.04)]
    rings = [[(cx + rr * math.cos(math.tau * i / 8),
               cy + rr * math.sin(math.tau * i / 8), z)
              for i in range(8)] for z, rr in levels]
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings) - 1):
        for i in range(8):
            j = (i + 1) % 8
            faces.append((k * 8 + i, k * 8 + j, (k + 1) * 8 + j,
                          (k + 1) * 8 + i))
    faces.append(tuple(reversed(range(8))))
    top = (len(rings) - 1) * 8
    faces.append(tuple(top + i for i in range(8)))
    m.add_faces(start, faces, mat, smooth=False)
    m.block(cx, cy, z1, 0.25, 0.25, 0.30, tip_mat)


def _clock_disc(m: lm.Mesh, cx: float, cy: float, r: float, zc: float,
                axis: str, sign: float, mat_face, mat_rim, mat_hand,
                segs: int = 16) -> None:
    pts_rim, pts_in = [], []
    for i in range(segs):
        a = math.tau * i / segs
        ca, sa = math.cos(a), math.sin(a)
        if axis == "x":
            pts_rim.append((cx + sign * 0.16, cy + r * ca, zc + r * sa))
            pts_in.append((cx + sign * 0.24, cy + r * 0.84 * ca,
                           zc + r * 0.84 * sa))
        else:
            pts_rim.append((cx + r * ca, cy + sign * 0.16, zc + r * sa))
            pts_in.append((cx + r * 0.84 * ca, cy + sign * 0.24,
                           zc + r * 0.84 * sa))
    flip = (sign < 0) ^ (axis == "y")
    order = tuple(reversed(range(segs))) if flip else tuple(range(segs))
    s = len(m.verts)
    m.verts.extend(pts_rim)
    m.add_faces(s, [order], mat_rim)
    s2 = len(m.verts)
    m.verts.extend(pts_in)
    m.add_faces(s2, [order], mat_face)
    # Twelve gold ticks and two hands, laid out in the face plane.
    cu = cy if axis == "x" else cx

    def point(u, v, out):
        return ((cx + sign * out, u, v) if axis == "x"
                else (u, cy + sign * out, v))

    for i in range(12):
        a = math.tau * i / 12.0
        p0 = point(cu + r * 0.72 * math.cos(a),
                   zc + r * 0.72 * math.sin(a), 0.27)
        p1 = point(cu + r * 0.92 * math.cos(a),
                   zc + r * 0.92 * math.sin(a), 0.27)
        m.beam(p0, p1, 0.06, mat_hand, depth=0.05, sides=4)
    for a, length in ((math.radians(58), 0.62), (math.radians(-28), 0.80)):
        p0 = point(cu, zc, 0.28)
        p1 = point(cu + r * length * math.cos(a),
                   zc + r * length * math.sin(a), 0.28)
        m.beam(p0, p1, 0.09, mat_hand, depth=0.06, sides=4)


def _tower(m: lm.Mesh, tcx: float, tcy: float, tw: float, tl: float,
           hw: float, lod: int, mats: dict) -> None:
    stone, trim, copper, gold, dark = (mats["stone"], mats["trim"],
                                       mats["copper"], mats["gold"],
                                       mats["dark"])
    m.block(tcx, tcy, BASE, tw, tl, -BASE + 39.5, stone)
    for sz in (14.0, 22.0, 29.8, 39.2):
        m.block(tcx, tcy, sz, tw + 0.42, tl + 0.42, 0.55, trim)
    # Corner pilasters/quoins.
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            m.block(tcx + sx * (tw * 0.5 - 0.25),
                    tcy + sy * (tl * 0.5 - 0.25), BASE, 0.55, 0.55,
                    -BASE + 39.4, trim)
    if lod <= 1:
        # Tall traceried belfry windows with louvres on all four faces.
        _window(m, "x", -1, tcx - tw * 0.5, tcy, 23.5, 2.6, 14.6, mats,
                pointed=True, mullions=1, louvres=True, segs=7)
        _window(m, "x", 1, tcx + tw * 0.5, tcy, 23.5, 2.6, 14.6, mats,
                pointed=True, mullions=1, louvres=True, segs=7)
        _window(m, "y", -1, tcy - tl * 0.5, tcx, 23.5, 2.6, 14.6, mats,
                pointed=True, mullions=1, louvres=True, segs=7)
        _window(m, "y", 1, tcy + tl * 0.5, tcx, 23.5, 2.6, 14.6, mats,
                pointed=True, mullions=1, louvres=True, segs=7)
        # Ground-floor tower portals (west and south faces).
        _panel(m, "x", -1, tcx - tw * 0.5, tcy, 0.0, 1.7, 4.2, dark,
               depth=0.02, pointed=True, segs=6)
        _ring(m, "x", -1, tcx - tw * 0.5, tcy, 0.0, 1.7, 4.2, 0.16, trim,
              depth=0.045, pointed=True, segs=6)
        _panel(m, "y", -1, tcy - tl * 0.5, tcx, 0.0, 1.6, 4.0, dark,
               depth=0.02, pointed=True, segs=6)
        _ring(m, "y", -1, tcy - tl * 0.5, tcx, 0.0, 1.6, 4.0, 0.16, trim,
              depth=0.045, pointed=True, segs=6)

    # Four steep clock gables (z=39.5..47.2), each with a gold finial.
    for axis, sign in (("x", -1.0), ("x", 1.0), ("y", -1.0), ("y", 1.0)):
        if axis == "x":
            fx = tcx + sign * hw
            _plane(m, (fx, tcy, 0.0), (0.0, sign, 0.0), (0.0, 0.0, 1.0),
                   [(-hw, 39.5), (hw, 39.5), (0.0, 47.2)], stone)
            _face_box(m, axis, sign, fx, fx + sign * 0.10,
                      tcy - hw, tcy + hw, 39.5, 40.3, trim)
            _face_box(m, axis, sign, fx, fx + sign * 0.12,
                      tcy - 0.10, tcy + 0.10, 46.0, 47.4, trim)
            _clock_disc(m, fx, tcy, 1.95, 42.4, axis, sign, dark, gold,
                        gold, 16 if lod == 0 else 10)
        else:
            fy = tcy + sign * hw
            _plane(m, (tcx, fy, 0.0), (sign, 0.0, 0.0), (0.0, 0.0, 1.0),
                   [(-hw, 39.5), (hw, 39.5), (0.0, 47.2)], stone)
            _face_box(m, axis, sign, fy, fy + sign * 0.10,
                      tcx - hw, tcx + hw, 39.5, 40.3, trim)
            _face_box(m, axis, sign, fy, fy + sign * 0.12,
                      tcx - 0.10, tcx + 0.10, 46.0, 47.4, trim)
            _clock_disc(m, tcx, fy, 1.95, 42.4, axis, sign, dark, gold,
                        gold, 16 if lod == 0 else 10)
        # Gold ball on each gable apex.
        m.block((tcx if axis == "y" else tcx + sign * hw),
                (tcy + sign * hw if axis == "y" else tcy), 47.2,
                0.30, 0.30, 0.34, gold)

    _pyramid(m, tcx, tcy, hw, 39.5, 47.2, stone)

    # Corner pinnacles at the gable valleys.
    if lod == 0:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                px, py = tcx + sx * (hw - 0.35), tcy + sy * (hw - 0.35)
                _pinnacle(m, px, py, 40.2, 45.8, 0.45, trim, gold)

    # Octagonal transition collar from the square tower to the spire.
    collar_low = [(3.55, 1.15), (1.15, 3.55), (-1.15, 3.55), (-3.55, 1.15),
                  (-3.55, -1.15), (-1.15, -3.55), (1.15, -3.55),
                  (3.55, -1.15)]
    lower = [(tcx + x, tcy + y, 39.5) for x, y in collar_low]
    upper = _oct_ring(tcx, tcy, 3.45, 42.2)
    m.prism(lower, upper, copper)
    m.prism(_oct_ring(tcx, tcy, 3.55, 42.0),
            _oct_ring(tcx, tcy, 3.35, 42.8), copper)

    # Four dormer lucarnes on the cardinal faces of the spire.
    if lod <= 1:
        for ax, sgn in (("x", -1.0), ("x", 1.0), ("y", -1.0), ("y", 1.0)):
            if ax == "x":
                px, py = tcx + sgn * 2.55, tcy
                m.block(px, py, 47.8, 0.95, 1.05, 1.65, copper)
                m.block(px + sgn * 0.35, py, 49.15, 0.55, 0.75, 0.55,
                        copper)
                _face_box(m, ax, sgn, px + sgn * 0.48, px + sgn * 0.60,
                          py - 0.28, py + 0.28, 48.15, 49.25, dark)
            else:
                px, py = tcx, tcy + sgn * 2.55
                m.block(px, py, 47.8, 1.05, 0.95, 1.65, copper)
                m.block(px, py + sgn * 0.35, 49.15, 0.75, 0.55, 0.55,
                        copper)
                _face_box(m, ax, sgn, py + sgn * 0.48, py + sgn * 0.60,
                          px - 0.28, px + 0.28, 48.15, 49.25, dark)

    # Slender octagonal patinated green copper spire (42.2..83.4) and finial.
    m.prism(_oct_ring(tcx, tcy, 3.30, 42.8),
            _oct_ring(tcx, tcy, 1.85, 56.0), copper)
    m.prism(_oct_ring(tcx, tcy, 1.85, 56.0),
            _oct_ring(tcx, tcy, 0.14, 83.4), copper)
    m.prism(_oct_ring(tcx, tcy, 0.20, 83.4),
            _oct_ring(tcx, tcy, 0.04, 85.0), gold)


def build(mesh: lm.Mesh, lod: int) -> None:
    stone = lm.material("ZurichMolasse", (0.385, 0.345, 0.278), 0.88)
    trim = lm.material("FraumunsterTrim", (0.445, 0.400, 0.325), 0.85)
    plinth = lm.material("FraumunsterPlinth", (0.295, 0.268, 0.218), 0.92)
    tile = lm.material("DarkSlateRoof", (0.105, 0.108, 0.112), 0.84)
    copper = lm.material("FraumunsterCopper", (0.12, 0.36, 0.27), 0.55,
                         metallic=0.18)
    gold = lm.material("ClockAndFinialGold", (0.55, 0.42, 0.14), 0.36,
                       metallic=0.75)
    dark = lm.material("GothicWindowDark", (0.035, 0.035, 0.042), 0.95)
    recess = lm.material("CloisterArcadeRecess", (0.16, 0.145, 0.125), 0.93)
    mats = {"stone": stone, "trim": trim, "copper": copper, "gold": gold,
            "dark": dark, "recess": recess}

    # 1. Central Basilica Nave & Crossing.
    mesh.block(-5.6, -0.4, BASE, 49.8, 10.4, -BASE + 21.0, stone)
    mesh.block(-5.6, -0.4, 20.6, 50.2, 10.8, 0.7, trim)
    mesh.prism([(-30.6, -5.8, 21.3), (19.4, -5.8, 21.3),
                (19.4, 5.0, 21.3), (-30.6, 5.0, 21.3)],
               [(-29.2, -0.4, 29.8), (19.3, -0.4, 29.8),
                (19.3, -0.2, 29.8), (-29.2, -0.2, 29.8)], tile)
    # Ridge cresting.
    mesh.block(-5.0, -0.30, 29.80, 47.8, 0.30, 0.22, trim)
    # West portal / stair projection.
    mesh.block(-30.3, -1.0, BASE, 1.6, 13.0, -BASE + 12.0, plinth)

    # 2. North & South Side Aisles.
    mesh.block(-14.3, 7.65, BASE, 30.6, 5.7, -BASE + 13.8, stone)
    mesh.block(-14.0, -8.8, BASE, 30.4, 6.4, -BASE + 13.8, stone)
    mesh.prism([(-29.7, 10.6, 13.8), (1.0, 10.6, 13.8),
                (1.0, 4.7, 17.6), (-29.7, 4.7, 17.6)],
               [(-29.7, 4.7, 17.6), (1.0, 4.7, 17.6),
                (1.0, 4.7, 17.8), (-29.7, 4.7, 17.8)], tile)
    mesh.prism([(-29.3, -12.1, 13.8), (1.3, -12.1, 13.8),
                (1.3, -5.5, 17.6), (-29.3, -5.5, 17.6)],
               [(-29.3, -5.5, 17.6), (1.3, -5.5, 17.6),
                (1.3, -5.5, 17.8), (-29.3, -5.5, 17.8)], tile)

    # 3. North & South Transepts.
    mesh.block(6.4, 9.55, BASE, 11.6, 9.5, -BASE + 21.0, stone)
    mesh.prism([(0.5, 4.8, 21.0), (12.3, 4.8, 21.0),
                (12.3, 14.3, 21.0), (0.5, 14.3, 21.0)],
               [(6.2, 4.8, 28.8), (6.6, 4.8, 28.8),
                (6.6, 13.8, 28.8), (6.2, 13.8, 28.8)], tile)
    mesh.block(10.35, -9.85, BASE, 18.1, 8.5, -BASE + 21.0, stone)
    mesh.prism([(1.2, -14.2, 21.0), (19.5, -14.2, 21.0),
                (19.5, -5.5, 21.0), (1.2, -5.5, 21.0)],
               [(10.1, -13.6, 28.8), (10.6, -13.6, 28.8),
                (10.6, -5.5, 28.8), (10.1, -5.5, 28.8)], tile)

    # 4. Flat-ended East Choir.
    mesh.block(24.8, 0.3, BASE, 11.0, 15.2, -BASE + 21.2, stone)
    mesh.block(28.0, 8.2, BASE, 5.2, 2.8, -BASE + 16.0, trim)
    mesh.block(29.8, -7.1, BASE, 2.8, 2.6, -BASE + 16.0, trim)
    mesh.prism([(19.2, -7.5, 21.2), (30.5, -7.5, 21.2),
                (30.5, 8.2, 21.2), (19.2, 8.2, 21.2)],
               [(19.4, -0.4, 28.8), (27.4, -0.4, 28.8),
                (27.4, 0.6, 28.8), (19.4, 0.6, 28.8)], tile)

    # 5. Gothic lancets, tracery and Romanesque choir lancets.
    if lod <= 1:
        for wx in (-25.5, -20.5, -15.8, -11.0, -6.3, -1.6):
            _window(mesh, "y", 1, 4.82, wx, 17.9, 1.3, 2.9, mats,
                    pointed=True, mullions=1, segs=6)
            _window(mesh, "y", -1, -5.62, wx, 17.9, 1.3, 2.9, mats,
                    pointed=True, mullions=1, segs=6)
        for wx in (-25.8, -20.5, -15.8, -11.0, -6.3, -1.6):
            _window(mesh, "y", 1, 10.51, wx, 3.4, 1.55, 6.6, mats,
                    pointed=True, mullions=2, transom=True, segs=6)
            _window(mesh, "y", -1, -12.02, wx, 3.4, 1.55, 6.6, mats,
                    pointed=True, mullions=2, transom=True, segs=6)
        # Tall transept windows.
        _window(mesh, "y", 1, 14.30, 6.4, 7.2, 2.8, 11.6, mats,
                pointed=True, mullions=2, transom=True, segs=7)
        _window(mesh, "y", -1, -14.20, 9.9, 7.2, 2.3, 12.8, mats,
                pointed=True, mullions=2, transom=True, segs=7)
        # Three tall Romanesque east choir lancets facing the Limmat.
        for wy, zh in ((-3.2, 9.5), (0.3, 11.5), (3.8, 9.5)):
            _window(mesh, "x", 1, 30.30, wy, 5.2, 1.45, zh, mats,
                    pointed=False, mullions=0, segs=7)
        # West large traceried window.
        _window(mesh, "x", -1, -30.62, -0.4, 8.4, 3.4, 10.4, mats,
                pointed=True, mullions=3, transom=True, segs=7)
        # Cloister-side blind arcading on the south aisle and choir.
        for wx in (-26.0, -21.0, -16.0, -11.0, -6.0, -1.0):
            _panel(mesh, "y", -1, -12.02, wx, 2.0, 2.1, 3.0, recess,
                   depth=0.01, pointed=True, segs=6)
            _ring(mesh, "y", -1, -12.02, wx, 2.0, 2.1, 3.0, 0.12, trim,
                  depth=0.035, pointed=True, segs=6)
        for wx in (20.8, 25.0, 29.2):
            _panel(mesh, "y", -1, -7.28, wx, 2.0, 2.0, 2.8, recess,
                   depth=0.01, pointed=True, segs=6)
            _ring(mesh, "y", -1, -7.28, wx, 2.0, 2.0, 2.8, 0.11, trim,
                  depth=0.035, pointed=True, segs=6)

    # 6. Exterior stepped buttresses with pinnacles.
    if lod <= 1:
        for bx in (-28.8, -22.8, -18.1, -13.4, -8.7, -4.0):
            # North aisle.
            mesh.block(bx, 11.10, BASE, 1.30, 1.30, -BASE + 8.5, trim)
            mesh.block(bx, 11.08, 8.5, 1.00, 1.05, 4.0, trim)
            mesh.block(bx, 11.05, 12.5, 0.72, 0.80, 2.5, trim)
            _pinnacle(mesh, bx, 11.10, 15.0, 18.1, 0.42, trim, gold)
            # South aisle.
            mesh.block(bx, -12.28, BASE, 1.30, 0.98, -BASE + 8.5, trim)
            mesh.block(bx, -12.26, 8.5, 1.00, 0.84, 4.0, trim)
            mesh.block(bx, -12.24, 12.5, 0.72, 0.62, 2.5, trim)
            _pinnacle(mesh, bx, -12.25, 15.0, 18.1, 0.42, trim, gold)
        # Transept and choir corner buttresses with pinnacles.
        for bx, by in ((0.6, 14.1), (12.2, 14.1), (0.6, -14.0),
                       (19.6, 7.9), (30.0, 7.9), (19.6, -7.0),
                       (30.0, -7.0)):
            mesh.block(bx, by, BASE, 1.2, 1.2, -BASE + 10.0, trim)
            mesh.block(bx, by, 10.0, 0.9, 0.9, 4.5, trim)
            _pinnacle(mesh, bx, by, 14.5, 18.6, 0.40, trim, gold)
        # Deep south-transept buttresses picked up by the pinned ring.
        for bx, by, bw, bd in ((12.105, -14.76, 1.89, 1.78),
                               (19.86, -14.125, 2.60, 2.81)):
            mesh.block(bx, by, BASE, bw, bd, -BASE + 14.5, trim)
            mesh.block(bx, by, 14.5, bw * 0.74, bd * 0.74, 2.4, trim)
            _pinnacle(mesh, bx, by, 16.9, 19.4, 0.34, trim, gold)

    # 7. Roof dormers on the nave and transept slopes.
    if lod == 0:
        for dx in (-26.0, -18.0, -10.0, -2.0):
            for sy in (-1.0, 1.0):
                by = -4.3 * sy
                mesh.block(dx, by, 23.0, 1.5, 1.4, 1.7, tile)
                _gable(mesh, dx - 0.85, dx + 0.85, by - 0.75, by + 0.75,
                       24.7, 26.1, tile)
                _face_box(mesh, "y", int(sy), by + sy * 0.70,
                          by + sy * 0.78, dx - 0.42, dx + 0.42,
                          23.4, 24.6, dark)

    # 8. North Choir/Transept Tower and 85 m copper needle spire.
    tcx, tcy = 15.77, 10.68
    tw, tl = 7.22, 7.48
    hw = 3.60
    _tower(mesh, tcx, tcy, tw, tl, hw, lod, mats)


if __name__ == "__main__":
    lm.export("fraumunster", SIZE, build, grade=GRADE)
