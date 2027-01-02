"""Shared industrial-plant & oil-refinery primitives (Spec 0212 / Round 3.5).

Original Blender geometry (colour-only PBR, zero textures, ADR-0015 protected)
for the 15 authored European & Romanian WW2 oil refineries and synthetic-fuel
complexes.  All measurements in metres, Z up, local terrain elevation supplied
by a baked bilinear Copernicus GLO-90 relative height grid `tz(x, y)`.

Round-3.5 aerial-photoreal overhaul (verified against in-engine captures):
- Eliminates the giant flat monochrome baseplate: real textured game terrain
  shows naturally between industrial sub-zones while each functional zone
  (tank farm, distillation battery, cracking unit, hydrogenation stall,
  cooling tower bank, rail marshalling yard, coal pile) carries its own
  tight terrain-hugging pad (`YARD_Z = 1.35 m`) with sloped embankment skirts
  descending to `-4.5 m`, preventing floating lips on hills.
- Internal concrete avenues (`road_strip`) and dark crushed-stone rail ballast
  beds (`rail_siding`) drape cleanly over local terrain (`step = 20 m`) with
  sloped side shoulders and horizontal cylindrical rail tank-car consists.
- Storage tanks are 20-sided (LOD0) riveted steel drums on visible concrete
  ring plinths (`z + 1.95`), topped by shallow conical roofs, rim walkways,
  central vents, and exterior stairs inside raised pale-ochre earth dykes
  (`2.85 m` clear of the dark oil-soaked tank yard) with partition cross-bunds.
- Includes hyperbolic reinforced-concrete cooling towers, timber forced-draft
  cooling banks, concrete blast-walled hydrogenation stalls
  (`Splitterschutzwände`), spiral-guided lattice gasometers, coal stockpiles,
  monitor/sawtooth boiler & compressor halls, tapered banded red-brick
  smokestacks, elevated multi-tier steel pipe bridges, and spray-cooling ponds.
"""
from __future__ import annotations

import math

from landmark_mesh import material
from masonry import section

YARD_Z = 1.85
RAIL_Z = 1.92
ROAD_Z = 1.95
SKIRT_DEPTH = 5.6


class Terrain:
    """Bilinear relative ground height over the model frame (metres)."""

    def __init__(self, xs, ys, dz):
        self.xs = xs
        self.ys = ys
        self.dz = dz

    def _index(self, values, v):
        if v <= values[0]:
            return 0, 0.0
        if v >= values[-1]:
            return len(values) - 2, 1.0
        i = 0
        while i < len(values) - 2 and values[i + 1] < v:
            i += 1
        return i, (v - values[i]) / (values[i + 1] - values[i])

    def __call__(self, x, y):
        i, fx = self._index(self.xs, x)
        j, fy = self._index(self.ys, y)
        a = self.dz[j][i] * (1.0 - fx) + self.dz[j][i + 1] * fx
        b = self.dz[j + 1][i] * (1.0 - fx) + self.dz[j + 1][i + 1] * fx
        return a * (1.0 - fy) + b * fy


def palette() -> dict:
    """Calibrated linear PBR material palette for WW2 European refineries."""
    return {
        "brick": material("ref_brick", (0.175, 0.068, 0.036), 0.92),
        "brick_dark": material("ref_brick_dark", (0.105, 0.044, 0.026), 0.95),
        "brick_band": material("ref_brick_band", (0.245, 0.165, 0.105), 0.90),
        "concrete": material("ref_concrete", (0.185, 0.178, 0.164), 0.93),
        "concrete_dark": material("ref_concrete_dark", (0.115, 0.112, 0.105), 0.95),
        "cooling_conc": material("ref_cooling_conc", (0.225, 0.215, 0.198), 0.92),
        "steel": material("ref_steel", (0.115, 0.120, 0.126), 0.60, 0.35),
        "steel_bright": material("ref_steel_bright", (0.175, 0.180, 0.185), 0.52, 0.45),
        "steel_dark": material("ref_steel_dark", (0.046, 0.049, 0.052), 0.72, 0.28),
        "tank_oil": material("ref_tank_oil", (0.058, 0.060, 0.059), 0.72, 0.18),
        "tank_grey": material("ref_tank_grey", (0.112, 0.116, 0.120), 0.66, 0.22),
        "tank_buff": material("ref_tank_buff", (0.148, 0.134, 0.102), 0.76, 0.12),
        "tank_rust": material("ref_tank_rust", (0.098, 0.062, 0.044), 0.80, 0.18),
        "dyke_earth": material("ref_dyke_earth", (0.155, 0.138, 0.104), 0.98),
        "dyke_crest": material("ref_dyke_crest", (0.188, 0.168, 0.128), 0.98),
        "pad_gravel": material("ref_pad_gravel", (0.092, 0.085, 0.070), 0.98),
        "skirt_earth": material("ref_skirt_earth", (0.082, 0.078, 0.060), 1.0),
        "soot": material("ref_soot_yard", (0.038, 0.036, 0.034), 0.99),
        "coal": material("ref_coal_pile", (0.024, 0.024, 0.025), 0.97),
        "ballast": material("ref_ballast", (0.054, 0.052, 0.048), 0.98),
        "road": material("ref_road", (0.148, 0.140, 0.124), 0.96),
        "tar": material("ref_tar_roof", (0.052, 0.054, 0.058), 0.90),
        "glass": material("ref_skylight", (0.105, 0.132, 0.152), 0.44, 0.25),
        "burnt": material("ref_burnt", (0.022, 0.020, 0.018), 0.99),
        "rubble": material("ref_rubble", (0.145, 0.132, 0.115), 0.96),
        "water": material("ref_water", (0.024, 0.046, 0.056), 0.35, 0.0),
        "timber": material("ref_timber", (0.088, 0.068, 0.050), 0.94),
        "ground_slab": material("ref_ground_slab", (0.12, 0.115, 0.095), 1.0),
    }


