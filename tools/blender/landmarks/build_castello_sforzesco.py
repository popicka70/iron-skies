"""Castello Sforzesco, Milan — mid-1944 state (spec 0010, italy-north-1944).

15th-century brick ducal fortress built by Francesco Sforza (from 1450) on the
14th-c. Visconti castle foundations; restored 1893-1905 by Luca Beltrami, who
rebuilt the 70 m Torre del Filarete (1905). Roughly 200 m square fortress with
two massive diamond-rusticated granite round corner towers (Torrione di Santo
Spirito and Torrione del Carmine), two rear square corner towers (Torre
Castellana and Torre Falconiera), the 40 m inner Torre di Bona, the large
front Piazza d'Armi, and the twin rear inner citadels (Cortile della Rocchetta
and Corte Ducale).

Mid-1944 state:
- Heavily struck during the August 1943 RAF bombing raids (8 and 14-16 August
  1943; Lombardia Beni Culturali & Civico Archivio Fotografico records).
- The Torre del Filarete, corner Torrioni, Torre di Bona, and outer curtains
  withstood the raids, while the upper floors and roofs of the Cortile della
  Rocchetta wings and the dividing Sala della Balla suffered catastrophic roof
  collapse and fire (rebuilt post-war by BBPR).
- Accordingly, the model renders the Rocchetta wings and Sala della Balla as
  roofless, soot-scarred hollow brick shells, while the Torre del Filarete,
  Torrioni, Torre di Bona, curtains and Corte Ducale stand roofed.

OSM anchor: relation/1918 in nord-ovest-261203.osm.pbf (36,702.4 m2, oriented
envelope 221.817 x 202.382 m, heading 38.6017 deg; +X NE along the SE main
facade, -Y SE toward Piazza Castello / Via Dante, +Y NW toward Parco Sempione).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_castello_sforzesco.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (221.817, 202.382)
BASE = -8.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _hip_roof(m, x0, x1, y0, y1, z0, z1, mat, *, hip_x=None, hip_y=None):
    dx, dy = x1 - x0, y1 - y0
    hx = min(dx * 0.45, dy * 0.48) if hip_x is None else hip_x
    hy = min(dy * 0.45, dx * 0.48) if hip_y is None else hip_y
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    if dx >= dy:
        ra = (x0 + hx, 0.5 * (y0 + y1), z1)
        rb = (x1 - hx, 0.5 * (y0 + y1), z1)
        m.add([*lo, ra, rb], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)
    else:
        ra = (0.5 * (x0 + x1), y0 + hy, z1)
        rb = (0.5 * (x0 + x1), y1 - hy, z1)
        m.add([*lo, ra, rb], [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], mat)


def _curtain_wall(m, x0, x1, y0, y1, z_eave, z_ridge, lod, brick, brick_dark, roof, dark):
    """Brick fortification curtain with overhanging machicolated roof gallery."""
    _box(m, x0, x1, y0, y1, BASE, z_eave - 2.6, brick)
    # Machicolated overhang band + roofed embrasure parapet (ref_1.jpg)
    _box(m, x0 - 0.55, x1 + 0.55, y0 - 0.55, y1 + 0.55, z_eave - 2.6, z_eave - 1.5, brick_dark)
    _box(m, x0 - 0.45, x1 + 0.45, y0 - 0.45, y1 + 0.45, z_eave - 1.5, z_eave, brick)
    _hip_roof(m, x0 - 0.85, x1 + 0.85, y0 - 0.85, y1 + 0.85, z_eave, z_ridge, roof, hip_x=2.2, hip_y=2.2)
    if lod == 0:
        # Dark embrasure slots along the covered wall-walk (ref_1.jpg)
        dx, dy = x1 - x0, y1 - y0
        if dx > dy:
            n = max(3, int(dx / 6.0))
            for i in range(n):
                xm = x0 + (i + 0.5) * dx / n
                _box(m, xm - 0.75, xm + 0.75, y0 - 0.52, y0 - 0.36, z_eave - 1.4, z_eave - 0.25, dark)
                _box(m, xm - 0.75, xm + 0.75, y1 + 0.36, y1 + 0.52, z_eave - 1.4, z_eave - 0.25, dark)
        else:
            n = max(3, int(dy / 6.0))
            for i in range(n):
                ym = y0 + (i + 0.5) * dy / n
                _box(m, x0 - 0.52, x0 - 0.36, ym - 0.75, ym + 0.75, z_eave - 1.4, z_eave - 0.25, dark)
                _box(m, x1 + 0.36, x1 + 0.52, ym - 0.75, ym + 0.75, z_eave - 1.4, z_eave - 0.25, dark)


def _ruined_wing(m, x0, x1, y0, y1, z_top, lod, brick, brick_soot, dark):
    """August 1943 bomb-gutted roofless brick wing shell (Rocchetta & Sala della Balla)."""
    t = 1.65
    # Four perimeter masonry walls around a hollow dark rubble floor
    _box(m, x0, x1, y0, y0 + t, BASE, z_top, brick)
    _box(m, x0, x1, y1 - t, y1, BASE, z_top - 0.8, brick_soot)
    _box(m, x0, x0 + t, y0 + t, y1 - t, BASE, z_top - 0.4, brick)
    _box(m, x1 - t, x1, y0 + t, y1 - t, BASE, z_top - 1.2, brick_soot)
    # Charred rubble interior floor 2.8 m below wall top so the gutted hollow reads clearly from air!
    _box(m, x0 + t, x1 - t, y0 + t, y1 - t, BASE, z_top - 3.6, dark)
    if lod < 2:
        # Broken jagged parapet masonry teeth & blackened window voids
        dx, dy = x1 - x0, y1 - y0
        if dx >= dy:
            n = max(3, int(dx / 7.5))
            for i in range(n):
                xm = x0 + (i + 0.5) * dx / n
                if i % 2 == 0:
                    _box(m, xm - 1.8, xm + 1.8, y0, y0 + t, z_top, z_top + 1.4, brick_soot)
                _box(m, xm - 0.9, xm + 0.9, y0 - 0.08, y0 + 0.12, 4.0, 7.6, dark)
                _box(m, xm - 0.9, xm + 0.9, y1 - 0.12, y1 + 0.08, 4.0, 7.6, dark)
        else:
            n = max(3, int(dy / 7.5))
            for i in range(n):
                ym = y0 + (i + 0.5) * dy / n
                if i % 2 == 0:
                    _box(m, x0, x0 + t, ym - 1.8, ym + 1.8, z_top, z_top + 1.3, brick_soot)
                _box(m, x0 - 0.08, x0 + 0.12, ym - 0.9, ym + 0.9, 4.0, 7.6, dark)
                _box(m, x1 - 0.12, x1 + 0.08, ym - 0.9, ym + 0.9, 4.0, 7.6, dark)


def _build_filarete_tower(m, lod, brick, brick_dark, stone, trim, roof, cupola, dark):
    """Iconic 70 m Torre del Filarete (rebuilt 1905 by Beltrami), centred (-6.4, -82.8)."""
    cx, cy = -6.4, -82.8
    # Stage 1: Massive rectangular gatehouse shaft (22 x 16.8 m, z = BASE..31.5 m)
    _box(m, cx - 11.0, cx + 11.0, cy - 8.4, cy + 8.4, BASE, 24.5, brick)
    # Projecting machicolated cornice + covered upper gallery (z = 24.5..31.5 m, ref_1.jpg)
    _box(m, cx - 11.8, cx + 11.8, cy - 9.2, cy + 9.2, 24.5, 26.8, brick_dark)
    _box(m, cx - 11.6, cx + 11.6, cy - 9.0, cy + 9.0, 26.8, 31.2, brick)
    # Overhanging tiled roof skirt of Stage 1
    _box(m, cx - 12.6, cx + 12.6, cy - 10.0, cy + 10.0, 31.0, 32.8, roof,
         )
    # Tapered roof cap transitioning to Stage 2
    lo = [(cx - 12.4, cy - 9.8, 31.5), (cx + 12.4, cy - 9.8, 31.5),
          (cx + 12.4, cy + 9.8, 31.5), (cx - 12.4, cy + 9.8, 31.5)]
    hi = [(cx - 6.0, cy - 5.8, 34.0), (cx + 6.0, cy - 5.8, 34.0),
          (cx + 6.0, cy + 5.8, 34.0), (cx - 6.0, cy + 5.8, 34.0)]
    m.prism(lo, hi, roof)

    # Gate archway, pale stone relief panel & marble niche on SE face (-Y, ref_1.jpg)
    if lod < 2:
        _box(m, cx - 2.6, cx + 2.6, cy - 8.6, cy - 8.2, 0.0, 6.2, dark)
        _box(m, cx - 3.6, cx + 3.6, cy - 8.55, cy - 8.3, 6.4, 13.4, trim)
        _box(m, cx - 1.8, cx + 1.8, cy - 8.6, cy - 8.3, 18.2, 23.6, trim)
        # Upper gallery embrasures
        for sx in (-8.5, -5.0, -1.5, 1.5, 5.0, 8.5):
            _box(m, cx + sx - 0.7, cx + sx + 0.7, cy - 9.15, cy - 8.85, 27.6, 30.2, dark)

    # Stage 2: Square brick clock tower (11.6 x 11.6 m, z = 32.5..46.8 m)
    _box(m, cx - 5.8, cx + 5.8, cy - 5.8, cy + 5.8, 32.5, 43.2, brick)
    _box(m, cx - 6.4, cx + 6.4, cy - 6.4, cy + 6.4, 43.2, 44.8, brick_dark)
    _box(m, cx - 6.3, cx + 6.3, cy - 6.3, cy + 6.3, 44.8, 46.6, brick)
    # Corner Ghibelline merlons on Stage 2 parapet (ref_1.jpg)
    if lod < 2:
        for sx in (-5.6, 0.0, 5.6):
            for sy in (-5.6, 5.6):
                _box(m, cx + sx - 0.85, cx + sx + 0.85, cy + sy - 0.85, cy + sy + 0.85, 46.6, 48.2, brick)
        # Iconic sunburst clock dial on SE (-Y) face (vertical octagon flush on -Y, ref_1.jpg)
        c_pts = [(cx + 2.35 * math.cos(math.tau * k / 12), cy - 5.98, 38.9 + 2.35 * math.sin(math.tau * k / 12))
                 for k in range(12)]
        m.add(c_pts, [tuple(range(12))], trim)
        c_in = [(cx + 1.80 * math.cos(math.tau * k / 12), cy - 6.06, 38.9 + 1.80 * math.sin(math.tau * k / 12))
                for k in range(12)]
        m.add(c_in, [tuple(range(12))], dark)

    # Stage 3: Square brick belfry (7.8 x 7.8 m, z = 46.6..58.0 m)
    _box(m, cx - 3.9, cx + 3.9, cy - 3.9, cy + 3.9, 46.6, 56.8, brick)
    _box(m, cx - 4.3, cx + 4.3, cy - 4.3, cy + 4.3, 56.6, 58.2, trim)
    if lod < 2:
        for sgn in (-1, 1):
            _box(m, cx - 1.35, cx + 1.35, cy + sgn * 3.85 - 0.15, cy + sgn * 3.85 + 0.15, 49.5, 54.8, dark)
            _box(m, cx + sgn * 3.85 - 0.15, cx + sgn * 3.85 + 0.15, cy - 1.35, cy + 1.35, 49.5, 54.8, dark)

    # Stage 4: Octagonal brick lantern (r = 3.1 m, z = 58.2..64.2 m)
    lan_s = (8, 8, 6)[lod]
    section(m, cx, cy, [(58.2, 3.1), (63.6, 3.0), (64.2, 3.35)], brick, lan_s, math.pi / 8)
    if lod < 2:
        section(m, cx, cy, [(59.4, 3.15), (62.8, 3.15)], dark, lan_s, math.pi / 8)
        for i in range(lan_s):
            a = math.pi / 8 + math.tau * i / lan_s
            m.beam((cx + 3.15 * math.cos(a), cy + 3.15 * math.sin(a), 58.4),
                   (cx + 3.15 * math.cos(a), cy + 3.15 * math.sin(a), 63.8), 0.48, trim, sides=4)

    # Stage 5: Dark copper/lead ogee cupola + finial cross reaching 70.5 m (ref_1.jpg)
    section(m, cx, cy, [
        (64.2, 3.30), (65.4, 3.15), (67.2, 2.35), (68.6, 1.05), (69.3, 0.35),
    ], cupola, (12, 8, 6)[lod])
    m.beam((cx, cy, 69.0), (cx, cy, 71.2), 0.18, trim, sides=6, end_width=0.06)


def _build_torrione(m, cx, cy, r, z_eave, z_apex, lod, stone, brick_dark, roof, dark):
    """Massive round diamond-rusticated granite corner tower (Carmine / Santo Spirito)."""
    segs = (24, 16, 10)[lod]
    # Battered lower granite base + vertical faceted granite drum
    section(m, cx, cy, [
        (BASE, r + 0.8), (0.0, r + 0.5), (5.0, r), (z_eave - 2.6, r),
        (z_eave - 1.6, r + 0.65), (z_eave, r + 0.55),
    ], stone, segs)
    # Dark roofed embrasure band under conical terracotta roof
    section(m, cx, cy, [(z_eave - 1.5, r + 0.58), (z_eave - 0.4, r + 0.58)], brick_dark, segs)
    # Smooth conical terracotta tile roof (never folds at apex)
    section(m, cx, cy, [
        (z_eave, r + 1.05), (z_eave + (z_apex - z_eave) * 0.55, r * 0.48), (z_apex, 0.25),
    ], roof, segs)
    if lod == 0:
        for i in range(12):
            a = math.tau * i / 12
            px, py = cx + (r + 0.6) * math.cos(a), cy + (r + 0.6) * math.sin(a)
            _box(m, px - 0.5, px + 0.5, py - 0.5, py + 0.5, z_eave - 1.35, z_eave - 0.35, dark)


def build(mesh, lod):
    # Calibrated deep brownish-red Lombard brick (avoids pink/salmon lift in Godot noon light!)
    brick = material("Castello Sforzesco Lombard brick", (0.21, 0.088, 0.048), 0.93)
    brick_dark = material("Weathered dark brick", (0.14, 0.062, 0.036), 0.95)
    brick_soot = material("1943 bomb-scorched brick", (0.10, 0.052, 0.038), 0.96)
    stone = material("Serizzo granite rustication", (0.35, 0.34, 0.31), 0.90)
    trim = material("Lombard stone trim", (0.50, 0.47, 0.41), 0.86)
    roof = material("Weathered terracotta roof", (0.24, 0.095, 0.044), 0.90)
    cupola = material("Filarete dark lead cupola", (0.14, 0.16, 0.15), 0.65, 0.28)
    dark = material("Embrasure and ruin interior", (0.042, 0.038, 0.036), 0.98, double_sided=True)
    gravel = material("Courtyard earth gravel", (0.11, 0.105, 0.085), 0.97)

    # 1. Sunk dark earth-gravel courtyard ground STRICTLY inside the fortress walls
    #    (No bright slab; prevents floating/apron artifacts while matching relation/1918 plan!)
    _box(mesh, -95.0, 81.0, -76.0, 84.0, BASE, -0.20, gravel)

    # 2. Outer Curtain Walls around Piazza d'Armi (SE front, SW flank, NE flank)
    #    SE front curtain (y = -85..-75) flanking Torre del Filarete
    _curtain_wall(mesh, -95.0, -17.0, -85.0, -75.5, 16.5, 19.8, lod, brick, brick_dark, roof, dark)
    _curtain_wall(mesh, 4.2, 80.5, -85.0, -75.5, 16.5, 19.8, lod, brick, brick_dark, roof, dark)
    #    SW flank curtain (x = -103..-94, y = -82..+78)
    _curtain_wall(mesh, -103.5, -93.8, -82.0, 77.5, 16.2, 19.4, lod, brick, brick_dark, roof, dark)
    #    NE flank curtain (x = +78..+87, y = -82..+78)
    _curtain_wall(mesh, 78.2, 87.8, -82.0, 77.5, 16.2, 19.4, lod, brick, brick_dark, roof, dark)

    # 3. Two Massive Round Rusticated Corner Torrioni on SE facade (OSM rel/18022564 & 18022567)
    _build_torrione(mesh, -100.8, -91.0, 12.2, 24.5, 31.8, lod, stone, brick_dark, roof, dark)
    _build_torrione(mesh, 86.2, -90.6, 12.2, 24.5, 31.8, lod, stone, brick_dark, roof, dark)

    # 4. Iconic 70 m Torre del Filarete (OSM rel/18241944, rebuilt 1905)
    _build_filarete_tower(mesh, lod, brick, brick_dark, stone, trim, roof, cupola, dark)

    # 5. Rear Square Corner Towers & Ponticella di Ludovico il Moro
    #    Torre Castellana (NW/W corner: x = -105.5..-81.5, y = +76.5..+100.5)
    _box(mesh, -105.4, -81.6, 76.5, 100.5, BASE, 22.0, brick)
    _box(mesh, -106.0, -81.0, 76.0, 101.0, 21.5, 23.0, brick_dark)
    _hip_roof(mesh, -106.2, -80.8, 75.8, 101.2, 23.0, 28.5, roof, hip_x=6.0, hip_y=6.0)
    #    Torre Falconiera (N/NE corner: x = +66.2..+90.0, y = +77.4..+101.0)
    _box(mesh, 66.2, 90.0, 77.4, 101.0, BASE, 24.5, brick)
    _box(mesh, 65.6, 90.6, 76.8, 101.6, 24.0, 25.6, brick_dark)
    _hip_roof(mesh, 65.4, 90.8, 76.6, 101.8, 25.6, 31.5, roof, hip_x=6.0, hip_y=6.0)
    #    Ponticella di Ludovico il Moro (covered bridge wing: x = +87..+110.8, y = +74.2..+85.3)
    _box(mesh, 87.0, 110.8, 74.2, 85.3, BASE, 12.2, brick)
    _hip_roof(mesh, 86.6, 111.0, 73.8, 85.7, 12.2, 15.2, roof, hip_x=2.0, hip_y=2.0)

    # 6. Inner 40 m Torre di Bona (OSM rel/18241950: x = -37.2..-23.8, y = +20.4..+31.2)
    _box(mesh, -37.2, -23.8, 20.4, 31.2, BASE, 35.5, brick)
    _box(mesh, -37.8, -23.2, 19.8, 31.8, 34.5, 36.2, brick_dark)
    _hip_roof(mesh, -38.0, -23.0, 19.6, 32.0, 36.2, 40.5, roof, hip_x=3.5, hip_y=3.5)

    # 7. Corte Ducale (NE inner ducal palace around x = -3.4..+59.0, y = +43.2..+71.1) — standing roofed
    #    North range (y = +71..+95)
    _curtain_wall(mesh, -16.0, 67.0, 71.0, 95.0, 17.5, 22.8, lod, brick, brick_dark, roof, dark)
    #    East range (x = +58..+79, y = +32..+78)
    _curtain_wall(mesh, 58.0, 79.0, 32.0, 78.0, 16.8, 21.6, lod, brick, brick_dark, roof, dark)
    #    South dividing portico wing of Corte Ducale (x = -4..+60, y = +26..+43.5)
    _curtain_wall(mesh, -4.0, 60.0, 26.5, 43.2, 15.8, 20.4, lod, brick, brick_dark, roof, dark)
    #    Central dividing spine between Corte Ducale and Rocchetta (x = -24..-3, y = +32..+74)
    _curtain_wall(mesh, -24.0, -3.4, 32.0, 74.0, 16.5, 21.2, lod, brick, brick_dark, roof, dark)

    # 8. Cortile della Rocchetta & Sala della Balla (NW citadel around x = -77..-41, y = +37..+72)
    #    MID-1944 BOMBED STATE: August 1943 RAF raids gutted & collapsed roofs of the Rocchetta
    #    and Sala della Balla -> rendered as roofless, soot-scarred hollow brick shells!
    _ruined_wing(mesh, -94.0, -76.5, 26.5, 78.0, 16.5, lod, brick, brick_soot, dark)   # West Rocchetta wing
    _ruined_wing(mesh, -82.0, -23.0, 72.0, 94.5, 16.8, lod, brick, brick_soot, dark)   # North Rocchetta wing
    _ruined_wing(mesh, -41.5, -24.0, 31.0, 73.0, 16.0, lod, brick, brick_soot, dark)   # East Rocchetta wing (Sala della Balla)
    _ruined_wing(mesh, -94.0, -37.0, 22.5, 37.0, 15.6, lod, brick, brick_soot, dark)   # South Rocchetta / Ghirlanda front

    #    Central rear gate passage (Porta del Barco / north exit to Parco Sempione)
    _box(mesh, -14.0, -2.0, 93.5, 98.0, BASE, 15.5, brick)
    _box(mesh, -10.5, -5.5, 93.0, 98.5, 0.0, 8.2, dark)


if __name__ == "__main__":
    export("castello-sforzesco", SIZE, build, grade=(-6.4, -82.8))
