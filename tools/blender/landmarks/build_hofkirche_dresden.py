"""Katholische Hofkirche (Kathedrale Ss. Trinitatis), Dresden (spec 0010 R22, germany-central-1944).

Gaetano Chiaveri, 1739-1755 (Italian High Baroque court cathedral on Schlossplatz /
Theaterplatz: oval-cornered outer processional ambulatory aisle with Mattielli's
rooftop saint-statue balustrades, towering clerestory nave with hipped verdigris-
copper roof, and the slender 83.3 m four-tier open columned Baroque bell tower
crowned by a copper onion cupola and gilded cross).

Mid-1944 state: standing intact (severely bombed on 13-15 February 1945, nave roof
and vaults collapsed while the tower stood). Styled in pre-war soot-darkened Elbe
sandstone and patinated verdigris copper. Plain architectural exterior only — no
flags, banners or regime decorations.

OSM anchor: way/14879154 in the pinned Saxony extract (sachsen-261201.osm.pbf),
4,341.3 m2 footprint, oriented envelope 54.799 x 96.225 m with +X bearing
140.8138 deg (+Y NE toward Schlossplatz & Augustusbruecke where the 83.3 m bell
tower stands; -Y SW choir end; +X SE Residenzschloss; -X NW Theaterplatz).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 113.7 m MSL,
local span 12.1 m). Deep -12.0 m masonry footings, no outer apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, section

SIZE = (54.799, 96.225)
BASE = -12.0


def make_materials():
    return {
        "stone": material("HofkircheSandstone", (0.18, 0.17, 0.14), 0.92),
        "stone_dark": material("HofkircheSoot", (0.12, 0.11, 0.09), 0.94),
        "trim": material("HofkircheTrim", (0.24, 0.22, 0.18), 0.89),
        "plinth": material("HofkirchePlinth", (0.10, 0.10, 0.09), 0.96),
        "copper": material("HofkircheCopper", (0.09, 0.21, 0.16), 0.56, metallic=0.40),
        "copper_dark": material("HofkircheCopperDark", (0.06, 0.15, 0.12), 0.52, metallic=0.46),
        "gold": material("HofkircheCrossGold", (0.68, 0.54, 0.18), 0.32, metallic=0.80),
        "dark": material("HofkircheWindow", (0.04, 0.04, 0.05), 0.84),
    }


def rounded_rect_ring(hx, hy, r, n_corner=5):
    """CCW 2D ring for a rectangle [-hx,hx] x [-hy,hy] with rounded Baroque corners."""
    pts = []
    corners = [
        (hx - r, -hy + r, -math.pi / 2, 0.0),
        (hx - r, hy - r, 0.0, math.pi / 2),
        (-hx + r, hy - r, math.pi / 2, math.pi),
        (-hx + r, -hy + r, math.pi, 3 * math.pi / 2),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(n_corner + 1):
            a = a0 + (a1 - a0) * (i / n_corner)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def extrude_ring(m, ring2d, z0, z1, mat, scale_top=1.0):
    lo = [(x, y, z0) for x, y in ring2d]
    hi = [(x * scale_top, y * scale_top, z1) for x, y in ring2d]
    m.prism(lo, hi, mat)


def add_open_belfry_stage(m, cx, cy, z0, h, w, core_w, col_r, mats, lod):
    """Baroque open columned belfry pavilion with recessed dark bell arches and corner urns."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    dark = mats["dark"]

    # Recessed dark bell-chamber core with arched window openings on all 4 sides
    m.block(cx, cy, z0, core_w, core_w, h, dark)
    # Four solid masonry corner piers framing the open arched bell portals
    po = w / 2.0 - (w - core_w) * 0.28
    pw = max(1.1, (w - core_w) * 0.48)
    for sx in (-1, 1):
        for sy in (-1, 1):
            px, py = cx + sx * po, cy + sy * po
            m.block(px, py, z0, pw, pw, h, stone)
            if lod < 2:
                # Paired freestanding Baroque corner columns flanking the open arches!
                column(m, px + sx * (pw * 0.45), py, z0, h - 0.3, col_r, trim, dark_st, lod, ornate=False)
                column(m, px, py + sy * (pw * 0.45), z0, h - 0.3, col_r, trim, dark_st, lod, ornate=False)
    # Heavy projecting Baroque entablature cornice + balustrade parapet
    m.block(cx, cy, z0 + h - 0.9, w + 0.4, w + 0.4, 0.9, stone)
    m.block(cx, cy, z0 + h, w + 1.5, w + 1.5, 1.1, trim)
    m.block(cx, cy, z0 + h + 1.1, w + 0.3, w + 0.3, 1.0, trim)
    # Four corner sculptural urn/statue finials on the balustrade corners
    if lod < 2:
        uo = w / 2.0 + 0.3
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(cx + sx * uo, cy + sy * uo, z0 + h + 1.8, 0.75, 0.75, 2.2, trim, top=(0.25, 0.25))


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    copper_dark = mats["copper_dark"]
    gold = mats["gold"]
    dark = mats["dark"]

    nc = (6, 4, 2)[lod]

    # =========================================================================
    # 1. OUTER BAROQUE PROCESSIONAL AMBULATORY AISLE (z = BASE .. 19.6 m)
    # =========================================================================
    # Matches way/14879154 oval-cornered footprint: 54.4 x 91.0 m rounded hull
    aisle_ring = rounded_rect_ring(27.2, 44.5, 11.5, n_corner=nc)
    aisle_plinth = rounded_rect_ring(27.5, 44.8, 11.5, n_corner=nc)
    aisle_cornice = rounded_rect_ring(27.9, 45.2, 11.5, n_corner=nc)
    extrude_ring(m, aisle_plinth, BASE, 1.8, plinth)
    extrude_ring(m, aisle_ring, 1.8, 16.0, stone)
    extrude_ring(m, aisle_cornice, 16.0, 17.2, trim)
    # Rooftop balustrade parapet around outer ambulatory aisle
    extrude_ring(m, aisle_ring, 17.2, 18.4, trim)
    # Sloped verdigris-copper ambulatory aisle roof rising toward the central nave
    extrude_ring(m, rounded_rect_ring(26.5, 43.8, 11.0, n_corner=nc), 17.8, 20.4, copper, scale_top=0.82)

    # Projecting SW choir bay (-Y, y = -48.0 .. -41.0) & NE Schlossplatz entrance porch (+Y, y = +41.0 .. +48.0)
    for sy in (-1, 1):
        py = sy * 43.2
        m.block(0.0, py, BASE, 22.8, 9.6, -BASE + 1.8, plinth)
        m.block(0.0, py, 1.8, 22.4, 9.2, 14.4, stone)
        m.block(0.0, py, 16.2, 23.4, 10.0, 1.1, trim)
        m.block(0.0, py, 17.3, 22.0, 8.8, 1.2, trim)

    # Rhythm of tall arched Baroque windows, pilasters & Mattielli saint statues along both flanks!
    if lod < 2:
        for sx in (-1, 1):
            for iy in range(11):
                wy = -31.0 + iy * 6.2
                m.block(sx * 27.32, wy, 4.2, 0.28, 2.3, 8.8, dark)
                # Rooftop saint statue silhouette atop outer balustrade
                if lod == 0:
                    m.block(sx * 27.0, wy, 18.4, 0.72, 0.72, 2.7, trim, top=(0.35, 0.35))
            # Pilasters between flank bays
            if lod == 0:
                for iy in range(12):
                    wy = -34.1 + iy * 6.2
                    m.block(sx * 27.35, wy, 1.8, 0.55, 1.0, 14.2, dark_st)
        # Rear SW choir end windows (-Y)
        for ix in (-6.5, 0.0, +6.5):
            m.block(ix, -47.92, 4.2, 2.2, 0.28, 8.8, dark)

    # =========================================================================
    # 2. TOWERING VAULTED CENTRAL CLERESTORY NAVE (z = 16.0 .. 42.5 m)
    # =========================================================================
    # High Baroque central basilica nave (x in [-14.2, +14.2], y in [-37.0, +33.0])
    nave_ring = [(x, y - 2.0) for x, y in rounded_rect_ring(14.2, 34.5, 6.5, n_corner=nc)]
    nave_cornice = [(x, y - 2.0) for x, y in rounded_rect_ring(14.9, 35.2, 6.5, n_corner=nc)]
    extrude_ring(m, nave_ring, 16.0, 34.8, stone)
    extrude_ring(m, nave_cornice, 34.8, 36.1, trim)
    extrude_ring(m, nave_ring, 36.1, 37.5, trim)
    # Steep hipped verdigris-copper nave roof (36.8 .. 42.5 m)
    nave_roof_base = [(x, y - 2.0) for x, y in rounded_rect_ring(13.6, 33.8, 6.0, n_corner=nc)]
    nave_roof_top = [(x * 0.22, (y - 2.0) * 0.80 - 0.4) for x, y in rounded_rect_ring(13.6, 33.8, 6.0, n_corner=nc)]
    m.prism([(x, y, 36.8) for x, y in nave_roof_base],
            [(x, y, 42.5) for x, y in nave_roof_top], copper_dark)

    # Clerestory windows, buttress piers & upper row of Mattielli rooftop statues along the nave
    if lod < 2:
        for sx in (-1, 1):
            for iy in range(9):
                wy = -28.0 + iy * 6.4
                m.block(sx * 14.32, wy, 22.8, 0.28, 2.5, 8.8, dark)
                if lod == 0:
                    m.block(sx * 14.0, wy, 37.5, 0.72, 0.72, 2.8, trim, top=(0.35, 0.35))
            if lod == 0:
                for iy in range(10):
                    wy = -31.2 + iy * 6.4
                    m.block(sx * 14.38, wy, 18.0, 0.65, 1.1, 16.8, dark_st)
        # Three tall clerestory windows on the rear SW choir wall (-Y)
        for ix in (-5.2, 0.0, +5.2):
            m.block(ix, -36.62, 22.8, 2.3, 0.28, 8.8, dark)

    # =========================================================================
    # 3. ICONIC 83.3 m SLENDER FOUR-TIER ITALIAN BAROQUE BELL TOWER (+Y end!)
    # =========================================================================
    tx, ty = 0.0, 37.6

    # Stage 1: Monumental Schlossplatz West Frontispiece & Grand Portal (z = 1.8 .. 38.5 m)
    m.block(tx, ty + 2.5, 1.8, 19.6, 15.2, 15.0, stone)
    m.block(tx, ty + 2.5, 16.8, 20.6, 16.0, 1.1, trim)
    # Grand portal archway + flanking paired giant columns facing Schlossplatz (+Y)
    m.block(tx, ty + 10.20, 1.8, 4.4, 0.45, 9.6, dark)
    if lod < 2:
        for sx in (-1, 1):
            for dx in (3.4, 4.9, 7.6):
                column(m, sx * dx, ty + 10.25, 1.8, 14.8, 0.48, trim, dark_st, lod, ornate=False)
                column(m, sx * dx, ty + 8.15, 18.0, 18.5, 0.45, trim, dark_st, lod, ornate=False)

    # Stage 2: Lower Tower Shaft & Grand Arched Choir Window (z = 17.8 .. 39.5 m)
    m.block(tx, ty, 17.8, 16.4, 15.8, 20.6, stone)
    m.block(tx, ty, 38.4, 17.8, 17.2, 1.2, trim)
    m.block(tx, ty, 39.6, 16.6, 16.0, 1.2, trim)
    # Tall arched window facing Schlossplatz (+Y) and side (+/-X) bays
    m.block(tx, ty + 8.02, 23.5, 4.6, 0.35, 11.4, dark)
    for sx in (-1, 1):
        m.block(sx * 8.32, ty, 24.0, 0.35, 4.2, 10.5, dark)
        # Concave Baroque volute shoulder buttresses stepping from nave cornice into tower
        m.block(sx * 10.6, ty + 0.5, 17.8, 5.2, 8.6, 10.5, stone, top=(2.2, 5.2))

    # Stage 3: First Open Columned Baroque Belfry Pavilion (z = 40.8 .. 53.5 m)
    add_open_belfry_stage(m, tx, ty, 40.8, 11.8, 13.0, 7.6, 0.42, mats, lod)

    # Stage 4: Second Slender Open Columned Belfry Lantern (z = 54.4 .. 66.4 m)
    add_open_belfry_stage(m, tx, ty, 54.4, 10.8, 9.2, 5.2, 0.32, mats, lod)

    # Stage 5: Sculptural Verdigris-Copper Onion Cupola, Finial Neck & Gilded Cross (66.4 .. 83.3 m!)
    n_s = (24, 16, 10)[lod]
    onion_levels = [
        (66.4, 3.65), (67.4, 4.35), (68.7, 4.55),
        (70.0, 3.85), (71.2, 2.30), (72.2, 1.35),
        (73.2, 1.65), (74.2, 1.15), (76.4, 0.95),
        (78.2, 0.52), (79.2, 0.78), (80.0, 0.28),
    ]
    verts = []
    for zz, rr in onion_levels:
        for i in range(n_s):
            a = math.tau * i / n_s
            verts.append((tx + rr * math.cos(a), ty + rr * math.sin(a), zz))
    faces = []
    for k in range(len(onion_levels) - 1):
        for i in range(n_s):
            j = (i + 1) % n_s
            faces.append((k * n_s + i, k * n_s + j,
                          (k + 1) * n_s + j, (k + 1) * n_s + i))
    top_s = (len(onion_levels) - 1) * n_s
    faces.append(tuple(range(top_s, top_s + n_s)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, copper, smooth=True)

    # Gilded Cathedral Cross crowning the tower at 83.30 m!
    m.block(tx, ty, 79.9, 0.24, 0.24, 3.4, gold)
    m.block(tx, ty, 82.0, 1.50, 0.24, 0.24, gold)


if __name__ == "__main__":
    export("hofkirche-dresden", SIZE, build)
