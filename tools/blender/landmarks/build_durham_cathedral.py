"""Durham Cathedral, County Durham (spec 0010 R19, scotland-north-england-1944).

1093-1133 Norman Romanesque cathedral crowning the wooded peninsula above the
River Wear in warm honey-grey Durham sandstone and weathered lead. Models the
full mid-1944 standing cathedral and monastic cloister complex: the monumental
66 m square central crossing tower with stepped upper belfry stage and corner
pinnacles, twin 44 m battlemented western towers with corner turrets, the
cliff-perched Galilee Chapel (1175) on the west bluff, eight-bay Norman nave,
north and south transepts, choir, eastern Chapel of the Nine Altars (1242-80)
with its rose window, plus the four-sided monastic Cloister Garth, Monks'
Dormitory, Refectory, octagonal Prior's Kitchen, and apsidal Chapter House.
Intact in mid-1944 (escaped wartime bombing).

OSM anchor: relation/3584722 ("Durham Cathedral", building=cathedral,
wikidata=Q746207) in the pinned England extract (england-261201.osm.pbf),
9,891.4 m2 outer footprint with cloister garth inner ring, oriented envelope
152.484 x 112.671 m with +X bearing 88.5696 deg. Inside this envelope the
cathedral longitudinal axis tilts -8.14 deg clockwise (Galilee Chapel at -U,
Chapel of the Nine Altars at +U).

Height source: flat europe-1944 samples the 50 m wales-lake-district-1944 patch
(64.68..75.81 m MSL across the peninsula, env centre 67.24 m, crossing ~71 m);
europe-30m-tiles-1944 spans 63.37..77.73 m. Grade is anchored at the central
crossing tower; -14.0 m sandstone cliff footings prevent floating over the
River Wear bluff on both terrain sources.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (152.484, 112.671)
BASE = -14.0
AXIS_TILT = math.radians(-8.14)
CT = math.cos(AXIS_TILT)
ST = math.sin(AXIS_TILT)
VC = 28.5  # Cathedral nave/choir/crossing centreline in aligned (u, v)


def uv_to_xy(u, v):
    return (u * CT - v * ST, u * ST + v * CT)


def make_materials():
    # Weathered honey-grey-buff Durham Coal Measures sandstone (darkened for midday sun).
    return {
        "stone": material("DurhamSandstone", (0.228, 0.188, 0.135), 0.92),
        "stone_mid": material("DurhamSandstoneMid", (0.268, 0.222, 0.160), 0.91),
        "stone_warm": material("DurhamWarmAshlar", (0.312, 0.258, 0.182), 0.90),
        "stone_dark": material("WeatheredDurhamStone", (0.145, 0.120, 0.088), 0.95),
        "trim": material("DressedDurhamAshlar", (0.352, 0.298, 0.214), 0.89),
        "lead": material("CathedralLeadRoof", (0.130, 0.142, 0.155), 0.72, 0.24),
        "slate": material("CloisterSlateRoof", (0.100, 0.108, 0.120), 0.80),
        "glass": material("DarkNormanWindow", (0.040, 0.045, 0.055), 0.42),
    }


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


def add_pinnacle(m, u, v, z, w, h, mat, lod, trim=None):
    trim = trim or mat
    add_uv_block(m, u, v, z, w, w, h * 0.45, mat, top=(w * 0.78, w * 0.78))
    add_uv_section(
        m, u, v,
        [(z + h * 0.45, w * 0.50), (z + h * 0.85, w * 0.16), (z + h, 0.05)],
        trim, (8, 6, 4)[lod], math.pi / 4.0,
    )


def _u_beam(m, a, b, width, mat, *, depth=None, sides=4):
    (u0, v0, z0), (u1, v1, z1) = a, b
    p0 = (*uv_to_xy(u0, v0), z0)
    p1 = (*uv_to_xy(u1, v1), z1)
    m.beam(p0, p1, width, mat, depth=depth, sides=sides)


def _window_v(m, u, v_face, width, z0, z1, mats, lod, *, dirn=1, arch=True,
              frame=True):
    """Lancet/rectangular opening in a wall whose face normal is +/- V."""
    glass, trim = mats["glass"], mats["trim"]
    add_uv_block(m, u, v_face + dirn * 0.02, z0, width, 0.16, z1 - z0, glass)
    if not frame:
        return
    fd = 0.26
    add_uv_block(m, u - width * 0.5 - 0.16, v_face + dirn * 0.06, z0,
                 0.30, fd, z1 - z0 + 0.24, trim)
    add_uv_block(m, u + width * 0.5 + 0.16, v_face + dirn * 0.06, z0,
                 0.30, fd, z1 - z0 + 0.24, trim)
    add_uv_block(m, u, v_face + dirn * 0.06, z1 + 0.12, width + 0.62, fd, 0.26, trim)
    add_uv_block(m, u, v_face + dirn * 0.15, z0 - 0.12, width + 0.52, 0.42, 0.18, trim)
    if arch and lod == 0:
        # pointed arch head in two shallow raking courses
        apex = z1 + width * 0.55
        _u_beam(m, (u - width * 0.5, v_face + dirn * 0.18, z1),
                (u, v_face + dirn * 0.20, apex), 0.28, trim, depth=0.26)
        _u_beam(m, (u + width * 0.5, v_face + dirn * 0.18, z1),
                (u, v_face + dirn * 0.20, apex), 0.28, trim, depth=0.26)


def _window_u(m, u_face, v, width, z0, z1, mats, lod, *, dirn=1):
    """Opening in a wall whose face normal is +/- U."""
    glass, trim = mats["glass"], mats["trim"]
    add_uv_block(m, u_face + dirn * 0.02, v, z0, 0.16, width, z1 - z0, glass)
    add_uv_block(m, u_face + dirn * 0.06, v - width * 0.5 - 0.16, z0,
                 0.26, 0.30, z1 - z0 + 0.24, trim)
    add_uv_block(m, u_face + dirn * 0.06, v + width * 0.5 + 0.16, z0,
                 0.26, 0.30, z1 - z0 + 0.24, trim)
    add_uv_block(m, u_face + dirn * 0.06, v, z1 + 0.12, 0.26, width + 0.62, 0.26, trim)
    add_uv_block(m, u_face + dirn * 0.15, v, z0 - 0.12, 0.42, width + 0.52, 0.18, trim)
    if lod == 0:
        apex = z1 + width * 0.55
        _u_beam(m, (u_face + dirn * 0.18, v - width * 0.5, z1),
                (u_face + dirn * 0.20, v, apex), 0.28, trim, depth=0.26)
        _u_beam(m, (u_face + dirn * 0.18, v + width * 0.5, z1),
                (u_face + dirn * 0.20, v, apex), 0.28, trim, depth=0.26)


def _merlons_u(m, u0, u1, v, z, mat, lod, *, count, h=0.95, depth=0.78):
    for i in range(count):
        u = u0 + (u1 - u0) * (i + 0.5) / count
        add_uv_block(m, u, v, z, (u1 - u0) / count * 0.56, depth, h, mat)


def _merlons_v(m, v0, v1, u, z, mat, lod, *, count, h=0.95, depth=0.78):
    for i in range(count):
        v = v0 + (v1 - v0) * (i + 0.5) / count
        add_uv_block(m, u, v, z, depth, (v1 - v0) / count * 0.56, h, mat)


def _buttress_v(m, u, v_face, z0, z_top, mats, lod, *, dirn=1, width=1.15, pinnacle=True):
    """Stepped Norman/early-Gothic buttress on a V-facing wall."""
    stone, trim, dark = mats["stone"], mats["trim"], mats["stone_dark"]
    add_uv_block(m, u, v_face + dirn * 0.55, z0, width, 1.35, z_top - z0, stone)
    if lod == 0:
        add_uv_block(m, u, v_face + dirn * 0.90, z0, width * 0.72, 0.85,
                     (z_top - z0) * 0.78, stone_mid(mats))
    add_uv_block(m, u, v_face + dirn * 1.02, z_top - 3.0, width * 0.52, 0.62, 1.15,
                 trim, top=(width * 0.32, 0.40))
    if lod == 0 and pinnacle and z_top > 12.0:
        add_pinnacle(m, u, v_face + dirn * 0.85, z_top + 0.15, 0.75, 2.7, trim, lod)


def stone_mid(mats):
    return mats.get("stone_mid", mats["stone"])


def _buttress_u(m, u_face, v, z0, z_top, mats, lod, *, dirn=1, width=1.15, pinnacle=True):
    stone, trim = mats["stone"], mats["trim"]
    add_uv_block(m, u_face + dirn * 0.55, v, z0, 1.35, width, z_top - z0, stone)
    if lod == 0:
        add_uv_block(m, u_face + dirn * 0.90, v, z0, 0.85, width * 0.72,
                     (z_top - z0) * 0.78, stone_mid(mats))
    add_uv_block(m, u_face + dirn * 1.02, v, z_top - 3.0, 0.62, width * 0.52, 1.15,
                 trim, top=(0.40, width * 0.32))
    if lod == 0 and pinnacle and z_top > 12.0:
        add_pinnacle(m, u_face + dirn * 0.85, v, z_top + 0.15, 0.75, 2.7, trim, lod)


def _arcade_u(m, u0, u1, v, z0, z1, mats, lod, *, bays, dirn=1):
    """Blind/cloister arcade along a V-facing wall (round Norman arches)."""
    trim, dark = mats["trim"], mats["stone_dark"]
    if lod == 2:
        return
    for b in range(bays):
        u = u0 + (u1 - u0) * (b + 0.5) / bays
        span = (u1 - u0) / bays
        half = span * 0.36
        add_uv_block(m, u, v + dirn * 0.10, z0, span * 0.70, 0.28, z1 - z0, dark)
        add_uv_block(m, u - half, v + dirn * 0.22, z0, 0.30, 0.34, z1 - z0, trim)
        add_uv_block(m, u + half, v + dirn * 0.22, z0, 0.30, 0.34, z1 - z0, trim)
        _u_beam(m, (u - half, v + dirn * 0.26, z1),
                (u, v + dirn * 0.28, z1 + span * 0.30), 0.30, trim, depth=0.26)
        _u_beam(m, (u + half, v + dirn * 0.26, z1),
                (u, v + dirn * 0.28, z1 + span * 0.30), 0.30, trim, depth=0.26)


def _arcade_v(m, v0, v1, u, z0, z1, mats, lod, *, bays, dirn=1):
    trim, dark = mats["trim"], mats["stone_dark"]
    if lod == 2:
        return
    for b in range(bays):
        v = v0 + (v1 - v0) * (b + 0.5) / bays
        span = (v1 - v0) / bays
        half = span * 0.36
        add_uv_block(m, u + dirn * 0.10, v, z0, 0.28, span * 0.70, z1 - z0, dark)
        add_uv_block(m, u + dirn * 0.22, v - half, z0, 0.34, 0.30, z1 - z0, trim)
        add_uv_block(m, u + dirn * 0.22, v + half, z0, 0.34, 0.30, z1 - z0, trim)
        _u_beam(m, (u + dirn * 0.26, v - half, z1),
                (u + dirn * 0.28, v, z1 + span * 0.30), 0.30, trim, depth=0.26)
        _u_beam(m, (u + dirn * 0.26, v + half, z1),
                (u + dirn * 0.28, v, z1 + span * 0.30), 0.30, trim, depth=0.26)


def _string_courses(m, u, v, du, dv, zs, mat):
    for z in zs:
        add_uv_block(m, u, v, z, du + 0.30, dv + 0.30, 0.28, mat)


def _roof_seams(m, u0, u1, v0, v1, z, mat, lod, *, along="u", count=10):
    if lod > 0:
        return
    if along == "u":
        for i in range(count):
            u = u0 + (u1 - u0) * (i + 0.5) / count
            add_uv_block(m, u, 0.5 * (v0 + v1), z, 0.10, abs(v1 - v0) - 0.2, 0.10, mat)
    else:
        for i in range(count):
            v = v0 + (v1 - v0) * (i + 0.5) / count
            add_uv_block(m, 0.5 * (u0 + u1), v, z, abs(u1 - u0) - 0.2, 0.10, 0.10, mat)


def build_central_tower(m, mats, lod):
    """Iconic 66 m two-stage Perpendicular-over-Norman square central crossing tower."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]
    stone_warm = mats["stone_warm"]

    # OSM way/267031742: U in [-0.2, +13.3], V in [+22.0, +35.5] -> 13.5 x 13.5 m
    tu, tv = 6.55, 28.75
    w_lo = 13.6
    w_hi = 11.4

    # Lower lantern stage (z = 26.0 .. 48.0 m)
    add_uv_block(m, tu, tv, 24.0, w_lo, w_lo, 24.0, stone)
    # Prominent mid-tower gallery balustrade & setback cornice at z = 47.5 .. 49.5 m!
    add_uv_block(m, tu, tv, 47.4, w_lo + 1.0, w_lo + 1.0, 1.4, trim)
    # Recessed upper belfry stage (z = 48.8 .. 63.5 m, classic Durham stepped silhouette!)
    add_uv_block(m, tu, tv, 48.8, w_hi, w_hi, 14.7, stone)
    add_uv_block(m, tu, tv, 63.2, w_hi + 0.8, w_hi + 0.8, 1.1, trim)
    # Crenellated battlement parapet (z = 64.2 .. 65.8 m)
    for sx in (-1, 1):
        _merlons_u(m, tu - w_hi * 0.5, tu + w_hi * 0.5, tv + sx * (w_hi * 0.46),
                   64.2, stone, lod, count=7 if lod == 0 else 4, depth=0.9)
        _merlons_v(m, tv - w_hi * 0.5, tv + w_hi * 0.5, tu + sx * (w_hi * 0.46),
                   64.2, stone, lod, count=7 if lod == 0 else 4, depth=0.9)
    # low continuous parapet base under the merlons (does not share their planes)
    for sx in (-1, 1):
        add_uv_block(m, tu, tv + sx * (w_hi * 0.46), 63.9, w_hi, 0.9, 0.3, stone)
        add_uv_block(m, tu + sx * (w_hi * 0.46), tv, 63.9, 0.9, w_hi, 0.3, stone)

    # Corner octagonal clasping buttresses & 4 corner pinnacles reaching 66.2 m
    for su in (-1, 1):
        for sv in (-1, 1):
            add_uv_block(m, tu + su * 6.5, tv + sv * 6.5, 24.0, 2.3, 2.3, 25.0, dark_st)
            add_uv_block(m, tu + su * 6.5, tv + sv * 6.5, 40.0, 2.7, 2.7, 0.8,
                         stone_warm)
            add_pinnacle(m, tu + su * 6.5, tv + sv * 6.5, 49.0, 1.4, 3.8, trim, lod)
            add_uv_block(m, tu + su * 5.6, tv + sv * 5.6, 48.8, 1.9, 1.9, 15.6, dark_st)
            add_uv_block(m, tu + su * 5.6, tv + sv * 5.6, 57.4, 2.2, 2.2, 0.7,
                         stone_warm)
            add_pinnacle(m, tu + su * 5.6, tv + sv * 5.6, 64.4, 1.25, 2.4, trim, lod)

    # String courses and blind arcade band beneath the parapet
    _string_courses(m, tu, tv, w_hi, w_hi, (50.8, 56.6, 61.6), stone_warm)
    if lod == 0:
        for du, dv, dirn in ((-1, 0, None), (1, 0, None), (0, -1, None), (0, 1, None)):
            if du:
                _arcade_v(m, tv - w_hi * 0.44, tv + w_hi * 0.44, tu + du * (w_hi * 0.5 + 0.05),
                          60.6, 62.0, mats, lod, bays=3, dirn=du)
            else:
                _arcade_u(m, tu - w_hi * 0.44, tu + w_hi * 0.44, tv + dv * (w_hi * 0.5 + 0.05),
                          60.6, 62.0, mats, lod, bays=3, dirn=dv)

    # Twin tall Gothic lantern & belfry windows on all 4 faces
    if lod < 2:
        for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            is_u = du != 0
            for off in (-2.5, 2.5):
                # Lower tall lantern lancets (z = 32..45 m)
                if is_u:
                    _window_u(m, tu + du * 6.82, tv + off, 2.05, 32.0, 44.4,
                              mats, lod, dirn=du)
                else:
                    _window_v(m, tu + off, tv + dv * 6.82, 2.05, 32.0, 44.4,
                              mats, lod, dirn=dv)
                # Upper belfry windows (z = 51..61.5 m)
                off2 = off * 0.85
                if is_u:
                    _window_u(m, tu + du * 5.74, tv + off2, 1.85, 51.0, 60.6,
                              mats, lod, dirn=du)
                    if lod == 0:
                        for k in range(4):
                            add_uv_block(m, tu + du * 5.66, tv + off2, 51.6 + k * 2.3,
                                         0.16, 1.55, 0.16, trim)
                else:
                    _window_v(m, tu + off2, tv + dv * 5.74, 1.85, 51.0, 60.6,
                              mats, lod, dirn=dv)
                    if lod == 0:
                        for k in range(4):
                            add_uv_block(m, tu + off2, tv + dv * 5.66, 51.6 + k * 2.3,
                                         1.55, 0.16, 0.16, trim)
    # Clock-stage corner pilasters
    if lod == 0:
        for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            if du:
                add_uv_block(m, tu + du * 6.75, tv, 25.0, 0.34, 3.6, 22.0, stone_warm)
            else:
                add_uv_block(m, tu, tv + dv * 6.75, 25.0, 3.6, 0.34, 22.0, stone_warm)


