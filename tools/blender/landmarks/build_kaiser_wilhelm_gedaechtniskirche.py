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
local span 6.66 m). Deep -8.0 m tuff plinth skirt with no bright flat apron.

Round 37 (wave 37A, model-only polish): the west front gains a battered plinth,
triple splayed portal archivolts with engaged colonnettes and broken gablets,
a colonnetted rose window with a shattered sector, a scorched broken gable,
corner stair-turret stubs and rebuilt flanking-turret fragments. The gutted nave,
transepts, low aisles and polygonal choir become a layered roofless shell with
deep arcaded window voids, projecting buttresses, soot bands, fractured stone
ribs, exposed charred brick/timber cores, rubble heaps and a ragged hollow
octagonal spire stump with its west tooth at the unchanged 71.0 m apex. No
Eiermann concrete is added and no intact roof or 113 m spire is rebuilt.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (18.397, 37.854)
BASE = -8.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    z0, z1 = min(z0, z1), max(z0, z1)
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _area(outline):
    return 0.5 * sum(x0 * z1 - x1 * z0
                     for (x0, z0), (x1, z1) in zip(outline, outline[1:] + outline[:1]))


def add_prism_yz(m, x0, x1, outline, mat):
    """Prism extruded along X; outline as [(y, z), ...]."""
    outline = list(outline)
    if _area(outline) * (x1 - x0) < 0:
        outline.reverse()
    lo = [(x0, y, z) for y, z in outline]
    hi = [(x1, y, z) for y, z in outline]
    m.prism(lo, hi, mat)


def add_prism_xz(m, y0, y1, outline, mat):
    """Prism extruded along Y; outline as [(x, z), ...]."""
    outline = list(outline)
    if _area(outline) * (y1 - y0) > 0:
        outline.reverse()
    lo = [(x, y0, z) for x, z in outline]
    hi = [(x, y1, z) for x, z in outline]
    m.prism(lo, hi, mat)


def _wpt(cx, cy, rot_deg, u, v, z):
    rad = math.radians(rot_deg)
    return (cx + u * math.cos(rad) - v * math.sin(rad),
            cy + u * math.sin(rad) + v * math.cos(rad), z)


def add_rot_prism_v(m, cx, cy, rot_deg, v0, v1, outline, mat):
    """Prism extruded through a rotated wall; outline as [(u, z), ...]."""
    outline = list(outline)
    if _area(outline) * (v1 - v0) > 0:
        outline.reverse()
    lo = [_wpt(cx, cy, rot_deg, u, v0, z) for u, z in outline]
    hi = [_wpt(cx, cy, rot_deg, u, v1, z) for u, z in outline]
    m.prism(lo, hi, mat)


def add_arch_band_x(m, x_face, sgn, yc, z0, z1, hw, band, depth, mat, lod):
    """Round-headed archivolt band on a +/-X face."""
    spring = z1 - hw * 0.92
    n = 10 if lod == 0 else (7 if lod == 1 else 5)
    xc = x_face + sgn * depth * 0.5
    _box(m, x_face - 0.04, x_face + sgn * depth, yc - hw - band, yc - hw, z0, spring + 0.15, mat)
    _box(m, x_face - 0.04, x_face + sgn * depth, yc + hw, yc + hw + band, z0, spring + 0.15, mat)
    pts = [(yc + (hw + band * 0.5) * math.cos(math.pi * i / n),
            spring + ((z1 - spring) + band * 0.5) * math.sin(math.pi * i / n))
           for i in range(n + 1)]
    for a, b in zip(pts, pts[1:]):
        m.beam((xc, a[0], a[1]), (xc, b[0], b[1]), depth, mat, depth=band, sides=4)
    _box(m, x_face - 0.04, x_face + sgn * (depth + 0.10), yc - band * 0.48, yc + band * 0.48,
         z1 - 0.05, z1 + band * 1.15, mat)


def add_round_void_x(m, x_face, sgn, yc, z0, z1, hw, mat, lod):
    """Filled round-headed opening on a +/-X face (rect + semicircular head)."""
    spring = z1 - hw * 0.92
    n = 10 if lod == 0 else (7 if lod == 1 else 5)
    outline = [(yc - hw, z0), (yc + hw, z0), (yc + hw, spring)]
    for i in range(1, n):
        a = math.pi * i / n
        outline.append((yc + hw * math.cos(a), spring + (z1 - spring) * math.sin(a)))
    outline.append((yc - hw, spring))
    x0, x1 = (x_face - 0.22, x_face + 0.10) if sgn > 0 else (x_face - 0.10, x_face + 0.22)
    add_prism_yz(m, x0, x1, outline, mat)


def add_round_void_y(m, y_face, sgn, xc, z0, z1, hw, mat, lod):
    spring = z1 - hw * 0.92
    n = 10 if lod == 0 else (7 if lod == 1 else 5)
    outline = [(xc - hw, z0), (xc + hw, z0), (xc + hw, spring)]
    for i in range(1, n):
        a = math.pi * i / n
        outline.append((xc + hw * math.cos(a), spring + (z1 - spring) * math.sin(a)))
    outline.append((xc - hw, spring))
    y0, y1 = (y_face - 0.22, y_face + 0.10) if sgn > 0 else (y_face - 0.10, y_face + 0.22)
    add_prism_xz(m, y0, y1, outline, mat)


