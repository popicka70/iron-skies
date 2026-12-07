"""Generate original low-poly 1944 RAF / 2nd TAF Normandy ALG GLB assets.

Protected project-original asset generator (ADR-0015).
Run from repository root:
  blender -b --threads 4 --python-exit-code 1 --python tools/blender/airfields/build_alg_assets.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from airfield_mesh import MeshBuilder, export_model, material  # noqa: E402

OUT_DIR = ROOT / "game" / "assets" / "airfields" / "models"


def build_blister_hangar(m: MeshBuilder) -> None:
    """RAF Extra-Over Blister Hangar: 69 ft x 45 ft x 20 ft (21.0 x 13.7 x 6.1 m).
    Front sliding doors face +Y (open 11.5 m clear mouth)."""
    steel = material("BlisterSteel", (0.24, 0.27, 0.21), 0.78, 0.22)
    rib_mat = material("BlisterRib", (0.18, 0.20, 0.16), 0.72, 0.30)
    interior = material("BlisterInterior", (0.08, 0.085, 0.08), 0.94, 0.05)
    concrete = material("BlisterConcrete", (0.42, 0.41, 0.38), 0.90, 0.0)

    span = 21.0
    length = 13.7
    height = 6.1
    hy = length * 0.5
    rx = span * 0.5

    # Main segmental corrugated arch shell
    m.arch_shell(0.0, 0.0, 0.0, span, length, height, 0.28, 16, steel, inner_mat=interior, smooth=True)

    # 9 external raised steel arch ribs along the barrel
    for k in range(9):
        yk = -hy + 0.35 + k * ((length - 0.70) / 8.0)
        m.arch_shell(0.0, yk, 0.0, span + 0.26, 0.24, height + 0.14, 0.22, 16, rib_mat, smooth=False)

    # 3 interior steel portal roof chords visible through open doorway
    for yk in (-3.2, 0.0, 3.2):
        m.beam((-8.6, yk, 3.2), (8.6, yk, 3.2), 0.10, rib_mat, sides=4)
        m.beam((0.0, yk, 3.2), (0.0, yk, 5.75), 0.08, rib_mat, sides=4)
        m.beam((-4.4, yk, 3.2), (-2.2, yk, 5.35), 0.07, rib_mat, sides=4)
        m.beam((4.4, yk, 3.2), (2.2, yk, 5.35), 0.07, rib_mat, sides=4)

    # Side dwarf concrete thrust walls / buttresses with -1.0 m below-grade footings
    for side in (-1.0, 1.0):
        m.box(side * (rx + 0.32), 0.0, -1.0, 0.95, length + 0.3, 1.75, concrete, top_sx=0.65)
        for k in range(5):
            yk = -hy + 1.0 + k * ((length - 2.0) / 4.0)
            m.box(side * (rx + 0.72), yk, -1.0, 0.65, 0.65, 2.05, concrete, top_sx=0.35)

    # Dark interior concrete floor slab & rear footing
    m.box(0.0, 0.0, -0.95, span - 0.6, length - 0.4, 1.00, interior)

    # Rear closed corrugated gable bulkhead (y = -hy + 0.22)
    segs = 16
    y_back = -hy + 0.22
    pts = [(rx * math.cos(math.pi * i / segs), height * math.sin(math.pi * i / segs)) for i in range(segs + 1)]
    for i in range(segs):
        x0, z0 = pts[i]
        x1, z1 = pts[i + 1]
        # Vertical strip down to z = 0
        m.quad((x0, y_back, 0.0), (x1, y_back, 0.0), (x1, y_back, z1), (x0, y_back, z0), steel)
        m.quad((x0, y_back + 0.22, 0.0), (x0, y_back + 0.22, z0), (x1, y_back + 0.22, z1), (x1, y_back + 0.22, 0.0), interior)
    # Rear personnel door + frame
    m.box(0.0, y_back - 0.08, 0.0, 1.4, 0.16, 2.25, rib_mat)

    # Front header apron above door opening (z = 4.35..6.1 m) + overhead door track beam
    y_front = hy - 0.12
    door_h = 4.35
    for i in range(segs):
        x0, z0 = pts[i]
        x1, z1 = pts[i + 1]
        if max(z0, z1) <= door_h:
            continue
        zb0 = max(door_h, min(z0, door_h))
        zb1 = max(door_h, min(z1, door_h))
        if z0 >= door_h and z1 >= door_h:
            m.quad((x0, y_front, door_h), (x0, y_front, z0), (x1, y_front, z1), (x1, y_front, door_h), steel)
            m.quad((x0, y_front - 0.18, door_h), (x1, y_front - 0.18, door_h), (x1, y_front - 0.18, z1), (x0, y_front - 0.18, z0), interior)
    m.box(0.0, y_front + 0.12, door_h - 0.12, 16.4, 0.32, 0.28, rib_mat)

    # Parted corrugated sliding doors (leaving 11.4 m clear centre mouth: x in [-5.7, +5.7])
    for side in (-1.0, 1.0):
        # Outer fixed cheek triangle/quad from x = 5.7..10.3
        x_in = side * 5.7
        x_out = side * 10.2
        m.box(0.5 * (x_in + x_out), y_front + 0.05, 0.0, abs(x_out - x_in), 0.22, 3.25, steel)
        # Sliding leaf slightly proud of cheek
        m.box(side * 6.9, y_front + 0.20, 0.0, 2.5, 0.18, door_h - 0.05, rib_mat)
        # Vertical stiffener stile
        m.box(side * 5.75, y_front + 0.24, 0.0, 0.18, 0.24, door_h, rib_mat)


def build_nissen_hut(m: MeshBuilder) -> None:
    """RAF Standard 16 ft x 36 ft Nissen Hut (4.88 x 11.0 x 2.66 m). Door faces +Y."""
    iron = material("NissenIron", (0.25, 0.27, 0.23), 0.78, 0.24)
    brick = material("NissenBrick", (0.40, 0.24, 0.19), 0.90, 0.0)
    trim = material("NissenTrim", (0.16, 0.15, 0.13), 0.80, 0.18)
    glass = material("NissenGlass", (0.10, 0.14, 0.17), 0.16, 0.20)

    span = 4.88
    length = 11.0
    hy = length * 0.5
    z_plinth = 0.22
    arch_h = 2.44

    # Brick dwarf foundation plinth (-0.90..+0.25 m)
    m.box(0.0, 0.0, -0.90, span + 0.10, length - 0.30, 1.15, brick)

    # Semi-cylindrical corrugated steel barrel
    m.arch_shell(0.0, 0.0, z_plinth, span, length, arch_h, 0.14, 12, iron, inner_mat=trim, smooth=True)

    # 7 raised rib bands at 6 ft (1.83 m) bay intervals
    for k in range(7):
        yk = -hy + 0.15 + k * ((length - 0.30) / 6.0)
        m.arch_shell(0.0, yk, z_plinth, span + 0.10, 0.11, arch_h + 0.05, 0.10, 12, trim, smooth=False)

    # Recessed front & rear brick end walls (set 0.24 m inside the curved shell eaves)
    segs = 12
    rx = span * 0.5 - 0.08
    pts = [(rx * math.cos(math.pi * i / segs), z_plinth + (arch_h - 0.06) * math.sin(math.pi * i / segs)) for i in range(segs + 1)]
    for end_sign in (-1.0, 1.0):
        ye = end_sign * (hy - 0.24)
        for i in range(segs):
            x0, z0 = pts[i]
            x1, z1 = pts[i + 1]
            if end_sign > 0:
                m.quad((x0, ye, 0.0), (x0, ye, z0), (x1, ye, z1), (x1, ye, 0.0), brick)
            else:
                m.quad((x0, ye, 0.0), (x1, ye, 0.0), (x1, ye, z1), (x0, ye, z0), brick)
        # Central timber door + flanking casement windows
        m.box(0.0, ye + end_sign * 0.05, 0.0, 0.96, 0.10, 1.98, trim)
        for sx in (-1.28, 1.28):
            m.box(sx, ye + end_sign * 0.05, 0.85, 0.72, 0.10, 0.86, trim)
            m.box(sx, ye + end_sign * 0.08, 0.92, 0.58, 0.06, 0.72, glass)

    # Two side casement dormer windows on each flank (signature RAF Nissen silhouette)
    for side in (-1.0, 1.0):
        for yw in (-2.4, 2.4):
            m.box(side * 2.28, yw, 0.88, 0.44, 0.96, 0.96, trim)
            m.box(side * 2.49, yw, 0.96, 0.06, 0.78, 0.76, glass)
            m.box(side * 2.22, yw, 1.82, 0.62, 1.08, 0.12, iron)

    # Sheet-iron stove chimney flue + rain cap
    m.cylinder(0.55, -1.6, 2.40, 3.55, 0.10, 0.09, 8, trim)
    m.cylinder(0.55, -1.6, 3.55, 3.70, 0.22, 0.03, 8, trim)


def build_bell_tent(m: MeshBuilder) -> None:
    """British Mk 5 Circular Bell Tent: 4.2 m diameter x 3.1 m tall."""
    canvas = material("BellCanvas", (0.41, 0.39, 0.29), 0.92, 0.0)
    dark = material("BellDark", (0.14, 0.13, 0.10), 0.90, 0.0)

    sides = 12
    r_base = 2.10
    z_wall = 0.55
    z_mid = 1.75
    r_mid = 1.12
    z_peak = 3.05

    # Vertical lower wall (-0.10..0.55 m)
    m.cylinder(0.0, 0.0, -0.10, z_wall, r_base, r_base, sides, canvas, cap_bottom=False, cap_top=False, smooth=True)
    # Lower conical skirt (slight catenary)
    m.cylinder(0.0, 0.0, z_wall, z_mid, r_base, r_mid, sides, canvas, cap_bottom=False, cap_top=False, smooth=True)
    # Upper conical peak
    m.cylinder(0.0, 0.0, z_mid, z_peak, r_mid, 0.09, sides, canvas, cap_bottom=False, cap_top=True, smooth=True)

    # Wooden centre pole finial
    m.cylinder(0.0, 0.0, z_peak - 0.05, z_peak + 0.22, 0.04, 0.03, 6, dark)
    m.cylinder(0.0, 0.0, z_peak + 0.20, z_peak + 0.32, 0.07, 0.02, 6, dark)

    # Dark parted doorway flap triangle on +Y face
    m.quad((-0.44, r_base - 0.02, 0.0), (0.44, r_base - 0.02, 0.0), (0.14, 1.38, 1.50), (-0.14, 1.38, 1.50), dark)

    # 6 guy ropes + pegs
    for i in range(6):
        ang = math.tau * (i + 0.5) / 6.0
        ca, sa = math.cos(ang), math.sin(ang)
        m.beam((r_base * ca, r_base * sa, z_wall), (2.75 * ca, 2.75 * sa, -0.05), 0.015, dark, sides=4)


def build_ridge_tent(m: MeshBuilder) -> None:
    """British 160 lb GS Ridge Tent: 4.3 x 4.3 x 2.35 m."""
    canvas = material("RidgeCanvas", (0.36, 0.36, 0.26), 0.92, 0.0)
    dark = material("RidgeDark", (0.14, 0.13, 0.10), 0.90, 0.0)

    w = 4.30
    l = 4.30
    hw, hl = w * 0.5, l * 0.5
    z_wall = 0.85
    z_ridge = 2.35

    # Side vertical walls (-0.10..0.85 m)
    m.box(0.0, 0.0, -0.10, w, l, z_wall + 0.10, canvas, cap_top=False)
    # Pitched canvas roof (ridge along Y) with slight overhanging eaves
    m.gable_roof(0.0, 0.0, z_wall - 0.06, z_ridge, w + 0.34, l + 0.36, 0.08, canvas, ridge_along_y=True)
    # Front and rear canvas gable triangles
    for sy in (-1.0, 1.0):
        ye = sy * hl
        if sy > 0:
            m.add([(-hw, ye, z_wall), (hw, ye, z_wall), (0.0, ye, z_ridge)], [(0, 2, 1)], canvas)
        else:
            m.add([(-hw, ye, z_wall), (hw, ye, z_wall), (0.0, ye, z_ridge)], [(0, 1, 2)], canvas)

    # Dark entrance opening on +Y gable
    m.quad((-0.62, hl + 0.02, 0.0), (0.62, hl + 0.02, 0.0), (0.48, hl + 0.02, 1.65), (-0.48, hl + 0.02, 1.65), dark)
    # Ridge pole finials + 6 storm guy ropes
    for sy in (-1.0, 1.0):
        m.cylinder(0.0, sy * (hl + 0.08), 0.0, z_ridge + 0.22, 0.04, 0.035, 6, dark)
    for sx in (-1.0, 1.0):
        for yk in (-1.6, 0.0, 1.6):
            m.beam((sx * (hw + 0.14), yk, z_wall), (sx * (hw + 0.95), yk, -0.05), 0.015, dark, sides=4)


def build_control_caravan(m: MeshBuilder) -> None:
    """RAF 2nd TAF Mobile Flying-Control Caravan (5.2 x 2.3 x 3.25 m). Front faces +Y."""
    olive = material("CaravanOlive", (0.25, 0.28, 0.20), 0.82, 0.08)
    white = material("CaravanWhite", (0.76, 0.75, 0.70), 0.80, 0.0)
    black = material("CaravanBlack", (0.11, 0.11, 0.11), 0.84, 0.05)
    glass = material("CaravanGlass", (0.13, 0.19, 0.22), 0.14, 0.18)
    metal = material("CaravanMetal", (0.22, 0.23, 0.21), 0.58, 0.42)

    # Chassis & axles
    m.box(0.0, -0.1, 0.52, 1.85, 4.9, 0.22, black)
    for yw in (-1.45, 1.35):
        m.beam((-1.08, yw, 0.42), (1.08, yw, 0.42), 0.06, metal, sides=6)
        m.wheel(-1.02, yw, 0.42, 0.42, 0.24, black, hub_mat=olive, sides=12)
        m.wheel(1.02, yw, 0.42, 0.42, 0.24, black, hub_mat=olive, sides=12)

    # Towbar A-frame at front (+Y) & corner levelling jacks
    m.beam((-0.55, 2.35, 0.58), (0.0, 3.45, 0.52), 0.045, metal, sides=4)
    m.beam((0.55, 2.35, 0.58), (0.0, 3.45, 0.52), 0.045, metal, sides=4)
    m.cylinder(0.0, 3.35, 0.0, 0.54, 0.04, 0.04, 6, metal)
    for sx in (-0.98, 0.98):
        for sy in (-2.25, 2.05):
            m.cylinder(sx, sy, 0.0, 0.56, 0.045, 0.045, 6, metal)

    # Lower olive-drab van body (z = 0.74..1.72 m)
    m.box(0.0, -0.05, 0.74, 2.26, 4.95, 0.98, olive)

    # Upper black-and-white chequered 2nd TAF recognition band (z = 1.72..2.52 m)
    # Two rows x 6 columns of crisp chequer panels on both flanks + rear
    m.box(0.0, -0.35, 1.72, 2.22, 4.30, 0.80, olive)  # structural core
    col_n = 6
    cell_l = 4.20 / col_n
    for side in (-1.0, 1.0):
        xs = side * 1.13
        for row in range(2):
            zr = 1.72 + row * 0.40
            for col in range(col_n):
                yc = -2.45 + (col + 0.5) * cell_l
                cmat = white if (row + col) % 2 == 0 else black
                m.box(xs, yc, zr, 0.05, cell_l - 0.01, 0.39, cmat)
    # Rear chequered panels
    for row in range(2):
        zr = 1.72 + row * 0.40
        for col in range(4):
            xc = -1.05 + (col + 0.5) * 0.525
            cmat = white if (row + col) % 2 == 0 else black
            m.box(xc, -2.53, zr, 0.51, 0.05, 0.39, cmat)

    # Front raked panoramic Perspex flying-control greenhouse (+Y, z = 1.72..2.86 m)
    m.box(0.0, 1.85, 1.72, 2.20, 1.15, 0.86, glass, top_sx=2.04, top_sy=0.92)
    # Mullions & roof cap
    m.box(0.0, -0.05, 2.52, 2.34, 5.05, 0.14, olive)
    # Raised central observation cupola on roof (z = 2.66..3.18 m)
    m.box(0.0, 1.05, 2.66, 1.56, 1.65, 0.46, glass, top_sx=1.42, top_sy=1.48)
    m.box(0.0, 1.05, 3.12, 1.62, 1.70, 0.10, white)
    # Corner window mullions on cupola
    for sx in (-0.72, 0.72):
        for sy in (0.28, 1.82):
            m.box(sx, sy, 2.66, 0.07, 0.07, 0.46, black)

    # Rear access steps
    for step in range(3):
        m.box(0.0, -2.68 - step * 0.18, 0.22 + (2 - step) * 0.22, 0.86, 0.22, 0.06, metal)
    for sx in (-0.42, 0.42):
        m.beam((sx, -2.55, 0.78), (sx, -3.12, 0.0), 0.03, metal, sides=4)

    # Roof signals mast, anemometer crossbar & Aldis lamp bracket
    m.cylinder(-0.65, -1.2, 2.64, 3.85, 0.03, 0.025, 6, metal)
    m.beam((-0.95, -1.2, 3.65), (-0.35, -1.2, 3.65), 0.02, metal, sides=4)
    m.cylinder(0.65, 1.35, 3.20, 3.45, 0.03, 0.03, 6, metal)
    m.box(0.65, 1.48, 3.40, 0.18, 0.34, 0.18, black)


def build_signals_square(m: MeshBuilder) -> None:
    """Air Ministry 40 ft x 40 ft (12.2 x 12.2 m) Signals Square with Landing T & Dumbbell."""
    ash = material("SignalsAsh", (0.12, 0.12, 0.11), 0.96, 0.0)
    white = material("SignalsWhite", (0.78, 0.77, 0.73), 0.88, 0.0)
    red = material("SignalsRed", (0.56, 0.16, 0.13), 0.86, 0.0)
    yellow = material("SignalsYellow", (0.72, 0.58, 0.18), 0.86, 0.0)

    s = 12.2
    hs = s * 0.5
    # Darkened ash/cinder ground square (-0.15..+0.04 m)
    m.box(0.0, 0.0, -0.15, s, s, 0.19, ash, top_sx=s - 0.16, top_sy=s - 0.16)

    # White 0.36 m perimeter border strips (proud at z = 0.04..0.07 m)
    b = 0.36
    m.box(0.0, hs - b * 0.5 - 0.12, 0.03, s - 0.24, b, 0.045, white)
    m.box(0.0, -(hs - b * 0.5 - 0.12), 0.03, s - 0.24, b, 0.045, white)
    m.box(hs - b * 0.5 - 0.12, 0.0, 0.03, b, s - 0.24 - 2 * b, 0.045, white)
    m.box(-(hs - b * 0.5 - 0.12), 0.0, 0.03, b, s - 0.24 - 2 * b, 0.045, white)

    # Landing "T" pointing North (+Y) in the west-centre area
    tx, ty = -1.6, 0.4
    m.box(tx, ty - 0.2, 0.03, 0.58, 4.1, 0.055, white)
    m.box(tx, ty + 1.85, 0.03, 4.0, 0.58, 0.055, white)

    # White Dumbbell (paved-runway ops) in SE quadrant
    dx, dy = 3.0, -2.0
    m.box(dx, dy, 0.03, 0.38, 2.3, 0.055, white)
    m.cylinder(dx, dy - 1.15, 0.03, 0.085, 0.68, 0.68, 10, white, smooth=False)
    m.cylinder(dx, dy + 1.15, 0.03, 0.085, 0.68, 0.68, 10, white, smooth=False)

    # Red/yellow caution panel in NE quadrant
    px, py = 3.0, 2.6
    m.box(px, py, 0.03, 1.85, 1.85, 0.05, red)
    m.box(px, py, 0.04, 2.15, 0.26, 0.048, yellow, yaw_deg=45.0)
    m.box(px, py, 0.04, 2.15, 0.26, 0.048, yellow, yaw_deg=-45.0)


def build_fuel_bowser(m: MeshBuilder) -> None:
    """RAF Bedford QLC / Albion-type 900-gal Refueller (6.0 x 2.26 x 2.85 m). Faces +Y."""
    drab = material("BowserDrab", (0.26, 0.27, 0.21), 0.78, 0.12)
    tank_mat = material("BowserTank", (0.29, 0.30, 0.24), 0.65, 0.22)
    rubber = material("BowserRubber", (0.10, 0.10, 0.10), 0.88, 0.04)
    glass = material("BowserGlass", (0.12, 0.17, 0.20), 0.15, 0.18)
    red = material("BowserRed", (0.55, 0.15, 0.12), 0.72, 0.10)

    # Chassis rails & bumper
    m.box(0.0, 0.0, 0.62, 1.15, 5.75, 0.24, rubber)
    m.box(0.0, 2.92, 0.68, 2.12, 0.18, 0.24, drab)

    # 4 heavy off-road wheels (r = 0.48 m) + axles
    for yw in (-1.55, 1.75):
        m.beam((-1.05, yw, 0.48), (1.05, yw, 0.48), 0.08, rubber, sides=6)
        m.wheel(-0.96, yw, 0.48, 0.48, 0.30, rubber, hub_mat=drab, sides=12)
        m.wheel(0.96, yw, 0.48, 0.48, 0.30, rubber, hub_mat=drab, sides=12)

    # Forward-control cab (y = 1.25..2.85 m)
    m.box(0.0, 2.05, 0.86, 2.14, 1.60, 0.92, drab)
    m.box(0.0, 1.98, 1.78, 2.04, 1.42, 0.72, drab, top_sx=1.92, top_sy=1.26)
    # Split front windscreen + side cab windows + grille
    m.box(0.0, 2.66, 1.84, 1.76, 0.10, 0.50, glass)
    m.box(0.0, 2.69, 1.84, 0.08, 0.12, 0.52, drab)
    m.box(0.0, 2.86, 1.02, 1.05, 0.08, 0.60, rubber)
    for sx in (-1.03, 1.03):
        m.box(sx, 2.02, 1.86, 0.06, 0.78, 0.48, glass)
        m.box(sx * 0.96, 1.75, 0.96, 0.32, 1.05, 0.12, drab)  # mudguard

    # Elliptical horizontal 900-gal tank (y = -2.25..+1.05 m)
    sides = 12
    cy_t, cz_t = -0.60, 1.74
    rx_t, rz_t = 0.96, 0.66
    y0_t, y1_t = -2.25, 1.05
    r0 = [(rx_t * math.cos(math.tau * i / sides), y0_t, cz_t + rz_t * math.sin(math.tau * i / sides)) for i in range(sides)]
    r1 = [(rx_t * math.cos(math.tau * i / sides), y1_t, cz_t + rz_t * math.sin(math.tau * i / sides)) for i in range(sides)]
    m.prism(r0, r1, tank_mat, cap_bottom=True, cap_top=True, smooth_sides=True)

    # 3 mounting straps & filler hatches + red warning cap
    for ys in (-1.65, -0.60, 0.45):
        m.box(0.0, ys, 0.86, 1.98, 0.14, 0.34, rubber)
    for yh in (-1.25, 0.15):
        m.cylinder(0.0, yh, 2.34, 2.54, 0.24, 0.22, 8, red)
    # Catwalk & side hose stowage tubes
    for sx in (-1.04, 1.04):
        m.box(sx, -0.60, 1.04, 0.22, 3.25, 0.10, drab)
        m.beam((sx * 0.92, -2.2, 1.24), (sx * 0.92, 0.95, 1.24), 0.075, rubber, sides=6)

    # Rear Zwicky pump house locker
    m.box(0.0, -2.62, 0.86, 1.96, 0.72, 1.28, drab)
    m.box(0.62, -2.99, 1.15, 0.28, 0.10, 0.48, red)

    # Twin folded overhead refuelling swing-booms on centre mast
    m.cylinder(0.0, -2.05, 2.30, 2.86, 0.08, 0.07, 8, drab)
    for sx in (-0.34, 0.34):
        m.beam((sx * 0.4, -2.05, 2.78), (sx * 1.4, 0.65, 2.74), 0.045, tank_mat, sides=6)
        m.beam((sx * 1.4, 0.65, 2.74), (sx * 1.1, 0.65, 2.42), 0.035, rubber, sides=6)


def build_service_truck(m: MeshBuilder) -> None:
    """RAF Bedford MW 15-cwt GS Truck (4.4 x 2.0 x 2.30 m). Faces +Y."""
    drab = material("TruckDrab", (0.28, 0.28, 0.21), 0.80, 0.10)
    canvas = material("TruckCanvas", (0.36, 0.34, 0.25), 0.92, 0.0)
    rubber = material("TruckRubber", (0.10, 0.10, 0.10), 0.88, 0.04)
    glass = material("TruckGlass", (0.12, 0.17, 0.20), 0.16, 0.18)

    # Chassis & bumper
    m.box(0.0, 0.0, 0.54, 1.08, 4.20, 0.20, rubber)
    m.box(0.0, 2.15, 0.60, 1.88, 0.14, 0.18, drab)

    # 4 wheels (r = 0.41 m)
    for yw in (-1.22, 1.38):
        m.beam((-0.90, yw, 0.41), (0.90, yw, 0.41), 0.06, rubber, sides=6)
        m.wheel(-0.84, yw, 0.41, 0.41, 0.24, rubber, hub_mat=drab, sides=12)
        m.wheel(0.84, yw, 0.41, 0.41, 0.24, rubber, hub_mat=drab, sides=12)

    # Short bonnet & radiator + headlamps
    m.box(0.0, 1.56, 0.78, 0.96, 1.05, 0.72, drab, top_sx=0.84, top_sy=0.98)
    m.box(0.0, 2.09, 0.84, 0.74, 0.06, 0.56, rubber)
    for sx in (-0.72, 0.72):
        m.box(sx, 1.48, 0.84, 0.44, 0.84, 0.12, drab)  # mudguards
        m.cylinder(sx, 1.98, 0.92, 1.08, 0.09, 0.09, 8, drab)

    # Cab
    m.box(0.0, 0.68, 0.78, 1.78, 0.92, 0.72, drab)
    m.box(0.0, 1.12, 1.50, 1.62, 0.08, 0.48, glass)
    m.box(0.0, 0.66, 1.96, 1.72, 0.96, 0.12, canvas)
    for sx in (-0.82, 0.82):
        m.box(sx, 1.10, 1.48, 0.07, 0.07, 0.50, drab)
        m.box(sx, 0.26, 1.48, 0.07, 0.07, 0.50, drab)

    # Cargo bed + hooped canvas tilt
    m.box(0.0, -0.96, 0.76, 1.94, 2.28, 0.56, drab)
    m.arch_shell(0.0, -0.96, 1.32, 1.92, 2.24, 0.96, 0.10, 8, canvas, inner_mat=rubber, smooth=True)
    # Front tilt bulkhead
    m.box(0.0, 0.12, 1.32, 1.76, 0.08, 0.82, canvas)
    # Dark open rear interior
    m.box(0.0, -1.98, 1.32, 1.52, 0.10, 0.78, rubber)


def build_tractor(m: MeshBuilder) -> None:
    """David Brown VIG1 RAF Airfield Towing Tractor (3.77 x 1.80 x 1.73 m). Faces +Y."""
    drab = material("TractorDrab", (0.26, 0.28, 0.22), 0.76, 0.16)
    rubber = material("TractorRubber", (0.10, 0.10, 0.10), 0.88, 0.04)
    iron = material("TractorIron", (0.22, 0.20, 0.18), 0.60, 0.45)

    # Heavy chassis & cast-iron front ballast bumper
    m.box(0.0, 0.0, 0.48, 0.84, 3.35, 0.34, iron)
    m.box(0.0, 1.76, 0.44, 1.62, 0.26, 0.52, drab)

    # Oversized rear tractor tyres (r = 0.56 m) & smaller front tyres (r = 0.34 m)
    m.beam((-0.86, -0.95, 0.56), (0.86, -0.95, 0.56), 0.09, iron, sides=6)
    m.wheel(-0.74, -0.95, 0.56, 0.56, 0.34, rubber, hub_mat=drab, sides=12)
    m.wheel(0.74, -0.95, 0.56, 0.56, 0.34, rubber, hub_mat=drab, sides=12)

    m.beam((-0.78, 1.12, 0.34), (0.78, 1.12, 0.34), 0.06, iron, sides=6)
    m.wheel(-0.70, 1.12, 0.34, 0.34, 0.20, rubber, hub_mat=drab, sides=10)
    m.wheel(0.70, 1.12, 0.34, 0.34, 0.20, rubber, hub_mat=drab, sides=10)

    # Tapered engine hood & radiator
    m.box(0.0, 0.48, 0.80, 0.88, 1.85, 0.68, drab, top_sx=0.72, top_sy=1.74)
    m.box(0.0, 1.42, 0.84, 0.66, 0.08, 0.56, rubber)

    # Rear mudguards + driver seat + steering column + vertical exhaust + rear hitch
    for sx in (-0.74, 0.74):
        m.box(sx, -0.95, 1.14, 0.38, 1.15, 0.10, drab)
        m.box(sx, -1.52, 0.62, 0.38, 0.10, 0.56, drab)
    m.box(0.0, -1.05, 0.96, 0.56, 0.48, 0.14, rubber)
    m.box(0.0, -1.28, 1.08, 0.56, 0.10, 0.36, rubber)
    m.beam((0.0, -0.45, 1.06), (0.0, -0.82, 1.56), 0.03, iron, sides=6)
    m.cylinder(0.0, -0.84, 1.54, 1.62, 0.20, 0.20, 10, rubber)
    m.cylinder(0.32, 0.85, 1.42, 1.82, 0.045, 0.04, 6, iron)
    m.box(0.0, -1.78, 0.44, 0.42, 0.36, 0.16, iron)


def _add_battered_sandbag_wall(
    m: MeshBuilder,
    p0: tuple[float, float],
    p1: tuple[float, float],
    out_n: tuple[float, float],
    mat,
    *,
    courses: int = 9,
    course_h: float = 0.28,
    batter: float = 0.24,
    u_start: float = 0.0,
    cap_depth: float = 0.42,
    taper_end0: float = 0.0,
    taper_end1: float = 0.0,
) -> float:
    """Coursed, battered sandbag retaining wall with pillowed horizontal rows & metric UVs.

    `out_n` points INTO the earth bank (away from the aircraft bay); the visible sandbag
    face looks along `-out_n` and leans back along `+out_n` at slope `batter` (~13.5 deg).
    """
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    seg_len = math.hypot(dx, dy)
    if seg_len < 1e-4:
        return u_start
    tx, ty = dx / seg_len, dy / seg_len
    nx, ny = out_n

    def wall_pt(s_end: int, z: float, bulge_in: float) -> tuple[float, float, float]:
        shift = batter * max(0.0, z) - bulge_in
        end_taper = (taper_end0 if s_end == 0 else taper_end1) * max(0.0, z)
        bx, by = p0 if s_end == 0 else p1
        s_sign = 1.0 if s_end == 0 else -1.0
        return (
            bx + nx * shift + tx * (s_sign * end_taper),
            by + ny * shift + ty * (s_sign * end_taper),
            z,
        )

    for c in range(courses):
        z0 = -0.06 if c == 0 else c * course_h
        zm = c * course_h + course_h * 0.52
        z1 = (c + 1) * course_h
        b0 = -0.014 if c > 0 else 0.0
        bm = 0.032
        b1 = -0.014

        a0 = wall_pt(0, z0, b0)
        a1 = wall_pt(1, z0, b0)
        m0 = wall_pt(0, zm, bm)
        m1 = wall_pt(1, zm, bm)
        t0 = wall_pt(0, z1, b1)
        t1 = wall_pt(1, z1, b1)

        u0 = u_start
        u1 = u_start + seg_len
        vx, vy = a1[0] - a0[0], a1[1] - a0[1]
        flip = (vy * (-nx) + (-vx) * (-ny)) < 0.0
        if not flip:
            m.quad(a0, a1, m1, m0, mat, smooth=True, uv=[(u0, z0), (u1, z0), (u1, zm), (u0, zm)])
            m.quad(m0, m1, t1, t0, mat, smooth=True, uv=[(u0, zm), (u1, zm), (u1, z1), (u0, z1)])
        else:
            m.quad(a1, a0, m0, m1, mat, smooth=True, uv=[(u1, z0), (u0, z0), (u0, zm), (u1, zm)])
            m.quad(m1, m0, t0, t1, mat, smooth=True, uv=[(u1, zm), (u0, zm), (u0, z1), (u1, z1)])

    # Rounded header course of laid sandbags capping the top inner lip before the sod parapet.
    z_top = courses * course_h
    z_cap = z_top + 0.14
    c0 = wall_pt(0, z_top, -0.010)
    c1 = wall_pt(1, z_top, -0.010)
    h0 = (c0[0] + nx * 0.14, c0[1] + ny * 0.14, z_cap)
    h1 = (c1[0] + nx * 0.14, c1[1] + ny * 0.14, z_cap)
    r0 = (c0[0] + nx * cap_depth, c0[1] + ny * cap_depth, z_cap - 0.02)
    r1 = (c1[0] + nx * cap_depth, c1[1] + ny * cap_depth, z_cap - 0.02)
    vx, vy = c1[0] - c0[0], c1[1] - c0[1]
    flip = (vy * (-nx) + (-vx) * (-ny)) < 0.0
    u0, u1 = u_start, u_start + seg_len
    if not flip:
        m.quad(c0, c1, h1, h0, mat, smooth=True, uv=[(u0, z_top), (u1, z_top), (u1, z_cap), (u0, z_cap)])
        m.quad(h0, h1, r1, r0, mat, smooth=True, uv=[(u0, z_cap), (u1, z_cap), (u1, z_cap + cap_depth), (u0, z_cap + cap_depth)])
    else:
        m.quad(c1, c0, h0, h1, mat, smooth=True, uv=[(u1, z_top), (u0, z_top), (u0, z_cap), (u1, z_cap)])
        m.quad(h1, h0, r0, r1, mat, smooth=True, uv=[(u1, z_cap), (u0, z_cap), (u0, z_cap + cap_depth), (u1, z_cap + cap_depth)])

    return u_start + seg_len


def _add_blast_pen_body(m: MeshBuilder, earth, sod, sandbag, timber) -> None:
    """Shared U-shaped fighter blast pen (21.4 x 18.6 x 2.75 m, open +Y).

    Features 13.5-degree battered 9-course hessian sandbag inner revetment & entrance
    return walls, cut-turf sod parapet crown, smoothly profiled outer earth berm, and
    inclined timber retaining stakes.
    """
    courses = 9
    course_h = 0.28  # 2.52 m inner sandbag face + 0.14 m header row = 2.66 m
    batter = 0.24
    bx = 7.65        # clear bay half-width at floor (15.3 m wide for 11.23 m Spitfire span)
    by_back = -6.30  # rear wall floor toe
    by_front = 7.75  # entrance wing nose floor toe

    # 1. Battered, 9-course pillowed sandbag inner revetment (left, back, right) + wrapped entrance noses
    # At both entrance corners (x=+-bx, y=by_front), the inner wall batters in X by +-batter*z while
    # the return wall batters in Y by -batter*z; matching end tapers seal both front corners watertight!
    u = 0.0
    u = _add_battered_sandbag_wall(
        m, (-bx, by_front), (-bx, by_back), (-1.0, 0.0), sandbag,
        courses=courses, course_h=course_h, batter=batter, u_start=u,
        taper_end0=batter, taper_end1=-batter,
    )
    u = _add_battered_sandbag_wall(
        m, (-bx, by_back), (bx, by_back), (0.0, -1.0), sandbag,
        courses=courses, course_h=course_h, batter=batter, u_start=u,
        taper_end0=-batter, taper_end1=-batter,
    )
    u = _add_battered_sandbag_wall(
        m, (bx, by_back), (bx, by_front), (1.0, 0.0), sandbag,
        courses=courses, course_h=course_h, batter=batter, u_start=u,
        taper_end0=-batter, taper_end1=batter,
    )
    # Entrance wing return walls (battered sandbag ends facing +Y at both wings)
    for sx in (-1.0, 1.0):
        p_in = (sx * bx, by_front)
        p_out = (sx * (bx + 1.55), by_front)
        if sx < 0:
            _add_battered_sandbag_wall(
                m, p_out, p_in, (0.0, -1.0), sandbag,
                courses=courses, course_h=course_h, batter=batter, u_start=u,
                cap_depth=0.34, taper_end0=0.14, taper_end1=batter,
            )
        else:
            _add_battered_sandbag_wall(
                m, p_in, p_out, (0.0, -1.0), sandbag,
                courses=courses, course_h=course_h, batter=batter, u_start=u,
                cap_depth=0.34, taper_end0=batter, taper_end1=0.14,
            )

    # 2. Smoothly profiled outer earth embankment + cut-turf sod parapet crown around the U-pen
    profile = [
        (0.98, 2.63),
        (1.55, 2.74),
        (2.12, 2.18),
        (2.62, 1.12),
        (3.08, -0.35),
    ]
    strip_mats = [sod, sod, earth, earth]

    spine: list[tuple[float, float, float, float]] = []
    wing_ys = [by_front - 0.55, 4.2, 0.6, -3.0, by_back]
    for wy in wing_ys[:-1]:
        spine.append((-bx, wy, -1.0, 0.0))
    spine.append((-bx, by_back, -1.0, -1.0))
    for wx in (-4.0, 0.0, 4.0):
        spine.append((wx, by_back, 0.0, -1.0))
    spine.append((bx, by_back, 1.0, -1.0))
    for wy in reversed(wing_ys[:-1]):
        spine.append((bx, wy, 1.0, 0.0))

    rings: list[list[tuple[float, float, float]]] = []
    u_along: list[float] = [0.0]
    for idx, (cx, cy, ox, oy) in enumerate(spine):
        if idx > 0:
            px, py = spine[idx - 1][0], spine[idx - 1][1]
            u_along.append(u_along[-1] + math.hypot(cx - px, cy - py))
        end_fade = 0.0 if (idx == 0 or idx == len(spine) - 1) else 1.0
        undul = 0.045 * math.sin(u_along[-1] * 0.55) * end_fade
        ring = []
        for s_i, (d_out, z_val) in enumerate(profile):
            dz = undul if s_i in (1, 2) else 0.0
            ring.append((cx + ox * d_out, cy + oy * d_out, z_val + dz))
        rings.append(ring)

    v_prof = [0.0]
    for k in range(len(profile) - 1):
        dd = profile[k + 1][0] - profile[k][0]
        dz = profile[k + 1][1] - profile[k][1]
        v_prof.append(v_prof[-1] + math.hypot(dd, dz))

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        ua0, ua1 = u_along[i], u_along[i + 1]
        for k in range(len(profile) - 1):
            vp0, vp1 = v_prof[k], v_prof[k + 1]
            m.quad(
                r0[k], r0[k + 1], r1[k + 1], r1[k],
                strip_mats[k], smooth=True,
                uv=[(ua0, vp0), (ua0, vp1), (ua1, vp1), (ua1, vp0)],
            )

    # Sloped earthen end-cheeks sealing the outer flanks of the two entrance wing noses cleanly
    for is_left, r_end, sx in ((True, rings[0], -1.0), (False, rings[-1], 1.0)):
        nose_top = (sx * (bx + 1.15), by_front - 0.60, 2.63)
        nose_mid = (sx * (bx + 1.55), by_front, 1.12)
        nose_bot = (sx * (bx + 1.55), by_front + 0.15, -0.35)
        toe_front = (sx * (bx + 2.85), by_front + 0.55, -0.35)
        if is_left:
            m.quad(r_end[0], nose_top, r_end[2], r_end[1], sod, smooth=True, uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
            m.quad(nose_top, nose_mid, r_end[3], r_end[2], earth, smooth=True, uv=[(0, 1), (1, 1), (1, 2.2), (0, 2.2)])
            m.quad(nose_mid, nose_bot, toe_front, r_end[4], earth, smooth=True, uv=[(0, 2.2), (1, 2.2), (1.4, 3.6), (0, 3.6)])
            m.add([nose_mid, r_end[4], r_end[3]], [(0, 1, 2)], earth, smooth=True, uvs=[[(0, 2.2), (1, 3.6), (1, 2.2)]])
        else:
            m.quad(r_end[1], r_end[2], nose_top, r_end[0], sod, smooth=True, uv=[(0, 1), (1, 1), (1, 0), (0, 0)])
            m.quad(r_end[2], r_end[3], nose_mid, nose_top, earth, smooth=True, uv=[(0, 2.2), (1, 2.2), (1, 1), (0, 1)])
            m.quad(r_end[4], toe_front, nose_bot, nose_mid, earth, smooth=True, uv=[(0, 3.6), (1.4, 3.6), (1, 2.2), (0, 2.2)])
            m.add([r_end[3], r_end[4], nose_mid], [(0, 1, 2)], earth, smooth=True, uvs=[[(1, 2.2), (1, 3.6), (0, 2.2)]])

    # 3. Inclined timber revetment stakes leaning parallel to the 13.5-deg sandbag batter
    z_s0, z_s1 = -0.10, 2.66
    for xp in (-5.6, -2.0, 2.0, 5.6):
        m.beam(
            (xp, by_back + 0.11, z_s0),
            (xp, by_back - batter * z_s1 + 0.11, z_s1),
            0.070, timber, sides=4, cap_ends=False,
        )
    for sx in (-1.0, 1.0):
        for yp in (-4.4, -1.0, 2.4, 5.8):
            m.beam(
                (sx * (bx - 0.11), yp, z_s0),
                (sx * (bx + batter * z_s1 - 0.11), yp, z_s1),
                0.070, timber, sides=4, cap_ends=False,
            )

    # Small recessed crew splinter shelter timber frame in rear-west bank
    m.box(-4.0, -7.25, 0.0, 2.3, 1.2, 1.95, timber, cap_bottom=False)


def build_blast_pen(m: MeshBuilder) -> None:
    """Sandbagged U-shaped Fighter Dispersal Blast Pen (21.4 x 18.6 x 2.75 m)."""
    earth = material("PenEarth", (0.38, 0.34, 0.24), 0.95, 0.0)
    sod = material("PenSod", (0.34, 0.40, 0.23), 0.95, 0.0)
    sandbag = material("PenSandbag", (0.60, 0.54, 0.42), 0.93, 0.0)
    timber = material("PenTimber", (0.34, 0.27, 0.19), 0.88, 0.0)
    _add_blast_pen_body(m, earth, sod, sandbag, timber)


def build_blast_pen_camo(m: MeshBuilder) -> None:
    """Sandbagged Blast Pen with Overhead Alpha-Scissor Camouflage Netting (4.1-5.2 m)."""
    earth = material("PenEarth", (0.38, 0.34, 0.24), 0.95, 0.0)
    sod = material("PenSod", (0.34, 0.40, 0.23), 0.95, 0.0)
    sandbag = material("PenSandbag", (0.60, 0.54, 0.42), 0.93, 0.0)
    timber = material("PenTimber", (0.34, 0.27, 0.19), 0.88, 0.0)
    # Fallback PBR colour used only when not overridden by airfield_camo_net.gdshader.
    netting = material("CamoNetting", (0.25, 0.28, 0.17), 0.94, 0.0, double_sided=True)
    rope = material("PenRope", (0.48, 0.41, 0.29), 0.92, 0.0)

    _add_blast_pen_body(m, earth, sod, sandbag, timber)

    # 7 stout timber net-support poles with spreader crosses rising cleanly from the sod parapet crest
    poles = [
        (-8.95, -7.50, 4.92), (0.0, -7.60, 5.18), (8.95, -7.50, 4.92),
        (-8.95, -1.60, 4.86), (8.95, -1.60, 4.86),
        (-8.95,  3.30, 4.76), (8.95,  3.30, 4.76),
    ]
    for px, py, pz in poles:
        m.cylinder(px, py, 2.35, pz, 0.11, 0.085, 6, timber)
        m.box(px, py, pz - 0.07, 0.96, 0.13, 0.09, timber)
        m.box(px, py, pz - 0.07, 0.13, 0.96, 0.09, timber)

    # Diagonal rope guy-lines anchoring the outer poles to stakes on the outer earth berm
    guy_lines = [
        ((-8.95, -7.50, 4.82), (-10.65, -9.15, 0.15)),
        (( 8.95, -7.50, 4.82), ( 10.65, -9.15, 0.15)),
        ((-8.95, -1.60, 4.76), (-10.68, -1.60, 0.15)),
        (( 8.95, -1.60, 4.76), ( 10.68, -1.60, 0.15)),
        ((-8.95,  3.30, 4.66), (-10.65,  4.50, 0.15)),
        (( 8.95,  3.30, 4.66), ( 10.65,  4.50, 0.15)),
    ]
    for a, b in guy_lines:
        m.beam(a, b, 0.016, rope, sides=4, cap_ends=False)

    # High-resolution catenary-draped overhead camouflage net (16 x 10 grid, continuous metric UVs)
    nx, ny = 16, 10
    x_min, x_max = -9.05, 9.05
    y_min, y_max = -7.65, 3.35

    def net_point(u_frac: float, v_frac: float) -> tuple[float, float, float, float, float]:
        x = x_min + (x_max - x_min) * u_frac
        ax_norm = min(1.0, abs(x) / 8.95)
        bay_x = math.sin(math.pi * ax_norm)
        scallop_y = (0.58 * bay_x + 0.22 * (1.0 - ax_norm * ax_norm)) * (v_frac ** 2.2)
        y = y_min + (y_max - y_min) * v_frac - scallop_y

        z = 4.92 - 0.18 * v_frac + 0.18 * (1.0 - ax_norm) * (1.0 - 0.45 * v_frac)
        z -= 0.50 * (bay_x ** 1.25)

        if y < -1.60:
            t_lon = max(0.0, min(1.0, (y - (-7.50)) / 5.90))
        else:
            t_lon = max(0.0, min(1.0, (y - (-1.60)) / 4.90))
        z -= 0.22 * math.sin(math.pi * t_lon) * (0.45 + 0.55 * bay_x)

        for px, py, pz in poles:
            d2 = (x - px) ** 2 + (y - py) ** 2
            peak = math.exp(-d2 / 2.2)
            z += (pz - z) * 0.72 * peak

        z += 0.045 * math.sin(x * 0.95 + y * 0.40) * math.cos(y * 0.85 - x * 0.30)
        u_m = x
        v_m = y_min + (y_max - y_min) * v_frac
        return (x, y, z, u_m, v_m)

    grid = [
        [net_point(i / nx, j / ny) for j in range(ny + 1)]
        for i in range(nx + 1)
    ]

    # Follow the scalloped front hem and centre ridge with lean support cables
    for i in range(0, nx, 2):
        m.beam(grid[i][ny][:3], grid[i + 2][ny][:3], 0.016, rope, sides=4, cap_ends=False)
    for j in range(0, ny, 2):
        m.beam(grid[nx // 2][j][:3], grid[nx // 2][j + 2][:3], 0.016, rope, sides=4, cap_ends=False)
    for i in range(nx):
        for j in range(ny):
            p00 = grid[i][j]
            p10 = grid[i + 1][j]
            p11 = grid[i + 1][j + 1]
            p01 = grid[i][j + 1]
            m.quad(
                p00[:3], p10[:3], p11[:3], p01[:3],
                netting,
                smooth=True,
                uv=[(p00[3], p00[4]), (p10[3], p10[4]), (p11[3], p11[4]), (p01[3], p01[4])],
            )

    # 3-tier sagging side & rear netting skirts curving gracefully onto the sod parapet crest
    skirt_tiers = 3
    for side_sign, i_edge in ((-1.0, 0), (1.0, nx)):
        for j in range(ny - 1):
            top0 = grid[i_edge][j]
            top1 = grid[i_edge][j + 1]
            bot0_xyz = (side_sign * 9.45, top0[1], 2.70)
            bot1_xyz = (side_sign * 9.45, top1[1], 2.70)
            drop0 = math.dist(top0[:3], bot0_xyz)
            drop1 = math.dist(top1[:3], bot1_xyz)

            def skirt_pt(top, bot_xyz, drop_len, t_frac):
                bow = -0.18 * side_sign * math.sin(math.pi * t_frac)
                sx = top[0] + (bot_xyz[0] - top[0]) * t_frac + bow
                sy = top[1] + (bot_xyz[1] - top[1]) * t_frac
                sz = top[2] + (bot_xyz[2] - top[2]) * t_frac - 0.06 * math.sin(math.pi * t_frac)
                su = top[3] + side_sign * drop_len * t_frac
                sv = top[4]
                return (sx, sy, sz, su, sv)

            for k in range(skirt_tiers):
                t0 = k / skirt_tiers
                t1 = (k + 1) / skirt_tiers
                a0 = skirt_pt(top0, bot0_xyz, drop0, t0)
                a1 = skirt_pt(top1, bot1_xyz, drop1, t0)
                b1 = skirt_pt(top1, bot1_xyz, drop1, t1)
                b0 = skirt_pt(top0, bot0_xyz, drop0, t1)
                if side_sign < 0:
                    m.quad(
                        a0[:3], a1[:3], b1[:3], b0[:3],
                        netting, smooth=True,
                        uv=[(a0[3], a0[4]), (a1[3], a1[4]), (b1[3], b1[4]), (b0[3], b0[4])],
                    )
                else:
                    m.quad(
                        a1[:3], a0[:3], b0[:3], b1[:3],
                        netting, smooth=True,
                        uv=[(a1[3], a1[4]), (a0[3], a0[4]), (b0[3], b0[4]), (b1[3], b1[4])],
                    )

    for i in range(nx):
        top0 = grid[i][0]
        top1 = grid[i + 1][0]
        bot0_xyz = (top0[0], -8.10, 2.70)
        bot1_xyz = (top1[0], -8.10, 2.70)
        drop0 = math.dist(top0[:3], bot0_xyz)
        drop1 = math.dist(top1[:3], bot1_xyz)

        def rear_pt(top, bot_xyz, drop_len, t_frac):
            bow_y = 0.24 * math.sin(math.pi * t_frac)
            sx = top[0] + (bot_xyz[0] - top[0]) * t_frac
            sy = top[1] + (bot_xyz[1] - top[1]) * t_frac + bow_y
            sz = top[2] + (bot_xyz[2] - top[2]) * t_frac - 0.08 * math.sin(math.pi * t_frac)
            su = top[3]
            sv = top[4] - drop_len * t_frac
            return (sx, sy, sz, su, sv)

        for k in range(skirt_tiers):
            t0 = k / skirt_tiers
            t1 = (k + 1) / skirt_tiers
            a0 = rear_pt(top0, bot0_xyz, drop0, t0)
            a1 = rear_pt(top1, bot1_xyz, drop1, t0)
            b1 = rear_pt(top1, bot1_xyz, drop1, t1)
            b0 = rear_pt(top0, bot0_xyz, drop0, t1)
            m.quad(
                a1[:3], a0[:3], b0[:3], b1[:3],
                netting, smooth=True,
                uv=[(a1[3], a1[4]), (a0[3], a0[4]), (b0[3], b0[4]), (b1[3], b1[4])],
            )


def build_windsock(m: MeshBuilder) -> None:
    """1944 RAF Airfield Windsock: 6.8 m mast with guy wires & 2.6 m striped sock."""
    mast = material("WindsockMast", (0.62, 0.61, 0.57), 0.72, 0.20)
    steel = material("WindsockSteel", (0.20, 0.21, 0.20), 0.55, 0.50)
    orange = material("WindsockOrange", (0.76, 0.30, 0.12), 0.88, 0.0, double_sided=True)
    cream = material("WindsockCream", (0.75, 0.73, 0.67), 0.88, 0.0, double_sided=True)

    # Concrete footing plinth (-0.60..+0.25 m)
    m.box(0.0, 0.0, -0.60, 0.68, 0.68, 0.85, mast, top_sx=0.52, top_sy=0.52)
    # Tapered painted steel mast
    m.cylinder(0.0, 0.0, 0.22, 6.80, 0.085, 0.045, 8, mast)
    # 3 steel guy wires from z = 4.6 m to ground stakes at r = 2.2 m
    for k in range(3):
        ang = math.tau * k / 3.0 + 0.4
        gx, gy = 2.2 * math.cos(ang), 2.2 * math.sin(ang)
        m.beam((0.0, 0.0, 4.60), (gx, gy, -0.10), 0.014, steel, sides=4)

    # Swivel bracket & mouth hoop at z = 6.55 m extending toward +X
    m.beam((0.0, 0.0, 6.55), (0.36, 0.0, 6.55), 0.025, steel, sides=6)
    # 5-segment gently drooping tapered fabric cone (attached cleanly to hoop at x = 0.36)
    segs = [
        (0.36, 6.55, 0.40),
        (0.88, 6.46, 0.35),
        (1.40, 6.32, 0.29),
        (1.92, 6.13, 0.23),
        (2.44, 5.90, 0.18),
        (2.92, 5.64, 0.14),
    ]
    sides = 10
    for s in range(len(segs) - 1):
        x0, z0, r0 = segs[s]
        x1, z1, r1 = segs[s + 1]
        ring0 = [(x0, r0 * math.cos(math.tau * i / sides), z0 + r0 * math.sin(math.tau * i / sides)) for i in range(sides)]
        ring1 = [(x1, r1 * math.cos(math.tau * i / sides), z1 + r1 * math.sin(math.tau * i / sides)) for i in range(sides)]
        smat = orange if s % 2 == 0 else cream
        m.prism(ring0, ring1, smat, cap_bottom=False, cap_top=False, smooth_sides=True)


def build_dispersal_hut(m: MeshBuilder) -> None:
    """RAF Flight Dispersal / Pilots' Readiness Hut (7.6 x 4.6 x 3.25 m). Door faces +Y."""
    timber = material("HutTimber", (0.24, 0.26, 0.21), 0.86, 0.0)
    roof = material("HutFelt", (0.16, 0.16, 0.15), 0.90, 0.0)
    brick = material("HutBrick", (0.41, 0.24, 0.19), 0.90, 0.0)
    glass = material("HutGlass", (0.11, 0.15, 0.18), 0.16, 0.18)

    w, l = 7.6, 4.6
    hw, hl = w * 0.5, l * 0.5
    z_eave = 2.28
    z_ridge = 3.28

    # Brick foundation plinth (-0.85..+0.18 m)
    m.box(0.0, 0.0, -0.85, w + 0.12, l + 0.12, 1.03, brick)
    # Main timber cabin walls
    m.box(0.0, 0.0, 0.16, w, l, z_eave - 0.16, timber)
    # Gable triangles (ridge along X)
    for sx in (-1.0, 1.0):
        xe = sx * hw
        if sx > 0:
            m.add([(xe, -hl, z_eave), (xe, hl, z_eave), (xe, 0.0, z_ridge)], [(0, 1, 2)], timber)
        else:
            m.add([(xe, -hl, z_eave), (xe, hl, z_eave), (xe, 0.0, z_ridge)], [(0, 2, 1)], timber)
    # Overhanging bitumen-felt gable roof
    m.gable_roof(0.0, 0.0, z_eave - 0.08, z_ridge, w + 0.52, l + 0.56, 0.12, roof, ridge_along_y=False)

    # Entrance porch hood & wooden door on +Y
    m.box(0.0, hl + 0.04, 0.16, 1.04, 0.10, 1.98, roof)
    m.box(0.0, hl + 0.42, 2.08, 1.56, 0.88, 0.12, roof)
    for sx in (-0.66, 0.66):
        m.box(sx, hl + 0.78, 0.0, 0.10, 0.10, 2.10, timber)
    m.box(0.0, hl + 0.36, 0.0, 1.38, 0.72, 0.16, brick)

    # Windows on front (+Y) and rear (-Y) walls
    for sy in (-1.0, 1.0):
        for xw in (-2.25, 2.25):
            m.box(xw, sy * (hl + 0.04), 0.96, 1.18, 0.09, 0.92, roof)
            m.box(xw, sy * (hl + 0.07), 1.04, 1.00, 0.06, 0.76, glass)

    # Exterior brick chimney stack on west (-X) gable
    m.box(-hw - 0.26, 0.0, -0.85, 0.58, 0.86, 4.75, brick)
    m.cylinder(-hw - 0.26, 0.0, 3.88, 4.18, 0.14, 0.11, 8, brick)

    # Outside pilots' bench & chalkboard readiness board beside door
    m.box(2.15, hl + 0.45, 0.42, 1.65, 0.36, 0.08, timber)
    for sx in (1.45, 2.85):
        m.box(sx, hl + 0.45, 0.0, 0.10, 0.32, 0.42, timber)


