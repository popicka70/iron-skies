"""Cathedrale Sainte-Cecile d'Albi, the fortress-like brick Gothic cathedral.

way/260816263 in the pinned France extract (building=cathedral,
amenity=place_of_worship, OSM height=78, wikidata Q94744).  113.5 m long,
35 m wide, 40 m wall height, 30 m vault, 2.5 m walls at the base; the
bell-tower donjon is 78 m and was completed in 1480 (albi-tourisme.fr;
fr.wikipedia).  Built 1282-1480; the 1944 exterior is the standing form.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 69.73 deg towards the east/apse; +Y is the south side).  The
mapped ring is 113.86 x 63.78 m and includes the buttresses and the adjoining
episcopal buildings; the model is the cathedral proper (a tall brick vessel
with round buttress turrets, a polygonal chevet and the west tower) on a
hidden yard slab that fills the ring for the plan check.  Footings 3 m.

Wave 24A model-only polish keeps the exact `size_m` frame, heading and pivot,
the 78.0 m tower apex and the 1944 exterior state.  The flat-topped tower block
with its small lantern becomes the Southern Gothic fortified keep crown: a
battered brick plinth, receding arched shaft stages, a pierced belfry with tall
recessed louvred bays, a corbelled parapet gallery with corner turrets and an
octagonal brick lantern.  The round flank buttresses finish in warm brick caps
instead of pale stone pinnacles; the flanks and chevet gain deep lancet bays
with projecting jambs and pointed brick heads; and the flamboyant south
*Baldaquin* porch portal is added inside the mapped ring.  No footprint,
placement or silhouette datum changes.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (113.864, 63.776)
BASE = -3.0
WEST = -56.9
EAST = 56.9
NAVE_X0, NAVE_X1 = -40.0, 48.0
OUTER = 21.0
WALL_TOP = 40.0
RIDGE = 42.0
TOWER_X, TOWER_Y = -43.0, 16.0
TOWER = 16.0
TOWER_SHAFT_TOP = 60.6
BELFRY_TOP = 69.2
GALLERY_TOP = 71.5
LANTERN_TOP = 78.0

RING = [
    (-32.81, 28.85), (25.52, 11.33), (32.14, 31.36), (50.18, 27.33),
    (43.89, 5.56), (53.28, -0.62), (56.93, -9.93), (54.12, -19.57),
    (45.73, -25.53), (35.11, -25.48), (26.09, -22.85), (23.74, -30.76),
    (20.2, -31.89), (17.86, -30.76), (17.33, -28.55), (-2.4, -22.66),
    (-4.88, -23.99), (-13.44, -21.44), (-14.83, -18.95), (-21.01, -18.06),
    (-18.52, -9.73), (-42.09, -2.5), (-47.23, -2.82), (-49.66, 2.01),
    (-45.93, 6.97), (-54.25, 8.25), (-56.79, 11.1), (-52.43, 25.82),
    (-48.23, 26.5), (-41.05, 22.96), (-41.8, 28.03), (-39.76, 31.11),
    (-36.15, 31.77),
]


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def taper_box(m, x0, y0, x1, y1, z0, z1, inset, mat):
    """Battered course: the top face is inset on every side."""
    m.prism([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
            [(x0 + inset, y0 + inset, z1), (x1 - inset, y0 + inset, z1),
             (x1 - inset, y1 - inset, z1), (x0 + inset, y1 - inset, z1)],
            mat)


def gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    ym = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, ym, z_ridge),
           (x0, ym, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 2, 5)], mat)


def cylinder(m, cx, cy, z0, z1, r, mat, sides=10):
    ring = [(cx + r * math.cos(math.tau * i / sides),
             cy + r * math.sin(math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, z0) for x, y in ring] + [(x, y, z1) for x, y in ring],
          [(i, (i + 1) % sides, sides + (i + 1) % sides, sides + i)
           for i in range(sides)] + [tuple(range(sides)),
                                     tuple(range(sides, 2 * sides))], mat)


def cone(m, cx, cy, z, r, h, mat, sides=8, phase=0.0):
    ring = [(cx + r * math.cos(phase + math.tau * i / sides),
             cy + r * math.sin(phase + math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, z) for x, y in ring] + [(cx, cy, z + h)],
          [(i, (i + 1) % sides, sides) for i in range(sides)]
          + [tuple(reversed(range(sides)))], mat)


def panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def arch_bar(m, a, b, thickness, out, mat):
    """A moulding bar lying on a wall; `out` is its projection from the face."""
    m.beam(a, b, out, mat, depth=thickness, sides=4)


def facet_bar(m, p0, p1, nx, ny, out, thickness, mat):
    """Rectangular bar on an arbitrarily oriented wall facet.

    The bar is embedded 0.03 m in the masonry and projects `out` metres along
    the facet normal, so it bears on the wall instead of floating.
    """
    d = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
    length = math.sqrt(sum(c * c for c in d)) or 1.0
    tx, ty, tz = d[0] / length, d[1] / length, d[2] / length
    # In-plane cross axis chosen so the ring is CCW seen from +t.
    wx = ny * tz
    wy = -nx * tz
    wz = nx * ty - ny * tx
    wl = math.sqrt(wx * wx + wy * wy + wz * wz) or 1.0
    wx, wy, wz = wx / wl, wy / wl, wz / wl

    def ring(p, scale):
        return [
            (p[0] + scale * (s * thickness * 0.5 * wx + e * nx),
             p[1] + scale * (s * thickness * 0.5 * wy + e * ny),
             p[2] + scale * s * thickness * 0.5 * wz)
            for s, e in ((-1, -0.03), (1, -0.03), (1, out), (-1, out))]

    m.prism(ring(p0, 1.0), ring(p1, 1.0), mat)


def pointed_bay_y(m, cx, face_y, sign, z0, width, height, mats,
                  lod, *, out=0.34, bays=2):
    """Recessed flank lancets with projecting jambs, sill and pointed heads.

    The dark glazing sits on the wall face; the masonry frame stands proud, so
    the bays read as real reveals rather than colour panels.  Every bar bears
    on the wall and the sill ties the jambs together.
    """
    dark, brick, brick_light = mats
    gap = 0.34
    lw = (width - gap * (bays - 1)) / bays
    for k in range(bays):
        bx = cx + (k - (bays - 1) / 2) * (lw + gap)
        panel(m, bx, face_y, 1, 0, 0, sign, z0 + 0.25, lw,
              height - 0.25, dark)
        if lod == 2:
            continue
        spring = z0 + height * 0.64
        apex = z0 + height
        # Jamb pilasters, sill and pointed arch ring.
        for s in (-1, 1):
            jx = bx + s * (lw / 2 + 0.15)
            box(m, jx - 0.13, face_y, jx + 0.13,
                face_y + sign * out, z0, spring, brick_light)
        box(m, bx - lw / 2 - 0.30, face_y, bx + lw / 2 + 0.30,
            face_y + sign * out, z0 - 0.22, z0 + 0.08, brick_light)
        steps = 4 if lod == 0 else 3
        for s in (-1, 1):
            a = (bx + s * lw / 2, face_y + sign * out * 0.5, spring)
            for i in range(1, steps + 1):
                t = i / steps
                px = bx + s * lw / 2 * (1 - t)
                pz = spring + (apex - spring) * t
                b = (px, face_y + sign * out * 0.5, pz)
                arch_bar(m, a, b, 0.27, out, brick)
                a = b
    if lod == 0:
        # Hood mould over the pair, with a small keystone.
        box(m, cx - width / 2 - 0.25, face_y, cx + width / 2 + 0.25,
            face_y + sign * (out + 0.05), z0 + height + 0.35,
            z0 + height + 0.62, brick)


def chevet_lancet(m, a, b, nx, ny, z0, h, mats, lod):
    """Pointed lancet on one polygonal chevet facet."""
    dark, brick, brick_light = mats
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    ux, uy = b[0] - a[0], b[1] - a[1]
    l = math.hypot(ux, uy) or 1.0
    ux, uy = ux / l, uy / l
    panel(m, mx + nx * 0.05, my + ny * 0.05, ux, uy, nx, ny,
          z0, min(3.2, l * 0.52), h, dark)
    if lod == 2:
        return
    spring = z0 + h * 0.68
    apex = z0 + h
    hw = min(1.6, l * 0.26)
    out = 0.06
    for s in (-1, 1):
        px = mx + ux * s * (hw + 0.14)
        py = my + uy * s * (hw + 0.14)
        facet_bar(m, (px, py, z0), (px, py, spring), nx, ny, out, 0.18,
                  brick_light)
        facet_bar(m, (px, py, spring), (mx, my, apex), nx, ny, out, 0.18,
                  brick)
    facet_bar(m, (mx - ux * (hw + 0.3), my - uy * (hw + 0.3), z0 - 0.18),
              (mx + ux * (hw + 0.3), my + uy * (hw + 0.3), z0 - 0.18),
              nx, ny, out, 0.20, brick_light)


def belfry_stage(m, cx, cy, half, wall, z0, z1, mats, lod):
    """Pierced belfry stage with real openings and a dark inner chamber."""
    dark, brick, brick_light = mats
    pier = wall
    sill, head = 1.15, 1.05
    # Corner piers and continuous sill/head bands.
    for sx in (-1, 1):
        for sy in (-1, 1):
            x = cx + sx * (half - pier / 2)
            y = cy + sy * (half - pier / 2)
            box(m, x - pier / 2, y - pier / 2, x + pier / 2, y + pier / 2,
                z0, z1, brick)
    box(m, cx - half, cy - half, cx + half, cy + half, z0, z0 + sill,
        brick)
    box(m, cx - half, cy - half, cx + half, cy + half, z1 - head, z1,
        brick_light)
    # Deep dark chamber behind the openings.
    box(m, cx - half + pier + 0.15, cy - half + pier + 0.15,
        cx + half - pier - 0.15, cy + half - pier - 0.15,
        z0 + sill - 0.2, z1 - head + 0.3, dark)
    # Two tall bays on each face, split by a brick mullion.
    mull = 0.72
    for axis in ("y", "x"):
        for sign in (-1, 1):
            if axis == "y":
                face = cy + sign * half
                inner = face - sign * pier
                lo, hi = cx - half + pier, cx + half - pier
                b0, b1 = (cx - mull / 2, cx + mull / 2)
                box(m, b0, min(face, inner), b1, max(face, inner),
                    z0 + sill, z1 - head, brick)
            else:
                face = cx + sign * half
                inner = face - sign * pier
                lo, hi = cy - half + pier, cy + half - pier
                b0, b1 = (cy - mull / 2, cy + mull / 2)
                box(m, min(face, inner), b0, max(face, inner), b1,
                    z0 + sill, z1 - head, brick)
            for u0, u1 in ((lo, b0), (b1, hi)):
                if lod == 0:
                    # Recessed louvre slats, tied into the mullion/pier.
                    n = 5
                    for i in range(n):
                        z = z0 + sill + 0.55 + (z1 - head - z0 - sill - 1.1) * i / (n - 1)
                        if axis == "y":
                            box(m, u0, face - sign * 0.12, u1,
                                face - sign * 0.50, z - 0.05, z + 0.05,
                                brick_light)
                        else:
                            box(m, face - sign * 0.12, u0,
                                face - sign * 0.50, u1, z - 0.05,
                                z + 0.05, brick_light)
                if lod == 0:
                    # Pointed head of the bay, on the outer face.
                    apex = (u0 + u1) / 2
                    spring = z1 - head - 1.9
                    for s, e in ((u0, 1), (u1, -1)):
                        if axis == "y":
                            arch_bar(m, (s, face, spring),
                                     (apex, face, spring + 1.5), 0.24, 0.22,
                                     brick)
                        else:
                            arch_bar(m, (face, s, spring),
                                     (face, apex, spring + 1.5), 0.24, 0.22,
                                     brick)


def tower_crown(m, tx, ty, half, mats, stone, lod):
    """Southern Gothic keep-tower crown: gallery, turrets and lantern."""
    dark, brick, brick_light = mats
    # Corbel table under the gallery: a stepped brick band on the shaft.
    box(m, tx - half - 0.40, ty - half - 0.40, tx + half + 0.40,
        ty + half + 0.40, BELFRY_TOP - 0.55, BELFRY_TOP, brick_light)
    if lod == 0:
        n = 7
        for i in range(n):
            u = tx - half + 0.9 + (2 * half - 1.8) * i / (n - 1)
            for sy in (-1, 1):
                box(m, u - 0.18, ty + sy * (half + 0.05),
                    u + 0.18, ty + sy * (half + 0.45), BELFRY_TOP - 0.85,
                    BELFRY_TOP - 0.55, brick)
            v = ty - half + 0.9 + (2 * half - 1.8) * i / (n - 1)
            for sx in (-1, 1):
                box(m, tx + sx * (half + 0.05), v - 0.18,
                    tx + sx * (half + 0.45), v + 0.18, BELFRY_TOP - 0.85,
                    BELFRY_TOP - 0.55, brick)
    # Gallery deck and continuous coping.
    box(m, tx - half - 0.55, ty - half - 0.55, tx + half + 0.55,
        ty + half + 0.55, BELFRY_TOP, BELFRY_TOP + 0.42, brick)
    box(m, tx - half - 0.48, ty - half - 0.48, tx + half + 0.48,
        ty + half + 0.48, GALLERY_TOP - 0.32, GALLERY_TOP, brick_light)
    if lod <= 1:
        # Open gallery balustrade: posts on all four sides with a top rail.
        rail = 0.22
        n = (5, 3)[lod]
        for sy in (-1, 1):
            for i in range(n):
                u = tx - half + 0.5 + (2 * half - 1.0) * i / (n - 1)
                box(m, u - 0.20, ty + sy * (half + 0.24) - 0.20,
                    u + 0.20, ty + sy * (half + 0.24) + 0.20,
                    BELFRY_TOP + 0.42, GALLERY_TOP - 0.32, brick_light)
            box(m, tx - half - 0.42, ty + sy * (half + 0.24) - rail / 2,
                tx + half + 0.42, ty + sy * (half + 0.24) + rail / 2,
                BELFRY_TOP + 0.75, BELFRY_TOP + 0.97, brick_light)
        for sx in (-1, 1):
            for i in range(n):
                v = ty - half + 0.5 + (2 * half - 1.0) * i / (n - 1)
                box(m, tx + sx * (half + 0.24) - 0.20, v - 0.20,
                    tx + sx * (half + 0.24) + 0.20, v + 0.20,
                    BELFRY_TOP + 0.42, GALLERY_TOP - 0.32, brick_light)
            box(m, tx + sx * (half + 0.24) - rail / 2, ty - half - 0.42,
                tx + sx * (half + 0.24) + rail / 2, ty + half + 0.42,
                BELFRY_TOP + 0.75, BELFRY_TOP + 0.97, brick_light)
    # Four corner turrets with brick caps (they rise from the gallery deck).
    for sx in (-1, 1):
        for sy in (-1, 1):
            x = tx + sx * (half + 0.42)
            y = ty + sy * (half + 0.42)
            cylinder(m, x, y, BELFRY_TOP - 0.2, BELFRY_TOP + 3.4, 1.15,
                     brick, (10 if lod == 0 else 8))
            cylinder(m, x, y, BELFRY_TOP + 3.4, BELFRY_TOP + 3.85, 1.30,
                     brick_light, (10 if lod == 0 else 8))
            cone(m, x, y, BELFRY_TOP + 3.85, 1.22, 1.65, brick,
                 (8 if lod == 0 else 6), math.pi / 8)
            if lod == 0:
                for k in range(4):
                    a = math.tau * k / 4
                    px, py = x + 1.12 * math.cos(a), y + 1.12 * math.sin(a)
                    panel(m, px, py, -math.sin(a), math.cos(a),
                          math.cos(a), math.sin(a), BELFRY_TOP + 0.5,
                          0.38, 2.2, dark)
    # Octagonal brick lantern on the gallery deck, apex 78.0 m.
    r = 3.15
    cylinder(m, tx, ty, GALLERY_TOP - 0.10, LANTERN_TOP - 3.2, r, brick, 8)
    cylinder(m, tx, ty, LANTERN_TOP - 3.2, LANTERN_TOP - 2.7, r + 0.35,
             brick_light, 8)
    if lod <= 1:
        for k in range(8):
            a = math.tau * (k + 0.5) / 8
            px, py = tx + r * math.sin(a), ty + r * math.cos(a)
            panel(m, px, py, math.cos(a), -math.sin(a),
                  math.sin(a), math.cos(a), GALLERY_TOP + 0.45,
                  1.30, 3.9, dark)
            if lod == 0:
                for s in (-1, 1):
                    jx = px + math.cos(a) * s * 0.82
                    jy = py - math.sin(a) * s * 0.82
                    box(m, jx - 0.14, jy - 0.14, jx + 0.14, jy + 0.14,
                        GALLERY_TOP + 0.35, LANTERN_TOP - 3.35, brick_light)
    cone(m, tx, ty, LANTERN_TOP - 2.7, r + 0.30, 1.75, brick, 8,
         math.pi / 8)
    cone(m, tx, ty, LANTERN_TOP - 0.95, 0.26, 0.95, stone, 6, math.pi / 6)


def build(mesh, lod):
    brick = material("Albi brick", (.17, .072, .034), .92)
    brick_dark = material("Albi brick shadow", (.125, .050, .024), .94)
    brick_light = material("Albi brick trim", (.22, .100, .048), .90)
    stone = material("Albi stone", (.58, .52, .43), .92)
    roof = material("Albi roof", (.20, .205, .22), .85)
    dark = material("Albi glazing", (.045, .045, .05), .98,
                    double_sided=True)
    yard = material("Albi yard", (.31, .28, .24), .97)
    m = mesh
    mats = (dark, brick, brick_light)

    # Hidden yard slab on the mapped ring.
    n = len(RING)
    m.add([(x, y, BASE) for x, y in RING] + [(x, y, -0.10) for x, y in RING],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], yard)

    # The tall brick vessel and its roof behind a parapet.  The outer 0.38 m
    # skin is carried only by the buttress turrets, so the flank bays between
    # them are genuinely recessed instead of applied colour panels.
    box(m, NAVE_X0, -(OUTER - 0.38), NAVE_X1, OUTER - 0.38, BASE, WALL_TOP,
        brick)
    box(m, NAVE_X0 - .2, -OUTER - .2, NAVE_X1 + .2, OUTER + .2,
        0.0, 1.2, stone)
    gable_x(m, NAVE_X0, NAVE_X1, -OUTER + .6, OUTER - .6, WALL_TOP - .5,
            RIDGE, roof)
    # brick parapet with a thin stone coping along the wall head
    for y0, y1 in ((-OUTER - .2, -OUTER + .6), (OUTER - .6, OUTER + .2)):
        box(m, NAVE_X0 - .2, y0, NAVE_X1 + .2, y1,
            WALL_TOP - .6, WALL_TOP + .9, brick)
        box(m, NAVE_X0 - .2, y0, NAVE_X1 + .2, y1,
            WALL_TOP + .9, WALL_TOP + 1.2, stone)
    box(m, NAVE_X0 - .2, -OUTER, NAVE_X0 + .6, OUTER,
        WALL_TOP - .6, WALL_TOP + .9, brick)
    box(m, NAVE_X0 - .2, -OUTER, NAVE_X0 + .6, OUTER,
        WALL_TOP + .9, WALL_TOP + 1.2, stone)

    # Polygonal chevet at the east end.
    apse = [(48.0, -18.0), (55.0, -12.0), (56.5, 0.0), (55.0, 12.0),
            (48.0, 18.0)]
    m.add([(x, y, BASE) for x, y in apse] + [(x, y, WALL_TOP - 4.0) for x, y in apse],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)],
          brick)
    for i in range(5):
        a, b = apse[i], apse[(i + 1) % 5]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        ux, uy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ux, uy) or 1.0
        nx, ny = uy / l, -ux / l
        chevet_lancet(m, a, b, nx, ny, 10.0, 21.0, mats, lod)
        # the round buttress between the facets
        if i < 4:
            cylinder(m, b[0] - nx * 1.4, b[1] - ny * 1.4, BASE,
                     WALL_TOP - 3.0, 2.0, stone, 8)

    # West tower: battered plinth, receding shaft stages, pierced belfry.
    tx, ty, half = TOWER_X, TOWER_Y, TOWER / 2
    taper_box(m, tx - half - 0.6, ty - half - 0.6, tx + half + 0.6,
              ty + half + 0.6, BASE, 3.2, 0.6, brick_dark)
    box(m, tx - half - .25, ty - half - .25, tx + half + .25,
        ty + half + .25, 3.2, 4.1, stone)
    box(m, tx - half, ty - half, tx + half, ty + half, BASE,
        TOWER_SHAFT_TOP, brick)
    # Corner buttresses, stopping below the crown.
    for sx in (-1, 1):
        for sy in (-1, 1):
            x = tx + sx * (half - .9)
            y = ty + sy * (half - .9)
            box(m, x - .9, y - .9, x + .9, y + .9, BASE, 44.0, brick_dark)
            box(m, x - .55, y - .55, x + .55, y + .55, 44.0,
                TOWER_SHAFT_TOP - 0.6, brick_dark)
    for z in (20.0, 40.0, 54.0):
        box(m, tx - half - .22, ty - half - .22, tx + half + .22,
            ty + half + .22, z, z + .55, brick_light)
    if lod <= 1:
        # Blind brick arcade on the upper shaft stage.
        for face, sign in (("y", -1), ("y", 1), ("x", -1), ("x", 1)):
            for k in (-2.1, 0.0, 2.1):
                if face == "y":
                    cx0 = tx + k
                    panel(m, cx0, ty + sign * (half + 0.03), 1, 0, 0, sign,
                          46.2, 1.45, 5.6, dark)
                    if lod == 0:
                        for s in (-1, 1):
                            box(m, cx0 + s * 0.83 - 0.12,
                                ty + sign * half, cx0 + s * 0.83 + 0.12,
                                ty + sign * (half + 0.30), 46.0, 51.0,
                                brick_light)
                else:
                    cy0 = ty + k
                    panel(m, tx + sign * (half + 0.03), cy0, 0, 1, sign, 0,
                          46.2, 1.45, 5.6, dark)
                    if lod == 0:
                        for s in (-1, 1):
                            box(m, tx + sign * half, cy0 + s * 0.83 - 0.12,
                                tx + sign * (half + 0.30),
                                cy0 + s * 0.83 + 0.12, 46.0, 51.0,
                                brick_light)

    # Pierced belfry stage (real openings, louvres, dark chamber).
    belfry_stage(m, tx, ty, half - 0.55, 0.95, TOWER_SHAFT_TOP,
                 BELFRY_TOP, mats, lod)
    tower_crown(m, tx, ty, half - 0.55, mats, stone, lod)

    # Round buttress turrets along the nave flanks (the cathedral's most
    # distinctive exterior feature after the tower).
    if lod < 2:
        for x in (-32.0, -20.0, -8.0, 4.0, 16.0, 28.0, 40.0):
            for s in (-1, 1):
                cylinder(m, x, s * (OUTER + 1.2), BASE, WALL_TOP - 3.0,
                         2.1, brick, (10 if lod == 0 else 6))
                if lod == 0:
                    # Warm brick corbel and cap instead of the pale pinnacle.
                    cylinder(m, x, s * (OUTER + 1.2), WALL_TOP - 3.4,
                             WALL_TOP - 3.0, 2.32, brick, 10)
                    cylinder(m, x, s * (OUTER + 1.2), WALL_TOP - 3.0,
                             WALL_TOP - 2.75, 2.22, brick_dark, 10)
                    cone(m, x, s * (OUTER + 1.2), WALL_TOP - 2.75, 2.14,
                         1.55, brick_dark, 8, math.pi / 8)

    # Deep recessed lancet bays between the turrets.
    if lod < 2:
        for x in (-26.0, -14.0, -2.0, 10.0, 22.0, 34.0):
            for s in (-1, 1):
                if s > 0 and x == -26.0:
                    continue  # the Baldaquin porch replaces this south bay
                pointed_bay_y(m, x, s * (OUTER - 0.38), s, 9.0, 3.2, 23.0,
                              mats, lod, out=0.36)
        # west front portal and traceried rose
        panel(m, NAVE_X0 - .05, 0, 0, 1, -1, 0, 0.4, 5.0, 8.0, dark)
        n = (12, 8, 6)[lod]
        cz, r = 18.0, 4.0
        m.add([(NAVE_X0 - .07, r * math.cos(math.tau * i / n),
                cz + r * math.sin(math.tau * i / n)) for i in range(n)],
              [tuple(range(n))], dark)
        for i in range(n):
            a, b = math.tau * i / n, math.tau * (i + 1) / n
            m.beam((NAVE_X0 - .06, r * math.cos(a), cz + r * math.sin(a)),
                   (NAVE_X0 - .06, r * math.cos(b), cz + r * math.sin(b)),
                   .28, stone)

    # The flamboyant south *Baldaquin* porch, seated on the mapped ring.
    if lod < 2:
        px0, px1 = -31.5, -23.5
        pcy = OUTER
        box(m, px0, pcy - 0.4, px1, 25.6, BASE, 13.2, brick)
        # Stepped plinth and projecting gable wall (full thickness, no gaps).
        taper_box(m, px0 - 0.35, pcy - 0.2, px1 + 0.35, 25.95, BASE, 0.8,
                  0.55, brick_dark)
        box(m, px0 - 0.5, 24.5, px1 + 0.5, 25.9, 13.2, 15.2, brick_light)
        gable = [(px0 - 0.7, 24.7, 15.2), (px1 + 0.7, 24.7, 15.2),
                 ((px0 + px1) / 2, 24.7, 22.6),
                 (px0 - 0.7, 25.9, 15.2), (px1 + 0.7, 25.9, 15.2),
                 ((px0 + px1) / 2, 25.9, 22.6)]
        m.add(gable, [(0, 1, 2), (5, 4, 3), (0, 2, 5, 3), (1, 4, 5, 2),
                      (0, 3, 4, 1)], brick)
        # Pale stone raking cornice gives the flamboyant gable its outline.
        if lod == 0:
            for s in (-1, 1):
                a = ((px0 + px1) / 2 + s * (px1 - px0 + 1.4) / 2,
                     25.88, 15.2)
                for i in range(1, 5):
                    t = i / 4
                    b = ((px0 + px1) / 2 + s * (px1 - px0 + 1.4) / 2 * (1 - t),
                         25.88, 15.2 + (22.6 - 15.2) * t)
                    m.beam(a, b, 0.32, stone, depth=0.30, sides=4)
                    a = b
            for i in range(5):
                t = 0.15 + 0.7 * i / 4
                gx = px0 - 0.7 + (px1 - px0 + 1.4) * t
                gz = 15.2 + (22.6 - 15.2) * (1 - abs(2 * t - 1))
                box(m, gx - 0.16, 25.9, gx + 0.16, 26.25, gz,
                    gz + 0.55, brick_light)
            box(m, (px0 + px1) / 2 - 0.18, 25.7,
                (px0 + px1) / 2 + 0.18, 26.1, 22.6, 23.5, stone)
            # Small traceried oculus in the gable tympanum.
            gcx = (px0 + px1) / 2
            gcz = 18.6
            n = 8
            m.add([(gcx + 0.95 * math.cos(math.tau * i / n), 25.95,
                    gcz + 0.95 * math.sin(math.tau * i / n))
                   for i in range(n)], [tuple(range(n))], dark)
            for i in range(n):
                a = math.tau * i / n
                b = math.tau * (i + 1) / n
                m.beam((gcx + 1.0 * math.cos(a), 25.98,
                        gcz + 1.0 * math.sin(a)),
                       (gcx + 1.0 * math.cos(b), 25.98,
                        gcz + 1.0 * math.sin(b)),
                       0.18, stone, depth=0.16, sides=4)
        # Recessed portal with three orders, jamb colonnettes and tympanum.
        cx = (px0 + px1) / 2
        panel(m, cx, 25.61, 1, 0, 0, 1, 0.5, 5.2, 9.2, dark)
        for k, (w, spring) in enumerate(((5.8, 7.4), (6.5, 8.1),
                                         (7.2, 8.8))):
            hw = w / 2
            out = 0.34 - 0.07 * k
            for s in (-1, 1):
                arch_bar(m, (cx + s * hw, 25.9, 0.4),
                         (cx + s * hw, 25.9, spring), 0.30, out,
                         brick_light if k == 0 else brick)
                arch_bar(m, (cx + s * hw, 25.9, spring),
                         (cx, 25.9, spring + hw * 0.86), 0.30, out,
                         brick_light if k == 0 else brick)
        if lod == 0:
            panel(m, cx, 25.9, 1, 0, 0, 1, 10.2, 4.2, 3.6, stone)
            box(m, cx - 0.22, 25.85, cx + 0.22, 26.15, 13.8, 14.6,
                brick_light)
        # Baldaquin canopy on two colonnettes, projected over the portal.
        for s in (-1, 1):
            cylinder(m, cx + s * 2.55, 26.45, 0.8, 13.6, 0.34, brick_light, 8)
        box(m, cx - 3.0, 25.6, cx + 3.0, 26.30, 13.6, 14.35, brick_light)
        if lod == 0:
            for i in range(5):
                gx = cx - 2.3 + 4.6 * i / 4
                box(m, gx - 0.13, 26.30, gx + 0.13, 26.55, 14.35, 14.8,
                    brick)
        # Three steps down to the yard.
        for i, (y1, z1) in enumerate(((25.85, 0.30), (26.00, 0.55),
                                      (26.15, 0.80))):
            box(m, px0 - 0.4 + i * 0.1, 25.45, px1 + 0.4 - i * 0.1, y1,
                BASE, z1, stone)


if __name__ == "__main__":
    export("albi-cathedral", SIZE, build)
