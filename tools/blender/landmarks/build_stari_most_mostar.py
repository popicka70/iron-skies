"""Stari Most (Old Bridge) and Bridgehead Towers, Mostar - mid-1944 state (spec 0010, yugoslavia-nw-1944).

1566 Ottoman single-span humpback limestone arch bridge over the Neretva River
by Mimar Hayruddin (pupil of Mimar Sinan), built of pale local tenelija
limestone: ~28.7-30 m single arch span, 4.0 m deck width, ~12 m arch rise
(~20-24 m above summer Neretva water), flanked by the fortified Ottoman bridge-
keeper (mostari) towers: Kula Halebija on the west bank (way/631223415) and the
massive D-shaped Kula Tara gunpowder tower on the east bank (way/373403619) plus
the small round Kula Herceguša (way/1181449075).

Mid-1944 state:
- Completely intact (survived WWII prior to its November 1993 destruction); plain
  weathered Ottoman stone architecture with no flags, banners or modern signs.

Round 31 (wave 31A, model-only): the luminous ivory-buff tenelija arch now carries
an individual ashlar voussoir ring and projecting cornice ribs on both faces; the
thin flat-topped parapet slabs gain jointed blocks and coping; the steep humpback
roadway gains transverse cobble ribs; the Neretva gorge abutments/piers are carved
as rough rock down to -16 m; and both bridgehead towers gain stone string courses,
deeply recessed arched embrasures, corbelled machicolation, timber gatehouse
galleries, hipped/conical dark-slate roofs with ribs and finials, plus gate arches
and a D-shaped Kula Tara drum.  Colour-only PBR, 0 textures.

OSM anchor: way/444333266 (man_made=bridge, Stari most) in
bosnia-herzegovina-261204.osm.pbf (193.6 m2, oriented envelope 51.220 x 8.019 m,
long edge bearing 66.4226 deg; +X ENE toward Kula Tara / east bank, -X WSW
toward Kula Halebija / west bank).
Height source: dinarides-1944 (50 m mountain patch, wins over 30 m tiles at
Mostar; H0 = 47.85 m MSL at centre, rising to 53-59 m MSL on the east slope at
x = +25..+45 m while the 50 m DEM smooths the narrow Neretva gorge). Bridge
abutments and piers extend to BASE = -16.0 m to seat cleanly into the carved
Neretva channel; arch springing sits at z = +3.5 m with crown at z = +16.5 m
so the iconic humpback arch reads clearly above the river and meets the rising
east bank slope cleanly.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (51.220, 8.019)
BASE = -16.0


def _rot(cx: float, cy: float, ang: float, lx: float, ly: float) -> tuple[float, float]:
    c, s = math.cos(ang), math.sin(ang)
    return (cx + lx * c - ly * s, cy + lx * s + ly * c)


def _deck_xy(s: float) -> tuple[float, float]:
    """Exact bridge deck centreline tracing way/444333266 (-24.5..+24.8 m)."""
    if s <= 9.4:
        # Main arch & west approach: (-24.5, 1.0) -> (-20.0, 1.8) -> (9.4, -2.2)
        if s <= -20.0:
            t = (s - (-24.5)) / 4.5
            return (s, 0.2 + 1.6 * t)
        t = (s - (-20.0)) / 29.4
        return (s, 1.8 - 4.0 * t)
    # East bank approach ramp turning ENE: (9.4, -2.2) -> (24.8, 0.6)
    t = (s - 9.4) / 15.4
    return (s, -2.2 + 2.8 * t)


def _arch_outline(w, h, n_arc=5):
    r = w * 0.5
    spring = max(0.05, h - r)
    pts = [(-r, 0.0), (r, 0.0), (r, spring)]
    for i in range(1, n_arc):
        a = math.pi * i / n_arc
        pts.append((r * math.cos(a), spring + r * math.sin(a)))
    pts.append((-r, spring))
    return pts


def _oriented_prism(m, inner, outer, t, n, mat):
    rn = (t[1], -t[0])
    if (rn[0] * n[0] + rn[1] * n[1]) > 0:
        m.prism(outer, inner, mat)
    else:
        m.prism(inner, outer, mat)


def _arch_window(m, x, y, z0, w, h, trim, dark, lod, *, t, n, out=0.0):
    pts = _arch_outline(w, h, 5 if lod == 0 else 4)
    inner = [(x + t[0] * u + n[0] * (out - 0.20), y + t[1] * u + n[1] * (out - 0.20),
              z0 + z) for u, z in pts]
    outer = [(x + t[0] * u + n[0] * (out + 0.02), y + t[1] * u + n[1] * (out + 0.02),
              z0 + z) for u, z in pts]
    _oriented_prism(m, inner, outer, t, n, trim)
    inner = [(x + t[0] * u + n[0] * (out - 0.15), y + t[1] * u + n[1] * (out - 0.15),
              z0 + z) for u, z in pts]
    outer = [(x + t[0] * u + n[0] * (out + 0.09), y + t[1] * u + n[1] * (out + 0.09),
              z0 + z) for u, z in pts]
    _oriented_prism(m, inner, outer, t, n, dark)
    if lod == 0:
        # Keystone and sill.
        kx = x + n[0] * (out + 0.07)
        ky = y + n[1] * (out + 0.07)
        m.beam((kx - t[0] * 0.13, ky - t[1] * 0.13, z0 + h - 0.10),
               (kx + t[0] * 0.13, ky + t[1] * 0.13, z0 + h - 0.10),
               0.24, trim, depth=0.30)
        sx = x + n[0] * (out + 0.02)
        sy = y + n[1] * (out + 0.02)
        m.beam((sx - t[0] * (w * 0.5 + 0.22), sy - t[1] * (w * 0.5 + 0.22), z0 - 0.14),
               (sx + t[0] * (w * 0.5 + 0.22), sy + t[1] * (w * 0.5 + 0.22), z0 - 0.14),
               0.26, trim, depth=0.20)


def _build_arch_bridge(m, mats, lod: int):
    """Mimar Hayruddin's iconic slender pointed-humpback limestone arch over the Neretva."""
    stone = mats["tenelija"]
    trim = mats["stone_trim"]
    dark = mats["cliff_stone"]
    paving = mats["paving"]
    hw = 2.08  # 4.16 m total bridge width

    # Arch spans s = -18.5 .. +9.3 (27.8 m clear span on straight river segment)
    s_a, s_b = -18.5, 9.3
    s_mid = 0.5 * (s_a + s_b)
    half_span = 0.5 * (s_b - s_a)  # 13.9 m
    z_spring = 3.2
    z_intrados_crown = 14.8
    z_deck_end = 11.4
    z_deck_crown = 16.4  # steep Ottoman humpback pitched deck peaking at crown!

    def deck_z(s: float) -> float:
        u = min(1.0, abs(s - s_mid) / half_span)
        # Characteristic crisp double-pitched Ottoman camelback profile
        return z_deck_crown - (z_deck_crown - z_deck_end) * (u ** 1.15)

    def intrados_z(s: float) -> float:
        u = min(1.0, abs(s - s_mid) / half_span)
        # Slightly pointed semicircular stone arch vault
        arc = math.sqrt(max(0.0, 1.0 - u * u))
        pointed = 1.0 - u ** 1.65
        return z_spring + (z_intrados_crown - z_spring) * (0.72 * arc + 0.28 * pointed)

    segs = (24, 14, 8)[lod]
    ss = [s_a + (s_b - s_a) * i / segs for i in range(segs + 1)]
    for i in range(segs):
        s0, s1 = ss[i], ss[i + 1]
        x0, y0 = _deck_xy(s0)
        x1, y1 = _deck_xy(s1)
        dx, dy = x1 - x0, y1 - y0
        dl = math.hypot(dx, dy)
        nx, ny = -dy / dl, dx / dl

        zi0, zi1 = intrados_z(s0), intrados_z(s1)
        zd0, zd1 = deck_z(s0), deck_z(s1)
        # Main spandrel + arch vault slice
        lo = [
            (x0 - nx * hw, y0 - ny * hw, zi0),
            (x1 - nx * hw, y1 - ny * hw, zi1),
            (x1 + nx * hw, y1 + ny * hw, zi1),
            (x0 + nx * hw, y0 + ny * hw, zi0),
        ]
        hi = [
            (x0 - nx * hw, y0 - ny * hw, zd0),
            (x1 - nx * hw, y1 - ny * hw, zd1),
            (x1 + nx * hw, y1 + ny * hw, zd1),
            (x0 + nx * hw, y0 + ny * hw, zd0),
        ]
        m.prism(lo, hi, stone)

        # Individual ashlar voussoirs of the arch ring on both faces.
        if lod == 0:
            for side in (-1, 1):
                tx, ty = dx / dl, dy / dl
                ax = 0.5 * (x0 + x1) + side * nx * (hw + 0.06)
                ay = 0.5 * (y0 + y1) + side * ny * (hw + 0.06)
                a = (ax - tx * dl * 0.36, ay - ty * dl * 0.36,
                     zi0 + (zi1 - zi0) * 0.5 + 0.40)
                b = (ax + tx * dl * 0.36, ay + ty * dl * 0.36,
                     zi0 + (zi1 - zi0) * 0.5 + 0.40)
                m.beam(a, b, 0.34, trim, depth=0.62, sides=4)
        # Projecting stone cornice ribs along the deck edge.
        if lod < 2:
            for side in (-1, 1):
                ox0, oy0 = x0 + side * nx * (hw + 0.16), y0 + side * ny * (hw + 0.16)
                ox1, oy1 = x1 + side * nx * (hw + 0.16), y1 + side * ny * (hw + 0.16)
                m.beam((ox0, oy0, zi0 + 0.10), (ox1, oy1, zi1 + 0.10), 0.26,
                       trim, depth=0.30, sides=4)
                m.beam((ox0, oy0, zd0 - 0.22), (ox1, oy1, zd1 - 0.22), 0.30,
                       trim, depth=0.30, sides=4)
        # Thin flat-topped tenelija parapet slabs with a moulded coping.
        for side in (-1, 1):
            px0, py0 = x0 + side * nx * (hw - 0.14), y0 + side * ny * (hw - 0.14)
            px1, py1 = x1 + side * nx * (hw - 0.14), y1 + side * ny * (hw - 0.14)
            m.beam((px0, py0, zd0 + 0.58), (px1, py1, zd1 + 0.58), 0.26, trim,
                   depth=1.06, sides=4)
            m.beam((px0, py0, zd0 + 1.12), (px1, py1, zd1 + 1.12), 0.36, trim,
                   depth=0.16, sides=4)
        # Cobblestone deck ribbon with transverse ribs.
        m.add([
            (x0 - nx * (hw - 0.25), y0 - ny * (hw - 0.25), zd0 + 0.04),
            (x1 - nx * (hw - 0.25), y1 - ny * (hw - 0.25), zd1 + 0.04),
            (x1 + nx * (hw - 0.25), y1 + ny * (hw - 0.25), zd1 + 0.04),
            (x0 + nx * (hw - 0.25), y0 + ny * (hw - 0.25), zd0 + 0.04),
        ], [(0, 1, 2, 3)], paving)
        if lod == 0:
            for t in (0.25, 0.5, 0.75):
                sx = x0 + dx * t
                sy = y0 + dy * t
                sz = zd0 + (zd1 - zd0) * t + 0.07
                a = (sx - nx * (hw - 0.30), sy - ny * (hw - 0.30), sz)
                b = (sx + nx * (hw - 0.30), sy + ny * (hw - 0.30), sz)
                m.beam(a, b, 0.14, paving, depth=0.06, sides=4)

    # Massive battered stone bridge abutments plunging into the Neretva canyon bedrock
    w_pts = [(-25.0, -3.2), (-17.5, -2.2), (-17.5, 4.0), (-24.5, 3.8)]
    m.prism([(x, y, BASE) for x, y in w_pts],
            [(x, y, z_deck_end + 0.2) for x, y in w_pts], dark)
    e_pts = [(9.5, -4.0), (25.5, -1.6), (24.5, 2.7), (9.5, 0.2)]
    m.prism([(x, y, BASE) for x, y in e_pts],
            [(x, y, z_deck_end + 0.4) for x, y in e_pts], dark)
    # Rough rock facing on the canyon abutments and a pointed cutwater.
    if lod <= 1:
        for zc in (BASE + 1.2, BASE + 3.8, BASE + 6.4):
            for bx, by in ((-24.7, -0.8), (-22.2, -2.8), (-19.2, -1.0),
                           (-20.6, 3.2), (12.0, -1.6), (17.0, -0.6),
                           (22.0, 0.4)):
                m.block(bx, by, zc, 1.7, 1.4, 1.2, dark)
        m.prism([(-22.2, -3.4, BASE + 0.4), (-19.2, -3.0, BASE + 0.4),
                 (-21.2, -5.0, BASE + 0.4)],
                [(-22.1, -3.2, z_deck_end - 0.9), (-19.4, -2.9, z_deck_end - 0.9),
                 (-21.0, -4.6, z_deck_end - 0.9)], dark)
    # Parapet walls along east approach ramp
    for (p0, p1) in (((9.5, -3.7), (25.2, -1.4)), ((9.5, 0.0), (24.2, 2.5))):
        m.beam((p0[0], p0[1], z_deck_end + 1.0), (p1[0], p1[1], z_deck_end + 1.0),
               0.38, trim, depth=1.2, sides=4)