def build_west_towers(m, mats, lod):
    """Twin 44 m Norman western towers with open-work battlements & 4 corner turrets each."""
    stone = mats["stone"]
    stone_warm = mats["stone_warm"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]

    # OSM ways 266767973/975: U in [-63.4, -49.6], V in [11.3, 24.5] (S) & [31.9, 45.2] (N)
    tu = -56.5
    for tv in (17.9, 38.55):
        w = 13.4
        add_uv_block(m, tu, tv, BASE, w + 0.6, w + 0.6, -BASE + 2.0, dark_st)
        # Multi-stage Norman blind-arcaded shaft (z = 2.0 .. 40.5 m)
        add_uv_block(m, tu, tv, 2.0, w, w, 38.5, stone)
        # Prominent Norman horizontal stringcourses
        for zb in (14.0, 23.0, 31.5, 40.0):
            add_uv_block(m, tu, tv, zb, w + 0.6, w + 0.6, 0.55, trim)
        # Corner clasping buttresses running the full height
        if lod < 2:
            for su in (-1, 1):
                for sv in (-1, 1):
                    add_uv_block(m, tu + su * (w * 0.5 - 0.35), tv + sv * (w * 0.5 - 0.35),
                                 2.0, 0.85, 0.85, 39.0, stone_warm)
                    add_uv_block(m, tu + su * (w * 0.5 - 0.35), tv + sv * (w * 0.5 - 0.35),
                                 41.0, 1.05, 1.05, 0.7, trim)
        # Two-stage arcaded belfry openings on every face
        if lod < 2:
            for du, dv, dirn in ((-1, 0, -1), (1, 0, 1), (0, -1, -1), (0, 1, 1)):
                if du:
                    for off in ((-2.6, 0.0, 2.6) if lod == 0 else (0.0,)):
                        _window_u(m, tu + du * (w * 0.5 + 0.02), tv + off, 1.75,
                                  24.5, 30.3, mats, lod, dirn=du)
                        _window_u(m, tu + du * (w * 0.5 + 0.02), tv + off, 1.65,
                                  33.0, 38.6, mats, lod, dirn=du)
                    # blind arcade between the upper belfry windows
                    if lod == 0:
                        _arcade_v(m, tv - 5.5, tv + 5.5, tu + du * (w * 0.5 + 0.06),
                                  20.0, 23.0, mats, lod, bays=3, dirn=du)
                else:
                    for off in ((-2.6, 0.0, 2.6) if lod == 0 else (0.0,)):
                        _window_v(m, tu + off, tv + dv * (w * 0.5 + 0.02), 1.75,
                                  24.5, 30.3, mats, lod, dirn=dv)
                        _window_v(m, tu + off, tv + dv * (w * 0.5 + 0.02), 1.65,
                                  33.0, 38.6, mats, lod, dirn=dv)
                    if lod == 0:
                        _arcade_u(m, tu - 5.5, tu + 5.5, tv + dv * (w * 0.5 + 0.06),
                                  20.0, 23.0, mats, lod, bays=3, dirn=dv)
        # Battlemented openwork parapet (z = 40.5 .. 42.2 m) with real merlons
        for sx in (-1, 1):
            _merlons_u(m, tu - w * 0.5, tu + w * 0.5, tv + sx * (w * 0.46), 40.5,
                       trim, lod, count=6 if lod == 0 else 3, h=1.7, depth=0.75)
            _merlons_v(m, tv - w * 0.5, tv + w * 0.5, tu + sx * (w * 0.46), 40.5,
                       trim, lod, count=6 if lod == 0 else 3, h=1.7, depth=0.75)
        # Four octagonal corner turrets & spires rising to 44.5 m (very iconic in Durham photos!)
        for su in (-1, 1):
            for sv in (-1, 1):
                cu, cv = tu + su * (w * 0.47), tv + sv * (w * 0.47)
                add_uv_block(m, cu, cv, BASE, 2.2, 2.2, -BASE + 40.8, dark_st)
                add_pinnacle(m, cu, cv, 40.8, 1.75, 4.2, trim, lod)
                if lod == 0:
                    add_uv_block(m, cu, cv, 39.9, 2.45, 2.45, 0.55, trim)

    # Recessed central west front gable & Great West Window between the twin towers
    add_uv_block(m, tu, VC, BASE, 13.0, 10.0, -BASE + 24.0, stone)
    add_uv_block(m, tu - 5.8, VC, 24.0, 1.4, 10.0, 6.2, trim, top=(1.4, 1.0))
    if lod < 2:
        # Great West Window: stepped triple lancet with stone mullions
        _window_u(m, -63.0, VC, 5.8, 12.0, 21.0, mats, lod, dirn=-1)
        for off in (-1.65, 0.0, 1.65):
            _window_u(m, -63.0, VC + off, 1.15, 14.0, 20.0, mats, lod, dirn=-1)
        # west portal with receding archivolts
        _window_u(m, -63.0, VC, 3.4, 2.0, 7.0, mats, lod, dirn=-1)
        for k, wv in enumerate((3.9, 4.5)):
            add_uv_block(m, -63.5 - 0.0, VC, 1.8, 0.34, wv, 0.55, trim)


