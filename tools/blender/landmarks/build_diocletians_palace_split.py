"""Diocletian's Palace Roman Perimeter Walls & Corner Towers, Split — mid-1944 state (spec 0010, yugoslavia-nw-1944).

305 AD Roman imperial castrum/palace of Emperor Diocletian (~215 x 180 m,
massive 15-20 m weathered Dalmatian Brač limestone ashlar perimeter walls,
three surviving square corner watchtowers — NW, NE, SE; the SW tower collapsed
in 1550 and is omitted — the monumental Golden Gate (north), Silver Gate (east),
South Riva waterfront arcaded cryptoporticus sea wall (south), and the Roman
Vestibule rotunda behind the Peristyle). The Cathedral of Saint Domnius /
Mausoleum and its 57 m Bell Tower are authored as a separate landmark entry
(split-st-domnius-cathedral, way/272588434).

Round 35 (Wave 35A, model-only, no bundle rebuild): the mid-1944 Roman fabric
is deepened. The Riva waterfront curtain becomes a real two-storey arcade —
engaged half-columns and semicircular upper loggia arches over vaulted
ground-storey arcades — and all three walls gain a battered ashlar footing
skirt, weathered string courses and casemate slits. The Golden and Silver
gates keep their octagonal flanking piers and gain recessed twin-order
niches, a relieving arch, a moulded archivolt and an attic cornice; the
Bronze and Iron gates are arched openings at the south-west and south ends
of the circuit. The three surviving square corner bastions (NW, NE, SE,
25.5 m) carry Roman cornice courses, corner pilasters, casemate slits and a
low parapet; the Peristyle Vestibule rotunda gets a cornice ring, blind
arcading and a continuous -8 m limestone skirt. Nothing is filled inside the
palace: `replace_generic = false` leaves Split's medieval old town standing.

Mid-1944 state: intact Roman perimeter walls, corner towers, waterfront gallery
and Vestibule embedded in Split's old town (plain weathered Roman masonry, no
flags or banners).

OSM anchor: way/124199075 (barrier=city_wall, height=17 m) in
croatia-261204.osm.pbf (1,198.4 m2 U-shaped Roman wall band, oriented envelope
205.008 x 164.890 m, long edge bearing 188.9137 deg; +X SSW toward the Riva
waterfront, +Y ESE toward the Silver Gate). Uses replace_generic = false so the
medieval old-town fabric inside the palace remains standing.
Height source: europe-30m-tiles-1944 (centre H0 = 15.50 m MSL; ground slopes
from +17.5 m at the North Golden Gate down to +5.2 m at the South Riva
waterfront). Wall runs follow exact local 30 m terrain heights with deep -10 m
footings below local grade.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (205.008, 164.890)


def _arch(m, cx, cy, tx, ty, nx, ny, r, z_spring, mat, *, thick=0.30,
          depth=0.42, segs=6, offset=0.06, half=False):
    """Semicircular arch band in a vertical wall plane (u = tangent)."""
    a0 = 0.0
    a1 = math.pi
    for k in range(segs):
        t0 = a0 + (a1 - a0) * (k / segs)
        t1 = a0 + (a1 - a0) * ((k + 1) / segs)
        p0 = (cx + tx * r * math.cos(t0) + nx * offset,
              cy + ty * r * math.cos(t0) + ny * offset,
              z_spring + r * math.sin(t0))
        p1 = (cx + tx * r * math.cos(t1) + nx * offset,
              cy + ty * r * math.cos(t1) + ny * offset,
              z_spring + r * math.sin(t1))
        m.beam(p0, p1, thick, mat, depth=depth, sides=4)


def _panel_arch(m, cx, cy, tx, ty, nx, ny, r, z_spring, z_base, mat,
                *, offset=0.03, segs=8):
    """Dark arched opening painted on the wall face (flat fan)."""
    pts = [(cx - tx * r + nx * offset, cy - ty * r + ny * offset, z_base),
           (cx + tx * r + nx * offset, cy + ty * r + ny * offset, z_base)]
    for k in range(segs + 1):
        t = math.pi * k / segs
        pts.append((cx + tx * r * math.cos(t) + nx * offset,
                    cy + ty * r * math.cos(t) + ny * offset,
                    z_spring + r * math.sin(t)))
    m.add(pts, [tuple(range(len(pts)))], mat)


def _wall_run(m, p0, p1, thickness, height, mats, lod, *, arcade=False,
              arcade_side=1, slits=True):
    """Terrain-following Roman limestone ashlar wall segment between (x,y,dz)."""
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.5:
        return
    nx, ny = -dy / L, dx / L
    tx, ty = dx / L, dy / L
    ht = 0.5 * thickness
    foot = 10.0

    # Battered footing skirt: wider at the buried base, then the wall body
    lo = [(x0 - nx * ht, y0 - ny * ht, z0 - foot),
          (x1 - nx * ht, y1 - ny * ht, z1 - foot),
          (x1 + nx * ht, y1 + ny * ht, z1 - foot),
          (x0 + nx * ht, y0 + ny * ht, z0 - foot)]
    mid = [(x0 - nx * ht, y0 - ny * ht, z0 + 1.4),
           (x1 - nx * ht, y1 - ny * ht, z1 + 1.4),
           (x1 + nx * ht, y1 + ny * ht, z1 + 1.4),
           (x0 + nx * ht, y0 + ny * ht, z0 + 1.4)]
    hi = [(x0 - nx * ht, y0 - ny * ht, z0 + height),
          (x1 - nx * ht, y1 - ny * ht, z1 + height),
          (x1 + nx * ht, y1 + ny * ht, z1 + height),
          (x0 + nx * ht, y0 + ny * ht, z0 + height)]
    m.prism(lo, mid, mats["stone_dark"])
    m.prism(mid, hi, mats["stone"])

    # Weathered ashlar string courses (two thirds and one third height)
    if lod < 2:
        for f in (0.34, 0.67):
            zz_a = z0 + height * f - 0.18
            zz_b = z0 + height * f + 0.18
            band = [(x0 - nx * (ht + 0.10), y0 - ny * (ht + 0.10), zz_a),
                    (x1 - nx * (ht + 0.10), y1 - ny * (ht + 0.10), zz_b),
                    (x1 + nx * (ht + 0.10), y1 + ny * (ht + 0.10), zz_b),
                    (x0 + nx * (ht + 0.10), y0 + ny * (ht + 0.10), zz_a)]
            m.add(band, [(0, 1, 2, 3)], mats["trim"])

    # Roman stone cornice along the wall head
    ht_c = ht + 0.36
    c_lo = [(x0 - nx * ht_c, y0 - ny * ht_c, z0 + height - 0.85),
            (x1 - nx * ht_c, y1 - ny * ht_c, z1 + height - 0.85),
            (x1 + nx * ht_c, y1 + ny * ht_c, z1 + height - 0.85),
            (x0 + nx * ht_c, y0 + ny * ht_c, z0 + height - 0.85)]
    c_hi = [(x0 - nx * ht_c, y0 - ny * ht_c, z0 + height + 0.30),
            (x1 - nx * ht_c, y1 - ny * ht_c, z1 + height + 0.30),
            (x1 + nx * ht_c, y1 + ny * ht_c, z1 + height + 0.30),
            (x0 + nx * ht_c, y0 + ny * ht_c, z0 + height + 0.30)]
    m.prism(c_lo, c_hi, mats["trim"])

    if arcade and lod < 2:
        n_bays = max(8, int(L / (3.75 if lod == 0 else 7.5)))
        anx, any_ = arcade_side * nx, arcade_side * ny
        face_off = ht + 0.02
        # continuous dark gallery plane behind the arcade (reads as depth)
        gal = [(x0 + anx * (face_off - 0.55), y0 + any_ * (face_off - 0.55),
                z0 + 1.0),
               (x1 + anx * (face_off - 0.55), y1 + any_ * (face_off - 0.55),
                z1 + 1.0),
               (x1 + anx * (face_off - 0.55), y1 + any_ * (face_off - 0.55),
                z1 + height - 6.4),
               (x0 + anx * (face_off - 0.55), y0 + any_ * (face_off - 0.55),
                z0 + height - 6.4)]
        m.add(gal, [(0, 1, 2, 3)], mats["void"])
        for i in range(n_bays + 1):
            f = i / n_bays
            px = x0 + dx * f + anx * (ht + 0.02)
            py = y0 + dy * f + any_ * (ht + 0.02)
            pz = z0 + (z1 - z0) * f
            # ground pier: square engaged pier with a plinth
            m.block(px + anx * 0.10, py + any_ * 0.10, pz + 0.2,
                    0.78, 0.55, 5.6 - 0.2, mats["stone"])
            # upper engaged half-column (cylinder half embedded in the wall)
            section(m, px, py, [(pz + 6.0, 0.34), (pz + height - 1.7, 0.31)],
                    mats["trim"], 8 if lod < 2 else 6, math.pi / 8)
            m.block(px, py, pz + 5.72, 0.92, 0.62, 0.30, mats["trim"])
            m.block(px, py, pz + height - 1.85, 0.98, 0.68, 0.30, mats["trim"])
        for i in range(n_bays):
            f = (i + 0.5) / n_bays
            cx = x0 + dx * f + anx * (ht + 0.05)
            cy = y0 + dy * f + any_ * (ht + 0.05)
            cz = z0 + (z1 - z0) * f
            bay = L / n_bays
            r = bay * 0.5 - 0.30
            # ground vaulted arcade
            _panel_arch(m, cx, cy, tx, ty, anx, any_, r, cz + 3.4, cz + 1.0,
                        mats["void"], offset=0.06, segs=6)
            _arch(m, cx, cy, tx, ty, anx, any_, r, cz + 3.4, mats["trim"],
                  thick=0.26, depth=0.40, segs=6, offset=0.12)
            # upper loggia arch
            _panel_arch(m, cx, cy, tx, ty, anx, any_, r, cz + height - 2.2,
                        cz + 6.4, mats["void"], offset=0.06, segs=6)
            _arch(m, cx, cy, tx, ty, anx, any_, r, cz + height - 2.2,
                  mats["trim"], thick=0.24, depth=0.36, segs=6, offset=0.12)
    elif slits and lod < 2:
        n_sl = max(4, int(L / (9.0 if lod == 0 else 18.0)))
        for i in range(n_sl):
            f = (i + 0.5) / n_sl
            px = x0 + dx * f + nx * (ht + 0.04)
            py = y0 + dy * f + ny * (ht + 0.04)
            pz = z0 + (z1 - z0) * f
            for frac in (0.42, 0.72):
                m.add([(px - tx * 0.24, py - ty * 0.24, pz + height * frac),
                       (px + tx * 0.24, py + ty * 0.24, pz + height * frac),
                       (px + tx * 0.24, py + ty * 0.24, pz + height * frac + 1.25),
                       (px - tx * 0.24, py - ty * 0.24, pz + height * frac + 1.25)],
                      [(0, 1, 2, 3)], mats["void"])
                if lod == 0:
                    m.block(px, py, pz + height * frac - 0.16, 1.05, 0.42, 0.18,
                            mats["trim"])


def _roman_tower(m, cx, cy, dz, w, h, mats, lod):
    """Massive square Roman ashlar watchtower (NW, NE, SE corner towers)."""
    hw = 0.5 * w
    # battered footing and body
    m.block(cx, cy, dz - 10.0, w + 1.3, w + 1.3, 3.2, mats["stone_dark"])
    m.block(cx, cy, dz - 7.0, w + 0.55, w + 0.55, 8.4, mats["stone"])
    m.block(cx, cy, dz + 1.2, w, w, h - 1.2, mats["stone"])
    # Roman string courses & flat weathered parapet cornice
    m.block(cx, cy, dz + h * 0.34, w + 0.42, w + 0.42, 0.42, mats["trim"])
    m.block(cx, cy, dz + h * 0.66, w + 0.42, w + 0.42, 0.42, mats["trim"])
    m.block(cx, cy, dz + h - 0.70, w + 0.62, w + 0.62, 0.85, mats["trim"])
    if lod < 2:
        # corner pilasters
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(cx + sx * (hw - 0.20), cy + sy * (hw - 0.20),
                        dz + 1.4, 0.62, 0.62, h - 2.3, mats["trim"])
        # casemate slits on all four faces, two tiers
        for nx_, ny_ in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            tx_, ty_ = -ny_, nx_
            for off in (-2.8, 0.0, 2.8) if w > 10.0 else (0.0,):
                wx = cx + nx_ * (hw + 0.03) + tx_ * off
                wy = cy + ny_ * (hw + 0.03) + ty_ * off
                for wz in (dz + h - 5.6, dz + h - 11.0):
                    m.add([(wx - tx_ * 0.28, wy - ty_ * 0.28, wz),
                           (wx + tx_ * 0.28, wy + ty_ * 0.28, wz),
                           (wx + tx_ * 0.28, wy + ty_ * 0.28, wz + 1.9),
                           (wx - tx_ * 0.28, wy - ty_ * 0.28, wz + 1.9)],
                          [(0, 1, 2, 3)], mats["void"])
                    if lod == 0:
                        m.block(wx, wy, wz - 0.16, 0.95, 0.38, 0.16, mats["trim"])
        # shallow parapet blocks just under the crown cornice
        for i in range(4):
            a = math.tau * (i + 0.5) / 4
            m.block(cx + math.cos(a) * (hw - 0.55),
                    cy + math.sin(a) * (hw - 0.55), dz + h - 0.82,
                    1.25, 1.25, 0.55, mats["stone"])


def _roman_gate(m, cx, cy, dz, nx, ny, mats, lod, *, twin=True):
    """Monumental Roman gate: octagonal flanking piers, twin-order niches,
    moulded portal arch, relieving arch and attic cornice."""
    tx, ty = -ny, nx
    for side in (-1, 1):
        px = cx + tx * side * 6.8 + nx * 2.2
        py = cy + ty * side * 6.8 + ny * 2.2
        section(m, px, py, [(dz - 8.0, 3.6), (dz + 1.0, 3.4),
                            (dz + 19.2, 3.2)], mats["stone"],
                8 if lod < 2 else 6, math.pi / 8)
        section(m, px, py, [(dz + 18.8, 3.55), (dz + 19.6, 3.55)],
                mats["trim"], 8 if lod < 2 else 6, math.pi / 8)
        # engaged column on the gate face
        section(m, px + nx * 1.0, py + ny * 1.0,
                [(dz + 1.2, 0.42), (dz + 15.6, 0.38)], mats["trim"],
                8 if lod < 2 else 6)
    if lod < 2:
        ax = cx + nx * 2.05
        ay = cy + ny * 2.05
        r = 2.55
        # dark portal with twin recessed orders
        _panel_arch(m, ax, ay, tx, ty, nx, ny, r, dz + 5.7, dz,
                    mats["void"], offset=0.04, segs=8)
        _arch(m, ax, ay, tx, ty, nx, ny, r, dz + 5.7, mats["trim"],
              thick=0.34, depth=0.55, segs=8, offset=0.14)
        _arch(m, ax, ay, tx, ty, nx, ny, r + 0.55, dz + 6.15, mats["trim"],
              thick=0.26, depth=0.36, segs=8, offset=0.10)
        # relieving arch in the wall above
        if lod == 0:
            _arch(m, ax, ay, tx, ty, nx, ny, r + 1.25, dz + 7.1,
                  mats["stone"], thick=0.30, depth=0.42, segs=8, offset=0.06)
        # twin-order recessed niches flanking the portal
        for side in (-1, 1):
            for k, off in enumerate((-3.7, 0.0, 3.7) if twin else (0.0,)):
                gx = ax + tx * (side * 6.8 + off) + nx * 0.02
                gy = ay + ty * (side * 6.8 + off) + ny * 0.02
                for zz, hh in ((dz + 2.3, 2.1), (dz + 10.4, 2.6)):
                    m.add([(gx - tx * 0.55, gy - ty * 0.55, zz),
                           (gx + tx * 0.55, gy + ty * 0.55, zz),
                           (gx + tx * 0.55, gy + ty * 0.55, zz + hh),
                           (gx - tx * 0.55, gy - ty * 0.55, zz + hh)],
                          [(0, 1, 2, 3)], mats["void"])
                    m.add([(gx - tx * 0.68, gy - ty * 0.68, zz - 0.18),
                           (gx + tx * 0.68, gy + ty * 0.68, zz - 0.18),
                           (gx + tx * 0.68, gy + ty * 0.68, zz),
                           (gx - tx * 0.68, gy - ty * 0.68, zz)],
                          [(0, 1, 2, 3)], mats["trim"])
        # attic storey and cornice over the portal
        m.block(ax + nx * 0.6, ay + ny * 0.6, dz + 17.4,
                10.2 if twin else 7.5, 1.4, 1.1, mats["stone"])
        m.block(ax + nx * 0.6, ay + ny * 0.6, dz + 18.3,
                10.8 if twin else 8.1, 1.7, 0.42, mats["trim"])


def _small_gate(m, cx, cy, dz, nx, ny, mats, lod):
    """Monumental Bronze / Iron gate portal framed over the Riva arcade."""
    tx, ty = -ny, nx
    if lod >= 2:
        return
    fx = cx + nx * 1.78
    fy = cy + ny * 1.78
    r = 2.75
    z_spring = dz + 6.0
    _panel_arch(m, fx + nx * 0.06, fy + ny * 0.06, tx, ty, nx, ny, r,
                z_spring, dz + 0.3, mats["void"], offset=0.02, segs=8)
    _arch(m, fx + nx * 0.06, fy + ny * 0.06, tx, ty, nx, ny, r, z_spring,
          mats["trim"], thick=0.38, depth=0.55, segs=8, offset=0.10)
    for side in (-1, 1):
        px = fx + tx * side * (r + 0.60) + nx * 0.16
        py = fy + ty * side * (r + 0.60) + ny * 0.16
        m.block(px, py, dz - 0.2, 1.15, 1.35, z_spring + 0.5 - dz, mats["stone"])
        m.block(px, py, z_spring - 0.05, 1.35, 1.55, 0.45, mats["trim"])
    m.block(fx + nx * 0.30, fy + ny * 0.30, z_spring + r - 0.2,
            2.0 * r + 2.0, 1.75, 1.05, mats["stone"])
    m.block(fx + nx * 0.30, fy + ny * 0.30, z_spring + r + 0.75,
            2.0 * r + 2.4, 1.95, 0.38, mats["trim"])


def _vestibule_rotunda(m, cx, cy, dz, mats, lod):
    """Roman Imperial Vestibule (relation/9493968, square limestone exterior
    enclosing open dome rotunda), with a continuous -8 m skirt."""
    hw = 7.4
    h_wall = 17.2
    m.block(cx, cy, dz - 8.0, hw * 2.08, hw * 2.08, 9.2, mats["stone_dark"])
    wt = 2.2
    m.block(cx, cy - hw + wt * 0.5, dz + 1.2, hw * 2.0, wt, h_wall - 1.2,
            mats["stone"])
    m.block(cx, cy + hw - wt * 0.5, dz + 1.2, hw * 2.0, wt, h_wall - 1.2,
            mats["stone"])
    m.block(cx - hw + wt * 0.5, cy, dz + 1.2, wt, hw * 2.0, h_wall - 1.2,
            mats["stone"])
    m.block(cx + hw - wt * 0.5, cy, dz + 1.2, wt, hw * 2.0, h_wall - 1.2,
            mats["stone"])
    if lod < 2:
        for zz in (4.0, 9.0, 14.2):
            m.block(cx, cy, dz + zz, hw * 2.04, hw * 2.04, 0.30, mats["trim"])
        # blind arcading and lantern slits on each face
        for s in (-1, 1):
            for k in (-4.2, 0.0, 4.2):
                for face, px, py, nx, ny in (
                        ("y", cx + k, cy + s * (hw + 0.02), 0, s),
                        ("x", cx + s * (hw + 0.02), cy + k, s, 0)):
                    m.add([(px - (0.55 if face == "y" else 0.0),
                            py - (0.55 if face == "x" else 0.0), dz + 5.6),
                           (px + (0.55 if face == "y" else 0.0),
                            py + (0.55 if face == "x" else 0.0), dz + 5.6),
                           (px + (0.55 if face == "y" else 0.0),
                            py + (0.55 if face == "x" else 0.0), dz + 8.2),
                           (px - (0.55 if face == "y" else 0.0),
                            py - (0.55 if face == "x" else 0.0), dz + 8.2)],
                          [(0, 1, 2, 3)], mats["void"])
    # upper cylindrical brick-and-stone drum rising to the open Roman oculus
    segs = (16, 12, 8)[lod]
    section(m, cx, cy, [(dz + 14.0, 6.2), (dz + 18.6, 5.4)], mats["trim"], segs)
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8 + math.pi / 8
            px = cx + math.cos(a) * 5.75
            py = cy + math.sin(a) * 5.75
            m.block(px, py, dz + 15.0, 0.55, 0.35, 2.6, mats["void"])
    section(m, cx, cy, [(dz + 18.4, 3.6), (dz + 18.7, 3.6)], mats["void"], segs)


def build(m, lod: int):
    mats = {
        # Weathered Dalmatian Brač Roman limestone (matches split-st-domnius)
        "stone": material("PalaceLimestone", (0.28, 0.255, 0.205), 0.89),
        "trim": material("PalaceTrim", (0.34, 0.31, 0.255), 0.86),
        "stone_dark": material("PalaceFooting", (0.15, 0.135, 0.115), 0.95),
        "void": material("PalaceArchVoid", (0.032, 0.032, 0.038), 0.85, double_sided=True),
    }

    # Exact terrain-following wall corners from way/124199075 + 30 m GLO-30 samples
    # (H0 = 15.50 m); +X = SSW (Riva waterfront), +Y = ESE (Silver Gate)
    p_nw = (-100.8, -82.4, 2.0)
    p_ng = (-100.2, -4.0, 1.8)     # Golden Gate (north)
    p_ne = (-99.6, 73.8, 1.2)
    p_eg = (-4.0, 77.2, -0.2)      # Silver Gate (east)
    p_se = (100.8, 81.2, -10.3)
    p_sg = (100.4, 0.0, -9.7)      # Bronze Gate / South Riva centre
    p_sw = (99.8, -82.4, -7.8)

    # 1. North Roman Curtain Wall (Golden Gate facade, ~156 m)
    _wall_run(m, p_nw, p_ng, 3.2, 17.5, mats, lod)
    _wall_run(m, p_ng, p_ne, 3.2, 17.5, mats, lod)
    _roman_gate(m, p_ng[0], p_ng[1], p_ng[2], -1, 0, mats, lod)

    # 2. East Roman Curtain Wall (Silver Gate facade, ~201 m)
    _wall_run(m, p_ne, p_eg, 3.2, 17.5, mats, lod)
    _wall_run(m, p_eg, p_se, 3.2, 18.2, mats, lod)
    _roman_gate(m, p_eg[0], p_eg[1], p_eg[2], 0, 1, mats, lod)

    # 3. South Riva Waterfront Imperial Cryptoporticus Sea Wall (~164 m,
    #    continuous two-storey Roman arcade facing the sea)
    _wall_run(m, p_se, p_sg, 3.4, 21.5, mats, lod, arcade=True, arcade_side=1)
    _wall_run(m, p_sg, p_sw, 3.4, 21.0, mats, lod, arcade=True, arcade_side=1)
    _small_gate(m, p_sg[0], p_sg[1], p_sg[2], 1, 0, mats, lod)
    _small_gate(m, p_sw[0], p_sw[1], p_sw[2], 0, -1, mats, lod)

    # 4. Three Surviving Massive Square Roman Corner Watchtowers
    #    (NW, NE, SE — the SW tower collapsed in 1550 and is omitted)
    _roman_tower(m, -97.5, -78.0, 2.0, 13.4, 23.8, mats, lod)
    _roman_tower(m, -96.5, 71.0, 1.2, 13.4, 23.8, mats, lod)
    _roman_tower(m, 97.5, 77.5, -10.3, 13.6, 25.5, mats, lod)

    # Intermediate Roman square wall towers along the North & East walls
    _roman_tower(m, -100.5, -43.0, 1.9, 8.2, 19.8, mats, lod)
    _roman_tower(m, -100.0, 35.0, 1.5, 8.2, 19.8, mats, lod)
    _roman_tower(m, -52.0, 75.5, 0.5, 8.2, 19.8, mats, lod)
    _roman_tower(m, 48.0, 79.2, -5.2, 8.2, 20.5, mats, lod)

    # 5. Roman Imperial Vestibule Rotunda (way/272625285, at (+50.2, -3.1))
    _vestibule_rotunda(m, 50.2, -3.1, -1.3, mats, lod)


if __name__ == "__main__":
    export("diocletians-palace-split", SIZE, build, grade=(0.0, 0.0))
