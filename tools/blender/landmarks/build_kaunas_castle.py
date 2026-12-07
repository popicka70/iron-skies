"""Kaunas Castle (Kauno pilis) — mid-1944 roofless ruin, Lithuania (spec 0010 R20a, baltics-1944).

14th-century Brick Gothic and glacial-fieldstone fortress at the confluence of the
Nemunas and Neris rivers (oldest stone castle in Lithuania). Two-thirds of the
fortress were washed away by Neris floods in the 17th century.

Mid-1944 state: ROOFLESS MEDIEVAL RUIN. Following the 1930 conservation of the
surviving SE corner, the castle stood in mid-1944 as a roofless hollow cylindrical
SE tower (~15.5 m high, fieldstone base with deep red Gothic brick drum above),
wrapped by its low 16th-century semicircular brick artillery bastion (~4.8 m,
roofless), linked via the ruined southern curtain wall (~80 m) to the broken SW
corner bastion and NW wall spur. The conical terracotta roof on the SE tower and
the wooden gallery/bastion roofs were added later (1965-67 and 2010-11).

OSM anchor: relation/7330354 (Kauno pilis) in lithuania-261204.osm.pbf; oriented
envelope 111.066 x 37.419 m, heading 73.0391 deg (+X ENE toward SE round tower
and bastion, -X WSW toward SW ruin corner).

Height source: europe-30m-tiles-1944 (tile 54,16; H0 = 28.35 m MSL, flat confluence
terrace 26.75..28.96 m MSL). Standard -6.0 m stone footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (111.066, 37.419)
BASE = -6.0


def make_materials():
    return {
        # Dark glacial-boulder fieldstone lower walls (linear RGB calibrated from in-game captures)
        "fieldstone": material("KaunasFieldstone", (0.14, 0.125, 0.105), 0.96),
        # Deep weathered Baltic Gothic red-brown brick upper drum & bastion (zero pinkness)
        "brick": material("KaunasGothicBrick", (0.19, 0.038, 0.019), 0.92),
        # Dark weathered broken masonry crest & rubble
        "ruin_top": material("KaunasRuinCrest", (0.105, 0.072, 0.055), 0.97),
        "rubble": material("KaunasRubble", (0.115, 0.070, 0.050), 0.97),
    }


def add_ruin_wall(m, x0, y0, x1, y1, z_stone, z_brick, thick, n_seg, mats, *, lod=0, seed=0):
    """Broken roofless fieldstone-and-brick defensive curtain wall."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.3:
        return
    nx, ny = -dy / L * (thick / 2.0), dx / L * (thick / 2.0)

    def seg(t0, t1, za, zb, mat):
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        lo = [(ax - nx, ay - ny, za), (bx - nx, by - ny, za),
              (bx + nx, by + ny, za), (ax + nx, ay + ny, za)]
        hi = [(ax - nx, ay - ny, zb), (bx - nx, by - ny, zb),
              (bx + nx, by + ny, zb), (ax + nx, ay + ny, zb)]
        m.prism(lo, hi, mat)

    seg(0.0, 1.0, BASE, z_stone, mats["fieldstone"])
    if lod == 2 or n_seg <= 1:
        seg(0.0, 1.0, z_stone, z_brick, mats["brick"])
        seg(0.0, 1.0, z_brick, z_brick + 0.4, mats["ruin_top"])
        return

    for i in range(n_seg):
        u0, u1 = i / n_seg, (i + 1) / n_seg
        dz = math.sin((i + seed) * 2.2) * 1.1 - (0.8 if (i % 3 == 1) else 0.0)
        zh = max(z_stone + 0.8, z_brick + dz)
        seg(u0, u1, z_stone, zh, mats["brick"])
        seg(u0, u1, zh, zh + 0.4, mats["ruin_top"])
        if lod == 0 and (i % 2 == 0):
            seg(u0 + 0.05 / n_seg, u0 + 0.25 / n_seg, 0.0, zh - 0.6, mats["ruin_top"])


