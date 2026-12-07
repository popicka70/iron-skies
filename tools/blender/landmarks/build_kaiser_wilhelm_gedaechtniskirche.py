"""Kaiser-Wilhelm-Gedaechtniskirche, Berlin (spec 0010 R09, germany-north-1944).

Franz Schwechten, 1891-1895 (Rhenish Neo-Romanesque tuff/sandstone; originally
five towers with a 113 m main west spire, cruciform nave/transepts, and
polygonal east choir).

Mid-1944 state: severely hit in the RAF raid of 22-23 November 1943. The main
west spire fractured jaggedly at ~68-71 m ("der hohle Zahn"), the flanking
stair turrets lost parts of their roofs, and the church nave, transepts and
polygonal east choir burned out into a roofless, soot-darkened stone shell
(the ruined nave and choir stood until demolition in 1957, and Egon Eiermann's
modernist church/bell tower date from 1959-63). Plain architectural ruin only.

OSM anchor: way/15218373 ("Kaiser-Wilhelm-Gedaechtniskirche (Ruine)") in the
pinned Berlin extract (berlin-261201.osm.pbf), 563.0 m2 footprint covering the
post-1957 surviving west tower & apses, oriented envelope 18.397 x 37.854 m
with +X bearing 85.6563 deg (+X east along the church nave axis toward
Tauentzienstrasse, -X west out the main triple portal toward Breitscheidplatz /
Hardenbergstrasse). The 1944 gutted nave, transepts and east choir extend
eastward (+X) over the pre-1957 church footprint; precincts.tres suppresses
the post-war 1961 Eiermann buildings (ways 15218371/72/74/75 and 363924687).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 38.36 m MSL,
local span 6.66 m). Deep -10.0 m stone footings with no bright flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (18.397, 37.854)
BASE = -10.0


def make_materials():
    return {
        "stone": material("TuffStone", (0.21, 0.19, 0.16), 0.92),
        "stone_dark": material("TuffWeathered", (0.14, 0.13, 0.11), 0.94),
        "soot": material("FireScorchedStone", (0.08, 0.07, 0.07), 0.97),
        "trim": material("StoneTrim", (0.26, 0.24, 0.20), 0.90),
        "plinth": material("StonePlinth", (0.13, 0.12, 0.11), 0.95),
        "rubble": material("BurntRubble", (0.11, 0.10, 0.09), 0.97),
        "slate": material("DamagedSlate", (0.10, 0.11, 0.13), 0.84),
        "dark": material("EmptyOpening", (0.04, 0.04, 0.05), 0.86),
    }


def add_jagged_spire_stump(m, cx, cy, z0, r0, r_top, heights_by_vertex, outer_mat, inner_mat, lod):
    """Hollow jagged broken octagonal stone spire stump (the iconic 'Hollow Tooth')."""
    n = len(heights_by_vertex)
    wall_t = 1.15
    # Build two rings: base ring at z0, jagged broken rim at heights_by_vertex
    outer_lo, outer_hi, inner_lo, inner_hi = [], [], [], []
    z_max = max(heights_by_vertex)
    for i, zh in enumerate(heights_by_vertex):
        ang = math.pi / n + math.tau * i / n
        ca, sa = math.cos(ang), math.sin(ang)
        frac = (zh - z0) / max(1.0, (z_max - z0))
        rr = r0 + (r_top - r0) * frac
        ri = max(0.8, rr - wall_t)
        outer_lo.append((cx + r0 * ca, cy + r0 * sa, z0))
        outer_hi.append((cx + rr * ca, cy + rr * sa, zh))
        inner_lo.append((cx + (r0 - wall_t) * ca, cy + (r0 - wall_t) * sa, z0))
        inner_hi.append((cx + ri * ca, cy + ri * sa, zh - 0.15))

    verts = outer_lo + outer_hi + inner_lo + inner_hi
    faces_out, faces_in = [], []
    for i in range(n):
        j = (i + 1) % n
        # Outer spire face
        faces_out.append((i, j, n + j, n + i))
        # Broken rim top lip
        faces_in.append((n + i, n + j, 3 * n + j, 3 * n + i))
        # Inner hollow scorched wall face (reversed winding)
        faces_in.append((2 * n + j, 2 * n + i, 3 * n + i, 3 * n + j))
    # Scorched floor slab inside the hollow spire base
    faces_in.append(tuple(range(2 * n, 3 * n)))

    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces_out, outer_mat)
    m.add_faces(start, faces_in, inner_mat)


def add_ruined_wall(m, x0, y0, x1, y1, z_base, h_profile, thick, mat, soot_mat):
    """Standing stone wall with jagged bomb-damaged crest along segment (x0,y0)->(x1,y1)."""
    dx, dy = x1 - x0, y1 - y0
    L = max(1e-4, math.hypot(dx, dy))
    nx, ny = -dy / L * (thick / 2.0), dx / L * (thick / 2.0)
    k = len(h_profile) - 1
    for i in range(k):
        t0, t1 = i / k, (i + 1) / k
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        ha, hb = h_profile[i], h_profile[i + 1]
        lo = [(ax - nx, ay - ny, z_base), (bx - nx, by - ny, z_base),
              (bx + nx, by + ny, z_base), (ax + nx, ay + ny, z_base)]
        hi = [(ax - nx, ay - ny, ha), (bx - nx, by - ny, hb),
              (bx + nx, by + ny, hb), (ax + nx, ay + ny, ha)]
        m.prism(lo, hi, mat)
        # Scorched broken crest cap strip
        m.prism(hi, [(p[0], p[1], p[2] + 0.35) for p in hi], soot_mat)


def add_radial_window(m, cx, cy, r, ang, z0, z1, width, mat):
    """Thin flush quad oriented radially outward on a cylinder/octagon face."""
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa * (width / 2.0), ca * (width / 2.0)
    ox, oy = cx + r * ca, cy + r * sa
    verts = [
        (ox - tx, oy - ty, z0), (ox + tx, oy + ty, z0),
        (ox + tx, oy + ty, z1), (ox - tx, oy - ty, z1),
    ]
    m.add(verts, [(0, 1, 2, 3)], mat)


def add_flanking_turret(m, cx, cy, z0, h_shaft, h_spire, mats, lod, *, broken=False):
    """Neo-Romanesque octagonal/square flanking stair turret."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    soot = mats["soot"]
    trim = mats["trim"]
    slate = mats["slate"]
    dark = mats["dark"]

    # Square base up to z = 24
    m.block(cx, cy, BASE, 5.4, 5.4, -BASE + 24.0, stone)
    # Octagonal upper turret shaft (24 .. h_shaft)
    section(m, cx, cy, [(24.0, 2.85), (h_shaft, 2.75)], stone, (12, 8, 6)[lod])
    section(m, cx, cy, [(h_shaft - 0.6, 3.05), (h_shaft + 0.3, 3.05)], trim, (12, 8, 6)[lod])
    # Dark Romanesque gallery slits (flush radial quads)
    if lod < 2:
        for k in range(4):
            a = math.tau * k / 4
            add_radial_window(m, cx, cy, 2.84, a, h_shaft - 5.5, h_shaft - 1.5, 1.15, dark)
    if broken:
        # Damaged/truncated stone cone roof
        add_jagged_spire_stump(
            m, cx, cy, h_shaft, 2.55, 1.35,
            [h_spire - 1.5, h_spire, h_spire - 0.8, h_spire - 2.4,
             h_spire - 3.2, h_spire - 2.0, h_spire - 0.6, h_spire - 1.2],
            soot, soot, lod,
        )
    else:
        # Intact steep stone/slate spirelet (slightly scorched at top)
        section(m, cx, cy, [(h_shaft, 2.65), (h_spire - 2.0, 0.85), (h_spire, 0.16)], slate, (10, 8, 6)[lod])


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    soot = mats["soot"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    rubble = mats["rubble"]
    dark = mats["dark"]

    # =========================================================================
    # 1. SURVIVING WEST TOWER & MEMORIAL HALL (way/15218373: x in [-9.2,+9.2], y in [-18.9,+18.9])
    # =========================================================================
    # Deep footing under west front block
    m.block(0.0, 0.0, BASE, 18.4, 27.6, -BASE + 2.2, plinth)
    # Main Neo-Romanesque west front masonry block (z = 2.2 .. 22.0)
    m.block(0.0, 0.0, 2.2, 18.0, 26.8, 19.8, stone)
    # Cornice mouldings
    m.block(0.0, 0.0, 21.8, 18.6, 27.4, 0.9, trim)

    # West entrance front (-X = -9.0): triple arched Romanesque portals + giant empty rose window
    for py in (-3.6, 0.0, +3.6):
        m.block(-9.05, py, 0.4, 0.45, 2.2, 5.2, dark)
        # Small steep gablets over the three portals
        m.block(-9.25, py, 5.6, 0.55, 2.5, 1.8, trim, top=(0.55, 0.25))
    # Giant circular rose window opening on -X face (outward normal = -X)
    rose_r = 3.55
    rose_z = 13.6
    rn = (16, 10, 6)[lod]
    rpts = [(-9.15, rose_r * math.cos(math.tau * i / rn),
             rose_z + rose_r * math.sin(math.tau * i / rn)) for i in range(rn)]
    m.add(rpts, [tuple(reversed(range(rn)))], dark)
    if lod < 2:
        for a, b in zip(rpts, rpts[1:] + rpts[:1]):
            m.beam(a, b, 0.38, trim, sides=4)
    # West front triangular gable (z = 22.5 .. 30.8)
    m.block(-7.8, 0.0, 22.5, 2.6, 17.5, 8.2, stone, top=(2.6, 0.8))

    # North and South semicircular side apse chapels (matching OSM pt[66]=(+1.54,+18.93) & pt[39]=(+2.27,-18.76))
    n_ap = (16, 10, 6)[lod]
    for sy in (-1, 1):
        ay = sy * 13.5
        section(m, 1.5, ay, [(BASE, 5.3), (2.2, 5.3)], plinth, n_ap)
        section(m, 1.5, ay, [(2.2, 5.15), (12.4, 5.15)], stone, n_ap)
        section(m, 1.5, ay, [(12.4, 5.45), (13.3, 5.45)], trim, n_ap)
        # Burnt roof shell / dark interior on side apses
        section(m, 1.5, ay, [(13.3, 4.9), (15.6, 1.2)], soot, n_ap)
        if lod < 2:
            for k in (-1, 0, 1):
                ang = sy * math.pi / 2.0 + k * 0.55
                add_radial_window(m, 1.5, ay, 5.25, ang, 4.8, 9.8, 1.45, dark)

    # Two flanking western stair turrets (surveyed positions (-6.4, -9.9) and (-6.3, +11.0))
    # SW turret ~45 m (survived taller), NW turret ~39 m (truncated/damaged roof)
    add_flanking_turret(m, -6.4, -9.9, 0.0, 34.5, 45.5, mats, lod, broken=False)
    add_flanking_turret(m, -6.3, +11.0, 0.0, 33.5, 39.0, mats, lod, broken=True)

    # --- Main Central Tower Shaft & Iconic Broken Spire ("der hohle Zahn", 71 m apex!) ---
    tcx, tcy = 0.8, 0.0
    # Lower square tower stage above nave roof (z = 22.0 .. 37.5, 14.4 x 14.4 m)
    m.block(tcx, tcy, 22.0, 14.4, 14.4, 15.5, stone)
    # Darkened clock dials & Romanesque arcade windows on the 4 faces
    for sgn in (-1, 1):
        m.block(tcx + sgn * 7.28, tcy, 29.0, 0.25, 3.8, 3.8, dark)
        m.block(tcx, tcy + sgn * 7.28, 29.0, 3.8, 0.25, 3.8, dark)
    m.block(tcx, tcy, 37.5, 15.2, 15.2, 1.1, trim)

    # Octagonal belfry gallery stage (z = 38.6 .. 55.5, r = 7.4 m -> matches OSM height 56 m)
    b_sides = (16, 12, 8)[lod]
    section(m, tcx, tcy, [(38.6, 7.6), (43.5, 7.3), (55.5, 7.2)], stone, b_sides)
    section(m, tcx, tcy, [(43.5, 7.7), (44.4, 7.7)], trim, b_sides)
    # Four corner pinnacles on the square-to-octagon transition (z = 38.6 .. 48.0)
    for px in (-1, 1):
        for py in (-1, 1):
            m.block(tcx + px * 6.0, tcy + py * 6.0, 38.6, 2.5, 2.5, 7.2, dark_st)
            m.block(tcx + px * 6.0, tcy + py * 6.0, 45.8, 2.3, 2.3, 3.4, soot, top=(0.5, 0.5))
    # Tall dark empty Romanesque belfry arches all around the octagon (flush radial quads)
    for k in range(8):
        a = math.tau * k / 8
        add_radial_window(m, tcx, tcy, 7.32, a, 45.2, 53.8, 2.6, dark)
    # Upper gablets & scorched cornice ring at z = 55.5
    section(m, tcx, tcy, [(55.0, 7.55), (56.2, 7.45)], soot, b_sides)

    # Iconic JAGGED BROKEN OCTAGONAL STONE SPIRE STUMP (z = 56.0 .. 71.0 m!)
    # Matches OSM building:parts (west/SW peak 71 m, east edge fractured down to ~59-61 m)
    jagged_heights = [
        60.2,  # +X/+Y (NE, broken lower)
        64.5,  # +Y/+X (N)
        69.8,  # -X/+Y (NW)
        71.0,  # -X (W high tooth peak!)
        70.6,  # -X/-Y (SW high tooth peak!)
        66.2,  # -Y (S)
        62.4,  # +X/-Y (SE)
        59.4,  # +X (E lowest fracture!)
    ]
    add_jagged_spire_stump(m, tcx, tcy, 56.0, 6.85, 3.90, jagged_heights, dark_st, soot, lod)

    # =========================================================================
    # 2. BURNT-OUT 1944 ROOFLESS NAVE, TRANSEPTS & EAST CHOIR SHELL (x in [+9.2, +44.0])
    # (Stood as a gutted ruin after 23 Nov 1943 until demolition in 1957)
    # =========================================================================
    # Buried masonry foundation + blackened rubble floor inside the gutted church
    m.block(26.0, 0.0, BASE, 35.0, 22.0, -BASE + 1.2, plinth)
    m.block(23.5, 0.0, BASE, 15.0, 38.0, -BASE + 1.2, plinth)
    # Rubble mounds along the roofless nave floor
    m.block(24.0, 0.0, 0.4, 28.0, 17.5, 2.0, rubble, top=(22.0, 11.0))

    # North & South gutted nave side walls (x = 9.0 .. 16.5 and 30.5 .. 37.5, y = ±10.2)
    for sy in (-1, 1):
        add_ruined_wall(m, 9.0, sy * 10.2, 16.8, sy * 10.2, 0.0,
                        [18.5, 16.2, 17.4], 1.5, stone, soot)
        add_ruined_wall(m, 30.2, sy * 10.2, 37.5, sy * 10.2, 0.0,
                        [16.8, 15.0, 17.2], 1.5, stone, soot)
        # Gutted North & South transept arms projecting to y = ±18.5 (x in [16.5, 30.5])
        add_ruined_wall(m, 16.5, sy * 10.2, 16.5, sy * 18.5, 0.0,
                        [18.0, 17.2, 19.0], 1.5, stone, soot)
        add_ruined_wall(m, 30.5, sy * 10.2, 30.5, sy * 18.5, 0.0,
                        [17.5, 18.6, 19.2], 1.5, stone, soot)
        # Transept end gable walls (standing with shattered gable peaks and empty rose voids!)
        add_ruined_wall(m, 16.5, sy * 18.5, 30.5, sy * 18.5, 0.0,
                        [19.2, 24.5, 27.8, 23.2, 19.0], 1.6, stone, soot)
        # Empty transept rose window void (projects proud on outer face y = sy * 19.4)
        m.block(23.5, sy * 19.35, 11.2, 5.6, 0.35, 5.6, dark)
        m.block(23.5, sy * 19.35, 3.5, 2.8, 0.35, 5.4, dark)

    # Polygonal East Choir Apse (x = 37.5 .. 45.0, y = -9.8 .. +9.8) — hollow burnt shell
    choir_pts = [
        (37.5, -10.2), (42.8, -7.2), (45.2, -2.5),
        (45.2, +2.5), (42.8, +7.2), (37.5, +10.2),
    ]
    choir_h = [17.2, 16.0, 14.5, 15.8, 17.4, 16.6]
    for i in range(len(choir_pts) - 1):
        ax, ay = choir_pts[i]
        bx, by = choir_pts[i + 1]
        add_ruined_wall(m, ax, ay, bx, by, 0.0, [choir_h[i], choir_h[i + 1]], 1.4, stone, soot)
        # Empty arched choir window void on outer face of each polygonal bay
        mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
        ang = math.atan2(my, mx - 37.0)
        add_radial_window(m, mx, my, 0.85, ang, 5.0, 11.8, 2.2, dark)
    # Two smaller burnt-out eastern choir towers flanking the apse (seen in 1900 Tauentzienstr. postcard!)
    add_flanking_turret(m, 36.2, -11.5, 0.0, 31.0, 38.5, mats, lod, broken=True)
    add_flanking_turret(m, 36.2, +11.5, 0.0, 32.0, 41.5, mats, lod, broken=True)


if __name__ == "__main__":
    export("kaiser-wilhelm-gedaechtniskirche", SIZE, build)
