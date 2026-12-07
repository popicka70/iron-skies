"""Galleria Vittorio Emanuele II, Milan — mid-1944 bomb-damaged state (spec 0010, italy-north-1944).

Giuseppe Mengoni, 1865-77: Latin-cross shopping arcade (196 x 105 m total
complex; 176 x 106 m vaulted arcade footprint in OSM way/166623705) with a
39 m central Octagon (Ottagono) crowned by a 47 m wrought-iron and glass dome
and lantern, and the monumental Triumphal Arch facing Piazza del Duomo.

Mid-1944 state:
- During the RAF area raids on Milan of 15-16 August 1943, bombs and fires
  shattered almost the entire glass barrel-vaulted roofing and the central dome
  glazing, mangling sections of the iron lattice and scorching the arcade walls.
- Restoration did not begin until 1948 (completed 1955). Therefore, the mid-1944
  model renders the exposed dark wrought-iron ribs, purlins and open lantern
  skeleton largely open to the sky, with only scattered surviving/sooty glass
  remnants near the eaves and two breached bays on the north and west vaults,
  looking down into the shadowed cross-shaped gallery floor.

OSM anchor: way/166623705 in nord-ovest-261203.osm.pbf (4,181.8 m2, oriented
envelope 158.462 x 99.035 m, heading 21.4983 deg). Because the Latin cross sits
obliquely inside its minimum-area bounding rectangle, the builder rotates the
cross frame by +30.062 deg around the Octagon centre (-2.57, -0.15):
  +U = NNW toward Piazza della Scala (u = +18.8..+91.3 m)
  -U = SSE toward Piazza del Duomo Triumphal Arch (u = -18.7..-84.5 m)
  +V = WSW arm (v = +18.2..+53.2 m), -V = ENE arm (v = -18.8..-52.7 m).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_galleria_vittorio_emanuele_ii.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (158.462, 99.035)
BASE = -8.0

# Exact cross-frame origin & rotation inside the way/166623705 OBB
CX, CY = -2.57, -0.15
ANG = math.radians(30.062)
CO, SI = math.cos(ANG), math.sin(ANG)


def to_world(u, v, z=None):
    x = CX + u * CO - v * SI
    y = CY + u * SI + v * CO
    return (x, y) if z is None else (x, y, z)


def _uv_box(m, u0, u1, v0, v1, z0, z1, mat):
    lo = [to_world(u0, v0, z0), to_world(u1, v0, z0),
          to_world(u1, v1, z0), to_world(u0, v1, z0)]
    hi = [to_world(u0, v0, z1), to_world(u1, v0, z1),
          to_world(u1, v1, z1), to_world(u0, v1, z1)]
    m.prism(lo, hi, mat)


def _poly_uv(m, pts_uv, z0, z1, mat):
    lo = [to_world(u, v, z0) for u, v in pts_uv]
    hi = [to_world(u, v, z1) for u, v in pts_uv]
    m.prism(lo, hi, mat)


def _add_vault_arm(m, u_start, u_end, half_w, z_spring, rise, lod,
                   wall, wall_soot, trim, iron, iron_rust, shard_glass, dark,
                   *, along_u=True, breach_idx=None):
    """One gallery arm: thin interior Renaissance arcade walls + open bombed 1944 iron ribs."""
    # Make sure u_start < u_end
    lo_a, hi_a = min(u_start, u_end), max(u_start, u_end)
    length = hi_a - lo_a

    def pt(a, b, z):
        return to_world(a, b, z) if along_u else to_world(-b, a, z)

    def box_ab(a0, a1, b0, b1, z0, z1, mat):
        lo = [pt(a0, b0, z0), pt(a1, b0, z0), pt(a1, b1, z0), pt(a0, b1, z0)]
        hi = [pt(a0, b0, z1), pt(a1, b0, z1), pt(a1, b1, z1), pt(a0, b1, z1)]
        m.prism(lo, hi, mat)

    # Thin Renaissance arcade side walls lining the passage (stay strictly inside way/166623705!)
    wall_t = 1.15
    for sgn in (-1, 1):
        b_in = sgn * (half_w - wall_t)
        b_out = sgn * half_w
        b0, b1 = min(b_in, b_out), max(b_in, b_out)
        box_ab(lo_a, hi_a, b0, b1, BASE, 18.0, wall)
        box_ab(lo_a, hi_a, b0, b1, 18.0, z_spring, wall_soot)
        # Cornice ledge at springing line + mid-belt
        b_c0, b_c1 = min(b_in - sgn * 0.35, b_out), max(b_in - sgn * 0.35, b_out)
        box_ab(lo_a, hi_a, b_c0, b_c1, z_spring - 0.85, z_spring + 0.35, trim)
        if lod < 2:
            box_ab(lo_a, hi_a, b_c0, b_c1, 11.2, 11.9, trim)
            # Dark recessed ground-floor shop arches + upper window rhythm along interior arcade
            n_bays = max(3, int(length / 7.2))
            for k in range(n_bays):
                am = lo_a + (k + 0.5) * (length / n_bays)
                bw = 1.65
                bi = sgn * (half_w - wall_t - 0.08)
                w0, w1 = min(bi, bi + sgn * 0.14), max(bi, bi + sgn * 0.14)
                box_ab(am - bw, am + bw, w0, w1, 0.5, 6.8, dark)
                box_ab(am - 1.1, am + 1.1, w0, w1, 13.0, 17.5, dark)
                if lod == 0:
                    box_ab(am - 1.0, am + 1.0, w0, w1, 19.2, 22.4, dark)

    # Wrought-iron semicircular barrel-vault ribs (open bombed 1944 state!)
    rib_pitch = 6.2 if lod == 0 else (9.5 if lod == 1 else 14.0)
    n_ribs = max(3, int(round(length / rib_pitch)))
    arch_segs = (10, 6, 4)[lod]
    r_arch = half_w - 0.55

    # Longitudinal iron purlins (ridge + two quarter-height purlins per side)
    purlin_angles = [math.pi * f for f in (0.15, 0.33, 0.50, 0.67, 0.85)] if lod < 2 else [math.pi * 0.5]
    for i in range(n_ribs + 1):
        a_rib = lo_a + length * (i / n_ribs)
        # Skip 1-2 ribs at a documented August 1943 blast breach so the damage reads organically
        if breach_idx is not None and i in breach_idx:
            # Twisted stub ends only at the breach
            for sgn in (-1, 1):
                ang0 = 0.0 if sgn > 0 else math.pi
                ang1 = 0.28 if sgn > 0 else math.pi - 0.28
                p0 = pt(a_rib, r_arch * math.cos(ang0), z_spring + rise * math.sin(ang0))
                p1 = pt(a_rib, r_arch * math.cos(ang1), z_spring + rise * math.sin(ang1))
                m.beam(p0, p1, 0.34, iron_rust, depth=0.45)
            continue

        pts_arch = [
            pt(a_rib, r_arch * math.cos(math.pi * k / arch_segs),
               z_spring + rise * math.sin(math.pi * k / arch_segs))
            for k in range(arch_segs + 1)
        ]
        rib_mat = iron_rust if (i % 4 == 1) else iron
        for p0, p1 in zip(pts_arch, pts_arch[1:]):
            m.beam(p0, p1, 0.32 if lod == 0 else 0.42, rib_mat, depth=0.48)

        # Longitudinal purlins linking to next rib (skip across breach)
        if i < n_ribs and (breach_idx is None or (i + 1) not in breach_idx):
            a_next = lo_a + length * ((i + 1) / n_ribs)
            for pa in purlin_angles:
                b_p = r_arch * math.cos(pa)
                z_p = z_spring + rise * math.sin(pa)
                m.beam(pt(a_rib, b_p, z_p), pt(a_next, b_p, z_p),
                       0.22 if pa == math.pi * 0.5 else 0.16, iron)

        # Scattered surviving/sooty glass pane remnants near lower eaves only (roof >85% open!)
        if lod == 0 and i < n_ribs and (i % 3 == 0) and (breach_idx is None or (i + 1) not in breach_idx):
            a_next = lo_a + length * ((i + 1) / n_ribs)
            for pa0, pa1 in ((0.03, 0.18), (math.pi - 0.18, math.pi - 0.03)):
                v0 = pt(a_rib, r_arch * math.cos(pa0), z_spring + rise * math.sin(pa0))
                v1 = pt(a_next, r_arch * math.cos(pa0), z_spring + rise * math.sin(pa0))
                v2 = pt(a_next, r_arch * math.cos(pa1), z_spring + rise * math.sin(pa1))
                v3 = pt(a_rib, r_arch * math.cos(pa1), z_spring + rise * math.sin(pa1))
                m.add([v0, v1, v2, v3], [(0, 1, 2, 3)], shard_glass)


def _build_octagon_and_dome(m, lod, wall, wall_soot, trim, iron, iron_rust, shard_glass, dark):
    """Central 39 m Octagon (Ottagono) and 47 m bombed wrought-iron dome skeleton + lantern."""
    z_eave = 24.5
    z_drum_top = 29.6
    r_oct = 19.2
    r_dome = 18.6
    z_dome_top = 42.2
    r_lan = 4.6

    # 1. Four chamfered corner pavilions of the Octagon (u,v at +-45 deg)
    # These are the iconic corner facades seen in ref_1.jpg (Prada/Versace corners)
    for su in (-1, 1):
        for sv in (-1, 1):
            # Chamfered face connects (su*18.8, sv*7.2) to (su*7.2, sv*18.8)
            p_a = (su * 18.8, sv * 7.2)
            p_b = (su * 7.2, sv * 18.8)
            # Inward normal toward (0,0) is (-su/sqrt2, -sv/sqrt2)
            nu, nv = -su * 0.7071, -sv * 0.7071
            # Build 1.8 m thick wall prism inward from outer chamfer edge
            pts = [p_a, p_b, (p_b[0] + nu * 1.8, p_b[1] + nv * 1.8), (p_a[0] + nu * 1.8, p_a[1] + nv * 1.8)]
            # Ensure CCW orientation
            area2 = sum((pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1]) for i in range(4))
            if area2 < 0:
                pts.reverse()
            _poly_uv(m, pts, BASE, 18.5, wall)
            _poly_uv(m, pts, 18.5, z_eave, wall_soot)
            _poly_uv(m, pts, z_eave - 0.9, z_eave + 0.4, trim)
            # Semicircular upper lunette spandrel wall above each chamfer (z = 24.5..29.6, ref_1.jpg)
            _poly_uv(m, pts, z_eave + 0.4, z_drum_top, wall_soot)

    # 2. Octagonal iron compression ring & cornice drum collar (z = 29.2..30.2)
    ring_n = (16, 12, 8)[lod]
    for i in range(ring_n):
        a0 = math.tau * i / ring_n
        a1 = math.tau * (i + 1) / ring_n
        m.beam(to_world(r_dome * math.cos(a0), r_dome * math.sin(a0), z_drum_top),
               to_world(r_dome * math.cos(a1), r_dome * math.sin(a1), z_drum_top),
               0.55, iron, depth=0.65)

    # 3. 16-ribbed wrought-iron dome skeleton (z = 29.6..42.2 m, ref_2.jpg profile:
    #    steeply curved conical-ogival glazed iron dome, OPEN in 1944 after Aug 1943 raids!)
    n_ribs = (16, 12, 8)[lod]
    levels_n = (6, 4, 3)[lod]
    # Profile matching ref_2.jpg: broad curved dome tapering from r=18.6 to r=4.6 at z=42.2
    dome_levels = []
    for k in range(levels_n + 1):
        t = k / levels_n
        # Slight upward curve like ref_2.jpg
        zz = z_drum_top + (z_dome_top - z_drum_top) * (math.sin(t * math.pi * 0.5) ** 0.85)
        rr = r_lan + (r_dome - r_lan) * (math.cos(t * math.pi * 0.5) ** 0.92)
        dome_levels.append((zz, rr))

    # Radial ribs (with 2 blast-broken ribs on the NW sector to reflect 1943 raid damage)
    broken_ribs = {5, 6} if lod == 0 else set()
    for i in range(n_ribs):
        ang = math.tau * i / n_ribs
        ca, sa = math.cos(ang), math.sin(ang)
        rmat = iron_rust if i in (4, 5, 6, 7) else iron
        max_k = 2 if i in broken_ribs else levels_n
        for k in range(max_k):
            z0, r0 = dome_levels[k]
            z1, r1 = dome_levels[k + 1]
            m.beam(to_world(r0 * ca, r0 * sa, z0),
                   to_world(r1 * ca, r1 * sa, z1),
                   0.36 if lod < 2 else 0.48, rmat, depth=0.48)

    # Horizontal iron ring purlins & exterior catwalk galleries (ref_2.jpg!)
    for k in range(1, levels_n + 1):
        zz, rr = dome_levels[k]
        w_ring = 0.42 if k in (2, levels_n) else 0.24
        for i in range(n_ribs):
            if k > 2 and i in broken_ribs:
                continue
            a0 = math.tau * i / n_ribs
            a1 = math.tau * (i + 1) / n_ribs
            m.beam(to_world(rr * math.cos(a0), rr * math.sin(a0), zz),
                   to_world(rr * math.cos(a1), rr * math.sin(a1), zz),
                   w_ring, iron, depth=0.30)

    # Scattered surviving/sooty glass pane remnants on the lowest dome ring (SE side only, dome >90% open)
    if lod == 0:
        z0, r0 = dome_levels[0]
        z1, r1 = dome_levels[1]
        for i in (0, 1, 2, 11, 12, 13):
            a0 = math.tau * i / n_ribs
            a1 = math.tau * (i + 1) / n_ribs
            v0 = to_world(r0 * math.cos(a0), r0 * math.sin(a0), z0)
            v1 = to_world(r0 * math.cos(a1), r0 * math.sin(a1), z0)
            v2 = to_world(r1 * math.cos(a1), r1 * math.sin(a1), z1)
            v3 = to_world(r1 * math.cos(a0), r1 * math.sin(a0), z1)
            m.add([v0, v1, v2, v3], [(0, 1, 2, 3)], shard_glass)

    # 4. Crowning Open Wrought-Iron Lantern & Umbrella Cap (z = 42.2..47.2 m + finial to 51.0 m, ref_2.jpg!)
    z_lan_top = 44.6
    r_cap = 6.2  # overhanging umbrella eave visible in ref_2.jpg!
    z_cap_apex = 47.2
    lan_n = (12, 8, 6)[lod]
    for i in range(lan_n):
        a0 = math.tau * i / lan_n
        a1 = math.tau * (i + 1) / lan_n
        # Lantern vertical iron posts
        m.beam(to_world(r_lan * math.cos(a0), r_lan * math.sin(a0), z_dome_top),
               to_world(r_lan * math.cos(a0), r_lan * math.sin(a0), z_lan_top),
               0.26, iron, sides=4)
        # Overhanging umbrella lantern eaves ring + radial cap ribs to apex (47.2 m)
        p_e0 = to_world(r_cap * math.cos(a0), r_cap * math.sin(a0), z_lan_top)
        p_e1 = to_world(r_cap * math.cos(a1), r_cap * math.sin(a1), z_lan_top)
        p_ap = to_world(0.0, 0.0, z_cap_apex)
        m.beam(p_e0, p_e1, 0.28, iron, sides=4)
        m.beam(p_e0, p_ap, 0.24, iron_rust if i % 3 == 0 else iron, sides=4)
    # Central lightning finial spire (z = 47.0..51.2 m, ref_2.jpg)
    m.beam(to_world(0.0, 0.0, z_cap_apex - 0.3), to_world(0.0, 0.0, 51.2), 0.22, iron, sides=6, end_width=0.06)


def _build_triumphal_arches(m, lod, wall, wall_soot, trim, dark):
    """Monumental Triumphal Arch entrance at Piazza del Duomo (-U end, ref_3.jpg)
    and Piazza della Scala entrance (+U end)."""
    # 1. Piazza del Duomo Triumphal Arch (u = -84.8..-78.2, width v = -12.5..+12.5, height 33.0 m)
    # Massive flanking classical piers (v = -12.5..-6.2 and +6.2..+12.5)
    for sgn in (-1, 1):
        v0, v1 = (6.0, 11.8) if sgn > 0 else (-11.8, -6.0)
        _uv_box(m, -84.6, -78.6, v0, v1, BASE, 26.8, wall)
        # Paired classical pilasters on outer Piazza del Duomo face (-U)
        if lod < 2:
            for dv in (-2.0, 2.0):
                vc = sgn * 8.9 + dv
                _uv_box(m, -85.2, -84.4, vc - 0.55, vc + 0.55, 0.0, 26.0, trim)
            # Side pedestrian arch opening & upper twin window (ref_3.jpg)
            _uv_box(m, -84.8, -78.4, sgn * 8.9 - 1.5, sgn * 8.9 + 1.5, 0.0, 8.6, dark)
            _uv_box(m, -84.8, -84.2, sgn * 8.9 - 1.4, sgn * 8.9 + 1.4, 15.0, 22.0, dark)
    # Semicircular central Triumphal Arch spandrel (v = -6.0..+6.0, z = 17.5..26.8)
    n_sp = (10, 6, 4)[lod]
    for i in range(n_sp):
        a0 = math.pi * (i / n_sp)
        a1 = math.pi * ((i + 1) / n_sp)
        va, za = 6.0 * math.cos(a0), 17.5 + 5.8 * math.sin(a0)
        vb, zb = 6.0 * math.cos(a1), 17.5 + 5.8 * math.sin(a1)
        lo = [to_world(-84.6, vb, zb), to_world(-78.6, vb, zb),
              to_world(-78.6, va, za), to_world(-84.6, va, za)]
        hi = [to_world(-84.6, vb, 26.8), to_world(-78.6, vb, 26.8),
              to_world(-78.6, va, 26.8), to_world(-84.6, va, 26.8)]
        m.prism(lo, hi, wall)
    # Heavy classical entablature & attic crowning the Triumphal Arch (z = 26.8..33.0 m, ref_3.jpg)
    _uv_box(m, -85.3, -78.2, -12.4, 12.4, 26.8, 28.4, trim)
    _uv_box(m, -84.8, -78.6, -11.9, 11.9, 28.4, 32.4, wall_soot)
    _uv_box(m, -85.2, -78.3, -12.3, 12.3, 32.2, 33.1, trim)

    # 2. Piazza della Scala north portal arch (u = +86.5..+91.5, v = -7.2..+7.2, height 29.0 m)
    for sgn in (-1, 1):
        v0, v1 = (4.8, 7.2) if sgn > 0 else (-7.2, -4.8)
        _uv_box(m, 86.2, 91.4, v0, v1, BASE, 25.0, wall)
    _uv_box(m, 86.2, 91.4, -7.2, 7.2, 22.0, 28.8, wall_soot)
    _uv_box(m, 86.0, 91.6, -7.5, 7.5, 28.4, 29.3, trim)


def build(mesh, lod):
    # Warm Milanese neo-Renaissance cream-ochre stucco + soot-darkened 1943 damage
    # + dark wrought-iron skeletal ribs (August 1943 bombed roof state).
    wall = material("Galleria cream-ochre stucco", (0.55, 0.47, 0.36), 0.88)
    wall_soot = material("1943 scorched stucco", (0.37, 0.32, 0.26), 0.94)
    trim = material("Galleria limestone trim", (0.65, 0.59, 0.49), 0.84)
    iron = material("Wrought-iron vault ribs", (0.11, 0.12, 0.13), 0.62, 0.55)
    iron_rust = material("Fire-damaged iron ribs", (0.18, 0.11, 0.08), 0.78, 0.35)
    shard_glass = material("Surviving smoky roof glass", (0.14, 0.17, 0.18), 0.42, 0.15, double_sided=True)
    dark = material("Arcade shadow recess", (0.045, 0.042, 0.040), 0.96, double_sided=True)
    floor_mat = material("Mosaic arcade floor (1944)", (0.28, 0.25, 0.22), 0.92)
    footing = material("Below-grade footings", (0.18, 0.17, 0.15), 0.98)

    # 1. Cross-shaped mosaic arcade floor + below-grade footings strictly inside way/166623705
    #    (No bright apron protruding outside; keeps check_fit IoU > 0.92 while roof stays open!)
    oct_pts = [
        (7.4, -18.8), (14.4, -14.0), (18.8, -7.2), (18.8, 7.2),
        (14.4, 14.0), (7.4, 18.8), (-7.4, 18.8), (-14.4, 14.0),
        (-18.8, 7.2), (-18.8, -7.2), (-14.4, -14.0), (-7.4, -18.8),
    ]
    _poly_uv(mesh, oct_pts, BASE, -0.1, footing)
    _poly_uv(mesh, oct_pts, -0.1, 0.05, floor_mat)
    for u0, u1, v0, v1 in [
        (18.6, 91.4, -7.2, 7.2),     # North arm (+U)
        (-84.5, -18.6, -7.2, 7.2),   # South arm (-U)
        (-7.4, 7.4, 18.6, 53.2),     # West arm (+V)
        (-7.4, 7.4, -52.7, -18.6),   # East arm (-V)
    ]:
        _uv_box(mesh, u0, u1, v0, v1, BASE, -0.1, footing)
        _uv_box(mesh, u0, u1, v0, v1, -0.1, 0.05, floor_mat)

    # 2. Four vaulted arcade arms (1944 bombed open wrought-iron rib state)
    _add_vault_arm(mesh, 18.6, 86.4, 7.25, 24.5, 7.6, lod,
                   wall, wall_soot, trim, iron, iron_rust, shard_glass, dark,
                   along_u=True, breach_idx={5, 6})   # North arm breach
    _add_vault_arm(mesh, -78.6, -18.6, 7.25, 24.5, 7.6, lod,
                   wall, wall_soot, trim, iron, iron_rust, shard_glass, dark,
                   along_u=True, breach_idx={3})      # South arm breach
    _add_vault_arm(mesh, 18.4, 53.2, 7.45, 24.5, 7.6, lod,
                   wall, wall_soot, trim, iron, iron_rust, shard_glass, dark,
                   along_u=False, breach_idx={2})     # West arm breach
    _add_vault_arm(mesh, -52.7, -18.6, 7.45, 24.5, 7.6, lod,
                   wall, wall_soot, trim, iron, iron_rust, shard_glass, dark,
                   along_u=False, breach_idx=None)    # East arm stripped ribs

    # 3. Central 39 m Octagon + 47 m bombed wrought-iron dome skeleton + lantern
    _build_octagon_and_dome(mesh, lod, wall, wall_soot, trim, iron, iron_rust, shard_glass, dark)

    # 4. Piazza del Duomo Triumphal Arch (-U) & Piazza della Scala north arch (+U)
    _build_triumphal_arches(mesh, lod, wall, wall_soot, trim, dark)


if __name__ == "__main__":
    export("galleria-vittorio-emanuele-ii", SIZE, build, grade=(-2.6, -0.15))