def _disc_yz(yc, zc, r, n=16):
    return [(yc + r * math.cos(math.tau * i / n), zc + r * math.sin(math.tau * i / n))
            for i in range(n)]


def _disc_xz(xc, zc, r, n=16):
    return [(xc + r * math.cos(math.tau * i / n), zc + r * math.sin(math.tau * i / n))
            for i in range(n)]


def add_jagged_spire_stump(m, cx, cy, z0, r0, r_top, heights_by_vertex, outer_mat, inner_mat, lod):
    """Hollow jagged broken octagonal stone spire stump (the iconic 'Hollow Tooth')."""
    n = len(heights_by_vertex)
    wall_t = 1.35
    outer_lo, outer_hi, inner_lo, inner_hi = [], [], [], []
    z_max = max(heights_by_vertex)
    for i, zh in enumerate(heights_by_vertex):
        ang = math.pi / n + math.tau * i / n
        ca, sa = math.cos(ang), math.sin(ang)
        frac = (zh - z0) / max(1.0, (z_max - z0))
        rr = r0 + (r_top - r0) * frac
        ri = max(1.0, rr - wall_t)
        outer_lo.append((cx + r0 * ca, cy + r0 * sa, z0))
        outer_hi.append((cx + rr * ca, cy + rr * sa, zh))
        inner_lo.append((cx + (r0 - wall_t) * ca, cy + (r0 - wall_t) * sa, z0))
        inner_hi.append((cx + ri * ca, cy + ri * sa, zh - 0.20))

    verts = outer_lo + outer_hi + inner_lo + inner_hi
    faces_out, faces_in = [], []
    for i in range(n):
        j = (i + 1) % n
        faces_out.append((i, j, n + j, n + i))
        faces_in.append((n + i, n + j, 3 * n + j, 3 * n + i))
        faces_in.append((2 * n + j, 2 * n + i, 3 * n + i, 3 * n + j))
    faces_in.append(tuple(range(2 * n, 3 * n)))

    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces_out, outer_mat)
    m.add_faces(start, faces_in, inner_mat)


def add_rubble_heap(m, cx, cy, width, length, h, mats, lod, seed=0):
    """Angle-of-repose rubble heap of fallen ashlar blocks and charred timbers."""
    stone, soot, brick, timber = mats["stone"], mats["soot"], mats["brick"], mats["timber"]
    _box(m, cx - width * 0.5, cx + width * 0.5, cy - length * 0.5, cy + length * 0.5,
         0.0, h * 0.55, soot)
    _box(m, cx - width * 0.36, cx + width * 0.36, cy - length * 0.36, cy + length * 0.36,
         0.0, h * 0.86, stone)
    _box(m, cx - width * 0.20, cx + width * 0.20, cy - length * 0.18, cy + length * 0.18,
         0.0, h, brick)
    if lod < 2:
        n = 7 if lod == 0 else 3
        for k in range(n):
            a = (k / n) * math.tau + seed
            rr = 0.30 + 0.18 * ((k * 7 + seed * 3) % 5) / 5.0
            px = cx + width * rr * math.cos(a)
            py = cy + length * rr * math.sin(a)
            s = 0.35 + 0.25 * ((k * 5 + seed) % 4) / 4.0
            add_rot_block_local = None
            _box(m, px - s, px + s, py - s * 0.7, py + s * 0.7, 0.0, h * 0.55 + s, stone)
        for k in range(3 if lod == 0 else 1):
            a = (k / max(1, 3)) * math.tau + seed * 0.7
            px = cx + width * 0.55 * math.cos(a)
            py = cy + length * 0.55 * math.sin(a)
            m.beam((px, py, h * 0.35), (px + 0.8 * math.cos(a), py + 0.8 * math.sin(a),
                                       h * 0.35 + 0.7), 0.16, timber, sides=4)


def add_broken_rib(m, x, y0, y1, z_spring, rise, depth, mats, lod, broken_at=0.55):
    """Half-arch rib fragment springing from a roofless wall and ending jagged."""
    stone, soot = mats["stone"], mats["soot"]
    n = 7 if lod == 0 else 5
    pts = []
    for i in range(n + 1):
        t = i / n
        yy = y0 + (y1 - y0) * t
        zz = z_spring + rise * math.sin(math.pi * 0.5 * t)
        pts.append((x, yy, zz))
    keep = max(2, int(round(n * broken_at)))
    for a, b in zip(pts[:keep], pts[1:keep]):
        m.beam(a, b, depth, stone, sides=4)
    # ragged ends: scorched stub and a falling fragment
    if keep >= 2:
        end = pts[keep - 1]
        m.beam(end, (end[0] + 0.15, end[1] + 0.25, end[2] + 0.45), depth * 0.7, soot, sides=4)


