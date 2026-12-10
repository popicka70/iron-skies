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
from masonry import figure
from gothic import pinnacle

SIZE = (70.591, 53.615)
BASE = -7.0   # solid podium skirt covering the 4.5 m Katedralna Square relief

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


def _dome_ribs(m, cu, cv, z0, dome_h, r, segs, ribs, mat):
    """Raised verdegris ribs / standing seams following a smooth chapel dome."""
    for k in range(ribs):
        a = math.pi / 8.0 + math.tau * k / ribs
        path = []
        for i in range(7):
            t = math.pi * 0.46 * i / 6
            path.append(_tw(cu + r * 0.96 * math.cos(t) * math.cos(a),
                            cv + r * 0.96 * math.cos(t) * math.sin(a),
                            z0 + dome_h * math.sin(t)))
        for p, q in zip(path, path[1:]):
            m.beam(p, q, 0.14, mat, depth=0.16, sides=5)


def _side_frame(v_face, u_centre=0.0, sgn=1):
    return lambda across, z, out=0.0: _tw(u_centre + across, v_face + sgn * out, z)


def _end_frame(u_face, v_centre=0.0, sgn=1):
    return lambda across, z, out=0.0: _tw(u_face + sgn * out, v_centre + across, z)


def _wall_frame(p0, p1, out_shift=0.0):
    """Face frame on the outward side of the choir wall segment p0 -> p1 (u, v)."""
    du, dv = p1[0] - p0[0], p1[1] - p0[1]
    ln = math.hypot(du, dv)
    nx, ny = dv / ln, -du / ln
    tx, ty = du / ln, dv / ln
    mx, my = (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5

    def fr(across, z, p=0.0):
        rr = out_shift + p
        return _tw(mx + tx * across + nx * rr, my + ty * across + ny * rr, z)
    return fr


def _lancet_pts(width, z0, z_spring, n=5):
    """Equilateral pointed-arch outline in (across, z), closed at the sill.

    Two-centre construction: the right flank is struck from the left springing
    point and the left flank from the right one, so the outline never
    self-intersects at the springing (the old single-centre arcs did).
    """
    w = 0.5 * width
    pts = [(-w, z0), (w, z0), (w, z_spring)]
    for i in range(1, n):
        t = math.pi - math.pi / 3.0 * i / n
        pts.append((-w - 2.0 * w * math.cos(t), z_spring + 2.0 * w * math.sin(t)))
    pts.append((0.0, z_spring + 2.0 * w * math.sin(2.0 * math.pi / 3.0)))
    for i in range(n - 1, 0, -1):
        t = math.pi - math.pi / 3.0 * i / n
        pts.append((w + 2.0 * w * math.cos(t), z_spring + 2.0 * w * math.sin(t)))
    pts.append((-w, z_spring))
    return pts


def _lancet(m, frame, across, z0, z_spring, width, mat_void, mat_trim, lod, *, tracery=True):
    """Tall pointed Gothic lancet: dark glazing, projecting stone surround + tracery."""
    # `across` shifts the whole opening along the face; without it every
    # window anchored on the same frame stack on one another at the frame
    # origin (the twin belfry and chapel bays did exactly that before 43V).
    outline = [(across + u, z) for u, z in _lancet_pts(width, z0, z_spring)]
    if lod == 1:
        # Mid LOD: a flat stone backing plate frames the opening for ~1/10 the
        # triangles of the full archivolt order (the far LOD keeps only glazing).
        back = [(across + u, z) for u, z in _lancet_pts(width + 0.46, z0 - 0.22, z_spring)]
        m.add([frame(a, z, 0.05) for a, z in back], [tuple(range(len(back)))], mat_trim)
        m.add([frame(a, z, 0.12) for a, z in outline], [tuple(range(len(outline)))], mat_void)
        return
    p3 = [frame(a, z, 0.03) for a, z in outline]
    m.add(p3, [tuple(range(len(p3)))], mat_void)
    # Projecting stone jambs, sill and archivolts make the glazing read recessed.
    beam_w = 0.30
    ring = outline + [outline[0]]
    for a, b in zip(ring, ring[1:]):
        m.beam(frame(a[0], a[1], 0.10), frame(b[0], b[1], 0.10), beam_w, mat_trim, depth=0.32)
    # Hood mould following the arch head and a projecting sill band.
    hood = [pt for pt in outline if pt[1] > z_spring + 0.02][::2]
    for a, b in zip(hood, hood[1:]):
        m.beam(frame(a[0], a[1], 0.16), frame(b[0], b[1], 0.16), 0.20, mat_trim,
               depth=0.24)
    m.beam(frame(across - 0.5 * width - 0.28, z0 - 0.16, 0.14),
           frame(across + 0.5 * width + 0.28, z0 - 0.16, 0.14), 0.22, mat_trim, depth=0.28)
    if tracery:
        # Central mullion + transom + cusped oculus at the head.
        m.beam(frame(across, z0 + 0.15, 0.11), frame(across, z_spring - 0.25, 0.11), 0.16, mat_trim, depth=0.26)
        m.beam(frame(-0.5 * width + 0.18, z_spring + 0.30, 0.11),
               frame(0.5 * width - 0.18, z_spring + 0.30, 0.11), 0.14, mat_trim, depth=0.24)
        n = 8
        pts = [(frame(across + 0.30 * math.cos(math.tau * i / n),
                      z_spring + 0.95 + 0.30 * math.sin(math.tau * i / n), 0.11)) for i in range(n)]
        m.add(pts, [tuple(range(n))], mat_void)


def _flat_arch_window(m, frame, w, z0, zs, mat_void, mat_trim, *, out=0.045):
    """Cheap framed pointed window: stone backing plate plus recessed glazing."""
    outline = _lancet_pts(w, z0, zs, n=4)
    back = _lancet_pts(w + 0.38, z0 - 0.18, zs, n=4)
    m.add([frame(u, z, out) for u, z in back], [tuple(range(len(back)))], mat_trim)
    m.add([frame(u, z, out + 0.075) for u, z in outline],
          [tuple(range(len(outline)))], mat_void)


def _rose(m, frame, u, z, r, mat_glass, mat_trim, lod):
    """Twelve-spoke traceried rose window on a flat gable face."""
    n = (24, 12, 8)[lod]
    m.add([frame(u + r * math.cos(math.tau * i / n),
                 z + r * math.sin(math.tau * i / n), 0.05) for i in range(n)],
          [tuple(range(n))], mat_glass)
    rim0 = [frame(u + r * math.cos(math.tau * i / n),
                  z + r * math.sin(math.tau * i / n), 0.10) for i in range(n)]
    rim1 = [frame(u + (r + 0.20) * math.cos(math.tau * i / n),
                  z + (r + 0.20) * math.sin(math.tau * i / n), 0.10) for i in range(n)]
    m.add([*rim0, *rim1],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], mat_trim)
    if lod == 0:
        spokes = 12
        for i in range(spokes):
            a = math.tau * i / spokes
            m.beam(frame(u, z, 0.13),
                   frame(u + r * 0.94 * math.cos(a), z + r * 0.94 * math.sin(a), 0.13),
                   0.09, mat_trim, depth=0.12, sides=4)
        for rr in (r * 0.34, r * 0.66):
            for i in range(spokes):
                a0, a1 = math.tau * i / spokes, math.tau * (i + 1) / spokes
                m.beam(frame(u + rr * math.cos(a0), z + rr * math.sin(a0), 0.13),
                       frame(u + rr * math.cos(a1), z + rr * math.sin(a1), 0.13),
                       0.07, mat_trim, depth=0.10, sides=4)


