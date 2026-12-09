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

Round 42 (wave 42A, model-only polish) keeps the 790.5 x 309.0 m placement
frame, 68.49 deg heading, 17.6 m hangar envelope, twin 52/45 m stacks and the
mid-1944 damaged state, and enriches the fabric inside that frame: curved
bowstring truss ribs and recessed ribbed hangar doors (with blasted-open
steel arch ribs, charred floor debris and scorch in the breached bays),
industrial monitor window bands, sawtooth north-light trusses and glazing
bars, pipe bridges and an elevated coal conveyor between the boiler house
and halls, banded chimney crowns with iron hoops, loading bays, and muted
olive-grey/ochre camouflage patches with soot streaking.  No post-war
reconstruction is added.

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


def _arch_pt(x, ym, hy, z0, wall_h, arch_h, i, segs, lift=0.0):
    return (x, ym - hy * math.cos(math.pi * i / segs),
            z0 + wall_h + arch_h * math.sin(math.pi * i / segs) + lift)


def _hangar_bowstring_x(m, x0, x1, y0, y1, z0, wall_h, arch_h, mats, lod, *, bombed=False):
    """Wide-span Messerschmitt Bf 109 assembly hangar with arched bowstring roof along X."""
    _box(m, x0, x1, y0, y1, BASE, z0 + wall_h, mats["wall"])
    ym = 0.5 * (y0 + y1)
    hy = (y1 - y0) * 0.5
    segs = (6, 4, 3)[lod]

    # Industrial monitor window band just below the eaves on both long walls
    if lod < 2:
        for yw, ny in ((y0, -1), (y1, 1)):
            _box(m, x0 + 5.0, x1 - 5.0, min(yw, yw + 0.12 * ny), max(yw, yw + 0.12 * ny),
                 z0 + wall_h - 1.85, z0 + wall_h - 0.30, mats["glass"])
            if lod == 0:
                t = x0 + 7.0
                while t < x1 - 6.0:
                    _box(m, t - 0.045, t + 0.045, min(yw + 0.13 * ny, yw + 0.26 * ny),
                         max(yw + 0.13 * ny, yw + 0.26 * ny),
                         z0 + wall_h - 1.85, z0 + wall_h - 0.30, mats["mullion"])
                    t += 3.0
                _box(m, x0 + 5.0, x1 - 5.0, min(yw + 0.13 * ny, yw + 0.26 * ny),
                     max(yw + 0.13 * ny, yw + 0.26 * ny),
                     z0 + wall_h - 1.12, z0 + wall_h - 1.04, mats["mullion"])

    # Huge dark sliding hangar doors on the west (-X) and east (+X) faces facing the test field
    if lod < 2:
        dw = (y1 - y0) * 0.72
        for xw, nx in ((x0, -1), (x1, 1)):
            top = z0 + wall_h * (0.78 if not bombed else 0.62)
            # recessed door leaf, slightly proud of the wall
            _box(m, min(xw + 0.03 * nx, xw + 0.09 * nx),
                 max(xw + 0.03 * nx, xw + 0.09 * nx),
                 ym - dw * 0.5, ym + dw * 0.5, z0 + 0.30, top, mats["door"])
            # projecting portal frame
            for yy in (ym - dw * 0.5 - 0.22, ym + dw * 0.5 + 0.05):
                _box(m, min(xw - 0.02 * nx, xw + 0.36 * nx),
                     max(xw - 0.02 * nx, xw + 0.36 * nx), yy, yy + 0.18,
                     z0 + 0.20, top + 0.55, mats["steel"])
            _box(m, min(xw - 0.02 * nx, xw + 0.36 * nx),
                 max(xw - 0.02 * nx, xw + 0.36 * nx), ym - dw * 0.5 - 0.22,
                 ym + dw * 0.5 + 0.23, top + 0.38, top + 0.55, mats["steel"])
            if lod == 0:
                # horizontal door ribs / panel joints
                for k in range(1, 6):
                    zz = z0 + 0.3 + (top - z0 - 0.3) * k / 8.0
                    _box(m, min(xw + 0.07 * nx, xw + 0.15 * nx),
                         max(xw + 0.07 * nx, xw + 0.15 * nx),
                         ym - dw * 0.5 + 0.2, ym + dw * 0.5 - 0.2,
                         zz - 0.035, zz + 0.035, mats["steel"])

    # Arched bowstring roof (split into 3 sections so bombed hangars show a huge mid-span roof breach!)
    spans = [(x0, x0 + (x1 - x0) * 0.28), (x0 + (x1 - x0) * 0.72, x1)] if bombed else [(x0, x1)]
    for sx0, sx1 in spans:
        ring0 = [_arch_pt(sx0, ym, hy, z0, wall_h, arch_h, i, segs) for i in range(segs + 1)]
        ring1 = [_arch_pt(sx1, ym, hy, z0, wall_h, arch_h, i, segs) for i in range(segs + 1)]
        st = len(m.verts)
        m.verts.extend(ring0 + ring1)
        n = segs + 1
        # End arch gable polygons
        m.add_faces(st, [tuple(range(n))], mats["wall"])
        m.add_faces(st, [tuple(reversed(range(n, 2 * n)))], mats["wall"])
        # Curved roof skin
        m.add_faces(st, [(i, i + 1, n + i + 1, n + i) for i in range(segs)], mats["roof"])
        if lod == 0:
            # curved bowstring truss ribs and the ridge purlin
            nr = max(3, int((sx1 - sx0) / 7.0))
            for j in range(nr + 1):
                x = sx0 + (sx1 - sx0) * j / nr
                pts = [_arch_pt(x, ym, hy, z0, wall_h, arch_h, i, segs, 0.22)
                       for i in range(segs + 1)]
                for a, b in zip(pts, pts[1:]):
                    m.beam(a, b, 0.16, mats["steel"], sides=4)
            apex = _arch_pt(0.0, ym, hy, z0, wall_h, arch_h, segs // 2, segs, 0.23)
            m.beam((sx0, apex[1], apex[2]), (sx1, apex[1], apex[2]), 0.14,
                   mats["steel"], sides=4)

    if bombed:
        bx0 = x0 + (x1 - x0) * 0.28
        bx1 = x0 + (x1 - x0) * 0.72
        _box(m, bx0, bx1, y0 + 1.0, y1 - 1.0, z0 + wall_h - 0.5, z0 + wall_h + 0.1, mats["soot"])
        _box(m, bx0 + 5.0, bx1 - 5.0, ym - hy * 0.5, ym + hy * 0.5, z0 + wall_h,
             z0 + wall_h + 2.4, mats["rubble"], top=((bx1 - bx0) * 0.45, hy * 0.55))
        if lod < 2:
            for k in range(3):
                tx = bx0 + (bx1 - bx0) * ((k + 0.5) / 3.0)
                m.beam((tx, y0 + 1.0, z0 + wall_h), (tx, ym, z0 + wall_h + arch_h * 0.9),
                       0.45, mats["steel"], sides=4)
                m.beam((tx, ym, z0 + wall_h + arch_h * 0.9), (tx, y1 - 1.0, z0 + wall_h),
                       0.45, mats["steel"], sides=4)
        if lod == 0:
            # bent/blasted arch rib stubs cantilevered from the two surviving ends
            for x_edge, sgn in ((bx0, -1), (bx1, 1)):
                pts = [_arch_pt(x_edge + sgn * 1.4, ym, hy, z0, wall_h, arch_h,
                                i, segs, 0.20) for i in range(segs + 1)]
                for a, b in zip(pts, pts[1:]):
                    m.beam(a, b, 0.22, mats["steel"], sides=4)
            # fallen roof debris and scorch on the surviving floor slab
            for j, (dx, dy, dw, dd, dh) in enumerate((
                    (bx0 + 2.0, ym - 9.0, 6.5, 7.0, 1.5),
                    (bx1 - 8.0, ym + 2.0, 5.5, 6.0, 1.2),
                    (bx0 + 9.0, ym + 6.0, 4.5, 4.0, 0.9))):
                _box(m, dx, dx + dw, dy, dy + dd, z0 + wall_h, z0 + wall_h + dh,
                     mats["rubble"], top=(dw * 0.7, dd * 0.7))
            # charred purlins snapped across the breach
            for k in range(4):
                yy = ym - hy * 0.6 + k * hy * 0.4
                m.beam((bx0 + 1.0, yy, z0 + wall_h + 0.4),
                       (bx0 + 5.0 + k, yy, z0 + wall_h + 1.5), 0.18, mats["char"], sides=4)


def _window_bands_x(m, x0, x1, y0, y1, z0, wall_h, mat, lod, *, mats=None):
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
        if lod == 0 and mats is not None:
            t = x0 + pad + 1.2
            while t < x1 - pad - 0.2:
                _box(m, t - 0.04, t + 0.04, y0 - 0.24, y0 - 0.08, za, zb, mats["mullion"])
                _box(m, t - 0.04, t + 0.04, y1 + 0.08, y1 + 0.24, za, zb, mats["mullion"])
                t += 3.2
            for zz in (za + (zb - za) * 0.45,):
                _box(m, x0 + pad, x1 - pad, y0 - 0.24, y0 - 0.08, zz - 0.035, zz + 0.035,
                     mats["mullion"])
                _box(m, x0 + pad, x1 - pad, y1 + 0.08, y1 + 0.24, zz - 0.035, zz + 0.035,
                     mats["mullion"])


def _sawtooth_shop(m, x0, x1, y0, y1, z0, wall_h, peak_h, n_bays, mats, lod, *, bombed_bay=-1):
    """Multi-bay north-light sawtooth aircraft component fabrication hall."""
    _box(m, x0, x1, y0, y1, BASE, z0 + wall_h, mats["brick"])
    _window_bands_x(m, x0, x1, y0, y1, z0, wall_h, mats["glass"], lod, mats=mats)
    bw = (x1 - x0) / n_bays
    for k in range(n_bays):
        bx0 = x0 + k * bw
        bx1 = bx0 + bw
        if k == bombed_bay:
            _box(m, bx0 + 0.5, bx1 - 0.5, y0 + 0.8, y1 - 0.8, z0 + wall_h - 0.3,
                 z0 + wall_h + 0.15, mats["soot"])
            if lod < 2:
                for ty in (y0 + (y1 - y0) * 0.25, y0 + (y1 - y0) * 0.75):
                    m.beam((bx0 + 0.5, ty, z0 + wall_h), (bx0 + bw * 0.3, ty, z0 + wall_h + peak_h),
                           0.38, mats["steel"], sides=4)
            if lod == 0:
                for ty in (y0 + (y1 - y0) * 0.1, y0 + (y1 - y0) * 0.45,
                           y0 + (y1 - y0) * 0.8):
                    m.beam((bx0 + 0.5, ty, z0 + wall_h + 0.35),
                           (bx0 + bw * 0.55, ty, z0 + wall_h + 0.8),
                           0.16, mats["char"], sides=4)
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
        if lod == 0:
            # north-light glazing bars following the steep face, proud of the glass
            ddx, ddz = xm - bx0, peak_h
            ln = math.hypot(ddx, ddz) or 1.0
            nx, nz = -ddz / ln * 0.22, ddx / ln * 0.22
            t = 0.08
            while t < 0.99:
                yy = y0 + (y1 - y0) * t
                m.beam((bx0 + 0.03 + nx, yy, z0 + wall_h + 0.03 + nz),
                       (xm - 0.02 + nx, yy, z0 + wall_h + peak_h + 0.04 + nz),
                       0.08, mats["mullion"], sides=4)
                t += 0.14
            # olive/ochre camouflage patch on the gentle tar slope
            if k % 2 == 0:
                xa = xm + (bx1 - xm) * 0.18
                xb = xm + (bx1 - xm) * 0.72
                ya = y0 + (y1 - y0) * (0.12 + 0.08 * (k % 3))
                yb = ya + (y1 - y0) * 0.42
                za = z0 + wall_h + peak_h * (1.0 - (xa - xm) / (bx1 - xm)) + 0.07
                zb = z0 + wall_h + peak_h * (1.0 - (xb - xm) / (bx1 - xm)) + 0.07
                m.add([(xa, ya, za), (xb, ya, zb), (xb, yb, zb), (xa, yb, za)],
                      [(0, 1, 2, 3)], mats["camo"])


def _gable_shed_x(m, x0, x1, y0, y1, z0, wall_h, ridge_h, mats, lod, *, wall=None):
    wall = wall or mats["brick"]
    _box(m, x0, x1, y0, y1, BASE, z0 + wall_h, wall)
    _window_bands_x(m, x0, x1, y0, y1, z0, wall_h, mats["glass"], lod, mats=mats)
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z0 + wall_h), (x0, y1, z0 + wall_h), (x0, ym, z0 + wall_h + ridge_h),
        (x1, y0, z0 + wall_h), (x1, y1, z0 + wall_h), (x1, ym, z0 + wall_h + ridge_h),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1), (3, 4, 5)], wall)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1)], mats["roof"])
    if lod == 0:
        # ridge tiles and a faded ochre camouflage patch on the south slope
        m.beam((x0, ym, z0 + wall_h + ridge_h + 0.10),
               (x1, ym, z0 + wall_h + ridge_h + 0.10), 0.16, mats["roof_alt"], sides=4)
        xa = x0 + (x1 - x0) * 0.25
        xb = x0 + (x1 - x0) * 0.55
        y_a = ym - (ym - y0) * 0.8
        y_b = ym - (ym - y0) * 0.3
        z_a = z0 + wall_h + ridge_h * 0.8 + 0.07
        z_b = z0 + wall_h + ridge_h * 0.3 + 0.07
        m.add([(xa, y_a, z_a), (xb, y_a, z_a), (xb, y_b, z_b), (xa, y_b, z_b)],
              [(0, 1, 2, 3)], mats["camo"])


