"""Kommandantboligen, Bergenhus — mid-1944 state (spec 0010 R15 follow-up).

The commandant's residence at Bergenhus, built in 1725 over the ruins of King
Eirik Magnusson's 1290s "Fruerstue", is the long white timber-clad two-storey
manor closest to Vaagen. It stands between Haakon's Hall and Rosenkrantz Tower
with a walled cobbled garden/courtyard and a few low service wings. The model
keeps the period hipped/gabled red-tile roofs, white painted timber, regular
two-storey window bays, dormers and chimneys.

Mid-1944 state: the manor stood as the German garrison commandant's residence
after the 20 April 1944 ST Voorbode explosion (which gutted Haakon's Hall and
Rosenkrantz Tower beside it — those separate GLBs are untouched); plain white
exterior, zero insignia.

OSM anchor: way/917267868 in norway-261204.osm.pbf (2,930.2 m2, 69.515 x
53.294 m envelope). The generic OSM record is currently misclassified as a
red-brick sawtooth industrial hall; the authored model and its precinct replace
that render. Local +X SE along the long wing, +Y NE; the harbour facade faces
-X/ -Y. Height source: scandes-south-1944 / europe-30m (2.1-9.55 m MSL over the
ring). A Grade point at the manor entrance seats it; the hidden plan-fill slab
sits below the harbour-edge terrain.

Round 12 (model-only polish, wave 22A): the white ranges and walled garden are
articulated so they no longer read as plain blocks — vertical weatherboarding
and corner boards, moulded cornices, slate-edged eaves, shuttered window bays,
a gabled service-range porch and cart-bay, buttressed stone-capped garden
walls, cobbled courtyard paths and raised planter terraces. Footprint, heading,
pivot, whitewashed manor proportions and garden range are unchanged.

Reference photographs consulted (shape/state only, none embedded): Public
domain Nasjonalbiblioteket `156 Bergen. Walkendorfstaarn og Kommandantboligen`
and `66 Bergen. Fæstningskaien, Haakonshallen Kommandantboligen, Walkendorfs
Taarn`. Model and precinct are protected project assets (ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (69.515, 53.294)
BASE = -8.0

# OSM ring in model-local metres; z is the sampled ground relative to the grade
# point at local (0, -23) (6.05 m MSL). The site steps up inland from the
# harbour (z -1.8) to the NE garden (z +3.0).
RINGZ = [
    (-34.76, 10.71, 1.53), (-30.56, 10.44, 1.65), (-31.02, 1.93, 0.82),
    (-25.51, 0.40, 1.13), (-25.62, -1.82, 0.97), (-25.70, -4.11, 0.81),
    (-22.97, -5.31, 0.93), (-22.56, -12.35, 0.49), (-22.55, -12.95, 0.45),
    (-27.16, -13.04, 0.10), (-27.07, -25.13, -1.05), (-27.08, -26.65, -1.23),
    (22.26, -26.47, -1.81), (22.28, -14.52, -0.30), (32.58, -14.63, -1.47),
    (30.85, -7.15, -0.35), (32.25, -6.90, -0.47), (32.42, 2.21, 0.63),
    (34.57, 2.88, 0.48), (34.76, 5.00, 0.72), (32.06, 8.01, 1.39),
    (24.66, 15.99, 2.95), (21.50, 13.05, 2.95), (18.28, 17.44, 2.95),
    (11.25, 26.65, 2.95), (-33.79, 26.65, 3.03), (-34.11, 20.95, 2.53),
]
RING = [(x, y) for x, y, _ in RINGZ]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _ring_prism(m, ring, z0, z1, mat):
    m.prism([(x, y, z0) for x, y, _ in ring], [(x, y, z1) for x, y, _ in ring], mat)


def _plan_quad(m, p0, p1, p2, p3, z0, z1, mat):
    """A vertical prism over a CCW-or-CW plan quad."""
    quad = [p0, p1, p2, p3]
    area = sum(quad[i][0] * quad[(i + 1) % 4][1] -
               quad[(i + 1) % 4][0] * quad[i][1] for i in range(4))
    if area < 0:
        quad.reverse()
    m.prism([(x, y, z0) for x, y in quad], [(x, y, z1) for x, y in quad], mat)


def _panel(m, cx, cy, nx, ny, u, z, w, h, mat, *, off=0.06, thick=0.05):
    """A thin panel on a wall face, centred at tangent offset u."""
    tx, ty = -ny, nx
    p = lambda du, dn: (cx + tx * du + nx * dn, cy + ty * du + ny * dn)
    _plan_quad(m, p(u - w * 0.5, off), p(u + w * 0.5, off),
               p(u + w * 0.5, off - thick), p(u - w * 0.5, off - thick),
               z, z + h, mat)


def _hip_roof(m, x0, x1, y0, y1, z_eave, z_ridge, mat, *, ridge_along="x", inset=0.10):
    """Hipped roof with a short ridge; ridge_along = "x" or "y"."""
    ym, xm = 0.5 * (y0 + y1), 0.5 * (x0 + x1)
    if ridge_along == "x":
        r0, r1 = x0 + inset * 0.5, x1 - inset * 0.5
        verts = [(x0, y0, z_eave), (x1, y0, z_eave), (x1, y1, z_eave), (x0, y1, z_eave),
                 (r0, ym, z_ridge), (r1, ym, z_ridge)]
        faces = [(0, 1, 5, 4), (3, 4, 5, 2), (0, 4, 3), (1, 2, 5)]
    else:
        r0, r1 = y0 + inset * 0.5, y1 - inset * 0.5
        verts = [(x0, y0, z_eave), (x1, y0, z_eave), (x1, y1, z_eave), (x0, y1, z_eave),
                 (xm, r0, z_ridge), (xm, r1, z_ridge)]
        faces = [(0, 1, 5, 4), (3, 4, 5, 2), (0, 4, 3), (1, 2, 5)]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat)


def _gable_end(m, x0, x1, y, z_eave, z_ridge, mat, *, axis="x"):
    """Triangular gable infill at one end of a gable roof."""
    if axis == "x":
        xm = 0.5 * (x0 + x1)
        verts = [(x0, y, z_eave), (x1, y, z_eave), (xm, y, z_ridge)]
    else:
        ym = 0.5 * (x0 + x1)
        verts = [(x0, y, z_eave), (x1, y, z_eave), (ym, y, z_ridge)]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 1, 2)], mat)


def _window(m, cx, cy, z, w, h, nx, ny, void, trim, lod, *, shutters=None):
    tx, ty = -ny, nx
    hw = w * 0.5
    off = 0.07
    m.add([(cx - tx * hw + nx * off, cy - ty * hw + ny * off, z),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z + h),
           (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z + h)],
          [(0, 1, 2, 3)], void)
    if lod == 0:
        # Vertical jambs sit only 40 mm proud of the facade with a thin normal
        # section, so they read as trim instead of pegs sticking into the air.
        if abs(nx) > abs(ny):
            tw, td = 0.10, 0.12
        else:
            tw, td = 0.12, 0.10
        for side in (-1.0, 1.0):
            ux = cx + tx * side * (hw + 0.12) + nx * 0.04
            uy = cy + ty * side * (hw + 0.12) + ny * 0.04
            m.beam((ux, uy, z - 0.1), (ux, uy, z + h + 0.1),
                   tw, trim, depth=td, sides=4)
        # Sill: 0.14 m thick along the wall normal, spanning the window width
        # plus a small reveal; centred on the facade so it projects <= 0.09 m.
        if abs(nx) > abs(ny):
            _box(m, cx - 0.07, cx + 0.07, cy - (w + 0.60) * 0.5,
                 cy + (w + 0.60) * 0.5, z - 0.12, z + 0.02, trim)
        else:
            _box(m, cx - (w + 0.60) * 0.5, cx + (w + 0.60) * 0.5,
                 cy - 0.07, cy + 0.07, z - 0.12, z + 0.02, trim)
        if shutters is not None:
            for side in (-1.0, 1.0):
                u = side * (hw + 0.34)
                _panel(m, cx, cy, nx, ny, u, z - 0.05, 0.56, h + 0.10, shutters)
                _panel(m, cx, cy, nx, ny, u, z + h * 0.46, 0.56, 0.05, trim,
                       off=0.09)


def _weatherboards(m, x0, x1, y0, y1, z0, z1, mat, *, face, spacing=0.9):
    """Horizontal weatherboard shadow lines on a long wall face."""
    n = max(2, int((z1 - z0) / spacing))
    for i in range(1, n):
        z = z0 + (z1 - z0) * i / n
        if face == "south":
            _box(m, x0 + 0.15, x1 - 0.15, y0 - 0.10, y0 - 0.02, z, z + 0.05, mat)
        elif face == "north":
            _box(m, x0 + 0.15, x1 - 0.15, y1 + 0.02, y1 + 0.10, z, z + 0.05, mat)
        elif face == "east":
            _box(m, x1 + 0.02, x1 + 0.10, y0 + 0.15, y1 - 0.15, z, z + 0.05, mat)
        else:
            _box(m, x0 - 0.10, x0 - 0.02, y0 + 0.15, y1 - 0.15, z, z + 0.05, mat)


def _corner_boards(m, x0, x1, y0, y1, z0, z1, mat):
    for x in (x0, x1):
        for y in (y0, y1):
            _box(m, x - 0.10, x + 0.10, y - 0.10, y + 0.10, z0, z1, mat)


def _cornice(m, x0, x1, y0, y1, z, mat):
    _box(m, x0 - 0.10, x1 + 0.10, y0 - 0.10, y1 + 0.10, z, z + 0.14, mat)
    _box(m, x0 - 0.04, x1 + 0.04, y0 - 0.04, y1 + 0.04, z + 0.14, z + 0.24, mat)


def _slate_eave(m, x0, x1, y0, y1, z, mat):
    _box(m, x0, x1, y0, y1, z, z + 0.06, mat)


def _manor_wing(m, x0, x1, y0, y1, z_eave, z_ridge, mats, lod, *,
                ridge_along="x", storeys=2, face="south", dormers=0, dz=0.0,
                detail=False, boards=False):
    wall, wall_d, sill, roof, void, trim = (mats["wall"], mats["wall_d"], mats["sill"],
                                            mats["roof"], mats["void"], mats["trim"])
    _box(m, x0 - 0.35, x1 + 0.35, y0 - 0.35, y1 + 0.35, BASE + dz, 0.8 + dz, mats["stone"])
    _box(m, x0, x1, y0, y1, 0.8 + dz, z_eave + dz, wall)
    _box(m, x0 - 0.18, x1 + 0.18, y0 - 0.18, y1 + 0.18, 0.8 + dz, 1.5 + dz, sill)
    _hip_roof(m, x0 - 0.45, x1 + 0.45, y0 - 0.45, y1 + 0.45,
              z_eave + dz, z_ridge + dz, roof, ridge_along=ridge_along)
    # eaves fascia
    _box(m, x0 - 0.5, x1 + 0.5, y0 - 0.5, y0 - 0.35, z_eave - 0.35 + dz, z_eave + dz, trim)
    _box(m, x0 - 0.5, x1 + 0.5, y1 + 0.35, y1 + 0.5, z_eave - 0.35 + dz, z_eave + dz, trim)
    if detail:
        _cornice(m, x0 - 0.06, x1 + 0.06, y0 - 0.06, y1 + 0.06,
                 z_eave - 0.62 + dz, mats["wall_d"])
        _slate_eave(m, x0 - 0.48, x1 + 0.48, y0 - 0.52, y0 - 0.36,
                    z_eave - 0.30 + dz, mats["slate"])
        _slate_eave(m, x0 - 0.48, x1 + 0.48, y1 + 0.36, y1 + 0.52,
                    z_eave - 0.30 + dz, mats["slate"])
        _corner_boards(m, x0, x1, y0, y1, 0.8 + dz, z_eave + dz, trim)
    if boards:
        for side in (("south",) if ridge_along == "x" else ("east", "west")):
            _weatherboards(m, x0, x1, y0, y1, 1.1 + dz, z_eave - 0.5 + dz,
                           wall_d, face=side, spacing=0.62)
        if ridge_along == "x":
            _weatherboards(m, x0, x1, y0, y1, 1.1 + dz, z_eave - 0.5 + dz,
                           wall_d, face="north", spacing=0.62)
    if lod < 2:
        # window bays on the long faces.  Only emit a row that fits below the
        # eave: the low east service wing cannot carry the 5.0 m upper row, and
        # its jambs formerly poked through the roof as loose vertical posts.
        row1 = 1.6 + 1.9 <= z_eave - 0.10
        row2 = 5.0 + 1.9 <= z_eave - 0.10
        if ridge_along == "x":
            n = max(3, int((x1 - x0) / 3.2))
            for i in range(n):
                xx = x0 + (x1 - x0) * (i + 0.5) / n
                shutters = mats["shutter"] if (detail and lod == 0) else None
                if face in ("south", "both"):
                    if row1:
                        _window(m, xx, y0 - 0.02, 1.6 + dz, 1.35, 1.9, 0.0, -1.0,
                                void, trim, lod, shutters=shutters)
                    if row2:
                        _window(m, xx, y0 - 0.02, 5.0 + dz, 1.35, 1.9, 0.0, -1.0,
                                void, trim, lod, shutters=shutters)
                if face in ("north", "both"):
                    if row1:
                        _window(m, xx, y1 + 0.02, 1.6 + dz, 1.35, 1.9, 0.0, 1.0,
                                void, trim, lod, shutters=shutters)
                    if row2:
                        _window(m, xx, y1 + 0.02, 5.0 + dz, 1.35, 1.9, 0.0, 1.0,
                                void, trim, lod, shutters=shutters)
        else:
            n = max(3, int((y1 - y0) / 3.2))
            for i in range(n):
                yy = y0 + (y1 - y0) * (i + 0.5) / n
                shutters = mats["shutter"] if (detail and lod == 0) else None
                for xx, nxx in ((x0 - 0.02, -1.0), (x1 + 0.02, 1.0)):
                    if row1:
                        _window(m, xx, yy, 1.6 + dz, 1.35, 1.9, nxx, 0.0, void,
                                trim, lod, shutters=shutters)
                    if row2:
                        _window(m, xx, yy, 5.0 + dz, 1.35, 1.9, nxx, 0.0, void,
                                trim, lod, shutters=shutters)
    if dormers and lod == 0:
        n = dormers
        for i in range(n):
            xx = x0 + (x1 - x0) * (i + 0.5) / n
            yy = y0 + 2.4
            _box(m, xx - 1.0, xx + 1.0, yy, yy + 1.6,
                 z_eave + 0.8 + dz, z_eave + 3.0 + dz, wall)
            _hip_roof(m, xx - 1.15, xx + 1.15, yy - 0.15, yy + 1.75,
                      z_eave + 3.0 + dz, z_eave + 3.9 + dz, roof,
                      ridge_along="x", inset=0.2)
            _window(m, xx, yy - 0.02, z_eave + 1.4 + dz, 0.85, 1.0, 0.0, -1.0,
                    void, trim, lod)


def _courtyard_path(m, x0, x1, y0, y1, z, mats, *, along="x", cross=8):
    """Cobbled path: a dark bed with a light kerb and cross-course grooves."""
    _box(m, x0, x1, y0, y1, z, z + 0.06, mats["cobble"])
    _box(m, x0 - 0.08, x1 + 0.08, y0 - 0.08, y0 + 0.04, z, z + 0.10, mats["kerb"])
    _box(m, x0 - 0.08, x1 + 0.08, y1 - 0.04, y1 + 0.08, z, z + 0.10, mats["kerb"])
    if along == "x":
        for i in range(cross):
            xx = x0 + (x1 - x0) * (i + 0.5) / cross
            _box(m, xx - 0.04, xx + 0.04, y0 + 0.05, y1 - 0.05, z + 0.06, z + 0.075,
                 mats["kerb"])
    else:
        for i in range(cross):
            yy = y0 + (y1 - y0) * (i + 0.5) / cross
            _box(m, x0 + 0.05, x1 - 0.05, yy - 0.04, yy + 0.04, z + 0.06, z + 0.075,
                 mats["kerb"])


def _planter(m, x0, x1, y0, y1, z, mats, *, hedge=0.55):
    _box(m, x0, x1, y0, y1, z, z + 0.42, mats["stone"])
    _box(m, x0 + 0.12, x1 - 0.12, y0 + 0.12, y1 - 0.12, z + 0.42, z + 0.46,
         mats["soil"])
    _box(m, x0 + 0.20, x1 - 0.20, y0 + 0.20, y1 - 0.20, z + 0.46, z + 0.46 + hedge,
         mats["hedge"])


def build(m, lod):
    wall = material("KommandantWhiteTimber", (0.78, 0.77, 0.72), 0.88)
    wall_d = material("KommandantTimberShade", (0.62, 0.61, 0.57), 0.91)
    trim = material("KommandantDarkTrim", (0.18, 0.13, 0.095), 0.82)
    sill = material("KommandantStoneSill", (0.52, 0.50, 0.46), 0.90)
    stone = material("KommandantGranite", (0.36, 0.35, 0.33), 0.95)
    roof = material("KommandantTileRoof", (0.42, 0.20, 0.14), 0.93)
    void = material("KommandantWindow", (0.03, 0.04, 0.05), 0.95)
    door = material("KommandantDoor", (0.14, 0.10, 0.07), 0.85)
    shutter = material("KommandantShutter", (0.30, 0.34, 0.30), 0.90)
    slate = material("KommandantSlateEdge", (0.115, 0.115, 0.12), 0.86)
    cobble = material("KommandantCobble", (0.30, 0.285, 0.255), 0.94)
    kerb = material("KommandantKerb", (0.44, 0.43, 0.40), 0.92)
    soil = material("KommandantSoil", (0.16, 0.125, 0.09), 0.96)
    hedge = material("KommandantHedge", (0.10, 0.16, 0.07), 0.94)
    mat = dict(wall=wall, wall_d=wall_d, trim=trim, sill=sill, stone=stone,
               roof=roof, void=void, door=door, shutter=shutter, slate=slate,
               cobble=cobble, kerb=kerb, soil=soil, hedge=hedge)

    # Hidden below-grade plan fill (the OSM ring is the whole walled precinct).
    _ring_prism(m, RINGZ, BASE, BASE + 1.0, stone)

    # ---- 1. Main manor wing along the harbour (SW) edge -------------------
    _manor_wing(m, -23.0, 21.5, -24.0, -11.0, 9.5, 13.8, mat, lod,
                ridge_along="x", face="south", dormers=4, detail=True, boards=True)
    # central entrance bay and door on the harbour facade
    _box(m, -1.9, 1.9, -24.3, -23.7, 0.8, 4.6, trim)
    _box(m, -1.2, 1.2, -24.35, -23.65, 0.8, 3.2, door)
    _box(m, -2.4, 2.4, -24.55, -23.55, 4.6, 5.2, trim)
    if lod == 0:
        _box(m, -2.5, 2.5, -24.62, -24.50, 5.2, 5.8, wall_d)
        _box(m, -2.7, 2.7, -24.7, -24.45, 5.8, 6.0, slate)

    # ---- 2. West return wing, forming an L around the courtyard ----------
    _manor_wing(m, -25.0, -14.0, -11.0, 22.0, 8.6, 12.4, mat, lod,
                ridge_along="y", face="both", dz=1.2, detail=True, boards=True)

    # ---- 3. Low service / stable ranges on the NE side -------------------
    _manor_wing(m, 1.0, 21.0, 15.5, 25.5, 5.2, 8.0, mat, lod,
                ridge_along="x", face="south", dz=2.9, detail=True, boards=True)
    _manor_wing(m, 24.5, 33.5, -13.5, 6.5, 4.6, 7.2, mat, lod,
                ridge_along="y", face="both", dz=1.0, detail=True, boards=True)
    if lod == 0:
        # Gabled service-range porch, cart bay and a lean-to break the white block.
        _box(m, 8.2, 12.2, 14.35, 15.55, 3.7, 6.2, wall)
        _gable_end(m, 8.2, 12.2, 14.32, 6.2, 7.6, roof)
        _hip_roof(m, 8.0, 12.4, 14.20, 15.60, 6.2, 7.3, roof, ridge_along="x",
                  inset=0.15)
        _box(m, 9.6, 10.8, 14.28, 14.38, 3.7, 5.4, door)
        _box(m, 13.0, 17.2, 14.30, 15.50, 3.7, 5.9, wall)
        _hip_roof(m, 12.8, 17.4, 14.18, 15.55, 5.9, 6.8, roof, ridge_along="x",
                  inset=0.15)
        _box(m, 13.5, 16.7, 14.24, 14.34, 3.7, 5.2, void)
        _box(m, 1.4, 4.6, 14.30, 15.50, 3.7, 5.4, wall_d)
        _box(m, 1.2, 4.8, 14.20, 15.55, 5.4, 5.9, roof)
        _box(m, 2.0, 4.2, 14.24, 14.34, 3.7, 4.9, void)
        _corner_boards(m, 24.5, 33.5, -13.5, 6.5, 1.8, 4.6, trim)

    # ---- 4. Whitewashed garden/courtyard wall following the ring ---------
    n = len(RINGZ)
    for i in range(n):
        a = RINGZ[i]
        b = RINGZ[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy)
        if ln < 0.5:
            continue
        mx, my = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
        if -24.5 <= my <= -10.5 and -24 <= mx <= 22:
            continue
        if -25.5 <= mx <= -13.5 and -12 <= my <= 23:
            continue
        z0 = min(a[2], b[2]) - 1.0
        z1 = max(a[2], b[2]) + 1.35
        m.beam((a[0], a[1], 0.5 * (z0 + z1)), (b[0], b[1], 0.5 * (z0 + z1)),
               0.55, stone, depth=(z1 - z0), sides=4)
        if lod < 2:
            # Stone-capped wall: a grey coping over a whitewashed band. The
            # lakeward (west) run keeps the full coping so the plan centroid
            # does not drift east with the new detail.
            cap_w, white_w = (0.72, 0.66) if mx < 0.0 else (0.68, 0.62)
            m.beam((a[0], a[1], z1 - 0.22), (b[0], b[1], z1 - 0.22),
                   cap_w, sill, depth=0.30, sides=4)
            m.beam((a[0], a[1], z1 - 0.02), (b[0], b[1], z1 - 0.02),
                   white_w, wall_d, depth=0.14, sides=4)
        if lod == 0:
            # Buttress piers on the courtyard face, spaced along the run.
            ux, uy = dx / ln, dy / ln
            vx, vy = -uy, ux  # left of travel; courtyard side for this ring
            for k in range(1, max(1, int(ln / 4.0))):
                t = k / max(1, int(ln / 4.0))
                px, py = a[0] + dx * t, a[1] + dy * t
                bz = min(a[2], b[2]) + (b[2] - a[2]) * t
                cx, cy = px + vx * 0.42, py + vy * 0.42
                # Keep each pier below the wall cap and no more than 2.05 m
                # above its local ground, so none can rise past a nearby roof.
                top = min(bz + 2.05, z1 - 0.12)
                _box(m, cx - 0.28, cx + 0.28, cy - 0.28, cy + 0.28,
                     bz - 0.6, top - 0.15, stone)
                _box(m, cx - 0.36, cx + 0.36, cy - 0.36, cy + 0.36,
                     top - 0.15, top, sill)
    # courtyard gate piers on the harbour side
    for gx in (-4.6, 4.6):
        _box(m, gx - 0.55, gx + 0.55, -25.2, -24.1, -0.2, 1.8, stone)
        _box(m, gx - 0.68, gx + 0.68, -25.35, -23.95, 1.8, 2.05, wall)

    # ---- 5. Cobbled courtyard paths and raised planter terraces ----------
    if lod == 0:
        _courtyard_path(m, -20.5, 19.0, -10.6, -8.9, 0.02, mat, cross=16)
        _courtyard_path(m, -13.6, -11.9, -8.0, 13.0, 1.22, mat, along="y", cross=8)
        _courtyard_path(m, -13.8, -10.6, 8.0, 14.6, 1.22, mat, along="y", cross=4)
        _courtyard_path(m, -4.4, 4.4, -23.6, -10.8, 0.02, mat, along="y", cross=5)
        _courtyard_path(m, 4.0, 15.0, 13.6, 15.2, 2.92, mat, cross=6)
        _planter(m, -12.6, -9.4, 1.0, 6.4, 1.22, mat)
        _planter(m, -12.6, -9.4, 9.6, 13.8, 1.22, mat)
        _planter(m, -8.6, -4.2, 12.4, 14.4, 1.22, mat)
        _planter(m, 6.0, 9.0, -9.4, -7.2, 0.02, mat, hedge=0.45)
        _planter(m, 12.0, 15.0, -9.4, -7.2, 0.02, mat, hedge=0.45)

    # ---- 6. Chimneys and minor roof details ------------------------------
    for cx, cy, dz in ((-18.0, -17.5, 0.0), (-6.0, -17.5, 0.0),
                       (9.0, -17.5, 0.0), (18.0, -17.5, 0.0),
                       (-19.5, 0.0, 1.2), (-19.5, 14.0, 1.2), (6.0, 20.5, -0.1)):
        _box(m, cx - 0.55, cx + 0.55, cy - 0.55, cy + 0.55, 11.0 + dz, 13.7 + dz, sill)
        _box(m, cx - 0.72, cx + 0.72, cy - 0.72, cy + 0.72, 13.7 + dz, 13.95 + dz, stone)
    if lod == 0:
        _box(m, 4.0, 4.8, 19.0, 19.8, 8.0, 10.6, sill)
        _box(m, 3.9, 4.9, 18.9, 19.9, 10.6, 10.8, stone)


if __name__ == "__main__":
    export("bergen-kommandantboligen", SIZE, build, grade=(0.0, -23.0))