def add_ruined_wall(m, x0, y0, x1, y1, z_base, h_profile, thick, mats, lod, seed=0,
                    windows=True):
    """Standing ruined wall with jagged crest, buttresses, window voids and soot."""
    stone, soot, trim, win, brick, timber = (mats["stone"], mats["soot"], mats["trim"],
                                             mats["win"], mats["brick"], mats["timber"])
    dx, dy = x1 - x0, y1 - y0
    L = max(1e-4, math.hypot(dx, dy))
    ux, uy = dx / L, dy / L
    nx, ny = -uy * (thick / 2.0), ux * (thick / 2.0)
    k = len(h_profile) - 1

    def band(mx, my, along, across, z0, height, mat):
        """Axis-aligned box covering an oriented wall band (horizontal/vertical walls exact)."""
        wx = abs(ux) * along + abs(uy) * across
        wy = abs(uy) * along + abs(ux) * across
        _box(m, mx - wx * 0.5, mx + wx * 0.5, my - wy * 0.5, my + wy * 0.5, z0, z0 + height, mat)

    for i in range(k):
        t0, t1 = i / k, (i + 1) / k
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        ha, hb = h_profile[i], h_profile[i + 1]
        lo = [(ax - nx, ay - ny, z_base), (bx - nx, by - ny, z_base),
              (bx + nx, by + ny, z_base), (ax + nx, ay + ny, z_base)]
        hi = [(ax - nx, ay - ny, ha), (bx - nx, by - ny, hb),
              (bx + nx, by + ny, hb), (ax + nx, ay + ny, ha)]
        m.prism(lo, hi, stone)
        # Scorched broken crest cap strip
        m.prism(hi, [(p[0], p[1], p[2] + 0.58) for p in hi], soot)

        if lod < 2:
            mx, my = (ax + bx) * 0.5, (ay + by) * 0.5
            seg = L / k
            hh = min(ha, hb)
            # projecting buttress with a jagged top
            if i == 0 or i == k - 1 or i % 2 == 1:
                band(mx, my, 1.0, 1.0, z_base, hh * 0.94, trim)
            # deep splayed window void, pale surround and a heavy soot band
            if windows and seg > 2.4:
                wz = hh * 0.43
                wh = min(4.6, hh * 0.40)
                band(mx, my, min(2.2, seg * 0.56), thick + 0.42, wz, wh, win)
                band(mx, my, min(2.6, seg * 0.66), thick + 0.52, wz - 0.30, 0.24, trim)
                band(mx, my, min(2.5, seg * 0.62), thick + 0.48, wz + wh, 0.28, trim)
                band(mx, my, min(4.2, seg * 0.92), thick + 0.32, wz + wh + 0.34, 1.95, soot)
            # exposed charred brick/timber core along the broken crest
            if lod == 0 and seg > 2.0:
                band(mx, my, 0.8, 0.55, hh - 0.15, 0.60, brick)
                m.beam((mx, my, hh - 0.2), (mx + 0.45, my + 0.25, hh + 0.95), 0.15, timber, sides=4)
                m.beam((mx, my, hh - 0.2), (mx - 0.35, my - 0.30, hh + 0.75), 0.13, timber, sides=4)

    # Fallen ashlar/rubble along the wall base
    if lod < 2:
        n_r = max(1, int(L / 9.0))
        for r in range(n_r):
            t = (r + 0.5) / n_r
            add_rubble_heap(m, x0 + dx * t + nx * 1.4, y0 + dy * t + ny * 1.4,
                            2.2 + 0.8 * ((r + seed) % 3), 1.6 + 0.5 * ((r + seed) % 2),
                            1.1 + 0.35 * ((r * 3 + seed) % 3), mats, lod, seed=seed + r)


def add_flanking_turret(m, cx, cy, z0, h_shaft, h_spire, mats, lod, *, broken=False):
    """Neo-Romanesque octagonal/square flanking stair turret."""
    stone, dark_st, soot, trim = mats["stone"], mats["stone_dark"], mats["soot"], mats["trim"]
    slate, dark = mats["slate"], mats["win"]

    # Battered square base to z = 24
    _box(m, cx - 3.0, cx + 3.0, cy - 3.0, cy + 3.0, BASE, -BASE + 1.5, dark_st)
    _box(m, cx - 2.85, cx + 2.85, cy - 2.85, cy + 2.85, 1.5, 2.1, trim)
    _box(m, cx - 2.70, cx + 2.70, cy - 2.70, cy + 2.70, 2.1, 24.0, stone)
    # Corner lesenes and string courses
    if lod < 2:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                _box(m, cx + sx * 2.70 - 0.42, cx + sx * 2.70 + 0.42,
                     cy + sy * 2.70 - 0.42, cy + sy * 2.70 + 0.42, 2.1, 23.7, trim)
        for z in (8.0, 14.0, 20.0):
            _box(m, cx - 2.85, cx + 2.85, cy - 2.85, cy + 2.85, z, z + 0.18, trim)
        # tall stair-loop slits
        for sx in (-1.0, 1.0):
            _box(m, cx + sx * 2.86 - 0.12, cx + sx * 2.86 + 0.12, cy - 0.16, cy + 0.16, 5.0, 20.4, dark)
    # Octagonal upper turret shaft
    section(m, cx, cy, [(24.0, 2.85), (h_shaft, 2.70)], stone, (12, 8, 6)[lod])
    section(m, cx, cy, [(h_shaft - 0.62, 3.08), (h_shaft + 0.22, 3.08)], trim, (12, 8, 6)[lod])
    if lod < 2:
        for k in range(8):
            a = math.pi / 8.0 + k * math.tau / 8.0
            px, py = cx + 2.62 * math.cos(a), cy + 2.62 * math.sin(a)
            add_rot_prism_v(m, px, py, math.degrees(a) + 90.0, -0.18, 0.16,
                            [(-0.38, h_shaft - 4.3), (0.38, h_shaft - 4.3),
                             (0.38, h_shaft - 1.8), (-0.38, h_shaft - 1.8)], dark)
    if broken:
        # Shattered/truncated stone crown
        add_jagged_spire_stump(
            m, cx, cy, h_shaft, 2.58, 2.15,
            [h_spire - 2.2, h_spire - 0.4, h_spire - 1.5, h_spire - 3.0,
             h_spire - 3.8, h_spire - 1.8, h_spire - 0.7, h_spire - 2.6],
            soot, soot, lod,
        )
    else:
        section(m, cx, cy, [(h_shaft, 2.68), (h_spire - 2.2, 0.95), (h_spire, 0.16)],
                slate, (10, 8, 6)[lod])