def build_supply_stack(m: MeshBuilder) -> None:
    """Aviation Spirit 44-gal Drum & 20 mm Ammo Crate Stack (4.2 x 3.0 x 1.55 m)."""
    drum_olive = material("DrumOlive", (0.24, 0.27, 0.20), 0.68, 0.26)
    drum_red = material("DrumRed", (0.48, 0.19, 0.15), 0.70, 0.22)
    crate = material("AmmoCrate", (0.46, 0.37, 0.24), 0.88, 0.0)
    tarp = material("SupplyTarp", (0.35, 0.35, 0.25), 0.92, 0.0)

    # Standing 44-gal steel drums (r = 0.29 m, h = 0.88 m)
    standing = [
        (-1.45, -0.65, drum_olive),
        (-0.82, -0.72, drum_red),
        (-1.12, -0.08, drum_olive),
        (-1.62, 0.42, drum_red),
        (-0.98, 0.58, drum_olive),
        (-0.36, -0.18, drum_olive),
    ]
    for dx, dy, dmat in standing:
        m.cylinder(dx, dy, 0.0, 0.88, 0.29, 0.29, 10, dmat)
        # Rolled chime ribs
        m.cylinder(dx, dy, 0.26, 0.31, 0.305, 0.305, 10, dmat, cap_bottom=False, cap_top=False)
        m.cylinder(dx, dy, 0.57, 0.62, 0.305, 0.305, 10, dmat, cap_bottom=False, cap_top=False)

    # Horizontal drum rack (2 bottom + 1 top drum)
    m.box(-0.95, 1.15, 0.0, 1.45, 0.72, 0.14, crate)
    for dx, dz, dmat in ((-1.32, 0.43, drum_olive), (-0.62, 0.43, drum_red), (-0.97, 0.94, drum_olive)):
        m.beam((dx, 0.72, dz), (dx, 1.58, dz), 0.29, dmat, sides=10, smooth=True)

    # Timber duckboard pallet + stacked 20 mm Hispano & .303 ammo crates
    m.box(0.95, 0.0, 0.0, 1.95, 2.25, 0.12, crate)
    m.box(0.65, -0.45, 0.12, 0.95, 0.62, 0.44, crate, yaw_deg=4.0)
    m.box(1.42, -0.35, 0.12, 0.72, 0.85, 0.46, crate, yaw_deg=-6.0)
    m.box(0.82, 0.48, 0.12, 1.12, 0.68, 0.48, crate, yaw_deg=2.0)
    m.box(1.48, 0.62, 0.12, 0.64, 0.64, 0.44, crate, yaw_deg=8.0)
    # Second tier crates
    m.box(0.78, -0.15, 0.56, 0.88, 0.62, 0.42, crate, yaw_deg=-5.0)
    m.box(1.36, 0.22, 0.58, 0.74, 0.66, 0.40, crate, yaw_deg=3.0)
    # Folded khaki tarpaulin draped over part of crate stack
    m.box(1.06, 0.04, 0.96, 1.52, 1.18, 0.14, tarp, top_sx=1.28, top_sy=0.96, yaw_deg=3.0)