def _chimney(m, cx, cy, z0, height, r_base, r_top, mats, lod):
    n = (14, 10, 6)[lod]
    _box(m, cx - r_base * 1.4, cx + r_base * 1.4, cy - r_base * 1.4, cy + r_base * 1.4,
         BASE, z0 + 6.0, mats["brick_dark"])
    section(m, cx, cy, [
        (z0 + 5.95, r_base), (z0 + height * 0.78, r_base * 0.62),
        (z0 + height * 0.88, r_top * 1.12),
    ], mats["brick"], n)
    section(m, cx, cy, [
        (z0 + height * 0.88, r_top * 1.12), (z0 + height, r_top * 1.16),
    ], mats["soot"], n)
    if lod < 2:
        for f in (0.35, 0.50, 0.64, 0.77, 0.86):
            rr = r_base + (r_top * 1.12 - r_base) * f
            z = z0 + height * f
            section(m, cx, cy, [(z - 0.16, rr * 1.045), (z + 0.16, rr * 1.045)],
                    mats["iron"], max(8, n - 2))
        for f in (0.58, 0.72):
            rr = r_base + (r_top * 1.12 - r_base) * f
            z = z0 + height * f
            section(m, cx, cy, [(z - 0.10, rr * 1.018), (z + 0.10, rr * 1.018)],
                    mats["brick_lt"], max(8, n - 2))


