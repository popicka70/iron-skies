"""Royal Liver Building, Pier Head, Liverpool (spec 0010 R11, england-wales-1944).

Walter Aubrey Thomas's 1911 Edwardian Baroque reinforced-concrete skyscraper clad
in grey Cornish granite at Liverpool's Pier Head (one of the "Three Graces").
Main cornice at 50.9 m (13 storeys), four corner domed pavilions (~65 m), and twin
symmetrical 98.2 m clock towers (west tower with three 7.6 m circular dials facing
the River Mersey and N/S; east tower with one dial facing inland) crowned by
stepped cupolas and the two 5.5 m (18 ft) verdigris-copper Liver Birds (Bella
facing the Mersey, Bertie facing the city). Standing intact in mid-1944 (dials
unlit under wartime blackout).

OSM anchor: way/24611033 ("Royal Liver Building", start_date=1911, wikidata=Q1469988)
in the pinned England extract (england-261201.osm.pbf), 4,570.1 m2 footprint,
oriented envelope 55.532 x 97.908 m with +X bearing 329.912 deg (NNW along the
Mersey waterfront; +Y WSW faces the River Mersey / Pier Head, -Y ENE faces inland).

Height source: flat europe-1944 samples the 50 m wales-lake-district-1944 patch
(-3.38..+6.09 m MSL across the Pier Head quay slope, env centre 3.49 m);
europe-30m-tiles-1944 spans 5.03..8.75 m. Deep -11.0 m granite footings prevent
floating along the riverfront slope.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (55.532, 97.908)
BASE = -11.0


def add_cupola(m, x, y, z, r, h, mat, lod, *, ogive=0.86):
    """Lightweight smooth Baroque stone cupola (keeps LOD0 well within budget)."""
    n_rings = (7, 5, 4)[lod]
    sides = (16, 10, 6)[lod]
    levels = [(z + h * math.sin(math.pi * i / (2 * n_rings)),
               max(0.08, r * (math.cos(math.pi * i / (2 * n_rings)) ** ogive)))
              for i in range(n_rings)]
    levels.append((z + h, 0.08))
    section(m, x, y, levels, mat, sides)


def make_materials():
    # Weathered grey-buff Cornish granite, darkened for midday Godot sun.
    return {
        "granite": material("CornishGranite", (0.175, 0.166, 0.154), 0.90),
        "granite_dark": material("RusticatedBaseGranite", (0.12, 0.114, 0.106), 0.93),
        "trim": material("DressedGraniteTrim", (0.22, 0.21, 0.195), 0.86),
        "roof": material("SlateLeadRoof", (0.095, 0.105, 0.12), 0.78, 0.18),
        "win": material("DarkOfficeWindow", (0.04, 0.046, 0.056), 0.42),
        "dial": material("BlackoutClockDial", (0.36, 0.335, 0.285), 0.84),
        "iron": material("DarkClockIronwork", (0.04, 0.042, 0.045), 0.55, 0.55),
        "copper": material("LiverBirdVerdigris", (0.13, 0.30, 0.23), 0.52, 0.45),
    }


def add_clock_dial(m, cx, cy, cz, nx, ny, radius, mats, lod):
    """7.6 m circular clock dial with bezel, dark hands & hour ticks on a vertical tower face."""
    dial = mats["dial"]
    iron = mats["iron"]
    trim = mats["trim"]
    # Tangent vector horizontally along face
    tx, ty = -ny, nx
    n_seg = (20, 12, 8)[lod]

    # Slightly projecting stone bezel ring
    pts_back, pts_front = [], []
    for i in range(n_seg):
        a = math.tau * i / n_seg
        ca, sa = math.cos(a), math.sin(a)
        px = cx + tx * (radius * 1.12 * ca)
        py = cy + ty * (radius * 1.12 * ca)
        pz = cz + radius * 1.12 * sa
        pts_back.append((px, py, pz))
        pts_front.append((px + nx * 0.42, py + ny * 0.42, pz))
    m.prism(pts_back, pts_front, trim)

    # Flat circular dial face
    d_back, d_front = [], []
    for i in range(n_seg):
        a = math.tau * i / n_seg
        ca, sa = math.cos(a), math.sin(a)
        px = cx + tx * (radius * 0.94 * ca)
        py = cy + ty * (radius * 0.94 * ca)
        pz = cz + radius * 0.94 * sa
        d_back.append((px + nx * 0.35, py + ny * 0.35, pz))
        d_front.append((px + nx * 0.50, py + ny * 0.50, pz))
    m.prism(d_back, d_front, dial)

    # Dark clock hands & 12-hour ticks (LOD0/LOD1)
    if lod < 2:
        ox, oy = cx + nx * 0.62, cy + ny * 0.62
        # Hour hand (~10 o'clock) & minute hand (~2 o'clock)
        m.beam((ox, oy, cz), (ox - tx * radius * 0.52, oy - ty * radius * 0.52, cz + radius * 0.30),
               0.36, iron, sides=4)
        m.beam((ox, oy, cz), (ox + tx * radius * 0.68, oy + ty * radius * 0.68, cz + radius * 0.44),
               0.28, iron, sides=4)
        if lod == 0:
            for k in range(12):
                a = math.tau * k / 12.0
                r0, r1 = radius * 0.72, radius * 0.90
                m.beam(
                    (ox + tx * r0 * math.cos(a), oy + ty * r0 * math.cos(a), cz + r0 * math.sin(a)),
                    (ox + tx * r1 * math.cos(a), oy + ty * r1 * math.cos(a), cz + r1 * math.sin(a)),
                    0.22, iron, sides=4,
                )


def add_liver_bird(m, cx, cy, z0, face_y, mats, lod):
    """5.5 m (18 ft) verdigris-copper Liver Bird with raised outstretched wings."""
    cop = mats["copper"]
    # Pedestal cap at z0..z0+0.9
    section(m, cx, cy, [(z0, 1.35), (z0 + 0.9, 1.05)], mats["trim"], (10, 8, 6)[lod])
    # Sculpted cormorant body leaning slightly toward face_y (+1 = Mersey, -1 = inland)
    m.beam((cx, cy - face_y * 0.6, z0 + 1.1), (cx, cy + face_y * 0.5, z0 + 3.6),
           1.15, cop, sides=(8, 6, 4)[lod], end_width=0.75)
    # Upright neck & head/beak looking toward face_y
    m.beam((cx, cy + face_y * 0.45, z0 + 3.4), (cx, cy + face_y * 0.95, z0 + 5.1),
           0.55, cop, sides=6, end_width=0.42)
    m.beam((cx, cy + face_y * 0.95, z0 + 4.9), (cx, cy + face_y * 1.95, z0 + 4.55),
           0.32, cop, sides=4, end_width=0.14)
    # Tail feathers down behind
    m.beam((cx, cy - face_y * 0.5, z0 + 1.4), (cx, cy - face_y * 1.6, z0 + 0.8),
           0.55, cop, sides=4, end_width=0.30)
    # Outstretched raised wings (span ~4.8 m, iconic skyline V-shape!)
    for sx in (-1, 1):
        m.beam((cx + sx * 0.35, cy, z0 + 2.6), (cx + sx * 1.65, cy - face_y * 0.3, z0 + 4.85),
               0.52, cop, depth=1.05, sides=4, end_width=0.38)
        m.beam((cx + sx * 1.65, cy - face_y * 0.3, z0 + 4.85),
               (cx + sx * 2.55, cy - face_y * 0.5, z0 + 4.25),
               0.36, cop, depth=0.85, sides=4, end_width=0.16)


def add_clock_tower(m, ty, is_west, mats, lod):
    """98.2 m Edwardian Baroque clock tower with 7.6 m dials, lantern dome & Liver Bird."""
    granite = mats["granite"]
    dark_g = mats["granite_dark"]
    trim = mats["trim"]
    win = mats["win"]

    # Main square tower shaft rising above 50.9 m main roof (z = 48.0 .. 76.2 m)
    m.block(0.0, ty, 48.0, 17.6, 17.6, 11.5, granite)
    m.block(0.0, ty, 59.2, 18.6, 18.6, 1.0, trim)
    # Clock stage (z = 60.2 .. 74.8 m)
    m.block(0.0, ty, 60.2, 16.4, 16.4, 14.6, granite)
    # Corner square buttress piers & pediments around clock stage
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(sx * 7.8, ty + sy * 7.8, 50.5, 3.0, 3.0, 25.5, trim, top=(2.4, 2.4))
            if lod < 2:
                add_cupola(m, sx * 7.8, ty + sy * 7.8, 76.0, 1.25, 2.4, trim, lod)

    # Heavy clock-tower cornice at z = 74.8 m
    m.block(0.0, ty, 74.8, 17.8, 17.8, 1.4, trim)

    # Giant 7.6 m circular clock dials centred at z = 67.2 m!
    # West (river) tower has 3 dials (W/+Y, N/+X, S/-X); East (inland) tower has 1 dial (E/-Y)
    dial_r = 3.80
    if is_west:
        add_clock_dial(m, 0.0, ty + 8.2, 67.2, 0.0, 1.0, dial_r, mats, lod)
        add_clock_dial(m, 8.2, ty, 67.2, 1.0, 0.0, dial_r, mats, lod)
        add_clock_dial(m, -8.2, ty, 67.2, -1.0, 0.0, dial_r, mats, lod)
    else:
        add_clock_dial(m, 0.0, ty - 8.2, 67.2, 0.0, -1.0, dial_r, mats, lod)

    # Upper stepped baroque lantern stage (z = 76.2 .. 86.5 m)
    m.block(0.0, ty, 76.2, 11.4, 11.4, 5.2, granite)
    m.block(0.0, ty, 81.4, 12.2, 12.2, 0.85, trim)
    section(m, 0.0, ty, [(82.2, 4.9), (86.8, 4.6), (87.4, 5.1)], granite, (12, 8, 6)[lod])
    # Dark arched openings around upper lantern
    if lod < 2:
        for k in range(4):
            a = k * math.tau / 4.0
            m.block(4.5 * math.cos(a), ty + 4.5 * math.sin(a), 82.6, 1.6, 1.6, 3.8, win)

    # Ribbed cupola dome (z = 87.2 .. 92.8 m)
    add_cupola(m, 0.0, ty, 87.2, 4.45, 5.6, trim, lod, ogive=0.88)

    # Iconic 5.5 m verdigris-copper Liver Bird reaching 98.2 m!
    add_liver_bird(m, 0.0, ty, 92.6, 1.0 if is_west else -1.0, mats, lod)


def build(m, lod):
    mats = make_materials()
    granite = mats["granite"]
    dark_g = mats["granite_dark"]
    trim = mats["trim"]
    roof = mats["roof"]
    win = mats["win"]

    # =========================================================================
    # 1. MAIN 13-STOREY EDWARDIAN BAROQUE BODY (X in [-25,+25], Y in [-46.5,+40.5])
    # =========================================================================
    # Deep quay footings + rusticated 2-storey plinth base (z = -11 .. +9.5 m)
    m.block(0.0, -3.0, BASE, 51.0, 87.5, -BASE + 1.0, dark_g)
    m.block(0.0, -3.0, 1.0, 50.4, 86.8, 8.5, dark_g)
    m.block(0.0, -3.0, 9.5, 51.6, 88.0, 1.1, trim)

    # Main 9-storey granite office body (z = 10.6 .. 43.5 m)
    m.block(0.0, -3.0, 10.6, 49.4, 85.4, 32.9, granite)
    # Heavy baroque upper entablature & cornice band (z = 43.5 .. 45.2 m)
    m.block(0.0, -3.0, 43.5, 51.6, 87.6, 1.6, trim)
    # Recessed attic/mansard storeys (z = 45.1 .. 50.9 m)
    m.block(0.0, -3.0, 45.1, 47.6, 83.0, 5.8, granite)
    m.block(0.0, -3.0, 50.6, 48.8, 84.2, 0.7, trim)
    # Dark hipped slate roof cap spanning between the two clock towers (z = 50.9 .. 54.5 m)
    m.block(0.0, -3.0, 51.0, 45.0, 76.0, 3.6, roof, top=(34.0, 62.0))

    # =========================================================================
    # 2. FOUR PROJECTING CORNER PAVILIONS + CORNER DOMES (exact OSM bays!)
    # =========================================================================
    # Riverfront NW/SW corners (Y=+30.0) & Inland NE/SE corners (Y=-37.0)
    for sx in (-1, 1):
        for py in (-37.0, 30.0):
            # Projecting side wing matching OSM X=±27.6
            m.block(sx * 24.4, py, BASE, 6.4, 15.8, -BASE + 45.1, granite)
            m.block(sx * 24.4, py, 43.5, 7.2, 16.6, 1.6, trim)
            # Corner attic pavilion rising above main cornice (z = 45.1 .. 58.0 m)
            px = sx * 20.6
            m.block(px, py, 45.1, 12.6, 13.4, 12.2, granite)
            m.block(px, py, 57.1, 13.4, 14.2, 0.95, trim)
            # Iconic Baroque corner dome/cupola (z = 58.0 .. 65.2 m)
            add_cupola(m, px, py, 58.0, 5.4, 6.8, trim, lod, ogive=0.85)

    # Central projecting West (Mersey +Y) semicircular entrance bay (Y = +40..+48.8)
    section(m, 0.0, 40.5, [(BASE, 8.2), (9.5, 8.2), (43.5, 7.6)], granite, (16, 10, 6)[lod])
    section(m, 0.0, 40.5, [(43.5, 8.2), (45.2, 8.2)], trim, (16, 10, 6)[lod])
    # Grand arched upper gable pediment framing West & East clock tower bases
    for ty, sy in ((35.8, 1), (-42.2, -1)):
        m.block(0.0, ty, 1.0, 21.5, 9.6, 48.0, granite)
        m.block(0.0, ty, 49.0, 21.5, 9.6, 6.5, trim, top=(12.0, 9.6))
        # Large arched central window + lower tiers below each clock tower
        if lod < 2:
            m.block(0.0, ty + sy * 4.85, 34.0, 7.6, 0.45, 9.5, win)
            for r in range(6):
                wz = 11.5 + r * 3.6
                for xw in (-5.0, 0.0, 5.0):
                    m.block(xw, ty + sy * 4.85, wz, 2.4, 0.40, 2.3, win)

    # =========================================================================
    # 3. REGULAR EDWARDIAN BAROQUE WINDOW GRID & PILASTERS (LOD0/LOD1)
    # =========================================================================
    if lod < 2:
        step_x = 1 if lod == 0 else 2
        # Long N (+X) & S (-X) facades along Y in [-26, +18]
        for sx in (-1, 1):
            fx = sx * 24.85
            for r in range(8):
                wz = 12.0 + r * 3.85
                for y_w in range(-24, 21, 5 * step_x):
                    m.block(fx, y_w, wz, 0.35, 2.2, 2.4, win)
            # Vertical granite pilasters between window bays (LOD0)
            if lod == 0:
                for y_p in range(-27, 24, 10):
                    m.block(fx, y_p, 10.6, 0.85, 1.4, 33.0, trim)
        # West (+Y) & East (-Y) end facades
        for sy, fy in ((1, 40.2), (-1, -46.2)):
            for r in range(8):
                wz = 12.0 + r * 3.85
                for x_w in (-21.0, -15.5, -10.5, 10.5, 15.5, 21.0)[::step_x]:
                    m.block(x_w, fy, wz, 2.2, 0.35, 2.4, win)

    # =========================================================================
    # 4. TWIN 98.2 m CLOCK TOWERS & VERDIGRIS-COPPER LIVER BIRDS
    # =========================================================================
    add_clock_tower(m, 27.5, True, mats, lod)    # West (Mersey) tower: 3 dials + Bella
    add_clock_tower(m, -32.5, False, mats, lod)  # East (inland) tower: 1 dial + Bertie


if __name__ == "__main__":
    export("royal-liver-building", SIZE, build, grade=(0.0, 0.0))
