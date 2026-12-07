"""Haakon's Hall (Haakonshallen), Bergenhus Fortress, Bergen (spec 0010 R15, denmark-norway-1944).

Medieval royal stone ceremonial hall built 1247-1261 by King Haakon IV Haakonsson
(~37.0 x 16.4 m main hall, ~23.5 m stone gables), standing on the Holmen headland at
Bergenhus overlooking Vaagen harbour.

Mid-1944 state (post-20 April 1944 Vaagen explosion): on 20 April 1944 the German
ammunition trawler ST Voorbode exploded at Festningskaien ~150 m from Bergenhus,
completely blowing off Haakon's Hall's steep timber roof and gutting the interior by
fire. In mid-1944 (before the 1957-61 restoration) the hall stood as a stark, roofless,
fire-darkened weathered grey-stone shell with its two tall triangular stone end gables
standing open against the sky, shattered Gothic lancet window openings, and charred
rubble inside. Plain exterior (no flags or banners).

OSM anchor: way/26249100 ('Haakonshallen') in the pinned Norway extract
(norway-261204.osm.pbf), 702.0 m2, oriented envelope 42.711 x 27.726 m, +X bearing
313.2033 deg (+X NW along main hall axis, +Y SW facing Vaagen harbour, -Y NE landward
stair wing).

Height source: scandes-south-1944 (50 m Copernicus GLO-30 mountain patch; centre = 7.28 m
MSL, ring = 5.50..7.65 m MSL, 2.15 m span). Uses ground_fit = "max_skirt" with flared
weathered stone foundation to -10.0 m.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (42.711, 27.726)
BASE = -10.0


def make_materials():
    return {
        # Weathered medieval grey-brown Bergen gneiss & rubble stone (bergenhus_1/4.jpg; noon-calibrated)
        "stone": material("HakonGreyStone", (0.20, 0.185, 0.165), 0.91),
        "stone_dark": material("HakonFoundation", (0.14, 0.135, 0.125), 0.93),
        # Dressed weathered soapstone window jambs, quoins and gable coping
        "soapstone": material("HakonSoapstone", (0.29, 0.28, 0.26), 0.86),
        # Fire-darkened interior masonry & charred roof-beam rubble from 20 April 1944 blast
        "soot": material("HakonSootWall", (0.12, 0.11, 0.10), 0.95),
        "rubble": material("HakonCharredRubble", (0.09, 0.08, 0.07), 0.96),
        "timber": material("HakonCharredBeam", (0.07, 0.055, 0.045), 0.94),
        "void": material("HakonOpenWindow", (0.03, 0.03, 0.035), 0.95),
    }


def add_stone_gable(m, x_mid, thick, y0, y1, z_eave, z_peak, mat, trim, lod):
    """Standing smooth triangular medieval stone end gable rising above the roofless eaves."""
    w_tot = y1 - y0
    cy = 0.5 * (y0 + y1)
    h = z_peak - z_eave
    # Clean smooth triangular stone gable prism (real Haakonshallen has straight raked stone gables)
    m.block(x_mid, cy, z_eave, thick, w_tot, h, mat, top=(thick, 0.55))
    if lod < 2:
        # Dressed pale soapstone triangular outer coping rim slightly proud of the masonry
        m.block(x_mid, cy, z_eave, thick + 0.16, w_tot + 0.25, 0.55, trim)
        m.block(x_mid, cy, z_peak - 0.5, thick + 0.16, 0.95, 0.55, trim, top=(thick + 0.16, 0.45))


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    sdark = mats["stone_dark"]
    soap = mats["soapstone"]
    soot = mats["soot"]
    rubble = mats["rubble"]
    timber = mats["timber"]
    void = mats["void"]

    # =========================================================================
    # 1. MAIN MEDIEVAL ROYAL HALL (x = -15.55..+21.35 -> L=36.90 m, y = -2.68..+13.86 -> W=16.54 m)
    #    Mid-1944 state: hollow roofless stone shell after 20 April 1944 Vaagen explosion
    # =========================================================================
    hx0, hx1 = -15.55, 21.35
    hy0, hy1 = -2.68, 13.86
    hcx, hcy = 0.5 * (hx0 + hx1), 0.5 * (hy0 + hy1)
    hl, hw = hx1 - hx0, hy1 - hy0
    wt = 1.85  # thick medieval masonry walls
    z_eave = 13.2
    z_peak = 23.2

    # Flared stone basement/plinth down to BASE = -10.0 m
    m.block(hcx, hcy, BASE, hl + 1.2, hw + 1.2, -BASE + 2.2, sdark, top=(hl + 0.2, hw + 0.2))
    # Charred rubble & fallen slate debris floor inside the gutted shell (z = 2.2..3.0 m)
    m.block(hcx, hcy, 2.0, hl - 2.0 * wt + 0.4, hw - 2.0 * wt + 0.4, 1.2, rubble)
    if lod == 0:
        # Irregular rubble mounds inside the roofless hall (visible from above!)
        m.block(-4.0, hcy + 1.2, 2.8, 10.5, 6.2, 1.8, rubble, top=(5.0, 2.5))
        m.block(10.5, hcy - 1.0, 2.8, 11.0, 7.0, 2.1, rubble, top=(4.5, 3.0))

    # Four thick exterior masonry walls forming a true hollow roofless shell (z = 2.2..z_eave)
    # South-west harbourfront long wall (+Y = +13.86)
    m.block(hcx, hy1 - wt * 0.5, 2.2, hl, wt, z_eave - 2.2, stone)
    m.block(hcx, hy1 - wt + 0.12, 2.8, hl - 2.0 * wt, 0.28, z_eave - 3.2, soot)
    # North-east landward long wall (-Y = -2.68)
    m.block(hcx, hy0 + wt * 0.5, 2.2, hl, wt, z_eave - 2.2, stone)
    m.block(hcx, hy0 + wt - 0.12, 2.8, hl - 2.0 * wt, 0.28, z_eave - 3.2, soot)
    # North-west end wall (+X = +21.35) & standing tall triangular stone gable (up to 23.2 m)
    m.block(hx1 - wt * 0.5, hcy, 2.2, wt, hw, z_eave - 2.2, stone)
    m.block(hx1 - wt + 0.12, hcy, 2.8, 0.28, hw - 2.0 * wt, z_eave - 3.2, soot)
    add_stone_gable(m, hx1 - wt * 0.5, wt, hy0, hy1, z_eave, z_peak, stone, soap, lod)
    # South-east end wall (-X = -15.55) & standing tall triangular stone gable (slightly blast-notched)
    m.block(hx0 + wt * 0.5, hcy, 2.2, wt, hw, z_eave - 2.2, stone)
    m.block(hx0 + wt - 0.12, hcy, 2.8, 0.28, hw - 2.0 * wt, z_eave - 3.2, soot)
    add_stone_gable(m, hx0 + wt * 0.5, wt, hy0, hy1, z_eave, z_peak - 1.2, stone, soap, lod)

    # Tall Gothic pointed-arch lancet windows on harbourfront (+Y) & landward (-Y) walls (bergenhus_1.jpg: 5 bays!)
    if lod < 2:
        for wx in (-9.0, -2.8, 3.4, 9.6, 15.8):
            for wy_face, sgn in ((hy1, 1.0), (hy0, -1.0)):
                # Dressed pale soapstone Gothic surround & dark open blast-shattered window void
                m.block(wx, wy_face + sgn * 0.08, 6.2, 2.45, 0.30, 5.2, soap)
                m.block(wx, wy_face + sgn * 0.14, 6.5, 1.85, 0.32, 4.6, void)
                if lod == 0:
                    # Pointed Gothic arch head + lower cellar loop
                    m.block(wx, wy_face + sgn * 0.14, 11.1, 1.85, 0.32, 0.95, void, top=(0.35, 0.32))
                    m.block(wx, wy_face + sgn * 0.10, 2.6, 0.95, 0.28, 1.8, void)
        # Tall triplet Gothic gable window in both NW (+X) and SE (-X) stone gables
        for gx, sgn in ((hx1, 1.0), (hx0, -1.0)):
            m.block(gx + sgn * 0.08, hcy, 7.2, 0.30, 4.4, 7.6, soap)
            m.block(gx + sgn * 0.14, hcy, 7.5, 0.32, 3.5, 6.8, void)
            if lod == 0:
                m.block(gx + sgn * 0.14, hcy, 14.3, 0.32, 3.5, 1.6, void, top=(0.32, 0.5))
                # Corner dressed soapstone quoins on all four corners
                for cy_q in (hy0 + 0.45, hy1 - 0.45):
                    m.block(gx, cy_q, 2.2, 1.0, 1.0, z_eave - 2.2, soap)

    # Surviving charred transverse timber tie-beams & broken wall-head coping (mid-1944 gutted roof)
    if lod == 0:
        for bx in (-7.5, 1.5, 11.5):
            m.block(bx, hcy, z_eave - 0.6, 0.45, hw - 1.2, 0.45, timber)
        # Scorched stone cornice/wall-top coping along both long eaves
        m.block(hcx, hy1 - wt * 0.5, z_eave, hl, wt + 0.18, 0.42, soot)
        m.block(hcx, hy0 + wt * 0.5, z_eave, hl, wt + 0.18, 0.42, soot)

    # =========================================================================
    # 2. SE ENTRANCE FOREBUILDING (-X: x = -21.35..-15.55, y = +5.6..+12.4, roofless stone annex)
    # =========================================================================
    m.block(-18.45, 9.0, BASE, 6.4, 7.4, -BASE + 2.0, sdark, top=(5.9, 6.9))
    m.block(-18.45, 9.0, 2.0, 5.8, 6.8, 6.8, stone)
    m.block(-18.45, 9.0, 8.8, 4.4, 5.4, 0.3, rubble)  # blast-stripped open top
    if lod < 2:
        m.block(-21.40, 9.0, 2.2, 0.32, 2.2, 4.2, void)

    # =========================================================================
    # 3. NE LANDWARD STONE STAIR / BUTTRESS WING (-Y: x = -12.3..-6.4, y = -13.86..-2.68)
    # =========================================================================
    m.block(-9.35, -8.27, BASE, 6.4, 11.8, -BASE + 2.0, sdark, top=(6.0, 11.3))
    m.block(-9.35, -8.27, 2.0, 5.9, 11.2, 7.6, stone)
    m.block(-9.35, -8.27, 9.6, 4.8, 9.8, 0.35, soot)  # blast-damaged flat/open stair head


if __name__ == "__main__":
    export("bergen-hakonshallen", SIZE, build)