def add_choir_window(m, mx, my, rot, w, z0, z1, mats, lod):
    """Round-headed window opening on a polygonal choir face with a soot band."""
    dark, trim, soot = mats["dark"], mats["trim"], mats["soot"]
    spring = z1 - w * 0.92
    n = 8 if lod == 0 else 5

    def opening(rw, rz0, rz1, sp):
        pts = [(-rw, rz0), (rw, rz0), (rw, sp)]
        for i in range(1, n):
            a = math.pi * i / n
            pts.append((rw * math.cos(a), sp + (rz1 - sp) * math.sin(a)))
        pts.append((-rw, sp))
        return pts

    add_rot_prism_v(m, mx, my, rot, -0.18, 0.14,
                    opening(w + 0.34, z0 - 0.10, z1 + 0.36, spring), trim)
    add_rot_prism_v(m, mx, my, rot, -0.27, -0.17,
                    opening(w, z0, z1, spring), dark)
    add_rot_prism_v(m, mx, my, rot, -0.20, 0.14,
                    [(-w - 0.55, z1 + 0.34), (w + 0.55, z1 + 0.34),
                     (w + 0.55, z1 + 2.05), (-w - 0.55, z1 + 2.05)], soot)


def build(m, lod):
    mats = {
        "stone": material("TuffStone", (0.265, 0.230, 0.185), 0.92),
        "stone_dark": material("TuffWeathered", (0.180, 0.155, 0.125), 0.94),
        "soot": material("FireScorchedStone", (0.038, 0.035, 0.033), 0.97),
        "trim": material("DressedTuffTrim", (0.330, 0.290, 0.230), 0.89),
        "plinth": material("TuffPlinth", (0.165, 0.148, 0.125), 0.95),
        "rubble": material("BurntRubble", (0.125, 0.110, 0.090), 0.97),
        "brick": material("CharredGableBrick", (0.205, 0.090, 0.060), 0.94),
        "timber": material("CharredRoofTimber", (0.055, 0.048, 0.042), 0.90),
        "slate": material("DamagedSlate", (0.100, 0.108, 0.125), 0.84),
        "dark": material("EmptyOpening", (0.030, 0.032, 0.038), 0.86, double_sided=True),
    }
    stone, dark_st, soot, trim = mats["stone"], mats["stone_dark"], mats["soot"], mats["trim"]
    plinth, rubble, brick, timber = mats["plinth"], mats["rubble"], mats["brick"], mats["timber"]
    dark = mats["dark"]
    mats["win"] = dark

    # =========================================================================
    # 1. SURVIVING WEST TOWER & MEMORIAL HALL (way/15218373: x in [-9.2,+9.2], y in [-18.9,+18.9])
    # =========================================================================
    # Deep tuff footing, battered plinth and wall block
    m.block(0.0, 0.0, BASE, 18.5, 27.8, -BASE + 1.4, plinth)
    m.block(0.0, 0.0, 1.4, 18.3, 27.2, 0.9, trim)
    m.block(0.0, 0.0, 2.3, 18.0, 26.8, 19.7, stone)
    # Corner lesenes and string courses
    if lod < 2:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                _box(m, sx * 9.0 - 0.45, sx * 9.0 + 0.45,
                     sy * 13.4 - 0.45, sy * 13.4 + 0.45, 2.3, 21.7, trim)
        for z in (7.6, 13.0, 18.2):
            _box(m, -9.05, 9.05, -13.45, 13.45, z, z + 0.18, trim)
    # Cornice mouldings
    _box(m, -9.25, 9.25, -13.7, 13.7, 21.7, 22.0, trim)
    _box(m, -9.40, 9.40, -13.85, 13.85, 21.95, 22.35, trim)

    # West entrance front (-X = -9.0): triple splayed Romanesque portals
    portals = ((0.0, 2.55, 6.4), (-3.9, 1.75, 5.4), (3.9, 1.75, 5.4))
    for py, hw, zt in portals:
        add_round_void_x(m, -9.02, -1.0, py, 0.35, zt, hw, dark, lod)
        add_arch_band_x(m, -9.02, -1.0, py, 0.35, zt, hw, 0.48, 0.30, trim, lod)
        if lod < 2:
            for sy in (-1.0, 1.0):
                section(m, -9.28, py + sy * (hw + 0.58),
                        [(0.55, 0.24), (zt - 1.4, 0.22), (zt - 1.1, 0.28)], trim, 8)
            # broken gablet over each portal
            add_prism_yz(m, -9.34, -9.02,
                         [(py - hw - 0.75, zt + 0.55), (py + hw + 0.75, zt + 0.55),
                          (py, zt + 2.35)], trim)
            _box(m, -9.42, -9.10, py - 0.18, py + 0.18, zt + 2.20, zt + 2.90, soot)
    # Steps and worn threshold
    _box(m, -10.20, -9.00, -4.9, 4.9, 0.0, 1.35, stone)
    _box(m, -10.55, -10.15, -5.2, 5.2, 0.0, 0.7, dark_st)

    # Giant colonnetted rose window (partially shattered) on the -X front
    rose_r, rose_z = 3.55, 13.6
    rn = 16 if lod == 0 else 10
    # dark glazing behind the tracery
    add_prism_yz(m, -9.15, -8.92, _disc_yz(0.0, rose_z, rose_r, rn), dark)
    # outer moulded ring, split into voussoir segments with a shattered gap
    ring_segs = 16 if lod == 0 else 10
    for k in range(ring_segs):
        if 2 <= k <= 4:
            continue  # bomb-shattered sector
        a0 = math.tau * k / ring_segs
        a1 = math.tau * (k + 1) / ring_segs
        r_out, r_in = 4.05, 3.48
        outline = [(r_out * math.cos(a0), rose_z + r_out * math.sin(a0)),
                   (r_out * math.cos(a1), rose_z + r_out * math.sin(a1)),
                   (r_in * math.cos(a1), rose_z + r_in * math.sin(a1)),
                   (r_in * math.cos(a0), rose_z + r_in * math.sin(a0))]
        add_prism_yz(m, -9.24, -9.10, outline, trim)
    # radial colonnettes, some broken short
    if lod < 2:
        n_sp = 12 if lod == 0 else 8
        for k in range(n_sp):
            a = math.tau * k / n_sp
            if k in (3, 4):
                rr = rose_r * 0.45
            elif k == 5:
                rr = rose_r * 0.72
            else:
                rr = rose_r * 0.98
            m.beam((-9.22, 0.0, rose_z),
                   (-9.22, rr * math.cos(a), rose_z + rr * math.sin(a)),
                   0.22, trim, depth=0.18, sides=4)
        # inner traceried ring
        for k in range(8 if lod == 0 else 5):
            if k == 2:
                continue
            a0 = math.tau * k / (8 if lod == 0 else 5)
            a1 = math.tau * (k + 1) / (8 if lod == 0 else 5)
            outline = [(2.05 * math.cos(a0), rose_z + 2.05 * math.sin(a0)),
                       (2.05 * math.cos(a1), rose_z + 2.05 * math.sin(a1)),
                       (1.70 * math.cos(a1), rose_z + 1.70 * math.sin(a1)),
                       (1.70 * math.cos(a0), rose_z + 1.70 * math.sin(a0))]
            add_prism_yz(m, -9.20, -9.10, outline, trim)
        # broken hub
        add_prism_yz(m, -9.22, -9.10, _disc_yz(0.0, rose_z, 0.45, 10), soot)
    # square stone frame
    for dy in (-4.25, 4.25):
        _box(m, -9.22, -9.08, dy - 0.30, dy + 0.30, rose_z - 4.2, rose_z + 4.2, trim)
    for dz in (-4.25, 4.25):
        _box(m, -9.22, -9.08, -4.2, 4.2, rose_z + dz - 0.30, rose_z + dz + 0.30, trim)

    # West front triangular gable with a broken, sooted crest
    add_prism_yz(m, -9.40, -6.80,
                 [(-8.75, 22.3), (8.75, 22.3), (0.0, 30.8)], stone)
    add_prism_yz(m, -8.80, -8.55,
                 [(-8.55, 22.4), (8.55, 22.4), (0.0, 30.3)], trim)
    add_prism_yz(m, -8.50, -8.35,
                 [(-8.55, 22.5), (8.55, 22.5), (0.0, 30.1)], soot)
    if lod < 2:
        # stepped coping and a small iron cross
        for dy in (-2.4, 2.4):
            _box(m, -9.30, -9.02, dy - 0.35, dy + 0.35, 26.4, 27.3, trim)
        m.beam((0.0, 0.0, 30.1), (0.0, 0.0, 31.9), 0.14, dark_st, sides=4)
        m.beam((-0.65, 0.0, 31.35), (0.65, 0.0, 31.35), 0.12, dark_st, sides=4)
        # corner stair-turret stubs
        for sy in (-1.0, 1.0):
            section(m, -7.9, sy * 12.5, [(22.0, 1.35), (32.4, 1.10)], stone, 8, math.pi / 8.0)
            section(m, -7.9, sy * 12.5, [(31.8, 1.30), (32.4, 1.18)], soot, 8, math.pi / 8.0)

    # North and South semicircular side apse chapels
    n_ap = (16, 10, 6)[lod]
    for sy in (-1, 1):
        ay = sy * 13.5
        section(m, 1.5, ay, [(BASE, 5.3), (1.4, 5.3)], plinth, n_ap)
        section(m, 1.5, ay, [(1.4, 5.15), (12.4, 5.15)], stone, n_ap)
        section(m, 1.5, ay, [(12.4, 5.45), (13.3, 5.45)], trim, n_ap)
        # burnt roof shell / dark interior on side apses
        section(m, 1.5, ay, [(13.3, 4.9), (15.6, 1.2)], soot, n_ap)
        if lod < 2:
            for k in (-1, 0, 1):
                ang = sy * math.pi / 2.0 + k * 0.62
                add_round_void_x(m, 1.5 + 5.20 * math.cos(ang), -0.9,
                                 ay + 5.20 * math.sin(ang), 4.8, 10.4, 0.9, dark, lod)

    # Two flanking western stair turrets (surveyed positions (-6.4, -9.9) and (-6.3, +11.0))
    add_flanking_turret(m, -6.4, -9.9, 0.0, 31.0, 36.0, mats, lod, broken=True)
    add_flanking_turret(m, -6.3, +11.0, 0.0, 30.0, 33.5, mats, lod, broken=True)

    # --- Main Central Tower Shaft & Iconic Broken Spire ("der hohle Zahn", 71 m apex!) ---
    tcx, tcy = 0.8, 0.0
    m.block(tcx, tcy, 22.0, 14.4, 14.4, 15.5, stone)
    # Corner pilasters and string course
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                _box(m, tcx + sx * 7.2 - 0.55, tcx + sx * 7.2 + 0.55,
                     tcy + sy * 7.2 - 0.55, tcy + sy * 7.2 + 0.55, 22.0, 37.3, trim)
        for z in (28.8, 33.4):
            _box(m, tcx - 7.25, tcx + 7.25, tcy - 7.25, tcy + 7.25, z, z + 0.22, trim)
    # Clock dials & Romanesque arcade windows on the four faces
    for sgn in (-1, 1):
        add_prism_yz(m, tcx + sgn * 7.21, tcx + sgn * 7.34,
                     _disc_yz(tcy, 29.4, 2.55, 16), soot)
        add_prism_yz(m, tcx + sgn * 7.32, tcx + sgn * 7.40,
                     _disc_yz(tcy, 29.4, 2.80, 16), trim)
        add_prism_yz(m, tcx + sgn * 7.33, tcx + sgn * 7.39,
                     _disc_yz(tcy, 29.4, 2.55, 16), dark)
        add_prism_xz(m, tcy + sgn * 7.21, tcy + sgn * 7.34,
                     _disc_xz(tcx, 29.4, 2.55, 16), soot)
        add_prism_xz(m, tcy + sgn * 7.32, tcy + sgn * 7.40,
                     _disc_xz(tcx, 29.4, 2.80, 16), trim)
        add_prism_xz(m, tcy + sgn * 7.33, tcy + sgn * 7.39,
                     _disc_xz(tcx, 29.4, 2.55, 16), dark)
        if lod < 2:
            for k in (-1.0, 1.0):
                add_round_void_x(m, tcx + sgn * 7.2, sgn, tcy + k * 3.4,
                                 33.8, 36.6, 0.95, dark, lod)
                add_round_void_y(m, tcy + sgn * 7.2, sgn, tcx + k * 3.4,
                                 33.8, 36.6, 0.95, dark, lod)
    m.block(tcx, tcy, 37.5, 15.2, 15.2, 1.1, trim)

    # Octagonal belfry gallery stage (z = 38.6 .. 55.5, r = 7.4 m -> matches OSM height 56 m)
    b_sides = (16, 12, 8)[lod]
    section(m, tcx, tcy, [(38.6, 7.6), (43.5, 7.3), (55.5, 7.2)], stone, b_sides)
    section(m, tcx, tcy, [(43.5, 7.72), (44.4, 7.72)], trim, b_sides)
    if lod < 2:
        for z in (47.8, 52.6):
            section(m, tcx, tcy, [(z, 7.30), (z + 0.20, 7.46), (z + 0.40, 7.30)], trim, b_sides)
    # Four damaged corner pinnacles on the square-to-octagon transition
    for px in (-1, 1):
        for py in (-1, 1):
            m.block(tcx + px * 6.05, tcy + py * 6.05, 38.6, 2.55, 2.55, 7.2, dark_st)
            m.block(tcx + px * 6.05, tcy + py * 6.05, 45.8, 2.35, 2.35, 1.8, dark_st)
            if lod < 2:
                # broken, sooted stone stubs rather than intact pinnacles
                for j, (du, dv, dz, sh) in enumerate(((0.45, 0.30, 0.0, 1.35),
                                                     (-0.40, 0.45, 0.0, 0.85),
                                                     (0.15, -0.50, 0.0, 1.05))):
                    _box(m, tcx + px * 6.05 + du - 0.38, tcx + px * 6.05 + du + 0.38,
                         tcy + py * 6.05 + dv - 0.38, tcy + py * 6.05 + dv + 0.38,
                         47.55 + dz, 47.55 + dz + sh, soot)
    # Deep round-headed belfry openings on every face, with pale archivolts
    for k in range(8):
        a = math.pi / 8.0 + k * math.tau / 8.0
        rot = math.degrees(a) + 90.0
        for z, rr in ((45.0, 6.70), (50.2, 6.68)):
            px, py = tcx + rr * math.cos(a), tcy + rr * math.sin(a)
            if lod < 2:
                add_round_face_opening(m, px, py, rot, 1.35, z, z + 3.3, mats, lod)
    # Upper gablets & scorched cornice ring at z = 55.5
    section(m, tcx, tcy, [(55.0, 7.55), (56.2, 7.45)], soot, b_sides)

    # Iconic JAGGED BROKEN OCTAGONAL STONE SPIRE STUMP (z = 56.0 .. 71.0 m!)
    jagged_heights = [
        57.0,  # +X (E lowest fracture, broken away)
        60.5,  # +X/+Y (NE)
        65.0,  # +Y (N)
        69.0,  # -X/+Y (NW)
        71.0,  # -X (W high tooth peak!)
        66.5,  # -X/-Y (SW)
        58.5,  # -Y (S, deep broken notch)
        56.8,  # +X/-Y (SE)
    ]
    add_jagged_spire_stump(m, tcx, tcy, 56.0, 6.80, 4.55, jagged_heights, dark_st, soot, lod)
    if lod < 2:
        # fractured vertical ribs on the outer stump faces
        for k, zh in enumerate(jagged_heights):
            a = math.pi / 8.0 + k * math.tau / 8.0
            r0 = 6.80 + (3.20 - 6.80) * 0.45
            m.beam((tcx + r0 * math.cos(a), tcy + r0 * math.sin(a), 60.0),
                   (tcx + (r0 + 0.18) * math.cos(a), tcy + (r0 + 0.18) * math.sin(a), zh - 0.4),
                   0.24, soot, sides=4)

    # =========================================================================
    # 2. BURNT-OUT 1944 ROOFLESS NAVE, TRANSEPTS, LOW AISLES & EAST CHOIR SHELL
    # =========================================================================
    # Buried masonry foundation + blackened rubble floor inside the gutted church
    m.block(26.0, 0.0, BASE, 35.0, 22.0, -BASE + 1.2, plinth)
    m.block(23.5, 0.0, BASE, 15.0, 38.0, -BASE + 1.2, plinth)
    m.block(40.5, 0.0, BASE, 9.0, 20.0, -BASE + 1.2, plinth)
    m.block(24.0, 0.0, 0.4, 28.0, 17.5, 1.6, rubble, top=(22.0, 11.0))
    # Charred floor patches and collapsed vault slabs
    if lod < 2:
        for k, (fx, fy, fw, fl) in enumerate(((16.0, -4.0, 7.0, 5.0), (25.0, 3.0, 8.0, 6.0),
                                              (34.0, -2.5, 6.0, 4.0), (19.0, 5.5, 4.0, 3.0))):
            _box(m, fx - fw * 0.5, fx + fw * 0.5, fy - fl * 0.5, fy + fl * 0.5,
                 1.6, 2.1 + 0.25 * (k % 2), soot)

    # North & South gutted nave side walls (x = 9.0 .. 16.8 and 30.2 .. 37.5, y = ±10.2)
    for sy in (-1, 1):
        add_ruined_wall(m, 9.0, sy * 10.2, 16.8, sy * 10.2, 0.0,
                        [18.5, 16.2, 17.4], 1.5, mats, lod, seed=1 if sy > 0 else 2)
        add_ruined_wall(m, 30.2, sy * 10.2, 37.5, sy * 10.2, 0.0,
                        [16.8, 15.0, 17.2], 1.5, mats, lod, seed=3 if sy > 0 else 4)
        # Low ruined aisle wall with its own window voids and buttresses
        add_ruined_wall(m, 11.0, sy * 14.2, 30.0, sy * 14.2, 0.0,
                        [6.8, 4.2, 7.4, 5.3, 6.9], 1.15, mats, lod,
                        seed=5 if sy > 0 else 6)
        # Gutted North & South transept arms projecting to y = ±18.5 (x in [16.5, 30.5])
        add_ruined_wall(m, 16.5, sy * 10.2, 16.5, sy * 18.5, 0.0,
                        [18.0, 17.2, 19.0], 1.5, mats, lod, seed=7 if sy > 0 else 8)
        add_ruined_wall(m, 30.5, sy * 10.2, 30.5, sy * 18.5, 0.0,
                        [17.5, 18.6, 19.2], 1.5, mats, lod, seed=9 if sy > 0 else 10)
        # Transept end gable walls (standing with shattered gable peaks!)
        add_ruined_wall(m, 16.5, sy * 18.5, 30.5, sy * 18.5, 0.0,
                        [18.6, 21.8, 18.2, 22.6, 18.4], 1.6, mats, lod,
                        seed=11 if sy > 0 else 12)
        # Empty transept rose window void and lower portal
        add_prism_xz(m, sy * 19.30, sy * 19.48,
                     _disc_xz(23.5, 14.6, 2.85, 16), dark)
        if lod < 2:
            n_sp = 12 if lod == 0 else 8
            for k in range(n_sp):
                a = math.tau * k / n_sp
                rr = 2.76 if k not in (3, 7) else 2.10
                m.beam((23.5, sy * 19.55, 14.6),
                       (23.5 + rr * math.cos(a), sy * 19.55, 14.6 + rr * math.sin(a)),
                       0.14, trim, depth=0.17, sides=4)
            add_prism_xz(m, sy * 19.54, sy * 19.64, _disc_xz(23.5, 14.6, 0.40, 10), trim)
        for k in range(10 if lod == 0 else 6):
            a0 = math.tau * k / (10 if lod == 0 else 6)
            a1 = math.tau * (k + 1) / (10 if lod == 0 else 6)
            if k in (1, 2):
                continue
            outline = [(23.5 + 3.25 * math.cos(a0), 14.6 + 3.25 * math.sin(a0)),
                       (23.5 + 3.25 * math.cos(a1), 14.6 + 3.25 * math.sin(a1)),
                       (23.5 + 2.78 * math.cos(a1), 14.6 + 2.78 * math.sin(a1)),
                       (23.5 + 2.78 * math.cos(a0), 14.6 + 2.78 * math.sin(a0))]
            add_prism_xz(m, sy * 19.48, sy * 19.56, outline, trim)
        add_round_void_y(m, sy * 19.35, sy, 23.5, 1.0, 6.6, 2.1, dark, lod)
        add_round_void_y(m, sy * 19.35, sy, 19.6, 1.0, 5.6, 1.15, dark, lod)
        add_round_void_y(m, sy * 19.35, sy, 27.4, 1.0, 5.6, 1.15, dark, lod)
        # Fractured stone ribs and fallen vault fragments along the transept
        if lod < 2:
            add_broken_rib(m, 20.0, sy * 10.0, sy * 2.0, 17.0, 4.8, 0.52, mats, lod, 0.62)
            add_broken_rib(m, 27.0, sy * 10.0, sy * 3.0, 16.0, 4.2, 0.46, mats, lod, 0.50)

    # Nave clerestory rib fragments spanning the open shell
    if lod < 2:
        add_broken_rib(m, 12.5, -10.0, 2.0, 18.0, 5.2, 0.50, mats, lod, 0.55)
        add_broken_rib(m, 22.0, 10.0, -3.0, 18.4, 5.0, 0.50, mats, lod, 0.48)
        add_broken_rib(m, 33.0, -10.0, 1.5, 16.6, 4.4, 0.46, mats, lod, 0.52)

    # Polygonal East Choir Apse (x = 37.5 .. 45.0, y = -9.8 .. +9.8) — hollow burnt shell
    choir_pts = [
        (37.5, -10.2), (42.8, -7.2), (45.2, -2.5),
        (45.2, +2.5), (42.8, +7.2), (37.5, +10.2),
    ]
    choir_h = [17.2, 16.0, 14.5, 15.8, 17.4, 16.6]
    for i in range(len(choir_pts) - 1):
        ax, ay = choir_pts[i]
        bx, by = choir_pts[i + 1]
        add_ruined_wall(m, ax, ay, bx, by, 0.0, [choir_h[i], choir_h[i + 1]], 1.4,
                        mats, lod, seed=13 + i, windows=False)
        # Tall empty arched choir windows on the outer face of each polygonal bay
        mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
        rot = math.degrees(math.atan2(by - ay, bx - ax))
        add_choir_window(m, mx, my, rot, 1.35, 4.8, 12.2, mats, lod)
        add_choir_window(m, mx, my, rot, 0.72, 1.2, 3.6, mats, lod)
    # Two smaller burnt-out eastern choir towers flanking the apse
    add_flanking_turret(m, 36.2, -11.5, 0.0, 27.0, 31.0, mats, lod, broken=True)
    add_flanking_turret(m, 36.2, +11.5, 0.0, 28.0, 33.0, mats, lod, broken=True)
    # Fallen ashlar/rubble heaps along the south and west bases
    if lod < 2:
        add_rubble_heap(m, 13.0, -15.2, 3.2, 2.4, 1.6, mats, lod, seed=17)
        add_rubble_heap(m, 24.0, -19.1, 4.0, 2.2, 1.9, mats, lod, seed=18)
        add_rubble_heap(m, 35.0, -13.0, 3.0, 2.6, 1.4, mats, lod, seed=19)
        add_rubble_heap(m, 42.5, 1.0, 2.6, 4.0, 2.1, mats, lod, seed=20)
        add_rubble_heap(m, -7.0, -16.0, 3.0, 2.0, 1.5, mats, lod, seed=21)


