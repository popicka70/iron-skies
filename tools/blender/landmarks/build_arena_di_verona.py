"""Arena di Verona — mid-1944 state (spec 0010, italy-north-1944).

1st-century AD Roman amphitheatre (original outer ring 152.4 x 123.2 m;
surviving inner-ring facade 139.6 x 110.4 m; internal arena floor 75 x 44 m).
Most of the outer ring collapsed in the 1117 earthquake, leaving the famous
four-bay, three-storey 'Ala' (Wing) fragment standing 30.6 m high on the
north-west arc above the 18.5 m two-storey arched inner ellipse.

Mid-1944 state:
- Standing intact despite 1944-45 raids on Verona's rail yards.
- The annual opera festival was suspended from 1940 to 1945, so the 1944 arena
  floor is bare Roman gravel/earth without modern seating stalls or stage rigs
  (cf. CC0 Alinari 19th-c. view).

OSM anchor: relation/311873 in nord-est-261203.osm.pbf (12,545.5 m2, oriented
envelope 141.194 x 112.140 m, heading 133.9518 deg; +X along the NW-SE major
axis). The four-bay Ala fragment matches OSM vertices 35-51 exactly along
parametric angle 135.8..157.5 deg on the original 152 x 123 m ellipse.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_arena_di_verona.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (141.194, 112.140)
BASE = -6.0

# Parametric semi-axes in metres (verified against relation/311873 & published 152x123 m)
A_ARENA, B_ARENA = 37.5, 22.0   # 75 x 44 m internal oval floor
A_RIM_IN, B_RIM_IN = 66.8, 52.4 # Top of cavea seating bowl
A_OUT, B_OUT = 69.8, 55.2       # Surviving 2-storey arched outer ring (139.6 x 110.4 m)
A_ALA, B_ALA = 75.8, 61.5       # Original 152 x 123 m outer ring (4-bay Ala fragment!)
Z_CAVEA0, Z_CAVEA1 = 2.4, 18.4  # seating bowl datum (podium top to rim)


def _ell_pt(a, b, ang, z):
    return (a * math.cos(ang), b * math.sin(ang), z)


def _sector(m, a_out, b_out, a_in, b_in, ang0, ang1, z0, z1, mat):
    """Solid elliptical ring sector between two radii and two angles.

    The point order (outer0, outer1, inner1, inner0) is CCW in plan, so the
    prism's bottom/top caps and sides all face outward (single-layer geometry).
    """
    lo = [
        _ell_pt(a_out, b_out, ang0, z0),
        _ell_pt(a_out, b_out, ang1, z0),
        _ell_pt(a_in, b_in, ang1, z0),
        _ell_pt(a_in, b_in, ang0, z0),
    ]
    hi = [(x, y, z1) for x, y, z in lo]
    m.prism(lo, hi, mat)


def _cavea_point(t):
    aa = A_ARENA + (A_RIM_IN - A_ARENA) * t
    bb = B_ARENA + (B_RIM_IN - B_ARENA) * t
    zz = Z_CAVEA0 + (Z_CAVEA1 - Z_CAVEA0) * t
    return aa, bb, zz


def _cavea_frame(t, ang):
    """Local tangent/up-slope/normal frame on the cavea seating surface."""
    aa, bb, zz = _cavea_point(t)
    c, s = math.cos(ang), math.sin(ang)
    p = (aa * c, bb * s, zz)
    u = (-aa * s, bb * c, 0.0)
    lu = math.hypot(u[0], u[1])
    u = (u[0] / lu, u[1] / lu, 0.0)
    v = ((A_RIM_IN - A_ARENA) * c, (B_RIM_IN - B_ARENA) * s,
         Z_CAVEA1 - Z_CAVEA0)
    lv = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    v = (v[0] / lv, v[1] / lv, v[2] / lv)
    n = (v[1] * u[2] - v[2] * u[1], v[2] * u[0] - v[0] * u[2],
         v[0] * u[1] - v[1] * u[0])
    return p, u, v, n


def _portal_panel(m, origin, u, v, n, poly, n0, n1, mat):
    """Extrude a 2D (u,v) outline by n0..n1 along the local slope normal.

    The (u, v, n) basis is right-handed as (v x u = n), so a CCW outline in
    (u, v) has its geometric normal along -n; the prism is therefore handed
    n1 first so both caps and every side face point outward (single-layer).
    """
    def pt(pu, pv, nn):
        return (origin[0] + u[0] * pu + v[0] * pv + n[0] * nn,
                origin[1] + u[1] * pu + v[1] * pv + n[1] * nn,
                origin[2] + u[2] * pu + v[2] * pv + n[2] * nn)
    m.prism([pt(pu, pv, n1) for pu, pv in poly],
            [pt(pu, pv, n0) for pu, pv in poly], mat)


def _arch_outline(w, hs, segs=6):
    """Closed CCW outline of a round-headed opening (rectangle + semicircle)."""
    pts = [(-w / 2, 0.0), (w / 2, 0.0), (w / 2, hs)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((w / 2 * math.cos(a), hs + w / 2 * math.sin(a)))
    pts += [(-w / 2, hs)]
    return pts


def _arch_band(w, hs, thick, segs=6):
    """Closed CCW outline of the annular half-ring outside _arch_outline."""
    r, rr = w / 2, w / 2 + thick
    pts = [(r * math.cos(math.pi * i / segs),
            hs + r * math.sin(math.pi * i / segs))
           for i in range(segs + 1)]
    pts += [(rr * math.cos(math.pi * i / segs),
             hs + rr * math.sin(math.pi * i / segs))
            for i in range(segs, -1, -1)]
    return list(reversed(pts))


def _vomitorium(m, ang, stone_warm, travertine, dark, joint, lod):
    """Deep recessed vaulted portal with jambs and archivolt orders.

    Built as a stone panel set into the seating slope with a dark arched
    aperture, two projecting archivolt orders, jamb pilasters, a keystone and
    a threshold step.  The frame projects along the surface normal so the dark
    opening reads as a recess instead of a flat dark block.
    """
    t = 0.505
    origin, u, v, n = _cavea_frame(t, ang)
    # surrounding masonry panel (raised 0.10 m out of the seating)
    _portal_panel(m, origin, u, v, n,
                  [(-2.65, -0.40), (2.65, -0.40), (2.65, 4.95),
                   (-2.65, 4.95)], 0.0, 0.11, stone_warm)
    # dark aperture: round-headed, set just above the panel face
    _portal_panel(m, origin, u, v, n, _arch_outline(3.15, 2.80),
                  0.11, 0.14, dark)
    # threshold step
    _portal_panel(m, origin, u, v, n,
                  [(-1.95, -0.40), (1.95, -0.40), (1.95, 0.14),
                   (-1.95, 0.14)], 0.11, 0.46, travertine)
    # jamb pilasters
    for s in (-1, 1):
        _portal_panel(m, origin, u, v, n,
                      [(s * 1.57, 0.0), (s * 1.99, 0.0), (s * 1.99, 2.80),
                       (s * 1.57, 2.80)], 0.11, 0.50, travertine)
    # inner archivolt order
    band = _arch_band(3.15, 2.80, 0.24)
    _portal_panel(m, origin, u, v, n, band, 0.11, 0.46, travertine)
    if lod == 0:
        # outer order and a keystone
        band = _arch_band(3.15, 2.80, 0.52)
        _portal_panel(m, origin, u, v, n, band, 0.11, 0.32, stone_warm)
        _portal_panel(m, origin, u, v, n,
                      [(-0.20, 2.78), (0.20, 2.78), (0.25, 3.28),
                       (0.0, 3.44), (-0.25, 3.28)], 0.11, 0.56, travertine)
        # no internal ribs: keep the aperture a deep, shadowed vault
    # worn threshold nosing
    _portal_panel(m, origin, u, v, n,
                  [(-2.1, 0.02), (2.1, 0.02), (2.1, 0.18), (-2.1, 0.18)],
                  0.46, 0.51, stone_warm)


def _add_elliptical_annulus(m, a0, b0, z0, a1, b1, z1, segs, mat, *, smooth=False):
    """Single clean non-folding elliptical ring surface from (a0,b0,z0) to (a1,b1,z1)."""
    start = len(m.verts)
    for i in range(segs):
        ang = math.tau * i / segs
        m.verts.append(_ell_pt(a0, b0, ang, z0))
    for i in range(segs):
        ang = math.tau * i / segs
        m.verts.append(_ell_pt(a1, b1, ang, z1))
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((i, j, segs + j, segs + i))
    m.add_faces(start, faces, mat, smooth=smooth)


def _add_elliptical_shell(m, a_in, b_in, a_out, b_out, z_bot, z_top, segs, mat):
    """Thick closed hollow elliptical wall prism (outer wall, inner wall, top cap, bottom cap)."""
    # Outer wall (CCW outward)
    _add_elliptical_annulus(m, a_out, b_out, z_bot, a_out, b_out, z_top, segs, mat)
    # Inner wall (CW inward)
    _add_elliptical_annulus(m, a_in, b_in, z_top, a_in, b_in, z_bot, segs, mat)
    # Top cap (+Z normal)
    _add_elliptical_annulus(m, a_out, b_out, z_top, a_in, b_in, z_top, segs, mat)
    # Bottom cap (-Z normal)
    _add_elliptical_annulus(m, a_in, b_in, z_bot, a_out, b_out, z_bot, segs, mat)


def _build_arc_wall_segment(m, ang0, ang1, a_in, b_in, a_out, b_out, z0, z1, mat):
    """One curved wedge block between angles ang0..ang1 and radii (a_in,b_in)..(a_out,b_out)."""
    lo = [
        _ell_pt(a_out, b_out, ang0, z0),
        _ell_pt(a_out, b_out, ang1, z0),
        _ell_pt(a_in, b_in, ang1, z0),
        _ell_pt(a_in, b_in, ang0, z0),
    ]
    hi = [(p[0], p[1], z1) for p in lo]
    m.prism(lo, hi, mat)


def _build_ala_fragment(m, lod, stone, stone_warm, travertine, brick_roman,
                        dark, iron, footing):
    """Surviving four-bay, three-storey 'Ala' outer ring fragment (0..30.6 m)
    along OSM parametric angle 135.8..157.5 deg on the 152 x 123 m ellipse."""
    # Convert OSM geometric angles (135.8..157.5 deg) to parametric angles.
    def geom_to_param(deg):
        r = math.radians(deg)
        return math.atan2(math.sin(r) / B_ALA, math.cos(r) / A_ALA)

    t0 = geom_to_param(135.8)
    t1 = geom_to_param(157.5)
    n_bays = 4
    dt = (t1 - t0) / n_bays
    a_in, b_in = A_ALA - 3.1, B_ALA - 3.1

    # deep below-grade footings under the arc
    for k in range(n_bays):
        _build_arc_wall_segment(m, t0 + k * dt, t0 + (k + 1) * dt, a_in, b_in,
                                A_ALA, B_ALA, BASE, 0.0, footing)
    # low continuous rear plinth behind the Ala (a clean base course, not a
    # clutter of radial walls), kept inside the OSM envelope
    _build_arc_wall_segment(m, t0, t1, A_OUT - 1.4, B_OUT - 1.4,
                            A_OUT - .02, B_OUT - .02, 0.0, .8, stone_warm)

    pier_frac = 0.30
    tiers = ((0.0, 9.4), (9.4, 19.0), (19.0, 26.8), (26.8, 30.6))
    # five clean pilaster piers, each with a base, three shafts and a capital
    for p in range(n_bays + 1):
        tc = t0 + p * dt
        pa0 = max(t0, tc - dt * pier_frac * .5)
        pa1 = min(t1, tc + dt * pier_frac * .5)
        _build_arc_wall_segment(m, pa0, pa1, a_in, b_in, A_ALA, B_ALA, 0.0,
                                1.1, stone_warm)
        for z0, z1 in tiers[:3]:
            _build_arc_wall_segment(m, pa0, pa1, a_in, b_in, A_ALA, B_ALA,
                                    z0 + .25, z1 - .35, stone)
            # proud travertine shaft band on the outer pilaster face
            _build_arc_wall_segment(m, pa0 + (pa1 - pa0) * .18,
                                    pa1 - (pa1 - pa0) * .18,
                                    A_ALA - .5, B_ALA - .5, A_ALA - .02,
                                    B_ALA - .02, z0 + .5, z1 - .7, travertine)
            # capital and cornice band
            _build_arc_wall_segment(m, pa0, pa1, a_in, b_in, A_ALA + .16,
                                    B_ALA + .16, z1 - .75, z1, travertine)
        # attic block at the top, stepped down at the outer ends
        z_top = 30.6 if p in (1, 2, 3) else 29.5
        _build_arc_wall_segment(m, pa0, pa1, a_in, b_in, A_ALA, B_ALA,
                                26.8, z_top, stone_warm)
    # the attic's continuous top band ties the piers into one fragment
    _build_arc_wall_segment(m, t0, t1, a_in, b_in, A_ALA - .02, B_ALA - .02,
                            29.5, 30.6, stone_warm)
    _build_arc_wall_segment(m, t0, t1, a_in, b_in, A_ALA + .02, B_ALA + .02,
                            26.8, 27.35, travertine)

    # four open bays with a real semicircular arch head in each lower tier
    for k in range(n_bays):
        ba0 = t0 + (k + pier_frac * .5) * dt
        ba1 = t0 + (k + 1.0 - pier_frac * .5) * dt
        for z0, z1 in tiers[:2]:
            spring = z0 + (z1 - z0) * .55
            # spandrels either side of the arch intrados
            _build_arc_wall_segment(m, ba0, ba0 + (ba1 - ba0) * .18,
                                    a_in, b_in, A_ALA, B_ALA, spring, z1,
                                    stone)
            _build_arc_wall_segment(m, ba1 - (ba1 - ba0) * .18, ba1,
                                    a_in, b_in, A_ALA, B_ALA, spring, z1,
                                    stone)
            # five voussoirs following the semicircle at the outer face
            if lod == 0:
                for j in range(5):
                    u0 = j / 5.0
                    u1 = (j + 1) / 5.0
                    a0 = ba0 + (ba1 - ba0) * (.18 + .64 * u0)
                    a1 = ba0 + (ba1 - ba0) * (.18 + .64 * u1)
                    zz0 = spring + (z1 - spring) * math.sin(u0 * math.pi)
                    zz1 = spring + (z1 - spring) * math.sin(u1 * math.pi)
                    _build_arc_wall_segment(m, a0, a1, A_ALA - .55,
                                            B_ALA - .55, A_ALA - .02,
                                            B_ALA - .02,
                                            max(z0, zz0 - .55),
                                            min(z1, zz1), travertine)
            # a keystone at the crown
            mid = (ba0 + ba1) / 2
            _build_arc_wall_segment(m, mid - .012, mid + .012,
                                    A_ALA - .7, B_ALA - .7, A_ALA + .02,
                                    B_ALA + .02, z1 - .9, z1 + .25,
                                    travertine)
        # attic: small rectangular openings between the piers
        if lod < 2:
            mid = (ba0 + ba1) / 2
            _build_arc_wall_segment(m, mid - (ba1 - ba0) * .16,
                                    mid + (ba1 - ba0) * .16,
                                    A_ALA - .35, B_ALA - .35, A_ALA + .02,
                                    B_ALA + .02, 28.0, 29.6, dark)

    # Three clean masonry piers tie the Ala back to the inner ring.  The old
    # full-width brick braces read as a clutter of walls behind the fragment;
    # these are slim, coursed piers with a base, cap and a single iron tie,
    # matching the historical radiating pier structure.
    for p in range(n_bays + 1):
        tc = t0 + p * dt
        pw = dt * pier_frac * .42
        ao, bo = a_in + .9, b_in + .9
        ai, bi = A_OUT - 1.2, B_OUT - 1.2
        _build_arc_wall_segment(m, tc - pw, tc + pw, ai, bi, ao, bo,
                                0.0, 1.35, stone_warm)
        _build_arc_wall_segment(m, tc - pw * .82, tc + pw * .82,
                                ai + .15, bi + .15, ao, bo, 1.35, 14.9, stone)
        _build_arc_wall_segment(m, tc - pw, tc + pw, ai, bi, ao, bo,
                                14.9, 15.5, travertine)
        _build_arc_wall_segment(m, tc - pw * .45, tc + pw * .45,
                                ai + .1, bi + .1, ao, bo, 12.9, 13.08, iron)


def build(mesh, lod):
    # Weathered Valpolicella pinkish-buff limestone + Roman brick-tufa upper spandrels +
    # bare 1944 dusty earth arena floor (tuned for Godot noon sun; CC BY 2.0 Arena di Verona 5).
    stone = material("Verona Valpolicella limestone", (0.238, 0.172, 0.126), 0.91)
    stone_warm = material("Weathered warm Roman limestone", (0.205, 0.142, 0.099), 0.93)
    travertine = material("Pale weathered travertine", (0.282, 0.212, 0.156), 0.89)
    cavea_step = material("Cavea limestone seating", (0.218, 0.168, 0.124), 0.92)
    cavea_riser = material("Cavea shaded risers", (0.128, 0.101, 0.074), 0.95)
    cavea_stair = material("Cavea radial stair", (0.170, 0.126, 0.089), 0.94)
    brick_roman = material("Roman brick-tufa spandrel", (0.175, 0.092, 0.058), 0.94)
    joint = material("Weathered travertine joint", (0.086, 0.072, 0.057), 0.97)
    arena_floor = material("1944 bare Roman gravel floor", (0.200, 0.163, 0.124), 0.96)
    dark = material("Roman gallery arch shadow", (0.036, 0.032, 0.030), 0.98)
    iron = material("Roman iron tie", (0.055, 0.050, 0.045), 0.62, 0.35)
    footing = material("Below-grade Roman footings", (0.18, 0.17, 0.145), 0.98)

    segs = (72, 48, 24)[lod]

    # 1. Bare 1944 Elliptical Arena Floor (75 x 44 m, no modern opera seats/stage!) + footings
    floor_pts = [_ell_pt(A_ARENA + 0.4, B_ARENA + 0.4, math.tau * i / segs, 0.0) for i in range(segs)]
    foot_pts = [_ell_pt(A_ARENA + 0.4, B_ARENA + 0.4, math.tau * i / segs, BASE) for i in range(segs)]
    mesh.prism(foot_pts, floor_pts, arena_floor)
    #    Ring footings beneath the entire amphitheatre bowl
    _add_elliptical_shell(mesh, A_ARENA, B_ARENA, A_OUT + 0.3, B_OUT + 0.3, BASE, 0.0, segs, footing)

    # 2. Inner Podium Wall (z = 0..2.4 m) + Stepped Concentric Cavea Seating Bowl (z = 2.4..18.5 m)
    #    Monotonically expanding concentric ellipses — strictly NON-FOLDING!
    _add_elliptical_annulus(mesh, A_ARENA, B_ARENA, 2.4, A_ARENA, B_ARENA, 0.0, segs, stone_warm)
    n_tiers = (14, 8, 4)[lod]
    n_stair = (8, 4, 0)[lod]
    da_stair = .62 / ((A_ARENA + A_RIM_IN) * .5)
    tiers = []
    for k in range(n_tiers):
        t0, t1 = k / n_tiers, (k + 1) / n_tiers
        aa0 = A_ARENA + (A_RIM_IN - A_ARENA) * t0
        bb0 = B_ARENA + (B_RIM_IN - B_ARENA) * t0
        aa1 = A_ARENA + (A_RIM_IN - A_ARENA) * t1
        bb1 = B_ARENA + (B_RIM_IN - B_ARENA) * t1
        zz0 = Z_CAVEA0 + (Z_CAVEA1 - Z_CAVEA0) * t0
        zz1 = Z_CAVEA0 + (Z_CAVEA1 - Z_CAVEA0) * t1
        tiers.append((aa0, bb0, aa1, bb1, zz0, zz1))
        # Flat seating tread (faces +Z)
        _add_elliptical_annulus(mesh, aa1, bb1, zz0, aa0, bb0, zz0, segs, cavea_step)
        # Vertical seating riser (faces inward toward arena centre)
        _add_elliptical_annulus(mesh, aa1, bb1, zz1, aa1, bb1, zz0, segs, cavea_riser)
        if lod == 0:
            # worn travertine nosing along the front (inner) lip of every
            # tread, broken into cunei so it stops cleanly at each stair
            nose_w = .22 * (aa1 - aa0)
            for s in range(n_stair):
                a0 = math.tau * (s + .5) / n_stair + da_stair
                a1 = math.tau * (s + 1.5) / n_stair - da_stair
                _sector(mesh, aa0 + nose_w, bb0 + nose_w * B_ARENA / A_ARENA,
                        aa0, bb0, a0, a1, zz0, zz0 + .06, travertine)
    # clean radial stair flights dividing the cavea into cunei: raised step
    # treads, pale nosings, riser facings and stepped cheek stringers
    if lod < 2:
        for s in range(n_stair):
            ang = math.tau * (s + .5) / n_stair
            a0, a1 = ang - da_stair, ang + da_stair
            for k, (aa0, bb0, aa1, bb1, zz0, zz1) in enumerate(tiers):
                _sector(mesh, aa1, bb1, aa0, bb0, a0, a1,
                        zz0 + .015, zz0 + .085, cavea_stair)
                nose_w = .22 * (aa1 - aa0)
                _sector(mesh, aa0 + nose_w,
                        bb0 + nose_w * B_ARENA / A_ARENA, aa0, bb0, a0, a1,
                        zz0 + .09, zz0 + .145, travertine)
                # riser facing, offset 3 cm inward so it never z-fights
                _sector(mesh, aa0, bb0, aa0 - .035, bb0 - .035, a0, a1,
                        zz0 - .02, zz0 + .10, cavea_riser)
                if lod == 0:
                    for edge in (a0, a1):
                        _sector(mesh, aa1, bb1, aa0, bb0,
                                edge - .011, edge + .011, zz0 + .06,
                                zz0 + .40, cavea_stair)

    #    Vaulted vomitoria portals around mid-cavea: deep arched openings
    #    with stone jambs and two archivolt orders, replacing the old flat
    #    dark blocks.  Placed at the cuneus centres, clear of the stairs.
    if lod < 2:
        n_vom = 16 if lod == 0 else 8
        for i in range(n_vom):
            _vomitorium(mesh, math.tau * (i + 1) / n_vom, stone_warm,
                        travertine, dark, joint, lod)

    # 3. Top Walkway Rim & Two-Storey Arched Roman Outer Ring (z = 0..18.6 m, ref_5.jpg!)
    #    Inner core dark recessed ambulatory wall stops cleanly at 18.0 m below the walkway!
    _add_elliptical_shell(mesh, A_RIM_IN, B_RIM_IN, A_OUT - 1.5, B_OUT - 1.5, 0.0, 18.0, segs, dark)
    #    Top paved walkway rim (z = 18.3..18.8 m)
    _add_elliptical_shell(mesh, A_RIM_IN, B_RIM_IN, A_OUT + 0.25, B_OUT + 0.25, 18.1, 18.7, segs, stone)
    #    Continuous horizontal stone string-course between Tier 1 & Tier 2 (z = 8.4..9.8 m)
    _add_elliptical_shell(mesh, A_OUT - 1.7, B_OUT - 1.7, A_OUT + 0.35, B_OUT + 0.35, 8.4, 9.8, segs, stone_warm)
    #    Low stylobate lip at the outer-ring base, kept inside the OSM envelope
    _add_elliptical_annulus(mesh, A_OUT + 0.55, B_OUT + 0.55, 0.0,
                            A_OUT + 0.55, B_OUT + 0.55, 0.55, segs, stone)
    _add_elliptical_annulus(mesh, A_OUT + 0.55, B_OUT + 0.55, 0.55,
                            A_OUT + 0.02, B_OUT + 0.02, 0.55, segs,
                            stone_warm)
    #    Upper brick-and-stone spandrel frieze (z = 16.4..18.2 m, ref_5.jpg!)
    _add_elliptical_shell(mesh, A_OUT - 1.7, B_OUT - 1.7, A_OUT + 0.15, B_OUT + 0.15, 16.4, 18.2, segs, brick_roman)

    #    72 (LOD0) / 36 (LOD1) limestone piers with travertine pilasters,
    #    masonry joints and the two-tier dark Roman gallery bays.
    if lod < 2:
        n_arches = 72 if lod == 0 else 36
        da = math.tau / n_arches
        for i in range(n_arches):
            a0 = i * da
            _build_arc_wall_segment(mesh, a0, a0 + da * 0.40, A_OUT - 1.6,
                                    B_OUT - 1.6, A_OUT + 0.05,
                                    B_OUT + 0.05, 0.0, 8.5, stone)
            _build_arc_wall_segment(mesh, a0, a0 + da * 0.40, A_OUT - 1.6,
                                    B_OUT - 1.6, A_OUT + 0.05,
                                    B_OUT + 0.05, 9.7, 16.5, stone_warm)
            if lod == 0:
                # proud travertine pilaster and its two capitals
                _build_arc_wall_segment(mesh, a0 + da * .08, a0 + da * .32,
                                        A_OUT - .55, B_OUT - .55,
                                        A_OUT + .12, B_OUT + .12, .5, 16.1,
                                        travertine)
                for z in (8.15, 16.1):
                    _build_arc_wall_segment(mesh, a0, a0 + da * 0.42,
                                            A_OUT - .2, B_OUT - .2,
                                            A_OUT + .18, B_OUT + .18, z, z + .42,
                                            travertine)
        # horizontal weathered joint bands around the whole ring
        for z in (4.2, 12.2):
            _add_elliptical_shell(mesh, A_OUT - .05, B_OUT - .05,
                                  A_OUT + .10, B_OUT + .10, z, z + .16, segs,
                                  joint)
    else:
        _add_elliptical_shell(mesh, A_OUT - 1.6, B_OUT - 1.6, A_OUT, B_OUT, 0.0, 18.2, segs, stone)

    # 4. Surviving Four-Bay Three-Storey 'Ala' Outer Ring Fragment (z = 0..30.6 m)
    _build_ala_fragment(mesh, lod, stone, stone_warm, travertine, brick_roman,
                        dark, iron, footing)


if __name__ == "__main__":
    export("arena-di-verona", SIZE, build, grade=(0.0, 0.0))
