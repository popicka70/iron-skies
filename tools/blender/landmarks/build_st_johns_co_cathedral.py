"""St John's Co-Cathedral (Kon-Katidral ta' San Gwann), Valletta, Malta — mid-1944 state.

Conventual Church of the Knights of St John designed by Maltese military architect
Girolamo Cassar (built 1573-1578): austere fortress-like Mannerist exterior in warm
Maltese globigerina limestone, flanked by twin square three-stage bell towers with
octagonal spires (SE tower carrying the three-dial clock and roof bell-cot), barrel-
vaulted central nave (no dome), flanked by side-chapel aisles and 2-storey Republic St
/ Oratory wings.

Published dimensions & mid-1944 state:
- Footprint: 65.17 x 43.72 m (way/23352829, 2,840.7 m2; published 65 x 40 m).
- Central barrel-vaulted nave ~22 m ridge; twin bell towers ~29.5 m parapet, octagonal
  spires ~36.5 m (cross finials ~38.5 m).
- Mid-1944 state: escaped destruction during the 1940-42 Siege of Malta; sustained
  minor/moderate 1941-42 blast and shrapnel damage to the belfries, main portico and
  Chapel of the Langue of Germany (SE flank), modelled standing in weathered limestone
  with unlit dark windows and subtle blast-darkening on the SE chapel bay.

OSM anchor: way/23352829 in malta-261204.osm.pbf (oriented envelope 65.170 x 43.717 m,
long edge bearing 41.6841 deg: -X SW main facade facing Misrah San Gwann, +X NE apse,
+Y NW Republic Street flank, -Y SE Merchants Street / Oratory flank).
Height source: europe-30m-tiles-1944 (51.07..54.41 m MSL, 3.35 m slope; ground_fit =
"max_skirt" with -8 m limestone footings).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_st_johns_co_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import pediment, section

SIZE = (65.170, 43.717)
BASE = -8.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _barrel_vault_x(m, x0, x1, y_half, z_spring, rise, mat, lod):
    """Low-curved Maltese stone barrel-vault exterior roof spanning X."""
    n = (10, 6, 4)[lod]
    pts0, pts1 = [], []
    for i in range(n + 1):
        ang = math.pi * i / n
        y = -y_half * math.cos(ang)
        z = z_spring + rise * math.sin(ang)
        pts0.append((x0, y, z))
        pts1.append((x1, y, z))
    # Close bottom across spring line
    pts0.append((x0, -y_half, z_spring - 0.3))
    pts1.append((x1, -y_half, z_spring - 0.3))
    m.prism(pts0, pts1, mat)


def _arch_panel(m, x, yc, y_half, z0, z_spring, mat, n=8):
    """A dark semicircular-headed opening painted on an X-facing wall."""
    pts = [(x, yc - y_half, z0), (x, yc + y_half, z0), (x, yc + y_half, z_spring)]
    for i in range(1, n + 1):
        a = math.pi * i / n
        pts.append((x, yc + y_half * math.cos(a), z_spring + y_half * math.sin(a)))
    m.add(pts, [tuple(range(len(pts)))], mat)


def _balustrade_y(m, x, y0, y1, z0, z1, mat, lod, count=9):
    """Stone balustrade running along Y at fixed X (base/rail + turned balusters)."""
    _box(m, x - 0.16, x + 0.16, y0, y1, z0, z0 + 0.20, mat)
    _box(m, x - 0.18, x + 0.18, y0, y1, z1 - 0.18, z1, mat)
    if lod < 2:
        n = count if lod == 0 else max(3, count // 2)
        r = 0.13 if lod == 0 else 0.16
        for i in range(n):
            y = y0 + (i + 0.5) * (y1 - y0) / n
            section(m, x, y, [(z0 + 0.20, r * 1.15), (z0 + 0.33, r),
                              (z1 - 0.32, r), (z1 - 0.19, r * 1.2)], mat, 6 if lod == 0 else 4)


def _balustrade_x(m, y, x0, x1, z0, z1, mat, lod, count=9):
    """Stone balustrade running along X at fixed Y."""
    _box(m, x0, x1, y - 0.16, y + 0.16, z0, z0 + 0.20, mat)
    _box(m, x0, x1, y - 0.18, y + 0.18, z1 - 0.18, z1, mat)
    if lod < 2:
        n = count if lod == 0 else max(3, count // 2)
        r = 0.13 if lod == 0 else 0.16
        for i in range(n):
            x = x0 + (i + 0.5) * (x1 - x0) / n
            section(m, x, y, [(z0 + 0.20, r * 1.15), (z0 + 0.33, r),
                              (z1 - 0.32, r), (z1 - 0.19, r * 1.2)], mat, 6 if lod == 0 else 4)


def _quoins(m, x, y, z0, z1, mat, lod, step=1.25):
    """Alternating rusticated corner quoins."""
    if lod >= 2:
        return
    n = int((z1 - z0) / step)
    for k in range(n):
        z = z0 + k * step
        out = 0.42 if k % 2 == 0 else 0.30
        _box(m, x - out, x + out, y - out, y + out, z, z + step * 0.62, mat)


def _build_facade_and_towers(m, lod, stone, stone_dark, trim, spire_mat, dial_mat, bronze, void):
    """Fortress-like Mannerist SW facade (-X = -32.5 m) and twin spired bell towers."""
    xf = -32.50
    xb = -22.50

    # 1. Central facade wall between the twin towers (y = -8.2..+8.2, z = BASE..19.2 m)
    _box(m, xf, xb, -8.4, 8.4, BASE, 0.0, stone_dark)
    _box(m, xf, xb, -8.4, 8.4, 0.0, 19.0, stone)
    # Horizontal cornice stringcourses and shallow ashlar course lines across facade
    _box(m, xf - 0.45, xb, -8.6, 8.6, 10.6, 11.2, trim)
    _box(m, xf - 0.55, xb, -8.6, 8.6, 18.6, 19.3, trim)
    if lod < 2:
        for zz in (3.6, 6.9, 14.6):
            _box(m, xf - 0.08, xb, -8.4, 8.4, zz, zz + 0.16, stone_dark)

    # Central triangular Mannerist pediment (ref stjohns_cc0.jpg: y = -7.2..+7.2, z = 19.2..22.4)
    f_front = lambda u, v, p: (xf - p, u, v)
    pediment(m, f_front, 7.2, 19.2, 3.2, stone, trim, depth=0.65)
    # Bronze bust of the Saviour in the pediment + Maltese cross finial
    if lod < 2:
        _box(m, xf - 0.75, xf - 0.25, -0.8, 0.8, 19.4, 20.9, bronze)
        m.beam((xf - 0.35, 0.0, 22.3), (xf - 0.35, 0.0, 24.4), 0.14, bronze, sides=4)
        m.beam((xf - 0.35, -0.55, 23.6), (xf - 0.35, 0.55, 23.6), 0.12, bronze, sides=4)

    # Projecting Doric main entrance portico + balustraded balcony (ref stjohns_cc0.jpg)
    _box(m, xf - 2.3, xf + 0.1, -3.9, 3.9, BASE, 0.6, stone_dark)  # steps/plinth
    _box(m, xf - 2.1, xf + 0.1, -3.7, 3.7, 7.8, 9.0, trim)         # portico entablature
    # Balcony as a real base + rail + turned stone balusters.
    _box(m, xf - 2.15, xf + 0.1, -3.75, 3.75, 9.0, 9.22, trim)
    _balustrade_y(m, xf - 2.05, -3.55, 3.55, 9.22, 10.2, trim, lod, 11)
    _balustrade_x(m, -3.68, xf - 2.15, xf - 0.2, 9.22, 10.2, trim, lod, 3)
    _balustrade_x(m, 3.68, xf - 2.15, xf - 0.2, 9.22, 10.2, trim, lod, 3)
    # Twin projecting Doric columns framing the arched doorway
    for cy in (-2.9, 2.9):
        section(m, xf - 1.55, cy, [(0.6, 0.58), (7.8, 0.50)], trim, (12, 8, 6)[lod])
        if lod == 0:
            _box(m, xf - 1.72, xf - 1.38, cy - 0.34, cy + 0.34, 7.58, 7.8, trim)
            _box(m, xf - 1.70, xf - 1.40, cy - 0.32, cy + 0.32, 0.6, 0.82, trim)
    # Deep arched main doorway recess + upper balcony window inside semicircular arch hood
    _arch_panel(m, xf - 0.22, 0.0, 2.0, 0.6, 5.0, void, 8)
    _box(m, xf - 0.20, xf + 0.2, -1.6, 1.6, 10.2, 13.8, void)
    if lod < 2:
        # Deep stone portals orders around the doorway.
        for dy in (-2.32, 2.32):
            _box(m, xf - 0.36, xf - 0.10, dy - 0.26, dy + 0.26, 0.6, 6.4, trim)
        for k in range(5):
            a = math.pi * (k + 0.5) / 5
            bx = xf - 0.34
            m.beam((bx, 2.0 * math.cos(a), 5.0 + 2.0 * math.sin(a)),
                   (bx, 2.55 * math.cos(a), 5.0 + 2.55 * math.sin(a)),
                   0.20, trim, depth=0.26, sides=4)
        # Semicircular arch hood above balcony window + two flanking facade niches
        _box(m, xf - 0.45, xf + 0.1, -3.4, 3.4, 13.8, 14.8, trim)
        for ny in (-5.6, 5.6):
            _box(m, xf - 0.20, xf + 0.2, ny - 1.0, ny + 1.0, 3.2, 7.2, stone_dark)
            _box(m, xf - 0.30, xf - 0.18, ny - 0.7, ny + 0.7, 3.4, 6.9, void)
        # Broken Mannerist pediment over the balcony: two raking cornices with a gap.
        _box(m, xf - 0.55, xf - 0.05, -4.9, 4.9, 14.8, 15.25, trim)
        for sgn in (-1, 1):
            m.beam((xf - 0.30, sgn * 4.9, 15.2), (xf - 0.30, sgn * 1.15, 17.15),
                   0.42, trim, depth=0.52, sides=4)
            m.beam((xf - 0.30, sgn * 4.4, 15.55), (xf - 0.30, sgn * 1.45, 16.95),
                   0.20, stone_dark, depth=0.30, sides=4)
        # Central cartouche in the pediment gap, standing on the cornice.
        _box(m, xf - 0.44, xf - 0.10, -0.85, 0.85, 15.25, 17.0, trim)
        _box(m, xf - 0.50, xf - 0.38, -0.55, 0.55, 15.6, 16.5, void)
        m.beam((xf - 0.44, 0.0, 16.9), (xf - 0.44, 0.0, 17.8), 0.10, bronze, sides=4)
        m.beam((xf - 0.44, -0.4, 17.35), (xf - 0.44, 0.4, 17.35), 0.08, bronze, sides=4)

    # 2. Twin Fortress-Like Bell Towers (y = ±12.8 m, each 9.6 x 9.6 m, x = -32.5..-22.9)
    for sgn in (-1, 1):
        ty = sgn * 12.9
        # Stage 1 (base -> 11.2 m)
        _box(m, xf, xb, ty - 4.8, ty + 4.8, BASE, 0.0, stone_dark)
        _box(m, xf, xb, ty - 4.8, ty + 4.8, 0.0, 11.2, stone)
        _box(m, xf - 0.45, xb + 0.45, ty - 5.15, ty + 5.15, 10.9, 11.6, trim)
        # Stage 2 (11.6 -> 20.6 m, clock stage on SE sgn=-1 tower)
        _box(m, xf + 0.25, xb - 0.25, ty - 4.55, ty + 4.55, 11.6, 20.4, stone)
        _box(m, xf - 0.35, xb + 0.35, ty - 4.95, ty + 4.95, 20.1, 20.9, trim)
        # Stage 3 (belfry 20.9 -> 29.4 m, arched bell openings on all four sides)
        _box(m, xf + 0.45, xb - 0.45, ty - 4.35, ty + 4.35, 20.9, 28.8, stone)
        _box(m, xf - 0.15, xb + 0.15, ty - 4.75, ty + 4.75, 28.5, 29.6, trim)
        # Balustraded belfry parapet (base/rail + turned balusters)
        _box(m, xf + 0.20, xb - 0.20, ty - 4.55, ty + 4.55, 29.6, 29.82, trim)
        _balustrade_x(m, ty - 4.45, xf + 0.55, xb - 0.55, 29.82, 30.6, trim, lod, 7)
        _balustrade_x(m, ty + 4.45, xf + 0.55, xb - 0.55, 29.82, 30.6, trim, lod, 7)
        _balustrade_y(m, xf + 0.55, ty - 4.25, ty + 4.25, 29.82, 30.6, trim, lod, 7)
        _balustrade_y(m, xb - 0.55, ty - 4.25, ty + 4.25, 29.82, 30.6, trim, lod, 7)
        # Corner pinnacles at the belfry parapet corners.
        if lod < 2:
            for px in (xf + 0.55, xb - 0.55):
                for py in (ty - 4.35, ty + 4.35):
                    section(m, px, py, [(30.6, 0.38), (31.2, 0.30), (32.3, 0.06)],
                            spire_mat, 8, math.pi / 8)

        # Open belfry arched windows on all 4 faces + hanging bronze bell (LOD0/1)
        if lod < 2:
            _box(m, xf + 0.25, xb - 0.25, ty - 1.55, ty + 1.55, 22.4, 27.2, void)
            _box(m, xf + 3.2, xb - 3.2, ty - 4.55, ty + 4.55, 22.4, 27.2, void)
            # Louver slats on the west and both flank faces.
            for zz in (22.8, 23.8, 24.8, 25.8, 26.8):
                _box(m, xf + 0.18, xf + 0.30, ty - 1.55, ty + 1.55, zz, zz + 0.17, trim)
                for sy in (-1, 1):
                    _box(m, xf + 3.3, xb - 3.3, ty + sy * 4.55, ty + sy * 4.72, zz, zz + 0.17, trim)
            # Hanging bronze bell silhouette inside belfry
            section(m, 0.5 * (xf + xb), ty, [(24.4, 0.85), (25.8, 0.48), (26.2, 0.25)], bronze, 8)

        # Three-dial famous clock on the SE (-Y, right) tower (ref stjohns_cc0.jpg!)
        if sgn < 0 and lod < 2:
            # Main upper dial + two smaller side dials (day/month & moon) with dark rim & hands
            for dy_c, dz_c, rad in [(0.0, 17.5, 1.85), (-2.05, 14.3, 1.05), (2.05, 14.3, 1.05)]:
                pts_r = [(xf + 0.06, ty + dy_c + (rad + 0.14) * math.cos(a), dz_c + (rad + 0.14) * math.sin(a))
                         for a in (math.tau * i / 12 for i in range(12))]
                m.prism([(xf + 0.28, y, z) for _, y, z in pts_r], pts_r, stone_dark)
                pts_c = [(xf + 0.02, ty + dy_c + rad * math.cos(a), dz_c + rad * math.sin(a))
                         for a in (math.tau * i / 12 for i in range(12))]
                m.prism([(xf + 0.16, y, z) for _, y, z in pts_c], pts_c, dial_mat)
                if lod == 0:
                    m.beam((xf - 0.04, ty + dy_c, dz_c), (xf - 0.04, ty + dy_c + rad * 0.7, dz_c + rad * 0.2), 0.11, void, sides=4)
                    m.beam((xf - 0.04, ty + dy_c, dz_c), (xf - 0.04, ty + dy_c - rad * 0.25, dz_c + rad * 0.55), 0.11, void, sides=4)
            # Small roof bell-cot (kampnar) in front of the SE spire (ref stjohns_cc0.jpg!)
            _box(m, xf + 0.5, xf + 2.0, ty - 2.2, ty + 2.2, 30.4, 34.4, trim)
            _box(m, xf + 0.35, xf + 2.15, ty - 1.1, ty + 1.1, 31.0, 33.8, void)
            _arch_panel(m, xf + 0.32, ty, 1.0, 31.2, 32.4, void, 6)
            if lod == 0:
                for zz in (31.4, 32.2, 33.0):
                    _box(m, xf + 0.28, xf + 0.42, ty - 1.05, ty + 1.05, zz, zz + 0.14, trim)
            section(m, xf + 1.25, ty, [(32.2, 0.60), (33.3, 0.35)], bronze, 8)
        elif sgn > 0 and lod < 2:
            # NW (+Y) tower arched middle windows (ref stjohns_cc0.jpg)
            _box(m, xf + 0.10, xf + 0.4, ty - 0.9, ty + 0.9, 15.8, 18.6, void)
            _box(m, xf + 0.10, xf + 0.4, ty - 0.7, ty + 0.7, 12.6, 14.5, void)

        # Iconic pale octagonal stone pyramid spire (30.4 -> 36.8 m) + orb & iron cross (38.8 m)
        section(m, 0.5 * (xf + xb), ty, [
            (30.4, 2.85),
            (36.8, 0.14),
        ], spire_mat, 8, math.pi / 8)
        if lod < 2:
            # Eight fluted arris ribs along the spire.
            scx = 0.5 * (xf + xb)
            for i in range(8):
                a = math.pi / 8.0 + math.tau * i / 8.0
                m.beam((scx + 2.85 * math.cos(a), ty + 2.85 * math.sin(a), 30.5),
                       (scx + 0.14 * math.cos(a), ty + 0.14 * math.sin(a), 36.75),
                       0.09, spire_mat, depth=0.11, sides=4)
            section(m, scx, ty, [(36.7, 0.38), (37.3, 0.38), (37.5, 0.10)], bronze, 8)
            m.beam((scx, ty, 37.4), (scx, ty, 39.2), 0.12, bronze, sides=4)
            m.beam((scx, ty - 0.55, 38.4), (scx, ty + 0.55, 38.4), 0.10, bronze, sides=4)

    # Rusticated corner quoins on the facade-side tower corners.
    for sx in (xf, xb):
        for sy in (-17.7, 17.7):
            _quoins(m, sx, sy, 0.3, 10.4, trim, lod)


def _build_nave_chapels_and_annexes(m, lod, stone, stone_dark, trim, roof_stone, scorch, void):
    """Main barrel-vaulted nave (no dome), side chapels, apse and Republic St / Oratory wings."""
    # 1. Central high Mannerist nave (x = -22.5..+24.5, y = -8.6..+8.6, walls to 18.5 m, barrel vault to 22.0 m)
    _box(m, -22.5, 24.5, -8.6, 8.6, BASE, 0.0, stone_dark)
    _box(m, -22.5, 24.5, -8.6, 8.6, 0.0, 18.5, stone)
    _barrel_vault_x(m, -22.4, 24.6, 8.6, 18.4, 3.6, roof_stone, lod)
    # Transverse stone barrel-vault buttress ribs along the nave exterior (ref Cassar's fortress nave!)
    if lod < 2:
        for rx in (-16.0, -9.0, -2.0, 5.0, 12.0, 19.0):
            _box(m, rx - 0.7, rx + 0.7, -9.4, 9.4, 12.0, 19.2, trim)
            # Clerestory arched windows between ribs
            for sgn in (-1, 1):
                _box(m, rx + 2.2, rx + 4.8, sgn * 8.4, sgn * 8.8, 13.8, 17.2, void)

    # 2. East Choir / Apse block (+X = +24.5..+32.5, y = -9.6..+9.6, z = 0..17.6 m)
    _box(m, 24.5, 32.5, -9.6, 9.6, BASE, 0.0, stone_dark)
    _box(m, 24.5, 32.5, -9.6, 9.6, 0.0, 17.4, stone)
    _box(m, 24.4, 32.6, -9.8, 9.8, 17.2, 18.2, trim)

    # 3. Side Chapel Aisles (8 Chapels of the Langues: x = -22.5..+26.0, y = ±8.6..±16.0, z = 0..13.2 m)
    for sgn in (-1, 1):
        y0, y1 = (8.6, 16.0) if sgn > 0 else (-16.0, -8.6)
        _box(m, -22.5, 26.5, y0, y1, BASE, 0.0, stone_dark)
        _box(m, -22.5, 26.5, y0, y1, 0.0, 13.2, stone)
        _box(m, -22.6, 26.6, y0, y1, 13.0, 13.8, trim)
        # Subtle 1941-42 blast-darkened stonework at SE German Chapel bay (sgn=-1, x=14..24)
        if sgn < 0 and lod < 2:
            _box(m, 14.0, 23.0, -16.1, -15.6, 6.0, 13.0, scorch)
            # Soot blackening on the street-facing SE annex wall: uneven shrapnel streaks.
            for sx0, sx1, sz0, sz1 in ((14.5, 16.3, 2.4, 8.8), (17.8, 19.2, 4.0, 10.9),
                                       (21.0, 23.6, 1.9, 7.4), (25.0, 26.4, 4.4, 9.8)):
                _box(m, sx0, sx1, -21.90, -21.80, sz0, sz1, scorch)
            # Soot streak and shattered window scars above the damaged bay.
            _box(m, 15.0, 20.5, -16.12, -15.65, 13.0, 15.2, scorch)
            for k in range(4):
                _box(m, 15.5 + k * 1.5, 16.9 + k * 1.5, -16.15, -15.7, 9.0 + k * 0.7,
                     10.4 + k * 0.7, scorch)
        # Stepped ashlar courses along the chapel walls.
        if lod < 2:
            for zz in (4.2, 8.8):
                _box(m, -22.5, 26.5, y1 - 0.10, y1 + 0.05, zz, zz + 0.14, stone_dark)

    # 4. Outer Flank Wings filling the full 65.17 x 43.72 m OSM block:
    # - NW (+Y, Republic St arcade/annex seen on left in stjohns_pd.jpg!): y = +16.0..+21.85, x = -32.4..+32.4
    # - SE (-Y, Oratory of the Beheading of St John & Sacristy): y = -21.85..-16.0, x = -32.4..+32.4
    for sgn in (-1, 1):
        y0, y1 = (15.8, 21.82) if sgn > 0 else (-21.82, -15.8)
        _box(m, -32.4, 32.4, y0, y1, BASE, 0.0, stone_dark)
        _box(m, -32.4, 32.4, y0, y1, 0.0, 11.4, stone)
        _box(m, -32.5, 32.5, y0 - 0.1, y1 + 0.1, 11.2, 12.0, trim)
        # Rhythmic shuttered/hooded Mannerist windows along Republic St & Merchants St (ref stjohns_pd.jpg)
        if lod < 2:
            wy = 21.85 if sgn > 0 else -21.85
            for i in range(10):
                wx = -28.0 + i * 6.2
                _box(m, wx - 0.9, wx + 0.9, wy - 0.25, wy + 0.25, 2.2, 5.2, void)
                _box(m, wx - 0.9, wx + 0.9, wy - 0.25, wy + 0.25, 6.6, 9.5, void)
                if lod == 0:
                    _box(m, wx - 1.25, wx + 1.25, wy - 0.35, wy + 0.35, 9.5, 9.95, trim)
            # Two shallow ashlar course lines along the street front.
            for zz in (3.9, 8.2):
                _box(m, -32.4, 32.4, y1 - 0.10, y1 + 0.04, zz, zz + 0.14, stone_dark)
        # Corner quoins at the outer wing corners.
        for sx in (-32.4, 32.4):
            _quoins(m, sx, y1, 0.3, 10.4, trim, lod)

    # NE rear corners completing the footprint rectangle cleanly (x = 26.5..32.5, y = ±9.6..±16.0)
    for sgn in (-1, 1):
        y0, y1 = (9.6, 16.0) if sgn > 0 else (-16.0, -9.6)
        _box(m, 26.5, 32.4, y0, y1, BASE, 11.4, stone)
        _box(m, 26.4, 32.5, y0, y1, 11.2, 12.0, trim)

    # Buttressed flank side-chapels (no main dome; the stepped barrel vault is preserved).
    if lod < 2:
        for wx in (-24.9, -12.5, -0.1, 12.3, 24.7):
            for sgn in (-1, 1):
                wy = 21.82 if sgn > 0 else -21.82
                _box(m, wx - 0.55, wx + 0.55, min(wy, wy + sgn * 0.62), max(wy, wy + sgn * 0.62),
                     0.2, 6.4, stone)
                _box(m, wx - 0.50, wx + 0.50, min(wy, wy + sgn * 0.44), max(wy, wy + sgn * 0.44),
                     6.4, 9.6, stone)
                _box(m, wx - 0.62, wx + 0.62, min(wy, wy + sgn * 0.68), max(wy, wy + sgn * 0.68),
                     6.2, 6.6, trim)
                _box(m, wx - 0.60, wx + 0.60, min(wy, wy + sgn * 0.50), max(wy, wy + sgn * 0.50),
                     9.6, 10.0, trim)

    # 1941-42 shrapnel damage: a small tumbled limestone pile at the SE annex base.
    if lod == 0:
        for bx, by, bw, bh in ((16.5, -22.3, 1.6, 0.55), (18.6, -22.5, 1.2, 0.42),
                               (14.3, -22.2, 1.1, 0.35), (20.3, -22.6, 0.9, 0.30)):
            m.block(bx, by, 0.0, bw, 1.1, bh, stone_dark)


def build(mesh, lod):
    # Warm golden honey Maltese globigerina limestone calibrated in linear RGB for noon sun
    stone = material("Globigerina limestone facade", (0.42, 0.31, 0.16), 0.88)
    stone_dark = material("Weathered limestone plinth", (0.27, 0.20, 0.11), 0.93)
    trim = material("Carved cornice limestone", (0.50, 0.38, 0.21), 0.84)
    roof_stone = material("Limestone barrel-vault roof", (0.34, 0.26, 0.15), 0.91)
    spire_mat = material("Pale limewashed spire stone", (0.52, 0.45, 0.33), 0.84)
    dial_mat = material("Astronomical clock dial", (0.56, 0.53, 0.46), 0.78)
    bronze = material("Aged bronze bells and bust", (0.14, 0.18, 0.14), 0.58, 0.40)
    scorch = material("1941-42 blast-scarred stone", (0.11, 0.095, 0.075), 0.96)
    void = material("Unlit doorway and belfry recess", (0.055, 0.050, 0.045), 0.96, double_sided=True)

    _build_facade_and_towers(mesh, lod, stone, stone_dark, trim, spire_mat, dial_mat, bronze, void)
    _build_nave_chapels_and_annexes(mesh, lod, stone, stone_dark, trim, roof_stone, scorch, void)


if __name__ == "__main__":
    export("st-johns-co-cathedral", SIZE, build, grade=(32.59, -21.86))
