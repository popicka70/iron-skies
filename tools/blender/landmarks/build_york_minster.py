"""York Minster (Cathedral and Metropolitical Church of St Peter), York (spec 0010 R11, england-wales-1944).

1220-1472 Gothic cathedral in pale warm-grey Yorkshire Magnesian limestone and
weathered lead — one of the largest Gothic cathedrals in northern Europe
(160 m long, 72 m across the transepts). Models the mid-1944 standing cathedral:
the massive 72 m flat-topped Perpendicular central lantern tower, twin 60 m
eight-pinnacled western towers flanking the Great West Window ("Heart of
Yorkshire"), wide eight-bay nave, North Transept (Five Sisters lancets), South
Transept (circular Rose Window), eastern choir and Lady Chapel with the Great
East Window (the largest expanse of medieval stained glass in Britain), south
vestry/Zouche Chapel ranges, the flying buttresses of the choir, and the iconic
octagonal Chapter House and vestibule on the north-east side. Standing intact
in mid-1944 (escaped the 29 April 1942 Baedeker raid on York).

OSM anchor: way/28750371 ("York Minster", building=cathedral, historic=cathedral,
wikidata=Q252575, 8,263.0 m2) in the pinned England extract (england-261201.osm.pbf),
oriented envelope 163.938 x 87.955 m with +X bearing 74.8079 deg. Inside this
envelope the cathedral longitudinal axis tilts -12.61 deg clockwise (compass
bearing 87.42 deg: twin west towers at -U, east choir at +U, octagonal Chapter
House at NE +U/+V).

Height source: flat europe-1944 samples the 50 m wales-lake-district-1944 patch
(17.93..21.74 m MSL, env centre 19.65 m, span 3.81 m); europe-30m-tiles-1944
spans 14.09..22.21 m. Deep -9.0 m limestone footings prevent floating on both
terrain sources.

Round 43I (wave 43I, model-only): inside the unchanged 163.938 x 87.955 m
envelope, 90.0 deg heading, Grade point and -9.0 m footings, the elevations now
carry per-bay two-light traceried windows with hood moulds and sills, stepped
buttresses with weathered set-offs, pierced aisle parapets and lead ridge
cresting; the west towers gain three tiers of belfry and image niches, stepped
corner buttresses and crocketed eight-pinnacle crowns around the Great West
Window with its Heart of Yorkshire tracery and gabled portals; the central
lantern gains tall paired louvred belfry openings, string courses, a blind
arcade band, pierced parapet panels and corner pinnacles; the transepts gain the
Five Sisters and a fully traceried Rose Window; the Great East Window is
subdivided into nine lights with transoms; the choir gains flying buttresses;
and the Chapter House gets eight traceried windows, a ribbed pyramidal lead
roof, a finial and radial flying buttresses.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (163.938, 87.955)
BASE = -9.0
AXIS_TILT = math.radians(-12.61)
CT = math.cos(AXIS_TILT)
ST = math.sin(AXIS_TILT)
VC = -5.80  # Main nave/crossing/choir longitudinal axis in aligned (u, v)


def uv_to_xy(u, v):
    return (u * CT - v * ST, u * ST + v * CT)


def make_materials():
    # Warm cream-buff Yorkshire Magnesian limestone (calibrated in-game to avoid midday glare).
    return {
        "stone": material("MagnesianLimestone", (0.235, 0.212, 0.172), 0.91),
        "stone_dark": material("WeatheredYorkStone", (0.165, 0.148, 0.120), 0.94),
        "stone_light": material("DressedYorkAshlar", (0.285, 0.258, 0.212), 0.88),
        "trim": material("CarvedYorkLimestone", (0.275, 0.250, 0.205), 0.88),
        "lead": material("MinsterLeadRoof", (0.14, 0.152, 0.165), 0.72, 0.24),
        "glass": material("DarkGothicGlass", (0.04, 0.046, 0.056), 0.40),
    }


def uv_box(m, u0, u1, v0, v1, z0, z1, mat):
    """Axis-aligned box in the aligned cathedral frame (CCW ring, outward normals)."""
    if u0 > u1:
        u0, u1 = u1, u0
    if v0 > v1:
        v0, v1 = v1, v0
    lo = [(uv_to_xy(u0, v0)[0], uv_to_xy(u0, v0)[1], z0),
          (uv_to_xy(u1, v0)[0], uv_to_xy(u1, v0)[1], z0),
          (uv_to_xy(u1, v1)[0], uv_to_xy(u1, v1)[1], z0),
          (uv_to_xy(u0, v1)[0], uv_to_xy(u0, v1)[1], z0)]
    hi = [(x, y, z1) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def rot_box(m, cu, cv, z0, length, width, height, yaw, mat, *, top=(1.0, 1.0)):
    """Box with local X along yaw and local Y across it, in the aligned frame."""
    ca, sa = math.cos(yaw), math.sin(yaw)
    hl, hw = length * 0.5, width * 0.5
    tl, tw = hl * top[0], hw * top[1]
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    lo = []
    hi = []
    for dx, dy in corners:
        u, v = cu + ca * dx * hl - sa * dy * hw, cv + sa * dx * hl + ca * dy * hw
        lo.append((*uv_to_xy(u, v), z0))
        u, v = cu + ca * dx * tl - sa * dy * tw, cv + sa * dx * tl + ca * dy * tw
        hi.append((*uv_to_xy(u, v), z0 + height))
    m.prism(lo, hi, mat)


def face_window(m, mats, u, v, nu, nv, z0, w, h, lod, *,
                lights=2, louvre=False, hood=True, sill=True, depth=0.32):
    """Two-light traceried lancet (or louvred belfry opening) on a flat wall face.

    (nu, nv) is the outward wall normal in the aligned frame: the glass sits
    0.06 m proud of the wall so the dark panel reads, every stone member
    protrudes further and no two parallel outer faces are coplanar.
    """
    glass, stone, shade = mats["glass"], mats["trim"], mats["stone_dark"]
    yaw = math.atan2(-nu, nv)
    tu, tv = nv, -nu

    # Recessed dark window panel.
    rot_box(m, u + nu * (0.06 - depth * 0.5), v + nv * (0.06 - depth * 0.5),
            z0, w, depth, h, yaw, glass)
    if lod >= 2:
        return
    # Jambs.
    for s in (-1, 1):
        a = s * (w * 0.5 + 0.16)
        rot_box(m, u + tu * a - nu * 0.03, v + tv * a - nv * 0.03,
                z0 - 0.18, 0.32, 0.40, h + 0.55, yaw, stone)
    if sill and lod == 0:
        rot_box(m, u - nu * 0.02, v - nv * 0.02, z0 - 0.48, w + 0.80, 0.46, 0.36, yaw, stone)
    if hood and lod == 0:
        for i, (frac, extra, hh) in enumerate(((1.0, 0.56, 0.30), (0.68, 0.40, 0.28), (0.38, 0.24, 0.26))):
            rot_box(m, u - nu * 0.02, v - nv * 0.02, z0 + h + 0.02 + i * 0.30,
                    w * frac + extra, 0.42, hh, yaw, stone)
    if lights >= 2 and lod == 0:
        for i in range(1, lights):
            a = w * (i / lights - 0.5)
            rot_box(m, u + tu * a + nu * 0.02, v + tv * a + nv * 0.02,
                    z0, 0.15, 0.40, h - 0.10, yaw, stone)
    if louvre and lod == 0:
        n = 5
        for i in range(n):
            zz = z0 + h * (0.14 + 0.70 * i / (n - 1))
            rot_box(m, u + nu * 0.02, v + nv * 0.02, zz, w - 0.36, 0.34, 0.15, yaw, shade)


def add_uv_block(m, u, v, z, du, dv, h, mat, *, top=None):
    tu, tv = top if top is not None else (du, dv)

    def ring(zz, w, l):
        pts = [
            (u - w * 0.5, v - l * 0.5),
            (u + w * 0.5, v - l * 0.5),
            (u + w * 0.5, v + l * 0.5),
            (u - w * 0.5, v + l * 0.5),
        ]
        return [(*uv_to_xy(pu, pv), zz) for pu, pv in pts]

    m.prism(ring(z, du, dv), ring(z + h, tu, tv), mat)


def add_uv_section(m, u, v, levels, mat, sides=8, phase=0.0):
    cx, cy = uv_to_xy(u, v)
    section(m, cx, cy, levels, mat, sides, phase + AXIS_TILT)


def add_pinnacle(m, u, v, z, w, h, mat, lod, *, crockets=False):
    add_uv_block(m, u, v, z, w, w, h * 0.44, mat, top=(w * 0.76, w * 0.76))
    add_uv_section(
        m, u, v,
        [(z + h * 0.44, w * 0.48), (z + h * 0.85, w * 0.15), (z + h, 0.04)],
        mat, (8, 6, 4)[lod], math.pi / 4.0,
    )
    if crockets and lod == 0:
        for k in range(4):
            a = math.tau * k / 4 + math.pi / 4
            for level in (0.56, 0.78):
                rr = w * (1.05 - level) * 0.5
                add_uv_block(m, u + rr * math.cos(a), v + rr * math.sin(a),
                             z + h * level, w * 0.24, w * 0.24, h * 0.10, mat)


def add_lancet(m, mats, u, v, nu, nv, z0, w, h, lod, **kw):
    face_window(m, mats, u, v, nu, nv, z0, w, h, lod, **kw)


def build_central_lantern_tower(m, mats, lod):
    """Massive 72 m flat-topped Perpendicular square central lantern tower."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]
    light = mats["stone_light"]

    tu, tv = -0.85, VC
    w = 21.0

    # Broad square lantern tower rising from crossing (z = 26.0 .. 70.0 m)
    add_uv_block(m, tu, tv, 23.75, w, w, 46.25, stone)
    # Mid-stage horizontal stringcourses (three bands)
    for zb, ww in ((30.6, w + 0.7), (38.6, w + 0.8), (46.6, w + 0.8), (54.4, w + 0.9), (62.2, w + 0.9)):
        add_uv_block(m, tu, tv, zb, ww, ww, 0.55, light)
    add_uv_block(m, tu, tv, 41.0, w + 0.8, w + 0.8, 0.9, trim)
    add_uv_block(m, tu, tv, 69.2, w + 1.0, w + 1.0, 1.2, trim)
    # Crenellated openwork battlement parapet reaching 72.0 m
    for sx in (-1, 1):
        add_uv_block(m, tu + sx * (w * 0.46), tv, 70.4, 1.0, w, 1.7, trim)
        add_uv_block(m, tu, tv + sx * (w * 0.46), 70.4, w, 1.0, 1.7, trim)
    # Flat leaded platform inside the lantern parapet
    add_uv_block(m, tu, tv, 69.88, w - 1.8, w - 1.8, 0.66, mats["lead"])
    # Pierced parapet panels read as dark voids cut through the battlements.
    if lod == 0:
        n_pierce = 9
        for i in range(n_pierce):
            a = -w * 0.42 + (i + 0.5) * (w * 0.84 / n_pierce)
            for side in (-1, 1):
                add_uv_block(m, tu + side * (w * 0.46 + 0.52), tv + a, 70.9, 0.10, 0.55, 0.75, glass)
                add_uv_block(m, tu + a, tv + side * (w * 0.46 + 0.52), 70.9, 0.55, 0.10, 0.75, glass)

    # Double clasping Perpendicular corner buttresses rising full height to 72.4 m
    for su in (-1, 1):
        for sv in (-1, 1):
            cu, cv = tu + su * (w * 0.48), tv + sv * (w * 0.48)
            add_uv_block(m, cu, cv, 23.75, 3.2, 3.2, 48.65, dark_st, top=(2.8, 2.8))
            add_uv_block(m, cu, cv, 71.8, 2.8, 2.8, 0.9, trim)
            if lod == 0:
                add_pinnacle(m, cu, cv, 72.2, 1.5, 0.5, trim, lod)

    # Twin gigantic Perpendicular lantern windows on all 4 faces (z = 42.5 .. 66.5 m)
    if lod < 2:
        for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            for off in (-4.0, 4.0):
                add_lancet(m, mats, tu + du * (w * 0.5 + 0.05) + (0 if du else off),
                           tv + dv * (w * 0.5 + 0.05) + (off if du else 0),
                           du, dv, 42.5, 3.9, 21.0, lod, lights=2, hood=False, sill=False, louvre=True)
                if lod == 0:
                    add_uv_block(m, tu + du * (w * 0.5 + 0.16) + (0 if du else off),
                                 tv + dv * (w * 0.5 + 0.16) + (off if du else 0),
                                 41.6, 0.34 if du else 4.6, 4.6 if du else 0.34, 0.8, light)
        # Blind arcade band below the belfry stage (six narrow recesses per face)
        for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            for k in range(4):
                a = -5.2 + k * 3.2
                add_uv_block(m, tu + du * (w * 0.5 + 0.08) + (0 if du else a),
                             tv + dv * (w * 0.5 + 0.08) + (a if du else 0),
                             33.2, 0.22 if du else 1.25, 1.25 if du else 0.22, 5.4, dark_st)


