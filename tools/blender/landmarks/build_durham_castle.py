"""Durham Castle, County Durham (spec 0010 R19, scotland-north-england-1944).

1072 Norman motte-and-bailey fortress and Prince-Bishops' palace (University
College, Durham since 1837) facing Durham Cathedral across Palace Green on the
wooded peninsula above the River Wear. Models the mid-1944 standing ensemble in
warm honey-grey Durham sandstone and dark slate: the 13th-century Great Hall and
buttressed west cliff range, Norman Gallery and Tunstall's Chapel north range,
connecting east palace range, crenellated gatehouse bastion, and the iconic
octagonal Norman Keep atop its stone-revetted motte (rebuilt by Salvin in 1840).
Intact in mid-1944.

OSM anchor: way/81522967 ("Durham Castle", historic=castle, wikidata=Q752266,
2,363.5 m2) in the pinned England extract (england-261201.osm.pbf), oriented
envelope 98.446 x 67.720 m with +X bearing 58.8451 deg. The immediately adjoining
octagonal Keep (way/81522969, centred at (+43.4, -44.6) in the castle model frame)
is included in the same ensemble and suppressed via precincts.tres.

Height source: flat europe-1944 samples the 50 m wales-lake-district-1944 patch
(65.06..69.74 m MSL, env centre 68.17 m, span 4.68 m); europe-30m-tiles-1944
spans 59.14..71.81 m. Deep -14.0 m sandstone cliff footings anchor the west Great
Hall and motte cleanly above the River Wear slope.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (98.446, 67.720)
BASE = -14.0


def make_materials():
    # Matching Durham sandstone palette (slightly weathered darker castle fabric).
    return {
        "stone": material("DurhamCastleSandstone", (0.205, 0.170, 0.122), 0.93),
        "stone_dark": material("WeatheredCastleStone", (0.140, 0.115, 0.084), 0.95),
        "trim": material("CastleDressedAshlar", (0.25, 0.210, 0.152), 0.89),
        "slate": material("DurhamSlateRoof", (0.10, 0.108, 0.12), 0.78),
        "motte": material("KeepMotteTurfStone", (0.14, 0.16, 0.115), 0.96),
        "win": material("DarkCastleWindow", (0.04, 0.045, 0.055), 0.42),
    }


def add_rot_block(m, cx, cy, z, length, width, height, rot_deg, mat, *, top=None):
    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    tl, tw = top if top is not None else (length, width)

    def ring(zz, l, w):
        hl, hw = l * 0.5, w * 0.5
        return [
            (cx + (-hl * ca - (-hw) * sa), cy + (-hl * sa + (-hw) * ca), zz),
            (cx + ( hl * ca - (-hw) * sa), cy + ( hl * sa + (-hw) * ca), zz),
            (cx + ( hl * ca - ( hw) * sa), cy + ( hl * sa + ( hw) * ca), zz),
            (cx + (-hl * ca - ( hw) * sa), cy + (-hl * sa + ( hw) * ca), zz),
        ]

    m.prism(ring(z, length, width), ring(z + height, tl, tw), mat)


def add_castle_wing(m, cx, cy, length, width, eave_h, roof_h, rot_deg, mats, lod,
                    *, crenellated=True, chimneys=2, windows=True):
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    slate = mats["slate"]
    win = mats["win"]

    add_rot_block(m, cx, cy, BASE, length + 0.6, width + 0.6, -BASE + 1.5, rot_deg, dark_st)
    add_rot_block(m, cx, cy, 1.5, length, width, eave_h - 1.5, rot_deg, stone)
    # Pitched dark slate roof
    add_rot_block(m, cx, cy, eave_h, length + 0.2, width + 0.2, roof_h, rot_deg,
                  slate, top=(length * 0.85, 0.45))

    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    if crenellated and lod < 2:
        for sy in (-1, 1):
            px = cx - sy * (width * 0.48) * sa
            py = cy + sy * (width * 0.48) * ca
            add_rot_block(m, px, py, eave_h - 0.2, length + 0.3, 0.65, 1.45, rot_deg, trim)

    if lod < 2 and chimneys > 0:
        for k in range(chimneys):
            frac = 0.0 if chimneys == 1 else (k / (chimneys - 1) - 0.5) * 0.72
            add_rot_block(m, cx + frac * length * ca, cy + frac * length * sa,
                          eave_h + roof_h * 0.6, 1.3, 1.6, roof_h * 0.5 + 2.2, rot_deg, trim)

    if windows and lod < 2:
        n_cols = max(2, min(9, int(round(length / 4.8))))
        n_rows = max(1, min(3, int(round((eave_h - 3.0) / 4.2))))
        if lod == 1:
            n_cols = max(2, n_cols // 2)
        for sy in (-1, 1):
            ov = sy * (width * 0.5 + 0.08)
            for r in range(n_rows):
                wz = 3.2 + r * ((eave_h - 5.2) / max(1, n_rows))
                for c in range(n_cols):
                    u_w = ((c + 0.5) / n_cols - 0.5) * (length * 0.82)
                    add_rot_block(m, cx + u_w * ca - ov * sa, cy + u_w * sa + ov * ca,
                                  wz, 1.35, 0.25, 2.2, rot_deg, win)


def build_octagonal_keep(m, mats, lod):
    """Iconic octagonal Norman Keep atop its terraced motte (way/81522969 at (+43.4, -44.6))."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    motte = mats["motte"]
    win = mats["win"]

    kx, ky = 43.4, -44.6
    # Terraced Norman motte mound with stone revetment ring (z = -14 .. +6.0 m)
    section(m, kx, ky, [(BASE, 16.5), (0.0, 15.2), (6.0, 12.2)], motte, (16, 10, 8)[lod])
    section(m, kx, ky, [(4.8, 12.6), (6.6, 12.2)], dark_st, 8, math.pi / 8.0)

    # Massive 4-storey octagonal crenellated sandstone Keep (z = 6.0 .. 25.5 m)
    section(m, kx, ky, [(6.0, 11.2), (25.2, 10.7)], stone, 8, math.pi / 8.0)
    section(m, kx, ky, [(24.8, 11.3), (25.8, 11.3)], trim, 8, math.pi / 8.0)
    # Recessed roof deck inside parapet
    section(m, kx, ky, [(25.0, 9.6), (25.5, 9.6)], mats["slate"], 8, math.pi / 8.0)

    # Eight projecting corner buttress turrets & crenellated battlements rising to 27.8 m
    for k in range(8):
        a = math.pi / 8.0 + k * math.tau / 8.0
        bx, by = kx + 10.8 * math.cos(a), ky + 10.8 * math.sin(a)
        m.block(bx, by, 5.5, 2.4, 2.4, 21.8, dark_st, top=(2.1, 2.1))
        if lod < 2:
            m.block(bx, by, 27.3, 2.3, 2.3, 1.2, trim)
            # Windows on each octagonal face
            af = k * math.tau / 8.0
            for wz in (10.5, 16.0, 21.0):
                m.block(kx + 10.4 * math.cos(af), ky + 10.4 * math.sin(af),
                        wz, 1.5, 1.5, 2.6, win)

    # Central octagonal staircase turret rising to 29.8 m
    section(m, kx - 2.2, ky + 1.8, [(24.5, 2.3), (29.8, 2.1)], trim, 8, math.pi / 8.0)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]

    # 1. Great Hall & West Cliff Range (overlooking the River Wear gorge)
    # OSM west wing: (-35,-28) -> (-16,+12)
    add_castle_wing(m, -29.0, -10.0, 48.0, 15.0, 15.8, 5.4, 62.0, mats, lod, chimneys=3)
    # Projecting West Kitchens / Buttress Wing at (-41, -7)
    add_castle_wing(m, -40.5, -9.0, 20.0, 11.0, 13.0, 3.8, 62.0, mats, lod, chimneys=1)
    # Heavy west cliff retaining buttresses descending into Wear gorge
    if lod < 2:
        for t in (-18, -8, 2, 12):
            rad = math.radians(62.0)
            bx = -35.5 + t * math.cos(rad)
            by = -10.0 + t * math.sin(rad)
            add_rot_block(m, bx, by, BASE, 2.0, 2.6, -BASE + 14.5, 62.0, dark_st)

    # 2. North-West Corner / Norman Chapel Block
    add_castle_wing(m, -11.5, 11.5, 24.5, 14.0, 16.5, 4.6, 28.0, mats, lod, chimneys=2)

    # 3. North Gallery & Tunstall's Chapel Range (angled -47 deg across north side)
    add_castle_wing(m, 14.0, 10.5, 42.0, 13.5, 15.5, 4.8, -47.0, mats, lod, chimneys=3)
    # Projecting North-East Corner Bastion Tower at (+8.5, +28.5)
    add_rot_block(m, 8.2, 27.5, BASE, 10.5, 10.5, -BASE + 19.5, -47.0, stone)
    add_rot_block(m, 8.2, 27.5, 19.5, 11.1, 11.1, 1.4, -47.0, trim)

    # 4. East Connecting Range (linking North Palace Range to the Octagonal Keep)
    add_castle_wing(m, 36.5, -16.5, 34.0, 10.5, 14.2, 3.8, -68.0, mats, lod, chimneys=2)

    # 5. Low curtain wall closing the south-west Palace Green gatehouse edge
    add_rot_block(m, -33.5, -28.0, BASE, 14.0, 8.5, -BASE + 12.0, 62.0, dark_st)

    # 6. Iconic Octagonal Norman Keep on its Motte (way/81522969)
    build_octagonal_keep(m, mats, lod)


if __name__ == "__main__":
    export("durham-castle", SIZE, build, grade=(0.0, 0.0))
