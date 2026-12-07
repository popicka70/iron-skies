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


def _ell_pt(a, b, ang, z):
    return (a * math.cos(ang), b * math.sin(ang), z)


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


def _build_ala_fragment(m, lod, stone, stone_warm, brick_roman, dark, footing):
    """Surviving four-bay, three-storey 'Ala' outer ring fragment (z = 0..30.6 m)
    along OSM parametric angle 135.8..157.5 deg on the 152 x 123 m original outer ellipse."""
    # Convert OSM geometric angles (135.8..157.5 deg) to parametric ellipse angles!
    # For x = A*cos(t), y = B*sin(t): tan(t) = (A/B) * tan(geom_ang)
    def geom_to_param(deg):
        r = math.radians(deg)
        return math.atan2(math.sin(r) / B_ALA, math.cos(r) / A_ALA)

    t0 = geom_to_param(135.8)
    t1 = geom_to_param(157.5)
    n_bays = 4
    dt = (t1 - t0) / n_bays
    a_in, b_in = A_ALA - 3.0, B_ALA - 3.0

    # Deep below-grade footings under the 4-bay Ala arc
    for k in range(n_bays):
        _build_arc_wall_segment(m, t0 + k * dt, t0 + (k + 1) * dt, a_in, b_in, A_ALA, B_ALA, BASE, 0.0, footing)

    # 5 massive radial limestone piers defining the 4 open Roman bays (3 storeys tall!)
    # Piers rise to z = 29.8 m (outer end bay tapers slightly like the real ruined Ala in ref_0/ref_5!)
    pier_frac = 0.34
    for p in range(n_bays + 1):
        tc = t0 + p * dt
        pa0 = max(t0, tc - dt * pier_frac * 0.5)
        pa1 = min(t1, tc + dt * pier_frac * 0.5)
        z_pier_top = 29.8 if p in (1, 2, 3) else 28.6
        # Three distinct rusticated tiers of the Ala piers
        _build_arc_wall_segment(m, pa0, pa1, a_in, b_in, A_ALA, B_ALA, 0.0, 9.4, stone)
        _build_arc_wall_segment(m, pa0, pa1, a_in, b_in, A_ALA, B_ALA, 9.4, 19.0, stone_warm)
        _build_arc_wall_segment(m, pa0, pa1, a_in, b_in, A_ALA, B_ALA, 19.0, z_pier_top, stone)
        # Radial flying-arch buttress tying Ala piers back to surviving inner ring (z = 0..17.5 m)
        _build_arc_wall_segment(m, pa0, pa1, A_OUT - 1.5, B_OUT - 1.5, a_in + 0.3, b_in + 0.3, 0.0, 17.0, brick_roman)

    # Horizontal string-course cornices & arched spandrel lintels spanning the 4 bays!
    # Leaves ALL 3 tiers of the 4 bays genuinely OPEN to the sky (matching ref_0.jpg & ref_5.jpg!)
    for k in range(n_bays):
        ba0 = t0 + (k + pier_frac * 0.5) * dt
        ba1 = t0 + (k + 1.0 - pier_frac * 0.5) * dt
        # Tier 1 lintel + cornice (z = 7.4..9.8 m)
        _build_arc_wall_segment(m, ba0, ba1, a_in, b_in, A_ALA + 0.35, B_ALA + 0.35, 7.6, 9.8, stone_warm)
        # Tier 2 lintel + cornice (z = 17.0..19.4 m)
        _build_arc_wall_segment(m, ba0, ba1, a_in, b_in, A_ALA + 0.35, B_ALA + 0.35, 17.2, 19.4, stone)
        # Tier 3 top attic spandrel + cornice (z = 26.8..30.2 m; bay 0 & 3 stepped slightly lower like ruin)
        z_top = 30.6 if k in (1, 2) else 29.5
        _build_arc_wall_segment(m, ba0, ba1, a_in, b_in, A_ALA + 0.25, B_ALA + 0.25, 26.8, z_top, stone_warm)
        if lod == 0:
            # Stepped arch haunches on each bay so arches read curved, not flat rectangular
            for z_arch in (7.6, 17.2, 26.8):
                _build_arc_wall_segment(m, ba0, ba0 + (ba1 - ba0) * 0.22, a_in, b_in, A_ALA, B_ALA, z_arch - 1.4, z_arch, stone)
                _build_arc_wall_segment(m, ba1 - (ba1 - ba0) * 0.22, ba1, a_in, b_in, A_ALA, B_ALA, z_arch - 1.4, z_arch, stone)


