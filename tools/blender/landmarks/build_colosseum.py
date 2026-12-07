"""Colosseum (Flavian Amphitheatre / Colosseo), Rome — mid-1944 state (spec 0010, italy-central-south-1944).

Built 70-80 AD under Vespasian and Titus (original outer ellipse 189 x 156 m,
48.5 m high; 80 radial arched bays in 3 open travertine tiers + solid attic
storey with pilasters and windows). Earthquakes and medieval quarrying removed
the south outer ring, leaving the iconic 48.5 m four-storey outer shell along
the north arc (parametric angle 4.6..173.1 deg, braced at its east and west
ends by the Stern 1807 and Valadier 1826 triangular brick buttresses) rising
above the complete 33.5 m three-storey inner travertine/brick concentric ring
and sloped radial cavea vaults.

Mid-1944 state:
- Standing intact (Rome open city, liberated 4 June 1944).
- The elliptical subterranean brick-and-tufa hypogeum labyrinth inside the
  86 x 54 m arena floor was completely OPEN to the sky in 1944 (fully exposed
  after 1938-39 excavations; the modern partial wooden arena deck dates to
  2000 and is omitted).

Terrain height source note:
- Runtime europe-1944 uses 50 m ``apennines-north-1944``. Across relation/
  1834818, heights span 23.92..31.77 m MSL (7.85 m relief rising toward Colle
  Oppio on the NE; centre 26.26 m). Uses ``ground_fit = "max_skirt"`` with
  deep weathered travertine/earth footings (BASE = -10.0 m) so the ground-floor
  Doric arcade stays unburied all around the ellipse.

OSM anchor: relation/1834818 in pinned centro-261204.osm.pbf (20,113.3 m2,
oriented envelope 173.694 x 151.183 m, heading 72.2839 deg). Because the
missing south outer wall shifts the minimum rotated rectangle, the true
189 x 156 m ellipse sits centred at (-6.73, -5.96) m rotated -27.76 deg inside
the MRR frame (true major axis ~100 deg ESE), cross-checked directly against
building:part relations 1834827 (48.5 m outer wall), 1834828 (36 m inner ring)
and 1834825 (12 m lower cavea). Strictly non-folding concentric elliptical
annuli throughout.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_colosseum.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (173.694, 151.183)
BASE = -10.0

# Exact ellipse centre & rotation inside relation/1834818 MRR frame (verified from rel/1834828)
CX, CY = -6.73, -5.96
THETA = math.radians(-27.76)
CT, ST = math.cos(THETA), math.sin(THETA)

# Concentric semi-axes (metres, strictly monotonic: ARENA < CAVEA_IN < MID < OUT -> non-folding!)
A_ARENA, B_ARENA = 43.0, 27.0       # 86 x 54 m arena & hypogeum pit
A_PODIUM, B_PODIUM = 45.5, 29.5     # Podium wall top
A_CAVEA_TOP, B_CAVEA_TOP = 76.5, 60.0  # Top of inner cavea slope
A_MID_IN, B_MID_IN = 77.5, 61.0     # Inner face of complete 33.5 m inner ring
A_MID_OUT, B_MID_OUT = 82.9, 66.0   # Outer face of complete 33.5 m inner ring (165.8 x 132.0 m)
A_OUT_IN, B_OUT_IN = 91.2, 74.4     # Inner face of surviving 48.5 m north outer wall
A_OUT_OUT, B_OUT_OUT = 95.0, 78.2   # Outer face of surviving 48.5 m north outer wall (190 x 156.4 m)

# Surviving 48.5 m outer wall angular span (parametric angle, exact from relation/1834827!)
ANG_OUT_0 = math.radians(4.6)
ANG_OUT_1 = math.radians(173.1)


def _ell_pt(a, b, ang, z):
    u = a * math.cos(ang)
    v = b * math.sin(ang)
    return (CX + u * CT - v * ST, CY + u * ST + v * CT, z)


def _add_ell_annulus(m, a0, b0, z0, a1, b1, z1, segs, mat, *, smooth=False):
    """Non-folding closed elliptical annulus from (a0,b0,z0) to (a1,b1,z1)."""
    start = len(m.verts)
    for i in range(segs):
        ang = math.tau * i / segs
        m.verts.append(_ell_pt(a0, b0, ang, z0))
    for i in range(segs):
        ang = math.tau * i / segs
        m.verts.append(_ell_pt(a1, b1, ang, z1))
    faces = [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i) for i in range(segs)]
    m.add_faces(start, faces, mat, smooth=smooth)


def _add_ell_shell(m, a_in, b_in, a_out, b_out, z_bot, z_top, segs, mat):
    """Closed hollow elliptical ring wall (non-folding)."""
    _add_ell_annulus(m, a_out, b_out, z_bot, a_out, b_out, z_top, segs, mat)
    _add_ell_annulus(m, a_in, b_in, z_top, a_in, b_in, z_bot, segs, mat)
    _add_ell_annulus(m, a_out, b_out, z_top, a_in, b_in, z_top, segs, mat)
    _add_ell_annulus(m, a_in, b_in, z_bot, a_out, b_out, z_bot, segs, mat)


def _arc_wedge(m, a0, a1, ai, bi, ao, bo, z0, z1, mat):
    """Curved radial wedge prism between parametric angles a0..a1."""
    lo = [
        _ell_pt(ao, bo, a0, z0), _ell_pt(ao, bo, a1, z0),
        _ell_pt(ai, bi, a1, z0), _ell_pt(ai, bi, a0, z0),
    ]
    hi = [(p[0], p[1], z1) for p in lo]
    m.prism(lo, hi, mat)


def _build_hypogeum(m, lod, brick, brick_dark, earth):
    """Exposed mid-1944 elliptical subterranean brick hypogeum labyrinth (col_hypogeum_cc0.jpg)."""
    segs = (48, 32, 18)[lod]
    # Recessed dark earth floor of subterranean hypogeum (z = -3.8 m) + footings to BASE
    lo = [_ell_pt(A_ARENA + 1.0, B_ARENA + 1.0, math.tau * i / segs, BASE) for i in range(segs)]
    hi = [_ell_pt(A_ARENA + 1.0, B_ARENA + 1.0, math.tau * i / segs, -3.6) for i in range(segs)]
    m.prism(lo, hi, earth)

    # Concentric ruined elliptical brick walls inside the hypogeum (non-folding!)
    for frac, h_wall in ((0.88, 0.3), (0.72, 0.1), (0.54, -0.1)):
        ai, bi = A_ARENA * frac - 1.1, B_ARENA * frac - 1.1
        ao, bo = A_ARENA * frac + 1.1, B_ARENA * frac + 1.1
        _add_ell_shell(m, ai, bi, ao, bo, -3.8, h_wall, segs, brick)

    # Parallel longitudinal axial service corridors along the central ellipse axis (col_hypogeum_cc0.jpg!)
    if lod < 2:
        for dv in (-11.0, -6.2, -2.0, 2.0, 6.2, 11.0):
            # Chord half-length inside inner ellipse
            ratio = (dv / (B_ARENA * 0.80)) ** 2
            if ratio >= 0.92:
                continue
            half_u = A_ARENA * 0.78 * math.sqrt(1.0 - ratio)
            n_seg = 6 if lod == 0 else 3
            for k in range(n_seg):
                u0 = -half_u + 2.0 * half_u * k / n_seg
                u1 = -half_u + 2.0 * half_u * (k + 0.82) / n_seg
                hw = 0.65
                zt = -0.2 + 0.55 * math.sin(k * 1.7 + dv)
                pts = [
                    (CX + u0 * CT - (dv - hw) * ST, CY + u0 * ST + (dv - hw) * CT),
                    (CX + u1 * CT - (dv - hw) * ST, CY + u1 * ST + (dv - hw) * CT),
                    (CX + u1 * CT - (dv + hw) * ST, CY + u1 * ST + (dv + hw) * CT),
                    (CX + u0 * CT - (dv + hw) * ST, CY + u0 * ST + (dv + hw) * CT),
                ]
                m.prism([(x, y, -3.8) for x, y in pts], [(x, y, zt) for x, y in pts],
                        brick if k % 2 == 0 else brick_dark)


def _build_outer_north_wall(m, lod, trav, trav_warm, trim, brick_but, dark, footing):
    """Surviving 48.5 m four-storey travertine outer shell along north arc (4.6..173.1 deg)
    with 3 open arched tiers, solid windowed 4th attic, and Stern/Valadier brick buttresses."""
    n_bays = (36, 24, 14)[lod]
    da = (ANG_OUT_1 - ANG_OUT_0) / n_bays
    pier_frac = 0.36

    # 1. Deep footings & continuous ground plinth under the surviving north outer arc
    for k in range(n_bays):
        a0 = ANG_OUT_0 + k * da
        a1 = ANG_OUT_0 + (k + 1) * da
        _arc_wedge(m, a0, a1, A_OUT_IN - 0.5, B_OUT_IN - 0.5, A_OUT_OUT + 0.6, B_OUT_OUT + 0.6, BASE, 0.8, footing)
        # Ambulatory radial tie floor slab connecting outer ring to complete inner ring
        _arc_wedge(m, a0, a1, A_MID_OUT - 0.5, B_MID_OUT - 0.5, A_OUT_IN + 0.4, B_OUT_IN + 0.4, BASE, 0.4, footing)

    # 2. THREE OPEN ARCHED TRAVERTINE TIERS (Ground Doric 0.8..11.2, 2nd Ionic 11.2..23.0,
    #    3rd Corinthian 23.0..34.8 m) — genuinely open arches letting sky & shadow read through!
    tier_bands = [
        (0.8, 9.6, 11.2, trav),       # Ground Doric arches + entablature
        (11.2, 21.4, 23.0, trav_warm), # 2nd Ionic arches + entablature
        (23.0, 33.2, 34.8, trav),      # 3rd Corinthian arches + entablature
    ]
    for z_bot, z_spandrel, z_top, t_mat in tier_bands:
        # Piers
        for p in range(n_bays + 1):
            ac = ANG_OUT_0 + p * da
            pa0 = max(ANG_OUT_0, ac - da * pier_frac * 0.5)
            pa1 = min(ANG_OUT_1, ac + da * pier_frac * 0.5)
            _arc_wedge(m, pa0, pa1, A_OUT_IN, B_OUT_IN, A_OUT_OUT, B_OUT_OUT, z_bot, z_spandrel, t_mat)
            # Radial vaulted bridge pier tying outer wall back to inner ring (every 2nd pier on LOD0/1)
            if lod < 2 and p % 2 == 0:
                _arc_wedge(m, pa0, pa1, A_MID_OUT - 0.5, B_MID_OUT - 0.5, A_OUT_IN + 0.3, B_OUT_IN + 0.3,
                           z_bot, z_spandrel - 1.2, trav_warm)
        # Continuous arched spandrel & bold projecting horizontal entablature cornice
        for k in range(n_bays):
            a0 = ANG_OUT_0 + k * da
            a1 = ANG_OUT_0 + (k + 1) * da
            _arc_wedge(m, a0, a1, A_OUT_IN - 0.2, B_OUT_IN - 0.2, A_OUT_OUT + 0.7, B_OUT_OUT + 0.7,
                       z_spandrel, z_top, trim)
            # Stepped arch haunches on LOD0 so every bay reads semicircularly arched (col_ext_cc0.jpg!)
            if lod == 0:
                ba0 = a0 + da * pier_frac * 0.5
                ba1 = a1 - da * pier_frac * 0.5
                bw = ba1 - ba0
                _arc_wedge(m, ba0, ba0 + bw * 0.24, A_OUT_IN, B_OUT_IN, A_OUT_OUT, B_OUT_OUT,
                           z_spandrel - 1.8, z_spandrel, t_mat)
                _arc_wedge(m, ba1 - bw * 0.24, ba1, A_OUT_IN, B_OUT_IN, A_OUT_OUT, B_OUT_OUT,
                           z_spandrel - 1.8, z_spandrel, t_mat)

    # 3. SOLID 4TH ATTIC STOREY (z = 34.8..48.5 m) with alternating square windows & notched crown!
    for k in range(n_bays):
        a0 = ANG_OUT_0 + k * da
        a1 = ANG_OUT_0 + (k + 1) * da
        # Slight authentic weathered crown notches matching col_north_cc0.jpg!
        z_crown = 48.5
        if k in (0, n_bays - 1):
            z_crown = 46.8
        elif k in (11, 12, 23):
            z_crown = 47.0
        _arc_wedge(m, a0, a1, A_OUT_IN + 0.3, B_OUT_IN + 0.3, A_OUT_OUT, B_OUT_OUT, 34.8, z_crown - 1.2, trav)
        _arc_wedge(m, a0, a1, A_OUT_IN, B_OUT_IN, A_OUT_OUT + 0.8, B_OUT_OUT + 0.8, z_crown - 1.2, z_crown, trim)
        # Rectangular dark attic windows in alternating bays (col_ext_cc0.jpg & col_north_cc0.jpg!)
        if lod < 2 and k % 2 == 1:
            wa0 = a0 + da * 0.26
            wa1 = a1 - da * 0.26
            _arc_wedge(m, wa0, wa1, A_OUT_OUT - 0.1, B_OUT_OUT - 0.1, A_OUT_OUT + 0.35, B_OUT_OUT + 0.35,
                       39.2, 43.4, dark)

    # 4. ICONIC STERN (1807, east end ANG_OUT_0) & VALADIER (1826, west end ANG_OUT_1)
    #    SLOPED TRIANGULAR BRICK BUTTRESSES bracing the broken ends of the outer wall (col_forum_cc0.jpg!)
    for a_end, direction in ((ANG_OUT_0, -1.0), (ANG_OUT_1, +1.0)):
        # 4 stepped brick buttress tiers sloping steeply down from 46 m to 0 m!
        for step_k, (z_lo, z_hi, span_mult) in enumerate([
            (0.0, 12.0, 1.55),
            (12.0, 24.0, 1.15),
            (24.0, 36.0, 0.78),
            (36.0, 46.2, 0.42),
        ]):
            ba0 = a_end
            ba1 = a_end + direction * da * span_mult
            lo_a, hi_a = min(ba0, ba1), max(ba0, ba1)
            _arc_wedge(m, lo_a, hi_a, A_OUT_IN - 0.4, B_OUT_IN - 0.4, A_OUT_OUT + 0.4, B_OUT_OUT + 0.4,
                       z_lo, z_hi, brick_but)


def build(m, lod):
    # Weathered Roman honey-grey travertine + warm brown-ochre Roman brick/tufa inner vaults
    # + brick-red Stern/Valadier buttresses (calibrated from col_ext_cc0.jpg, col_forum_cc0.jpg,
    # col_hypogeum_cc0.jpg; toned for noon sun so stone never blows out and brick never reads pink!).
    trav = material("Colosseum weathered travertine", (0.54, 0.49, 0.41), 0.88)
    trav_warm = material("Colosseum shaded travertine", (0.46, 0.41, 0.34), 0.90)
    trim = material("Colosseum travertine cornice", (0.60, 0.55, 0.46), 0.84)
    brick_roman = material("Roman brick and tufa vaults", (0.28, 0.16, 0.10), 0.94)
    brick_but = material("Stern and Valadier brick buttress", (0.31, 0.17, 0.10), 0.92)
    brick_dark = material("Hypogeum weathered brick", (0.26, 0.16, 0.11), 0.96)
    earth = material("Hypogeum earth and footings", (0.22, 0.20, 0.17), 0.98)
    dark = material("Roman arcade gallery shadow", (0.042, 0.038, 0.036), 0.98)
    footing = material("Below-grade travertine footings", (0.25, 0.23, 0.19), 0.98)

    segs = (72, 48, 24)[lod]

    # 1. Exposed Mid-1944 Subterranean Brick Hypogeum (inside 86 x 54 m arena, NO 2000 wood deck!)
    _build_hypogeum(m, lod, brick_roman, brick_dark, earth)

    # 2. Ring Footings beneath entire 360-degree inner amphitheatre structure
    _add_ell_shell(m, A_ARENA, B_ARENA, A_MID_OUT + 0.4, B_MID_OUT + 0.4, BASE, 0.0, segs, footing)

    # 3. Inner Arena Podium Wall (z = -3.6..4.5 m) & Monotonically Sloped Ruined Cavea Bowl (4.5..32.0 m)
    #    Strictly non-folding concentric elliptical shells + exposed radial Roman brick ribs!
    _add_ell_shell(m, A_ARENA, B_ARENA, A_PODIUM, B_PODIUM, -3.6, 4.8, segs, brick_roman)
    n_tiers = (8, 5, 3)[lod]
    for k in range(n_tiers):
        t0, t1 = k / n_tiers, (k + 1) / n_tiers
        aa0 = A_PODIUM + (A_CAVEA_TOP - A_PODIUM) * t0
        bb0 = B_PODIUM + (B_CAVEA_TOP - B_PODIUM) * t0
        aa1 = A_PODIUM + (A_CAVEA_TOP - A_PODIUM) * t1
        bb1 = B_PODIUM + (B_CAVEA_TOP - B_PODIUM) * t1
        zz0 = 4.6 + (31.5 - 4.6) * t0
        zz1 = 4.6 + (31.5 - 4.6) * t1
        # Sloped brick-concrete cavea deck (faces +Z/inward, strictly non-folding!)
        _add_ell_annulus(m, aa1, bb1, zz1, aa0, bb0, zz0, segs,
                         brick_roman if k % 2 == 0 else trav_warm)
        # Inner gallery step riser
        _add_ell_annulus(m, aa0, bb0, zz0 + 0.6, aa0, bb0, zz0 - 0.5, segs, brick_dark)

    # Exposed radial cavea brick walls sloping UPWARD along the ruined seating bowl (col_hypogeum_cc0.jpg!)
    if lod < 2:
        n_rad = 36 if lod == 0 else 18
        for i in range(n_rad):
            ang = math.tau * i / n_rad
            a0, a1 = ang - 0.011, ang + 0.011
            z_out_top = 29.5 if i % 2 == 0 else 26.5
            lo = [
                _ell_pt(A_CAVEA_TOP, B_CAVEA_TOP, a0, 12.0),
                _ell_pt(A_CAVEA_TOP, B_CAVEA_TOP, a1, 12.0),
                _ell_pt(A_PODIUM + 0.8, B_PODIUM + 0.8, a1, 3.5),
                _ell_pt(A_PODIUM + 0.8, B_PODIUM + 0.8, a0, 3.5),
            ]
            hi = [
                _ell_pt(A_CAVEA_TOP, B_CAVEA_TOP, a0, z_out_top),
                _ell_pt(A_CAVEA_TOP, B_CAVEA_TOP, a1, z_out_top),
                _ell_pt(A_PODIUM + 0.8, B_PODIUM + 0.8, a1, 6.8),
                _ell_pt(A_PODIUM + 0.8, B_PODIUM + 0.8, a0, 6.8),
            ]
            m.prism(lo, hi, brick_roman)

    # 4. COMPLETE 360-DEGREE INNER 3-STOREY ARCHED CONCENTRIC RING (z = 0..33.5 m, col_forum_cc0.jpg!)
    #    Visible directly from the south & west where the outer wall collapsed!
    #    Dark recessed ambulatory core behind piers
    _add_ell_shell(m, A_MID_IN, B_MID_IN, A_MID_OUT - 1.6, B_MID_OUT - 1.6, 0.0, 32.0, segs, dark)
    #    Three horizontal stone/brick string-courses & top rim (z = 10.6, 21.8, 33.5 m)
    _add_ell_shell(m, A_MID_IN - 0.3, B_MID_IN - 0.3, A_MID_OUT + 0.5, B_MID_OUT + 0.5, 9.8, 11.2, segs, trav_warm)
    _add_ell_shell(m, A_MID_IN - 0.3, B_MID_IN - 0.3, A_MID_OUT + 0.5, B_MID_OUT + 0.5, 21.0, 22.4, segs, trav)
    _add_ell_shell(m, A_MID_IN - 0.4, B_MID_IN - 0.4, A_MID_OUT + 0.4, B_MID_OUT + 0.4, 31.8, 33.8, segs, brick_roman)
    if lod < 2:
        n_mid_bays = 72 if lod == 0 else 36
        da_m = math.tau / n_mid_bays
        for i in range(n_mid_bays):
            a0 = i * da_m
            _arc_wedge(m, a0, a0 + da_m * 0.40, A_MID_OUT - 1.8, B_MID_OUT - 1.8,
                       A_MID_OUT + 0.2, B_MID_OUT + 0.2, 0.0, 10.0, trav)
            _arc_wedge(m, a0, a0 + da_m * 0.40, A_MID_OUT - 1.8, B_MID_OUT - 1.8,
                       A_MID_OUT + 0.2, B_MID_OUT + 0.2, 11.0, 21.2, trav_warm)
            _arc_wedge(m, a0, a0 + da_m * 0.40, A_MID_OUT - 1.8, B_MID_OUT - 1.8,
                       A_MID_OUT + 0.2, B_MID_OUT + 0.2, 22.2, 32.0, brick_roman)
    else:
        _add_ell_shell(m, A_MID_OUT - 1.8, B_MID_OUT - 1.8, A_MID_OUT, B_MID_OUT, 0.0, 32.0, segs, trav_warm)

    # 5. SURVIVING 48.5 m FOUR-STOREY NORTH OUTER RING + STERN & VALADIER BUTTRESSES!
    _build_outer_north_wall(m, lod, trav, trav_warm, trim, brick_but, dark, footing)


if __name__ == "__main__":
    export("colosseum", SIZE, build, grade=(CX, CY))