def _loading_bay(m, x0, x1, yw, ny, mats, lod, *, canopy=True):
    """Loading platform, ramped steps, and a steel-post canopy on a long wall."""
    yb0, yb1 = sorted((yw + 0.05 * ny, yw + 3.0 * ny))
    _box(m, x0, x1, yb0, yb1, 0.0, 1.30, mats["wall"])
    for k in range(3):
        _box(m, x0 + 1.0, x1 - 1.0 - k * 0.7,
             min(yw + (3.35 + k * 0.32) * ny, yw + (3.05 + k * 0.32) * ny),
             max(yw + (3.35 + k * 0.32) * ny, yw + (3.05 + k * 0.32) * ny),
             0.0, 0.52 - k * 0.17, mats["wall"])
    if not canopy or lod != 0:
        return
    yc0, yc1 = sorted((yw + 0.05 * ny, yw + 3.1 * ny))
    _box(m, x0 + 0.6, x1 - 0.6, yc0, yc1, 5.15, 5.42, mats["roof_alt"])
    for px in (x0 + 1.8, 0.5 * (x0 + x1), x1 - 1.8):
        _box(m, px - 0.13, px + 0.13,
             min(yw + 2.95 * ny, yw + 2.7 * ny), max(yw + 2.95 * ny, yw + 2.7 * ny),
             0.0, 5.15, mats["steel"])


