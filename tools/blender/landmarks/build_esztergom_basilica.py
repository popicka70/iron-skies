"""Esztergom Basilica on Castle Hill (spec 0010 R24).

The Hungarian primatial see church (way/77102132 in the pinned Hungary
extract): a 120 x 45 m classicist bar (Wikipedia infobox: 118 m long,
49 m wide, built 1822-1869 by Kuehnel/Packh/Hild) with transept arms and
two annex tabs mapped in the OSM ring, a 33.5 m domed crossing, the
columned portico and the two side towers with small domes at the
east-northeast facade (Wikipedia: "main facade faces east"), and the
castle-hill enclosure wall zigzagging below the apse end as context.
Heights: dome cross 100 m above the outside (Wikipedia/VisitEsztergom),
side-tower domes read from photograph proportions (estimated ~36 m).
1944 state: the intact 1869 form; the bombing damage Wikipedia records
for the colonnade and cupola was repaired in the post-war restoration,
so the 1944 silhouette equals the modelled one (Fortepan 132050, 1940).

Ground: the sampled terrain (HeightSource, hungary-slovakia-1944) is flat
(+/-3 m) under the bar and falls to -15 m west under the hill slope, so
the church seats on footings 12 m below its centre grade and the context
wall follows the fitted west-slope plane z = 0.35x + 9.8.

Wave 43W (model-only polish, no placement change): the chalky white shell
becomes weathered warm limestone and plaster capped at <= 0.43 linear RGB
with a battered, dressed-stone podium down the hill slope; the facade gets
a true octastyle Corinthian portico (eight fluted shafts, capitals,
entablature and a sculpted pediment tympanum) on a stepped stylobate; the
twin campaniles gain corner pilasters, string courses, paired louvred
belfry arches, clock dials and patina lantern crowns; the 33.5 m drum is
ringed by paired engaged Classical columns between arched windows; and the
crossing dome and lantern are weathered green-patina copper. Footprint,
heading, origin and the 100 m apex are unchanged.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from gothic import face
from landmark_mesh import export, material
from masonry import figure, pediment, section

SIZE = (120.1, 97.3)         # the ring's oriented envelope (model_placement)
BASE = -12.0                 # footings; ground -4..+3 m under the bar
EAVE = 12.0
PODIUM = 3.0                 # top of the dressed-stone podium

# way/77102132 in the ring's oriented-envelope frame (origin = envelope
# centre, +X towards the ENE facade, bearing 45.1 deg), metres.
RING = [(-60.0, 21.7), (-60.0, -23.3), (21.7, -23.2), (21.7, -26.7),
        (21.7, -33.7), (21.7, -36.7), (20.4, -38.2), (20.9, -47.5),
        (22.6, -48.7), (32.1, -48.4), (33.9, -46.4), (33.8, -37.5),
        (32.4, -36.7), (32.4, -33.8), (32.4, -26.8), (32.4, -23.2),
        (60.0, -23.3), (60.0, -14.0), (60.0, 1.5), (60.0, 21.8),
        (32.2, 21.9), (32.1, 24.8), (32.2, 32.0), (32.2, 35.5),
        (33.8, 36.9), (34.0, 46.8), (31.5, 48.7), (21.6, 48.5),
        (19.7, 46.6), (19.7, 37.2), (21.0, 35.5), (21.2, 32.2),
        (21.1, 25.0), (21.0, 21.5)]

DOME_X = 27.0                # crossing centre (transept tabs span x 20..34)
DRUM_R = 16.75               # Wikipedia: dome diameter 33.5 m outer
DRUM_TOP = 78.0
APEX = 100.0                 # cross above the dome sphere (Wikipedia)


def signed_area(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
               - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring))) * .5


def offset_ring(ring, d):
    """Miter-offset a closed ring outward by d metres (either winding)."""
    s = 1.0 if signed_area(ring) > 0 else -1.0
    out = []
    n = len(ring)
    for i in range(n):
        ax, ay = ring[i - 1]
        px, py = ring[i]
        bx, by = ring[(i + 1) % n]
        e1x, e1y = px - ax, py - ay
        e2x, e2y = bx - px, by - py
        l1, l2 = math.hypot(e1x, e1y), math.hypot(e2x, e2y)
        n1x, n1y = s * e1y / l1, -s * e1x / l1
        n2x, n2y = s * e2y / l2, -s * e2x / l2
        den = max(.3, 1 + n1x * n2x + n1y * n2y)
        out.append((px + d * (n1x + n2x) / den,
                    py + d * (n1y + n2y) / den))
    return out


def ring_stage(m, ring, z0, z1, mat):
    n = len(ring)
    v = [(x, y, z0) for x, y in ring] + [(x, y, z1) for x, y in ring]
    f = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    f += [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    m.add(v, f, mat)


def slim_column(m, x, y, z0, h, r, shaft, trim, lod, *, sides=None):
    """A light Classical column: base, tapered shaft, capital and abacus."""
    n = sides or (10, 8, 6)[lod]
    section(m, x, y, [(z0, r * 1.30), (z0 + r * 0.45, r * 1.16),
                      (z0 + r * 0.9, r), (z0 + h - r * 1.05, r * 0.84),
                      (z0 + h - r * 0.5, r * 0.94),
                      (z0 + h - r * 0.2, r * 1.20)], shaft, n)
    m.block(x, y, z0 + h - r * 0.20, r * 2.6, r * 2.6, r * 0.22, trim)
    if lod == 0:
        # acanthus collar and volute blocks suggest the Corinthian capital
        for i in range(4):
            a = math.tau * i / 4
            m.block(x + math.cos(a) * r * 0.75, y + math.sin(a) * r * 0.75,
                    z0 + h - r * 0.72, r * 0.62, r * 0.62, r * 0.42, trim)


def light_window(m, f, u, z0, w, h, dark, trim, lod, *, arch=True):
    """Recessed opening with a thin stone frame (cheap enough for the drum)."""
    hw = w / 2
    if arch:
        n = (7, 4, 3)[lod]
        pts = [(-hw, 0), (hw, 0), (hw, h - hw)]
        pts += [(hw * math.cos(a), h - hw + hw * math.sin(a))
                for a in (math.pi * i / (2 * n) for i in range(n + 1))]
        pts += [(-hw, h - hw)]
    else:
        pts = [(-hw, 0), (hw, 0), (hw, h), (-hw, h)]
    m.add([f(u + x, z0 + y, .05) for x, y in pts],
          [tuple(range(len(pts)))], dark)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        m.beam(f(u + a[0], z0 + a[1], .12), f(u + b[0], z0 + b[1], .12),
               .17, trim)
    if lod == 0:
        m.beam(f(u, z0, .13), f(u, z0 + h * 0.58, .13), .08, trim)
        m.beam(f(u - hw * .6, z0 + h * .58, .13), f(u + hw * .6, z0 + h * .58, .13),
               .07, trim)


def podium(m, lod, c, ring):
    """Battered dressed-stone podium with proud course bands and a moulded cap."""
    bands = [(-11.0, 0.08), (-8.2, 0.16), (-5.4, 0.24), (-2.6, 0.32),
             (0.2, 0.40), (2.2, 0.48)]
    for z, out in bands:
        ring_stage(m, offset_ring(ring, out), z, z + 0.55, c.trim)
    ring_stage(m, offset_ring(ring, 0.58), PODIUM - 0.5, PODIUM, c.trim)
    if lod == 0:
        # rusticated joints on the visible west/hill face (sparse)
        for z, out in bands[:3]:
            o = offset_ring(ring, out + 0.02)
            for i in range(0, len(o), 7):
                x, y = o[i]
                m.block(x, y, z, 0.26, 0.26, 0.55, c.wall)


def central_dome(m, lod, c):
    """Tall drum ringed by paired columns, patina cupola, lantern and cross."""
    sides = (48, 24, 12)[lod]
    # attic base ring and the paired-column order
    c.round_stage(DOME_X, 0.0, [(18.0, DRUM_R + 1.5), (21.0, DRUM_R + 1.2),
                                (24.0, DRUM_R + 0.9)], c.plaster, sides)
    c.round_stage(DOME_X, 0.0, [(24.0, DRUM_R + 0.9), (DRUM_TOP - 2.2,
                                                       DRUM_R + 0.9)],
                  c.plaster, sides)
    if lod == 0:
        bays = 12
        step = math.tau / bays
        for i in range(bays):
            a = i * step
            for s in (-1, 1):
                aa = a + s * step * 0.17
                px = DOME_X + math.cos(aa) * (DRUM_R + 1.15)
                py = math.sin(aa) * (DRUM_R + 1.15)
                slim_column(m, px, py, 26.5, 45.0, 0.62, c.trim, c.trim, lod)
            # paired-column drum: tall arched window between each pair
            rf = (DRUM_R + 0.9) * math.cos(math.pi / sides)
            fi = face(DOME_X + math.cos(a) * (rf + 0.02),
                      math.sin(a) * (rf + 0.02), 0,
                      math.cos(a), math.sin(a))
            light_window(m, fi, 0.0, 38.0, 3.2, 14.0, c.dark, c.trim, lod)
            light_window(m, fi, 0.0, 57.0, 2.4, 9.0, c.dark, c.trim, lod)
        # entablature and cornice ring
        c.round_stage(DOME_X, 0.0, [(71.5, DRUM_R + 1.35),
                                    (73.2, DRUM_R + 1.65),
                                    (74.4, DRUM_R + 1.45)], c.trim, sides)
    else:
        rf = (DRUM_R + 0.9) * math.cos(math.pi / sides)
        for i in range(8):
            a = math.tau * i / 8
            fi = face(DOME_X + math.cos(a) * (rf + 0.02),
                      math.sin(a) * (rf + 0.02), 0,
                      math.cos(a), math.sin(a))
            light_window(m, fi, 0.0, 42.0, 3.2, 14.0, c.dark, c.trim, lod)
    c.round_stage(DOME_X, 0.0, [(DRUM_TOP - 2.2, DRUM_R + 1.15),
                                (DRUM_TOP - 1.0, DRUM_R + 1.45),
                                (DRUM_TOP + 1.0, DRUM_R + 1.45)], c.trim, sides)
    # weathered green-patina copper cupola with radial ribs
    z0 = DRUM_TOP
    n_rings, n_segs = (13, 10, 6)[lod], (26, 20, 14)[lod]
    prof = []
    for k in range(n_rings + 1):
        t = k / n_rings
        ang = t * math.pi * 0.5
        prof.append((16.75 * math.sin(ang),
                     max(0.25, (DRUM_R + 1.1) * math.cos(ang) ** 0.92)))
    section(m, DOME_X, 0.0, [(z0 + dz, r) for dz, r in prof], c.patina, n_segs)
    if lod < 2:
        for k in range(9 if lod == 0 else 7):
            a = math.tau * k / (9 if lod == 0 else 7)
            path = [(DOME_X + max(0.22, r) * 1.012 * math.cos(a),
                     max(0.22, r) * 1.012 * math.sin(a), z0 + dz)
                    for dz, r in prof[:-1]]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.16 if lod == 0 else 0.20, c.patina_dark,
                       depth=0.14)
    top = z0 + 16.75
    # lantern: octagonal drum with open arches, small patina cap and a cross
    section(m, DOME_X, 0.0, [(top - 1.5, 3.4), (top - 0.7, 3.1),
                             (top + 1.6, 2.9)], c.plaster, (12, 8, 6)[lod])
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8
            fi = face(DOME_X + math.cos(a) * 2.95, math.sin(a) * 2.95, 0,
                      math.cos(a), math.sin(a))
            light_window(m, fi, 0.0, top - 0.3, 1.4, 2.6, c.dark, c.trim, lod)
    section(m, DOME_X, 0.0, [(top + 1.6, 3.3), (top + 2.0, 3.0),
                             (top + 3.3, 1.7), (top + 4.2, 0.6),
                             (top + 4.7, 0.15)], c.patina, (16, 10, 6)[lod])
    m.beam((DOME_X, 0.0, top + 4.4), (DOME_X, 0.0, APEX), .28, c.trim, sides=6)
    m.beam((DOME_X - 0.85, 0.0, APEX - 1.0), (DOME_X + 0.85, 0.0, APEX - 1.0),
           .20, c.trim, sides=4)


def campanile(m, lod, c, x, y, sign):
    """Twin neoclassical campanile with clock stage and patina lantern."""
    w = 10.0
    c.stage(x, y, w, w, BASE, 26.0, corners=False)
    if lod < 2:
        for z in (5.0, 11.0, 17.5, 23.5):
            m.block(x, y, z, w + 0.55, w + 0.55, 0.55, c.trim)
    if lod == 0:
        # corner pilasters and framed belfry/clock openings
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(x + sx * 4.6, y + sy * 4.6, 1.0, 0.9, 0.9, 24.0,
                        c.trim)
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            fi = face(x + nx * (w / 2 + 0.02), y + ny * (w / 2 + 0.02), 0,
                      nx, ny)
            light_window(m, fi, -1.45, 4.2, 1.6, 6.6, c.dark, c.trim, lod)
            light_window(m, fi, 1.45, 4.2, 1.6, 6.6, c.dark, c.trim, lod)
            light_window(m, fi, -1.9, 21.8, 1.7, 5.8, c.dark, c.trim, lod)
            light_window(m, fi, 1.9, 21.8, 1.7, 5.8, c.dark, c.trim, lod)
            # clock dial: pale stone ring with dark hands
            cx_, cy_, _ = fi(0.0, 0, 0.20)
            if abs(nx) > abs(ny):
                m.block(cx_, cy_, 17.6, 0.24, 3.0, 3.0, c.trim)
            else:
                m.block(cx_, cy_, 17.6, 3.0, 0.24, 3.0, c.trim)
            if lod == 0:
                m.beam(fi(0, 19.1, 0.36), fi(0, 19.1, 0.36), .10, c.dark)
                m.beam(fi(0, 19.1, 0.36), fi(0.9, 19.1, 0.36), .10, c.dark)
    c.stage(x, y, w + 0.9, w + 0.9, 26.0, 27.2, corners=False)
    c.round_stage(x, y, [(27.2, 6.0), (28.4, 5.4)], c.trim, (12, 8, 6)[lod])
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8
            fi = face(x + math.cos(a) * 5.5, y + math.sin(a) * 5.5, 0,
                      math.cos(a), math.sin(a))
            light_window(m, fi, 0.0, 27.4, 1.3, 2.6, c.dark, c.trim, lod)
    # patina dome, lantern and cross to the unchanged ~38 m tower apex
    section(m, x, y, [(28.4, 5.4), (30.4, 4.9), (32.2, 3.0), (33.4, 1.2),
                      (34.0, 0.2)], c.patina, (16, 10, 6)[lod])
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            m.beam((x + 5.0 * math.cos(a), y + 5.0 * math.sin(a), 28.7),
                   (x + 0.4 * math.cos(a), y + 0.4 * math.sin(a), 33.6),
                   0.12, c.patina_dark, depth=0.10)
        m.block(x, y, 33.0, 1.6, 1.6, 1.4, c.trim)
        m.beam((x, y, 34.2), (x, y, 38.0), .16, c.trim, sides=6)


def facade(m, lod, c):
    """Octastyle Corinthian portico with a sculpted pediment tympanum."""
    # solid stylobate carried back into the facade wall, with the entrance stair
    m.block(63.5, 0.0, -6.0, 7.6, 21.0, PODIUM + 6.0, c.trim)
    m.block(63.2, 0.0, PODIUM - 0.3, 8.2, 22.0, 0.55, c.trim)
    if lod < 2:
        for i in range(4):
            m.block(67.3 + (i + 0.5) * 1.15, 0.0, PODIUM - 0.7 * (i + 1),
                    1.15, 18.0, 0.7, c.trim)
        for i in range(8):
            y = -10.5 + i * 3.0
            m.block(64.8, y, PODIUM + 0.25, 1.6, 1.6, 0.32, c.trim)
            slim_column(m, 64.8, y, PODIUM + 0.55, 9.6, 0.70, c.plaster,
                        c.trim, lod)
        # entablature: architrave, frieze and cornice
        m.block(63.6, 0.0, PODIUM + 10.15, 3.7, 23.6, 0.95, c.trim)
        m.block(63.9, 0.0, PODIUM + 11.10, 3.2, 22.6, 1.05, c.plaster)
        m.block(63.5, 0.0, PODIUM + 12.15, 4.0, 24.4, 0.85, c.trim)
        # pediment seated on the cornice, with carved tympanum figures
        f = face(64.0, 0.0, PODIUM + 12.95, 1, 0)
        pediment(m, f, 11.9, 0.0, 4.1, c.trim, c.trim, 3.2)
        if lod == 0:
            ff = face(67.18, 0.0, PODIUM + 13.0, 1, 0)
            for i in range(5):
                u = -6.4 + i * 3.2
                figure(m, ff, u, 0.75, 2.4, c.trim, lod, i, depth=0.05)
            m.beam(f(-9.2, 0.55, 3.22), f(9.2, 0.55, 3.22), 0.20, c.plaster)
    # facade corner pavilions behind the portico
    for sy in (-1, 1):
        m.block(55.0, sy * 17.0, EAVE - 1.0, 12.0, 12.0, 0.6, c.trim)


def hill_walls(m, lod, c):
    """The castle-hill enclosure zigzag below the apse end (context)."""
    pts = [(-56.0, -24.0), (-62.0, -12.0), (-60.0, 0.0),
           (-64.0, 12.0), (-62.0, 24.0)]
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        mx, my = (xa + xb)/2, (ya + yb)/2
        ang = math.atan2(yb - ya, xb - xa)
        ca, sa = math.cos(ang), math.sin(ang)
        length = math.hypot(xb - xa, yb - ya) + 1.5
        ground = 0.35*mx + 9.8          # fitted west-slope plane
        plan = [(mx + dx*ca - dy*sa, my + dx*sa + dy*ca) for dx, dy in
                ((-length/2, -1.3), (length/2, -1.3),
                 (length/2, 1.3), (-length/2, 1.3))]
        m.prism([(x, y, ground - 7.0) for x, y in plan],
                [(x, y, ground + 5.5) for x, y in plan], c.rock)
        if lod == 0:
            m.beam((xa, ya, ground + 5.4), (xb, yb, ground + 5.4), 0.5,
                   c.trim, depth=0.3)


def basilica(m, lod, c):
    ring = RING[::-1]          # Mesh.prism caps assume counter-clockwise
    m.prism([(x, y, BASE) for x, y in ring],
            [(x, y, EAVE) for x, y in ring], c.wall)
    podium(m, lod, c, ring)
    if lod < 2:
        # pilaster strips and tall arched windows on the measured wall planes
        # (south ring face y -23.25, north ring face y +21.85)
        for plane, sign, umap in ((-23.25, -1, 1.0), (21.85, 1, -1.0)):
            f = face(0.0, plane, 0, 0, sign)
            for i in range(9):
                x = -51.0 + i*10.5
                if 18.0 < x < 36.0:
                    continue           # transept arms interrupt the wall
                light_window(m, f, x * umap, 4.6, 2.2, 6.2, c.dark, c.trim, lod)
                if abs(sign) and sign < 0:
                    m.block(x, plane + 0.10, 3.4, 1.1, 0.60, 8.4, c.trim)
                else:
                    m.block(x, plane - 0.10, 3.4, 1.1, 0.60, 8.4, c.trim)
            band_y = plane + sign * 0.06
            m.block(0.0, band_y, PODIUM + 3.8, 118.0, 0.30, 0.34, c.trim)
            m.block(0.0, band_y, EAVE - 0.5, 118.0, 0.30, 0.55, c.trim)
    # Roofs: shallow nave and choir gables along +X, higher transept gable.
    c.gable(-58.0, 19.0, 0.0, 44.0, EAVE, 17.0, hips=2.0, mat=c.lead)
    c.gable(35.0, 58.0, 0.0, 44.0, EAVE, 17.0, hips=2.0, mat=c.lead)
    c.gable(-48.7, 48.7, 27.0, 16.0, EAVE, 20.0, hips=2.0, mat=c.lead,
            cross=True)
    if lod < 2:
        for x0, x1, zr in ((-58.0, 19.0, 17.0), (35.0, 58.0, 17.0)):
            m.beam((x0, 0.0, zr + 0.06), (x1, 0.0, zr + 0.06), 0.34, c.seam,
                   depth=0.16)
            if lod == 0:
                for x in range(int(x0) + 2, int(x1) - 1, 3):
                    m.block(x, 0.0, zr + 0.10, 0.24, 0.16, 0.42, c.seam)
    central_dome(m, lod, c)
    facade(m, lod, c)
    campanile(m, lod, c, 55.0, 17.0, 1)
    campanile(m, lod, c, 55.0, -17.0, -1)


def build(mesh, lod):
    # Weathered warm Esztergom limestone and pale plaster, dark lead roofs and
    # green-patina copper; every colour <= 0.43 linear RGB.
    c = Church(mesh, lod, stone=(.288, .268, .228), trim=(.338, .320, .286),
               roof=(.105, .235, .185), base=BASE)
    c.plaster = material("Basilica plaster", (.356, .342, .312), .89)
    c.patina = material("Patina copper dome", (.098, .228, .182), .56, .30)
    c.patina_dark = material("Patina ribs", (.068, .170, .138), .62, .24)
    c.lead = material("Weathered lead roofs", (.118, .128, .140), .78, .10)
    c.seam = material("Lead ridge and seams", (.140, .150, .162), .80, .10)
    c.rock = material("Hill rock", (.255, .235, .195), .96)
    basilica(mesh, lod, c)
    hill_walls(mesh, lod, c)


if __name__ == "__main__":
    export("esztergom-basilica", SIZE, build)