def add_round_face_opening(m, px, py, rot, hw, z0, z1, mats, lod):
    """Round-headed opening on a rotated octagonal face, with an archivolt."""
    dark, trim = mats["dark"], mats["trim"]
    spring = z1 - hw * 0.92
    n = 8 if lod == 0 else 5
    outline = [(-hw, z0), (hw, z0), (hw, spring)]
    for i in range(1, n):
        a = math.pi * i / n
        outline.append((hw * math.cos(a), spring + (z1 - spring) * math.sin(a)))
    outline.append((-hw, spring))
    # pale outer order, then the dark recess set proud of it
    outer = [(-hw - 0.34, z0 - 0.1), (hw + 0.34, z0 - 0.1), (hw + 0.34, spring)]
    for i in range(1, n):
        a = math.pi * i / n
        outer.append(((hw + 0.34) * math.cos(a), spring + (z1 - spring + 0.34) * math.sin(a)))
    outer.append((-hw - 0.34, spring))
    add_rot_prism_v(m, px, py, rot, -0.18, 0.18, outer, trim)
    add_rot_prism_v(m, px, py, rot, -0.24, -0.16, outline, dark)
    # flanking colonnettes
    for su in (-1.0, 1.0):
        add_rot_prism_v(m, px, py, rot, -0.22, 0.12,
                        [(su * (hw + 0.62) - 0.16, z0), (su * (hw + 0.62) + 0.16, z0),
                         (su * (hw + 0.62) + 0.16, spring - 0.2),
                         (su * (hw + 0.62) - 0.16, spring - 0.2)], trim)


if __name__ == "__main__":
    export("kaiser-wilhelm-gedaechtniskirche", SIZE, build)