def _tower_faces(pts):
    """Yield (centre, tangent, outward normal) for each polygon edge."""
    area = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        area += x0 * y1 - x1 * y0
    ccw = list(pts) if area >= 0 else list(reversed(pts))
    for i in range(len(ccw)):
        x0, y0 = ccw[i]
        x1, y1 = ccw[(i + 1) % len(ccw)]
        ex, ey = x1 - x0, y1 - y0
        L = math.hypot(ex, ey)
        if L < 0.6:
            continue
        t = (ex / L, ey / L)
        n = (ey / L, -ex / L)
        yield (0.5 * (x0 + x1), 0.5 * (y0 + y1)), t, n, L


def _hipped_tower(m, cx: float, cy: float, w: float, l: float, ang: float,
                  z0: float, z_wall: float, z_roof: float,
                  mat_wall, mat_roof, mat_trim, mat_win, lod: int,
                  *, galleries=True, embrasures=True, roof='hip'):
    hw, hl = 0.5 * w, 0.5 * l
    pts = [_rot(cx, cy, ang, x, y) for x, y in ((-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl))]
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z_wall) for x, y in pts], mat_wall)

    # String courses and a battered plinth.
    if lod <= 1:
        for zc in (z0 + 1.2, z0 + 4.0, z_wall - 3.2):
            if zc <= z0 + 0.5:
                continue
            pe = [_rot(cx, cy, ang, x, y) for x, y in
                  ((-hw - 0.06, -hl - 0.06), (hw + 0.06, -hl - 0.06),
                   (hw + 0.06, hl + 0.06), (-hw - 0.06, hl + 0.06))]
            m.prism([(x, y, zc) for x, y in pe],
                    [(x, y, zc + 0.22) for x, y in pe], mat_trim)

    # Projecting stone eave cornice.
    pe = [_rot(cx, cy, ang, x, y) for x, y in ((-hw - 0.32, -hl - 0.32), (hw + 0.32, -hl - 0.32),
                                               (hw + 0.32, hl + 0.32), (-hw - 0.32, hl + 0.32))]
    m.prism([(x, y, z_wall - 0.45) for x, y in pe],
            [(x, y, z_wall + 0.18) for x, y in pe], mat_trim)

    # Deeply recessed arched embrasures on each face.
    if embrasures and lod <= 1:
        for (mcx, mcy), t, n, L in _tower_faces(pts):
            for k, zc in enumerate((z_wall - 6.0, z_wall - 2.6)):
                if zc < z0 + 4.0:
                    continue
                off = 0.02
                _arch_window(m, mcx + n[0] * off, mcy + n[1] * off, zc, 0.72,
                             1.55, mat_trim, mat_win, lod, t=t, n=n)

    # Timber gatehouse gallery under the eaves on two faces.
    if galleries and lod == 0:
        for idx, ((mcx, mcy), t, n, L) in enumerate(_tower_faces(pts)):
            if idx % 2 == 1:
                continue
            proj = 0.85
            # Corbel brackets and a boarded gallery floor.
            n_cb = max(2, int(L // 1.5))
            for k in range(n_cb):
                u = (k + 0.5) / n_cb * L - L * 0.5
                px = mcx + t[0] * u + n[0] * (0.02)
                py = mcy + t[1] * u + n[1] * (0.02)
                m.beam((px, py, z_wall - 1.6), (px + n[0] * proj, py + n[1] * proj,
                                               z_wall - 0.55),
                       0.18, mat_roof, depth=0.22, sides=4)
            for zc, hh in ((z_wall - 0.45, 0.22), (z_wall + 0.55, 0.55),
                           (z_wall + 1.10, 0.16)):
                a = (mcx - t[0] * L * 0.34 + n[0] * proj,
                     mcy - t[1] * L * 0.34 + n[1] * proj)
                b = (mcx + t[0] * L * 0.34 + n[0] * proj,
                     mcy + t[1] * L * 0.34 + n[1] * proj)
                m.beam((a[0], a[1], zc + hh * 0.5), (b[0], b[1], zc + hh * 0.5),
                       0.14, mat_roof, depth=hh, sides=4)

    # Hipped / conical slab roof with ribs and a finial.
    ri = max(0.2, hw * 0.25)
    rl = max(0.2, hl * 0.25)
    if roof == 'conical':
        r_hi = [_rot(cx, cy, ang, x, y) for x, y in ((-0.05, -0.05), (0.05, -0.05),
                                                     (0.05, 0.05), (-0.05, 0.05))]
    else:
        r_hi = [_rot(cx, cy, ang, x, y) for x, y in ((-ri, -rl), (ri, -rl), (ri, rl), (-ri, rl))]
    m.prism([(x, y, z_wall + 0.15) for x, y in pe],
            [(x, y, z_roof) for x, y in r_hi], mat_roof)
    if lod == 0:
        # Roof edge boards, arris ribs and a small stone/iron finial.
        for a, b in zip(pe, pe[1:] + pe[:1]):
            m.beam((a[0], a[1], z_wall + 0.20), (b[0], b[1], z_wall + 0.20),
                   0.16, mat_trim, depth=0.20, sides=4)
        rc = (_rot(cx, cy, ang, 0.0, 0.0))
        for a in pe:
            m.beam((a[0], a[1], z_wall + 0.22), (rc[0], rc[1], z_roof - 0.1),
                   0.09, mat_roof, depth=0.09, sides=4)
        m.beam((rc[0], rc[1], z_roof - 0.1), (rc[0], rc[1], z_roof + 1.6),
               0.10, mat_trim, depth=0.10, sides=5)

    # Small dark windows on the lower wall.
    if lod < 2:
        for side in range(4):
            a, b = pts[side], pts[(side + 1) % 4]
            ex, ey = b[0] - a[0], b[1] - a[1]
            el = math.hypot(ex, ey)
            tx, ty = ex / el, ey / el
            nx, ny = ty, -tx
            mx, my = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
            for wz in (z_wall - 8.4,):
                if wz < z0 + 5.0:
                    continue
                for off in (-1.4, 1.4) if el > 7.5 else (0.0,):
                    wx, wy = mx + nx * 0.08 + tx * off, my + ny * 0.08 + ty * off
                    m.add([
                        (wx - tx * 0.48, wy - ty * 0.48, wz),
                        (wx + tx * 0.48, wy + ty * 0.48, wz),
                        (wx + tx * 0.48, wy + ty * 0.48, wz + 1.35),
                        (wx - tx * 0.48, wy - ty * 0.48, wz + 1.35),
                    ], [(0, 1, 2, 3)], mat_win)


def _build_towers(m, mats, lod: int):
    """Kula Halebija (west bank), Kula Tara (east bank), bridgehead gatehouses & Kula Herceguša."""
    wall = mats["tower_stone"]
    dark = mats["cliff_stone"]
    trim = mats["stone_trim"]
    roof = mats["slab_roof"]
    void = mats["void"]

    # 1. Kula Halebija (west bank, way/631223415)
    _hipped_tower(m, -25.8, 1.8, 9.2, 10.6, math.radians(-10), BASE, 16.5, 20.8,
                  wall, roof, trim, void, lod)
    _hipped_tower(m, -33.5, 5.8, 12.2, 13.8, math.radians(-12), BASE, 23.8, 29.4,
                  wall, roof, trim, void, lod)
    # Semicircular outer NW defensive bastion of Halebija with a conical slate cap.
    segs = (14, 10, 6)[lod]
    section(m, -37.2, 6.2, [(BASE, 6.4), (0.0, 6.0), (20.2, 5.8)], dark, segs)
    if lod <= 1:
        section(m, -37.2, 6.2, [(19.6, 6.0), (20.2, 6.5), (20.8, 6.0)], trim, segs)
        for k in range(6):
            a = k * math.tau / 6
            ca, sa = math.cos(a), math.sin(a)
            _arch_window(m, -37.2 + 6.05 * ca, 6.2 + 6.05 * sa, 13.0, 0.7, 1.5,
                         trim, void, lod, t=(-sa, ca), n=(ca, sa))
    section(m, -37.2, 6.2, [(20.4, 6.2), (22.6, 4.4), (24.6, 0.3)], roof, segs)
    if lod == 0:
        for k in range(8):
            a = k * math.tau / 8
            ca, sa = math.cos(a), math.sin(a)
            m.beam((-37.2 + 6.1 * ca, 6.2 + 6.1 * sa, 20.5),
                   (-37.2 + 0.4 * ca, 6.2 + 0.4 * sa, 24.4), 0.10, roof,
                   depth=0.10, sides=4)
        m.beam((-37.2, 6.2, 24.4), (-37.2, 6.2, 25.6), 0.12, trim, depth=0.12,
               sides=5)

    # 2. East bridgehead gatehouse + timber gallery and a gate arch.
    _hipped_tower(m, 16.2, -1.2, 8.8, 7.6, math.radians(10), BASE, 16.2, 19.8,
                  wall, roof, trim, void, lod)
    if lod == 0:
        _arch_window(m, 11.9, -1.0, 6.0, 3.0, 5.4, trim, void, lod,
                     t=(0.0, 1.0), n=(-1.0, 0.0))

    # 3. Kula Tara (massive D-shaped Ottoman gunpowder tower, east bank)
    tara_pts = [
        (31.4, -1.4), (30.8, -16.5), (38.8, -17.3), (43.4, -15.4),
        (46.2, -12.1), (47.0, -8.9), (45.8, -5.6), (42.8, -2.5), (37.8, -1.2),
    ]
    m.prism([(x, y, -8.0) for x, y in tara_pts], [(x, y, 28.5) for x, y in tara_pts], wall)
    if lod <= 1:
        # String courses follow the polygon outline.
        tcx = sum(p[0] for p in tara_pts) / len(tara_pts)
        tcy = sum(p[1] for p in tara_pts) / len(tara_pts)
        for zc in (3.0, 10.0, 17.0, 24.0):
            sc = 1.02
            pe = [(tcx + (x - tcx) * sc, tcy + (y - tcy) * sc, zc) for x, y in tara_pts]
            m.prism(pe, [(x, y, zc + 0.22) for x, y, _ in pe], trim)
        # Deeply recessed embrasures around the drum.
        for (mcx, mcy), t, n, L in _tower_faces(tara_pts):
            for zc in (7.0, 18.0):
                _arch_window(m, mcx, mcy, zc, 0.72, 1.55, trim, void, lod, t=t, n=n)
        # Corbelled machicolation under the cornice.
        for (mcx, mcy), t, n, L in _tower_faces(tara_pts):
            n_cb = max(2, int(L // 1.6))
            for k in range(n_cb):
                u = (k + 0.5) / n_cb * L - L * 0.5
                px = mcx + t[0] * u
                py = mcy + t[1] * u
                m.beam((px, py, 26.9), (px + n[0] * 0.34, py + n[1] * 0.34, 27.6),
                       0.20, trim, depth=0.24)
        # Timber hoarding gallery on the west face over the bridge.
        if lod == 0:
            m.beam((31.0, -1.6, 24.6), (31.0, -16.3, 24.6), 0.30, roof,
                   depth=1.1, sides=4)
            for yy in (-2.0, -4.5, -7.0, -9.5, -12.0, -14.5):
                m.beam((30.7, yy, 22.9), (30.0, yy, 24.5), 0.16, roof,
                       depth=0.18, sides=4)
            m.beam((30.2, -2.0, 25.6), (30.2, -15.0, 25.6), 0.14, roof,
                   depth=1.0, sides=4)
    # Low polygonal stone-slab hipped roof crowning Kula Tara.
    txc = sum(p[0] for p in tara_pts) / len(tara_pts)
    tyc = sum(p[1] for p in tara_pts) / len(tara_pts)
    t_hi = [(txc + (x - txc) * 0.22, tyc + (y - tyc) * 0.22, 32.2) for x, y in tara_pts]
    m.prism([(x, y, 28.5) for x, y in tara_pts], t_hi, roof)
    if lod == 0:
        for x, y in tara_pts:
            m.beam((x, y, 28.6), (txc, tyc, 32.1), 0.09, roof, depth=0.09, sides=4)
        m.beam((txc, tyc, 32.1), (txc, tyc, 33.4), 0.12, trim, depth=0.12, sides=5)

    # 4. Kula Herceguša (stocky round stone turret at SE side)
    h_segs = (12, 8, 6)[lod]
    section(m, 20.7, -16.7, [(-10.0, 2.8), (15.5, 2.6)], dark, h_segs)
    if lod <= 1:
        section(m, 20.7, -16.7, [(15.0, 2.65), (15.6, 2.9), (16.0, 2.65)], trim, h_segs)
        for k in range(5):
            a = k * math.tau / 5
            ca, sa = math.cos(a), math.sin(a)
            _arch_window(m, 20.7 + 2.62 * ca, -16.7 + 2.62 * sa, 10.5, 0.55, 1.2,
                         trim, void, lod, t=(-sa, ca), n=(ca, sa))
    section(m, 20.7, -16.7, [(15.8, 2.7), (17.4, 1.7), (18.4, 0.2)], roof, h_segs)
    if lod == 0:
        m.beam((20.7, -16.7, 18.3), (20.7, -16.7, 19.1), 0.10, trim, depth=0.10,
               sides=5)
    # Connecting stone rampart wall
    m.beam((18.0, -3.5, 5.0), (20.5, -15.5, 5.0), 2.4, dark, depth=18.0, sides=4)
    m.beam((22.0, -16.0, 6.0), (31.5, -13.5, 6.0), 2.4, dark, depth=18.0, sides=4)
    if lod <= 1:
        for p0, p1 in (((18.0, -3.5), (20.5, -15.5)), ((22.0, -16.0), (31.5, -13.5))):
            m.beam((p0[0], p0[1], 13.8), (p1[0], p1[1], 13.8), 2.7, trim,
                   depth=0.35, sides=4)


def build(m, lod: int):
    mats = {
        # Pale warm weathered Bosnian tenelija limestone (calibrated against noon glare)
        "tenelija": material("StariMostTenelija", (0.42, 0.385, 0.315), 0.85),
        "stone_trim": material("StariMostTrim", (0.48, 0.44, 0.36), 0.83),
        "tower_stone": material("StariMostTowerStone", (0.35, 0.325, 0.275), 0.90),
        "cliff_stone": material("StariMostAbutment", (0.18, 0.17, 0.145), 0.94),
        "slab_roof": material("StariMostSlabRoof", (0.085, 0.09, 0.10), 0.72),
        "paving": material("StariMostCobble", (0.30, 0.28, 0.24), 0.88),
        "void": material("StariMostWindow", (0.035, 0.035, 0.045), 0.82),
    }
    _build_arch_bridge(m, mats, lod)
    _build_towers(m, mats, lod)


if __name__ == "__main__":
    export("stari-most-mostar", SIZE, build, grade=(0.0, 0.0))
