"""Generate original low-poly 1944 RAF Class-A Bomber Base & generic Luftwaffe GLBs.

Protected project-original asset generator (ADR-0015).
Strict repo rule: zero swastikas, flags, or regime insignia on any Luftwaffe structure.
Run from repository root:
  blender -b --threads 4 --python-exit-code 1 --python tools/blender/airfields/build_base_assets.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from airfield_mesh import MeshBuilder, export_model, material  # noqa: E402

OUT_DIR = ROOT / "game" / "assets" / "airfields" / "models"


def build_t2_hangar(m: MeshBuilder) -> None:
    """RAF Type T2 Transportable Hangar (Long): 34.6 m span x 73.2 m length x 11.2 m ridge.
    Gable sliding doors on +Y and -Y ends (clear span 34.6 m along X, length 73.2 m along Y)."""
    cladding = material("T2Cladding", (0.24, 0.26, 0.23), 0.78, 0.24)
    steel = material("T2Steel", (0.17, 0.18, 0.17), 0.70, 0.34)
    brick = material("T2Brick", (0.40, 0.24, 0.19), 0.90, 0.0)
    interior = material("T2Interior", (0.075, 0.08, 0.075), 0.95, 0.05)
    glass = material("T2Glass", (0.12, 0.16, 0.19), 0.18, 0.18)

    span = 34.6
    length = 73.2
    hx, hy = span * 0.5, length * 0.5
    z_eave = 8.4
    z_ridge = 11.2
    z_foot = -1.4

    # Below-grade concrete/dark interior floor slab
    m.box(0.0, 0.0, z_foot, span + 0.4, length + 0.4, -z_foot + 0.08, interior)

    # Side corrugated steel walls (x = +-hx) + interior backing
    for side in (-1.0, 1.0):
        m.box(side * (hx - 0.18), 0.0, z_foot, 0.36, length, z_eave - z_foot, cladding)
        # 10 external vertical steel frame pilasters along the 73.2 m flank
        for k in range(10):
            yk = -hy + 1.2 + k * ((length - 2.4) / 9.0)
            m.box(side * (hx + 0.18), yk, z_foot, 0.42, 0.52, z_eave - z_foot + 0.10, steel)
        # High ribbon clerestory window strip along upper flank
        m.box(side * (hx + 0.04), 0.0, 6.45, 0.10, length - 4.0, 1.15, glass)
        # Brick lean-to workshop annexes along both sides (signature T2 feature)
        m.box(side * (hx + 2.35), 0.0, z_foot, 4.3, 44.0, 3.6 - z_foot, brick)
        m.box(side * (hx + 2.45), 0.0, 3.55, 4.7, 44.6, 0.25, steel)
        for k in range(7):
            yk = -18.0 + k * 6.0
            m.box(side * (hx + 4.52), yk, 1.65, 0.10, 2.2, 1.15, glass)

    # Pitched corrugated steel gable roof (ridge along Y)
    m.gable_roof(0.0, 0.0, z_eave - 0.12, z_ridge, span + 1.2, length + 0.9, 0.34, cladding, ridge_along_y=True)

    # Interior steel roof trusses visible through open doors (5 trusses)
    for yk in (-26.0, -13.0, 0.0, 13.0, 26.0):
        m.beam((-hx + 0.4, yk, z_eave - 0.35), (hx - 0.4, yk, z_eave - 0.35), 0.22, steel, sides=4)
        m.beam((0.0, yk, z_eave - 0.35), (0.0, yk, z_ridge - 0.15), 0.18, steel, sides=4)
        m.beam((-hx * 0.5, yk, z_eave - 0.35), (-hx * 0.25, yk, z_eave + 1.25), 0.14, steel, sides=4)
        m.beam((hx * 0.5, yk, z_eave - 0.35), (hx * 0.25, yk, z_eave + 1.25), 0.14, steel, sides=4)

    # Front (+Y) and Rear (-Y) gable trusses, outrigger door-pocket gantries, and parted sliding doors
    for end_sign in (-1.0, 1.0):
        ye = end_sign * hy
        # Triangular gable cladding above doors (z = z_eave..z_ridge)
        if end_sign > 0:
            m.add([(-hx, ye, z_eave), (hx, ye, z_eave), (0.0, ye, z_ridge)], [(0, 2, 1)], cladding)
        else:
            m.add([(-hx, ye, z_eave), (hx, ye, z_eave), (0.0, ye, z_ridge)], [(0, 1, 2)], cladding)
        # Heavy overhead door header track extending past flanks (outrigger door pockets)
        m.box(0.0, ye + end_sign * 0.45, z_eave - 0.55, span + 9.2, 0.85, 0.65, steel)
        for side in (-1.0, 1.0):
            # Outrigger gantry support post
            m.box(side * (hx + 4.2), ye + end_sign * 0.45, z_foot, 0.45, 0.45, z_eave - z_foot, steel)
            # Parted sliding steel hangar doors: front (+Y) wide open (22 m clear mouth), rear mostly closed
            if end_sign > 0:
                m.box(side * (hx - 2.6), ye + end_sign * 0.25, 0.0, 6.2, 0.32, z_eave - 0.55, steel)
                m.box(side * (hx + 1.2), ye + end_sign * 0.55, 0.0, 5.2, 0.28, z_eave - 0.55, cladding)
            else:
                m.box(side * (hx * 0.5), ye + end_sign * 0.25, 0.0, hx - 0.2, 0.32, z_eave - 0.55, steel)


def build_watch_office_12779(m: MeshBuilder) -> None:
    """RAF Watch Office / Control Tower (Air Ministry Drawing 12779/41, 1943-44 modified).
    10.5 m front (X) x 11.2 m deep (Y) x 7.6 m roof parapet (+4.8 m octagonal glass cab & mast).
    Front airfield-facing elevation faces +Y."""
    render = material("TowerRender", (0.48, 0.46, 0.41), 0.88, 0.0)
    brick = material("TowerBrick", (0.29, 0.16, 0.13), 0.90, 0.0)
    asphalt = material("TowerAsphalt", (0.17, 0.17, 0.16), 0.88, 0.0)
    glass = material("TowerGlass", (0.14, 0.28, 0.23), 0.08, 0.34)
    steel = material("TowerSteel", (0.20, 0.21, 0.20), 0.56, 0.44)

    w, d = 10.5, 11.2
    hw, hd = w * 0.5, d * 0.5
    z_roof = 7.45
    z_foot = -1.25

    # Exposed weathered brick plinth (-1.25..+0.55 m)
    m.box(0.0, 0.0, z_foot, w + 0.22, d + 0.22, 0.55 - z_foot, brick)
    # Main 2-storey sand-cement rendered block (0.55..7.45 m)
    m.box(0.0, 0.0, 0.55, w, d, z_roof - 0.55, render)
    # Flat asphalt roof & concrete parapet coping (7.45..7.85 m)
    m.box(0.0, 0.0, z_roof, w + 0.26, d + 0.26, 0.22, render)
    m.box(0.0, 0.0, z_roof + 0.22, w - 0.18, d - 0.18, 0.14, asphalt)
    # Perimeter roof parapet walls (height 0.85 m)
    pw = 0.26
    m.box(0.0, hd - pw * 0.5, z_roof + 0.22, w + 0.10, pw, 0.85, render)
    m.box(0.0, -(hd - pw * 0.5), z_roof + 0.22, w + 0.10, pw, 0.85, render)
    m.box(hw - pw * 0.5, 0.0, z_roof + 0.22, pw, d - 2 * pw, 0.85, render)
    m.box(-(hw - pw * 0.5), 0.0, z_roof + 0.22, pw, d - 2 * pw, 0.85, render)

    # Signature cantilevered 1st-floor concrete observation balcony wrapping front (+Y) & front flanks
    z_bal = 3.70
    m.box(0.0, hd + 0.95, z_bal, w + 3.4, 2.05, 0.24, render)
    for side in (-1.0, 1.0):
        m.box(side * (hw + 0.85), 1.95, z_bal, 1.75, 7.6, 0.24, render)
        # Tubular iron columns supporting balcony
        for yb in (-1.3, 2.5, hd + 1.72):
            m.cylinder(side * (hw + 1.52), yb, z_foot, z_bal + 0.02, 0.09, 0.09, 8, steel)
    for xb in (-2.4, 2.4):
        m.cylinder(xb, hd + 1.72, z_foot, z_bal + 0.02, 0.09, 0.09, 8, steel)

    # Tubular steel balcony safety railing (crisp top & mid rails + stanchions)
    for zr in (z_bal + 0.62, z_bal + 1.05):
        m.beam((-(hw + 1.62), hd + 1.88, zr), (hw + 1.62, hd + 1.88, zr), 0.042, steel, sides=6)
        for side in (-1.0, 1.0):
            m.beam((side * (hw + 1.62), -1.72, zr), (side * (hw + 1.62), hd + 1.88, zr), 0.042, steel, sides=6)
    for xp in (-6.8, -4.0, -1.3, 1.3, 4.0, 6.8):
        m.cylinder(xp, hd + 1.88, z_bal + 0.22, z_bal + 1.08, 0.036, 0.036, 6, steel)
    for side in (-1.0, 1.0):
        for yp in (-1.6, 1.0, 3.6, 6.2):
            m.cylinder(side * (hw + 1.62), yp, z_bal + 0.22, z_bal + 1.08, 0.036, 0.036, 6, steel)

    # Front Watch Office (ground) & Control Room (1st floor) wrap-around steel casement windows
    m.box(0.0, hd + 0.04, 1.75, 7.8, 0.12, 1.35, steel)
    m.box(0.0, hd + 0.08, 1.83, 7.5, 0.08, 1.18, glass)
    for xm in (-2.5, 0.0, 2.5):
        m.box(xm, hd + 0.10, 1.75, 0.10, 0.12, 1.35, steel)
    m.box(0.0, hd + 0.04, 5.10, 8.4, 0.12, 1.65, steel)
    m.box(0.0, hd + 0.08, 5.18, 8.1, 0.08, 1.48, glass)
    for xm in (-2.7, 0.0, 2.7):
        m.box(xm, hd + 0.10, 5.10, 0.10, 0.12, 1.65, steel)
    # Side wrap windows on both flanks
    for side in (-1.0, 1.0):
        m.box(side * (hw + 0.04), 2.8, 5.10, 0.12, 3.8, 1.55, steel)
        m.box(side * (hw + 0.08), 2.8, 5.18, 0.08, 3.55, 1.38, glass)
        m.box(side * (hw + 0.04), 2.8, 1.75, 0.12, 3.2, 1.30, steel)
        m.box(side * (hw + 0.08), 2.8, 1.83, 0.08, 2.95, 1.12, glass)
        m.box(side * (hw + 0.04), -2.6, 5.20, 0.12, 2.0, 1.25, glass)
        m.box(side * (hw + 0.04), -2.6, 1.85, 0.12, 2.0, 1.15, glass)

    # Signature tall vertical rear stairwell window (12779/41 identifier) + rear entry porch
    m.box(0.0, -(hd + 0.04), 2.65, 1.45, 0.12, 3.45, steel)
    m.box(0.0, -(hd + 0.08), 2.73, 1.25, 0.08, 3.25, glass)
    m.box(2.4, -(hd + 0.65), z_foot, 2.2, 1.35, 2.65 - z_foot, render)
    m.box(2.4, -(hd + 1.34), 0.0, 1.05, 0.10, 2.10, steel)

    # External steel staircase from west balcony up to flat roof
    for sx in (-hw - 0.55, -hw - 1.35):
        m.beam((sx, -1.6, z_bal + 0.24), (sx, -4.8, z_roof + 0.25), 0.06, steel, sides=4)
        m.beam((sx, -1.6, z_bal + 1.10), (sx, -4.8, z_roof + 1.12), 0.035, steel, sides=4)
    for step in range(9):
        t = (step + 0.5) / 9.0
        m.box(-hw - 0.95, -1.6 - 3.2 * t, z_bal + 0.24 + (z_roof - z_bal) * t, 0.82, 0.26, 0.06, steel)

    # Rooftop glazed green-tinted octagonal observation cab (z = 7.75..10.25 m) + brick chimney + aerial mast
    cab_y = 2.0
    m.cylinder(0.0, cab_y, z_roof + 0.28, z_roof + 1.28, 2.15, 2.15, 8, render, smooth=False)
    m.cylinder(0.0, cab_y, z_roof + 1.28, z_roof + 2.48, 2.02, 2.22, 8, glass, smooth=False)
    for k in range(8):
        ang = math.tau * k / 8.0
        ca, sa = math.cos(ang), math.sin(ang)
        m.beam((2.04 * ca, cab_y + 2.04 * sa, z_roof + 1.26), (2.24 * ca, cab_y + 2.24 * sa, z_roof + 2.50),
               0.065, steel, sides=4, smooth=False)
    m.cylinder(0.0, cab_y, z_roof + 2.48, z_roof + 2.68, 2.42, 2.38, 8, render, smooth=False)
    m.cylinder(0.0, cab_y, z_roof + 2.68, z_roof + 2.78, 2.22, 2.18, 8, asphalt, smooth=False)
    # Brick chimney stack
    m.box(-3.1, -3.4, z_roof + 0.25, 0.88, 0.88, 1.95, brick)
    # Rooftop signals & aerial mast with cross-arms
    m.cylinder(3.2, -2.8, z_roof + 0.25, z_roof + 4.85, 0.085, 0.045, 8, steel)
    m.beam((2.2, -2.8, z_roof + 4.25), (4.2, -2.8, z_roof + 4.25), 0.035, steel, sides=6)
    m.beam((2.6, -2.8, z_roof + 3.45), (3.8, -2.8, z_roof + 3.45), 0.030, steel, sides=6)


def build_lw_hangar(m: MeshBuilder) -> None:
    """Luftwaffe Standard Fliegerhorst Flugzeughalle (40.0 m span x 32.0 m deep x 9.6 m ridge).
    Generic 1944 German airfield architecture; zero swastikas or regime insignia. Doors face +Y."""
    masonry = material("LwMasonry", (0.46, 0.44, 0.39), 0.88, 0.0)
    roof = material("LwRoof", (0.24, 0.26, 0.25), 0.78, 0.22)
    brick = material("LwBrick", (0.42, 0.25, 0.20), 0.90, 0.0)
    glass = material("LwGlass", (0.12, 0.16, 0.19), 0.16, 0.20)
    interior = material("LwInterior", (0.08, 0.08, 0.08), 0.95, 0.05)

    span = 40.0
    depth = 32.0
    hx, hy = span * 0.5, depth * 0.5
    z_door = 6.8
    z_eave = 8.2
    z_ridge = 9.8
    z_foot = -1.4

    # Interior floor & foundation
    m.box(0.0, 0.0, z_foot, span + 0.4, depth + 0.4, -z_foot + 0.08, interior)

    # Flank masonry walls (x = +-hx) & rear wall (y = -hy)
    for side in (-1.0, 1.0):
        m.box(side * (hx - 0.30), 0.0, z_foot, 0.60, depth, z_eave - z_foot, masonry)
        # Tall workshop windows along side flanks
        for k in range(5):
            yk = -11.0 + k * 5.5
            m.box(side * (hx + 0.04), yk, 3.4, 0.10, 3.0, 2.6, glass)
    m.box(0.0, -(hy - 0.30), z_foot, span, 0.60, z_eave - z_foot, masonry)
    # Rear low brick workshop annexe wing
    m.box(0.0, -(hy + 2.8), z_foot, span - 4.0, 5.2, 4.4 - z_foot, brick)
    m.box(0.0, -(hy + 2.8), 4.35, span - 3.6, 5.6, 0.26, roof)

    # Shallow-pitched curved/gable dark feldgrau-slate roof (ridge along X so gable/eave spans front)
    m.gable_roof(0.0, 0.0, z_eave - 0.10, z_ridge, span + 1.0, depth + 1.0, 0.34, roof, ridge_along_y=False)
    # Side masonry gable triangles
    for side in (-1.0, 1.0):
        xe = side * hx
        if side > 0:
            m.add([(xe, -hy, z_eave), (xe, hy, z_eave), (xe, 0.0, z_ridge)], [(0, 1, 2)], masonry)
        else:
            m.add([(xe, -hy, z_eave), (xe, hy, z_eave), (xe, 0.0, z_ridge)], [(0, 2, 1)], masonry)

    # Front (+Y) full-width clerestory glazing fascia above overhead door beam (z = 6.8..8.2 m)
    m.box(0.0, hy + 0.18, z_door - 0.25, span + 6.4, 0.65, 0.55, roof)
    m.box(0.0, hy - 0.04, z_door + 0.25, span - 1.2, 0.16, z_eave - z_door - 0.25, glass)
    for k in range(9):
        xm = -16.0 + k * 4.0
        m.box(xm, hy + 0.04, z_door + 0.20, 0.16, 0.18, z_eave - z_door - 0.15, roof)

    # Parted wide sliding steel doors (leaving 23 m clear opening) + side pockets
    for side in (-1.0, 1.0):
        m.box(side * (hx + 3.0), hy + 0.18, z_foot, 0.45, 0.45, z_door - z_foot + 0.2, roof)
        m.box(side * 15.6, hy + 0.10, 0.0, 8.6, 0.30, z_door - 0.22, roof)
        m.box(side * (hx + 1.2), hy + 0.36, 0.0, 4.4, 0.26, z_door - 0.22, roof)

    # Interior dark steel trusses visible inside open mouth
    for yk in (-8.0, 0.0, 8.0):
        m.beam((-hx + 0.6, yk, z_door + 0.2), (hx - 0.6, yk, z_door + 0.2), 0.22, roof, sides=4)


def build_lw_flak_position(m: MeshBuilder) -> None:
    """Sandbagged octagonal Flakstellung with generic 2 cm Flak 38 light AA gun.
    7.2 m outer diameter x 1.35 m parapet, 3.2 m inner pit. Zero markings/insignia."""
    earth = material("FlakEarth", (0.24, 0.26, 0.17), 0.95, 0.0)
    sandbag = material("FlakSandbag", (0.44, 0.39, 0.29), 0.93, 0.0)
    timber = material("FlakTimber", (0.26, 0.22, 0.16), 0.88, 0.0)
    gun_steel = material("FlakSteel", (0.22, 0.23, 0.21), 0.56, 0.40)

    # Octagonal earth berm ring with entrance gap on -Y (segment 6)
    segs = 8
    r_in = 1.75
    r_mid = 2.35
    r_out = 3.60
    z_bot = -0.32
    z_top = 1.32

    for i in range(segs):
        if i == 5:  # rear entrance cut
            continue
        a0 = math.tau * (i - 0.5) / segs
        a1 = math.tau * (i + 0.5) / segs
        c0, s0 = math.cos(a0), math.sin(a0)
        c1, s1 = math.cos(a1), math.sin(a1)
        # Sloped outer earthwork segment
        lower = [
            (r_in * c0, r_in * s0, z_bot),
            (r_out * c0, r_out * s0, z_bot),
            (r_out * c1, r_out * s1, z_bot),
            (r_in * c1, r_in * s1, z_bot),
        ]
        upper = [
            (r_in * c0, r_in * s0, z_top),
            (r_mid * c0, r_mid * s0, z_top),
            (r_mid * c1, r_mid * s1, z_top),
            (r_in * c1, r_in * s1, z_top),
        ]
        m.prism(lower, upper, earth)
        # Inner sandbag revetment face & parapet cap
        sb_low = [
            ((r_in - 0.26) * c0, (r_in - 0.26) * s0, 0.0),
            ((r_in + 0.12) * c0, (r_in + 0.12) * s0, 0.0),
            ((r_in + 0.12) * c1, (r_in + 0.12) * s1, 0.0),
            ((r_in - 0.26) * c1, (r_in - 0.26) * s1, 0.0),
        ]
        sb_hi = [
            ((r_in - 0.22) * c0, (r_in - 0.22) * s0, z_top + 0.14),
            ((r_in + 0.24) * c0, (r_in + 0.24) * s0, z_top + 0.14),
            ((r_in + 0.24) * c1, (r_in + 0.24) * s1, z_top + 0.14),
            ((r_in - 0.22) * c1, (r_in - 0.22) * s1, z_top + 0.14),
        ]
        m.prism(sb_low, sb_hi, sandbag)
        # Corner timber stakes
        m.cylinder((r_in - 0.26) * c0, (r_in - 0.26) * s0, -0.1, z_top + 0.12, 0.07, 0.065, 6, timber)

    # Timber duckboard firing platform floor & ready-ammo crates inside pit
    m.cylinder(0.0, 0.0, -0.05, 0.06, 1.50, 1.50, 8, timber, smooth=False)
    m.box(-1.05, 0.45, 0.06, 0.48, 0.34, 0.28, timber, yaw_deg=22.0)
    m.box(-1.02, 0.44, 0.34, 0.44, 0.32, 0.26, timber, yaw_deg=18.0)
    m.box(1.05, -0.35, 0.06, 0.52, 0.36, 0.28, timber, yaw_deg=-15.0)

    # Generic 2 cm Flak 38 AA gun silhouette on triangular pedestal mount (barrels elevated 35 deg toward +Y)
    for k in range(3):
        ang = math.tau * k / 3.0 + math.pi / 6.0
        m.beam((0.0, 0.0, 0.20), (1.05 * math.cos(ang), 1.05 * math.sin(ang), 0.10), 0.065, gun_steel, sides=4)
    # Central pedestal & rotating carriage
    m.cylinder(0.0, 0.0, 0.06, 0.68, 0.24, 0.19, 8, gun_steel)
    m.box(0.0, -0.08, 0.68, 0.68, 0.82, 0.44, gun_steel)
    # Gunner seat
    m.box(0.0, -0.68, 0.62, 0.36, 0.32, 0.10, timber)
    m.beam((0.0, -0.45, 0.52), (0.0, -0.68, 0.62), 0.04, gun_steel, sides=4)
    # Sloped splinter gun shield (two angled wings flanking barrel)
    m.box(-0.46, 0.36, 0.62, 0.56, 0.07, 1.02, gun_steel, yaw_deg=12.0)
    m.box(0.46, 0.36, 0.62, 0.56, 0.07, 1.02, gun_steel, yaw_deg=-12.0)
    # Breech, recoil cradle, elevated 20 mm barrel (2.2 m long, 35 deg elevation) & conical flash suppressor
    el = math.radians(35.0)
    by0, bz0 = -0.15, 0.96
    m.beam((0.0, by0, bz0), (0.0, by0 + 0.72 * math.cos(el), bz0 + 0.72 * math.sin(el)), 0.09, gun_steel, sides=6)
    m.beam(
        (0.0, by0 + 0.65 * math.cos(el), bz0 + 0.65 * math.sin(el)),
        (0.0, by0 + 2.35 * math.cos(el), bz0 + 2.35 * math.sin(el)),
        0.048,
        gun_steel,
        r1=0.032,
        sides=8,
    )
    # Flash suppressor cone
    m.beam(
        (0.0, by0 + 2.35 * math.cos(el), bz0 + 2.35 * math.sin(el)),
        (0.0, by0 + 2.55 * math.cos(el), bz0 + 2.55 * math.sin(el)),
        0.034,
        gun_steel,
        r1=0.068,
        sides=8,
    )


def build_lw_control_building(m: MeshBuilder) -> None:
    """Generic Luftwaffe Fliegerhorst Flugleitung (12.0 x 8.0 x 6.8 m). Faces +Y. Zero insignia."""
    stucco = material("LwCtrlStucco", (0.50, 0.47, 0.41), 0.89, 0.0)
    tile = material("LwCtrlTile", (0.44, 0.21, 0.16), 0.84, 0.0)
    plinth = material("LwCtrlPlinth", (0.30, 0.29, 0.27), 0.90, 0.0)
    glass = material("LwCtrlGlass", (0.11, 0.16, 0.20), 0.15, 0.20)
    steel = material("LwCtrlSteel", (0.20, 0.21, 0.20), 0.56, 0.40)

    w, d = 12.0, 8.0
    hw, hd = w * 0.5, d * 0.5
    z_eave = 5.6
    z_ridge = 8.1
    z_foot = -1.2

    # Stone plinth & 2-storey rendered block
    m.box(0.0, 0.0, z_foot, w + 0.24, d + 0.24, 0.55 - z_foot, plinth)
    m.box(0.0, 0.0, 0.55, w, d, z_eave - 0.55, stucco)
    # Gable triangles (ridge along X) + clay tiled pitched roof
    for sx in (-1.0, 1.0):
        xe = sx * hw
        if sx > 0:
            m.add([(xe, -hd, z_eave), (xe, hd, z_eave), (xe, 0.0, z_ridge)], [(0, 1, 2)], stucco)
        else:
            m.add([(xe, -hd, z_eave), (xe, hd, z_eave), (xe, 0.0, z_ridge)], [(0, 2, 1)], stucco)
    m.gable_roof(0.0, 0.0, z_eave - 0.12, z_ridge, w + 0.85, d + 0.90, 0.22, tile, ridge_along_y=False)

    # Runway-facing (+Y) cantilevered glazed Flugleitung observation bay (2nd floor)
    m.box(0.0, hd + 0.72, 2.95, 5.2, 1.50, 0.95, stucco)
    m.box(0.0, hd + 0.72, 3.90, 5.05, 1.40, 1.45, glass)
    m.box(0.0, hd + 0.72, 5.35, 5.45, 1.75, 0.24, tile)
    for xm in (-1.7, 0.0, 1.7):
        m.box(xm, hd + 1.42, 3.90, 0.10, 0.10, 1.45, steel)

    # Ground & upper flanking windows
    for xw in (-4.1, 4.1):
        m.box(xw, hd + 0.04, 1.35, 1.65, 0.08, 1.25, glass)
        m.box(xw, hd + 0.04, 3.75, 1.65, 0.08, 1.25, glass)
    for xw in (-3.2, 0.0, 3.2):
        m.box(xw, -(hd + 0.04), 1.35, 1.65, 0.08, 1.25, glass)
        m.box(xw, -(hd + 0.04), 3.75, 1.65, 0.08, 1.25, glass)

    # Rooftop brick chimney & wind vane mast
    m.box(-3.6, -1.2, z_eave + 0.4, 0.75, 0.75, 3.2, plinth)
    m.cylinder(3.2, 1.2, z_eave + 1.0, z_ridge + 2.4, 0.06, 0.04, 8, steel)
    m.beam((2.5, 1.2, z_ridge + 2.0), (3.9, 1.2, z_ridge + 2.0), 0.025, steel, sides=6)


MODELS = [
    ("raf-t2-hangar.glb", build_t2_hangar),
    ("raf-watch-office-12779.glb", build_watch_office_12779),
    ("lw-hangar.glb", build_lw_hangar),
    ("lw-flak-position.glb", build_lw_flak_position),
    ("lw-control-building.glb", build_lw_control_building),
]


def main() -> None:
    print(f"Building {len(MODELS)} Class-A & Luftwaffe GLB assets into {OUT_DIR}:")
    total_tris = 0
    total_bytes = 0
    for filename, fn in MODELS:
        tris, _mats, nbytes = export_model(OUT_DIR / filename, fn)
        total_tris += tris
        total_bytes += nbytes
    print(f"Total unique base kit: {total_tris} tris, {total_bytes / 1024:.1f} KiB across {len(MODELS)} GLBs")


if __name__ == "__main__":
    main()