def build(mesh, lod):
    # Weathered Valpolicella pinkish-buff limestone + Roman brick-tufa upper spandrels +
    # bare 1944 dusty earth arena floor (tuned for Godot noon sun; CC BY 2.0 Arena di Verona 5).
    stone = material("Verona Valpolicella limestone", (0.31, 0.245, 0.185), 0.90)
    stone_warm = material("Weathered warm Roman limestone", (0.26, 0.195, 0.142), 0.92)
    cavea_step = material("Cavea limestone seating", (0.29, 0.235, 0.180), 0.91)
    cavea_riser = material("Cavea shaded risers", (0.19, 0.155, 0.120), 0.94)
    brick_roman = material("Roman brick-tufa spandrel", (0.23, 0.135, 0.085), 0.94)
    arena_floor = material("1944 bare Roman gravel floor", (0.24, 0.200, 0.155), 0.96)
    dark = material("Roman gallery arch shadow", (0.042, 0.038, 0.036), 0.98)
    footing = material("Below-grade Roman footings", (0.20, 0.19, 0.16), 0.98)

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
    z_c0, z_c1 = 2.4, 18.4
    for k in range(n_tiers):
        t0, t1 = k / n_tiers, (k + 1) / n_tiers
        aa0 = A_ARENA + (A_RIM_IN - A_ARENA) * t0
        bb0 = B_ARENA + (B_RIM_IN - B_ARENA) * t0
        aa1 = A_ARENA + (A_RIM_IN - A_ARENA) * t1
        bb1 = B_ARENA + (B_RIM_IN - B_ARENA) * t1
        zz0 = z_c0 + (z_c1 - z_c0) * t0
        zz1 = z_c0 + (z_c1 - z_c0) * t1
        # Flat seating tread (faces +Z)
        _add_elliptical_annulus(mesh, aa1, bb1, zz0, aa0, bb0, zz0, segs, cavea_step)
        # Vertical seating riser (faces inward toward arena centre)
        _add_elliptical_annulus(mesh, aa1, bb1, zz1, aa1, bb1, zz0, segs, cavea_riser)

    #    Dark Vomitoria portals around mid-cavea (visible in ref_0.jpg & ref_5.jpg)
    if lod < 2:
        n_vom = 16 if lod == 0 else 8
        for i in range(n_vom):
            ang = math.tau * (i + 0.5) / n_vom
            # Mid-bowl vomitorium portal flush with the stepped cavea slope (ref_0 & ref_5)
            va = A_ARENA + (A_RIM_IN - A_ARENA) * 0.54
            vb = B_ARENA + (B_RIM_IN - B_ARENA) * 0.54
            vz = z_c0 + (z_c1 - z_c0) * 0.54
            _build_arc_wall_segment(mesh, ang - 0.022, ang + 0.022, va - 1.1, vb - 1.1, va + 0.5, vb + 0.5, vz - 0.9, vz + 0.35, dark)

    # 3. Top Walkway Rim & Two-Storey Arched Roman Outer Ring (z = 0..18.6 m, ref_5.jpg!)
    #    Inner core dark recessed ambulatory wall stops cleanly at 18.0 m below the walkway!
    _add_elliptical_shell(mesh, A_RIM_IN, B_RIM_IN, A_OUT - 1.5, B_OUT - 1.5, 0.0, 18.0, segs, dark)
    #    Top paved walkway rim (z = 18.3..18.8 m)
    _add_elliptical_shell(mesh, A_RIM_IN, B_RIM_IN, A_OUT + 0.25, B_OUT + 0.25, 18.1, 18.7, segs, stone)
    #    Continuous horizontal stone string-course between Tier 1 & Tier 2 (z = 8.4..9.8 m)
    _add_elliptical_shell(mesh, A_OUT - 1.7, B_OUT - 1.7, A_OUT + 0.35, B_OUT + 0.35, 8.4, 9.8, segs, stone_warm)
    #    Upper brick-and-stone spandrel frieze (z = 16.4..18.2 m, ref_5.jpg!)
    _add_elliptical_shell(mesh, A_OUT - 1.7, B_OUT - 1.7, A_OUT + 0.15, B_OUT + 0.15, 16.4, 18.2, segs, brick_roman)

    #    72 (LOD0) / 36 (LOD1) limestone arch piers framing the two-tier dark Roman gallery bays!
    if lod < 2:
        n_arches = 72 if lod == 0 else 36
        da = math.tau / n_arches
        for i in range(n_arches):
            a0 = i * da
            # Pier occupies 36% of bay angle -> crisp open dark Roman arches between piers!
            _build_arc_wall_segment(mesh, a0, a0 + da * 0.38, A_OUT - 1.6, B_OUT - 1.6, A_OUT + 0.15, B_OUT + 0.15, 0.0, 8.5, stone)
            _build_arc_wall_segment(mesh, a0, a0 + da * 0.38, A_OUT - 1.6, B_OUT - 1.6, A_OUT + 0.15, B_OUT + 0.15, 9.7, 16.5, stone_warm)
    else:
        _add_elliptical_shell(mesh, A_OUT - 1.6, B_OUT - 1.6, A_OUT, B_OUT, 0.0, 18.2, segs, stone)

    # 4. Surviving Four-Bay Three-Storey 'Ala' Outer Ring Fragment (z = 0..30.6 m, ref_0 & ref_5!)
    _build_ala_fragment(mesh, lod, stone, stone_warm, brick_roman, dark, footing)


if __name__ == "__main__":
    export("arena-di-verona", SIZE, build, grade=(0.0, 0.0))
