"""Latin Cathedral of the Assumption, Lviv — mid-1944 state (spec 0010, ukraine-west-1944).

Archcathedral Basilica of the Assumption of the Blessed Virgin Mary (1360-1493
Gothic hall church with 16th-18th c. Renaissance/Baroque side chapels and a
single completed 67 m northwest tower crowned by a dark-copper Baroque helmet,
lantern and spirelet, 1778). Survived WWII intact (Lviv old town spared).

OSM anchor: way/40793095 in pinned ukraine-261204.osm.pbf (area 2,606.32 m2,
envelope 70.591 x 53.615 m, heading 25.4542 deg; GLO-90 ground 288.32 m MSL,
relief 4.48 m, 285.94..290.42 m MSL). Inside the MRR frame the Gothic nave axis
runs at -20.5 deg (east polygonal apse at +U, single 67 m NW tower at -U/+V).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_lviv_latin_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (70.591, 53.615)
BASE = -5.5   # covers 4.5 m relief across Katedralna Square

# Nave symmetry axis inside way/40793095 MRR: rotated -20.5 deg (exact OSM wall angle 159.5 deg)
AX_DEG = -20.5
_CO = math.cos(math.radians(AX_DEG))
_SI = math.sin(math.radians(AX_DEG))
OX, OY = -0.6, -0.5


def _tw(u, v, z=None):
    x = OX + u * _CO - v * _SI
    y = OY + u * _SI + v * _CO
    return (x, y) if z is None else (x, y, z)


def _ubox(m, u0, u1, v0, v1, z0, z1, mat):
    lo = [_tw(u0, v0, z0), _tw(u1, v0, z0), _tw(u1, v1, z0), _tw(u0, v1, z0)]
    hi = [_tw(u0, v0, z1), _tw(u1, v0, z1), _tw(u1, v1, z1), _tw(u0, v1, z1)]
    m.prism(lo, hi, mat)


def _ugable(m, u0, u1, v0, v1, z_eave, z_ridge, mat_roof, mat_gable, *, hip_u1=0.0):
    vm = 0.5 * (v0 + v1)
    if hip_u1 > 0.0:
        base = [_tw(u0, v0, z_eave), _tw(u1, v0, z_eave), _tw(u1, v1, z_eave), _tw(u0, v1, z_eave)]
        ra = _tw(u0, vm, z_ridge)
        rb = _tw(u1 - hip_u1, vm, z_ridge)
        m.add([*base, ra, rb], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5)], mat_roof)
        m.add([base[3], base[0], ra], [(0, 1, 2)], mat_gable)
        return
    verts = [
        _tw(u0, v0, z_eave), _tw(u0, v1, z_eave), _tw(u0, vm, z_ridge),
        _tw(u1, v0, z_eave), _tw(u1, v1, z_eave), _tw(u1, vm, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1), (3, 4, 5)], mat_gable)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)


def _ulathe(m, cu, cv, profile, segs, mat, *, phase=0.0, smooth=True):
    st = len(m.verts)
    for z, r in profile:
        rr = max(0.03, r)
        for i in range(segs):
            a = phase + math.tau * i / segs
            m.verts.append(_tw(cu + rr * math.cos(a), cv + rr * math.sin(a), z))
    faces = []
    for k in range(len(profile) - 1):
        r0 = k * segs
        r1 = (k + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((r0 + i, r0 + j, r1 + j, r1 + i))
    m.add_faces(st, faces, mat, smooth=smooth)
    top = (len(profile) - 1) * segs
    m.add_faces(st, [tuple(reversed(range(segs))), tuple(range(top, top + segs))], mat)


def _domed_chapel(m, cu, cv, r, z_eave, dome_h, mat_wall, mat_trim, mat_dome, mat_void, mat_gold, lod):
    """Octagonal Renaissance/Baroque side chapel with dark copper dome & lantern (ref_02.jpg)."""
    n = 8
    phase = math.pi / 8.0
    lo = [_tw(cu + r * math.cos(phase + math.tau * i / n),
              cv + r * math.sin(phase + math.tau * i / n), BASE) for i in range(n)]
    hi = [_tw(cu + r * math.cos(phase + math.tau * i / n),
              cv + r * math.sin(phase + math.tau * i / n), z_eave) for i in range(n)]
    m.prism(lo, hi, mat_wall)
    clo = [_tw(cu + (r + 0.35) * math.cos(phase + math.tau * i / n),
               cv + (r + 0.35) * math.sin(phase + math.tau * i / n), z_eave - 0.5) for i in range(n)]
    chi = [_tw(cu + (r + 0.42) * math.cos(phase + math.tau * i / n),
               cv + (r + 0.42) * math.sin(phase + math.tau * i / n), z_eave + 0.25) for i in range(n)]
    m.prism(clo, chi, mat_trim)
    # Smooth hemispherical dark copper dome
    segs = 18 if lod == 0 else (12 if lod == 1 else 8)
    prof = [(z_eave + 0.2 + dome_h * math.sin(math.pi * 0.46 * k / 6),
             max(0.2, r * 0.96 * math.cos(math.pi * 0.46 * k / 6))) for k in range(7)]
    _ulathe(m, cu, cv, prof, segs, mat_dome, phase=phase, smooth=True)
    # Lantern + small cap + cross
    zl = z_eave + 0.2 + dome_h * math.sin(math.pi * 0.46)
    lr = r * 0.24
    _ulathe(m, cu, cv, [(zl - 0.2, lr * 1.1), (zl + 1.8, lr * 1.0)], 8, mat_trim, smooth=False)
    _ulathe(m, cu, cv, [(zl + 1.8, lr * 1.15), (zl + 2.8, lr * 0.7), (zl + 3.4, 0.12)], 8, mat_dome, smooth=True)
    m.beam(_tw(cu, cv, zl + 3.3), _tw(cu, cv, zl + 4.8), 0.08, mat_gold, sides=4)


def build(m, lod):
    # Authentic Lviv Latin Cathedral palette (lviv_latin/ref_02.jpg, Public Domain):
    # Warm pale cream-buff stuccoed Gothic masonry, darker stone plinth/buttress caps,
    # weathered dark grey-green patinated sheet-copper/zinc roofs & side chapel domes,
    # rich dark verdigris-patinated Baroque tower helmet + gilded cross.
    plinth = material("Gothic sandstone plinth", (0.20, 0.18, 0.15), 0.94)
    wall = material("Latin Cathedral cream-buff stucco", (0.38, 0.34, 0.27), 0.88)
    trim = material("Sandstone Gothic trim", (0.30, 0.27, 0.21), 0.90)
    roof = material("Weathered dark zinc-copper roof", (0.11, 0.13, 0.13), 0.68, 0.20)
    copper_dome = material("Patinated copper chapel dome", (0.11, 0.18, 0.15), 0.56, 0.26)
    helmet_green = material("Baroque verdigris copper helmet", (0.10, 0.22, 0.17), 0.50, 0.30)
    gold = material("Gilded finial cross", (0.84, 0.65, 0.20), 0.32, 0.72)
    void = material("Gothic lancet glazing", (0.045, 0.045, 0.048), 0.48, 0.12, double_sided=True)

    # ------------------------------------------------------------------
    # 1. GOTHIC THREE-AISLE HALL NAVE (u = -29.0..+4.0, v = -15.5..+15.5)
    # ------------------------------------------------------------------
    _ubox(m, -29.0, 4.0, -15.5, 15.5, BASE, 1.4, plinth)
    _ubox(m, -29.0, 4.0, -15.5, 15.5, 1.4, 17.5, wall)
    _ubox(m, -29.4, 4.4, -15.9, 15.9, 16.9, 17.7, trim)
    # Steep Gothic pitched nave roof (z = 17.6..29.4 m)
    _ugable(m, -29.3, 4.3, -15.8, 15.8, 17.6, 29.4, roof, wall)

    # Ornate Baroque scrolled transition gable between nave and choir at u = +4.0 (ref_02.jpg!)
    _ubox(m, 3.5, 4.7, -15.5, 15.5, 17.5, 23.0, wall)
    _ubox(m, 3.5, 4.7, -10.5, 10.5, 23.0, 27.6, wall)
    _ubox(m, 3.5, 4.7, -5.0, 5.0, 27.6, 30.8, wall)
    if lod < 2:
        for fv in (-14.5, 14.5, 0.0):
            fz = 23.2 if fv != 0 else 30.8
            _ubox(m, 3.7, 4.5, fv - 0.4, fv + 0.4, fz, fz + 1.5, trim)

    # West entrance portal & Baroque fronton gable at u = -29.0
    _ubox(m, -33.6, -28.8, -6.5, 4.5, BASE, 11.5, wall)
    _ubox(m, -33.8, -29.0, -2.5, 1.8, 0.2, 6.0, void)
    _ugable(m, -33.7, -28.8, -6.6, 4.6, 11.5, 14.5, roof, wall)

    # ------------------------------------------------------------------
    # 2. LONG POLYGONAL GOTHIC PRESBYTERY / CHOIR (u = +4.0..+34.5, v = -9.5..+9.5)
    #    Distinctive tall narrow Gothic buttresses & lancets (ref_02.jpg!)
    # ------------------------------------------------------------------
    choir_pts = [
        (4.0, -9.5), (25.5, -9.5), (31.5, -6.5), (34.8, 0.0),
        (31.5, 6.5), (25.5, 9.5), (4.0, 9.5),
    ]
    m.prism([_tw(u, v, BASE) for u, v in choir_pts], [_tw(u, v, 1.4) for u, v in choir_pts], plinth)
    m.prism([_tw(u, v, 1.4) for u, v in choir_pts], [_tw(u, v, 17.0) for u, v in choir_pts], wall)
    # Steep hipped Gothic choir roof (z = 17.0..28.2 m)
    _ugable(m, 3.8, 34.6, -9.7, 9.7, 17.0, 28.2, roof, wall, hip_u1=8.2)
    # Delicate Gothic roof flèche / ridge turret on the choir roof
    _ulathe(m, 18.0, 0.0, [(27.6, 0.85), (30.8, 0.80)], 8, trim, smooth=False)
    _ulathe(m, 18.0, 0.0, [(30.8, 0.92), (33.8, 0.40), (35.5, 0.08)], 8, helmet_green, smooth=True)
    m.beam(_tw(18.0, 0.0, 35.4), _tw(18.0, 0.0, 37.1), 0.07, gold, sides=4)

    # Tall Gothic external buttresses & tall pointed lancet windows around choir (ref_02.jpg!)
    if lod < 2:
        for bu in (10.5, 17.0, 23.5, 27.0):
            for sv in (-1.0, 1.0):
                _ubox(m, bu - 0.72, bu + 0.72, sv * 9.3, sv * 11.2, BASE, 15.6, trim)
                _ubox(m, bu - 0.78, bu + 0.78, sv * 9.3, sv * 11.4, 15.6, 16.4, roof)
        for bu, bv in ((31.6, -6.8), (35.0, 0.0), (31.6, 6.8)):
            _ubox(m, bu - 0.85, bu + 0.85, bv - 0.85, bv + 0.85, BASE, 15.8, trim)
        for wu in (7.2, 13.7, 20.2, 24.8):
            for sv in (-1.0, 1.0):
                _ubox(m, wu - 0.82, wu + 0.82, sv * 9.4, sv * 9.7, 3.5, 14.8, void)
        for wu, wv in ((29.0, -8.2), (33.4, -3.2), (33.4, 3.2), (29.0, 8.2)):
            _ubox(m, wu - 0.72, wu + 0.72, wv - 0.72, wv + 0.72, 3.5, 14.8, void)

    # ------------------------------------------------------------------
    # 3. ATTACHED RENAISSANCE/BAROQUE SIDE CHAPELS & SACRISTIES (matching way/40793095!)
    #    Visible clearly wrapping both flanks of nave & choir in ref_02.jpg
    # ------------------------------------------------------------------
    # Flanking side chapel galleries along N (+V) and S (-V) of nave
    _ubox(m, -27.5, 4.0, -21.5, -15.2, BASE, 9.4, wall)
    _ugable(m, -27.7, 4.2, -21.7, -15.0, 9.4, 12.6, roof, wall, hip_u1=2.0)
    _ubox(m, -27.5, 4.0,  15.2,  19.8, BASE, 9.4, wall)
    _ugable(m, -27.7, 4.2,  15.0,  20.0, 9.4, 12.6, roof, wall, hip_u1=2.0)

    # Prominent projecting domed Baroque side chapels (Kampian & Wisniowiecki/St Joseph, ref_02.jpg)
    _domed_chapel(m, -2.5,  19.2, 5.8, 10.6, 5.2, wall, trim, copper_dome, void, gold, lod)
    _domed_chapel(m, -3.5, -21.8, 6.2, 10.6, 5.4, wall, trim, copper_dome, void, gold, lod)
    _domed_chapel(m,  9.5, -19.0, 5.4,  9.6, 4.5, wall, trim, copper_dome, void, gold, lod)

    # South-east & North-east sacristy/vestry wings flanking the choir (ref_02.jpg foreground)
    _ubox(m, 4.0, 24.5, -17.8, -9.2, BASE, 8.8, wall)
    _ugable(m, 3.8, 24.7, -18.0, -9.0, 8.8, 13.0, roof, wall, hip_u1=3.5)
    _ubox(m, 4.0, 29.0,  9.2,  18.6, BASE, 8.6, wall)
    _ugable(m, 3.8, 29.2,  9.0,  18.8, 8.6, 12.4, roof, wall, hip_u1=3.5)

    # ------------------------------------------------------------------
    # 4. SINGLE 67 M NORTHWEST BELL TOWER (u = -24.5, v = +12.0; ref_02.jpg!)
    # ------------------------------------------------------------------
    tu, tv = -24.5, 12.0
    thw = 5.75
    _ubox(m, tu - thw - 0.2, tu + thw + 0.2, tv - thw - 0.2, tv + thw + 0.2, BASE, 2.0, plinth)
    _ubox(m, tu - thw, tu + thw, tv - thw, tv + thw, 2.0, 41.2, wall)
    # Horizontal string courses on tower shaft
    _ubox(m, tu - thw - 0.35, tu + thw + 0.35, tv - thw - 0.35, tv + thw + 0.35, 17.5, 18.2, trim)
    _ubox(m, tu - thw - 0.35, tu + thw + 0.35, tv - thw - 0.35, tv + thw + 0.35, 28.5, 29.2, trim)
    _ubox(m, tu - thw - 0.55, tu + thw + 0.55, tv - thw - 0.55, tv + thw + 0.55, 40.4, 41.5, trim)

    # Paired Gothic-Baroque arched belfry openings near top of shaft (ref_02.jpg!)
    if lod < 2:
        for sv in (-1.0, 1.0):
            for du in (-2.0, 2.0):
                _ubox(m, tu + du - 0.72, tu + du + 0.72, tv + sv * (thw - 0.05), tv + sv * (thw + 0.16), 31.2, 35.6, void)
                _ubox(m, tu + du - 0.55, tu + du + 0.55, tv + sv * (thw - 0.05), tv + sv * (thw + 0.16), 37.2, 39.2, void)
        for su in (-1.0, 1.0):
            for dv in (-2.0, 2.0):
                _ubox(m, tu + su * (thw - 0.05), tu + su * (thw + 0.16), tv + dv - 0.72, tv + dv + 0.72, 31.2, 35.6, void)
                _ubox(m, tu + su * (thw - 0.05), tu + su * (thw + 0.16), tv + dv - 0.55, tv + dv + 0.55, 37.2, 39.2, void)

    # 4 corner baroque copper pinnacles/vases at z = 41.5..46.0 m
    if lod < 2:
        for su in (-1.0, 1.0):
            for sv in (-1.0, 1.0):
                _ulathe(m, tu + su * 5.2, tv + sv * 5.2,
                        [(41.4, 0.75), (43.2, 0.55), (45.2, 0.18)], 8, helmet_green, smooth=True)

    # Tall Baroque sweeping ogee-curved dark verdigris copper helmet + open lantern + spire (41.5..67.0 m)
    segs = 20 if lod == 0 else (12 if lod == 1 else 8)
    phase = math.pi / 8.0
    helmet_prof = [
        (41.4, 6.20),
        (43.2, 5.40),
        (45.5, 4.10),
        (48.0, 2.95),
        (50.5, 2.60),
        (52.5, 3.05),  # Baroque swelling bulb below lantern
        (54.2, 2.65),
        (55.4, 1.95),
    ]
    _ulathe(m, tu, tv, helmet_prof, segs, helmet_green, phase=phase, smooth=True)
    # Open octagonal lantern (55.4..59.5 m)
    _ulathe(m, tu, tv, [(55.3, 2.05), (55.8, 2.05)], 8, helmet_green, phase=phase, smooth=False)
    _ulathe(m, tu, tv, [(55.8, 1.65), (59.2, 1.65)], 8, void, phase=phase, smooth=False)
    for i in range(8):
        a = phase + math.tau * i / 8.0
        m.beam(_tw(tu + 1.68 * math.cos(a), tv + 1.68 * math.sin(a), 55.7),
               _tw(tu + 1.68 * math.cos(a), tv + 1.68 * math.sin(a), 59.3), 0.18, helmet_green, sides=5)
    # Upper Baroque ogee cap + finial orb + cross to exact 67.0 m
    cap_prof = [
        (59.2, 2.05),
        (60.2, 1.90),
        (61.4, 1.25),
        (62.5, 0.55),
        (63.4, 0.18),
    ]
    _ulathe(m, tu, tv, cap_prof, 14 if lod == 0 else 8, helmet_green, phase=phase, smooth=True)
    _ulathe(m, tu, tv, [(63.4, 0.18), (63.7, 0.42), (64.0, 0.16)], 8, gold, smooth=True)
    m.beam(_tw(tu, tv, 63.9), _tw(tu, tv, 67.0), 0.12, gold, sides=4)
    m.beam(_tw(tu - 0.85, tv, 65.8), _tw(tu + 0.85, tv, 65.8), 0.11, gold, sides=4)


if __name__ == "__main__":
    export("lviv-latin-cathedral", SIZE, build, grade=(-29.0, 0.0))