def _oct_face(cu, cv, ang, radius, out=0.0):
    """Face-local frame on an octagonal chapel face at world angle `ang`."""
    ca, sa = math.cos(ang), math.sin(ang)

    def fr(u, z, p=0.0):
        rr = radius + out + p
        return _tw(cu + ca * rr - sa * u, cv + sa * rr + ca * u, z)
    return fr


def _clock_dial(m, frame, across, z, r, mat_dial, mat_dark, mat_hand, lod):
    n = 14 if lod == 0 else 10
    # dark dial face, stone rim annulus and a raised chapter ring, on a depth
    # ladder so no two same-facing plates share a plane
    pts = [frame(across + r * math.cos(math.tau * i / n), z + r * math.sin(math.tau * i / n), 0.05)
           for i in range(n)]
    m.add(pts, [tuple(range(n))], mat_dark)
    rim = []
    for i in range(n):
        a = math.tau * i / n
        rim.append(frame(across + r * math.cos(a), z + r * math.sin(a), 0.09))
        rim.append(frame(across + (r + 0.16) * math.cos(a), z + (r + 0.16) * math.sin(a), 0.09))
    m.add(rim, [(2 * i, 2 * ((i + 1) % n), 2 * ((i + 1) % n) + 1, 2 * i + 1) for i in range(n)],
          mat_dial)
    ring = []
    for i in range(n):
        a = math.tau * i / n
        ring.append(frame(across + (r - 0.24) * math.cos(a), z + (r - 0.24) * math.sin(a), 0.14))
        ring.append(frame(across + (r - 0.13) * math.cos(a), z + (r - 0.13) * math.sin(a), 0.14))
    m.add(ring, [(2 * i, 2 * ((i + 1) % n), 2 * ((i + 1) % n) + 1, 2 * i + 1) for i in range(n)],
          mat_dial)
    if lod == 0:
        for i in range(12):
            a = math.tau * i / 12
            px, pz = across + r * 0.80 * math.cos(a), z + r * 0.80 * math.sin(a)
            sx, sz = 0.06 * math.cos(a), 0.06 * math.sin(a)
            tx, tz = -0.10 * math.sin(a), 0.10 * math.cos(a)
            m.add([frame(px - sx - tx, pz - sz - tz, 0.19),
                   frame(px + sx - tx, pz + sz - tz, 0.19),
                   frame(px + sx + tx, pz + sz + tz, 0.19),
                   frame(px - sx + tx, pz - sz + tz, 0.19)],
                  [(0, 1, 2, 3)], mat_dark)
        m.beam(frame(across, z, 0.23), frame(across, z + r * 0.72, 0.23), 0.09, mat_hand, sides=4)
        m.beam(frame(across, z, 0.23),
               frame(across + r * 0.55, z + r * 0.20, 0.23), 0.09, mat_hand, sides=4)


