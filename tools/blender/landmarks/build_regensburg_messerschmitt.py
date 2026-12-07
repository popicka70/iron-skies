"""Messerschmitt Aircraft Works, Regensburg-Pruefening — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Primary Bf 109 final-assembly and airframe plant targeted in the 17 August 1943
USAAF 8th Air Force Mission 84 (3rd Bomb Wing) and February 1944 'Big Week'
raids. Positioned on the historic Regensburg-Pruefening works compound east of
the Rennplatz oval racecourse and south of the Danube bend (verified against
NARA PD vertical reconnaissance photographs 342-FH-3A22309-25148AC and
342-FH-3A22313-26070AC of 17 August 1943).

Mid-1944 state:
- Heavily damaged by the 17 Aug 1943 precision raid and Feb 1944 'Big Week'
  attacks, forcing dispersal of major assembly lines while repaired and
  partially bombed hangars remained a prominent industrial landmark from
  3-6 km. Documented architectural reconstruction grounded in the verified
  17 Aug 1943 aerial layout (parallel east-west assembly hangars, sawtooth
  fabrication shops, boiler house with twin 52/45 m brick smokestacks,
  administration blocks, two bomb-gutted assembly halls with collapsed roof
  trusses, and dark industrial concrete/cinder aprons).

OSM anchor: way/220638074 in bayern-261201.osm.pbf (195,059.8 m2 industrial
compound boundary, oriented envelope 790.466 x 308.988 m, +X bearing 68.4932
deg ENE along the factory axis).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_origin 343.80 m
MSL, compound relief spanning -8.8 m in the east to +12.7 m at the south-west
modern DSM mound). Every shed and chimney is seated at its surveyed local dH
with deep -18.0 m foundations and no single giant flat apron across the slope.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (790.466, 308.988)
BASE = -18.0


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat, top=top)


def _hangar_bowstring_x(m, x0, x1, y0, y1, z0, wall_h, arch_h, mats, lod, *, bombed=False):
    """Wide-span Messerschmitt Bf 109 assembly hangar with arched bowstring roof along X."""
    _box(m, x0, x1, y0, y1, BASE, z0 + wall_h, mats["wall"])
    # Huge dark sliding hangar doors on the west (-X) and east (+X) faces facing the test field
    if lod < 2:
        ym = 0.5 * (y0 + y1)
        dw = (y1 - y0) * 0.72
        for xw, nx in ((x0, -1), (x1, 1)):
            m.add([
                (xw + 0.12 * nx, ym - dw * 0.5, z0 + 0.3),
                (xw + 0.12 * nx, ym + dw * 0.5, z0 + 0.3),
                (xw + 0.12 * nx, ym + dw * 0.5, z0 + wall_h * 0.78),
                (xw + 0.12 * nx, ym - dw * 0.5, z0 + wall_h * 0.78),
            ], [(0, 1, 2, 3) if nx > 0 else (1, 0, 3, 2)], mats["door"])
    # Arched bowstring roof (split into 3 sections so bombed hangars show a huge mid-span roof breach!)
    segs = (6, 4, 3)[lod]
    ym = 0.5 * (y0 + y1)
    hy = (y1 - y0) * 0.5
    spans = [(x0, x0 + (x1 - x0) * 0.28), (x0 + (x1 - x0) * 0.72, x1)] if bombed else [(x0, x1)]
    for sx0, sx1 in spans:
        ring0 = [(sx0, ym - hy * math.cos(math.pi * i / segs),
                  z0 + wall_h + arch_h * math.sin(math.pi * i / segs)) for i in range(segs + 1)]
        ring1 = [(sx1, ym - hy * math.cos(math.pi * i / segs),
                  z0 + wall_h + arch_h * math.sin(math.pi * i / segs)) for i in range(segs + 1)]
        st = len(m.verts)
        m.verts.extend(ring0 + ring1)
        n = segs + 1
        # End arch gable polygons
        m.add_faces(st, [tuple(range(n))], mats["wall"])
        m.add_faces(st, [tuple(reversed(range(n, 2 * n)))], mats["wall"])
        # Curved roof skin
        m.add_faces(st, [(i, i + 1, n + i + 1, n + i) for i in range(segs)], mats["roof"])
    if bombed:
        bx0 = x0 + (x1 - x0) * 0.28
        bx1 = x0 + (x1 - x0) * 0.72
        _box(m, bx0, bx1, y0 + 1.0, y1 - 1.0, z0 + wall_h - 0.5, z0 + wall_h + 0.1, mats["soot"])
        _box(m, bx0 + 5.0, bx1 - 5.0, ym - hy * 0.5, ym + hy * 0.5, z0 + wall_h, z0 + wall_h + 2.4,
             mats["rubble"], top=((bx1 - bx0) * 0.45, hy * 0.55))
        if lod < 2:
            for k in range(3):
                tx = bx0 + (bx1 - bx0) * ((k + 0.5) / 3.0)
                m.beam((tx, y0 + 1.0, z0 + wall_h), (tx, ym, z0 + wall_h + arch_h * 0.9), 0.45, mats["steel"], sides=4)
                m.beam((tx, ym, z0 + wall_h + arch_h * 0.9), (tx, y1 - 1.0, z0 + wall_h), 0.45, mats["steel"], sides=4)


def _window_bands_x(m, x0, x1, y0, y1, z0, wall_h, mat, lod):
    """Add dark steel-sash factory window strips along both long walls."""
    if lod >= 2:
        return
    pad = 4.0
    if x1 - x0 < 16.0:
        return
    for za, zb in ((z0 + wall_h * 0.28, z0 + wall_h * 0.52), (z0 + wall_h * 0.62, z0 + wall_h * 0.84)):
        if zb - za < 1.2:
            continue
        m.add([(x0 + pad, y0 - 0.12, za), (x1 - pad, y0 - 0.12, za),
               (x1 - pad, y0 - 0.12, zb), (x0 + pad, y0 - 0.12, zb)], [(0, 1, 2, 3)], mat)
        m.add([(x1 - pad, y1 + 0.12, za), (x0 + pad, y1 + 0.12, za),
               (x0 + pad, y1 + 0.12, zb), (x1 - pad, y1 + 0.12, zb)], [(0, 1, 2, 3)], mat)


def _sawtooth_shop(m, x0, x1, y0, y1, z0, wall_h, peak_h, n_bays, mats, lod, *, bombed_bay=-1):
    """Multi-bay north-light sawtooth aircraft component fabrication hall."""
    _box(m, x0, x1, y0, y1, BASE, z0 + wall_h, mats["brick"])
    _window_bands_x(m, x0, x1, y0, y1, z0, wall_h, mats["glass"], lod)
    bw = (x1 - x0) / n_bays
    for k in range(n_bays):
        bx0 = x0 + k * bw
        bx1 = bx0 + bw
        if k == bombed_bay:
            _box(m, bx0 + 0.5, bx1 - 0.5, y0 + 0.8, y1 - 0.8, z0 + wall_h - 0.3, z0 + wall_h + 0.15, mats["soot"])
            if lod < 2:
                for ty in (y0 + (y1 - y0) * 0.25, y0 + (y1 - y0) * 0.75):
                    m.beam((bx0 + 0.5, ty, z0 + wall_h), (bx0 + bw * 0.3, ty, z0 + wall_h + peak_h),
                           0.38, mats["steel"], sides=4)
            continue
        xm = bx0 + bw * 0.25
        verts = [
            (bx0, y0, z0 + wall_h), (bx1, y0, z0 + wall_h), (xm, y0, z0 + wall_h + peak_h),
            (bx0, y1, z0 + wall_h), (bx1, y1, z0 + wall_h), (xm, y1, z0 + wall_h + peak_h),
        ]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(0, 1, 2), (3, 5, 4)], mats["wall"])
        m.add_faces(st, [(0, 2, 5, 3)], mats["glass"])
        m.add_faces(st, [(2, 1, 4, 5)], mats["roof_alt"])


def _gable_shed_x(m, x0, x1, y0, y1, z0, wall_h, ridge_h, mats, lod):
    _box(m, x0, x1, y0, y1, BASE, z0 + wall_h, mats["brick"])
    _window_bands_x(m, x0, x1, y0, y1, z0, wall_h, mats["glass"], lod)
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z0 + wall_h), (x0, y1, z0 + wall_h), (x0, ym, z0 + wall_h + ridge_h),
        (x1, y0, z0 + wall_h), (x1, y1, z0 + wall_h), (x1, ym, z0 + wall_h + ridge_h),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1), (3, 4, 5)], mats["brick"])
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1)], mats["roof"])


def _chimney(m, cx, cy, z0, height, r_base, r_top, mats, lod):
    n = (14, 10, 6)[lod]
    _box(m, cx - r_base * 1.4, cx + r_base * 1.4, cy - r_base * 1.4, cy + r_base * 1.4, BASE, z0 + 6.0, mats["brick_dark"])
    section(m, cx, cy, [
        (z0 + 5.5, r_base), (z0 + height * 0.78, r_base * 0.62), (z0 + height * 0.88, r_top * 1.12),
    ], mats["brick"], n)
    section(m, cx, cy, [
        (z0 + height * 0.88, r_top * 1.12), (z0 + height, r_top * 1.16),
    ], mats["soot"], n)


def build(m, lod):
    # Calibrated dark wartime German aircraft-factory palette (non-glaring from 3-6 km)
    mats = {
        "wall": material("MesserschmittConcrete", (0.18, 0.17, 0.16), 0.92),
        "brick": material("MesserschmittBrick", (0.22, 0.075, 0.03), 0.92),
        "brick_dark": material("MesserschmittDarkBrick", (0.14, 0.055, 0.025), 0.94),
        "roof": material("MesserschmittCamoRoof", (0.09, 0.10, 0.09), 0.90),
        "roof_alt": material("MesserschmittTarRoof", (0.075, 0.075, 0.082), 0.90),
        "glass": material("MesserschmittSkylight", (0.09, 0.12, 0.14), 0.45, metallic=0.25),
        "door": material("MesserschmittHangarDoor", (0.08, 0.09, 0.09), 0.85),
        "soot": material("MesserschmittBombChar", (0.06, 0.06, 0.06), 0.96),
        "rubble": material("MesserschmittRubble", (0.18, 0.16, 0.14), 0.96),
        "steel": material("MesserschmittTruss", (0.11, 0.11, 0.12), 0.65, metallic=0.60),
    }

    # --- 1. West Flight-Test & Final Assembly Hangar Row (local dH = -6.5 m) ---
    # Huge 145 x 54 m Bf 109 final-assembly hangar bordering the west flight field (ref_2.jpg!)
    _hangar_bowstring_x(m, -320.0, -175.0, 28.0, 82.0, -6.5, 11.5, 5.2, mats, lod, bombed=False)
    # Second 135 x 52 m assembly hangar to the south — heavily bomb-breached mid-span (Aug 1943 / Feb 1944)!
    _hangar_bowstring_x(m, -305.0, -170.0, -48.0, 4.0, -5.0, 11.2, 5.0, mats, lod, bombed=True)
    # South-west component store & loading shed (dH = -3.0 m)
    _gable_shed_x(m, -265.0, -165.0, -120.0, -76.0, -3.0, 9.5, 4.8, mats, lod)

    # --- 2. Central Wing & Fuselage Sawtooth Fabrication Halls (local dH = -4.0 to +2.0 m) ---
    # North central 8-bay sawtooth fabrication hall (160 x 72 m, dH = -4.5 m; bay 4 bomb-breached)
    _sawtooth_shop(m, -145.0, 15.0, 32.0, 104.0, -4.5, 10.5, 5.0, 8, mats, lod, bombed_bay=4)
    # Middle central assembly & press hall (140 x 58 m, dH = +1.0 m)
    _hangar_bowstring_x(m, -140.0, 0.0, -38.0, 20.0, 1.0, 11.8, 5.4, mats, lod, bombed=False)
    # South central tooling & sub-assembly shop (130 x 48 m, seated at z0=+12.6 m to clear the local +12.7 m GLO-30 rise!)
    _sawtooth_shop(m, -130.0, 0.0, -114.0, -66.0, 12.6, 10.2, 4.6, 6, mats, lod, bombed_bay=2)

    # --- 3. East Main Assembly, Boiler House & Twin Smokestacks (local dH = -6.0 to -2.0 m) ---
    # Giant East Final-Assembly Hangar (175 x 64 m, dH = -6.0 m) — primary target hall in ref_2.jpg
    _hangar_bowstring_x(m, 35.0, 210.0, 28.0, 92.0, -6.0, 12.0, 5.6, mats, lod, bombed=True)
    # East-central sawtooth machining hall (165 x 62 m, dH = -4.5 m)
    _sawtooth_shop(m, 35.0, 200.0, -52.0, 10.0, -4.5, 10.5, 4.8, 7, mats, lod, bombed_bay=-1)
    # South-east administrative & engineering office range (140 x 34 m, dH = -1.8 m)
    _gable_shed_x(m, 40.0, 180.0, -112.0, -78.0, -1.8, 12.2, 5.0, mats, lod)

    # Far-East Shipping & Rail-Siding Hangars (dH = -7.5 m north, -3.0 m south)
    _hangar_bowstring_x(m, 230.0, 355.0, 22.0, 76.0, -7.5, 10.8, 4.8, mats, lod, bombed=False)
    _gable_shed_x(m, 225.0, 315.0, -82.0, -28.0, -3.5, 10.0, 4.8, mats, lod)

    # --- 4. Power & Heating Plant (Kesselhaus) + Twin 52 m / 45 m Smokestacks + Water Tower ---
    # Positioned centrally along the rail corridor (x = +12..+35, y = -76..-42, dH = -2.5 m)
    _box(m, 8.0, 32.0, -86.0, -52.0, BASE, 11.5, mats["brick_dark"])
    _gable_shed_x(m, 8.0, 32.0, -86.0, -52.0, -2.5, 14.0, 4.5, mats, lod)
    _chimney(m, 14.0, -44.0, -2.5, 52.0, 2.9, 1.35, mats, lod)
    _chimney(m, 26.0, -44.0, -2.5, 45.0, 2.5, 1.20, mats, lod)
    # Industrial water tower near north-east hangar apron (z = 28 m above local dH=-6.5)
    _box(m, 212.0, 222.0, 12.0, 22.0, BASE, 14.0, mats["brick_dark"])
    section(m, 217.0, 17.0, [(14.0, 5.4), (21.0, 5.4), (24.5, 0.4)], mats["steel"], (12, 8, 6)[lod])


export("regensburg-messerschmitt", SIZE, build, grade=(0.0, 0.0))
