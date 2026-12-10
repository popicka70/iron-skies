"""Alexander Nevsky Cathedral, Sofia — mid-1944 state (spec 0010, R28).

Neo-Byzantine memorial cathedral by Alexander Pomerantsev, built 1904-1912,
consecrated 1924. 73.5 x 52.2 m, built-up area 3,170 m2; the gold-plated main
dome is 45 m (46.3 m with the cross) and the west bell tower 53 m
(Wikipedia; sofia.bg; cathedral.bg). The pinned OSM way/155447771 measures an
oriented envelope of 75.97 x 58.90 m at a long-edge bearing of 81.51 deg
(+X toward the east apses).

Mid-1944: the cathedral stood, but the Anglo-American raids (worst on
10 January 1944, then 30 March) riddled the copper roof and NW gallery with
shrapnel, destroyed the mosaic tympana and tore the vault/ dome coverings
(bg.wikipedia "Списък на бомбардирани сгради в София"; BTA). The model keeps the
standing, still gilded cathedral with its weathered copper-green roofs; the
surrounding square was burnt out. No regime insignia.

Colour references (PD, shape/colour only): "Saint Alexander Nevsky Cathedral,
Façade from Northeast.jpg", "Belltower of Saint Alexander Nevsky Cathedral.jpg",
"Dome of Saint Alexander Nevsky Cathedral.jpg" (Wikimedia Commons, public
domain). Model and precinct are protected project assets (ADR-0015).

Wave 17A model-only polish keeps the exact `size_m` frame, heading, pivot,
53.4 m belfry and 45 m gilded central dome. It warms the stone to the
reference's cream Sofia limestone, replaces the flat dark belfry band with a
recessed open arcade of piers, arch rings, engaged colonnettes and a dark bell
chamber, adds the four copper quarter-domes that cluster round the central
drum, pitches and extends the aisle/transept roofs, adds the two small
side-chapel apses, and gives the drum windows and gilded crosses crisper
mouldings. No footprint, placement or silhouette datum changes.

Coordinate frame (model_heading_deg = 81.5118):
  +X  bears 81.5 deg (ESE, toward the semicircular east apses)
  +Y  bears 351.5 deg (slightly west of north)
  +Z  up from Grade (flat Sofia ground)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_alexander_nevsky_sofia.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (75.97, 58.90)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    za, zb = sorted((z0, z1))
    m.block(0.5 * (xa + xb), 0.5 * (ya + yb), za, xb - xa, yb - ya,
            zb - za, mat, top=top)


def _cyl(m, cx, cy, r, z0, z1, segs, mat):
    lo = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _lathe(m, cx, cy, levels, segs, mat, *, smooth=True):
    """levels = [(z, radius), ...] from bottom to top."""
    rings = [[(cx + r * math.cos(math.tau * i / segs),
               cy + r * math.sin(math.tau * i / segs), z)
              for i in range(segs)] for z, r in levels]
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=smooth)


def _dome(m, cx, cy, r, z0, height, segs, rings, mat):
    levels = []
    for k in range(rings + 1):
        phi = 0.5 * math.pi * k / rings
        levels.append((z0 + height * math.sin(phi), max(0.06, r * math.cos(phi))))
    levels.append((z0 + height, 0.06))
    _lathe(m, cx, cy, levels, segs, mat)


def _cross(m, x, y, z, height, mat, thick=0.55, slant=False):
    _box(m, x - thick, x + thick, y - thick * 0.32, y + thick * 0.32,
         z, z + height * 0.62, mat)
    _box(m, x - thick * 1.5, x + thick * 1.5, y - thick * 0.32,
         y + thick * 0.32, z + height * 0.38, z + height * 0.58, mat)
    if slant:
        m.beam((x - thick * 1.2, y, z + height * 0.25),
               (x + thick * 1.2, y, z + height * 0.17),
               thick * 0.42, mat, sides=4)
    # Small gilded orb at the foot of the cross.
    _lathe(m, x, y, [(z - 0.20, thick * 0.9), (z, thick * 1.15),
                     (z + 0.18, thick * 0.9)], 6, mat)


def _face_basis(axis, sign):
    if axis == "x":
        return ((sign, 0.0, 0.0), (0.0, sign, 0.0), (0.0, 0.0, 1.0))
    return ((0.0, sign, 0.0), (-sign, 0.0, 0.0), (0.0, 0.0, 1.0))


def _plane(m, origin, u, v, points, mat):
    """Add one outward-facing polygon in the (u, v) plane at `origin`."""
    n = (u[1] * v[2] - u[2] * v[1],
         u[2] * v[0] - u[0] * v[2],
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


def _arch_panel(m, axis, sign, face, cu, z0, width, height, mat, *,
                depth=0.03, segs=6):
    """Dark arched opening panel on an axis-aligned wall face."""
    n, u, v = _face_basis(axis, sign)
    origin = (face + sign * depth, cu, 0.0) if axis == "x" else (cu, face + sign * depth, 0.0)
    r = width * 0.5
    h = max(0.1, height - r)
    pts = [(-r, 0.0), (r, 0.0), (r, h)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((r * math.cos(a), h + r * math.sin(a)))
    pts += [(-r, h), (-r, 0.0)]
    pts = [(a, z0 + b) for a, b in pts]
    _plane(m, origin, u, v, pts, mat)


def _arch_trim(m, axis, sign, face, cu, z0, width, height, mat, *, segs=6):
    """Projecting stone jambs, sill and segmental arch ring around an opening."""
    n, u, v = _face_basis(axis, sign)
    r = width * 0.5
    h = max(0.1, height - r)
    def box(a0, a1, b0, b1):
        if axis == "x":
            _box(m, face, face + sign * 0.14, cu + a0, cu + a1,
                 z0 + b0, z0 + b1, mat)
        else:
            _box(m, cu + a0, cu + a1, face, face + sign * 0.14,
                 z0 + b0, z0 + b1, mat)
    for side in (-1.0, 1.0):
        box(side * r - 0.18, side * r + 0.18, 0.0, h + 0.12)
    box(-r - 0.30, r + 0.30, -0.22, 0.0)
    if axis == "x":
        _box(m, face, face + sign * 0.18, cu - r - 0.34, cu + r + 0.34,
             z0 - 0.20, z0 - 0.02, mat)
    else:
        _box(m, cu - r - 0.34, cu + r + 0.34, face, face + sign * 0.18,
             z0 - 0.20, z0 - 0.02, mat)
    for i in range(segs):
        a0 = math.pi * i / segs
        a1 = math.pi * (i + 1) / segs
        p0 = (cu + r * math.cos(a0), z0 + h + r * math.sin(a0))
        p1 = (cu + r * math.cos(a1), z0 + h + r * math.sin(a1))
        if axis == "x":
            m.beam((face + sign * 0.09, p0[0], p0[1]),
                   (face + sign * 0.09, p1[0], p1[1]), 0.18, mat,
                   depth=0.16, sides=4)
        else:
            m.beam((p0[0], face + sign * 0.09, p0[1]),
                   (p1[0], face + sign * 0.09, p1[1]), 0.18, mat,
                   depth=0.16, sides=4)


def _nested_orders(m, axis, sign, face, cu, z0, width, height, trim, lod,
                   *, orders=2):
    """Stack concentric projecting stone arch orders (Neo-Byzantine practice)."""
    for o in range(1, orders + 1):
        _arch_trim(m, axis, sign, face + sign * 0.17 * o, cu, z0,
                   width + o * 0.64, height + o * 0.36, trim, segs=4)


def _blind_arcade(m, axis, sign, face, a0, a1, z0, z1, n, stone, void, lod):
    """A row of shallow blind arches with a brick/stone frame."""
    width = (a1 - a0) / n
    for i in range(n):
        cu = a0 + width * (i + 0.5)
        _arch_panel(m, axis, sign, face, cu, z0, width * 0.62,
                    min(z1 - z0, width * 0.92), void, depth=0.035, segs=5)
        if lod <= 1:
            _arch_trim(m, axis, sign, face, cu, z0, width * 0.62,
                       min(z1 - z0, width * 0.92), stone, segs=5)
            _nested_orders(m, axis, sign, face, cu, z0, width * 0.62,
                           min(z1 - z0, width * 0.92), stone, lod,
                           orders=1 if lod == 0 else 0)
            if lod == 0:
                spring = z0 + min(z1 - z0, width * 0.92) * 0.55
                for side in (-1.0, 1.0):
                    u = cu + side * (width * 0.62 * 0.5 + 0.22)
                    if axis == "y":
                        _cyl(m, u, face + sign * 0.16, 0.10, z0,
                             spring, 6, stone)
                    else:
                        _cyl(m, face + sign * 0.16, u, 0.10, z0,
                             spring, 6, stone)
        if lod == 0 and i == n - 1:
            if axis == "y":
                _box(m, a0, a1, face, face + sign * 0.03,
                     z1 + 0.02, z1 + 0.22, stone)
            else:
                _box(m, face, face + sign * 0.03, a0, a1,
                     z1 + 0.02, z1 + 0.22, stone)


def _belfry(m, tx, ty, stone, trim, void, bell, lod):
    """Open belfry stage with real recessed openings, arch rings and colonnettes."""
    # Sill rail and upper cornice.
    _box(m, tx - 5.0, tx + 5.0, ty - 5.0, ty + 5.0, 31.0, 32.1, stone)
    _box(m, tx - 5.3, tx + 5.3, ty - 5.3, ty + 5.3, 40.1, 41.1, trim)
    if lod == 2:
        # Cheap massing fallback: solid stage with two dark openings per face.
        _box(m, tx - 5.0, tx + 5.0, ty - 5.0, ty + 5.0, 32.1, 40.1, stone)
        for face in range(4):
            for k in (-2.1, 2.1):
                if face < 2:
                    y = ty + (5.02 if face == 0 else -5.02)
                    _box(m, tx + k - 1.3, tx + k + 1.3, y - 0.05, y + 0.05,
                         33.0, 39.2, void)
                else:
                    x = tx + (5.02 if face == 2 else -5.02)
                    _box(m, x - 0.05, x + 0.05, ty + k - 1.3, ty + k + 1.3,
                         33.0, 39.2, void)
        return

    # Dark inner bell chamber visible through the openings.
    _box(m, tx - 4.25, tx + 4.25, ty - 4.25, ty + 4.25, 32.1, 39.8, void)
    # Bell silhouette (dark bronze) hanging in the chamber.
    if lod == 0:
        _lathe(m, tx, ty, [(38.9, 0.22), (38.2, 0.55), (37.1, 0.95),
                           (36.1, 1.05), (35.9, 0.72)], 10, bell)
        # Headstock: a timber yoke tying the bell to the chamber walls.
        _box(m, tx - 4.2, tx + 4.2, ty - 0.16, ty + 0.16, 38.75, 39.05, trim)

    # Corner piers.
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _box(m, tx + sx * 4.55 - 0.55, tx + sx * 4.55 + 0.55,
                 ty + sy * 4.55 - 0.55, ty + sy * 4.55 + 0.55,
                 32.1, 40.1, stone)

    for face in range(4):
        # face 0 = +Y, 1 = -Y, 2 = +X, 3 = -X
        if face < 2:
            sy = 1.0 if face == 0 else -1.0
            y = ty + sy * 5.0
            # central mullion
            _box(m, tx - 0.32, tx + 0.32, y - sy * 0.55, y, 32.1, 39.9,
                 stone)
            openings = ((tx - 2.35, 3.35), (tx + 2.35, 3.35))
            _belfry_arch_row(m, "y", sy, y, openings, stone)
            if lod == 0:
                for cu, w in openings:
                    for side in (-1.0, 1.0):
                        _cyl(m, cu + side * (w * 0.5 + 0.16),
                             y + sy * 0.10, 0.17, 32.3, 39.4,
                             6 if lod == 0 else 4, trim)
        else:
            sx = 1.0 if face == 2 else -1.0
            x = tx + sx * 5.0
            _box(m, x - sx * 0.55, x, ty - 0.32, ty + 0.32, 32.1, 39.9,
                 stone)
            openings = ((ty - 2.35, 3.35), (ty + 2.35, 3.35))
            _belfry_arch_row(m, "x", sx, x, openings, stone)
            if lod == 0:
                for cu, w in openings:
                    for side in (-1.0, 1.0):
                        _cyl(m, x + sx * 0.10,
                             cu + side * (w * 0.5 + 0.16), 0.17,
                             32.3, 39.4, 6, trim)


def _belfry_arch_row(m, axis, sign, face, openings, stone):
    """Stepped stone arch rings over two open belfry bays on one face."""
    for cu, w in openings:
        r = w * 0.5
        spring = 38.1
        rise = min(1.75, r * 0.85)
        # Outer jambs and stepped segmental arch.
        for i in range(5):
            a0 = math.pi * i / 5
            a1 = math.pi * (i + 1) / 5
            p0 = (cu + r * math.cos(a0), spring + rise * math.sin(a0))
            p1 = (cu + r * math.cos(a1), spring + rise * math.sin(a1))
            if axis == "y":
                m.beam((p0[0], face + sign * 0.06, p0[1]),
                       (p1[0], face + sign * 0.06, p1[1]), 0.30,
                       stone, depth=0.55, sides=4)
            else:
                m.beam((face + sign * 0.06, p0[0], p0[1]),
                       (face + sign * 0.06, p1[0], p1[1]), 0.30,
                       stone, depth=0.55, sides=4)
        # Spandrel blocks above the arch shoulders up to the cornice.
        for side in (-1.0, 1.0):
            u0 = cu + side * r
            u1 = cu + side * (r - 0.85)
            if axis == "y":
                _box(m, min(u0, u1), max(u0, u1),
                     face - sign * 0.55, face, spring, 40.1, stone)
            else:
                _box(m, face - sign * 0.55, face,
                     min(u0, u1), max(u0, u1), spring, 40.1, stone)


def _barrel_x(m, x0, x1, yc, r, z0, segs, mat, base_z):
    """Single-skin semicircular barrel vault extruded along +X."""
    pts = [(yc + r * math.cos(math.pi * i / segs),
            z0 + r * math.sin(math.pi * i / segs)) for i in range(segs + 1)]
    n = len(pts)
    verts = [(x0, y, z) for y, z in pts] + [(x1, y, z) for y, z in pts]
    faces = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]
    # Close both ends so the single-skin vault never shows an open black rim.
    faces.append(tuple(range(n)))
    faces.append(tuple(reversed(range(n, 2 * n))))
    m.add(verts, faces, mat)


def _curved_drum_window(m, cx, cy, r, a, z0, z1, hw, void, trim, lod,
                        segs=7):
    """Arched window on a circular drum, with a stepped stone surround."""
    ca, sa = math.cos(a), math.sin(a)
    tx, ty = -sa, ca
    spring = z1 - 1.45
    # seven-point pointed/round headed opening
    pts = [
        (cx + r * ca - tx * hw, cy + r * sa - ty * hw, z0),
        (cx + r * ca + tx * hw, cy + r * sa + ty * hw, z0),
        (cx + r * ca + tx * hw, cy + r * sa + ty * hw, spring),
        (cx + r * ca + tx * hw * 0.55, cy + r * sa + ty * hw * 0.55, z1 - 0.6),
        (cx + r * ca, cy + r * sa, z1),
        (cx + r * ca - tx * hw * 0.55, cy + r * sa - ty * hw * 0.55, z1 - 0.6),
        (cx + r * ca - tx * hw, cy + r * sa - ty * hw, spring),
    ]
    m.add(pts, [tuple(range(7))], void)
    if lod == 0:
        # Outer surround (slightly larger, behind the void plane).
        for s in (-1.0, 1.0):
            _box(m, cx + r * ca + tx * (s * hw + s * 0.18) - 0.12,
                 cx + r * ca + tx * (s * hw + s * 0.18) + 0.12,
                 cy + r * sa + ty * (s * hw + s * 0.18) - 0.12,
                 cy + r * sa + ty * (s * hw + s * 0.18) + 0.12,
                 z0 - 0.1, spring + 0.1, trim)
        # Segmental arch ring.
        for i in range(segs):
            aa0 = math.pi * i / segs
            aa1 = math.pi * (i + 1) / segs
            p0 = (cx + r * ca + tx * hw * math.cos(aa0),
                  cy + r * sa + ty * hw * math.cos(aa0),
                  spring + 1.3 * math.sin(aa0))
            p1 = (cx + r * ca + tx * hw * math.cos(aa1),
                  cy + r * sa + ty * hw * math.cos(aa1),
                  spring + 1.3 * math.sin(aa1))
            m.beam(p0, p1, 0.28, trim, depth=0.22, sides=4)



def _lunette(m, cx, cy, r, a, z0, width, height, void, trim, lod):
    """Semicircular lunette on a circular drum, with a stone archivolt."""
    ca, sa = math.cos(a), math.sin(a)
    tx, ty = -sa, ca
    hw = width * 0.5
    spring = z0 + height - hw
    segs = 7
    pts = [(-hw, z0), (hw, z0), (hw, spring)]
    for i in range(1, segs):
        pts.append((hw * math.cos(math.pi * i / segs),
                    spring + hw * math.sin(math.pi * i / segs)))
    pts += [(-hw, spring), (-hw, z0)]
    _plane(m, (cx + r * ca, cy + r * sa, 0.0), (tx, ty, 0.0),
           (0.0, 0.0, 1.0), pts, void)
    if lod == 0:
        for side in (-1.0, 1.0):
            px = cx + (r + 0.03) * ca + tx * side * (hw + 0.12)
            py = cy + (r + 0.03) * sa + ty * side * (hw + 0.12)
            _cyl(m, px, py, 0.06, z0, spring, 6, trim)
        for i in range(segs):
            a0 = math.pi * i / segs
            a1 = math.pi * (i + 1) / segs
            p0 = (cx + (r + 0.02) * ca + tx * hw * math.cos(a0),
                  cy + (r + 0.02) * sa + ty * hw * math.cos(a0),
                  spring + hw * math.sin(a0))
            p1 = (cx + (r + 0.02) * ca + tx * hw * math.cos(a1),
                  cy + (r + 0.02) * sa + ty * hw * math.cos(a1),
                  spring + hw * math.sin(a1))
            m.beam(p0, p1, 0.12, trim, depth=0.09, sides=4)


def build(m, lod):
    # Neo-Byzantine palette: warm cream Sofia limestone, pale carved trim,
    # gilded main/belfry domes, weathered copper-green roofs and dark voids.
    stone = material("Sofia Vratsa limestone", (0.420, 0.398, 0.330), 0.88)
    stone_dark = material("Weathered limestone", (0.368, 0.348, 0.292), 0.91)
    trim = material("Pale carved stone trim", (0.428, 0.406, 0.340), 0.82)
    gold = material("Patinated bronze-gold dome", (0.412, 0.332, 0.128), 0.34,
                    0.80)
    copper = material("Weathered copper roof", (0.128, 0.232, 0.180), 0.72)
    copper_dark = material("Dark copper roof", (0.100, 0.186, 0.148), 0.78)
    void = material("Window void", (0.032, 0.032, 0.030), 0.95)
    bell = material("Dark bronze bell", (0.090, 0.075, 0.060), 0.55, 0.35)
    door = material("Red-brown bronze door", (0.180, 0.085, 0.052), 0.70, 0.15)

    z_eave = 17.5
    z_aisle = 12.5
    z_base = -3.0          # footings; flat Sofia ground (GLO-90 ~550 m MSL)
    segs_hi = 24 if lod == 0 else (14 if lod == 1 else 8)

    # ---- 1. Main massing: cruciform body as OBB-aligned blocks (ring frame) ----
    _box(m, -30.0, 16.0, -20.0, 20.0, z_base, z_eave, stone)
    _box(m, -2.0, 10.0, 20.0, 28.6, z_base, z_eave, stone)
    _box(m, -2.0, 10.0, -28.6, -20.0, z_base, z_eave, stone)
    _box(m, -30.0, -6.0, 20.0, 26.6, z_base, z_aisle, stone_dark)
    _box(m, -30.0, -6.0, -26.6, -20.0, z_base, z_aisle, stone_dark)
    _box(m, -38.0, -30.0, -10.5, 10.5, z_base, 15.0, stone)
    _box(m, 16.0, 26.0, -24.0, 24.0, z_base, z_eave, stone)
    apse = [(26.0, -20.0), (31.5, -18.0), (35.5, -10.5), (38.0, 0.0),
            (35.5, 10.5), (31.5, 18.0), (26.0, 20.0)]
    m.prism([(x, y, z_base) for x, y in apse],
            [(x, y, z_eave) for x, y in apse], stone)

    # ---- 2. Cornices and string courses ----
    for x0, x1, y0, y1 in [(-30.0, 16.0, -20.0, 20.0),
                           (16.0, 26.0, -24.0, 24.0),
                           (-2.0, 10.0, 20.0, 28.6),
                           (-2.0, 10.0, -28.6, -20.0)]:
        _box(m, x0 - 0.35, x1 + 0.35, y0 - 0.35, y1 + 0.35,
             z_eave - 1.1, z_eave - 0.3, trim)
    _box(m, -38.3, -29.7, -10.8, 10.8, 14.2, 15.0, trim)
    _box(m, -30.3, 16.3, -20.3, 20.3, z_eave, z_eave + 0.9, trim)
    _box(m, 15.7, 26.3, -24.3, 24.3, z_eave, z_eave + 0.9, trim)

    # Pilaster strips break the long walls into readable Neo-Byzantine bays.
    if lod <= 1:
        for x in (-27.0, -21.5, -16.0, -10.5):
            for y, sgn in ((20.0, 1), (-20.0, -1)):
                _box(m, x - 0.35, x + 0.35, y - 0.05 * sgn, y + 0.30 * sgn,
                     z_base + 1.2, z_eave - 1.1, trim)
        for y in (-14.0, -7.0, 0.0, 7.0, 14.0):
            _box(m, 25.9, 26.35, y - 0.35, y + 0.35, z_base + 1.2,
                 z_eave - 1.1, trim)
        # Horizontal golden-cream ashlar course bands with a real projection.
        for z in (4.8, 9.4, 14.0):
            _box(m, -30.06, 16.06, -20.06, 20.06, z, z + 0.16, trim)
            _box(m, 15.94, 26.06, -24.06, 24.06, z, z + 0.16, trim)
            for y0, y1 in ((20.0, 28.8), (-28.8, -20.0)):
                _box(m, -2.06, 10.06, y0, y1, z, z + 0.16, trim)

    # Corner buttresses on the west block close its ring lobes.
    _box(m, -31.9, -30.0, 10.5, 12.1, z_base, 15.0, stone_dark)
    _box(m, -31.9, -30.0, -12.1, -10.5, z_base, 15.0, stone_dark)
    _box(m, -32.0, -29.9, 10.4, 12.2, 14.4, 15.0, trim)
    _box(m, -32.0, -29.9, -12.2, -10.4, 14.4, 15.0, trim)

    # West-end buttresses close the side-chapel ranges against the ring.
    _box(m, -30.65, -29.9, 20.0, 23.1, z_base, z_aisle, stone_dark)
    _box(m, -30.65, -29.9, -23.1, -20.0, z_base, z_aisle, stone_dark)
    _box(m, -30.78, -29.9, 19.9, 23.2, z_aisle - 0.55, z_aisle, trim)
    _box(m, -30.78, -29.9, -23.2, -19.9, z_aisle - 0.55, z_aisle, trim)

    # ---- 3. Arcaded wall detail (north/south aisle faces) ----
    if lod <= 1:
        for y, sgn in ((26.6, 1), (-26.6, -1)):
            _blind_arcade(m, "y", sgn, y + 0.02 * sgn, -29.0, -7.0,
                          z_base + 3.5, z_aisle - 0.7, 9, stone_dark, void, lod)
        # upper nave windows over the aisle roofs, with pale surrounds
        for y, sgn in ((20.0, 1), (-20.0, -1)):
            for cx in (-25.0, -18.0, -11.0, -4.0, 3.0, 10.0):
                _arch_panel(m, "y", sgn, y, cx, 13.6, 2.8, 3.4, void,
                            depth=0.04, segs=5)
                _arch_trim(m, "y", sgn, y, cx, 13.6, 2.8, 3.4, trim, segs=5)
                _nested_orders(m, "y", sgn, y, cx, 13.6, 2.8, 3.4, trim, lod,
                               orders=1)
        # east block windows
        for cy in (-16.0, -8.0, 0.0, 8.0, 16.0):
            _arch_panel(m, "x", 1, 26.0, cy, 6.5, 2.4, 6.0, void,
                        depth=0.04, segs=5)
            _arch_trim(m, "x", 1, 26.0, cy, 6.5, 2.4, 6.0, trim, segs=5)
            _nested_orders(m, "x", 1, 26.0, cy, 6.5, 2.4, 6.0, trim, lod,
                           orders=1)
        # deep transept arcade bays with colonnettes and a lunette frieze
        for y, sgn in ((28.6, 1), (-28.6, -1)):
            for cx in (-0.2, 4.0, 8.2):
                _arch_panel(m, "y", sgn, y, cx, 1.2, 2.2, 9.4, void,
                            depth=0.03, segs=6)
                _arch_trim(m, "y", sgn, y, cx, 1.2, 2.2, 9.4, trim,
                           segs=6)
                _nested_orders(m, "y", sgn, y, cx, 1.2, 2.2, 9.4, trim,
                               lod, orders=2 if lod == 0 else 1)
                if lod == 0:
                    for side in (-1.0, 1.0):
                        _cyl(m, cx + side * 1.48, y + sgn * 0.20, 0.10,
                             1.6, 8.0, 6, trim)
            for cx in (-0.2, 4.0, 8.2):
                _arch_panel(m, "y", sgn, y, cx, 11.4, 1.5, 1.1,
                            stone_dark, depth=0.03, segs=4)
                _arch_trim(m, "y", sgn, y, cx, 11.4, 1.5, 1.1, stone,
                           segs=4)
            _box(m, -2.45, 10.45, y, y + sgn * 0.45, 13.1, 13.7, trim)
            if lod == 0:
                for i in range(7):
                    u = -1.9 + i * 2.05
                    _box(m, u - 0.12, u + 0.12, y, y + sgn * 0.55,
                         13.7, 14.15, trim)
        # west entrance arcade: three stepped arched portals with concentric
        # archivolts, mullion piers and a projecting entrance order.
        for k in (-3.2, 0.0, 3.2):
            hh = 7.5 if k == 0.0 else 6.6
            ww = 2.4 if k == 0.0 else 2.1
            _arch_panel(m, "x", -1, -38.0, k, z_base + 1.0, ww, hh,
                        void, depth=0.04, segs=5)
            _arch_trim(m, "x", -1, -38.0, k, z_base + 1.0, ww, hh, trim,
                       segs=5)
            _nested_orders(m, "x", -1, -38.0, k, z_base + 1.0, ww, hh,
                           trim, lod, orders=2 if lod == 0 else 1)
            # stepped threshold in front of each portal
            for st in range(2):
                _box(m, -38.0 - 0.34 * (st + 1), -38.0 - 0.34 * st,
                     k - ww * 0.72, k + ww * 0.72,
                     z_base + 0.30 + 0.16 * (1 - st), z_base + 0.62,
                     trim if st else stone)

    # ---- 4. Central drum and gilded main dome (45 m apex) ----
    dx, dy = 2.0, 0.0
    _cyl(m, dx, dy, 10.6, z_eave, z_eave + 1.4, segs_hi, trim)
    _cyl(m, dx, dy, 9.6, z_eave + 1.4, 30.4, segs_hi, stone)
    _cyl(m, dx, dy, 10.1, 30.4, 31.6, segs_hi, trim)
    # Blind arcade band round the drum base (Neo-Byzantine gallery).
    if lod <= 1:
        nb = 16 if lod == 0 else 8
        for i in range(nb):
            a = math.tau * (i + 0.5) / nb
            nx, ny = math.cos(a), math.sin(a)
            tx, ty = -ny, nx
            cx = dx + nx * 9.63
            cy = dy + ny * 9.63
            hw = 9.6 * math.tau / nb * 0.26
            pts = [(-hw, -0.95), (hw, -0.95), (hw, 0.10)]
            for k in range(1, 4):
                aa = math.pi * k / 4
                pts.append((hw * math.cos(aa), 0.10 + hw * math.sin(aa)))
            pts.append((-hw, 0.10))
            m.add([(cx + tx * u, cy + ty * u, z_eave + 1.9 + v)
                   for u, v in pts], [tuple(range(len(pts)))], void)
            for k in range(4):
                a0 = math.pi * k / 4
                a1 = math.pi * (k + 1) / 4
                m.beam((cx + tx * hw * math.cos(a0), cy + ty * hw * math.cos(a0),
                        z_eave + 2.0 + hw * math.sin(a0)),
                       (cx + tx * hw * math.cos(a1), cy + ty * hw * math.cos(a1),
                        z_eave + 2.0 + hw * math.sin(a1)), 0.16, trim)
            _box(m, cx - 0.19, cx + 0.19, cy - 0.19, cy + 0.19,
                 z_eave + 0.95, z_eave + 2.0, trim)

    # twelve tall arched drum windows, split by slim colonnettes
    if lod <= 1:
        n = 12 if lod == 0 else 10
        for i in range(n):
            a = math.tau * i / n
            _curved_drum_window(m, dx, dy, 9.62, a, 20.3, 28.2, 1.12,
                                void, trim, lod)
            if lod == 0:
                for da in (-0.14, 0.14):
                    aa = a + da
                    _cyl(m, dx + 9.9 * math.cos(aa), dy + 9.9 * math.sin(aa),
                         0.22, z_eave + 1.6, 29.9, 6, trim)
    if lod == 0:
        # Open gallery balustrade round the base of the gilded dome.
        for i in range(16):
            a = math.tau * i / 16
            _cyl(m, dx + 10.15 * math.cos(a), dy + 10.15 * math.sin(a),
                 0.13, 31.6, 32.35, 6, trim)
    # gilded hemispherical dome, 31.6 -> 45.0 m, plus cross to 46.5
    _dome(m, dx, dy, 9.8, 31.6, 13.4, segs_hi, 10 if lod == 0 else 6, gold)
    _cross(m, dx, dy, 45.0, 1.6, gold, thick=0.45, slant=lod == 0)

    # ---- 5. Clustered side semi-domes, corner turret domes and tent roofs ----
    lobe_segs = 16 if lod == 0 else (10 if lod == 1 else 8)
    lobes = ((dx + 7.9, 0.0, 0.0), (dx - 7.9, 0.0, math.pi),
             (dx, 7.9, 0.5 * math.pi), (dx, -7.9, -0.5 * math.pi))
    for lx, ly, aout in lobes:
        # Stone drum over the side semi-dome, with arched reveals facing out.
        _cyl(m, lx, ly, 6.15, 17.6, 19.9, lobe_segs, stone)
        _cyl(m, lx, ly, 6.50, 19.9, 20.45, lobe_segs, trim)
        if lod <= 1:
            for da in (-0.42, 0.0, 0.42):
                _curved_drum_window(m, lx, ly, 6.17, aout + da,
                                    18.0, 19.6, 0.52, void, trim, lod)
        _dome(m, lx, ly, 6.05, 20.45, 4.3, lobe_segs,
              5 if lod == 0 else 3, copper)

    # Four small copper-green corner turret domes on octagonal drums.  The
    # drums overlap the central drum, so the cluster is one solid mass.
    for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        cx = dx + sx * 8.4
        cy = dy + sy * 8.4
        _cyl(m, cx, cy, 2.65, 17.4, 23.9, 8, stone)
        _cyl(m, cx, cy, 2.95, 23.9, 24.5, 8, trim)
        if lod <= 1:
            aout = math.atan2(sy, sx)
            for da in (-0.55, 0.0, 0.55):
                _curved_drum_window(m, cx, cy, 2.62, aout + da,
                                    19.4, 23.3, 0.44, void, trim, lod)
        _dome(m, cx, cy, 2.55, 24.5, 4.2, 8,
              5 if lod == 0 else 3, copper_dark)
        _cross(m, cx, cy, 28.7, 0.7, gold, thick=0.16)

    # Copper tent roofs on the four corners of the crossing roof.
    for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        cx = dx + sx * 12.4
        cy = dy + sy * 12.0
        _box(m, cx - 2.55, cx + 2.55, cy - 2.55, cy + 2.55,
             17.0, 19.0, stone)
        _box(m, cx - 2.85, cx + 2.85, cy - 2.85, cy + 2.85,
             19.0, 19.45, trim)
        lo = [(cx - 2.8, cy - 2.8, 19.45), (cx + 2.8, cy - 2.8, 19.45),
              (cx + 2.8, cy + 2.8, 19.45), (cx - 2.8, cy + 2.8, 19.45)]
        hi = [(cx - 0.30, cy - 0.30, 24.2), (cx + 0.30, cy - 0.30, 24.2),
              (cx + 0.30, cy + 0.30, 24.2), (cx - 0.30, cy + 0.30, 24.2)]
        m.prism(lo, hi, copper)
        _cyl(m, cx, cy, 0.16, 24.2, 25.0, 6, gold)

    # Drum lunette frieze above the tall windows.
    if lod <= 1:
        nl = 12 if lod == 0 else 8
        for i in range(nl):
            _lunette(m, dx, dy, 9.63, math.tau * i / nl, 28.15,
                     1.20, 1.42, void, trim, lod)

    # East apse: blind niches between the facet piers and a carved cornice.
    if lod <= 1:
        for px, py in apse:
            _box(m, px - 0.34, px + 0.34, py - 0.34, py + 0.34,
                 z_base + 1.1, z_eave - 1.4, trim)
        for i in range(1, 6):
            (x0, y0), (x1, y1) = apse[i], apse[i + 1]
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            tx, ty = x1 - x0, y1 - y0
            ln = math.hypot(tx, ty)
            tx, ty = tx / ln, ty / ln
            nseg = 5 if lod == 0 else 3
            for k in range(nseg):
                a0 = math.pi * k / nseg
                a1 = math.pi * (k + 1) / nseg
                cx0 = mx - tx * 0.0
                m.beam((mx + tx * (min(2.0, ln * 0.40)) * math.cos(a0),
                        my + ty * (min(2.0, ln * 0.40)) * math.cos(a0),
                        z_base + 4.6 + min(2.0, ln * 0.40) * math.sin(a0)),
                       (mx + tx * (min(2.0, ln * 0.40)) * math.cos(a1),
                        my + ty * (min(2.0, ln * 0.40)) * math.cos(a1),
                        z_base + 4.6 + min(2.0, ln * 0.40) * math.sin(a1)),
                       0.22, trim)

    # East apse conch and the transept conches.
    _dome(m, 30.0, 0.0, 13.0, z_eave - 0.4, 7.0, segs_hi,
          6 if lod == 0 else 4, copper_dark)
    _dome(m, 4.0, 26.0, 7.8, z_eave - 0.3, 5.0, segs_hi,
          6 if lod == 0 else 4, copper)
    _dome(m, 4.0, -26.0, 7.8, z_eave - 0.3, 5.0, segs_hi,
          6 if lod == 0 else 4, copper)

    # ---- 6. Pitched copper roofs over the nave, transepts and side chapels ----
    _box(m, -30.4, 16.4, -20.4, 20.4, z_eave, z_eave + 2.6, copper_dark,
         top=(23.0, 5.0))
    _box(m, 15.7, 26.3, -24.3, 24.3, z_eave, z_eave + 2.2, copper_dark,
         top=(9.0, 10.0))
    _box(m, -2.3, 10.3, 19.7, 28.9, z_eave, z_eave + 1.9, copper,
         top=(6.0, 6.0))
    _box(m, -2.3, 10.3, -28.9, -19.7, z_eave, z_eave + 1.9, copper,
         top=(6.0, 6.0))
    # Hipped roof over the west narthex block and the lower side chapels.
    _box(m, -38.3, -29.7, -10.8, 10.8, 15.0, 16.8, copper_dark,
         top=(4.0, 16.0))
    _box(m, -30.8, -6.2, 19.7, 26.9, z_aisle, z_aisle + 2.6, copper,
         top=(19.0, 4.2))
    _box(m, -30.8, -6.2, -26.9, -19.7, z_aisle, z_aisle + 2.6, copper,
         top=(19.0, 4.2))
    # Two shallow barrel-vaulted chapel roofs set inside the east body.
    _barrel_x(m, 16.5, 25.2, 14.0, 3.3, 17.9, (12, 8, 5)[lod],
              copper, z_base)
    _barrel_x(m, 16.5, 25.2, -14.0, 3.3, 17.9, (12, 8, 5)[lod],
              copper, z_base)

    # ---- 7. West bell tower (53 m) with an open belfry ----

    # ---- 7. West bell tower (53 m) with an open belfry ----
    tx, ty = -32.6, 0.0
    _box(m, tx - 5.2, tx + 5.2, ty - 5.2, ty + 5.2, z_base, 31.0, stone)
    _box(m, tx - 5.5, tx + 5.5, ty - 5.5, ty + 5.5, 15.0, 15.9, trim)
    _box(m, tx - 5.5, tx + 5.5, ty - 5.5, ty + 5.5, 30.2, 31.0, trim)
    # Tall shallow belfry-stage shaft, then the open arcade stage.
    _belfry(m, tx, ty, stone, trim, void, bell, lod)
    # Corbelled gallery balustrade around the belfry top.
    _box(m, tx - 5.55, tx + 5.55, ty - 5.55, ty + 5.55, 40.35, 40.75,
         trim)
    if lod <= 1:
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1),
                       (-1, 0), (1, 0), (0, -1), (0, 1)):
            _box(m, tx + sx * 5.22 - 0.18, tx + sx * 5.22 + 0.18,
                 ty + sy * 5.22 - 0.18, ty + sy * 5.22 + 0.18,
                 41.1, 41.85, stone)
        for sy in (-1, 1):
            _box(m, tx - 5.4, tx + 5.4, ty + sy * 5.22 - 0.11,
                 ty + sy * 5.22 + 0.11, 41.85, 42.05, trim)
        for sx in (-1, 1):
            _box(m, tx + sx * 5.22 - 0.11, tx + sx * 5.22 + 0.11,
                 ty - 5.4, ty + 5.4, 41.85, 42.05, trim)
    _cyl(m, tx, ty, 4.6, 41.1, 42.1, 8, trim)
    _dome(m, tx, ty, 4.6, 42.1, 10.5, 12 if lod == 0 else 8,
          7 if lod == 0 else 4, gold)
    _cross(m, tx, ty, 52.6, 1.3, gold, thick=0.36, slant=lod == 0)

    # ---- 8. Doors and west entrance ----
    _box(m, -30.2, -29.6, -3.0, 3.0, z_base + 1.0, 9.0, door)
    _box(m, -27.0, -20.0, 19.5, 20.2, z_base + 1.0, 10.0, door)


if __name__ == "__main__":
    export("alexander-nevsky-sofia", SIZE, build, grade=(0.0, 0.0))