def cylinder(m, x, y, z, r, h, mat, sides, *, r_top=None):
    n = sides
    lo = [(x + r * math.cos(math.tau * i / n),
           y + r * math.sin(math.tau * i / n), z) for i in range(n)]
    rt = r if r_top is None else r_top
    hi = [(x + rt * math.cos(math.tau * i / n),
           y + rt * math.sin(math.tau * i / n), z + h) for i in range(n)]
    m.prism(lo, hi, mat)


def disc(m, x, y, z, r, mat, sides=16, *, thick=0.18):
    cylinder(m, x, y, z, r, thick, mat, sides)


def _perimeter_skirt(m, ring, tz, mat, *, top=YARD_Z, drop=SKIRT_DEPTH, flare=3.2):
    """Closed outward-sloping earth embankment skirt along a CCW ring."""
    n = len(ring)
    if n < 3:
        return
    area = sum(ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1]
               for i in range(n))
    pts = list(ring) if area >= 0 else list(reversed(ring))
    top_v = []
    bot_v = []
    for i in range(n):
        ax, ay = pts[(i - 1) % n]
        bx, by = pts[i]
        cx, cy = pts[(i + 1) % n]
        e1x, e1y = bx - ax, by - ay
        e2x, e2y = cx - bx, cy - by
        l1 = math.hypot(e1x, e1y) or 1.0
        l2 = math.hypot(e2x, e2y) or 1.0
        nx = (e1y / l1 + e2y / l2)
        ny = (-e1x / l1 - e2x / l2)
        nl = math.hypot(nx, ny) or 1.0
        ox, oy = bx + nx / nl * flare, by + ny / nl * flare
        z = tz(bx, by)
        top_v.append((bx, by, z + top))
        bot_v.append((ox, oy, tz(ox, oy) - drop))
    faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    m.add(top_v + bot_v, faces, mat)


def terrain_sheet(m, x0, y0, x1, y1, tz, mat, *, step=28.0, lod=0,
                  top=YARD_Z, skirt_mat=None, skirt_drop=SKIRT_DEPTH):
    """Terrain-following rectangular ground pad with optional sloped skirt."""
    st = step * (1.0, 2.0, 3.6)[lod]
    nx = max(1, int(math.ceil((x1 - x0) / st)))
    ny = max(1, int(math.ceil((y1 - y0) / st)))
    verts = []
    for j in range(ny + 1):
        y = y0 + (y1 - y0) * j / ny
        for i in range(nx + 1):
            x = x0 + (x1 - x0) * i / nx
            verts.append((x, y, tz(x, y) + top))
    faces = []
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    m.add(verts, faces, mat)

    if skirt_mat is not None and lod < 2:
        ring = []
        for i in range(nx):
            ring.append((x0 + (x1 - x0) * i / nx, y0))
        for j in range(ny):
            ring.append((x1, y0 + (y1 - y0) * j / ny))
        for i in range(nx, 0, -1):
            ring.append((x0 + (x1 - x0) * i / nx, y1))
        for j in range(ny, 0, -1):
            ring.append((x0, y0 + (y1 - y0) * j / ny))
        _perimeter_skirt(m, ring, tz, skirt_mat, top=top, drop=skirt_drop, flare=3.0)


def road_strip(m, a, b, width, tz, mat, *, seg=24.0, lod=0, z_lift=ROAD_Z,
               shoulder_mat=None):
    """Terrain-hugging compacted road or ballast ribbon with sloped shoulders."""
    ax, ay = a
    bx, by = b
    length = math.hypot(bx - ax, by - ay)
    if length < 1.0:
        return
    st = seg * (1.0, 2.0, 4.0)[lod]
    n = max(1, int(math.ceil(length / st)))
    ux, uy = -(by - ay) / length * (width * 0.5), (bx - ax) / length * (width * 0.5)
    verts = []
    for i in range(n + 1):
        t = i / n
        cx, cy = ax + (bx - ax) * t, ay + (by - ay) * t
        lx, ly = cx - ux, cy - uy
        rx, ry = cx + ux, cy + uy
        verts.append((lx, ly, tz(lx, ly) + z_lift))
        verts.append((rx, ry, tz(rx, ry) + z_lift))
    faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(n)]
    m.add(verts, faces, mat)
    if shoulder_mat is not None and lod < 2:
        # Sloped verge shoulders descending below terrain on both sides
        sux, suy = ux * 1.45, uy * 1.45
        sv = []
        for i in range(n + 1):
            t = i / n
            cx, cy = ax + (bx - ax) * t, ay + (by - ay) * t
            lx, ly = cx - ux, cy - uy
            rx, ry = cx + ux, cy + uy
            olx, oly = cx - sux, cy - suy
            orx, ory = cx + sux, cy + suy
            sv.extend([
                (olx, oly, tz(olx, oly) - 1.8), (lx, ly, tz(lx, ly) + z_lift),
                (rx, ry, tz(rx, ry) + z_lift), (orx, ory, tz(orx, ory) - 1.8),
            ])
        sfaces = []
        for i in range(n):
            k = 4 * i
            sfaces.append((k, k + 1, k + 5, k + 4))
            sfaces.append((k + 2, k + 3, k + 7, k + 6))
        m.add(sv, sfaces, shoulder_mat)


