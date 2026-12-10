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

Round 43S (wave 43S, model-only): the Provencal polychrome is capped at 0.43
linear RGB (warm cream 0.415, dark olive-grey green stone 0.145-0.165, carved
trim 0.430, patinated gilt Virgin 0.400), the striped courses are modelled as
proud dark bands/recessed light bands, every nave/transept/apse opening is a
deep arched reveal with an arch ring and jamb returns, the nave gains two
drummed cupolas beside the crossing drum, the square western belfry carries
tall arched louvered bell openings on all four faces, and the fort terrace
gains a stepped north ramp and battered corner bastions.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_notre_dame_de_la_garde.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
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
        # inward (left-hand) normals for a CCW ring
        n1x, n1y = -e1y / l1, e1x / l1
        n2x, n2y = -e2y / l2, e2x / l2
        den = max(.3, 1 + n1x * n2x + n1y * n2y)
        out.append((px + d * (n1x + n2x) / den, py + d * (n1y + n2y) / den))
    return out


def banded_box(m, x0, x1, y0, y1, z0, z1, light, dark, *, band=1.0,
               phase=0.0, relief=0.04):
    """Stack alternating light/dark masonry courses; dark bands stand proud by
    `relief` so the polychrome reads as real coursed relief, not a flat skin."""
    n = max(1, int(round((z1 - z0) / band)))
    step = (z1 - z0) / n
    for i in range(n):
        dark_i = (i + phase) % 2 == 1
        mat = dark if dark_i else light
        grow = relief if dark_i else 0.0
        m.block((x0 + x1) / 2, (y0 + y1) / 2, z0 + i * step,
                x1 - x0 + 2 * grow, y1 - y0 + 2 * grow, step, mat)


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


def oriented_box(m, cx, cy, ux, uy, z0, z1, length, width, mat):
    """Axis-in-plan box centred on (cx, cy), long axis along (ux, uy)."""
    nx, ny = -uy, ux
    pts = []
    for dl, dw in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)):
        pts.append((cx + ux * length * dl + nx * width * dw,
                    cy + uy * length * dl + ny * width * dw, z0))
    m.prism(pts, [(x, y, z1) for x, y, _ in pts], mat)


def wall_box(m, f, u0, u1, v0, v1, p0, p1, mat):
    """A rectangular prism in wall-face coordinates (u along, v up, p out)."""
    lo = [f(u0, v0, p0), f(u1, v0, p0), f(u1, v1, p0), f(u0, v1, p0)]
    hi = [f(u0, v0, p1), f(u1, v0, p1), f(u1, v1, p1), f(u0, v1, p1)]
    m.prism(lo, hi, mat)


def arch_profile(w, h, ah, n=5):
    """Rectangular shaft closed by a semicircular head, CCW in (u, v)."""
    spring = h - ah
    pts = [(-w / 2, 0.0), (w / 2, 0.0), (w / 2, spring)]
    pts += [(w / 2 * math.cos(math.pi * i / n),
             spring + ah * math.sin(math.pi * i / n)) for i in range(1, n)]
    pts.append((-w / 2, spring))
    return pts


def arch_band_panel(m, ox, oy, zspring, ux, uy, r, thick, depth, mat,
                    segs=6):
    """Semicircular arch band in a vertical tangent plane, extruded outward."""
    nx, ny = ux, uy  # caller passes the outward radial normal as (ux, uy)
    for j in range(segs):
        a0 = math.pi * j / segs
        a1 = math.pi * (j + 1) / segs

        def p(rr, aa, nn):
            return (ox + (-ny) * (rr * math.cos(aa)) + nx * nn,
                    oy + nx * (rr * math.cos(aa)) + ny * nn,
                    zspring + rr * math.sin(aa))
        lo = [p(r, a0, 0.0), p(r, a1, 0.0), p(r + thick, a1, 0.0),
              p(r + thick, a0, 0.0)]
        hi = [(x + nx * depth, y + ny * depth, z) for x, y, z in lo]
        m.prism(lo, hi, mat)


