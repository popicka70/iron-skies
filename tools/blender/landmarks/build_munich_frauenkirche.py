"""Frauenkirche (Cathedral of Our Blessed Lady), Munich — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Late-Gothic red-brick hall church by Joerg von Halspach (1468-1488), crowned
with its iconic twin copper-sheathed Renaissance onion domes ('Welsche Hauben',
1525). Published dimensions: 109 m length, 40 m width, 37 m interior vault /
~57.5 m steep hall-roof ridge, North Tower 98.57 m, South Tower 98.45 m.

Mid-1944 state:
- Standing intact through June 1944 (following the 9 Oct 1943 and 24/25 Apr 1944
  Munich raids) with dark boarded/unlit tall Gothic windows and minor wartime
  roof patching on the south hall slope; the catastrophic collapse of the timber
  roof and vaults occurred later, in the heavy RAF raids of 21 November and
  17 December 1944 (Haus der Bayerischen Geschichte). Plain architectural
  exterior only.

OSM anchor: way/225698612 in bayern-261201.osm.pbf (4,563.1 m2, oriented
envelope 112.684 x 46.378 m, +X bearing 77.8762 deg ENE toward the polygonal
east apse, -X WSW twin-tower west facade facing Frauenplatz).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_origin 523.27 m
MSL, footprint span 5.10 m from 522.05 to 527.15 m). Deep -10.0 m brick plinth
footings seat the church cleanly with no flat apron.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (112.684, 46.378)
BASE = -10.0
YC = -3.13  # Hall-church longitudinal centreline inside way/225698612


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _gable_roof_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable):
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1), (3, 4, 5)], mat_gable)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1), (1, 4, 3, 0)], mat_roof)


def _face_box(m, cx, cy, z0, z1, u0, u1, nx, ny, depth, mat,
              top_scale=1.0):
    """A box projecting from a wall face; (u, z, n) is right-handed."""
    tx, ty = -ny, nx

    def ring(d, a, b):
        return [(cx + tx * a + nx * d, cy + ty * a + ny * d, z0),
                (cx + tx * b + nx * d, cy + ty * b + ny * d, z0),
                (cx + tx * b + nx * d, cy + ty * b + ny * d, z1),
                (cx + tx * a + nx * d, cy + ty * a + ny * d, z1)]

    m.prism(ring(0.0, u0, u1),
            ring(depth, u0 * top_scale, u1 * top_scale), mat)


def _pointed_window(m, cx, cy, z0, w, h, nx, ny, mat_void, mat_trim, lod,
                    off=0.08):
    tx, ty = -ny, nx
    hw = w * 0.5
    spring = z0 + h * 0.80
    pts = [
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring),
        (cx + tx * hw * 0.52 + nx * off, cy + ty * hw * 0.52 + ny * off, z0 + h * 0.92),
        (cx + nx * off, cy + ny * off, z0 + h),
        (cx - tx * hw * 0.52 + nx * off, cy - ty * hw * 0.52 + ny * off, z0 + h * 0.92),
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring),
    ]
    m.add(pts, [(0, 1, 2, 3, 4, 5, 6)], mat_void)
    if lod < 2:
        # moulded stone sill, jambs, mullion and a simple traceried head
        _face_box(m, cx, cy, z0 - 0.20, z0 + 0.06, -hw - 0.18, hw + 0.18,
                  nx, ny, 0.24, mat_trim)
        for s in (-1, 1):
            _face_box(m, cx, cy, z0, spring, s * hw - 0.02,
                      s * hw + (0.10 if s > 0 else -0.10), nx, ny, 0.13,
                      mat_trim)
        _face_box(m, cx, cy, z0 + 0.04, z0 + h * 0.78, -0.07, 0.07,
                  nx, ny, 0.10, mat_trim)
        # hood mould along the two head slopes
        for s in (-1, 1):
            a = (cx + tx * s * hw * 0.94 + nx * 0.06,
                 cy + ty * s * hw * 0.94 + ny * 0.06, spring)
            b = (cx + nx * 0.06, cy + ny * 0.06, z0 + h + 0.12)
            m.beam(a, b, 0.18, mat_trim, depth=0.16)
        if lod == 0:
            # quatrefoil/oculus tracery block at the head
            r = max(0.14, hw * 0.20)
            cz = z0 + h * 0.86
            ring = [(cx + tx * r * math.cos(math.tau * i / 8) + nx * 0.10,
                     cy + ty * r * math.cos(math.tau * i / 8) + ny * 0.10,
                     cz + r * math.sin(math.tau * i / 8)) for i in range(8)]
            m.add(ring, [tuple(range(8))], mat_trim)


def _buttress(m, x, y, nx, ny, z0, z1, width, depth, mat, trim, lod):
    """Stepped Gothic buttress with two weatherings."""
    h = z1 - z0
    _face_box(m, x, y, z0, z0 + h * 0.55, -width * 0.5, width * 0.5,
              nx, ny, depth, mat)
    _face_box(m, x, y, z0 + h * 0.55, z0 + h * 0.82, -width * 0.38,
              width * 0.38, nx, ny, depth * 0.72, mat)
    _face_box(m, x, y, z0 + h * 0.82, z1, -width * 0.27, width * 0.27,
              nx, ny, depth * 0.48, mat)
    if lod < 2:
        _face_box(m, x, y, z0 + h * 0.53, z0 + h * 0.58, -width * 0.56,
                  width * 0.56, nx, ny, depth + 0.10, trim)
        _face_box(m, x, y, z0 + h * 0.80, z0 + h * 0.85, -width * 0.43,
                  width * 0.43, nx, ny, depth * 0.80, trim)


def _clock_face(m, cx, cy, cz, r, nx, ny, mat_dial, mat_dark, mat_gold, lod):
    """Gilded/patinated clock dial with chapter ring, hands and dark centre."""
    tx, ty = -ny, nx
    n = (20, 12, 8)[lod]
    off = 0.10

    def ring(rr, zoff, off2):
        return [(cx + nx * off2 + tx * rr * math.cos(math.tau * i / n),
                 cy + ny * off2 + ty * rr * math.cos(math.tau * i / n),
                 cz + zoff + rr * math.sin(math.tau * i / n)) for i in range(n)]

    m.add(ring(r, 0.0, off), [tuple(range(n))], mat_dial)
    if lod < 2:
        # gold chapter ring (annulus)
        outer = ring(r, 0.0, off + 0.04)
        inner = ring(r * 0.80, 0.0, off + 0.04)
        st = len(m.verts)
        m.verts.extend(outer + inner)
        m.add_faces(st, [(i, (i + 1) % n, n + (i + 1) % n, n + i)
                         for i in range(n)], mat_gold)
        # hands: hour to 10 o'clock, minute to 2 o'clock
        for ang, ln in ((math.radians(120), 0.62), (math.radians(60), 0.78)):
            a = (cx + tx * r * 0.07 * math.cos(ang) + nx * (off + 0.08),
                 cy + ty * r * 0.07 * math.cos(ang) + ny * (off + 0.08),
                 cz + r * 0.07 * math.sin(ang))
            b = (cx + tx * r * ln * math.cos(ang) + nx * (off + 0.08),
                 cy + ty * r * ln * math.cos(ang) + ny * (off + 0.08),
                 cz + r * ln * math.sin(ang))
            m.beam(a, b, 0.16, mat_gold, depth=0.10)
        r2 = r * 0.52
        pts2 = ring(r2, 0.0, off + 0.05)
        m.add(pts2, [tuple(range(n))], mat_dark)


def _add_welsche_haube(m, cx, cy, z0, z_top, r_base, r_max, mats, lod):
    """Smooth bulbous Renaissance copper onion dome (Welsche Haube) — zero folding or faceting."""
    segs = (40, 24, 14)[lod]
    rings = (16, 10, 6)[lod]
    h = z_top - z0
    profile = []
    for k in range(rings + 1):
        t = k / rings
        zz = z0 + h * t
        if t < 0.34:
            # Smooth outward swell from octagonal cornice to widest belly
            u = t / 0.34
            rr = r_base + (r_max - r_base) * math.sin(u * math.pi * 0.5)
        elif t < 0.94:
            # Broad hemispherical bulbous Welsche Haube crown (matches ref_7.jpg)
            u = (t - 0.34) / 0.60
            rr = r_max * (math.cos(u * math.pi * 0.49) ** 0.60)
        else:
            # Tight finial neck collar
            u = (t - 0.94) / 0.06
            r94 = r_max * (math.cos(0.49 * math.pi) ** 0.60)
            rr = max(0.32, r94 * (1.0 - u) + 0.32 * u)
        profile.append((zz, rr))

    verts = []
    for zz, rr in profile:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(profile) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top_s = (len(profile) - 1) * segs
    faces.append(tuple(range(top_s, top_s + segs)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mats["copper"], smooth=True)

    # Subtle vertical standing-seam ribs on LOD0 (matches ref_7.jpg)
    if lod == 0:
        for j in range(16):
            a = math.tau * j / 16
            ca, sa = math.cos(a), math.sin(a)
            pts = [(cx + (rr + 0.06) * ca, cy + (rr + 0.06) * sa, zz) for zz, rr in profile[:-1]]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.14, mats["copper_rib"], depth=0.10, sides=4)


def _build_tower(m, cx, cy, apex_m, mats, lod):
    """Massive 98.5 m Munich Frauenkirche red-brick tower with octagonal belfry & Welsche Haube."""
    brick = mats["brick"]
    brick_d = mats["brick_dark"]
    trim = mats["trim"]
    void = mats["void"]
    gold = mats["gold"]

    w = 14.2
    hw = w * 0.5
    # Deep footing & square red-brick shaft in 5 rhythmic vertical stages (z = BASE .. 59.5 m)
    _box(m, cx - hw - 0.3, cx + hw + 0.3, cy - hw - 0.3, cy + hw + 0.3, BASE, 3.0, brick_d)
    _box(m, cx - hw, cx + hw, cy - hw, cy + hw, 3.0, 59.5, brick)

    # Corner pilaster strips & horizontal Gothic blind-tracery frieze bands (ref_6.jpg)
    for sz in (14.5, 25.0, 36.5, 48.0, 58.6):
        _box(m, cx - hw - 0.35, cx + hw + 0.35, cy - hw - 0.35, cy + hw + 0.35, sz, sz + 0.95, trim)
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                _box(m, cx + sx * (hw - 1.6) - 0.9, cx + sx * (hw - 1.6) + 0.9,
                     cy + sy * (hw - 1.6) - 0.9, cy + sy * (hw - 1.6) + 0.9, 3.0, 59.0, brick_d)
        # stepped corner buttresses with two weatherings
        for sx in (-1, 1):
            for sy in (-1, 1):
                bx = cx + sx * (hw + 0.12)
                by = cy + sy * (hw + 0.12)
                _box(m, bx - 0.62, bx + 0.62, by - 0.62, by + 0.62, 3.0, 23.0, brick)
                _box(m, bx - 0.50, bx + 0.50, by - 0.50, by + 0.50, 23.0, 37.0, brick)
                _box(m, bx - 0.39, bx + 0.39, by - 0.39, by + 0.39, 37.0, 58.8, brick)
                for sz in (22.7, 36.7):
                    _box(m, bx - 0.66, bx + 0.66, by - 0.66, by + 0.66, sz, sz + 0.30, trim)

    # Small arched tower shaft openings on lower faces
    if lod < 2:
        for nx, ny in ((-1, 0), (0, -1), (0, 1)):
            for wz in (18.5, 30.0, 41.5, 52.0):
                _pointed_window(m, cx + nx * hw, cy + ny * hw, wz, 1.5, 3.2, nx, ny, void, trim, lod)
        # blind trefoil/pointed arcading bands on the brick shaft
        for nx, ny in ((-1, 0), (0, -1), (0, 1)):
            for tier in (5.0, 33.5, 46.0):
                for k in (-1, 0, 1):
                    tx, ty = -ny, nx
                    px = cx + nx * hw + tx * k * 3.9
                    py = cy + ny * hw + ty * k * 3.9
                    _pointed_window(m, px, py, tier, 1.45, 3.7, nx, ny,
                                    brick_d, trim, lod)

    # Octagonal upper brick belfry stage (z = 59.2 .. 81.4 m) with sloped corner broaches
    r_oct = 6.75
    section(m, cx, cy, [(59.0, 7.6), (60.4, r_oct), (77.5, r_oct - 0.15), (81.4, r_oct - 0.25)],
            brick, 8, math.pi / 8.0)
    # Stone string courses around octagon (clock stage, belfry stage, attic gallery)
    for sz in (67.5, 76.8, 80.9):
        section(m, cx, cy, [(sz, r_oct + 0.22), (sz + 0.65, r_oct + 0.22)], trim, 8, math.pi / 8.0)

    # Four circular clock dials at z = 64.0 m + tall pointed belfry windows + small attic arched windows (ref_7.jpg)
    ap = r_oct * math.cos(math.pi / 8.0)
    for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        _clock_face(m, cx + nx * ap, cy + ny * ap, 63.8, 2.35, nx, ny,
                    mats["clock_dial"], mats["clock_face"], mats["gold"], lod)
        if lod < 2:
            _pointed_window(m, cx + nx * (ap - 0.08), cy + ny * (ap - 0.08), 69.2, 2.5, 6.8, nx, ny, void, trim, lod)
            # Pair of small arched gallery openings right below the dome
            tx, ty = -ny, nx
            for du in (-1.1, 1.1):
                _pointed_window(m, cx + nx * (ap - 0.15) + tx * du, cy + ny * (ap - 0.15) + ty * du,
                                77.8, 1.15, 2.5, nx, ny, void, trim, lod)

    # Smooth bulbous verdigris copper onion dome (Welsche Haube, z = 81.4 .. apex - 3.3 m)
    dome_top = apex_m - 3.3
    _add_welsche_haube(m, cx, cy, 81.4, dome_top, 6.45, 7.75, mats, lod)

    # Slender copper neck, gilded orb & finial cross reaching exact apex_m (98.57 / 98.45 m)
    section(m, cx, cy, [
        (dome_top - 0.1, 0.42), (dome_top + 1.1, 0.22),
        (dome_top + 1.75, 0.72), (dome_top + 2.40, 0.18),
        (apex_m, 0.06),
    ], gold, (10, 6, 4)[lod])


def build(m, lod):
    # Calibrated deep weathered Bavarian red-brown Gothic brick (never pink at noon)
    mats = {
        "brick": material("FrauenkircheBrick", (0.24, 0.075, 0.028), 0.91),
        "brick_dark": material("FrauenkircheBrickDark", (0.16, 0.05, 0.02), 0.94),
        "trim": material("FrauenkircheStoneTrim", (0.36, 0.32, 0.26), 0.89),
        "tile": material("FrauenkircheRoofTile", (0.30, 0.075, 0.022), 0.87),
        "tile_dark": material("FrauenkircheRoofCourse", (0.19, 0.048, 0.016), 0.91),
        "patch": material("FrauenkirchePatch1944", (0.11, 0.095, 0.08), 0.94),
        "copper": material("FrauenkircheCopperDome", (0.10, 0.27, 0.20), 0.50, metallic=0.38),
        "copper_rib": material("FrauenkircheCopperRib", (0.07, 0.19, 0.14), 0.56, metallic=0.35),
        "clock_dial": material("FrauenkircheClockDial", (0.42, 0.40, 0.355), 0.78),
        "clock_face": material("FrauenkircheClockCenter", (0.08, 0.09, 0.11), 0.75),
        "gold": material("FrauenkircheGoldOrb", (0.42, 0.315, 0.095), 0.30, metallic=0.84),
        "void": material("FrauenkircheWindow", (0.04, 0.04, 0.05), 0.85),
    }
    brick = mats["brick"]
    brick_d = mats["brick_dark"]
    trim = mats["trim"]
    tile = mats["tile"]
    void = mats["void"]

    # --- 1. Twin West Towers (North 98.57 m at y = +9.82, South 98.45 m at y = -16.08) ---
    _build_tower(m, -49.24, 9.82, 98.57, mats, lod)
    _build_tower(m, -49.24, -16.08, 98.45, mats, lod)

    # --- 2. Central West Bay between Towers (x = -56.34..-42.1, y = -9.0..+2.8) ---
    _box(m, -56.34, -42.1, -9.0, 2.8, BASE, 36.8, brick)
    # Recessed west pointed portal with stepped archivolts + central lancet
    if lod < 2:
        _pointed_window(m, -56.34, YC, 0.1, 6.9, 10.7, -1, 0, brick_d, trim,
                        lod, off=0.02)
        _pointed_window(m, -56.34, YC, 0.15, 6.1, 10.2, -1, 0, trim, trim,
                        lod, off=0.08)
    _pointed_window(m, -56.34, YC, 0.2, 5.4, 9.8, -1, 0, void, trim, lod,
                    off=0.14)
    _pointed_window(m, -56.34, YC, 12.8, 4.6, 17.5, -1, 0, void, trim, lod)
    if lod < 2:
        # west rose/oculus above the tall lancet
        cz = 32.2
        rr = 2.05
        ring = [(-56.34 - 0.10, YC + rr * math.cos(math.tau * i / 20), cz + rr * math.sin(math.tau * i / 20)) for i in range(20)]
        ring.reverse()
        m.add(ring, [tuple(range(20))], mats["gold"])
        ring2 = [(-56.34 - 0.16, YC + rr * 0.72 * math.cos(math.tau * i / 20), cz + rr * 0.72 * math.sin(math.tau * i / 20)) for i in range(20)]
        ring2.reverse()
        m.add(ring2, [tuple(range(20))], void)
        for k in range(12):
            a = math.tau * k / 12
            m.beam((-56.34 - 0.18, YC, cz),
                   (-56.34 - 0.18, YC + rr * 0.70 * math.cos(a),
                    cz + rr * 0.70 * math.sin(a)), 0.10, trim, depth=0.09)
    # Steep red-brick west gable rising cleanly between the twin towers to meet the 57.5 m roof ridge
    g_pts = [
        (-56.34, -9.2, 36.6), (-56.34, 2.9, 36.6), (-56.34, YC, 57.5),
        (-42.10, -9.2, 36.6), (-42.10, 2.9, 36.6), (-42.10, YC, 57.5),
    ]
    m.add(g_pts, [(0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (2, 5, 4, 1)], brick)

    # --- 3. Monumental Late-Gothic Hall Church Body (x = -42.5 .. +36.0, y = -23.18 .. +16.92) ---
    _box(m, -42.5, 36.0, -23.18, 16.92, BASE, 36.8, brick)
    # Continuous stone eaves cornice around the 40 m-wide hall
    _box(m, -42.6, 36.2, -23.55, 17.30, 36.2, 37.1, trim)

    # Polygonal East Apse tracing exact OSM east vertices (x = +34.85 .. +54.74)
    apse_pts = [
        (34.85, -23.19), (48.46, -19.73), (54.64, -10.68),
        (54.74, 2.92), (50.86, 8.02), (46.0, 14.5), (36.0, 16.92),
    ]
    m.prism([(x, y, BASE) for x, y in apse_pts], [(x, y, 36.8) for x, y in apse_pts], brick)
    m.prism([(x, y, 36.2) for x, y in apse_pts], [(x, y, 37.1) for x, y in apse_pts], trim)

    # Immense Steep Red Clay-Tile Hall Roof (z = 36.9 .. 57.5 m) — Munich's unmistakable silhouette!
    _gable_roof_x(m, -42.8, 36.0, -23.60, 17.35, 36.9, 57.5, tile, brick)
    # Polygonal hipped roof closing the east choir apse to east ridge apex (36.0, YC, 57.5)
    ridge_east = (36.0, YC, 57.5)
    eave_ring = [(x, y, 36.9) for x, y in apse_pts]
    st = len(m.verts)
    m.verts.extend(eave_ring + [ridge_east])
    apex_i = len(eave_ring)
    m.add_faces(st, [(i, i + 1, apex_i) for i in range(len(eave_ring) - 1)], tile)

    # Subtle mid-1944 wartime roof repair patch on south hall slope (post-Oct 1943 / Apr 1944 raids,
    # prior to the Nov/Dec 1944 roof collapse)
    if lod < 2:
        def _sz(y):
            t = (y - (-23.60)) / (YC - (-23.60))
            return 36.9 + t * (57.5 - 36.9)
        y0p, y1p = -18.0, -9.5
        z0p, z1p = _sz(y0p), _sz(y1p)
        m.add([
            (2.0, y0p, z0p + 0.14), (16.5, y0p, z0p + 0.14),
            (16.5, y1p, z1p + 0.14), (2.0, y1p, z1p + 0.14),
        ], [(0, 1, 2, 3)], mats["patch"])

    # Weathered tile courses and ridge cresting on the steep hall roof
    if lod < 2:
        tile_d = mats["tile_dark"]
        for k in range(1, 10):
            t = k / 10.0
            ys = -23.60 + t * (YC + 23.60)
            yn = 17.35 + t * (YC - 17.35)
            zs = 36.9 + t * (57.5 - 36.9)
            m.beam((-42.7, ys, zs + 0.05), (35.9, ys, zs + 0.05),
                   0.17, tile_d, depth=0.11)
            m.beam((-42.7, yn, zs + 0.05), (35.9, yn, zs + 0.05),
                   0.17, tile_d, depth=0.11)
        bx = -41.0
        while bx < 35.2:
            m.block(bx, YC, 57.45, 0.62, 0.55, 0.40, trim)
            m.block(bx, YC, 57.85, 0.30, 0.30, 0.55, trim, top=(0.05, 0.05))
            bx += 3.1

    # Tall slender Gothic pointed windows (22 m tall!) along North & South hall flanks (10 bays)
    if lod < 2:
        for bx in (-36.0, -28.0, -20.0, -12.0, -4.0, 4.0, 12.0, 20.0, 28.0):
            _pointed_window(m, bx, -23.18, 9.5, 3.0, 22.5, 0, -1, void, trim, lod)
            if bx < 10.0:
                _pointed_window(m, bx, 16.92, 9.5, 3.0, 22.5, 0, 1, void, trim, lod)
            else:
                # Upper window clearing the NE sacristy roof
                _pointed_window(m, bx, 16.92, 16.5, 3.0, 15.5, 0, 1, void, trim, lod)
        # Tall east apse windows
        for i in range(len(apse_pts) - 2):
            p0, p1 = apse_pts[i], apse_pts[i + 1]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            seg = math.hypot(dx, dy)
            if seg < 2.0:
                continue
            nx, ny = dy / seg, -dx / seg
            mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
            _pointed_window(m, mx, my, 10.0, min(3.2, seg * 0.42), 21.5, nx, ny, void, trim, lod)

    # Deep stepped buttresses with weatherings along the hall flanks and apse
    if lod < 2:
        for bx in (-40.0, -32.0, -24.0, -16.0, -8.0, 0.0, 8.0, 16.0, 24.0, 32.0):
            _buttress(m, bx, -23.18, 0, -1, BASE, 35.0, 1.55, 1.05,
                      brick, trim, lod)
        for bx in (-40.0, -32.0, -24.0, -16.0, -8.0, 0.0, 8.0):
            _buttress(m, bx, 16.92, 0, 1, BASE, 35.0, 1.55, 1.05,
                      brick, trim, lod)
        for i in range(len(apse_pts) - 1):
            p0, p1 = apse_pts[i], apse_pts[i + 1]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            seg = math.hypot(dx, dy)
            if seg < 2.0:
                continue
            nx, ny = dy / seg, -dx / seg
            _buttress(m, 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1]),
                      nx, ny, BASE, 35.5, min(1.4, seg * 0.65), 0.60,
                      brick, trim, lod)

    # --- 4. North-East Sacristy & Annex Wing (matching OSM vertices 28..33: x = +13..+56, y = +16.9..+23.19) ---
    sac_pts = [
        (13.02, 16.91), (36.0, 16.92), (50.86, 8.02),
        (56.34, 12.68), (51.36, 18.00), (36.33, 23.19), (13.01, 23.09),
    ]
    m.prism([(x, y, BASE) for x, y in sac_pts], [(x, y, 12.8) for x, y in sac_pts], brick_d)
    # Pitched roof over the main rectangular sacristy stretch (x = +13..+37) + hipped east end
    _gable_roof_x(m, 13.0, 36.5, 16.8, 23.3, 12.8, 16.8, tile, brick_d)
    m.prism([(36.0, 16.8, 12.7), (50.8, 8.2, 12.7), (56.2, 12.7, 12.7), (51.2, 18.0, 12.7), (36.3, 23.2, 12.7)],
            [(36.0, 16.8, 15.0), (49.5, 10.5, 14.2), (53.8, 13.4, 14.2), (49.8, 17.0, 14.2), (36.3, 21.0, 15.0)],
            tile)


export("munich-frauenkirche", SIZE, build, grade=(0.0, YC))
