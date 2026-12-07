"""Dresden Zwinger, Saxony (spec 0010 R22, germany-central-1944).

Matthaeus Daniel Poeppelmann and Balthasar Permoser, 1710-1728 (Late Baroque
Elbe sandstone festival courtyard with the Kronentor, Langgalerie, Wallpavillon,
Glockenspielpavillon, four corner pavilions and curved Bogengalerien), closed on
the northeast by Gottfried Semper's 1847-1855 Neo-Renaissance Sempergalerie.

Mid-1944 state: standing intact (heavily gutted on 13-15 February 1945). Styled
in pre-war soot-darkened Elbe sandstone with dark patinated verdigris-copper
mansard roofs and the gilded Polish royal crown atop the Kronentor onion dome.
Plain architectural exterior only — no flags, banners or regime decorations.

OSM anchor: relation/4283218 in the pinned Saxony extract (sachsen-261201.osm.pbf),
29,714.1 m2 footprint, oriented envelope 166.168 x 228.048 m with +X bearing
48.8317 deg (+X NE along Sempergalerie toward Theaterplatz, -X SW along
Langgalerie & Kronentor, +Y NW toward Wallpavillon, -Y SE toward
Glockenspielpavillon).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 111.15 m MSL,
local span 8.74 m). Deep -10.0 m masonry footings with muted enclosed courtyard
garden parterres (no bright outer apron).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, section

SIZE = (166.168, 228.048)
BASE = -10.0


def make_materials():
    return {
        "stone": material("ZwingerSandstone", (0.19, 0.18, 0.14), 0.91),
        "stone_dark": material("ZwingerWeathered", (0.13, 0.12, 0.10), 0.94),
        "trim": material("ZwingerTrim", (0.25, 0.23, 0.19), 0.89),
        "plinth": material("ZwingerPlinth", (0.11, 0.10, 0.09), 0.96),
        "copper": material("ZwingerCopper", (0.09, 0.22, 0.16), 0.56, metallic=0.38),
        "copper_dark": material("ZwingerCopperDark", (0.06, 0.16, 0.12), 0.52, metallic=0.44),
        "gold": material("KronentorCrownGold", (0.68, 0.54, 0.18), 0.32, metallic=0.80),
        "dark": material("ZwingerWindow", (0.04, 0.04, 0.05), 0.84),
        # Muted terrain-toned courtyard garden surfaces (no glare!)
        "gravel": material("CourtGravel", (0.17, 0.16, 0.14), 0.96),
        "lawn": material("CourtLawn", (0.10, 0.17, 0.09), 0.95),
        "water": material("CourtPool", (0.06, 0.10, 0.12), 0.28),
    }


def add_mansard_pavilion(m, cx, cy, w, d, z_eave, h_roof, mats, lod, *,
                         yaw=0.0, windows=True):
    """Baroque two-storey Zwinger pavilion with curved verdigris-copper mansard roof."""
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    dark_c = mats["copper_dark"]
    dark = mats["dark"]

    c, s = math.cos(yaw), math.sin(yaw)

    def pt(u, v, z):
        return (cx + u * c - v * s, cy + u * s + v * c, z)

    def box(u0, v0, z0, bw, bd, bh, mat, top=None):
        tw, td = top or (bw, bd)
        lo = [pt(u0 + sx * bw / 2, v0 + sy * bd / 2, z0)
              for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        hi = [pt(u0 + sx * tw / 2, v0 + sy * td / 2, z0 + bh)
              for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        m.prism(lo, hi, mat)

    # Footing + body + cornice
    box(0, 0, BASE, w + 0.5, d + 0.5, -BASE + 2.0, plinth)
    box(0, 0, 2.0, w, d, z_eave - 2.0, stone)
    box(0, 0, z_eave - 0.3, w + 1.1, d + 1.1, 1.0, trim)
    # Baroque balustrade parapet around roof base
    box(0, 0, z_eave + 0.7, w + 0.4, d + 0.4, 1.1, trim)

    # Tall windows on all 4 facades
    if windows and lod < 2:
        nx = max(2, int(w // 4.5))
        for i in range(nx):
            u = -w * 0.38 + i * (w * 0.76 / max(1, nx - 1))
            for sy in (-1, 1):
                box(u, sy * (d / 2 + 0.08), 2.4, 1.8, 0.24, z_eave * 0.34, dark)
                if z_eave > 12.5:
                    box(u, sy * (d / 2 + 0.08), z_eave * 0.52, 1.8, 0.24, z_eave * 0.34, dark)
        ny = max(2, int(d // 4.5))
        for i in range(ny):
            v = -d * 0.38 + i * (d * 0.76 / max(1, ny - 1))
            for sx in (-1, 1):
                box(sx * (w / 2 + 0.08), v, 2.4, 0.24, 1.8, z_eave * 0.34, dark)
                if z_eave > 12.5:
                    box(sx * (w / 2 + 0.08), v, z_eave * 0.52, 0.24, 1.8, z_eave * 0.34, dark)

    # Two-stage Baroque curved copper mansard roof
    z_m1 = z_eave + 1.5
    box(0, 0, z_m1, w - 0.6, d - 0.6, h_roof * 0.58, copper,
        top=(w * 0.66, d * 0.66))
    box(0, 0, z_m1 + h_roof * 0.58, w * 0.66, d * 0.66, h_roof * 0.42, dark_c,
        top=(w * 0.22, d * 0.22))


def add_kronentor(m, cx, cy, mats, lod):
    """Poeppelmann's world-famous Kronentor (Crown Gate) at the center of the Langgalerie."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    copper = mats["copper"]
    gold = mats["gold"]
    dark = mats["dark"]
    plinth = mats["plinth"]

    # Massive rusticated lower gate piers flanking an open central archway (z = BASE .. 10.6)
    m.block(cx, cy - 5.2, BASE, 15.0, 5.2, -BASE + 10.6, stone)
    m.block(cx, cy + 5.2, BASE, 15.0, 5.2, -BASE + 10.6, stone)
    # Archway spandrel bridge over the central passage (z = 7.4 .. 10.6)
    m.block(cx, cy, 7.4, 15.0, 5.6, 3.2, stone)
    # Buried sill under passage
    m.block(cx, cy, BASE, 15.0, 6.0, -BASE - 0.2, plinth)
    # Heavy projecting gallery cornice at z = 10.6
    m.block(cx, cy, 10.4, 16.4, 16.4, 1.1, trim)

    # Open four-arched Baroque upper pavilion (z = 11.5 .. 19.8)
    # Four heavy corner columned piers leaving open arched portals on all 4 sides!
    for sx in (-1, 1):
        for sy in (-1, 1):
            px, py = cx + sx * 4.4, cy + sy * 4.4
            m.block(px, py, 11.5, 3.4, 3.4, 7.8, stone)
            if lod < 2:
                column(m, px + sx * 1.4, py + sy * 1.4, 11.5, 7.6, 0.48, trim, dark_st, lod, ornate=False)
    # Upper arch bridge + baroque cornice at z = 19.3 .. 20.6
    m.block(cx, cy, 18.2, 12.6, 12.6, 1.3, stone)
    m.block(cx, cy, 19.5, 13.8, 13.8, 1.1, trim)

    # Iconic bulbous verdigris-copper onion dome + tall neck pedestal (z = 20.6 .. 28.4, zero folding!)
    n_s = (24, 16, 10)[lod]
    onion_levels = [
        (20.6, 5.2), (21.6, 6.45), (22.9, 6.65),
        (24.1, 5.10), (25.0, 2.75), (25.8, 1.85),
        (26.8, 2.15), (27.7, 1.55), (28.3, 1.15),
    ]
    verts = []
    for zz, rr in onion_levels:
        for i in range(n_s):
            a = math.tau * i / n_s
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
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

    # Gilded Polish Royal Crown atop the Kronentor finial (z = 28.2 .. 31.8 m!)
    section(m, cx, cy, [
        (28.2, 1.35), (29.0, 1.65), (29.8, 2.15),
        (30.6, 1.85), (31.2, 0.75), (31.8, 0.15),
    ], gold, (16, 10, 6)[lod])


