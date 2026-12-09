"""Cathedral of St John the Baptist (Archikatedra sw. Jana Chrzciciela /
Breslauer Dom), Ostrów Tumski, Wroclaw (Breslau) (spec 0010 R16b,
poland-west-1944).

13th-14th c. monumental Brick Gothic cathedral on Ostrów Tumski (Cathedral
Island) in Wroclaw, with twin 98 m neo-Gothic western spires, twin 42.7 m blunt
eastern choir towers, and flanking Baroque domed chapels:
  - Twin 98 m West Towers (NW & SW) with heavy stepped corner buttresses,
    brick shafts (59 m), octagonal stone/brick upper belfry stages with corner
    pinnacles (71.5 m), and soaring verdigris-copper octagonal spires rising to
    98.0 m.
    Mid-1944 spire state: the tall neo-Gothic west spires were completed in
    1912 (north, Hugo Hartung) and 1926 (south, simplified by Joseph Ebers),
    standing intact at ~98 m in mid-1944 (before burning in April 1945 during
    the siege of Festung Breslau; restored to the pre-war 98 m conical/octagonal
    profile in 1991).
  - High Brick Gothic nave and choir (68.7 x 13.6 m, 24.1 m clerestory walls)
    with steep patinated verdigris-copper gabled roof (35.2 m), flanked by side
    aisles (18.2 m lean-to copper roofs) and rhythmic flying buttress piers.
  - Twin 42.7 m square Brick Gothic East Choir Towers flanking the east choir
    gable, capped by steep hipped green-copper roofs.
  - Flanking Baroque domed chapels at the east end (clearly shown in 1908 SE
    photo): SE St Elizabeth's Chapel (1680-1700, ribbed copper dome + lantern)
    and NE Elector's Chapel (Kurfurstenkapelle, Fischer von Erlach 1716-24,
    ribbed oval copper dome + lantern), plus the Gothic East Marian Chapel
    apse, South terracotta-roofed sacristy wing, and NW domed rotunda chapel.

Mid-1944 state: standing intact prior to the April 1945 siege destruction.

Round 43 (wave 43B, model-only polish) rebuilds the west front (gabled portal
with nested pointed archivolts and a traceried rose), the traceried clerestory
and aisle lancets, crocketed spire pinnacles, flying buttresses with pinnacles,
stepped-gable blind arcading, copper ridge cresting and the ribbed Baroque
chapel domes/lanterns, inside the unchanged 100.280 x 47.500 m envelope,
59.7374 deg heading, -10.0 m footings and 98.0 m west-spire apex.

OSM anchor: way/483710219 in pinned dolnoslaskie-261201.osm.pbf; oriented
envelope 100.280 x 47.500 m, +X bearing 59.7374 deg (ENE toward east choir;
-X WSW twin 98 m west towers).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; 123.87 m MSL,
urban DSM span 122.19..126.98 m). -10.0 m brick footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet
from landmark_mesh import export, material
from masonry import section

SIZE = (100.280, 47.500)
BASE = -10.0


def make_materials():
    return {
        # Rich Silesian Brick Gothic red brick (linear RGB avoids pink in Godot sun)
        "brick": material("WroclawDomBrick", (0.22, 0.078, 0.050), 0.91),
        "brick_dk": material("WroclawDomBrickDark", (0.145, 0.052, 0.034), 0.93),
        "brick_lt": material("WroclawDomBrickWarm", (0.255, 0.095, 0.060), 0.90),
        # Warm weathered sandstone trim, portals & Baroque chapel pilasters
        "stone": material("WroclawDomSandstone", (0.44, 0.39, 0.32), 0.88),
        "stone_dk": material("WroclawDomSandstoneDark", (0.335, 0.295, 0.245), 0.90),
        "stucco": material("WroclawDomChapelStucco", (0.46, 0.37, 0.25), 0.88),
        # Verdigris green-copper roofs, twin 98 m spires & Baroque chapel domes
        "copper": material("WroclawDomCopper", (0.095, 0.28, 0.21), 0.48, metallic=0.36),
        "copper_dk": material("WroclawDomCopperDark", (0.070, 0.21, 0.16), 0.52, metallic=0.34),
        # Red clay tile on south sacristy wing (OSM way/417296460)
        "tile": material("WroclawDomSacristyTile", (0.31, 0.10, 0.050), 0.85),
        "gold": material("WroclawDomCrossGold", (0.76, 0.57, 0.15), 0.26, metallic=0.85),
        "dark": material("WroclawDomWindow", (0.025, 0.028, 0.036), 0.72),
    }


def add_gable_prism_x(m, x0, x1, cy, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)],
            [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)], mat)


def add_lean_to_x(m, x0, x1, y_low, y_high, z_low, z_high, mat):
    """Pitched lean-to aisle roof sloping from (y_low, z_low) up to (y_high, z_high)."""
    # Preserve outward CCW winding regardless of whether y_low < y_high (south) or y_low > y_high (north)
    if y_low < y_high:
        pts0 = [(x0, y_low, z_low), (x0, y_high, z_low), (x0, y_high, z_high)]
        pts1 = [(x1, y_low, z_low), (x1, y_high, z_low), (x1, y_high, z_high)]
    else:
        pts0 = [(x0, y_high, z_low), (x0, y_low, z_low), (x0, y_high, z_high)]
        pts1 = [(x1, y_high, z_low), (x1, y_low, z_low), (x1, y_high, z_high)]
    m.prism(pts0, pts1, mat)


def add_pinnacle(m, x, y, z0, w, h, brick, stone, lod, *, base=True):
    """Slender crocketed Brick Gothic pinnacle with stone weathering and finial."""
    m.block(x, y, z0, w, w, h * 0.40, brick, top=(w * 0.80, w * 0.80))
    m.block(x, y, z0 + h * 0.40, w * 0.74, w * 0.74, h * 0.09, stone)
    section(m, x, y, [(z0 + h * 0.49, w * 0.48), (z0 + h * 0.74, w * 0.31),
                      (z0 + h * 0.92, w * 0.12), (z0 + h, 0.04)],
            brick, (6, 5, 4)[lod], math.pi / 4)
    if lod == 0:
        for k in range(4):
            a = math.tau * k / 4 + math.pi / 4
            for level in (0.58, 0.74):
                r = w * (0.30 * (1.0 - level) + 0.06)
                px, py = x + r * math.cos(a), y + r * math.sin(a)
                m.beam((px, py, z0 + h * level),
                       (px + 0.10 * math.cos(a), py + 0.10 * math.sin(a),
                        z0 + h * level + w * 0.22),
                       0.07, stone, sides=4, end_width=0.03)


def add_ridge_cresting(m, x0, x1, y, z, mat, lod, *, spacing=2.2, height=1.1):
    """Vertical copper ridge cresting posts along a roof ridge."""
    if lod > 1:
        return
    n = max(2, int(abs(x1 - x0) / spacing))
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        m.beam((x, y, z), (x, y, z + height), 0.12, mat, sides=4, end_width=0.05)
        if lod == 0 and i % 2 == 0:
            m.beam((x, y, z + height * 0.62),
                   (x, y, z + height * 0.62 + 0.42), 0.09, mat, sides=4, end_width=0.03)


def add_rose_window(m, x, y, z, r, stone, dark, lod, *, nrm=1):
    """Traceried Gothic rose window in a plane parallel to YZ (west facade)."""
    n = (16, 12, 8)[lod]
    p_glass, p_beam, p_hub = nrm * 0.02, nrm * 0.10, nrm * 0.12
    ring = [(y + r * math.cos(math.tau * i / n),
             z + r * math.sin(math.tau * i / n)) for i in range(n)]
    inner = [(y + (r - 0.55) * math.cos(math.tau * i / n),
              z + (r - 0.55) * math.sin(math.tau * i / n)) for i in range(n)]
    # Dark glazing disc and outer stone ring
    m.add([(x + p_glass, yy, zz) for yy, zz in ring], [tuple(range(n))], dark)
    for i in range(n):
        j = (i + 1) % n
        m.beam((x + p_beam, *ring[i]), (x + p_beam, *ring[j]), 0.22, stone, sides=4)
        m.beam((x + p_beam, *inner[i]), (x + p_beam, *inner[j]), 0.16, stone, sides=4)
    # Radial tracery spokes and central quatrefoil hub
    for i in range(n // 2):
        a = math.tau * i / (n // 2)
        m.beam((x + p_hub, y + 0.35 * math.cos(a), z + 0.35 * math.sin(a)),
               (x + p_hub, y + (r - 0.55) * math.cos(a), z + (r - 0.55) * math.sin(a)),
               0.16, stone, sides=4)
    for i in range(6):
        a = math.tau * i / 6
        m.beam((x + nrm * 0.14, y + 0.34 * math.cos(a), z + 0.34 * math.sin(a)),
               (x + nrm * 0.14, y + 0.68 * math.cos(a), z + 0.68 * math.sin(a)),
               0.11, stone, sides=4, end_width=0.06)


def add_pointed_portal(m, x, y, z, w, h, stone, stone_dk, dark, lod):
    """Nested pointed-arch portal on a plane parallel to YZ (facing -X)."""
    r = w / 2.0
    n = (6, 4, 3)[lod]
    for order in range(3 if lod == 0 else 2):
        rr = r + order * 0.34
        spring = h * 0.62
        left = [(-rr * math.cos(math.pi * t / (2 * n)),
                 spring + (h - spring) * math.sin(math.pi * t / (2 * n)))
                for t in range(n + 1)]
        right = [(rr * math.cos(math.pi * t / (2 * n)),
                  spring + (h - spring) * math.sin(math.pi * t / (2 * n)))
                 for t in range(n, -1, -1)]
        outline = [(-rr, 0.0), (-rr, spring)] + left[1:] + right[1:] + [(rr, 0.0)]
        pts = [(x - 0.05 - order * 0.10, y + u, z + v) for u, v in outline]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            m.beam(a, b, 0.20 - order * 0.03, stone if order % 2 == 0 else stone_dk,
                   sides=4)
    # Recessed dark doorway and stone threshold
    m.add([(x + 0.06, y - r * 0.78, z + 0.2), (x + 0.06, y + r * 0.78, z + 0.2),
           (x + 0.06, y + r * 0.78, z + h * 0.58), (x + 0.06, y, z + h * 0.86),
           (x + 0.06, y - r * 0.78, z + h * 0.58)],
          [(0, 1, 2, 3, 4)], dark)
    m.block(x + 0.15, y, z - 0.1, 0.45, w + 0.3, 0.28, stone_dk)


def add_belfry_louvre(m, cx, cy, z, w, h, dark, stone, lod, face_axis):
    """Recessed belfry opening with stone surround on one shaft face."""
    if face_axis == "x":
        m.block(cx + 0.12, cy, z - 0.12, 0.30, w + 0.5, h + 0.24, stone)
        m.block(cx + 0.22, cy, z, 0.26, w, h, dark)
        if lod < 2:
            for u in (-0.28, 0.0, 0.28):
                m.beam((cx + 0.30, cy + u * w, z),
                       (cx + 0.30, cy + u * w, z + h), 0.09, stone, sides=4)
    else:
        m.block(cx, cy + 0.12, z - 0.12, w + 0.5, 0.30, h + 0.24, stone)
        m.block(cx, cy + 0.22, z, w, 0.26, h, dark)
        if lod < 2:
            for u in (-0.28, 0.0, 0.28):
                m.beam((cx + u * w, cy + 0.30, z),
                       (cx + u * w, cy + 0.30, z + h), 0.09, stone, sides=4)


def add_blind_arcade(m, x, y, z0, n_bays, bay_w, h, stone, dark, lod):
    """Stepped-gable blind arcading (recessed pointed arches in a YZ plane)."""
    r = bay_w / 2.0
    for i in range(n_bays):
        u = (i - (n_bays - 1) / 2.0) * bay_w
        m.block(x, y + u, z0, 0.22, bay_w * 0.72, h, dark)
        n = (4, 3, 2)[lod]
        arch = [(y + u - r, z0), (y + u - r, z0 + h * 0.55)]
        arch += [(y + u - r * math.cos(math.pi * t / (2 * n)),
                  z0 + h * 0.55 + h * 0.45 * math.sin(math.pi * t / (2 * n)))
                 for t in range(n + 1)]
        arch += [(y + u + r * math.cos(math.pi * t / (2 * n)),
                  z0 + h * 0.55 + h * 0.45 * math.sin(math.pi * t / (2 * n)))
                 for t in range(n, -1, -1)]
        arch += [(y + u + r, z0)]
        pts = [(x - 0.06, yy, zz) for yy, zz in arch]
        for a, b in zip(pts, pts[1:]):
            m.beam(a, b, 0.16, stone, sides=4)


def add_west_tower(m, cx, cy, w, d, brick, brick_dk, brick_lt, stone, stone_dk,
                   copper, copper_dk, gold, dark, lod, north=True):
    """98 m Brick Gothic west tower with heavy stepped corner buttresses & copper spire."""
    # Main square brick shaft rising in subtly stepped Gothic stages (BASE..59.5 m)
    m.block(cx, cy, BASE, w, d, -BASE + 36.0, brick)
    m.block(cx, cy, 36.0, w - 0.5, d - 0.5, 23.5, brick)
    # Stone horizontal stringcourses & top cornice (sized to the stage at that height)
    for zs in (16.0, 29.0, 44.0, 58.8):
        sw = w + 0.35 if zs < 36.0 else w
        sd = d + 0.35 if zs < 36.0 else d
        m.block(cx, cy, zs, sw, sd, 0.75, stone)
    # Subtle kiln-varied warm brick bands
    if lod < 2:
        for zs in (8.0, 22.0, 37.0, 50.0):
            m.block(cx, cy, zs, w + 0.10, d + 0.10, 1.1, brick_lt)
    # Heavy projecting stepped Gothic corner buttresses (matching exact OSM cross-plan!)
    hw, hd = w * 0.5, d * 0.5
    for sx in (-1, 1):
        for sy in (-1, 1):
            # X-projecting buttress (west/east)
            m.block(cx + sx * (hw + 1.25), cy + sy * (hd - 1.3), BASE, 2.5, 2.4,
                    -BASE + 36.0, brick_dk)
            m.block(cx + sx * (hw + 0.85), cy + sy * (hd - 1.3), 36.0, 1.7, 2.1,
                    22.5, brick_dk)
            m.block(cx + sx * (hw + 0.85), cy + sy * (hd - 1.3), 58.5, 1.55, 1.95,
                    1.1, stone)
            # Y-projecting buttress (north/south outer side)
            if (north and sy > 0) or ((not north) and sy < 0):
                m.block(cx + sx * (hw - 1.3), cy + sy * (hd + 1.25), BASE, 2.4, 2.5,
                        -BASE + 36.0, brick_dk)
                m.block(cx + sx * (hw - 1.3), cy + sy * (hd + 0.85), 36.0, 2.1, 1.7,
                        22.5, brick_dk)
                m.block(cx + sx * (hw - 1.3), cy + sy * (hd + 0.85), 58.5, 1.95, 1.55,
                        1.1, stone)
    # Tall pointed Gothic lancet belfry windows on exposed faces
    if lod < 2:
        for z_w, h_w in ((18.5, 8.0), (32.0, 9.5), (46.5, 10.5)):
            m.block(cx - hw - 0.12, cy, z_w, 0.30, 2.5, h_w, dark)
            side_y = cy + (hd + 0.12 if north else -hd - 0.12)
            m.block(cx, side_y, z_w, 2.5, 0.30, h_w, dark)
            m.block(cx + hw + 0.12, cy, z_w, 0.30, 2.2, h_w, dark)
        # Traceried lancet frames on the exposed shaft faces
        for z_w, h_w in ((17.2, 9.6), (30.6, 10.6)):
            lancet(m, face(cx - hw - 0.05, cy, z_w, -1, 0), 2.4, h_w,
                   dark, stone, lod, lights=2)
            side_y = cy + (hd + 0.05 if north else -hd - 0.05)
            ny = 1 if north else -1
            lancet(m, face(cx, side_y, z_w, 0, ny), 2.4, h_w,
                   dark, stone, lod, lights=2)
    # Upper transitional belfry stage: red brick shaft with sandstone cornice & 4 corner pinnacles (59.5..71.5 m)
    m.block(cx, cy, 59.5, w - 1.5, d - 1.5, 11.8, brick)
    m.block(cx, cy, 70.8, w - 1.0, d - 1.0, 1.0, stone)
    if lod < 2:
        # Sandstone Gothic gables / trim around the belfry collar
        if north:
            m.block(cx, cy, 65.0, w - 1.1, d - 1.1, 0.55, stone)
        for sx in (-1, 1):
            for sy in (-1, 1):
                px = cx + sx * (hw - 0.7)
                py = cy + sy * (hd - 0.7)
                m.block(px, py, 58.8, 1.75, 1.75, 13.5, brick_dk)
                m.block(px, py, 71.0, 1.9, 1.9, 1.3, stone)
                m.block(px, py, 72.3, 1.85, 1.85, 5.5, copper, top=(0.15, 0.15))
        # Belfry louvres with stone mullions on the long axis of each opening
        for dx, dy, bw, bd in ((-w*0.43, 0, 0.28, 2.2), (w*0.43, 0, 0.28, 2.2),
                               (0, -d*0.43, 2.2, 0.28), (0, d*0.43, 2.2, 0.28)):
            m.block(cx + dx, cy + dy, 61.8, bw, bd, 7.2, dark)
            if lod == 0:
                if bw > bd:  # opening faces +/-Y, mullions spread along X
                    yy = cy + dy + (0.12 if dy > 0 else -0.12)
                    for u in (-0.6, 0.6):
                        m.beam((cx + dx + u, yy, 61.8), (cx + dx + u, yy, 69.0),
                               0.08, stone, sides=4)
                else:  # opening faces +/-X, mullions spread along Y
                    xx = cx + dx + (0.12 if dx > 0 else -0.12)
                    for u in (-0.6, 0.6):
                        m.beam((xx, cy + dy + u, 61.8), (xx, cy + dy + u, 69.0),
                               0.08, stone, sides=4)
    # Soaring verdigris-copper octagonal spire (71.5..95.5 m) + gilded cross finial to 98.0 m
    n_s = (12, 8, 6)[lod]
    r_base = min(w, d) * 0.44
    section(m, cx, cy, [
        (71.3, r_base),
        (74.5, r_base * 0.78),
        (82.0, r_base * 0.46),
        (90.0, r_base * 0.19),
        (95.2, 0.18),
    ], copper, n_s)
    if lod < 2:
        # Crocketed ribs running up the four principal spire faces
        for k in range(4 if lod == 0 else 2):
            a = math.tau * k / 4 + math.pi / 4
            for j in range(3):
                z0 = 73.0 + j * 6.0
                rr = r_base * (0.72 - j * 0.20)
                px, py = cx + rr * math.cos(a), cy + rr * math.sin(a)
                m.beam((px, py, z0), (px, py, z0 + 2.4), 0.12, copper_dk, sides=4,
                       end_width=0.04)
    m.beam((cx, cy, 95.0), (cx, cy, 98.0), 0.18, gold, sides=4, end_width=0.05)
    m.beam((cx, cy - 0.85, 97.1), (cx, cy + 0.85, 97.1), 0.14, gold, sides=4)


def add_baroque_chapel(m, cx, cy, w, d, z_wall, z_drum, z_dome, z_lantern,
                       stucco, stone, stone_dk, copper, copper_dk, gold, dark, lod):
    """Baroque domed east chapel (St Elizabeth's / Elector's Chapel, breslau_dom_prewar_se.jpg)."""
    m.block(cx, cy, BASE, w, d, -BASE + z_wall, stucco)
    # Coursed stucco tone bands + rusticated plinth
    if lod < 2:
        m.block(cx, cy, BASE + 0.5, w + 0.12, d + 0.12, 2.4, stone_dk)
        for zs in (4.5, 9.5, z_wall - 4.0):
            m.block(cx, cy, zs, w + 0.16, d + 0.16, 0.42, stone)
    m.block(cx, cy, z_wall - 0.8, w + 0.6, d + 0.6, 0.9, stone)
    # Low hipped transition roof under drum
    m.block(cx, cy, z_wall, w + 0.3, d + 0.3, 2.2, copper, top=(w * 0.72, d * 0.72))
    n_d = (14, 10, 6)[lod]
    r_drum = min(w, d) * 0.36
    # Drum with cornice
    section(m, cx, cy, [(z_wall + 1.5, r_drum), (z_drum, r_drum * 0.98)], stucco, n_d)
    section(m, cx, cy, [(z_drum - 0.4, r_drum * 1.07), (z_drum + 0.3, r_drum * 1.07)],
            stone, n_d)
    # Smooth Baroque ribbed green-copper dome
    h_dome = z_dome - z_drum
    section(m, cx, cy, [
        (z_drum + 0.2, r_drum * 1.02),
        (z_drum + h_dome * 0.30, r_drum * 0.95),
        (z_drum + h_dome * 0.62, r_drum * 0.72),
        (z_drum + h_dome * 0.86, r_drum * 0.38),
        (z_dome, r_drum * 0.24),
    ], copper, n_d)
    if lod < 2:
        # Eight ribs following the dome meridian
        for k in range(4):
            a = math.tau * k / 8
            u, v = math.cos(a), math.sin(a)
            path = [(cx + r_drum * f * u, cy + r_drum * f * v,
                     z_drum + h_dome * t) for t, f in
                    ((0.05, 1.00), (0.32, 0.94), (0.63, 0.70), (0.87, 0.37), (0.99, 0.25))]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.12, copper_dk, sides=4)
    # Graceful Baroque lantern cupola + finial
    r_lan = r_drum * 0.24
    section(m, cx, cy, [(z_dome - 0.2, r_lan), (z_lantern - 2.6, r_lan * 0.95)],
            stucco, 8)
    # Lantern windows
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            px, py = cx + r_lan * 0.95 * math.cos(a), cy + r_lan * 0.95 * math.sin(a)
            m.block(px, py, z_dome + 0.6, 0.55, 0.55, 1.3, dark)
    section(m, cx, cy, [(z_lantern - 2.6, r_lan * 1.15), (z_lantern - 0.8, 0.14)],
            copper, 8)
    m.beam((cx, cy, z_lantern - 0.9), (cx, cy, z_lantern), 0.10, gold, sides=4,
           end_width=0.04)
    m.beam((cx, cy - 0.55, z_lantern - 0.35), (cx, cy + 0.55, z_lantern - 0.35),
           0.08, gold, sides=4)
    if lod < 2:
        # Baroque sandstone pilasters & tall arched windows on exposed chapel flanks
        for s in (-0.38, -0.14, 0.14, 0.38):
            m.block(cx + w * 0.5 + 0.15, cy + s * d, 0.0, 0.35, 0.9, z_wall - 0.5, stone)
            sy_face = cy + (d * 0.5 + 0.15 if cy > 0 else -d * 0.5 - 0.15)
            m.block(cx + s * w, sy_face, 0.0, 0.9, 0.35, z_wall - 0.5, stone)
            # Carved capitals on the pilasters
            if lod == 0:
                m.block(cx + w * 0.5 + 0.15, cy + s * d, z_wall - 1.3, 0.50, 1.05, 0.42, stone)
        m.block(cx + w * 0.5 + 0.14, cy, 4.2, 0.30, 3.4, 6.8, dark)
        m.block(cx, cy + (d * 0.5 + 0.14 if cy > 0 else -d * 0.5 - 0.14), 4.2, 3.4, 0.30,
                6.8, dark)
        # Round-arched stucco window heads
        for sy in (-1, 1):
            yy = cy + sy * (d * 0.5 + 0.20)
            m.add([(cx - 1.7, yy, 11.0), (cx + 1.7, yy, 11.0),
                   (cx + 1.7, yy, 12.2), (cx, yy, 13.1), (cx - 1.7, yy, 12.2)],
                  [(0, 1, 2, 3, 4)], stone)
    # Pedimented entrance block on the outward face
    if lod < 2:
        sy = 1 if cy > 0 else -1
        yy = cy + sy * (d * 0.5 + 0.05)
        m.prism([(cx - 2.0, yy, z_wall - 3.6), (cx + 2.0, yy, z_wall - 3.6),
                 (cx, yy, z_wall - 1.4)],
                [(cx - 2.0, yy + sy * 0.55, z_wall - 3.6),
                 (cx + 2.0, yy + sy * 0.55, z_wall - 3.6),
                 (cx, yy + sy * 0.55, z_wall - 1.4)], stone)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    brick_lt = mats["brick_lt"]
    stone = mats["stone"]
    stone_dk = mats["stone_dk"]
    stucco = mats["stucco"]
    copper = mats["copper"]
    copper_dk = mats["copper_dk"]
    tile = mats["tile"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Main High Gothic Nave & Choir (way/387895577: x=-43.6..+25.1, y=-6.6..+7.0) ---
    eave_nave = 24.1
    rise_nave = 11.1  # ridge 35.2 m
    m.block(-9.25, 0.2, BASE, 68.7, 13.6, -BASE + eave_nave, brick)
    # Stone plinth course and clerestory stringcourse
    m.block(-9.25, 0.2, BASE + 0.4, 69.0, 13.9, 1.1, stone_dk)
    m.block(-9.25, 0.2, 13.2, 69.0, 13.9, 0.42, stone)
    add_gable_prism_x(m, -43.6, 25.1, 0.2, eave_nave, 14.0, rise_nave, copper)
    # East choir brick gable (visible between the two east towers in breslau_dom_prewar_se.jpg!)
    m.prism([(24.4, -6.7, eave_nave), (24.4, 7.1, eave_nave), (24.4, 0.2, 35.8)],
            [(25.5, -6.7, eave_nave), (25.5, 7.1, eave_nave), (25.5, 0.2, 35.8)], brick)
    # Copper ridge cresting along the whole nave/choir ridge
    add_ridge_cresting(m, -43.0, 24.6, 0.2, 35.15, copper_dk, lod)
    if lod < 2:
        # Giant Gothic east choir window & west facade window + gable + portal porch
        m.block(25.35, 0.2, 13.5, 0.35, 5.2, 11.5, dark)
        # Traceried east choir window
        lancet(m, face(25.42, 0.2, 13.8, 1, 0), 5.0, 11.0, dark, stone, lod, lights=3)
        # Blind arcading on the east choir gable
        add_blind_arcade(m, 25.55, -2.4, 25.6, 3, 2.0, 7.0, stone, dark, lod)
        m.block(-45.3, 0.2, BASE, 3.6, 8.6, -BASE + 24.5, brick)
        m.prism([(-45.7, -4.1, 24.2), (-45.7, 4.5, 24.2), (-45.7, 0.2, 34.5)],
                [(-44.6, -4.1, 24.2), (-44.6, 4.5, 24.2), (-44.6, 0.2, 34.5)], brick)
        # Gothic west entrance porch (projecting to x=-47.2) with sandstone tracery gable
        m.block(-46.2, 0.2, BASE, 2.8, 7.6, -BASE + 9.5, stone)
        add_pointed_portal(m, -47.55, 0.2, 0.0, 3.9, 6.0, stone, stone_dk, dark, lod)
        # Enriched gabled porch with crockets and a cross
        m.prism([(-47.35, -4.0, 9.4), (-47.35, 4.4, 9.4), (-47.35, 0.2, 13.4)],
                [(-46.8, -4.0, 9.4), (-46.8, 4.4, 9.4), (-46.8, 0.2, 13.4)], stone)
        m.beam((-47.0, 0.2, 13.2), (-47.0, 0.2, 14.2), 0.10, gold, sides=4, end_width=0.04)
        m.beam((-47.0, -0.5, 13.7), (-47.0, 0.9, 13.7), 0.09, gold, sides=4)
        # West rose window above the portal on the nave west gable
        add_rose_window(m, -47.12, 0.2, 19.6, 2.5, stone, dark, lod, nrm=-1)
        # Clerestory lancet windows along nave north & south flanks, with buttress piers
        for wx in (-32, -25, -18, -11, -4, 3, 10, 17):
            lancet(m, face(wx, -6.72, 14.8, 0, -1), 2.0, 7.0, dark, stone, lod, lights=2)
            lancet(m, face(wx, 7.12, 14.8, 0, 1), 2.0, 7.0, dark, stone, lod, lights=2)
        for bx in (-35.8, -28.5, -21.5, -14.5, -7.5, -0.5, 6.5, 13.5, 20.5):
            m.block(bx, -6.95, 12.6, 1.25, 0.9, 11.0, brick_dk)
            m.block(bx, 7.35, 12.6, 1.25, 0.9, 11.0, brick_dk)
            m.block(bx, -6.95, 23.2, 1.4, 1.0, 0.6, stone)
            m.block(bx, 7.35, 23.2, 1.4, 1.0, 0.6, stone)

    # --- 2. Twin 98 m West Towers (mid-1944 Hartung 1912 / Ebers 1926 spires) ---
    # NW Tower: x=-46.4..-36.5, y=+4.6..+14.5
    add_west_tower(m, -41.45, 9.55, 9.9, 9.9, brick, brick_dk, brick_lt, stone,
                   stone_dk, copper, copper_dk, gold, dark, lod, north=True)
    # SW Tower: x=-47.5..-37.9, y=-12.3..-3.3
    add_west_tower(m, -42.70, -7.80, 9.6, 9.0, brick, brick_dk, brick_lt, stone,
                   stone_dk, copper, copper_dk, gold, dark, lod, north=False)

    # --- 3. Twin 42.7 m Blunt East Choir Towers (way/417305924 & way/417305947) ---
    for tx, ty, w, d in ((28.25, -9.15, 8.1, 8.7), (28.65, 8.80, 8.1, 8.8)):
        m.block(tx, ty, BASE, w, d, -BASE + 34.3, brick)
        m.block(tx, ty, 33.8, w + 0.4, d + 0.4, 0.65, stone)
        # Steep hipped copper roof (34.3..42.7 m, matching breslau_dom_prewar_se.jpg!)
        m.block(tx, ty, 34.3, w + 0.35, d + 0.35, 8.4, copper_dk, top=(0.55, 3.4))
        if lod < 2:
            # Corner buttresses with stone caps
            for sx in (-1, 1):
                for sy in (-1, 1):
                    m.block(tx + sx * (w * 0.5 + 0.35), ty + sy * (d * 0.5 + 0.35),
                            BASE, 1.1, 1.1, -BASE + 34.0, brick_dk)
                    m.block(tx + sx * (w * 0.5 + 0.35), ty + sy * (d * 0.5 + 0.35),
                            33.6, 1.25, 1.25, 0.8, stone)
                    add_pinnacle(m, tx + sx * (w * 0.5 + 0.35),
                                 ty + sy * (d * 0.5 + 0.35), 34.4, 1.15, 3.4,
                                 brick_dk, stone, lod, base=False)
            # Bell louvres on the outward face
            m.block(tx + w * 0.5 + 0.10, ty, 20.0, 0.28, 2.0, 8.5, dark)
            m.block(tx + w * 0.5 + 0.04, ty, 19.6, 0.20, 2.6, 9.3, stone)
            for u in (-0.45, 0.0, 0.45):
                m.beam((tx + w * 0.5 + 0.22, ty + u, 20.0),
                       (tx + w * 0.5 + 0.22, ty + u, 28.5), 0.07, stone, sides=4)

    # --- 4. Side Aisles & Flying Buttress Bays ---
    # South aisle (x=-37.9..+24.8, y=-16.0..-6.4)
    m.block(-6.55, -11.2, BASE, 62.7, 9.6, -BASE + 12.2, brick)
    add_lean_to_x(m, -37.9, 24.8, -16.1, -6.3, 12.2, 18.2, copper)
    # North aisle (x=-36.7..+25.6, y=+6.7..+17.0)
    m.block(-5.55, 11.85, BASE, 62.3, 10.3, -BASE + 12.2, brick)
    add_lean_to_x(m, -36.7, 25.6, 17.1, 6.6, 12.2, 18.2, copper)
    if lod < 2:
        # Stone plinth courses under the aisle walls
        m.block(-6.55, -16.05, BASE + 0.3, 62.9, 0.35, 1.2, stone_dk)
        m.block(-5.55, 17.05, BASE + 0.3, 62.5, 0.35, 1.2, stone_dk)
        # Projecting brick aisle buttresses along both flanks, with pinnacles and
        # a flying-buttress arm rising to the clerestory.
        for bx in (-32.5, -27.8, -21.0, -14.5, -8.5, -2.5, 3.5, 9.5, 15.5, 21.0):
            for side in (-1, 1):
                y_out = -16.2 if side < 0 else 17.1
                y_wall = -6.72 if side < 0 else 7.12
                m.block(bx, y_out, BASE, 1.5, 1.4, -BASE + 12.8, brick_dk)
                m.block(bx, y_out, 12.6, 1.7, 1.6, 0.55, stone)
                add_pinnacle(m, bx, y_out, 13.1, 1.35, 3.6, brick_dk, stone, lod, base=False)
                # Flying buttress arm (two straight chords) from pier head to clerestory
                y_mid = (y_out + y_wall) / 2.0
                m.beam((bx, y_out, 12.5), (bx, y_mid, 16.2), 0.55, brick_dk,
                       depth=0.75, sides=4)
                m.beam((bx, y_mid, 16.2), (bx, y_wall, 20.6), 0.50, brick_dk,
                       depth=0.72, sides=4)
                if lod == 0:
                    # slender stone coping along the flying-buttress top
                    m.beam((bx, y_out, 13.0), (bx, y_mid, 16.7), 0.16, stone, sides=4)
                    m.beam((bx, y_mid, 16.7), (bx, y_wall, 21.1), 0.16, stone, sides=4)
        # Aisle lancet windows between the buttresses
        for wx in (-30.0, -24.3, -17.7, -11.6, -5.5, 0.5, 6.5, 12.5, 18.3):
            lancet(m, face(wx, -16.12, 3.0, 0, -1), 2.2, 7.6, dark, stone, lod, lights=2)
            lancet(m, face(wx, 17.18, 3.0, 0, 1), 2.2, 7.6, dark, stone, lod, lights=2)

    # --- 5. South Sacristy / Chapter Wing (way/417296460: x=+9.6..+24.7, y=-23.5..-10.5) ---
    m.block(17.15, -17.0, BASE, 15.1, 13.0, -BASE + 19.8, brick)
    add_gable_prism_x(m, 9.6, 24.7, -17.0, 19.8, 13.2, 7.6, tile)
    if lod < 2:
        # Sacristy buttresses and tall traceried windows
        for bx in (11.0, 16.2, 21.4):
            m.block(bx, -23.55, BASE, 1.0, 0.9, -BASE + 17.0, brick_dk)
            m.block(bx, -23.55, 16.8, 1.2, 1.05, 0.5, stone)
        for wx in (13.4, 18.8):
            lancet(m, face(wx, -23.55, 4.0, 0, -1), 1.8, 8.5, dark, stone, lod, lights=2)
        # Stone coping along the gable
        m.beam((9.8, -17.0, 19.8), (24.5, -17.0, 19.8), 0.30, stone_dk, sides=4)

    # --- 6. Baroque East Chapels (prominently shown in breslau_dom_prewar_se.jpg!) ---
    # SE St Elizabeth's Chapel (x=+24.5..+44.2, y=-23.2..-7.5)
    add_baroque_chapel(m, 34.2, -15.4, 19.4, 15.4, 14.5, 19.8, 25.2, 30.2,
                       stucco, stone, stone_dk, copper, copper_dk, gold, dark, lod)
    # NE Elector's Chapel / Kurfurstenkapelle (x=+25.1..+43.2, y=+5.2..+23.4)
    add_baroque_chapel(m, 34.2, 14.3, 18.0, 18.0, 15.5, 20.8, 26.8, 32.2,
                       stucco, stone, stone_dk, copper, copper_dk, gold, dark, lod)

    # --- 7. East Axial Marian Chapel & Polygonal Apse (x=+24.8..+49.5, y=-5.4..+4.9) ---
    m.block(32.8, -0.25, BASE, 16.0, 10.3, -BASE + 12.8, brick)
    m.block(32.8, -0.25, 12.8, 16.2, 10.5, 7.2, copper, top=(5.5, 1.2))
    # Easternmost polygonal Lady Chapel apse (x=+40.5..+49.4, y=-3.8..+3.7)
    m.block(44.8, -0.05, BASE, 8.8, 7.5, -BASE + 11.4, brick)
    m.block(44.8, -0.05, 11.4, 9.0, 7.7, 6.4, copper, top=(2.8, 0.5))
    if lod < 2:
        for bx, by in ((49.3, -0.3), (48.7, -3.9), (48.7, 3.6)):
            m.block(bx, by, BASE, 1.4, 1.4, -BASE + 11.8, brick_dk)
            m.block(bx, by, 11.4, 1.55, 1.55, 0.55, stone)
        # Marian chapel lancets and apse blind arcading
        for wx in (28.0, 32.8, 37.6):
            lancet(m, face(wx, -5.42, 3.0, 0, -1), 1.7, 6.2, dark, stone, lod, lights=2)
            lancet(m, face(wx, 4.92, 3.0, 0, 1), 1.7, 6.2, dark, stone, lod, lights=2)
        add_ridge_cresting(m, 30.2, 35.4, -0.25, 19.9, copper_dk, lod)

    # --- 8. NW Domed Rotunda Chapel (way/485624070: x=-34.1..-24.9, y=+13.5..+22.6) ---
    n_c = (12, 8, 6)[lod]
    section(m, -29.5, 18.0, [(BASE, 4.8), (8.8, 4.7)], brick, n_c)
    section(m, -29.5, 18.0, [(8.7, 4.9), (10.5, 4.3), (12.2, 2.8), (13.3, 1.2)], copper, n_c)
    section(m, -29.5, 18.0, [(13.1, 1.4), (15.2, 1.35)], stone, 8)
    section(m, -29.5, 18.0, [(15.2, 1.5), (16.8, 0.15)], copper, 8)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            m.block(-29.5 + 4.7 * math.cos(a), 18.0 + 4.7 * math.sin(a), BASE,
                    0.55, 0.55, 8.6, brick_dk)
        # Small blind lancets around the rotunda drum
        for k in range(8):
            a = math.tau * k / 8
            m.block(-29.5 + 4.78 * math.cos(a), 18.0 + 4.78 * math.sin(a), 2.2,
                    0.45, 0.45, 4.6, dark)


if __name__ == "__main__":
    export("wroclaw-cathedral", SIZE, build)
