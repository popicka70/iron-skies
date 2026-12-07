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


def build(m, lod):
    # Calibrated from pan_front_ccby3.jpg & pan_dome_ccby2.jpg (toned for noon sun):
    # warm weathered Roman brick rotunda, cool blue-grey Egyptian granite columns,
    # weathered travertine entablature/pediment, dark patinated lead saucer dome!
    brick = material("Pantheon Hadrianic Roman brick", (0.37, 0.24, 0.16), 0.92)
    brick_dark = material("Weathered rear brick wall", (0.30, 0.20, 0.14), 0.94)
    trav = material("Pantheon weathered travertine", (0.56, 0.52, 0.44), 0.86)
    trim = material("Pentelic marble capitals and cornice", (0.64, 0.61, 0.54), 0.80)
    granite = material("Egyptian grey granite columns", (0.34, 0.35, 0.36), 0.72)
    lead = material("Pantheon lead-clad saucer dome", (0.28, 0.29, 0.31), 0.64, 0.26)
    bronze = material("Oculus bronze ring and doors", (0.16, 0.14, 0.10), 0.55, 0.50)
    void = material("Portico and oculus shadow", (0.032, 0.030, 0.028), 0.98, double_sided=True)
    footing = material("Campus Martius footings", (0.24, 0.22, 0.19), 0.98)

    cx, cy = -8.4, 0.0
    r_rot = 29.4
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

    # 2. SEVEN STEPPED CONCRETE COMPRESSION RINGS (GRADONI, z = 29.0..35.5 m, way/251373435/429/433!)
    n_steps = (7, 4, 2)[lod]
    for k in range(n_steps):
        t0 = k / n_steps
        t1 = (k + 1) / n_steps
        rk = 27.6 - 5.6 * t0
        z0 = 28.8 + 6.7 * t0
        z1 = 28.8 + 6.7 * t1
        section(m, cx, cy, [(z0, rk), (z1, rk - 0.3)], trav if k % 2 == 0 else lead, segs)

    # 3. SMOOTH LOW SAUCER LEAD DOME (z = 35.4..43.3 m) + ICONIC 9 m OPEN CIRCULAR OCULUS!
    #    Strictly non-folding smooth saucer profile terminating cleanly at the 4.5 m oculus rim!
    rings = (10, 7, 4)[lod]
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

    # 4. REAR BASILICA OF NEPTUNE BRICK WALL BLOCK (-X south, exact OSM x=-42.2..-24.0, y=-24.6..+25.3!)
    _box(m, -42.2, -24.0, -24.6, 25.2, BASE, 0.0, footing)
    _box(m, -42.2, -24.0, -24.6, 25.2, 0.0, 21.2, brick_dark)
    _box(m, -42.6, -23.8, -25.0, 25.6, 20.6, 21.8, trav)

    # 5. INTERMEDIATE BRICK AVANCORPO BLOCK WITH BLIND GHOST PEDIMENT (x=+14.6..+26.8, y=-18.8..+18.5)
    _box(m, 14.6, 26.8, -18.8, 18.5, BASE, 0.0, footing)
    _box(m, 14.6, 26.8, -18.8, 18.5, 0.0, 30.2, brick)
    _box(m, 14.2, 27.2, -19.2, 18.9, 29.4, 30.8, trav)
    #    Famous upper blind ghost pediment rising behind the front portico (pan_dome_ccby2.jpg!)
    _pediment_x(m, -18.8, 18.5, 16.0, 26.8, 30.6, 36.2, brick, lead, trav)
    #    Deeply recessed bronze entrance doorway & apse niches in the vestibule wall (x = 26.8)
    _box(m, 26.4, 27.0, -4.4, 4.4, 0.0, 12.2, bronze)
    _box(m, 26.5, 27.1, -3.4, 3.4, 0.0, 10.6, void)

    # 6. COLOSSAL 16-COLUMN CORINTHIAN PORTICO (x=+26.8..+42.1, y=-18.8..+18.5, pan_front_ccby3.jpg!)
    #    Stepped travertine portico stylobate + footings
    _box(m, 26.8, 42.1, -18.8, 18.5, BASE, 1.4, footing)
    _box(m, 26.8, 42.1, -18.8, 18.5, 0.0, 1.6, trav)
    #    16 Egyptian grey-granite Corinthian columns: 8 across front (x=40.3), plus 2 inner rows of 4!
    col_s = (12, 8, 6)[lod]
    front_ys = [-16.6, -11.9, -7.2, -2.5, 2.5, 7.2, 11.9, 16.6]
    inner_ys = [-16.6, -7.2, 7.2, 16.6]
    for cy_c in front_ys:
        section(m, 40.3, cy_c, [(1.6, 0.98), (2.4, 0.85)], trim, col_s)
        section(m, 40.3, cy_c, [(2.4, 0.78), (12.8, 0.68)], granite, col_s)
        section(m, 40.3, cy_c, [(12.8, 0.74), (14.2, 0.96)], trim, col_s)
    if lod < 2:
        for cx_c in (34.4, 29.0):
            for cy_c in inner_ys:
                section(m, cx_c, cy_c, [(1.6, 0.98), (2.4, 0.85)], trim, col_s)
                section(m, cx_c, cy_c, [(2.4, 0.78), (12.8, 0.68)], granite, col_s)
                section(m, cx_c, cy_c, [(12.8, 0.74), (14.2, 0.96)], trim, col_s)
    #    Heavy travertine Agrippa entablature (z = 14.2..17.8 m) + steep triangular pediment (17.8..25.8 m)
    _box(m, 26.8, 42.2, -19.0, 18.7, 14.2, 17.6, trav)
    _box(m, 26.5, 42.6, -19.5, 19.2, 17.2, 18.2, trim)
    _pediment_x(m, -19.4, 19.1, 26.6, 42.3, 18.0, 26.0, trav, lead, trim)


if __name__ == "__main__":
    export("pantheon-rome", SIZE, build, grade=(40.0, 0.0))
