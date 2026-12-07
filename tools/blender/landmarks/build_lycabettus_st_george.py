"""Chapel of St George (Agios Georgios), Mount Lycabettus, Athens — mid-1944 state (spec 0010 R26, greece-1944).

19th-century Greek Orthodox summit chapel crowning the 277 m limestone cone of
Mount Lycabettus (standing intact throughout mid-1944; plain historic exterior
with no post-war radio masts, floodlights, funicular station or flags).

Features verified against CC0 / CC BY reference photographs
(`Acropolis View of Mount Lycabettus & Chapel of St. George`, CC0;
`Lascar St George church at the top of Mount Lycabettus`, CC BY 2.0):
  - Rugged dry-stone limestone summit retaining terrace bastion (z = -12.0..+2.8 m)
    seating cleanly on the GLO-90 hilltop peak (H_c = 251.36 m, H_ring =
    250.03..252.91 m, span 2.88 m; ground_fit = "max_skirt").
  - Off-white limewashed vaulted chapel body (~10.4 x 7.4 m, curved barrel-vault
    roof and semicircular east apse) calibrated in linear RGB so it reads sunlit
    Greek whitewash without midday glare.
  - Twin whitewashed cylindrical roof domes (slightly larger nave dome + slender
    companion drum dome) topped with small crosses (smooth, non-folding profiles).
  - Iconic banded tan-ochre stone bell tower (kampanario) with arched belfry
    openings, small white dome and cross rising to ~14.2 m above the terrace.

OSM anchor: way/391814751 in pinned greece-261204.osm.pbf (11.20 x 9.80 m
envelope, bearing 236.10 deg).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (11.204, 9.800)
BASE = -12.0


def make_materials():
    # Off-white limewash tuned in linear RGB for noon sun (reads crisp white
    # against dark pines/limestone without clipping).
    return {
        "white": material("LycWhitewash", (0.50, 0.47, 0.41), 0.88),
        "white_sh": material("LycWhiteShade", (0.39, 0.365, 0.315), 0.90),
        "bell_st": material("LycBellStone", (0.34, 0.26, 0.16), 0.89),
        "bell_band": material("LycBellTrim", (0.26, 0.195, 0.12), 0.91),
        "terrace": material("LycLimestoneWall", (0.25, 0.20, 0.13), 0.94),
        "rock": material("LycRockFoot", (0.20, 0.16, 0.105), 0.96),
        "dark": material("LycOpening", (0.04, 0.04, 0.048), 0.85),
        "metal": material("LycCross", (0.12, 0.115, 0.11), 0.55, metallic=0.65),
    }


def add_smooth_dome(m, cx, cy, z0, r, h, mat, lod):
    """Smooth hemispherical whitewashed dome (zero apex folding)."""
    segs = (18, 12, 8)[lod]
    rings = (8, 5, 3)[lod]
    levels = []
    for k in range(rings + 1):
        t = (math.pi * 0.5) * (k / rings)
        zz = z0 + h * math.sin(t)
        rr = max(0.06, r * math.cos(t))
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
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)


def add_cross(m, cx, cy, z0, h, mat):
    m.block(cx, cy, z0, 0.12, 0.12, h, mat)
    m.block(cx, cy, z0 + h * 0.65, 0.65, 0.12, 0.12, mat)


def build(m, lod):
    mats = make_materials()

    # --- 1. Rugged Limestone Summit Retaining Bastion / Terrace (fits 11.20 x 9.80 m ring) ---
    m.block(0.0, 0.0, BASE, 11.15, 9.75, -BASE + 2.20, mats["rock"], top=(11.00, 9.60))
    # Dressed stone summit retaining parapet & paved courtyard deck (z = 2.20 .. 2.85)
    m.block(0.0, 0.0, 2.20, 11.00, 9.60, 0.55, mats["terrace"])
    m.block(0.0, 0.0, 2.75, 11.10, 9.70, 0.18, mats["white_sh"])
    z_t = 2.93

    # --- 2. Whitewashed Chapel of St George (nave + barrel vault + east apse) ---
    # Main chapel block shifted slightly +Y so the ochre bell tower sits at SW corner (-Y)
    m.block(-0.55, +1.05, z_t, 9.60, 6.70, 4.35, mats["white"])
    # Subtle cornice parapet band
    m.block(-0.55, +1.05, z_t + 4.35, 9.80, 6.90, 0.28, mats["white_sh"])

    # Whitewashed barrel-vault roof running along X (z = z_t + 4.55 .. z_t + 5.75)
    segs_v = (10, 6, 4)[lod]
    vy0 = 1.05
    vr = 2.95
    vz0 = z_t + 4.55
    arc = [(vy0 + vr * math.cos(math.pi * k / segs_v), vz0 + 1.15 * math.sin(math.pi * k / segs_v))
           for k in range(segs_v + 1)]
    m.prism([(-5.25, y, z) for y, z in arc], [(4.15, y, z) for y, z in arc], mats["white"])

    # Semicircular East Apse (-X end, projecting gently at x = -5.2)
    section(m, -4.65, 1.05, [(z_t, 1.85), (z_t + 3.85, 1.85)], mats["white"], (14, 10, 6)[lod])
    add_smooth_dome(m, -4.65, 1.05, z_t + 3.85, 1.85, 1.05, mats["white_sh"], lod)

    # Recessed arched dark chapel entrance & windows
    m.block(+4.28, +1.05, z_t + 0.1, 0.18, 1.35, 2.45, mats["dark"])
    for wx in (-2.6, 0.0, 2.2):
        m.block(wx, -2.35, z_t + 1.75, 0.72, 0.18, 1.35, mats["dark"])
        m.block(wx, +4.45, z_t + 1.75, 0.72, 0.18, 1.35, mats["dark"])

    # --- 3. Iconic Twin Whitewashed Roof Domes (nave dome + companion drum dome) ---
    # Primary central drum & dome (x = -0.7, y = +1.05)
    z_d0 = z_t + 5.30
    section(m, -0.70, 1.05, [(z_d0, 1.38), (z_d0 + 1.75, 1.32), (z_d0 + 1.95, 1.46)],
            mats["white"], (16, 10, 6)[lod])
    add_smooth_dome(m, -0.70, 1.05, z_d0 + 1.95, 1.32, 1.18, mats["white"], lod)
    add_cross(m, -0.70, 1.05, z_d0 + 3.05, 0.95, mats["white_sh"])
    # Small drum windows on primary dome (LOD0)
    if lod == 0:
        for k in range(4):
            a = math.tau * k / 4.0 + math.pi / 4.0
            m.beam((-0.70 + 1.36 * math.cos(a), 1.05 + 1.36 * math.sin(a), z_d0 + 0.45),
                   (-0.70 + 1.36 * math.cos(a), 1.05 + 1.36 * math.sin(a), z_d0 + 1.45),
                   0.35, mats["dark"], depth=0.14, sides=4)

    # Secondary slender cylindrical lantern/dome right beside it (x = +1.85, y = +1.05, per photo!)
    section(m, +1.85, 1.05, [(z_d0, 0.96), (z_d0 + 2.05, 0.92), (z_d0 + 2.22, 1.04)],
            mats["white"], (14, 10, 6)[lod])
    add_smooth_dome(m, +1.85, 1.05, z_d0 + 2.22, 0.92, 0.85, mats["white"], lod)
    add_cross(m, +1.85, 1.05, z_d0 + 3.02, 0.82, mats["metal"])

    # --- 4. Detached Banded Ochre-Stone Bell Tower (Kampanario, x = +3.85, y = -3.35) ---
    bx, by = +3.85, -3.35
    # Lower rusticated banded stone base (z = z_t .. z_t + 4.4)
    m.block(bx, by, z_t, 2.75, 2.75, 4.40, mats["bell_st"])
    m.block(bx, by, z_t + 4.40, 3.00, 3.00, 0.35, mats["bell_band"])
    # Upper arched open belfry stage (z = z_t + 4.75 .. z_t + 8.35)
    m.block(bx, by, z_t + 4.75, 2.40, 2.40, 3.60, mats["bell_st"])
    for sgn in (-1, 1):
        m.block(bx, by + sgn * 1.24, z_t + 5.15, 1.15, 0.16, 2.45, mats["dark"])
        m.block(bx + sgn * 1.24, by, z_t + 5.15, 0.16, 1.15, 2.45, mats["dark"])
    # Moulded stone belfry cornice + whitewashed hemispherical dome + iron cross (to ~14.4 m)
    m.block(bx, by, z_t + 8.35, 2.85, 2.85, 0.42, mats["bell_band"])
    add_smooth_dome(m, bx, by, z_t + 8.77, 1.18, 1.25, mats["white"], lod)
    add_cross(m, bx, by, z_t + 9.95, 1.25, mats["metal"])


if __name__ == "__main__":
    # Grade at highest GLO-90 peak vertex (5.60, 4.82 m -> 252.91 m MSL).
    export("lycabettus-st-george", SIZE, build, grade=(5.60, 4.82))
