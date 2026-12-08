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
        verts = [(y, x0, z_eave), (y, x1, z_eave), (y, ym, z_ridge)]
        verts = [(x0, y, z_eave), (x1, y, z_eave), (ym, y, z_ridge)]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 1, 2)], mat)


def _window(m, cx, cy, z, w, h, nx, ny, void, trim, lod, shutters=False):
    tx, ty = -ny, nx
    hw = w * 0.5
    off = 0.07
    m.add([(cx - tx * hw + nx * off, cy - ty * hw + ny * off, z),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z + h),
           (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z + h)],
          [(0, 1, 2, 3)], void)
    if lod == 0:
        m.beam((cx - tx * (hw + 0.12) + nx * 0.10, cy - ty * (hw + 0.12) + ny * 0.10, z - 0.1),
               (cx - tx * (hw + 0.12) + nx * 0.10, cy - ty * (hw + 0.12) + ny * 0.10, z + h + 0.1),
               0.12, trim, sides=4)
        m.beam((cx + tx * (hw + 0.12) + nx * 0.10, cy + ty * (hw + 0.12) + ny * 0.10, z - 0.1),
               (cx + tx * (hw + 0.12) + nx * 0.10, cy + ty * (hw + 0.12) + ny * 0.10, z + h + 0.1),
               0.12, trim, sides=4)
        m.block(cx, cy, z - 0.15, w + 0.55, 0.16, 0.16, trim) if abs(nx) > abs(ny) else \
            m.block(cx, cy, z - 0.15, 0.16, w + 0.55, 0.16, trim)


def _manor_wing(m, x0, x1, y0, y1, z_eave, z_ridge, mats, lod, *,
                ridge_along="x", storeys=2, face="south", dormers=0, dz=0.0):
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
    if lod < 2:
        # window bays on the long faces
        if ridge_along == "x":
            n = max(3, int((x1 - x0) / 3.2))
            for i in range(n):
                xx = x0 + (x1 - x0) * (i + 0.5) / n
                if face in ("south", "both"):
                    _window(m, xx, y0 - 0.02, 1.6 + dz, 1.35, 1.9, 0.0, -1.0,
                            void, trim, lod)
                    _window(m, xx, y0 - 0.02, 5.0 + dz, 1.35, 1.9, 0.0, -1.0,
                            void, trim, lod)
                if face in ("north", "both"):
                    _window(m, xx, y1 + 0.02, 1.6 + dz, 1.35, 1.9, 0.0, 1.0,
                            void, trim, lod)
                    _window(m, xx, y1 + 0.02, 5.0 + dz, 1.35, 1.9, 0.0, 1.0,
                            void, trim, lod)
        else:
            n = max(3, int((y1 - y0) / 3.2))
            for i in range(n):
                yy = y0 + (y1 - y0) * (i + 0.5) / n
                _window(m, x0 - 0.02, yy, 1.6 + dz, 1.35, 1.9, -1.0, 0.0, void, trim, lod)
                _window(m, x0 - 0.02, yy, 5.0 + dz, 1.35, 1.9, -1.0, 0.0, void, trim, lod)
                _window(m, x1 + 0.02, yy, 1.6 + dz, 1.35, 1.9, 1.0, 0.0, void, trim, lod)
                _window(m, x1 + 0.02, yy, 5.0 + dz, 1.35, 1.9, 1.0, 0.0, void, trim, lod)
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


def build(m, lod):
    wall = material("KommandantWhiteTimber", (0.78, 0.77, 0.72), 0.88)
    wall_d = material("KommandantTimberShade", (0.62, 0.61, 0.57), 0.91)
    trim = material("KommandantDarkTrim", (0.18, 0.13, 0.095), 0.82)
    sill = material("KommandantStoneSill", (0.52, 0.50, 0.46), 0.90)
    stone = material("KommandantGranite", (0.36, 0.35, 0.33), 0.95)
    roof = material("KommandantTileRoof", (0.42, 0.20, 0.14), 0.93)
    void = material("KommandantWindow", (0.03, 0.04, 0.05), 0.95)
    door = material("KommandantDoor", (0.14, 0.10, 0.07), 0.85)
    mat = dict(wall=wall, wall_d=wall_d, trim=trim, sill=sill, stone=stone,
               roof=roof, void=void, door=door)

    # Hidden below-grade plan fill (the OSM ring is the whole walled precinct).
    _ring_prism(m, RINGZ, BASE, BASE + 1.0, stone)

    # ---- 1. Main manor wing along the harbour (SW) edge -------------------
    _manor_wing(m, -23.0, 21.5, -24.0, -11.0, 9.5, 13.8, mat, lod,
                ridge_along="x", face="south", dormers=4)
    # central entrance bay and door on the harbour facade
    _box(m, -1.9, 1.9, -24.3, -23.7, 0.8, 4.6, trim)
    _box(m, -1.2, 1.2, -24.35, -23.65, 0.8, 3.2, door)
    _box(m, -2.4, 2.4, -24.55, -23.55, 4.6, 5.2, trim)

    # ---- 2. West return wing, forming an L around the courtyard ----------
    _manor_wing(m, -25.0, -14.0, -11.0, 22.0, 8.6, 12.4, mat, lod,
                ridge_along="y", face="both", dz=1.2)

    # ---- 3. Low service / stable ranges on the NE side -------------------
    _manor_wing(m, 1.0, 21.0, 15.5, 25.5, 5.2, 8.0, mat, lod,
                ridge_along="x", face="south", dz=2.9)
    _manor_wing(m, 24.5, 33.5, -13.5, 6.5, 4.6, 7.2, mat, lod,
                ridge_along="y", face="both", dz=1.0)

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
            m.beam((a[0], a[1], z1 - 0.12), (b[0], b[1], z1 - 0.12),
                   0.72, wall, depth=0.28, sides=4)
    # courtyard gate piers on the harbour side
    for gx in (-4.6, 4.6):
        _box(m, gx - 0.55, gx + 0.55, -25.2, -24.1, -0.2, 1.8, stone)
        _box(m, gx - 0.68, gx + 0.68, -25.35, -23.95, 1.8, 2.05, wall)

    # ---- 5. Chimneys and minor roof details ------------------------------
    for cx, cy, dz in ((-18.0, -17.5, 0.0), (-6.0, -17.5, 0.0),
                       (9.0, -17.5, 0.0), (18.0, -17.5, 0.0),
                       (-19.5, 0.0, 1.2), (-19.5, 14.0, 1.2), (6.0, 20.5, 2.9)):
        _box(m, cx - 0.55, cx + 0.55, cy - 0.55, cy + 0.55, 11.0 + dz, 13.7 + dz, sill)
        _box(m, cx - 0.72, cx + 0.72, cy - 0.72, cy + 0.72, 13.7 + dz, 13.95 + dz, stone)


if __name__ == "__main__":
    export("bergen-kommandantboligen", SIZE, build, grade=(0.0, -23.0))