MODELS = [
    ("raf-blister-hangar.glb", build_blister_hangar),
    ("raf-nissen-hut.glb", build_nissen_hut),
    ("raf-bell-tent.glb", build_bell_tent),
    ("raf-ridge-tent.glb", build_ridge_tent),
    ("raf-control-caravan.glb", build_control_caravan),
    ("raf-signals-square.glb", build_signals_square),
    ("raf-fuel-bowser.glb", build_fuel_bowser),
    ("raf-service-truck.glb", build_service_truck),
    ("raf-tractor.glb", build_tractor),
    ("raf-blast-pen.glb", build_blast_pen),
    ("raf-blast-pen-camo.glb", build_blast_pen_camo),
    ("raf-windsock.glb", build_windsock),
    ("raf-dispersal-hut.glb", build_dispersal_hut),
    ("raf-supply-stack.glb", build_supply_stack),
]


def main() -> None:
    print(f"Building {len(MODELS)} Normandy ALG GLB assets into {OUT_DIR}:")
    total_tris = 0
    total_bytes = 0
    for filename, fn in MODELS:
        tris, _mats, nbytes = export_model(OUT_DIR / filename, fn)
        total_tris += tris
        total_bytes += nbytes
    print(f"Total unique ALG kit: {total_tris} tris, {total_bytes / 1024:.1f} KiB across {len(MODELS)} GLBs")


if __name__ == "__main__":
    main()
