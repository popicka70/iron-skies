"""Fort St Elmo (Forti Sant'Iermu), Valletta, Malta — mid-1944 state (spec 0010, med-islands-1944).

16th-century star fort (built 1552, rebuilt after the 1565 Great Siege, enlarged with
Vendome Bastion 1614, Carafa Enceinte 1687, and British 19th/20th-century coastal
defence works) commanding the tip of the Sciberras Peninsula between Grand Harbour
and Marsamxett Harbour.

Published dimensions & facts:
- Star fort & upper enceinte envelope: 196.83 x 115.98 m (relation/7893491, 14,852 m2).
- Highest bastion/cavalier crown ~36-42 m MSL; Fort St Elmo Lighthouse rose ~17 m above
  its bastion to ~50 m MSL (static red / flashing red-white harbour beacon; shrapnel-scarred
  in 1940-42).
- Mid-1944 state: Fort St Elmo took 69 direct hits during the 1940-42 Siege of Malta;
  standing battered honey globigerina-limestone ramparts, St Anne's Chapel (way/552448494),
  parade-ground barracks (with one bomb-damaged roofless bay), cylindrical St Elmo
  Lighthouse, and the two distinctive WWII British coastal-defence fire-control /
  observation towers crowning the seaward bastion (Abercrombie's Bastion / Cavalier).

OSM anchor: relation/7893491 in malta-261204.osm.pbf (14,851.9 m2, oriented envelope
196.827 x 115.984 m, long edge bearing 12.4326 deg: +X NNE seaward toward the harbour
mouth, -X SSW inland toward St Elmo Place, +Y WNW Marsamxett side, -Y ESE Grand Harbour).
Height source: europe-30m-tiles-1944 (H_max = 26.26 m MSL, ring relief 11.97..26.26 m,
ground_fit = "max_skirt" with deep battered footings to BASE = -22.0 m).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_fort_st_elmo.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (196.827, 115.984)
BASE = -22.0  # deep battered scarp skirt reaching sea level below the 26.26 m max_skirt datum

# Exact pinned OSM relation/7893491 outer ring in local metres (hdg 12.4326 deg, +X NNE seaward)
# Each tuple is (x, y, dz_from_Hmax) sampled from europe-30m-tiles-1944 (H_max = 26.26 m MSL).
ELMO_RING = [
    (-94.00,  54.07, -6.90), (-95.30,  50.55, -7.10), (-66.85,   8.36, -1.73),
    (-62.45,  11.99, -1.32), (-53.42,   5.65,  0.00), (-56.28, -11.22, -0.17),
    (-61.50,  -6.67, -0.35), (-62.50,  -8.32, -0.61), (-63.63, -10.17, -0.89),
    (-69.00,  -9.50, -1.44), (-70.53, -12.00, -1.80), (-98.41, -52.08, -6.60),
    (-96.41, -57.99, -8.13), (-79.75, -55.89, -7.88), (-54.54, -48.87, -5.67),
    (-47.02, -47.07, -5.00), (-35.04, -51.53, -5.95), (-34.03, -51.06, -5.84),
    ( -1.96, -54.36, -6.29), ( 26.78, -57.99, -7.25), ( 23.75, -51.24, -5.47),
    ( 26.59, -49.46, -5.16), ( 29.88, -55.50, -6.74), ( 72.95, -34.35, -5.03),
    ( 95.09, -20.97, -7.72), ( 98.41,  -4.63, -8.38), ( 97.40,   9.78, -8.96),
    ( 56.55,  27.09, -6.95), ( 22.81,  43.67, -11.16), ( 31.15,  55.96, -13.86),
    ( 29.94,  57.99, -14.30), (-35.71,  37.03, -2.94), (-44.21,  38.74, -3.37),
]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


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


def _poly_prism(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _crater(m, x, y, z, r, mat):
    """Shallow dark blast scar seated on the parade-ground surface."""
    section(m, x, y, [(z - 0.01, r), (z + 0.04, r * 0.62)], mat, 12)
    if r > 1.2:
        for k in range(6):
            a = math.tau * k / 6.0
            m.block(x + (r + 0.35) * math.cos(a), y + (r + 0.35) * math.sin(a),
                    z, 0.55, 0.45, 0.32, mat)


def _add_star_fort_walls(m, lod, stone, stone_dark, trim, earth, void, scorch):
    """Battered globigerina-limestone ramparts tracing exact OSM relation/7893491."""
    # Check signed area of ELMO_RING to guarantee outward normal points away from fort
    ring2 = [(x, y) for x, y, _ in ELMO_RING]
    area2 = sum(ring2[i][0] * ring2[(i + 1) % len(ring2)][1]
                - ring2[(i + 1) % len(ring2)][0] * ring2[i][1]
                for i in range(len(ring2)))
    # area2 > 0 means CCW -> right normal (+dy, -dx) is outward!
    out_sign = 1.0 if area2 > 0 else -1.0

    # Parade ground / upper fort courtyard platform (z = +2.8 m, i.e. ~29 m MSL,
    # keeping the fort interior level above the 26.26 m highest terrain node while
    # enclosing the entire perimeter cleanly with battered scarp walls).
    # Build a convex-decomposed / fan-capped terrace inside the ring at z = +2.8 m,
    # plus a deep solid core prism to BASE so the fort is watertight and IoU is high.
    # For non-convex polygon top cap: ear-clipping / fan around interior parade ground
    # Split ELMO_RING into 3 clean convex-ish zones for the courtyard floor (z = 2.8 m)
    # so zero faces fold across the concave V-notches!
    n = len(ELMO_RING)
    # Compute smooth outer scarp and inner rampart walk along every segment
    cordon_z = 8.4   # top of battered scarp (continuous torus cordon at ~34.7 m MSL)
    parapet_z = 10.6 # outer stone parapet crest (~36.9 m MSL)
    walk_z = 7.4     # inner terreplein / banquette walk
    wall_in = 7.8    # thick Renaissance rampart thickness inward

    for i in range(n):
        x0, y0, _ = ELMO_RING[i]
        x1, y1, _ = ELMO_RING[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        seg_len = math.hypot(dx, dy)
        if seg_len < 0.8:
            continue
        # Outward normal
        nx = out_sign * dy / seg_len
        ny = -out_sign * dx / seg_len
        # Lower battered scarp (BASE..cordon_z): flares outward by 3.2 m at BASE
        batter = 3.2
        # Slight overlap at corners by extending 0.55 m along tangent for solid mitres
        tx, ty = dx / seg_len, dy / seg_len
        ext = 0.55 if seg_len > 3.0 else 0.2
        ax, ay = x0 - tx * ext, y0 - ty * ext
        bx, by = x1 + tx * ext, y1 + ty * ext

        # Main battered scarp body (z = BASE..cordon_z)
        lo_scarp = [
            (ax - nx * wall_in, ay - ny * wall_in, BASE),
            (bx - nx * wall_in, by - ny * wall_in, BASE),
            (bx + nx * batter,  by + ny * batter,  BASE),
            (ax + nx * batter,  ay + ny * batter,  BASE),
        ]
        hi_scarp = [
            (ax - nx * wall_in, ay - ny * wall_in, cordon_z),
            (bx - nx * wall_in, by - ny * wall_in, cordon_z),
            (bx,                by,                cordon_z),
            (ax,                ay,                cordon_z),
        ]
        # Ensure CCW winding for prism bottom/top
        if out_sign < 0:
            lo_scarp.reverse()
            hi_scarp.reverse()
        m.prism(lo_scarp, hi_scarp, stone_dark)

        # Upper dressed wall & parapet (cordon_z..parapet_z, thickness 2.4 m at outer edge)
        p_in = 2.4
        lo_par = [
            (ax - nx * p_in, ay - ny * p_in, cordon_z),
            (bx - nx * p_in, by - ny * p_in, cordon_z),
            (bx,             by,             cordon_z),
            (ax,             ay,             cordon_z),
        ]
        hi_par = [
            (ax - nx * p_in, ay - ny * p_in, parapet_z),
            (bx - nx * p_in, by - ny * p_in, parapet_z),
            (bx - nx * 0.25, by - ny * 0.25, parapet_z),
            (ax - nx * 0.25, ay - ny * 0.25, parapet_z),
        ]
        if out_sign < 0:
            lo_par.reverse()
            hi_par.reverse()
        m.prism(lo_par, hi_par, stone)

        # Stone torus cordon moulding protruding on outer face at z = cordon_z
        if lod < 2 and seg_len > 3.5:
            m.beam(
                (x0 + nx * 0.28, y0 + ny * 0.28, cordon_z),
                (x1 + nx * 0.28, y1 + ny * 0.28, cordon_z),
                0.68, trim, depth=0.62, sides=6,
            )
            m.beam(
                (x0 + nx * 0.22, y0 + ny * 0.22, cordon_z + 0.34),
                (x1 + nx * 0.22, y1 + ny * 0.22, cordon_z + 0.34),
                0.30, trim, depth=0.34, sides=6,
            )
            # Lower string courses on the battered scarp.
            for zc, wd in ((6.8, 0.42), (3.9, 0.38)):
                off = batter * (cordon_z - zc) / (cordon_z - BASE)
                m.beam((x0 + nx * (off + 0.05), y0 + ny * (off + 0.05), zc),
                       (x1 + nx * (off + 0.05), y1 + ny * (off + 0.05), zc),
                       wd, trim, depth=0.40, sides=6)

        # Sea-washed bedrock ledges and a dark waterline band at the cliff foot.
        if lod == 0 and seg_len > 4.0:
            for zc in (-18.0, -14.0, -10.0, -6.0):
                off = batter * (cordon_z - zc) / (cordon_z - BASE)
                m.beam((x0 + nx * (off + 0.08), y0 + ny * (off + 0.08), zc),
                       (x1 + nx * (off + 0.08), y1 + ny * (off + 0.08), zc),
                       0.62, stone_dark, depth=0.52, sides=4)
            m.beam((x0 + nx * 3.02, y0 + ny * 3.02, BASE + 0.55),
                   (x1 + nx * 3.02, y1 + ny * 3.02, BASE + 0.55),
                   0.85, void, depth=0.55, sides=4)

        # Embrasured rampart parapet: alternating merlons and dark gun slots.
        if seg_len > 2.4:
            yaw = math.degrees(math.atan2(dy, dx))
            pitch = 2.15
            count = max(2, int(seg_len / pitch))
            for k in range(count):
                t = (k + 0.5) / count
                mx = x0 + dx * t + nx * 0.34
                my = y0 + dy * t + ny * 0.34
                _rbox(m, mx, my, yaw, 0.96, 0.58, parapet_z, parapet_z + 0.55,
                      trim if lod == 0 else stone)
            if lod == 0:
                for k in range(1, count):
                    t = k / count
                    mx = x0 + dx * t + nx * 0.24
                    my = y0 + dy * t + ny * 0.24
                    _rbox(m, mx, my, yaw, 0.62, 0.26,
                          parapet_z + 0.05, parapet_z + 0.42, void)

        # Artillery embrasure notches / dark shadow casemates along longer seaward faces
        if lod < 2 and seg_len > 12.0:
            count = max(2, int(seg_len // 11.0))
            for k in range(count):
                t = (k + 0.5) / count
                ex = x0 + dx * t
                ey = y0 + dy * t
                # Dark recessed gun embrasure slot on upper parapet
                _rbox(m, ex - nx * 0.12, ey - ny * 0.12,
                      math.degrees(math.atan2(dy, dx)), 1.5, 0.7,
                      cordon_z + 0.6, parapet_z - 0.35, void)

        # 1940-42 bomb scars / weathered limestone patches on the scarp face.
        if lod == 0 and seg_len > 5.5 and i % 3 == 0:
            for t, wd in ((0.32, 2.4), (0.68, 1.7)):
                zc = 4.8
                off = batter * (cordon_z - zc) / (cordon_z - BASE)
                _rbox(m, x0 + dx * t + nx * (off + 0.06),
                      y0 + dy * t + ny * (off + 0.06),
                      math.degrees(math.atan2(dy, dx)), wd, 0.16,
                      zc - 1.6, zc + 1.8, scorch)

    # Interior Parade Ground & Bastion Earth/Limestone Terreplein (strictly inside ring,
    # decomposed into 4 clean convex polygons so zero triangles cross concave notches)
    # 1. Central Parade Ground
    _poly_prism(m, [(-54.0, -39.0), (48.0, -45.0), (54.0, 22.0), (-35.0, 32.0), (-50.0, 12.0)],
                BASE, 3.2, earth)
    # 2. SW / Landward Left Bastion wing (-Y / Grand Harbour shoulder)
    _poly_prism(m, [(-92.0, -52.0), (-52.0, -44.0), (-54.0, -14.0), (-68.0, -14.0)],
                BASE, 7.2, earth)
    # 3. NW / Landward Right Bastion wing (+Y / Marsamxett shoulder)
    _poly_prism(m, [(-90.0, 48.0), (-42.0, 35.0), (-52.0, 10.0), (-64.0, 12.0)],
                BASE, 7.2, earth)
    # 4. NE Seaward Star Point / Abercrombie's Bastion (+X tip: x = 44..95, y = -28..+24)
    _poly_prism(m, [(44.0, -34.0), (92.0, -18.0), (95.0, -4.0), (93.0, 8.0), (54.0, 24.0)],
                BASE, 7.8, stone)
    # 5. North Marsamxett salient (x = -32..28, y = 26..53)
    _poly_prism(m, [(-32.0, 34.0), (26.0, 52.0), (24.0, 38.0), (46.0, 24.0), (-30.0, 26.0)],
                BASE, 7.0, earth)

    # 6. Chamfered triangular ravelin / counterguard on the landward SW shoulder.
    ravel = [(-93.0, -47.0), (-65.0, -42.0), (-75.0, -20.0)]
    _poly_prism(m, ravel, BASE, 6.3, stone_dark)
    _poly_prism(m, [(-90.5, -45.5), (-67.2, -41.2), (-75.0, -23.0)], 6.3, 7.3, stone)
    if lod < 2:
        for k in range(4):
            ex = -86.0 + k * 5.6
            ey = -44.3 + k * 0.9
            _rbox(m, ex, ey, 7.5, 1.8, 0.55, 6.4, 7.25, void)
    # 1940-42 blast craters and rubble on the open parade ground.
    _crater(m, -20.0, -12.0, 3.22, 1.5, scorch)
    _crater(m, 9.0, -6.0, 3.22, 1.1, scorch)
    _crater(m, 31.0, 12.0, 3.22, 1.3, scorch)
    _crater(m, -34.0, 14.0, 3.22, 1.0, scorch)


def _add_cavalier_and_wwii_towers(m, lod, stone, stone_dark, trim, concrete, roof_iron, void):
    """Upper St Elmo Cavalier, Fort St Elmo Lighthouse (17 m), and WWII twin fire-control towers."""
    # 1. Elevated Cavalier & Seaward Battery platform (way/552448496 area: x = 42..92, y = -24..+22)
    # Stepped battered artillery platform rising to z = 14.0 m (~40 m MSL).
    cav_pts = [(44.0, -24.0), (78.0, -16.0), (88.0, -3.0), (84.0, 9.0), (54.0, 20.0), (42.0, 2.0)]
    # Battered lower tier (base flared out ~1.0 m) beneath the vertical upper platform.
    base_pts = []
    cx = sum(p[0] for p in cav_pts) / len(cav_pts)
    cy = sum(p[1] for p in cav_pts) / len(cav_pts)
    for x, y in cav_pts:
        dx, dy = x - cx, y - cy
        dl = math.hypot(dx, dy) or 1.0
        base_pts.append((x + 1.0 * dx / dl, y + 1.0 * dy / dl))
    m.prism([(x, y, 6.6) for x, y in base_pts],
            [(x, y, 10.8) for x, y in cav_pts], stone_dark)
    _poly_prism(m, cav_pts, 7.5, 12.8, stone)
    # Parapet rim and crenellated upper battery walk to 14.0 m.
    _poly_prism(m, [(46.0, -22.0), (76.0, -14.5), (85.0, -3.0), (81.5, 7.5), (54.5, 18.0), (44.5, 2.0)],
                12.8, 13.7, trim)
    if lod < 2:
        rim = [(46.0, -22.0), (76.0, -14.5), (85.0, -3.0),
               (81.5, 7.5), (54.5, 18.0), (44.5, 2.0)]
        for i in range(len(rim)):
            ax, ay = rim[i]
            bx, by = rim[(i + 1) % len(rim)]
            ex, ey = bx - ax, by - ay
            seg = math.hypot(ex, ey)
            if seg < 1.0:
                continue
            yaw = math.degrees(math.atan2(ey, ex))
            cnt = max(2, int(seg // 3.6))
            for k in range(cnt):
                t = (k + 0.5) / cnt
                _rbox(m, ax + ex * t, ay + ey * t, yaw, 1.0, 0.62,
                      13.7, 14.0, stone)
    if lod == 0:
        # Deep arched casemate openings along the seaward Cavalier face.
        for k in range(5):
            ex = 56.0 + k * 5.2
            ey = -24.0 + (ex - 44.0) * 8.0 / 34.0 - 0.28
            _rbox(m, ex, ey, 13.2, 2.1, 0.5, 8.2, 11.0, void)
            _rbox(m, ex, ey, 13.2, 2.5, 0.7, 11.0, 11.35, trim)
    # Casemate bunker (way/552448497, c=(77.4, -0.8))
    _rbox(m, 76.5, -1.0, -16.0, 12.5, 7.4, 12.5, 16.2, concrete)
    if lod < 2:
        _rbox(m, 82.8, -2.8, -16.0, 0.5, 5.4, 14.3, 15.1, void)  # armoured gun slit
        _rbox(m, 76.5, -1.0, -16.0, 12.9, 7.8, 16.2, 16.5, trim)   # roof slab
        for k in (-4.5, -1.5, 1.5, 4.5):
            px, py = _rot(76.5, -1.0, -16.0, k, 3.9)
            _rbox(m, px, py, -16.0, 0.8, 0.5, 12.5, 16.2, stone_dark)  # pilasters

    # 2. Iconic Twin WWII British Coastal-Defence Fire-Control / Observation Towers
    # Two tapered rectangular stone/concrete towers with cantilevered observation heads.
    for tx, ty, th, yaw in [(58.5, -7.5, 11.8, -10.0), (61.0, 7.8, 11.2, -10.0)]:
        z0 = 12.6
        # Battered plinth, tapered shaft and projecting cantilevered head.
        _rbox(m, tx, ty, yaw, 6.2, 5.8, z0 - 0.5, z0 + 0.5, stone_dark)
        _rbox(m, tx, ty, yaw, 5.4, 5.2, z0, z0 + th - 1.6, concrete, top_scale=0.72)
        _rbox(m, tx + 0.5, ty, yaw, 5.2, 4.6, z0 + th - 1.6, z0 + th, trim)
        _rbox(m, tx + 0.5, ty, yaw, 5.6, 5.0, z0 + th, z0 + th + 0.22, concrete)
        if lod < 2:
            # Horizontal panoramic rangefinder slit on seaward face
            _rbox(m, tx + 2.55, ty, yaw, 0.6, 3.8, z0 + th - 1.35, z0 + th - 0.55, void)
            # Lower slit windows
            for wz in (z0 + 3.0, z0 + 6.4):
                _rbox(m, tx + 2.1, ty, yaw, 0.4, 1.1, wz, wz + 1.5, void)
            # Corner ribs and a small roof access hatch.
            for dx in (-2.4, 2.4):
                for dy in (-2.2, 2.2):
                    px, py = _rot(tx, ty, yaw, dx, dy)
                    _rbox(m, px, py, yaw, 0.55, 0.55, z0, z0 + th - 1.6, stone_dark)
            _rbox(m, tx - 1.4, ty - 0.8, yaw, 1.2, 1.2, z0 + th + 0.22, z0 + th + 0.9, roof_iron)

    # Low concrete command block between the twin towers
    _rbox(m, 59.5, 0.2, -10.0, 7.5, 9.2, 12.6, 16.4, stone)
    if lod < 2:
        _rbox(m, 63.3, 0.2, -10.0, 0.4, 4.4, 13.5, 15.6, void)

    # 3. Historic Fort St Elmo Lighthouse (cylindrical stone tower rising to 27.7 m)
    lx, ly, lz0 = 18.0, 2.0, 9.5
    # Battered square masonry pedestal with a stepped plinth.
    m.block(lx, ly, 3.0, 8.4, 8.4, 6.5, stone, top=(7.2, 7.2))
    m.block(lx, ly, lz0, 7.6, 7.6, 0.6, trim)
    m.block(lx, ly, lz0 + 0.6, 6.8, 6.8, 0.5, stone_dark)
    _box(m, lx - 3.4, lx + 3.4, ly - 3.4, ly + 3.4, lz0 + 1.1, lz0 + 2.0, trim)
    # Cylindrical tapered limestone shaft with string courses.
    sides = (20, 14, 8)[lod]
    section(m, lx, ly, [
        (lz0 + 2.0, 2.55),
        (lz0 + 7.0, 2.25),
        (lz0 + 12.4, 1.95),
        (lz0 + 13.4, 1.88),
    ], stone, sides)
    if lod < 2:
        for zz, rr in ((lz0 + 5.2, 2.28), (lz0 + 9.4, 2.02), (lz0 + 12.7, 1.92)):
            section(m, lx, ly, [(zz, rr + 0.05), (zz + 0.18, rr + 0.05)],
                    trim, sides)
    # Corbelled stone gallery, balustrade and dark glazed lantern cage.
    section(m, lx, ly, [
        (lz0 + 13.4, 1.88),
        (lz0 + 13.8, 2.38),
        (lz0 + 14.0, 2.38),
        (lz0 + 14.3, 2.30),
    ], trim, sides)
    if lod < 2:
        for k in range(12):
            a = math.tau * k / 12.0
            section(m, lx + 2.22 * math.cos(a), ly + 2.22 * math.sin(a),
                    [(lz0 + 14.3, 0.12), (lz0 + 14.85, 0.10)], trim, 6)
    section(m, lx, ly, [
        (lz0 + 14.3, 1.55),
        (lz0 + 15.9, 1.55),
    ], void, (14, 10, 6)[lod])
    if lod == 0:
        for k in range(6):
            a = math.tau * k / 6.0
            section(m, lx + 1.53 * math.cos(a), ly + 1.53 * math.sin(a),
                    [(lz0 + 14.3, 0.09), (lz0 + 15.9, 0.09)], trim, 6)
    # Dark domed bronze/iron cupola and finial, closing at the 27.7 m apex.
    section(m, lx, ly, [
        (lz0 + 15.9, 1.65),
        (lz0 + 16.7, 1.30),
        (lz0 + 17.5, 0.62),
        (lz0 + 17.9, 0.22),
    ], roof_iron, (14, 10, 6)[lod])
    section(m, lx, ly, [(lz0 + 17.85, 0.14), (lz0 + 18.2, 0.05)], trim, 6)


def _add_parade_buildings(m, lod, stone, stone_dark, trim, roof_iron, scorch, void):
    """St Anne's Chapel (way/552448494) and the historic Parade Ground barracks wings."""
    # 1. St Anne's Chapel (Grand Harbour side of parade ground: c=(-4.4, -38.9), ~18 x 12 m)
    cx, cy, yaw = -4.4, -38.9, -12.0
    _rbox(m, cx, cy, yaw, 13.0, 18.5, 3.0, 12.8, stone)
    # Barrel-vaulted / low-pitched stone chapel roof + west pediment gable
    _rbox(m, cx, cy, yaw, 13.4, 18.8, 12.8, 14.0, trim, top_scale=0.82)
    # Small Maltese limestone bell-cot (kampnar) on the chapel front
    bx, by = _rot(cx, cy, yaw, 0.0, 8.2)
    _rbox(m, bx, by, yaw, 3.8, 1.4, 13.8, 17.2, trim)
    if lod < 2:
        _rbox(m, bx, by, yaw, 1.6, 1.6, 14.4, 16.4, void)
    # Stepped stone gable over the chapel front and a small cross on the bell-cot.
    for i in range(4):
        px, py = _rot(cx, cy, yaw, 0.0, 8.35)
        _rbox(m, px, py, yaw, 13.2 - i * 2.4, 1.10, 14.0 + i * 0.55, 14.55 + i * 0.55,
              trim if i % 2 else stone)
    _rbox(m, bx, by, yaw, 0.22, 0.22, 17.2, 18.0, trim)
    _rbox(m, bx, by, yaw, 1.10, 0.22, 17.55, 17.77, trim)
    if lod < 2:
        # Arched west door and an oculus over it.
        px, py = _rot(cx, cy, yaw, 0.0, 9.18)
        _rbox(m, px, py, yaw, 2.1, 0.35, 3.2, 5.6, void)
        _rbox(m, px, py, yaw, 2.5, 0.45, 5.6, 5.9, trim)
        _rbox(m, px, py, yaw, 1.3, 0.30, 9.6, 10.9, void)

    # 2. Historic Barracks / Armoury blocks lining the Parade Ground (ref elmo_2.jpg)
    # Long Grand Harbour (-Y) barrack range (east of St Anne's Chapel)
    _rbox(m, 16.0, -40.5, -10.0, 26.0, 11.5, 3.0, 11.6, stone)
    _rbox(m, 16.0, -40.5, -10.0, 26.4, 11.9, 11.6, 12.6, roof_iron, top_scale=0.90)
    if lod < 2:
        _rbox(m, 16.0, -40.5, -10.0, 26.6, 12.1, 12.55, 12.95, trim)
        # Chimney stacks and roof vents along the ridge.
        for lx in (-9.0, -1.0, 7.0):
            px, py = _rot(16.0, -40.5, -10.0, lx, 0.0)
            _rbox(m, px, py, -10.0, 1.0, 0.9, 12.9, 14.0, stone_dark)
        # Courtyard arcade of recessed arches under a stone entablature.
        for i in range(5):
            px, py = _rot(16.0, -40.5, -10.0, -10.5 + i * 5.3, 5.85)
            _rbox(m, px, py, -10.0, 2.3, 0.35, 3.2, 6.4, void)
            _rbox(m, px, py, -10.0, 2.7, 0.50, 6.4, 6.75, trim)

    # Long Marsamxett (+Y) barrack range (two-storey limestone with rusted-iron verandah roofs)
    _rbox(m, -8.0, 21.5, 16.0, 44.0, 11.0, 3.0, 11.4, stone)
    # Verandah iron roof strip facing the parade ground (ref elmo_2.jpg)
    _rbox(m, -7.0, 15.2, 16.0, 42.0, 2.8, 10.6, 11.4, roof_iron)
    # Flat Maltese limestone parapet roof with one 1942 bomb-damaged / scorched bay
    _rbox(m, -14.0, 19.8, 16.0, 28.0, 11.2, 11.4, 12.2, trim)
    if lod < 2:
        # Small hipped attic roofs and stacks over the north range.
        for lx in (-20.0, -8.0, 4.0):
            px, py = _rot(-8.0, 21.5, 16.0, lx, -1.0)
            _rbox(m, px, py, 16.0, 8.0, 6.6, 12.2, 13.2, roof_iron, top_scale=0.72)
            px2, py2 = _rot(-8.0, 21.5, 16.0, lx + 3.5, 0.5)
            _rbox(m, px2, py2, 16.0, 0.9, 0.8, 13.2, 14.0, stone_dark)
    if lod < 2:
        # Long arcaded verandah and a central pediment on the courtyard face.
        for i in range(7):
            px, py = _rot(-8.0, 21.5, 16.0, -18.0 + i * 6.0, -5.62)
            _rbox(m, px, py, 16.0, 2.3, 0.35, 3.2, 6.5, void)
            _rbox(m, px, py, 16.0, 2.7, 0.50, 6.5, 6.85, trim)
        _rbox(m, -8.0, 21.5, 16.0, 12.0, 1.3, 11.4, 13.1, trim)
        # Blast-scorched plaster patches on the exposed barrack wall.
        for px, py, w in ((-20.0, 15.95, 3.0), (14.0, 15.95, 2.2)):
            _rbox(m, px, py, 16.0, w, 0.16, 4.0, 7.0, scorch)
    # Bomb-damaged roofless east end bay of the north barracks (recalling 69 direct hits)
    _rbox(m, 8.0, 26.0, 16.0, 11.0, 9.0, 3.2, 7.6, scorch)
    if lod < 2:
        # Jagged surviving wall stubs and heaps of fallen limestone.
        for i, (dx, dz, h) in enumerate(((-4.0, 7.6, 2.6), (-1.4, 7.6, 1.4),
                                         (2.2, 7.6, 2.1), (4.6, 7.6, 3.0))):
            px, py = _rot(8.0 + dx, 26.0, 16.0, 0.0, 0.0)
            _rbox(m, px, py, 16.0, 1.0, 0.9, dz, dz + h, stone)
        for i in range(6):
            px, py = _rot(8.0 + (-5.0 + i * 2.0), 26.0, 16.0, 0.0, -6.0 - (i % 2) * 1.2)
            _rbox(m, px, py, 16.0, 1.1, 0.8, 3.2, 3.2 + 0.35 + (i % 3) * 0.18, stone_dark)

    # West landward gatehouse / inner guardhouse range (x = -46..-34, y = -28..+18)
    _rbox(m, -40.0, -18.0, 0.0, 11.0, 22.0, 3.0, 11.8, stone)
    _rbox(m, -40.0, -18.0, 0.0, 11.4, 22.4, 11.8, 12.6, trim)
    _rbox(m, -40.0, 12.0, 0.0, 11.0, 16.0, 3.0, 11.2, stone)
    _rbox(m, -40.0, 12.0, 0.0, 11.4, 16.4, 11.2, 12.0, trim)
    # Central arched entrance portal passage
    _rbox(m, -40.0, -1.5, 0.0, 11.0, 11.0, 7.8, 12.2, stone)
    _rbox(m, -40.0, -1.5, 0.0, 11.2, 5.2, 3.0, 7.8, void)
    if lod == 0:
        # Rusticated quoins and a stepped central pediment on the gatehouse.
        for z in (3.4, 4.8, 6.2, 7.6, 9.0, 10.4):
            _rbox(m, -40.0, -18.0, 0.0, 11.2, 22.2, z, z + 0.15, trim)
        _rbox(m, -40.0, -1.5, 0.0, 6.2, 1.2, 12.2, 13.0, trim)

    # Window bays on parade-ground facades (LOD0/1)
    if lod < 2:
        for i in range(7):
            wx, wy = _rot(-8.0, 16.0, 16.0, -18.0 + i * 5.8, -0.1)
            _rbox(m, wx, wy, 16.0, 1.5, 0.5, 4.4, 7.0, void)
            _rbox(m, wx, wy, 16.0, 1.5, 0.5, 8.0, 10.4, void)
        for i in range(4):
            wx, wy = _rot(16.0, -34.7, -10.0, -9.0 + i * 6.0, 0.1)
            _rbox(m, wx, wy, -10.0, 1.5, 0.5, 4.4, 7.2, void)
            _rbox(m, wx, wy, -10.0, 1.5, 0.5, 8.2, 10.6, void)


