"""Helsinki Cathedral / Tuomiokirkko (spec 0010 R29, Finland batch).

Carl Ludvig Engel's neoclassical cathedral on Senate Square, completed 1852
(after Engel's death the four small domes and details were altered by Ernst
Lohrmann; Wikipedia infobox: completed 1852, architect Engel, later Lohrmann).
OSM way/1542850662 in the pinned Finland extract: a 63.2 x 62.7 m oriented
envelope, 2,712 m2 Greek-cross footprint (26.5 m arms), height tag 59 m from
the square; the model apex is 43.5 m above the terrace top because the model
seats on the terrace grade and the ~10 m granite terrace down to the square
is context, not the landmark (see precincts).

Massing from the photographs (CC0 Daderot front and dome views, CC BY 2.0
Lascar side view, CC BY 4.0 city-museum aerial): Greek cross body with
hipped copper roofs, a six-column Corinthian portico with pediment on every
arm end (the west one facing Senate Square), four square corner towers at the
crossing corners each crowned by a cornice, balustrade and small verdigris
dome, a tall round drum with an engaged colonnade, an arched window band and
a clock, and the big verdigris dome with gilded orb and cross. Twelve zinc
apostle statues line the roofline (read from the front photographs; placed
1849).

1944 state: unchanged since completion (the building survived the war; the
aerial photo c. 1930s and every later photograph show the same silhouette).
Ground: the terrace grade is taken as the model z=0; the granite plinth runs
7 m below it so the building never floats where the sampled terrain dips.

Wave 43T (model-only): the neoclassical white stucco is capped at 0.428
linear RGB and the granite plinth/staircase at 0.16-0.24; the arms are set
back behind four six-column Corinthian porticoes with triangular pediments
and a projecting stylobate, a five-riser granite staircase apron descends
from the west front, every window and door is a deep reveal with jambs, sill
and an arch ring, the attic carries a real balustrade of turned posts, the
drum gains an engaged colonnade between its arched windows, the four corner
pavilions get pilasters, string courses, cornices, drummed verdigris domes
and gilt crosses, and twelve apostle figures stand on the portico-side
balustrade. No footprint, placement or silhouette datum changes.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from gothic import face
from landmark_mesh import export, material
from masonry import section

SIZE = (63.2, 62.7)     # the ring's oriented envelope (model_placement)
BASE = -7.0             # granite plinth footings below the terrace grade
CX, CY = 1.0, 0.0       # crossing (dome) centre in the envelope frame

# way/1542850662 idealised Greek cross in the ring's oriented-envelope frame
# (origin = envelope centre, +X towards the east arm, bearing 62.8 deg);
# arm edges taken from the ring itself (the arms are slightly off-centre).
CROSS = [(-30.6, -13.3), (-12.8, -13.3), (-12.8, -31.35), (14.1, -31.35),
         (14.1, -13.3), (32.55, -13.3), (32.55, 13.3), (14.1, 13.3),
         (14.1, 31.35), (-12.8, 31.35), (-12.8, 13.3), (-30.6, 13.3)]

# The wall body is set back behind the four porticoes (1.8 m at each arm end),
# so the columns and pediments stand inside the OSM ring rather than on it.
BODY = [(-28.8, -13.3), (-12.8, -13.3), (-12.8, -29.55), (14.1, -29.55),
        (14.1, -13.3), (30.75, -13.3), (30.75, 13.3), (14.1, 13.3),
        (14.1, 29.55), (-12.8, 29.55), (-12.8, 13.3), (-28.8, 13.3)]

# Corner-tower centres read from the ring's notched corners.
TOWERS = [(18.3, -17.6), (18.3, 17.6), (-18.3, 17.6), (-18.3, -17.6)]

EAVE = 12.6             # main wall cornice
ROOF_PEAK = 16.4        # arm roof ridges
DOME_APEX = 39.7        # verdigris dome sphere top
CROSS_TOP = 43.5        # gilded cross finial
ARM_HALF = 13.3         # half arm width
PORTICO_HALF = 11.0     # portico / pediment half-width
COLUMN_Z0 = 1.0         # stylobate top (the portico floor)
COLUMN_TOP = 10.2
ATTIC_TOP = EAVE + 1.12


def offset(ring, d):
    """Miter-offset a CCW ring inward by d metres (negative = outward)."""
    out = []
    n = len(ring)
    for i in range(n):
        ax, ay = ring[i - 1]
        px, py = ring[i]
        bx, by = ring[(i + 1) % n]
        e1x, e1y = px - ax, py - ay
        e2x, e2y = bx - px, by - py
        l1 = math.hypot(e1x, e1y)
        l2 = math.hypot(e2x, e2y)
        n1x, n1y = -e1y / l1, e1x / l1
        n2x, n2y = -e2y / l2, e2x / l2
        den = max(.3, 1 + n1x * n2x + n1y * n2y)
        out.append((px + d * (n1x + n2x) / den, py + d * (n1y + n2y) / den))
    return out


def wall_box(m, f, u0, u1, v0, v1, p0, p1, mat):
    """A rectangular prism in wall-face coordinates (u along, v up, p out)."""
    lo = [f(u0, v0, p0), f(u1, v0, p0), f(u1, v1, p0), f(u0, v1, p0)]
    hi = [f(u0, v0, p1), f(u1, v0, p1), f(u1, v1, p1), f(u0, v1, p1)]
    m.prism(lo, hi, mat)


def arc_profile(w, h, segs):
    """Rectangular shaft closed by a semicircular head, CCW in (u, v)."""
    r = w / 2
    spring = h - r
    pts = [(-r, 0.0), (r, 0.0), (r, spring)]
    pts += [(r * math.cos(math.pi * i / segs),
             spring + r * math.sin(math.pi * i / segs)) for i in range(1, segs)]
    pts.append((-r, spring))
    return pts


def reveal(m, f, u, z0, w, h, void, trim, *, depth=.30, jw=.20, lod=0,
           segs=4, arch=True, sill=True, keystone=True):
    """Deep opening: a dark pane proud of the wall, jambs, sill and arch ring
    on separate depth planes so no two same-facing surfaces are coplanar."""
    r = w / 2
    if arch:
        prof = arc_profile(w, h, segs if lod == 0 else 3)
    else:
        prof = [(-r, 0.0), (r, 0.0), (r, h), (-r, h)]
    m.add([f(u + a, z0 + b, .055) for a, b in prof],
          [tuple(range(len(prof)))], void)
    if lod >= 2:
        return
    spring = h - r if arch else h
    for s in (-1.0, 1.0):
        uu = s * (r + jw / 2)
        wall_box(m, f, u + uu - jw / 2, u + uu + jw / 2, z0, z0 + spring + .02,
                 -.06, depth, trim)
    if sill:
        wall_box(m, f, u - r - jw, u + r + jw, z0 - .18, z0 + .02,
                 -.06, depth * .92, trim)
    if arch:
        n = segs if lod == 0 else 2
        for i in range(n):
            a0 = math.pi * i / n
            a1 = math.pi * (i + 1) / n
            m.beam(f(u + r * math.cos(a0), z0 + spring + r * math.sin(a0),
                     depth * .72),
                   f(u + r * math.cos(a1), z0 + spring + r * math.sin(a1),
                     depth * .72), .20, trim)
        if keystone:
            wall_box(m, f, u - jw * .58, u + jw * .58,
                     z0 + spring + r - jw * .35, z0 + spring + r + jw * .95,
                     -.06, depth + .07, trim)
    else:
        wall_box(m, f, u - r - jw, u + r + jw, z0 + h, z0 + h + jw,
                 -.06, depth * .92, trim)


def door(m, f, u, z0, w, h, void, trim, granite, lod):
    """Entrance: a granite surround around a dark arched door leaf."""
    r = w / 2
    wall_box(m, f, u - r - .55, u + r + .55, z0 - .02, z0 + h - r + .02,
             -.05, .36, granite)
    reveal(m, f, u, z0, w, h, void, trim, depth=.34, jw=.24, lod=lod,
           segs=4)
    if lod == 0:
        for k in (-.34, 0.0, .34):
            wall_box(m, f, u + k * w - .05, u + k * w + .05, z0, z0 + h - r,
                     .10, .13, trim)


def pediment(m, f, half, z, rise, stone, trim, depth):
    """Triangular pediment extruded outward from its wall plane."""
    profile = [(-half, z), (half, z), (0.0, z + rise)]
    m.prism([f(u, v, 0.0) for u, v in profile],
            [f(u, v, depth) for u, v in profile], stone)
    for a, b in zip(profile, profile[1:] + profile[:1]):
        m.beam(f(*a, depth), f(*b, depth), .32, trim)


def slim_column(m, x, y, z0, z1, r, mat, trim, lod, sides=8):
    """Engaged colonnette: base, tapered shaft and a square capital."""
    n = sides if lod == 0 else (6 if lod == 1 else 4)
    m.block(x, y, z0, 2.5 * r, 2.5 * r, .20, trim)
    section(m, x, y, ((z0 + .20, r * 1.08), (z0 + .28, r),
                      (z1 - .30, r * .90), (z1 - .18, r * 1.02),
                      (z1 - .02, r * 1.16)), mat, n)
    m.block(x, y, z1 - .02, 2.4 * r, 2.4 * r, .14, trim)


def dome_shell(m, cx, cy, z0, r, h, mat, trim, lod, *, ribs=8, sides=24,
               rings=9):
    """Smooth ribbed dome (own shell so small pavilion domes stay cheap)."""
    n = sides if lod == 0 else (sides * 2 // 3 if lod == 1 else sides // 3)
    nr = rings if lod == 0 else max(4, rings * 2 // 3)
    start = len(m.verts)
    for k in range(nr + 1):
        phi = (math.pi * 0.5) * (k / nr)
        rr = max(.05, r * math.cos(phi) ** .92)
        z = z0 + h * math.sin(phi)
        for i in range(n):
            a = math.tau * i / n
            m.verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
    faces = []
    for k in range(nr):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j,
                          (k + 1) * n + i))
    faces.append(tuple(reversed(range(n))))
    m.add_faces(start, faces, mat, smooth=True)
    if lod < 2:
        nr_rib = ribs if lod == 0 else ribs // 2
        steps = 6 if lod == 0 else 3
        for j in range(nr_rib):
            a = math.tau * j / nr_rib
            path = []
            for k in range(steps + 1):
                phi = (math.pi * 0.5) * (k / steps) * .96
                path.append((cx + r * math.cos(phi) ** .92 * math.cos(a),
                             cy + r * math.cos(phi) ** .92 * math.sin(a),
                             z0 + h * math.sin(phi)))
            for p, q in zip(path, path[1:]):
                m.beam(p, q, .13, trim, depth=.11)


def lantern(m, cx, cy, z0, z1, r, wall, trim, gold, lod, *, cross_h,
            dark=None):
    """Octagonal lantern, gilded orb and cross (top of the dome)."""
    n = 8 if lod < 2 else 6
    section(m, cx, cy, ((z0, r * 1.14), (z0 + .16, r * 1.14),
                        (z0 + .30, r), (z1 - .18, r), (z1, r * 1.24)), wall, n)
    if lod < 2:
        # Open bell-lantern bays: dark panels between the corner piers.
        for i in range(8 if lod == 0 else 4):
            a = math.pi / 8 + math.tau * i / (8 if lod == 0 else 4)
            f = face(cx + r * .98 * math.cos(a), cy + r * .98 * math.sin(a),
                     0.0, math.cos(a), math.sin(a))
            m.add([f(-r * .30, z0 + .42, .03), f(r * .30, z0 + .42, .03),
                   f(r * .30, z1 - .30, .03), f(-r * .30, z1 - .30, .03)],
                  [(0, 1, 2, 3)], dark)
    section(m, cx, cy, ((z1, .30), (z1 + .12, .58), (z1 + .28, .62),
                        (z1 + .40, .28)), gold, 12 if lod == 0 else 8)
    zc = z1 + .40
    m.beam((cx, cy, zc - .08), (cx, cy, zc + cross_h * .72), .22, gold,
           sides=4)
    m.beam((cx - cross_h * .30, cy, zc + cross_h * .52),
           (cx + cross_h * .30, cy, zc + cross_h * .52), .19, gold, sides=4)
    if lod == 0:
        m.beam((cx - cross_h * .14, cy, zc + cross_h * .58),
               (cx + cross_h * .14, cy, zc + cross_h * .58), .12, gold,
               sides=4)


def apostle(m, f, u, z, h, mat, lod):
    """Zinc apostle figure: robe, shoulders, head and one raised arm."""
    n = (6, 5, 4)[lod]
    wall_box(m, f, u - .26 * h / 2.2, u + .26 * h / 2.2, z, z + .62 * h,
             .02, .34, mat)
    m.beam(f(u, z + .10, .20), f(u - .10 * h / 2.2, z + .62 * h, .24),
           .30 * h / 2.2, mat, sides=n, end_width=.40 * h / 2.2)
    m.beam(f(u - .10 * h / 2.2, z + .62 * h, .24),
           f(u - .06 * h / 2.2, z + .80 * h, .26), .18 * h / 2.2, mat,
           sides=n)
    m.beam(f(u - .06 * h / 2.2, z + .80 * h, .26),
           f(u - .05 * h / 2.2, z + .92 * h, .28), .11 * h / 2.2, mat,
           sides=n)
    if lod == 0:
        m.beam(f(u + .10 * h / 2.2, z + .48 * h, .24),
               f(u + .30 * h / 2.2, z + .74 * h, .30), .10 * h / 2.2, mat,
               sides=n)


def gable_roof(m, a, b, y, w, z, peak, roof, seam, *, cross=False, hips=2.0,
               lod=0, rolls=9):
    """Pitched roof with rolls between the ridge and the eave."""
    def place(x, u, v):
        return (u, x, v) if cross else (x, u, v)

    lo = [place(x, y + s * w / 2, z) for x, s in ((a, -1), (b, -1), (b, 1), (a, 1))]
    ra, rb = place(a + hips, y, peak), place(b - hips, y, peak)
    faces = [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)]
    if cross:
        faces = [f[::-1] for f in faces]
    verts = [*lo, ra, rb]
    m.add(verts, (faces[0], faces[2]), roof)
    m.add(verts, (faces[1], faces[3]), roof)
    m.beam(ra, rb, .24, seam)
    n = rolls if lod == 0 else rolls // 2
    if lod < 2 and n:
        for i in range(1, n):
            t = i / n
            x = a + (b - a) * t
            for s in (-1, 1):
                m.beam(place(x, y + s * w / 2, z + .03),
                       place(x + hips * (1 - 2 * t), y, peak + .04), .07, seam)


def balustrade_ring(m, ring, z, wall, trim, lod, *, pitch=1.9, post_h=.62,
                    post=.22):
    """Turned-post balustrade with a top rail along a closed ring."""
    for i in range(len(ring)):
        (ax, ay), (bx, by) = ring[i - 1], ring[i]
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy)
        if ln < .6:
            continue
        ux, uy = dx / ln, dy / ln
        n = max(1, int(ln / (pitch if lod == 0 else pitch * 2.4)))
        step = ln / n
        for k in range(n):
            t = (k + .5) * step
            m.block(ax + ux * t, ay + uy * t, z, post, post, post_h, wall)
        m.beam((ax, ay, z + post_h + .05), (bx, by, z + post_h + .05),
               .26, trim, depth=.34)


def portico_column(m, x, y, z0, h, r, mat, trim, lod):
    """Corinthian portico column: plinth, attic base, shaft and capital."""
    n = (10, 7, 5)[lod]
    m.block(x, y, z0, 2.8 * r, 2.8 * r, .24, trim)
    m.block(x, y, z0 + .24, 2.5 * r, 2.5 * r, .18, trim)
    section(m, x, y, ((z0 + .42, r * 1.12), (z0 + .62, r),
                      (z0 + h - 1.05, r * .84), (z0 + h - .60, r * .97),
                      (z0 + h - .26, r * 1.20)), mat, n)
    m.block(x, y, z0 + h - .26, 2.6 * r, 2.6 * r, .26, trim)


def west_staircase(m, lod, granite, trim):
    """Granite Senate-Square staircase apron descending from the west front."""
    y_half = 11.0
    for k in range(5):
        depth = .56
        x0 = -30.6 - depth * k
        top = .40 - .085 * k
        m.block(x0 - depth / 2, 0.0, -0.24, depth + .02, 2 * y_half,
                top + .24, granite if k % 2 else trim)
    for sy in (-1, 1):
        m.block(-31.9, sy * (y_half + .30), -0.04, 3.0, .62, .92, granite)
        m.block(-31.9, sy * (y_half + .30), .88, 3.1, .72, .16, trim)


def portico(m, lod, c, axis, sign, wall, outer, centre):
    """Six-column Corinthian portico with entablature and triangular pediment."""
    f = (face(outer, centre, 0.0, sign, 0.0) if axis == "x"
         else face(centre, outer, 0.0, 0.0, sign))
    half = PORTICO_HALF
    depth = abs(outer - wall)
    # Stylobate and the projecting step under the columns.
    wall_box(m, f, -half - .9, half + .9, .42, COLUMN_Z0, -depth - .02, .16,
             c.granite)
    wall_box(m, f, -half - .8, half + .8, -.30, .44, -depth - .02, .40,
             c.granite)
    # Six columns on the outer line.
    for i in range(6):
        u = (i - 2.5) * (2 * half - 1.4) / 5
        px, py = f(u, 0.0, depth - .74)[0], f(u, 0.0, depth - .74)[1]
        portico_column(m, px, py, COLUMN_Z0, COLUMN_TOP - COLUMN_Z0, .56,
                       c.wall, c.trim, lod)
    # Entablature and frieze.
    wall_box(m, f, -half - .95, half + .95, COLUMN_TOP, COLUMN_TOP + .75,
             -depth - .02, .20, c.trim)
    wall_box(m, f, -half - 1.05, half + 1.05, COLUMN_TOP + .75,
             COLUMN_TOP + 1.40, -depth - .02, .36, c.wall)
    if lod == 0:
        n = int(2 * half / .80)
        for i in range(n):
            u = -half + (i + .5) * (2 * half) / n
            wall_box(m, f, u - .16, u + .16, COLUMN_TOP - .34,
                     COLUMN_TOP - .02, .16, .28, c.trim)
    # Pediment standing proud of the frieze.
    pediment(m, f, half + 1.05, COLUMN_TOP + 1.40, 3.55, c.wall, c.trim,
             .85 if lod < 2 else .45)
    # Three apostle figures on the attic balustrade, rising above the apex.
    for u in (-11.5, 0.0, 11.5):
        wall_box(m, f, u - .46, u + .46, ATTIC_TOP, ATTIC_TOP + .80,
                 -depth - .06, -depth + .48, c.trim)
        g = (lambda uu, vv, pp, f=f, u=u: f(u + uu, ATTIC_TOP + .80 + vv,
                                           -depth + .22 + pp))
        apostle(m, g, 0.0, 0.0, 2.05, c.trim, lod)


def pavilion(m, lod, c, x, y):
    """Square corner pavilion: pilastered shaft, balustrade, drum and dome."""
    h = 4.8
    m.block(x, y, .40, 2 * h + .5, 2 * h + .5, 1.35, c.granite)
    m.block(x, y, 1.35, 2 * h, 2 * h, 14.4, c.wall)
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(x + sx * h, y + sy * h, 1.35, 1.05, 1.05, 13.6, c.trim)
    for z in (4.9, 9.6):
        m.block(x, y, z, 2 * h + .34, 2 * h + .34, .34, c.trim)
    if lod < 2:
        # One tall arched window on every face plus two lower openings on the
        # two outward faces, so no tower face reads blank.
        out = ((1, 0), (0, 1)) if x > 0 and y > 0 else \
              ((1, 0), (0, -1)) if x > 0 else \
              ((-1, 0), (0, 1)) if y > 0 else ((-1, 0), (0, -1))
        for (nx, ny) in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            f = face(x + nx * h, y + ny * h, 0.0, nx, ny)
            reveal(m, f, 0.0, 9.9, 1.85, 3.5, c.dark, c.trim, depth=.26,
                   jw=.15, lod=lod, segs=4 if lod == 0 else 3)
            if (nx, ny) in out:
                for u in (-2.55, 2.55):
                    reveal(m, f, u, 2.1, 1.35, 2.5, c.dark, c.trim,
                           depth=.24, jw=.13, lod=lod,
                           segs=3 if lod == 0 else 3)
    m.block(x, y, 15.75, 2 * h + .70, 2 * h + .70, .62, c.trim)
    m.block(x, y, 16.37, 2 * h + .12, 2 * h + .12, .86, c.wall)
    sides = 16 if lod == 0 else (10 if lod == 1 else 8)
    section(m, x, y, ((17.23, 4.05), (17.55, 3.75), (20.65, 3.75)),
            c.wall, sides, math.pi / 16)
    section(m, x, y, ((20.65, 3.98), (21.1, 3.98)), c.trim, sides,
            math.pi / 16)
    if lod < 2:
        n = 6 if lod == 0 else 3
        for i in range(n):
            a = math.pi / 6 + math.tau * i / n
            f = face(x + 3.72 * math.cos(a), y + 3.72 * math.sin(a), 0.0,
                     math.cos(a), math.sin(a))
            reveal(m, f, 0.0, 18.0, 1.15, 2.3, c.dark, c.trim, depth=.22,
                   jw=.12, lod=lod, segs=3, sill=False, keystone=False)
    dome_shell(m, x, y, 21.1, 3.9, 4.15, c.verdigris, c.trim, lod,
               ribs=6, sides=16, rings=6)
    lantern(m, x, y, 25.18, 25.95, 1.05, c.wall, c.trim, c.gold, lod,
            cross_h=1.60, dark=c.dark)


def clock_face(m, centre, normal, radius, face_mat, dial, hands, lod):
    """Round clock disk on the drum wall (metres)."""
    cx, cy, cz = centre
    nx, ny, nz = normal
    d = .20
    m.beam((cx - nx * d, cy - ny * d, cz - nz * d), (cx, cy, cz),
           radius * 2, face_mat, sides=(20, 14, 10)[lod])
    m.beam((cx, cy, cz), (cx + nx * .16, cy + ny * .16, cz),
           radius * 2.2, hands, sides=(20, 14, 10)[lod])
    if lod == 0:
        m.beam((cx + nx * .10, cy + ny * .10, cz),
               (cx + nx * .10, cy + ny * .10 + .62, cz + .80), .10, dial,
               sides=4)
        m.beam((cx + nx * .10, cy + ny * .10, cz),
               (cx + nx * .10, cy + ny * .10 + .42, cz + .58), .09, dial,
               sides=4)


def drum_and_dome(m, lod, c):
    """Round drum with an engaged colonnade, window band, clock, dome and cross."""
    sides = 24 if lod == 0 else (16 if lod == 1 else 10)
    section(m, CX, CY, ((12.2, 11.10), (14.10, 10.45)), c.wall, sides)
    section(m, CX, CY, ((14.10, 9.90), (24.30, 9.90)), c.wall, sides)
    ncol = 12 if lod == 0 else (8 if lod == 1 else 6)
    for i in range(ncol):
        a = math.tau * i / ncol
        slim_column(m, CX + 10.30 * math.cos(a), CY + 10.30 * math.sin(a),
                    14.30, 23.85, .40, c.wall, c.trim, lod,
                    sides=8 if lod == 0 else 6)
    if lod < 2:
        nwin = 12 if lod == 0 else 8
        for i in range(nwin):
            a = math.tau * (i + .5) / nwin
            f = face(CX + 9.90 * math.cos(a), CY + 9.90 * math.sin(a), 0.0,
                     math.cos(a), math.sin(a))
            reveal(m, f, 0.0, 15.40, 1.45, 6.30, c.dark, c.trim, depth=.26,
                   jw=.16, lod=lod, segs=4 if lod == 0 else 3, sill=False)
    clock_face(m, (CX - 9.90, CY, 21.6), (-1, 0, 0), 1.45, c.trim, c.dark,
               c.trim, lod)
    section(m, CX, CY, ((24.30, 10.55), (25.10, 10.55)), c.trim, sides)
    section(m, CX, CY, ((25.10, 10.05), (26.20, 10.05)), c.trim, sides)
    if lod == 0:
        for i in range(16):
            a = math.tau * i / 16
            m.block(CX + 10.05 * math.cos(a), CY + 10.05 * math.sin(a),
                    25.10, .28, .28, .95, c.wall)
    dome_shell(m, CX, CY, 26.20, 9.95, DOME_APEX - 26.20, c.verdigris,
               c.trim, lod, ribs=12, sides=32, rings=10)
    # The cross reaches the declared 43.5 m apex exactly (the lantern's orb
    # takes the first 0.4 m above its top ring; the mast covers the rest).
    lantern(m, CX, CY, DOME_APEX - .55, DOME_APEX + .55, 1.15, c.wall,
            c.trim, c.gold, lod,
            cross_h=(CROSS_TOP - (DOME_APEX + .55 + .40)) / .72,
            dark=c.dark)


def build(mesh, lod):
    # Warm whitewash 0.428 / carved trim 0.425, grey granite plinth and
    # staircase 0.16-0.24, patinated verdigris 0.30 and low-gold finials 0.418
    # (all linear RGB, from the CC0 Daderot and CC BY Lascar photographs).
    class Palette:
        pass

    c = Palette()
    c.wall = material("Helsinki warm whitewash", (.420, .410, .388), .92)
    c.trim = material("Helsinki carved stucco trim", (.428, .420, .400), .88)
    c.granite = material("Senate-square granite", (.215, .208, .196), .95)
    c.dark = material("Cathedral deep reveals", (.030, .029, .027), .96,
                      double_sided=True)
    c.verdigris = material("Verdigris domes", (.250, .335, .292), .60, .16)
    c.roof = material("Copper arm roofs", (.232, .310, .272), .68, .12)
    c.seam = material("Copper roof seams", (.262, .345, .300), .64, .14)
    c.gold = material("Patinated gilt finials", (.418, .330, .120), .38, .72)
    m = mesh

    # --- Granite plinth, stepped base courses and the west staircase --------
    prism_ring(m, CROSS, BASE, .42, c.granite)
    prism_ring(m, offset(CROSS, .38), .42, .72, c.granite)
    west_staircase(m, lod, c.granite, c.trim)

    # --- Cross body: granite base course, whitewashed walls, cornice ---------
    prism_ring(m, BODY, .72, 1.95, c.granite)
    prism_ring(m, BODY, 1.95, EAVE, c.wall)
    prism_ring(m, offset(BODY, -.34), EAVE, EAVE + .52, c.trim)
    if lod == 0:
        for i in range(len(BODY)):
            (ax, ay), (bx, by) = BODY[i - 1], BODY[i]
            dx, dy = bx - ax, by - ay
            ln = math.hypot(dx, dy)
            if ln < 1.2:
                continue
            ux, uy = dx / ln, dy / ln
            n = max(1, int(ln / 1.55))
            for k in range(n):
                t = (k + .5) * ln / n
                m.block(ax + ux * t, ay + uy * t, EAVE - .40,
                        .34, .34, .40, c.trim)
    prism_ring(m, offset(BODY, -.06), EAVE + .52, ATTIC_TOP, c.wall)
    if lod == 0:
        balustrade_ring(m, offset(BODY, -.18), ATTIC_TOP, c.wall, c.trim, lod)
    else:
        prism_ring(m, offset(BODY, -.18), ATTIC_TOP, ATTIC_TOP + .43, c.trim)

    # --- Arm roofs with hipped ends and standing seams -----------------------
    gable_roof(m, -28.8, -12.8, 0.0, 2 * ARM_HALF, EAVE, ROOF_PEAK, c.roof,
               c.seam, hips=2.2, lod=lod)
    gable_roof(m, 14.1, 30.75, 0.0, 2 * ARM_HALF, EAVE, ROOF_PEAK, c.roof,
               c.seam, hips=2.2, lod=lod)
    gable_roof(m, 13.3, 29.55, 0.65, 2 * ARM_HALF, EAVE, ROOF_PEAK, c.roof,
               c.seam, cross=True, hips=2.2, lod=lod)
    gable_roof(m, -29.55, -13.3, 0.65, 2 * ARM_HALF, EAVE, ROOF_PEAK, c.roof,
               c.seam, cross=True, hips=2.2, lod=lod)
    # Parapet walls closing the re-entrant corners above the cornice.
    for x, y in TOWERS:
        m.block(x, y, EAVE + .50, 10.2, 10.2, .95, c.wall)

    # --- Four six-column Corinthian porticoes --------------------------------
    portico(m, lod, c, "x", -1.0, -28.8, -30.6, 0.0)
    portico(m, lod, c, "x", 1.0, 30.75, 32.55, 0.0)
    portico(m, lod, c, "y", -1.0, -29.55, -31.35, 0.65)
    portico(m, lod, c, "y", 1.0, 29.55, 31.35, 0.65)

    # --- Doors and windows ---------------------------------------------------
    ends = (("x", -1.0, -28.8, 0.0), ("x", 1.0, 30.75, 0.0),
            ("y", -1.0, -29.55, 0.65), ("y", 1.0, 29.55, 0.65))
    for axis, sign, wall, centre in ends:
        f = (face(wall, centre, 0.0, sign, 0.0) if axis == "x"
             else face(centre, wall, 0.0, 0.0, sign))
        door(m, f, 0.0, COLUMN_Z0, 3.5, 7.0, c.dark, c.trim, c.granite, lod)
        for u in (-7.4, 7.4):
            reveal(m, f, u, 3.9, 2.0, 5.6, c.dark, c.trim, depth=.30, jw=.18,
                   lod=lod, segs=4 if lod == 0 else 3)

    # Arm side walls: two tall arched windows per free stretch (the corner
    # pavilions fill the re-entrant corners, so each arm keeps two per face).
    windows = []
    for x in (-27.2, -24.6):
        windows += [(x, -13.3, 0, -1), (x, 13.3, 0, 1)]
    for x in (25.8, 28.6):
        windows += [(x, -13.3, 0, -1), (x, 13.3, 0, 1)]
    for y in (24.2, 27.2):
        windows += [(-12.8, y, -1, 0), (14.1, y, 1, 0)]
        windows += [(-12.8, -y, -1, 0), (14.1, -y, 1, 0)]
    for x, y, nx, ny in windows:
        reveal(m, face(x, y, 0.0, nx, ny), 0.0, 3.9, 2.1, 5.9, c.dark,
               c.trim, depth=.30, jw=.18, lod=lod,
               segs=4 if lod == 0 else 3)

    # --- Four corner pavilions ----------------------------------------------
    for x, y in TOWERS:
        pavilion(m, lod, c, x, y)

    # --- Central drum, colonnade, dome, lantern and cross --------------------
    drum_and_dome(m, lod, c)


if __name__ == "__main__":
    export("helsinki-cathedral", SIZE, build)
