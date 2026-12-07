"""Amalienborg Palace (Amalienborg Slot), Copenhagen (spec 0010 R15, denmark-norway-1944).

Nicolai Eigtved (1750-1760): four identical Rococo royal palaces (Christian VII's,
Christian VIII's, Frederik VIII's and Christian IX's Palaces) symmetrically arranged
around the octagonal Amalienborg Slotsplads, with C.F. Harsdorff's 1794 wooden Ionic
Colonnade bridging Amaliegade between Christian VII's and Christian IX's palaces, and
Jacques Saly's 1771 bronze equestrian statue of King Frederick V (11.8 m) at the centre.

Mid-1944 state: completely intact under German occupation (home of King Christian X).
Plain architectural exterior only (no flags or banners; open octagonal square left as
bare game terrain with no flat artificial apron).

OSM anchor: way/378106484 ('Amalienborg', historic=castle) in the pinned Denmark extract
(denmark-261204.osm.pbf), 41,657.5 m2 precinct enclosing all four palaces and the square,
oriented envelope 219.170 x 198.347 m, +X bearing 12.0512 deg. Each palace matches its
individual OSM building way (way/106228713, way/25524645, way/106105298, way/106105466).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 3.84 m MSL, 80 m span
3.84..9.61 m MSL). Deep -9.0 m footings; no bright apron or flat podium.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (219.170, 198.347)
BASE = -9.0
STATUE_XY = (4.52, -4.01)

# Exact OSM palace centres & outward radial azimuths (deg) inside way/378106484 local frame:
PALACES = [
    ("Frederik8",   54.26, -54.64,  -45.51),
    ("Christian8",  55.02,  43.67,   43.35),
    ("Christian7", -44.59,  43.72,  135.81),
    ("Christian9", -45.21, -54.39, -134.63),
]


def make_materials():
    return {
        # Weathered Danish pale grey-sandstone Rococo facades (frederiks_4.jpg & amalienborg_1.jpg)
        "stone": material("AmalienStone", (0.40, 0.38, 0.33), 0.86),
        "plinth": material("AmalienPlinth", (0.25, 0.24, 0.21), 0.90),
        "trim": material("AmalienTrim", (0.47, 0.45, 0.39), 0.82),
        # Black glazed Danish pantile hipped roofs
        "roof": material("AmalienBlackTile", (0.075, 0.080, 0.088), 0.62),
        "marble": material("AmalienStatueMarble", (0.52, 0.51, 0.49), 0.78),
        "bronze": material("AmalienStatueBronze", (0.16, 0.31, 0.25), 0.46, metallic=0.38),
        "glass": material("AmalienGlass", (0.04, 0.05, 0.07), 0.28),
        "mullion": material("AmalienMullion", (0.50, 0.49, 0.46), 0.80),
    }


def add_rot_box(m, ox, oy, ang_rad, u, v, z0, du, dv, h, mat, *, top_scale=(1.0, 1.0)):
    """Axis-aligned box in a local (u, v) frame rotated by ang_rad around (ox, oy)."""
    ca, sa = math.cos(ang_rad), math.sin(ang_rad)

    def pt(lu, lv, z):
        return (ox + lu * ca - lv * sa, oy + lu * sa + lv * ca, z)

    hu, hv = du / 2.0, dv / 2.0
    tu, tv = hu * top_scale[0], hv * top_scale[1]
    low = [pt(u - hu, v - hv, z0), pt(u + hu, v - hv, z0),
           pt(u + hu, v + hv, z0), pt(u - hu, v + hv, z0)]
    hi = [pt(u - tu, v - tv, z0 + h), pt(u + tu, v - tv, z0 + h),
          pt(u + tu, v + tv, z0 + h), pt(u - tu, v + tv, z0 + h)]
    m.prism(low, hi, mat)


def add_palace(m, cx, cy, az_deg, mats, lod):
    """One of Eigtved's four identical Rococo palaces + its two angled 45 deg corner pavilions."""
    ang = math.radians(az_deg)
    stone = mats["stone"]
    plinth = mats["plinth"]
    trim = mats["trim"]
    roof = mats["roof"]
    glass = mats["glass"]
    mullion = mats["mullion"]

    # 1. Main Rococo Palace Block (u = -5.5..+14.2 -> du=19.7, v = -22.5..+22.5 -> dv=45.0)
    u_c = 4.35
    add_rot_box(m, cx, cy, ang, u_c, 0.0, BASE, 20.1, 45.4, -BASE + 4.4, plinth)
    add_rot_box(m, cx, cy, ang, u_c, 0.0, 4.4, 19.6, 44.8, 11.2, stone)
    # Bold projecting Rococo cornice + rooftop stone balustrade (z = 15.6..17.2 m)
    add_rot_box(m, cx, cy, ang, u_c, 0.0, 15.4, 20.6, 45.8, 0.9, trim)
    add_rot_box(m, cx, cy, ang, u_c, 0.0, 16.3, 19.8, 45.0, 1.0, trim)
    # Steep black glazed-tile hipped roof (z = 16.8..24.4 m)
    add_rot_box(m, cx, cy, ang, u_c, 0.0, 16.8, 19.0, 44.2, 7.6, roof,
                top_scale=(0.08, 0.64))
    # Five iconic pale sandstone chimney stacks along the palace ridge (frederiks_4.jpg & amalienborg_1.jpg!)
    for cv in (-14.0, -7.0, 0.0, 7.0, 14.0):
        add_rot_box(m, cx, cy, ang, u_c, cv, 23.6, 1.4, 1.8, 3.0, trim)

    # 2. Central Square-Facing Frontispiece (u = -7.2..-5.2, v = -8.6..+8.6) with 4 columns & Rococo pediment crest
    add_rot_box(m, cx, cy, ang, -6.1, 0.0, BASE, 2.2, 17.4, -BASE + 4.4, plinth)
    add_rot_box(m, cx, cy, ang, -6.1, 0.0, 4.4, 2.0, 17.2, 11.4, trim)
    # Four paired colossal Ionic columns across frontispiece bel etage (z = 4.4..15.4)
    ca, sa = math.cos(ang), math.sin(ang)
    for col_v in (-7.2, -2.5, 2.5, 7.2):
        px = cx + (-7.25) * ca - col_v * sa
        py = cy + (-7.25) * sa + col_v * ca
        section(m, px, py, [(4.4, 0.56), (15.4, 0.48)], trim, (10, 6, 4)[lod])
    # Sculpted Rococo royal crest pediment above the frontispiece (z = 16.4..21.2 m)
    add_rot_box(m, cx, cy, ang, -6.2, 0.0, 16.4, 1.8, 12.0, 4.6, trim, top_scale=(0.75, 0.18))

    # 3. Palace Windows on square-facing (-u), outer (+u), and side (+-v) walls
    if lod < 2:
        nv = 11 if lod == 0 else 6
        for i in range(nv):
            wv = -19.5 + (i + 0.5) * (39.0 / nv)
            for wz, wh in ((1.4, 2.5), (5.8, 4.0), (11.2, 3.0)):
                # Square-facing facade
                wu = -7.22 if abs(wv) < 8.4 else -5.55
                add_rot_box(m, cx, cy, ang, wu, wv, wz, 0.24, 1.75, wh, glass)
                if lod == 0:
                    add_rot_box(m, cx, cy, ang, wu - 0.06, wv, wz + wh * 0.48, 0.20, 1.7, 0.18, mullion)
                # Outer rear facade
                add_rot_box(m, cx, cy, ang, 14.25, wv, wz, 0.24, 1.75, wh, glass)
        for sv in (-1, 1):
            for wu in (-1.5, 4.3, 10.1):
                for wz, wh in ((1.4, 2.4), (5.8, 3.8), (11.2, 2.8)):
                    add_rot_box(m, cx, cy, ang, wu, sv * 22.5, wz, 1.75, 0.24, wh, glass)

    # 4. Two Flanking Low Linking Wings & Angled 45-degree Street Corner Pavilions!
    for sgn in (-1, 1):
        # Low connector wing seamlessly joining main palace flank to angled corner pavilion
        add_rot_box(m, cx, cy, ang, -1.6, sgn * 26.8, BASE, 10.8, 10.6, -BASE + 2.4, plinth)
        add_rot_box(m, cx, cy, ang, -1.6, sgn * 26.8, 2.4, 10.4, 10.4, 8.2, stone)
        add_rot_box(m, cx, cy, ang, -1.6, sgn * 26.8, 10.4, 11.0, 10.8, 0.6, trim)
        add_rot_box(m, cx, cy, ang, -1.6, sgn * 26.8, 11.0, 10.6, 10.4, 3.4, roof,
                    top_scale=(0.14, 0.85))
        # Angled 45 deg corner pavilion flush with the connector wing
        pav_ang = ang - sgn * (math.pi / 4.0)
        px = cx + (-10.0) * ca - (sgn * 34.8) * sa
        py = cy + (-10.0) * sa + (sgn * 34.8) * ca
        add_rot_box(m, px, py, pav_ang, 0.0, 0.0, BASE, 12.6, 18.2, -BASE + 2.4, plinth)
        add_rot_box(m, px, py, pav_ang, 0.0, 0.0, 2.4, 12.2, 17.8, 9.2, stone)
        add_rot_box(m, px, py, pav_ang, 0.0, 0.0, 11.4, 12.9, 18.5, 0.7, trim)
        add_rot_box(m, px, py, pav_ang, 0.0, 0.0, 12.1, 12.4, 18.0, 4.4, roof,
                    top_scale=(0.14, 0.45))
        add_rot_box(m, px, py, pav_ang, 0.0, 0.0, 16.0, 1.3, 1.5, 2.2, trim)
        if lod < 2:
            for pv in (-5.4, 0.0, 5.4):
                for wz in (3.2, 7.2):
                    add_rot_box(m, px, py, pav_ang, -6.2, pv, wz, 0.24, 1.6, 2.6, glass)
                    add_rot_box(m, px, py, pav_ang, 6.2, pv, wz, 0.24, 1.6, 2.6, glass)