def build(mesh, lod):
    # Warm golden Maltese globigerina limestone calibrated in linear RGB for noon Mediterranean sun
    stone = material("Globigerina limestone wall", (0.40, 0.29, 0.15), 0.89)
    stone_dark = material("Salt-weathered scarp limestone", (0.26, 0.19, 0.10), 0.93)
    trim = material("Dressed limestone cordon", (0.48, 0.36, 0.20), 0.85)
    earth = material("Limestone parade ground", (0.30, 0.22, 0.13), 0.95)
    concrete = material("WWII coastal defence concrete", (0.31, 0.27, 0.21), 0.90)
    roof_iron = material("Weathered barrack roof", (0.24, 0.14, 0.09), 0.84)
    scorch = material("1942 bomb-scarred masonry", (0.14, 0.12, 0.10), 0.96)
    void = material("Casemate and window recess", (0.055, 0.050, 0.045), 0.96, double_sided=True)

    _add_star_fort_walls(mesh, lod, stone, stone_dark, trim, earth, void, scorch)
    _add_cavalier_and_wwii_towers(mesh, lod, stone, stone_dark, trim, concrete, roof_iron, void)
    _add_parade_buildings(mesh, lod, stone, stone_dark, trim, roof_iron, scorch, void)


if __name__ == "__main__":
    export("fort-st-elmo", SIZE, build, grade=(-53.42, 5.65))
