"""Royal Opera House (Teatru Rjali), Valletta, Malta — mid-1944 bombed ruin (spec 0010).

Edward Middleton Barry's neoclassical Corinthian Royal Opera House (opened 1866,
rebuilt after 1873 fire in 1877; 63 x 34 m footprint on Republic Street / Triq
ir-Repubblika just inside City Gate).

Mid-1944 state:
- Destroyed by a direct hit from Luftwaffe Ju 87 Stuka dive-bombers on the evening of
  7 April 1942 during the Siege of Malta.
- Primary photographic evidence: IWM A8701 (1 May 1942, Public Domain) and V&A Museum
  pre-war elevation (Public Domain). The front portico and auditorium roof collapsed
  into massive heaps of pale golden globigerina-limestone rubble and twisted girders;
  unstable upper walls were partly demolished for public safety along Republic Street,
  leaving the high rusticated stone podium terrace, the arched pedimented side doors,
  broken Corinthian column stumps along the front and flanks, jagged pierced side
  arcade bays, taller shattered rear stage-house walls, and piled uncleared limestone
  rubble filling the roofless shell in mid-1944.
- Round 43N (wave 43N, model-only): the portico stumps are now fluted Corinthian
  shafts with snapped jagged crowns and surviving capitals on the two tallest
  columns, a fragment of the entablature survives on the north portico corner,
  the flank walls gain two tiers of blasted arcade bays (piers, voussoir rings and
  scorched dark voids) with ragged crests, the rear stage house gains tall broken
  arched windows, the proscenium is pierced by a broken arch, and the open
  auditorium holds layered crushed-limestone rubble sheets, fallen ashlar blocks,
  cornice fragments, column drums and twisted roof girders.  Warm Malta
  globigerina limestone is capped at <= 0.43 linear RGB.  The 64.362 x 35.743 m
  frame, 133.082 deg heading, Grade marker, -10.0 m podium and 17.6 m apex are
  unchanged.

OSM anchor: way/55064405 ('Teatru Rjali', building=ruins, ruins=theatre) in
malta-261204.osm.pbf (2,234.3 m2, oriented envelope 64.362 x 35.743 m, long edge
bearing 133.082 deg: -X NW Republic Street entrance front, +X SE South Street rear
stage house, +Y NE Valletta centre, -Y SW City Gate / Ordnance Street).
Height source: europe-30m-tiles-1944 (H_max = 54.83 m MSL, relief 48.91..54.83 m,
ground_fit = "max_skirt" with rusticated limestone footings to BASE = -10.0 m).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_royal_opera_house_valletta.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (64.362, 35.743)
BASE = -10.0  # deep rusticated limestone footings covering the 5.9 m Ordnance St slope


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _fluted_shaft(m, x, y, z0, h, r, stone, trim, lod, *, broken=True,
                  capital=False):
    """Shaft with shallow flutes; a broken column gets a jagged snapped crown."""
    sides = (20, 12, 8)[lod]
    n_rings = 5 if lod == 0 else 3
    levels = []
    for k in range(n_rings):
        t = k / (n_rings - 1)
        z = z0 + h * t
        rr = r * (1.06 - 0.14 * t)
        if k == 0:
            rr = r * 1.16
        levels.append((z, rr))
    if capital and not broken:
        levels = [(z0, r * 1.16), (z0 + .28, r * 1.06), (z0 + .5, r * .98),
                  (z0 + h - 1.25, r * .90), (z0 + h - .55, r * 1.06),
                  (z0 + h, r * 1.16)]
        n_rings = len(levels)
    verts = []
    for k, (z, rr) in enumerate(levels):
        for i in range(sides):
            a = math.tau * i / sides + math.pi / sides
            rmod = rr * (1.0 if i % 2 == 0 else 0.925)
            zz = z
            if broken and k == n_rings - 1:
                zz += 0.10 * math.sin(2.7 * i + 1.3) + 0.05 * math.cos(4.1 * i)
            verts.append((x + rmod * math.cos(a), y + rmod * math.sin(a), zz))
    faces = []
    for k in range(n_rings - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j,
                          (k + 1) * sides + j, (k + 1) * sides + i))
    faces.append(tuple(reversed(range(sides))))
    faces.append(tuple((n_rings - 1) * sides + i for i in range(sides)))
    m.add(verts, faces, stone)
    if broken and lod == 0:
        # pale snapped core inset a little below the jagged rim
        top = [verts[(n_rings - 1) * sides + i] for i in range(sides)]
        cx = sum(p[0] for p in top) / sides
        cy = sum(p[1] for p in top) / sides
        cz = min(p[2] for p in top) - .06
        core = [(cx + (p[0] - cx) * .62, cy + (p[1] - cy) * .62, cz) for p in top]
        m.add(core, [tuple(range(sides))], trim)
    return levels[-1][0]


def _corinthian_capital(m, x, y, z, r, stone, trim, lod):
    """Abacus, bell and four volute scrolls of a shattered Corinthian capital."""
    _box(m, x - r * 1.20, x + r * 1.20, y - r * 1.20, y + r * 1.20, z,
         z + .22, stone)
    section(m, x, y, [(z, r * 1.02), (z + .40, r * 1.16), (z + .62, r * 1.28)],
            stone, (10, 8, 6)[lod])
    _box(m, x - r * 1.34, x + r * 1.34, y - r * 1.34, y + r * 1.34, z + .58,
         z + .76, trim)
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(x + sx * r * 1.05, y + sy * r * 1.05, z + .38,
                        r * .58, r * .58, r * .52, trim)


def _column_stump(m, x, y, z0, h, r, stone, trim, lod, *, broken=True,
                  capital=False):
    """Classical Corinthian pedestal + snapped/standing fluted column shaft."""
    # moulded pedestal
    _box(m, x - r * 1.45, x + r * 1.45, y - r * 1.45, y + r * 1.45, z0,
         z0 + 1.55, trim)
    _box(m, x - r * 1.58, x + r * 1.58, y - r * 1.58, y + r * 1.58,
         z0 + 1.45, z0 + 1.78, trim)
    _box(m, x - r * 1.40, x + r * 1.40, y - r * 1.40, y + r * 1.40,
         z0 + 1.78, z0 + 1.92, stone)
    if h <= 0.35:
        return
    top = _fluted_shaft(m, x, y, z0 + 1.92, h, r, stone, trim, lod,
                        broken=broken, capital=capital)
    if capital and not broken:
        _corinthian_capital(m, x, y, top - .05, r, stone, trim, lod)


def _jagged_wall_x(m, x0, x1, y_mid, thick, z_base, heights, mat, scorch, lod):
    """Segmented broken masonry wall along X with uneven jagged ruin skyline."""
    n = len(heights) - 1
    dx = (x1 - x0) / n
    ht = thick * 0.5
    for i in range(n):
        xa, xb = x0 + i * dx, x0 + (i + 1) * dx
        za, zb = heights[i], heights[i + 1]
        if max(za, zb) <= z_base + 0.15:
            continue
        verts = [
            (xa, y_mid - ht, z_base), (xb, y_mid - ht, z_base),
            (xb, y_mid - ht, zb),     (xa, y_mid - ht, za),
            (xa, y_mid + ht, z_base), (xb, y_mid + ht, z_base),
            (xb, y_mid + ht, zb),     (xa, y_mid + ht, za),
        ]
        wall_mat = scorch if (i % 4 == 2 and lod < 2) else mat
        m.add(verts, [
            (0, 1, 2, 3),  # -Y outer
            (4, 7, 6, 5),  # +Y inner
            (3, 2, 6, 7),  # jagged top
            (0, 4, 5, 1),  # bottom
            (0, 3, 7, 4),  # -X end
            (1, 5, 6, 2),  # +X end
        ], wall_mat)


def _jagged_wall_y(m, x_mid, thick, y0, y1, z_base, heights, mat, scorch, lod):
    """Segmented broken masonry wall along Y with uneven jagged ruin skyline."""
    n = len(heights) - 1
    dy = (y1 - y0) / n
    ht = thick * 0.5
    for i in range(n):
        ya, yb = y0 + i * dy, y0 + (i + 1) * dy
        za, zb = heights[i], heights[i + 1]
        if max(za, zb) <= z_base + 0.15:
            continue
        verts = [
            (x_mid - ht, ya, z_base), (x_mid - ht, yb, z_base),
            (x_mid - ht, yb, zb),     (x_mid - ht, ya, za),
            (x_mid + ht, ya, z_base), (x_mid + ht, yb, z_base),
            (x_mid + ht, yb, zb),     (x_mid + ht, ya, za),
        ]
        wall_mat = scorch if (i % 3 == 1 and lod < 2) else mat
        m.add(verts, [
            (0, 3, 2, 1),  # -X
            (4, 5, 6, 7),  # +X
            (3, 7, 6, 2),  # jagged top
            (0, 1, 5, 4),  # bottom
            (0, 4, 7, 3),  # -Y
            (1, 2, 6, 5),  # +Y
        ], wall_mat)


def _rubble_mound(m, cx, cy, rx, ry, z0, h, mat, lod, seed=0):
    """Lumpy angle-of-repose crushed-limestone rubble heap (three loose levels)."""
    sides = (14, 8, 5)[lod]
    levels = []
    for k, (rs, zf) in enumerate(((1.0, 0.0), (0.66, 0.52), (0.34, 0.82))):
        ring = []
        for i in range(sides):
            a = math.tau * i / sides + seed * 0.37 + k * 0.19
            wob = 1.0 + 0.18 * math.sin(3 * a + seed) + 0.11 * math.cos(5 * a - seed)
            ring.append((cx + rx * rs * wob * math.cos(a),
                         cy + ry * rs * wob * math.sin(a),
                         z0 + h * (zf + 0.10 * math.sin(2 * a + seed + k * 1.7))))
        levels.append(ring)
    apex = (cx + rx * 0.10 * math.cos(seed), cy + ry * 0.10 * math.sin(seed),
            z0 + h * 0.97)
    start = len(m.verts)
    for ring in levels:
        m.verts.extend(ring)
    m.verts.append(apex)
    faces = []
    for k in range(len(levels) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j,
                          (k + 1) * sides + j, (k + 1) * sides + i))
    apex_idx = len(levels) * sides
    base = (len(levels) - 1) * sides
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((base + i, base + j, apex_idx))
    m.add_faces(start, faces, mat)


def _arch_ring_xz(m, y0, y1, xc, z_spring, r_in, r_out, mat_a, mat_b, lod):
    """Voussoir band in the X-Z plane, arched in X, extruded in Y (a flank bay)."""
    n = (9, 6, 4)[lod]
    for i in range(n):
        a0 = math.pi * i / n
        a1 = math.pi * (i + 1) / n
        p = [(xc + r_in * math.cos(a0), y0, z_spring + r_in * math.sin(a0)),
             (xc + r_in * math.cos(a1), y0, z_spring + r_in * math.sin(a1)),
             (xc + r_out * math.cos(a1), y0, z_spring + r_out * math.sin(a1)),
             (xc + r_out * math.cos(a0), y0, z_spring + r_out * math.sin(a0)),
             (xc + r_in * math.cos(a0), y1, z_spring + r_in * math.sin(a0)),
             (xc + r_in * math.cos(a1), y1, z_spring + r_in * math.sin(a1)),
             (xc + r_out * math.cos(a1), y1, z_spring + r_out * math.sin(a1)),
             (xc + r_out * math.cos(a0), y1, z_spring + r_out * math.sin(a0))]
        start = len(m.verts)
        m.verts.extend(p)
        m.add_faces(start, [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1),
                            (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
                    mat_a if i % 2 == 0 else mat_b)


def _arch_ring_yz(m, x0, x1, yc, z_spring, r_in, r_out, mat_a, mat_b, lod):
    """Voussoir band in the Y-Z plane, arched in Y, extruded in X (a front bay)."""
    n = (9, 6, 4)[lod]
    for i in range(n):
        a0 = math.pi * i / n
        a1 = math.pi * (i + 1) / n
        p = [(x0, yc + r_in * math.cos(a0), z_spring + r_in * math.sin(a0)),
             (x0, yc + r_in * math.cos(a1), z_spring + r_in * math.sin(a1)),
             (x0, yc + r_out * math.cos(a1), z_spring + r_out * math.sin(a1)),
             (x0, yc + r_out * math.cos(a0), z_spring + r_out * math.sin(a0)),
             (x1, yc + r_in * math.cos(a0), z_spring + r_in * math.sin(a0)),
             (x1, yc + r_in * math.cos(a1), z_spring + r_in * math.sin(a1)),
             (x1, yc + r_out * math.cos(a1), z_spring + r_out * math.sin(a1)),
             (x1, yc + r_out * math.cos(a0), z_spring + r_out * math.sin(a0))]
        start = len(m.verts)
        m.verts.extend(p)
        m.add_faces(start, [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1),
                            (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
                    mat_a if i % 2 == 0 else mat_b)


def _arcade_flank(m, y_outer, sgn, x0, x1, z_base, wall_heights, piers,
                  stone, trim, scorch, void, lod):
    """Blasted arcade bays on a flank wall outer face (sgn = -1 SW, +1 NE)."""
    if lod == 2:
        return
    yf = y_outer + sgn * 0.05
    for i in range(len(piers) - 1):
        xa, xb = piers[i], piers[i + 1]
        xc = .5 * (xa + xb)
        r = .5 * (xb - xa) - .68
        if r < .9:
            continue
        # skip bays whose wall has collapsed below the arch crown
        t = (xc - x0) / (x1 - x0)
        idx = min(len(wall_heights) - 2, int(t * (len(wall_heights) - 1)))
        if wall_heights[idx] < 3.2 + 2 * r:
            continue
        for z_spring, h_in in ((2.85, r), (2.85 + r + 1.35, r * .62)):
            if wall_heights[idx] < z_spring + h_in + .6:
                continue
            _arch_ring_xz(m, yf, yf + sgn * .30, xc, z_spring, h_in - .06,
                          h_in + .30, trim if i % 2 else stone, scorch, lod)
            # dark blasted opening, proud of the wall face and set behind the ring
            pts = [(xc - h_in * .86, z_spring), (xc + h_in * .86, z_spring)]
            n = (8, 5, 3)[lod]
            pts += [(xc + h_in * .86 * math.cos(math.pi * k / n),
                     z_spring + h_in * .86 * math.sin(math.pi * k / n))
                    for k in range(1, n)]
            pts += [(xc - h_in * .86, z_spring)]
            m.add([(p[0], yf + sgn * .03, p[1]) for p in pts],
                  [tuple(range(len(pts)))], void)
            # piers between the bays
            _box(m, xa - .42, xa + .42, min(yf, yf + sgn * .34),
                 max(yf, yf + sgn * .34), z_base, z_spring + .35, stone)


def _stage_window(m, y, z0, w, h, stone, trim, scorch, void, lod):
    """Tall broken arched stage-house window on the +X outer face."""
    xf = 31.78
    r = w / 2
    _arch_ring_yz(m, xf, xf + .30, y, z0 + h - r, r - .05, r + .30,
                  stone, trim, lod)
    pts = [(y - r, z0), (y + r, z0), (y + r, z0 + h - r)]
    n = (8, 5, 3)[lod]
    pts += [(y + r * math.cos(math.pi * i / n),
             z0 + h - r + r * math.sin(math.pi * i / n)) for i in range(1, n)]
    pts += [(y - r, z0 + h - r)]
    m.add([(xf + .02, p[0], p[1]) for p in pts],
          [tuple(range(len(pts)))], void)
    # sill and broken transom
    _box(m, xf + .01, xf + .30, y - r - .25, y + r + .25, z0 - .22, z0, scorch)
    if lod == 0:
        m.beam((xf + .18, y - r, z0 + h * .45), (xf + .18, y + r, z0 + h * .45),
               .16, trim, depth=.14)


def build(mesh, lod):
    # Golden Maltese globigerina limestone calibrated in linear RGB for noon
    # Mediterranean sun; every stone channel is capped at <= 0.43.
    stone = material("Globigerina limestone ruin", (0.405, 0.300, 0.165), 0.89)
    stone_dark = material("Rusticated podium limestone", (0.270, 0.200, 0.112), 0.93)
    trim = material("Carved column and cornice stone", (0.428, 0.330, 0.190), 0.85)
    rubble = material("Crushed pale limestone rubble", (0.400, 0.310, 0.185), 0.96)
    scorch = material("Bomb-scorched limestone", (0.135, 0.118, 0.100), 0.96)
    iron = material("Twisted roof girders", (0.135, 0.115, 0.105), 0.72, 0.45)
    void = material("Dark shattered opening", (0.050, 0.046, 0.041), 0.96,
                    double_sided=True)

    # 1. Full rusticated limestone podium terrace matching way/55064405.
    _box(mesh, -32.10, 32.10, -17.75, 17.75, BASE, 0.0, stone_dark)
    _box(mesh, -32.10, 32.10, -17.75, 17.75, 0.0, 2.4, stone_dark)
    # banded rustication and a moulded podium cornice
    for z in (0.55, 1.15, 1.75):
        if lod < 2:
            _box(mesh, -32.14, 32.14, -17.79, 17.79, z, z + .16, stone)
    _box(mesh, -32.18, 32.18, -17.83, 17.83, 2.28, 2.48, trim)
    # podium plinth walls around the auditorium depression
    _box(mesh, -32.10, -22.5, -17.75, 17.75, 2.4, 2.9, trim)
    _box(mesh, -22.5, 32.10, -17.75, -13.8, 2.4, 3.0, trim)
    _box(mesh, -22.5, 32.10, 13.8, 17.75, 2.4, 3.0, trim)
    _box(mesh, 24.0, 32.10, -14.0, 14.0, 2.4, 3.2, trim)

    # Front ceremonial steps descending to Republic Street (-X).
    if lod < 2:
        for s in range(4):
            _box(mesh, -32.10 + s * 0.7, -29.0, -12.0, 12.0,
                 0.0 + s * 0.6, 0.6 + s * 0.6, trim)
        # low balustrade stubs flanking the steps
        for sy in (-12.0, 12.0):
            _box(mesh, -31.6, -28.6, sy - .35, sy + .35, 2.3, 3.1, stone)
        # pedimented side-door pavilions (intact in IWM A8701)
        for sy in (-17.75, 17.75):
            sgn = -1.0 if sy < 0 else 1.0
            _box(mesh, -25.8, -21.2, sy - 0.9, sy + 0.9, -1.5, 3.8, stone)
            _box(mesh, -24.7, -22.3, sy + sgn * 0.5, sy + sgn * 0.95, -0.5,
                 2.7, void)
            _box(mesh, -26.0, -21.0, sy - 1.0, sy + 1.0, 3.8, 4.4, trim)
            if lod == 0:
                _box(mesh, -25.9, -21.1, sy - 1.06, sy + 1.06, 4.4, 4.6, trim)

    # 2. Front portico: fluted Corinthian stumps, one surviving entablature.
    front_cols = [
        (-29.8, -14.2, 3.4, True, False),
        (-29.8, -10.2, 2.1, True, False),
        (-29.8, -5.4, 1.1, True, False),
        (-29.8, -1.6, 0.3, True, False),
        (-29.8, 2.2, 1.8, True, False),
        (-29.8, 6.0, 3.1, True, False),
        (-29.8, 10.4, 7.3, True, False),
        (-29.8, 14.2, 8.8, False, True),
    ]
    for cx, cy, ch, brk, cap in front_cols:
        _column_stump(mesh, cx, cy, 2.9, ch, 0.68, stone, trim, lod,
                      broken=brk, capital=cap)
    # surviving entablature fragment on the north portico corner (broken end)
    if lod < 2:
        _box(mesh, -30.2, -28.9, 9.55, 15.2, 12.55, 13.35, stone)
        _box(mesh, -30.25, -29.0, 9.5, 15.1, 13.35, 13.7, trim)
        _box(mesh, -30.15, -28.95, 9.62, 15.18, 13.7, 14.05, stone)
        # triglyph rhythm on the frieze
        if lod == 0:
            for k in range(6):
                y = 9.9 + 0.95 * k
                _box(mesh, -30.22, -30.02, y - .18, y + .18, 13.35, 13.72,
                     trim)
        # jagged broken end of the cornice on the open side
        _box(mesh, -30.2, -28.95, 8.85, 9.55, 12.6, 13.5, scorch)
    # shattered pediment raking cornice above the surviving entablature
    if lod < 2:
        m_ = mesh
        m_.beam((-30.15, 9.7, 14.05), (-30.15, 12.4, 15.15), .55, trim,
                depth=.46)
        m_.beam((-30.15, 15.2, 14.05), (-30.15, 12.4, 15.15), .55, trim,
                depth=.46)
        _box(m_, -30.35, -29.95, 9.55, 10.05, 13.95, 14.35, trim)
        _box(m_, -30.35, -29.95, 14.55, 15.15, 13.95, 14.35, trim)
        # ragged underside of the entablature where the ceiling collapsed
        _box(m_, -30.05, -29.05, 9.6, 15.1, 12.45, 12.62, scorch)
    # broken podium balustrade and statue pedestals along the street front
    if lod < 2:
        for y in (-16.4, -8.0, 8.0, 16.4):
            _box(mesh, -32.15, -31.75, y - .42, y + .42, 2.4, 3.4, stone)
            _box(mesh, -32.22, -31.68, y - .50, y + .50, 3.4, 3.6, trim)
        if lod == 0:
            for y0, y1 in ((-15.9, -8.5), (8.5, 15.9)):
                m_.beam((-31.95, y0, 3.5), (-31.95, y1, 3.5), .24, stone,
                        depth=.24)
                for k in range(4):
                    yy = y0 + (y1 - y0) * (k + .5) / 4
                    m_.beam((-31.95, yy, 3.2), (-31.95, yy, 3.42), .16, stone)
    # vestibule stubs behind the portico
    _jagged_wall_y(mesh, -23.0, 1.8, -15.5, -5.2, 2.6, [10.4, 9.2, 6.4, 4.2, 2.9],
                   stone, scorch, lod)
    _jagged_wall_y(mesh, -23.0, 1.8, 6.5, 15.5, 2.6, [3.2, 5.8, 8.6, 11.2, 10.6],
                   stone, scorch, lod)

    # 3. Blasted flank walls and their two-tier arcade bays.
    sw_heights = [10.8, 9.5, 6.2, 4.5, 5.4, 8.2, 6.8, 5.1, 7.6, 11.4, 13.8, 15.2, 14.0]
    ne_heights = [11.2, 8.4, 5.8, 4.2, 6.5, 9.4, 10.8, 8.1, 6.4, 9.8, 12.6, 15.8, 14.6]
    _jagged_wall_x(mesh, -22.5, 30.8, -14.8, 1.7, 2.6, sw_heights, stone, scorch, lod)
    _jagged_wall_x(mesh, -22.5, 30.8, 14.8, 1.7, 2.6, ne_heights, stone, scorch, lod)
    flank_piers = [-21.8, -16.2, -10.6, -5.0, .6, 6.2, 11.8, 17.4, 23.0, 28.6]
    if lod < 2:
        _arcade_flank(mesh, -15.65, -1, -22.5, 30.8, 2.6, sw_heights,
                      flank_piers, stone, trim, scorch, void, lod)
        _arcade_flank(mesh, 15.65, 1, -22.5, 30.8, 2.6, ne_heights,
                      flank_piers, stone, trim, scorch, void, lod)

    def wall_h_at(x, heights):
        t = max(0.0, min(1.0, (x - (-22.5)) / (30.8 - (-22.5))))
        pos = t * (len(heights) - 1)
        idx = min(len(heights) - 2, int(pos))
        frac = pos - idx
        return heights[idx] * (1.0 - frac) + heights[idx + 1] * frac

    # outer flank columns, snapped to ragged stumps
    flank_xs = [-20.0, -15.2, -10.4, -5.6, -0.8, 4.0, 8.8, 13.6, 18.4, 23.2, 28.0]
    sw_col_h = [7.4, 6.2, 3.8, 2.1, 3.2, 5.4, 4.1, 2.6, 4.8, 7.8, 9.2]
    ne_col_h = [8.2, 5.6, 3.2, 1.9, 4.4, 6.8, 7.4, 5.2, 3.9, 6.9, 9.0]
    for fx, h_sw, h_ne in zip(flank_xs, sw_col_h, ne_col_h):
        _column_stump(mesh, fx, -16.4, 2.8, h_sw, 0.56, stone, trim, lod, broken=True)
        _column_stump(mesh, fx, 16.4, 2.8, h_ne, 0.56, stone, trim, lod, broken=True)

    # 4. Shattered rear stage-house / flytower walls (+X) and broken proscenium.
    rear_heights = [14.0, 15.8, 17.6, 16.2, 11.4, 9.2, 13.5, 16.8, 17.2, 14.6]
    _jagged_wall_y(mesh, 30.8, 1.9, -15.6, 15.6, 2.6, rear_heights, stone, scorch, lod)
    if lod < 2:
        for y, z0, w, h in ((-10.0, 3.6, 3.0, 7.2), (0.0, 3.6, 3.4, 8.0),
                            (10.0, 3.6, 3.0, 7.2)):
            _stage_window(mesh, y, z0, w, h, stone, trim, scorch, void, lod)
        if lod == 0:
            for y in (-5.0, 5.0):
                _stage_window(mesh, y, 11.0, 1.8, 3.4, stone, trim, scorch,
                              void, lod)
    # proscenium piers with a broken central arch
    _jagged_wall_y(mesh, 12.5, 1.8, -14.2, -5.0, 2.4, [11.6, 13.4, 12.2, 8.4],
                   stone, scorch, lod)
    _jagged_wall_y(mesh, 12.5, 1.8, 5.0, 14.2, 2.4, [7.8, 12.5, 14.0, 12.0],
                   stone, scorch, lod)
    if lod < 2:
        _arch_ring_yz(mesh, 11.10, 11.56, 0.0, 6.2, 4.10, 4.62, trim,
                      scorch, lod)
        pts = [(-4.10, 2.4), (4.10, 2.4), (4.10, 6.2)]
        n = (8, 5, 3)[lod]
        pts += [(4.10 * math.cos(math.pi * k / n),
                 6.2 + 4.10 * math.sin(math.pi * k / n)) for k in range(1, n)]
        pts += [(-4.10, 6.2)]
        mesh.add([(11.54, p[0], p[1]) for p in pts], [tuple(range(len(pts)))],
                 void)

    # 5. Layered rubble heaps, fallen architraves, drums and girders.
    mounds = [
        (-24.5, -4.0, 7.5, 7.0, 2.55, 4.2, 1),
        (-16.0, 3.5, 9.0, 8.0, 2.4, 5.1, 2),
        (-6.5, -5.5, 9.5, 8.5, 2.4, 5.8, 3),
        (3.5, 4.0, 8.5, 8.0, 2.4, 5.4, 4),
        (-2.0, 1.0, 7.0, 6.5, 2.4, 4.6, 5),
        (19.5, -3.0, 8.0, 7.5, 2.4, 5.5, 6),
        (22.0, 5.5, 7.5, 6.5, 2.4, 4.9, 7),
        (-28.0, 8.0, 5.0, 4.5, 2.7, 2.6, 8),
        (-19.0, -9.5, 6.0, 4.0, 2.7, 2.2, 9),
        (10.0, 8.5, 6.5, 4.5, 2.4, 3.4, 10),
    ]
    for mx, my, rx, ry, z0, mh, sd in mounds:
        _rubble_mound(mesh, mx, my, rx, ry, z0, mh, rubble if sd % 3 else stone,
                      lod, seed=sd)
    if lod < 2:
        # low rubble sheets spilling across the podium terrace and portico
        if lod == 0:
            for cx, cy, rx, ry, z0, mh in (
                    (-29.0, -7.0, 3.0, 2.4, 2.8, 1.2),
                    (-31.0, 5.5, 2.6, 2.0, 2.7, 1.0),
                    (-12.0, -10.0, 4.0, 2.6, 2.5, 1.4),
                    (16.0, -10.0, 4.5, 2.4, 2.5, 1.5)):
                _rubble_mound(mesh, cx, cy, rx, ry, z0, mh, rubble, lod,
                              seed=int(cx) % 11)
        girders = [
            ((-14.0, -13.5, 7.2), (-2.0, -3.5, 6.4)),
            ((-11.0, 13.5, 7.6), (1.0, 4.0, 6.2)),
            ((6.0, -13.5, 8.0), (14.0, -4.5, 5.2)),
            ((18.0, 13.5, 11.2), (25.0, 3.5, 6.6)),
            ((29.5, -7.0, 12.8), (19.0, -2.0, 6.8)),
        ]
        for a, b in girders:
            mesh.beam(a, b, 0.38, iron, depth=0.46, sides=4)
        # fallen architrave / cornice blocks on the rubble
        blocks = [
            (-27.0, -10.5, 3.15, 3.2, 1.5, .9, .12, stone),
            (-25.2, 2.0, 2.9, 3.6, 1.4, .8, -.08, trim),
            (-4.0, 6.5, 5.2, 2.8, 1.2, .8, .2, stone),
            (8.0, -8.0, 4.9, 3.0, 1.5, .9, -.15, trim),
            (20.0, 7.0, 5.3, 3.4, 1.3, .8, .1, stone),
        ]
        for bx, by, bz, ln, wd, ht, ang, mat in blocks:
            ca, sa = math.cos(ang), math.sin(ang)
            corners = [(-ln / 2, -wd / 2), (ln / 2, -wd / 2), (ln / 2, wd / 2),
                       (-ln / 2, wd / 2)]
            lo = [(bx + ca * x - sa * y, by + sa * x + ca * y, bz)
                  for x, y in corners]
            hi = [(x, y, bz + ht) for x, y, _ in lo]
            mesh.prism(lo, hi, mat)
        # scattered fallen drums
        if lod == 0:
            drums = [
                (-26.0, -7.2, 4.4, 0.55, 2.4, 0.4),
                (-21.0, 0.5, 5.8, 0.58, 2.2, 1.1),
                (-12.5, -9.0, 5.2, 0.52, 2.6, 2.0),
                (-4.0, 8.5, 5.4, 0.56, 2.1, 0.8),
                (7.5, -2.5, 5.9, 0.54, 2.5, 1.5),
                (16.5, 7.2, 6.2, 0.58, 2.3, 2.4),
                (-18.0, 6.0, 4.1, 0.50, 2.0, -0.7),
            ]
            for dx, dy, dz, r, ln, ang in drums:
                ca, sa = math.cos(ang), math.sin(ang)
                mesh.beam((dx - ca * ln * 0.5, dy - sa * ln * 0.5, dz),
                          (dx + ca * ln * 0.5, dy + sa * ln * 0.5, dz + 0.35),
                          r * 2.0, trim, sides=8)


if __name__ == "__main__":
    export("royal-opera-house-valletta", SIZE, build, grade=(-31.68, 16.94))
