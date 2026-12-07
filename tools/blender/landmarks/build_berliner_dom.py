"""Berliner Dom (Berlin Cathedral), Berlin (spec 0010 R09, germany-north-1944).

Julius and Otto Raschdorff, 1894-1905 (Neo-Renaissance / Neo-Baroque Silesian
sandstone and patinated copper). Originally 114-116 m to the cross of the tall
1905 baroque lantern and four ornate domed corner bell towers (post-war
reconstruction lowered the dome to 98 m and simplified the four corner towers).

Mid-1944 state (after 24 May 1944 Allied air raid):
  - On 24 May 1944 a liquid-incendiary bomb struck the main dome lantern
    (Berliner Dom history, berlinerdom.de). The peat-insulated timber boarding
    beneath the outer copper shell burned completely; the heavy lantern
    collapsed straight down through the inner masonry dome into the
    Predigtkirche and Hohenzollern crypt.
  - Verified against the CC0 Alsos Mission photograph taken 1 August 1945
    (`File:Berlin Cathedral (Berliner Dom).jpg`, AIP Emilio Segre Visual
    Archives, Alsos H42): the main lantern (z = 86..114 m) is completely gone,
    leaving an open circular oculus at z ~ 84.5 m; the outer copper cladding of
    the main dome burned away, exposing the curved dark steel/iron structural
    rib-and-purlin skeleton over a scorched open interior void, with only
    ragged soot-blackened remnants near the lower attic springing.
  - Of the four 1905 corner bell towers, the NW Lustgarten tower (+X, +Y) has
    lost its cupola and lantern (standing as an open burnt stone belfry shell
    visible on the right of Alsos H42), while the NE Spree tower (left of Alsos
    H42) and the southern pair retain their 1905 baroque copper cupolas and
    lanterns with soot-weathered stonework.
  - Plain architectural exterior only — no flags, banners or regime decorations.

OSM anchor: way/313670734 in the pinned Berlin extract (berlin-261201.osm.pbf),
5,271.9 m2 footprint, oriented envelope 89.167 x 76.331 m with long edge
bearing 316.9160 deg (+X NW, -X SE toward Tauf- und Traukirche, +Y SW out the
grand Lustgarten front portico, -Y NE toward the Spree river and altar apse).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 38.01 m MSL,
local span 5.92 m). Deep -10.0 m stone footings with no bright flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, pediment, section

SIZE = (89.167, 76.331)
BASE = -10.0


def make_materials():
    return {
        "stone": material("DomSandstone", (0.22, 0.20, 0.16), 0.90),
        "stone_dark": material("DomWeathered", (0.15, 0.14, 0.115), 0.93),
        "soot": material("DomFireSoot", (0.065, 0.06, 0.055), 0.96),
        "trim": material("DomTrim", (0.27, 0.245, 0.195), 0.88),
        "plinth": material("DomPlinth", (0.12, 0.115, 0.105), 0.95),
        "copper": material("DomCopper", (0.095, 0.22, 0.165), 0.58, metallic=0.32),
        "copper_dark": material("DomCopperRib", (0.065, 0.15, 0.115), 0.54, metallic=0.40),
        "iron": material("DomBurntIron", (0.06, 0.055, 0.055), 0.62, metallic=0.62),
        "roof": material("DomSlate", (0.10, 0.105, 0.115), 0.84),
        "gold": material("DomGilt", (0.58, 0.45, 0.16), 0.36, metallic=0.76),
        "dark": material("DomWindow", (0.035, 0.035, 0.042), 0.85),
    }


def add_ribbed_dome(m, cx, cy, z0, r, h, mat, rib_mat, lod, *,
                    ribs=16, power=0.80, top_r=0.18):
    """Smooth high-profile Baroque ribbed copper dome (no apex folding)."""
    segs = (36, 24, 14)[lod]
    rings = (12, 8, 5)[lod]
    levels = []
    for k in range(rings + 1):
        t = (math.pi / 2.0) * (k / rings)
        zz = z0 + h * math.sin(t)
        rr = max(r * top_r, r * (math.cos(t) ** power))
        levels.append((zz, rr))

    verts = []
    for zz, rr in levels:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(levels) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top_s = (len(levels) - 1) * segs
    faces.append(tuple(range(top_s, top_s + segs)))
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces, mat, smooth=True)

    n_ribs = ribs if lod == 0 else (ribs // 2 if lod == 1 else 0)
    for j in range(n_ribs):
        a = math.tau * j / n_ribs
        ca, sa = math.cos(a), math.sin(a)
        pts = [(cx + (rr + 0.14) * ca, cy + (rr + 0.14) * sa, zz) for zz, rr in levels]
        for p, q in zip(pts, pts[1:]):
            m.beam(p, q, max(0.18, r * 0.022), rib_mat, depth=max(0.16, r * 0.018), sides=4)


def _hollow_ring(m, cx, cy, z0, z1, r_out0, r_out1, r_in0, r_in1, mat, segs):
    """Open annular ring (no solid top/bottom cap) so the gutted inner dome stays open."""
    lo_o = [(cx + r_out0 * math.cos(math.tau * i / segs),
             cy + r_out0 * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi_o = [(cx + r_out1 * math.cos(math.tau * i / segs),
             cy + r_out1 * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    lo_i = [(cx + r_in0 * math.cos(math.tau * i / segs),
             cy + r_in0 * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi_i = [(cx + r_in1 * math.cos(math.tau * i / segs),
             cy + r_in1 * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    verts = lo_o + hi_o + lo_i + hi_i
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        # outer wall
        faces.append((i, j, segs + j, segs + i))
        # top rim
        faces.append((segs + i, segs + j, 3 * segs + j, 3 * segs + i))
        # inner wall (facing inward)
        faces.append((2 * segs + j, 2 * segs + i, 3 * segs + i, 3 * segs + j))
        # bottom rim
        faces.append((j, i, 2 * segs + i, 2 * segs + j))
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces, mat)


def add_burnt_dome_skeleton(m, cx, cy, z0, r, h, iron_mat, soot_mat, dark_st, dark_void,
                            copper_dark, lod, *, ribs=16, power=0.76, top_r=0.25):
    """Exposed burnt-out steel dome skeleton after 24 May 1944 lantern collapse.

    Matches CC0 Alsos H42 (1 Aug 1945): outer copper & peat-insulated timber
    sheathing burned completely away, leaving the curved 16-rib structural iron
    cage, horizontal purlin rings, open top compression oculus (where the
    lantern plunged through the inner stone dome into the Predigtkirche), and
    a jagged broken masonry inner-dome collar opening into the dark nave void.
    """
    rings = (10, 7, 4)[lod]
    levels = []
    for k in range(rings + 1):
        t = (math.pi / 2.0) * (k / rings)
        zz = z0 + h * math.sin(t)
        rr = max(r * top_r, r * (math.cos(t) ** power))
        levels.append((zz, rr))

    # Broken inner stone dome collar (sloping up slightly from the drum interior,
    # punched through in the middle with a ~20 m irregular breach into the dark void)
    n_well = (24, 16, 10)[lod]
    # Dark interior abyss floor deep inside the gutted drum (z = 38 m)
    abyss_pts = [(cx + (r * 0.88) * math.cos(math.tau * i / n_well),
                  cy + (r * 0.88) * math.sin(math.tau * i / n_well), 38.0) for i in range(n_well)]
    start_ab = len(m.verts)
    m.verts.extend(abyss_pts)
    m.add_faces(start_ab, [tuple(range(n_well))], dark_void)

    # Sloped shattered inner-dome masonry shell around the ~19-21 m breach hole
    # Outer edge attaches at (z = 53.5, r = 18.6), inner ragged edge rises to z = 58..60.5 at r ~ 9.5..11.2
    out_lo, out_hi, in_lo, in_hi = [], [], [], []
    for i in range(n_well):
        a = math.tau * i / n_well
        ca, sa = math.cos(a), math.sin(a)
        jag = math.sin(a * 3.0 + 0.5) * 0.9 + math.cos(a * 5.0) * 0.55
        r_hole = 10.2 + jag * 0.75
        z_hole = 58.6 + jag * 0.70
        out_lo.append((cx + (r * 0.98) * ca, cy + (r * 0.98) * sa, 53.5))
        out_hi.append((cx + (r * 0.98) * ca, cy + (r * 0.98) * sa, 56.2))
        in_lo.append((cx + r_hole * ca, cy + r_hole * sa, z_hole - 1.3))
        in_hi.append((cx + r_hole * ca, cy + r_hole * sa, z_hole))
    verts = out_lo + out_hi + in_lo + in_hi
    f_top, f_soot = [], []
    for i in range(n_well):
        j = (i + 1) % n_well
        # Upper sloped masonry collar
        f_top.append((n_well + i, n_well + j, 3 * n_well + j, 3 * n_well + i))
        # Broken jagged vertical lip of the 20 m breach
        f_soot.append((2 * n_well + i, 2 * n_well + j, 3 * n_well + j, 3 * n_well + i))
        # Underside
        f_soot.append((j, i, 2 * n_well + i, 2 * n_well + j))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, f_top, dark_st)
    m.add_faces(st, f_soot, soot_mat)

    # 16 main curved structural steel dome ribs (always visible across LODs)
    n_ribs = ribs if lod < 2 else ribs // 2
    rib_w = (0.48, 0.56, 0.72)[lod]
    rib_d = (0.58, 0.64, 0.75)[lod]
    for j in range(n_ribs):
        a = math.tau * j / n_ribs
        ca, sa = math.cos(a), math.sin(a)
        pts = [(cx + rr * ca, cy + rr * sa, zz) for zz, rr in levels]
        for p, q in zip(pts, pts[1:]):
            m.beam(p, q, rib_w, iron_mat, depth=rib_d, sides=4)

    # Horizontal structural purlin rings + heavy open top compression oculus ring
    if lod == 0:
        ring_indices = (1, 3, 5, 7, 9, rings)
    elif lod == 1:
        ring_indices = (2, 4, 6, rings)
    else:
        ring_indices = (2, rings)

    n_seg = (24, 16, 10)[lod]
    for idx in ring_indices:
        zz, rr = levels[idx]
        is_top = (idx == rings)
        pw = 0.78 if is_top else (0.34 if lod == 0 else 0.42)
        pd = 0.72 if is_top else (0.30 if lod == 0 else 0.36)
        rpts = [(cx + rr * math.cos(math.tau * i / n_seg),
                 cy + rr * math.sin(math.tau * i / n_seg), zz) for i in range(n_seg)]
        for i in range(n_seg):
            m.beam(rpts[i], rpts[(i + 1) % n_seg], pw, iron_mat, depth=pd, sides=4)

    # Twisted / broken stub braces jutting inward/upward at the shattered lantern ring (LOD0/1)
    if lod < 2:
        z_top, r_top = levels[-1]
        for k in range(8):
            a = math.tau * k / 8.0 + 0.18
            ca, sa = math.cos(a), math.sin(a)
            stub_h = 1.2 + (k % 3) * 0.65
            inward = 0.35 + (k % 2) * 0.45
            p0 = (cx + r_top * ca, cy + r_top * sa, z_top - 0.2)
            p1 = (cx + (r_top - inward) * ca, cy + (r_top - inward) * sa, z_top + stub_h)
            m.beam(p0, p1, 0.28, iron_mat, depth=0.28, sides=4)

    # Subtle fire-charred lower cladding skirt clinging to a few base bays (LOD0 only)
    if lod == 0:
        z0_l, r0_l = levels[0]
        z1_l, r1_l = levels[1]
        for bay in (0, 1, 5, 8, 9, 13):
            a0 = math.tau * bay / ribs
            a1 = math.tau * (bay + 1) / ribs
            zm_a = z0_l + (z1_l - z0_l) * (0.75 if bay % 2 == 0 else 0.45)
            zm_b = z0_l + (z1_l - z0_l) * (0.40 if bay % 2 == 0 else 0.80)
            rm_a = r0_l + (r1_l - r0_l) * (0.75 if bay % 2 == 0 else 0.45)
            rm_b = r0_l + (r1_l - r0_l) * (0.40 if bay % 2 == 0 else 0.80)
            p00 = (cx + r0_l * math.cos(a0), cy + r0_l * math.sin(a0), z0_l)
            p01 = (cx + r0_l * math.cos(a1), cy + r0_l * math.sin(a1), z0_l)
            p11 = (cx + rm_b * math.cos(a1), cy + rm_b * math.sin(a1), zm_b)
            p10 = (cx + rm_a * math.cos(a0), cy + rm_a * math.sin(a0), zm_a)
            q00 = (cx + (r0_l - 0.25) * math.cos(a0), cy + (r0_l - 0.25) * math.sin(a0), z0_l)
            q01 = (cx + (r0_l - 0.25) * math.cos(a1), cy + (r0_l - 0.25) * math.sin(a1), z0_l)
            q11 = (cx + (rm_b - 0.25) * math.cos(a1), cy + (rm_b - 0.25) * math.sin(a1), zm_b)
            q10 = (cx + (rm_a - 0.25) * math.cos(a0), cy + (rm_a - 0.25) * math.sin(a0), zm_a)
            m.prism([p00, p01, q01, q00], [p10, p11, q11, q10],
                    copper_dark if bay % 2 == 0 else soot_mat)


def add_corner_tower(m, cx, cy, size, h_total, mats, lod, *, cupola_destroyed=False):
    """1905 Raschdorff corner bell tower (intact cupola or burnt-out 1944 open belfry)."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    soot = mats["soot"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    rib = mats["copper_dark"]
    iron = mats["iron"]
    gold = mats["gold"]
    dark = mats["dark"]

    # Base shaft up to main cathedral cornice (z = BASE .. 28.0)
    m.block(cx, cy, BASE, size + 0.8, size + 0.8, -BASE + 4.5, plinth)
    m.block(cx, cy, 4.5, size, size, 23.5, stone)
    m.block(cx, cy, 27.6, size + 1.4, size + 1.4, 1.4, trim)

    # Lower belfry pedestal stage (z = 29.0 .. 37.5)
    s1 = size * 0.84
    m.block(cx, cy, 29.0, s1, s1, 8.5, stone)
    m.block(cx, cy, 37.5, s1 + 1.0, s1 + 1.0, 1.1, trim)

    # Open arched belfry pavilion (z = 38.6 .. z_bell)
    scale_h = (h_total - 38.6) / 36.4  # 1.0 for 75 m front towers, ~0.75 for 66 m rear towers
    h_bell = 12.0 * scale_h
    z_bell = 38.6 + h_bell
    s2 = size * 0.72
    m.block(cx, cy, 38.6, s2, s2, h_bell, stone)
    # Recessed dark belfry arches on all 4 faces + corner pilasters
    for sgn in (-1, 1):
        m.block(cx, cy + sgn * (s2 / 2 + 0.08), 40.0, s2 * 0.44, 0.25, h_bell * 0.72, dark)
        m.block(cx + sgn * (s2 / 2 + 0.08), cy, 40.0, 0.25, s2 * 0.44, h_bell * 0.72, dark)
    if lod < 2:
        for px in (-1, 1):
            for py in (-1, 1):
                m.block(cx + px * s2 * 0.45, cy + py * s2 * 0.45,
                        38.6, s2 * 0.22, s2 * 0.22, h_bell, dark_st)
    # Belfry entablature cornice
    m.block(cx, cy, z_bell, s2 + 1.2, s2 + 1.2, 1.2, trim)
    z_drum = z_bell + 1.2

    if cupola_destroyed:
        # NW Lustgarten tower in Alsos H42 (1 Aug 1945): cupola & lantern gone,
        # leaving a fire-blackened parapet rim, dark hollow belfry well and
        # short twisted iron roof ribs on the open top.
        par_t = 1.1
        par_h = 1.6
        half = s2 * 0.50
        m.block(cx, cy - half + par_t / 2, z_drum, s2, par_t, par_h, dark_st)
        m.block(cx, cy + half - par_t / 2, z_drum, s2, par_t, par_h * 0.75, soot)
        m.block(cx - half + par_t / 2, cy, z_drum, par_t, s2 - 2 * par_t, par_h * 0.85, dark_st)
        m.block(cx + half - par_t / 2, cy, z_drum, par_t, s2 - 2 * par_t, par_h * 0.55, soot)
        # Scorched recessed interior deck
        m.block(cx, cy, z_drum - 0.6, s2 - 2 * par_t, s2 - 2 * par_t, 0.8, soot)
        if lod < 2:
            # Bent iron ribs sticking up ~2-3 m from the burnt cupola base
            r_cup = s2 * 0.42
            for k in range(6):
                a = math.tau * k / 6.0 + 0.2
                ca, sa = math.cos(a), math.sin(a)
                p0 = (cx + r_cup * ca, cy + r_cup * sa, z_drum + 0.4)
                p1 = (cx + r_cup * 0.55 * ca, cy + r_cup * 0.55 * sa, z_drum + 2.0 + (k % 3) * 0.8)
                m.beam(p0, p1, 0.22, iron, sides=4)
        return

    # Octagonal/circular copper cupola (1905 tall baroque profile)
    r_cup = s2 * 0.48
    h_cup = 9.5 * scale_h
    add_ribbed_dome(m, cx, cy, z_drum, r_cup, h_cup, copper, rib, lod,
                    ribs=8, power=0.78, top_r=0.28)
    z_lan = z_drum + h_cup

    # Tall slender 1905 corner-tower lantern (open columns + mini cupola + spire finial)
    h_lan = 6.2 * scale_h
    r_lan = r_cup * 0.34
    section(m, cx, cy, [(z_lan - 0.3, r_lan * 1.15), (z_lan + 0.5, r_lan)], trim, (12, 8, 6)[lod])
    section(m, cx, cy, [(z_lan + 0.5, r_lan * 0.72), (z_lan + h_lan, r_lan * 0.72)], dark, (10, 8, 6)[lod])
    if lod < 2:
        for k in range(6):
            a = math.tau * k / 6
            m.beam((cx + r_lan * 0.92 * math.cos(a), cy + r_lan * 0.92 * math.sin(a), z_lan + 0.4),
                   (cx + r_lan * 0.92 * math.cos(a), cy + r_lan * 0.92 * math.sin(a), z_lan + h_lan),
                   0.30, trim, sides=4)
    z_cap = z_lan + h_lan
    h_cap = 3.2 * scale_h
    section(m, cx, cy, [
        (z_cap, r_lan * 1.15),
        (z_cap + h_cap * 0.55, r_lan * 0.72),
        (z_cap + h_cap, 0.16),
    ], copper, (12, 8, 6)[lod])
    # Spire needle and gilded orb/cross to h_total
    m.beam((cx, cy, z_cap + h_cap - 0.2), (cx, cy, h_total), 0.18, gold, sides=6, end_width=0.06)
    section(m, cx, cy, [(h_total - 2.2, 0.15), (h_total - 1.7, 0.45), (h_total - 1.2, 0.15)], gold, 8)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    soot = mats["soot"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    rib = mats["copper_dark"]
    iron = mats["iron"]
    roof = mats["roof"]
    dark = mats["dark"]

    # --- 1. Main Cathedral Body (Neo-Renaissance sandstone hall, ~74 x 64 m) ---
    # Deep stone plinth footing (-10.0 .. +4.2)
    m.block(-1.0, 0.0, BASE, 74.0, 64.0, -BASE + 4.2, plinth)
    # Main church walls (z = 4.2 .. 27.5)
    m.block(-1.0, 0.0, 4.2, 72.5, 63.0, 23.3, stone)
    # Main entablature cornice + parapet balustrade (z = 27.5 .. 30.2)
    m.block(-1.0, 0.0, 27.5, 74.5, 65.0, 1.5, trim)
    m.block(-1.0, 0.0, 29.0, 73.2, 63.8, 1.2, dark_st)
    # Dark soot-damaged roof deck over main body surrounding the central drum
    m.block(-1.0, 0.0, 29.8, 70.0, 60.0, 0.7, roof)

    # Recessed tall arched facade windows along NW (+X) and SE (-X) flanks
    for sx in (-1, 1):
        fx = -1.0 + sx * 36.35
        for wy in (-14.0, -7.0, 0.0, 7.0, 14.0):
            m.block(fx, wy, 7.5, 0.30, 3.2, 13.5, dark)

    # --- 2. Grand SW Lustgarten Main Portico (+Y, y = +31.5 .. +37.8) ---
    m.block(+1.5, 34.4, BASE, 76.0, 6.8, -BASE + 4.2, plinth)
    # Flanking SW corner pavilions/risalits (x = +33..+44 and x = -40..-26, y = +20..+36)
    m.block(+38.5, 28.0, BASE, 11.5, 16.5, -BASE + 27.8, stone)
    m.block(+38.5, 28.0, 27.6, 12.6, 17.5, 1.5, trim)
    m.block(-33.5, 28.0, BASE, 13.0, 16.0, -BASE + 27.8, stone)
    m.block(-33.5, 28.0, 27.6, 14.0, 17.0, 1.5, trim)
    # Central monumental portal recess + 6 giant Corinthian portico columns (x in [-16, +16], y = +36.8)
    m.block(0.0, 33.8, 4.2, 34.0, 5.2, 23.4, dark_st)
    for px in (-8.5, 0.0, 8.5):
        m.block(px, 36.5, 4.8, 4.4, 0.4, 14.5, dark)
    for i in range(6):
        cx = -13.5 + i * 5.4
        column(m, cx, 36.8, 4.2, 23.0, 0.95, stone, trim, lod, ornate=(lod == 0))
    # Portico entablature & monumental Lustgarten triangular pediment (z = 27.5 .. 37.0)
    m.block(0.0, 34.8, 27.2, 37.0, 6.8, 2.0, trim)
    def sw_ped(u, z, p=0.0):
        return (u, 37.5 + p, z)
    pediment(m, sw_ped, 18.8, 29.2, 7.6, stone, trim, depth=1.1)
    # Pitched roof behind the SW pediment (fire-darkened copper/slate)
    m.block(0.0, 31.8, 29.2, 34.5, 10.5, 6.8, rib, top=(33.0, 1.2))

    # --- 3. NE Spree Riverfront + Semicircular Altar Apse (-Y, y = -31.5 .. -38.1) ---
    n_apse = (20, 12, 8)[lod]
    apse_cx, apse_cy, apse_r = 3.0, -29.8, 8.3
    section(m, apse_cx, apse_cy, [(BASE, apse_r + 0.4), (4.2, apse_r + 0.4)], plinth, n_apse)
    section(m, apse_cx, apse_cy, [(4.2, apse_r), (24.5, apse_r)], stone, n_apse)
    section(m, apse_cx, apse_cy, [(24.5, apse_r + 0.6), (25.8, apse_r + 0.6)], trim, n_apse)
    add_ribbed_dome(m, apse_cx, apse_cy, 25.8, apse_r * 0.96, 6.2, copper, rib, lod,
                    ribs=8, power=0.75, top_r=0.15)
    # Flanking NE sacristy/vestry bays along Spree + arched windows on Spree front and apse
    m.block(-19.0, -32.2, BASE, 22.0, 5.5, -BASE + 25.5, stone)
    m.block(+21.0, -32.0, BASE, 20.0, 5.2, -BASE + 25.5, stone)
    for wx in (-26.0, -19.0, -12.0, +15.0, +21.5, +27.5):
        m.block(wx, -35.02, 8.0, 2.8, 0.28, 12.2, dark)
    for k in (-2, -1, 0, 1, 2):
        ang = -math.pi / 2.0 + k * 0.42
        ax = apse_cx + (apse_r + 0.12) * math.cos(ang)
        ay = apse_cy + (apse_r + 0.12) * math.sin(ang)
        m.beam((ax, ay, 8.5), (ax, ay, 20.5), 2.2, dark, depth=0.35, sides=4)
    # Recessed windows on SW Lustgarten corner pavilions (+Y)
    for px in (-33.5, +38.5):
        for dx in (-2.8, +2.8):
            m.block(px + dx, 36.35, 8.2, 2.4, 0.28, 12.2, dark)
    # Spree-side triangular gable pediment above the apse
    def ne_ped(u, z, p=0.0):
        return (u, -31.8 - p, z)
    pediment(m, ne_ped, 17.5, 29.0, 6.8, stone, trim, depth=0.9)

    # --- 4. SE Tauf- und Traukirche Projection (-X, x = -36 .. -44.0, y = -16 .. +12) ---
    m.block(-40.2, -2.5, BASE, 8.2, 26.0, -BASE + 22.5, stone)
    m.block(-40.2, -2.5, 22.5, 8.9, 26.8, 1.2, trim)
    m.block(-40.2, -2.5, 23.7, 7.8, 25.4, 3.6, copper, top=(2.0, 21.0))

    # --- 5. Four 1905 Corner Bell Towers (summer 1944 state) ---
    # NW Lustgarten tower (+28.5, +25.0) lost its cupola/lantern (Alsos H42, 1 Aug 1945);
    # NE Spree tower (+26.5, -24.0) and southern pair retain their 1905 cupolas/lanterns.
    add_corner_tower(m, +28.5, +25.0, 12.6, 74.5, mats, lod, cupola_destroyed=True)
    add_corner_tower(m, -29.5, +25.0, 12.6, 74.5, mats, lod, cupola_destroyed=False)
    add_corner_tower(m, +26.5, -24.0, 11.4, 66.5, mats, lod, cupola_destroyed=False)
    add_corner_tower(m, -27.5, -24.0, 11.4, 66.5, mats, lod, cupola_destroyed=False)

    # --- 6. Central Monumental Drum & Post-24-May-1944 Burnt-Out Dome Skeleton ---
    dcx, dcy = 0.0, 0.0
    # Heavy octagonal-to-circular square tambour base (z = 29.5 .. 37.0)
    section(m, dcx, dcy, [(29.5, 22.8), (36.8, 22.4)], stone, (24, 16, 12)[lod])
    section(m, dcx, dcy, [(36.8, 23.4), (38.0, 23.4)], trim, (24, 16, 12)[lod])

    # Colonnaded main drum (hollow ring z = 38.0 .. 54.0, r = 19.4 m, 16 paired Corinthian bays)
    drum_r = 19.4
    drum_segs = (32, 20, 12)[lod]
    _hollow_ring(m, dcx, dcy, 38.0, 53.6, drum_r, drum_r, drum_r - 2.0, drum_r - 2.0, stone, drum_segs)
    # Dark recessed blown-out drum windows + paired engaged Corinthian columns around the drum
    n_bays = 16 if lod < 2 else 8
    for k in range(n_bays):
        ang = math.tau * k / n_bays
        wa = ang + math.pi / n_bays
        wx, wy = dcx + (drum_r + 0.12) * math.cos(wa), dcy + (drum_r + 0.12) * math.sin(wa)
        m.beam((wx, wy, 40.2), (wx, wy, 51.4), 2.8, dark, depth=0.35, sides=4)
        if lod < 2:
            for d_ang in (-0.045, 0.045):
                ca, sa = math.cos(ang + d_ang), math.sin(ang + d_ang)
                column(m, dcx + (drum_r + 0.55) * ca, dcy + (drum_r + 0.55) * sa,
                       38.0, 15.6, 0.62, stone, trim, lod, ornate=False)
    # Heavy drum entablature cornice + fire-darkened hollow attic gallery ring (z = 53.6 .. 57.4)
    _hollow_ring(m, dcx, dcy, 53.6, 55.2, drum_r + 1.8, drum_r + 1.8, drum_r - 1.8, drum_r - 1.8, trim, drum_segs)
    _hollow_ring(m, dcx, dcy, 55.2, 57.4, drum_r + 0.5, drum_r + 0.3, drum_r - 1.5, drum_r - 1.5, soot, drum_segs)

    # Eight radial attic dormer frames around the dome springing (surviving stone frames in Alsos H42)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            ca, sa = math.cos(a), math.sin(a)
            px = dcx + (drum_r - 0.5) * ca
            py = dcy + (drum_r - 0.5) * sa
            m.beam((px, py, 55.2), (px, py, 60.2), 3.4, dark_st, depth=2.6, sides=4)
            wx = dcx + (drum_r + 0.85) * ca
            wy = dcy + (drum_r + 0.85) * sa
            m.beam((wx, wy, 56.0), (wx, wy, 59.3), 1.8, dark, depth=0.35, sides=4)

    # Exposed curved steel/iron dome skeleton (z = 57.0 .. 84.5 m; lantern completely collapsed)
    add_burnt_dome_skeleton(m, dcx, dcy, 57.0, 18.6, 27.5, iron, soot, dark_st, dark, rib, lod,
                            ribs=16, power=0.76, top_r=0.25)


if __name__ == "__main__":
    export("berliner-dom", SIZE, build)
