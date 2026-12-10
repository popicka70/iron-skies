"""Great Lavra Bell Tower, Kyiv Pechersk Lavra — mid-1944 state (spec 0010, ukraine-west-1944).

Built 1731-1745 by Johann Gottfried Schaedel in Russian/Ukrainian Baroque-Classicism.
Total height 96.5 m to the tip of the gilded cross (four receding octagonal tiers
crowned by a gilded dome, lantern and cupola). Survived the 3 November 1941
explosion of the adjacent Dormition Cathedral intact (restored post-war only for
minor plaster/shell damage); Kyiv was liberated on 6 November 1943.

OSM anchor: way/81247740 in pinned ukraine-261204.osm.pbf (area 805.16 m2,
envelope 31.926 x 32.100 m, heading 129.314 deg; GLO-90 ground 191.86 m MSL,
relief 0.33 m).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_kyiv_lavra_bell_tower.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (31.926, 32.100)
BASE = -3.0


def _oct_ring(r, z, phase=math.pi / 8.0, n=8):
    return [(r * math.cos(phase + math.tau * i / n),
             r * math.sin(phase + math.tau * i / n), z) for i in range(n)]


def _poly_prism(m, r_bot, r_top, z0, z1, mat, n=8, phase=math.pi / 8.0):
    m.prism(_oct_ring(r_bot, z0, phase, n), _oct_ring(r_top, z1, phase, n), mat)


def _column(m, cx, cy, z0, z1, r, segs, mat_shaft, mat_cap, mat_base=None):
    h = z1 - z0
    bh = min(0.55, h * 0.08)
    ch = min(0.65, h * 0.09)
    mb = mat_base or mat_cap
    _cyl(m, cx, cy, r * 1.24, r * 1.15, z0, z0 + bh, segs, mb)
    _cyl(m, cx, cy, r, r * 0.88, z0 + bh, z1 - ch, segs, mat_shaft)
    _cyl(m, cx, cy, r * 0.94, r * 1.28, z1 - ch, z1, segs, mat_cap)


def _cyl(m, cx, cy, rb, rt, z0, z1, segs, mat, *, smooth=False):
    lo = [(cx + rb * math.cos(math.tau * i / segs),
           cy + rb * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + rt * math.cos(math.tau * i / segs),
           cy + rt * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    if not smooth:
        m.prism(lo, hi, mat)
        return
    start = len(m.verts)
    m.verts.extend(lo)
    m.verts.extend(hi)
    faces = [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i) for i in range(segs)]
    m.add_faces(start, faces, mat, smooth=True)
    m.add_faces(start, [tuple(reversed(range(segs))), tuple(range(segs, 2 * segs))], mat)


def _lathe(m, cx, cy, profile, segs, mat, *, phase=0.0, smooth=True):
    """Smooth non-folding surface of revolution from [(z, r), ...]."""
    start = len(m.verts)
    for z, r in profile:
        rr = max(0.03, r)
        for i in range(segs):
            a = phase + math.tau * i / segs
            m.verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
    faces = []
    for k in range(len(profile) - 1):
        r0 = k * segs
        r1 = (k + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((r0 + i, r0 + j, r1 + j, r1 + i))
    m.add_faces(start, faces, mat, smooth=smooth)
    top = (len(profile) - 1) * segs
    m.add_faces(start, [tuple(reversed(range(segs))), tuple(range(top, top + segs))], mat)


def _face_quad_box(m, cx, cy, nx, ny, z0, z1, half_w, depth_out, mat):
    """Box flush on a polygon face centred at (cx, cy) with outward normal (nx, ny)."""
    tx, ty = -ny, nx
    pts = [
        (cx - tx * half_w, cy - ty * half_w),
        (cx + tx * half_w, cy + ty * half_w),
        (cx + tx * half_w + nx * depth_out, cy + ty * half_w + ny * depth_out),
        (cx - tx * half_w + nx * depth_out, cy - ty * half_w + ny * depth_out),
    ]
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _arched_recess(m, cx, cy, nx, ny, z0, z1, half_w, depth_out, mat, trim, lod):
    """Arched dark window/belfry opening + crisp white archivolt on a face."""
    tx, ty = -ny, nx
    spring = z1 - half_w * 0.85
    if spring <= z0 + 0.5:
        _face_quad_box(m, cx, cy, nx, ny, z0, z1, half_w, depth_out, mat)
        return
    # Rectangular lower void
    _face_quad_box(m, cx, cy, nx, ny, z0, spring, half_w, depth_out, mat)
    # Semicircular arch head
    n_arc = 8 if lod == 0 else (5 if lod == 1 else 3)
    arch_r = half_w
    arch_h = z1 - spring
    front = [(cx - tx * half_w + nx * depth_out, cy - ty * half_w + ny * depth_out, spring),
             (cx + tx * half_w + nx * depth_out, cy + ty * half_w + ny * depth_out, spring)]
    for i in range(1, n_arc):
        a = math.pi * (i / n_arc)
        u = arch_r * math.cos(a)
        dz = arch_h * math.sin(a)
        front.append((cx + tx * u + nx * depth_out, cy + ty * u + ny * depth_out, spring + dz))
    m.add(front, [tuple(range(len(front)))], mat)
    if lod < 2:
        # White frame jambs & sill
        _face_quad_box(m, cx, cy, nx, ny, z0 - 0.35, z0 + 0.08, half_w + 0.32, depth_out + 0.16, trim)
        for sgn in (-1.0, 1.0):
            _face_quad_box(m, cx + tx * sgn * (half_w + 0.18), cy + ty * sgn * (half_w + 0.18),
                           nx, ny, z0, spring, 0.18, depth_out + 0.12, trim)
        # Arch crown trim
        for i in range(n_arc):
            a0 = math.pi * (i / n_arc)
            a1 = math.pi * ((i + 1) / n_arc)
            p0 = (cx + tx * (arch_r + 0.16) * math.cos(a0) + nx * (depth_out + 0.12),
                  cy + ty * (arch_r + 0.16) * math.cos(a0) + ny * (depth_out + 0.12),
                  spring + (arch_h + 0.16) * math.sin(a0))
            p1 = (cx + tx * (arch_r + 0.16) * math.cos(a1) + nx * (depth_out + 0.12),
                  cy + ty * (arch_r + 0.16) * math.cos(a1) + ny * (depth_out + 0.12),
                  spring + (arch_h + 0.16) * math.sin(a1))
            m.beam(p0, p1, 0.24, trim, depth=0.22, sides=4)


def _balustrade(m, r, z, mat, lod, *, height=0.92):
    """Cornice balustrade: octagonal rails and posts along the cornice edges."""
    phase = math.pi / 8.0
    corners = [(r * math.cos(phase + math.tau * i / 8.0),
                r * math.sin(phase + math.tau * i / 8.0)) for i in range(8)]
    n_post = 4 if lod < 2 else 2
    for i in range(8):
        ax, ay = corners[i]
        bx, by = corners[(i + 1) % 8]
        for zz in (z + 0.12, z + height - 0.12):
            m.beam((ax, ay, zz), (bx, by, zz), 0.20, mat, depth=0.22, sides=4)
        for k in range(1, n_post):
            t = k / n_post
            px, py = ax + (bx - ax) * t, ay + (by - ay) * t
            _cyl(m, px, py, 0.13 if lod < 2 else 0.16, 0.10 if lod < 2 else 0.13,
                 z + 0.08, z + height - 0.08, 5, mat)
            if lod == 0:
                _cyl(m, px, py, 0.17, 0.17, z + height * 0.36, z + height * 0.60,
                     5, mat)


def _clock_dial(m, cx, cy, nx, ny, z, r, mat_rim, mat_face, mat_hand):
    """Projecting clock dial: pale rim, dark chapter face and gilded hands."""
    tx, ty = -ny, nx
    n = 24
    face = [(cx + tx * r * math.cos(math.tau * i / n) + nx * 0.10,
             cy + ty * r * math.cos(math.tau * i / n) + ny * 0.10,
             z + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(face, [tuple(range(n))], mat_face)
    for i in range(n):
        a0 = math.tau * i / n
        a1 = math.tau * (i + 1) / n
        p0 = (cx + tx * (r + 0.13) * math.cos(a0) + nx * 0.13,
              cy + ty * (r + 0.13) * math.cos(a0) + ny * 0.13,
              z + (r + 0.13) * math.sin(a0))
        p1 = (cx + tx * (r + 0.13) * math.cos(a1) + nx * 0.13,
              cy + ty * (r + 0.13) * math.cos(a1) + ny * 0.13,
              z + (r + 0.13) * math.sin(a1))
        m.beam(p0, p1, 0.20, mat_rim, depth=0.20, sides=4)
    # Hour marks and two hands, proud of the dial face.
    for i in range(12):
        a = math.tau * i / 12
        u, v = r * 0.80 * math.cos(a), r * 0.80 * math.sin(a)
        m.beam((cx + tx * u + nx * 0.14, cy + ty * u + ny * 0.14, z + v),
               (cx + tx * u * 1.13 + nx * 0.14, cy + ty * u * 1.13 + ny * 0.14,
                z + v * 1.13), 0.10, mat_rim, depth=0.10, sides=4)
    m.beam((cx + nx * 0.15, cy + ny * 0.15, z - r * 0.50),
           (cx + nx * 0.15, cy + ny * 0.15, z + r * 0.66),
           0.105, mat_hand, depth=0.10, sides=4)
    m.beam((cx - tx * r * 0.42 + nx * 0.16, cy - ty * r * 0.42 + ny * 0.16, z),
           (cx + tx * r * 0.55 + nx * 0.16, cy + ty * r * 0.55 + ny * 0.16, z),
           0.085, mat_hand, depth=0.10, sides=4)


def _cornice_band(m, r_wall, z_bot, z_top, mat_white, mat_teal, mat_roof, lod, *, roof_h=1.8, r_next=None):
    """Multi-stepped Baroque octagonal entablature with teal dentil frieze + sloped metal collar."""
    h = z_top - z_bot
    _poly_prism(m, r_wall + 0.35, r_wall + 0.35, z_bot, z_bot + h * 0.28, mat_white)
    _poly_prism(m, r_wall + 0.45, r_wall + 0.45, z_bot + h * 0.28, z_bot + h * 0.52, mat_teal)
    _poly_prism(m, r_wall + 0.85, r_wall + 1.15, z_bot + h * 0.52, z_top, mat_white)
    if lod == 0:
        # Subtle white corner brackets / broken-out ressauts over the 8 vertices
        for i in range(8):
            a = math.pi / 8.0 + math.tau * i / 8.0
            px = (r_wall + 0.72) * math.cos(a)
            py = (r_wall + 0.72) * math.sin(a)
            _cyl(m, px, py, 0.72, 0.85, z_bot + h * 0.25, z_top + 0.05, 6, mat_white)
    if roof_h > 0 and r_next is not None:
        _poly_prism(m, r_wall + 1.12, r_next + 0.25, z_top, z_top + roof_h, mat_roof)
    _balustrade(m, r_wall + 0.82, z_top, mat_white, lod)


def build(m, lod):
    # Palette calibrated for bright noon sun in Godot: weathered warm-ochre
    # stucco, dressed dark granite, warm limestone trim, dark teal friezes,
    # patinated green metal collars and a muted warm-gilt ribbed onion cupola.
    # Every linear RGB base colour is <= 0.43 so the tower never reads chalky.
    plinth = material("Lavra dressed granite plinth", (0.24, 0.23, 0.21), 0.94)
    ochre = material("Lavra golden ochre stucco", (0.38, 0.26, 0.10), 0.88)
    ochre_rustic = material("Lavra rusticated ochre", (0.34, 0.22, 0.08), 0.92)
    white = material("Lavra warm limestone trim", (0.42, 0.40, 0.36), 0.84)
    teal = material("Lavra blue-green frieze", (0.10, 0.22, 0.26), 0.78)
    roof_green = material("Ukrainian Baroque green iron", (0.09, 0.20, 0.12), 0.62, 0.18)
    void = material("Belfry arch void", (0.040, 0.038, 0.036), 0.96, double_sided=True)
    gold = material("Lavra muted warm-gilt cupola", (0.43, 0.31, 0.10), 0.34, 0.70)
    gold_rib = material("Lavra muted gilded seam", (0.38, 0.27, 0.085), 0.40, 0.66)
    bronze = material("Hanging bell bronze", (0.18, 0.14, 0.09), 0.52, 0.55)

    col_segs = 10 if lod == 0 else (7 if lod == 1 else 6)
    phase = math.pi / 8.0
    cos225 = math.cos(math.pi / 8.0)

    # ------------------------------------------------------------------
    # TIER 1: Massive octagonal rusticated base (z = BASE..17.5 m)
    # ------------------------------------------------------------------
    # OSM way/81247740 is ~32.0 m across (radius ~16.0 m)
    r1 = 15.85
    _poly_prism(m, r1 + 0.20, r1 + 0.15, BASE, 1.8, plinth, n=16, phase=0.0)
    _poly_prism(m, r1, r1, 1.8, 16.4, ochre_rustic, n=8, phase=phase)
    # Horizontal white rustication bands & base moulding
    _poly_prism(m, r1 + 0.25, r1 + 0.12, 1.8, 2.5, white, n=8, phase=phase)
    if lod == 0:
        for z_rust in (4.6, 7.4, 10.2, 13.0):
            _poly_prism(m, r1 + 0.08, r1 + 0.08, z_rust, z_rust + 0.20, white, n=8, phase=phase)

    # Portal / arched niches & oval oculus medallions on each of the 8 faces
    apothem1 = r1 * cos225
    for i in range(8):
        ang = math.tau * i / 8.0
        nx, ny = math.cos(ang), math.sin(ang)
        fcx, fcy = nx * apothem1, ny * apothem1
        if i % 2 == 0:
            # 4 cardinal entrance/portal faces with white pedimented surround + oculus above
            _arched_recess(m, fcx, fcy, nx, ny, 1.8, 8.8, 2.1, 0.24, void, white, lod)
            if lod < 2:
                _face_quad_box(m, fcx, fcy, nx, ny, 9.4, 10.1, 2.7, 0.36, white)
                _face_quad_box(m, fcx, fcy, nx, ny, 11.4, 13.8, 1.4, 0.22, void)
                _face_quad_box(m, fcx, fcy, nx, ny, 11.1, 14.1, 1.7, 0.10, white)
        else:
            # 4 diagonal faces with tall blind arch / window + oval oculus
            if lod < 2:
                _arched_recess(m, fcx, fcy, nx, ny, 4.2, 10.2, 1.5, 0.18, void, white, lod)
                _face_quad_box(m, fcx, fcy, nx, ny, 11.6, 13.6, 1.2, 0.18, void)

    _cornice_band(m, r1, 16.0, 18.8, white, teal, roof_green, lod, roof_h=1.1, r_next=13.2)

    # ------------------------------------------------------------------
    # TIER 2: 32 engaged Roman Doric columns (z = 19.9..41.5 m)
    # ------------------------------------------------------------------
    r2 = 12.6
    z2_0, z2_1 = 19.9, 41.2
    _poly_prism(m, r2 + 0.55, r2 + 0.55, z2_0, z2_0 + 1.4, white, n=8, phase=phase)
    _poly_prism(m, r2, r2, z2_0 + 1.4, z2_1, ochre, n=8, phase=phase)
    apothem2 = r2 * cos225

    for i in range(8):
        ang = math.tau * i / 8.0
        nx, ny = math.cos(ang), math.sin(ang)
        tx, ty = -ny, nx
        fcx, fcy = nx * apothem2, ny * apothem2
        # Central arched window bay per face
        _arched_recess(m, fcx, fcy, nx, ny, z2_0 + 5.2, z2_1 - 4.2, 1.55, 0.22, void, white, lod)
        # Rhythmic engaged Roman Doric colonnette range (six per face at LOD0).
        if lod < 2:
            col_offsets = ((-4.45, -2.95, -1.70, 1.70, 2.95, 4.45) if lod == 0
                           else (-3.6, -2.1, 2.1, 3.6))
            col_r = 0.56 if lod == 0 else 0.74
            for off in col_offsets:
                px = fcx + tx * off + nx * 0.52
                py = fcy + ty * off + ny * 0.52
                _column(m, px, py, z2_0 + 1.4, z2_1, col_r, col_segs, white, white, plinth)
        else:
            # LOD2: corner pilaster strips preserve silhouette
            for off in (-3.2, 3.2):
                _face_quad_box(m, fcx + tx * off, fcy + ty * off, nx, ny, z2_0 + 1.4, z2_1, 0.7, 0.65, white)
        # Clock dials on the four cardinal faces below the tier cornice.
        if lod < 2 and i % 2 == 0:
            _clock_dial(m, fcx, fcy, nx, ny, z2_1 - 2.3, 1.42,
                        white, teal, gold)

    _cornice_band(m, r2 + 0.65, 41.2, 44.0, white, teal, roof_green, lod, roof_h=1.1, r_next=9.9)

    # ------------------------------------------------------------------
    # TIER 3: Open 8-arch bell chamber with 16 Ionic columns (z = 45.1..63.0 m)
    # ------------------------------------------------------------------
    r3 = 9.5
    z3_0, z3_1 = 45.1, 62.6
    _poly_prism(m, r3 + 0.50, r3 + 0.50, z3_0, z3_0 + 1.6, white, n=8, phase=phase)
    # Recessed inner dark core so the 8 bell arches read deeply hollow!
    _poly_prism(m, r3 - 1.2, r3 - 1.2, z3_0 + 1.6, z3_1 - 1.2, void, n=8, phase=phase)
    # 8 heavy corner piers (ochre) + upper arch spandrel ring
    apothem3 = r3 * cos225
    for i in range(8):
        a_corner = phase + math.tau * i / 8.0
        px = (r3 - 0.75) * math.cos(a_corner)
        py = (r3 - 0.75) * math.sin(a_corner)
        _cyl(m, px, py, 1.45, 1.45, z3_0 + 1.6, z3_1, 6, ochre)
    # Upper continuous spandrel collar above the arches
    _poly_prism(m, r3, r3, z3_1 - 3.0, z3_1, ochre, n=8, phase=phase)
    # Hanging central bronze bell silhouette visible inside arches (LOD0/1)
    if lod < 2:
        _lathe(m, 0.0, 0.0, [(50.5, 2.1), (51.8, 1.6), (54.2, 1.1), (55.2, 0.45)], 12, bronze, smooth=True)
        # Bell yoke and rope up to the belfry spandrel: keeps the bell attached.
        m.beam((0.0, 0.0, 55.0), (0.0, 0.0, 62.7), 0.16, bronze, sides=4)
        m.beam((-1.35, 0.0, 55.1), (1.35, 0.0, 55.1), 0.20, bronze, sides=4)

    # Paired white Ionic columns flanking each of the 8 arches (16 columns) + white arch surrounds
    for i in range(8):
        ang = math.tau * i / 8.0
        nx, ny = math.cos(ang), math.sin(ang)
        tx, ty = -ny, nx
        fcx, fcy = nx * apothem3, ny * apothem3
        # White parapet rail across bottom of bell arch
        _face_quad_box(m, fcx, fcy, nx, ny, z3_0 + 1.6, z3_0 + 2.9, 2.3, 0.25, white)
        # Paired Ionic columns
        if lod < 2:
            for off in ((-3.55, -2.55, 2.55, 3.55) if lod == 0 else (-2.55, 2.55)):
                px = fcx + tx * off + nx * 0.45
                py = fcy + ty * off + ny * 0.45
                _column(m, px, py, z3_0 + 1.6, z3_1, 0.50 if lod == 0 else 0.56,
                        col_segs, white, white, plinth)
        # White arch hood over the opening
        if lod == 0:
            n_arc = 6
            spring = z3_1 - 4.8
            for k in range(n_arc):
                a0 = math.pi * (k / n_arc)
                a1 = math.pi * ((k + 1) / n_arc)
                p0 = (fcx + tx * 2.0 * math.cos(a0) + nx * 0.25,
                      fcy + ty * 2.0 * math.cos(a0) + ny * 0.25,
                      spring + 2.0 * math.sin(a0))
                p1 = (fcx + tx * 2.0 * math.cos(a1) + nx * 0.25,
                      fcy + ty * 2.0 * math.cos(a1) + ny * 0.25,
                      spring + 2.0 * math.sin(a1))
                m.beam(p0, p1, 0.28, white, depth=0.25, sides=4)

    _cornice_band(m, r3 + 0.55, 62.6, 65.1, white, teal, roof_green, lod, roof_h=1.0, r_next=7.2)

    # ------------------------------------------------------------------
    # TIER 4: Slender white Corinthian upper lantern tier (z = 66.1..79.8 m)
    # ------------------------------------------------------------------
    r4 = 6.9
    z4_0, z4_1 = 66.1, 79.2
    _poly_prism(m, r4 + 0.45, r4 + 0.45, z4_0, z4_0 + 1.3, white, n=8, phase=phase)
    _poly_prism(m, r4 - 0.9, r4 - 0.9, z4_0 + 1.3, z4_1 - 1.0, void, n=8, phase=phase)
    _poly_prism(m, r4, r4, z4_1 - 2.3, z4_1, white, n=8, phase=phase)
    apothem4 = r4 * cos225

    for i in range(8):
        a_corner = phase + math.tau * i / 8.0
        px = (r4 - 0.55) * math.cos(a_corner)
        py = (r4 - 0.55) * math.sin(a_corner)
        _cyl(m, px, py, 1.05, 1.05, z4_0 + 1.3, z4_1, 6, white)

        ang = math.tau * i / 8.0
        nx, ny = math.cos(ang), math.sin(ang)
        tx, ty = -ny, nx
        fcx, fcy = nx * apothem4, ny * apothem4
        if lod < 2:
            for off in ((-2.65, -1.75, 1.75, 2.65) if lod == 0 else (-1.75, 1.75)):
                cx_c = fcx + tx * off + nx * 0.38
                cy_c = fcy + ty * off + ny * 0.38
                _column(m, cx_c, cy_c, z4_0 + 1.3, z4_1, 0.40 if lod == 0 else 0.44,
                        col_segs, white, white, plinth)
                if lod == 0:
                    # Subtle gilded capital accent (imperial eagles / volutes on Tier 4)
                    _cyl(m, cx_c + nx * 0.25, cy_c + ny * 0.25, 0.30, 0.38, z4_1 - 1.15, z4_1 - 0.35, 6, gold)

    _cornice_band(m, r4 + 0.45, 79.2, 81.4, white, teal, gold_rib, lod, roof_h=0.5, r_next=6.3)

    # ------------------------------------------------------------------
    # CROWNING GILDED DOME, OCTAGONAL LANTERN, CUPOLA & CROSS (z = 81.9..96.5 m)
    # ------------------------------------------------------------------
    # Smooth non-folding gilded onion cupola (bulged Ukrainian Baroque profile)
    dome_segs = 24 if lod == 0 else (16 if lod == 1 else 12)
    dome_profile = [
        (81.8, 6.35),
        (82.18, 6.80),
        (82.90, 6.95),
        (83.62, 6.55),
        (84.62, 5.70),
        (85.70, 4.55),
        (86.70, 3.25),
        (87.55, 2.15),
        (88.20, 1.55),
        (88.55, 1.40),
    ]
    _lathe(m, 0.0, 0.0, dome_profile, dome_segs, gold, phase=phase, smooth=True)
    # 8 subtle standing ribs on the gilded dome
    if lod < 2:
        for i in range(8):
            a = phase + math.tau * i / 8.0
            ca, sa = math.cos(a), math.sin(a)
            pts = [((r + 0.10) * ca, (r + 0.10) * sa, z) for z, r in dome_profile]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.16, gold_rib, depth=0.14, sides=4)

    # Octagonal gilded lantern (z = 88.4..91.2 m)
    _poly_prism(m, 2.15, 2.15, 88.4, 88.9, gold_rib, n=8, phase=phase)
    _poly_prism(m, 1.85, 1.85, 88.9, 90.8, void, n=8, phase=phase)
    # 8 gilded lantern corner pilasters
    for i in range(8):
        a = phase + math.tau * i / 8.0
        _cyl(m, 1.88 * math.cos(a), 1.88 * math.sin(a), 0.20, 0.20, 88.8, 90.9, 5, gold)
    _poly_prism(m, 2.15, 2.25, 90.8, 91.25, gold_rib, n=8, phase=phase)

    # Small upper gilded cupola + orb + Orthodox cross (z = 91.25..96.5 m)
    cap_profile = [
        (91.2, 2.05),
        (91.8, 1.95),
        (92.5, 1.40),
        (93.1, 0.65),
        (93.5, 0.25),
    ]
    _lathe(m, 0.0, 0.0, cap_profile, 16 if lod == 0 else 10, gold, phase=phase, smooth=True)
    # Gilded orb (z = 93.5..94.4)
    orb_profile = [
        (93.5, 0.20), (93.72, 0.45), (93.98, 0.50), (94.22, 0.42), (94.42, 0.15),
    ]
    _lathe(m, 0.0, 0.0, orb_profile, 12 if lod == 0 else 8, gold, smooth=True)
    # Orthodox cross to exact 96.5 m apex
    m.beam((0.0, 0.0, 94.3), (0.0, 0.0, 96.5), 0.15, gold, sides=4)
    m.beam((-0.78, 0.0, 95.65), (0.78, 0.0, 95.65), 0.14, gold, sides=4)
    m.beam((-0.42, 0.0, 96.15), (0.42, 0.0, 96.15), 0.11, gold, sides=4)
    m.beam((-0.45, 0.0, 94.95), (0.45, 0.0, 95.15), 0.11, gold, sides=4)


if __name__ == "__main__":
    export("kyiv-lavra-bell-tower", SIZE, build, grade=(0.0, 0.0))