def _buttress(m, u, v_wall, v_far, z_base, z_top, depth, mat_stone, mat_cap, lod):
    """Stepped Gothic buttress with sloped weatherings; v_far is the outer extreme."""
    sgn = 1.0 if v_far > v_wall else -1.0
    z_mid = z_base + (z_top - z_base) * 0.62
    # Lower stage reaching from the wall to the outer face.
    _ubox(m, u - depth, u + depth, min(v_wall, v_far), max(v_wall, v_far), z_base, z_mid, mat_stone)
    # Sloped weathering shelf projecting beyond the lower stage.
    cap_far = v_far + sgn * 0.16
    _ubox(m, u - depth - 0.06, u + depth + 0.06, min(v_wall, cap_far), max(v_wall, cap_far),
          z_mid, z_mid + 0.34, mat_cap)
    # Upper stage set back toward the wall.
    v_upper = v_wall + (v_far - v_wall) * 0.62
    _ubox(m, u - depth * 0.74, u + depth * 0.74, min(v_wall, v_upper), max(v_wall, v_upper),
          z_mid + 0.34, z_top, mat_stone)
    v_ucap = v_upper + sgn * 0.10
    _ubox(m, u - depth * 0.88, u + depth * 0.88, min(v_wall, v_ucap), max(v_wall, v_ucap),
          z_top, z_top + 0.36, mat_cap)
    if lod == 0:
        _ugable(m, u - depth * 0.80, u + depth * 0.80, min(v_wall, v_upper), max(v_wall, v_upper),
                z_top + 0.36, z_top + 1.25, mat_cap, mat_stone)


def _domed_chapel(m, cu, cv, r, z_eave, dome_h, mat_wall, mat_trim, mat_dome, mat_void, mat_gold, lod):
    """Octagonal Renaissance/Baroque side chapel with ribbed copper dome & lantern (ref_02.jpg)."""
    n = 8
    phase = math.pi / 8.0
    lo = [_tw(cu + r * math.cos(phase + math.tau * i / n),
              cv + r * math.sin(phase + math.tau * i / n), BASE) for i in range(n)]
    hi = [_tw(cu + r * math.cos(phase + math.tau * i / n),
              cv + r * math.sin(phase + math.tau * i / n), z_eave) for i in range(n)]
    m.prism(lo, hi, mat_wall)
    # Corner pilasters and a moulded cornice/parapet.
    if lod == 0:
        for i in range(n):
            a = phase + math.tau * i / n
            _ubox(m, cu + (r - 0.2) * math.cos(a) - 0.34, cu + (r - 0.2) * math.cos(a) + 0.34,
                  cv + (r - 0.2) * math.sin(a) - 0.34, cv + (r - 0.2) * math.sin(a) + 0.34,
                  z_eave - 4.2, z_eave, mat_trim)
    clo = [_tw(cu + (r + 0.35) * math.cos(phase + math.tau * i / n),
               cv + (r + 0.35) * math.sin(phase + math.tau * i / n), z_eave - 0.5) for i in range(n)]
    chi = [_tw(cu + (r + 0.42) * math.cos(phase + math.tau * i / n),
               cv + (r + 0.42) * math.sin(phase + math.tau * i / n), z_eave + 0.25) for i in range(n)]
    m.prism(clo, chi, mat_trim)
    if lod == 0:
        # Renaissance attic parapet with obelisk finials on the domed chapels
        plo = [_tw(cu + (r + 0.44) * math.cos(phase + math.tau * i / n),
                   cv + (r + 0.44) * math.sin(phase + math.tau * i / n), z_eave + 0.25)
               for i in range(n)]
        phi = [_tw(cu + (r + 0.36) * math.cos(phase + math.tau * i / n),
                   cv + (r + 0.36) * math.sin(phase + math.tau * i / n), z_eave + 1.05)
               for i in range(n)]
        m.prism(plo, phi, mat_trim)
        for i in range(n):
            a = phase + math.tau * i / n
            px = cu + (r + 0.40) * math.cos(a)
            py = cv + (r + 0.40) * math.sin(a)
            m.block(px, py, z_eave + 1.05, 0.62, 0.62, 0.24, mat_trim)
            _ulathe(m, px, py, [(z_eave + 1.29, 0.30), (z_eave + 2.05, 0.08)],
                    6, mat_trim, smooth=True)
    if lod == 0:
        # framed pointed chapel windows between the corner pilasters
        for i in range(n):
            a = phase + math.tau * (i + 0.5) / n
            _flat_arch_window(m, _oct_face(cu, cv, a, r), 1.15, z_eave - 6.6,
                              z_eave - 3.1, mat_void, mat_trim)
    # Smooth hemispherical dark copper dome + raised ribs.
    segs = 18 if lod == 0 else (12 if lod == 1 else 8)
    prof = [(z_eave + 0.2 + dome_h * math.sin(math.pi * 0.46 * k / 6),
             max(0.2, r * 0.96 * math.cos(math.pi * 0.46 * k / 6))) for k in range(7)]
    _ulathe(m, cu, cv, prof, segs, mat_dome, phase=phase, smooth=True)
    if lod < 2:
        _dome_ribs(m, cu, cv, z_eave + 0.2, dome_h, r, segs, 12 if lod == 0 else 8, mat_trim)
    # Lantern + small cap + cross
    zl = z_eave + 0.2 + dome_h * math.sin(math.pi * 0.46)
    lr = r * 0.24
    _ulathe(m, cu, cv, [(zl - 0.2, lr * 1.1), (zl + 1.8, lr * 1.0)], 8, mat_trim, smooth=False)
    if lod == 0:
        for i in range(8):
            a = phase + math.tau * i / 8.0
            m.beam(_tw(cu + lr * 1.05 * math.cos(a), cv + lr * 1.05 * math.sin(a), zl + 0.2),
                   _tw(cu + lr * 0.95 * math.cos(a), cv + lr * 0.95 * math.sin(a), zl + 1.6),
                   0.10, mat_void, sides=4)
    _ulathe(m, cu, cv, [(zl + 1.8, lr * 1.15), (zl + 2.8, lr * 0.7), (zl + 3.4, 0.12)], 8, mat_dome, smooth=True)
    m.beam(_tw(cu, cv, zl + 3.3), _tw(cu, cv, zl + 4.8), 0.08, mat_gold, sides=4)