def build_cathedral_body(m, mats, lod):
    """Norman Nave, Transepts, Choir, Galilee Chapel, and Chapel of the Nine Altars."""
    stone = mats["stone"]
    stone_warm = mats["stone_warm"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    lead = mats["lead"]
    glass = mats["glass"]

    # 1. Nave (U in [-50.0, 0.0]) & Choir (U in [+13.0, +56.0]) clerestory + lower aisles
    for ua, ub in ((-50.0, 0.0), (13.0, 56.0)):
        ul = ub - ua
        uc = 0.5 * (ua + ub)
        # Full-width lower aisles (V in [14.5, 42.5] = 28.0 m total width)
        add_uv_block(m, uc, VC, BASE, ul, 28.0, -BASE + 13.8, stone)
        # Lean-to lead aisle roofs (z = 13.8 .. 17.5 m)
        for sy in (-1, 1):
            add_uv_block(m, uc, VC + sy * 10.5, 13.8, ul, 7.2, 3.6, lead, top=(ul, 1.2))
        # Tall Norman clerestory & steep pitched lead roof (z = 13.8 .. 24.5 .. 30.2 m)
        add_uv_block(m, uc, VC, 13.8, ul, 13.6, 10.7, stone)
        add_uv_block(m, uc, VC, 24.5, ul, 14.0, 5.7, lead, top=(ul - 1.5, 0.6))
        # Clerestory string course and enriched parapet bands
        for sy in (-1, 1):
            add_uv_block(m, uc, VC + sy * 6.95, 17.6, ul, 0.30, 0.30, trim)
            add_uv_block(m, uc, VC + sy * 14.2, 13.9, ul, 0.30, 0.30, trim)
        # Bay buttresses & aisle/clerestory windows
        if lod < 2:
            n_bays = 7 if ua < 0 else 5
            if lod == 1:
                n_bays = max(3, n_bays // 2)
            for k in range(n_bays):
                bu = ua + (k + 0.5) * (ul / n_bays)
                for sy in (-1, 1):
                    _window_v(m, bu, VC + sy * 14.12, 2.0, 3.4, 9.8, mats, lod, dirn=sy)
                    _window_v(m, bu, VC + sy * 6.98, 1.75, 19.0, 23.5, mats, lod, dirn=sy)
                if k > 0:
                    pu = ua + k * (ul / n_bays)
                    for sy in (-1, 1):
                        _buttress_v(m, pu, VC + sy * 14.0, 2.0, 13.7, mats, lod,
                                    dirn=sy, width=1.25, pinnacle=(k % 2 == 0))
                # aisle parapet merlons between buttresses
                if lod == 0 and k < n_bays - 1:
                    mu = ua + (k + 1) * (ul / n_bays)
                    for sy in (-1, 1):
                        _merlons_u(m, mu - ul / n_bays * 0.36, mu + ul / n_bays * 0.36,
                                   VC + sy * 14.35, 13.85, stone_warm, lod,
                                   count=2, h=0.65, depth=0.55)

    # 2. Main North & South Transepts (U in [-1.3, +14.1], V in [+1.3, +56.5])
    add_uv_block(m, 6.4, 28.9, BASE, 15.2, 55.2, -BASE + 24.5, stone)
    # East aisle of both transepts (U in [+14.0, +21.3])
    add_uv_block(m, 17.6, 8.2, BASE, 7.4, 13.6, -BASE + 14.8, stone)
    add_uv_block(m, 17.6, 49.4, BASE, 7.4, 14.2, -BASE + 14.8, stone)
    # Pitched lead transept roof (ridge along V!)
    add_uv_block(m, 6.4, 28.9, 24.5, 15.6, 54.8, 5.7, lead, top=(0.6, 52.0))
    # North & South transept gables + tall Norman corner turrets (OSM h=34..37 m)
    for sv, gv in ((-1, 1.6), (1, 56.2)):
        add_uv_block(m, 6.4, gv, 24.5, 15.2, 1.4, 5.8, trim, top=(1.6, 1.4))
        for su in (-1, 1):
            add_uv_block(m, 6.4 + su * 7.2, gv, BASE, 2.6, 2.6, -BASE + 31.5, dark_st)
            add_uv_block(m, 6.4 + su * 7.2, gv, 30.5, 3.0, 3.0, 0.7, stone_warm)
            add_pinnacle(m, 6.4 + su * 7.2, gv, 31.5, 1.8, 4.8, trim, lod)
        if lod < 2:
            # great transept lancet and flanking lights
            _window_v(m, 6.4, gv - sv * 0.32, 6.2, 9.5, 22.0, mats, lod, dirn=sv)
            for off in (-4.6, 4.6):
                _window_v(m, 6.4 + off, gv - sv * 0.32, 1.9, 13.0, 20.0, mats, lod,
                          dirn=sv)
            # wall-head arcade and gable finial
            _arcade_u(m, 0.0, 12.8, gv - sv * 0.30, 22.8, 23.9, mats, lod,
                      bays=3, dirn=sv)
            add_uv_block(m, 6.4, gv, 30.3, 0.7, 0.7, 1.95, trim)

    # 3. Galilee Chapel (1175, perched dramatically on the west cliff edge U in [-79.1, -63.2])
    add_uv_block(m, -71.1, VC, BASE, 16.0, 24.5, -BASE + 11.2, stone)
    add_uv_block(m, -71.1, VC, 11.2, 15.6, 24.0, 2.6, lead, top=(13.5, 20.0))
    # Heavy battered buttresses clinging to the River Wear cliff under Galilee Chapel!
    for bv in (18.5, 23.5, 28.5, 33.5, 38.5):
        add_uv_block(m, -79.4, bv, BASE, 1.8, 1.6, -BASE + 11.6, dark_st)
        if lod == 0:
            add_uv_block(m, -79.5, bv, 9.6, 2.1, 1.9, 0.5, trim)
    if lod < 2:
        # west front arcade of five bays and three lancets
        _arcade_v(m, VC - 9.5, VC + 9.5, -79.15, 2.0, 7.2, mats, lod, bays=5, dirn=-1)
        for off in (-6.0, 0.0, 6.0):
            _window_v(m, -79.18, VC + off, 1.6, 7.6, 10.6, mats, lod, dirn=-1)
    # North Galilee Porch (U in [-44.6, -34.3], V in [+42.4, +45.4])
    add_uv_block(m, -39.5, 43.8, BASE, 10.2, 3.6, -BASE + 11.5, dark_st)
    if lod < 2:
        _window_u(m, -44.6, 43.8, 2.6, 2.5, 8.6, mats, lod, dirn=-1)

    # 4. Chapel of the Nine Altars (eastern transept, U in [+55.5, +70.0], V in [+7.0, +49.5])
    add_uv_block(m, 62.7, 28.5, BASE, 14.6, 42.5, -BASE + 24.2, stone)
    add_uv_block(m, 62.7, 28.5, 24.2, 14.8, 41.8, 5.4, lead, top=(0.8, 39.5))
    # Corner pinnacles, bay buttresses & circular East Rose Window on Chapel of the Nine Altars
    for sv in (-1, 1):
        add_pinnacle(m, 69.6, 28.5 + sv * 20.6, 24.5, 2.2, 6.5, trim, lod)
    for bv in (9.5, 16.0, 23.0, 34.0, 41.0, 47.5):
        _buttress_u(m, 70.2, bv, 2.0, 24.2, mats, lod, dirn=1, width=1.35)
        if lod < 2:
            add_pinnacle(m, 70.6, bv, 24.5, 1.2, 3.2, trim, lod)
    # gabled bay divisions between the buttresses
    if lod == 0:
        for bv in (12.7, 19.5, 28.5, 37.5, 44.2):
            add_uv_block(m, 70.0, bv, 24.2, 0.9, 0.55, 2.3, trim,
                         top=(0.6, 0.3))
    if lod < 2:
        # Three tall eastern lancet windows below the circular East Rose Window
        for lv in (24.5, 28.5, 32.5):
            _window_u(m, 70.0, lv, 2.2, 5.0, 16.2, mats, lod, dirn=1)
        # Circular 12-sided East Rose Window (radius 3.4 m centred at z=20.8 m)
        rn = (16, 10)[lod]
        r_pts_b, r_pts_f = [], []
        for k in range(rn):
            a = math.tau * k / rn
            pv = VC + 3.4 * math.cos(a)
            pz = 20.6 + 3.4 * math.sin(a)
            r_pts_b.append((*uv_to_xy(69.9, pv), pz))
            r_pts_f.append((*uv_to_xy(70.35, pv), pz))
        m.prism(r_pts_b, r_pts_f, glass)
        if lod == 0:
            for k in range(rn):
                a0 = math.tau * k / rn
                a1 = math.tau * (k + 1) / rn
                for rad in (2.45, 3.55):
                    p0 = (*uv_to_xy(70.33, VC + rad * math.cos(a0)),
                          20.6 + rad * math.sin(a0))
                    p1 = (*uv_to_xy(70.33, VC + rad * math.cos(a1)),
                          20.6 + rad * math.sin(a1))
                    m.beam(p0, p1, 0.13, trim, depth=0.12, sides=4)
                p0 = (*uv_to_xy(70.33, VC + 1.1 * math.cos(a0)),
                      20.6 + 1.1 * math.sin(a0))
                p1 = (*uv_to_xy(70.33, VC + 3.3 * math.cos(a0)),
                      20.6 + 3.3 * math.sin(a0))
                m.beam(p0, p1, 0.10, trim, depth=0.10, sides=4)
        # central eastern door below the rose
        _window_u(m, 70.0, VC, 2.6, 1.6, 7.8, mats, lod, dirn=1)


def build_cloister_and_monastic_ranges(m, mats, lod):
    """Four-sided Monastic Cloister Garth, Dormitory, Refectory, Kitchen & Chapter House."""
    stone = mats["stone"]
    stone_warm = mats["stone_warm"]
    dark_st = mats["stone_dark"]
    slate = mats["slate"]
    trim = mats["trim"]

    # Cloister Garth inner open court: U in [-38.0, -5.7], V in [-23.8, +9.0]
    # North, South, East, West covered cloister alleys (h=7.2 m)
    add_uv_block(m, -21.8, 11.8, BASE, 42.0, 5.8, -BASE + 6.5, stone)
    add_uv_block(m, -21.8, 11.8, 6.5, 42.0, 5.8, 1.8, slate, top=(41.5, 0.8))
    add_uv_block(m, -21.8, -26.6, BASE, 43.8, 5.8, -BASE + 6.8, stone)
    add_uv_block(m, -21.8, -26.6, 6.8, 43.8, 5.8, 1.8, slate, top=(43.0, 0.8))
    add_uv_block(m, -2.8, -7.5, BASE, 5.8, 38.0, -BASE + 6.8, stone)
    add_uv_block(m, -2.8, -7.5, 6.8, 5.8, 38.0, 1.8, slate, top=(0.8, 37.5))
    if lod < 2:
        # Cloister arcade: open pointed arches into the garth on all three walks
        _arcade_u(m, -40.0, -4.0, 9.05, 0.7, 3.4, mats, lod, bays=9 if lod == 0 else 5, dirn=1)
        _arcade_u(m, -40.0, -4.0, -23.85, 0.7, 3.4, mats, lod, bays=9 if lod == 0 else 5, dirn=-1)
        _arcade_v(m, -23.7, 8.9, -5.85, 0.7, 3.4, mats, lod, bays=7 if lod == 0 else 4, dirn=1)
        _arcade_v(m, -23.7, 8.9, -37.85, 0.7, 3.4, mats, lod, bays=7 if lod == 0 else 4, dirn=-1)
        # upper dormitory windows and cloister string course
        for k in range(9 if lod == 0 else 4):
            u = -39.0 + 34.0 * (k + 0.5) / (9 if lod == 0 else 4)
            _window_u(m, -38.0, u, 1.35, 8.4, 12.2, mats, lod, dirn=-1)
        add_uv_block(m, -21.8, 11.85, 7.4, 42.0, 0.25, 0.25, trim)
        add_uv_block(m, -21.8, -26.65, 7.4, 43.8, 0.25, 0.25, trim)

    # Monks' Dormitory / Library (long tall West Cloister range overlooking Wear bluff!)
    # U in [-53.5, -38.0], V in [-40.5, +14.5]
    add_uv_block(m, -45.8, -13.0, BASE, 15.5, 55.0, -BASE + 13.5, stone)
    add_uv_block(m, -45.8, -13.0, 13.5, 15.8, 54.6, 4.8, slate, top=(0.6, 52.0))
    if lod < 2:
        for k in range(8 if lod == 0 else 4):
            v = -36.0 + 47.0 * (k + 0.5) / (8 if lod == 0 else 4)
            _window_u(m, -53.45, v, 1.5, 4.0, 8.6, mats, lod, dirn=-1)
            if lod == 0:
                _window_u(m, -38.1, v, 1.3, 8.4, 12.2, mats, lod, dirn=1)
        # chimney stacks on the dormitory roof
        for v in (-31.0, -6.0):
            add_uv_block(m, -48.0, v, 12.0, 1.0, 1.0, 9.3, stone_warm)
            add_uv_block(m, -48.0, v, 21.1, 1.3, 1.3, 0.35, trim)

    # Refectory / Old Library (South range: U in [-43.8, +0.1], V in [-40.9, -29.3])
    add_uv_block(m, -21.8, -35.1, BASE, 43.8, 11.6, -BASE + 11.2, stone)
    add_uv_block(m, -21.8, -35.1, 11.2, 44.0, 11.8, 4.0, slate, top=(41.0, 0.6))
    if lod < 2:
        for k in range(9 if lod == 0 else 4):
            u = -41.5 + 40.0 * (k + 0.5) / (9 if lod == 0 else 4)
            _window_v(m, u, -40.95, 1.5, 2.8, 7.4, mats, lod, dirn=-1)
            if lod == 0:
                add_uv_block(m, u, -40.98, 8.0, 1.1, 0.26, 1.1, mats["glass"])
        for u in (-38.0, -27.0, -8.0):
            add_uv_block(m, u, -35.0, 11.2, 0.9, 0.9, 6.1, stone_warm)
            add_uv_block(m, u, -35.0, 17.1, 1.2, 1.2, 0.30, trim)

    # Octagonal Prior's Kitchen (SW projection: U in [-45, -32], V in [-60, -47])
    add_uv_block(m, -38.5, -44.0, BASE, 11.2, 7.5, -BASE + 7.0, dark_st)
    add_uv_section(m, -38.8, -54.0, [(BASE, 6.8), (11.2, 6.6)], stone, 8, math.pi / 8.0)
    add_uv_section(m, -38.8, -54.0, [(11.2, 6.8), (16.5, 1.2), (18.0, 0.25)], slate, 8, math.pi / 8.0)
    if lod < 2:
        for off in (-2.0, 0.0, 2.0):
            _window_v(m, -38.8 + off, -60.3, 1.0, 3.0, 8.8, mats, lod, dirn=-1)

    # Deanery / South-East monastic ranges (U in [0, +34], V in [-46, -29])
    add_uv_block(m, 4.5, -33.0, BASE, 9.2, 28.0, -BASE + 10.8, stone)
    add_uv_block(m, 4.5, -33.0, 10.8, 9.4, 27.6, 3.4, slate, top=(0.6, 25.0))
    add_uv_block(m, 17.4, -37.2, BASE, 17.0, 16.2, -BASE + 10.8, dark_st)
    add_uv_block(m, 17.4, -37.2, 10.8, 17.2, 16.0, 3.6, slate, top=(14.0, 0.6))
    add_uv_block(m, 30.0, -36.2, BASE, 9.0, 14.4, -BASE + 12.2, stone)
    add_uv_block(m, 30.0, -36.2, 12.2, 9.2, 14.0, 3.4, slate, top=(0.6, 12.0))
    if lod < 2:
        for u in (1.5, 4.5, 7.5):
            _window_u(m, 0.0, -33.0 + (u - 4.5), 1.2, 3.0, 7.2, mats, lod, dirn=-1)
        for v in (-40.0, -37.2, -34.4):
            _window_v(m, 17.4, v, 1.2, 3.2, 8.2, mats, lod, dirn=-1)
        _window_v(m, 30.0, -40.0, 1.5, 3.0, 8.8, mats, lod, dirn=-1)
        _window_v(m, 30.0, -32.4, 1.5, 3.0, 8.8, mats, lod, dirn=-1)
        for u in (4.5, 17.4, 30.0):
            add_uv_block(m, u, -36.2, 10.8, 0.8, 0.8, 6.0, stone_warm)

    # The Chapter House (apsidal Norman hall projecting east: U in [-0.4, +19.4], V in [-19.0, -4.7])
    add_uv_block(m, 7.5, -11.8, BASE, 15.8, 14.2, -BASE + 12.2, stone)
    add_uv_block(m, 7.5, -11.8, 12.2, 15.8, 14.4, 4.2, slate, top=(13.0, 0.6))
    add_uv_section(m, 15.2, -11.8, [(BASE, 7.0), (12.2, 6.8)], stone, (10, 8, 6)[lod])
    add_uv_section(m, 15.2, -11.8, [(12.2, 7.0), (16.4, 0.4)], slate, (10, 8, 6)[lod])
    if lod < 2:
        for u in (3.0, 7.5, 12.0):
            _window_v(m, u, -19.0, 1.5, 3.0, 9.6, mats, lod, dirn=-1)
    # Parlour / Slype linking Chapter House to South Transept
    add_uv_block(m, 7.3, -1.8, BASE, 15.4, 6.4, -BASE + 10.5, dark_st)
    if lod == 0:
        for off in (-2.2, 0.0, 2.2):
            _window_u(m, 15.0, -1.8 + off, 1.2, 3.0, 7.4, mats, lod, dirn=1)


def build(m, lod):
    mats = make_materials()
    build_cathedral_body(m, mats, lod)
    build_central_tower(m, mats, lod)
    build_west_towers(m, mats, lod)
    build_cloister_and_monastic_ranges(m, mats, lod)


if __name__ == "__main__":
    export("durham-cathedral", SIZE, build, grade=uv_to_xy(6.55, 28.75))
