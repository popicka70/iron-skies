"""Saint George's Cathedral (Sobor Sviatoho Yura), Lviv — mid-1944 state (spec 0010, ukraine-west-1944).

Bernard Meretyn and sculptor Johann Georg Pinsel, 1744-1760 (Baroque-Rococo),
crowning St George's Hill above Lviv. Greek-cross cathedral uniquely oriented
with its soaring Rococo entrance facade facing east (+X) toward the Metropolitan
Palace and city, approached by a double-branch stone balustrade staircase and
crowned by Pinsel's equestrian statue of St George slaying the dragon, flanking
saints (St Athanasius and St Leo), rows of carved stone Rococo urns/finials,
a tall chamfered Baroque central drum with lucarne oculi, a dark ribbed dome,
and a gilded lantern cupola and cross (~46 m apex). Survived WWII intact.

OSM anchor: way/165546187 in pinned ukraine-261204.osm.pbf (area 887.88 m2,
envelope 43.690 x 24.993 m, heading 73.7829 deg: +X ENE out the main Rococo
entrance facade toward the Metropolitan Palace, -X WSW altar/sanctuary;
GLO-90 ground 318.76 m MSL, relief 2.13 m, 317.72..319.86 m MSL). Uses
ground_fit = "max_skirt" with BASE = -5.5 m for clean hilltop seating.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_lviv_st_george_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import figure

SIZE = (43.690, 24.993)
BASE = -5.5


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _cyl(m, cx, cy, rb, rt, z0, z1, segs, mat, *, smooth=False):
    lo = [(cx + rb * math.cos(math.tau * i / segs),
           cy + rb * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + rt * math.cos(math.tau * i / segs),
           cy + rt * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    if not smooth:
        m.prism(lo, hi, mat)
        return
    st = len(m.verts)
    m.verts.extend(lo)
    m.verts.extend(hi)
    m.add_faces(st, [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i) for i in range(segs)], mat, smooth=True)
    m.add_faces(st, [tuple(reversed(range(segs))), tuple(range(segs, 2 * segs))], mat)


def _chamfer_ring(cx, cy, hx, hy, ch, z):
    return [
        (cx - hx + ch, cy - hy, z), (cx + hx - ch, cy - hy, z),
        (cx + hx, cy - hy + ch, z), (cx + hx, cy + hy - ch, z),
        (cx + hx - ch, cy + hy, z), (cx - hx + ch, cy + hy, z),
        (cx - hx, cy + hy - ch, z), (cx - hx, cy - hy + ch, z),
    ]


def _chamfer_prism(m, cx, cy, hx, hy, ch, z0, z1, mat, *, hx_t=None, hy_t=None, ch_t=None):
    lo = _chamfer_ring(cx, cy, hx, hy, ch, z0)
    hi = _chamfer_ring(cx, cy, hx_t or hx, hy_t or hy, ch_t if ch_t is not None else ch, z1)
    m.prism(lo, hi, mat)


def _lathe(m, cx, cy, profile, segs, mat, *, sx=1.0, sy=1.0, phase=0.0, smooth=True):
    st = len(m.verts)
    for z, r in profile:
        rr = max(0.03, r)
        for i in range(segs):
            a = phase + math.tau * i / segs
            m.verts.append((cx + rr * sx * math.cos(a), cy + rr * sy * math.sin(a), z))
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


def _urn(m, cx, cy, z0, scale, mat, lod):
    """Characteristic Meretyn/Pinsel Rococo stone flame-urn finial (ref_01, ref_02)."""
    if lod == 2:
        return
    segs = 8 if lod == 0 else 5
    prof = [
        (z0,               0.32 * scale),
        (z0 + 0.35 * scale, 0.22 * scale),
        (z0 + 0.85 * scale, 0.44 * scale),
        (z0 + 1.35 * scale, 0.32 * scale),
        (z0 + 1.75 * scale, 0.14 * scale),
        (z0 + 2.10 * scale, 0.05 * scale),
    ]
    _lathe(m, cx, cy, prof, segs, mat, smooth=False)


def _gable_roof(m, x0, x1, y0, y1, z0, z1, mat_roof, mat_gable, *, along_x=True):
    xm, ym = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    if along_x:
        verts = [(x0, y0, z0), (x0, y1, z0), (x0, ym, z1),
                 (x1, y0, z0), (x1, y1, z0), (x1, ym, z1)]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(0, 2, 1), (3, 4, 5)], mat_gable)
        m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)
    else:
        verts = [(x0, y0, z0), (x1, y0, z0), (xm, y0, z1),
                 (x0, y1, z0), (x1, y1, z0), (xm, y1, z1)]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(0, 1, 2), (3, 5, 4)], mat_gable)
        m.add_faces(st, [(0, 2, 5, 3), (2, 1, 4, 5)], mat_roof)


def _equestrian_st_george(m, cx, cy, z0, mat_stone, lod):
    """Pinsel's iconic equestrian statue of St George slaying the dragon atop the main front."""
    # Pedestal & rearing horse body + rider + raised spear/dragon mass (facing +X)
    _box(m, cx - 1.1, cx + 1.1, cy - 1.0, cy + 1.0, z0, z0 + 1.0, mat_stone)
    # Rearing horse torso & legs
    m.beam((cx - 0.55, cy, z0 + 1.0), (cx + 0.55, cy, z0 + 2.55), 0.68, mat_stone, depth=0.58, sides=6)
    m.beam((cx + 0.45, cy, z0 + 2.45), (cx + 0.90, cy, z0 + 3.25), 0.36, mat_stone, sides=6, end_width=0.22)
    m.beam((cx - 0.55, cy - 0.22, z0 + 1.0), (cx - 0.35, cy - 0.22, z0 + 1.95), 0.22, mat_stone, sides=5)
    m.beam((cx - 0.55, cy + 0.22, z0 + 1.0), (cx - 0.35, cy + 0.22, z0 + 1.95), 0.22, mat_stone, sides=5)
    m.beam((cx + 0.45, cy - 0.22, z0 + 2.1), (cx + 0.95, cy - 0.25, z0 + 1.7), 0.20, mat_stone, sides=5)
    m.beam((cx + 0.45, cy + 0.22, z0 + 2.1), (cx + 0.95, cy + 0.25, z0 + 1.7), 0.20, mat_stone, sides=5)
    # St George rider torso, head, billowing cloak & lance thrusting downward at the dragon
    m.beam((cx - 0.05, cy, z0 + 2.2), (cx - 0.05, cy, z0 + 3.75), 0.48, mat_stone, sides=6, end_width=0.30)
    m.beam((cx - 0.05, cy, z0 + 3.75), (cx + 0.05, cy, z0 + 4.30), 0.32, mat_stone, sides=6, end_width=0.22)
    if lod < 2:
        # Dragon beneath hooves & diagonal spear
        m.beam((cx + 0.1, cy - 0.45, z0 + 1.05), (cx + 0.9, cy + 0.45, z0 + 1.35), 0.36, mat_stone, sides=5)
        m.beam((cx - 0.4, cy + 0.3, z0 + 4.1), (cx + 1.05, cy - 0.2, z0 + 1.2), 0.10, mat_stone, sides=4)