def add_curved_gallery(m, cx, cy, r_in, r_out, a0, a1, z_top, mats, lod):
    """Curved Baroque Bogengalerie (arcaded gallery with roof balustrade)."""
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    dark = mats["dark"]
    n = (14, 9, 6)[lod]
    for i in range(n):
        ta = a0 + (a1 - a0) * (i / n)
        tb = a0 + (a1 - a0) * ((i + 1) / n)
        ca, sa = math.cos(ta), math.sin(ta)
        cb, sb = math.cos(tb), math.sin(tb)
        lo_p = [(cx + r_in * ca, cy + r_in * sa, BASE),
                (cx + r_out * ca, cy + r_out * sa, BASE),
                (cx + r_out * cb, cy + r_out * sb, BASE),
                (cx + r_in * cb, cy + r_in * sb, BASE)]
        hi_p = [(p[0], p[1], 1.5) for p in lo_p]
        m.prism(lo_p, hi_p, plinth)
        hi_w = [(p[0], p[1], z_top) for p in lo_p]
        m.prism(hi_p, hi_w, stone)
        # Balustrade parapet rim along both inner and outer edges
        hi_c = [(p[0], p[1], z_top + 1.1) for p in lo_p]
        m.prism(hi_w, hi_c, trim)
        # Individual arched arcade windows on inner court face (spaced cleanly between stone piers)
        if lod < 2 and i % 2 == 0:
            tm = (ta + tb) / 2.0
            cm, sm = math.cos(tm), math.sin(tm)
            tx, ty = -sm * 1.15, cm * 1.15
            ox, oy = cx + (r_in - 0.14) * cm, cy + (r_in - 0.14) * sm
            m.add([
                (ox + tx, oy + ty, 2.2), (ox - tx, oy - ty, 2.2),
                (ox - tx, oy - ty, z_top - 1.4), (ox + tx, oy + ty, z_top - 1.4),
            ], [(0, 1, 2, 3)], dark)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    dark = mats["dark"]
    gravel = mats["gravel"]
    lawn = mats["lawn"]
    water = mats["water"]

    # =========================================================================
    # 1. ENCLOSED BAROQUE COURTYARD GARDEN FLOOR (muted gravel, lawns, 4 pools)
    # =========================================================================
    # Buried base under courtyard (tucked cleanly inside walls) + muted gravel surface at z = 0.08
    m.block(-9.0, 0.0, BASE, 132.0, 140.0, -BASE + 0.08, plinth)
    m.block(-9.0, 0.0, 0.08, 128.0, 136.0, 0.06, gravel)
    # Four symmetrical Baroque grass parterres + reflecting pools
    for sx in (-1, 1):
        for sy in (-1, 1):
            px, py = -8.0 + sx * 30.0, sy * 32.0
            m.block(px, py, 0.14, 42.0, 44.0, 0.08, lawn)
            m.block(px, py, 0.22, 16.0, 18.0, 0.06, water)

    # =========================================================================
    # 2. SEMPERGALERIE (NE side, +X in [+54, +78], y in [-56, +72], Gottfried Semper 1855)
    # =========================================================================
    sg_x, sg_y = 66.5, 8.0
    sg_w, sg_l = 21.5, 126.0
    m.block(sg_x, sg_y, BASE, sg_w + 0.6, sg_l + 0.6, -BASE + 2.5, plinth)
    # Two-storey Neo-Renaissance sandstone gallery wing (z = 2.5 .. 19.5)
    m.block(sg_x, sg_y, 2.5, sg_w, sg_l, 17.0, stone)
    m.block(sg_x, sg_y, 19.5, sg_w + 1.2, sg_l + 1.2, 1.2, trim)
    # Two separate hipped copper roofs flanking the central Sempergalerie triumphal dome pavilion
    m.block(sg_x, sg_y - 38.0, 20.7, sg_w - 0.8, 48.0, 4.0, copper, top=(4.0, 42.0))
    m.block(sg_x, sg_y + 38.0, 20.7, sg_w - 0.8, 48.0, 4.0, copper, top=(4.0, 42.0))
    # Central Sempergalerie Triumphal Arch Pavilion & Copper Dome (z = 0 .. 27.5 m!)
    m.block(sg_x, sg_y, 2.5, sg_w + 3.0, 26.0, 19.0, stone)
    m.block(sg_x, sg_y, 21.5, sg_w + 4.2, 27.2, 1.3, trim)
    # Flat-topped Baroque copper dome over Sempergalerie center
    m.block(sg_x, sg_y, 22.8, 17.5, 19.5, 4.6, copper, top=(10.5, 12.0))
    # Grand arched tunnel opening + flanking portals + 3 upper triumphal gallery windows
    for sx in (-1, 1):
        fx = sg_x + sx * (sg_w / 2 + 1.62)
        m.block(fx, sg_y, 0.4, 0.35, 5.8, 9.6, dark)
        if lod < 2:
            for dy in (-7.2, +7.2):
                m.block(fx, sg_y + dy, 2.8, 0.30, 2.8, 6.2, dark)
                m.block(fx, sg_y + dy, 11.4, 0.30, 2.8, 6.6, dark)
            m.block(fx, sg_y, 11.2, 0.32, 4.6, 7.6, dark)
    # Rhythm of arched Renaissance gallery windows along both faces of Sempergalerie
    if lod < 2:
        for i in range(18):
            wy = sg_y - 58.0 + i * 6.8
            if abs(wy - sg_y) < 12.0:
                continue
            for sx in (-1, 1):
                m.block(sg_x + sx * (sg_w / 2 + 0.10), wy, 4.2, 0.25, 2.6, 5.5, dark)
                m.block(sg_x + sx * (sg_w / 2 + 0.10), wy, 11.4, 0.25, 2.6, 6.2, dark)

    # =========================================================================
    # 3. LANGGALERIE & KRONENTOR (SW side, -X in [-82, -68], y in [-70, +66])
    # =========================================================================
    # Long single-storey arched Baroque sandstone galleries north and south of Kronentor
    for sy_lo, sy_hi in ((-64.0, -9.5), (+5.5, +62.0)):
        ym = (sy_lo + sy_hi) / 2.0
        yl = sy_hi - sy_lo
        m.block(-75.2, ym, BASE, 13.6, yl, -BASE + 1.5, plinth)
        m.block(-75.2, ym, 1.5, 13.0, yl, 8.8, stone)
        m.block(-75.2, ym, 10.3, 13.8, yl + 0.4, 1.1, trim)
        # Recessed row of tall arched gallery windows along both faces
        if lod < 2:
            n_w = int(yl // 4.8)
            for i in range(n_w):
                wy = sy_lo + 2.4 + i * (yl - 4.8) / max(1, n_w - 1)
                for sx in (-1, 1):
                    m.block(-75.2 + sx * 6.60, wy, 2.4, 0.24, 2.2, 6.2, dark)

    # Iconic Kronentor (Crown Gate) right at the center of the Langgalerie (-75.2, -2.0)!
    add_kronentor(m, -75.2, -2.0, mats, lod)

    # =========================================================================
    # 4. FOUR CORNER PAVILIONS + CURVED BOGENGALERIEN + WALLPAVILLON + GLOCKENSPIELPAVILLON
    # =========================================================================
    # Four two-storey Baroque corner pavilions (Mathematisch-Physikalischer Salon,
    # Porzellansammlung, Franzoesischer Pavillon, Deutscher Pavillon)
    add_mansard_pavilion(m, -70.0, +74.0, 22.0, 22.0, 14.2, 6.2, mats, lod)   # NW Salon
    add_mansard_pavilion(m, -68.0, -76.0, 22.0, 22.0, 14.2, 6.2, mats, lod)   # SW Porzellan
    add_mansard_pavilion(m, +46.0, +82.0, 22.0, 22.0, 14.2, 6.2, mats, lod)   # NE Franzoesischer
    add_mansard_pavilion(m, +46.0, -72.0, 22.0, 22.0, 14.2, 6.2, mats, lod)   # SE Deutscher

    # Curved Baroque Bogengalerien sweeping from the corner pavilions to the NW Wallpavillon (+Y)
    add_curved_gallery(m, -12.0, +68.0, 34.0, 45.0, 0.15, math.pi * 0.40, 10.2, mats, lod)
    add_curved_gallery(m, -12.0, +68.0, 34.0, 45.0, math.pi * 0.60, math.pi - 0.15, 10.2, mats, lod)
    # Monumental NW Wallpavillon (Rampart Pavilion, y = +102, ~25 m tall!)
    add_mansard_pavilion(m, -14.0, +104.0, 28.0, 20.0, 17.5, 7.6, mats, lod)

    # Curved Baroque Bogengalerien sweeping to the SE Glockenspielpavillon (-Y)
    add_curved_gallery(m, -10.0, -68.0, 34.0, 45.0, -math.pi + 0.15, -math.pi * 0.60, 10.2, mats, lod)
    add_curved_gallery(m, -10.0, -68.0, 34.0, 45.0, -math.pi * 0.40, -0.15, 10.2, mats, lod)
    # Monumental SE Glockenspielpavillon (Carillon Pavilion, y = -104, ~25 m tall!)
    add_mansard_pavilion(m, -8.0, -104.0, 28.0, 20.0, 17.5, 7.6, mats, lod)

    # Courtyard floor extensions inside the two curved bow bays (matches relation/4283218 bow rings!)
    for sy, cy_b in ((+1, +68.0), (-1, -68.0)):
        section(m, -11.0, cy_b, [(BASE, 36.0), (0.12, 36.0)], gravel, (20, 14, 8)[lod])


if __name__ == "__main__":
    export("zwinger-dresden", SIZE, build)
