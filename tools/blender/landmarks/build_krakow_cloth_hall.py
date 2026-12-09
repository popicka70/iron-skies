"""Krakow Cloth Hall (Sukiennice), Rynek Glowny (spec 0010 R16b, poland-west-1944).

1555-1559 Polish Renaissance market hall (Giovanni Maria Padovano & Santi Gucci)
centred on Krakow's Main Market Square (Rynek Glowny), with Tomasz Prylinski's
1875-1879 Neo-Gothic pointed-arch ground-floor arcades running the full length
of both long flanks, projecting central cross-hall Renaissance gables (20 m),
ornate sculpted Renaissance comb parapet/attic, and corner staircase pavilions
capped by patinated verdigris-copper onion domes (16 m).

Mid-1944 state: standing intact (plain architectural exterior, no regime flags).

OSM anchor: way/23256528 ('Sukiennice') in pinned malopolskie-261201.osm.pbf;
oriented envelope 115.675 x 37.366 m, +X bearing 9.5667 deg (NNE along main
market hall axis).

Height source: flat europe-1944 uses carpathians-west-1944 (50 m Copernicus
GLO-30 mountain patch; 216.63 m MSL, 10.7 m local DSM relief). -8.0 m paving
plinth footings.

Round 37 (wave 37A, model-only polish): the two long flanks gain the full
Prylinski pointed-arch sandstone arcade with buttress piers, moulded capitals,
recessed shadowed vault aisle and a balustraded terrace; the upper gallery gets
paired pilasters, architraved windows and sills over warm cream stucco; the
attic becomes a carved Santi Gucci-style scrolled volute and mascaron cresting;
the central risalits carry round-arched passages, aediculed gallery windows and
steep stepped Renaissance gables to the unchanged 20.0 m; the four corner
pavilions become octagonal open loggia turrets with ribbed verdigris-copper
onion domes to 16.0 m; the main hall gains a steep terracotta-tiled double
hipped roof and a solid -8.0 m square paving plinth. Footprint, heading and
apex are unchanged.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (115.675, 37.366)
BASE = -8.0


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    z0, z1 = min(z0, z1), max(z0, z1)
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat,
            top=top)


def _area(outline):
    return 0.5 * sum(x0 * z1 - x1 * z0
                     for (x0, z0), (x1, z1) in zip(outline, outline[1:] + outline[:1]))


def add_prism_xz(m, y0, y1, outline, mat):
    """Prism extruded along Y; outline as [(x, z), ...]."""
    outline = list(outline)
    if _area(outline) * (y1 - y0) > 0:
        outline.reverse()
    lo = [(x, y0, z) for x, z in outline]
    hi = [(x, y1, z) for x, z in outline]
    m.prism(lo, hi, mat)


def add_prism_yz(m, x0, x1, outline, mat):
    """Prism extruded along X; outline as [(y, z), ...]."""
    outline = list(outline)
    if _area(outline) * (x1 - x0) < 0:
        outline.reverse()
    lo = [(x0, y, z) for y, z in outline]
    hi = [(x1, y, z) for y, z in outline]
    m.prism(lo, hi, mat)


def add_round_arch(m, y_face, sgn, xc, hw, z0, spring, apex, mats, lod, band=0.42):
    """Solid dark round-headed opening with a pale archivolt band."""
    dark, stone = mats["dark"], mats["stone"]
    n = 9 if lod == 0 else (6 if lod == 1 else 4)
    # dark opening plug (rect + semicircular head), slightly proud of the wall
    outline = [(xc - hw, z0), (xc + hw, z0), (xc + hw, spring)]
    for i in range(1, n):
        a = math.pi * i / n
        outline.append((xc + hw * math.cos(a), spring + (apex - spring) * math.sin(a)))
    outline.append((xc - hw, spring))
    y0, y1 = (y_face - 0.06, y_face + sgn * 0.34) if sgn > 0 else (y_face - 0.34, y_face + 0.06)
    add_prism_xz(m, y0, y1, outline, dark)
    # pale band around the head and jambs
    outer = [(xc - hw - band, z0 - 0.08), (xc + hw + band, z0 - 0.08),
             (xc + hw + band, spring)]
    for i in range(1, n):
        a = math.pi * i / n
        outer.append((xc + (hw + band) * math.cos(a),
                      spring + (apex - spring + band) * math.sin(a)))
    outer.append((xc - hw - band, spring))
    oy0, oy1 = (y_face - 0.12, y_face + sgn * 0.22) if sgn > 0 else (y_face - 0.22, y_face + 0.12)
    add_prism_xz(m, oy0, oy1, outer, stone)
    # keystone
    _box(m, xc - 0.30, xc + 0.30, y_face - 0.02, y_face + sgn * 0.42,
         apex - 0.20, apex + 0.42, stone)


def add_round_arch_x(m, x_face, sgn, yc, hw, z0, spring, apex, mats, lod, band=0.42):
    """Solid dark round-headed opening on an X face with a pale archivolt band."""
    dark, stone = mats["dark"], mats["stone"]
    n = 9 if lod == 0 else (6 if lod == 1 else 4)
    outline = [(yc - hw, z0), (yc + hw, z0), (yc + hw, spring)]
    for i in range(1, n):
        a = math.pi * i / n
        outline.append((yc + hw * math.cos(a), spring + (apex - spring) * math.sin(a)))
    outline.append((yc - hw, spring))
    x0, x1 = (x_face - 0.06, x_face + sgn * 0.34) if sgn > 0 else (x_face - 0.34, x_face + 0.06)
    add_prism_yz(m, x0, x1, outline, dark)
    outer = [(yc - hw - band, z0 - 0.08), (yc + hw + band, z0 - 0.08),
             (yc + hw + band, spring)]
    for i in range(1, n):
        a = math.pi * i / n
        outer.append((yc + (hw + band) * math.cos(a),
                      spring + (apex - spring + band) * math.sin(a)))
    outer.append((yc - hw - band, spring))
    ox0, ox1 = (x_face - 0.12, x_face + sgn * 0.22) if sgn > 0 else (x_face - 0.22, x_face + 0.12)
    add_prism_yz(m, ox0, ox1, outer, stone)
    _box(m, x_face - 0.02, x_face + sgn * 0.42, yc - 0.30, yc + 0.30,
         apex - 0.20, apex + 0.42, stone)


def add_gallery_window(m, xc, y_face, sgn, z, mats, lod, width=1.45, height=2.35):
    stucco, stone, dark = mats["stucco"], mats["stone"], mats["dark"]
    if lod >= 2:
        return
    # paired pilasters
    for sx in (-1.0, 1.0):
        _box(m, xc + sx * (width * 0.5 + 0.62) - 0.17,
             xc + sx * (width * 0.5 + 0.62) + 0.17,
             y_face - 0.04, y_face + sgn * 0.22, z - 0.4, z + height + 0.7, stucco)
        _box(m, xc + sx * (width * 0.5 + 0.62) - 0.24,
             xc + sx * (width * 0.5 + 0.62) + 0.24,
             y_face - 0.04, y_face + sgn * 0.28, z + height + 0.35, z + height + 0.7, stone)
    # window surround, recessed dark glazing, sill and hood
    _box(m, xc - width * 0.5 - 0.18, xc + width * 0.5 + 0.18,
         y_face - 0.03, y_face + sgn * 0.18, z - 0.22, z + height + 0.22, stone)
    _box(m, xc - width * 0.5, xc + width * 0.5,
         y_face - 0.03, y_face + sgn * 0.28, z, z + height, dark)
    _box(m, xc - width * 0.5 - 0.30, xc + width * 0.5 + 0.30,
         y_face - 0.03, y_face + sgn * 0.36, z - 0.34, z - 0.06, stone)
    _box(m, xc - width * 0.5 - 0.26, xc + width * 0.5 + 0.26,
         y_face - 0.03, y_face + sgn * 0.34, z + height + 0.02, z + height + 0.34, stone)
    # small scrolled pediment over the window
    if lod == 0:
        m.beam((xc - width * 0.5 - 0.42, y_face + sgn * 0.30, z + height + 0.30),
               (xc, y_face + sgn * 0.30, z + height + 1.05), 0.24, stone, depth=0.24, sides=4)
        m.beam((xc + width * 0.5 + 0.42, y_face + sgn * 0.30, z + height + 0.30),
               (xc, y_face + sgn * 0.30, z + height + 1.05), 0.24, stone, depth=0.24, sides=4)


def add_attic_cresting(m, x0, x1, y, sgn, mats, lod):
    """Santi Gucci-style scrolled volutes and mascaron cresting along the attic."""
    stone, stucco, dark = mats["stone"], mats["stucco"], mats["dark"]
    step = 2.45 if lod == 0 else 4.9
    x = x0 + step * 0.5
    while x < x1 - step * 0.3:
        # central mascaron mask
        _box(m, x - 0.24, x + 0.24, y - 0.05, y + sgn * 0.24, 15.55, 16.10, stone,
             top=(0.34, 0.20))
        _box(m, x - 0.15, x + 0.15, y - 0.05, y + sgn * 0.30, 15.72, 15.98, dark)
        # scrolled volutes flanking the mask
        for sx in (-1.0, 1.0):
            px = x + sx * 0.66
            _box(m, px - 0.20, px + 0.20, y - 0.04, y + sgn * 0.23, 15.55, 16.05, stone,
                 top=(0.13, 0.16))
            m.beam((px, y + sgn * 0.20, 15.58), (px + sx * 0.26, y + sgn * 0.20, 15.95),
                   0.13, stone, sides=4)
        # small stone finial between bays
        if lod == 0:
            m.beam((x, y + sgn * 0.18, 16.05), (x, y + sgn * 0.18, 16.55), 0.12, stone,
                   sides=4, end_width=0.03)
        x += step


def add_turret(m, tx, ty, mats, lod):
    """Corner staircase pavilion: octagonal open loggia with a copper onion dome."""
    stucco, stone, copper, gold, dark = (mats["stucco"], mats["stone"], mats["copper"],
                                         mats["gold"], mats["dark"])
    # Square base and loggia
    _box(m, tx - 2.35, tx + 2.35, ty - 2.35, ty + 2.35, BASE, 0.35, stone)
    _box(m, tx - 2.30, tx + 2.30, ty - 2.30, ty + 2.30, 0.35, 10.35, stucco)
    _box(m, tx - 2.45, tx + 2.45, ty - 2.45, ty + 2.45, 10.35, 10.95, stone)
    # Octagonal open loggia shaft
    section(m, tx, ty, [(10.95, 2.30), (13.10, 2.22)], stucco, 8, math.pi / 8.0)
    section(m, tx, ty, [(13.05, 2.38), (13.45, 2.38)], stone, 8, math.pi / 8.0)
    if lod < 2:
        for k in range(8):
            a = math.pi / 8.0 + k * math.tau / 8.0
            px, py = tx + 2.18 * math.cos(a), ty + 2.18 * math.sin(a)
            _box(m, px - 0.34, px + 0.34, py - 0.34, py + 0.34, 10.95, 13.05, stucco)
            # dark open loggia bay between the colonnettes
            bx = tx + 2.12 * math.cos(a + math.pi / 8.0)
            by = ty + 2.12 * math.sin(a + math.pi / 8.0)
            _box(m, bx - 0.52, bx + 0.52, by - 0.52, by + 0.52, 11.20, 12.75, dark)
    # Copper onion dome with eight ribs to the unchanged 16.0 m apex
    prof = [(0.0, 2.08), (0.45, 1.88), (0.90, 1.48), (1.35, 1.62),
            (1.85, 1.20), (2.30, 0.58), (2.55, 0.10)]
    add_smooth_revolve(m, tx, ty, 13.45, prof, copper, (16, 10, 6)[lod])
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8.0 + math.pi / 8.0
            pts = [(tx + (r + 0.06) * math.cos(a), ty + (r + 0.06) * math.sin(a), 13.45 + dz)
                   for dz, r in prof]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.12, copper, sides=4)
    # neck ring and gilded finial
    _oct_prism_small(m, tx, ty, 0.40, 0.34, 15.82, 15.90, gold)
    m.beam((tx, ty, 15.88), (tx, ty, 16.0), 0.09, gold, sides=4, end_width=0.02)


def _oct_prism_small(m, cx, cy, rb, rt, z0, z1, mat):
    lo = [(cx + rb * math.cos(math.pi / 8.0 + math.tau * i / 8.0),
           cy + rb * math.sin(math.pi / 8.0 + math.tau * i / 8.0), z0) for i in range(8)]
    hi = [(cx + rt * math.cos(math.pi / 8.0 + math.tau * i / 8.0),
           cy + rt * math.sin(math.pi / 8.0 + math.tau * i / 8.0), z1) for i in range(8)]
    m.prism(lo, hi, mat)


def add_smooth_revolve(m, cx, cy, z0, profile, mat, segs):
    verts = []
    for dz, r in profile:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + r * math.cos(a), cy + r * math.sin(a), z0 + dz))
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
    m.add_faces(st, faces, mat, smooth=True)


def add_stepped_gable(m, cx, cy, z0, span, thick, rise, along_x, mats, lod, gold_top=True):
    """Polish Renaissance stepped scrolled gable with pinnacle finials."""
    stucco, stone, gold = mats["stucco"], mats["stone"], mats["gold"]
    tiers = [(1.0, 0.0, 0.32), (0.70, 0.32, 0.58), (0.42, 0.58, 0.80), (0.22, 0.80, 1.0)]
    for frac, t0, t1 in tiers:
        zb = z0 + t0 * rise
        hh = (t1 - t0) * rise
        w = span * frac
        if along_x:
            _box(m, cx - w * 0.5, cx + w * 0.5, cy - thick * 0.5, cy + thick * 0.5,
                 zb, zb + hh, stucco)
            _box(m, cx - w * 0.5 - 0.18, cx + w * 0.5 + 0.18,
                 cy - thick * 0.5 - 0.14, cy + thick * 0.5 + 0.14, zb + hh - 0.14, zb + hh + 0.22, stone)
            # scrolled ears stepping outward at each tier
            for sx in (-1.0, 1.0):
                _box(m, cx + sx * (w * 0.5 + 0.10) - 0.22, cx + sx * (w * 0.5 + 0.10) + 0.22,
                     cy - thick * 0.55, cy + thick * 0.55, zb + hh * 0.15, zb + hh * 0.85, stone,
                     top=(0.16, thick * 0.7))
        else:
            _box(m, cx - thick * 0.5, cx + thick * 0.5, cy - w * 0.5, cy + w * 0.5,
                 zb, zb + hh, stucco)
            _box(m, cx - thick * 0.5 - 0.14, cx + thick * 0.5 + 0.14,
                 cy - w * 0.5 - 0.18, cy + w * 0.5 + 0.18, zb + hh - 0.14, zb + hh + 0.22, stone)
            for sy in (-1.0, 1.0):
                _box(m, cx - thick * 0.55, cx + thick * 0.55,
                     cy + sy * (w * 0.5 + 0.10) - 0.22, cy + sy * (w * 0.5 + 0.10) + 0.22,
                     zb + hh * 0.15, zb + hh * 0.85, stone, top=(thick * 0.7, 0.16))
    # corner pinnacles and central gilded obelisk
    if lod < 2:
        for s in (-1, 1):
            px = cx + (s * span * 0.44 if along_x else 0.0)
            py = cy + (0.0 if along_x else s * span * 0.44)
            _box(m, px - 0.34, px + 0.34, py - 0.34, py + 0.34, z0 + 0.26 * rise, z0 + 0.26 * rise + 1.1, stone,
                 top=(0.22, 0.22))
            m.beam((px, py, z0 + 0.26 * rise + 1.1), (px, py, z0 + 0.26 * rise + 1.95),
                   0.12, gold, sides=4, end_width=0.03)
        if gold_top:
            m.beam((cx, cy, z0 + rise + 0.15), (cx, cy, z0 + rise + 2.4), 0.26, gold,
                   sides=4, end_width=0.05)


def build(m, lod):
    mats = {
        # Warm Polish ochre-cream stucco (muted for noon sun, never glaring white)
        "stucco": material("SukienniceOchreStucco", (0.460, 0.390, 0.255), 0.90),
        "stone": material("SukienniceTrimStone", (0.380, 0.330, 0.245), 0.91),
        "brick": material("SukienniceBrickAccent", (0.300, 0.120, 0.075), 0.91),
        "roof": material("SukienniceTerracottaRoof", (0.360, 0.175, 0.105), 0.86),
        "roof_dark": material("SukienniceTerracottaRidge", (0.285, 0.130, 0.080), 0.88),
        "copper": material("SukiennicePatinaCopper", (0.100, 0.285, 0.225), 0.52, metallic=0.35),
        "gold": material("SukienniceFinialGold", (0.740, 0.560, 0.160), 0.30, metallic=0.80),
        "dark": material("SukienniceArcadeShadow", (0.028, 0.030, 0.038), 0.84, double_sided=True),
        "plinth": material("SukiennicePavingPlinth", (0.300, 0.270, 0.215), 0.94),
    }
    stucco, stone, brick = mats["stucco"], mats["stone"], mats["brick"]
    roof, roof_dark = mats["roof"], mats["roof_dark"]
    copper, gold, dark = mats["copper"], mats["gold"], mats["dark"]
    plinth = mats["plinth"]

    # --- 0. Solid -8.0 m square paving plinth under the whole Sukiennice ---
    m.block(0.0, 0.0, BASE, 115.60, 37.30, -BASE + 0.40, plinth)

    # --- 1. Main Two-Storey Central Hall (x=-55.0..+56.0, y=-11.6..+11.6) ---
    m.block(0.5, 0.0, 0.40, 111.0, 23.2, 11.1, stucco)
    # Rusticated lower course and heavy Renaissance attic cornice band
    m.block(0.5, 0.0, 0.40, 111.4, 23.5, 0.75, stone)
    m.block(0.5, 0.0, 11.95, 111.8, 23.8, 0.30, stone)
    m.block(0.5, 0.0, 12.25, 112.4, 24.4, 0.45, stone)
    # Upper-floor gallery windows with paired pilasters along both long sides
    if lod < 2:
        for sy in (-1, 1):
            yf = sy * 11.72
            for i in range(16):
                wx = -46.0 + i * 6.1
                if abs(wx) < 5.6:
                    continue
                add_gallery_window(m, wx, yf, sy, 8.9, mats, lod)
    # Sculpted Polish Renaissance attic / parapet wall concealing the inner roof
    for sy in (-1, 1):
        m.block(0.5, sy * 11.35, 12.70, 111.5, 0.95, 2.55, stucco)
        m.block(0.5, sy * 11.35, 15.25, 112.0, 1.10, 0.35, stone)
        add_attic_cresting(m, -55.4, 56.4, sy * 11.35, sy, mats, lod)
    # Hidden double-pitched terracotta roof behind the Renaissance parapet
    p0 = [(-54.6, -11.0, 12.55), (-54.6, 11.0, 12.55), (-54.6, 0.0, 16.55)]
    p1 = [(55.6, -11.0, 12.55), (55.6, 11.0, 12.55), (55.6, 0.0, 16.55)]
    m.prism(p0, p1, roof)
    _box(m, -51.5, 52.5, -0.28, 0.28, 16.45, 16.80, roof_dark)
    if lod < 2:
        # transverse ridge/hip ribs reading through the open parapet
        for k in range(7):
            x = -45.0 + k * 15.0
            m.beam((x, -10.9, 12.65), (x, 0.0, 16.48), 0.20, roof_dark, sides=4)
            m.beam((x, 10.9, 12.65), (x, 0.0, 16.48), 0.20, roof_dark, sides=4)

    # --- 2. Full-Length Pointed-Arch Ground-Floor Loggia Arcades (both long sides!) ---
    for sy in (-1, 1):
        # Solid stone foundation plinth below grade, dark recessed arcade above
        m.block(0.5, sy * 14.8, BASE, 108.5, 6.8, -BASE + 0.55, stone)
        m.block(0.5, sy * 14.4, 0.40, 106.0, 5.8, 6.95, dark)
        # Arcade stylobate and upper entablature / terrace parapet
        m.block(0.5, sy * 14.8, 0.40, 108.5, 6.8, 0.55, stone)
        m.block(0.5, sy * 14.8, 6.15, 108.5, 6.8, 1.15, stucco)
        m.block(0.5, sy * 18.0, 7.30, 109.2, 0.95, 0.55, stone)
        m.block(0.5, sy * 14.8, 7.90, 108.0, 6.4, 1.05, roof_dark)
        # Rhythmic Neo-Gothic piers, buttresses and pointed arches along y = ±17.95
        n_bays = 18 if lod == 0 else (10 if lod == 1 else 6)
        for i in range(n_bays + 1):
            px = -50.5 + 101.0 * (i / n_bays)
            # pier base, shaft and moulded capital
            _box(m, px - 0.78, px + 0.78, sy * 17.95 - 0.78, sy * 17.95 + 0.78, 0.40, 1.15, stone)
            _box(m, px - 0.55, px + 0.55, sy * 17.95 - 0.62, sy * 17.95 + 0.62, 1.15, 5.05, stone)
            _box(m, px - 0.72, px + 0.72, sy * 17.95 - 0.74, sy * 17.95 + 0.74, 5.05, 5.75, stone)
            # projecting outer buttress spur
            _box(m, px - 0.36, px + 0.36, sy * 18.36, sy * 18.78, 0.40, 4.15, stone,
                 top=(0.26, 0.30))
            if i < n_bays:
                mx = px + 0.5 * (101.0 / n_bays)
                # pointed-arch band: outer triangle with a recessed inner order
                xl, xr = px + 0.55, px + (101.0 / n_bays) - 0.55
                xm = mx
                outline = [(xl, 4.15), (xm, 6.70), (xr, 4.15),
                           (xr - 0.38, 4.15), (xm, 5.98), (xl + 0.38, 4.15)]
                add_prism_xz(m, sy * 17.55, sy * 18.38, outline, stone)
                # small keystone and impost blocks
                _box(m, xm - 0.22, xm + 0.22, sy * 17.50, sy * 18.42, 6.42, 7.05, stone)
                for sx in (-1.0, 1.0):
                    _box(m, px + sx * 0.82 - 0.20, px + sx * 0.82 + 0.20,
                         sy * 17.48, sy * 18.42, 4.10, 4.45, stone)
                # shadowed transverse vault rib under the loggia
                m.beam((mx, sy * 14.6, 6.05), (mx, sy * 17.7, 6.05), 0.36, stone, depth=0.52,
                       sides=4)
        # balustraded terrace above the arcade
        if lod < 2:
            xb = -50.5
            while xb <= 50.5:
                _box(m, xb - 0.20, xb + 0.20, sy * 18.0 - 0.28, sy * 18.0 + 0.28,
                     8.45, 9.20, stone)
                xb += 3.0
            _box(m, -50.7, 50.7, sy * 18.0 - 0.34, sy * 18.0 + 0.34, 9.10, 9.45, stone)

    # --- 3. Central Transverse Cross-Hall Risalits & 20 m Renaissance Gables (x ≈ 0) ---
    for sy in (-1, 1):
        m.block(0.3, sy * 14.8, 0.40, 9.4, 7.8, 13.8, stucco)
        m.block(0.3, sy * 14.8, 0.40, 9.7, 8.1, 0.65, stone)
        m.block(0.3, sy * 14.8, 13.85, 10.0, 8.4, 0.65, stone)
        # grand round-headed cross-passage arch and upper aedicule
        add_round_arch(m, sy * 18.68, sy, 0.3, 1.55, 0.55, 4.15, 6.15, mats, lod)
        add_round_arch(m, sy * 18.68, sy, 0.3, 0.82, 8.10, 9.55, 10.75, mats, lod, band=0.30)
        if lod < 2:
            for sx in (-1.0, 1.0):
                px = 0.3 + sx * 3.1
                _box(m, px - 0.34, px + 0.34, sy * 18.68 - 0.05, sy * 18.68 + sy * 0.30,
                     0.55, 12.90, stucco)
                _box(m, px - 0.42, px + 0.42, sy * 18.68 - 0.05, sy * 18.68 + sy * 0.38,
                     12.55, 13.20, stone)
        # steep stepped Renaissance gable rising to 20.0 m (matching OSM h=20)
        add_stepped_gable(m, 0.3, sy * 18.42, 14.50, 9.6, 1.40, 5.5, True, mats, lod)
        # transverse pitched roof connecting the central gable back to the main hall
        p0 = [(-4.2, sy * 10.0, 12.60), (4.8, sy * 10.0, 12.60), (0.3, sy * 10.0, 16.80)]
        p1 = [(-4.2, sy * 18.60, 12.60), (4.8, sy * 18.60, 12.60), (0.3, sy * 18.60, 16.80)]
        m.prism(p0, p1, roof)

    # --- 4. North (+X) and South (-X) End Pavilions, Loggias & Copper-Domed Corner Turrets ---
    for sx in (-1, 1):
        ex = sx * 53.5
        # End pavilion block (slightly wider and richly detailed, matching sukiennice_15.jpg)
        m.block(ex, 0.0, 0.40, 8.0, 29.0, 12.40, stucco)
        m.block(ex, 0.0, 0.40, 8.3, 29.4, 0.70, stone)
        m.block(ex, 0.0, 12.40, 8.3, 29.4, 0.45, stone)
        # Paired entrance arches + upper Renaissance loggia balcony on the end facade
        fx = ex + sx * 4.05
        for dy in (-3.2, 3.2):
            add_round_arch_x(m, fx, sx, dy, 1.35, 0.50, 3.75, 5.55, mats, lod, band=0.34)
        if lod < 2:
            # upper loggia arcade
            for dy in (-3.6, 0.0, 3.6):
                _box(m, fx - 0.05, fx + sx * 0.22, dy - 1.05, dy + 1.05, 7.0, 9.6, dark)
                _box(m, fx - 0.05, fx + sx * 0.32, dy - 1.28, dy - 1.10, 6.6, 9.9, stone)
                _box(m, fx - 0.05, fx + sx * 0.32, dy + 1.10, dy + 1.28, 6.6, 9.9, stone)
            _box(m, fx + sx * 0.10, fx + sx * 0.55, -4.9, 4.9, 6.65, 7.0, stone)
            for dy in (-4.4, -2.2, 0.0, 2.2, 4.4):
                _box(m, fx + sx * 0.42 - 0.14, fx + sx * 0.42 + 0.14, dy - 0.14, dy + 0.14,
                     7.0, 7.9, stone)
            _box(m, fx + sx * 0.42 - 0.20, fx + sx * 0.42 + 0.20, -4.55, 4.55, 7.85, 8.15, stone)
        # Brick accent gable shoulder + stepped Renaissance end gable to 18.8 m
        m.block(ex - sx * 1.2, 0.0, 12.80, 2.2, 22.0, 2.1, brick, top=(2.0, 16.0))
        add_stepped_gable(m, ex + sx * 3.5, 0.0, 13.10, 13.8, 1.40, 5.7, False, mats, lod)

        # Corner staircase pavilions with patinated green-copper onion domes (16.0 m!)
        for sy in (-1, 1):
            add_turret(m, sx * 55.6, sy * 16.2, mats, lod)

    # Gilded finials on the main gables to the documented 22.4 m crest
    if lod < 2:
        for sy in (-1, 1):
            m.beam((0.3, sy * 18.42, 19.85), (0.3, sy * 18.42, 22.4), 0.22, gold,
                   sides=4, end_width=0.04)
            m.beam((-4.0, sy * 18.42, 16.9), (-4.0, sy * 18.42, 18.6), 0.10, gold,
                   sides=4, end_width=0.03)
            m.beam((4.6, sy * 18.42, 16.9), (4.6, sy * 18.42, 18.6), 0.10, gold,
                   sides=4, end_width=0.03)


if __name__ == "__main__":
    export("krakow-cloth-hall", SIZE, build, grade=(0.0, 0.0))
