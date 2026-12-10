"""St Mary's Basilica (Kosciol Mariacki), Krakow (spec 0010 R16b, poland-west-1944).

14th-century Brick Gothic basilica on the NE corner of Rynek Glowny, famous for
its two unequal brick west towers:
  - North Watchtower (Hejnalica, 81.0 m): square brick shaft transitioning to an
    octagonal belfry, topped by the 1478 Late Gothic multi-spired dark lead/copper
    helmet (8 slender corner spirelets around the central spire) encircled by the
    1666 gilded royal crown.
  - South Bell Tower (69.0 m): shorter square brick shaft crowned by the 1592
    Renaissance bulbous copper dome, four corner domed turrets, and double lantern.
  - Baroque west entrance porch (Francesco Placidi, 1750s) with green copper
    cupola between the towers, steep dark-lead nave/choir roof (35 m), red-brick
    buttressed clerestory with white Gothic arched window reveals, and polygonal
    eastern choir apse.

Mid-1944 state: standing intact (plain architectural exterior, no regime flags).

Round 43 (wave 43B, model-only polish) rebuilds the basilica inside the
unchanged 91.585 x 41.572 m envelope, 73.9711 deg heading, -10.0 m footings and
81.0 m Hejnalica apex: stepped corner buttresses with stone weatherings, deep
multi-light stone-traceried nave/aisle/choir lancets (including the tall apse
windows), recessed pointed blind arcades on the belfry stages, flying pinnacles
and turret spirelets around the Hejnalica crown, an ornate ribbed south porch,
and warm kiln brick with patinated verdigris-copper roofs.

OSM anchor: way/26195267 in pinned malopolskie-261201.osm.pbf; oriented envelope
91.585 x 41.572 m, +X bearing 73.9711 deg (ENE toward choir apse; -X WSW facing
Rynek Glowny).

Height source: flat europe-1944 uses carpathians-west-1944 (50 m Copernicus
GLO-30 mountain patch; 219.90 m MSL, 5.7 m local relief). -10.0 m footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet
from landmark_mesh import export, material
from masonry import section

SIZE = (91.585, 41.572)
BASE = -10.0


def make_materials():
    return {
        # Warm aged crimson Polish Gothic brick (linear RGB, all <= 0.43)
        "brick": material("MariackiBrick", (0.235, 0.085, 0.055), 0.91),
        "brick_dk": material("MariackiBrickDark", (0.155, 0.052, 0.034), 0.93),
        "brick_lt": material("MariackiBrickWarm", (0.275, 0.105, 0.065), 0.90),
        "stone": material("MariackiStoneTrim", (0.42, 0.40, 0.36), 0.89),
        "stone_dk": material("MariackiStoneDark", (0.32, 0.30, 0.27), 0.90),
        "roof": material("MariackiLeadRoof", (0.075, 0.125, 0.118), 0.62, metallic=0.28),
        "copper": material("MariackiPatinaCopper", (0.09, 0.25, 0.19), 0.50, metallic=0.38),
        "copper_dk": material("MariackiDarkCopper", (0.075, 0.115, 0.105), 0.56, metallic=0.45),
        "gold": material("MariackiCrownGold", (0.43, 0.31, 0.09), 0.27, metallic=0.82),
        "dark": material("MariackiWindowGlass", (0.028, 0.032, 0.042), 0.72),
    }


def add_smooth_revolve(m, cx, cy, z0, profile, mat, segs):
    verts = []
    for dz, r in profile:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + r * math.cos(a), cy + r * math.sin(a), z0 + dz))
    faces = []
    for k in range(len(profile) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top_s = (len(profile) - 1) * segs
    faces.append(tuple(range(top_s, top_s + segs)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)


def add_gable_prism(m, x0, x1, cy, z0, w, rise, mat):
    hw = w / 2.0
    p0 = [(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)]
    p1 = [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)]
    m.prism(p0, p1, mat)


def add_pinnacle(m, x, y, z0, w, h, brick, stone, lod):
    """Slender crocketed brick/stone Gothic pinnacle."""
    m.block(x, y, z0, w, w, h * 0.42, brick, top=(w * 0.78, w * 0.78))
    m.block(x, y, z0 + h * 0.42, w * 0.70, w * 0.70, h * 0.09, stone)
    section(m, x, y, [(z0 + h * 0.51, w * 0.46), (z0 + h * 0.76, w * 0.28),
                      (z0 + h * 0.93, w * 0.10), (z0 + h, 0.035)],
            stone, (6, 5, 4)[lod], math.pi / 4)
    if lod == 0:
        for k in range(4):
            a = math.tau * k / 4 + math.pi / 4
            for level in (0.60, 0.76):
                r = w * (0.28 * (1.0 - level) + 0.05)
                px, py = x + r * math.cos(a), y + r * math.sin(a)
                m.beam((px, py, z0 + h * level),
                       (px + 0.09 * math.cos(a), py + 0.09 * math.sin(a),
                        z0 + h * level + w * 0.20),
                       0.06, stone, sides=4, end_width=0.025)


def add_corner_buttresses(m, cx, cy, w, d, z_bottom, z_mid, z_top,
                          brick, brick_dk, stone, lod):
    """Stepped brick corner buttresses with stone weatherings on a tower shaft."""
    hw, hd = w / 2.0, d / 2.0
    for sx in (-1, 1):
        for sy in (-1, 1):
            bx = cx + sx * (hw + 0.20)
            by = cy + sy * (hd + 0.20)
            m.block(bx, by, z_bottom, 1.0, 1.0, z_mid - z_bottom, brick_dk)
            m.block(bx, by, z_mid - 0.4, 1.15, 1.15, 0.55, stone)
            m.block(bx, by, z_mid + 0.15, 0.8, 0.8, z_top - z_mid - 0.15, brick_dk)
            m.block(bx, by, z_top - 0.35, 0.95, 0.95, 0.5, stone)
            if lod == 0:
                # slender stone shaft rolls on the outer corner
                for u in (-0.28, 0.28):
                    m.beam((bx + sx * 0.42, by + u, z_bottom),
                           (bx + sx * 0.42, by + u, z_mid), 0.12, stone, sides=4)


def add_blind_arcade(m, cx, cy, z0, n_bays, bay_w, h, normal, stone, dark, lod):
    """Recessed pointed blind arcade on a flat wall face (normal in X/Y)."""
    nx, ny = normal
    for i in range(n_bays):
        u = (i - (n_bays - 1) / 2.0) * bay_w
        f = face(cx + nx * 0.06, cy + ny * 0.06, z0, nx, ny)
        m.add([f(u - bay_w * 0.34, 0.0, 0.0), f(u + bay_w * 0.34, 0.0, 0.0),
               f(u + bay_w * 0.34, h * 0.55, 0.0), f(u, h, 0.0),
               f(u - bay_w * 0.34, h * 0.55, 0.0)],
              [(0, 1, 2, 3, 4)], dark)
        n = (5, 4, 3)[lod]
        r = bay_w * 0.34
        outline = [(u - r, 0.0), (u - r, h * 0.55)]
        outline += [(u - r * math.cos(math.pi * t / (2 * n)),
                     h * 0.55 + (h - h * 0.55) * math.sin(math.pi * t / (2 * n)))
                    for t in range(n + 1)]
        outline += [(u + r * math.cos(math.pi * t / (2 * n)),
                     h * 0.55 + (h - h * 0.55) * math.sin(math.pi * t / (2 * n)))
                    for t in range(n, -1, -1)]
        outline += [(u + r, 0.0)]
        clean = []
        for uu, zz in outline:
            if not clean or abs(uu - clean[-1][0]) > 1e-6 or abs(zz - clean[-1][1]) > 1e-6:
                clean.append((uu, zz))
        pts = [f(uu, zz, 0.10) for uu, zz in clean]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            m.beam(a, b, 0.14, stone, sides=4)


def add_wall_buttress(m, x, y_face, sign, z0, z_mid, z_top, brick_dk, stone, lod):
    """Two-stage stepped nave/choir buttress with stone weatherings."""
    d1, w1 = 1.65, 1.65
    d2, w2 = 1.15, 1.15
    m.block(x, y_face + sign * d1 * 0.5, z0, w1, d1, z_mid - z0, brick_dk)
    m.block(x, y_face + sign * d1 * 0.52, z_mid - 0.42, w1 + 0.24, d1 + 0.26, 0.52, stone)
    m.block(x, y_face + sign * d2 * 0.5, z_mid + 0.10, w2, d2, z_top - z_mid - 0.10, brick_dk)
    m.block(x, y_face + sign * d2 * 0.52, z_top - 0.40, w2 + 0.28, d2 + 0.28, 0.50, stone)
    if lod == 0:
        for u in (-0.30, 0.30):
            m.beam((x + u, y_face + sign * (d2 + 0.12), z_mid + 0.4),
                   (x + u, y_face + sign * (d2 + 0.12), z_top - 0.5),
                   0.11, stone, sides=4)


def add_ridge_cresting(m, x0, x1, y, z, mat, lod, *, spacing=2.4, height=1.0):
    if lod > 1:
        return
    n = max(2, int(abs(x1 - x0) / spacing))
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        m.beam((x, y, z), (x, y, z + height), 0.10, mat, sides=4, end_width=0.04)


def add_tower_niches(m, cx, cy, w, z_levels, stone, dark, lod):
    """Characteristic white-plastered Gothic pointed arch niches on brick tower shafts."""
    if lod >= 2:
        return
    hw = w / 2.0
    for z in z_levels:
        for u in (-w * 0.22, w * 0.22):
            for dx, dy, wx, wy in (
                (u, -hw - 0.06, 1.5, 0.18), (u, hw + 0.06, 1.5, 0.18),
                (-hw - 0.06, u, 0.18, 1.5), (hw + 0.06, u, 0.18, 1.5),
            ):
                m.block(cx + dx, cy + dy, z, wx, wy, 4.6, stone)
                m.block(cx + dx * 1.015, cy + dy * 1.015, z + 0.4,
                        wx * (0.62 if wx > 0.5 else 1.0),
                        wy * (0.62 if wy > 0.5 else 1.0), 3.6, dark)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    brick_lt = mats["brick_lt"]
    stone = mats["stone"]
    stone_dk = mats["stone_dk"]
    roof = mats["roof"]
    copper = mats["copper"]
    copper_dk = mats["copper_dk"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Main High Nave (x=-34.5..+8.0, y=-7.2..+8.9) ---
    m.block(-13.2, 0.85, BASE, 42.6, 16.0, -BASE + 24.5, brick)
    # Stone plinth and clerestory stringcourse
    m.block(-13.2, 0.85, BASE + 0.4, 42.9, 16.3, 1.1, stone_dk)
    m.block(-13.2, 0.85, 13.4, 42.9, 16.3, 0.40, stone)
    m.block(-13.2, 0.85, 24.1, 43.2, 16.6, 0.6, stone)
    add_gable_prism(m, -34.5, 8.2, 0.85, 24.7, 16.4, 10.6, roof)
    add_ridge_cresting(m, -34.0, 7.8, 0.85, 35.2, copper_dk, lod)
    # West facade large Gothic window between the two towers (x = -35.0)
    m.block(-34.6, 0.2, 14.0, 0.6, 5.2, 9.6, stone)
    if lod < 2:
        lancet(m, face(-34.9, 0.85, 14.4, -1, 0), 4.4, 8.8, dark, stone, lod, lights=3)
        # West gable blind arcading and a small rose
        add_blind_arcade(m, -34.65, 0.85, 26.2, 3, 2.0, 6.0, (-1, 0), stone, dark, lod)

    # --- 2. Long Polygonal Eastern Choir (x=+7.8..+45.5, y=-9.8..+8.9) ---
    m.block(23.5, -0.4, BASE, 31.6, 17.6, -BASE + 24.2, brick)
    m.block(23.5, -0.4, BASE + 0.4, 31.9, 17.9, 1.1, stone_dk)
    m.block(23.5, -0.4, 24.2, 32.2, 18.2, 0.6, stone)
    add_gable_prism(m, 7.8, 39.2, -0.4, 24.4, 18.0, 10.4, roof)
    add_ridge_cresting(m, 8.2, 38.8, -0.4, 34.8, copper_dk, lod)
    # 5-sided polygonal east apse (x = +39.0 .. +45.6)
    n_ap = (8, 6, 5)[lod]
    section(m, 39.2, -0.4, [(BASE, 8.6), (24.2, 8.6)], brick, n_ap)
    section(m, 39.2, -0.4, [(24.2, 8.8), (34.4, 0.25)], roof, n_ap)
    # Slender Gothic choir ridge turret / fleche (z = 34.0 .. 44.0)
    section(m, 8.5, 0.0, [(33.5, 1.3), (38.5, 1.05), (44.0, 0.12)], copper, (8, 6, 4)[lod])
    if lod < 2:
        # Tall traceried chancel windows on the three east-facing apse facets
        for k in (0, 1, n_ap - 1):
            a = math.tau * k / n_ap
            b = math.tau * (k + 1) / n_ap
            mid = (a + b) / 2.0
            rr = 8.6 * math.cos(math.pi / n_ap)
            px = 39.2 + rr * math.cos(mid)
            py = -0.4 + rr * math.sin(mid)
            lancet(m, face(px, py, 11.0, math.cos(mid), math.sin(mid)),
                   3.0, 10.0, dark, stone, lod, lights=3)
        # Choir flank lancets (south face is fully exposed; north above sacristy)
        for wx in (12.0, 18.0, 24.0, 30.0, 36.0):
            lancet(m, face(wx, -9.22, 13.0, 0, -1), 2.6, 9.2, dark, stone, lod,
                   lights=2)

    # Clerestory buttresses & tall white-framed Gothic windows along nave & choir
    if lod < 2:
        for bx in (-26.0, -19.0, -12.0, -5.0, 2.0, 11.5, 18.0, 24.5, 31.0, 37.0):
            for sy in (-1, 1):
                y_wall = (-7.18 if sy < 0 else 8.92) if bx < 8.0 else (
                    -9.22 if sy < 0 else 8.42)
                add_wall_buttress(m, bx, y_wall, sy, 12.6, 18.8, 23.8,
                                  brick_dk, stone, lod)
                add_pinnacle(m, bx, y_wall + sy * 0.86, 23.85, 1.15, 3.6,
                             brick_dk, stone, lod)
                # Two-light traceried clerestory lancet above the aisle roof
                wx = bx + 3.2
                if wx < 38.0:
                    lancet(m, face(wx, y_wall + sy * 0.04, 14.6, 0, sy),
                           2.3, 7.6, dark, stone, lod, lights=2)

    # --- 3. Side Aisles & Flanking Chapels (exact OSM way/26195267 wings) ---
    # South aisle + chapels (x=-32.5..+8.2, y=-20.0..-7.0)
    m.block(-12.2, -13.6, BASE, 40.6, 13.0, -BASE + 12.8, brick)
    m.block(-12.2, -13.6, 12.8, 41.0, 13.4, 4.2, roof, top=(39.5, 2.5))
    # North aisle + chapels (x=-29.5..+8.2, y=+8.8..+20.7)
    m.block(-10.6, 14.8, BASE, 37.8, 11.8, -BASE + 12.8, brick)
    m.block(-10.6, 14.8, 12.8, 38.2, 12.2, 4.2, roof, top=(36.8, 2.4))
    # North sacristy wing along choir (x=+8.0..+33.0, y=+8.8..+17.2)
    m.block(20.5, 13.0, BASE, 24.8, 8.4, -BASE + 11.5, brick)
    add_gable_prism(m, 8.0, 33.0, 13.0, 11.5, 8.6, 3.2, roof)
    if lod < 2:
        # Stone plinth under the aisle walls
        m.block(-12.2, -20.05, BASE + 0.35, 41.0, 0.35, 1.1, stone_dk)
        m.block(-10.6, 20.75, BASE + 0.35, 38.2, 0.35, 1.1, stone_dk)
        # Large traceried aisle windows (visible in mariacki_04.jpg!)
        for wx in (-27.5, -20.5, -13.5, -6.5, 0.5, 5.5):
            lancet(m, face(wx, -20.12, 3.2, 0, -1), 2.9, 8.2, dark, stone, lod,
                   lights=3)
            lancet(m, face(wx + 1.5, 20.72, 3.2, 0, 1), 2.9, 8.2, dark, stone, lod,
                   lights=3)
        # Stepped aisle buttresses with stone weatherings and caps
        for bx in (-30.5, -23.5, -16.5, -9.5, -2.5, 4.5, 7.5):
            m.block(bx, -20.05, BASE, 1.15, 1.05, 7.15 - BASE, brick_dk)
            m.block(bx, -20.05, 7.10, 1.35, 1.25, 0.48, stone)
            m.block(bx, -20.05, 7.58, 0.86, 0.82, 4.78, brick_dk)
            m.block(bx, -20.05, 12.32, 1.08, 1.02, 0.55, stone)
        for bx in (-29.0, -22.0, -15.0, -8.0, -1.0, 5.0):
            m.block(bx, 20.70, BASE, 1.15, 1.05, 7.15 - BASE, brick_dk)
            m.block(bx, 20.70, 7.10, 1.35, 1.25, 0.48, stone)
            m.block(bx, 20.70, 7.58, 0.86, 0.82, 4.78, brick_dk)
            m.block(bx, 20.70, 12.32, 1.08, 1.02, 0.55, stone)

    # --- 4. Baroque South Porch (Kruchta, x=-20.5..-15.0, y=-20.1..-22.6) ---
    add_south_porch(m, -17.7, -21.2, stone, stone_dk, copper, copper_dk, dark, lod)

    # --- 5. Baroque West Entrance Porch (x=-45.6..-38.8, y=-4.8..+4.2) ---
    m.block(-42.0, -0.3, BASE, 6.8, 8.8, -BASE + 8.0, stone)
    m.block(-42.0, -0.3, 7.8, 7.4, 9.4, 0.7, stone)
    # Ornate green-copper Baroque porch canopy + lantern (8.5..17.5 m, visible in mariacki_04.jpg)
    prof = [(0.0, 2.9), (2.2, 2.7), (4.2, 1.9), (6.0, 2.3), (7.5, 1.2), (8.8, 0.18)]
    add_smooth_revolve(m, -41.6, -0.3, 8.5, prof, copper, (16, 10, 6)[lod])
    if lod < 2:
        # Ribs on the west porch cupola and a gold finial
        for k in range(8 if lod == 0 else 4):
            a = math.tau * k / 8
            path = [(-41.6 + (2.7 - 0.25 * i) * math.cos(a),
                     -0.3 + (2.7 - 0.25 * i) * math.sin(a), 10.7 + i * 1.55)
                    for i in range(5)]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.08, copper_dk, sides=4)
    m.beam((-41.6, -0.3, 17.2), (-41.6, -0.3, 18.1), 0.09, gold, sides=4, end_width=0.03)
    # Flanking low porch corner turrets
    for sy in (-1, 1):
        m.block(-44.8, -0.3 + sy * 2.8, BASE, 1.6, 1.6, -BASE + 9.2, stone)
        section(m, -44.8, -0.3 + sy * 2.8, [(9.2, 0.9), (11.8, 0.1)], copper, 6)

    # --- 6. NORTH WATCHTOWER ("HEJNALICA", 81.0 m, cx=-34.5, cy=+8.3) ---
    nx, ny = -34.5, 8.3
    # Square Gothic brick shaft (0 .. 46.5 m) with stepped setback
    m.block(nx, ny, BASE, 8.6, 8.6, -BASE + 36.0, brick)
    m.block(nx, ny, 35.8, 9.0, 9.0, 0.6, stone)
    m.block(nx, ny, 36.4, 8.2, 8.2, 10.6, brick)
    # Kiln-varied warm brick bands
    if lod < 2:
        for zs in (9.0, 21.0, 32.0, 41.0):
            m.block(nx, ny, zs, 8.7, 8.7, 0.9, brick_lt)
    add_corner_buttresses(m, nx, ny, 8.6, 8.6, BASE, 24.0, 46.2,
                          brick, brick_dk, stone, lod)
    add_tower_niches(m, nx, ny, 8.6, (15.5, 22.5, 29.5), stone, dark, lod)
    add_tower_niches(m, nx, ny, 8.2, (38.5,), stone, dark, lod)
    if lod < 2:
        # Recessed pointed blind arcades on the two free belfry-stage faces
        add_blind_arcade(m, nx, ny + 4.36, 15.0, 2, 3.0, 9.0, (0, 1), stone, dark, lod)
        add_blind_arcade(m, nx - 4.36, ny, 15.0, 2, 3.0, 9.0, (-1, 0), stone, dark, lod)
    # Octagonal brick upper belfry stage (47.0 .. 57.5 m) with crisp white corner ribs
    section(m, nx, ny, [(47.0, 4.35), (57.5, 4.25)], brick, 8, math.pi / 8)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8
            px, py = nx + 4.30 * math.cos(a), ny + 4.30 * math.sin(a)
            m.beam((px, py, 47.0), (px, py, 57.5), 0.48, stone, sides=4)
            # White arched watchman windows on alternating faces
            wa = math.tau * k / 8
            wx, wy = nx + 4.02 * math.cos(wa), ny + 4.02 * math.sin(wa)
            tx, ty = -math.sin(wa) * 0.75, math.cos(wa) * 0.75
            m.add([
                (wx - tx, wy - ty, 49.0), (wx + tx, wy + ty, 49.0),
                (wx + tx, wy + ty, 56.0), (wx - tx, wy - ty, 56.0),
            ], [(0, 1, 2, 3)], stone)
            tx2, ty2 = tx * 0.55, ty * 0.55
            wx2, wy2 = nx + 4.10 * math.cos(wa), ny + 4.10 * math.sin(wa)
            m.add([
                (wx2 - tx2, wy2 - ty2, 49.5), (wx2 + tx2, wy2 + ty2, 49.5),
                (wx2 + tx2, wy2 + ty2, 55.2), (wx2 - tx2, wy2 - ty2, 55.2),
            ], [(0, 1, 2, 3)], dark)

    # Iconic 1478 Gothic multi-spired helmet (57.5 .. 81.0 m!)
    # Overhanging corbelled octagonal watch gallery (57.5 .. 61.2 m)
    section(m, nx, ny, [(57.2, 4.4), (58.2, 5.15), (61.0, 5.15), (61.5, 4.6)],
            copper_dk, 8, math.pi / 8)
    # Tall central octagonal spire (61.0 .. 78.2 m) + finial orb & cross (81.0 m)
    section(m, nx, ny, [(61.0, 2.55), (72.5, 0.85), (78.2, 0.16)], copper_dk, 8,
            math.pi / 8)
    # 1666 Gilded royal crown collar encircling the spire (72.2 .. 74.8 m)
    section(m, nx, ny, [(71.9, 1.18), (72.2, 1.34), (72.4, 1.38)], gold, 16)
    section(m, nx, ny, [(72.4, 1.35), (73.4, 1.65), (74.1, 1.45)], gold, 12)
    if lod < 2:
        for k in range(8 if lod == 0 else 4):
            a = math.tau * k / 8 + math.pi / 8
            m.block(nx + 1.56 * math.cos(a), ny + 1.56 * math.sin(a), 73.85,
                    0.38, 0.38, 0.85, gold, top=(0.10, 0.10))
    m.beam((nx, ny, 78.0), (nx, ny, 81.0), 0.14, gold, sides=4, end_width=0.05)
    # Eight slender Gothic corner spirelets (61.0 .. 70.5 m) with gilded finials!
    n_sp = 8 if lod < 2 else 4
    for k in range(n_sp):
        a = math.tau * k / n_sp + math.pi / 8
        rx, ry = nx + 3.85 * math.cos(a), ny + 3.85 * math.sin(a)
        section(m, rx, ry, [(60.8, 0.95), (64.0, 0.72), (69.5, 0.10)],
                copper, (6, 5, 4)[lod])
        if lod < 2:
            m.beam((rx, ry, 69.3), (rx, ry, 71.2), 0.08, gold, sides=4, end_width=0.03)
    if lod == 0:
        # Crocketed stone flying pinnacles around the crown gallery
        for k in range(4):
            a = math.tau * k / 4 + math.pi / 4
            px, py = nx + 4.9 * math.cos(a), ny + 4.9 * math.sin(a)
            m.block(px, py, 57.4, 0.9, 0.9, 4.2, stone, top=(0.5, 0.5))
            m.beam((px, py, 61.6), (px, py, 64.4), 0.22, stone, sides=4, end_width=0.04)

    # --- 7. SOUTH BELL TOWER (lower flat-roofed tower, 69.0 m, cx=-34.6, cy=-8.9) ---
    sx, sy = -34.6, -8.9
    # Square Gothic brick shaft (0 .. 54.8 m)
    m.block(sx, sy, BASE, 8.8, 8.5, -BASE + 44.8, brick)
    m.block(sx, sy, 54.4, 9.4, 9.1, 0.8, stone)
    if lod < 2:
        for zs in (8.0, 20.0, 31.0, 43.0, 50.0):
            m.block(sx, sy, zs, 8.9, 8.6, 0.9, brick_lt)
    add_corner_buttresses(m, sx, sy, 8.8, 8.5, BASE, 27.0, 54.3,
                          brick, brick_dk, stone, lod)
    add_tower_niches(m, sx, sy, 8.6, (16.5, 25.0, 34.0, 42.5, 49.0), stone, dark, lod)
    if lod < 2:
        add_blind_arcade(m, sx, sy - 4.31, 15.5, 2, 3.0, 9.0, (0, -1), stone, dark, lod)
        add_blind_arcade(m, sx - 4.46, sy, 15.5, 2, 3.0, 9.0, (-1, 0), stone, dark, lod)
    # Flat-topped belfry stage, stone cornice, roof deck and crenellated parapet
    m.block(sx, sy, 55.2, 8.0, 7.8, 10.4, brick)
    m.block(sx, sy, 65.6, 8.6, 8.4, 0.72, stone)
    m.block(sx, sy, 66.32, 7.9, 7.7, 0.28, stone_dk)
    if lod < 2:
        for z in (57.2, 61.6):
            m.block(sx, sy, z, 8.15, 7.95, 0.42, stone)
        for wx, wy, nxx, nyy in ((sx, sy - 3.96, 0, -1), (sx, sy + 3.96, 0, 1),
                                  (sx - 4.05, sy, -1, 0), (sx + 4.05, sy, 1, 0)):
            lancet(m, face(wx, wy, 56.4, nxx, nyy), 3.0, 7.4, dark, stone, lod, lights=2)
    # low crenellated parapet (top 69.0 m)
    m.block(sx, sy - 3.75, 66.6, 8.2, 0.46, 1.04, stone)
    m.block(sx, sy + 3.75, 66.6, 8.2, 0.46, 1.04, stone)
    m.block(sx - 3.87, sy, 66.6, 0.46, 7.3, 1.04, stone)
    m.block(sx + 3.87, sy, 66.6, 0.46, 7.3, 1.04, stone)
    if lod < 2:
        for i in range(5):
            ux = ((i + 0.5) / 5.0 - 0.5) * 7.7
            uy = ((i + 0.5) / 5.0 - 0.5) * 7.3
            for mx, my in ((sx + ux, sy - 3.85), (sx + ux, sy + 3.85),
                           (sx - 3.97, sy + uy), (sx + 3.97, sy + uy)):
                m.block(mx, my, 67.64, 0.72, 0.52, 1.36, brick_dk)
                m.block(mx, my, 68.98, 0.82, 0.62, 0.30, stone)


def add_south_porch(m, cx, cy, stone, stone_dk, copper, copper_dk, dark, lod):
    """Ornate Baroque south porch with ribbed half-cupola roof and portal."""
    w, d = 5.6, 2.5
    m.block(cx, cy, BASE, w, d, -BASE + 7.0, stone)
    m.block(cx, cy, 6.9, w + 0.5, d + 0.4, 0.7, stone_dk)
    # Ribbed stone half-cupola with a small verdigris lantern
    section(m, cx, cy, [(7.4, 2.6), (8.3, 2.45), (9.3, 1.9), (10.2, 1.1),
                        (10.8, 0.35)], copper, (12, 8, 6)[lod])
    if lod < 2:
        for k in range(8 if lod == 0 else 4):
            a = math.tau * k / 8
            path = [(cx + (2.5 - 0.2 * i) * math.cos(a),
                     cy + (2.5 - 0.2 * i) * math.sin(a), 8.4 + i * 0.62)
                    for i in range(4)]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.09, copper_dk, sides=4)
        # Pointed portal and flanking pilasters on the outward (south) face
        lancet(m, face(cx, cy - d / 2 - 0.06, 0.4, 0, -1), 2.6, 5.0, dark, stone,
               lod, lights=2)
        for u in (-w / 2 + 0.35, w / 2 - 0.35):
            m.block(cx + u, cy - d / 2 - 0.18, 0.0, 0.55, 0.5, 6.6, stone_dk)
            m.block(cx + u, cy - d / 2 - 0.18, 6.4, 0.7, 0.62, 0.4, stone)


if __name__ == "__main__":
    export("krakow-st-marys", SIZE, build, grade=(0.0, 0.0))
