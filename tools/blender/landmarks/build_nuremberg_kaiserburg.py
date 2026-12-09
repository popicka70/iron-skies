"""Imperial Castle (Kaiserburg), Nuremberg — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Medieval imperial castle complex perched on the sandstone Burgberg crag north
of Nuremberg's Altstadt: western Imperial Core (Palas, Kemenate, Kaiserkapelle,
Heidenturm 35 m, Kastellanhaus), central Freiung and Vorhof (Sinwellturm ~41 m
cylindrical keep, Tiefer Brunnen, Finanzstadel, Himmelsstallung, Hasenburg,
Burgamtsmannhaus, Walburgiskapelle), and eastern Burggrafenburg/Imperial Stables
(Fuenfeckturm 44 m, 1495 Kaiserstallung, 1377 Luginsland watchtower).

Mid-1944 state:
- Standing intact prior to the autumn 1944 raids and the devastating 2 January
  1945 RAF firestorm that gutted the Palas and Imperial Core (leaving Sinwell
  Tower and the Double Chapel standing). Plain architectural exterior only;
  no flags or regime insignia.

Round 38 (wave 38A, model-only polish): warm Franconian Keuper sandstone ashlar
with coursed plinths and string courses, half-timbered upper gables, the
cylindrical Sinwellturm with a projecting corbelled timber-framed/hipped watch-cap,
Romanesque twin-chapel Heidenturm articulation, mullioned/paired Palas windows and
buttresses, Kemenate, steep stepped-hipped Kaiserstallung roofs with dormers and
ridge turrets, Luginsland's timbered top stage, courtyard curtain battlements and
a deeply anchored sandstone ridge skirt. Footprint, origin, heading and height
envelopes are unchanged.

Placement:
- Manual ridge frame (49.457909 N, 11.076648 E, heading 71.58 deg ENE,
  262.0 x 98.0 m) unifying all 15 surveyed OSM building footprints from
  bayern-261201.osm.pbf (ways 32113831, 32113829, 32125633, 32112921, 32112923,
  32113834, 32112919, 23448852, 32113837, 81521646, 32240479, 137276710,
  138142239, 32112127, 32112126) in one coordinate frame.

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_centre 349.45 m
MSL, ridge relief spanning -10.3 m to +0.8 m across the 15 buildings). Every
wing is seated at its surveyed local terrain elevation dH with battered
Franconian Keuper sandstone retaining walls descending to BASE = -24.0 m so no
wing floats or buries on the Burgberg crag.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (262.0, 98.0)
BASE = -24.0


def _rot_pt(cx, cy, lx, ly, ang_deg):
    r = math.radians(ang_deg)
    ca, sa = math.cos(r), math.sin(r)
    return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca)


def _rot_box(m, cx, cy, length, width, z0, z1, ang_deg, mat):
    hl, hw = length * 0.5, width * 0.5
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    lo = [(*_rot_pt(cx, cy, lx, ly, ang_deg), z0) for lx, ly in corners]
    hi = [(*_rot_pt(cx, cy, lx, ly, ang_deg), z1) for lx, ly in corners]
    m.prism(lo, hi, mat)


def _rot_gable(m, cx, cy, length, width, z_eave, z_ridge, ang_deg, mat, *,
               hip=0.0, overhang=0.45, end_mat=None):
    hl = length * 0.5 + overhang
    hw = width * 0.5 + overhang
    hr = max(0.2, hl - hip)
    p00 = (*_rot_pt(cx, cy, -hl, -hw, ang_deg), z_eave)
    p01 = (*_rot_pt(cx, cy, -hl, hw, ang_deg), z_eave)
    p0r = (*_rot_pt(cx, cy, -hr, 0.0, ang_deg), z_ridge)
    p10 = (*_rot_pt(cx, cy, hl, -hw, ang_deg), z_eave)
    p11 = (*_rot_pt(cx, cy, hl, hw, ang_deg), z_eave)
    p1r = (*_rot_pt(cx, cy, hr, 0.0, ang_deg), z_ridge)
    st = len(m.verts)
    m.verts.extend([p00, p01, p0r, p10, p11, p1r])
    m.add_faces(st, [(0, 2, 1), (3, 4, 5)], end_mat or mat)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1), (1, 4, 3, 0)], mat)


def _rot_roof_pyramid(m, cx, cy, length, width, z_eave, z_apex, ang_deg, mat):
    hl, hw = length * 0.5 + 0.35, width * 0.5 + 0.35
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    pts = [(*_rot_pt(cx, cy, lx, ly, ang_deg), z_eave) for lx, ly in corners]
    pts.append((cx, cy, z_apex))
    st = len(m.verts)
    m.verts.extend(pts)
    m.add_faces(st, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (3, 2, 1, 0)], mat)


def _win(m, cx, cy, ang, side, u, z0, ww, wh, mats, face_off, *, paired=False, lod=0):
    """Framed window / paired lights set into a wing wall."""
    r = math.radians(ang)
    ca, sa = math.cos(r), math.sin(r)
    nx, ny = -sa * side, ca * side
    wx, wy = cx + ca * u, cy + sa * u
    face = (wx + nx * face_off, wy + ny * face_off)
    _rot_box(m, face[0] + nx * 0.10, face[1] + ny * 0.10, ww + 0.55, 0.24,
             z0 - 0.18, z0 + wh + 0.18, ang, mats["trim"])
    _rot_box(m, face[0] + nx * 0.18, face[1] + ny * 0.18, ww, 0.16,
             z0, z0 + wh, ang, mats["void"])
    _rot_box(m, face[0] + nx * 0.14, face[1] + ny * 0.14, ww + 0.72, 0.34,
             z0 - 0.30, z0 - 0.08, ang, mats["trim"])
    if lod == 0 and paired:
        _rot_box(m, face[0] + nx * 0.23, face[1] + ny * 0.23, 0.16, 0.12,
                 z0, z0 + wh, ang, mats["trim"])
        _rot_box(m, face[0] + nx * 0.22, face[1] + ny * 0.22, ww, 0.11,
                 z0 + wh * 0.55, z0 + wh * 0.55 + 0.15, ang, mats["trim"])


def _timber_gable_end(m, cx, cy, ang, end_sign, length, width, z_eave, z_ridge,
                      mats, lod, *, hip=0.0, overhang=0.45):
    """Dark Fachwerk framing on a true (gabled, never hipped) plaster end wall.

    Every piece is clipped to the triangular gable face so nothing can jut out
    past the roof slope or the eaves; a hipped roof has no gable end at all.
    """
    if lod > 1 or hip > 0.5:
        return
    hw = width * 0.5 + overhang          # gable-face half-width at the eaves
    dz = z_ridge - z_eave
    face_u = end_sign * (length * 0.5 + overhang + 0.02)
    # vertical studs, shortened so their 0.32 m section stays inside the slope
    for k in (-0.42, -0.14, 0.14, 0.42):
        y = width * k
        f_top = 1.0 - (abs(y) + 0.26) / hw
        if f_top <= 0.02:
            continue
        px, py = _rot_pt(cx, cy, face_u, y, ang)
        _rot_box(m, px, py, 0.32, 0.32, z_eave,
                 z_eave + dz * min(0.90, f_top), ang, mats["timber"])
    # horizontal belts span exactly the gable width at their own head height
    for f in (0.30, 0.58):
        f_top = f + 0.28 / dz
        half = hw * (1.0 - f_top) - 0.18
        if half <= 0.20:
            continue
        px, py = _rot_pt(cx, cy, face_u, 0.0, ang)
        _rot_box(m, px, py, 0.30, half * 2.0, z_eave + dz * f,
                 z_eave + dz * f + 0.28, ang, mats["timber"])
    if lod == 0:
        for sgn in (-1, 1):
            y = width * 0.28
            f_top = min(0.52, 1.0 - (y + 0.30) / hw)
            if f_top <= 0.05:
                continue
            p0 = _rot_pt(cx, cy, face_u, -y * sgn, ang)
            p1 = _rot_pt(cx, cy, face_u, y * sgn, ang)
            m.beam((p0[0], p0[1], z_eave + 0.4),
                   (p1[0], p1[1], z_eave + dz * f_top),
                   0.26, mats["timber"], depth=0.22, sides=4)


def _rot_gable_wing(m, cx, cy, length, width, z_base, z_eave, z_ridge, ang_deg,
                    mat_wall, mat_roof, mats, mat_gable=None, *, hip=0.0,
                    lod=0, windows=True, paired=False, buttresses=True,
                    dormers=0, chimneys=0, ridge_turret=False):
    """Oriented castle wing with coursed plinth, windows, buttresses and a steep roof."""
    mat_gable = mat_gable or mat_wall
    _rot_box(m, cx, cy, length, width, BASE, z_base + 1.2, ang_deg, mat_wall)
    _rot_box(m, cx, cy, length, width, z_base + 1.2, z_eave, ang_deg, mat_wall)
    # coursed plinth and wall-head string course
    _rot_box(m, cx, cy, length + 0.55, width + 0.55, z_base - 0.6, z_base + 1.7,
             ang_deg, mats["stone_dark"])
    if lod < 2:
        _rot_box(m, cx, cy, length + 0.30, width + 0.30, z_eave - 0.42, z_eave - 0.16,
                 ang_deg, mats["trim"])

    _rot_gable(m, cx, cy, length, width, z_eave, z_ridge, ang_deg, mat_roof,
               hip=hip, end_mat=mat_gable)
    if lod < 2:
        # ridge cap
        _rot_box(m, cx, cy, length + 0.9 - hip * 2.0, 0.42, z_ridge - 0.08, z_ridge + 0.32,
                 ang_deg, mats["tile_dark"])

    # rhythmic windows along both long walls with pale surrounds
    if windows and lod < 2:
        n_win = max(2, int(length // 5.2))
        wall_h = z_eave - z_base
        tiers = [z_eave - 3.9] if wall_h < 9.5 else [z_eave - 3.9, z_eave - 7.8]
        for tz in tiers:
            if tz < z_base + 1.5:
                continue
            for side in (-1, 1):
                for k in range(n_win):
                    u = -length * 0.40 + length * 0.80 * ((k + 0.5) / n_win)
                    _win(m, cx, cy, ang_deg, side, u, tz, 0.95, 2.25, mats,
                         width * 0.5, paired=paired, lod=lod)
    # shallow buttress strips
    if buttresses and lod < 2:
        nb = max(2, int(length // 7.5))
        for k in range(nb + 1):
            u = -length * 0.5 + length * k / nb
            for side in (-1, 1):
                r = math.radians(ang_deg)
                nx, ny = -math.sin(r) * side, math.cos(r) * side
                px, py = _rot_pt(cx, cy, u, side * width * 0.5, ang_deg)
                _rot_box(m, px + nx * 0.35, py + ny * 0.35, 1.05,
                         (0.9 if lod == 0 else 0.55), z_base, z_eave - 0.55, ang_deg,
                         mats["trim"])
                if lod == 0:
                    _rot_box(m, px + nx * 0.38, py + ny * 0.38, 1.25, 1.05,
                             z_eave - 0.55, z_eave - 0.20, ang_deg, mats["trim"])

    # roof dormers, chimneys and optional ridge turret
    if lod == 0 and dormers:
        n_d = dormers
        for k in range(n_d):
            u = -length * 0.36 + length * 0.72 * ((k + 0.5) / n_d)
            for side in (-1, 1):
                r = math.radians(ang_deg)
                nx, ny = -math.sin(r) * side, math.cos(r) * side
                v = width * 0.28
                px, py = _rot_pt(cx, cy, u, side * v, ang_deg)
                dz = z_eave + (z_ridge - z_eave) * 0.30
                _rot_box(m, px + nx * 0.15, py + ny * 0.15, 2.1, 1.9, dz, dz + 1.9,
                         ang_deg, mat_gable)
                _rot_gable(m, px + nx * 0.15, py + ny * 0.15, 2.1, 1.9, dz + 1.9,
                           dz + 3.2, ang_deg, mat_roof, overhang=0.22,
                           end_mat=mat_roof)
                _rot_box(m, px + nx * 0.15, py + ny * 0.15, 0.8, 0.7, dz + 0.5, dz + 1.5,
                         ang_deg, mats["void"])
    if lod == 0 and chimneys:
        for k in range(chimneys):
            u = -length * 0.33 + length * 0.66 * (k / max(1, chimneys - 1))
            px, py = _rot_pt(cx, cy, u, width * 0.14, ang_deg)
            top = z_ridge + 2.2
            _rot_box(m, px, py, 1.15, 1.0, z_eave + 0.6, top, ang_deg, mat_gable)
            _rot_box(m, px, py, 1.35, 1.2, top, top + 0.32, ang_deg, mats["stone_dark"])
    if lod == 0 and ridge_turret:
        px, py = _rot_pt(cx, cy, 0.0, 0.0, ang_deg)
        section(m, px, py, [(z_ridge - 0.6, 1.15), (z_ridge + 2.2, 1.05)],
                mat_gable, 8, math.pi / 8.0)
        section(m, px, py, [(z_ridge + 2.2, 1.35), (z_ridge + 2.7, 1.3),
                            (z_ridge + 5.6, 0.12)], mat_roof, 8, math.pi / 8.0)

    # timber-framed gable ends
    if mat_gable is mats["plaster"]:
        for end_sign in (-1, 1):
            _timber_gable_end(m, cx, cy, ang_deg, end_sign, length, width,
                              z_eave, z_ridge, mats, lod, hip=hip)


def _curtain_wall(m, pts_xy, z_top, thickness, mats, *, lod=0):
    """Battered Franconian sandstone bastion/curtain wall with battlements and skirt courses."""
    for idx, ((x0, y0), (x1, y1)) in enumerate(zip(pts_xy, pts_xy[1:])):
        dx, dy = x1 - x0, y1 - y0
        seg = math.hypot(dx, dy)
        if seg < 0.5:
            continue
        ang = math.degrees(math.atan2(dy, dx))
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        _rot_box(m, cx, cy, seg + thickness * 0.6, thickness, BASE, z_top, ang, mats["stone_dark"])
        _rot_box(m, cx, cy, seg + thickness * 0.7, thickness + 0.55, z_top, z_top + 0.75,
                 ang, mats["trim"])
        if lod == 0:
            # deep battered skirt courses down the Burgberg face
            for zz in (-21.0, -17.0, -13.0, -9.0, -5.0):
                _rot_box(m, cx, cy, seg + thickness * 0.6, thickness + 0.45, zz, zz + 0.50,
                         ang, mats["stone_dark"])
            # crenellated battlements: individual merlons with embrasure gaps
            n = max(1, int(seg / 2.6))
            for k in range(n):
                # every merlon sits between (x0, y0) and (x1, y1), never before
                u = (k + 0.5) / n
                px, py = x0 + dx * u, y0 + dy * u
                _rot_box(m, px, py, 1.35, thickness + 0.62, z_top + 0.75, z_top + 1.75,
                         ang, mats["stone_dark"])
        elif lod == 1:
            for zz in (-17.0, -9.0):
                _rot_box(m, cx, cy, seg + thickness * 0.6, thickness + 0.40, zz, zz + 0.45,
                         ang, mats["stone_dark"])


def _build_sinwellturm(m, cx, cy, z0, mats, lod):
    """Cylindrical Sinwell Tower (~41 m above the bastion) with corbelled watch-cap."""
    n_c = (24, 16, 10)[lod]
    section(m, cx, cy, [(BASE, 6.2), (z0, 5.8), (z0 + 2.5, 5.2), (z0 + 21.5, 4.95)],
            mats["stone_dark"], n_c)
    if lod == 0:
        # coursed ashlar bands up the shaft
        for zz in (z0 + 3.0, z0 + 7.5, z0 + 12.0, z0 + 16.5):
            section(m, cx, cy, [(zz, 5.22), (zz + 0.28, 5.22)], mats["trim"], n_c)
    # corbelled ring carrying the projecting watch storey
    section(m, cx, cy, [(z0 + 21.5, 4.95), (z0 + 22.2, 5.30), (z0 + 23.2, 5.75),
                        (z0 + 24.0, 6.05), (z0 + 25.0, 6.10)],
            mats["sandstone"], n_c)
    if lod == 0:
        # corbel brackets under the overhang
        for k in range(16):
            a = math.tau * k / 16
            ca, sa = math.cos(a), math.sin(a)
            m.beam((cx + 5.3 * ca, cy + 5.3 * sa, z0 + 21.4),
                   (cx + 6.15 * ca, cy + 6.15 * sa, z0 + 23.5), 0.55,
                   mats["stone_dark"], depth=0.55, sides=4)
    # timber-framed watch storey (dark plaster between posts and lights)
    section(m, cx, cy, [(z0 + 25.0, 5.75), (z0 + 28.8, 5.75)], mats["plaster"], n_c)
    if lod < 2:
        for k in range(8 if lod == 0 else 6):
            a = math.tau * k / (8 if lod == 0 else 6)
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa * 0.30, ca * 0.30
            wx, wy = cx + 5.82 * ca, cy + 5.82 * sa
            m.add([(wx - tx, wy - ty, z0 + 25.0), (wx + tx, wy + ty, z0 + 25.0),
                   (wx + tx, wy + ty, z0 + 28.8), (wx - tx, wy - ty, z0 + 28.8)],
                  [(0, 1, 2, 3)], mats["timber"])
    if lod == 0:
        for k in range(12):
            a = math.tau * k / 12
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa * 0.55, ca * 0.55
            wx, wy = cx + 5.88 * ca, cy + 5.88 * sa
            m.add([(wx - tx, wy - ty, z0 + 25.9), (wx + tx, wy + ty, z0 + 25.9),
                   (wx + tx, wy + ty, z0 + 27.6), (wx - tx, wy - ty, z0 + 27.6)],
                  [(0, 1, 2, 3)], mats["void"])
    # projecting hipped timber-framed watch cap (square hip over the round storey)
    section(m, cx, cy, [(z0 + 28.8, 8.40), (z0 + 29.4, 8.20), (z0 + 31.5, 5.35),
                        (z0 + 33.2, 2.75), (z0 + 34.0, 1.30)],
            mats["tile"], 4, math.pi / 4.0)
    if lod < 2:
        section(m, cx, cy, [(z0 + 28.8, 8.45), (z0 + 29.15, 8.35)], mats["tile_dark"],
                4, math.pi / 4.0)
    # octagonal copper lantern and spire to the unchanged apex
    section(m, cx, cy, [(z0 + 34.0, 1.35), (z0 + 36.2, 1.30)], mats["copper"], 8, math.pi / 8.0)
    if lod == 0:
        for k in range(8):
            a = math.tau * k / 8
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa * 0.42, ca * 0.42
            wx, wy = cx + 1.30 * ca, cy + 1.30 * sa
            m.add([(wx - tx, wy - ty, z0 + 34.4), (wx + tx, wy + ty, z0 + 34.4),
                   (wx + tx, wy + ty, z0 + 35.8), (wx - tx, wy - ty, z0 + 35.8)],
                  [(0, 1, 2, 3)], mats["void"])
    section(m, cx, cy, [(z0 + 36.2, 1.45), (z0 + 38.0, 0.95), (z0 + 40.4, 0.10)],
            mats["tile"], n_c)
    section(m, cx, cy, [(z0 + 40.2, 0.14), (z0 + 41.3, 0.30), (z0 + 42.4, 0.05)],
            mats["copper"], (8, 6, 4)[lod])


def build(m, lod):
    mats = {
        "sandstone": material("KaiserburgSandstone", (0.315, 0.235, 0.180), 0.90),
        "stone_dark": material("KaiserburgRusticated", (0.215, 0.165, 0.132), 0.93),
        "trim": material("KaiserburgDressedAshlar", (0.405, 0.325, 0.245), 0.88),
        "brick": material("KaiserburgTowerBrick", (0.265, 0.090, 0.038), 0.90),
        "plaster": material("KaiserburgGablePlaster", (0.470, 0.425, 0.360), 0.90),
        "half_timber": material("KaiserburgTimberWall", (0.395, 0.330, 0.260), 0.90),
        "timber": material("KaiserburgFachwerk", (0.105, 0.070, 0.045), 0.95),
        "tile": material("KaiserburgClayTile", (0.345, 0.092, 0.030), 0.86),
        "tile_dark": material("KaiserburgWeatheredTile", (0.225, 0.058, 0.020), 0.88),
        "copper": material("SinwellCopperLantern", (0.155, 0.345, 0.265), 0.52, metallic=0.35),
        "courtyard": material("KaiserburgCobbleCourt", (0.185, 0.165, 0.138), 0.96),
        "void": material("KaiserburgWindowVoid", (0.035, 0.035, 0.045), 0.85,
                         double_sided=True),
    }

    # --- 1. Fortified Burgberg sandstone bastion ramparts and courtyard terraces ---
    south_wall = [
        (-127.0, 12.0), (-118.0, -4.0), (-95.0, -16.0), (-68.0, -24.0),
        (-54.0, -41.5), (-11.0, -45.0), (14.0, -29.0), (40.0, -16.5),
        (56.0, 8.0), (125.0, 14.0), (127.0, 42.0), (54.0, 44.0),
        (18.0, 41.0), (-6.0, 40.0), (-30.0, 34.0), (-82.0, 44.0),
        (-125.0, 44.0), (-127.0, 12.0),
    ]
    _curtain_wall(m, south_wall, 1.8, 3.6, mats, lod=lod)

    # Terrain-toned cobble-earth terrace decks only inside the real courtyards
    m.prism(
        [(-122, 2, BASE), (-56, -15, BASE), (-56, 35, BASE), (-122, 41, BASE)],
        [(-122, 2, -5.2), (-56, -15, -5.2), (-56, 35, -5.2), (-122, 41, -5.2)],
        mats["courtyard"])
    m.prism(
        [(-56, -38, BASE), (36, -16, BASE), (36, 34, BASE), (-56, 28, BASE)],
        [(-56, -38, -2.0), (36, -16, -2.0), (36, 34, -2.0), (-56, 28, -2.0)],
        mats["courtyard"])
    m.prism(
        [(36, 6, BASE), (124, 15, BASE), (124, 41, BASE), (36, 41, BASE)],
        [(36, 6, -6.4), (124, 15, -6.4), (124, 41, -6.4), (36, 41, -6.4)],
        mats["courtyard"])

    # --- 2. Western Imperial Core ---
    # Kemenate with stepped Renaissance gable
    _rot_gable_wing(m, -113.0, 29.0, 30.5, 14.5, -8.5, 7.5, 16.5, 42.8,
                    mats["sandstone"], mats["tile"], mats, mats["plaster"],
                    lod=lod, dormers=2, chimneys=1, paired=True)
    _rot_gable_wing(m, -101.5, 22.5, 22.0, 13.0, -8.2, 6.8, 15.0, 132.8,
                    mats["sandstone"], mats["tile_dark"], mats, mats["plaster"],
                    lod=lod, dormers=1, paired=True)

    # Palas with mullioned/paired windows and buttresses (ref: red-brown sandstone + cream gables)
    _rot_gable_wing(m, -93.24, 4.36, 30.8, 17.5, -7.8, 10.2, 20.4, 153.6,
                    mats["sandstone"], mats["tile"], mats, mats["plaster"],
                    lod=lod, paired=True, dormers=3, chimneys=2, ridge_turret=(lod == 0))
    # Palas corner stair turret
    section(m, -106.5, 10.8, [(BASE, 2.4), (10.5, 2.3), (12.8, 2.2)], mats["brick"],
            (10, 8, 6)[lod])
    section(m, -106.5, 10.8, [(12.7, 2.55), (19.5, 0.12)], mats["tile"], (10, 8, 6)[lod])
    if lod == 0:
        for zz in (4.0, 8.0, 11.5):
            section(m, -106.5, 10.8, [(zz, 2.48), (zz + 0.25, 2.48)], mats["trim"],
                    (10, 8, 6)[lod])
        for k in range(6):
            a = math.tau * k / 6
            wx, wy = -106.5 + 2.30 * math.cos(a), 10.8 + 2.30 * math.sin(a)
            m.block(wx, wy, 5.2, 0.30, 0.30, 4.8, mats["void"])

    # Kastellanhaus
    _rot_gable_wing(m, -66.32, 18.23, 27.8, 15.5, -0.5, 11.2, 19.8, 67.5,
                    mats["sandstone"], mats["tile"], mats, mats["plaster"],
                    lod=lod, paired=True, dormers=3, chimneys=1)

    # Kaiserkapelle (Imperial Double Chapel) — pilaster strips, arched corbel frieze
    _rot_gable_wing(m, -76.64, -9.68, 14.5, 11.5, -7.8, 8.8, 16.2, 169.7,
                    mats["sandstone"], mats["tile_dark"], mats, mats["sandstone"],
                    lod=lod, windows=False, buttresses=False)
    if lod < 2:
        for side in (-1, 1):
            for u in (-6.2, -3.1, 0.0, 3.1, 6.2):
                r = math.radians(169.7)
                nx, ny = -math.sin(r) * side, math.cos(r) * side
                px, py = _rot_pt(-76.64, -9.68, u, side * 5.75, 169.7)
                _rot_box(m, px + nx * 0.18, py + ny * 0.18, 0.55, 0.42,
                         -7.8, 8.6, 169.7, mats["trim"])
                _win(m, -76.64, -9.68, 169.7, side, u, 3.0, 0.65, 2.0, mats,
                     5.75, lod=lod)
        if lod == 0:
            # arch corbel table under the eaves
            for side in (-1, 1):
                for k in range(9):
                    u = -6.0 + k * 1.5
                    r = math.radians(169.7)
                    nx, ny = -math.sin(r) * side, math.cos(r) * side
                    px, py = _rot_pt(-76.64, -9.68, u, side * 5.75, 169.7)
                    _rot_box(m, px + nx * 0.24, py + ny * 0.24, 0.9, 0.55,
                             8.1, 8.7, 169.7, mats["stone_dark"])

    # Heidenturm (Heathen Tower, 35 m) — Romanesque twin-chapel articulation
    _rot_box(m, -66.43, -11.56, 8.5, 8.3, BASE, 9.5, 75.7, mats["sandstone"])
    _rot_box(m, -66.43, -11.56, 8.2, 8.0, 9.5, 22.8, 75.7, mats["brick"])
    _rot_box(m, -66.43, -11.56, 8.6, 8.4, 18.8, 19.6, 75.7, mats["stone_dark"])
    _rot_roof_pyramid(m, -66.43, -11.56, 8.4, 8.2, 22.8, 30.2, 75.7, mats["tile"])
    m.beam((-66.43, -11.56, 30.0), (-66.43, -11.56, 34.5), 0.14, mats["stone_dark"], sides=4)
    if lod < 2:
        for side in (-1, 1):
            for sx in (-1, 1):
                px = -66.43 + sx * 3.7
                px2 = -66.43 + sx * 0.0
                # corner pilaster strips on the lower sandstone stage
                _rot_box(m, -66.43 + sx * 4.05, -11.56 + side * 3.95, 0.85, 0.85,
                         BASE, 9.5, 75.7, mats["trim"])
        for side in (-1, 1):
            for u in (-2.1, 2.1):
                _win(m, -66.43, -11.56, 75.7, side, u, 4.0, 0.85, 2.4, mats,
                     4.05, paired=True, lod=lod)
                _win(m, -66.43, -11.56, 75.7, side, u, 12.0, 0.80, 2.6, mats,
                     4.05, paired=True, lod=lod)
                _win(m, -66.43, -11.56, 75.7, side, u, 18.2, 0.80, 2.6, mats,
                     4.05, paired=True, lod=lod)
        if lod == 0:
            # arched corbel frieze below the upper brick stage
            for side in (-1, 1):
                for k in range(9):
                    u = -3.4 + k * 0.85
                    r = math.radians(75.7)
                    nx, ny = -math.sin(r) * side, math.cos(r) * side
                    px, py = _rot_pt(-66.43, -11.56, u, side * 4.15, 75.7)
                    _rot_box(m, px + nx * 0.20, py + ny * 0.20, 0.55, 0.45,
                             9.0, 9.6, 75.7, mats["stone_dark"])
            for zz in (23.6, 25.6, 27.6):
                _rot_box(m, -66.43, -11.56, 8.5, 8.3, zz, zz + 0.22, 75.7, mats["tile_dark"])

    # --- 3. Central Freiung and Vorhof ---
    _build_sinwellturm(m, -8.06, -13.37, -2.5, mats, lod)

    _rot_gable_wing(m, -36.93, -2.11, 14.0, 7.3, -2.0, 4.2, 10.4, 163.4,
                    mats["half_timber"], mats["tile"], mats, mats["plaster"],
                    lod=lod, dormers=1)
    _rot_gable_wing(m, -36.59, -30.93, 32.4, 8.8, -8.8, 3.2, 9.6, 158.5,
                    mats["sandstone"], mats["tile_dark"], mats, mats["plaster"],
                    lod=lod, dormers=2, chimneys=1)
    _rot_gable_wing(m, -16.70, -36.33, 13.3, 8.6, -9.2, 2.8, 9.4, 68.5,
                    mats["sandstone"], mats["tile"], mats, mats["plaster"],
                    lod=lod)
    _rot_gable_wing(m, -8.46, 4.73, 22.7, 14.5, 0.6, 10.5, 19.0, 73.6,
                    mats["sandstone"], mats["tile_dark"], mats, mats["plaster"],
                    hip=3.0, lod=lod, dormers=2, chimneys=1, paired=True)
    _rot_gable_wing(m, 5.60, 24.01, 27.9, 17.5, -2.5, 8.8, 17.2, 90.4,
                    mats["half_timber"], mats["tile"], mats, mats["plaster"],
                    hip=2.5, lod=lod, dormers=2, chimneys=1)
    _rot_gable_wing(m, 26.99, -11.51, 20.7, 9.6, -3.8, 7.2, 14.0, 120.9,
                    mats["sandstone"], mats["tile"], mats, mats["sandstone"],
                    hip=2.5, lod=lod, dormers=1, chimneys=1)

    # --- 4. Eastern Burggrafenburg and Imperial Stables ---
    # Fuenfeckturm
    _rot_box(m, 62.56, 32.94, 13.8, 12.6, BASE, 14.0, 149.9, mats["stone_dark"])
    _rot_box(m, 62.56, 32.94, 14.4, 13.2, 14.0, 20.2, 149.9, mats["half_timber"])
    _rot_roof_pyramid(m, 62.56, 32.94, 14.8, 13.6, 20.2, 31.8, 149.9, mats["tile"])
    if lod == 0:
        for zz in (2.0, 6.0, 10.0, 13.4):
            _rot_box(m, 62.56, 32.94, 13.9, 12.7, zz, zz + 0.25, 149.9, mats["trim"])
        for side in (-1, 1):
            for u in (-3.5, 0.0, 3.5):
                _win(m, 62.56, 32.94, 149.9, side, u, 4.0, 0.8, 2.2, mats,
                     6.3, paired=True, lod=lod)
        for k in range(6):
            a = math.tau * k / 6
            px, py = 62.56 + 6.9 * math.cos(a), 32.94 + 6.6 * math.sin(a)
            m.block(px, py, 14.0, 0.55, 0.55, 6.2, mats["timber"])

    # Kaiserstallung (1495 Imperial Stables/Granary) — steep stepped-hip tile roof
    _rot_gable_wing(m, 90.85, 27.91, 53.4, 22.0, -6.2, 8.8, 23.6, 12.8,
                    mats["sandstone"], mats["tile"], mats, mats["plaster"],
                    hip=5.0, lod=lod, paired=True, dormers=6, chimneys=2,
                    ridge_turret=(lod == 0))
    if lod == 0:
        # long rows of paired granary windows under the eaves
        for side in (-1, 1):
            for k in range(8):
                u = -20.0 + k * 5.7
                _win(m, 90.85, 27.91, 12.8, side, u, 4.4, 1.1, 2.0, mats,
                     11.0, paired=True, lod=0)

    # Luginsland with timbered top stage
    _rot_box(m, 121.46, 34.20, 10.2, 10.0, BASE, 18.5, 6.5, mats["sandstone"])
    _rot_box(m, 121.46, 34.20, 10.8, 10.6, 18.5, 23.5, 6.5, mats["half_timber"])
    _rot_roof_pyramid(m, 121.46, 34.20, 11.2, 11.0, 23.5, 34.0, 6.5, mats["tile"])
    if lod < 2:
        for zz in (4.0, 9.0, 14.0, 18.0):
            _rot_box(m, 121.46, 34.20, 10.35, 10.15, zz, zz + 0.28, 6.5, mats["trim"])
        _rot_box(m, 121.46, 34.20, 11.0, 10.8, 18.2, 18.8, 6.5, mats["stone_dark"])
        if lod == 0:
            # dark Fachwerk posts and braces on the jettied upper stage
            for sx in (-1, 1):
                for sy in (-1, 1):
                    px, py = _rot_pt(121.46, 34.20, sx * 5.2, sy * 5.1, 6.5)
                    m.block(px, py, 18.5, 0.55, 0.55, 5.0, mats["timber"])
            for sx in (-1, 1):
                px, py = _rot_pt(121.46, 34.20, sx * 5.2, 0.0, 6.5)
                m.block(px, py, 18.5, 0.55, 0.55, 5.0, mats["timber"])
            for sy in (-1, 1):
                px, py = _rot_pt(121.46, 34.20, 0.0, sy * 5.1, 6.5)
                m.block(px, py, 18.5, 0.55, 0.55, 5.0, mats["timber"])
            for sy in (-1, 1):
                for sx in (-1, 1):
                    p0 = _rot_pt(121.46, 34.20, -4.6 * sx, 5.2 * sy, 6.5)
                    p1 = _rot_pt(121.46, 34.20, 4.6 * sx, 5.2 * sy, 6.5)
                    m.beam((p0[0], p0[1], 18.8), (p1[0], p1[1], 23.2), 0.34,
                           mats["timber"], depth=0.28, sides=4)
    # 4 iconic corner bartizan spirelets
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                bx, by = _rot_pt(121.46, 34.20, sx * 5.2, sy * 5.1, 6.5)
                section(m, bx, by, [(18.2, 1.15), (23.2, 1.15)], mats["sandstone"], 6)
                section(m, bx, by, [(23.2, 1.35), (27.8, 0.08)], mats["tile"], 6)


export("nuremberg-kaiserburg", SIZE, build, grade=(0.0, 0.0))
