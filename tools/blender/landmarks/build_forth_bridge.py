"""Forth Bridge, Firth of Forth, Scotland (spec 0010 R19, scotland-north-england-1944).

Sir John Fowler and Sir Benjamin Baker's 1890 double-cantilever railway bridge
carrying the East Coast Main Line across the Firth of Forth between South
Queensferry and North Queensferry (Fife). Total length ~2,467 m (2,430 m
between OSM abutment tips), three monumental 110 m red-oxide steel double
cantilevers (Queensferry, Inchgarvie, Fife), two 521 m main spans (each with
a 107 m hogback lattice suspended span), two massive granite cantilever end
towers, and 15 approach viaduct spans (10 south, 5 north) carrying the double
railway track 46 m above high water. Intact and painted its famous iron-oxide
red in mid-1944 (survived the 16 October 1939 Luftwaffe Firth of Forth raid
undamaged).

OSM anchor: relation/10070597 ("Forth Bridge", man_made=bridge, bridge=cantilever,
start_date=1890, height=110, wikidata=Q275) in the pinned Scotland extract
(scotland-261201.osm.pbf), 55,337.6 m2 multipolygon, oriented envelope
2,430.138 x 41.686 m with +X bearing 345.2661 deg (NNW toward Fife, -X SSE
toward South Queensferry).

Height source: flat europe-1944 samples the 50 m uk-highlands-1944 patch
(0.00 m MSL across the Firth of Forth crossing, rising to 40.8 m at the south
shore and 18.6 m at the north shore); europe-30m-tiles-1944 samples 0.38 m at
the bridge centre. Grade is anchored at (0, 0) on the water datum (0.0 m MSL);
all granite caissons and approach piers extend down to -12.0 m so none floats.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (2430.138, 41.686)
BASE = -12.0
DECK_Z = 46.0
APEX_Z = 110.0
YC = 0.5  # Slight OSM ring lateral offset (Y in [-20.84, +20.84], centre ~+0.5 m)


def make_materials():
    # Deep iron-oxide "Forth Bridge Red" calibrated for midday Godot sun.
    return {
        "oxide": material("ForthBridgeRedOxide", (0.27, 0.068, 0.048), 0.62, 0.28),
        "oxide_dark": material("ForthBridgeRedShadow", (0.175, 0.045, 0.033), 0.68, 0.24),
        "granite": material("ScottishGranite", (0.21, 0.20, 0.185), 0.92),
        "granite_trim": material("GraniteDressing", (0.28, 0.265, 0.24), 0.88),
        "deck": material("RailDeckSteel", (0.085, 0.082, 0.080), 0.84, 0.24),
    }


def lerp(a, b, t):
    return a + (b - a) * t


def add_cantilever_tower(m, x_lo, x_hi, x_tip_s, x_tip_n, mats, lod):
    """Build one complete 110 m double-cantilever tower + both symmetrical arms."""
    oxide = mats["oxide"]
    dark = mats["oxide_dark"]
    granite = mats["granite"]
    gtrim = mats["granite_trim"]

    tube_sides = (6, 4, 4)[lod]
    # Battered transverse half-widths: wide 18.0 m at caissons, tapering to 5.0 m at apex
    hy_bot_tower = 18.0
    hy_top_tower = 5.0
    hy_tip_bot = 5.6
    hy_tip_top = 4.6
    z_pier_top = 6.5
    z_top = APEX_Z - 0.8

    # 1. Four circular Scottish granite caisson piers rising out of the Firth of Forth
    caisson_n = (12, 8, 6)[lod]
    for cx in (x_lo, x_hi):
        for sy in (-1, 1):
            cy = YC + sy * hy_bot_tower
            section(m, cx, cy, [(BASE, 7.6), (z_pier_top - 0.8, 6.8), (z_pier_top, 6.5)],
                    granite, caisson_n)
            if lod < 2:
                section(m, cx, cy, [(z_pier_top - 0.5, 7.1), (z_pier_top + 0.3, 6.9)],
                        gtrim, caisson_n)
        # Transverse tie girder between paired caissons just above water
        m.beam((cx, YC - hy_bot_tower, z_pier_top + 1.0),
               (cx, YC + hy_bot_tower, z_pier_top + 1.0), 2.4, dark, sides=4)

    # 2. Central Tower Frame (4 battered 4.2 m tubular columns + giant X-bracing!)
    for sy in (-1, 1):
        yb = YC + sy * hy_bot_tower
        yt = YC + sy * hy_top_tower
        # Two battered vertical main tubular legs
        m.beam((x_lo, yb, z_pier_top + 0.6), (x_lo, yt, z_top), 4.2, oxide, sides=tube_sides)
        m.beam((x_hi, yb, z_pier_top + 0.6), (x_hi, yt, z_top), 4.2, oxide, sides=tube_sides)
        # Heavy bottom horizontal tube connecting front & back caissons
        m.beam((x_lo, yb, z_pier_top + 1.5), (x_hi, yb, z_pier_top + 1.5), 4.2, oxide, sides=tube_sides)
        # Top chord tube connecting tower peaks
        m.beam((x_lo, yt, z_top), (x_hi, yt, z_top), 3.2, oxide, sides=tube_sides)
        # Giant central diagonal tubular X-struts inside each side of the tower!
        m.beam((x_lo, yb, z_pier_top + 1.8), (x_hi, yt, z_top - 0.8), 3.1, oxide, sides=tube_sides)
        m.beam((x_hi, yb, z_pier_top + 1.8), (x_lo, yt, z_top - 0.8), 3.1, oxide, sides=tube_sides)
        # Internal rail-level support beam across tower
        y_mid = lerp(yb, yt, (DECK_Z - z_pier_top) / (z_top - z_pier_top))
        m.beam((x_lo, y_mid, DECK_Z - 1.2), (x_hi, y_mid, DECK_Z - 1.2), 2.1, dark, sides=4)

    # Transverse portal bracing across the tower (top, upper-mid, deck-level, lower-mid)
    for cx in (x_lo, x_hi):
        for frac, bw in ((1.0, 2.2), (0.68, 1.5), (0.38, 1.6)):
            z_b = lerp(z_pier_top + 1.0, z_top, frac)
            hy_b = lerp(hy_bot_tower, hy_top_tower, frac)
            m.beam((cx, YC - hy_b, z_b), (cx, YC + hy_b, z_b), bw, dark, sides=4)
        # Transverse X-bracing between east and west main legs
        if lod < 2:
            for fa, fb in ((0.38, 0.68), (0.68, 1.0)):
                za, zb = lerp(z_pier_top + 1.0, z_top, fa), lerp(z_pier_top + 1.0, z_top, fb)
                ya, yb_t = lerp(hy_bot_tower, hy_top_tower, fa), lerp(hy_bot_tower, hy_top_tower, fb)
                m.beam((cx, YC - ya, za), (cx, YC + yb_t, zb), 1.15, dark, sides=4)
                m.beam((cx, YC + ya, za), (cx, YC - yb_t, zb), 1.15, dark, sides=4)

    # Top horizontal wind bracing between x_lo and x_hi
    if lod < 2:
        m.beam((x_lo, YC - hy_top_tower, z_top), (x_hi, YC + hy_top_tower, z_top), 1.2, dark, sides=4)
        m.beam((x_hi, YC - hy_top_tower, z_top), (x_lo, YC + hy_top_tower, z_top), 1.2, dark, sides=4)

    # 3. Two Symmetrical Cantilever Arms (each divided into 4 iconic diamond bays!)
    n_bays = 4
    # Progressively shorter bay spacings moving toward the tip (authentic Forth Bridge geometry!)
    bay_t = [0.0, 0.31, 0.58, 0.81, 1.0]

    for x_root, x_tip in ((x_lo, x_tip_s), (x_hi, x_tip_n)):
        # Bottom chord arches gently upward in a concave curve from z=7.5 to z=43.5
        def bot_pt(t, sy):
            x = lerp(x_root, x_tip, t)
            # Authentic concave parabolic arch curve rising steeply near tower, flatter near tip
            z = z_pier_top + 1.2 + (43.5 - (z_pier_top + 1.2)) * (1.0 - (1.0 - t) ** 1.55)
            hy = lerp(hy_bot_tower, hy_tip_bot, t)
            return (x, YC + sy * hy, z)

        # Top tension chord slopes linearly from tower peak (109.2 m) to cantilever tip (57.0 m)
        def top_pt(t, sy):
            x = lerp(x_root, x_tip, t)
            z = lerp(z_top, 57.0, t)
            hy = lerp(hy_top_tower, hy_tip_top, t)
            return (x, YC + sy * hy, z)

        for i in range(n_bays):
            t0, t1 = bay_t[i], bay_t[i + 1]
            # Taper member diameter smoothly from heavy root tubes to slender tip
            d_bot = lerp(4.0, 2.3, 0.5 * (t0 + t1))
            d_top = lerp(3.1, 2.0, 0.5 * (t0 + t1))
            d_diag_c = lerp(2.6, 1.55, 0.5 * (t0 + t1))
            d_diag_t = lerp(2.05, 1.35, 0.5 * (t0 + t1))

            for sy in (-1, 1):
                b0, b1 = bot_pt(t0, sy), bot_pt(t1, sy)
                u0, u1 = top_pt(t0, sy), top_pt(t1, sy)
                # Bottom tubular compression chord & top sloped tension chord
                m.beam(b0, b1, d_bot, oxide, sides=tube_sides)
                m.beam(u0, u1, d_top, oxide, sides=tube_sides)
                # Iconic X-bracing diagonals in every cantilever bay!
                m.beam(b0, u1, d_diag_c, oxide, sides=4)  # compression strut
                m.beam(u0, b1, d_diag_t, oxide, sides=4)  # tension lattice tie

                # Clean internal viaduct trestle piers from curved bottom chord up to rail deck
                if lod < 2 and i > 0 and b0[2] < DECK_Z - 1.5:
                    m.beam((b0[0], b0[1], b0[2]), (b0[0], YC + sy * 4.8, DECK_Z - 0.8), 1.25, dark, sides=4)
                    # Also tie from diagonal node up to deck when node is below deck, or deck to top chord
                    if lod == 0 and u0[2] > DECK_Z + 6.0:
                        m.beam((b0[0], YC + sy * 4.8, DECK_Z + 0.2), (u0[0], u0[1], u0[2]), 0.95, dark, sides=4)

            # End vertical post at cantilever tip (connects to suspended span)
            if i == n_bays - 1:
                for sy in (-1, 1):
                    m.beam(bot_pt(1.0, sy), top_pt(1.0, sy), 1.9, oxide, sides=4)
                # Transverse portal frame at tip
                m.beam(top_pt(1.0, -1), top_pt(1.0, 1), 1.5, dark, sides=4)
                m.beam(bot_pt(1.0, -1), bot_pt(1.0, 1), 1.6, dark, sides=4)

            # Transverse wind bracing between east and west trusses at each bay node
            if lod < 2:
                b1_l, b1_r = bot_pt(t1, -1), bot_pt(t1, 1)
                u1_l, u1_r = top_pt(t1, -1), top_pt(t1, 1)
                m.beam(b1_l, b1_r, 1.4, dark, sides=4)
                m.beam(u1_l, u1_r, 1.2, dark, sides=4)
                if lod == 0:
                    b0_l, b0_r = bot_pt(t0, -1), bot_pt(t0, 1)
                    u0_l, u0_r = top_pt(t0, -1), top_pt(t0, 1)
                    # Horizontal X wind-bracing in bottom and top planes
                    m.beam(b0_l, b1_r, 0.85, dark, sides=4)
                    m.beam(b0_r, b1_l, 0.85, dark, sides=4)
                    m.beam(u0_l, u1_r, 0.75, dark, sides=4)
                    m.beam(u0_r, u1_l, 0.75, dark, sides=4)


def add_suspended_span(m, xa, xb, mats, lod):
    """107 m hogback (curved-top) lattice truss suspended span between cantilevers."""
    oxide = mats["oxide"]
    dark = mats["oxide_dark"]
    hy = 5.0
    z_bot = 43.8
    n_bays = (8, 6, 4)[lod]

    def top_z(t):
        # Gently arched hogback top chord: 55.2 m at ends -> 60.2 m at midspan
        return 55.2 + 5.0 * (1.0 - (2.0 * t - 1.0) ** 2)

    for i in range(n_bays):
        t0, t1 = i / n_bays, (i + 1) / n_bays
        x0, x1 = lerp(xa, xb, t0), lerp(xa, xb, t1)
        zt0, zt1 = top_z(t0), top_z(t1)
        for sy in (-1, 1):
            y = YC + sy * hy
            m.beam((x0, y, z_bot), (x1, y, z_bot), 1.5, oxide, sides=4)
            m.beam((x0, y, zt0), (x1, y, zt1), 1.5, oxide, sides=4)
            m.beam((x0, y, z_bot), (x1, y, zt1), 1.0, oxide, sides=4)
            m.beam((x0, y, zt0), (x1, y, z_bot), 1.0, oxide, sides=4)
            if lod < 2:
                m.beam((x0, y, z_bot), (x0, y, zt0), 0.9, dark, sides=4)
        if lod < 2:
            m.beam((x0, YC - hy, zt0), (x0, YC + hy, zt0), 0.9, dark, sides=4)
            m.beam((x0, YC - hy, z_bot), (x0, YC + hy, z_bot), 1.0, dark, sides=4)


def add_cantilever_end_tower(m, x_pos, mats, lod):
    """Massive tapered Scottish granite cantilever end pier with arched rail portal."""
    granite = mats["granite"]
    gtrim = mats["granite_trim"]

    # Solid lower granite tower from seabed (-12 m) up to rail deck (44.5 m)
    m.block(x_pos, YC, BASE, 18.0, 20.0, -BASE + 44.5, granite, top=(13.0, 15.5))
    # Cornice band at rail level
    m.block(x_pos, YC, 44.0, 14.2, 16.6, 1.4, gtrim)
    # Two flanking granite portal piers rising past the tracks (z = 45.4 .. 59.0 m)
    for sy in (-1, 1):
        m.block(x_pos, YC + sy * 5.6, 45.4, 12.2, 4.2, 13.6, granite, top=(11.4, 3.8))
    # Heavy granite entablature/arch head bridging over the railway portal (z = 59.0 .. 65.0 m)
    m.block(x_pos, YC, 59.0, 12.0, 15.2, 4.6, granite, top=(11.5, 14.8))
    m.block(x_pos, YC, 63.6, 12.8, 16.0, 1.8, gtrim)


def add_approach_viaduct(m, xa, xb, n_spans, mats, lod):
    """Tapered granite viaduct piers + continuous red-oxide lattice approach girders."""
    oxide = mats["oxide"]
    dark = mats["oxide_dark"]
    granite = mats["granite"]
    gtrim = mats["granite_trim"]

    # Steel lattice girders running along both sides under/flanking rail deck (z = 39.2 .. 46.2 m)
    hy = 4.8
    z_lo, z_hi = 39.2, 46.2
    for sy in (-1, 1):
        y = YC + sy * hy
        m.beam((xa, y, z_lo), (xb, y, z_lo), 1.35, oxide, sides=4)
        m.beam((xa, y, z_hi), (xb, y, z_hi), 1.35, oxide, sides=4)
        # Diagonal lattice web along the approach girder
        n_diag = n_spans * (4 if lod == 0 else 2 if lod == 1 else 1)
        for k in range(n_diag):
            x0 = lerp(xa, xb, k / n_diag)
            x1 = lerp(xa, xb, (k + 1) / n_diag)
            m.beam((x0, y, z_lo), (x1, y, z_hi), 0.75, oxide, sides=4)
            if lod < 2:
                m.beam((x0, y, z_hi), (x1, y, z_lo), 0.75, dark, sides=4)

    # Tapered Scottish granite viaduct piers spaced evenly along approach
    for i in range(1, n_spans):
        px = lerp(xa, xb, i / n_spans)
        m.block(px, YC, BASE, 7.2, 14.5, -BASE + 39.5, granite, top=(4.6, 10.6))
        if lod < 2:
            m.block(px, YC, 38.6, 5.4, 11.4, 1.2, gtrim)

    # Solid masonry shore abutment block at the outer shore end
    shore_x = xa if abs(xa) > abs(xb) else xb
    inward = 1.0 if shore_x < 0 else -1.0
    m.block(shore_x + inward * 14.0, YC, BASE, 30.0, 14.0, -BASE + 45.8, granite, top=(28.0, 12.2))
    m.block(shore_x + inward * 14.0, YC, 45.6, 29.0, 13.0, 1.2, gtrim)


def build(m, lod):
    mats = make_materials()
    deck = mats["deck"]
    oxide = mats["oxide"]

    # 1. Three monumental 110 m double-cantilever towers (exact OSM positions!)
    # South Queensferry tower: base [-496.0, -449.0], tips [-697.3, -266.0]
    add_cantilever_tower(m, -496.0, -449.0, -697.3, -266.0, mats, lod)
    # Inchgarvie central tower (wider!): base [+68.0, +150.8], tips [-160.0, +335.0]
    add_cantilever_tower(m, 68.0, 150.8, -160.0, 335.0, mats, lod)
    # Fife north tower: base [+669.8, +714.8], tips [+440.0, +919.1]
    add_cantilever_tower(m, 669.8, 714.8, 440.0, 919.1, mats, lod)

    # 2. Two 107 m hogback suspended spans
    add_suspended_span(m, -266.0, -160.0, mats, lod)
    add_suspended_span(m, 335.0, 440.0, mats, lod)

    # 3. Two massive granite cantilever end towers at South & North Queensferry
    add_cantilever_end_tower(m, -697.3, mats, lod)
    add_cantilever_end_tower(m, 919.1, mats, lod)

    # 4. Approach viaducts (10 spans south, 5 spans north)
    add_approach_viaduct(m, -1214.5, -697.3, 10, mats, lod)
    add_approach_viaduct(m, 919.1, 1214.5, 5, mats, lod)

    # 5. Continuous double-track internal railway deck (2,429 m at z = 45.2 .. 46.8 m)
    m.block(0.0, YC, DECK_Z - 1.0, 2429.0, 9.2, 1.5, deck)
    for sy in (-1, 1):
        m.beam((-1214.5, YC + sy * 4.7, DECK_Z + 0.5),
               (1214.5, YC + sy * 4.7, DECK_Z + 0.5), 0.75, oxide, sides=4)


if __name__ == "__main__":
    export("forth-bridge", SIZE, build, grade=(0.0, 0.0))
