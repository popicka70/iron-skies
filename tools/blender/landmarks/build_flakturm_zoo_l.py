"""Flakturm I Zoo — L-Tower (Leitturm), Berlin (spec 0010 R09, germany-north-1944).

Friedrich Tamms, built Oct 1940 - Apr 1941 (Generation-1 reinforced-concrete
fire-control and radar command tower paired with Flakturm Zoo G-Tower; 50.0 x 23.0 m
footprint, ~39 m roof deck, crowned by a FuMG 65 Wuerzburg-Riese 7.4 m parabolic
fire-control radar dish on a concrete rooftop turntable).

Mid-1944 state: operational and intact (demolished in 1947-48; absent from OSM).
Plain utilitarian concrete only — no flags, banners or regime markings.

Placement: manual rectangle at the historical Tiergarten site north of the
Landwehrkanal (52.51130 N, 13.33640 E, 50.0 x 23.0 m, heading 85 deg E-W long
axis), ~195 m north of the G-Tower.

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 40.5 m MSL).
Deep -14.0 m concrete footings with no bright flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (50.000, 23.000)
BASE = -14.0


def make_materials():
    return {
        "conc": material("FlakConcrete", (0.18, 0.18, 0.17), 0.94),
        "conc_dark": material("FlakConcreteDark", (0.13, 0.13, 0.12), 0.95),
        "conc_top": material("FlakConcreteTop", (0.22, 0.22, 0.20), 0.92),
        "plinth": material("FlakPlinth", (0.11, 0.11, 0.10), 0.96),
        "steel": material("FlakSteel", (0.09, 0.10, 0.10), 0.54, metallic=0.60),
        "dish": material("RadarDishSteel", (0.15, 0.16, 0.17), 0.52, metallic=0.52),
        "dark": material("ShutterRecess", (0.04, 0.04, 0.05), 0.84),
    }


def add_wuerzburg_riese(m, cx, cy, z0, steel, dish_mat, lod):
    """FuMG 65 Wuerzburg-Riese 7.4 m parabolic fire-control radar on rooftop pedestal."""
    # Octagonal armored cabin & turntable pedestal (z = z0 .. z0 + 3.2)
    section(m, cx, cy, [(z0, 2.6), (z0 + 1.2, 2.3), (z0 + 2.8, 1.7)], steel, (12, 8, 6)[lod])
    # Tilted parabolic dish centered at (cx, cy, z0 + 5.2), tilted ~32 deg upward facing NW
    dz_c = z0 + 4.9
    elev = math.radians(32.0)
    az = math.radians(-35.0)
    # Dish normal direction
    nx = math.cos(elev) * math.cos(az)
    ny = math.cos(elev) * math.sin(az)
    nz = math.sin(elev)
    # Orthogonal dish plane axes
    ux, uy, uz = -math.sin(az), math.cos(az), 0.0
    vx = -math.sin(elev) * math.cos(az)
    vy = -math.sin(elev) * math.sin(az)
    vz = math.cos(elev)

    def dish_pt(r, a, depth):
        ca, sa = math.cos(a), math.sin(a)
        return (
            cx + r * (ca * ux + sa * vx) + depth * nx,
            cy + r * (ca * uy + sa * vy) + depth * ny,
            dz_c + r * (ca * uz + sa * vz) + depth * nz,
        )

    segs = (18, 12, 8)[lod]
    rings = [(0.5, 0.0), (1.8, 0.35), (3.0, 0.95), (3.7, 1.55)]
    verts = []
    for rr, dd in rings:
        for i in range(segs):
            verts.append(dish_pt(rr, math.tau * i / segs, dd))
    # Back shell offset slightly behind so dish is solid from both sides
    for rr, dd in rings:
        for i in range(segs):
            verts.append(dish_pt(rr, math.tau * i / segs, dd - 0.18))
    faces = []
    nr = len(rings)
    off = nr * segs
    for k in range(nr - 1):
        for i in range(segs):
            j = (i + 1) % segs
            # Front concave face
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j, (k + 1) * segs + i))
            # Back convex face (reversed)
            faces.append((off + k * segs + j, off + k * segs + i,
                          off + (k + 1) * segs + i, off + (k + 1) * segs + j))
    # Outer rim cap
    k = nr - 1
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((k * segs + i, k * segs + j, off + k * segs + j, off + k * segs + i))
    # Center hub cap
    faces.append(tuple(range(segs)))
    faces.append(tuple(reversed(range(off, off + segs))))
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces, dish_mat, smooth=True)

    # Dipole feed horn strut projecting along dish normal
    m.beam((cx, cy, dz_c), (cx + 2.8 * nx, cy + 2.8 * ny, dz_c + 2.8 * nz), 0.18, steel, sides=6)
    # Mounting yoke from pedestal to dish back
    m.beam((cx, cy, z0 + 2.4), (cx - 0.5 * nx, cy - 0.5 * ny, dz_c - 0.5 * nz), 0.55, steel, sides=6)


def build(m, lod):
    mats = make_materials()
    conc = mats["conc"]
    dark_c = mats["conc_dark"]
    top_c = mats["conc_top"]
    plinth = mats["plinth"]
    steel = mats["steel"]
    dish = mats["dish"]
    dark = mats["dark"]

    # --- 1. Deep reinforced-concrete foundation & main rectangular monolith (45.0 x 18.6 m) ---
    m.block(0.0, 0.0, BASE, 46.2, 19.6, -BASE + 4.5, plinth)
    m.block(0.0, 0.0, 4.5, 45.0, 18.4, 30.5, conc)
    # Heavy horizontal concrete formwork courses
    for zb in (11.5, 19.5, 26.8):
        m.block(0.0, 0.0, zb, 45.6, 19.0, 0.65, dark_c)

    # Four subtle corner concrete piers/buttresses
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(sx * 21.8, sy * 8.6, BASE, 3.2, 3.2, -BASE + 36.2, conc)

    # Armored steel-shuttered slit windows along the long north/south faces (4 stories)
    for z_win in (7.8, 13.8, 19.8, 24.4):
        for u in (-15.0, -9.0, -3.0, +3.0, +9.0, +15.0):
            for sy in (-1, 1):
                m.block(u, sy * 9.32, z_win, 1.35, 0.25, 1.95, steel)
        for sx in (-1, 1):
            for v in (-3.2, +3.2):
                m.block(sx * 22.62, v, z_win, 0.25, 1.35, 1.95, steel)

    # Armored base entrance bunker on south side
    m.block(0.0, -10.2, BASE, 7.6, 2.8, -BASE + 5.8, dark_c)
    m.block(0.0, -11.65, 0.2, 3.4, 0.3, 3.8, dark)

    # --- 2. Cantilevered wrap-around gallery ("Schwalbennest", full 50.0 x 23.0 m envelope!) ---
    m.block(0.0, 0.0, 27.2, 49.8, 22.8, 1.2, dark_c)
    # Hollow parapet rim around the cantilevered gallery
    for sy in (-1, 1):
        m.block(0.0, sy * 11.0, 28.4, 49.8, 0.85, 1.5, conc)
    for sx in (-1, 1):
        m.block(sx * 24.5, 0.0, 28.4, 0.85, 22.8, 1.5, conc)

    # --- 3. Upper Command & Fire-Control Deck (z = 35.0 .. 39.2 m) ---
    m.block(0.0, 0.0, 35.0, 44.6, 18.0, 0.8, top_c)
    # Armored fire-control parapet walls
    for sy in (-1, 1):
        m.block(0.0, sy * 8.6, 35.6, 44.6, 1.0, 2.0, conc)
    for sx in (-1, 1):
        m.block(sx * 21.8, 0.0, 35.6, 1.0, 18.0, 2.0, conc)

    # Raised central armored fire-control / radar elevator penthouse (z = 35.6 .. 39.4)
    m.block(0.0, 0.0, 35.6, 15.0, 13.2, 3.8, conc)
    m.block(0.0, 0.0, 39.4, 15.6, 13.8, 0.45, top_c)
    # Observation slit band around command penthouse
    for sy in (-1, 1):
        m.block(0.0, sy * 6.72, 37.6, 10.0, 0.25, 0.75, dark)
    for sx in (-1, 1):
        m.block(sx * 7.62, 0.0, 37.6, 0.25, 8.0, 0.75, dark)

    # Flanking optical rangefinder concrete tubs on east and west deck wings
    for sx in (-1, 1):
        section(m, sx * 15.5, 0.0, [(35.6, 4.6), (38.8, 4.6)], conc, (14, 10, 6)[lod])
        section(m, sx * 15.5, 0.0, [(38.8, 3.8), (39.3, 3.2)], steel, (12, 8, 6)[lod])

    # Iconic FuMG 65 Wuerzburg-Riese parabolic radar dish mounted atop the central penthouse
    add_wuerzburg_riese(m, 0.0, 0.0, 39.8, steel, dish, lod)


if __name__ == "__main__":
    export("flakturm-zoo-l", SIZE, build)
