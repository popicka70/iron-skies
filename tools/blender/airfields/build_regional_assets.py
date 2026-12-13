# Protected project-original asset generator (ADR-0015).
# See LICENSE-ASSETS.md and docs/assets-and-licensing.md.
#
# Run headless:
#   flock /tmp/iron-skies-blender.lock /home/pavel/.local/bin/blender \
#       --background --python tools/blender/airfields/build_regional_assets.py
"""Build the 17 regional 1940-1945 airfield architectural GLBs (colour-only PBR).

All buildings are strictly generic period architecture and defensive fieldworks
(zero swastikas, flags, or regime insignia; ADR-0015 protected output).
Foundation plinths extend well below z = 0 so PlumbWithFootings seating anchors
into sloped/uneven continental terrain without floating corners.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from airfield_mesh import MeshBuilder, export_model, material  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "game" / "assets" / "airfields" / "models"


def build_raf_e_pen_brick(m: MeshBuilder) -> None:
    """RAF Fighter Command brick E-shaped double dispersal pen (18.4 x 10.6 m)."""
    brick = material("Brick", (0.31, 0.17, 0.14), 0.90, 0.0)
    coping = material("Concrete", (0.34, 0.33, 0.30), 0.88, 0.0)
    sandbag = material("Sandbag", (0.34, 0.30, 0.22), 0.94, 0.0)
    earth = material("PenEarth", (0.16, 0.13, 0.09), 0.96, 0.0)

    zf, h = -0.80, 3.15
    # Back traverse wall along -Y, outer wing walls (-X, +X), central E-spine wall at X=0.
    m.box(0.0, -4.65, zf, 18.2, 1.15, h - zf, brick)
    m.box(0.0, -4.65, h, 18.4, 1.30, 0.22, coping)
    for xw in (-8.55, 0.0, 8.55):
        m.box(xw, 0.15, zf, 1.05, 9.5, h - zf, brick)
        m.box(xw, 0.15, h, 1.20, 9.65, 0.20, coping)
    # Protective earth/sandbag revetment buttresses along back & outer walls.
    m.box(0.0, -5.05, zf, 17.6, 0.55, 1.55 - zf, earth)
    for xb in (-5.5, -2.5, 2.5, 5.5):
        m.box(xb, -3.95, 0.0, 2.2, 0.42, 0.95, sandbag)


def build_raf_bellman_hangar(m: MeshBuilder) -> None:
    """RAF Bellman steel-frame transportable hangar (29.0 x 22.0 m, doorway +Y)."""
    iron = material("BellmanIron", (0.20, 0.22, 0.20), 0.72, 0.28)
    steel = material("BellmanSteel", (0.16, 0.17, 0.18), 0.54, 0.46)
    plinth = material("Concrete", (0.30, 0.29, 0.27), 0.90, 0.0)
    roof_felt = material("TarRoof", (0.14, 0.14, 0.13), 0.88, 0.0)

    w, d = 28.8, 21.8
    zf, ze, zr = -1.10, 5.45, 7.65
    hw, hd = w * 0.5, d * 0.5

    m.box(0.0, 0.0, zf, w + 0.3, d + 0.3, 0.25 - zf, plinth)
    for sx in (-hw + 0.2, hw - 0.2):
        m.box(sx, 0.0, 0.20, 0.35, d, ze - 0.20, iron)
        for iy in range(6):
            py = -hd + 0.4 + iy * ((d - 0.8) / 5.0)
            m.box(sx, py, zf, 0.55, 0.42, ze - zf, steel)
    m.box(0.0, -hd + 0.2, 0.20, w, 0.35, ze - 0.20, iron)
    m.gable_roof(0.0, 0.0, ze - 0.08, zr, w + 0.6, d + 0.4, 0.22, roof_felt, ridge_along_y=True)
    # Sliding folded door leaves pinned open at front (+Y) flanks.
    for sx in (-1.0, 1.0):
        m.box(sx * (hw - 2.6), hd - 0.15, 0.02, 4.4, 0.38, ze - 0.15, steel)
        m.box(sx * (hw - 0.55), hd - 0.55, 0.02, 0.45, 1.2, ze - 0.1, steel)


def build_raf_pillbox_fw3(m: MeshBuilder) -> None:
    """RAF Type FW3/24 hexagonal concrete pillbox (4.8 m wide x 2.5 m tall)."""
    conc = material("Concrete", (0.31, 0.30, 0.27), 0.90, 0.0)
    dark = material("Embrasure", (0.06, 0.06, 0.06), 0.95, 0.0)
    camo = material("PenSod", (0.16, 0.18, 0.11), 0.94, 0.0)

    zf = -0.65
    m.cylinder(0.0, 0.0, zf, 1.15, 2.50, 2.45, 6, conc, smooth=False)
    m.cylinder(0.0, 0.0, 1.15, 1.65, 2.32, 2.32, 6, dark, smooth=False)
    for k in range(6):
        ang = math.tau * k / 6.0 + math.pi / 6.0
        ca, sa = math.cos(ang), math.sin(ang)
        m.box(2.38 * ca, 2.38 * sa, 1.10, 0.46, 0.46, 0.70, conc)
    m.cylinder(0.0, 0.0, 1.65, 2.35, 2.52, 2.46, 6, conc, smooth=False)
    m.cylinder(0.0, 0.0, 2.35, 2.62, 2.35, 1.85, 6, camo, smooth=False)


def build_lw_splitterbox(m: MeshBuilder) -> None:
    """Luftwaffe timber/earth U-shaped aircraft blast bay (18.4 x 14.2 m)."""
    timber = material("Timber", (0.24, 0.17, 0.11), 0.92, 0.0)
    sod = material("PenSod", (0.15, 0.17, 0.10), 0.96, 0.0)
    earth = material("PenEarth", (0.17, 0.14, 0.10), 0.96, 0.0)

    zf, h = -0.55, 2.95
    # Inner vertical timber crib U-walls.
    m.box(0.0, -5.85, zf, 13.6, 0.45, h - zf, timber)
    for sx in (-1.0, 1.0):
        m.box(sx * 7.05, 0.0, zf, 0.45, 11.9, h - zf, timber)
        # Outer sloped earth/sod revetment bank.
        pts_lo = [
            (sx * 7.25, -6.2, zf), (sx * 9.25, -7.1, zf),
            (sx * 9.25, 6.9, zf), (sx * 7.25, 6.0, zf),
        ]
        pts_hi = [
            (sx * 7.25, -6.0, h), (sx * 7.85, -6.2, h - 0.15),
            (sx * 7.85, 5.9, h - 0.15), (sx * 7.25, 5.8, h),
        ]
        if sx < 0:
            pts_lo.reverse()
            pts_hi.reverse()
        m.prism(pts_lo, pts_hi, earth)
        # Sod top cap.
        m.box(sx * 7.8, 0.0, h - 0.22, 1.25, 11.8, 0.25, sod)

    pts_b_lo = [(-9.25, -7.1, zf), (9.25, -7.1, zf), (7.25, -6.05, zf), (-7.25, -6.05, zf)]
    pts_b_hi = [(-7.85, -6.2, h - 0.15), (7.85, -6.2, h - 0.15), (7.25, -6.0, h), (-7.25, -6.0, h)]
    m.prism(pts_b_lo, pts_b_hi, sod)


def build_lw_barrack_wood(m: MeshBuilder) -> None:
    """Luftwaffe RAD wooden barracks hut (18.0 x 7.2 m)."""
    wood = material("BarrackWood", (0.23, 0.17, 0.12), 0.88, 0.0)
    trim = material("DarkWood", (0.14, 0.10, 0.07), 0.90, 0.0)
    roof = material("SlateRoof", (0.16, 0.16, 0.15), 0.86, 0.0)
    plinth = material("BrickPlinth", (0.28, 0.16, 0.13), 0.90, 0.0)
    glass = material("WindowGlass", (0.14, 0.22, 0.20), 0.12, 0.25)

    w, d = 17.8, 7.0
    zf, ze, zr = -0.90, 2.75, 4.15
    m.box(0.0, 0.0, zf, w + 0.15, d + 0.15, 0.25 - zf, plinth)
    m.box(0.0, 0.0, 0.20, w, d, ze - 0.20, wood)
    m.gable_roof(0.0, 0.0, ze - 0.05, zr, w + 0.6, d + 0.7, 0.20, roof, ridge_along_y=False)
    for wx in (-6.0, -3.0, 0.0, 3.0, 6.0):
        for sy in (-3.53, 3.53):
            m.box(wx, sy, 1.35, 1.15, 0.08, 0.95, trim)
            m.box(wx, sy * 1.005, 1.38, 1.0, 0.06, 0.82, glass)
    m.box(-4.2, 0.8, zr - 0.15, 0.55, 0.55, 1.10, plinth)


def build_vvs_kaponir(m: MeshBuilder) -> None:
    """Soviet VVS crescent earthen aircraft revetment berm (18.2 x 14.0 m)."""
    earth = material("PenEarth", (0.13, 0.11, 0.08), 0.96, 0.0)
    sod = material("PenSod", (0.17, 0.19, 0.11), 0.96, 0.0)
    log = material("LogTimber", (0.22, 0.16, 0.11), 0.92, 0.0)

    zf, h = -0.50, 2.65
    segs = 8
    r_in, r_out = 6.9, 9.0
    for i in range(segs):
        a0 = math.radians(175.0 + (190.0 * i) / segs)
        a1 = math.radians(175.0 + (190.0 * (i + 1)) / segs)
        c0, s0 = math.cos(a0), math.sin(a0)
        c1, s1 = math.cos(a1), math.sin(a1)
        lo = [(r_out * c0, r_out * s0 - 0.5, zf), (r_out * c1, r_out * s1 - 0.5, zf),
              (r_in * c1, r_in * s1 - 0.5, zf), (r_in * c0, r_in * s0 - 0.5, zf)]
        hi = [((r_in + 0.85) * c0, (r_in + 0.85) * s0 - 0.5, h),
              ((r_in + 0.85) * c1, (r_in + 0.85) * s1 - 0.5, h),
              ((r_in + 0.20) * c1, (r_in + 0.20) * s1 - 0.5, h),
              ((r_in + 0.20) * c0, (r_in + 0.20) * s0 - 0.5, h)]
        m.prism(lo, hi, earth if i % 2 == 0 else sod)
    for k in range(-3, 4):
        m.cylinder(k * 1.9, -6.9, 0.0, 2.1, 0.18, 0.16, 6, log)


def build_vvs_zemlyanka(m: MeshBuilder) -> None:
    """Soviet VVS semi-buried log bunker/dugout (6.4 x 5.2 m)."""
    sod = material("PenSod", (0.16, 0.18, 0.10), 0.96, 0.0)
    log = material("LogTimber", (0.21, 0.15, 0.10), 0.92, 0.0)
    iron = material("StovePipe", (0.12, 0.12, 0.12), 0.72, 0.35)

    zf = -0.90
    m.box(0.0, -0.25, zf, 6.2, 4.8, 1.35 - zf, sod)
    m.box(0.0, 2.05, zf, 3.6, 0.65, 1.45 - zf, log)
    for lz in (0.35, 0.68, 1.02):
        m.beam((-1.8, 2.38, lz), (1.8, 2.38, lz), 0.14, log, sides=6)
    m.box(0.0, 2.40, 0.0, 0.95, 0.12, 1.45, iron)
    m.cylinder(1.4, -0.6, 1.2, 2.55, 0.11, 0.10, 8, iron)


def build_vvs_hangar_arch(m: MeshBuilder) -> None:
    """Soviet VVS arched bowstring timber/corrugated hangar (28.0 x 22.0 m)."""
    plinth = material("Concrete", (0.28, 0.27, 0.25), 0.90, 0.0)
    iron = material("HangarSkin", (0.21, 0.23, 0.20), 0.76, 0.24)
    timber = material("Timber", (0.24, 0.18, 0.12), 0.90, 0.0)

    w, d = 27.8, 21.8
    zf, zw = -1.10, 2.65
    m.box(0.0, 0.0, zf, w + 0.3, d + 0.3, 0.25 - zf, plinth)
    for sx in (-w * 0.5 + 0.25, w * 0.5 - 0.25):
        m.box(sx, 0.0, zf, 0.5, d, zw - zf, timber)
    m.box(0.0, -d * 0.5 + 0.25, zf, w, 0.5, zw - zf, timber)
    m.arch_shell(0.0, 0.0, zw - 0.1, w, d + 0.2, 6.4, 0.28, 10, iron, smooth=True)
    # Rear tympanum close & front open side door pockets (+Y).
    m.box(0.0, -d * 0.5 + 0.3, zw, w * 0.72, 0.35, 4.8, timber)
    for sx in (-1.0, 1.0):
        m.box(sx * (w * 0.5 - 2.3), d * 0.5 - 0.2, 0.05, 4.2, 0.40, 5.1, iron)


def build_vvs_control_tower(m: MeshBuilder) -> None:
    """Soviet two-storey timber-framed SKP control cabin (6.4 x 6.2 x 7.2 m)."""
    brick = material("Brick", (0.28, 0.17, 0.14), 0.90, 0.0)
    wood = material("TimberClad", (0.25, 0.22, 0.16), 0.88, 0.0)
    roof = material("RoofMetal", (0.18, 0.20, 0.18), 0.76, 0.22)
    glass = material("WindowGlass", (0.14, 0.26, 0.22), 0.10, 0.30)
    steel = material("AntennaSteel", (0.16, 0.17, 0.17), 0.58, 0.42)

    zf = -1.00
    m.box(0.0, 0.0, zf, 6.2, 6.0, 0.50 - zf, brick)
    m.box(0.0, 0.0, 0.50, 5.9, 5.7, 3.60, wood)
    m.box(0.0, 0.0, 4.10, 6.5, 6.3, 0.25, wood)
    m.box(0.0, 0.0, 4.35, 4.8, 4.6, 2.15, wood)
    m.box(0.0, 0.0, 4.85, 4.92, 4.72, 1.10, glass)
    m.gable_roof(0.0, 0.0, 6.45, 7.65, 5.4, 5.2, 0.18, roof, ridge_along_y=False)
    m.cylinder(1.8, -1.6, 6.5, 10.2, 0.07, 0.04, 6, steel)


def build_ita_hangar_nervi(m: MeshBuilder) -> None:
    """Regia Aeronautica Nervi vaulted reinforced-concrete hangar (34.0 x 24.0 m)."""
    conc = material("TravertineConc", (0.42, 0.39, 0.34), 0.86, 0.0)
    rib = material("RibConc", (0.32, 0.30, 0.27), 0.88, 0.0)
    door = material("SteelDoor", (0.20, 0.21, 0.20), 0.62, 0.38)

    w, d = 33.8, 23.8
    zf, zw = -1.20, 4.20
    m.box(0.0, 0.0, zf, w + 0.3, d + 0.3, 0.25 - zf, rib)
    # 4 buttressed corner & side piers supporting the Nervi geodetic concrete vault.
    for sx in (-w * 0.5 + 0.45, w * 0.5 - 0.45):
        for py in (-9.5, -3.2, 3.2, 9.5):
            m.box(sx, py, zf, 1.15, 1.45, zw + 0.4 - zf, conc)
        m.box(sx, 0.0, 0.15, 0.55, d - 0.6, zw - 0.15, rib)
    m.arch_shell(0.0, 0.0, zw - 0.1, w, d + 0.2, 5.4, 0.32, 10, conc, smooth=True)
    for ry in (-10.0, -5.0, 0.0, 5.0, 10.0):
        m.arch_shell(0.0, ry, zw - 0.05, w + 0.45, 0.45, 5.55, 0.36, 10, rib, smooth=False)
    m.box(0.0, -d * 0.5 + 0.3, 0.15, w - 1.2, 0.45, zw, conc)
    for sx in (-1.0, 1.0):
        m.box(sx * (w * 0.5 - 3.0), d * 0.5 - 0.2, 0.05, 5.2, 0.45, zw + 1.0, door)


def build_ita_palazzina_comando(m: MeshBuilder) -> None:
    """Italian Regia Aeronautica rationalist stucco command building (13.6 x 8.8 m)."""
    stucco = material("Stucco", (0.48, 0.43, 0.35), 0.86, 0.0)
    plinth = material("LimestonePlinth", (0.36, 0.34, 0.30), 0.88, 0.0)
    terra = material("TerracottaTrim", (0.34, 0.20, 0.15), 0.88, 0.0)
    glass = material("WindowGlass", (0.12, 0.18, 0.20), 0.12, 0.28)

    w, d = 13.4, 8.6
    zf, zr = -1.00, 6.20
    m.box(0.0, 0.0, zf, w + 0.25, d + 0.25, 0.55 - zf, plinth)
    m.box(0.0, 0.0, 0.55, w, d, zr - 0.55, stucco)
    m.box(0.0, 0.0, zr, w + 0.4, d + 0.4, 0.42, plinth)
    # Recessed rationalist loggia portico + window band on front airfield facade (+Y).
    m.box(0.0, d * 0.5 + 0.04, 1.80, 9.8, 0.12, 1.50, glass)
    m.box(0.0, d * 0.5 + 0.04, 4.45, 10.6, 0.12, 1.45, glass)
    for xp in (-4.4, -1.5, 1.5, 4.4):
        m.box(xp, d * 0.5 + 0.10, 0.55, 0.42, 0.25, zr - 0.55, stucco)
    # Rooftop signal terrace turret.
    m.box(-2.8, 0.8, zr + 0.40, 3.6, 3.4, 1.65, stucco)
    m.box(-2.8, 2.52, zr + 1.20, 2.8, 0.10, 0.90, glass)
    m.box(-2.8, 0.8, zr + 2.05, 3.8, 3.6, 0.22, terra)


def build_med_stone_blast_pen(m: MeshBuilder) -> None:
    """Mediterranean dry-stone limestone U-shaped blast pen (18.4 x 14.4 m)."""
    stone = material("LimestoneWall", (0.42, 0.38, 0.32), 0.92, 0.0)
    terra = material("TerraEarth", (0.28, 0.20, 0.14), 0.96, 0.0)
    sandbag = material("Sandbag", (0.38, 0.34, 0.25), 0.94, 0.0)

    zf, h = -0.50, 2.75
    m.box(0.0, -5.95, zf, 17.8, 1.9, h - zf, stone)
    for sx in (-1.0, 1.0):
        m.box(sx * 8.0, 0.0, zf, 1.9, 13.8, h - zf, stone)
        m.box(sx * 8.9, 0.0, zf, 0.7, 13.4, 1.25 - zf, terra)
    m.box(0.0, -4.95, 0.0, 13.2, 0.48, 1.05, sandbag)


def build_desert_sandbag_pen(m: MeshBuilder) -> None:
    """North Africa low sandbag/jerrycan fighter dispersal bay (16.8 x 13.6 m)."""
    sandbag = material("Sandbag", (0.41, 0.35, 0.24), 0.95, 0.0)
    sand = material("DesertBerm", (0.44, 0.36, 0.24), 0.96, 0.0)
    can = material("Jerrycan", (0.24, 0.23, 0.17), 0.78, 0.12)

    zf, h = -0.40, 1.80
    m.box(0.0, -5.65, zf, 16.2, 1.5, h - zf, sandbag)
    for sx in (-1.0, 1.0):
        m.box(sx * 7.35, 0.0, zf, 1.5, 13.0, h - zf, sandbag)
        m.box(sx * 8.05, 0.0, zf, 0.8, 12.6, 0.95 - zf, sand)
    m.box(-5.6, -4.6, 0.0, 1.2, 0.8, 0.55, can)
    m.box(5.6, -4.6, 0.0, 1.0, 0.7, 0.48, can)


def build_desert_tent_camp(m: MeshBuilder) -> None:
    """Desert khaki ridge-tent squadron camp cluster (9.4 x 6.4 m)."""
    canvas = material("DesertCanvas", (0.44, 0.38, 0.27), 0.92, 0.0)
    shade = material("Sunfly", (0.37, 0.31, 0.22), 0.94, 0.0)
    timber = material("TentPole", (0.23, 0.17, 0.11), 0.90, 0.0)

    zf = -0.15
    for cx, cy in ((-2.4, -1.2), (2.2, 1.2)):
        m.box(cx, cy, zf, 3.6, 2.8, 1.25 - zf, canvas)
        m.gable_roof(cx, cy, 1.20, 2.35, 3.85, 3.05, 0.08, shade, ridge_along_y=False)
        for px in (cx - 1.7, cx + 1.7):
            m.cylinder(px, cy, 0.0, 2.40, 0.04, 0.04, 6, timber)
    m.box(-0.1, 1.5, 0.0, 1.4, 0.9, 0.65, timber)


def build_desert_stone_watchhouse(m: MeshBuilder) -> None:
    """Desert whitewashed flat-roof mudbrick/stone watchhouse (6.6 x 6.2 m)."""
    plaster = material("Whitewash", (0.54, 0.49, 0.40), 0.90, 0.0)
    shutter = material("SunShutter", (0.26, 0.19, 0.12), 0.88, 0.0)
    sandbag = material("Sandbag", (0.41, 0.35, 0.24), 0.94, 0.0)
    steel = material("MastSteel", (0.18, 0.18, 0.17), 0.58, 0.40)

    zf, zr = -0.90, 3.85
    m.box(0.0, 0.0, zf, 6.2, 5.8, zr - zf, plaster)
    m.box(0.0, 0.0, zr, 6.5, 6.1, 0.28, plaster)
    # Rooftop sandbagged observation parapet & wireless mast.
    for sy in (-2.75, 2.75):
        m.box(0.0, sy, zr + 0.28, 5.8, 0.55, 0.85, sandbag)
    for sx in (-2.75, 2.75):
        m.box(sx, 0.0, zr + 0.28, 0.55, 4.9, 0.85, sandbag)
    # Shaded timber verandah eyebrow over front (+Y) lookout slits.
    m.box(0.0, 3.35, 2.65, 5.4, 1.15, 0.12, shutter)
    m.box(0.0, 2.92, 1.80, 4.4, 0.08, 0.85, shutter)
    m.cylinder(1.8, -1.8, zr + 0.2, zr + 4.4, 0.06, 0.04, 6, steel)


def build_nordic_timber_tower(m: MeshBuilder) -> None:
    """Nordic/Alpine steep-roofed timber control tower (6.6 x 6.6 x 8.6 m)."""
    granite = material("GranitePlinth", (0.24, 0.24, 0.25), 0.88, 0.0)
    pine = material("DarkPine", (0.19, 0.13, 0.09), 0.88, 0.0)
    slate = material("SlateRoof", (0.14, 0.15, 0.17), 0.82, 0.12)
    glass = material("WindowGlass", (0.14, 0.26, 0.24), 0.10, 0.30)

    zf = -1.10
    m.box(0.0, 0.0, zf, 6.4, 6.4, 0.80 - zf, granite)
    m.box(0.0, 0.0, 0.80, 5.8, 5.8, 3.80, pine)
    m.box(0.0, 0.0, 4.60, 6.6, 6.6, 0.28, pine)
    m.box(0.0, 0.0, 4.88, 4.8, 4.8, 2.10, pine)
    m.box(0.0, 0.0, 5.35, 4.92, 4.92, 1.15, glass)
    m.gable_roof(0.0, 0.0, 6.95, 8.65, 5.6, 5.6, 0.20, slate, ridge_along_y=False)


def build_nordic_camo_shelter(m: MeshBuilder) -> None:
    """Nordic timber-framed camouflaged fighter splinter shelter (16.4 x 13.6 m)."""
    pine = material("DarkPine", (0.18, 0.13, 0.09), 0.90, 0.0)
    camo = material("EvergreenSlats", (0.12, 0.16, 0.10), 0.94, 0.0)
    earth = material("PenEarth", (0.15, 0.13, 0.09), 0.95, 0.0)

    zf, h = -0.60, 4.10
    m.box(0.0, -5.8, zf, 15.8, 1.5, h - zf, pine)
    for sx in (-1.0, 1.0):
        m.box(sx * 7.25, 0.0, zf, 1.4, 13.0, h - zf, pine)
        m.box(sx * 7.95, 0.0, zf, 0.7, 12.6, 1.3 - zf, earth)
    # Camo timber-slatted snow-shedding roof slats overhead.
    for ry in (-4.8, -2.0, 0.8, 3.6):
        m.box(0.0, ry, h - 0.15, 16.0, 2.15, 0.22, camo)


MODELS = [
    ("raf-e-pen-brick.glb", build_raf_e_pen_brick),
    ("raf-bellman-hangar.glb", build_raf_bellman_hangar),
    ("raf-pillbox-fw3.glb", build_raf_pillbox_fw3),
    ("lw-splitterbox.glb", build_lw_splitterbox),
    ("lw-barrack-wood.glb", build_lw_barrack_wood),
    ("vvs-kaponir.glb", build_vvs_kaponir),
    ("vvs-zemlyanka.glb", build_vvs_zemlyanka),
    ("vvs-hangar-arch.glb", build_vvs_hangar_arch),
    ("vvs-control-tower.glb", build_vvs_control_tower),
    ("ita-hangar-nervi.glb", build_ita_hangar_nervi),
    ("ita-palazzina-comando.glb", build_ita_palazzina_comando),
    ("med-stone-blast-pen.glb", build_med_stone_blast_pen),
    ("desert-sandbag-pen.glb", build_desert_sandbag_pen),
    ("desert-tent-camp.glb", build_desert_tent_camp),
    ("desert-stone-watchhouse.glb", build_desert_stone_watchhouse),
    ("nordic-timber-tower.glb", build_nordic_timber_tower),
    ("nordic-camo-shelter.glb", build_nordic_camo_shelter),
]


def main() -> None:
    print(f"Building {len(MODELS)} regional WW2 airfield GLBs -> {OUT_DIR}")
    total_tris = 0
    total_bytes = 0
    for filename, builder_fn in MODELS:
        tris, _, size_b = export_model(OUT_DIR / filename, builder_fn)
        if tris > 1500:
            raise RuntimeError(f"{filename} exceeded triangle budget: {tris} > 1500")
        total_tris += tris
        total_bytes += size_b
    print(f"Regional kit complete: {len(MODELS)} GLBs, {total_tris} tris, {total_bytes} bytes")


if __name__ == "__main__":
    main()