def rail_siding(m, x0, x1, y, tz, pal, lod, *, cars=6, car_x0=None,
                gantry=True, step_car=14.2):
    """Dark crushed-stone rail ballast embankment, rails, loading gantry & tank cars."""
    road_strip(m, (x0, y), (x1, y), 7.2, tz, pal["ballast"], seg=24.0, lod=lod,
               z_lift=RAIL_Z, shoulder_mat=pal["skirt_earth"])
    if lod == 0:
        for dy in (-0.85, 0.85):
            road_strip(m, (x0, y + dy), (x1, y + dy), 0.24, tz, pal["steel_dark"],
                       seg=40.0, lod=0, z_lift=RAIL_Z + 0.14)
    if gantry:
        gy = y + 3.8
        pipe_rack(m, x0 + 8.0, gy, x1 - 8.0, gy, 4.8, pal["steel"],
                  pal["steel_dark"], lod, tz, pipes=2 if lod < 2 else 1)
    if lod < 2 and cars > 0:
        start_x = (x0 + 16.0) if car_x0 is None else car_x0
        n_sides = 10 if lod == 0 else 7
        for k in range(cars):
            cx = start_x + k * step_car
            if cx + 5.5 > x1 - 4.0:
                break
            zc = tz(cx, y) + RAIL_Z
            m.block(cx, y, zc + 0.35, 10.6, 2.5, 0.55, pal["steel_dark"])
            tmat = pal["tank_oil"] if k % 3 != 2 else pal["tank_grey"]
            m.beam((cx - 4.8, y, zc + 2.15), (cx + 4.8, y, zc + 2.15),
                   2.65, tmat, depth=2.65, sides=n_sides)
            if lod == 0:
                cylinder(m, cx, y, zc + 3.35, 0.72, 0.65, tmat, 8)


def coal_stockpile(m, x, y, w, l, h, tz, pal, lod):
    """Dark trapezoidal coal / coke bunker mound for synthetic-fuel powerhouses."""
    z0 = tz(x, y)
    yard(m, x, y, w + 12.0, l + 12.0, tz, pal["soot"], lod=lod,
         skirt_mat=pal["skirt_earth"])
    m.block(x, y, z0 - 1.5, w, l, YARD_Z + 1.5 + h, pal["coal"],
            top=(w * 0.52, l * 0.58))
    if lod == 0:
        # Low concrete bunker retaining wall around coal yard edge
        m.block(x, y - l * 0.52, z0 - 1.0, w + 2.0, 1.2, YARD_Z + 2.8, pal["concrete_dark"])
        m.block(x, y + l * 0.52, z0 - 1.0, w + 2.0, 1.2, YARD_Z + 2.8, pal["concrete_dark"])


def dyke(m, x0, y0, x1, y1, tz, earth, crest_mat, *, h_above=2.85, w_base=7.8,
         seg=36.0, lod=0, cross_x=(), cross_y=()):
    """Closed pale-earth containment bund rising cleanly above the dark tank yard."""
    step = seg * (1.0, 1.8, 3.0)[lod]
    z_top = YARD_Z + h_above

    def run(ax, ay, bx, by, horizontal, wb, ht):
        length = math.hypot(bx - ax, by - ay)
        if length < 1.0:
            return
        n = max(1, int(math.ceil(length / step)))
        wt = max(1.8, wb * 0.36)
        for k in range(n):
            t0, t1 = k / n, (k + 1) / n
            cx = ax + (bx - ax) * (t0 + t1) * 0.5
            cy = ay + (by - ay) * (t0 + t1) * 0.5
            z = tz(cx, cy)
            seglen = length / n + 0.35
            z_bot = z - 2.6
            total_h = ht - (-2.6)
            if horizontal:
                m.block(cx, cy, z_bot, seglen, wb, total_h,
                        earth, top=(seglen, wt))
                if lod < 2:
                    m.block(cx, cy, z + ht, seglen, wt * 0.92, 0.16, crest_mat)
            else:
                m.block(cx, cy, z_bot, wb, seglen, total_h,
                        earth, top=(wt, seglen))
                if lod < 2:
                    m.block(cx, cy, z + ht, wt * 0.92, seglen, 0.16, crest_mat)

    run(x0, y0, x1, y0, True, w_base, z_top)
    run(x0, y1, x1, y1, True, w_base, z_top)
    run(x0, y0, x0, y1, False, w_base, z_top)
    run(x1, y0, x1, y1, False, w_base, z_top)

    if lod < 2:
        z_part = YARD_Z + h_above * 0.68
        for cx in cross_x:
            run(cx, y0 + 2.0, cx, y1 - 2.0, False, w_base * 0.66, z_part)
        for cy in cross_y:
            run(x0 + 2.0, cy, x1 - 2.0, cy, True, w_base * 0.66, z_part)


