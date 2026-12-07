"""Valletta Grand Harbour Bastions & Curtains, Malta — mid-1944 state (spec 0010, med-islands-1944).

16th-17th century Knights of St John artillery fortifications lining the Grand Harbour
front of Valletta (Francesco Laparelli / Girolamo Cassar, 1566-1571; Lascaris Bastion
1640s; Upper & Lower Barrakka loggias 1661 / 1810):
- St Peter & Paul Bastion crowned by the Upper Barrakka Gardens colonnaded round-arch loggia
- Saluting Battery terrace & curved multi-tier casemated Lascaris Bastion
- St Barbara Bastion & Grand Harbour curtain wall
- St Christopher Bastion crowned by the Lower Barrakka Doric temple (Ball Monument)
- St Lazarus Curtain & outer Carafa Enceinte wrapping the seaward toe of Fort St Elmo

Mid-1944 state:
- Standing honey globigerina-limestone bastions and curtains along Grand Harbour
  (weathered and shrapnel-scarred from the 1940-42 Siege of Malta; no 1992 Siege Bell
  War Memorial on Lower Barrakka, and no 2012 Upper Barrakka panoramic glass lift).

OSM anchor: way/1433725558 (Saluting Battery, 69.031 x 22.812 m, grid bearing 15.8296 deg,
H_max = 48.00 m MSL on europe-30m-tiles-1944, ground_fit = "max_skirt"). Following the
Bergamo Mura Venete pattern, Saluting Battery anchors the model without blanketing
Valletta's streets, while the mesh traces all 6 verified OSM Grand Harbour citywalls
chains (~2.6 km total) at exact local europe-30m-tiles-1944 elevations with deep battered
limestone footings descending to harbour water level.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_valletta_harbour_bastions.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (69.031, 22.812)

# Verified OSM Grand Harbour citywalls chains in Saluting Battery frame (hdg 15.8296 deg).
# Each vertex is (x, y, dz_from_Hmax) where H_max = 48.00 m MSL (europe-30m-tiles-1944).
# Winding verified: right normal (-n) faces downhill / Grand Harbour sea on every chain.
CHAINS = [
    # way/1247825746: Lascaris Bastion & St Peter & Paul lower front (346 m)
    [
        (-38.8, -11.7, -19.3), (-39.7, -28.2, -26.8), (-36.8, -29.6, -26.3),
        (-12.3, -45.6, -24.4), (-4.9, -50.0, -24.4), (-6.2, -56.3, -27.4),
        (-9.6, -74.4, -37.3), (14.6, -82.1, -41.5), (15.4, -82.7, -41.8),
        (26.2, -67.2, -33.5), (62.0, -28.6, -20.5), (65.5, -19.6, -16.7),
        (68.5, -0.5, -8.3), (183.0, -25.0, -21.0), (178.2, -28.4, -23.1),
        (186.3, -39.9, -27.6),
    ],
    # way/339468021: Upper Barrakka / St Peter & Paul Bastion upper scarp (404 m)
    [
        (-28.6, 169.7, 1.0), (-32.2, 194.3, 4.0), (-18.0, 197.0, 7.1),
        (-16.2, 181.7, 5.0), (-7.4, 144.1, 3.7), (-2.2, 117.1, 6.9),
        (3.9, 87.5, 10.4), (-5.2, 83.2, 10.5), (-12.7, 99.4, 9.3),
        (-19.0, 97.9, 7.4), (-23.0, 86.7, 6.2), (-27.5, 54.5, 5.1),
        (-32.3, 25.2, 0.1), (-34.5, 11.4, -6.9), (-33.7, -10.6, -16.8),
        (-37.1, -12.3, -18.9), (33.3, -19.9, -11.8), (49.6, -21.2, -15.5),
        (65.1, -21.9, -17.8),
    ],
    # way/1120036724: St Barbara Bastion & Grand Harbour curtain (489 m)
    [
        (186.3, -39.9, -27.6), (188.0, -42.3, -28.2), (186.4, -50.3, -31.7),
        (190.4, -54.5, -32.4), (283.2, -115.2, -35.2), (352.0, -158.4, -33.0),
        (372.0, -139.7, -18.8), (472.6, -248.4, -22.2), (458.4, -266.9, -31.0),
        (506.7, -331.8, -32.6),
    ],
    # way/141054680: St Christopher Bastion / Lower Barrakka face (138 m)
    [
        (510.0, -344.1, -38.5), (515.0, -355.3, -42.2),
        (607.6, -304.9, -40.3), (604.8, -284.6, -31.5),
    ],
    # way/1485907349 (nodes 0..27): St Lazarus Curtain & Fort St Elmo outer Carafa Enceinte (1,207 m)
    [
        (609.9, -282.5, -32.0), (763.6, -245.3, -25.8), (769.8, -269.4, -38.6),
        (813.8, -269.7, -38.2), (841.6, -271.9, -40.5), (871.6, -270.2, -45.1),
        (874.9, -245.7, -34.9), (936.6, -238.0, -37.4), (1085.8, -221.5, -33.3),
        (1095.9, -233.0, -37.5), (1161.5, -228.2, -40.3), (1152.7, -188.4, -36.7),
        (1146.0, -189.9, -34.6), (1139.0, -117.4, -36.2), (1150.2, -115.8, -39.8),
        (1155.0, -78.4, -44.0), (1127.9, -53.5, -40.3), (1119.7, -60.4, -37.9),
        (1074.9, 1.9, -34.6), (1087.5, 9.5, -39.2), (1070.5, 39.9, -43.5),
        (1037.3, 37.7, -42.8), (950.3, 28.1, -43.5), (937.1, 5.8, -37.8),
        (834.2, 54.1, -38.8),
    ],
    # way/691710515 (reversed so right normal faces harbour): St Peter & Paul SW flank (206 m)
    [
        (-46.8, 136.6, -2.9), (-46.1, 118.3, -2.3), (-51.3, 80.8, -2.2),
        (-54.3, 56.3, -2.6), (-56.5, 37.8, -6.3), (-60.6, 3.1, -20.7),
        (-62.8, -4.8, -24.9), (-94.0, 14.6, -28.0), (-114.4, 31.1, -30.4),
    ],
]

# Gardjola (Maltese watchtower turret) coordinates along Grand Harbour bastion salients
GARDJOLI = [
    (15.4, -82.7, -41.8),    # Lascaris Bastion harbour salient
    (352.0, -158.4, -33.0),  # St Barbara Bastion angle
    (515.0, -355.3, -42.2),  # St Christopher / Lower Barrakka salient
    (871.6, -270.2, -45.1),  # St Lazarus salient
    (1161.5, -228.2, -40.3), # Fort St Elmo SE sea tip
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


def _add_wall_segment(m, p0, p1, lod, stone, stone_dark, trim, earth, *, scarp_h=8.5, footing=22.0):
    """Terrain-following battered Maltese artillery scarp wall (right normal = seaward)."""
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    dx, dy = x1 - x0, y1 - y0
    seg_len = math.hypot(dx, dy)
    if seg_len < 1.0:
        return
    tx, ty = dx / seg_len, dy / seg_len
    # Right normal (+dy, -dx) faces seaward/downhill; left normal (-dy, +dx) faces landward
    ox, oy = dy / seg_len, -dx / seg_len
    ix, iy = -ox, -oy

    ext = 0.65 if seg_len > 4.0 else 0.25
    ax, ay = x0 - tx * ext, y0 - ty * ext
    bx, by = x1 + tx * ext, y1 + ty * ext

    # Clamp lowest footing to reach below sea level (-52 m relative to 48 m H_max)
    zb0 = min(z0 - footing, -52.0)
    zb1 = min(z1 - footing, -52.0)
    zc0 = z0 + scarp_h
    zc1 = z1 + scarp_h
    zp0 = zc0 + 2.1
    zp1 = zc1 + 2.1

    wall_in = 5.4
    batter = 3.0

    # Battered scarp body (bottom -> cordon)
    lo = [
        (ax + ix * wall_in, ay + iy * wall_in, zb0),
        (bx + ix * wall_in, by + iy * wall_in, zb1),
        (bx + ox * batter,  by + oy * batter,  zb1),
        (ax + ox * batter,  ay + oy * batter,  zb0),
    ]
    hi = [
        (ax + ix * wall_in, ay + iy * wall_in, zc0),
        (bx + ix * wall_in, by + iy * wall_in, zc1),
        (bx,                by,                zc1),
        (ax,                ay,                zc0),
    ]
    m.prism(lo, hi, stone_dark)

    # Upper limestone parapet (cordon -> parapet top, 1.8 m wide along outer face)
    p_in = 1.8
    lo_p = [
        (ax + ix * p_in, ay + iy * p_in, zc0),
        (bx + ix * p_in, by + iy * p_in, zc1),
        (bx,             by,             zc1),
        (ax,             ay,             zc0),
    ]
    hi_p = [
        (ax + ix * p_in, ay + iy * p_in, zp0),
        (bx + ix * p_in, by + iy * p_in, zp1),
        (bx + ix * 0.2,  by + iy * 0.2,  zp1),
        (ax + ix * 0.2,  ay + iy * 0.2,  zp0),
    ]
    m.prism(lo_p, hi_p, stone)

    # Rear rampart terrace walk (earth/limestone paving)
    if lod < 2:
        lo_e = [
            (ax + ix * wall_in, ay + iy * wall_in, zc0 - 0.5),
            (bx + ix * wall_in, by + iy * wall_in, zc1 - 0.5),
            (bx + ix * p_in,    by + iy * p_in,    zc1 - 0.5),
            (ax + ix * p_in,    ay + iy * p_in,    zc0 - 0.5),
        ]
        hi_e = [
            (ax + ix * wall_in, ay + iy * wall_in, zc0 + 0.15),
            (bx + ix * wall_in, by + iy * wall_in, zc1 + 0.15),
            (bx + ix * p_in,    by + iy * p_in,    zc1 + 0.15),
            (ax + ix * p_in,    ay + iy * p_in,    zc0 + 0.15),
        ]
        m.prism(lo_e, hi_e, earth)
        # Protruding horizontal torus cordon moulding
        if seg_len > 5.0:
            m.beam(
                (x0 + ox * 0.30, y0 + oy * 0.30, zc0),
                (x1 + ox * 0.30, y1 + oy * 0.30, zc1),
                0.70, trim, depth=0.65, sides=4,
            )


def _add_saluting_battery_and_upper_barrakka(m, lod, stone, stone_dark, trim, earth, void, iron):
    """Saluting Battery (anchor), curved Lascaris Bastion, and Upper Barrakka Gardens Loggia."""
    # 1. Saluting Battery terrace filling anchor way/1433725558 (69.03 x 22.81 m)
    # Terrace platform sits at z = -0.5 m (~47.5 m MSL) with deep battered harbour scarp to -28 m
    m.block(0.0, 0.0, -28.0, 68.4, 22.2, 27.5, stone_dark)
    # Terrace paving deck
    m.block(0.0, 1.0, -0.5, 67.0, 19.0, 0.8, earth)
    # Harbour-facing (-Y) parapet with 8 cannon embrasures (Saluting Battery!)
    m.block(0.0, -9.8, -0.5, 68.2, 2.2, 2.4, stone)
    if lod < 2:
        for i in range(8):
            gx = -28.0 + i * 8.0
            # Dark embrasure opening & saluting cannon barrel silhouette
            m.block(gx, -10.2, 0.6, 1.5, 2.5, 1.3, void)
            if lod == 0:
                m.beam((gx, -8.5, 1.0), (gx, -11.4, 1.15), 0.32, iron, sides=6)

    # 2. Curved Multi-Tier Casemated Lascaris Bastion (SE below Saluting Battery: ref harbour_sommer.jpg!)
    # Massive rounded bastion nose at (15.0, -68.0) with twin rows of dark arched gun embrasures
    lx, ly = 11.0, -62.0
    sides = (20, 14, 8)[lod]
    section(m, lx, ly, [
        (-52.0, 22.5),
        (-22.0, 19.5),
        (-21.2, 20.1),  # torus cordon
        (-19.0, 19.5),
    ], stone_dark, sides)
    section(m, lx, ly, [(-19.0, 19.2), (-18.2, 18.8)], earth, sides)
    if lod < 2:
        # Two rows of dark arched casemate gun ports around the harbour-facing arc
        for k in range(7):
            ang = math.radians(-150 + k * 24)
            px = lx + 19.8 * math.cos(ang)
            py = ly + 19.8 * math.sin(ang)
            yaw = math.degrees(ang)
            _rbox(m, px, py, yaw, 0.8, 1.7, -33.0, -30.5, void)
            _rbox(m, px, py, yaw, 0.8, 1.7, -27.0, -24.5, void)

    # 3. Upper Barrakka Gardens Colonnaded Loggia (ref harbour_sommer.jpg & barrakka_va.jpg!)
    # Crowning St Peter & Paul Bastion right behind/above Saluting Battery (relation/19656097)
    # Deep solid battered terrace podium fully supporting BOTH wings of the loggia down to -24 m
    ub_podium = [
        (-28.0, 12.0), (32.0, 10.5), (60.0, 56.0), (52.0, 68.0),
        (10.0, 74.0), (-26.0, 66.0),
    ]
    m.prism([(x, y, -24.0) for x, y in ub_podium],
            [(x, y, 11.5) for x, y in ub_podium], stone_dark)
    m.prism([(x, y, 11.5) for x, y in ub_podium],
            [(x, y, 12.2) for x, y in ub_podium], earth)

    # Iconic arched colonnade loggia (two wings along the harbour overlook, round limestone arches!)
    def add_arcade(x0, y0, x1, y1, n_arches, z0, h):
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        yaw = math.degrees(math.atan2(dy, dx))
        nx, ny = dy / ln, -dx / ln  # seaward normal
        mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        # Solid masonry base plinth beneath the arcade
        _rbox(m, mx, my, yaw, ln + 2.0, 4.4, z0 - 2.0, z0 + 0.5, stone_dark)
        # Continuous stone entablature & parapet crowning the colonnade
        _rbox(m, mx, my, yaw, ln + 1.6, 3.6, z0 + h - 2.0, z0 + h, trim)
        bay = ln / n_arches
        for i in range(n_arches + 1):
            t = i / n_arches
            px, py = x0 + dx * t, y0 + dy * t
            _rbox(m, px, py, yaw, 1.45, 3.3, z0, z0 + h - 1.8, stone)
            if i < n_arches and lod < 2:
                ax, ay = x0 + dx * (i + 0.5) / n_arches, y0 + dy * (i + 0.5) / n_arches
                # Shaded arch recess backing
                _rbox(m, ax - nx * 1.35, ay - ny * 1.35, yaw, bay - 1.4, 0.5, z0 + 0.4, z0 + h - 2.2, void)
                # Stepped round-arch spandrel haunches so the openings read arched, not square
                for sgn in (-1.0, 1.0):
                    hx = ax + (dx / ln) * sgn * (bay * 0.28)
                    hy = ay + (dy / ln) * sgn * (bay * 0.28)
                    _rbox(m, hx, hy, yaw, bay * 0.28, 3.25, z0 + h - 3.6, z0 + h - 1.9, stone)
                _rbox(m, ax, ay, yaw, bay - 1.0, 3.25, z0 + h - 2.7, z0 + h - 1.9, stone)

    add_arcade(-24.0, 16.0, 29.5, 14.5, 9, 12.0, 9.2)
    add_arcade(29.5, 14.5, 55.5, 56.5, 7, 12.0, 9.2)


def _add_lower_barrakka_temple(m, lod, stone, trim, void):
    """Lower Barrakka Gardens neoclassical Doric temple (Ball Monument, 1810; ref sommer_elmo_lh.jpg)."""
    # Crowning St Christopher Bastion at approx (548, -310), z_ground ~ -34 m -> bastion top ~ -23 m
    cx, cy, z0, yaw = 548.0, -310.0, -23.5, 28.0
    # Stepped limestone stylobate podium
    _rbox(m, cx, cy, yaw, 15.0, 11.0, z0 - 12.0, z0, stone)
    _rbox(m, cx, cy, yaw, 14.0, 10.0, z0, z0 + 1.4, trim)
    # Inner cella core
    _rbox(m, cx, cy, yaw, 9.2, 5.8, z0 + 1.4, z0 + 7.2, stone)
    # Doric colonnade (4 x 6 columns visible from harbour in sommer_elmo_lh.jpg!)
    if lod < 2:
        for i in range(6):
            lx = -5.6 + i * 2.24
            for ly in (-3.8, 3.8):
                px, py = _rot(cx, cy, yaw, lx, ly)
                section(m, px, py, [(z0 + 1.4, 0.42), (z0 + 7.2, 0.34)], trim, (8, 6, 4)[lod])
    # Classical entablature & low triangular gabled temple roof
    _rbox(m, cx, cy, yaw, 13.8, 9.8, z0 + 7.2, z0 + 8.6, trim)
    _rbox(m, cx, cy, yaw, 13.6, 9.6, z0 + 8.6, z0 + 10.6, stone, top_scale=0.15)


def _add_gardjola(m, x, y, z_ground, lod, stone, trim, void):
    """Characteristic Maltese polygonal stone watchtower turret (gardjola) at bastion salient."""
    if lod == 2:
        return
    z0 = z_ground + 8.2
    sides = (8, 6, 6)[lod]
    # Corbelled stone bracket + octagonal turret shaft + domed limestone cap
    section(m, x, y, [
        (z0 - 2.5, 0.45),
        (z0, 1.35),
        (z0 + 3.2, 1.25),
        (z0 + 3.5, 1.45),
        (z0 + 4.4, 0.95),
        (z0 + 5.0, 0.15),
    ], trim if lod == 0 else stone, sides)
    if lod == 0:
        # Dark peep-window band
        section(m, x, y, [(z0 + 1.4, 1.30), (z0 + 2.3, 1.30)], void, sides)


def build(mesh, lod):
    # Warm golden Maltese globigerina limestone calibrated in linear RGB for noon Mediterranean sun
    stone = material("Globigerina limestone parapet", (0.40, 0.29, 0.15), 0.89)
    stone_dark = material("Salt-weathered harbour scarp", (0.26, 0.19, 0.10), 0.93)
    trim = material("Dressed limestone cordon", (0.48, 0.36, 0.20), 0.85)
    earth = material("Bastion terreplein", (0.30, 0.22, 0.13), 0.95)
    iron = material("Saluting battery cannon", (0.12, 0.12, 0.12), 0.65, 0.45)
    void = material("Casemate and arch shadow", (0.055, 0.050, 0.045), 0.96, double_sided=True)

    # 1. All six verified OSM Grand Harbour bastion & curtain chains
    for chain in CHAINS:
        for p0, p1 in zip(chain, chain[1:]):
            _add_wall_segment(mesh, p0, p1, lod, stone, stone_dark, trim, earth)

    # 2. Saluting Battery, Lascaris Bastion & Upper Barrakka Gardens colonnaded loggia
    _add_saluting_battery_and_upper_barrakka(mesh, lod, stone, stone_dark, trim, earth, void, iron)

    # 3. Lower Barrakka Doric temple on St Christopher Bastion
    _add_lower_barrakka_temple(mesh, lod, stone, trim, void)

    # 4. Maltese gardjoli watch-turrets at key harbour bastion salients
    for gx, gy, gz in GARDJOLI:
        _add_gardjola(mesh, gx, gy, gz, lod, stone, trim, void)


if __name__ == "__main__":
    export("valletta-harbour-bastions", SIZE, build, grade=(29.84, 9.99))
