"""St. Pierre Cathedral (Cathedrale Saint-Pierre), Geneva — mid-1944 intact exterior.

Author: Iron Skies contributors
Anchor: OSM way/397737238 (Cathedrale Saint-Pierre, OBB 73.935 x 44.412 m,
        heading 106 deg, OBB frame).
Derived from pinned OSM way/397737238 + 10 building:part ways:
  - 1752-56 Neoclassical west portico (way/206261037): 6 Corinthian columns,
    triangular pediment, and behind-pediment hemispherical saucer dome.
  - 12th-13th c. Romanesque-Gothic nave & aisles (way/79211032, 206261033,
    206261034) with terracotta nave roof and dark slate aisle roofs.
  - Projecting SW Chapel of the Maccabees (way/206261038) with steep slate
    gable roof and corner pinnacle turret.
  - Twin square transept/choir towers: Tour Nord (way/206261036, steep
    pyramidal roof & 4 pinnacles to 46 m) and Tour Sud (way/206261035, 43.5 m).
  - Central 1895 Gothic green-copper crossing fleche spire to 71.0 m.
  - Polygonal east choir apse with radiating buttresses & side chapels
    (way/206261031, 206261032).
Intact neutral mid-1944 state: plain architectural exterior.

The Molasse sandstone is calmed to a warm weathered grey-buff (the Forward+
noon sun otherwise reads it as cool white, distinct from the old-town blocks),
the portico gets proper Corinthian bases, flared capitals, an abacus, a
recessed tympanum and projecting portal architraves, and the 71 m flèche gets
crisp dormers, a ribbed lantern and collar bands.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_mesh as lm  # noqa: E402

SIZE = (73.935, 44.412)
GRADE = (0.0, -10.0)
BASE = -8.5


def _oct_ring(cx: float, cy: float, r: float, z: float,
              rot_deg: float = 22.5) -> list[tuple[float, float, float]]:
    return [(cx + r * math.cos(math.radians(rot_deg + i * 45.0)),
             cy + r * math.sin(math.radians(rot_deg + i * 45.0)), z)
            for i in range(8)]


def _cyl(mesh: lm.Mesh, cx: float, cy: float, z0: float, z1: float,
         r0: float, r1: float, segs: int, mat) -> None:
    lo, hi = [], []
    for i in range(segs):
        a = math.tau * i / segs
        lo.append((cx + r0 * math.cos(a), cy + r0 * math.sin(a), z0))
        hi.append((cx + r1 * math.cos(a), cy + r1 * math.sin(a), z1))
    mesh.prism(lo, hi, mat)


def _pediment(mesh: lm.Mesh, xf: float, xb: float, y0: float, y1: float,
              z0: float, apex: float, mat, tympanum, trim) -> None:
    """Triangular west-facing pediment with a recessed tympanum."""
    ym = 0.5 * (y0 + y1)
    f = [(xf, y0, z0), (xf, y1, z0), (xf, ym, apex)]
    b = [(xb, y0, z0), (xb, y1, z0), (xb, ym, apex)]
    mesh.add(f + b, [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3),
                     (1, 2, 5, 4), (0, 3, 5, 2)], mat)
    # recessed tympanum field
    inset = 0.95
    tx = xf - 0.04
    mesh.add([(tx, y0 + inset, z0 + 0.55),
              (tx, y1 - inset, z0 + 0.55),
              (tx, ym, apex - inset * 1.55)],
             [(0, 2, 1)], tympanum)
    # raking cornice and horizontal cornice
    mesh.beam((xf + 0.02, y0 + 0.16, z0 + 0.18), (xf + 0.02, ym, apex + 0.18),
              0.30, trim, depth=0.52)
    mesh.beam((xf + 0.02, y1 - 0.16, z0 + 0.18), (xf + 0.02, ym, apex + 0.18),
              0.30, trim, depth=0.52)
    mesh.beam((xf + 0.02, y0 + 0.16, z0 + 0.05), (xf + 0.02, y1 - 0.16, z0 + 0.05),
              0.30, trim, depth=0.36)


def _build_portico(mesh: lm.Mesh, mats: dict, lod: int) -> None:
    """1752-56 Neoclassical west portico + behind-pediment saucer dome (way/206261037)."""
    stone = mats["stone"]
    trim = mats["trim"]
    slate = mats["slate"]
    dark = mats["dark"]
    shadow = mats["shadow"]

    # Stepped stylobate plinth (X=[-37.0..-22.1], Y=[-11.8..+15.1])
    mesh.block(-29.5, 1.6, BASE, 14.8, 26.8, -BASE + 1.4, mats["plinth"])
    mesh.block(-29.5, 1.6, 1.4, 14.4, 26.4, 0.35, mats["plinth"])
    # Recessed back cella wall & three recessed portal bays (X=[-29.5..-22.1])
    mesh.block(-25.8, 1.6, 1.75, 7.4, 24.4, 14.85, stone)
    if lod <= 1:
        for py in (-7.2, 1.6, 10.4):
            h = 7.0 if py == 1.6 else 6.2
            w = 2.6 if py == 1.6 else 2.0
            # dark recess behind a projecting architrave
            mesh.block(-29.66, py, 1.75, 0.30, w, h, dark)
            for sy in (-1.0, 1.0):
                mesh.block(-29.56, py + sy * (w * 0.5 + 0.18), 1.75,
                           0.38, 0.36, h + 0.55, trim)
            mesh.block(-29.56, py, 1.75 + h, 0.38, w + 1.1, 0.55, trim)
            mesh.block(-29.9, py, 1.75, 1.2, w + 0.9, 0.35, trim)
            # shallow steps into the portal
            for k in range(2):
                mesh.block(-29.4 - 0.18 * k, py, 1.4 - 0.28 * k,
                           w + 1.4, 0.55, 0.28, mats["plinth"])

    # Six giant Corinthian columns along X=-35.4, Y=[-9.2..+12.4]
    col_segs = 12 if lod == 0 else 6
    for cy in (-9.2, -4.9, -0.6, 3.7, 8.0, 12.3):
        # Attic base: square plinth, torus and scotia
        mesh.block(-35.4, cy, 1.4, 1.42, 1.42, 0.52, trim)
        _cyl(mesh, -35.4, cy, 1.92, 2.42, 0.62, 0.80, col_segs, trim)
        _cyl(mesh, -35.4, cy, 2.42, 2.72, 0.80, 0.60, col_segs, trim)
        # tapered shaft with a slight entasis
        _cyl(mesh, -35.4, cy, 2.72, 13.35, 0.61, 0.52, col_segs, trim)
        if lod == 0:
            # flutes as four subtle vertical shadow strips
            for k in range(4):
                a = math.tau * k / 4 + math.pi / 8
                mesh.block(-35.4 + 0.58 * math.cos(a),
                           cy + 0.58 * math.sin(a), 3.1,
                           0.10, 0.10, 9.9, shadow)
        # Corinthian capital: bell, acanthus collar, corner volutes and abacus
        _cyl(mesh, -35.4, cy, 13.35, 14.15, 0.53, 0.80, col_segs, trim)
        _cyl(mesh, -35.4, cy, 13.55, 13.80, 0.66, 0.74, col_segs, shadow)
        if lod == 0:
            for sx in (-1.0, 1.0):
                for sy in (-1.0, 1.0):
                    mesh.block(-35.4 + sx * 0.36, cy + sy * 0.36, 13.75,
                               0.30, 0.30, 0.60, trim)
        mesh.block(-35.4, cy, 14.15, 1.32, 1.32, 0.60, trim)
        mesh.block(-35.4, cy, 15.05, 1.18, 1.18, 0.55, trim)
    # Outer pilasters on north/south portico wings
    for sy in (-11.0, 14.2):
        mesh.block(-35.0, sy, 1.4, 1.8, 1.8, 13.8, trim)
        mesh.block(-35.0, sy, 13.8, 1.8, 1.8, 0.6, trim)

    # Entablature & classical triangular pediment (X=[-36.5..-28.5], Y=[-11.8..+15.0])
    mesh.block(-32.5, 1.6, 16.0, 8.2, 26.8, 1.5, trim)
    mesh.block(-32.5, 1.6, 17.4, 8.2, 26.8, 0.45, trim)
    if lod <= 1:
        _pediment(mesh, -36.5, -28.5, -11.8, 15.0, 17.85, 24.1,
                  trim, mats["tympanum"], trim)
    else:
        mesh.prism([(-36.5, -11.8, 17.8), (-28.5, -11.8, 17.8),
                    (-28.5, 15.0, 17.8), (-36.5, 15.0, 17.8)],
                   [(-36.4, 1.3, 22.8), (-28.6, 1.3, 22.8),
                    (-28.6, 1.9, 22.8), (-36.4, 1.9, 22.8)], trim)

    # Low hemispherical saucer dome behind pediment (ref1 & ref3, X=-25.5, Y=1.6)
    dcx, dcy = -25.6, 1.6
    d_segs = 14 if lod <= 1 else 8
    _cyl(mesh, dcx, dcy, 17.5, 20.4, 7.0, 6.8, d_segs, trim)
    for (za, ra), (zb, rb) in (((20.4, 6.6), (22.6, 5.5)), ((22.6, 5.5), (24.4, 3.3)),
                                ((24.4, 3.3), (25.4, 0.6))):
        _cyl(mesh, dcx, dcy, za, zb, ra, rb, d_segs, slate)


def _build_tower(mesh: lm.Mesh, mats: dict, x0: float, x1: float,
                 y0: float, y1: float, eave_z: float, apex_z: float,
                 has_pinnacles: bool, lod: int) -> None:
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    w, l = x1 - x0, y1 - y0
    mesh.block(cx, cy, BASE, w, l, -BASE + eave_z, mats["stone"])
    # plinth and string courses ground the tower in the old-town mass
    mesh.block(cx, cy, BASE, w + 0.04, l + 0.04, -BASE + 1.4, mats["plinth"])
    for z in (2.0, 12.0, 23.0):
        mesh.block(cx, cy, z, w + 0.04, l + 0.04, 0.35, mats["trim"])
    mesh.block(cx, cy, eave_z - 0.5, w + 0.5, l + 0.5, 0.8, mats["trim"])
    if lod <= 1:
        for dx in (-w * 0.5, w * 0.5):
            mesh.block(cx + dx, cy, 23.6, 0.32, 3.2, 6.4, mats["dark"])
            mesh.block(cx + dx, cy, 15.0, 0.28, 2.2, 4.4, mats["dark"])
        for dy in (-l * 0.5, l * 0.5):
            mesh.block(cx, cy + dy, 23.6, 3.2, 0.32, 6.4, mats["dark"])
            mesh.block(cx, cy + dy, 15.0, 2.2, 0.28, 4.4, mats["dark"])
    # Steep pyramidal slate roof + optional 4 corner pinnacles (Tour Nord ref4)
    mesh.prism([(x0 - 0.2, y0 - 0.2, eave_z + 0.3), (x1 + 0.2, y0 - 0.2, eave_z + 0.3),
                (x1 + 0.2, y1 + 0.2, eave_z + 0.3), (x0 - 0.2, y1 + 0.2, eave_z + 0.3)],
               [(cx - 0.3, cy - 0.3, apex_z), (cx + 0.3, cy - 0.3, apex_z),
                (cx + 0.3, cy + 0.3, apex_z), (cx - 0.3, cy + 0.3, apex_z)], mats["slate"])
    if has_pinnacles and lod == 0:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                px, py = cx + sx * (w * 0.44), cy + sy * (l * 0.44)
                mesh.prism(_oct_ring(px, py, 0.55, eave_z + 0.2),
                           _oct_ring(px, py, 0.12, eave_z + 5.2), mats["trim"])


def _gable_dormer(mesh: lm.Mesh, fx: float, fy: float, ang_deg: float,
                  r_in: float, depth: float, width: float, z0: float,
                  height: float, rise: float, mat, roof, dark) -> None:
    """A gabled dormer on the flèche base, oriented radially outward."""
    a = math.radians(ang_deg)
    dx, dy = math.cos(a), math.sin(a)
    tx, ty = -dy, dx
    r_out = r_in + depth

    def p(r: float, u: float) -> tuple[float, float]:
        return (fx + dx * r + tx * u, fy + dy * r + ty * u)

    ring = [p(r_in, -width / 2), p(r_in, width / 2),
            p(r_out, width / 2), p(r_out, -width / 2)]
    mesh.prism([(x, y, z0) for x, y in ring],
               [(x, y, z0 + height) for x, y in ring], mat)
    # hipped roof from the full dormer plan to a narrow ridge
    top = [(x, y, z0 + height + rise) for x, y in
           [p(r_in + 0.15, -0.16), p(r_in + 0.15, 0.16),
            p(r_out - 0.15, 0.16), p(r_out - 0.15, -0.16)]]
    mesh.prism([(x, y, z0 + height) for x, y in ring], top, roof)
    # recessed window on the outward face
    w = width * 0.28
    e = r_out + 0.02
    zb, zt = z0 + 0.45, z0 + height - 0.35
    mesh.add([(p(e, -w)[0], p(e, -w)[1], zt), (p(e, w)[0], p(e, w)[1], zt),
              (p(e, w)[0], p(e, w)[1], zb), (p(e, -w)[0], p(e, -w)[1], zb)],
             [(0, 1, 2, 3)], dark)


def build(mesh: lm.Mesh, lod: int) -> None:
    mats = {
        "stone": lm.material("GenevaMolasse", (0.330, 0.288, 0.215), 0.90),
        "trim": lm.material("GenevaTrimStone", (0.390, 0.338, 0.250), 0.88),
        "plinth": lm.material("GenevaPlinth", (0.245, 0.212, 0.160), 0.93),
        "tile": lm.material("GenevaTerracotta", (0.255, 0.118, 0.078), 0.84),
        "slate": lm.material("GenevaSlateRoof", (0.125, 0.130, 0.145), 0.80),
        "copper": lm.material("GenevaFlecheCopper", (0.105, 0.275, 0.205), 0.56, metallic=0.18),
        "copper_dark": lm.material("GenevaFlecheRib", (0.065, 0.175, 0.130), 0.60, metallic=0.12),
        "gold": lm.material("FinialGold", (0.48, 0.365, 0.125), 0.38, metallic=0.75),
        "dark": lm.material("WindowRecess", (0.038, 0.038, 0.042), 0.95),
        "shadow": lm.material("FluteShadow", (0.250, 0.216, 0.162), 0.92),
        "tympanum": lm.material("TympanumShadow", (0.225, 0.192, 0.145), 0.94),
    }

    # 1. Neoclassical West Portico & Saucer Dome (way/206261037)
    _build_portico(mesh, mats, lod)

    # 2. Central Nave, Crossing & East Choir Spine (way/79211032, X=[-22.5..+31.0], Y=[-7.0..+7.0])
    mesh.block(4.2, 0.0, BASE, 53.6, 13.8, -BASE + 20.8, mats["stone"])
    mesh.block(4.2, 0.0, 20.4, 54.0, 14.2, 0.7, mats["trim"])
    # Pitched terracotta nave & choir roof (eave 21.1 -> ridge 28.8)
    mesh.prism([(-23.0, -7.2, 21.1), (31.2, -7.2, 21.1), (31.2, 7.2, 21.1), (-23.0, 7.2, 21.1)],
               [(-22.5, -0.3, 28.8), (27.5, -0.3, 28.8), (27.5, 0.3, 28.8), (-22.5, 0.3, 28.8)],
               mats["tile"])

    # 3. North & South Side Aisles (way/206261034 N, way/206261033 S)
    mesh.block(-6.4, 10.1, BASE, 34.4, 6.6, -BASE + 12.6, mats["stone"])
    mesh.block(-7.0, -9.8, BASE, 35.0, 6.2, -BASE + 12.6, mats["stone"])
    mesh.prism([(-23.7, 13.4, 12.6), (10.9, 13.4, 12.6), (10.9, 6.8, 16.8), (-23.7, 6.8, 16.8)],
               [(-23.7, 6.8, 16.8), (10.9, 6.8, 16.8), (10.9, 6.8, 17.0), (-23.7, 6.8, 17.0)],
               mats["slate"])
    mesh.prism([(-24.6, -13.0, 12.6), (10.6, -13.0, 12.6), (10.6, -6.8, 16.8), (-24.6, -6.8, 16.8)],
               [(-24.6, -6.8, 16.8), (10.6, -6.8, 16.8), (10.6, -6.8, 17.0), (-24.6, -6.8, 17.0)],
               mats["slate"])

    # 4. SW Chapel of the Maccabees (way/206261038, X=[-36.2..-13.0], Y=[-22.0..-9.0])
    mesh.block(-24.6, -15.5, BASE, 23.2, 11.8, -BASE + 14.5, mats["stone"])
    mesh.prism([(-36.2, -21.5, 14.5), (-13.0, -21.5, 14.5), (-13.0, -9.5, 14.5), (-36.2, -9.5, 14.5)],
               [(-35.8, -15.7, 21.5), (-13.2, -15.7, 21.5), (-13.2, -15.3, 21.5), (-35.8, -15.3, 21.5)],
               mats["slate"])
    if lod <= 1:
        # Octagonal corner pinnacle turret at (-17.5, -19.8, ref1)
        mesh.prism(_oct_ring(-17.5, -20.0, 1.35, 0.0), _oct_ring(-17.5, -20.0, 1.25, 21.0), mats["trim"])
        mesh.prism(_oct_ring(-17.5, -20.0, 1.4, 21.0), _oct_ring(-17.5, -20.0, 0.1, 26.2), mats["slate"])

    # 5. Twin Transept/Choir Towers (way/206261036 North, way/206261035 South)
    _build_tower(mesh, mats, 8.71, 24.19, 10.20, 22.09, 34.0, 46.2, True, lod)    # Tour Nord
    _build_tower(mesh, mats, 8.02, 22.90, -22.37, -10.07, 34.5, 43.5, False, lod) # Tour Sud

    # 6. Polygonal East Choir Apse & Side Chapels (X=[+22.5..+36.8], Y=[-20.2..+20.3])
    choir_pts = [(29.5, -6.6), (33.5, -5.0), (35.4, -2.0), (35.4, 2.0), (33.5, 5.0), (29.5, 6.6)]
    mesh.prism([(x, y, BASE) for x, y in choir_pts], [(x, y, 20.6) for x, y in choir_pts], mats["stone"])
    mesh.prism([(x, y, 20.6) for x, y in choir_pts],
               [(27.5, -0.3, 27.6), (29.5, -0.2, 27.6), (30.5, 0.0, 27.6),
                (30.5, 0.2, 27.6), (29.5, 0.3, 27.6), (27.5, 0.3, 27.6)], mats["tile"])
    # North & South flanking choir chapels (206261032, 206261031) with slate lean-to roofs
    mesh.block(26.5, 11.4, BASE, 8.0, 10.4, -BASE + 12.2, mats["stone"])
    mesh.block(23.7, -11.4, BASE, 4.2, 10.2, -BASE + 12.2, mats["stone"])
    mesh.prism([(22.5, 16.6, 12.2), (30.5, 16.6, 12.2), (30.5, 6.2, 15.6), (22.5, 6.2, 15.6)],
               [(22.5, 6.2, 15.6), (30.5, 6.2, 15.6), (30.5, 6.2, 15.8), (22.5, 6.2, 15.8)], mats["slate"])
    mesh.prism([(21.6, -16.5, 12.2), (25.8, -16.5, 12.2), (25.8, -6.3, 15.6), (21.6, -6.3, 15.6)],
               [(21.6, -6.3, 15.6), (25.8, -6.3, 15.6), (25.8, -6.3, 15.8), (21.6, -6.3, 15.8)], mats["slate"])

    # 7. Central 1895 Green-Copper Gothic Crossing Fleche Spire (71.0 m, ref1 & ref4)
    fx, fy = 15.5, 0.0
    mesh.prism(_oct_ring(fx, fy, 3.6, 26.5), _oct_ring(fx, fy, 3.2, 34.5), mats["stone"])
    # stone cornice and four crisp gabled dormers on the lantern base
    mesh.prism(_oct_ring(fx, fy, 3.35, 34.1), _oct_ring(fx, fy, 3.15, 34.6), mats["trim"])
    if lod == 0:
        for ang in (0.0, 90.0, 180.0, 270.0):
            _gable_dormer(mesh, fx, fy, ang, 3.0, 1.8, 1.55, 29.4,
                          3.4, 1.2, mats["trim"], mats["slate"], mats["dark"])
    mesh.prism(_oct_ring(fx, fy, 3.0, 34.6), _oct_ring(fx, fy, 2.6, 41.5), mats["copper"])
    if lod <= 1:
        # ribbed lantern: eight openings, eight ribs and a collar
        for i in range(8):
            a = math.radians(i * 45.0 + 22.5)
            mesh.block(fx + 2.55 * math.cos(a), fy + 2.55 * math.sin(a),
                       35.0, 0.60, 0.60, 4.6, mats["dark"])
        for i in range(8):
            a = math.radians(i * 45.0 + 22.5)
            mesh.block(fx + 2.78 * math.cos(a), fy + 2.78 * math.sin(a),
                       34.8, 0.24, 0.24, 6.6, mats["copper_dark"])
        mesh.prism(_oct_ring(fx, fy, 2.72, 40.6), _oct_ring(fx, fy, 2.66, 41.3),
                   mats["copper_dark"])
        if lod == 0:
            for i in range(4):
                a = math.radians(45.0 + i * 90.0)
                px, py = fx + 3.45 * math.cos(a), fy + 3.45 * math.sin(a)
                mesh.prism(_oct_ring(px, py, 0.48, 33.5), _oct_ring(px, py, 0.1, 40.5), mats["trim"])
    # slender tapering spire with eight arris ribs and collar bands
    mesh.prism(_oct_ring(fx, fy, 2.55, 41.5), _oct_ring(fx, fy, 0.16, 69.2), mats["copper"])
    if lod <= 1:
        levels = [(41.5, 2.55), (47.0, 2.05), (53.0, 1.52), (59.0, 0.99),
                  (65.0, 0.48), (69.2, 0.16)]
        for i in range(8):
            a = math.radians(i * 45.0 + 22.5)
            prev = None
            for (z, r) in levels:
                p = (fx + (r + 0.05) * math.cos(a), fy + (r + 0.05) * math.sin(a), z)
                if prev is not None:
                    mesh.beam(prev, p, 0.16, mats["copper_dark"], depth=0.10)
                prev = p
        if lod == 0:
            for (z, r) in ((47.0, 2.05), (53.0, 1.52), (59.0, 0.99)):
                mesh.prism(_oct_ring(fx, fy, r + 0.10, z),
                           _oct_ring(fx, fy, r + 0.08, z + 0.20), mats["copper_dark"])
    mesh.prism(_oct_ring(fx, fy, 0.22, 69.2), _oct_ring(fx, fy, 0.04, 71.0), mats["gold"])

    # 8. Buttress Piers & Clerestory/Aisle Windows
    if lod <= 1:
        for bx in (-16.1, -13.1, -6.1, -4.3, 2.8, 4.7):
            mesh.block(bx, 14.4, BASE, 1.5, 2.2, -BASE + 14.5, mats["trim"])
        # Maccabees Chapel west window & south lancets
        mesh.block(-36.25, -15.5, 4.5, 0.35, 3.2, 7.2, mats["dark"])
        for mx in (-31.0, -25.0, -19.0):
            mesh.block(mx, -21.6, 5.2, 1.5, 0.32, 6.2, mats["dark"])
        for bx in (-22.0, -17.5, -13.0, -8.5, -4.0, 1.0):
            mesh.block(bx, 7.1, 17.5, 1.3, 0.28, 2.6, mats["dark"])
            mesh.block(bx, -7.1, 17.5, 1.3, 0.28, 2.6, mats["dark"])
        # Radiating east choir buttresses (X=34..37)
        for by, ang in ((4.8, 35.0), (1.4, 12.0), (-2.2, -14.0), (-5.5, -38.0)):
            mesh.block(34.8, by, BASE, 3.6, 1.1, -BASE + 16.5, mats["trim"])


if __name__ == "__main__":
    lm.export("st-pierre-geneva", SIZE, build, grade=GRADE)