def arched_window(m, cx, cy, z0, w, h, nx, ny, void, trim, *, depth=.24,
                  jw=.20, lod=0, segs=5):
    """Deep arched window: dark pane 0.04 out, jamb returns and an arch ring."""
    f = face(cx, cy, 0, nx, ny)
    spring = z0 + h - w / 2
    prof = arch_profile(w, h, w / 2, segs)
    # dark pane just proud of the wall so it cannot be lost inside the solid
    m.add([f(u, z0 + v, .04) for u, v in prof], [tuple(range(len(prof)))], void)
    if lod >= 2:
        return
    # jambs
    for s in (-1, 1):
        u = s * (w / 2 + jw / 2)
        wall_box(m, f, u - jw / 2, u + jw / 2, z0, z0 + h - w / 2 + .02,
                 0.0, depth, trim)
    # sill
    wall_box(m, f, -w / 2 - jw, w / 2 + jw, z0 - .16, z0 + .02,
             0.0, depth * .92, trim)
    # semicircular arch ring in the wall plane, extruded outward
    arch_band_panel(m, cx, cy, spring, nx, ny, w / 2, jw, depth, trim,
                    segs if lod == 0 else 4)
    # keystone
    wall_box(m, f, -jw * .55, jw * .55, z0 + h - jw * .55, z0 + h + jw * .85,
             0.0, depth + .06, trim)


def rect_window(m, cx, cy, z0, w, h, nx, ny, void, trim, *, depth=.20,
                jw=.18, lod=0, sill=True, hood=False):
    """Rectangle window with jamb returns, sill and an optional hood mould."""
    f = face(cx, cy, 0, nx, ny)
    m.add([f(-w / 2, z0, .04), f(w / 2, z0, .04),
           f(w / 2, z0 + h, .04), f(-w / 2, z0 + h, .04)],
          [(0, 1, 2, 3)], void)
    if lod >= 2:
        return
    for s in (-1, 1):
        u = s * (w / 2 + jw / 2)
        wall_box(m, f, u - jw / 2, u + jw / 2, z0 - .06, z0 + h + .06,
                 0.0, depth, trim)
    if sill:
        wall_box(m, f, -w / 2 - jw, w / 2 + jw, z0 - .18, z0 + .02,
                 0.0, depth * .90, trim)
    wall_box(m, f, -w / 2 - jw, w / 2 + jw, z0 + h, z0 + h + jw,
             0.0, depth * .90, trim)
    if hood and lod == 0:
        wall_box(m, f, -w / 2 - jw * 1.4, w / 2 + jw * 1.4, z0 + h + jw,
                 z0 + h + jw + .14, 0.0, depth + .10, trim)


def louvered_opening(m, cx, cy, z0, w, h, nx, ny, void, trim, dark, *,
                     depth=.30, lod=0, slats=3):
    """Tall arched bell opening with an arched head and dark louvre slats."""
    arched_window(m, cx, cy, z0, w, h, nx, ny, void, trim, depth=depth,
                  jw=.22, lod=lod, segs=5 if lod == 0 else 3)
    if lod >= 2:
        return
    f = face(cx, cy, 0, nx, ny)
    for k in range(slats):
        v = z0 + h * (k + .55) / (slats + .1)
        wall_box(m, f, -w / 2, w / 2, v, v + .11, .12, .18, dark)


def drum_windows(m, cx, cy, z0, z1, r, void, n=8, w=.8, h=1.5):
    for i in range(n):
        a = math.tau * (i + .5) / n
        nx, ny = math.cos(a), math.sin(a)
        f = face(cx + r * nx, cy + r * ny, 0, nx, ny)
        m.add([f(-w / 2, z0, .03), f(w / 2, z0, .03),
               f(w / 2, z1, .03), f(-w / 2, z1, .03)],
              [(0, 1, 2, 3)], void)


def parapet_edge(m, a, b, z, mat, *, wall=0.72, thick=0.46, pitch=1.35,
                 merlon_h=0.55, merlon_t=0.58):
    """Crenellated parapet along one ring edge."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < 0.5:
        return
    ux, uy = dx / length, dy / length
    mx, my = (ax + bx) / 2, (ay + by) / 2
    oriented_box(m, mx, my, ux, uy, z, z + wall, length, thick, mat)
    n = max(1, int(length / pitch))
    step = length / n
    for i in range(n):
        t = (i + .5) * step - length / 2
        oriented_box(m, mx + ux * t, my + uy * t, ux, uy, z + wall,
                     z + wall + merlon_h, step * .46, merlon_t, mat)


def gable_roof(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Pitched roof with the ridge along X (the nave axis)."""
    ym = (y0 + y1) / 2
    verts = [(x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
             (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge)]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 2, 1), (3, 4, 5),
                        (0, 3, 5, 2), (2, 5, 4, 1)], mat)


