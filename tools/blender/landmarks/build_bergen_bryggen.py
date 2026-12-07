"""Bryggen (Hanseatic Wharf), Bergen (spec 0010 R15, denmark-norway-1944).

Historic Hanseatic League timber wharf lining the eastern quay of Vaagen harbour in Bergen
(rebuilt after the 1702 fire on medieval double-tenement plots, 'Bryggens gaarder').
Famous rhythmic row of narrow, steep-gabled wooden warehouse-and-merchant tenements painted
in Falu red, warm ochre yellow, burnt rust/orange and weathered cream/off-white, separated
by narrow shaded passages running back perpendicular to the waterfront quay.

Mid-1944 state: the entire historic wooden wharf stood along Vaagen (the devastating fire
that destroyed the northern half of Bryggen occurred in July 1955, 11 years after our date).
The 20 April 1944 ST Voorbode explosion at Festningskaien ~250 m NW shattered windows and
stripped roof tiles on the NW tenements nearest Bergenhus (represented by two darkened,
stripped-tile roof patches on the outermost NW gable bays). Plain exterior (no flags).

OSM anchor: relation/7176196 ('Bryggen') in the pinned Norway extract
(norway-261204.osm.pbf), 7,278.9 m2, oriented envelope 196.811 x 46.759 m, +X bearing
304.9335 deg (+X NW along Vaagen toward Bergenhus, +Y SW facing Vaagen harbourfront quay
at y = +23.38 m, -Y NE inland toward Oevregaten / Mount Floeyen).

Height source: scandes-south-1944 (50 m Copernicus GLO-30 mountain patch; centre = 0.50 m
MSL, ring = 0.00..2.91 m MSL). Uses ground_fit = "max_skirt" with dark stone quay footings
descending to -6.0 m.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (196.811, 46.759)
BASE = -6.0


def make_materials():
    return {
        # Iconic Bryggen painted timber clapboard palette (bryggen_4.jpg, noon-calibrated)
        "red": material("BryggenFaluRed", (0.28, 0.062, 0.042), 0.88),
        "ochre": material("BryggenOchre", (0.48, 0.32, 0.085), 0.86),
        "rust": material("BryggenBurntRust", (0.37, 0.135, 0.052), 0.88),
        "cream": material("BryggenCreamWood", (0.46, 0.44, 0.40), 0.84),
        "dark_wood": material("BryggenDarkTimber", (0.15, 0.095, 0.062), 0.90),
        # Terracotta clay-tile steep pitched roofs + weathered dark tile + April 1944 NW blast-scarred roof
        "tile": material("BryggenClayTile", (0.26, 0.10, 0.058), 0.86),
        "tile_dark": material("BryggenDarkTile", (0.14, 0.075, 0.055), 0.88),
        "slate": material("BryggenSlate", (0.11, 0.12, 0.13), 0.82),
        "blast": material("BryggenBlastRoof", (0.09, 0.075, 0.065), 0.94),
        # Stone quay foundation, crisp white window frames, dark glazed panes
        "quay": material("BryggenQuayStone", (0.17, 0.17, 0.17), 0.92),
        "frame": material("BryggenTrimWhite", (0.56, 0.55, 0.53), 0.80),
        "glass": material("BryggenWindow", (0.04, 0.05, 0.065), 0.28),
    }


def add_gable_house(m, cx, y_back, y_front, width, h_eave, h_ridge, wall_mat, roof_mat, mats, lod, front_detail=True):
    """One narrow steep-gabled Hanseatic timber wharf block running perpendicular to the quay (along Y)."""
    depth = y_front - y_back
    cy = 0.5 * (y_back + y_front)
    quay = mats["quay"]
    frame = mats["frame"]
    glass = mats["glass"]

    # Stone quay foundation down to BASE = -6.0 m
    m.block(cx, cy, BASE, width, depth, -BASE + 0.4, quay)
    # Main timber warehouse body (z = 0.4..h_eave)
    m.block(cx, cy, 0.4, width, depth, h_eave - 0.4, wall_mat)
    # Steep pitched gable roof running along Y (triangular gable faces +Y harbour & -Y rear)
    # Using a tapered block (full width at eave -> crisp narrow ridge along Y!)
    m.block(cx, cy, h_eave, width + 0.25, depth + 0.10, h_ridge - h_eave, roof_mat, top=(0.35, depth + 0.10))
    # Painted timber triangular gable end walls slightly proud of roof end face (bryggen_4.jpg!)
    m.block(cx, y_front - 0.02, h_eave, width - 0.12, 0.26, h_ridge - h_eave - 0.22, wall_mat, top=(0.28, 0.26))
    m.block(cx, y_back + 0.02, h_eave, width - 0.12, 0.26, h_ridge - h_eave - 0.22, wall_mat, top=(0.28, 0.26))

    if front_detail and lod < 2:
        # Waterfront (+Y) Hanseatic facade: dark ground-floor doorway/shop + 2 upper window rows + attic hatch
        m.block(cx, y_front + 0.08, 0.6, width * 0.52, 0.22, 2.5, glass)
        n_win = 3 if width >= 6.8 else 2
        for fl_z in (4.0, 6.9):
            if fl_z + 1.5 > h_eave:
                continue
            for wi in range(n_win):
                wx = cx - width * 0.34 + (wi + 0.5) * (width * 0.68 / n_win)
                if lod == 0:
                    m.block(wx, y_front + 0.08, fl_z, 1.05, 0.18, 1.55, frame)
                m.block(wx, y_front + 0.12, fl_z + 0.12, 0.80, 0.18, 1.30, glass)
        # Attic loading hoist/window in the steep gable triangle
        if lod == 0:
            m.block(cx, y_front + 0.12, h_eave + 0.8, 1.15, 0.20, 1.6, frame)
            m.block(cx, y_front + 0.16, h_eave + 0.92, 0.88, 0.20, 1.32, glass)


def build(m, lod):
    mats = make_materials()
    palette = [
        mats["red"], mats["ochre"], mats["rust"], mats["cream"],
        mats["red"], mats["rust"], mats["ochre"], mats["cream"],
    ]
    roofs = [mats["tile"], mats["tile_dark"], mats["tile"], mats["slate"]]

    # =========================================================================
    # 1. MAIN WATERFRONT HANSEATIC WHARF ROWS (x = -89.0..+80.4, y_front = +23.38)
    #    Matches the exact straight SW harbourfront edge & stepped NE inland edge
    #    of relation/7176196! 21 narrow gabled timber tenements separated by
    #    authentic narrow alleys (~0.8..1.2 m) and inner courtyard breaks.
    # =========================================================================
    # Compute back-edge y_back(x) tracking the exact OSM NE inland polygon boundary
    def osm_y_back(x):
        if x < -57.7:
            return -19.2
        if x < -27.7:
            return -19.5
        if x < 6.6:
            # Linear slope from (-27.7, -18.7) to (6.6, -15.8)
            t = (x - (-27.7)) / (6.6 - (-27.7))
            return -18.7 + t * (-15.8 - (-18.7))
        if x < 59.5:
            t = (x - 6.6) / (59.5 - 6.6)
            return -15.8 + t * (-12.8 - (-15.8))
        return -19.0

    # 21 distinct Hanseatic tenements along x = -88.6..+80.2 (each ~7.4..7.8 m wide + narrow passage)
    n_rows = 21
    x_start, x_end = -88.8, 80.2
    step = (x_end - x_start) / n_rows

    # Deterministic height variation matching Bryggen's organic rhythmic skyline (bryggen_4.jpg)
    eave_var = [9.2, 8.6, 9.6, 8.8, 9.4, 8.4, 9.1, 8.8, 9.8, 9.0, 8.5,
                9.3, 8.7, 9.5, 8.9, 9.2, 8.6, 9.4, 8.8, 8.5, 8.9]
    ridge_add = [5.2, 4.6, 5.5, 4.8, 5.0, 4.4, 5.1, 4.7, 5.4, 4.9, 4.5,
                 5.2, 4.6, 5.3, 4.8, 5.0, 4.6, 5.2, 4.7, 4.4, 4.8]

    for i in range(n_rows):
        cx = x_start + (i + 0.5) * step
        w = step - 0.65  # ~7.4 m tenement with 0.65 m shadowed passage gap
        yb = osm_y_back(cx)
        yf = 23.35
        h_e = eave_var[i]
        h_r = h_e + ridge_add[i]
        w_mat = palette[i % len(palette)]
        # Outermost NW tenements (i >= 19, nearest Festningskaien) carry subtle April 1944 roof blast scarring
        r_mat = mats["blast"] if i >= 19 else roofs[i % len(roofs)]

        # Front waterfront gable house (y = +3.5..+23.35, 19.85 m deep)
        add_gable_house(m, cx, 3.8, yf, w, h_e, h_r, w_mat, r_mat, mats, lod, front_detail=True)

        # Rear inland warehouse extension along the same tenement plot (leaving narrow inner court break)
        # Skip inner courtyard slot around x = -74..-38, y = +3..+7 (matches OSM inner ring 4!)
        y_rear_front = 1.8 if (-74.0 < cx < -37.0) else 3.9
        rear_w_mat = mats["dark_wood"] if (i % 3 == 0) else w_mat
        rear_r_mat = mats["blast"] if i >= 19 else roofs[(i + 1) % len(roofs)]
        add_gable_house(m, cx, yb, y_rear_front, w, h_e - 0.8, h_r - 1.1,
                        rear_w_mat, rear_r_mat, mats, lod, front_detail=False)

    # =========================================================================
    # 2. SE CORNER BRICK/TIMBER WHARF EXTENSION (x = -97.8..-89.0, y = -17.5..+12.0)
    #    Fills the exact SE triangular/stepped end of relation/7176196!
    # =========================================================================
    add_gable_house(m, -93.4, -15.5, 4.5, 8.2, 9.6, 15.0, mats["rust"], mats["slate"], mats, lod, front_detail=True)

    # =========================================================================
    # 3. NW END WHARF TENEMENTS TOWARD DREGGEN & BERGENHUS (x = +80.4..+96.8, y = -18.5..+14.0)
    #    Fills the exact tapered NW end of relation/7176196 (April 1944 blast-scarred roofs)
    # =========================================================================
    add_gable_house(m, 84.4, -18.2, 11.2, 7.2, 8.6, 13.0, mats["red"], mats["blast"], mats, lod, front_detail=True)
    add_gable_house(m, 92.2, -15.5, 2.2, 7.6, 8.4, 12.6, mats["ochre"], mats["blast"], mats, lod, front_detail=True)
    # Rear NE corner fill (x = +61..+80, y = -22.5..-17.5) matching OSM back step
    m.block(70.5, -19.8, BASE, 18.0, 5.2, -BASE + 7.6, mats["dark_wood"])
    m.block(70.5, -19.8, 7.6, 18.2, 5.4, 3.2, mats["tile_dark"], top=(18.2, 0.35))


if __name__ == "__main__":
    export("bergen-bryggen", SIZE, build)