def _conveyor(m, a, b, za, zb, mats, lod):
    """Elevated coal conveyor / pipe bridge with a grounded trestle."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    ln = math.hypot(dx, dy) or 1.0
    ux, uy = dx / ln, dy / ln
    nx, ny = -uy, ux
    hw = 1.1
    # side girders
    for s in (-1, 1):
        ox, oy = nx * hw * s, ny * hw * s
        m.beam((ax + ox, ay + oy, za + 0.2), (bx + ox, by + oy, zb + 0.2),
               0.30, mats["steel"], sides=4)
        m.beam((ax + ox, ay + oy, za + 1.5), (bx + ox, by + oy, zb + 1.5),
               0.26, mats["steel"], sides=4)
    # roof and bottom plates
    for dz, dz2 in ((1.55, 1.78), (0.05, 0.25)):
        corners = [
            (ax + nx * hw, ay + ny * hw, za + dz), (bx + nx * hw, by + ny * hw, zb + dz),
            (bx - nx * hw, by - ny * hw, zb + dz), (ax - nx * hw, ay - ny * hw, za + dz),
        ]
        corners2 = [(x, y, z + (dz2 - dz)) for x, y, z in corners]
        m.prism(corners, corners2, mats["roof_alt"] if dz > 1 else mats["steel"])
    # diagonal cross-bracing on the visible faces
    if lod == 0:
        for s in (-1, 1):
            ox, oy = nx * hw * s, ny * hw * s
            for k in range(3):
                t0 = k / 3.0
                t1 = (k + 1) / 3.0
                x0, y0 = ax + dx * t0 + ox, ay + dy * t0 + oy
                x1, y1 = ax + dx * t1 + ox, ay + dy * t1 + oy
                z0, z1 = za + (zb - za) * t0, za + (zb - za) * t1
                m.beam((x0, y0, z0 + 0.2), (x1, y1, z1 + 1.5), 0.09, mats["steel"], sides=4)
    # one grounded trestle at mid-span
    mx, my = 0.5 * (ax + bx), 0.5 * (ay + by)
    mz = 0.5 * (za + zb)
    for s in (-1, 1):
        ox, oy = nx * (hw + 0.4) * s, ny * (hw + 0.4) * s
        m.beam((mx + ox, my + oy, BASE), (mx + ox, my + oy, mz + 0.1),
               0.28, mats["steel"], sides=4)
    m.beam((mx - nx * (hw + 0.4), my - ny * (hw + 0.4), mz - 1.5),
           (mx + nx * (hw + 0.4), my + ny * (hw + 0.4), mz - 1.5),
           0.18, mats["steel"], sides=4)


def build(m, lod):
    # Calibrated dark wartime German aircraft-factory palette (non-glaring from 3-6 km)
    mats = {
        "wall": material("MesserschmittConcrete", (0.18, 0.17, 0.16), 0.92),
        "brick": material("MesserschmittBrick", (0.22, 0.075, 0.03), 0.92),
        "brick_lt": material("MesserschmittBrickCourse", (0.255, 0.09, 0.038), 0.91),
        "brick_dark": material("MesserschmittDarkBrick", (0.14, 0.055, 0.025), 0.94),
        "roof": material("MesserschmittCamoRoof", (0.085, 0.095, 0.078), 0.90),
        "roof_alt": material("MesserschmittTarRoof", (0.072, 0.072, 0.078), 0.90),
        "camo": material("MesserschmittOchreCamo", (0.205, 0.165, 0.085), 0.92),
        "glass": material("MesserschmittSkylight", (0.09, 0.12, 0.14), 0.45, metallic=0.25),
        "mullion": material("MesserschmittSashBar", (0.07, 0.07, 0.075), 0.60, metallic=0.45),
        "door": material("MesserschmittHangarDoor", (0.075, 0.082, 0.085), 0.85),
        "soot": material("MesserschmittBombChar", (0.06, 0.06, 0.06), 0.96),
        "rubble": material("MesserschmittRubble", (0.18, 0.16, 0.14), 0.96),
        "steel": material("MesserschmittTruss", (0.11, 0.11, 0.12), 0.65, metallic=0.60),
        "iron": material("MesserschmittIronHoop", (0.075, 0.070, 0.065), 0.66, metallic=0.55),
        "char": material("MesserschmittCharredTimber", (0.055, 0.042, 0.030), 0.97),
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
    _gable_shed_x(m, 8.0, 32.0, -86.0, -52.0, -2.5, 14.0, 4.5, mats, lod,
                  wall=mats["brick_dark"])
    _chimney(m, 14.0, -44.0, -2.5, 52.0, 2.9, 1.35, mats, lod)
    _chimney(m, 26.0, -44.0, -2.5, 45.0, 2.5, 1.20, mats, lod)
    # Industrial water tower near north-east hangar apron (z = 28 m above local dH=-6.5)
    _box(m, 212.0, 222.0, 12.0, 22.0, BASE, 14.0, mats["brick_dark"])
    section(m, 217.0, 17.0, [(14.0, 5.4), (21.0, 5.4), (24.5, 0.4)],
            mats["steel"], (12, 8, 6)[lod])

    # --- 5. Pipe bridges, elevated coal conveyor, loading bays and wall soot ---
    if lod < 2:
        _conveyor(m, (12.0, -52.0), (0.0, -38.0), 14.6, 13.2, mats, lod)
        # short pipe bridge from the boiler house into the east sawtooth shop
        for py in (-51.9, -51.2, -50.5):
            m.beam((30.0, py, 8.4), (36.0, py, 8.4), 0.22, mats["steel"], sides=6)
        for px in (32.0, 35.0):
            m.beam((px, -51.9, BASE), (px, -51.9, 8.4), 0.18, mats["steel"], sides=4)
            m.beam((px, -50.5, BASE), (px, -50.5, 8.4), 0.18, mats["steel"], sides=4)
            m.beam((px, -51.9, 8.2), (px, -50.5, 8.2), 0.14, mats["steel"], sides=4)
        _loading_bay(m, -250.0, -230.0, -76.0, 1, mats, lod)
        _loading_bay(m, 55.0, 85.0, -78.0, 1, mats, lod)
        _loading_bay(m, -300.0, -280.0, -48.0, -1, mats, lod)
    if lod == 0:
        # soot streaks on the windowless gable/end walls, wartime weathering
        for (x, y, z0, z1, w, nx) in (
                (-320.05, 55.0, 0.5, 5.7, 3.2, -1), (-305.0, -40.0, 0.2, 5.2, 2.4, -1),
                (15.05, 68.0, 0.5, 5.6, 3.0, 1), (210.0, 70.0, 0.2, 5.4, 2.6, 1),
                (180.0, -95.0, 0.8, 5.0, 2.2, 1), (35.0, -20.0, 0.4, 5.2, 2.8, -1)):
            _box(m, x - 0.05 * nx, x + 0.17 * nx, y - w / 2, y + w / 2, z0, z1, mats["soot"])


export("regensburg-messerschmitt", SIZE, build, grade=(0.0, 0.0))