def tank(m, x, y, z_ground, r, h, steel, dark, concrete, lod, *,
         burnt=False, roof_mat=None, blast_collar_mat=None):
    """Riveted cylindrical storage tank with visible plinth, conical roof & optional blast collar."""
    n = (20, 12, 8)[lod]
    z_plinth_top = z_ground + YARD_Z + 0.58
    if lod < 2:
        cylinder(m, x, y, z_ground - 2.4, r + 0.7, YARD_Z + 2.98, concrete, n)

    # Tight circular concrete or red-brick blast-retaining wall (Ploiești Brazi / Câmpina signature!)
    if blast_collar_mat is not None and lod < 2:
        cn = 16 if lod == 0 else 10
        r_in = r + 2.1
        r_out = r + 3.2
        z_top = z_plinth_top + min(6.2, h * 0.52)
        z_bot = z_ground - 2.0
        for i in range(cn):
            a0 = math.tau * i / cn
            a1 = math.tau * ((i + 1) % cn) / cn
            p0 = (x + r_in * math.cos(a0), y + r_in * math.sin(a0))
            p1 = (x + r_in * math.cos(a1), y + r_in * math.sin(a1))
            q1 = (x + r_out * math.cos(a1), y + r_out * math.sin(a1))
            q0 = (x + r_out * math.cos(a0), y + r_out * math.sin(a0))
            m.prism([(p0[0], p0[1], z_bot), (p1[0], p1[1], z_bot),
                     (q1[0], q1[1], z_bot), (q0[0], q0[1], z_bot)],
                    [(p0[0], p0[1], z_top), (p1[0], p1[1], z_top),
                     (q1[0], q1[1], z_top), (q0[0], q0[1], z_top)],
                    blast_collar_mat)

    if burnt:
        shell = h * 0.48
        cylinder(m, x, y, z_plinth_top, r, shell, dark, n)
        disc(m, x, y, z_plinth_top + 0.35, r * 0.94, dark, n, thick=0.25)
        if lod == 0:
            for k in range(5):
                a = math.tau * k / 5.0 + 0.35
                px, py = x + r * 0.86 * math.cos(a), y + r * 0.86 * math.sin(a)
                qx, qy = x + r * 0.18 * math.cos(a + 0.25), y + r * 0.18 * math.sin(a + 0.25)
                m.beam((px, py, z_plinth_top + shell),
                       (qx, qy, z_plinth_top + shell * 0.32),
                       max(0.85, r * 0.08), dark, depth=0.32, sides=4)
        return

    cylinder(m, x, y, z_plinth_top, r, h, steel, n)
    z_eave = z_plinth_top + h
    cone_h = max(1.1, min(3.2, r * 0.145))
    rmat = steel if roof_mat is None else roof_mat

    section(m, x, y, [
        (z_eave, r * 1.015),
        (z_eave + cone_h * 0.62, r * 0.42),
        (z_eave + cone_h, max(0.35, r * 0.07)),
    ], rmat, n)

    if lod == 0:
        cylinder(m, x, y, z_eave - 0.1, r * 1.03, 0.38, dark, n)
        cylinder(m, x, y, z_eave + cone_h - 0.05, max(0.6, r * 0.10), 0.75, dark, 8)
        cylinder(m, x, y, z_plinth_top + h * 0.54, r * 1.022, 0.28, dark, n)
        ang0 = 0.45
        ang1 = ang0 + 0.85
        m.beam((x + (r + 0.55) * math.cos(ang0), y + (r + 0.55) * math.sin(ang0), z_plinth_top),
               (x + (r + 0.55) * math.cos(ang1), y + (r + 0.55) * math.sin(ang1), z_eave),
               0.55, dark, depth=0.35, sides=4)


def tank_farm(m, x0, y0, nx, ny, dx, dy, r, h, pal, lod, tz, *,
              burnt=(), tone_offset=0, partitions=True, margin=10.5,
              blast_collar=None, camo=False):
    """Closed earth-bunded farm of conical-roofed storage tanks over dark oil yard."""
    xa = x0 - r - margin
    xb = x0 + (nx - 1) * dx + r + margin
    ya = y0 - r - margin
    yb = y0 + (ny - 1) * dy + r + margin
    terrain_sheet(m, xa + 1.5, ya + 1.5, xb - 1.5, yb - 1.5, tz, pal["soot"],
                  step=28.0, lod=lod, top=YARD_Z)
    cx_list = []
    cy_list = []
    if partitions and nx >= 4:
        mid = nx // 2
        cx_list.append(x0 + (mid - 0.5) * dx)
    if partitions and ny >= 3:
        mid = ny // 2
        cy_list.append(y0 + (mid - 0.5) * dy)
    dyke(m, xa, ya, xb, yb, tz, pal["dyke_earth"], pal["dyke_crest"],
         lod=lod, cross_x=cx_list, cross_y=cy_list)

    tones = ((pal["tank_buff"], pal["tank_oil"], pal["tank_buff"], pal["tank_rust"])
             if camo else
             (pal["tank_oil"], pal["tank_grey"], pal["tank_oil"],
              pal["tank_buff"], pal["tank_oil"], pal["tank_rust"]))
    collar_mat = (pal["concrete"] if blast_collar == "concrete"
                  else pal["brick"] if blast_collar == "brick" else None)
    for i in range(nx):
        for j in range(ny):
            is_burnt = (i, j) in burnt
            idx = (i * 3 + j * 5 + tone_offset) % len(tones)
            body = tones[idx]
            tx, ty = x0 + i * dx, y0 + j * dy
            tank(m, tx, ty, tz(tx, ty), r, h, body,
                 pal["burnt"] if is_burnt else pal["steel_dark"],
                 pal["concrete"], lod, burnt=is_burnt,
                 roof_mat=pal["tank_grey"] if body == pal["tank_oil"] else body,
                 blast_collar_mat=collar_mat)


def yard(m, x, y, w, l, tz, mat, *, cell=30.0, lod=0, top=YARD_Z,
         skirt_mat=None):
    """Terrain-following localized industrial workyard pad."""
    terrain_sheet(m, x - w * 0.5, y - l * 0.5, x + w * 0.5, y + l * 0.5, tz,
                  mat, step=cell, lod=lod, top=top, skirt_mat=skirt_mat)


