"""Pantheon (Santa Maria ad Martyres), Rome — mid-1944 state (spec 0010, italy-central-south-1944).

Rebuilt by Emperor Hadrian c. 118-128 AD on the site of Agrippa's temple:
- 43.3 m interior-diameter unreinforced concrete dome (outer rotunda dia.
  58.8 m, height 43.3 m to the 9 m open circular oculus), rising in three
  brick-and-travertine-corniced drum registers (11.0, 20.9, 28.5 m), seven
  stepped concrete compression rings (gradoni, 28.5-35.5 m), and a smooth
  lead-sheathed saucer dome crowned by the bronze-ringed open oculus.
- Tall rectangular Roman brick intermediate block (Avancorpo) carrying the
  famous upper blind ghost pediment behind the portico roof.
- Monumental 16-column Corinthian portico (8 monolithic grey Egyptian granite
  columns across the Piazza della Rotonda front + 2 inner rows of 4) with
  weathered travertine entablature and triangular pediment.
- Attached rear Roman brick wall block of the Basilica of Neptune (-X south).

Mid-1944 state:
- Standing intact (Rome open city, liberated 4 June 1944). Bernini's 17th-c.
  twin bell towers ('ass's ears') had already been demolished in 1883, leaving
  the pure classical Hadrianic silhouette.

Terrain height source note:
- Runtime europe-1944 uses 50 m ``apennines-north-1944``. Across relation/
  3374342, heights span 23.25..33.28 m MSL (10.03 m urban-DSM slope, centre
  28.97 m). Uses ``ground_fit = "max_skirt"`` with BASE = -12.0 m footings so
  the 16 granite portico columns never bury on the Piazza della Rotonda front.

OSM anchor: relation/3374342 in pinned centro-261204.osm.pbf (4,024.9 m2,
oriented envelope 84.406 x 59.366 m, heading 345.6155 deg: +X NNW toward the
north portico on Piazza della Rotonda, -X SSE toward the rear Basilica of
Neptune brick wall). Drum cornices and stepped dome cross-checked against OSM
building:parts relation/3373281/83/86/89 and way/251373435/429/433.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_pantheon_rome.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (84.406, 59.366)
BASE = -12.0
CX, CY = -8.4, 0.0
R_ROT = 29.4


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _pediment_x(m, y0, y1, x_back, x_front, z0, z_peak, mat_face, mat_roof, mat_trim):
    """Classical triangular pediment facing +X (Piazza della Rotonda)."""
    ym = 0.5 * (y0 + y1)
    verts = [
        (x_back, y0, z0), (x_back, y1, z0), (x_back, ym, z_peak),
        (x_front, y0, z0), (x_front, y1, z0), (x_front, ym, z_peak),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1)], mat_face)
    m.add_faces(st, [(3, 4, 5)], mat_face)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)
    m.add_faces(st, [(1, 4, 3, 0)], mat_trim)
    # Projecting raking cornice mouldings along front pediment slopes
    m.beam((x_front + 0.35, y0 - 0.5, z0), (x_front + 0.35, ym, z_peak + 0.3), 0.95, mat_trim, sides=4)
    m.beam((x_front + 0.35, y1 + 0.5, z0), (x_front + 0.35, ym, z_peak + 0.3), 0.95, mat_trim, sides=4)


def _radial_box(m, cx, cy, r, angle, z0, z1, width, depth, mat):
    """Radial block on a circular wall: tangential width, outward depth."""
    ca, sa = math.cos(angle), math.sin(angle)
    et = (-sa, ca)
    back = r
    front = r + depth
    ring = []
    for rr in (back, front):
        for u in (-width * 0.5, width * 0.5):
            ring.append((cx + et[0] * u + ca * rr, cy + et[1] * u + sa * rr, z0))
    ring_top = [(x, y, z1) for x, y, _ in ring]
    m.prism(ring, ring_top, mat)


def _arch_surround(m, cx, cy, r, angle, z0, z_spring, half_w, mat, *, segs=6, width=0.28):
    """Brick architrave/arch ring standing slightly proud of a circular wall."""
    ca, sa = math.cos(angle), math.sin(angle)
    et = (-sa, ca)

    def p(u, z, extra=0.0):
        rr = r + extra
        return (cx + et[0] * u + ca * rr, cy + et[1] * u + sa * rr, z)

    m.beam(p(-half_w, z0, 0.07), p(-half_w, z_spring, 0.07), width, mat, depth=0.26, sides=4)
    m.beam(p(half_w, z0, 0.07), p(half_w, z_spring, 0.07), width, mat, depth=0.26, sides=4)
    prev = p(half_w, z_spring, 0.07)
    for k in range(1, segs + 1):
        a = math.pi * k / segs
        nxt = p(half_w * math.cos(a), z_spring + half_w * math.sin(a), 0.07)
        m.beam(prev, nxt, width, mat, depth=0.26, sides=4)
        prev = nxt


def _blind_arch(m, cx, cy, r, angle, z0, z_spring, half_w, mat_panel, mat_surround,
                *, segs=6):
    """Recessed dark blind-arch panel with a projecting brick surround."""
    ca, sa = math.cos(angle), math.sin(angle)
    et = (-sa, ca)
    pts = [(-half_w, z0), (half_w, z0), (half_w, z_spring)]
    for k in range(1, segs):
        a = math.pi * k / segs
        pts.append((half_w * math.cos(a), z_spring + half_w * math.sin(a)))
    pts.append((-half_w, z_spring))
    back = [(cx + et[0] * u + ca * (r - 0.02), cy + et[1] * u + sa * (r - 0.02), z)
            for u, z in pts]
    front = [(cx + et[0] * u + ca * (r + 0.055), cy + et[1] * u + sa * (r + 0.055), z)
             for u, z in pts]
    m.prism(back, front, mat_panel)
    _arch_surround(m, cx, cy, r, angle, z0, z_spring, half_w, mat_surround, segs=segs)


def _dentils(m, cx, cy, r, z0, z1, count, depth, mat, *, fill=0.52):
    """Projecting dentil row under a cornice."""
    for i in range(count):
        a = math.tau * (i + 0.5 * (1.0 - fill)) / count
        _radial_box(m, cx, cy, r, a, z0, z1, math.tau * r * fill / count, depth, mat)


def _lathe_open_top(m, cx, cy, profile, segs, mat, *, smooth=True):
    """Smooth open-top revolved dome shell (leaves the central 9 m Oculus cleanly open!)."""
    start = len(m.verts)
    for z, r in profile:
        for i in range(segs):
            a = math.tau * i / segs
            m.verts.append((cx + r * math.cos(a), cy + r * math.sin(a), z))
    faces = []
    for k in range(len(profile) - 1):
        r0, r1 = k * segs, (k + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((r0 + i, r0 + j, r1 + j, r1 + i))
    m.add_faces(start, faces, mat, smooth=smooth)
    # Close bottom cap so mesh is clean
    m.add_faces(start, [tuple(reversed(range(segs)))], mat)


def _column(m, x, y, lod, trim, granite, granite_dark, *, front):
    """Corinthian portico column: attic base, fluted granite shaft, capital."""
    col_s = (12, 10, 6)[lod]
    section(m, x, y, [(1.45, 1.02), (1.60, 1.02)], trim, col_s)
    section(m, x, y, [(1.60, 0.98), (2.35, 0.86)], trim, col_s)
    section(m, x, y, [(2.35, 0.80), (2.55, 0.77)], granite, col_s)
    section(m, x, y, [(2.55, 0.74), (12.55, 0.66)], granite, col_s)
    # Fluted shaft: shallow alternating half-rounds rendered as slim engaged ribs
    if lod == 0:
        for k in range(6):
            a = math.tau * k / 6 + math.pi / 6
            rr = 0.665
            m.beam((x + rr * math.cos(a), y + rr * math.sin(a), 2.75),
                   (x + 0.612 * math.cos(a), y + 0.612 * math.sin(a), 12.35),
                   0.115, granite_dark, depth=0.105, sides=4)
    section(m, x, y, [(12.55, 0.70), (12.85, 0.80)], trim, col_s)
    if lod < 2:
        # Corinthian bell and abacus with four corner acanthus/volute blocks
        section(m, x, y, [(12.85, 0.82), (13.75, 1.06), (14.15, 1.12)], trim,
                (12, 8, 6)[lod])
        for k in range(4):
            a = math.tau * k / 4 + math.pi / 4
            dx, dy = math.cos(a), math.sin(a)
            m.beam((x + 0.70 * dx, y + 0.70 * dy, 13.30),
                   (x + 1.02 * dx, y + 1.02 * dy, 14.02), 0.26, trim,
                   depth=0.24, sides=5)
        if lod == 0:
            for k in range(2):
                sy = -1 if k == 0 else 1
                m.beam((x - 0.96, y + sy * 0.98, 13.98),
                       (x + 0.96, y + sy * 0.98, 13.98), 0.20, trim, sides=6)
    else:
        m.block(x, y, 13.95, 2.15, 2.15, 0.22, trim)


def _portico_entablature(m, trav, trim, brick, segs_blocks, lod):
    """Agrippa entablature: three fasciae, relief frieze, dentils and cornice."""
    _box(m, 26.8, 42.2, -19.0, 18.7, 14.2, 14.75, trav)
    _box(m, 26.5, 42.6, -19.5, 19.2, 14.75, 15.55, trim)
    # Projecting frieze band with shallow relief panels along the front
    _box(m, 26.3, 42.65, -19.6, 19.3, 15.55, 16.75, trav)
    n_frieze = 22 if lod == 0 else 11
    for i in range(n_frieze):
        y0 = -18.6 + 37.2 * i / n_frieze
        _box(m, 42.60, 42.78, y0 + 0.10, y0 + 37.2 / n_frieze - 0.10,
             15.72, 16.58, trim)
    # Dentil course under the corona
    _box(m, 26.2, 42.78, -19.75, 19.45, 16.75, 17.05, trim)
    if lod == 0:
        _dentils_m = 26 if lod == 0 else 0
        for i in range(_dentils_m):
            y = -19.1 + 38.2 * (i + 0.5) / _dentils_m
            _box(m, 42.78, 43.02, y - 0.33, y + 0.33, 16.72, 17.03, trim)
        for sgn in (-1, 1):
            x0, x1 = (26.2, 42.78)
            y_out = 19.45 * sgn
            for i in range(10):
                x = x0 + (x1 - x0) * (i + 0.5) / 10
                _box(m, x - 0.33, x + 0.33, min(y_out, y_out + sgn * 0.24),
                     max(y_out, y_out + sgn * 0.24), 16.72, 17.03, trim)
    _box(m, 26.1, 42.9, -19.9, 19.6, 17.05, 17.45, trim)
    _box(m, 26.5, 42.5, -19.5, 19.2, 17.45, 18.05, trav)


def _portico_ceiling(m, lod, mat):
    """Coffered travertine soffit beneath the portico roof."""
    if lod == 2:
        return
    _box(m, 26.9, 41.9, -18.7, 18.4, 13.98, 14.10, mat)
    nx, ny = (7, 7) if lod == 0 else (4, 4)
    for i in range(nx):
        x = 27.2 + (41.6 - 27.2) * i / (nx - 1)
        _box(m, x - 0.18, x + 0.18, -18.4, 18.2, 13.82, 14.00, mat)
    for j in range(ny):
        y = -18.0 + 36.0 * j / (ny - 1)
        _box(m, 27.1, 41.8, y - 0.18, y + 0.18, 13.82, 14.00, mat)


def build(m, lod):
    # Calibrated from pan_front_ccby3.jpg & pan_dome_ccby2.jpg (toned for noon sun):
    # warm weathered Roman brick rotunda, cool blue-grey Egyptian granite columns,
    # weathered travertine entablature/pediment, dark patinated lead saucer dome!
    # All light stone/marble alberdi capped at <= 0.43 linear RGB (noon sun).
    brick = material("Pantheon Hadrianic Roman brick", (0.360, 0.232, 0.152), 0.92)
    brick_light = material("Pantheon sun-bleached brick courses", (0.405, 0.272, 0.188), 0.91)
    brick_dark = material("Weathered rear brick wall", (0.285, 0.188, 0.128), 0.94)
    trav = material("Pantheon weathered travertine", (0.418, 0.368, 0.288), 0.86)
    trim = material("Pentelic marble capitals and cornice", (0.425, 0.398, 0.338), 0.82)
    granite = material("Egyptian grey granite columns", (0.285, 0.295, 0.305), 0.74)
    granite_dark = material("Egyptian granite fluting shadow", (0.225, 0.235, 0.245), 0.78)
    lead = material("Pantheon lead-clad saucer dome", (0.220, 0.230, 0.250), 0.64, 0.26)
    lead_dark = material("Pantheon dome rib shadow", (0.178, 0.186, 0.202), 0.68, 0.24)
    bronze = material("Oculus bronze ring and doors", (0.160, 0.140, 0.100), 0.55, 0.50)
    bronze_light = material("Oculus bronze bolt collars", (0.238, 0.198, 0.125), 0.48, 0.55)
    void = material("Portico and oculus shadow", (0.032, 0.030, 0.028), 0.98, double_sided=True)
    footing = material("Campus Martius footings", (0.240, 0.220, 0.190), 0.98)
    glass = material("Pantheon dark window recess", (0.048, 0.047, 0.045), 0.84)

    cx, cy = CX, CY
    r_rot = R_ROT
    segs = (48, 32, 16)[lod]

    # 1. COLOSSAL HADRIANIC BRICK ROTUNDA (centre (-8.4, 0.0), r = 29.4 m, exact way/23840631!)
    section(m, cx, cy, [(BASE, r_rot + 0.3), (0.0, r_rot + 0.2)], footing, segs)
    #    Three distinct brick drum registers divided by bold projecting travertine cornices
    #    at exact OSM heights: 11.0 m, 20.9 m, 28.5 m!
    section(m, cx, cy, [(0.0, r_rot), (10.5, r_rot)], brick, segs)
    section(m, cx, cy, [(10.5, r_rot + 0.7), (11.3, r_rot + 0.7)], trav, segs)
    section(m, cx, cy, [(11.3, r_rot - 0.15), (20.4, r_rot - 0.15)], brick, segs)
    section(m, cx, cy, [(20.4, r_rot + 0.75), (21.3, r_rot + 0.75)], trav, segs)
    section(m, cx, cy, [(21.3, r_rot - 0.30), (28.0, r_rot - 0.30)], brick, segs)
    section(m, cx, cy, [(28.0, r_rot + 0.85), (29.0, r_rot + 0.85)], trav, segs)
    #    Brick string courses and relieving-arch / niche rhythm in every register
    n_bays = 8
    for reg, (z0, z1, r) in enumerate((
            (1.0, 10.1, r_rot), (11.8, 20.0, r_rot - 0.15), (21.8, 27.7, r_rot - 0.30))):
        # thin brick string courses break the broad drum faces
        for k in range(3 if lod == 0 else 2):
            zc = z0 + (z1 - z0) * (0.18 + 0.30 * k)
            section(m, cx, cy, [(zc - 0.10, r + 0.055), (zc + 0.10, r + 0.055)],
                    brick_light, segs)
        for b in range(n_bays):
            a = math.tau * (b + 0.5) / n_bays
            # shallow pilaster strips at bay divisions
            a_div = math.tau * b / n_bays
            _radial_box(m, cx, cy, r, a_div, z0, z1 - 0.2, 0.62, 0.30, brick_light)
            # blind arch and small window in the centre of each bay
            zs = z0 + (z1 - z0) * 0.46
            half_w = min(1.8, math.pi * r / n_bays * 0.44)
            _blind_arch(m, cx, cy, r, a, z0 + 0.7, zs, half_w, glass, brick_light, segs=4)
            if lod == 0:
                # relieving arch voussoirs above the niche
                _arch_surround(m, cx, cy, r, a, z1 - 1.65, z1 - 1.0, half_w * 0.86,
                               trav, segs=4, width=0.24)
    #    Bold dentil courses under each great travertine cornice
    if lod == 0:
        _dentils(m, cx, cy, r_rot + 0.72, 10.92, 11.30, 32, 0.20, trim)
        _dentils(m, cx, cy, r_rot + 0.77, 20.92, 21.30, 32, 0.20, trim)
        _dentils(m, cx, cy, r_rot + 0.87, 28.62, 29.00, 32, 0.22, trim)

    # 2. SEVEN STEPPED CONCRETE COMPRESSION RINGS (GRADONI, z = 29.0..35.5 m, way/251373435/429/433!)
    n_steps = (7, 4, 2)[lod]
    for k in range(n_steps):
        t0 = k / n_steps
        t1 = (k + 1) / n_steps
        rk = 27.6 - 5.6 * t0
        z0 = 28.8 + 6.7 * t0
        z1 = 28.8 + 6.7 * t1
        step_mat = trav if k % 2 == 0 else lead
        section(m, cx, cy, [(z0, rk), (z1, rk - 0.3)], step_mat, segs)
        # projecting step nosing catches the sun along each ring
        section(m, cx, cy, [(z0 - 0.10, rk + 0.10), (z0 + 0.22, rk + 0.10)],
                trav if k % 2 == 0 else lead_dark, segs)

    # 3. SMOOTH LOW SAUCER LEAD DOME (z = 35.4..43.3 m) + ICONIC 9 m OPEN CIRCULAR OCULUS!
    #    Strictly non-folding smooth saucer profile terminating cleanly at the 4.5 m oculus rim!
    rings = (12, 8, 4)[lod]
    z_d0, z_d1 = 35.4, 43.3
    r_d0, r_oc = 22.0, 4.5
    dome_prof = []
    for k in range(rings + 1):
        t = k / rings
        # Smooth spherical cap from polar angle ~48 deg up to oculus rim ~11 deg
        phi = math.radians(48.0 * (1.0 - t) + 11.0 * t)
        # Map cleanly from (z_d0, r_d0) to (z_d1, r_oc) along spherical arc
        r_raw = math.sin(phi)
        z_raw = math.cos(phi)
        r_s0, r_s1 = math.sin(math.radians(48.0)), math.sin(math.radians(11.0))
        z_s0, z_s1 = math.cos(math.radians(48.0)), math.cos(math.radians(11.0))
        rr = r_oc + (r_d0 - r_oc) * (r_raw - r_s1) / (r_s0 - r_s1)
        zz = z_d0 + (z_d1 - z_d0) * (z_raw - z_s0) / (z_s1 - z_s0)
        dome_prof.append((zz, rr))
    _lathe_open_top(m, cx, cy, dome_prof, segs, lead, smooth=True)
    #    Lead standing-seam meridian ribs and horizontal rolls
    if lod == 0:
        for j in range(18):
            a = math.tau * j / 18
            pts = [(cx + (rr + 0.075) * math.cos(a), cy + (rr + 0.075) * math.sin(a), zz)
                   for zz, rr in dome_prof[:-1:2] + [dome_prof[-2]]]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.13, lead_dark, depth=0.11, sides=4)
    if lod < 2:
        for frac in (0.28, 0.56, 0.82):
            k = max(1, min(len(dome_prof) - 1, round(frac * (len(dome_prof) - 1))))
            zz, rr = dome_prof[k]
            section(m, cx, cy, [(zz - 0.055, rr + 0.065), (zz + 0.055, rr + 0.065)],
                    lead_dark, segs)

    #    Recessed dark 9 m Oculus interior pit + hollow bronze compression ring collar!
    #    (Never cap over the dark oculus!)
    r_in_oc, r_out_oc = r_oc, r_oc + 0.65
    for i in range(segs):
        a0, a1 = math.tau * i / segs, math.tau * (i + 1) / segs
        lo = [
            (cx + r_out_oc * math.cos(a0), cy + r_out_oc * math.sin(a0), z_d1 - 0.3),
            (cx + r_out_oc * math.cos(a1), cy + r_out_oc * math.sin(a1), z_d1 - 0.3),
            (cx + r_in_oc * math.cos(a1), cy + r_in_oc * math.sin(a1), z_d1 - 0.3),
            (cx + r_in_oc * math.cos(a0), cy + r_in_oc * math.sin(a0), z_d1 - 0.3),
        ]
        hi = [(p[0], p[1], z_d1 + 0.35) for p in lo]
        m.prism(lo, hi, bronze)
    section(m, cx, cy, [(z_d1 - 2.6, r_oc + 0.05), (z_d1 - 0.05, r_oc + 0.05)], void, segs)
    # bronze bolt collars and radial ribs around the oculus lip
    if lod == 0:
        for i in range(16):
            a = math.tau * i / 16
            _radial_box(m, cx, cy, r_out_oc + 0.02, a, z_d1 - 0.24, z_d1 + 0.28,
                        0.22, 0.28, bronze_light)
        # inner dome coffer band visible through the oculus
        for i in range(12):
            a = math.tau * i / 12
            _radial_box(m, cx, cy, r_in_oc - 0.02, a, z_d1 - 2.4, z_d1 - 0.2,
                        0.32, 0.20, brick_dark)

    # 4. REAR BASILICA OF NEPTUNE BRICK WALL BLOCK (-X south, exact OSM x=-42.2..-24.0, y=-24.6..+25.3!)
    _box(m, -42.2, -24.0, -24.6, 25.2, BASE, 0.0, footing)
    _box(m, -42.2, -24.0, -24.6, 25.2, 0.0, 21.2, brick_dark)
    _box(m, -42.6, -23.8, -25.0, 25.6, 20.6, 21.8, trav)
    #    brick banding and a blind arcade on the long north flank (+Y)
    for k in range(4):
        zc = 3.5 + 4.0 * k
        _box(m, -42.15, -24.05, 25.16, 25.26, zc - 0.09, zc + 0.09, brick_light)
    for i in range(6):
        y = -21.0 + 42.0 * i / 5
        _box(m, -42.18, -42.06, y - 0.42, y + 0.42, 1.0, 19.4, brick_light)
        if lod < 2:
            _box(m, -42.20, -42.10, y - 1.30, y + 1.30, 3.2, 12.6, glass)
            m.beam((-42.14, y - 1.30, 12.6), (-42.14, y + 1.30, 12.6), 0.28,
                   brick_light, depth=0.20, sides=4)
    #    aediculated upper windows and dentil cornice
    if lod == 0:
        for i in range(5):
            y = -18.0 + 36.0 * i / 4
            _box(m, -42.18, -42.08, y - 0.85, y + 0.85, 14.2, 18.4, glass)
            _box(m, -42.24, -42.02, y - 1.05, y + 1.05, 13.9, 14.25, trav)
            _box(m, -42.24, -42.02, y - 1.05, y + 1.05, 18.35, 18.70, trav)
        _dentils_y = 22
        for i in range(_dentils_y):
            y = -23.8 + 48.4 * (i + 0.5) / _dentils_y
            _box(m, -42.75, -42.55, y - 0.32, y + 0.32, 20.65, 20.98, trim)

    # 5. INTERMEDIATE BRICK AVANCORPO BLOCK WITH BLIND GHOST PEDIMENT (x=+14.6..+26.8, y=-18.8..+18.5)
    _box(m, 14.6, 26.8, -18.8, 18.5, BASE, 0.0, footing)
    _box(m, 14.6, 26.8, -18.8, 18.5, 0.0, 30.2, brick)
    _box(m, 14.2, 27.2, -19.2, 18.9, 29.4, 30.8, trav)
    #    brick banding + pilaster strips + tall recessed windows on both flanks
    for k in range(5):
        zc = 4.0 + 5.2 * k
        _box(m, 14.62, 26.78, -18.84, -18.74, zc - 0.10, zc + 0.10, brick_light)
        _box(m, 14.62, 26.78, 18.44, 18.54, zc - 0.10, zc + 0.10, brick_light)
    if lod < 2:
        for i in range(5):
            x = 16.0 + 9.0 * i / 4
            for sgn in (-1, 1):
                y_wall = sgn * 18.5
                _box(m, x - 0.48, x + 0.48, y_wall, y_wall + sgn * 0.22, 1.2, 28.2,
                     brick_light)
                _box(m, x - 1.35, x + 1.35, y_wall, y_wall + sgn * 0.14, 6.0, 13.5, glass)
                _box(m, x - 1.35, x + 1.35, y_wall, y_wall + sgn * 0.14, 16.5, 24.0, glass)
                if lod == 0:
                    _box(m, x - 1.55, x + 1.55, y_wall, y_wall + sgn * 0.20, 5.6, 6.0, trav)
                    _box(m, x - 1.55, x + 1.55, y_wall, y_wall + sgn * 0.20, 24.0, 24.4, trav)
    #    Famous upper blind ghost pediment rising behind the front portico (pan_dome_ccby2.jpg!)
    _pediment_x(m, -18.8, 18.5, 16.0, 26.8, 30.6, 36.2, brick, lead, trav)
    #    Blind niche relief on the ghost-pediment tympanum
    if lod < 2:
        for i in range(5):
            y = -12.0 + 24.0 * i / 4
            h = 4.6 - abs(y) * 0.20
            _box(m, 26.82, 26.92, y - 1.0, y + 1.0, 31.4, 31.4 + h, brick_dark)
    #    Deeply recessed bronze entrance doorway & apse niches in the vestibule wall (x = 26.8)
    _box(m, 26.4, 27.0, -4.4, 4.4, 0.0, 12.2, bronze)
    _box(m, 26.5, 27.1, -3.4, 3.4, 0.0, 10.6, void)
    if lod < 2:
        _arch_surround_x(m, 26.8, 0.0, 4.9, 12.2, trav)

    # 6. COLOSSAL 16-COLUMN CORINTHIAN PORTICO (x=+26.8..+42.1, y=-18.8..+18.5, pan_front_ccby3.jpg!)
    #    Stepped travertine portico stylobate + footings
    _box(m, 26.8, 42.1, -18.8, 18.5, BASE, 1.4, footing)
    _box(m, 26.8, 42.1, -18.8, 18.5, 0.0, 1.6, trav)
    _box(m, 42.1, 42.55, -18.8, 18.5, 0.0, 1.35, trav)
    _box(m, 42.55, 42.72, -18.8, 18.5, 0.0, 0.9, trim)
    #    16 Egyptian grey-granite Corinthian columns: 8 across front (x=40.3), plus 2 inner rows of 4!
    front_ys = [-16.6, -11.9, -7.2, -2.5, 2.5, 7.2, 11.9, 16.6]
    inner_ys = [-16.6, -7.2, 7.2, 16.6]
    for cy_c in front_ys:
        _column(m, 40.3, cy_c, lod, trim, granite, granite_dark, front=True)
    if lod < 2:
        for cx_c in (34.4, 29.0):
            for cy_c in inner_ys:
                _column(m, cx_c, cy_c, lod, trim, granite, granite_dark, front=False)
    #    Heavy travertine Agrippa entablature (z = 14.2..17.8 m) + steep triangular pediment (17.8..25.8 m)
    _portico_ceiling(m, lod, trav)
    _portico_entablature(m, trav, trim, brick, 22, lod)
    _pediment_x(m, -19.4, 19.1, 26.6, 42.3, 18.0, 26.0, trav, lead, trim)
    #    Dentil and modillion detail under the pediment raking cornices
    if lod == 0:
        for sgn in (-1, 1):
            y0 = 19.1 * sgn
            for i in range(13):
                t = (i + 0.5) / 13
                y = y0 * (1.0 - t)
                z = 18.0 + 8.0 * t
                _box(m, 42.62, 42.92, y - 0.24, y + 0.24, z - 0.26, z + 0.02, trim)
    #    Tympanum relief blocks and the bronze Agrippa frieze inscription
    if lod < 2:
        _box(m, 26.75, 26.95, -16.0, 16.0, 18.2, 18.55, trim)


def _arch_surround_x(m, x_wall, y_centre, half_w, z_spring, mat, *, segs=6):
    """Vertical arch surround on a +X-facing flat wall (doorway)."""
    m.beam((x_wall + 0.18, y_centre - half_w, 0.0),
           (x_wall + 0.18, y_centre - half_w, z_spring), 0.34, mat, depth=0.24, sides=4)
    m.beam((x_wall + 0.18, y_centre + half_w, 0.0),
           (x_wall + 0.18, y_centre + half_w, z_spring), 0.34, mat, depth=0.24, sides=4)
    prev = (x_wall + 0.18, y_centre + half_w, z_spring)
    for k in range(1, segs + 1):
        a = math.pi * k / segs
        nxt = (x_wall + 0.18, y_centre + half_w * math.cos(a),
               z_spring + half_w * math.sin(a))
        m.beam(prev, nxt, 0.34, mat, depth=0.24, sides=4)
        prev = nxt


if __name__ == "__main__":
    export("pantheon-rome", SIZE, build, grade=(40.0, 0.0))
