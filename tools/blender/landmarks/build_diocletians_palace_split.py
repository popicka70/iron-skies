"""Diocletian's Palace Roman Perimeter Walls & Corner Towers, Split — mid-1944 state (spec 0010, yugoslavia-nw-1944).

305 AD Roman imperial castrum/palace of Emperor Diocletian (~215 x 180 m,
massive 15-20 m weathered Dalmatian Brač limestone ashlar perimeter walls,
three surviving square corner watchtowers — NW, NE, SE; the SW tower collapsed
in 1550 and is omitted — the monumental Golden Gate (north), Silver Gate (east),
South Riva waterfront arcaded cryptoporticus sea wall (south), and the Roman
Vestibule rotunda behind the Peristyle). The Cathedral of Saint Domnius /
Mausoleum and its 57 m Bell Tower are authored as a separate landmark entry
(split-st-domnius-cathedral, way/272588434).

Mid-1944 state: intact Roman perimeter walls, corner towers, waterfront gallery
and Vestibule embedded in Split's old town (plain weathered Roman masonry, no
flags or banners).

OSM anchor: way/124199075 (barrier=city_wall, height=17 m) in
croatia-261204.osm.pbf (1,198.4 m2 U-shaped Roman wall band, oriented envelope
205.008 x 164.890 m, long edge bearing 188.9137 deg; +X SSW toward the Riva
waterfront, +Y ESE toward the Silver Gate). Uses replace_generic = false so the
medieval old-town fabric inside the palace remains standing.
Height source: europe-30m-tiles-1944 (centre H0 = 15.50 m MSL; ground slopes
from +17.5 m at the North Golden Gate down to +5.2 m at the South Riva
waterfront). Wall runs follow exact local 30 m terrain heights with deep -10 m
footings below local grade.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (205.008, 164.890)


def _wall_run(m, p0: tuple[float, float, float], p1: tuple[float, float, float],
              thickness: float, height: float, mat_wall, mat_trim, mat_dark,
              mat_void, lod: int, *, arcade: bool = False, arcade_side: int = 1):
    """Terrain-following Roman limestone ashlar wall segment between (x,y,dz) endpoints."""
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.5:
        return
    nx, ny = -dy / L, dx / L
    ht = 0.5 * thickness
    foot = 10.0

    # Deep footings + main Roman limestone wall
    lo = [
        (x0 - nx * ht, y0 - ny * ht, z0 - foot),
        (x1 - nx * ht, y1 - ny * ht, z1 - foot),
        (x1 + nx * ht, y1 + ny * ht, z1 - foot),
        (x0 + nx * ht, y0 + ny * ht, z0 - foot),
    ]
    mid = [
        (x0 - nx * ht, y0 - ny * ht, z0 + 1.2),
        (x1 - nx * ht, y1 - ny * ht, z1 + 1.2),
        (x1 + nx * ht, y1 + ny * ht, z1 + 1.2),
        (x0 + nx * ht, y0 + ny * ht, z0 + 1.2),
    ]
    hi = [
        (x0 - nx * ht, y0 - ny * ht, z0 + height),
        (x1 - nx * ht, y1 - ny * ht, z1 + height),
        (x1 + nx * ht, y1 + ny * ht, z1 + height),
        (x0 + nx * ht, y0 + ny * ht, z0 + height),
    ]
    m.prism(lo, mid, mat_dark)
    m.prism(mid, hi, mat_wall)

    # Roman stone cornice & mid string-course moulding along top & gallery sill
    ht_c = ht + 0.35
    c_lo = [
        (x0 - nx * ht_c, y0 - ny * ht_c, z0 + height - 0.8),
        (x1 - nx * ht_c, y1 - ny * ht_c, z1 + height - 0.8),
        (x1 + nx * ht_c, y1 + ny * ht_c, z1 + height - 0.8),
        (x0 + nx * ht_c, y0 + ny * ht_c, z0 + height - 0.8),
    ]
    c_hi = [
        (x0 - nx * ht_c, y0 - ny * ht_c, z0 + height + 0.3),
        (x1 - nx * ht_c, y1 - ny * ht_c, z1 + height + 0.3),
        (x1 + nx * ht_c, y1 + ny * ht_c, z1 + height + 0.3),
        (x0 + nx * ht_c, y0 + ny * ht_c, z0 + height + 0.3),
    ]
    m.prism(c_lo, c_hi, mat_trim)

    # South Riva waterfront Roman cryptoporticus arched gallery (upper floor)
    if arcade and lod < 2:
        n_arches = max(6, int(L / (5.2 if lod == 0 else 8.0)))
        tx, ty = dx / L, dy / L
        anx, any_ = arcade_side * nx, arcade_side * ny
        # Mid-wall horizontal gallery sill cornice
        s_off = ht + 0.28
        m.beam((x0 + anx * s_off, y0 + any_ * s_off, z0 + height - 6.8),
               (x1 + anx * s_off, y1 + any_ * s_off, z1 + height - 6.8), 0.55, mat_trim, depth=0.65, sides=4)
        for i in range(n_arches):
            t = (i + 0.5) / n_arches
            ax = x0 + dx * t + anx * (ht + 0.12)
            ay = y0 + dy * t + any_ * (ht + 0.12)
            az = z0 + (z1 - z0) * t + height - 6.2
            aw = 1.25
            ah = 4.2
            p_w = [
                (ax - tx * aw, ay - ty * aw, az),
                (ax + tx * aw, ay + ty * aw, az),
                (ax + tx * aw, ay + ty * aw, az + ah),
                (ax - tx * aw, ay - ty * aw, az + ah),
            ]
            face = (0, 3, 2, 1) if arcade_side > 0 else (0, 1, 2, 3)
            m.add(p_w, [face], mat_void)
            # Engaged Roman half-column pilaster between arches (LOD0)
            if lod == 0:
                px = x0 + dx * (i / n_arches) + anx * (ht + 0.25)
                py = y0 + dy * (i / n_arches) + any_ * (ht + 0.25)
                pz = z0 + (z1 - z0) * (i / n_arches) + height - 6.6
                m.beam((px, py, pz), (px, py, pz + 5.6), 0.55, mat_trim, sides=4)


def _roman_tower(m, cx: float, cy: float, dz: float, w: float, h: float,
                 mat_wall, mat_trim, mat_dark, mat_void, lod: int):
    """Massive square Roman ashlar watchtower (ref_2.jpg: NW, NE, SE corner towers)."""
    hw = 0.5 * w
    m.block(cx, cy, dz - 10.0, w + 0.4, w + 0.4, 11.2, mat_dark)
    m.block(cx, cy, dz + 1.2, w, w, h - 1.2, mat_wall)
    # Stone string course & flat weathered parapet cornice (no roofs — open masonry top as in ref_2.jpg!)
    m.block(cx, cy, dz + h * 0.55, w + 0.45, w + 0.45, 0.55, mat_trim)
    m.block(cx, cy, dz + h - 0.7, w + 0.55, w + 0.55, 0.85, mat_trim)
    if lod < 2:
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            tx, ty = -ny, nx
            for off in (-2.6, 2.6) if w > 10.0 else (0.0,):
                wx = cx + nx * (hw + 0.10) + tx * off
                wy = cy + ny * (hw + 0.10) + ty * off
                for wz in (dz + h - 5.5, dz + h - 11.5):
                    m.add([
                        (wx - tx * 0.62, wy - ty * 0.62, wz),
                        (wx + tx * 0.62, wy + ty * 0.62, wz),
                        (wx + tx * 0.62, wy + ty * 0.62, wz + 2.2),
                        (wx - tx * 0.62, wy - ty * 0.62, wz + 2.2),
                    ], [(0, 1, 2, 3)], mat_void)


def _roman_gate(m, cx: float, cy: float, dz: float, nx: float, ny: float,
                mat_wall, mat_trim, mat_dark, mat_void, lod: int):
    """Monumental Roman Palace Gate (Golden Gate / Silver Gate) with arched portal & flanking tower piers."""
    tx, ty = -ny, nx
    # Flanking octagonal Roman gate tower bases / buttress piers
    for side in (-1, 1):
        px = cx + tx * side * 6.8 + nx * 2.2
        py = cy + ty * side * 6.8 + ny * 2.2
        section(m, px, py, [(dz - 8.0, 3.6), (dz + 1.0, 3.4), (dz + 19.2, 3.2)],
                mat_wall, 8 if lod < 2 else 6, math.pi / 8)
        section(m, px, py, [(dz + 18.8, 3.5), (dz + 19.6, 3.5)], mat_trim, 8 if lod < 2 else 6, math.pi / 8)
    # Recessed dark Roman gate archway + upper blind niches
    if lod < 2:
        ax = cx + nx * 1.95
        ay = cy + ny * 1.95
        m.add([
            (ax - tx * 2.4, ay - ty * 2.4, dz),
            (ax + tx * 2.4, ay + ty * 2.4, dz),
            (ax + tx * 2.4, ay + ty * 2.4, dz + 6.5),
            (ax - tx * 2.4, ay - ty * 2.4, dz + 6.5),
        ], [(0, 1, 2, 3)], mat_void)
        for off in (-3.2, 0.0, 3.2):
            nx_p = ax + tx * off
            ny_p = ay + ty * off
            m.add([
                (nx_p - tx * 0.75, ny_p - ty * 0.75, dz + 10.5),
                (nx_p + tx * 0.75, ny_p + ty * 0.75, dz + 10.5),
                (nx_p + tx * 0.75, ny_p + ty * 0.75, dz + 14.5),
                (nx_p - tx * 0.75, ny_p - ty * 0.75, dz + 14.5),
            ], [(0, 1, 2, 3)], mat_void)


def _vestibule_rotunda(m, cx: float, cy: float, dz: float, mats, lod: int):
    """Roman Imperial Vestibule (relation/9493968, square limestone exterior enclosing open dome rotunda)."""
    hw = 7.4
    h_wall = 17.2
    m.block(cx, cy, dz - 8.0, hw * 2.04, hw * 2.04, 9.2, mats["stone_dark"])
    # Square outer limestone walls framing the open circular interior oculus
    wt = 2.2
    m.block(cx, cy - hw + wt * 0.5, dz + 1.2, hw * 2.0, wt, h_wall - 1.2, mats["stone"])
    m.block(cx, cy + hw - wt * 0.5, dz + 1.2, hw * 2.0, wt, h_wall - 1.2, mats["stone"])
    m.block(cx - hw + wt * 0.5, cy, dz + 1.2, wt, hw * 2.0, h_wall - 1.2, mats["stone"])
    m.block(cx + hw - wt * 0.5, cy, dz + 1.2, wt, hw * 2.0, h_wall - 1.2, mats["stone"])
    # Upper cylindrical brick-and-stone drum rising to open Roman oculus rim (z = 14..18.5 m)
    segs = (16, 12, 8)[lod]
    section(m, cx, cy, [(dz + 14.0, 6.2), (dz + 18.6, 5.4)], mats["trim"], segs)
    # Dark interior oculus opening cap slightly recessed
    section(m, cx, cy, [(dz + 18.4, 3.6), (dz + 18.7, 3.6)], mats["void"], segs)


def build(m, lod: int):
    mats = {
        # Weathered Dalmatian Brač Roman limestone (matches split-st-domnius-cathedral!)
        "stone": material("PalaceLimestone", (0.54, 0.51, 0.44), 0.88),
        "trim": material("PalaceTrim", (0.60, 0.57, 0.50), 0.85),
        "stone_dark": material("PalaceFooting", (0.37, 0.35, 0.30), 0.94),
        "void": material("PalaceArchVoid", (0.04, 0.04, 0.05), 0.82),
    }

    # Exact terrain-following wall corners from way/124199075 + 30 m GLO-30 samples (H0 = 15.50 m)
    # +X = SSW (Riva waterfront), +Y = ESE (Silver Gate)
    p_nw = (-100.8, -82.4, 2.0)
    p_ng = (-100.2, -4.0, 1.8)     # Golden Gate (north)
    p_ne = (-99.6, 73.8, 1.2)
    p_eg = (-4.0, 77.2, -0.2)      # Silver Gate (east)
    p_se = (100.8, 81.2, -10.3)
    p_sg = (100.4, 0.0, -9.7)      # Bronze Gate / South Riva centre
    p_sw = (99.8, -82.4, -7.8)

    # 1. North Roman Curtain Wall (Golden Gate facade, ~156 m)
    _wall_run(m, p_nw, p_ng, 3.2, 17.5, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)
    _wall_run(m, p_ng, p_ne, 3.2, 17.5, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)
    _roman_gate(m, p_ng[0], p_ng[1], p_ng[2], -1, 0, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)

    # 2. East Roman Curtain Wall (Silver Gate facade, ~201 m, sloping down toward sea)
    _wall_run(m, p_ne, p_eg, 3.2, 17.5, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)
    _wall_run(m, p_eg, p_se, 3.2, 18.2, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)
    _roman_gate(m, p_eg[0], p_eg[1], p_eg[2], 0, 1, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)

    # 3. South Riva Waterfront Imperial Cryptoporticus Sea Wall (~164 m, continuous Roman arcade facing +X sea!)
    _wall_run(m, p_se, p_sg, 3.4, 21.5, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod,
              arcade=True, arcade_side=1)
    _wall_run(m, p_sg, p_sw, 3.4, 21.0, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod,
              arcade=True, arcade_side=1)

    # 4. Three Surviving Massive Square Roman Corner Watchtowers (NW, NE, SE — SW collapsed 1550!)
    _roman_tower(m, -97.5, -78.0, 2.0, 13.4, 23.8, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)
    _roman_tower(m, -96.5, 71.0, 1.2, 13.4, 23.8, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)
    _roman_tower(m, 97.5, 77.5, -10.3, 13.6, 25.5, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)

    # Intermediate Roman square wall towers along North & East walls (still standing as stubs/bastions)
    _roman_tower(m, -100.5, -43.0, 1.9, 8.2, 19.8, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)
    _roman_tower(m, -100.0, 35.0, 1.5, 8.2, 19.8, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)
    _roman_tower(m, -52.0, 75.5, 0.5, 8.2, 19.8, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)
    _roman_tower(m, 48.0, 79.2, -5.2, 8.2, 20.5, mats["stone"], mats["trim"], mats["stone_dark"], mats["void"], lod)

    # 5. Roman Imperial Vestibule Rotunda (way/272625285, at (+50.2, -3.1), dz = -1.3 m)
    _vestibule_rotunda(m, 50.2, -3.1, -1.3, mats, lod)


if __name__ == "__main__":
    export("diocletians-palace-split", SIZE, build, grade=(0.0, 0.0))