def cooling_pond(m, x, y, w, l, tz, pal, lod):
    """Elevated concrete spray-cooling basin with visible water and nozzle manifolds."""
    z = max(tz(x - w * 0.5, y - l * 0.5), tz(x + w * 0.5, y - l * 0.5),
            tz(x - w * 0.5, y + l * 0.5), tz(x + w * 0.5, y + l * 0.5), tz(x, y))
    z_floor = z + YARD_Z + 0.15
    z_water = z + YARD_Z + 0.72
    kw = 1.9
    m.block(x, y, z - 3.0, w, l, (z_floor - (z - 3.0)), pal["concrete_dark"])
    m.block(x, y, z_floor, w - kw * 1.6, l - kw * 1.6, z_water - z_floor, pal["water"])
    kh = 1.35
    m.block(x, y - l * 0.5 + kw * 0.5, z_floor, w, kw, kh, pal["concrete"])
    m.block(x, y + l * 0.5 - kw * 0.5, z_floor, w, kw, kh, pal["concrete"])
    m.block(x - w * 0.5 + kw * 0.5, y, z_floor, kw, l, kh, pal["concrete"])
    m.block(x + w * 0.5 - kw * 0.5, y, z_floor, kw, l, kh, pal["concrete"])
    if lod == 0:
        n_rows = max(2, int(l // 16))
        for r in range(n_rows):
            ry = y - l * 0.34 + (l * 0.68) * (r / max(1, n_rows - 1))
            m.beam((x - w * 0.42, ry, z_water + 0.65),
                   (x + w * 0.42, ry, z_water + 0.65), 0.32, pal["steel"], sides=6)


def cooling_tower(m, x, y, tz, r_base, h, pal, lod):
    """Hyperbolic reinforced-concrete cooling tower (signature of synthetic fuel plants)."""
    z0 = tz(x, y) + YARD_Z
    n = (22, 14, 9)[lod]
    cylinder(m, x, y, tz(x, y) - 3.5, r_base * 1.08, YARD_Z + 4.1, pal["concrete_dark"], n)
    z_shell0 = z0 + 3.8
    if lod == 0:
        ns = 16
        for i in range(ns):
            a0 = math.tau * i / ns
            a1 = math.tau * (i + 0.5) / ns
            m.beam((x + r_base * 1.02 * math.cos(a0), y + r_base * 1.02 * math.sin(a0), z0 + 0.4),
                   (x + r_base * 0.98 * math.cos(a1), y + r_base * 0.98 * math.sin(a1), z_shell0 + 0.3),
                   0.55, pal["concrete"], sides=4)
            m.beam((x + r_base * 1.02 * math.cos(a1), y + r_base * 1.02 * math.sin(a1), z0 + 0.4),
                   (x + r_base * 0.98 * math.cos(a0), y + r_base * 0.98 * math.sin(a0), z_shell0 + 0.3),
                   0.55, pal["concrete"], sides=4)
    else:
        cylinder(m, x, y, z0 + 0.4, r_base * 0.94, 3.6, pal["steel_dark"], n)

    samples = 7 if lod == 0 else (5 if lod == 1 else 3)
    levels = []
    for k in range(samples + 1):
        t = k / samples
        u = (t - 0.74) / 0.74
        rr = r_base * (0.61 + 0.39 * math.sqrt(0.08 + u * u) / math.sqrt(1.08))
        levels.append((z_shell0 + (h - 3.8) * t, rr))
    section(m, x, y, levels, pal["cooling_conc"], n)
    r_top = levels[-1][1]
    disc(m, x, y, z0 + h + 0.05, r_top * 0.88, pal["burnt"], n, thick=0.22)
    if lod == 0:
        cylinder(m, x, y, z0 + h - 0.35, r_top * 1.045, 0.55, pal["concrete_dark"], n)


def timber_cooling_bank(m, x, y, w, l, h, tz, pal, lod):
    """Truncated octagonal/conical timber-framed cooling towers (Ploiești Tidal Wave signature)."""
    z0 = tz(x, y) + YARD_Z
    n_towers = max(2, int(l // 20))
    pitch = l / n_towers
    r_base = min(w * 0.54, pitch * 0.44)
    for k in range(n_towers):
        ty = y - l * 0.5 + pitch * (k + 0.5)
        tz0 = tz(x, ty)
        cylinder(m, x, ty, tz0 - 3.0, r_base * 1.12, YARD_Z + 3.8, pal["concrete_dark"], 8)
        section(m, x, ty, [
            (tz0 + YARD_Z + 0.8, r_base),
            (tz0 + YARD_Z + 0.8 + h * 0.55, r_base * 0.78),
            (tz0 + YARD_Z + 0.8 + h, r_base * 0.64),
        ], pal["timber"], 8)
        disc(m, x, ty, tz0 + YARD_Z + 0.9 + h, r_base * 0.56, pal["burnt"], 8)
        if lod == 0:
            for f in (0.35, 0.70):
                rr = r_base * (1.0 - 0.36 * f)
                section(m, x, ty, [(tz0 + YARD_Z + 0.8 + h * f - 0.22, rr * 1.04),
                                   (tz0 + YARD_Z + 0.8 + h * f + 0.22, rr * 1.04)],
                        pal["steel_dark"], 8)


def bitumen_lagoon(m, x, y, w, l, tz, pal, lod):
    """Dark rectangular bitumen/sludge retention lagoon with low concrete kerb (Concordia Vega)."""
    z = max(tz(x - w * 0.5, y - l * 0.5), tz(x + w * 0.5, y + l * 0.5), tz(x, y))
    z_top = z + YARD_Z + 0.35
    m.block(x, y, z - 3.0, w, l, z_top - (z - 3.0), pal["concrete_dark"])
    m.block(x, y, z_top, w - 3.2, l - 3.2, 0.30, pal["burnt"])


def intze_chimney(m, x, y, z_ground, r, h, pal, lod):
    """Brick smokestack encircled mid-shaft by a bulbous Intze water-tank collar (Câmpina Steaua Română)."""
    chimney(m, x, y, z_ground, r, h, pal, lod)
    z0 = z_ground + YARD_Z
    n = (16, 10, 7)[lod]
    # Iconic bulbous radial water-tank collar around 42%-60% of shaft height
    section(m, x, y, [
        (z0 + h * 0.40, r * 1.15),
        (z0 + h * 0.46, r * 2.45),
        (z0 + h * 0.58, r * 2.45),
        (z0 + h * 0.62, r * 1.05),
    ], pal["concrete"], n)


def hydrogenation_stall(m, x, y, bays, bay_w, depth, h, tz, pal, lod):
    """Concrete blast-walled Bergius hydrogenation stall bank (`Splitterschutzwände`)."""
    total_w = bays * bay_w
    z_base = tz(x, y) + YARD_Z
    yard(m, x, y, total_w + 18.0, depth + 16.0, tz, pal["concrete_dark"], lod=lod,
         skirt_mat=pal["skirt_earth"])
    m.block(x, y + depth * 0.5 - 1.1, tz(x, y) - 2.5, total_w + 2.2, 2.2,
            YARD_Z + h + 2.5, pal["concrete"])
    for i in range(bays + 1):
        wx = x - total_w * 0.5 + i * bay_w
        zw = tz(wx, y)
        m.block(wx, y, zw - 2.5, 2.1, depth, YARD_Z + h + 2.5, pal["concrete"])
    n_cyl = (12, 8, 6)[lod]
    for i in range(bays):
        bx = x - total_w * 0.5 + (i + 0.5) * bay_w
        zb = tz(bx, y) + YARD_Z
        for dy in (-depth * 0.18, depth * 0.18):
            cylinder(m, bx, y + dy, zb, min(2.3, bay_w * 0.18), h * 1.18,
                     pal["steel_bright"], n_cyl)
            if lod == 0:
                disc(m, bx, y + dy, zb + h * 0.86, min(2.9, bay_w * 0.23),
                     pal["steel_dark"], 10)
    if lod < 2:
        m.beam((x - total_w * 0.5 - 2.0, y - depth * 0.42, z_base + h + 2.6),
               (x + total_w * 0.5 + 2.0, y - depth * 0.42, z_base + h + 2.6),
               1.1, pal["steel_dark"], depth=1.6, sides=4)
        m.beam((x - total_w * 0.5 - 2.0, y + depth * 0.42, z_base + h + 2.6),
               (x + total_w * 0.5 + 2.0, y + depth * 0.42, z_base + h + 2.6),
               1.1, pal["steel_dark"], depth=1.6, sides=4)
        gx = x + total_w * 0.12
        m.block(gx, y, z_base + h + 2.8, 5.2, depth + 2.0, 2.2, pal["steel"])


def gasometer(m, x, y, tz, r, h, pal, lod):
    """Spiral-guided industrial gasholder drum with outer steel lattice frame."""
    z0 = tz(x, y) + YARD_Z
    n = (22, 14, 8)[lod]
    cylinder(m, x, y, tz(x, y) - 3.5, r * 1.05, YARD_Z + 3.5 + h * 0.28,
             pal["steel_dark"], n)
    cylinder(m, x, y, z0 + h * 0.28, r * 0.96, h * 0.36, pal["tank_grey"], n)
    cylinder(m, x, y, z0 + h * 0.64, r * 0.88, h * 0.32, pal["tank_buff"], n)
    section(m, x, y, [
        (z0 + h * 0.96, r * 0.89),
        (z0 + h * 1.04, r * 0.42),
        (z0 + h * 1.07, 0.5),
    ], pal["tank_grey"], n)
    if lod < 2:
        ns = 12 if lod == 0 else 8
        for i in range(ns):
            a = math.tau * i / ns
            px, py = x + r * 1.07 * math.cos(a), y + r * 1.07 * math.sin(a)
            m.block(px, py, z0, 0.65, 0.65, h * 1.03, pal["steel_dark"])
        if lod == 0:
            for f in (0.48, 0.74, 1.01):
                z_ring = z0 + h * f
                for i in range(ns):
                    a0 = math.tau * i / ns
                    a1 = math.tau * ((i + 1) % ns) / ns
                    m.beam((x + r * 1.07 * math.cos(a0), y + r * 1.07 * math.sin(a0), z_ring),
                           (x + r * 1.07 * math.cos(a1), y + r * 1.07 * math.sin(a1), z_ring),
                           0.38, pal["steel_dark"], sides=4)


def gable(m, x, y, z_ground, w, l, h, rise, wall, roof, *, hip=0.0):
    """Gabled or hipped industrial hall seated deep into local terrain."""
    z0 = z_ground + YARD_Z
    m.block(x, y, z_ground - 3.5, w, l, YARD_Z + 3.5 + h, wall)
    if hip > 0.0:
        ra = (x, y - l * 0.5 + hip, z0 + h + rise)
        rb = (x, y + l * 0.5 - hip, z0 + h + rise)
    else:
        ra = (x, y - l * 0.5, z0 + h + rise)
        rb = (x, y + l * 0.5, z0 + h + rise)
    base = [(x - w * 0.5, y - l * 0.5, z0 + h), (x + w * 0.5, y - l * 0.5, z0 + h),
            (x + w * 0.5, y + l * 0.5, z0 + h), (x - w * 0.5, y + l * 0.5, z0 + h)]
    m.add([*base, ra, rb],
          [(0, 4, 5, 3), (1, 2, 5, 4), (0, 1, 4), (2, 3, 5)], roof)


def hall(m, x, y, z_ground, w, l, h, rise, pal, lod, *,
         hip=2.5, monitor=True, wall_mat=None, bombed=False):
    """Industrial boiler/compressor/warehouse hall with clerestory roof monitor."""
    wmat = pal["brick"] if wall_mat is None else wall_mat
    z0 = z_ground + YARD_Z
    if bombed:
        m.block(x, y, z_ground - 3.5, w, l, YARD_Z + 3.5 + h * 0.78, pal["brick_dark"])
        m.block(x, y, z0 + h * 0.55, w * 0.88, l * 0.88, 0.4, pal["burnt"])
        m.block(x, y, z0 + h * 0.58, w * 0.58, l * 0.55, 2.2, pal["rubble"],
                top=(w * 0.30, l * 0.28))
        if lod == 0:
            nt = max(3, int(l // 10))
            for k in range(nt):
                yy = y - l * 0.42 + l * 0.84 * k / max(1, nt - 1)
                m.beam((x - w * 0.48, yy, z0 + h * 0.78),
                       (x + w * 0.48, yy, z0 + h * 0.76), 0.35, pal["steel_dark"], sides=4)
        return

    gable(m, x, y, z_ground, w, l, h, rise, wmat, pal["tar"], hip=hip)
    if monitor and lod < 2 and l >= 28.0:
        mw, ml, mh = w * 0.34, l * 0.74, max(2.2, rise * 0.72)
        zm = z0 + h + rise * 0.58
        m.block(x, y, zm, mw, ml, mh, pal["glass"])
        m.block(x, y, zm + mh, mw + 0.8, ml + 0.8, 0.45, pal["tar"])
    if lod == 0:
        for side in (-1.0, 1.0):
            m.block(x + side * (w * 0.5 + 0.08), y, z0 + h * 0.56,
                    0.18, l * 0.82, h * 0.26, pal["glass"])


def sawtooth_hall(m, x, y, w, l, h, bays, tz, pal, lod):
    """Multi-bay north-light sawtooth-roofed compressor or workshop hall."""
    z_ground = tz(x, y)
    z0 = z_ground + YARD_Z
    m.block(x, y, z_ground - 3.5, w, l, YARD_Z + 3.5 + h, pal["brick"])
    bw = w / max(1, bays)
    rise = min(4.2, bw * 0.26)
    x_start = x - w * 0.5
    for k in range(bays):
        xa = x_start + k * bw
        xb = xa + bw
        xm = xa + bw * 0.24
        st = len(m.verts)
        m.verts.extend([
            (xa, y - l * 0.5, z0 + h), (xb, y - l * 0.5, z0 + h), (xm, y - l * 0.5, z0 + h + rise),
            (xa, y + l * 0.5, z0 + h), (xb, y + l * 0.5, z0 + h), (xm, y + l * 0.5, z0 + h + rise),
        ])
        m.add_faces(st, [(0, 1, 2), (3, 5, 4)], pal["brick"])
        m.add_faces(st, [(0, 2, 5, 3)], pal["glass"])
        m.add_faces(st, [(2, 1, 4, 5)], pal["tar"])


def chimney(m, x, y, z_ground, r, h, pal, lod):
    """Tapered industrial brick smokestack with pedestal, hoop bands & soot crown."""
    z0 = z_ground + YARD_Z
    n = (14, 10, 7)[lod]
    m.block(x, y, z_ground - 3.5, r * 3.0, r * 3.0, YARD_Z + 3.5 + 6.5, pal["brick_dark"])
    section(m, x, y, [
        (z0 + 6.4, r * 1.22),
        (z0 + h * 0.72, r * 0.86),
        (z0 + h * 0.88, r * 0.74),
    ], pal["brick"], n)
    section(m, x, y, [
        (z0 + h * 0.88, r * 0.74),
        (z0 + h - 1.1, r * 0.68),
        (z0 + h, r * 0.80),
    ], pal["burnt"], n)
    if lod < 2:
        for f in (0.45, 0.78):
            rr = r * (1.22 - 0.48 * f)
            section(m, x, y, [(z0 + h * f - 0.55, rr * 1.04),
                              (z0 + h * f + 0.55, rr * 1.04)],
                    pal["brick_band"], max(8, n - 2))
        if lod == 0:
            for f in (0.30, 0.62, 0.86):
                rr = r * (1.22 - 0.48 * f)
                section(m, x, y, [(z0 + h * f - 0.18, rr * 1.06),
                                  (z0 + h * f + 0.18, rr * 1.06)],
                        pal["steel_dark"], max(8, n - 2))


def column_stack(m, x, y, z, r, h, steel, dark, lod):
    """Fractionating distillation tower with circular service galleries & riser."""
    n = (14, 9, 6)[lod]
    cylinder(m, x, y, z, r, h, steel, n)
    section(m, x, y, [(z + h, r), (z + h + r * 0.55, r * 0.55),
                      (z + h + r * 0.75, 0.25)], steel, n)
    galleries = (0.34, 0.62, 0.86) if lod == 0 else ((0.50, 0.84) if lod == 1 else (0.82,))
    for f in galleries:
        disc(m, x, y, z + h * f, r + 0.85, dark, max(8, n - 2), thick=0.22)
    if lod == 0:
        cylinder(m, x + r + 0.55, y, z, 0.34, h * 0.94, dark, 6)
        m.beam((x, y, z + h + r * 0.35), (x + r + 0.55, y, z + h * 0.94),
               0.36, dark, sides=6)


def distillation_battery(m, x0, y, units, pitch, tz, pal, lod, *,
                         tall=28.0, furnace_side=-1.0):
    """Dense pipe-still distillation battery: furnaces, fractionators & exchangers."""
    span = units * pitch
    cx = x0 + (units - 1) * pitch * 0.5
    yard(m, cx, y, span + 20.0, 44.0, tz, pal["soot"], lod=lod,
         skirt_mat=pal["skirt_earth"])
    for i in range(units):
        x = x0 + i * pitch
        z0 = tz(x, y) + YARD_Z
        m.block(x, y, tz(x, y) - 2.5, pitch * 0.84, 18.0, YARD_Z + 6.8, pal["concrete_dark"])
        fy = y + furnace_side * 12.0
        m.block(x, fy, tz(x, fy) - 2.5, pitch * 0.64, 9.0, YARD_Z + 9.5, pal["brick_dark"])
        m.block(x, fy, tz(x, fy) + YARD_Z + 7.0, pitch * 0.66, 9.4, 0.5, pal["steel_dark"])
        column_stack(m, x - pitch * 0.24, y - 1.0, z0 + 4.3, 2.7, tall,
                     pal["steel_bright"], pal["steel_dark"], lod)
        column_stack(m, x + pitch * 0.16, y + 1.5, z0 + 4.3, 2.1, tall * 0.82,
                     pal["tank_grey"], pal["steel_dark"], lod)
        if lod == 0:
            m.beam((x - pitch * 0.42, y - 5.5, z0 + 9.2),
                   (x + pitch * 0.42, y - 5.5, z0 + 9.2), 2.8, pal["steel"], sides=8)
            m.beam((x - pitch * 0.42, y + 5.5, z0 + 7.4),
                   (x + pitch * 0.42, y + 5.5, z0 + 7.4), 2.2, pal["tank_buff"], sides=8)
            m.beam((x - pitch * 0.24, y - 1.0, z0 + 4.3 + tall * 0.88),
                   (x + pitch * 0.16, y + 1.5, z0 + 4.3 + tall * 0.78),
                   0.65, pal["steel_dark"], sides=6)


def cracker_unit(m, x, y, tz, pal, lod, *, scale=1.0):
    """Thermal / catalytic cracking cluster with tall regenerator & reactor drums."""
    z0 = tz(x, y) + YARD_Z
    yard(m, x, y, 78.0 * scale, 66.0 * scale, tz, pal["soot"], lod=lod,
         skirt_mat=pal["skirt_earth"])
    for dx, dy, r, h in ((-18.0, 0.0, 4.2, 36.0), (8.0, -4.0, 3.6, 31.0),
                         (26.0, 6.0, 2.9, 25.0)):
        cx, cy = x + dx * scale, y + dy * scale
        cz = tz(cx, cy) + YARD_Z
        cylinder(m, cx, cy, tz(cx, cy) - 2.5, r * 1.32, YARD_Z + 5.8,
                 pal["concrete"], (14, 10, 8)[lod])
        column_stack(m, cx, cy, cz + 3.3, r * scale, h * scale,
                     pal["steel_bright"] if dx < 0 else pal["tank_buff"],
                     pal["steel_dark"], lod)
    fx, fy = x - 6.0 * scale, y + 20.0 * scale
    fz = tz(fx, fy) + YARD_Z
    cylinder(m, fx, fy, fz, 6.2 * scale, 22.0 * scale, pal["tank_grey"], (16, 10, 8)[lod])
    section(m, fx, fy, [(fz + 22.0 * scale, 6.3 * scale),
                        (fz + 24.4 * scale, 1.2 * scale)], pal["steel_dark"], (16, 10, 8)[lod])
    if lod == 0:
        m.beam((x - 18.0 * scale, y, z0 + 26.0 * scale),
               (x + 8.0 * scale, y - 4.0 * scale, z0 + 24.0 * scale),
               0.85, pal["steel_dark"], sides=6)
        m.beam((x + 8.0 * scale, y - 4.0 * scale, z0 + 20.0 * scale),
               (fx, fy, fz + 18.0 * scale), 0.85, pal["steel_dark"], sides=6)


def pipe_rack(m, x0, y0, x1, y1, h_above, steel, dark, lod, tz, *, pipes=4):
    """Elevated multi-pipe steel trestle bridge following local terrain."""
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 2.0:
        return
    n = max(1, int(length // (20.0 if lod == 0 else 42.0 if lod == 1 else 90.0)))
    nx, ny = -dy / length, dx / length
    span_w = max(2.2, pipes * 0.92 + 0.8)
    for i in range(n + 1):
        t = i / n
        px, py = x0 + dx * t, y0 + dy * t
        pz = tz(px, py) + YARD_Z
        for s in (-0.42, 0.42):
            m.block(px + nx * span_w * s, py + ny * span_w * s, pz - 3.0,
                    0.55, 0.55, h_above + 3.0, steel)
        if lod < 2:
            m.beam((px - nx * span_w * 0.5, py - ny * span_w * 0.5, pz + h_above - 0.35),
                   (px + nx * span_w * 0.5, py + ny * span_w * 0.5, pz + h_above - 0.35),
                   0.55, steel, depth=0.55, sides=4)

    n_seg = max(1, int(math.ceil(length / (48.0 if lod == 0 else 96.0))))
    for k in range(pipes):
        oy = (k - (pipes - 1) * 0.5) * 0.90
        ox, oy2 = nx * oy, ny * oy
        pmat = steel if k % 2 == 0 else dark
        for s in range(n_seg):
            t0, t1 = s / n_seg, (s + 1) / n_seg
            ax, ay = x0 + dx * t0 + ox, y0 + dy * t0 + oy2
            bx, by = x0 + dx * t1 + ox, y0 + dy * t1 + oy2
            za = tz(ax, ay) + YARD_Z + h_above + 0.15
            zb = tz(bx, by) + YARD_Z + h_above + 0.15
            m.beam((ax, ay, za), (bx, by, zb), 0.44, pmat, sides=6 if lod == 0 else 4)
