"""Notre-Dame de la Garde, Marseille — June 1944 (spec 0010, provence-1944).

The pinned PACA extract maps the upper church as way/69137913
(amenity=place_of_worship, building=church, height=13 m, Q975925): a 52.20 x
17.53 m oriented envelope at bearing 305.39 deg, plus the narrower 8.9 x 9.1 m
entrance/porch bay at its NW end.  The basilica stands on the 149 m limestone
hill, raised 13 m by the walls and substructures of Francois I's fort (the
terrace is 162 m MSL).  The square bell tower is 41 m above the terrace, the
cylindrical campanile 12.5 m, and the gilded copper Virgin 11.2 m (fr.wikipedia
"Basilique Notre-Dame-de-la-Garde"; en.wikipedia).  The game's 30 m tile set
samples 147.4 m at the centre and 143.2-148.1 m over the footprint, so the
model carries a 14.5 m fort/terrace substructure and reaches 79.2 m above the
sampled ground (226.6 m MSL, the real summit is 226.7 m).

State: June 1944, before the 22-25 August battle and demolitions.  The
basilica stood; its stonework was hit by bullets during the Liberation and the
mosaics were damaged (restoration 2001-08), but the structure, the tower and
the gilding were intact in June.  The Virgin is gilded copper (gold leaf).

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 305.3932 deg (NW, towards the entrance tower), +Y bearing 35.39 deg
(NE, the side chapels).  The nave runs from x=-25 (SE apse) to x=+17.2; the
tower occupies x=+17.2..+26.1, y=-4.6..+4.5.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_notre_dame_de_la_garde.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (52.20, 17.53)
BASE = -7.0
TERRACE = 14.5
EAVE = 27.5
RIDGE = 31.5
AISLE_EAVE = 23.5
TOWER_TOP = 55.5          # terrace + 41 m
CAMPANILE_TOP = 68.0      # + 12.5 m
STATUE_TOP = 79.2         # + 11.2 m

# OSM ring in the envelope frame (52.20 x 17.53), clockwise or ccw after the
# pipeline's orient(); kept as the main body plus the narrower tower bay.
RING = [
    (-24.9, 7.9), (-25.0, -8.3), (17.1, -8.6), (17.4, -4.6),
    (26.1, -3.9), (26.1, 3.7), (17.5, 4.5), (17.2, 8.6),
]


def offset_ring(ring, d):
    """Miter-offset a CCW ring inward by d metres (positive = inward)."""
    out = []
    for i in range(len(ring)):
        ax, ay = ring[i - 1]
        px, py = ring[i]
        bx, by = ring[(i + 1) % len(ring)]
        e1x, e1y = px - ax, py - ay
        e2x, e2y = bx - px, by - py
        l1, l2 = math.hypot(e1x, e1y), math.hypot(e2x, e2y)
        n1x, n1y = e1y / l1, -e1x / l1
        n2x, n2y = e2y / l2, -e2x / l2
        den = max(.3, 1 + n1x * n2x + n1y * n2y)
        out.append((px + d * (n1x + n2x) / den, py + d * (n1y + n2y) / den))
    return out


def banded_box(m, x0, x1, y0, y1, z0, z1, light, dark, *, band=1.0,
               phase=0.0):
    """Stack alternating light/dark masonry courses (the striped stone)."""
    n = max(1, int(round((z1 - z0) / band)))
    step = (z1 - z0) / n
    for i in range(n):
        mat = light if (i + phase) % 2 == 0 else dark
        m.block((x0 + x1) / 2, (y0 + y1) / 2, z0 + i * step,
                x1 - x0, y1 - y0, step, mat)


def cylinder(m, cx, cy, z0, z1, r0, r1, segs, mat, *, phase=0.0):
    lo = [(cx + r0 * math.cos(phase + math.tau * i / segs),
           cy + r0 * math.sin(phase + math.tau * i / segs), z0)
          for i in range(segs)]
    hi = [(cx + r1 * math.cos(phase + math.tau * i / segs),
           cy + r1 * math.sin(phase + math.tau * i / segs), z1)
          for i in range(segs)]
    m.prism(lo, hi, mat)


def dome(m, cx, cy, z0, radius, height, mat, segs=20, rings=8):
    start = len(m.verts)
    for k in range(rings + 1):
        phi = (math.pi * 0.5) * (k / rings)
        r = radius * math.cos(phi)
        z = z0 + height * math.sin(phi)
        for i in range(segs):
            a = math.tau * i / segs
            m.verts.append((cx + r * math.cos(a), cy + r * math.sin(a), z))
    faces = []
    for k in range(rings):
        row0, row1_ = k * segs, (k + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((row0 + i, row0 + j, row1_ + j, row1_ + i))
    m.add_faces(start, faces, mat, smooth=True)
    return start


def gable_roof(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Pitched roof with the ridge along X (the nave axis)."""
    ym = (y0 + y1) / 2
    verts = [(x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
             (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge)]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 2, 1), (3, 4, 5),
                        (0, 3, 5, 2), (2, 5, 4, 1)], mat)