def build(m, lod):
    # Authentic St George's Cathedral palette (st_george/ref_01.jpg, ref_02.jpg):
    # Warm pale Baroque yellow-ochre walls, crisp off-white Corinthian pilasters &
    # weathered limestone Rococo sculptures/urns, dark charcoal-slate metal dome
    # and roofs, gilded lantern domelet and cross.
    plinth = material("Hillside limestone plinth", (0.34, 0.32, 0.28), 0.94)
    ochre = material("St George Rococo yellow-ochre", (0.60, 0.52, 0.27), 0.85)
    white = material("St George cream-white trim", (0.66, 0.64, 0.58), 0.80)
    statue_stone = material("Carved sandstone statues", (0.50, 0.47, 0.41), 0.88)
    roof_slate = material("Weathered slate-grey iron roof", (0.20, 0.22, 0.24), 0.64, 0.22)
    dome_dark = material("Dark ribbed Baroque dome", (0.14, 0.16, 0.18), 0.56, 0.26)
    gold = material("Gilded lantern cap and cross", (0.85, 0.66, 0.20), 0.32, 0.72)
    void = material("Cathedral arched glazing", (0.045, 0.045, 0.048), 0.46, 0.12, double_sided=True)

    z_terrace = 2.6   # Raised stone podium level above main entrance stairs
    z_eave = 19.2     # Main church entablature height

    # ------------------------------------------------------------------
    # 1. STONE PODIUM & GREEK-CROSS BAROQUE CATHEDRAL BODY (way/165546187)
    # ------------------------------------------------------------------
    # Central transept/nave cross core: x = -13.0..+12.2, y = -12.45..+12.45
    _box(m, -13.1, 12.2, -12.48, 12.48, BASE, z_terrace, plinth)
    _box(m, -13.0, 12.1, -12.40, 12.40, z_terrace, z_eave, ochre)
    # West sanctuary/altar arm (-X): x = -21.8..-13.0, y = -6.95..+6.95
    _box(m, -21.82, -12.8, -6.96, 6.96, BASE, z_terrace, plinth)
    _box(m, -21.75, -12.8, -6.90, 6.90, z_terrace, z_eave, ochre)
    # East entrance narthex & soaring Rococo main facade (+X): x = +12.0..+18.4, y = -6.95..+6.95
    _box(m, 11.8, 18.5, -6.96, 6.96, BASE, z_terrace, plinth)
    _box(m, 11.8, 18.3, -6.90, 6.90, z_terrace, z_eave, ochre)

    # Grand double-branch ceremonial Baroque entrance staircase on +X (x = 18.3..21.82)
    _box(m, 18.3, 21.82, -6.95, 6.95, BASE, z_terrace, plinth)
    _box(m, 18.3, 21.82, -6.95, -6.25, z_terrace, z_terrace + 1.15, white)
    _box(m, 18.3, 21.82,  6.25,  6.95, z_terrace, z_terrace + 1.15, white)
    _box(m, 21.1, 21.82, -6.95,  6.95, z_terrace, z_terrace + 1.15, white)
    # Stepped stairs descending along +/-Y from the central landing
    for k in range(4):
        step_z = z_terrace * (1.0 - (k + 1) / 4.0)
        _box(m, 18.4, 21.2, -6.25 + k * 0.6, -5.6 + k * 0.6, BASE, step_z + 0.5, white)
        _box(m, 18.4, 21.2,  5.6 - k * 0.6,  6.25 - k * 0.6, BASE, step_z + 0.5, white)

    # Bold projecting white Baroque entablature around the entire Greek cross
    _box(m, -13.4, 12.5, -12.8, 12.8, z_eave - 1.2, z_eave + 0.35, white)
    _box(m, -22.1, -12.6, -7.3, 7.3, z_eave - 1.2, z_eave + 0.35, white)
    _box(m, 11.6, 18.7, -7.3, 7.3, z_eave - 1.2, z_eave + 0.35, white)

    # Separate pitched dark slate-grey roofs over the four cross arms
    _gable_roof(m, -21.9, 18.4, -7.1, 7.1, z_eave + 0.3, z_eave + 3.8, roof_slate, white, along_x=True)
    _gable_roof(m, -7.4,  7.4, -12.6, 12.6, z_eave + 0.3, z_eave + 3.8, roof_slate, white, along_x=False)
    # Lower corner chapels nestled in the 4 inner corners of the cross (z = z_terrace..16.5 m)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            cx_c = -0.4 + sx * 9.8
            cy_c = sy * 9.5
            _box(m, cx_c - 2.6, cx_c + 2.6, cy_c - 2.5, cy_c + 2.5, z_eave - 2.8, z_eave - 0.6, roof_slate)

    # ------------------------------------------------------------------
    # 2. SOARING ROCOCO MAIN FACADE (+X = +18.3), PINSEL'S ST GEORGE & SAINTS
    #    Directly matches st_george/ref_01.jpg and ref_02.jpg!
    # ------------------------------------------------------------------
    # Tall tiered Baroque-Rococo attic wall rising above the east front (z = 19.2..26.5 m)
    _box(m, 16.5, 18.5, -7.1, 7.1, z_eave, 23.0, ochre)
    _box(m, 16.3, 18.7, -7.3, 7.3, 22.6, 23.3, white)
    _box(m, 16.6, 18.4, -3.6, 3.6, 23.0, 26.8, ochre)
    _box(m, 16.4, 18.6, -4.0, 4.0, 26.4, 27.1, white)
    # Corner flanking Rococo piers on the facade attic
    for sy in (-1.0, 1.0):
        _box(m, 16.2, 18.8, sy * 5.8 - 1.3, sy * 5.8 + 1.3, z_eave, 23.8, white)
        _urn(m, 17.5, sy * 6.5, 23.8, 1.05, statue_stone, lod)
        _urn(m, 17.5, sy * 5.0, 23.8, 0.95, statue_stone, lod)
        # Flanking facade statues (St Athanasius & St Leo) at z = 19.4..22.8 m
        if lod < 2:
            def _f_front(u, z, p=0.0, y0=sy * 4.6):
                return (18.6 + p, y0 + u, z)
            figure(m, _f_front, 0.0, 19.4, 3.1, statue_stone, lod, pose=0 if sy < 0 else 1)

    # Crowning Pinsel equestrian statue of St George slaying the dragon (z = 27.1..31.6 m!)
    _equestrian_st_george(m, 17.5, 0.0, 27.1, statue_stone, lod)

    # West, North & South Rococo scrolled gables + stone urns (ref_01.jpg!)
    for sy in (-1.0, 1.0):
        yf = sy * 12.4
        _box(m, -6.5, 6.0, yf - 0.55, yf + 0.55, z_eave, 22.4, ochre)
        _box(m, -6.8, 6.3, yf - 0.70, yf + 0.70, 22.1, 22.7, white)
        _box(m, -3.2, 2.8, yf - 0.50, yf + 0.50, 22.7, 25.0, ochre)
        _urn(m, -0.2, yf, 25.0, 1.05, statue_stone, lod)
        for ux in (-5.6, 5.2):
            _urn(m, ux, yf, 22.7, 0.95, statue_stone, lod)
    # West (-X = -21.75) gable + urns
    _box(m, -21.9, -20.8, -6.8, 6.8, z_eave, 22.2, ochre)
    _box(m, -22.1, -20.7, -7.0, 7.0, 21.9, 22.5, white)
    _urn(m, -21.4,  0.0, 22.5, 1.10, statue_stone, lod)
    _urn(m, -21.4, -6.2, 22.5, 0.95, statue_stone, lod)
    _urn(m, -21.4,  6.2, 22.5, 0.95, statue_stone, lod)

    # Crisp white Corinthian pilasters & arched windows on all facades (LOD0/1)
    if lod < 2:
        # East main facade (+X = 18.3) paired pilasters, portal & large upper window
        for py in (-6.6, -5.2, -2.5, 2.5, 5.2, 6.6):
            _box(m, 18.1, 18.75, py - 0.36, py + 0.36, z_terrace, z_eave - 1.2, white)
        _box(m, 18.2, 18.5, -1.65, 1.65, z_terrace, z_terrace + 5.2, void)
        _box(m, 18.2, 18.5, -1.45, 1.45, z_terrace + 7.5, z_terrace + 12.8, void)
        # North & South transept faces
        for sy in (-1.0, 1.0):
            yf = sy * 12.4
            for px in (-12.4, -8.0, -5.6, -2.8, 2.4, 5.2, 7.6, 11.6):
                _box(m, px - 0.34, px + 0.34, yf - 0.1, yf + sy * 0.36, z_terrace, z_eave - 1.2, white)
            for wx in (-10.2, -0.2, 9.6):
                _box(m, wx - 1.15, wx + 1.15, yf - 0.1, yf + sy * 0.18, z_terrace + 5.5, z_terrace + 12.0, void)
        # West sanctuary face
        for py in (-6.5, -3.2, 3.2, 6.5):
            _box(m, -22.05, -21.65, py - 0.34, py + 0.34, z_terrace, z_eave - 1.2, white)
        _box(m, -21.95, -21.65, -1.35, 1.35, z_terrace + 6.0, z_terrace + 12.5, void)

    # ------------------------------------------------------------------
    # 3. TALL CHAMFERED BAROQUE DRUM, DARK RIBBED DOME, LANTERN & CROSS (20..46 m)
    #    Matches st_george/ref_01.jpg and ref_02.jpg
    # ------------------------------------------------------------------
    dcx, dcy = -0.3, 0.0
    z_dr0, z_dr1 = z_eave + 0.5, 31.2   # tall monumental Baroque drum (11.5 m high!)
    dhx, dhy, dch = 7.4, 6.8, 2.2
    _chamfer_prism(m, dcx, dcy, dhx + 0.4, dhy + 0.4, dch, z_dr0, z_dr0 + 1.5, white)
    _chamfer_prism(m, dcx, dcy, dhx, dhy, dch, z_dr0 + 1.5, z_dr1 - 1.0, ochre)
    # Bold projecting Baroque drum cornice + parapet balustrade
    _chamfer_prism(m, dcx, dcy, dhx + 0.65, dhy + 0.65, dch + 0.1, z_dr1 - 1.0, z_dr1 + 0.25, white)
    _chamfer_prism(m, dcx, dcy, dhx + 0.35, dhy + 0.35, dch, z_dr1 + 0.25, z_dr1 + 1.15, white)

    # Drum paired white pilasters, tall arched windows, and crowning ring of 8 stone urns!
    if lod < 2:
        for sy in (-1.0, 1.0):
            yf = dcy + sy * dhy
            _box(m, dcx - 1.35, dcx + 1.35, yf - 0.1, yf + sy * 0.20, z_dr0 + 3.2, z_dr1 - 2.4, void)
            for px in (-4.4, -2.5, 2.5, 4.4):
                _box(m, dcx + px - 0.32, dcx + px + 0.32, yf - 0.1, yf + sy * 0.34, z_dr0 + 1.5, z_dr1 - 1.0, white)
        for sx in (-1.0, 1.0):
            xf = dcx + sx * dhx
            _box(m, xf - 0.1, xf + sx * 0.20, dcy - 1.35, dcy + 1.35, z_dr0 + 3.2, z_dr1 - 2.4, void)
            for py in (-3.8, -2.2, 2.2, 3.8):
                _box(m, xf - 0.1, xf + sx * 0.34, dcy + py - 0.32, dcy + py + 0.32, z_dr0 + 1.5, z_dr1 - 1.0, white)
        # Ring of 8 carved stone urns + 4 oval lucarne dormers around the dome base (ref_01!)
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                _urn(m, dcx + sx * (dhx - 0.9), dcy + sy * (dhy - 0.9), z_dr1 + 1.15, 0.95, statue_stone, lod)
        for dx_l, dy_l in ((dhx - 0.4, 0), (-dhx + 0.4, 0), (0, dhy - 0.4), (0, -dhy + 0.4)):
            _box(m, dcx + dx_l - 0.8, dcx + dx_l + 0.8, dcy + dy_l - 0.8, dcy + dy_l + 0.8, z_dr1 + 0.9, z_dr1 + 3.2, white)
            _box(m, dcx + dx_l - 0.45, dcx + dx_l + 0.45, dcy + dy_l - 0.45, dcy + dy_l + 0.45, z_dr1 + 1.4, z_dr1 + 2.6, void)
            _urn(m, dcx + dx_l, dcy + dy_l, z_dr1 + 3.2, 0.55, statue_stone, lod)

    # Dark slate-ribbed Baroque dome (z = 32.0..37.6 m)
    dome_segs = 24 if lod == 0 else (16 if lod == 1 else 10)
    dome_prof = [
        (32.0, 6.65),
        (33.2, 6.20),
        (34.6, 5.20),
        (35.9, 3.85),
        (37.0, 2.55),
        (37.7, 1.95),
    ]
    _lathe(m, dcx, dcy, dome_prof, dome_segs, dome_dark, sx=1.04, sy=0.96, smooth=True)
    if lod < 2:
        for i in range(8):
            a = math.pi / 8.0 + math.tau * i / 8.0
            ca, sa = math.cos(a), math.sin(a)
            pts = [(dcx + (r + 0.12) * 1.04 * ca, dcy + (r + 0.12) * 0.96 * sa, z) for z, r in dome_prof]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.18, white, depth=0.14, sides=4)

    # White Baroque octagonal lantern (37.6..41.2 m) + gilded domelet + cross to 46.0 m
    _cyl(m, dcx, dcy, 2.15, 2.15, 37.6, 38.05, 8, white)
    _cyl(m, dcx, dcy, 1.85, 1.85, 38.05, 40.8, 8, void)
    for i in range(8):
        a = math.pi / 8.0 + math.tau * i / 8.0
        _cyl(m, dcx + 1.88 * math.cos(a), dcy + 1.88 * math.sin(a), 0.18, 0.18, 38.0, 40.9, 5, white)
    _cyl(m, dcx, dcy, 2.25, 2.35, 40.8, 41.25, 8, white)
    # Gilded crown cupola + orb + cross (41.25..46.0 m)
    cap_prof = [
        (41.20, 2.00), (41.80, 1.88), (42.50, 1.25), (43.10, 0.55), (43.55, 0.16),
    ]
    _lathe(m, dcx, dcy, cap_prof, 14 if lod == 0 else 8, gold, smooth=True)
    m.beam((dcx, dcy, 43.4), (dcx, dcy, 46.0), 0.12, gold, sides=4)
    m.beam((dcx - 0.70, dcy, 45.05), (dcx + 0.70, dcy, 45.05), 0.10, gold, sides=4)
    m.beam((dcx - 0.36, dcy, 45.55), (dcx + 0.36, dcy, 45.55), 0.08, gold, sides=4)


if __name__ == "__main__":
    export("lviv-st-george-cathedral", SIZE, build, grade=(18.5, 0.0))
