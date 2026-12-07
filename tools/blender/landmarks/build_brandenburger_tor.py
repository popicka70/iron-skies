"""Brandenburger Tor (Brandenburg Gate), Berlin (spec 0010 R09, germany-north-1944).

Carl Gotthard Langhans, 1788-1791 (Neoclassical Elbe sandstone), crowned by
Johann Gottfried Schadow's 1793 copper Quadriga facing east toward Pariser Platz.
Mid-1944 state: standing intact with the Quadriga in place (severe shelling and
destruction of the Quadriga occurred during the April 1945 Battle of Berlin).
Plain architectural exterior only — no flags, banners, or 1944 regime decorations.

OSM anchor: way/518071791 in the pinned Berlin extract (berlin-261201.osm.pbf),
449.7 m2 central gatehouse footprint, oriented envelope 34.440 x 13.074 m with
long edge bearing 340.3502 deg (+X NNW, -X SSE, -Y ENE toward Pariser Platz /
Unter den Linden, +Y WSW toward Tiergarten). The two flanking Doric-colonnaded
Torhaeuser (OSM ways 206159289, 518071762, 518071779, 375247938; total span
~66.8 m) are modelled at their surveyed local coordinates and suppressed in
precincts.tres so generic pitched-roof houses do not abut the gate.

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 40.34 m MSL,
local urban DSM span ~9.4 m). Footings extend to -10.0 m below grade with no
bright flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, pediment, section

SIZE = (34.440, 13.074)
BASE = -10.0

# Surveyed column-axis X coordinates from OSM building:parts (way/206159275-293)
COL_XS = (-15.48, -9.97, -4.20, 3.12, 9.00, 15.52)
COL_YS = (-4.25, 4.35)


def make_materials():
    return {
        "stone": material("SandstoneMain", (0.28, 0.23, 0.16), 0.90),
        "stone_warm": material("SandstoneWarm", (0.33, 0.27, 0.19), 0.88),
        "trim": material("SandstoneTrim", (0.21, 0.17, 0.12), 0.91),
        "relief": material("SandstoneRelief", (0.17, 0.14, 0.10), 0.93),
        "plinth": material("StonePlinth", (0.13, 0.12, 0.11), 0.95),
        "attic_roof": material("AtticLead", (0.13, 0.14, 0.15), 0.84),
        "copper": material("VerdigrisCopper", (0.12, 0.24, 0.18), 0.58, metallic=0.30),
        "bronze": material("QuadrigaBronze", (0.10, 0.20, 0.15), 0.46, metallic=0.48),
        "dark": material("WindowRecess", (0.06, 0.06, 0.07), 0.80),
    }


def add_doric_col(m, x, y, z0, h, r, stone, trim, lod):
    """Fluted Neoclassical Doric column with plinth, echinus and abacus."""
    sides = (16, 10, 6)[lod]
    # Low square plinth base
    m.block(x, y, z0, 2.35 * r, 2.35 * r, 0.55 * r, trim)
    # Tapered shaft + Doric echinus
    levels = [
        (z0 + 0.55 * r, 1.04 * r),
        (z0 + 0.95 * r, 0.98 * r),
        (z0 + h - 1.15 * r, 0.82 * r),
        (z0 + h - 0.75 * r, 0.92 * r),
        (z0 + h - 0.38 * r, 1.18 * r),
    ]
    section(m, x, y, levels, stone, sides)
    # Square abacus
    m.block(x, y, z0 + h - 0.38 * r, 2.38 * r, 2.38 * r, 0.38 * r, trim)
    if lod == 0:
        for i in range(10):
            a = math.tau * i / 10
            dx, dy = math.cos(a), math.sin(a)
            m.beam(
                (x + 0.98 * r * dx, y + 0.98 * r * dy, z0 + 1.0 * r),
                (x + 0.82 * r * dx, y + 0.82 * r * dy, z0 + h - 1.2 * r),
                0.09 * r, trim, sides=4,
            )


def add_quadriga(m, cx, cy, z0, bronze, lod):
    """Schematic bronze Quadriga facing -Y (east toward Pariser Platz).

    Four rearing/striding horses abreast pulling a two-wheeled chariot driven
    by winged Victoria raising a plain wreath-topped staff (apex ~26.0 m).
    """
    # Bronze base slab on top of pedestal
    m.block(cx, cy - 0.2, z0, 6.4, 5.2, 0.22, bronze)

    # Four horses abreast at x = -2.25, -0.75, +0.75, +2.25, facing -Y
    horse_xs = (-2.25, -0.75, 0.75, 2.25)
    segs = (8, 6, 4)[lod]
    for idx, hx in enumerate(horse_xs):
        x = cx + hx
        # Slight alternating stride so silhouette reads lively
        stride = 0.22 if idx in (1, 2) else -0.15
        y_rear = cy - 0.15 + stride * 0.4
        y_chest = cy - 2.25 + stride * 0.4
        z_belly = z0 + 1.55
        # Torso barrel
        m.beam((x, y_rear, z_belly), (x, y_chest, z_belly + 0.15), 0.62, bronze,
               depth=0.72, sides=segs, end_width=0.68)
        # Croup / chest rounding
        m.beam((x, y_rear + 0.25, z_belly - 0.08), (x, y_rear - 0.1, z_belly + 0.05),
               0.55, bronze, depth=0.62, sides=segs)
        # Arched neck rising forward-upward
        neck_top = (x, y_chest - 0.58, z_belly + 1.38)
        m.beam((x, y_chest + 0.08, z_belly + 0.22), neck_top, 0.44, bronze,
               depth=0.46, sides=segs, end_width=0.30)
        # Horse head angled forward-down
        m.beam(neck_top, (x, y_chest - 1.22, z_belly + 1.05), 0.28, bronze,
               depth=0.32, sides=segs, end_width=0.16)
        # Legs
        if lod < 2:
            # Hind legs planted on plinth
            for sgn in (-1, 1):
                lx = x + sgn * 0.20
                m.beam((lx, y_rear, z_belly - 0.15), (lx, y_rear + 0.30, z0 + 0.85),
                       0.19, bronze, sides=5, end_width=0.14)
                m.beam((lx, y_rear + 0.30, z0 + 0.85), (lx, y_rear + 0.10, z0 + 0.18),
                       0.14, bronze, sides=5, end_width=0.12)
            # Front legs — inner raised in prancing stride, outer planted
            m.beam((x - 0.18, y_chest, z_belly - 0.12), (x - 0.18, y_chest - 0.25, z0 + 0.90),
                   0.18, bronze, sides=5, end_width=0.13)
            m.beam((x - 0.18, y_chest - 0.25, z0 + 0.90), (x - 0.18, y_chest - 0.10, z0 + 0.18),
                   0.13, bronze, sides=5, end_width=0.11)
            m.beam((x + 0.18, y_chest, z_belly - 0.12), (x + 0.18, y_chest - 0.65, z0 + 1.15),
                   0.18, bronze, sides=5, end_width=0.13)
            m.beam((x + 0.18, y_chest - 0.65, z0 + 1.15), (x + 0.18, y_chest - 0.45, z0 + 0.55),
                   0.13, bronze, sides=5, end_width=0.10)
            # Flowing tail
            if lod == 0:
                m.beam((x, y_rear + 0.20, z_belly + 0.05), (x, y_rear + 0.85, z0 + 0.72),
                       0.14, bronze, sides=5, end_width=0.07)
        else:
            # LOD2 simplified leg struts
            m.block(x, y_rear + 0.1, z0 + 0.2, 0.45, 0.45, 1.35, bronze)
            m.block(x, y_chest - 0.1, z0 + 0.2, 0.45, 0.45, 1.45, bronze)

    # Chariot behind horses (y = +0.55 .. +2.15)
    y_axle = cy + 1.35
    z_axle = z0 + 1.05
    # Two chariot wheels
    wheel_r = 0.88
    wheel_n = (14, 10, 6)[lod]
    for sgn in (-1, 1):
        wx = cx + sgn * 1.48
        # Wheel rim ring
        pts = [(wx, y_axle + wheel_r * math.cos(math.tau * i / wheel_n),
                z_axle + wheel_r * math.sin(math.tau * i / wheel_n))
               for i in range(wheel_n)]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            m.beam(a, b, 0.11, bronze, depth=0.11, sides=4)
        if lod == 0:
            for k in range(6):
                a = math.tau * k / 6
                m.beam((wx, y_axle, z_axle),
                       (wx, y_axle + wheel_r * math.cos(a), z_axle + wheel_r * math.sin(a)),
                       0.06, bronze, sides=4)
    # Axle & chariot deck + curved front shield
    m.beam((cx - 1.65, y_axle, z_axle), (cx + 1.65, y_axle, z_axle), 0.16, bronze, sides=6)
    m.block(cx, y_axle - 0.05, z_axle + 0.05, 2.20, 1.65, 0.30, bronze)
    m.block(cx, y_axle - 0.72, z_axle + 0.35, 2.10, 0.35, 1.15, bronze, top=(1.85, 0.25))
    # Side rails
    for sgn in (-1, 1):
        m.block(cx + sgn * 0.95, y_axle - 0.15, z_axle + 0.35, 0.22, 1.25, 0.95, bronze)
    # Drawbar pole forward between inner horses
    m.beam((cx, y_axle - 0.75, z_axle + 0.30), (cx, cy - 2.35, z0 + 1.45), 0.10, bronze, sides=4)

    # Winged Victoria standing in chariot (z = z_axle + 0.35 .. z0 + 3.9)
    vx, vy, vz = cx, y_axle - 0.10, z_axle + 0.35
    # Draped lower figure / torso / head
    section(m, vx, vy, [
        (vz, 0.44), (vz + 1.25, 0.34), (vz + 2.05, 0.38),
        (vz + 2.25, 0.18), (vz + 2.55, 0.22), (vz + 2.75, 0.10),
    ], bronze, (10, 8, 6)[lod])
    # Raised arms
    m.beam((vx - 0.30, vy, vz + 1.95), (vx - 0.65, vy - 0.55, vz + 2.40), 0.14, bronze, sides=5)
    m.beam((vx + 0.30, vy, vz + 1.95), (vx + 0.50, vy - 0.40, vz + 2.75), 0.14, bronze, sides=5)
    # Outstretched sweeping wings behind Victoria
    for sgn in (-1, 1):
        w_base = (vx + sgn * 0.22, vy + 0.22, vz + 1.85)
        w_mid = (vx + sgn * 1.15, vy + 0.75, vz + 2.55)
        w_tip = (vx + sgn * 1.55, vy + 0.95, vz + 1.65)
        m.beam(w_base, w_mid, 0.55, bronze, depth=0.16, sides=4, end_width=0.68)
        m.beam(w_mid, w_tip, 0.58, bronze, depth=0.14, sides=4, end_width=0.18)

    # Standard staff rising to total apex ~26.0 m (z0 + 5.3), topped with plain schematic wreath
    sx, sy = vx + 0.50, vy - 0.40
    m.beam((sx, sy, vz + 0.90), (sx, sy, z0 + 5.20), 0.09, bronze, sides=6)
    wreath_r = 0.44
    wreath_z = z0 + 4.78
    wn = (12, 8, 6)[lod]
    wpts = [(sx + wreath_r * math.cos(math.tau * i / wn), sy,
             wreath_z + wreath_r * math.sin(math.tau * i / wn)) for i in range(wn)]
    for a, b in zip(wpts, wpts[1:] + wpts[:1]):
        m.beam(a, b, 0.11, bronze, depth=0.11, sides=4)


def add_torhaus(m, sign, mats, lod):
    """Build north (sign=+1) or south (sign=-1) flanking Doric Torhaus & colonnade.

    Matches the exact surveyed OSM footprints:
      - Colonnade wing: x in [17.1, 33.4], y in [-5.7, +5.3]
      - Eastern pavilion (Pariser Platz): x in [19.8, 32.0], y in [-23.6, -5.7]
    """
    stone = mats["stone"]
    warm = mats["stone_warm"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["attic_roof"]
    dark = mats["dark"]

    # Coordinates mirrored across x = 0 for north/south symmetry
    x_in = sign * 17.10
    x_out = sign * 33.30
    x_mid = (x_in + x_out) / 2.0
    w_wing = abs(x_out - x_in)

    # --- 1. Colonnade wing connecting to central gatehouse ---
    # Sunk masonry footing / plinth step
    m.block(x_mid, -0.20, BASE, w_wing, 10.90, -BASE + 0.40, plinth)
    # Recessed inner wall core (open walkways along east and west fronts)
    m.block(x_mid, -0.20, 0.40, w_wing - 1.60, 4.20, 9.60, warm)
    # Recessed tall dark openings on inner wall
    for u in (-4.8, -1.6, 1.6, 4.8):
        for sgn_y in (-1, 1):
            m.block(x_mid + u, -0.20 + sgn_y * 2.14, 1.2, 1.45, 0.14, 6.2, dark)

    # East (-Y) and West (+Y) open Doric colonnades (6 columns per face)
    n_cols = 6 if lod < 2 else 4
    for iy_col in (-4.85, 4.45):
        for i in range(n_cols):
            t = (i + 0.5) / n_cols
            cx = x_in + sign * (0.9 + t * (w_wing - 1.8))
            add_doric_col(m, cx, iy_col, 0.40, 9.45, 0.46, stone, trim, lod)
    # Outer end wall closing the colonnade wing at |x| = 33.3
    m.block(sign * 32.85, -0.20, 0.40, 0.90, 10.60, 9.60, stone)

    # Entablature + cornice + shallow copper hipped roof
    m.block(x_mid, -0.20, 9.85, w_wing + 0.30, 11.10, 1.35, stone)
    m.block(x_mid, -0.20, 11.20, w_wing + 0.85, 11.70, 0.48, trim)
    m.block(x_mid, -0.20, 11.68, w_wing - 0.10, 10.80, 1.15, copper,
            top=(w_wing - 3.6, 2.2))

    # --- 2. Eastward projecting Pariser Platz pavilion (y in [-23.6, -5.7]) ---
    px_lo = sign * 19.85
    px_hi = sign * 31.85
    px_mid = (px_lo + px_hi) / 2.0
    pw = abs(px_hi - px_lo)  # 12.0 m
    py_mid = -14.65
    pl = 17.90  # y = -23.60 .. -5.70

    # Deep footing
    m.block(px_mid, py_mid, BASE, pw, pl, -BASE + 0.40, plinth)
    # Main pavilion body (set back 3.4 m from east portico edge y = -23.60)
    m.block(px_mid, -12.95, 0.40, pw - 0.4, 14.50, 9.75, warm)
    # Recessed plaza-side windows (facing central Pariser Platz, x = px_lo)
    for wy in (-17.8, -14.8, -11.8, -8.8):
        m.block(px_lo + sign * 0.15, wy, 1.6, 0.25, 1.40, 2.8, dark)
        m.block(px_lo + sign * 0.15, wy, 5.6, 0.25, 1.40, 2.3, dark)
    # East front portico (facing -Y toward Pariser Platz, 4 Doric columns)
    for i in range(4):
        cx = min(px_lo, px_hi) + 1.2 + i * ((pw - 2.4) / 3.0)
        add_doric_col(m, cx, -22.90, 0.40, 9.60, 0.50, stone, trim, lod)
    # Side portico columns returning at y = -21.0
    for cx in (min(px_lo, px_hi) + 1.2, max(px_lo, px_hi) - 1.2):
        add_doric_col(m, cx, -21.15, 0.40, 9.60, 0.48, stone, trim, lod)

    # Pavilion entablature and cornice
    m.block(px_mid, py_mid, 10.00, pw + 0.25, pl + 0.20, 1.25, stone)
    m.block(px_mid, py_mid, 11.25, pw + 0.85, pl + 0.75, 0.45, trim)

    # Classical triangular pediment on east face (y = -23.60, facing -Y)
    def east_frame(u, z, p=0.0):
        return (px_mid + u, -23.60 - p, z)
    pediment(m, east_frame, pw * 0.52, 11.68, 2.15, stone, trim, depth=0.65)

    # Copper pitched gable roof behind the pediment (y = -23.1 .. -1.0, hipped cleanly at back)
    roof_pts_lo = [
        (min(px_lo, px_hi) + 0.05, -23.20, 11.72),
        (max(px_lo, px_hi) - 0.05, -23.20, 11.72),
        (max(px_lo, px_hi) - 0.05, -5.65, 11.72),
        (min(px_lo, px_hi) + 0.05, -5.65, 11.72),
    ]
    r_front = (px_mid, -23.20, 13.78)
    r_back = (px_mid, -8.50, 13.78)
    m.add([*roof_pts_lo, r_front, r_back], [
        (0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5),
    ], copper)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    warm = mats["stone_warm"]
    trim = mats["trim"]
    relief = mats["relief"]
    plinth = mats["plinth"]
    bronze = mats["bronze"]
    copper = mats["attic_roof"]

    # --- 1. Below-grade masonry footings under the 6 pier/column axes ---
    # Keeps all 5 passageways cleanly open above z = 0 while extending to BASE = -10 m
    for idx, cx in enumerate(COL_XS):
        pw = 2.85 if idx in (0, 5) else 2.20
        m.block(cx, 0.05, BASE, pw, 12.20, -BASE + 0.18, plinth)
    # Continuous buried tie-beam below ground (-10 .. -0.3) so slopes never expose gaps
    m.block(0.0, 0.05, BASE, 34.40, 12.80, -BASE - 0.35, plinth)

    # --- 2. Twelve fluted Doric columns (2 rows x 6) ---
    for cx in COL_XS:
        for cy in COL_YS:
            add_doric_col(m, cx, cy, 0.18, 13.55, 0.87, stone, trim, lod)

    # --- 3. Six inner dividing walls between the column rows (5 open passageways) ---
    # Wall widths match OSM building:parts (outer end piers 2.65 m, inner 4 walls 1.88 m)
    wall_specs = [
        (-15.72, 2.68), (-9.97, 1.88), (-4.20, 1.88),
        (3.12, 1.88), (9.00, 1.88), (15.72, 2.68),
    ]
    for wx, ww in wall_specs:
        m.block(wx, 0.05, 0.18, ww, 6.50, 13.55, warm)
        # Base plinth moulding and upper capital band on each dividing wall
        m.block(wx, 0.05, 0.18, ww + 0.16, 6.70, 0.55, trim)
        m.block(wx, 0.05, 13.18, ww + 0.18, 6.75, 0.55, trim)
        # Inner passageway reliefs & medallions (visible on the passage faces)
        if lod == 0:
            for side in (-1, 1):
                if (wx < -14 and side < 0) or (wx > 14 and side > 0):
                    continue
                fx = wx + side * (ww / 2.0 + 0.04)
                # Lower recessed panel + sculpted relief tablet + upper medallion
                m.block(fx, 0.05, 5.2, 0.08, 4.4, 2.4, relief)
                m.block(fx, 0.05, 9.6, 0.08, 2.2, 2.2, relief)
                m.block(fx, 0.05, 1.3, 0.08, 4.4, 3.2, trim)

    # --- 4. Doric Entablature: Architrave, Triglyph-Metope Frieze, Cornice ---
    # Architrave (z = 13.73 .. 14.78)
    m.block(0.0, 0.05, 13.73, 33.40, 11.45, 1.05, stone)
    # Taenia / regula fillet
    m.block(0.0, 0.05, 14.78, 33.80, 11.80, 0.22, trim)
    # Frieze band (z = 15.00 .. 16.05)
    m.block(0.0, 0.05, 15.00, 33.45, 11.50, 1.05, warm)
    # Triglyphs along east and west frieze faces
    if lod < 2:
        n_tri = 23 if lod == 0 else 12
        for i in range(n_tri):
            tx = -16.1 + i * (32.2 / (n_tri - 1))
            for sy in (-5.80, 5.90):
                m.block(tx, sy, 15.04, 0.38, 0.14, 0.96, trim)
        # End-face triglyphs
        for sx in (-16.78, 16.78):
            for ty in (-4.4, -2.2, 0.0, 2.2, 4.4):
                m.block(sx, ty, 15.04, 0.14, 0.38, 0.96, trim)
    # Projecting stepped main cornice (z = 16.05 .. 16.95, full 34.44 x 13.07 envelope)
    m.block(0.0, 0.05, 16.05, 34.00, 12.40, 0.35, trim)
    m.block(0.0, 0.05, 16.40, 34.44, 13.07, 0.55, stone)

    # --- 5. Attic storey, stepped ramps and central Quadriga pedestal ---
    # Main attic mass (z = 16.95 .. 19.65)
    m.block(0.0, 0.05, 16.95, 32.60, 10.60, 2.70, stone)
    # Attic cornice cap (z = 19.65 .. 20.08)
    m.block(0.0, 0.05, 19.65, 33.15, 11.15, 0.43, trim)
    # Stepped inclined attic flanks on east and west fronts (iconic Langhans silhouette!)
    n_steps = 5 if lod == 0 else 3
    for sgn_x in (-1, 1):
        for k in range(n_steps):
            frac = k / n_steps
            sx_lo = 5.4 + frac * 10.5
            sx_hi = 16.1
            cx = sgn_x * (sx_lo + sx_hi) / 2.0
            sw = sx_hi - sx_lo
            # Wait: steps rise INWARD toward the center (wider at bottom, narrower at top)
            step_w = 10.7 * (1.0 - frac * 0.88)
            step_cx = sgn_x * (5.4 + step_w / 2.0)
            sz = 16.95 + k * (2.60 / n_steps)
            sh = (2.60 / n_steps) + 0.05
            m.block(step_cx, 0.05, sz, step_w, 11.45 - frac * 0.65, sh, trim if k % 2 else stone)

    # Central elevated Quadriga pedestal (z = 16.95 .. 20.68, proud of the attic)
    m.block(-0.50, 0.05, 16.95, 10.90, 11.55, 3.30, warm)
    # Sculpted east-facing relief frieze panel on the central attic block
    m.block(-0.50, -5.78, 17.55, 9.60, 0.22, 1.95, relief)
    # Pedestal crowning cornice
    m.block(-0.50, 0.05, 20.25, 11.45, 12.10, 0.43, trim)
    # Shallow weathered lead/stone roof cap behind the attic parapet
    m.block(0.0, 0.05, 20.05, 31.4, 9.4, 0.22, mats["attic_roof"])

    # --- 6. Bronze Quadriga atop the central pedestal (apex ~26.0 m) ---
    add_quadriga(m, -0.50, 0.10, 20.68, bronze, lod)

    # --- 7. North and South flanking Doric Torhaeuser ---
    add_torhaus(m, +1, mats, lod)
    add_torhaus(m, -1, mats, lod)


if __name__ == "__main__":
    export("brandenburger-tor", SIZE, build)