def arch_recess(m, x, y, z0, w, h, depth, mat, *, face_y=True, outward=1):
    """A dark arched opening on a wall face, as a shallow recess box."""
    # rectangle with a semicircular head, built as a shallow prism
    n = 6
    pts = [(-w / 2, z0), (w / 2, z0), (w / 2, z0 + h - w / 2)]
    pts += [(w / 2 * math.cos(math.pi * i / n),
             z0 + h - w / 2 + w / 2 * math.sin(math.pi * i / n))
            for i in range(1, n)]
    pts += [(-w / 2, z0 + h - w / 2)]
    if face_y:
        lower = [(x + u, y, z) for u, z in pts]
        upper = [(x + u, y + outward * depth, z) for u, z in pts]
    else:
        lower = [(x, y + u, z) for u, z in pts]
        upper = [(x + outward * depth, y + u, z) for u, z in pts]
    m.prism(lower, upper, mat)


def tower_face_windows(m, x0, x1, y0, y1, z, void, frame, *, along_x):
    """Two rows of five arched openings on each tower face."""
    for level in (0.30, 0.64):
        zz = z + level * (TOWER_TOP - TERRACE)
        if along_x:
            for i in range(5):
                xx = x0 + (x1 - x0) * (i + .5) / 5
                for yy, out in ((y0, -1), (y1, 1)):
                    arch_recess(m, xx, yy, zz, 1.15, 4.6, .35, void,
                                face_y=True, outward=out)
        else:
            for i in range(5):
                yy = y0 + (y1 - y0) * (i + .5) / 5
                for xx, out in ((x0, -1), (x1, 1)):
                    arch_recess(m, xx, yy, zz, 1.15, 4.6, .35, void,
                                face_y=False, outward=out)