def tower_face_windows(m, x0, x1, y0, y1, z, void, frame, *, along_x, lod):
    """Two rows of five shallow arcatures on each tower face."""
    for level in (0.30, 0.64):
        zz = z + level * (TOWER_TOP - TERRACE)
        if along_x:
            for i in range(5):
                xx = x0 + (x1 - x0) * (i + .5) / 5
                for yy, out in ((y0, -1), (y1, 1)):
                    arched_window(m, xx, yy, zz, 1.15, 4.4, 0, out, void,
                                  frame, depth=.20, jw=.14, lod=lod)
        else:
            for i in range(5):
                yy = y0 + (y1 - y0) * (i + .5) / 5
                for xx, out in ((x0, -1), (x1, 1)):
                    arched_window(m, xx, yy, zz, 1.15, 4.4, out, 0, void,
                                  frame, depth=.20, jw=.14, lod=lod)


def build(m, lod):
    # Warm Provencal cream limestone (0.415 linear) alternating with dark
    # olive-grey green stone (0.145-0.165) and warm buff fort masonry, all
    # capped at 0.43 linear RGB (CC0 Notre-Dame de la Garde Basilica in
    # Marseille.jpg).
    light = material("Notre-Dame warm cream limestone", (.415, .365, .258), .93)
    dark = material("Notre-Dame green stone band", (.145, .165, .112), .91)
    fort = material("Fort/terrace rubble limestone", (.300, .252, .174), .96)
    trim = material("Carved stone dressings", (.430, .392, .286), .90)
    roof = material("Weathered lead roof", (.140, .145, .138), .82, .10)
    void = material("Window void", (.038, .036, .033), .96)
    gold = material("Patinated gilt copper Virgin", (.400, .292, .098), .36)
    patina = material("Patinated bronze", (.148, .222, .180), .55, .18)
    pink = material("Pink sandstone columns", (.402, .336, .252), .88)
    wood = material("Weathered drawbridge timber", (.135, .098, .062), .94)

    relief = .045 if lod < 2 else 0.0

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

    # battered corner bastions at the apse end (inside the ring)
    for bx, by, ux, uy in ((-23.4, -6.4, -1.0, -0.35),
                           (-23.4, 6.4, -1.0, 0.35)):
        n = 4
        lo = [(bx + ux * dx + (-uy) * dy, by + uy * dx + ux * dy, BASE)
              for dx, dy in ((-1.8, -1.8), (1.8, -1.8), (1.8, 1.8), (-1.8, 1.8))]
        hi = [(bx + ux * dx * .65 + (-uy) * dy * .65,
               by + uy * dx * .65 + ux * dy * .65, TERRACE - .9)
              for dx, dy in ((-1.8, -1.8), (1.8, -1.8), (1.8, 1.8), (-1.8, 1.8))]
        m.prism(lo, hi, fort)
        m.prism([(x, y, TERRACE - .9) for x, y, _ in hi],
                [(x, y, TERRACE - .2) for x, y, _ in hi], trim)

    # stepped, battered buttress courses on the long flanks (kept inside the
    # ring so the fit plan is honest; the outer faces meet the OSM wall line)
    z_base = BASE + 2.2
    courses = ((0.0, 6.4, 2.3, 3.0, 1.55),
               (6.4, 12.8, 2.0, 2.65, 1.38),
               (12.8, TERRACE - BASE - 2.9, 1.65, 2.25, 1.20))
    for x in (-22.0, -14.0, -6.0, 2.0, 10.0):
        for y, out in ((-8.6, -1), (8.6, 1)):
            for z0, z1, w, d, off in courses:
                m.block(x, y - out * off, z_base + z0, w, d, z1 - z0, fort)
            for z0 in (6.4, 12.8):
                m.block(x, y - out * 1.38, z_base + z0 - .10, 1.95, 2.05,
                        .20, trim)
            m.block(x, y - out * 1.18, TERRACE - .7, 2.05, 2.35, .7, trim)
    # arched niches in the terrace wall (west/south flanks)
    if lod == 0:
        def south_y(x):
            return -8.3 - (8.6 - 8.3) * (x + 25.0) / (17.1 + 25.0)

        def north_y(x):
            return 7.9 + (8.6 - 7.9) * (x + 24.9) / (17.2 + 24.9)

        for x in (-19.0, -9.0, 1.0):
            arched_window(m, x, south_y(x) + .34, BASE + 3.0, 2.4, 5.2,
                          0, -1, void, trim, depth=.34, jw=.20, lod=0, segs=4)
        for x in (-19.0, -9.0, 1.0):
            arched_window(m, x, north_y(x) - .34, BASE + 3.0, 2.4, 5.2,
                          0, 1, void, trim, depth=.34, jw=.20, lod=0, segs=4)

    # --- Stepped north entry ramp (terrace podium access) ------------------
    ramp_n = 12 if lod < 2 else 6
    ramp_x0, ramp_x1 = 5.5, 15.5
    for k in range(ramp_n):
        xa = ramp_x0 + (ramp_x1 - ramp_x0) * k / ramp_n
        xb = ramp_x0 + (ramp_x1 - ramp_x0) * (k + 1) / ramp_n
        z = BASE + 2.4 + (TERRACE - BASE - 2.4) * (k + 1) / ramp_n
        m.block((xa + xb) / 2, 7.75, z - .36, xb - xa + .02, 1.10, .36,
                fort if k % 2 else trim)
    # ramp cheek walls, rising with the steps
    for xx in (ramp_x0 - .18, ramp_x1 + .18):
        m.block(xx, 7.75, BASE + 2.2, .32, 1.20, TERRACE - BASE - 2.2, fort)
        m.block(xx, 7.75, TERRACE - .18, .40, 1.28, .18, trim)

    # --- Terrace parapet and fort gate -------------------------------------
    # A crenellated parapet follows the terrace rim; the nave/aisle walls hide
    # it on the flanks, so it reads on the entrance and apse ends.
    rim = offset_ring(RING, .55)
    for i in range(len(rim)):
        parapet_edge(m, rim[i - 1], rim[i], TERRACE, trim)
    # drawbridge gate on the south flank: recessed arch, raised timber bridge,
    # chain slots and a corbelled machicolation above
    gx, gy = -6.0, -8.6
    m.block(gx, gy + .85, .3, 4.7, 1.70, 6.2, fort)
    arched_window(m, gx, gy + .04, .9, 2.5, 4.9, 0, -1, void, trim,
                  depth=.42, jw=.22, lod=lod, segs=5 if lod == 0 else 3)
    for s in (-1, 1):
        m.block(gx + s * 1.48, gy + .19, .9, .34, .30, 5.0, trim)
    # raised drawbridge leaf between its chains
    m.block(gx, gy + .10, 1.05, 2.55, .14, 3.7, wood)
    for s in (-1, 1):
        m.beam((gx + s * 1.05, gy + .12, 4.65),
               (gx + s * 1.35, gy + .16, 6.15), .10, wood)
    m.block(gx, gy + .13, 4.55, 2.85, .22, .22, trim)
    if lod == 0:
        for i in range(7):
            m.block(gx - 2.1 + i * .7, gy + .20, 6.5, .40, .38, .55, trim)
        m.block(gx, gy + .18, 6.5, 4.9, .30, .22, trim)
        m.block(gx, gy + .10, 2.55, .36, .22, 2.1, void)

    # --- Nave and side chapels ---------------------------------------------
    # central vessel, striped courses; the aisle roofs sit against it
    banded_box(m, -25.0, 17.2, -6.0, 6.0, TERRACE, EAVE, light, dark,
               band=1.05, phase=0, relief=relief)
    # aisle walls (lower, striped) and lean-to roofs
    for y0, y1 in ((-8.6, -6.0), (6.0, 8.6)):
        banded_box(m, -25.0, 17.2, y0, y1, TERRACE, AISLE_EAVE, light, dark,
                   band=1.05, phase=1, relief=relief)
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
                arched_window(m, x, y, 22.4, 1.15, 3.7, 0, out, void, trim,
                              depth=.30, jw=.16, lod=lod)
        for x in (-20.0, -12.0, -4.0, 4.0, 12.0):
            for y, out in ((8.6, 1), (-8.6, -1)):
                arched_window(m, x, y, 16.9, 1.45, 3.3, 0, out, void, trim,
                              depth=.30, jw=.16, lod=lod)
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
    # three tall apse windows in deep arched reveals
    if lod < 2:
        for ang in (-math.pi * .36, 0.0, math.pi * .36):
            nx, ny = -math.cos(ang), math.sin(ang)
            cx = apse_x - 2.50 * math.cos(ang) * .98
            cy = 7.60 * math.sin(ang) * .98
            arched_window(m, cx, cy, 18.0, 1.55, 6.4, nx, ny, void, trim,
                          depth=.34, jw=.18, lod=lod)

    # --- Crossing dome (cupola drum + ribbed dome) -------------------------
    drum_z = RIDGE - 1.2
    cylinder(m, -11.0, 0.0, drum_z, 36.0, 4.8, 4.8, 20 if lod == 0 else 12,
             light)
    if lod < 2:
        drum_windows(m, -11.0, 0.0, 33.4, 35.4, 4.82, void,
                     n=10 if lod == 0 else 6)
    cylinder(m, -11.0, 0.0, 36.0, 36.6, 5.2, 5.2, 20 if lod == 0 else 12, trim)
    dome(m, -11.0, 0.0, 36.6, 5.0, 7.8, roof, 20 if lod == 0 else 12,
         7 if lod == 0 else 5)
    # small gold cross at the dome apex
    m.block(-11.0, 0.0, 44.4, .22, .22, 2.1, gold)
    m.block(-11.0, 0.0, 45.0, 1.15, .2, .2, gold)

    # --- Two smaller nave cupolas (multi-domed silhouette) -----------------
    for nx in (-19.5, -3.0):
        z0 = 30.2
        cylinder(m, nx, 0.0, z0, 32.4, 3.05, 3.05,
                 16 if lod == 0 else 10, light)
        cylinder(m, nx, 0.0, 32.4, 32.8, 3.30, 3.30,
                 16 if lod == 0 else 10, trim)
        dome(m, nx, 0.0, 32.8, 3.18, 4.6, roof, 16 if lod == 0 else 10,
             5 if lod == 0 else 3)
        m.block(nx, 0.0, 37.6, .16, .16, 1.2, gold)
        m.block(nx, 0.0, 38.1, .62, .14, .14, gold)
        if lod < 2:
            drum_windows(m, nx, 0.0, 30.9, 32.1, 3.07, void,
                         n=8 if lod == 0 else 5, w=.62, h=1.1)

    # --- Entrance tower (square western belfry) -----------------------------
    tx0, tx1, ty0, ty1 = 17.2, 26.1, -4.6, 4.5
    banded_box(m, tx0, tx1, ty0, ty1, TERRACE, TOWER_TOP, light, dark,
               band=1.0, phase=0, relief=relief)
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
    tower_face_windows(m, tx0, tx1, ty0, ty1, TERRACE, void, trim,
                       along_x=False, lod=lod)
    tower_face_windows(m, tx0, tx1, ty0, ty1, TERRACE, void, trim,
                       along_x=True, lod=lod)
    # tall arched louvered bell openings on all four belfry faces
    for (cx, cy, nx, ny) in ((tx0, 0.0, -1, 0), (tx1, 0.0, 1, 0),
                             (0.0, ty0, 0, -1), (0.0, ty1, 0, 1)):
        ccx = (tx0 + tx1) / 2 if nx == 0 else cx
        ccy = (ty0 + ty1) / 2 if ny == 0 else cy
        louvered_opening(m, ccx, ccy, 44.2, 2.05, 6.6, nx, ny, void, trim,
                         wood, depth=.34, lod=lod, slats=4)
    # great west portal (the NW face, +X end of the tower)
    arched_window(m, tx1, 0.0, TERRACE, 4.8, 10.0, 1, 0, void, trim,
                  depth=.55, jw=.28, lod=lod, segs=5 if lod == 0 else 3)
    m.block(tx1 + .15, 0.0, TERRACE + 10.2, .6, 6.6, 1.0, trim)
    # parapet with corner pinnacles
    m.block((tx0 + tx1) / 2, (ty0 + ty1) / 2, TOWER_TOP - .9,
            tx1 - tx0 + .5, ty1 - ty0 + .5, .9, trim)
    for xx in (tx0, tx1):
        for yy in (ty0, ty1):
            m.block(xx, yy, TOWER_TOP, .9, .9, 2.4, trim)

    # --- Cylindrical campanile (12.5 m): open bell pavilion -----------------
    ccx, ccy = (tx0 + tx1) / 2, (ty0 + ty1) / 2
    z0 = TOWER_TOP + 2.2          # belfry base
    z1 = CAMPANILE_TOP - 3.6      # belfry top / cornice springing
    cylinder(m, ccx, ccy, TOWER_TOP, z0, 3.35, 3.35, 20, trim)
    # set-back dark bell chamber so the colonnade reads as an open pavilion
    cylinder(m, ccx, ccy, z0, z1 + .25, 1.72, 1.72, 20, void)
    cylinder(m, ccx, ccy, z1 + .25, z1 + .40, 1.86, 1.86, 20, trim)
    # continuous sill under the colonnettes
    cylinder(m, ccx, ccy, z0, z0 + .28, 3.22, 3.22, 20, trim)
    ncol = 16 if lod == 0 else (12 if lod == 1 else 8)
    for i in range(ncol):
        a = math.tau * i / ncol
        x = ccx + 3.05 * math.cos(a)
        y = ccy + 3.05 * math.sin(a)
        m.block(x, y, z0 + .28, .60, .60, .26, trim)      # pedestal
        cylinder(m, x, y, z0 + .54, z1 - 1.05, .26, .235,
                 8 if lod == 0 else 6, pink)              # shaft
        m.block(x, y, z1 - 1.05, .64, .64, .17, trim)     # capital
    # arched heads between the colonnettes, one per bay
    if lod < 2:
        for i in range(ncol):
            ang = math.tau * (i + .5) / ncol
            belfry_arch(m, ccx, ccy, ang, z1 - 1.35, .36, .16, .22,
                        trim, 6 if lod == 0 else 4)
        # lintel / spandrel ring above the arches
        cylinder(m, ccx, ccy, z1 - .90, z1, 3.22, 3.22, 20, trim)
    # crowning cornice
    cylinder(m, ccx, ccy, z1, CAMPANILE_TOP - 2.6, 3.25, 3.25, 20, trim)
    # small stone cupola under the statue
    dome(m, ccx, ccy, CAMPANILE_TOP - 2.6, 2.55, 2.6, roof,
         16 if lod == 0 else 10, 5 if lod == 0 else 3)
    cylinder(m, ccx, ccy, CAMPANILE_TOP, CAMPANILE_TOP + .8, .9, .8, 10, trim)

    # --- Gilded Virgin and Child (11.2 m from the campanile top) ----------
    sz = CAMPANILE_TOP
    # patinated bronze crescent under the feet
    cylinder(m, ccx, ccy, sz - .35, sz + .15, 1.7, 1.55, 12, patina)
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
        # slim crown/halo to the cited 11.2 m
        cylinder(m, ccx, ccy, sz + 10.6, sz + 11.2, .80, .72, 12, gold)


def belfry_arch(m, ccx, ccy, ang, zspring, r, thick, depth, mat, segs=6):
    """Arch head between two colonnettes of the circular campanile."""
    nx, ny = math.cos(ang), math.sin(ang)
    ox = ccx + 3.05 * nx
    oy = ccy + 3.05 * ny
    arch_band_panel(m, ox, oy, zspring, nx, ny, r, thick, depth, mat, segs)
    # keystone at the crown
    ux, uy = -ny, nx
    oriented_box(m, ox, oy, ux, uy, zspring + r - .05, zspring + r + .34,
                 .28, .26, mat)


if __name__ == "__main__":
    export("notre-dame-de-la-garde", SIZE, build, grade=(0.0, 0.0))
