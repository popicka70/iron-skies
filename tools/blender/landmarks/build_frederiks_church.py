"""Frederik's Church (Frederiks Kirke / Marmorkirken), Copenhagen (spec 0010 R15, denmark-norway-1944).

Nicolai Eigtved (1740-1754) and Ferdinand Meldahl (1874-1894; consecrated 1894):
Rococo/Neo-Baroque circular Norwegian marble & limestone rotunda crowned by Scandinavia's
largest church dome (31 m span, 12-ribbed verdigris green-copper dome with gilded ribs,
gilded dormer oculi, open copper-and-gold lantern and cross reaching 80.0 m).

Mid-1944 state: completely intact under German occupation. Plain exterior only.

OSM anchor: way/25524833 in the pinned Denmark extract (denmark-261204.osm.pbf),
1,829.0 m2, oriented envelope 54.933 x 45.440 m, +X bearing 102.2956 deg (+X ESE facing
Frederiksgade & Amalienborg; -X WNW facing Store Kongensgade).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 6.62 m MSL, 80 m span
6.62..15.92 m MSL). Deep -12.0 m stone footings; no flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, pediment, section

SIZE = (54.933, 45.440)
BASE = -12.0


def make_materials():
    return {
        # Noon-calibrated pale cool-grey Norwegian marble / Faxe limestone (not glaring white)
        "marble": material("MarmorStone", (0.42, 0.41, 0.38), 0.84),
        "marble_dark": material("MarmorPlinth", (0.28, 0.27, 0.25), 0.90),
        "trim": material("MarmorTrim", (0.49, 0.48, 0.44), 0.80),
        "copper": material("MarmorCopper", (0.12, 0.29, 0.23), 0.48, metallic=0.36),
        "copper_dark": material("MarmorCopperDark", (0.09, 0.21, 0.17), 0.52, metallic=0.36),
        "gold": material("MarmorGold", (0.72, 0.54, 0.16), 0.28, metallic=0.86),
        "glass": material("MarmorGlass", (0.04, 0.05, 0.07), 0.30),
    }


def add_smooth_rot(m, cx, cy, levels, mat, sides=36, phase=0.0):
    verts = []
    for zz, rr in levels:
        for i in range(sides):
            a = phase + math.tau * i / sides
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    caps = [tuple(reversed(range(sides))),
            tuple(range((len(levels) - 1) * sides, len(levels) * sides))]
    wall = []
    for k in range(len(levels) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            wall.append((k * sides + i, k * sides + j,
                         (k + 1) * sides + j, (k + 1) * sides + i))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, caps, mat, smooth=False)
    m.add_faces(st, wall, mat, smooth=True)


def add_radial_window(m, cx, cy, r, ang, z0, z1, width, mat):
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa * (width / 2.0), ca * (width / 2.0)
    ox, oy = cx + r * ca, cy + r * sa
    m.add([
        (ox - tx, oy - ty, z0), (ox + tx, oy + ty, z0),
        (ox + tx, oy + ty, z1), (ox - tx, oy - ty, z1),
    ], [(0, 1, 2, 3)], mat)


def add_portico(m, sign, mats, lod):
    """Four-column Corinthian entrance portico on +X (Amalienborg axis) and -X (west)."""
    marble = mats["marble"]
    mdark = mats["marble_dark"]
    trim = mats["trim"]
    gold = mats["gold"]
    glass = mats["glass"]

    # Stepped podium & vestibule backing block matching OSM projections (x = +-20..+-27.2)
    m.block(sign * 21.5, 0.0, BASE, 11.4, 24.0, -BASE + 2.0, mdark)
    m.block(sign * 19.6, 0.0, 2.0, 8.2, 23.6, 17.6, marble)
    m.block(sign * 19.6, 0.0, 19.4, 8.8, 24.2, 1.0, trim)
    # Recessed portico wall behind columns + 3 tall dark doors
    m.block(sign * 23.2, 0.0, 2.0, 1.4, 17.6, 15.2, marble)
    if lod < 2:
        for dy in (-4.4, 0.0, 4.4):
            m.block(sign * 23.95, dy, 2.2, 0.28, 2.4, 7.6, glass)

    # Four monumental Corinthian columns (x = sign * 26.2)
    col_x = sign * 26.0
    for cy in (-6.6, -2.2, 2.2, 6.6):
        column(m, col_x, cy, 2.0, 14.8, 0.72, marble, trim, lod, ornate=(lod == 0))

    # Entablature & crisp triangular pediment (z = 16.8..24.4 m)
    m.block(sign * 24.4, 0.0, 16.8, 4.6, 18.6, 2.4, trim)
    if lod == 0:
        # Subtle gilded frieze inscription band hint
        m.block(sign * 26.74, 0.0, 17.5, 0.14, 14.5, 0.65, gold)

    # Pediment facing +X or -X
    if sign > 0:
        frame = lambda u, z, d: (26.7 - d, u, z)
    else:
        frame = lambda u, z, d: (-26.7 + d, -u, z)
    pediment(m, frame, 9.5, 19.2, 5.0, marble, trim, depth=4.4)

    # Flanking low vestry wings matching OSM corners (x = +-17..+-25, y = +-11..+-13.5)
    m.block(sign * 20.8, 0.0, 19.8, 7.4, 23.2, 1.2, mdark)


def build(m, lod):
    mats = make_materials()
    marble = mats["marble"]
    mdark = mats["marble_dark"]
    trim = mats["trim"]
    copper = mats["copper"]
    cdark = mats["copper_dark"]
    gold = mats["gold"]
    glass = mats["glass"]

    segs_hi = (36, 24, 14)[lod]
    segs_mid = (24, 16, 10)[lod]

    # =========================================================================
    # 1. CIRCULAR ROTUNDA BASE (r = 22.0 m, z = BASE..21.2 m, matches 45.44 m OSM width)
    # =========================================================================
    add_smooth_rot(m, 0.0, 0.0, [(BASE, 22.4), (3.8, 22.4)], mdark, segs_hi)
    add_smooth_rot(m, 0.0, 0.0, [(3.8, 21.8), (18.8, 21.8)], marble, segs_hi)
    # Bold cornice & upper stone balustrade around the rotunda (z = 18.8..21.4 m)
    add_smooth_rot(m, 0.0, 0.0, [(18.8, 22.8), (20.0, 22.8), (20.2, 22.1), (21.4, 22.1)], trim, segs_hi)

    # Rotunda pilasters, arched windows and parapet statue pedestals (16 bays around ring)
    n_rot = 16 if lod == 0 else 8
    for k in range(n_rot):
        a = math.tau * k / n_rot
        ca, sa = math.cos(a), math.sin(a)
        # Skip angles covered by east/west porticoes
        if abs(sa) < 0.48:
            continue
        if lod < 2:
            px, py = 21.95 * ca, 21.95 * sa
            m.beam((px, py, 3.8), (px, py, 18.8), 0.95, trim, sides=4)
            # Window between pilasters
            wa = a + math.pi / n_rot
            if abs(math.sin(wa)) >= 0.52:
                add_radial_window(m, 0.0, 0.0, 21.90, wa, 5.2, 15.2, 2.6, glass)
        if lod == 0:
            # Apostle/prophet statue pedestals atop rotunda parapet
            sx, sy = 21.6 * ca, 21.6 * sa
            m.block(sx, sy, 21.4, 0.9, 0.9, 2.4, trim)

    # =========================================================================
    # 2. EAST (+X, AMALIENBORG AXIS) & WEST (-X) PEDIMENTED PORTICOES
    # =========================================================================
    add_portico(m, +1, mats, lod)
    add_portico(m, -1, mats, lod)

    # =========================================================================
    # 3. TALL CLERESTORY DRUM (r = 16.8 m, z = 20.5..37.2 m)
    # =========================================================================
    add_smooth_rot(m, 0.0, 0.0, [(20.5, 17.2), (22.0, 17.2)], mdark, segs_hi)
    add_smooth_rot(m, 0.0, 0.0, [(22.0, 16.6), (34.4, 16.6)], marble, segs_hi)
    # Heavy drum cornice & balustrade gallery (z = 34.4..37.4 m)
    add_smooth_rot(m, 0.0, 0.0, [
        (34.4, 17.7), (35.8, 17.7), (36.0, 17.0), (37.4, 17.0),
    ], trim, segs_hi)

    # 12 pairs of engaged drum pilasters + 12 tall arched clerestory windows (frederiks_2.jpg!)
    for k in range(12):
        a = math.tau * k / 12.0 + math.pi / 12.0
        for da in ((-0.055, 0.055) if lod == 0 else (0.0,)):
            ca, sa = math.cos(a + da), math.sin(a + da)
            px, py = 16.95 * ca, 16.95 * sa
            m.beam((px, py, 22.0), (px, py, 34.4), 0.72 if lod == 0 else 1.0, trim, sides=6)
        if lod < 2:
            wa = math.tau * k / 12.0
            add_radial_window(m, 0.0, 0.0, 16.72, wa, 24.0, 32.8, 3.2, glass)

    # =========================================================================
    # 4. ICONIC 31 m-SPAN VERDIGRIS GREEN-COPPER DOME WITH 12 GILDED RIBS (z = 36.8..60.2 m)
    # =========================================================================
    dome_rings = (16, 10, 6)[lod]
    z0_d, z1_d = 36.8, 60.2
    r0_d, r1_d = 16.0, 4.5
    profile = []
    for i in range(dome_rings + 1):
        t = i / dome_rings
        ang = t * (math.pi / 2.0) * 0.92
        zz = z0_d + (z1_d - z0_d) * math.sin(ang) / math.sin(math.pi / 2.0 * 0.92)
        rr = r1_d + (r0_d - r1_d) * (math.cos(ang) ** 0.76)
        profile.append((zz, rr))
    add_smooth_rot(m, 0.0, 0.0, profile, copper, segs_hi)

    # 12 gleaming GILDED dome ribs + dark/gold oval dormer oculi (signature look of Marmorkirken!)
    n_ribs = 12 if lod < 2 else 6
    for k in range(n_ribs):
        a = math.tau * k / n_ribs + math.pi / n_ribs
        ca, sa = math.cos(a), math.sin(a)
        pts = [((rr + 0.16) * ca, (rr + 0.16) * sa, zz) for zz, rr in profile]
        for p, q in zip(pts, pts[1:]):
            m.beam(p, q, 0.28 if lod == 0 else 0.36, gold, depth=0.26, sides=4)

        # Two tiers of oval/arched dormers nestled between ribs (LOD0/1)
        if lod < 2:
            da = math.tau * k / n_ribs
            dca, dsa = math.cos(da), math.sin(da)
            # Lower oculus dormer (z ~ 37.8..40.4 m, r ~ 15.8)
            dx, dy = 15.5 * dca, 15.5 * dsa
            m.beam((dx, dy, 37.8), (dx, dy, 40.4), 2.1, cdark, depth=1.5, sides=4)
            m.beam((15.85 * dca, 15.85 * dsa, 38.0), (15.85 * dca, 15.85 * dsa, 40.2), 2.0, gold, depth=0.6, sides=4)
            add_radial_window(m, 0.0, 0.0, 16.22, da, 38.3, 39.9, 1.35, glass)
            # Upper small lucarne (z ~ 46.8..49.0 m, r ~ 13.5)
            if lod == 0:
                ux, uy = 13.3 * dca, 13.3 * dsa
                m.beam((ux, uy, 46.8), (ux, uy, 49.0), 1.5, cdark, depth=1.2, sides=4)
                add_radial_window(m, 0.0, 0.0, 13.95, da, 47.2, 48.6, 0.95, glass)

    # Gilded crown balustrade collar atop dome (z = 59.6..61.2 m)
    add_smooth_rot(m, 0.0, 0.0, [(59.6, 5.3), (60.4, 5.5), (61.2, 5.0)], gold, segs_mid)

    # =========================================================================
    # 5. OPEN COPPER-AND-GOLD LANTERN, CUPOLA, SPIRELET & CROSS (z = 61.2..80.0 m)
    # =========================================================================
    add_smooth_rot(m, 0.0, 0.0, [(61.2, 2.7), (69.0, 2.7)], glass, segs_mid)
    for k in range(12 if lod == 0 else 6):
        a = math.tau * k / (12 if lod == 0 else 6)
        px, py = 3.55 * math.cos(a), 3.55 * math.sin(a)
        m.beam((px, py, 61.2), (px, py, 69.2), 0.42, copper, sides=6)
    # Gilded lantern entablature & miniature ribbed copper dome (z = 69.0..73.8 m)
    add_smooth_rot(m, 0.0, 0.0, [(69.0, 4.3), (70.2, 4.3)], gold, segs_mid)
    add_smooth_rot(m, 0.0, 0.0, [
        (70.2, 3.6), (71.5, 3.3), (72.8, 2.4), (73.8, 1.3),
    ], copper, segs_mid)
    # Slender concave spirelet + gilded orb + star-cross reaching 80.0 m!
    add_smooth_rot(m, 0.0, 0.0, [
        (73.8, 1.20), (75.4, 0.65), (76.8, 0.22),
    ], copper, segs_mid)
    add_smooth_rot(m, 0.0, 0.0, [(76.8, 0.50), (77.6, 0.50)], gold, 10)
    m.beam((0.0, 0.0, 77.5), (0.0, 0.0, 80.0), 0.16, gold, sides=6, end_width=0.08)
    m.beam((0.0, -1.05, 79.1), (0.0, 1.05, 79.1), 0.14, gold, sides=4)


if __name__ == "__main__":
    export("frederiks-church", SIZE, build)