def add_colonnade(m, mats, lod):
    """C.F. Harsdorff's 1794 Ionic Colonnade bridging Amaliegade between Christian VII & IX."""
    # Flush between the corner pavilions of Christian VII (SW, y~+12) and Christian IX (SE, y~-22) at x~-63
    cx, cy = -62.5, -5.2
    stone = mats["stone"]
    trim = mats["trim"]
    roof = mats["roof"]
    plinth = mats["plinth"]

    # Eight tall Ionic columns in 2 rows of 4 supporting the raised bridge gallery across Amaliegade
    n_s = (12, 8, 6)[lod]
    for dx in (-3.2, 3.2):
        for dy in (-9.0, -3.0, 3.0, 9.0):
            section(m, cx + dx, cy + dy, [(BASE, 0.72), (0.8, 0.72)], plinth, n_s)
            section(m, cx + dx, cy + dy, [(0.8, 0.56), (9.6, 0.48)], trim, n_s)
    # Upper Ionic entablature & enclosed connecting bridge corridor spanning cleanly into both pavilions
    m.block(cx, cy, 9.6, 9.4, 28.0, 1.1, trim)
    m.block(cx, cy, 10.7, 8.8, 27.6, 2.8, stone)
    m.block(cx, cy, 13.5, 9.4, 28.0, 0.7, trim)
    m.block(cx, cy, 14.2, 8.8, 27.2, 1.2, roof, top=(2.0, 24.0))