def add_hollow_drum(m, cx, cy, r_out, r_in, z_stone, z_brick, mats, *, lod=0, seed=0):
    """Hollow roofless cylindrical fieldstone-base + Gothic brick tower drum."""
    n = 20 if lod == 0 else (14 if lod == 1 else 10)
    lo_s = [(cx + r_out * math.cos(2 * math.pi * i / n),
             cy + r_out * math.sin(2 * math.pi * i / n), BASE) for i in range(n)]
    hi_s = [(cx + r_out * math.cos(2 * math.pi * i / n),
             cy + r_out * math.sin(2 * math.pi * i / n), z_stone) for i in range(n)]
    m.prism(lo_s, hi_s, mats["fieldstone"])

    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = 2 * math.pi * ((i + 1) % n) / n
        dz = math.sin((i + seed) * 1.8) * 1.1 - (1.2 if (i % 6 == 2 and lod < 2) else 0.0)
        zh = max(z_stone + 1.5, z_brick + dz)
        p0o = (cx + r_out * math.cos(a0), cy + r_out * math.sin(a0))
        p1o = (cx + r_out * math.cos(a1), cy + r_out * math.sin(a1))
        p1i = (cx + r_in * math.cos(a1), cy + r_in * math.sin(a1))
        p0i = (cx + r_in * math.cos(a0), cy + r_in * math.sin(a0))
        m.prism([(p[0], p[1], z_stone) for p in (p0o, p1o, p1i, p0i)],
                [(p[0], p[1], zh) for p in (p0o, p1o, p1i, p0i)], mats["brick"])
        m.prism([(p[0], p[1], zh) for p in (p0o, p1o, p1i, p0i)],
                [(p[0], p[1], zh + 0.45) for p in (p0o, p1o, p1i, p0i)], mats["ruin_top"])
        if lod == 0 and (i % 4 == 0):
            am = 0.5 * (a0 + a1)
            ex = cx + (r_out + 0.06) * math.cos(am)
            ey = cy + (r_out + 0.06) * math.sin(am)
            m.block(ex, ey, z_stone + 2.5, 0.35, 0.35, 2.2, mats["ruin_top"])


def build(m, lod):
    mats = make_materials()

    # --- 1. SE Cylindrical Tower (centre +47.3, -10.4; r=6.2 m) + Low 16th-c. Bastion Ring (r=8.25 m) ---
    # Outer low semicircular/circular brick artillery bastion matching OSM outer circle (r=8.25 m, z=-6..4.8 m)
    add_hollow_drum(m, +47.3, -10.4, 8.25, 6.5, 1.5, 4.8, mats, lod=lod, seed=1)
    # Taller iconic SE round Gothic tower rising inside the bastion (r=6.1 m, z=-6..15.5 m, roofless in 1944)
    add_hollow_drum(m, +47.3, -10.4, 6.1, 4.1, 5.4, 15.5, mats, lod=lod, seed=5)
    # Interior rubble inside SE tower
    n_rb = 10
    m.prism(
        [(47.3 + 4.0 * math.cos(2 * math.pi * i / n_rb),
          -10.4 + 4.0 * math.sin(2 * math.pi * i / n_rb), BASE) for i in range(n_rb)],
        [(47.3 + 2.2 * math.cos(2 * math.pi * i / n_rb),
          -10.4 + 2.2 * math.sin(2 * math.pi * i / n_rb), 4.5) for i in range(n_rb)],
        mats["rubble"],
    )

    # --- 2. East Curtain Wall Spur (+44.3, -3.5 .. +44.5, +18.7) ---
    add_ruin_wall(m, +44.3, -3.2, +44.4, +8.2, 4.2, 8.6, 3.8, 3, mats, lod=lod, seed=9)
    add_ruin_wall(m, +44.8, +8.2, +44.8, +18.6, 3.2, 5.8, 3.0, 3, mats, lod=lod, seed=11)

    # --- 3. South Defensive Curtain Wall (-41.0, -7.8 .. +39.6, -9.5) ---
    add_ruin_wall(m, -41.0, -6.7, +39.6, -9.6, 3.2, 5.6, 4.6, 10, mats, lod=lod, seed=15)

    # --- 4. SW Ruined Corner Tower / Bastion (-55.5..-40.3, -12.2..+2.5) ---
    add_ruin_wall(m, -55.0, -11.5, -41.0, -11.5, 4.2, 8.2, 2.2, 3, mats, lod=lod, seed=21)
    add_ruin_wall(m, -55.0, +1.8, -40.8, +1.8, 4.2, 7.6, 2.2, 3, mats, lod=lod, seed=23)
    add_ruin_wall(m, -54.8, -11.5, -54.8, +1.8, 4.2, 8.5, 2.2, 3, mats, lod=lod, seed=25)
    add_ruin_wall(m, -41.2, -11.5, -41.2, +1.8, 3.8, 7.2, 2.0, 2, mats, lod=lod, seed=27)
    # Rubble fill inside roofless SW corner bastion
    m.block(-48.0, -4.9, BASE, 13.0, 12.6, -BASE + 2.4, mats["rubble"])

    # --- 5. NW Broken Wall Spur (-49.5, +2.3 .. -40.7, +17.8) ---
    add_ruin_wall(m, -49.4, +2.3, -40.7, +17.8, 3.4, 6.2, 5.0, 4, mats, lod=lod, seed=31)


if __name__ == "__main__":
    export("kaunas-castle", SIZE, build)