def build_west_towers(m, mats, lod):
    """Twin 60 m Decorated/Perpendicular west towers with iconic 8-pinnacle crowns."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]
    light = mats["stone_light"]

    tu = -71.5
    w = 13.4
    # South-west tower (V=-18.0) & North-west tower (V=+6.4)
    for tv in (-18.0, 6.4):
        add_uv_block(m, tu, tv, BASE, w + 0.8, w + 0.8, -BASE + 2.0, dark_st)
        add_uv_block(m, tu, tv, 2.0, w, w, 51.0, stone)
        for zb in (18.0, 34.0, 52.2):
            add_uv_block(m, tu, tv, zb, w + 0.8, w + 0.8, 0.8, trim)
        for zb in (10.2, 26.2, 42.0):
            add_uv_block(m, tu, tv, zb, w + 0.55, w + 0.55, 0.45, light)
        # Openwork parapet (53.0..54.8 m) over a flat leaded tower roof
        for sx in (-1, 1):
            add_uv_block(m, tu + sx * (w * 0.46), tv, 53.0, 0.85, w, 1.8, trim)
            add_uv_block(m, tu, tv + sx * (w * 0.46), 53.0, w, 0.85, 1.8, trim)
        add_uv_block(m, tu, tv, 52.88, w - 1.7, w - 1.7, 0.61, mats["lead"])
        # Stepped corner buttresses & 8-pinnacle York Minster tower crown reaching 60.2 m!
        for su in (-1, 1):
            for sv in (-1, 1):
                cu, cv = tu + su * (w * 0.48), tv + sv * (w * 0.48)
                add_uv_block(m, cu, cv, BASE, 3.1, 3.1, -BASE + 6.0, dark_st, top=(2.7, 2.7))
                add_uv_block(m, cu, cv, 6.0, 2.7, 2.7, 47.2, dark_st, top=(2.2, 2.2))
                add_uv_block(m, cu, cv, 24.0, 2.55, 2.55, 29.2, light, top=(2.0, 2.0))
                add_pinnacle(m, cu, cv, 53.2, 1.85, 7.0, trim, lod, crockets=True)
        # 4 intermediate face pinnacles (characteristic York Minster 8-pinnacle silhouette!)
        if lod < 2:
            for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                add_pinnacle(m, tu + du * (w * 0.48), tv + dv * (w * 0.48),
                             53.5, 1.25, 5.2, trim, lod, crockets=True)
        # Two tiers of tall louvred Gothic belfry openings and image niches on every face
        for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            fu = tu + du * (w * 0.5 + 0.05)
            fv = tv + dv * (w * 0.5 + 0.05)
            add_lancet(m, mats, fu, fv, du, dv, 37.4, 5.0, 11.6, lod, lights=2, louvre=True)
            add_lancet(m, mats, fu, fv, du, dv, 20.6, 4.0, 9.0, lod, lights=2, hood=True)
            if lod == 0:
                add_lancet(m, mats, fu, fv, du, dv, 9.4, 2.6, 5.6, lod, lights=1, hood=True)

    # Central West Front screen, triple portal, Great West Window ("Heart of Yorkshire") & gable
    add_uv_block(m, tu, VC, BASE, 12.8, 12.0, -BASE + 28.5, stone)
    # Pitched lead roof connecting the West Front gable cleanly into the nave roof
    add_uv_block(m, tu + 0.8, VC, 28.36, 13.6, 12.6, 6.44, mats["lead"], top=(13.6, 0.6))
    add_uv_block(m, tu - 5.8, VC, 28.36, 1.6, 12.6, 7.74, trim, top=(1.6, 1.0))
    # Stepped stone gable face with raking cornices and a cross finial (34.8 m apex).
    for i, (ww, zz, hh) in enumerate(((12.0, 28.5, 1.55), (9.7, 30.05, 1.55),
                                      (7.3, 31.6, 1.55), (4.8, 33.15, 1.4), (2.4, 34.55, 0.9))):
        add_uv_block(m, -77.92, VC, zz, 0.42, ww, hh, trim)
    m.beam(uv_to_xy(-77.7, VC - 5.8) + (28.6,), uv_to_xy(-77.7, VC) + (34.9,), 0.34, trim, sides=4)
    m.beam(uv_to_xy(-77.7, VC + 5.8) + (28.6,), uv_to_xy(-77.7, VC) + (34.9,), 0.34, trim, sides=4)
    m.beam(uv_to_xy(-77.7, VC) + (34.8,), uv_to_xy(-77.7, VC) + (36.4,), 0.18, trim, sides=6, end_width=0.06)
    m.beam(uv_to_xy(-77.75, VC - 0.5) + (35.6,), uv_to_xy(-77.75, VC + 0.5) + (35.6,), 0.16, trim, sides=4)

    # Great West Window: nine lights, two transoms and the flowing Heart of Yorkshire head.
    xf = -77.9
    if lod < 2:
        add_uv_block(m, xf - 0.18, VC, 11.2, 0.4, 9.4, 14.2, glass)
        # Stone frame: three orders of moulding around the whole light.
        add_uv_block(m, xf - 0.30, VC - 4.95, 10.8, 0.55, 0.55, 15.2, trim)
        add_uv_block(m, xf - 0.30, VC + 4.95, 10.8, 0.55, 0.55, 15.2, trim)
        add_uv_block(m, xf - 0.34, VC, 10.2, 0.62, 10.8, 0.9, light)
        # Nine mullions and two transoms.
        for k in range(-4, 5):
            add_uv_block(m, xf - 0.40, VC + k * 1.05, 11.2, 0.36, 0.16, 13.6, trim)
        for zt in (15.8, 20.4):
            add_uv_block(m, xf - 0.38, VC, zt, 0.34, 9.0, 0.22, trim)
        # Arched head with three orders.
        for i, (hh, ww) in enumerate(((0.5, 9.0), (1.3, 7.6), (2.2, 5.8), (3.0, 3.6))):
            add_uv_block(m, xf - 0.32 - 0.04 * i, VC, 25.5 + i * 0.62, 0.5, ww, hh, trim)
        # Heart of Yorkshire tracery: quatrefoil ring at the head.
        rq = 1.55
        zq = 23.8
        n_r = 14 if lod == 0 else 9
        for k in range(n_r):
            a0 = math.tau * k / n_r
            a1 = math.tau * (k + 1) / n_r
            p = uv_to_xy(xf - 0.48, VC + rq * math.cos(a0)) + (zq + rq * math.sin(a0),)
            q = uv_to_xy(xf - 0.48, VC + rq * math.cos(a1)) + (zq + rq * math.sin(a1),)
            m.beam(p, q, 0.28, trim, sides=4)
        # Three gabled portals: nested archivolts around dark recessed doors.
        for pv, pw, ph in ((VC, 5.2, 7.6), (VC - 4.1, 2.1, 4.4), (VC + 4.1, 2.1, 4.4)):
            add_uv_block(m, xf - 0.10, pv, 0.0, 0.34, pw - 1.0, ph - 0.4, glass)
            for k, (dz, dw) in enumerate(((0.0, 1.0), (0.5, 0.72), (0.95, 0.48))):
                add_uv_block(m, xf - 0.30 - 0.10 * k, pv - pw * 0.5 * dw, 0.0, 0.42, 0.9, ph * dw, trim)
                add_uv_block(m, xf - 0.30 - 0.10 * k, pv + pw * 0.5 * dw, 0.0, 0.42, 0.9, ph * dw, trim)
            for i, (ww, hh) in enumerate(((1.0, 0.55), (0.72, 0.42), (0.44, 0.30))):
                add_uv_block(m, xf - 0.34 - 0.06 * i, pv, ph - 0.2 + i * 0.42, 0.5, pw * ww, hh, trim)


def build_body_and_transepts(m, mats, lod):
    """Nave, wide North & South Transepts (with Rose Window), Choir & East End."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    lead = mats["lead"]
    glass = mats["glass"]
    light = mats["stone_light"]

    # 1. Nave (U in [-64.5, -16.0]) & Choir/Lady Chapel (U in [+14.4, +81.0])
    for ua, ub, n_bays in ((-64.5, -16.0, 7), (14.4, 81.0, 9)):
        ul = ub - ua
        uc = 0.5 * (ua + ub)
        # Wide lower aisles (37.6 m total width: V in [-24.6, +13.0])
        add_uv_block(m, uc, VC, BASE, ul, 37.6, -BASE + 16.5, stone)
        for sy in (-1, 1):
            add_uv_block(m, uc, VC + sy * 14.0, 16.38, ul, 9.6, 3.72, lead, top=(ul, 1.2))
        # Tall wide clerestory & pitched lead roof (ridge at 34.8 m)
        add_uv_block(m, uc, VC, 16.5, ul, 18.6, 12.0, stone)
        add_uv_block(m, uc, VC, 28.36, ul, 19.0, 6.44, lead, top=(ul - 1.2, 0.6))
        # Lead ridge cresting along the nave/choir roof
        if lod < 2:
            add_uv_block(m, uc, VC, 34.55, ul - 2.4, 0.30, 0.42, lead)
        # Tall buttresses with pinnacles & traceried windows along aisles & clerestory
        for k in range(n_bays):
            wu = ua + (k + 0.5) * (ul / n_bays)
            for sy in (-1, 1):
                if lod < 2:
                    add_lancet(m, mats, wu, VC + sy * 18.82, 0, sy, 2.4, 3.3, 9.2, lod,
                               lights=2)
                    add_lancet(m, mats, wu, VC + sy * 9.42, 0, sy, 19.6, 3.0, 7.3, lod,
                               lights=2, sill=False)
                # Pierced aisle parapet: three merlons per bay on the outer eave.
                if lod == 0:
                    for i in range(2):
                        mm = ua + (k + (i + 0.5) / 2) * (ul / n_bays)
                        add_uv_block(m, mm, VC + sy * 18.62, 16.5, 1.15, 0.42, 1.15, stone)
                if k > 0:
                    bu = ua + k * (ul / n_bays)
                    for sy in (-1, 1):
                        add_uv_block(m, bu, VC + sy * 19.55, BASE, 1.5, 2.3, -BASE + 3.4, dark_st)
                        add_uv_block(m, bu, VC + sy * 19.45, 3.4, 1.35, 2.1, 8.4, dark_st)
                        if lod == 0:
                            add_uv_block(m, bu, VC + sy * 19.35, 11.8, 1.2, 1.9, 5.2, dark_st)
                        if lod < 2:
                            add_uv_block(m, bu, VC + sy * 19.42, 17.0, 1.7, 1.4, 0.55, light)
                        if lod == 0:
                            add_pinnacle(m, bu, VC + sy * 19.42, 17.55, 1.3, 4.8, trim, lod)
        # Flying buttresses carrying the clerestory over the choir aisles.
        if lod < 2 and ua > 0:
            for k in range(1, n_bays - 1, 2):
                bu = ua + k * (ul / n_bays)
                for sy in (-1, 1):
                    p0 = uv_to_xy(bu, VC + sy * 18.9) + (20.0,)
                    p1 = uv_to_xy(bu + 0.9, VC + sy * 12.6) + (25.4,)
                    p2 = uv_to_xy(bu, VC + sy * 9.5) + (27.8,)
                    m.beam(p0, p1, 0.55, light, depth=0.9, sides=4)
                    m.beam(p1, p2, 0.50, light, depth=0.85, sides=4)

    # Projecting Eastern Choir Transept bays (U in [+47, +55], V = +16.4 & -29.0)
    for tv_e in (14.5, -26.5):
        add_uv_block(m, 51.0, tv_e, BASE, 8.2, 6.0, -BASE + 28.0, stone)
        add_uv_block(m, 51.0, tv_e, 27.88, 8.0, 5.8, 4.62, lead, top=(1.0, 4.8))
        if lod < 2:
            for sy in (-1, 1):
                add_lancet(m, mats, 51.0, tv_e + sy * 3.4, 0, sy, 8.0, 3.6, 13.0, lod, lights=2)

    # Grand Flat Perpendicular East Wall & Great East Window (at U = +81.0)
    add_uv_block(m, 80.5, VC, 28.36, 1.8, 19.0, 7.36, trim, top=(1.8, 1.2))
    for sv in (-1, 1):
        add_uv_block(m, 80.5, VC + sv * 18.8, BASE, 3.4, 3.4, -BASE + 34.0, dark_st)
        add_pinnacle(m, 80.5, VC + sv * 18.8, 34.0, 2.4, 9.5, trim, lod)
        add_pinnacle(m, 80.5, VC + sv * 9.5, 29.0, 2.0, 8.0, trim, lod)
    if lod < 2:
        # Huge Great East Window (largest expanse of medieval stained glass in Britain!)
        xe = 81.06
        add_uv_block(m, xe, VC, 6.0, 0.42, 10.2, 18.5, glass)
        # Stone frame, nine lights and three transoms.
        for sv in (-1, 1):
            add_uv_block(m, xe + 0.20, VC + sv * 5.3, 5.4, 0.45, 0.6, 19.4, trim)
        add_uv_block(m, xe + 0.18, VC, 5.0, 0.5, 11.4, 0.85, light)
        for k in range(-4, 5):
            add_uv_block(m, xe + 0.24, VC + k * 1.12, 6.0, 0.28, 0.16, 18.2, trim)
        for zt in (10.4, 14.6, 18.6):
            add_uv_block(m, xe + 0.26, VC, zt, 0.26, 10.0, 0.24, trim)
        for i, (hh, ww) in enumerate(((0.5, 10.2), (1.2, 8.8), (2.0, 7.0), (2.7, 4.8))):
            add_uv_block(m, xe + 0.22 + 0.04 * i, VC, 24.3 + i * 0.55, 0.4, ww, hh, trim)

    # 2. Great North & South Transepts (U in [-16.1, +14.4], V in [-41.8, +30.5] = 72.3 m!)
    tu_tr = -0.85
    add_uv_block(m, tu_tr, VC, BASE, 30.5, 72.3, -BASE + 16.8, stone)
    # Central tall transept clerestory & pitched lead roof (ridge along V at 34.8 m)
    add_uv_block(m, tu_tr, VC, 16.8, 18.6, 72.3, 11.7, stone)
    add_uv_block(m, tu_tr, VC, 28.36, 19.0, 72.0, 6.44, lead, top=(0.6, 70.0))
    # Lean-to transept aisle roofs
    for su in (-1, 1):
        add_uv_block(m, tu_tr + su * 12.2, VC, 16.68, 6.2, 72.0, 3.32, lead, top=(1.0, 71.0))
    if lod < 2:
        add_uv_block(m, tu_tr, VC, 34.55, 0.30, 71.2, 0.42, lead)
        # Twin tiers of traceried windows and stepped buttresses along both transept flanks.
        for k in range(4):
            wv = -34.0 + k * 21.5
            for su in (-1, 1):
                add_lancet(m, mats, tu_tr + su * 15.3, wv, su, 0, 2.6, 3.2, 9.0, lod, lights=2)
                add_lancet(m, mats, tu_tr + su * 9.45, wv, su, 0, 19.8, 2.8, 7.0, lod,
                           lights=2, sill=False)
            if 0 < k:
                bv = -34.0 + (k - 0.5) * 21.5
                for su in (-1, 1):
                    add_uv_block(m, tu_tr + su * 15.7, bv, BASE, 1.5, 1.5, -BASE + 17.0, dark_st)
                    add_uv_block(m, tu_tr + su * 15.6, bv, 17.0, 1.4, 1.4, 0.5, light)

    # South Transept Facade (V=-41.8): Iconic Circular Rose Window + steep gable + turrets!
    add_uv_block(m, tu_tr, -41.4, 28.5, 19.0, 1.5, 7.6, trim, top=(1.2, 1.5))
    for su in (-1, 1):
        add_uv_block(m, tu_tr + su * 9.6, -41.4, BASE, 3.0, 3.0, -BASE + 31.0, dark_st)
        add_pinnacle(m, tu_tr + su * 9.6, -41.4, 28.3, 2.2, 10.2, trim, lod, crockets=True)
        add_pinnacle(m, tu_tr + su * 15.0, -41.4, 18.0, 1.8, 7.0, trim, lod)
    if lod < 2:
        # Three lancets below + circular 7 m South Rose Window!
        for lu in (-4.4, 0.0, 4.4):
            add_lancet(m, mats, tu_tr + lu, -41.95, 0, -1, 10.0, 2.5, 11.5, lod, lights=1)
        rn = 16 if lod == 0 else 10
        rb, rf = [], []
        for k in range(rn):
            a = math.tau * k / rn
            pu = tu_tr + 3.6 * math.cos(a)
            pz = 26.8 + 3.6 * math.sin(a)
            rb.append((*uv_to_xy(pu, -41.7), pz))
            rf.append((*uv_to_xy(pu, -42.18), pz))
        m.prism(rb, rf, glass)
        # Stone outer ring, twelve radial mullions and the central boss.
        for k in range(rn):
            a0 = math.tau * k / rn
            a1 = math.tau * (k + 1) / rn
            p = uv_to_xy(tu_tr + 4.0 * math.cos(a0), -42.28) + (26.8 + 4.0 * math.sin(a0),)
            q = uv_to_xy(tu_tr + 4.0 * math.cos(a1), -42.28) + (26.8 + 4.0 * math.sin(a1),)
            m.beam(p, q, 0.34, trim, sides=4)
        n_sp = 12 if lod == 0 else 8
        for k in range(n_sp):
            a = math.tau * k / n_sp
            p = uv_to_xy(tu_tr + 0.35 * math.cos(a), -42.30) + (26.8 + 0.35 * math.sin(a),)
            q = uv_to_xy(tu_tr + 3.6 * math.cos(a), -42.30) + (26.8 + 3.6 * math.sin(a),)
            m.beam(p, q, 0.16, trim, sides=4)
        add_uv_block(m, tu_tr, -42.34, 26.55, 0.5, 0.5, 0.5, trim)

    # North Transept Facade (V=+30.5): Iconic Five Sisters tall narrow lancets!
    add_uv_block(m, tu_tr, 30.1, 28.5, 19.0, 1.5, 7.6, trim, top=(1.2, 1.5))
    for su in (-1, 1):
        add_pinnacle(m, tu_tr + su * 9.6, 30.1, 28.3, 2.2, 10.2, trim, lod, crockets=True)
    if lod < 2:
        for lu in (-5.2, -2.6, 0.0, 2.6, 5.2):
            add_lancet(m, mats, tu_tr + lu, 30.38, 0, 1, 5.0, 1.5, 18.5, lod,
                       lights=1, hood=False, sill=False)
        # Continuous stone mullions and sill between the five sisters.
        for lu in (-3.9, -1.3, 1.3, 3.9):
            add_uv_block(m, tu_tr + lu, 30.70, 5.0, 0.34, 0.32, 16.4, trim)
        add_uv_block(m, tu_tr, 30.72, 4.4, 11.6, 0.5, 0.6, light)

    # 3. South Vestry / Zouche Chapel / Treasury annexes (matching OSM south projections)
    add_uv_block(m, -24.0, -31.8, BASE, 16.0, 14.2, -BASE + 10.5, stone)
    add_uv_block(m, -24.0, -31.8, 10.36, 15.8, 14.0, 2.94, lead, top=(12.0, 0.8))
    add_uv_block(m, 22.0, -28.8, BASE, 15.0, 9.2, -BASE + 11.2, stone)
    add_uv_block(m, 22.0, -28.8, 11.06, 14.8, 9.0, 2.74, lead, top=(12.0, 0.8))
    add_uv_block(m, 38.4, -26.5, BASE, 18.0, 5.4, -BASE + 10.5, dark_st)
    if lod < 2:
        for wu in (-28.0, -24.0, -20.0):
            add_lancet(m, mats, wu, -39.05, 0, -1, 3.6, 2.6, 6.0, lod, lights=2, sill=False)
        for wu in (18.0, 23.0, 26.5):
            add_lancet(m, mats, wu, -33.55, 0, -1, 3.4, 2.2, 6.2, lod, lights=2, sill=False)

    # 4. Iconic Octagonal Chapter House & L-shaped Vestibule (NE side!)
    # Vestibule connecting North Transept to Chapter House (U in [5.8, 22.4], V in [30.5, 44.2])
    add_uv_block(m, 14.0, 37.2, BASE, 16.5, 13.6, -BASE + 15.5, stone)
    add_uv_block(m, 14.0, 37.2, 15.36, 16.2, 13.4, 4.34, lead, top=(13.5, 0.8))
    # Octagonal Chapter House (centred at U=+33.4, V=+40.0, radius 11.5 m, conical roof 35.5 m!)
    add_uv_section(m, 33.4, 40.0, [(BASE, 11.8), (19.5, 11.5)], stone, 8, math.pi / 8.0)
    add_uv_section(m, 33.4, 40.0, [(19.5, 11.8), (20.4, 11.8)], trim, 8, math.pi / 8.0)
    add_uv_section(m, 33.4, 40.0, [(20.4, 11.4), (35.5, 0.35)], lead, 8, math.pi / 8.0)
    # Eight projecting Gothic buttresses & pinnacles around the Chapter House octagon
    for k in range(8):
        a = math.pi / 8.0 + k * math.tau / 8.0
        bu = 33.4 + 11.8 * math.cos(a)
        bv = 40.0 + 11.8 * math.sin(a)
        add_uv_block(m, bu, bv, BASE, 1.8, 1.8, -BASE + 20.5, dark_st)
        add_uv_block(m, bu, bv, 8.0, 2.3, 2.3, 0.6, light)
        if lod < 2:
            add_pinnacle(m, bu, bv, 20.5, 1.35, 5.8, trim, lod)
        if lod == 0:
            # Radial flying buttress from each pier head to an outer weathered pier.
            p0 = uv_to_xy(33.4 + 12.5 * math.cos(a), 40.0 + 12.5 * math.sin(a)) + (15.6,)
            p1 = uv_to_xy(33.4 + 13.6 * math.cos(a), 40.0 + 13.6 * math.sin(a)) + (11.4,)
            p2 = uv_to_xy(33.4 + 13.8 * math.cos(a), 40.0 + 13.8 * math.sin(a)) + (BASE,)
            m.beam(p0, p1, 0.55, trim, sides=4)
            m.beam(p1, p2, 0.85, dark_st, sides=4)
    # Eight traceried windows between the buttresses (flat octagon faces, radius 10.62 m).
    if lod < 2:
        for k in range(8):
            a = k * math.tau / 8.0
            r_face = 11.5 * math.cos(math.pi / 8.0)
            cu = 33.4 + r_face * math.cos(a)
            cv = 40.0 + r_face * math.sin(a)
            add_lancet(m, mats, cu, cv, math.cos(a), math.sin(a), 6.0, 3.0, 11.0, lod,
                       lights=2, sill=False)
    # Ribbed lead crown and a small finial at the apex (35.5 m).
    if lod < 2:
        for k in range(8):
            a = math.pi / 8.0 + k * math.tau / 8.0
            p = uv_to_xy(33.4 + 11.0 * math.cos(a), 40.0 + 11.0 * math.sin(a)) + (20.5,)
            q = uv_to_xy(33.4 + 0.35 * math.cos(a), 40.0 + 0.35 * math.sin(a)) + (35.4,)
            m.beam(p, q, 0.32, lead, sides=4)
    add_uv_section(m, 33.4, 40.0, [(35.4, 0.42), (35.9, 0.34), (36.5, 0.06)], trim, 8, math.pi / 8)


def build(m, lod):
    mats = make_materials()
    build_body_and_transepts(m, mats, lod)
    build_central_lantern_tower(m, mats, lod)
    build_west_towers(m, mats, lod)


if __name__ == "__main__":
    export("york-minster", SIZE, build, grade=uv_to_xy(-0.85, VC))
