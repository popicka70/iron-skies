"""Rosenkrantz Tower (Rosenkrantztaarnet), Bergenhus Fortress, Bergen (spec 0010 R15, denmark-norway-1944).

Medieval royal keep built in the 1270s by King Magnus Lagaboete and substantially enlarged
and fortified in the 1560s by Governor Erik Rosenkrantz (~21.0 x 13.7 m stone keep and
harbourfront annex, ~23.5 m tall battlemented dressed-stone tower overlooking Vaagen).

Mid-1944 state (post-20 April 1944 Vaagen explosion): the 20 April 1944 explosion of the
ammunition vessel ST Voorbode at Festningskaien ripped the pitched timber roof off
Rosenkrantz Tower and gutted its upper wooden floors, leaving the massive rubble-and-
soapstone rectangular keep and battlemented stone parapet standing roofless and soot-
scarred over Vaagen harbour (restored post-war 1945-66). Plain exterior (no flags).

OSM anchor: way/487618640 ('Rosenkrantztaarnet') in the pinned Norway extract
(norway-261204.osm.pbf), 260.3 m2, oriented envelope 21.004 x 13.730 m, +X bearing
208.8530 deg (+X SSW toward Vaagen harbourfront, +Y ESE toward Bryggen, -Y WNW toward
Kommandantboligen & Haakonshallen).

Height source: scandes-south-1944 (50 m Copernicus GLO-30 mountain patch; centre = 2.67 m
MSL, ring = 1.88..3.66 m MSL). Uses ground_fit = "max_skirt" with battered stone harbour
footings to -10.0 m.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (21.004, 13.730)
BASE = -10.0


def make_materials():
    return {
        # Weathered multi-tone Bergen gneiss rubble masonry (bergenhus_4.jpg; noon-calibrated)
        "stone": material("RosenkrantzStone", (0.20, 0.185, 0.165), 0.91),
        "stone_dark": material("RosenkrantzBase", (0.14, 0.135, 0.125), 0.93),
        # Dressed weathered soapstone upper parapet band, corner quoins & window arches (bergenhus_3/4.jpg!)
        "soapstone": material("RosenkrantzSoapstone", (0.30, 0.29, 0.27), 0.86),
        # Fire-scorched open roof deck & damaged battlements (post-20 April 1944 explosion)
        "soot": material("RosenkrantzSoot", (0.12, 0.11, 0.10), 0.95),
        "rubble": material("RosenkrantzRubble", (0.09, 0.08, 0.075), 0.96),
        "void": material("RosenkrantzWindow", (0.03, 0.03, 0.035), 0.95),
    }


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    sdark = mats["stone_dark"]
    soap = mats["soapstone"]
    soot = mats["soot"]
    rubble = mats["rubble"]
    void = mats["void"]

    # =========================================================================
    # 1. MAIN RECTANGULAR KEEP (x = -10.4..+10.4 -> 20.8 m, y = -3.1..+6.86 -> 9.96 m, H = 22.8 m)
    #    Matches way/487618640 exact L-stepped footprint!
    # =========================================================================
    kx0, kx1 = -10.4, 10.4
    ky0, ky1 = -3.1, 6.86
    kcx, kcy = 0.0, 0.5 * (ky0 + ky1)
    kl, kw = kx1 - kx0, ky1 - ky0
    z_top = 20.6
    z_para = 22.8

    # Battered stone foundation down to BASE = -10.0 m
    m.block(kcx, kcy, BASE, kl + 0.4, kw + 0.4, -BASE + 2.5, sdark, top=(kl + 0.1, kw + 0.1))
    # Main slightly battered rubble-stone tower shaft (z = 2.5..20.6 m)
    m.block(kcx, kcy, 2.5, kl, kw, z_top - 2.5, stone, top=(kl - 0.4, kw - 0.3))

    # Dressed pale-grey soapstone upper cornice band & battlemented parapet (bergenhus_3/4.jpg!)
    # Hollow roofless top: recessed charred interior deck inside the parapet (post-20 April 1944!)
    m.block(kcx, kcy, z_top, kl - 0.1, kw - 0.1, 0.65, soap)
    m.block(kcx, kcy, z_top + 0.45, kl - 2.6, kw - 2.4, 0.4, rubble)
    # Perimeter parapet walls around the open gutted top (with blast-chipped gaps on harbourfront +X)
    pw = 1.15
    # -X (landward NNE) & +-Y parapet walls
    m.block(kx0 + pw * 0.5 + 0.2, kcy, z_top + 0.65, pw, kw - 0.4, z_para - z_top - 0.65, soap)
    m.block(kcx, ky1 - pw * 0.5 - 0.15, z_top + 0.65, kl - 0.4, pw, z_para - z_top - 0.65, soap)
    m.block(kcx, ky0 + pw * 0.5 + 0.15, z_top + 0.65, kl - 0.4, pw, z_para - z_top - 0.65, soap)
    # +X (harbourfront SSW facing Vaagen explosion): partially breached/soot-darkened parapet
    m.block(kx1 - pw * 0.5 - 0.2, kcy - 2.8, z_top + 0.65, pw, 3.8, 1.55, soap)
    m.block(kx1 - pw * 0.5 - 0.2, kcy + 2.8, z_top + 0.65, pw, 3.6, 1.45, soot)
    # Crenellations / merlons along long sides (bergenhus_4.jpg!)
    if lod < 2:
        for mx in (-8.2, -3.2, 1.8, 6.8):
            m.block(mx, ky1 - pw * 0.5 - 0.15, z_para, 2.8, pw, 0.85, soap)
            m.block(mx, ky0 + pw * 0.5 + 0.15, z_para, 2.8, pw, 0.85, soap)

    # Dressed pale-grey soapstone corner quoins & paired arched Renaissance/Gothic windows (bergenhus_3/4.jpg!)
    if lod < 2:
        for qx in (kx0 + 0.65, kx1 - 0.65):
            for qy in (ky0 + 0.65, ky1 - 0.65):
                m.block(qx, qy, 2.5, 1.1, 1.1, z_top - 2.5, soap)
        # Tall arched windows on the main ESE (+Y) & WNW (-Y) faces (3 storeys)
        for wy_face, sgn in ((ky1 - 0.15, 1.0), (ky0 + 0.15, -1.0)):
            for wx in (-5.5, 0.0, 5.5):
                # Upper gallery tall arrow-slit/arched openings
                m.block(wx, wy_face + sgn * 0.08, 15.8, 1.8, 0.30, 3.6, soap)
                m.block(wx, wy_face + sgn * 0.14, 16.0, 1.2, 0.32, 3.1, void)
                # Middle royal chamber arched mullioned windows
                m.block(wx, wy_face + sgn * 0.08, 9.8, 2.2, 0.30, 3.8, soap)
                m.block(wx, wy_face + sgn * 0.14, 10.0, 1.55, 0.32, 3.2, void)
                if lod == 0:
                    m.block(wx, wy_face + sgn * 0.12, 4.6, 1.1, 0.28, 1.6, void)
        # SSW harbourfront (+X) & NNE (-X) end windows
        for gx, sgn in ((kx1 - 0.2, 1.0), (kx0 + 0.2, -1.0)):
            for wy in (kcy - 2.2, kcy + 2.2):
                m.block(gx + sgn * 0.08, wy, 15.6, 0.30, 1.7, 3.5, soap)
                m.block(gx + sgn * 0.14, wy, 15.8, 0.32, 1.1, 3.0, void)
                m.block(gx + sgn * 0.08, wy, 9.8, 0.30, 2.0, 3.6, soap)
                m.block(gx + sgn * 0.14, wy, 10.0, 0.32, 1.4, 3.0, void)

    # =========================================================================
    # 2. SW HARBOURFRONT LOWER FORTIFIED ANNEX (x = -1.2..+10.4, y = -6.86..-3.1, H = 12.2 m)
    #    Fills the exact SW bastion/stair projection of way/487618640!
    # =========================================================================
    ax0, ax1 = -1.2, 10.4
    ay0, ay1 = -6.86, -3.1
    acx, acy = 0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1)
    al, aw = ax1 - ax0, ay1 - ay0
    m.block(acx, acy, BASE, al + 0.3, aw + 0.3, -BASE + 2.4, sdark, top=(al + 0.1, aw + 0.1))
    m.block(acx, acy, 2.4, al, aw, 9.8, stone)
    m.block(acx, acy, 12.2, al - 0.6, aw - 0.6, 0.5, soot)  # blast-damaged parapet terrace
    # Tapered NW spur wall connecting annex to main tower (x = -9.9..-1.2, y = -5.3..-3.1)
    m.block(-5.5, -4.1, BASE, 8.6, 2.4, -BASE + 2.4, sdark)
    m.block(-5.5, -4.1, 2.4, 8.4, 2.2, 7.2, stone)


if __name__ == "__main__":
    export("bergen-rosenkrantz-tower", SIZE, build)
