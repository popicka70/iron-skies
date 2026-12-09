"""Propylaia, Acropolis of Athens — mid-1944 state (spec 0010 R26, greece-1944).

Mnesikles, 437-432 BC (Pentelic marble monumental Doric/Ionic entrance complex
of the Acropolis; central hall ceiling beams and east portico restored by
Nikolaos Balanos in 1909-1917, standing in this form throughout mid-1944).

OSM anchor: relation/12352555 in pinned greece-261204.osm.pbf (49.91 x 33.77 m
envelope, bearing 150.20 deg: +X SSE toward Temple of Athena Nike, -X NNW
toward Pinakotheke wing, +Y ENE into the Acropolis plateau, -Y WSW down the
western approach ramp).
Plan geometry matches the surveyed OSM outer ring:
  - Pinakotheke (NW wing): x in [-24.96..-8.20], y in [-16.88..-3.55]
  - Flanking west anta walls framing the open central stair court:
    north anta x in [-6.53..-4.91], south anta x in [+14.26..+15.84], y in [-9.18..+3.92]
  - Central Gateway Hall (west portico y ~ +3.8, central Ionic hall, 5-gate
    cross-wall y ~ +9.8, east portico y ~ +16.0): x in [-7.38..+15.89], y in [+3.21..+16.88]
  - SW wing (next to Athena Nike): x in [+17.51..+24.96], y in [-14.36..-3.72]

Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_c = 134.75 m,
H_ring = 124.08..140.01 m, span 15.93 m) -> placed with ground_fit = "max_skirt"
and a -20.0 m stepped limestone retaining foundation.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (49.913, 33.768)
BASE = -20.0


def make_materials():
    return {
        "marble": material("PropMarble", (0.38, 0.285, 0.165), 0.85),
        "marble_hi": material("PropLight", (0.45, 0.345, 0.21), 0.83),
        "marble_mid": material("PropMid", (0.41, 0.315, 0.185), 0.84),
        "marble_dk": material("PropWeathered", (0.27, 0.20, 0.115), 0.89),
        "stone": material("AcropolisLimestone", (0.26, 0.20, 0.125), 0.93),
        "stone_lt": material("AcropolisLimestoneLight", (0.32, 0.25, 0.16), 0.92),
        "stone_dk": material("AcropolisFoundation", (0.20, 0.155, 0.095), 0.95),
        "void": material("PropDoorwayShadow", (0.055, 0.045, 0.035), 0.96,
                         double_sided=True),
    }


def _batter(m, x0, x1, y0, y1, z0, z1, inset, mat):
    """Prism with the top rectangle inset by `inset` (battered retaining face)."""
    def ring(z, inset_):
        return [(x0 + inset_, y0 + inset_, z), (x1 - inset_, y0 + inset_, z),
                (x1 - inset_, y1 - inset_, z), (x0 + inset_, y1 - inset_, z)]
    m.prism(ring(z0, 0.0), ring(z1, inset), mat)


def _fluted_shaft(m, cx, cy, z0, z1, r, flutes, mat):
    """Cylindrical shaft with alternating-radius facets so the flutes read."""
    n = flutes * 2
    levels = (
        (z0, r),
        (z0 + (z1 - z0) * 0.55, r * 0.955),
        (z1, r * 0.86),
    )
    rings = []
    for z, rr in levels:
        rings.append([(cx + rr * (1.0 if i % 2 == 0 else 0.925) * math.cos(math.tau * i / n),
                       cy + rr * (1.0 if i % 2 == 0 else 0.925) * math.sin(math.tau * i / n),
                       z) for i in range(n)])
    faces = [tuple(reversed(range(n))), tuple(range((len(rings) - 1) * n, len(rings) * n))]
    for k in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    m.add([p for ring in rings for p in ring], faces, mat)


def add_doric_col(m, cx, cy, z0, h, r, mats, lod):
    segs = (20, 12, 6)[lod]
    # Square plinth, torus base and scotia.
    m.block(cx, cy, z0, r * 2.55, r * 2.55, 0.26, mats["marble_hi"])
    section(m, cx, cy, [
        (z0 + 0.26, r * 1.16),
        (z0 + 0.40, r * 1.04),
        (z0 + 0.54, r),
    ], mats["marble"], segs)
    # Fluted shaft with a gentle entasis.
    _fluted_shaft(m, cx, cy, z0 + 0.54, z0 + h - 0.72, r,
                  (10, 8, 6)[lod], mats["marble"])
    # Echinus, annulets and square abacus.
    section(m, cx, cy, [
        (z0 + h - 0.72, r * 0.86),
        (z0 + h - 0.54, r * 0.94),
        (z0 + h - 0.36, r * 1.06),
        (z0 + h - 0.20, r * 1.18),
    ], mats["marble"], segs)
    m.block(cx, cy, z0 + h - 0.20, r * 2.55, r * 2.55, 0.20, mats["marble_hi"])
    if lod == 0:
        # Thin shadow lines under the abacus and at the shaft foot.
        section(m, cx, cy, [
            (z0 + h - 0.74, r * 0.87), (z0 + h - 0.70, r * 0.88),
        ], mats["marble_dk"], segs)
        section(m, cx, cy, [
            (z0 + 0.56, r * 1.01), (z0 + 0.60, r * 1.01),
        ], mats["marble_dk"], segs)


def add_ionic_col(m, cx, cy, z0, h, r, mats, lod):
    segs = (20, 12, 6)[lod]
    m.block(cx, cy, z0, r * 2.8, r * 2.8, 0.24, mats["marble_hi"])
    section(m, cx, cy, [
        (z0 + 0.24, r * 1.22),
        (z0 + 0.48, r),
        (z0 + 0.62, r * 1.06),
    ], mats["marble"], segs)
    _fluted_shaft(m, cx, cy, z0 + 0.62, z0 + h - 0.56, r,
                  (8, 6, 5)[lod], mats["marble"])
    # Volute capital: two scrolled bolsters, abacus and necking.
    m.block(cx, cy, z0 + h - 0.56, r * 1.55, r * 1.55, 0.18, mats["marble_dk"])
    m.block(cx, cy - r * 0.88, z0 + h - 0.38, r * 1.10, r * 1.20, 0.38,
            mats["marble_hi"])
    m.block(cx, cy + r * 0.88, z0 + h - 0.38, r * 1.10, r * 1.20, 0.38,
            mats["marble_hi"])
    m.block(cx, cy, z0 + h - 0.24, r * 2.65, r * 2.05, 0.24, mats["marble_hi"])
    if lod == 0:
        # Incised volute eyes on the two bolster faces.
        for yy in (cy - r * 0.88, cy + r * 0.88):
            section(m, cx, yy, [(z0 + h - 0.34, r * 0.22),
                                (z0 + h - 0.30, r * 0.22)], mats["marble_dk"], 8)


def _entablature(m, x0, x1, y, z0, depth, mats, lod, face=-1.0):
    """Doric architrave, triglyph-metope frieze and projecting cornice."""
    cx, w = 0.5 * (x0 + x1), x1 - x0
    m.block(cx, y, z0, w, depth, 0.82, mats["marble"])
    m.block(cx, y, z0 + 0.82, w * 0.995, depth * 1.04, 0.10, mats["marble_hi"])
    m.block(cx, y, z0 + 0.92, w * 0.99, depth * 1.02, 0.64, mats["marble_dk"])
    m.block(cx, y, z0 + 1.56, w * 1.035, depth * 1.16, 0.22, mats["marble_hi"])
    if lod < 2:
        n = max(3, int(w / 1.15))
        pitch = w / n
        for k in range(n):
            tx = x0 + (k + 0.5) * pitch
            # Alternating triglyph ribs and lighter metope panels on the outer face.
            m.block(tx, y + face * (depth * 0.5 + 0.06), z0 + 0.94,
                    0.32, 0.14, 0.58, mats["marble_hi"])
            if k < n - 1 and lod == 0:
                m.block(tx + 0.5 * pitch, y + face * (depth * 0.5 + 0.035),
                        z0 + 0.98, pitch * 0.56, 0.07, 0.50, mats["marble_mid"])


def _broken_pediment(m, cx, y, half, depth, z0, rise, mats, lod, gap=0.55,
                     break_side=0, axis="x"):
    """Stepped raking cornice rising from both ends toward a shattered centre gap."""
    n = (10, 6, 3)[lod]
    if axis == "x":
        m.block(cx, y, z0 - 0.16, 2.0 * half, depth * 1.10, 0.16, mats["marble_hi"])
    else:
        m.block(cx, y, z0 - 0.16, depth * 1.10, 2.0 * half, 0.16, mats["marble_hi"])
    for side in (-1.0, 1.0):
        centre = cx if axis == "x" else y
        edge = centre + side * half
        gap_edge = centre + side * gap * 0.5
        for i in range(n):
            u0, u1 = i / n, (i + 1) / n
            if break_side and side == break_side and i >= n - 2:
                continue
            ya = edge + (gap_edge - edge) * u0
            yb = edge + (gap_edge - edge) * u1
            ztop = z0 + rise * u1
            if axis == "x":
                m.block(0.5 * (ya + yb), y, z0, abs(yb - ya), depth, ztop - z0,
                        mats["marble"] if i % 2 else mats["marble_mid"])
            else:
                m.block(cx, 0.5 * (ya + yb), z0, depth, abs(yb - ya), ztop - z0,
                        mats["marble"] if i % 2 else mats["marble_mid"])
    if lod == 0:
        # Jagged broken ends at the centre gap.
        centre = cx if axis == "x" else y
        for side in (-1.0, 1.0):
            gp = centre + side * gap * 0.5
            if axis == "x":
                m.block(gp, y, z0, 0.22, depth,
                        rise * (0.70 if break_side else 0.55), mats["marble_dk"])
            else:
                m.block(cx, gp, z0, depth, 0.22,
                        rise * (0.70 if break_side else 0.55), mats["marble_dk"])


def _coffer_ceiling(m, x0, x1, y0, y1, z, mats, lod):
    """Balanos 1909-17 stone architrave and coffered beam grid over the Ionic hall."""
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    w, d = x1 - x0, y1 - y0
    # Three longitudinal architrave beams and five cross beams.
    for yy in (y0 + d * 0.18, y0 + d * 0.50, y0 + d * 0.82):
        m.block(cx, yy, z, w, 0.62, 0.55, mats["marble"])
    for xx in (x0 + w * 0.16, x0 + w * 0.38, x0 + w * 0.62, x0 + w * 0.84):
        m.block(xx, cy, z + 0.02, 0.58, d, 0.48, mats["marble_mid"])
    if lod < 2:
        # Recessed square coffer plates between the beams.
        for xx in (x0 + w * 0.27, x0 + w * 0.50, x0 + w * 0.73):
            for yy in (y0 + d * 0.34, y0 + d * 0.66):
                m.block(xx, yy, z + 0.40, w * 0.16, d * 0.20, 0.10,
                        mats["marble_hi"])


def _stylobate(m, x0, x1, y0, y1, ztop, mats, lod, steps=3, drop=0.34):
    """Krepidoma stylobate steps descending from the portico platform."""
    for i in range(steps):
        z = ztop - (i + 1) * drop
        m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z,
                x1 - x0 + i * 0.14, y1 - y0 + i * 0.14, drop + 0.02,
                mats["marble_mid"] if i % 2 else mats["marble"])


def _ramp_steps(m, x0, x1, y0, y1, z_bottom, z_top, mats, lod):
    """Four-course western marble ramp descending past the downhill approach."""
    n = (6, 4, 3)[lod]
    w = x1 - x0
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z_bottom, w, y1 - y0,
            (z_top - z_bottom) * 0.34, mats["stone"])
    for i in range(n):
        ya = y0 + (y1 - y0) * i / n
        yb = y0 + (y1 - y0) * (i + 1) / n
        z = z_bottom + (z_top - z_bottom) * (i + 1) / (n + 0.5)
        m.block(0.5 * (x0 + x1), 0.5 * (ya + yb), z_bottom,
                w, (yb - ya) + 0.10, z - z_bottom, mats["marble_mid"])


def build(m, lod):
    mats = make_materials()

    # --- 1. Pinakotheke (NW Wing: x in [-24.95..-8.20], y in [-16.85..-3.58]) ---
    # Battered lower retaining skirt and vertical upper footing.
    _batter(m, -24.93, -8.23, -16.71, -4.69, BASE, -12.0, 0.85, mats["stone_dk"])
    _batter(m, -24.93, -8.23, -16.71, -4.69, -12.6, -5.0, 1.20, mats["stone_dk"])
    m.block(-16.58, -10.22, -5.4, 16.70, 13.25, 6.4, mats["stone_dk"])
    m.block(-16.58, -10.22, 1.0, 16.50, 13.05, 0.70, mats["marble_dk"])
    if lod == 0:
        for z in (-16.0, -12.0, -8.0, -4.0):
            m.block(-16.58, -10.22, z, 16.85, 13.40, 0.16, mats["stone_lt"])
    z_pin = 1.70
    h_pin = 8.40
    m.block(-24.25, -10.22, z_pin, 1.10, 12.80, h_pin, mats["marble"])      # NW outer wall
    m.block(-16.58, -16.20, z_pin, 16.30, 1.10, h_pin, mats["marble"])      # SW outer wall
    m.block(-16.58, -4.22, z_pin, 16.30, 1.10, h_pin, mats["marble"])       # NE wall
    m.block(-14.10, -13.6, z_pin, 0.95, 4.4, h_pin - 0.5, mats["marble_dk"])
    m.block(-14.10, -6.8, z_pin, 0.95, 4.4, h_pin - 0.5, mats["marble_dk"])
    # Ashlar chamber coursing on the three outer walls.
    if lod < 2:
        for z in (3.0, 4.2, 5.4, 6.6, 7.8, 9.0):
            m.block(-24.25, -10.22, z, 1.20, 12.90, 0.10, mats["marble_hi"])
            m.block(-16.58, -16.20, z, 16.40, 1.20, 0.10, mats["marble_hi"])
            m.block(-16.58, -4.22, z, 16.40, 1.20, 0.10, mats["marble_hi"])
        # Small dark chamber windows and their stone lintels on the outer walls.
        for py in (-14.6, -12.4, -10.2, -8.0, -5.8):
            m.block(-24.77, py, z_pin + 3.4, 0.14, 1.05, 1.75, mats["void"])
            m.block(-24.78, py, z_pin + 5.15, 0.18, 1.30, 0.18, mats["marble_hi"])
            m.block(-24.78, py, z_pin + 3.22, 0.18, 1.30, 0.18, mats["marble_hi"])
        for px in (-22.4, -19.6, -16.8, -14.0, -11.2):
            m.block(px, -16.73, z_pin + 3.4, 1.05, 0.14, 1.75, mats["void"])
            m.block(px, -16.74, z_pin + 5.15, 1.30, 0.18, 0.18, mats["marble_hi"])
            m.block(px, -16.74, z_pin + 3.22, 1.30, 0.18, 0.18, mats["marble_hi"])
    # Doric in antis porch: antae, floor, three columns, entablature and gable.
    for py in (-14.10, -6.34):
        m.block(-8.35, py, z_pin, 1.15, 1.15, 7.20, mats["marble_hi"])
    m.block(-8.30, -10.22, z_pin - 0.30, 2.70, 8.60, 0.45, mats["marble_mid"])
    if lod < 2:
        _stylobate(m, -9.60, -7.30, -14.40, -6.00, z_pin, mats, lod, steps=2,
                   drop=0.22)
    for py in (-13.2, -10.2, -7.2):
        add_doric_col(m, -8.85, py, z_pin, 5.95, 0.55, mats, lod)
    # Porch architrave, triglyph frieze, cornice and broken gable (runs along Y).
    m.block(-8.85, -10.22, z_pin + 5.95, 1.55, 7.60, 0.82, mats["marble"])
    m.block(-8.85, -10.22, z_pin + 6.77, 1.60, 7.65, 0.10, mats["marble_hi"])
    m.block(-8.85, -10.22, z_pin + 6.87, 1.50, 7.50, 0.60, mats["marble_dk"])
    m.block(-8.85, -10.22, z_pin + 7.47, 1.70, 7.75, 0.20, mats["marble_hi"])
    if lod < 2:
        for k in range(6):
            py = -13.65 + k * 1.25
            m.block(-8.05, py, z_pin + 6.89, 0.14, 0.32, 0.56, mats["marble_hi"])
    _broken_pediment(m, -8.85, -10.22, 3.80, 1.55, z_pin + 7.60, 1.55, mats, lod,
                     gap=0.35, break_side=1.0, axis="y")
    # Ruined open roof: only two bays of slab survive, with broken joist ends.
    m.block(-16.58, -14.20, z_pin + h_pin, 16.10, 4.10, 0.34, mats["marble"])
    m.block(-16.58, -6.25, z_pin + h_pin, 16.10, 3.80, 0.34, mats["marble"])
    m.block(-24.25, -10.22, z_pin + h_pin, 1.35, 13.0, 0.48, mats["marble_hi"])
    m.block(-16.58, -16.20, z_pin + h_pin, 16.5, 1.35, 0.48, mats["marble_hi"])
    m.block(-16.58, -4.22, z_pin + h_pin, 16.5, 1.35, 0.48, mats["marble_hi"])
    if lod == 0:
        for py in (-15.6, -14.8, -13.3, -12.5, -7.4, -6.6):
            m.block(-16.58, py, z_pin + h_pin - 0.20, 15.8, 0.35, 0.28,
                    mats["marble_dk"])

    # --- 2. Flanking West Anta Walls & Wings Bridging to Central Hall ---
    # North anta wall (x in [-6.53..-4.91], y in [-9.18..+3.92]) + bridge to Pinakotheke
    _batter(m, -6.53, -4.91, -9.18, 3.92, BASE, -12.0, 0.55, mats["stone_dk"])
    m.block(-5.72, -2.63, -12.4, 1.62, 13.10, 13.9, mats["stone_dk"])
    m.block(-5.72, -2.63, 1.50, 1.50, 13.00, 8.80, mats["marble"])
    m.block(-5.72, -2.63, 10.30, 1.75, 13.20, 0.50, mats["marble_hi"])
    m.block(-7.36, -4.06, BASE, 1.68, 0.92, -BASE + 9.2, mats["marble_dk"])

    # South anta wall (x in [+14.26..+15.84], y in [-9.18..+6.60]) + bridge to SW wing
    _batter(m, 14.26, 15.84, -9.18, 6.60, BASE, -12.0, 0.55, mats["stone_dk"])
    m.block(15.05, -1.30, -12.4, 1.58, 15.75, 13.9, mats["stone_dk"])
    m.block(15.05, -1.30, 1.50, 1.48, 15.65, 8.80, mats["marble"])
    m.block(15.05, -1.30, 10.30, 1.72, 15.85, 0.50, mats["marble_hi"])
    m.block(16.68, -4.16, BASE, 1.68, 0.92, -BASE + 8.6, mats["marble_dk"])
    if lod < 2:
        for z in (3.0, 4.2, 5.4, 6.6, 7.8, 9.0):
            m.block(15.05, -1.30, z, 1.62, 15.75, 0.09, mats["marble_hi"])

    # Western central chariot ramp and krepidoma steps descending into the open stair court.
    # Keep the ramp narrow so the projected plan stays inside the mapped OSM processional
    # corridor instead of paving the whole open court (check_fit plan match).
    m.block(4.0, -2.675, BASE, 2.6, 12.85, -BASE - 1.20, mats["stone_dk"])
    _ramp_steps(m, 2.7, 5.3, -9.10, 3.75, -1.20, 2.20, mats, lod)
    _stylobate(m, -6.90, 14.30, 3.75, 5.20, 2.20, mats, lod, steps=3, drop=0.30)
    _stylobate(m, -6.90, 15.30, 14.45, 16.55, 2.50, mats, lod, steps=3, drop=0.30)

    # --- 3. Central Propylaia Gateway Hall (x in [-7.35..+15.85], y in [+3.21..+16.88]) ---
    m.block(0.35, 10.04, BASE, 15.40, 13.65, -BASE + 1.5, mats["stone_dk"])
    m.block(0.35, 10.04, 1.50, 15.20, 13.45, 0.70, mats["marble_dk"])
    m.block(11.75, 11.65, BASE, 8.20, 9.10, -BASE + 1.5, mats["stone_dk"])
    m.block(11.75, 11.65, 1.50, 8.10, 8.95, 0.90, mats["marble_dk"])
    if lod == 0:
        for z in (-16.0, -12.0, -8.0, -4.0):
            m.block(0.35, 10.04, z, 15.55, 13.80, 0.16, mats["stone_lt"])
            m.block(11.75, 11.65, z, 8.35, 9.25, 0.16, mats["stone_lt"])

    z_wh = 2.20
    z_eh = 2.50
    # Flanking ashlar side walls of Central Hall (x = -6.70 and x = +15.10)
    m.block(-6.70, 10.04, z_wh, 1.20, 13.40, 9.2, mats["marble"])
    m.block(15.10, 11.65, z_wh, 1.20, 9.00, 9.2, mats["marble"])
    if lod < 2:
        for z in (3.4, 4.8, 6.2, 7.6, 9.0, 10.4):
            m.block(-6.70, 10.04, z, 1.30, 13.50, 0.10, mats["marble_hi"])
            m.block(15.10, 11.65, z, 1.30, 9.10, 0.10, mats["marble_hi"])

    # Five-gateway cross-wall at y = 9.4 (the diathyra separating west Ionic hall
    # from east portico): six ashlar piers leave the five historic openings.
    for px0, px1 in [(-6.2, -3.8), (-2.1, -0.5), (1.3, 2.0),
                     (5.9, 6.6), (8.4, 10.0), (11.7, 14.5)]:
        m.block(0.5 * (px0 + px1), 9.40, z_wh, px1 - px0, 1.30, 9.0,
                mats["marble"])
        if lod < 2:
            for z in (3.2, 4.8, 6.4, 8.0, 9.6):
                m.block(0.5 * (px0 + px1), 9.40, z, px1 - px0 + 0.12,
                        1.40, 0.10, mats["marble_hi"])
    # Dark passage recesses and framed lintels on the five openings.
    for px0, px1 in [(-3.8, -2.1), (-0.5, 1.3), (2.0, 5.9), (6.6, 8.4), (10.0, 11.7)]:
        w = px1 - px0
        m.block(0.5 * (px0 + px1), 9.40, z_wh, w - 0.18, 0.18, 7.6, mats["void"])
        m.block(0.5 * (px0 + px1), 9.40, z_wh + 7.55, w + 0.28, 1.70, 0.42,
                mats["void"])
        m.block(0.5 * (px0 + px1), 9.40, z_wh + 7.40, w + 0.44, 1.66, 0.24,
                mats["marble_hi"])
    # Taller slender Ionic columns flanking the central chariot bay.
    for ix in (1.62, 5.58):
        add_ionic_col(m, ix, 8.55, z_wh, 10.35, 0.56, mats, lod)
    m.block(4.20, 9.40, z_wh + 7.8, 21.6, 1.40, 1.4, mats["marble_hi"])
    if lod == 0:
        m.block(4.20, 9.40, z_wh + 8.9, 21.2, 1.55, 0.32, mats["marble_dk"])

    # West Hexastyle Doric Portico along y = +3.90 (4 west-center + 2 south cols)
    wx_cols = [-5.4, -1.8, 1.6, 5.8, 9.4, 13.2]
    for wx in wx_cols:
        cy = 3.95 if wx < 7.8 else 7.65
        add_doric_col(m, wx, cy, z_wh, 8.60, 0.76, mats, lod)
    # West architrave & frieze over the north-west portico columns.
    _entablature(m, -6.90, 7.80, 3.95, z_wh + 8.60, 1.45, mats, lod, face=-1.0)
    _entablature(m, 7.90, 14.55, 7.65, z_wh + 8.20, 1.45, mats, lod, face=-1.0)
    _broken_pediment(m, 0.45, 3.95, 7.25, 1.45, z_wh + 10.35, 1.80, mats, lod,
                     gap=0.55, break_side=1.0)

    # Central Hall Interior Ionic Colonnade + Balanos 1909-17 coffered ceiling beams
    for ix in (1.5, 6.2):
        for iy in (5.6, 7.6):
            add_ionic_col(m, ix, iy, z_wh, 9.50, 0.50, mats, lod)
        m.block(ix, 6.6, z_wh + 9.50, 1.00, 6.2, 0.90, mats["marble_hi"])
    _coffer_ceiling(m, -6.55, 15.00, 4.10, 9.10, z_wh + 10.05, mats, lod)

    # East Hexastyle Doric Portico (y = +15.80, facing Parthenon): 6 Doric cols + broken pediment
    for wx in wx_cols:
        add_doric_col(m, wx, 15.80, z_eh, 8.40, 0.74, mats, lod)
    _entablature(m, -6.90, 15.30, 15.80, z_eh + 8.40, 1.50, mats, lod, face=1.0)
    _broken_pediment(m, 4.20, 15.80, 10.80, 1.50, z_eh + 10.05, 2.05, mats, lod,
                     gap=0.45, break_side=1.0)

    # --- 4. South-West Wing (+X side: x in [+17.51..+24.95], y in [-14.35..-3.75]) ---
    _batter(m, 17.51, 24.95, -14.35, -3.75, BASE, -12.0, 0.60, mats["stone_dk"])
    m.block(21.23, -9.05, -12.4, 7.42, 10.60, 13.6, mats["stone_dk"])
    m.block(21.23, -9.05, 1.20, 7.25, 10.40, 0.55, mats["marble_dk"])
    m.block(24.30, -9.05, 1.75, 1.10, 10.20, 7.60, mats["marble"])
    m.block(21.23, -4.30, 1.75, 7.10, 1.10, 7.60, mats["marble"])
    for sy in (-13.1, -10.1, -7.1):
        add_doric_col(m, 18.20, sy, 1.75, 5.95, 0.54, mats, lod)
    # Porch architrave and triglyph frieze running along Y, then a plain frieze band.
    m.block(18.20, -10.1, 7.70, 1.55, 7.40, 0.82, mats["marble"])
    m.block(18.20, -10.1, 8.52, 1.60, 7.45, 0.10, mats["marble_hi"])
    m.block(18.20, -10.1, 8.62, 1.50, 7.30, 0.60, mats["marble_dk"])
    m.block(18.20, -10.1, 9.22, 1.70, 7.55, 0.20, mats["marble_hi"])
    if lod < 2:
        for k in range(6):
            sy = -13.55 + k * 1.25
            m.block(18.95, sy, 8.64, 0.14, 0.32, 0.56, mats["marble_hi"])
    m.block(18.20, -10.1, 9.42, 1.10, 7.4, 1.10, mats["marble"])
    _broken_pediment(m, 18.20, -10.1, 3.70, 1.10, 9.42, 1.55, mats, lod,
                     gap=0.35, break_side=-1.0, axis="y")
    # Broken SW wing stub: a jagged return wall and surviving column stumps.
    m.block(22.80, -4.30, 1.75, 3.00, 1.10, 6.80, mats["marble_dk"])
    m.block(23.70, -6.60, 1.75, 0.90, 3.40, 4.20, mats["marble_dk"])
    if lod == 0:
        for sy in (-12.6, -9.6, -6.6):
            m.block(18.20, sy, 1.75, 1.08, 1.08, 0.55, mats["marble_mid"])


if __name__ == "__main__":
    # Grade at highest uphill east portico point (15.24, 16.20 m -> 140.01 m MSL).
    export("acropolis-propylaia", SIZE, build, grade=(15.24, 16.20))
