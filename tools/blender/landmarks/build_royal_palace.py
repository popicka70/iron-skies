"""Royal Palace, Bucharest — June 1944 (spec 0010, balkans-romania-1944).

The pinned Romania extract maps the whole palace/museum complex as
way/232472401 (building=civic, historic=castle, castle_type=palace, height=12,
Q3361220): 11,566 m2, oriented envelope 267.73 x 91.01 m at 131.406 deg, with
31 `building:part` outlines inside (roof heights 15.7, 16, 17.5 and 18 m, plus
4-5.7 m terraces).  The 1936-37 palace by Nicolae Nenciulescu fronts Calea
Victoriei with a main façade about 150 m long and several wings around an
interior courtyard (en.wikipedia "Royal Palace of Bucharest"; MNAR history).
The MNAR timeline is explicit for the period state: "1944 - During massive air
raids in April and August, about 80 heavy bombs hit the palace; the Știrbei wing
is partly destroyed."

June 1944 state: the April 1944 raid had already hit the complex, so the north
(Știrbei) wing is modelled partly ruined - standing scorched walls with a jagged
broken top, exposed floor slabs and charred beams, and no roof - while the Calea
Victoriei front, the west and east ranges stand roofed and intact.  The
24 August 1944 German retaliation bombing is later and is not modelled.  Plain
exterior, no crown or regime insignia.

Wave 34A model-only polish (no placement changes): the intact ranges gain
rusticated travertine plinths/ground storeys, giant engaged fluted pilasters,
recessed classical window bays with moulded and pedimented surrounds and deep
mullioned glazing, a bold projecting dentil cornice, articulated monumental
Calea Victoriei entrance portico/loggia, and stepped dark-slate hipped roofs
with skylight ridges and chimneys.  The ruined Știrbei north wing keeps its
1944 state and is deepened with fractured masonry, exposed slab/beam edges and
charred window holes.

Model: a 14 m deep perimeter range follows a simplified (3 m tolerance) copy of
the mapped ring; the front (south-west) range is 18 m, the other intact ranges
are 16 m, and the north range is the 11-12 m ruin.  The interior courtyard is
open.  A terrain-coloured slab buried 5 m below grade covers the mapped ring so
the plan comparison is honest (it never renders).

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 131.406 deg along the long axis.  GLO-90 samples 81.2-84.3 m over
the footprint (82.9 m at the centre).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_royal_palace.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (267.727, 91.01)
BASE = -5.0

# OSM way/232472401 simplified to 3 m in the envelope frame (CCW).
RING = [
    (-125.9, 28.5), (-131.2, -44.1), (-109.9, -44.3), (-109.6, -27.1),
    (-102.7, -27.7), (-102.2, -22.7), (-19.5, -28.9), (-20.0, -36.0),
    (59.6, -45.5), (60.0, -38.3), (66.6, -38.4), (67.0, -33.2),
    (70.4, -34.9), (75.5, -28.4), (89.5, 5.0), (101.4, -1.0),
    (97.2, -9.4), (106.3, -13.9), (105.7, -18.8), (118.8, -24.2),
    (131.2, -10.1), (128.0, -8.6), (133.9, 6.1), (80.5, 32.5),
    (63.0, -9.8), (53.9, -13.8), (39.7, -12.4), (40.3, -6.2),
    (-13.3, -1.6), (-13.8, -7.6), (-28.4, -6.3), (-36.4, 0.4),
    (-44.4, 43.8), (-51.1, 45.5),
]


def _rot(cx, cy, yaw_deg, lx, ly):
    r = math.radians(yaw_deg)
    c, s = math.cos(r), math.sin(r)
    return cx + lx * c - ly * s, cy + lx * s + ly * c


def _rbox(m, cx, cy, yaw_deg, w, l, z0, z1, mat, *, top_scale=1.0):
    hw, hl = w * 0.5, l * 0.5
    lo = [(*_rot(cx, cy, yaw_deg, dx * hw, dy * hl), z0)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    hi = [(*_rot(cx, cy, yaw_deg, dx * hw * top_scale, dy * hl * top_scale), z1)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.prism(lo, hi, mat)


def band_roof(m, corners, rise, mat, *, inset=0.18):
    a, b, c, d = corners
    r0 = ((a[0] + d[0]) / 2, (a[1] + d[1]) / 2, a[2] + rise)
    r1 = ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2, b[2] + rise)
    m.add([*corners, r0, r1],
          [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5)], mat)


def _frame(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    # outward normal (right of the edge for a CCW ring)
    return ux, uy, uy, -ux, math.degrees(math.atan2(dy, dx)), L


def _window(m, cx, cy, ux, uy, nx, ny, z0, w, h, glass, trim, dark, lod,
            *, pediment=None, surround=True):
    """Recessed classical window with moulded surround, glazing bars."""
    # dark glazing plane just outside the wall face
    quad = [(cx - ux * w / 2, cy - uy * w / 2, z0),
            (cx + ux * w / 2, cy + uy * w / 2, z0),
            (cx + ux * w / 2, cy + uy * w / 2, z0 + h),
            (cx - ux * w / 2, cy - uy * w / 2, z0 + h)]
    m.add([(x + nx * 0.02, y + ny * 0.02, z) for x, y, z in quad],
          [(0, 1, 2, 3)], glass)
    if not surround or lod >= 2:
        return
    t = 0.24 if lod == 0 else 0.30
    off = 0.10
    if lod == 1:
        # simplified sill + lintel only
        _rbox(m, cx + nx * off, cy + ny * off, math.degrees(math.atan2(uy, ux)),
              w + 2 * t, t * 1.5, z0 - t, z0, trim)
        _rbox(m, cx + nx * off, cy + ny * off, math.degrees(math.atan2(uy, ux)),
              w + 2 * t, t * 1.5, z0 + h, z0 + h + t, trim)
        return
    # jambs
    for s in (-1, 1):
        px, py = cx + ux * s * (w / 2 + t / 2), cy + uy * s * (w / 2 + t / 2)
        _rbox(m, px + nx * off, py + ny * off, math.degrees(math.atan2(uy, ux)),
              t, t * 1.3, z0 - t, z0 + h + t, trim)
    # sill and lintel
    _rbox(m, cx + nx * off, cy + ny * off, math.degrees(math.atan2(uy, ux)),
          w + 2 * t, t * 1.5, z0 - t, z0, trim)
    _rbox(m, cx + nx * off, cy + ny * off, math.degrees(math.atan2(uy, ux)),
          w + 2 * t, t * 1.5, z0 + h, z0 + h + t, trim)
    # single central mullion and transom over the glass
    _rbox(m, cx + nx * 0.13, cy + ny * 0.13,
          math.degrees(math.atan2(uy, ux)), 0.10, 0.14, z0, z0 + h, trim)
    _rbox(m, cx + nx * 0.13, cy + ny * 0.13,
          math.degrees(math.atan2(uy, ux)), w, 0.14, z0 + h * 0.55,
          z0 + h * 0.55 + 0.12, trim)
    if pediment:
        _rbox(m, cx + nx * 0.16, cy + ny * 0.16,
              math.degrees(math.atan2(uy, ux)), w + 2 * t, 0.22,
              z0 + h + t, z0 + h + t + 0.22, trim)
        _rbox(m, cx + nx * 0.22, cy + ny * 0.22,
              math.degrees(math.atan2(uy, ux)), w * 0.55, 0.30,
              z0 + h + t + 0.22, z0 + h + t + 0.72, trim,
              top_scale=0.35 if pediment == "tri" else 1.0)


def _pilaster(m, cx, cy, yaw, nx, ny, z0, z1, mat, trim, lod, *, w=1.05,
              depth=0.42):
    px, py = cx + nx * depth * 0.5, cy + ny * depth * 0.5
    _rbox(m, px, py, yaw, w * 1.30, depth * 1.25, z0, z0 + 0.75, trim)
    _rbox(m, px, py, yaw, w, depth, z0 + 0.75, z1 - 0.65, mat)
    if lod == 0:
        for f in (-0.30, 0.30):
            fx, fy = _rot(px, py, yaw, f * w, 0)
            _rbox(m, fx, fy, yaw, w * 0.09, depth * 1.05, z0 + 1.0, z1 - 0.9,
                  trim)
    _rbox(m, px, py, yaw, w * 1.10, depth * 1.10, z1 - 0.65, z1 - 0.34, trim,
          top_scale=1.05)
    _rbox(m, px, py, yaw, w * 1.36, depth * 1.28, z1 - 0.34, z1 - 0.06, trim)


def _dentils(m, a, b, nx, ny, z, yaw, L, trim, lod, *, depth=0.55):
    n = max(2, int(L // 3.0))
    for i in range(n):
        t = (i + 0.5) / n
        px = a[0] + (b[0] - a[0]) * t + nx * depth
        py = a[1] + (b[1] - a[1]) * t + ny * depth
        _rbox(m, px, py, yaw, 0.22, 0.30, z, z + 0.28, trim)


def _roof(m, a, b, nx, ny, ux, uy, L, depth, eave, rise, slate, trim, lod):
    """Hipped dark-slate roof with stepped seam ribs, ridge and skylights."""
    inset = 0.55
    x0, y0 = a[0] - nx * inset, a[1] - ny * inset
    x1, y1 = b[0] - nx * inset, b[1] - ny * inset
    x0i, y0i = a[0] - nx * (depth - inset), a[1] - ny * (depth - inset)
    x1i, y1i = b[0] - nx * (depth - inset), b[1] - ny * (depth - inset)
    corners = [(x0, y0, eave), (x1, y1, eave), (x1i, y1i, eave),
               (x0i, y0i, eave)]
    band_roof(m, corners, rise, slate)
    # ridge line (depth midpoint)
    rx0, ry0 = (x0 + x0i) / 2, (y0 + y0i) / 2
    rx1, ry1 = (x1 + x1i) / 2, (y1 + y1i) / 2
    # stepped fascia under the eave
    if lod < 2:
        _rbox(m, (x0 + x1) / 2, (y0 + y1) / 2, math.degrees(math.atan2(uy, ux)),
              L - 1.0, 0.42, eave - 0.52, eave - 0.14, slate)
    if lod == 0:
        # standing-seam ribs up the pitch
        n = max(3, int(L // 6.0))
        for i in range(n + 1):
            t = i / n
            px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            qx, qy = rx0 + (rx1 - rx0) * t, ry0 + (ry1 - ry0) * t
            m.beam((px, py, eave + 0.02), (qx, qy, eave + rise - 0.06), 0.10,
                   trim, depth=0.10)
        # skylight ridges on the slope
        for f in (0.3, 0.5, 0.7):
            px = x0 + (rx0 - x0) * f + ux * L * 0.18
            py = y0 + (ry0 - y0) * f + uy * L * 0.18
            _rbox(m, px, py, math.degrees(math.atan2(uy, ux)), 3.2, 1.0,
                  eave + rise * f + 0.05, eave + rise * f + 0.22, trim)
    # ridge cap
    _rbox(m, (rx0 + rx1) / 2, (ry0 + ry1) / 2,
          math.degrees(math.atan2(uy, ux)), math.hypot(rx1 - rx0, ry1 - ry0) * 0.72,
          0.55, eave + rise - 0.08, eave + rise + 0.12, trim)


def _ruin_top(m, a, b, nx, ny, yaw, L, depth, height, wall, scorch, dark, trim,
              lod):
    """Jagged broken crest with fractured masonry above the standing stump."""
    n = max(4, int(L // 3.4)) if lod == 0 else 2
    for i in range(n):
        t = (i + 0.5) / n
        px = a[0] + (b[0] - a[0]) * t + nx * 0.1
        py = a[1] + (b[1] - a[1]) * t + ny * 0.1
        hh = height + 1.1 * math.sin(i * 1.9) + 0.55 * math.cos(i * 2.7)
        if hh < height - 1.2:
            hh = height - 1.2
        _rbox(m, px, py, yaw, 1.5 + 0.5 * math.sin(i * 1.3), 1.5,
              height - 0.8, hh, wall if i % 2 else scorch)
    # exposed floor-slab edges / charred beams on the courtyard face
    if lod < 2:
        for f in (0.18, 0.42, 0.68, 0.88):
            px = a[0] + (b[0] - a[0]) * f - nx * (depth + 1.3)
            py = a[1] + (b[1] - a[1]) * f - ny * (depth + 1.3)
            _rbox(m, px, py, yaw, 2.6, 3.4, height - 3.0, height - 2.6, wall)
            _rbox(m, px - nx * 1.2, py - ny * 1.2, yaw, 5.0, 0.40,
                  height - 1.6, height - 1.22, scorch)
        # charred window holes on the ruined outer wall
        nw = max(2, int(L // 7.0))
        for i in range(nw):
            t = (i + 0.5) / nw
            px = a[0] + (b[0] - a[0]) * t
            py = a[1] + (b[1] - a[1]) * t
            _window(m, px, py, (b[0] - a[0]) / L, (b[1] - a[1]) / L, nx, ny,
                    3.4, 1.7, 3.2, dark, scorch, dark, lod, surround=False)
            _rbox(m, px + nx * 0.06, py + ny * 0.06, yaw, 2.1, 0.16,
                  6.4, 6.52, scorch)


def edge_band(m, a, b, depth, height, wall, roof, *, ruined=False, front=False,
              lod=0, mats=None):
    stone, trim, glass, dark, slate, scorch, ruin, rust = (
        mats["stone"], mats["trim"], mats["glass"], mats["dark"], mats["roof"],
        mats["scorch"], mats["ruin"], mats["rust"])
    ux, uy, nx, ny, yaw, L = _frame(a, b)
    if L < 2.0:
        return
    ix, iy = -uy, ux          # inward normal for a CCW ring
    outer = [(a[0], a[1]), (b[0], b[1])]
    inner = [(b[0] + ix * depth, b[1] + iy * depth),
             (a[0] + ix * depth, a[1] + iy * depth)]
    lo = [(x, y, 0.0) for x, y in outer + inner]
    hi = [(x, y, height) for x, y in outer + inner]
    m.prism(lo, hi, ruin if ruined else wall)
    if ruined and lod < 2:
        # scorched upper band on the standing ruin wall
        _rbox(m, (a[0] + b[0]) / 2 + nx * 0.04,
              (a[1] + b[1]) / 2 + ny * 0.04, yaw, L, 0.14,
              height - 3.6, height - 0.6, scorch)

    # rusticated plinth/ground storey band on the outer face
    if lod < 2:
        _rbox(m, (a[0] + b[0]) / 2 + nx * 0.08, (a[1] + b[1]) / 2 + ny * 0.08, yaw,
              L, 0.22, 0.0, 4.8, rust)
        for i in range(4):
            z = 0.5 + i * 1.1
            _rbox(m, (a[0] + b[0]) / 2 + nx * 0.13, (a[1] + b[1]) / 2 + ny * 0.13,
                  yaw, L, 0.18, z, z + 0.20, trim)

    if ruined:
        _ruin_top(m, a, b, nx, ny, yaw, L, depth, height, ruin, scorch, dark,
                  trim, lod)
        return

    # string courses
    if lod < 2:
        for z in ((4.9, 10.8) if height > 17.0 else (4.9, 10.6)):
            _rbox(m, (a[0] + b[0]) / 2 + nx * 0.10, (a[1] + b[1]) / 2 + ny * 0.10,
                  yaw, L, 0.24, z, z + 0.32, trim)
        if front:
            _rbox(m, (a[0] + b[0]) / 2 + nx * 0.12,
                  (a[1] + b[1]) / 2 + ny * 0.12, yaw, L, 0.30, 13.4, 13.9, trim)

    # windows on the outer face
    if lod < 2 and L > 5.0:
        n_bays = max(1, int(L // 5.6))
        bay = L / n_bays
        w = min(1.9, bay * 0.36)
        storeys = ((2.0, 2.9, None), (6.4, 3.0, "seg" if front else None)) \
            if front else ((2.2, 2.8, None), (6.8, 2.8, None))
        for i in range(n_bays):
            t = (i + 0.5) / n_bays
            px, py = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            for k, (zs, hz, ped) in enumerate(storeys):
                if zs + hz > height - 1.4:
                    continue
                _window(m, px, py, ux, uy, nx, ny, zs, w, hz, glass, trim, dark,
                        lod if front else max(lod, 1),
                        pediment=ped if k == 1 else None)

        if lod == 0 and L > 30.0:
            # giant-order fluted pilasters on the bay divisions
            for i in range(n_bays + 1):
                t = i / n_bays
                px = a[0] + (b[0] - a[0]) * t
                py = a[1] + (b[1] - a[1]) * t
                _pilaster(m, px, py, yaw, nx, ny, 4.9, height - 1.8, stone, trim,
                          lod, w=0.95 if front else 0.80, depth=0.40)

    # bold projecting dentil cornice + parapet
    ex = (a[0] + b[0]) / 2 + nx * 0.24
    ey = (a[1] + b[1]) / 2 + ny * 0.24
    if lod < 2:
        _rbox(m, ex, ey, yaw, L, 0.72, height - 1.5, height - 1.1, trim)
        _rbox(m, ex + nx * 0.06, ey + ny * 0.06, yaw, L, 0.86, height - 1.1,
              height - 0.72, stone)
        _rbox(m, ex + nx * 0.10, ey + ny * 0.10, yaw, L, 0.98, height - 0.72,
              height - 0.36, trim)
    else:
        _rbox(m, ex, ey, yaw, L, 0.78, height - 1.3, height - 0.6, trim)
    if lod == 0 and L > 18.0:
        _dentils(m, a, b, nx, ny, height - 1.06, yaw, L, trim, lod, depth=0.62)
    _rbox(m, ex, ey, yaw, L, 0.55, height - 0.36, height, stone)

    # roof set back behind the parapet
    _roof(m, a, b, nx, ny, ux, uy, L, depth, height - 0.35, 2.1, slate, trim, lod)

    if lod == 0 and L > 14:
        # chimneys
        for f in (0.25, 0.62, 0.85):
            px = a[0] + (b[0] - a[0]) * f - nx * (depth * 0.35)
            py = a[1] + (b[1] - a[1]) * f - ny * (depth * 0.35)
            _rbox(m, px, py, yaw, 1.0, 1.0, height + 0.6, height + 2.0, rust)


def build(m, lod):
    stone = material("palace_stone", (0.32, 0.285, 0.225), 0.90, double_sided=True)
    trim = material("palace_trim", (0.40, 0.365, 0.29), 0.86, double_sided=True)
    rust = material("palace_rustication", (0.27, 0.24, 0.185), 0.93,
                    double_sided=True)
    glass = material("palace_glass", (0.05, 0.05, 0.055), 0.5, 0.1)
    dark = material("palace_dark", (0.035, 0.032, 0.030), 0.95, double_sided=True)
    roof = material("palace_roof", (0.085, 0.082, 0.080), 0.92, double_sided=True)
    ruin = material("palace_ruin", (0.33, 0.30, 0.24), 0.96)
    scorch = material("palace_scorch", (0.11, 0.095, 0.08), 0.97)
    ground = material("palace_ground", (0.26, 0.25, 0.20), 1.0)
    mats = {"stone": stone, "trim": trim, "glass": glass, "dark": dark,
            "roof": roof, "ruin": ruin, "scorch": scorch, "rust": rust}

    # Hidden plan slab over the mapped complex (5 m below grade).
    m.prism([(x, y, BASE) for x, y in RING], [(x, y, -1.2) for x, y in RING],
            ground)

    front_edges = []
    for i, a in enumerate(RING):
        b = RING[(i + 1) % len(RING)]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        # outward normal (right of the edge for a CCW ring)
        ox, oy = dy / length, -dx / length
        ruined = my > 22.0 and oy > 0.0 and length > 6.0
        front = my < -20.0 and oy < 0.0 and length > 40.0
        if front:
            front_edges.append((a, b))
            edge_band(m, a, b, 15.0, 18.0, stone, roof, front=True, lod=lod,
                      mats=mats)
        else:
            edge_band(m, a, b, 14.0, 12.0 if ruined else 16.0, stone, roof,
                      ruined=ruined, lod=lod, mats=mats)

    # Front range detail: central projecting monumental entrance portico/loggia.
    ea, eb = (-20.0, -36.0), (59.6, -45.5)
    ex, ey = eb[0] - ea[0], eb[1] - ea[1]
    el = math.hypot(ex, ey)
    ux, uy = ex / el, ey / el
    ox, oy = uy, -ux
    mx, my = (ea[0] + eb[0]) / 2, (ea[1] + eb[1]) / 2
    corners = []
    for du, do in ((-17.0, 3.0), (17.0, 3.0), (17.0, -6.0), (-17.0, -6.0)):
        corners.append((mx + ux * du + ox * do, my + uy * du + oy * do))
    m.prism([(x, y, 0.0) for x, y in corners],
            [(x, y, 18.0) for x, y in corners], stone)
    m.prism([(x, y, 17.0) for x, y in
             [(mx + ux * du + ox * do, my + uy * du + oy * do)
              for du, do in ((-17.5, 3.3), (17.5, 3.3), (17.5, -6.3),
                             (-17.5, -6.3))]],
            [(x, y, 18.2) for x, y in
             [(mx + ux * du + ox * do, my + uy * du + oy * do)
              for du, do in ((-17.5, 3.3), (17.5, 3.3), (17.5, -6.3),
                             (-17.5, -6.3))]], trim)
    m.prism([(x, y, 18.2) for x, y in
             [(mx + ux * du + ox * do, my + uy * du + oy * do)
              for du, do in ((-15.0, 3.0), (15.0, 3.0), (15.0, -6.0),
                             (-15.0, -6.0))]],
            [(x, y, 19.2) for x, y in
             [(mx + ux * du + ox * do, my + uy * du + oy * do)
              for du, do in ((-15.0, 3.0), (15.0, 3.0), (15.0, -6.0),
                             (-15.0, -6.0))]], stone)
    if lod < 2:
        # recessed loggia behind a six-column giant portico
        _rbox(m, mx + ox * 2.15, my + oy * 2.15, math.degrees(math.atan2(uy, ux)),
              28.0, 0.30, 1.0, 13.6, dark)
        for i in range(6):
            t = (i + 0.5) / 6.0
            px = mx + ux * (t - 0.5) * 26.0 + ox * 3.05
            py = my + uy * (t - 0.5) * 26.0 + oy * 3.05
            _pilaster(m, px, py, math.degrees(math.atan2(uy, ux)), ox, oy,
                      2.2, 13.4, trim, trim, lod, w=1.15, depth=0.55)
        # entablature over the portico
        _rbox(m, mx + ox * 3.15, my + oy * 3.15,
              math.degrees(math.atan2(uy, ux)), 28.0, 1.1, 13.4, 14.4, trim)
        _rbox(m, mx + ox * 3.2, my + oy * 3.2,
              math.degrees(math.atan2(uy, ux)), 29.0, 1.3, 14.4, 15.0, stone)
        # doors and flanking ground windows in the loggia
        for i in range(4):
            t = (i + 0.5) / 4.0
            px = mx + ux * (t - 0.5) * 26.0 + ox * 3.10
            py = my + uy * (t - 0.5) * 26.0 + oy * 3.10
            _rbox(m, px, py, math.degrees(math.atan2(uy, ux)), 2.2, 0.2, 2.4,
                  5.8, glass)
            _rbox(m, px, py, math.degrees(math.atan2(uy, ux)), 2.6, 0.28, 5.8,
                  6.1, trim)
    if lod == 0:
        for i in range(5):
            t = (i + 0.5) / 5.0
            px = mx + ux * (t - 0.5) * 30.0 + ox * 3.05
            py = my + uy * (t - 0.5) * 30.0 + oy * 3.05
            m.beam((px, py, 3.0), (px, py, 13.0), 1.1, trim, depth=0.5)
        for i in range(4):
            t = (i + 0.5) / 4.0
            px = mx + ux * (t - 0.5) * 26.0 + ox * 3.08
            py = my + uy * (t - 0.5) * 26.0 + oy * 3.08
            m.beam((px, py, 2.4), (px, py, 5.8), 2.2, glass, depth=0.2)
            m.beam((px, py, 7.4), (px, py, 11.2), 2.2, glass, depth=0.2)

    # Ruined north wing: dark open interior floor is implied by the missing roof;
    # add a few rubble humps along the broken wall line.
    if lod == 0:
        for k in range(6):
            px = -90.0 + k * 9.0
            m.block(px, 36.0, 0.0, 5.0, 3.0, 1.2, ruin)


if __name__ == "__main__":
    export("royal-palace", SIZE, build, grade=(0.0, 0.0))