def build(m, lod):
    # Warm Provencal honey-cream limestone & olive-greenstone bands + warm buff-tan
    # fort masonry (CC0 Notre-Dame de la Garde Basilica in Marseille.jpg).
    light = material("Notre-Dame light limestone", (.37, .285, .145), .93)
    dark = material("Notre-Dame green-grey band", (.072, .086, .062), .91)
    fort = material("Fort/terrace rubble limestone", (.25, .200, .122), .96)
    trim = material("Carved stone dressings", (.43, .340, .185), .90)
    roof = material("Weathered lead roof", (.14, .145, .138), .82, .10)
    void = material("Window void", (.040, .038, .035), .96)
    gold = material("Gilded copper Virgin", (.96, .70, .11), .35, 0.0)
    pink = material("Pink sandstone columns", (.52, .38, .28), .88)

    # --- Fort substructure / terrace (147.4 m -> 161.9 m) -------------------
    # The plan must not exceed the OSM ring: the wall batters inward, and the
    # plinth sits on the ring itself.
    outer = RING
    top = [(x, y, TERRACE) for x, y in offset_ring(RING, .55)]
    bottom = [(x, y, BASE) for x, y in outer]
    m.prism(bottom, top, fort)
    # battered plinth course
    m.prism([(x, y, BASE) for x, y in outer],
            [(x, y, BASE + 2.2) for x, y in offset_ring(RING, .25)], fort)
    # terrace cornice, flush with the ring so no plinth reads as an apron
    m.prism([(x, y, TERRACE - .55) for x, y in RING],
            [(x, y, TERRACE) for x, y in RING], trim)

    # buttresses on the long flanks, kept inside the ring so the fit plan is
    # honest; their outer faces are flush with the OSM wall line
    for x in (-22.0, -14.0, -6.0, 2.0, 10.0):
        for y, out in ((-8.6, -1), (8.6, 1)):
            m.block(x, y - out * 1.2, BASE + 2.2, 1.7, 2.4,
                    TERRACE - BASE - 2.9, fort)
            m.block(x, y - out * 1.1, TERRACE - .7, 2.0, 2.2, .7, trim)
    # arched niches in the terrace wall (west/south flanks)
    if lod == 0:
        for x in (-19.0, -9.0, 1.0):
            arch_recess(m, x, -8.6, BASE + 3.0, 2.4, 5.2, .5, void,
                        face_y=True, outward=1)
        for x in (-19.0, -9.0, 1.0):
            arch_recess(m, x, 8.6, BASE + 3.0, 2.4, 5.2, .5, void,
                        face_y=True, outward=-1)

    # --- Nave and side chapels ---------------------------------------------
    # central vessel, striped courses; the aisle roofs sit against it
    banded_box(m, -25.0, 17.2, -6.0, 6.0, TERRACE, EAVE, light, dark,
               band=1.05, phase=0)
    # aisle walls (lower, striped) and lean-to roofs
    for y0, y1 in ((-8.6, -6.0), (6.0, 8.6)):
        banded_box(m, -25.0, 17.2, y0, y1, TERRACE, AISLE_EAVE, light, dark,
                   band=1.05, phase=1)
        # lean-to from the aisle eave up to the nave wall
        ymid = (y0 + y1) / 2
        m.prism([(-24.8, y0, AISLE_EAVE), (-24.8, y1, AISLE_EAVE),
                 (-24.8, ymid, AISLE_EAVE + 1.7)],
                [(17.0, y0, AISLE_EAVE), (17.0, y1, AISLE_EAVE),
                 (17.0, ymid, AISLE_EAVE + 1.7)], roof)
    # gable roof over the central vessel
    gable_roof(m, -25.0, 17.2, -6.0, 6.0, EAVE, RIDGE, roof)
    # gable end walls (stone triangles) at both ends
    for x in (-25.0, 17.2):
        m.add([(x, -6.0, EAVE), (x, 6.0, EAVE), (x, 0.0, RIDGE)],
              [(0, 1, 2)], light)

    # windows: clerestory in the nave, lower windows in the side chapels
    if lod < 2:
        for x in (-20.5, -14.5, -8.5, -2.5, 3.5, 9.5):
            for y, out in ((6.0, 1), (-6.0, -1)):
                arch_recess(m, x, y, 22.4, 1.15, 3.7, .38, void,
                            face_y=True, outward=out)
        for x in (-20.0, -12.0, -4.0, 4.0, 12.0):
            for y, out in ((8.6, 1), (-8.6, -1)):
                arch_recess(m, x, y, 16.9, 1.45, 3.3, .38, void,
                            face_y=True, outward=out)
    # rose window on the entrance front, below the first arcature stage
    if lod < 2:
        n = 14 if lod == 0 else 8
        for x, r, mat in ((26.10, 1.62, trim), (26.22, 1.34, void)):
            m.prism([(x, r * math.cos(math.tau * i / n),
                      (25.0 + 1.45) + r * math.sin(math.tau * i / n))
                     for i in range(n)],
                    [(x + .22, r * math.cos(math.tau * i / n),
                      (25.0 + 1.45) + r * math.sin(math.tau * i / n))
                     for i in range(n)], mat)

    # --- Apse (SE end) ------------------------------------------------------
    apse_x = -25.0
    pts = [(apse_x, -6.0)]
    for i in range(13):
        a = -math.pi / 2 + math.pi * i / 12
        pts.append((apse_x - 2.5 * math.cos(a), 7.6 * math.sin(a)))
    pts.append((apse_x, 6.0))
    m.prism([(x, y, TERRACE) for x, y in pts],
            [(x, y, EAVE) for x, y in pts], light)
    # apse half-dome roof
    half = [(apse_x - 2.5 * math.cos(-math.pi / 2 + math.pi * i / 10),
             7.6 * math.sin(-math.pi / 2 + math.pi * i / 10), EAVE)
            for i in range(11)]
    apex = (apse_x, 0.0, RIDGE - .3)
    start = len(m.verts)
    m.verts.extend(half)
    m.verts.append(apex)
    ai = len(half)
    m.add_faces(start, [(i, i + 1, ai) for i in range(10)] + [(10, 0, ai)], roof)

    # --- Crossing dome ------------------------------------------------------
    drum_z = RIDGE - 1.2
    cylinder(m, -11.0, 0.0, drum_z, 36.0, 4.8, 4.8, 20 if lod == 0 else 12,
             light)
    cylinder(m, -11.0, 0.0, 36.0, 36.6, 5.2, 5.2, 20 if lod == 0 else 12, trim)
    dome(m, -11.0, 0.0, 36.6, 5.0, 7.8, roof, 20 if lod == 0 else 12,
         7 if lod == 0 else 5)
    # small gold cross at the dome apex
    m.block(-11.0, 0.0, 44.4, .22, .22, 2.1, gold)
    m.block(-11.0, 0.0, 45.0, 1.15, .2, .2, gold)

    # --- Entrance tower -----------------------------------------------------
    tx0, tx1, ty0, ty1 = 17.2, 26.1, -4.6, 4.5
    banded_box(m, tx0, tx1, ty0, ty1, TERRACE, TOWER_TOP, light, dark,
               band=1.0, phase=0)
    # corner buttresses / pilasters
    for xx in (tx0, tx1):
        for yy in (ty0, ty1):
            m.block(xx, yy, TERRACE, 1.0, 1.0, TOWER_TOP - TERRACE - 1.2,
                    trim)
    # string courses
    for z in (TERRACE + 13.5, TERRACE + 27.0, TOWER_TOP - 1.0):
        m.block((tx0 + tx1) / 2, (ty0 + ty1) / 2, z,
                tx1 - tx0 + .7, ty1 - ty0 + .7, .55, trim)
    # two stages of five arcatures on each face
    if lod < 2:
        tower_face_windows(m, tx0, tx1, ty0, ty1, TERRACE, void, trim,
                           along_x=False)
        tower_face_windows(m, tx0, tx1, ty0, ty1, TERRACE, void, trim,
                           along_x=True)
    # great west portal (the NW face, +X end of the tower)
    arch_recess(m, tx1, 0.0, TERRACE, 4.8, 10.0, .6, void,
                face_y=False, outward=1)
    m.block(tx1 + .15, 0.0, TERRACE + 10.2, .6, 6.6, 1.0, trim)
    # parapet with corner pinnacles
    m.block((tx0 + tx1) / 2, (ty0 + ty1) / 2, TOWER_TOP - .9,
            tx1 - tx0 + .5, ty1 - ty0 + .5, .9, trim)
    for xx in (tx0, tx1):
        for yy in (ty0, ty1):
            m.block(xx, yy, TOWER_TOP, .9, .9, 2.4, trim)

    # --- Cylindrical campanile (12.5 m) ------------------------------------
    ccx, ccy = (tx0 + tx1) / 2, (ty0 + ty1) / 2
    cylinder(m, ccx, ccy, TOWER_TOP, TOWER_TOP + 2.2, 3.35, 3.35, 20, trim)
    cylinder(m, ccx, ccy, TOWER_TOP + 2.2, CAMPANILE_TOP - 3.4, 2.75, 2.75,
             20, light)
    ncol = 16 if lod == 0 else 10
    for i in range(ncol):
        a = math.tau * i / ncol
        x = ccx + 3.05 * math.cos(a)
        y = ccy + 3.05 * math.sin(a)
        cylinder(m, x, y, TOWER_TOP + 2.0, CAMPANILE_TOP - 3.6, .34, .30,
                 6 if lod == 0 else 4, pink)
    cylinder(m, ccx, ccy, CAMPANILE_TOP - 3.6, CAMPANILE_TOP - 2.6,
             3.25, 3.25, 20, trim)
    # small stone cupola under the statue
    dome(m, ccx, ccy, CAMPANILE_TOP - 2.6, 2.55, 2.6, roof,
         16 if lod == 0 else 10, 5 if lod == 0 else 3)
    cylinder(m, ccx, ccy, CAMPANILE_TOP, CAMPANILE_TOP + .8, .9, .8, 10, trim)

    # --- Gilded Virgin and Child (11.2 m from the campanile top) ----------
    sz = CAMPANILE_TOP
    # robe: tapered body, 7.5 m
    cylinder(m, ccx, ccy, sz, sz + 7.5, 1.78, 1.02, 12 if lod == 0 else 8, gold)
    # shoulders and head, 1.8 + 1.3 m
    cylinder(m, ccx, ccy, sz + 7.5, sz + 9.3, 1.12, .80, 10 if lod == 0 else 6,
             gold)
    m.add([(ccx + .62 * math.cos(math.tau * i / 10),
            ccy + .62 * math.sin(math.tau * i / 10), sz + 9.3)
           for i in range(10)]
          + [(ccx, ccy, sz + 10.6)],
          [(i, (i + 1) % 10, 10) for i in range(10)], gold)
    # child held on the left arm
    cylinder(m, ccx + 1.1, ccy + .55, sz + 5.4, sz + 7.6, .48, .40,
             6 if lod == 0 else 4, gold)
    m.add([(ccx + 1.1 + .36 * math.cos(math.tau * i / 6),
            ccy + .55 + .36 * math.sin(math.tau * i / 6), sz + 7.6)
           for i in range(6)]
          + [(ccx + 1.1, ccy + .55, sz + 8.4)],
          [(i, (i + 1) % 6, 6) for i in range(6)], gold)
    if lod == 0:
        # crescent under the feet and a slim crown/halo to the cited 11.2 m
        cylinder(m, ccx, ccy, sz - .35, sz + .15, 1.7, 1.55, 12, gold)
        cylinder(m, ccx, ccy, sz + 10.6, sz + 11.2, .80, .72, 12, gold)


if __name__ == "__main__":
    export("notre-dame-de-la-garde", SIZE, build, grade=(0.0, 0.0))
