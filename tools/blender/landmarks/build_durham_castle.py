"""Durham Castle, County Durham (spec 0010 R19, scotland-north-england-1944).

1072 Norman motte-and-bailey fortress and Prince-Bishops' palace (University
College, Durham since 1837) facing Durham Cathedral across Palace Green on the
wooded peninsula above the River Wear. Models the mid-1944 standing ensemble in
warm honey-ochre Durham sandstone and dark Welsh slate: the 13th-century Great
Hall and buttressed west cliff range, Norman Gallery and Tunstall's Chapel
north range, connecting east palace range, crenellated gatehouse bastion, and
the iconic octagonal Norman Keep atop its stone-revetted motte (rebuilt by
Salvin in 1840). Intact in mid-1944.

OSM anchor: way/81522967 ("Durham Castle", historic=castle, wikidata=Q752266,
2,363.5 m2) in the pinned England extract (england-261201.osm.pbf), oriented
envelope 98.446 x 67.720 m with +X bearing 58.8451 deg. The immediately adjoining
octagonal Keep (way/81522969, centred at (+43.4, -44.6) in the castle model frame)
is included in the same ensemble and suppressed via precincts.tres.

Height source: flat europe-1944 samples the 50 m wales-lake-district-1944 patch
(65.06..69.74 m MSL, env centre 68.17 m, span 4.68 m); europe-30m-tiles-1944
spans 59.14..71.81 m. Deep -14.0 m sandstone cliff footings anchor the west Great
Hall and motte cleanly above the River Wear slope.

Round 37 (wave 37A, model-only polish): the palace ranges gain battered ashlar
plinth courses, wall-head cornices with individual merlons, rhythmic buttress
strips, tall traceried Perpendicular windows in the Great Hall, paired rectangular
lights elsewhere, chimneys with pots and steep Welsh-slate roofs. The courtyard
faces carry recessed Norman Gallery arcade bays. The motte becomes a terraced
turf-and-masonry cone with a battered revetment, string rings and a stepped stair;
the Salvin octagonal Keep gains a battered foot, string courses, deep corner
buttresses with machicolation corbels, recessed pointed lancets, a crenellated
parapet and a slender flag/stair turret to the unchanged 29.8 m apex. Footprint,
heading and the Great Hall eave are unchanged.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (98.446, 67.720)
BASE = -14.0
COURT = (10.0, -10.0)


def make_materials():
    # Matching Durham sandstone palette (sunlit honey-ochre castle fabric).
    return {
        "stone": material("DurhamCastleSandstone", (0.285, 0.205, 0.120), 0.92),
        "stone_dark": material("WeatheredCastleStone", (0.195, 0.140, 0.082), 0.94),
        "trim": material("CastleDressedAshlar", (0.375, 0.285, 0.175), 0.88),
        "slate": material("DurhamSlateRoof", (0.082, 0.088, 0.098), 0.80),
        "motte": material("KeepMotteTurfStone", (0.105, 0.130, 0.072), 0.96),
        "revet": material("MotteSandstoneRevetment", (0.180, 0.135, 0.085), 0.95),
        "win": material("DarkCastleWindow", (0.028, 0.032, 0.040), 0.50),
        "lead": material("RoofRidgeLead", (0.075, 0.080, 0.085), 0.62, 0.25),
    }


def _wpt(cx, cy, rot_deg, u, v, z):
    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    return (cx + u * ca - v * sa, cy + u * sa + v * ca, z)


def _area(outline):
    return 0.5 * sum(x0 * z1 - x1 * z0
                     for (x0, z0), (x1, z1) in zip(outline, outline[1:] + outline[:1]))


def add_rot_prism_v(m, cx, cy, rot_deg, v0, v1, outline, mat):
    """Prism extruded through the wall (local v), outline as [(u, z), ...]."""
    outline = list(outline)
    if _area(outline) * (v1 - v0) > 0:
        outline.reverse()
    lo = [_wpt(cx, cy, rot_deg, u, v0, z) for u, z in outline]
    hi = [_wpt(cx, cy, rot_deg, u, v1, z) for u, z in outline]
    m.prism(lo, hi, mat)


def add_rot_prism_u(m, cx, cy, rot_deg, u0, u1, outline, mat):
    """Prism extruded along the facade (local u), outline as [(v, z), ...]."""
    outline = list(outline)
    if _area(outline) * (u1 - u0) < 0:
        outline.reverse()
    lo = [_wpt(cx, cy, rot_deg, u0, v, z) for v, z in outline]
    hi = [_wpt(cx, cy, rot_deg, u1, v, z) for v, z in outline]
    m.prism(lo, hi, mat)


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


def _gothic_window(m, cx, cy, u, v, rot, width, sill_z, spring_z, apex_z, mats, lod):
    stone, trim, win = mats["stone"], mats["trim"], mats["win"]
    if lod < 2:
        # dressed ashlar surround, slightly proud of the rubble face
        add_rot_block(m, *_world_uv(cx, cy, rot, u, v), sill_z - 0.15,
                      width + 0.55, 0.30, (spring_z - sill_z) + 0.45, rot, trim)
        # recessed dark glazing
        add_rot_block(m, *_world_uv(cx, cy, rot, u, v + 0.06), sill_z,
                      width, 0.34, spring_z - sill_z, rot, win)
        # stone sill
        add_rot_block(m, *_world_uv(cx, cy, rot, u, v), sill_z - 0.38,
                      width + 0.70, 0.48, 0.25, rot, trim)
        # two mullions and a transom (perpendicular tracery)
        for mu in (-width * 0.27, width * 0.27):
            add_rot_block(m, *_world_uv(cx, cy, rot, u + mu, v + 0.10), sill_z + 0.05,
                          0.17, 0.42, spring_z - sill_z - 0.15, rot, stone)
        add_rot_block(m, *_world_uv(cx, cy, rot, u, v + 0.10),
                      sill_z + (spring_z - sill_z) * 0.55, width * 0.92, 0.42, 0.17, rot, stone)
        # pointed stone head: dressed outer triangle with a dark inner lancet head
        v0, v1 = v + 0.02, v + 0.32
        add_rot_prism_v(m, cx, cy, rot, v0, v1,
                        [(u - width * 0.5 - 0.30, spring_z - 0.05),
                         (u + width * 0.5 + 0.30, spring_z - 0.05),
                         (u, apex_z + 0.35)], trim)
        add_rot_prism_v(m, cx, cy, rot, v1, v1 + 0.06,
                        [(u - width * 0.48, spring_z + 0.02),
                         (u + width * 0.48, spring_z + 0.02),
                         (u, apex_z)], win)
        # hood mould
        add_rot_block(m, *_world_uv(cx, cy, rot, u, v + 0.10), spring_z - 0.18,
                      width + 0.80, 0.44, 0.22, rot, trim)


def _small_window(m, cx, cy, u, v, rot, width, height, z, mats, lod, pointed=False):
    stone, trim, win = mats["stone"], mats["trim"], mats["win"]
    if lod >= 2:
        return
    add_rot_block(m, *_world_uv(cx, cy, rot, u, v), z - 0.15,
                  width + 0.55, 0.28, height + 0.45, rot, trim)
    add_rot_block(m, *_world_uv(cx, cy, rot, u, v + 0.06), z,
                  width, 0.32, height, rot, win)
    add_rot_block(m, *_world_uv(cx, cy, rot, u, v), z - 0.36,
                  width + 0.65, 0.44, 0.22, rot, trim)
    add_rot_block(m, *_world_uv(cx, cy, rot, u, v), z + height + 0.02,
                  width + 0.65, 0.40, 0.20, rot, trim)
    if pointed:
        add_rot_prism_v(m, cx, cy, rot, v + 0.02, v + 0.30,
                        [(u - width * 0.5 - 0.24, z + height - 0.05),
                         (u + width * 0.5 + 0.24, z + height - 0.05),
                         (u, z + height + width * 0.72)], trim)
        add_rot_prism_v(m, cx, cy, rot, v + 0.30, v + 0.35,
                        [(u - width * 0.46, z + height + 0.02),
                         (u + width * 0.46, z + height + 0.02),
                         (u, z + height + width * 0.55)], win)


def _world_uv(cx, cy, rot_deg, u, v):
    rad = math.radians(rot_deg)
    return (cx + u * math.cos(rad) - v * math.sin(rad),
            cy + u * math.sin(rad) + v * math.cos(rad))


def add_courtyard_arcade(m, cx, cy, length, width, rot_deg, side, mats, lod):
    """Recessed Norman Gallery arcade along the courtyard face."""
    if lod >= 2:
        return
    stone, trim, win = mats["stone"], mats["trim"], mats["win"]
    n = max(2, min(6, int(length / 6.5)))
    v = side * (width * 0.5 + 0.16)
    for k in range(n):
        u = -length * 0.5 + (k + 0.5) * length / n
        # dark recess and jambs
        add_rot_block(m, *_world_uv(cx, cy, rot_deg, u, v + 0.02), 1.35,
                      2.25, 0.34, 3.25, rot_deg, win)
        for su in (-1.0, 1.0):
            add_rot_block(m, *_world_uv(cx, cy, rot_deg, u + su * 1.28, v), 1.25,
                          0.30, 0.44, 3.95, rot_deg, trim)
        # stepped/corbelled round arch head
        add_rot_prism_v(m, cx, cy, rot_deg, v - 0.02, v + 0.36,
                        [(u - 1.43, 5.15), (u + 1.43, 5.15), (u, 6.30)], trim)
        # impost blocks
        for su in (-1.0, 1.0):
            add_rot_block(m, *_world_uv(cx, cy, rot_deg, u + su * 1.28, v + 0.05), 4.55,
                          0.46, 0.52, 0.28, rot_deg, trim)
        # shallow plinth step
        add_rot_block(m, *_world_uv(cx, cy, rot_deg, u, v + 0.12), 0.95,
                      2.70, 0.72, 0.35, rot_deg, stone)


def add_castle_wing(m, cx, cy, length, width, eave_h, roof_h, rot_deg, mats, lod,
                    *, crenellated=True, chimneys=2, windows=True,
                    gothic=False, courtyard=0):
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    slate = mats["slate"]
    lead = mats["lead"]
    win = mats["win"]

    # Battered rubble footings and a continuous below-grade stone skirt
    add_rot_block(m, cx, cy, BASE, length + 1.0, width + 1.0, -BASE + 2.6, rot_deg, dark_st,
                  top=(length + 0.55, width + 0.60))
    add_rot_block(m, cx, cy, -11.4, length + 0.55, width + 0.60, 12.9, rot_deg, dark_st)
    # Dressed plinth cap
    add_rot_block(m, cx, cy, 1.30, length + 0.42, width + 0.46, 0.55, rot_deg, trim,
                  top=(length + 0.28, width + 0.32))
    # Ashlar-faced wall body
    add_rot_block(m, cx, cy, 1.60, length, width, eave_h - 1.60, rot_deg, stone)
    # String courses
    if lod < 2:
        for z in (3.8, 6.9, 10.0, 13.0):
            if z < eave_h - 1.4:
                add_rot_block(m, cx, cy, z, length + 0.12, width + 0.18, 0.15, rot_deg, trim)

    # Rhythmic projecting buttress strips on both long faces
    if lod < 2:
        n_b = max(2, int(round(length / 7.5)))
        for k in range(n_b + 1):
            u = -length * 0.5 + length * k / n_b
            for sv in (-1.0, 1.0):
                px, py = _world_uv(cx, cy, rot_deg, u, sv * (width * 0.5 + 0.12))
                add_rot_block(m, px, py, 1.60, 0.74, 0.42, eave_h - 2.35, rot_deg, trim,
                              top=(0.56, 0.30))
                add_rot_block(m, px, py, eave_h - 0.85, 0.96, 0.56, 0.55, rot_deg, trim)

    # Windows: tall traceried Perpendicular lights in the Great Hall, paired
    # rectangular lights elsewhere.
    if windows and lod < 2:
        if gothic:
            n_g = max(2, min(5, int(round(length / 9.5))))
            for sv in (-1.0, 1.0):
                v = sv * (width * 0.5 + 0.14)
                for k in range(n_g):
                    u = -length * 0.5 + (k + 0.5) * length / n_g
                    _gothic_window(m, cx, cy, u, v, rot_deg, 1.75, 4.55, 10.7, 13.15,
                                   mats, lod)
        else:
            n_cols = max(2, min(8, int(round(length / 5.2))))
            if lod == 1:
                n_cols = max(2, n_cols // 2)
            for sv in (-1.0, 1.0):
                v = sv * (width * 0.5 + 0.14)
                for r, z in enumerate((4.55, 9.65)):
                    if z + 2.6 > eave_h - 1.2:
                        continue
                    for c in range(n_cols):
                        u = -length * 0.5 + (c + 0.5) * length / n_cols
                        _small_window(m, cx, cy, u, v, rot_deg, 1.28, 2.45, z, mats, lod,
                                      pointed=(r == 1))
    # Recessed Norman Gallery arcade on the courtyard face
    if courtyard:
        add_courtyard_arcade(m, cx, cy, length, width, rot_deg, courtyard, mats, lod)

    # Battlemented parapet with individual merlons
    if crenellated:
        add_rot_block(m, cx, cy, eave_h, length + 0.10, width + 0.34, 0.70, rot_deg, stone)
        add_rot_block(m, cx, cy, eave_h + 0.62, length + 0.50, width + 0.58, 0.28, rot_deg, trim)
        if lod < 2:
            n_m = max(4, int(round(length / 2.7)))
            for k in range(n_m):
                u = -length * 0.5 + (k + 0.5) * length / n_m
                for sv in (-1.0, 1.0):
                    px, py = _world_uv(cx, cy, rot_deg, u, sv * (width * 0.5 + 0.12))
                    add_rot_block(m, px, py, eave_h + 0.52, 0.94, 0.56, 0.86, rot_deg, stone)
                    add_rot_block(m, px, py, eave_h + 1.38, 1.10, 0.72, 0.18, rot_deg, trim)

    # Steep pitched Welsh-slate roof with a lead ridge
    if roof_h > 0.2:
        z_e = eave_h + 0.42
        z_r = eave_h + roof_h
        w2 = width * 0.5 + 0.58
        add_rot_prism_u(m, cx, cy, rot_deg, -length * 0.5 - 0.35, length * 0.5 + 0.35,
                        [(-w2, z_e), (w2, z_e), (0.0, z_r)], slate)
        add_rot_block(m, cx, cy, z_r - 0.16, length + 0.46, 0.46, 0.26, rot_deg, lead)
        # overhanging eaves fascia
        for sv in (-1.0, 1.0):
            px, py = _world_uv(cx, cy, rot_deg, 0.0, sv * (width * 0.5 + 0.42))
            add_rot_block(m, px, py, z_e - 0.30, length + 0.50, 0.28, 0.34, rot_deg, trim)

    # Chimneys with dressed caps and pots
    if lod < 2 and chimneys > 0:
        for k in range(chimneys):
            frac = 0.0 if chimneys == 1 else (k / (chimneys - 1) - 0.5) * 0.68
            px, py = _world_uv(cx, cy, rot_deg, frac * length, 0.0)
            zc = eave_h + roof_h * 0.55
            add_rot_block(m, px, py, zc, 1.35, 1.55, roof_h * 0.45 + 2.4, rot_deg, stone)
            add_rot_block(m, px, py, zc + roof_h * 0.45 + 2.35, 1.65, 1.85, 0.28, rot_deg, trim)
            for su in (-0.38, 0.38):
                section(m, px + su * math.cos(math.radians(rot_deg)),
                        py + su * math.sin(math.radians(rot_deg)),
                        [(zc + roof_h * 0.45 + 2.6, 0.20), (zc + roof_h * 0.45 + 3.15, 0.15)],
                        dark_st, 8)


def build_octagonal_keep(m, mats, lod):
    """Iconic octagonal Norman Keep atop its terraced motte (way/81522969)."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    motte = mats["motte"]
    revet = mats["revet"]
    win = mats["win"]
    slate = mats["slate"]
    lead = mats["lead"]

    kx, ky = 43.4, -44.6
    # Terraced Norman motte: turf cone on a battered sandstone revetment.
    section(m, kx, ky, [(BASE, 17.7), (BASE + 2.2, 16.9), (BASE + 4.8, 15.6),
                        (-6.0, 14.0), (0.0, 13.0), (2.8, 12.45), (5.2, 11.95),
                        (6.0, 11.70)], motte, (28, 18, 10)[lod])
    section(m, kx, ky, [(BASE, 17.85), (BASE + 1.0, 17.35), (BASE + 2.8, 16.45),
                        (BASE + 4.6, 15.45)], revet, 16, math.pi / 8.0)
    # Turf terrace rings
    for z, r in ((0.1, 13.1), (2.7, 12.6), (5.2, 12.1)):
        section(m, kx, ky, [(z, r), (z + 0.28, r + 0.28), (z + 0.55, r)], revet, 16,
                math.pi / 8.0)

    # Stepped stone stair climbing the south-west slope
    if lod < 2:
        for k in range(8):
            z = -7.0 + k * 1.55
            rr = 17.7 + (11.7 - 17.7) * ((z - BASE) / (6.0 - BASE))
            a = math.radians(205.0)
            px = kx + (rr - 0.25) * math.cos(a)
            py = ky + (rr - 0.25) * math.sin(a)
            add_rot_block(m, px, py, z, 3.10, 1.35, 1.85, math.degrees(a) + 90.0, trim,
                          top=(2.85, 1.15))
        add_rot_block(m, kx + 10.3 * math.cos(math.radians(225.0)),
                      ky + 10.3 * math.sin(math.radians(225.0)), 5.0,
                      2.3, 1.5, 1.6, 315.0, trim)

    # Battered Keep foot and shaft (z = 6.0 .. 25.2 m)
    section(m, kx, ky, [(6.0, 11.85), (8.2, 11.30), (25.2, 10.75)], stone, 8, math.pi / 8.0)
    for z, r in ((9.4, 11.22), (14.4, 11.05), (19.4, 10.90), (24.55, 10.82)):
        section(m, kx, ky, [(z, r), (z + 0.16, r + 0.20), (z + 0.34, r)], trim, 8,
                math.pi / 8.0)

    # Deep corner buttresses with machicolation corbels merging into the parapet
    for k in range(8):
        a = math.pi / 8.0 + k * math.tau / 8.0
        bx, by = kx + 10.45 * math.cos(a), ky + 10.45 * math.sin(a)
        add_rot_block(m, bx, by, 5.7, 2.30, 1.55, 18.4, math.degrees(a) + 90.0, dark_st,
                      top=(1.75, 1.20))
        if lod < 2:
            add_rot_block(m, bx, by, 23.95, 2.85, 2.05, 0.55, math.degrees(a) + 90.0, trim)
            add_rot_block(m, bx, by, 24.45, 2.55, 1.80, 1.05, math.degrees(a) + 90.0, dark_st)

    # Recessed pointed lancets on the eight faces (three stages)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8.0
            rot = math.degrees(a) + 90.0
            for z, rface in ((10.4, 10.62), (15.6, 10.30), (20.7, 10.02)):
                px, py = kx + rface * math.cos(a), ky + rface * math.sin(a)
                add_rot_block(m, px, py, z, 1.90, 0.28, 2.75, rot, trim)
                add_rot_block(m, px, py, z + 0.10, 1.20, 0.34, 2.40, rot, win)
                add_rot_block(m, px, py, z - 0.24, 2.15, 0.40, 0.20, rot, trim)
                if lod == 0:
                    # pointed head built around the tangent point of this face
                    add_rot_prism_v(m, px, py, rot, -0.30, 0.20,
                                    [(-0.95, z + 2.75), (0.95, z + 2.75), (0.0, z + 4.05)],
                                    trim)
                    add_rot_prism_v(m, px, py, rot, -0.36, -0.30,
                                    [(-0.58, z + 2.85), (0.58, z + 2.85), (0.0, z + 3.75)],
                                    win)

    # Machicolated crenellated parapet
    section(m, kx, ky, [(24.95, 10.82), (25.25, 11.40), (25.65, 11.30)], trim, 16,
            math.pi / 8.0)
    if lod < 2:
        n_mer = 16 if lod == 0 else 8
        for k in range(n_mer):
            a = k * math.tau / n_mer
            bx = kx + 11.15 * math.cos(a)
            by = ky + 11.15 * math.sin(a)
            add_rot_block(m, bx, by, 25.62, 1.70, 1.05, 0.92, math.degrees(a) + 90.0, trim)
            add_rot_block(m, bx, by, 26.52, 1.88, 1.18, 0.20, math.degrees(a) + 90.0, stone)
    # Recessed roof deck inside the parapet
    section(m, kx, ky, [(25.35, 9.55), (25.65, 9.55)], slate, 8, math.pi / 8.0)

    # Slender flag/stair turret to the unchanged 29.8 m apex
    tx, ty = kx - 2.2, ky + 1.8
    section(m, tx, ty, [(24.55, 2.35), (27.55, 2.05)], stone, 8, math.pi / 8.0)
    section(m, tx, ty, [(26.85, 2.20), (27.15, 2.42), (27.55, 2.32)], trim, 8, math.pi / 8.0)
    if lod < 2:
        for k in range(4):
            a = k * math.tau / 4 + math.pi / 8.0
            px, py = tx + 2.12 * math.cos(a), ty + 2.12 * math.sin(a)
            add_rot_block(m, px, py, 25.6, 0.95, 0.24, 1.55, math.degrees(a) + 90.0, win)
        for k in range(8 if lod == 0 else 4):
            a = k * math.tau / (8 if lod == 0 else 4)
            px, py = tx + 1.95 * math.cos(a), ty + 1.95 * math.sin(a)
            add_rot_block(m, px, py, 27.55, 0.72, 0.90, 0.50, math.degrees(a) + 90.0, trim)
        # slender iron flagpole and pennant (apex stays 29.8 m)
        section(m, tx, ty, [(27.90, 0.30), (28.15, 0.16), (29.8, 0.07)], dark_st, 8)
        add_rot_block(m, tx, ty, 29.15, 1.20, 0.06, 0.48, 0.0, lead)
    else:
        section(m, tx, ty, [(27.55, 2.0), (29.8, 0.08)], stone, 8)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]

    # 1. Great Hall & West Cliff Range (overlooking the River Wear gorge)
    add_castle_wing(m, -29.0, -10.0, 48.0, 15.0, 15.8, 5.4, 62.0, mats, lod,
                    chimneys=3, gothic=True, courtyard=-1)
    # Projecting West Kitchens / Buttress Wing
    add_castle_wing(m, -40.5, -9.0, 20.0, 11.0, 13.0, 3.8, 62.0, mats, lod,
                    chimneys=1, gothic=True, courtyard=-1)
    # Heavy battered west cliff retaining buttresses descending into the Wear gorge
    if lod < 2:
        for t in (-18, -8, 2, 12):
            rad = math.radians(62.0)
            bx = -35.5 + t * math.cos(rad)
            by = -10.0 + t * math.sin(rad)
            add_rot_block(m, bx, by, BASE, 3.2, 2.4, 8.4, 62.0, dark_st, top=(2.4, 1.6))
            add_rot_block(m, bx, by, -5.6, 2.9, 2.1, 8.0, 62.0, dark_st, top=(2.2, 1.5))
            add_rot_block(m, bx, by, 2.0, 2.5, 1.8, 13.0, 62.0, stone, top=(1.8, 1.2))
            add_rot_block(m, bx, by, 14.4, 2.0, 1.5, 0.5, 62.0, trim)

    # 2. North-West Corner / Norman Chapel Block
    add_castle_wing(m, -11.5, 11.5, 24.5, 14.0, 16.5, 4.6, 28.0, mats, lod,
                    chimneys=2, gothic=True, courtyard=-1)

    # 3. North Gallery & Tunstall's Chapel Range (angled -47 deg across north side)
    add_castle_wing(m, 14.0, 10.5, 42.0, 13.5, 15.5, 4.8, -47.0, mats, lod,
                    chimneys=3, gothic=False, courtyard=-1)
    # Projecting North-East Corner Bastion Tower
    add_rot_block(m, 8.2, 27.5, BASE, 10.5, 10.5, -BASE + 19.5, -47.0, stone,
                  top=(10.9, 10.9))
    add_rot_block(m, 8.2, 27.5, 19.5, 11.4, 11.4, 0.6, -47.0, trim)
    if lod < 2:
        for k in range(9):
            a = k * math.tau / 9.0
            add_rot_block(m, 8.2 + 5.4 * math.cos(a), 27.5 + 5.4 * math.sin(a),
                          20.1, 1.1, 0.6, 0.9, math.degrees(a) + 90.0, stone)
        for k in range(4):
            a = k * math.tau / 4.0 + math.pi / 4.0
            add_rot_block(m, 8.2 + 5.45 * math.cos(a), 27.5 + 5.45 * math.sin(a),
                          15.6, 1.9, 0.28, 2.3, math.degrees(a) + 90.0, trim)
            add_rot_block(m, 8.2 + 5.45 * math.cos(a), 27.5 + 5.45 * math.sin(a),
                          15.75, 1.2, 0.34, 1.95, math.degrees(a) + 90.0, mats["win"])

    # 4. East Connecting Range (linking North Palace Range to the Octagonal Keep)
    add_castle_wing(m, 36.5, -16.5, 34.0, 10.5, 14.2, 3.8, -68.0, mats, lod,
                    chimneys=2, gothic=False, courtyard=-1)

    # 5. Low curtain wall closing the south-west Palace Green gatehouse edge
    add_rot_block(m, -33.5, -28.0, BASE, 14.6, 9.0, 16.0, 62.0, dark_st,
                  top=(14.2, 8.6))
    add_rot_block(m, -33.5, -28.0, 2.0, 14.2, 8.6, 9.5, 62.0, stone)
    add_rot_block(m, -33.5, -28.0, 11.5, 14.8, 9.2, 0.55, 62.0, trim)
    if lod < 2:
        # pointed gate passage and battlemented head
        add_rot_prism_v(m, -33.5, -28.0, 62.0, -4.72, -4.20,
                        [(-2.6, 0.0), (2.6, 0.0), (0.0, 5.4)], mats["win"])
        for k in range(6):
            u = -6.3 + k * 2.52
            add_rot_block(m, *_world_uv(-33.5, -28.0, 62.0, u, -4.45),
                          12.05, 1.3, 0.7, 1.0, 62.0, stone)
        add_rot_block(m, *_world_uv(-33.5, -28.0, 62.0, 0.0, -4.4),
                      12.95, 3.0, 0.28, 2.0, 62.0, trim)

    # 6. Iconic Octagonal Norman Keep on its Motte (way/81522969)
    build_octagonal_keep(m, mats, lod)


if __name__ == "__main__":
    export("durham-castle", SIZE, build, grade=(0.0, 0.0))