def build(m, lod):
    # Palette capped at <= 0.420 linear RGB (wave 43V cap 0.43): warm weathered
    # brick-stucco walls, carved limestone trim, dark zinc-slate roofs and a
    # patinated verdigris Baroque helmet.
    plinth = material("Gothic sandstone plinth", (0.175, 0.158, 0.130), 0.94)
    wall = material("Latin Cathedral warm weathered masonry", (0.345, 0.305, 0.248), 0.88)
    trim = material("Carved limestone trim", (0.408, 0.380, 0.318), 0.90)
    roof = material("Weathered dark zinc-slate roof", (0.105, 0.122, 0.126), 0.68, 0.20)
    copper_dome = material("Patinated copper chapel dome", (0.105, 0.172, 0.143), 0.56, 0.26)
    helmet_green = material("Baroque verdigris copper helmet", (0.093, 0.205, 0.162), 0.50, 0.30)
    gold = material("Gilded finial and clock trim", (0.420, 0.322, 0.096), 0.32, 0.72)
    void = material("Gothic lancet glazing", (0.045, 0.045, 0.048), 0.48, 0.12, double_sided=True)
    dial = material("Tower clock dial", (0.400, 0.382, 0.308), 0.82)
    hand = material("Clock hand iron", (0.03, 0.03, 0.035), 0.70, 0.35)

    # ------------------------------------------------------------------
    # 1. GOTHIC THREE-AISLE HALL NAVE (u = -29.0..+4.0, v = -15.5..+15.5)
    # ------------------------------------------------------------------
    _ubox(m, -29.0, 4.0, -15.5, 15.5, BASE, 1.4, plinth)
    _ubox(m, -29.0, 4.0, -15.5, 15.5, 1.4, 17.5, wall)
    _ubox(m, -29.4, 4.4, -15.9, 15.9, 16.9, 17.7, trim)
    # Steep Gothic pitched nave roof (z = 17.6..29.4 m)
    _ugable(m, -29.3, 4.3, -15.8, 15.8, 17.6, 29.4, roof, wall)
    # Ridge crest and standing seams break the roof plane at silhouette range.
    m.beam(_tw(-29.0, 0.0, 29.5), _tw(4.0, 0.0, 29.5), 0.34, trim, depth=0.42, sides=4)
    if lod == 0:
        for u in range(-27, 3, 4):
            m.beam(_tw(u, -15.5, 17.9), _tw(u, 0.0, 29.2), 0.10, trim, depth=0.13, sides=4)
            m.beam(_tw(u, 15.5, 17.9), _tw(u, 0.0, 29.2), 0.10, trim, depth=0.13, sides=4)

    # Stepped clerestory buttresses above the chapel roofs on both nave flanks.
    if lod < 2:
        for bu in (-27.0, -22.0, -17.0, -12.0, -7.0, -2.0, 3.2):
            for sv in (-1.0, 1.0):
                if lod == 0:
                    _ubox(m, bu - 0.58, bu + 0.58, sv * 15.5, sv * 16.55, 12.4, 14.55, trim)
                    _ubox(m, bu - 0.66, bu + 0.66, sv * 15.5, sv * 16.80, 14.55, 15.0, wall)
                if lod == 0:
                    _ubox(m, bu - 0.52, bu + 0.52, sv * 15.5, sv * 16.15, 15.0, 17.1, trim)
                    _ubox(m, bu - 0.60, bu + 0.60, sv * 15.5, sv * 16.26, 17.1, 17.42, wall)
                    tri = [(bu - 0.60, 17.42), (bu + 0.60, 17.42), (bu, 18.35)]
                    m.prism([(u, sv * 15.5, z) for u, z in tri],
                            [(u, sv * 16.12, z) for u, z in tri], trim)
        # Clerestory lancets between the buttresses.
        for wu in (-24.5, -19.5, -14.5, -9.5, -4.5):
            for sv in (-1.0, 1.0):
                _lancet(m, _side_frame(sv * 15.5, 0.0, sv), wu, 13.1, 15.4, 1.7,
                        void, trim, lod, tracery=False)

    # Ornate Baroque scrolled transition gable between nave and choir at u = +4.0 (ref_02.jpg!)
    _ubox(m, 3.5, 4.7, -15.5, 15.5, 17.5, 23.0, wall)
    _ubox(m, 3.5, 4.7, -10.5, 10.5, 23.0, 27.6, wall)
    _ubox(m, 3.5, 4.7, -5.0, 5.0, 27.6, 30.8, wall)
    _ubox(m, 3.3, 4.9, -15.8, 15.8, 22.4, 23.0, trim)
    _ubox(m, 3.3, 4.9, -10.8, 10.8, 27.0, 27.6, trim)
    if lod < 2:
        # Solid scrolled spandrels flanking the gable tiers (no floating volutes).
        for zv, zn, zb, zt in ((15.5, 10.5, 23.0, 25.6), (10.5, 5.0, 27.6, 29.6)):
            for sv in (-1.0, 1.0):
                tri = [(sv * zv, zb), (sv * zn, zb), (sv * zn, zt)]
                m.prism([_tw(3.6, a, z) for a, z in tri], [_tw(4.6, a, z) for a, z in tri], wall)
                m.beam(_tw(4.1, sv * zv, zb + 0.35), _tw(4.1, sv * zn, zb + 0.35),
                       0.45, trim, depth=0.55, sides=4)
        # Three statuary pedestals/niches on the east face of the gable.
        for fv, fz in ((-9.6, 23.0), (0.0, 30.8), (9.6, 23.0)):
            _ubox(m, 2.9, 4.9, fv - 1.1, fv + 1.1, fz - 2.6, fz - 1.4, trim)
            _ubox(m, 4.9, 5.05, fv - 0.9, fv + 0.9, fz - 1.4, fz, void)
            figure(m, lambda a, zz, dd=0.0: _tw(4.98 + dd, a, zz),
                   fv, fz - 1.35, 1.55, trim, lod)
        # Small scrolled finial over the apex.
        _ulathe(m, 4.1, 0.0, [(30.8, 0.55), (31.8, 0.30), (32.6, 0.06)], 8, trim, smooth=True)
    else:
        for fv in (-14.5, 14.5, 0.0):
            fz = 23.2 if fv != 0 else 30.8
            _ubox(m, 3.7, 4.5, fv - 0.4, fv + 0.4, fz, fz + 1.5, trim)

    # West entrance bay: raised Gothic frontispiece, stepped corner buttresses,
    # a rose window in the gable and the Baroque portal.
    _ubox(m, -33.6, -28.8, -6.5, 4.5, BASE, 13.2, wall)
    _ugable(m, -33.7, -28.8, -6.6, 4.6, 13.2, 20.6, roof, wall)
    _ubox(m, -33.75, -28.8, -6.7, 4.7, 12.9, 13.5, trim)
    _rose(m, _end_frame(-33.7, 0.0, -1.0), 0.0, 15.7, 1.6, void, trim, lod)
    # Recessed pointed portal frame with archivolt and flanking lancets.
    _lancet(m, _end_frame(-33.6, 0.0, -1.0), 0.0, 0.0, 6.0, 5.0, void, trim, lod,
            tracery=False)
    if lod < 2:
        for fv in (-5.4, 5.4):
            _lancet(m, _end_frame(-33.6, 0.0, -1.0), fv, 2.6, 7.4, 1.5, void, trim,
                    lod, tracery=False)
    if lod < 2:
        for sv in (-1.0, 1.0):
            _ubox(m, -33.9, -33.2, sv * 5.0, sv * 6.6, BASE, 9.4, trim)
            _ubox(m, -33.98, -33.15, sv * 5.0, sv * 6.7, 9.4, 9.8, wall)
            _ubox(m, -33.95, -33.25, sv * 5.05, sv * 6.55, 9.8, 13.4, trim)
            _ubox(m, -34.0, -33.2, sv * 5.05, sv * 6.6, 13.4, 13.7, wall)
            if lod == 0:
                pinnacle(m, _tw(-33.55, sv * 5.8)[0], _tw(-33.55, sv * 5.8)[1],
                         13.7, 0.62, 2.4, trim, lod)
        # Pedestal figures flanking the west portal.
        for fv in (-6.2, 6.2):
            _ubox(m, -33.9, -32.8, fv - 0.7, fv + 0.7, 8.4, 9.6, trim)
            figure(m, lambda a, zz, dd=0.0: _tw(-33.85 - dd, a, zz),
                   fv, 9.55, 1.55, trim, lod)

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
    m.beam(_tw(4.0, 0.0, 28.3), _tw(30.4, 0.0, 28.3), 0.30, trim, depth=0.38, sides=4)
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
                # Weathering offset and gablet on each choir buttress.
                _ubox(m, bu - 0.80, bu + 0.80, sv * 9.3, sv * 11.3, 10.2, 10.7, wall)
                _ugable(m, bu - 0.80, bu + 0.80, sv * 9.3, sv * 11.15, 16.4, 17.6, roof, trim)
        for bu, bv in ((31.6, -6.8), (35.0, 0.0), (31.6, 6.8)):
            _ubox(m, bu - 0.85, bu + 0.85, bv - 0.85, bv + 0.85, BASE, 15.8, trim)
            _ubox(m, bu - 0.92, bu + 0.92, bv - 0.92, bv + 0.92, 9.8, 10.4, wall)
            _ugable(m, bu - 0.85, bu + 0.85, bv - 0.85, bv + 0.85, 15.8, 17.0, roof, trim)
            if lod == 0:
                pinnacle(m, bu, bv, 17.0, 0.62, 2.5, trim, lod)
        for wu in (7.2, 13.7, 20.2, 24.8):
            for sv in (-1.0, 1.0):
                _lancet(m, _side_frame(sv * 9.5, 0.0, sv), wu, 3.5, 12.8, 2.2, void, trim, lod)
        # Apse face lancets, each on its own face of the polygonal chevet.
        for i in (1, 2, 3):
            _lancet(m, _wall_frame(choir_pts[i], choir_pts[i + 1]), 0.0, 3.5, 12.6,
                    2.2, void, trim, lod)

    # ------------------------------------------------------------------
    # 3. ATTACHED RENAISSANCE/BAROQUE SIDE CHAPELS & SACRISTIES (matching way/40793095!)
    #    Visible clearly wrapping both flanks of nave & choir in ref_02.jpg
    # ------------------------------------------------------------------
    # Flanking side chapel galleries along N (+V) and S (-V) of nave
    _ubox(m, -27.5, 4.0, -21.5, -15.2, BASE, 9.4, wall)
    _ugable(m, -27.7, 4.2, -21.7, -15.0, 9.4, 12.6, roof, wall, hip_u1=2.0)
    _ubox(m, -27.5, 4.0,  15.2,  19.8, BASE, 9.4, wall)
    _ugable(m, -27.7, 4.2,  15.0,  20.0, 9.4, 12.6, roof, wall, hip_u1=2.0)
    # Buttresses with stepped weatherings along both chapel flanks.
    for bu in (-26.4, -21.4, -16.4, -11.4, 3.7):
        _buttress(m, bu, -21.5, -23.0, BASE, 9.0, 0.62, wall, trim, lod)
        _buttress(m, bu, 19.8, 21.3, BASE, 9.0, 0.62, wall, trim, lod)
    # Tall traceried chapel lancets between the buttresses.
    for wu in (-24.0, -19.0, -14.0, -9.0, 0.5):
        _lancet(m, _side_frame(-21.5, 0.0, -1.0), wu, 2.4, 7.6, 1.9, void, trim, lod)
    for wu in (-24.0, -19.0, -14.0, -9.0, 1.2):
        _lancet(m, _side_frame(19.8, 0.0, 1.0), wu, 2.4, 7.6, 1.9, void, trim, lod)
    # Eave cornice and roof ridge crest on the chapel galleries.
    _ubox(m, -27.6, 4.1, -21.7, -21.3, 9.0, 9.5, trim)
    _ubox(m, -27.6, 4.1, 19.6, 20.0, 9.0, 9.5, trim)
    m.beam(_tw(-27.4, -18.35, 12.65), _tw(2.2, -18.35, 12.65), 0.26, trim, depth=0.32, sides=4)
    m.beam(_tw(-27.4, 17.5, 12.65), _tw(2.2, 17.5, 12.65), 0.26, trim, depth=0.32, sides=4)

    # Prominent projecting domed Baroque side chapels (Kampian & Wisniowiecki/St Joseph, ref_02.jpg)
    _domed_chapel(m, -2.5,  19.2, 5.8, 10.6, 5.2, wall, trim, copper_dome, void, gold, lod)
    _domed_chapel(m, -3.5, -21.8, 6.2, 10.6, 5.4, wall, trim, copper_dome, void, gold, lod)
    _domed_chapel(m,  9.5, -19.0, 5.4,  9.6, 4.5, wall, trim, copper_dome, void, gold, lod)

    # South-east & North-east sacristy/vestry wings flanking the choir (ref_02.jpg foreground)
    _ubox(m, 4.0, 24.5, -17.8, -9.2, BASE, 8.8, wall)
    _ugable(m, 3.8, 24.7, -18.0, -9.0, 8.8, 13.0, roof, wall, hip_u1=3.5)
    _ubox(m, 4.0, 29.0,  9.2,  18.6, BASE, 8.6, wall)
    _ugable(m, 3.8, 29.2,  9.0,  18.8, 8.6, 12.4, roof, wall, hip_u1=3.5)
    if lod < 2:
        for bu in (7.5, 12.5, 17.5, 22.0):
            _buttress(m, bu, -17.8, -19.3, BASE, 8.4, 0.60, wall, trim, lod)
        for bu in (7.5, 12.5, 17.5, 22.5, 27.0):
            _buttress(m, bu, 18.6, 20.1, BASE, 8.2, 0.60, wall, trim, lod)
        for wu in (9.8, 14.8, 19.8):
            _lancet(m, _side_frame(-17.8, 0.0, -1.0), wu, 2.3, 7.2, 1.7, void, trim, lod)
        for wu in (9.8, 14.8, 19.8, 24.8):
            _lancet(m, _side_frame(18.6, 0.0, 1.0), wu, 2.3, 7.0, 1.7, void, trim, lod)
        # Ridge crests.
        m.beam(_tw(4.2, -13.5, 13.05), _tw(21.2, -13.5, 13.05), 0.24, trim, depth=0.30, sides=4)
        m.beam(_tw(4.2, 13.9, 12.45), _tw(25.7, 13.9, 12.45), 0.24, trim, depth=0.30, sides=4)

    # ------------------------------------------------------------------
    # 4. SINGLE 67 M NORTHWEST BELL TOWER (u = -24.5, v = +12.0; ref_02.jpg!)
    # ------------------------------------------------------------------
    tu, tv = -24.5, 12.0
    thw = 5.75
    _ubox(m, tu - thw - 0.2, tu + thw + 0.2, tv - thw - 0.2, tv + thw + 0.2, BASE, 2.0, plinth)
    _ubox(m, tu - thw, tu + thw, tv - thw, tv + thw, 2.0, 41.2, wall)
    # Rusticated plinth blocks with alternating projections.
    if lod < 2:
        for k in range(14):
            zz = 2.1 + k * 0.5
            if zz > 5.4:
                break
            for side in range(4):
                if (k + side) % 2:
                    continue
                if side == 0:
                    _ubox(m, tu - thw, tu + thw, tv + thw, tv + thw + 0.22, zz, zz + 0.42, trim)
                elif side == 1:
                    _ubox(m, tu - thw, tu + thw, tv - thw - 0.22, tv - thw, zz, zz + 0.42, trim)
                elif side == 2:
                    _ubox(m, tu - thw - 0.22, tu - thw, tv - thw, tv + thw, zz, zz + 0.42, trim)
                else:
                    _ubox(m, tu + thw, tu + thw + 0.22, tv - thw, tv + thw, zz, zz + 0.42, trim)
    # Horizontal string courses on tower shaft
    _ubox(m, tu - thw - 0.35, tu + thw + 0.35, tv - thw - 0.35, tv + thw + 0.35, 17.5, 18.2, trim)
    _ubox(m, tu - thw - 0.35, tu + thw + 0.35, tv - thw - 0.35, tv + thw + 0.35, 28.5, 29.2, trim)
    _ubox(m, tu - thw - 0.55, tu + thw + 0.55, tv - thw - 0.55, tv + thw + 0.55, 40.4, 41.5, trim)
    # Corner pilasters running the shaft.
    if lod < 2:
        for su in (-1.0, 1.0):
            for sv in (-1.0, 1.0):
                _ubox(m, tu + su * thw - 0.45, tu + su * thw + 0.45,
                      tv + sv * thw - 0.45, tv + sv * thw + 0.45, 5.4, 40.6, trim)

    # Paired Gothic-Baroque arched belfry openings with louvers (ref_02.jpg!)
    if lod < 2:
        for sv in (-1.0, 1.0):
            for du in (-2.0, 2.0):
                _lancet(m, _side_frame(tv + sv * thw, tu, sv), du, 30.9, 33.4, 1.5, void, trim, lod, tracery=False)
                for lz in (31.1, 32.0, 32.9):
                    m.beam(_tw(tu + du - 0.60, tv + sv * (thw + 0.06), lz),
                           _tw(tu + du + 0.60, tv + sv * (thw + 0.06), lz), 0.13, trim, depth=0.20, sides=4)
                _lancet(m, _side_frame(tv + sv * thw, tu, sv), du, 37.0, 38.9, 1.2, void, trim, lod, tracery=False)
                for lz in (37.2, 38.0):
                    m.beam(_tw(tu + du - 0.50, tv + sv * (thw + 0.06), lz),
                           _tw(tu + du + 0.50, tv + sv * (thw + 0.06), lz), 0.12, trim, depth=0.19, sides=4)
        for su in (-1.0, 1.0):
            for dv in (-2.0, 2.0):
                _lancet(m, _end_frame(tu + su * thw, tv, su), dv, 30.9, 33.4, 1.5, void, trim, lod, tracery=False)
                for lz in (31.1, 32.0, 32.9):
                    m.beam(_tw(tu + su * (thw + 0.06), tv + dv - 0.60, lz),
                           _tw(tu + su * (thw + 0.06), tv + dv + 0.60, lz), 0.13, trim, depth=0.20, sides=4)
                _lancet(m, _end_frame(tu + su * thw, tv, su), dv, 37.0, 38.9, 1.2, void, trim, lod, tracery=False)
                for lz in (37.2, 38.0):
                    m.beam(_tw(tu + su * (thw + 0.06), tv + dv - 0.50, lz),
                           _tw(tu + su * (thw + 0.06), tv + dv + 0.50, lz), 0.12, trim, depth=0.19, sides=4)
        # Clock dials on the west and north faces between the belfry tiers.
        _clock_dial(m, _end_frame(tu - thw, tv, -1.0), 0.0, 24.2, 1.60, dial, trim, hand, lod)
        _clock_dial(m, _side_frame(tv + thw, tu, 1.0), 0.0, 24.2, 1.60, dial, trim, hand, lod)
        # Small shield/clock face above the lower tier on the other faces.
        _clock_dial(m, _end_frame(tu + thw, tv, 1.0), 0.0, 24.2, 1.60, dial, trim, hand, lod)

    # 4 corner baroque copper pinnacles/vases at z = 41.5..46.0 m
    if lod < 2:
        for su in (-1.0, 1.0):
            for sv in (-1.0, 1.0):
                _ulathe(m, tu + su * 5.2, tv + sv * 5.2,
                        [(41.4, 0.75), (43.2, 0.55), (45.2, 0.18)], 8, helmet_green, smooth=True)
                _ulathe(m, tu + su * 5.2, tv + sv * 5.2,
                        [(45.1, 0.26), (45.6, 0.10)], 8, gold, smooth=True)

    # Baroque scroll volutes carrying the helmet on each face.
    if lod < 2:
        for k in range(4):
            a = math.pi / 4.0 + k * math.pi / 2.0
            ca, sa = math.cos(a), math.sin(a)
            m.beam(_tw(tu + 4.6 * ca, tv + 4.6 * sa, 40.7),
                   _tw(tu + 2.6 * ca, tv + 2.6 * sa, 43.4), 0.65, helmet_green, depth=0.8, sides=6)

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
    if lod < 2:
        for k in range(8):
            a = phase + math.tau * k / 8.0
            path = [ _tw(tu + r * math.cos(a), tv + r * math.sin(a), z) for z, r in helmet_prof ]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.16, trim, depth=0.18, sides=4)
    # Open octagonal lantern, two stages with a moulded cornice between them
    _ulathe(m, tu, tv, [(55.3, 2.05), (55.85, 2.05)], 8, helmet_green, phase=phase, smooth=False)
    _ulathe(m, tu, tv, [(55.85, 1.62), (59.0, 1.62)], 8, void, phase=phase, smooth=False)
    for i in range(8):
        a = phase + math.tau * i / 8.0
        m.beam(_tw(tu + 1.68 * math.cos(a), tv + 1.68 * math.sin(a), 55.75),
               _tw(tu + 1.68 * math.cos(a), tv + 1.68 * math.sin(a), 59.05), 0.18, helmet_green, sides=5)
    _ulathe(m, tu, tv, [(59.0, 2.02), (59.32, 2.02), (59.38, 1.80)], 8, trim,
            phase=phase, smooth=False)
    # second, smaller open lantern stage
    _ulathe(m, tu, tv, [(59.38, 1.12), (61.25, 1.12)], 8, void, phase=phase, smooth=False)
    for i in range(8):
        a = phase + math.tau * i / 8.0
        m.beam(_tw(tu + 1.20 * math.cos(a), tv + 1.20 * math.sin(a), 59.44),
               _tw(tu + 1.20 * math.cos(a), tv + 1.20 * math.sin(a), 61.2), 0.14,
               helmet_green, sides=5)
    # Upper Baroque ogee cap + finial orb + cross to exact 67.0 m
    cap_prof = [
        (61.2, 1.55),
        (61.9, 1.42),
        (62.7, 0.98),
        (63.4, 0.45),
        (64.0, 0.14),
    ]
    _ulathe(m, tu, tv, cap_prof, 14 if lod == 0 else 8, helmet_green, phase=phase, smooth=True)
    _ulathe(m, tu, tv, [(64.0, 0.16), (64.35, 0.40), (64.7, 0.14)], 8, gold, smooth=True)
    m.beam(_tw(tu, tv, 64.6), _tw(tu, tv, 67.0), 0.12, gold, sides=4)
    m.beam(_tw(tu - 0.85, tv, 66.1), _tw(tu + 0.85, tv, 66.1), 0.11, gold, sides=4)


if __name__ == "__main__":
    export("lviv-latin-cathedral", SIZE, build, grade=(-29.0, 0.0))