def add_equestrian_statue(m, sx, sy, mats, lod):
    """Jacques Saly's 1771 bronze equestrian statue of King Frederick V (11.8 m total)."""
    marble = mats["marble"]
    plinth = mats["plinth"]
    bronze = mats["bronze"]

    # Stepped octagonal-bordered marble pedestal (z = BASE..6.8 m)
    m.block(sx, sy, BASE, 7.2, 5.2, -BASE + 1.0, plinth)
    m.block(sx, sy, 1.0, 6.4, 4.4, 1.2, marble)
    m.block(sx, sy, 2.2, 5.4, 3.6, 3.8, marble)
    m.block(sx, sy, 6.0, 6.0, 4.2, 0.8, marble)
    # Dark bronze inscription plaques on pedestal sides
    if lod < 2:
        m.block(sx, sy - 1.85, 3.2, 2.4, 0.16, 1.8, bronze)
        m.block(sx, sy + 1.85, 3.2, 2.4, 0.16, 1.8, bronze)
    # Stylized monumental bronze horse & rider silhouette (z = 6.8..11.8 m)
    m.block(sx, sy, 6.8, 3.8, 1.5, 0.5, bronze)
    # Horse body, legs, neck/head, and mounted king
    m.block(sx, sy, 8.2, 3.2, 1.2, 1.3, bronze)
    m.beam((sx - 1.1, sy - 0.4, 7.2), (sx - 1.1, sy - 0.4, 8.5), 0.32, bronze, sides=6)
    m.beam((sx - 1.1, sy + 0.4, 7.2), (sx - 1.1, sy + 0.4, 8.5), 0.32, bronze, sides=6)
    m.beam((sx + 1.1, sy - 0.35, 7.2), (sx + 1.1, sy - 0.35, 8.5), 0.32, bronze, sides=6)
    m.beam((sx + 1.3, sy, 8.9), (sx + 1.85, sy, 10.6), 0.72, bronze, sides=6, end_width=0.48)
    # Mounted Frederick V torso & head to 11.8 m
    m.beam((sx - 0.1, sy, 9.4), (sx - 0.05, sy, 11.1), 0.82, bronze, sides=6, end_width=0.62)
    section(m, sx - 0.05, sy, [(11.1, 0.28), (11.8, 0.20)], bronze, 8)


def build(m, lod):
    mats = make_materials()
    for _, cx, cy, az in PALACES:
        add_palace(m, cx, cy, az, mats, lod)
    add_colonnade(m, mats, lod)
    add_equestrian_statue(m, STATUE_XY[0], STATUE_XY[1], mats, lod)


if __name__ == "__main__":
    export("amalienborg", SIZE, build)
