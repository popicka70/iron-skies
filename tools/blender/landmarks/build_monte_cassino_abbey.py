"""Abbey of Monte Cassino — mid-1944 RUINED state (spec 0010, italy-central-south-1944).

Founded 529 AD by St Benedict atop the 516 m rocky summit of Monte Cassino
overlooking Cassino and the Liri Valley; rebuilt in the 16th-18th centuries as
a massive fortified courtyard monastery (218 x 136 m) around the Bramante,
Benefattori and Entrance cloisters and the Baroque Basilica.

Mid-1944 state (DESTROYED 15 February 1944, captured 18 May 1944):
- Bombed into a colossal limestone ruin by Allied heavy and medium bombers on
  15 February 1944, then shelled and fought over until Polish II Corps took the
  summit on 18 May 1944. Modeled strictly in its mid-1944 ruined state, NOT the
  post-war 1948-64 reconstruction.
- Verified from cited 1944-45 Public Domain photographs (IWM NA15141 of 19 May
  1944, IWM C4363 oblique aerial, IWM TR1798/TR1799 May 1944 colour, NAC
  24-578-1 from the Polish War Cemetery):
  * The four-storey SW bastion corner block (Torre di San Benedetto / west
    entrance corner, -X/-Y) stood up to 27.4 m as a massive roofless stone
    fortress shell with 3-4 rows of deeply recessed blown-out windows, broken
    stepped parapets, dark vertical rain/blast streaks, a vaulted lower portal,
    and a sheer stepped collapse on its east return.
  * The long south-west / south facade stood only in jagged sections: a lower
    breached west stub ending in a gaping open arch, a ~48 m central breach
    obliterated down into cascading pale crushed-limestone rubble avalanches,
    and the shattered SE 5-arch loggia wing with five tall dark semicircular
    arches under a rugged broken spandrel wall.
  * The Baroque Basilica (way/169463073, +X east-northeast wing) lost its dome
    and roof completely, reduced to separate jagged nave/transept/apse wall
    fragments pierced by blown-out arched openings, two towering jagged crossing
    pier fangs (25.8 m and 23.6 m) with fractured arch springings, and huge
    crushed-limestone rubble heaps filling the nave.
  * The inner cloisters (Bramante, Benefattori, Entrance) and north/west/east
    ranges collapsed into stepped broken wall stumps of wildly varying heights,
    surviving cloister arcade stubs, dark cratered voids, and broad lumpy
    crushed-limestone rubble fields littered with tumbled masonry slabs and
    charred timbers.
  * Below grade, the steep Apennine summit cliff transitions organically from
    weathered buttressed retaining masonry (~10-12 m, dark-streaked and broken
    at the breaches) through craggy karst limestone rock ledges, a stepped lower
    terrace wall, diagonal pale-limestone talus scree fans pouring OVER the
    breached rim down the slope, and a darkened scorched-earth/olive-scrub base
    collar hugging the sampled apennines-south-1944 hillside.

Terrain height source note:
- Runtime europe-1944 places the 50 m Apennines mountain patch
  apennines-south-1944 ON TOP of europe-30m-tiles-1944. Across the 218 x 136 m
  perimeter, apennines-south-1944 spans 470.43..520.31 m MSL (49.9 m relief).
- Uses ``ground_fit = "max_skirt"`` (seating z=0 at the 520.31 m summit); the
  layered cliff/terrace/scree/scrub skirt follows the exact sampled terrain grid
  to BASE = -54.0 m and flares cleanly outside OUTER_RING to hide
  BuildLandmarkSkirt with zero Z-fighting.

OSM anchor: relation/1148151 in pinned centro-261204.osm.pbf (21,505.1 m2,
oriented envelope 217.718 x 136.410 m, heading 58.8636 deg: +X ENE toward the
shattered Basilica & eastern bastion, -X WSW toward the standing SW corner
bastion, +Y NNW toward the Polish Cemetery ridge, -Y SSE overlooking Cassino
and the Liri Valley).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_monte_cassino_abbey.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (217.718, 136.410)
BASE = -54.0  # Deep safety floor for 49.9 m apennines-south-1944 summit relief

# Exact outer perimeter from relation/1148151 in local mesh metres (+X ENE 58.86 deg, +Y NNW)
OUTER_RING = [
    (-100.84, 68.20), (-102.31, 31.22), (-106.21, 31.17), (-107.38, 3.43),
    (-104.50, 2.83), (-108.86, -59.74), (-99.76, -64.01), (-100.93, -61.52),
    (-71.21, -68.21), (-67.00, -46.61), (-59.00, -46.45), (-51.86, -46.30),
    (73.75, -43.67), (108.86, 36.38), (46.37, 56.28), (-0.34, 55.18),
    (-0.29, 68.20), (-37.98, 67.42), (-38.48, 60.91), (-42.54, 60.58),
    (-41.78, 67.29),
]

# Pre-sampled apennines-south-1944 terrain heights relative to StructureStreamer's
# max_skirt grade plane (520.31 m MSL) in local mesh metres (9x9 grid, 30x20 m step).
_TX = (-120.0, -90.0, -60.0, -30.0, 0.0, 30.0, 60.0, 90.0, 120.0)
_TY = (-80.0, -60.0, -40.0, -20.0, 0.0, 20.0, 40.0, 60.0, 80.0)
_TGZ = (
    (-36.3, -41.7, -47.7, -53.2, -56.7, -58.7, -62.6, -70.0, -82.5),
    (-32.2, -34.8, -39.7, -45.7, -47.2, -48.9, -53.5, -61.7, -74.9),
    (-27.2, -29.1, -31.6, -34.9, -36.9, -38.8, -44.2, -53.7, -66.6),
    (-23.6, -24.0, -22.0, -24.5, -26.0, -29.1, -34.2, -44.6, -59.0),
    (-22.5, -18.3, -15.4, -14.5, -16.3, -18.6, -24.3, -36.8, -52.4),
    (-21.1, -13.5, -10.0, -7.1, -7.9, -7.4, -17.7, -29.5, -45.5),
    (-20.3, -11.9, -7.1, -2.6, -0.7, -3.2, -12.1, -22.7, -39.9),
    (-20.6, -12.5, -4.8, -0.2, -0.3, -2.3, -6.7, -21.2, -36.0),
    (-23.1, -13.7, -4.9, -3.7, -1.4, -2.3, -8.3, -22.2, -33.0),
)


def _terrain_z(x: float, y: float) -> float:
    """Bilinearly interpolated local ground elevation from apennines-south-1944."""
    fx = max(0.0, min(7.9999, (x - _TX[0]) / 30.0))
    fy = max(0.0, min(7.9999, (y - _TY[0]) / 20.0))
    ix, iy = int(fx), int(fy)
    tx, ty = fx - ix, fy - iy
    v00 = _TGZ[iy][ix]
    v10 = _TGZ[iy][ix + 1]
    v01 = _TGZ[iy + 1][ix]
    v11 = _TGZ[iy + 1][ix + 1]
    return (v00 * (1.0 - tx) + v10 * tx) * (1.0 - ty) + (v01 * (1.0 - tx) + v11 * tx) * ty


def _h01(a: float, b: float = 0.0, c: float = 0.0) -> float:
    """Deterministic pseudo-random float in [0, 1)."""
    v = math.sin(a * 12.9898 + b * 78.233 + c * 37.719) * 43758.5453
    return v - math.floor(v)


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _poly_prism(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _oriented_prism(m, lo, hi, mat):
    """Emit a prism ensuring CCW base polygon in XY so outward normals never invert."""
    area2 = sum(
        lo[i][0] * lo[(i + 1) % len(lo)][1] - lo[(i + 1) % len(lo)][0] * lo[i][1]
        for i in range(len(lo))
    )
    if area2 < 0:
        lo = list(reversed(lo))
        hi = list(reversed(hi))
    m.prism(lo, hi, mat)


def _tilted_slab(m, cx, cy, cz, w, d, h, yaw, tilt_x, tilt_y, mat):
    """Angular tumbled limestone block or fractured wall slab tilted in 3D."""
    cyw, syw = math.cos(yaw), math.sin(yaw)
    hw, hd, hh = w * 0.5, d * 0.5, h * 0.5
    lo, hi = [], []
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        lx, ly = sx * hw, sy * hd
        rx = lx * cyw - ly * syw
        ry = lx * syw + ly * cyw
        dz = lx * tilt_x + ly * tilt_y
        lo.append((cx + rx, cy + ry, cz - hh + dz))
        hi.append((cx + rx * 0.90, cy + ry * 0.90, cz + hh + dz))
    _oriented_prism(m, lo, hi, mat)


def _profile_h(profile, t: float) -> float:
    """Piecewise-linear height from list of (t, h) control points."""
    if t <= profile[0][0]:
        return profile[0][1]
    for i in range(len(profile) - 1):
        t0, h0 = profile[i]
        t1, h1 = profile[i + 1]
        if t <= t1:
            dt = t1 - t0
            if dt < 1e-6:
                return h1
            f = (t - t0) / dt
            return h0 * (1.0 - f) + h1 * f
    return profile[-1][1]


def _clip_segment(s0, s1, h0, h1, z_bot, z_cap):
    """Clip a wall span [s0, s1] with top heights [h0, h1] against floor z_bot
    and ceiling z_cap so diagonal broken walls terminate cleanly with zero
    floating horizontal shelves or whiskers!
    """
    if max(h0, h1) <= z_bot + 0.08:
        return None
    cs0, cs1 = s0, s1
    ch0, ch1 = h0, h1
    if ch0 < z_bot and ch1 > z_bot:
        f = (z_bot - ch0) / max(1e-6, ch1 - ch0)
        cs0 = s0 + (s1 - s0) * f
        ch0 = z_bot + 0.06
    elif ch1 < z_bot and ch0 > z_bot:
        f = (z_bot - ch0) / min(-1e-6, ch1 - ch0)
        cs1 = s0 + (s1 - s0) * f
        ch1 = z_bot + 0.06
    if cs1 - cs0 < 0.08:
        return None
    top0 = min(z_cap, ch0)
    top1 = min(z_cap, ch1)
    if max(top0, top1) <= z_bot + 0.08:
        return None
    return (cs0, cs1, max(z_bot + 0.06, top0), max(z_bot + 0.06, top1))


def _stepped_wall(m, x0, y0, x1, y1, thickness, z_base, profile, mat,
                  streak_mat=None, pale_mat=None, seed=0.0):
    """Broken masonry wall following a (t, h) profile with sheer steps and ragged
    slopes (clipped cleanly against z_base; zero floating fins).
    """
    dx, dy = x1 - x0, y1 - y0
    length = max(1e-6, math.hypot(dx, dy))
    ux, uy = dx / length, dy / length
    nx, ny = -dy / length * (thickness * 0.5), dx / length * (thickness * 0.5)
    for i in range(len(profile) - 1):
        t0, h0 = profile[i]
        t1, h1 = profile[i + 1]
        if t1 - t0 < 1e-5:
            continue
        clipped = _clip_segment(t0 * length, t1 * length, h0, h1, z_base, 1e6)
        if clipped is None:
            continue
        cs0, cs1, top0, top1 = clipped
        ax, ay = x0 + ux * cs0, y0 + uy * cs0
        bx, by = x0 + ux * cs1, y0 + uy * cs1
        seg_mat = mat
        r = _h01(i + 1.7, seed, length)
        if streak_mat and r < 0.16:
            seg_mat = streak_mat
        elif pale_mat and r > 0.74:
            seg_mat = pale_mat
        lo = [
            (ax - nx, ay - ny, z_base), (bx - nx, by - ny, z_base),
            (bx + nx, by + ny, z_base), (ax + nx, ay + ny, z_base),
        ]
        hi = [
            (ax - nx, ay - ny, top0), (bx - nx, by - ny, top1),
            (bx + nx, by + ny, top1), (ax + nx, ay + ny, top0),
        ]
        _oriented_prism(m, lo, hi, seg_mat)


def _pierced_ruin_wall(m, x0, y0, x1, y1, thick, z_base, profile,
                       out_nx, out_ny, window_zs, n_bays, w_win, h_win,
                       mats, lod, *, base_mat="stone_warm", seed=1.0,
                       add_streaks=True, add_trim=True):
    """True 3D ruined masonry wall with properly oriented outward normals,
    chunky solid piers, deeply recessed blown-out windows, non-floating stone
    frames, sky-notched blown-out top windows, and subtle rain/blast streaks.
    """
    dx, dy = x1 - x0, y1 - y0
    length = max(1e-6, math.hypot(dx, dy))
    ux, uy = dx / length, dy / length
    half_t = thick * 0.5
    wall_mat = mats[base_mat]
    alt_mat = mats["stone_pale"] if base_mat == "stone_warm" else mats["stone_warm"]

    def _seg_prism(s0, s1, n_lo, n_hi, z0_l, z0_r, z1_l, z1_r, mat):
        if s1 <= s0 + 0.04:
            return
        if z1_l <= z0_l + 0.05 and z1_r <= z0_r + 0.05:
            return
        ax, ay = x0 + ux * s0, y0 + uy * s0
        bx, by = x0 + ux * s1, y0 + uy * s1
        lo = [
            (ax + out_nx * n_lo, ay + out_ny * n_lo, z0_l),
            (bx + out_nx * n_lo, by + out_ny * n_lo, z0_r),
            (bx + out_nx * n_hi, by + out_ny * n_hi, z0_r),
            (ax + out_nx * n_hi, ay + out_ny * n_hi, z0_l),
        ]
        hi = [
            (ax + out_nx * n_lo, ay + out_ny * n_lo, max(z0_l + 0.06, z1_l)),
            (bx + out_nx * n_lo, by + out_ny * n_lo, max(z0_r + 0.06, z1_r)),
            (bx + out_nx * n_hi, by + out_ny * n_hi, max(z0_r + 0.06, z1_r)),
            (ax + out_nx * n_hi, ay + out_ny * n_hi, max(z0_l + 0.06, z1_l)),
        ]
        _oriented_prism(m, lo, hi, mat)

    def _clipped_band(s0, s1, h0, h1, z_lo, z_cap, mat):
        clipped = _clip_segment(s0, s1, h0, h1, z_lo, z_cap)
        if clipped is None:
            return
        cs0, cs1, top0, top1 = clipped
        _seg_prism(cs0, cs1, -half_t, half_t, z_lo, z_lo, top0, top1, mat)

    # LOD2: stepped silhouette + dark window voids (compact & clean)
    if lod == 2:
        _stepped_wall(m, x0, y0, x1, y1, thick, z_base, profile, wall_mat,
                      streak_mat=mats["stone_aged"], pale_mat=alt_mat, seed=seed)
        bay = length / max(1, n_bays)
        for wz in window_zs:
            for b in range(0, n_bays, 2):
                s_mid = (b + 0.5) * bay
                c_l = _profile_h(profile, max(0.0, s_mid - w_win * 0.6) / length)
                c_r = _profile_h(profile, min(length, s_mid + w_win * 0.6) / length)
                if wz + h_win + 0.6 > min(c_l, c_r):
                    continue
                _seg_prism(s_mid - w_win * 0.5, s_mid + w_win * 0.5,
                           half_t - 0.10, half_t + 0.20,
                           wz, wz, wz + h_win, wz + h_win, mats["void"])
        return

    bay = length / max(1, n_bays)
    eff_w = min(w_win, max(1.1, bay - 1.7))
    pier_w = (bay - eff_w) * 0.5
    sorted_zs = sorted(window_zs)

    for b in range(n_bays):
        s_a = b * bay
        s_b = (b + 1) * bay
        s_w0 = s_a + pier_w
        s_w1 = s_b - pier_w
        h_a = _profile_h(profile, (s_a + 0.04) / length)
        h_w0 = _profile_h(profile, s_w0 / length)
        h_w1 = _profile_h(profile, s_w1 / length)
        h_b = _profile_h(profile, (s_b - 0.04) / length)
        if max(h_a, h_b) <= z_base + 0.18:
            continue

        r_bay = _h01(b * 2.7, seed, length)
        bm = alt_mat if r_bay > 0.70 else (mats["stone_aged"] if r_bay < 0.22 else wall_mat)

        cur_z = z_base
        for r_idx, wz in enumerate(sorted_zs):
            # Solid spandrel/apron up to window sill (cleanly clipped on diagonal fractures!)
            if cur_z < wz:
                _clipped_band(s_a, s_b, h_a, h_b, cur_z, wz, bm)

            w_top = wz + h_win
            if max(h_a, h_b) <= wz + 0.15:
                cur_z = max(h_a, h_b)
                break

            # Left & right masonry piers framing the window opening (cleanly clipped!)
            _clipped_band(s_a, s_w0, h_a, h_w0, wz, w_top, bm)
            _clipped_band(s_w1, s_b, h_w1, h_b, wz, w_top, bm)

            # Intact recessed window ONLY if the ENTIRE bay clears w_top + 0.55 m
            h_min_bay = min(h_a, h_w0, h_w1, h_b)
            if h_min_bay >= w_top + 0.55:
                _seg_prism(s_w0 - 0.03, s_w1 + 0.03, -half_t * 0.45, half_t * 0.20,
                           wz, wz, w_top, w_top, mats["void"])
                if lod == 0 and add_trim:
                    _seg_prism(s_w0 - 0.20, s_w1 + 0.20, half_t - 0.10, half_t + 0.16,
                               wz - 0.22, wz - 0.22, wz + 0.05, wz + 0.05, mats["trim"])
                    _seg_prism(s_w0 - 0.20, s_w1 + 0.20, half_t - 0.10, half_t + 0.18,
                               w_top - 0.05, w_top - 0.05, w_top + 0.24, w_top + 0.24, mats["trim"])
            elif min(h_a, h_w0, h_w1, h_b) > wz + 0.25:
                # Blown-out top window: open sky-notch above the stone sill!
                if lod == 0 and add_trim:
                    _seg_prism(s_w0 - 0.12, s_w1 + 0.12, half_t - 0.08, half_t + 0.12,
                               wz - 0.20, wz - 0.20, wz + 0.05, wz + 0.05, mats["trim"])
            cur_z = w_top

        # Ragged broken masonry parapet above the top window row (cleanly clipped!)
        if max(h_a, h_b) > cur_z + 0.15:
            if lod == 0 and min(h_a, h_b) > cur_z + 0.35:
                s_m = 0.5 * (s_a + s_b)
                h_m = _profile_h(profile, s_m / length) + (_h01(b, seed, 19.7) - 0.5) * 0.80
                h_m = max(cur_z + 0.25, h_m)
                _clipped_band(s_a, s_m, h_a, h_m, cur_z, 1e6, bm)
                _clipped_band(s_m, s_b, h_m, h_b, cur_z, 1e6, bm)
            else:
                _clipped_band(s_a, s_b, h_a, h_b, cur_z, 1e6, bm)

        # Subtle narrow dark vertical rain/soot streak on intact piers (NA15141.jpg!)
        if add_streaks and lod == 0 and _h01(b, seed, 91.3) < 0.32 and min(h_a, h_b) > z_base + 5.0:
            st_s = s_a + pier_w * 0.5
            st_w = min(pier_w * 0.65, 0.70)
            st_top = min(h_a, h_w0) - 0.5
            st_bot = max(z_base + 0.4, st_top - (6.0 + 6.5 * _h01(b, seed, 37.9)))
            if st_top > st_bot + 2.5:
                _seg_prism(st_s - st_w * 0.5, st_s + st_w * 0.5,
                           half_t - 0.02, half_t + 0.07,
                           st_bot, st_bot, st_top, st_top, mats["stone_streak"])


def _pierced_arch_wall(m, x0, y0, x1, y1, z_bot, z_sill, z_spring, arch_r,
                       profile, thick, n_arches, mats, lod, *,
                       open_through=False, simplify_lod1=False, seed=2.0):
    """True pierced semicircular arched masonry wall (SE 5-arch loggia, SW breach
    arch, cloister arcades, Basilica clerestories) with stepped ragged crest.
    """
    if lod == 2 or (simplify_lod1 and lod == 1):
        _stepped_wall(m, x0, y0, x1, y1, thick, z_bot, profile,
                      mats["stone_warm"], streak_mat=mats["stone_aged"],
                      pale_mat=mats["stone_pale"], seed=seed)
        return

    dx, dy = x1 - x0, y1 - y0
    length = max(1e-6, math.hypot(dx, dy))
    ux, uy = dx / length, dy / length
    nx, ny = -dy / length, dx / length
    bay = length / n_arches
    z_crown = z_spring + arch_r
    half_t = thick * 0.5

    def _strip(s0, s1, z0_l, z0_r, z1_l, z1_r, t_frac, mat):
        if s1 <= s0 + 0.04:
            return
        if z1_l <= z0_l + 0.05 and z1_r <= z0_r + 0.05:
            return
        ax, ay = x0 + ux * s0, y0 + uy * s0
        bx, by = x0 + ux * s1, y0 + uy * s1
        ht = half_t * t_frac
        lo = [
            (ax - nx * ht, ay - ny * ht, z0_l),
            (bx - nx * ht, by - ny * ht, z0_r),
            (bx + nx * ht, by + ny * ht, z0_r),
            (ax + nx * ht, ay + ny * ht, z0_l),
        ]
        hi = [
            (ax - nx * ht, ay - ny * ht, max(z0_l + 0.06, z1_l)),
            (bx - nx * ht, by - ny * ht, max(z0_r + 0.06, z1_r)),
            (bx + nx * ht, by + ny * ht, max(z0_r + 0.06, z1_r)),
            (ax + nx * ht, ay + ny * ht, max(z0_l + 0.06, z1_l)),
        ]
        _oriented_prism(m, lo, hi, mat)

    if z_sill > z_bot + 0.15:
        _stepped_wall(m, x0, y0, x1, y1, thick, z_bot,
                      [(0.0, z_sill), (1.0, z_sill)], mats["stone_aged"], seed=seed)

    pier_w = max(0.85, bay - arch_r * 2.0)
    for i in range(n_arches + 1):
        s_c = i * bay
        s_l = max(0.0, s_c - pier_w * 0.5)
        s_r = min(length, s_c + pier_w * 0.5)
        c_h = _profile_h(profile, s_c / length)
        top_z = min(c_h, z_crown + 0.45)
        if top_z > z_sill + 0.2:
            pm = mats["stone_warm"] if i % 2 == 0 else mats["stone_aged"]
            _strip(s_l, s_r, z_sill, z_sill, top_z, top_z, 1.0, pm)
            if lod == 0 and top_z > z_spring + 0.4:
                _strip(s_l - 0.14, s_r + 0.14, z_spring - 0.20, z_spring - 0.20,
                       z_spring + 0.16, z_spring + 0.16, 1.12, mats["trim"])

    haunch_steps = (4, 2, 2)[lod]
    for i in range(n_arches):
        s_mid = (i + 0.5) * bay
        c_l = _profile_h(profile, max(0.0, s_mid - arch_r) / length)
        c_m = _profile_h(profile, s_mid / length)
        c_r = _profile_h(profile, min(length, s_mid + arch_r) / length)
        if min(c_l, c_m, c_r) < z_spring + 0.5:
            continue
        if not open_through:
            _strip(s_mid - arch_r * 1.03, s_mid + arch_r * 1.03,
                   z_sill, z_sill, min(c_m - 0.15, z_crown + 0.2),
                   min(c_m - 0.15, z_crown + 0.2), 0.28, mats["void"])
        if min(c_l, c_m, c_r) >= z_crown + 0.30:
            for side in (-1.0, 1.0):
                for k in range(haunch_steps):
                    a0 = (math.pi * 0.5) * (k / haunch_steps)
                    a1 = (math.pi * 0.5) * ((k + 1) / haunch_steps)
                    sa = s_mid + side * arch_r * math.cos(a0)
                    sb = s_mid + side * arch_r * math.cos(a1)
                    za = z_spring + arch_r * math.sin(a0)
                    zb = z_spring + arch_r * math.sin(a1)
                    s_lo, s_hi = (min(sa, sb), max(sa, sb))
                    z_lo_l, z_lo_r = (za, zb) if sa < sb else (zb, za)
                    z_hi = z_crown + 0.50
                    _strip(s_lo, s_hi, z_lo_l, z_lo_r, z_hi, z_hi, 1.0, mats["stone_warm"])
                    if lod == 0:
                        _strip(s_lo, s_hi, z_lo_l - 0.05, z_lo_r - 0.05,
                               z_lo_l + 0.24, z_lo_r + 0.24, 1.06, mats["trim"])

    _stepped_wall(m, x0, y0, x1, y1, thick, z_crown + 0.38, profile,
                  mats["stone_warm"], streak_mat=mats["stone_aged"],
                  pale_mat=mats["stone_pale"], seed=seed + 13.7)


def _rubble_heap(m, cx, cy, rx, ry, z0, h, mat_top, mat_side, segs=8, seed=0.0):
    """Broad, lumpy angle-of-repose crushed-limestone rubble pile (flatter irregular
    multi-humped crown rather than a sharp 45-degree pointed cone).
    """
    ring0, ring1 = [], []
    for i in range(segs):
        a = math.tau * i / segs + seed * 0.7
        wob0 = 0.80 + 0.32 * _h01(i, seed, 1.1)
        wob1 = 0.42 + 0.22 * _h01(i, seed, 2.3)
        h1 = h * (0.68 + 0.28 * _h01(i, seed, 4.9))
        ring0.append((cx + rx * wob0 * math.cos(a), cy + ry * wob0 * math.sin(a), z0))
        ring1.append((cx + rx * wob1 * math.cos(a + 0.22),
                      cy + ry * wob1 * math.sin(a + 0.22), z0 + h1))
    apex = (
        cx + rx * 0.16 * math.cos(seed * 2.1),
        cy + ry * 0.16 * math.sin(seed * 2.1),
        z0 + h,
    )
    start = len(m.verts)
    m.verts.extend(ring0)
    m.verts.extend(ring1)
    m.verts.append(apex)
    ai = 2 * segs
    side_f, top_f = [], []
    for i in range(segs):
        j = (i + 1) % segs
        if _h01(i, seed, 8.3) < 0.35:
            top_f.append((i, j, segs + j, segs + i))
        else:
            side_f.append((i, j, segs + j, segs + i))
        top_f.append((segs + i, segs + j, ai))
    m.add_faces(start, side_f, mat_side)
    m.add_faces(start, top_f, mat_top)


def _crater(m, cx, cy, r, z0, mats, segs=8, seed=0.0):
    """Dark shell-crater / collapsed vault cavity rimmed with scorched debris."""
    inner, outer = [], []
    for i in range(segs):
        a = math.tau * i / segs + seed
        wob = 0.82 + 0.30 * _h01(i, seed, 5.5)
        inner.append((cx + r * 0.55 * wob * math.cos(a),
                      cy + r * 0.55 * wob * math.sin(a), z0 + 0.30))
        outer.append((cx + r * wob * math.cos(a),
                      cy + r * wob * math.sin(a),
                      z0 + 1.05 + 0.55 * _h01(i, seed, 7.7)))
    start = len(m.verts)
    m.verts.extend(inner)
    m.verts.extend(outer)
    m.verts.append((cx, cy, z0 + 0.12))
    ci = 2 * segs
    floor_f = [(i, (i + 1) % segs, ci) for i in range(segs)]
    rim_f = [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i) for i in range(segs)]
    m.add_faces(start, floor_f, mats["void"])
    m.add_faces(start, rim_f, mats["stone_char"])


def _scree_avalanche(m, x0, y0, x1, y1, out_nx, out_ny, z_crest, out_top, out_bot,
                     mat_pale, mat_mid, mat_dark, lod, seed=0.0):
    """Diagonal cascading crushed-limestone rubble avalanche spilling OVER the
    front of the broken retaining wall down the steep cliff face to the hillside.
    """
    n_u = (7, 4, 3)[lod]
    n_v = (5, 3, 2)[lod]
    dx, dy = x1 - x0, y1 - y0
    grid = []
    for iv in range(n_v + 1):
        v = iv / n_v
        row = []
        for iu in range(n_u + 1):
            u = iu / n_u
            taper = math.sin(u * math.pi) ** 0.55
            dist = out_top * (0.45 + 0.55 * taper) + v * (out_bot - out_top) * (0.30 + 0.70 * taper)
            bx = x0 + dx * u + out_nx * dist
            by = y0 + dy * u + out_ny * dist
            gz = _terrain_z(bx, by)
            z_lip = z_crest * (0.35 + 0.65 * taper)
            z_foot = gz - 2.0
            z = z_lip * ((1.0 - v) ** 1.15) + z_foot * (1.0 - (1.0 - v) ** 1.15)
            if 0 < iv < n_v and 0 < iu < n_u:
                z += (_h01(iu, iv, seed) - 0.35) * 2.5
                bump = (_h01(iu, iv, seed + 3.1) - 0.35) * 1.4
                bx += out_nx * bump
                by += out_ny * bump
            row.append((bx, by, z))
        grid.append(row)

    start = len(m.verts)
    for row in grid:
        m.verts.extend(row)
    cols = n_u + 1
    by_m = {mat_pale: [], mat_mid: [], mat_dark: []}
    cross_z = dx * out_ny - dy * out_nx
    for iv in range(n_v):
        v_mid = (iv + 0.5) / n_v
        for iu in range(n_u):
            a = iv * cols + iu
            b = a + 1
            c = a + cols + 1
            d = a + cols
            quad = (a, d, c, b) if cross_z < 0 else (a, b, c, d)
            r = _h01(iu, iv, seed + 9.2)
            # Pale crushed-limestone spill near breach lip, rapidly darkening into rocky earth downslope
            if v_mid < 0.24:
                mat = mat_pale if r < 0.68 else mat_mid
            elif v_mid < 0.48:
                mat = mat_mid if r < 0.62 else mat_dark
            else:
                mat = mat_dark if r < 0.85 else mat_mid
            by_m[mat].append(quad)
    for mat, faces in by_m.items():
        if faces:
            m.add_faces(start, faces, mat)


def _build_varied_scarp(m, mats, lod):
    """Organic geological & fortified cliff transition below grade:
    - Cohesive weathered retaining masonry (~10-12 m, dark-streaked and buttressed);
    - Craggy karst limestone cliff ledges + stepped lower stone terrace wall;
    - Continuous darkened scorched-earth & blasted olive-scrub base bank hugging the slope;
    - Massive diagonal crushed-limestone talus avalanches spilling OVER the breached rim!
    """
    n_ring = len(OUTER_RING)
    area2 = sum(
        OUTER_RING[i][0] * OUTER_RING[(i + 1) % n_ring][1]
        - OUTER_RING[(i + 1) % n_ring][0] * OUTER_RING[i][1]
        for i in range(n_ring)
    )
    out_sign = 1.0 if area2 > 0 else -1.0

    step_m = (8.0, 14.0, 22.0)[lod]
    ring_pts = []
    for i in range(n_ring):
        x0, y0 = OUTER_RING[i]
        x1, y1 = OUTER_RING[(i + 1) % n_ring]
        elen = math.hypot(x1 - x0, y1 - y0)
        segs = max(1, int(round(elen / step_m)))
        onx = out_sign * (y1 - y0) / max(1e-6, elen)
        ony = out_sign * (x0 - x1) / max(1e-6, elen)
        for k in range(segs):
            t = k / segs
            ring_pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, onx, ony))

    n_pts = len(ring_pts)
    tiers = [[], [], [], [], []]
    for idx, (px, py, onx, ony) in enumerate(ring_pts):
        gz = _terrain_z(px, py)
        drop = max(2.0, -gz)
        wave = math.sin(idx * 0.55) * 1.4 + math.cos(idx * 1.13) * 0.9
        j1 = (_h01(idx, 1.1, px) - 0.5) * 0.45
        j2 = (_h01(idx, 2.3, py) - 0.5) * 0.85
        j3 = (_h01(idx, 3.7, px) - 0.5) * 0.95

        z0 = 0.45 + 0.95 * _h01(idx, 4.1, px + py)
        # Keep the actual masonry retaining wall compact (~7-10 m below grade, like NA15141!),
        # NOT a 35 m grey slab! Below z1, the cliff turns into dark karst rock, scree & hillside scrub.
        z1 = max(gz + 3.0, -min(9.2, 3.6 + drop * 0.19) + wave * 1.1)
        # Upper craggy karst rock & lower stone terrace (~38% down the drop)
        z2 = max(gz + 1.8, -min(19.5, 6.8 + drop * 0.40) + wave * 1.5)
        # Broad darkened scrub / scorched-earth hillside slope rising ~16-22 m above the 50m DEM!
        z3 = min(z2 - 0.6, gz + 16.5 + 4.5 * (0.5 + 0.5 * math.sin(idx * 0.65)))
        z4 = min(BASE, gz - 6.0) if drop > 40.0 else min(z3 - 3.0, gz - 6.0)

        # Sloped natural crag flare on steep cliffs (0.75 m at rim -> 4.2 m at base; keeps IoU >= 0.86!)
        o0 = 0.75
        o1 = 1.30 + j1 * 0.35
        o2 = 2.25 + j2 * 0.45
        o3 = 3.25 + j3 * 0.50
        o4 = 4.15 + j3 * 0.45
        if drop < 8.0:
            o1, o2, o3, o4 = 0.95, 1.25, 1.50, 1.75

        tiers[0].append((px + onx * o0, py + ony * o0, z0))
        tiers[1].append((px + onx * o1, py + ony * o1, z1))
        tiers[2].append((px + onx * o2, py + ony * o2, z2))
        tiers[3].append((px + onx * o3, py + ony * o3, z3))
        tiers[4].append((px + onx * o4, py + ony * o4, z4))

    start = len(m.verts)
    for t_ring in tiers:
        m.verts.extend(t_ring)

    by_mat = {}

    def _emit_quad(t_hi, t_lo, i, j, mat):
        a = t_hi * n_pts + i
        b = t_hi * n_pts + j
        c = t_lo * n_pts + j
        d = t_lo * n_pts + i
        quad = (a, d, c, b) if out_sign > 0 else (a, b, c, d)
        by_mat.setdefault(mat, []).append(quad)

    for i in range(n_pts):
        j = (i + 1) % n_pts
        px, py, onx, ony = ring_pts[i]
        patch = 0.5 + 0.5 * math.sin(px * 0.045 + py * 0.035)
        in_south_breach = (-44.0 <= px <= 12.0 and py < -35.0)

        # Band 0->1: Compact weathered & dark-streaked monastery retaining masonry (~8-9 m)
        if in_south_breach:
            m01 = mats["rubble_mid"] if patch > 0.48 else mats["rubble_dark"]
        elif patch > 0.65:
            m01 = mats["stone_warm"]
        elif patch > 0.28:
            m01 = mats["stone_aged"]
        else:
            m01 = mats["stone_streak"]
        _emit_quad(0, 1, i, j, m01)

        # Band 1->2: Dark karst limestone bedrock crags & scorched rocky cliff
        if patch > 0.52:
            m12 = mats["rock_crag"]
        elif patch > 0.22:
            m12 = mats["stone_streak"]
        else:
            m12 = mats["earth_scorch"]
        _emit_quad(1, 2, i, j, m12)

        # Band 2->3: Dark scorched hillside earth & olive-brown brush blending into slope
        if patch > 0.55:
            m23 = mats["scrub_dry"]
        elif patch > 0.25:
            m23 = mats["earth_scorch"]
        else:
            m23 = mats["scrub_olive"]
        _emit_quad(2, 3, i, j, m23)

        # Band 3->4: Hillside olive-green scrub & dark earth blending right into mountainside
        if patch > 0.22:
            m34 = mats["scrub_olive"]
        else:
            m34 = mats["scrub_dry"]
        _emit_quad(3, 4, i, j, m34)

    for mat, faces in by_mat.items():
        m.add_faces(start, faces, mat)

    # Architectural counterfort buttresses, subtle vertical streaks, stepped lower stone
    # terrace wall, and an organic overlapping scrub/boulder base bank!
    if lod < 2:
        for i in range(0, n_pts, 2 if lod == 0 else 4):
            px, py, onx, ony = ring_pts[i]
            gz = _terrain_z(px, py)
            drop = -gz
            if drop < 11.0:
                continue
            r = _h01(i, 61.7, px)
            ux, uy = -ony, onx

            # 1) Subtle narrow vertical rain/soot streak down upper retaining masonry
            if lod == 0 and r < 0.55:
                sw = 0.65 + 0.55 * _h01(i, 62.1, py)
                z_st_top = 0.1
                z_st_bot = max(gz + 5.0, -min(10.5, drop * 0.28))
                lo = [
                    (px - ux * sw + onx * 1.25, py - uy * sw + ony * 1.25, z_st_bot),
                    (px + ux * sw + onx * 1.25, py + uy * sw + ony * 1.25, z_st_bot),
                    (px + ux * sw + onx * 1.55, py + uy * sw + ony * 1.55, z_st_bot),
                    (px - ux * sw + onx * 1.55, py - uy * sw + ony * 1.55, z_st_bot),
                ]
                hi = [
                    (px - ux * sw + onx * 0.72, py - uy * sw + ony * 0.72, z_st_top),
                    (px + ux * sw + onx * 0.72, py + uy * sw + ony * 0.72, z_st_top),
                    (px + ux * sw + onx * 0.96, py + uy * sw + ony * 0.96, z_st_top),
                    (px - ux * sw + onx * 0.96, py - uy * sw + ony * 0.96, z_st_top),
                ]
                _oriented_prism(m, lo, hi, mats["stone_streak"])

            # 2) Projecting battered dark-weathered stone buttress / karst crag spur
            if r > 0.45:
                bw = 1.9 + 1.5 * _h01(i, 63.1, py)
                z_top_b = -0.4 + 1.2 * _h01(i, 64.9, px)
                z_bot_b = max(gz + 3.5, -min(12.0, drop * 0.32))
                lo = [
                    (px - ux * bw + onx * 1.2, py - uy * bw + ony * 1.2, z_bot_b),
                    (px + ux * bw + onx * 1.2, py + uy * bw + ony * 1.2, z_bot_b),
                    (px + ux * bw * 0.72 + onx * 3.1, py + uy * bw * 0.72 + ony * 3.1, z_bot_b),
                    (px - ux * bw * 0.72 + onx * 3.1, py - uy * bw * 0.72 + ony * 3.1, z_bot_b),
                ]
                hi = [
                    (px - ux * bw * 0.78 + onx * 0.7, py - uy * bw * 0.78 + ony * 0.7, z_top_b),
                    (px + ux * bw * 0.78 + onx * 0.7, py + uy * bw * 0.78 + ony * 0.7, z_top_b),
                    (px + ux * bw * 0.48 + onx * 1.9, py + uy * bw * 0.48 + ony * 1.9, z_top_b - 1.3),
                    (px - ux * bw * 0.48 + onx * 1.9, py - uy * bw * 0.48 + ony * 1.9, z_top_b - 1.3),
                ]
                _oriented_prism(m, lo, hi, mats["stone_aged"] if r < 0.72 else mats["rock_crag"])

            # 3) Stepped lower stone terrace wall ledge halfway down steep cliff (NA15141!)
            if lod == 0 and drop > 24.0 and _h01(i, 71.2, py) < 0.68:
                tw = 5.6 + 2.6 * _h01(i, 73.5, px)
                zt = gz + drop * 0.46 + (_h01(i, 75.8, py) - 0.5) * 2.0
                lo = [
                    (px - ux * tw + onx * 2.4, py - uy * tw + ony * 2.4, zt - 4.5),
                    (px + ux * tw + onx * 2.4, py + uy * tw + ony * 2.4, zt - 4.5),
                    (px + ux * tw * 0.9 + onx * 5.2, py + uy * tw * 0.9 + ony * 5.2, zt - 5.2),
                    (px - ux * tw * 0.9 + onx * 5.2, py - uy * tw * 0.9 + ony * 5.2, zt - 5.2),
                ]
                hi = [
                    (px - ux * tw * 0.9 + onx * 2.1, py - uy * tw * 0.9 + ony * 2.1, zt + 0.6),
                    (px + ux * tw * 0.9 + onx * 2.1, py + uy * tw * 0.9 + ony * 2.1, zt + 0.4),
                    (px + ux * tw * 0.75 + onx * 4.5, py + uy * tw * 0.75 + ony * 4.5, zt - 0.4),
                    (px - ux * tw * 0.75 + onx * 4.5, py - uy * tw * 0.75 + ony * 4.5, zt - 0.2),
                ]
                _oriented_prism(m, lo, hi, mats["rock_crag"] if _h01(i, 77.1, px) < 0.55 else mats["stone_streak"])

            # 4) Broad overlapping dark hillside scrub & talus mounds blending the foot into the slope!
            if drop > 16.0:
                hx = px + onx * 3.1
                hy = py + ony * 3.1
                hgz = _terrain_z(hx, hy)
                _rubble_heap(
                    m, hx, hy,
                    7.2 + 2.6 * _h01(i, 85.1, px),
                    3.8 + 1.4 * _h01(i, 86.4, py),
                    hgz - 3.5,
                    6.8 + 3.6 * _h01(i, 88.2, px),
                    mats["scrub_olive"] if _h01(i, 81.3, px) < 0.60 else mats["scrub_dry"],
                    mats["scrub_olive"],
                    segs=5, seed=i * 0.73,
                )

    # CRUSHED-LIMESTONE TALUS AVALANCHES spilling OVER the broken rim, darkening into rocky earth downslope!
    _scree_avalanche(m, -42.0, -46.2, -10.0, -45.5, 0.02, -1.0, 6.2, 1.4, 7.6,
                     mats["rubble_dust"], mats["rubble_mid"], mats["earth_scorch"], lod, seed=1.1)
    _scree_avalanche(m, -14.0, -45.6, 12.0, -44.9, 0.02, -1.0, 6.8, 1.4, 8.0,
                     mats["rubble_dust"], mats["rubble_mid"], mats["earth_scorch"], lod, seed=2.2)
    _scree_avalanche(m, 58.0, -44.0, 75.0, -43.5, 0.25, -0.97, 4.8, 1.4, 7.0,
                     mats["rubble_mid"], mats["rubble_dark"], mats["earth_scorch"], lod, seed=3.3)
    _scree_avalanche(m, 78.0, -34.0, 96.0, 8.0, 0.92, -0.40, 5.4, 1.4, 6.8,
                     mats["rubble_dust"], mats["rubble_mid"], mats["earth_scorch"], lod, seed=4.4)
    _scree_avalanche(m, 95.0, 12.0, 108.0, 36.0, 0.90, -0.43, 4.6, 1.4, 6.4,
                     mats["rubble_mid"], mats["rubble_dark"], mats["rock_crag"], lod, seed=5.5)
    _scree_avalanche(m, -106.5, -6.0, -104.5, 14.0, -0.99, 0.08, 4.4, 1.3, 5.4,
                     mats["rubble_mid"], mats["rubble_dark"], mats["earth_scorch"], lod, seed=6.6)


def build(m, lod):
    # Noon-calibrated May 1944 palette verified in Godot Forward+ (TR1798/TR1799 + NA15141/C4363):
    # Pulled ~25-30% darker than EEVEE defaults so sunlit limestone reads as pale warm-grey
    # (never glaring chalk-white), dark soot/rain streaks pop, and the cliff foot blends into
    # the Apennine olive-green mountainside.
    mats = {
        "stone_pale": material("Pale fractured Apennine limestone", (0.29, 0.265, 0.22), 0.93),
        "stone_warm": material("Weathered warm-grey limestone", (0.23, 0.205, 0.168), 0.94),
        "stone_aged": material("Dark weathered lower ashlar", (0.165, 0.148, 0.120), 0.96),
        "stone_streak": material("Rain and soot streaked masonry", (0.095, 0.088, 0.074), 0.97),
        "stone_char": material("Blast-scorched charred masonry", (0.060, 0.056, 0.050), 0.98),
        "trim": material("Carved travertine window and arch trim", (0.33, 0.305, 0.255), 0.89),
        "rubble_dust": material("Pulverized limestone rubble dust", (0.315, 0.290, 0.242), 0.97),
        "rubble_mid": material("Tumbled masonry rubble", (0.205, 0.185, 0.148), 0.97),
        "rubble_dark": material("Shadowed lower debris", (0.125, 0.112, 0.090), 0.98),
        "rock_crag": material("Apennine karst bedrock crag", (0.130, 0.118, 0.098), 0.97),
        "earth_scorch": material("Shell-churned scorched summit earth", (0.082, 0.072, 0.058), 0.98),
        "scrub_olive": material("Blasted dark olive hillside scrub", (0.072, 0.092, 0.048), 0.96),
        "scrub_dry": material("Dry scorched hillside brush", (0.105, 0.098, 0.062), 0.97),
        "void": material("Deep blown-out window and vault shadow", (0.020, 0.018, 0.017), 0.99, double_sided=True),
        "timber": material("Charred splintered roof timbers", (0.075, 0.052, 0.034), 0.96),
    }

    # ------------------------------------------------------------------
    # 1. VARIED LAYERED CLIFF SCARP, TERRACES, SCREE AVALANCHES & DARK SCRUB BASE
    # ------------------------------------------------------------------
    _build_varied_scarp(m, mats, lod)

    # Dark scorched courtyard base slab on OUTER_RING
    _poly_prism(m, OUTER_RING, -0.4, 0.85, mats["earth_scorch"])

    # ------------------------------------------------------------------
    # 2. STANDING 4-STOREY SW CORNER BASTION (Torre di San Benedetto)
    #    Iconic silhouette in NA15141.jpg (left), C4363.jpg (right), NAC 24-578-1
    # ------------------------------------------------------------------
    sw_pts = [
        (-108.6, -59.5), (-99.8, -63.8), (-71.4, -67.8),
        (-67.2, -46.5), (-67.2, -18.0), (-106.0, -18.0),
    ]
    _poly_prism(m, sw_pts, 0.0, 9.8, mats["stone_aged"])

    # Vertical rain/blast streaks on the SW bastion battered lower wall (NA15141!)
    if lod < 2:
        for sx0, sy0, sx1, sy1, z_hi in (
            (-104.0, -60.2, -101.8, -60.7, 9.6),
            (-94.0, -62.6, -91.2, -63.2, 9.4),
            (-81.5, -65.4, -78.8, -66.0, 9.0),
            (-107.9, -51.0, -107.6, -47.0, 9.5),
            (-107.1, -34.0, -106.8, -29.5, 9.3),
        ):
            _stepped_wall(m, sx0, sy0, sx1, sy1, 2.5, 0.4, [(0.0, z_hi), (1.0, z_hi - 0.6)],
                          mats["stone_streak"])

    # Iconic semicircular vaulted tunnel portal at base of SW bastion south face (NA15141!)
    _pierced_arch_wall(m, -94.0, -62.7, -83.5, -65.1, 0.2, 0.6, 2.8, 2.4,
                       [(0.0, 6.2), (0.5, 6.5), (1.0, 6.2)], 2.8, 1, mats, lod,
                       open_through=False, seed=3.1)

    # Discontinuous, blast-chipped limestone string course at z = 9.9 m
    _stepped_wall(m, -108.7, -59.6, -93.0, -63.1, 2.9, 9.5, [(0.0, 10.3), (1.0, 10.1)], mats["trim"])
    _stepped_wall(m, -88.5, -64.1, -71.2, -68.0, 2.9, 9.5, [(0.0, 10.0), (1.0, 10.2)], mats["trim"])
    _stepped_wall(m, -108.7, -59.6, -106.8, -36.0, 2.9, 9.5, [(0.0, 10.3), (1.0, 10.1)], mats["trim"])
    _stepped_wall(m, -106.3, -30.5, -105.7, -18.5, 2.9, 9.5, [(0.0, 10.1), (1.0, 10.0)], mats["trim"])

    # SW bastion SOUTH face (-108.2,-59.0 -> -71.6,-67.3): monumental 4-storey shell (NA15141!)
    sw_south_prof = [
        (0.00, 27.4), (0.14, 27.1), (0.20, 24.4), (0.36, 25.4),
        (0.50, 24.2), (0.66, 23.6), (0.76, 22.8), (0.80, 17.5),
        (0.92, 16.2), (1.00, 13.8),
    ]
    _pierced_ruin_wall(
        m, -108.2, -59.0, -71.6, -67.3, 2.5, 9.8, sw_south_prof,
        -0.221, -0.975, [11.8, 16.0, 20.2], 7, 1.85, 2.5, mats, lod,
        base_mat="stone_warm", seed=10.1,
    )
    _pierced_ruin_wall(
        m, -105.5, -59.6, -74.5, -66.6, 2.6, 5.2, [(0.0, 9.7), (1.0, 9.7)],
        -0.221, -0.975, [6.2], 5, 1.4, 2.0, mats, lod,
        base_mat="stone_aged", seed=10.5, add_streaks=False,
    )
    if lod < 2:
        _stepped_wall(m, -108.6, -59.1, -101.8, -60.6, 3.0, 26.3, [(0.0, 27.2), (1.0, 26.9)], mats["trim"])

    # SW bastion WEST face (-108.2,-59.0 -> -105.8,-18.0): bold stepped jagged roofline (NA15141 left!)
    sw_west_prof = [
        (0.00, 27.4), (0.10, 26.8), (0.16, 21.8), (0.26, 22.4),
        (0.34, 25.2), (0.44, 24.5), (0.50, 17.8), (0.64, 21.8),
        (0.74, 21.0), (0.82, 14.8), (0.92, 18.6), (1.00, 17.2),
    ]
    _pierced_ruin_wall(
        m, -108.2, -59.0, -105.8, -18.0, 2.5, 9.8, sw_west_prof,
        -0.998, 0.058, [11.8, 16.0, 20.2], 8, 1.85, 2.5, mats, lod,
        base_mat="stone_warm", seed=11.2,
    )
    _pierced_ruin_wall(
        m, -108.0, -56.0, -106.0, -21.0, 2.6, 5.2, [(0.0, 9.7), (1.0, 9.7)],
        -0.998, 0.058, [6.2], 5, 1.4, 2.0, mats, lod,
        base_mat="stone_aged", seed=11.7, add_streaks=False,
    )

    # SW bastion EAST projecting flank (-71.6,-67.3 -> -67.3,-46.5)
    sw_east_prof = [(0.0, 13.8), (0.28, 17.6), (0.55, 16.8), (0.75, 13.5), (1.0, 14.8)]
    _pierced_ruin_wall(
        m, -71.6, -67.3, -67.3, -46.5, 2.4, 9.8, sw_east_prof,
        0.980, -0.200, [11.8], 3, 1.8, 2.4, mats, lod,
        base_mat="stone_warm", seed=12.3,
    )

    # Hollow shattered interior of SW bastion
    _poly_prism(m, [(-105.5, -57.5), (-73.0, -64.5), (-69.5, -46.0), (-69.5, -20.0), (-104.0, -20.0)],
                9.7, 10.3, mats["earth_scorch"])
    _stepped_wall(m, -105.5, -18.5, -67.5, -18.5, 2.0, 9.6,
                  [(0.0, 17.2), (0.25, 19.6), (0.45, 13.2), (0.72, 16.8), (1.0, 12.0)],
                  mats["stone_warm"], streak_mat=mats["stone_aged"], seed=13.1)
    _stepped_wall(m, -88.5, -62.5, -88.0, -19.5, 1.8, 9.6,
                  [(0.0, 18.8), (0.35, 14.0), (0.65, 17.4), (1.0, 11.8)],
                  mats["stone_aged"], streak_mat=mats["stone_char"], seed=13.8)

    # ------------------------------------------------------------------
    # 3. LONG SOUTH-WEST / SOUTH FACADE — STANDING ONLY IN JAGGED SECTIONS!
    # ------------------------------------------------------------------
    south_stub_prof = [(0.0, 15.2), (0.28, 14.8), (0.48, 12.2), (0.75, 13.0), (1.0, 10.4)]
    _pierced_ruin_wall(
        m, -67.3, -46.5, -45.5, -46.0, 2.4, 0.6, south_stub_prof,
        0.02, -1.0, [5.6, 9.4], 4, 1.8, 2.4, mats, lod,
        base_mat="stone_warm", seed=20.1,
    )
    # Iconic GAPING OPEN ARCH BREACH at the east end of the west stub (NA15141.jpg center!)
    _pierced_arch_wall(m, -45.8, -46.0, -38.8, -45.8, 0.5, 0.8, 5.2, 2.2,
                       [(0.0, 10.4), (0.45, 11.0), (0.75, 9.6), (0.88, 4.2), (1.0, 2.2)],
                       2.3, 1, mats, lod, open_through=True, seed=20.8)

    # GIANT CENTRAL BREACH (-38.8..+8.5): NO wall across the breach — only two ragged stumps!
    _stepped_wall(m, -26.5, -45.6, -20.5, -45.4, 2.2, 0.5,
                  [(0.0, 2.0), (0.28, 7.2), (0.65, 6.4), (1.0, 2.2)],
                  mats["stone_aged"], pale_mat=mats["stone_pale"], seed=21.4)
    _stepped_wall(m, -5.0, -45.2, 0.5, -45.0, 2.2, 0.5,
                  [(0.0, 1.8), (0.35, 8.2), (0.72, 7.0), (1.0, 3.0)],
                  mats["stone_warm"], streak_mat=mats["stone_streak"], seed=21.9)

    # SHATTERED SE ARCHED LOGGIA WING (+8.5,-44.9 -> +66.5,-43.8):
    # FIVE tall deep dark semicircular arches (all 5 cleanly arched!) under stepped broken crest!
    se_loggia_prof = [
        (0.00, 13.4), (0.14, 16.4), (0.28, 15.6), (0.40, 18.2),
        (0.54, 17.4), (0.64, 14.4), (0.76, 15.8), (0.90, 13.8),
        (0.97, 12.8), (1.00, 4.8),
    ]
    _pierced_arch_wall(m, 8.5, -44.9, 66.5, -43.8, 0.5, 3.6, 8.4, 3.2,
                       se_loggia_prof, 2.6, 5, mats, lod, open_through=False, seed=22.5)
    # Jagged rubble-buried approach ramp on the west side of the SE loggia
    _stepped_wall(m, 4.0, -45.0, 8.8, -44.9, 2.5, 0.5,
                  [(0.0, 3.6), (0.5, 8.4), (1.0, 13.4)], mats["stone_aged"], seed=22.9)
    if lod < 2:
        for px in (18.0, 31.0, 44.0, 56.0):
            _stepped_wall(m, px, -43.5, px, -31.0, 1.8, 0.8,
                          [(0.0, 13.0), (0.4, 11.4), (0.7, 7.2), (1.0, 4.5)],
                          mats["stone_aged"], seed=px)

    # ------------------------------------------------------------------
    # 4. WEST, NORTH & EAST BREACHED PERIMETER RANGES
    # ------------------------------------------------------------------
    w1_prof = [(0.0, 17.2), (0.30, 18.4), (0.52, 14.0), (0.76, 14.8), (0.88, 8.2), (1.0, 3.2)]
    _pierced_ruin_wall(
        m, -105.8, -18.0, -104.5, -1.5, 2.4, 0.6, w1_prof,
        -0.997, 0.078, [5.6, 9.8], 3, 1.8, 2.4, mats, lod, seed=30.1,
    )
    _stepped_wall(m, -104.5, -1.5, -106.5, 9.5, 2.2, 0.6,
                  [(0.0, 3.2), (0.4, 2.2), (0.7, 4.2), (1.0, 2.6)], mats["stone_aged"], seed=30.5)

    w2_prof = [(0.0, 2.8), (0.14, 14.8), (0.42, 16.4), (0.58, 12.2), (0.82, 14.4), (0.92, 7.5), (1.0, 3.2)]
    _pierced_ruin_wall(
        m, -106.5, 9.5, -102.3, 36.5, 2.3, 0.6, w2_prof,
        -0.988, -0.153, [5.0, 9.2], 5, 1.8, 2.4, mats, lod, seed=31.2,
    )
    _stepped_wall(m, -102.3, 36.5, -101.8, 46.0, 2.1, 0.6,
                  [(0.0, 3.2), (0.5, 2.0), (1.0, 3.6)], mats["stone_char"], seed=31.6)

    w3_prof = [(0.0, 3.6), (0.16, 15.8), (0.48, 16.8), (0.68, 13.0), (0.88, 15.2), (1.0, 14.0)]
    _pierced_ruin_wall(
        m, -101.8, 46.0, -100.8, 67.8, 2.3, 0.6, w3_prof,
        -0.999, 0.046, [5.0, 9.4], 4, 1.8, 2.4, mats, lod, seed=32.1,
    )

    n1_prof = [
        (0.00, 14.0), (0.16, 16.4), (0.24, 15.0), (0.30, 3.0), (0.42, 2.2),
        (0.48, 15.6), (0.66, 17.8), (0.76, 13.4), (0.88, 14.6), (0.94, 4.2), (1.00, 2.8),
    ]
    _pierced_ruin_wall(
        m, -100.8, 67.8, -42.0, 67.2, 2.3, 0.6, n1_prof,
        -0.01, 1.0, [5.2, 9.6], 9, 1.85, 2.4, mats, lod, seed=33.1, add_trim=False,
    )
    n2_prof = [
        (0.00, 3.2), (0.14, 16.2), (0.36, 18.2), (0.48, 14.0),
        (0.56, 2.8), (0.68, 3.2), (0.76, 15.2), (0.92, 14.4), (1.00, 12.0),
    ]
    _pierced_ruin_wall(
        m, -38.0, 67.2, -0.3, 68.0, 2.3, 0.6, n2_prof,
        -0.02, 1.0, [5.2, 9.6], 6, 1.85, 2.4, mats, lod, seed=34.2, add_trim=False,
    )
    n3_prof = [
        (0.00, 12.0), (0.22, 15.4), (0.32, 3.2), (0.44, 2.4),
        (0.52, 16.8), (0.74, 17.6), (0.88, 13.2), (1.00, 6.2),
    ]
    _pierced_ruin_wall(
        m, -0.3, 55.2, 46.4, 56.2, 2.3, 0.6, n3_prof,
        -0.02, 1.0, [5.2, 9.6], 7, 1.85, 2.4, mats, lod, seed=35.3, add_trim=False,
    )

    e1_prof = [
        (0.00, 3.4), (0.10, 13.4), (0.24, 14.2), (0.32, 3.0), (0.46, 2.6),
        (0.54, 13.8), (0.68, 14.8), (0.76, 4.2), (0.86, 12.2), (0.94, 8.8), (1.00, 3.2),
    ]
    _pierced_ruin_wall(
        m, 73.7, -43.6, 108.6, 36.2, 2.5, 0.6, e1_prof,
        0.916, -0.400, [5.2, 9.0], 9, 1.9, 2.5, mats, lod, seed=36.1, add_trim=False,
    )
    e2_prof = [
        (0.00, 3.2), (0.14, 14.2), (0.32, 15.0), (0.42, 3.2), (0.54, 3.0),
        (0.64, 13.6), (0.82, 12.4), (1.00, 6.2),
    ]
    _pierced_ruin_wall(
        m, 108.6, 36.2, 46.4, 56.2, 2.5, 0.6, e2_prof,
        0.306, 0.952, [5.2, 9.0], 8, 1.9, 2.5, mats, lod, seed=37.2, add_trim=False,
    )

    # ------------------------------------------------------------------
    # 5. SHATTERED BAROQUE BASILICA (exact way/169463073: x=+6..+77, y=0..+43)
    # ------------------------------------------------------------------
    _pierced_arch_wall(m, 6.0, 0.5, 6.0, 30.8, 0.6, 1.5, 7.5, 2.4,
                       [(0.0, 18.0), (0.28, 19.8), (0.42, 4.0), (0.58, 3.8), (0.72, 18.6), (0.92, 15.2), (1.0, 8.0)],
                       2.6, 4, mats, lod, open_through=True, simplify_lod1=True, seed=40.1)
    _pierced_arch_wall(m, 6.0, 0.5, 36.0, 1.0, 0.6, 2.0, 8.0, 2.5,
                       [(0.0, 17.5), (0.34, 19.0), (0.48, 3.8), (0.64, 4.2), (0.78, 17.6), (1.0, 11.2)],
                       2.5, 4, mats, lod, open_through=True, simplify_lod1=True, seed=41.2)
    _pierced_arch_wall(m, 48.0, 1.2, 74.5, 1.6, 0.6, 2.0, 8.0, 2.4,
                       [(0.0, 6.5), (0.22, 19.8), (0.55, 18.4), (0.78, 14.8), (1.0, 11.5)],
                       2.5, 3, mats, lod, open_through=True, simplify_lod1=True, seed=41.8)
    _pierced_arch_wall(m, 6.0, 31.0, 34.5, 31.6, 0.6, 2.0, 7.6, 2.4,
                       [(0.0, 12.2), (0.32, 17.4), (0.48, 3.8), (0.68, 14.8), (1.0, 18.2)],
                       2.4, 4, mats, lod, open_through=True, simplify_lod1=True, seed=42.3)
    _stepped_wall(m, 35.0, 31.6, 34.7, 43.0, 2.5, 0.6,
                  [(0.0, 18.2), (0.45, 15.0), (0.75, 19.2), (1.0, 12.0)],
                  mats["stone_warm"], pale_mat=mats["stone_pale"], seed=42.8)
    _pierced_arch_wall(m, 34.7, 43.0, 54.5, 43.4, 0.6, 2.5, 8.4, 2.3,
                       [(0.0, 12.0), (0.30, 18.4), (0.55, 16.5), (0.72, 6.0), (1.0, 16.8)],
                       2.5, 3, mats, lod, open_through=True, simplify_lod1=True, seed=43.2)
    _stepped_wall(m, 54.5, 43.4, 54.6, 31.2, 2.5, 0.6,
                  [(0.0, 16.8), (0.45, 19.6), (1.0, 12.4)],
                  mats["stone_pale"], streak_mat=mats["stone_aged"], seed=43.7)
    _stepped_wall(m, 54.6, 31.2, 76.5, 31.6, 2.4, 0.6,
                  [(0.0, 12.4), (0.28, 17.2), (0.46, 4.0), (0.70, 15.6), (1.0, 17.4)],
                  mats["stone_warm"], pale_mat=mats["stone_pale"], seed=44.1)
    _pierced_arch_wall(m, 74.6, 1.5, 76.8, 31.6, 0.6, 2.0, 8.5, 2.5,
                       [(0.0, 11.5), (0.26, 19.2), (0.48, 5.0), (0.68, 18.6), (0.88, 17.2), (1.0, 12.0)],
                       2.6, 4, mats, lod, open_through=True, simplify_lod1=True, seed=44.8)

    # TWO ICONIC TOWERING BASILICA CROSSING PIERS (C4363.jpg left & NA15141.jpg far right!)
    _stepped_wall(m, 41.2, 7.2, 46.4, 7.2, 4.4, 0.6,
                  [(0.0, 25.8), (0.45, 25.2), (0.72, 22.8), (1.0, 20.6)],
                  mats["stone_pale"], streak_mat=mats["stone_aged"], seed=45.1)
    _box(m, 40.6, 46.8, 4.6, 9.8, 15.0, 16.3, mats["trim"])
    _box(m, 41.0, 46.2, 5.0, 9.4, 21.4, 22.2, mats["trim"])
    if lod < 2:
        _stepped_wall(m, 43.8, 9.2, 43.8, 13.8, 2.4, 16.2, [(0.0, 22.6), (0.6, 20.4), (1.0, 17.4)], mats["stone_pale"])
        _stepped_wall(m, 46.2, 7.2, 50.2, 7.2, 2.4, 15.8, [(0.0, 21.4), (0.6, 19.2), (1.0, 16.6)], mats["stone_warm"])

    _stepped_wall(m, 41.6, 23.0, 46.4, 23.0, 4.2, 0.6,
                  [(0.0, 21.4), (0.35, 23.6), (0.72, 23.0), (1.0, 19.6)],
                  mats["stone_warm"], pale_mat=mats["stone_pale"], seed=45.9)
    _box(m, 41.0, 46.8, 20.4, 25.4, 15.0, 16.3, mats["trim"])
    if lod < 2:
        _stepped_wall(m, 44.0, 21.0, 44.0, 16.8, 2.3, 16.0, [(0.0, 21.2), (0.6, 18.8), (1.0, 16.6)], mats["stone_pale"])

    # Broken east triumphal apse pier fangs (19.6 m & 17.8 m)
    _stepped_wall(m, 61.5, 8.8, 65.5, 8.8, 3.6, 0.6, [(0.0, 19.6), (0.6, 18.4), (1.0, 16.2)], mats["stone_pale"])
    _box(m, 61.2, 65.8, 6.8, 10.8, 13.2, 14.1, mats["trim"])
    _stepped_wall(m, 61.8, 21.8, 65.5, 21.8, 3.6, 0.6, [(0.0, 17.8), (0.6, 16.6), (1.0, 14.8)], mats["stone_warm"])
    _box(m, 61.4, 65.8, 19.8, 23.8, 13.2, 14.1, mats["trim"])

    # ------------------------------------------------------------------
    # 6. SHATTERED INNER CLOISTERS & COURTYARD WALL STUMPS
    # ------------------------------------------------------------------
    _pierced_arch_wall(m, -58.0, -30.0, -14.0, -29.8, 0.6, 1.2, 6.4, 2.2,
                       [(0.0, 15.6), (0.28, 17.2), (0.42, 3.4), (0.62, 3.8), (0.76, 15.8), (0.92, 14.2), (1.0, 7.6)],
                       2.1, 5, mats, lod, open_through=True, simplify_lod1=True, seed=50.1)
    _pierced_arch_wall(m, -4.0, -29.6, 56.0, -29.2, 0.6, 1.2, 6.6, 2.3,
                       [(0.0, 6.2), (0.18, 17.8), (0.36, 16.4), (0.48, 3.6), (0.62, 15.6), (0.82, 17.4), (1.0, 7.2)],
                       2.1, 6, mats, lod, open_through=True, simplify_lod1=True, seed=50.8)

    _pierced_arch_wall(m, -61.8, -26.5, -61.8, 52.5, 0.6, 1.0, 6.2, 2.2,
                       [(0.0, 15.8), (0.20, 14.6), (0.30, 3.6), (0.44, 16.8), (0.60, 15.2), (0.72, 3.2), (0.86, 16.0), (1.0, 8.2)],
                       2.0, 7, mats, lod, open_through=True, simplify_lod1=True, seed=51.4)
    _stepped_wall(m, -44.0, 2.0, -44.0, 54.0, 1.9, 0.6,
                  [(0.0, 14.6), (0.24, 17.8), (0.40, 3.2), (0.58, 3.0), (0.72, 16.2), (0.88, 14.8), (1.0, 10.5)],
                  mats["stone_warm"], pale_mat=mats["stone_pale"], streak_mat=mats["stone_aged"], seed=52.1)
    _pierced_arch_wall(m, -31.0, 3.5, -31.0, 52.0, 0.6, 1.0, 6.0, 2.1,
                       [(0.0, 14.8), (0.28, 13.4), (0.44, 3.2), (0.62, 16.6), (0.84, 15.2), (1.0, 11.4)],
                       1.9, 5, mats, lod, open_through=True, simplify_lod1=True, seed=52.7)
    _pierced_arch_wall(m, -1.2, 2.0, -1.2, 55.0, 0.6, 1.2, 7.0, 2.3,
                       [(0.0, 17.8), (0.28, 18.8), (0.46, 3.4), (0.62, 15.6), (0.84, 17.0), (1.0, 10.6)],
                       2.2, 6, mats, lod, open_through=True, simplify_lod1=True, seed=53.3)

    _pierced_arch_wall(m, -91.0, 24.5, -2.0, 25.5, 0.6, 1.0, 5.8, 2.0,
                       [(0.0, 12.8), (0.20, 3.2), (0.34, 15.2), (0.50, 14.0), (0.62, 3.0), (0.78, 15.8), (0.92, 14.2), (1.0, 11.6)],
                       1.8, 9, mats, lod, open_through=True, simplify_lod1=True, seed=54.1)
    _pierced_arch_wall(m, -91.0, 3.6, -1.5, 4.4, 0.6, 1.0, 5.8, 2.0,
                       [(0.0, 13.8), (0.24, 12.6), (0.38, 3.4), (0.56, 14.8), (0.72, 3.0), (0.88, 15.0), (1.0, 8.8)],
                       1.8, 9, mats, lod, open_through=True, simplify_lod1=True, seed=54.8)

    _stepped_wall(m, 3.8, -44.2, 3.8, -10.5, 1.9, 0.6,
                  [(0.0, 13.6), (0.35, 11.4), (0.65, 15.8), (1.0, 5.2)], mats["stone_warm"], seed=55.2)
    _stepped_wall(m, 38.5, -43.8, 38.5, -10.5, 1.9, 0.6,
                  [(0.0, 15.8), (0.40, 12.0), (0.70, 14.4), (1.0, 9.6)], mats["stone_pale"], seed=55.9)
    _stepped_wall(m, -26.0, -44.5, -26.0, -12.0, 1.8, 0.6,
                  [(0.0, 5.6), (0.35, 14.2), (0.72, 13.0), (1.0, 5.4)], mats["stone_aged"], seed=56.4)

    # ------------------------------------------------------------------
    # 7. BROAD LUMPY RUBBLE FIELDS, BOMB CRATERS, TUMBLED SLABS & CHARRED BEAMS
    # ------------------------------------------------------------------
    if lod < 2:
        craters = [
            (-76.0, 14.0, 7.8, 1.1), (-52.0, -16.0, 8.4, 2.2), (-36.0, 14.0, 7.4, 3.3),
            (-16.0, -14.0, 8.8, 4.4), (-16.0, 34.0, 7.6, 5.5), (14.0, -16.0, 8.2, 6.6),
            (28.0, 20.0, 7.8, 7.7), (54.0, 14.0, 8.2, 8.8), (68.0, -14.0, 7.4, 9.9),
            (84.0, 16.0, 8.0, 10.1), (-78.0, 44.0, 7.2, 11.2), (-46.0, 44.0, 7.0, 12.3),
        ]
        c_segs = 8 if lod == 0 else 6
        for idx, (cx, cy, cr, sd) in enumerate(craters):
            if lod == 1 and idx % 2 == 1:
                continue
            _crater(m, cx, cy, cr, 0.65, mats, segs=c_segs, seed=sd)

    mounds = [
        (18.0, 14.5, 20.0, 15.0, 0.7, 8.4, mats["rubble_dust"], mats["rubble_mid"], 0.4),
        (37.0, 15.0, 20.5, 16.0, 0.7, 10.2, mats["rubble_dust"], mats["rubble_dark"], 1.3),
        (54.0, 16.0, 18.5, 14.5, 0.7, 9.0, mats["rubble_dust"], mats["rubble_mid"], 2.2),
        (69.0, 16.0, 15.5, 13.0, 0.7, 7.4, mats["rubble_mid"], mats["rubble_dark"], 3.1),
        (44.0, 36.0, 16.0, 11.5, 0.7, 7.2, mats["rubble_dust"], mats["rubble_mid"], 3.9),
        (20.0, 38.0, 16.5, 12.0, 0.7, 6.6, mats["rubble_mid"], mats["rubble_dark"], 4.5),
        (-16.0, 14.5, 20.5, 15.5, 0.7, 7.0, mats["rubble_dust"], mats["rubble_mid"], 5.1),
        (-28.0, 38.0, 18.0, 14.0, 0.7, 7.4, mats["rubble_dust"], mats["rubble_dark"], 5.9),
        (-10.0, 48.0, 16.5, 12.0, 0.7, 6.4, mats["rubble_mid"], mats["rubble_dark"], 6.6),
        (-52.0, 38.0, 19.0, 15.0, 0.7, 7.6, mats["rubble_dust"], mats["rubble_mid"], 7.3),
        (-52.0, 14.0, 18.0, 14.0, 0.7, 6.6, mats["rubble_mid"], mats["rubble_dark"], 8.1),
        (-74.0, 14.0, 21.0, 15.0, 0.7, 6.8, mats["rubble_dust"], mats["rubble_mid"], 8.9),
        (-78.0, -10.0, 18.0, 14.0, 0.7, 7.2, mats["rubble_mid"], mats["rubble_dark"], 9.5),
        (-82.0, 44.0, 19.0, 15.0, 0.7, 7.4, mats["rubble_dust"], mats["rubble_mid"], 10.3),
        (-95.0, -48.0, 14.5, 13.0, 9.7, 6.0, mats["rubble_dust"], mats["rubble_dark"], 11.8),
        (-80.0, -48.0, 14.5, 13.0, 9.7, 5.2, mats["rubble_mid"], mats["stone_char"], 12.5),
        (-88.0, -30.0, 16.5, 12.0, 9.7, 5.6, mats["rubble_dust"], mats["rubble_mid"], 13.2),
        (-34.0, -37.0, 18.5, 13.5, 0.7, 7.2, mats["rubble_dust"], mats["rubble_mid"], 14.0),
        (-14.0, -37.0, 19.5, 14.0, 0.7, 7.8, mats["rubble_dust"], mats["rubble_dark"], 14.8),
        (3.0, -36.0, 17.5, 13.0, 0.7, 6.8, mats["rubble_dust"], mats["rubble_mid"], 15.6),
        (-42.0, -18.0, 17.5, 13.5, 0.7, 6.4, mats["rubble_mid"], mats["rubble_dark"], 16.3),
        (-14.0, -16.0, 18.0, 13.5, 0.7, 7.0, mats["rubble_dust"], mats["rubble_mid"], 17.1),
        (22.0, -20.0, 19.5, 14.5, 0.7, 7.4, mats["rubble_dust"], mats["rubble_dark"], 17.9),
        (52.0, -22.0, 18.0, 14.0, 0.7, 6.8, mats["rubble_mid"], mats["rubble_dark"], 18.6),
        (84.0, -6.0, 16.5, 18.0, 0.7, 6.6, mats["rubble_dust"], mats["rubble_mid"], 19.4),
        (90.0, 22.0, 16.0, 16.5, 0.7, 6.2, mats["rubble_mid"], mats["rubble_dark"], 20.1),
        (72.0, 40.0, 18.0, 13.0, 0.7, 6.6, mats["rubble_dust"], mats["rubble_dark"], 20.9),
    ]
    mound_segs = (8, 6, 5)[lod]
    for idx, (cx, cy, rx, ry, zb, h, m_top, m_side, sd) in enumerate(mounds):
        if lod == 2 and idx % 2 == 1:
            continue
        _rubble_heap(m, cx, cy, rx, ry, zb, h, m_top, m_side, segs=mound_segs, seed=sd)

    # Angular tumbled limestone slabs & collapsed vault chunks
    n_blocks = (108, 32, 0)[lod]
    block_mats = (
        mats["rubble_dust"], mats["stone_pale"], mats["rubble_mid"],
        mats["stone_aged"], mats["stone_char"], mats["rubble_dark"],
    )
    for i in range(n_blocks):
        u = _h01(i, 101.3, 1.7)
        v = _h01(i, 107.9, 2.9)
        rx = -98.0 + u * 194.0
        ry = -44.0 + v * 102.0
        if rx > 74.0 and ry < -43.0 + (rx - 74.0) * 2.2:
            continue
        if rx > 46.0 and ry > 56.0 - (rx - 46.0) * 0.32:
            continue
        if rx < -68.0 and ry < -46.0:
            cz = 11.2 + _h01(i, 113.1, 3.3) * 4.2
        else:
            cz = 2.8 + _h01(i, 113.1, 3.3) * 5.6
        bw = 1.9 + _h01(i, 127.7, 4.1) * 3.8
        bd = 1.6 + _h01(i, 131.9, 5.2) * 3.2
        bh = 1.1 + _h01(i, 137.3, 6.4) * 2.2
        yaw = _h01(i, 149.1, 7.8) * math.tau
        tx = (_h01(i, 151.7, 8.5) - 0.5) * 0.42
        ty = (_h01(i, 157.3, 9.1) - 0.5) * 0.42
        bmat = block_mats[int(_h01(i, 163.9, 10.2) * len(block_mats))]
        _tilted_slab(m, rx, ry, cz, bw, bd, bh, yaw, tx, ty, bmat)

    # Charred broken roof trusses & rafters jutting out of the rubble heaps
    if lod == 0:
        beams = [
            ((-24.0, 12.0, 6.2), (-10.0, 19.0, 9.2)),
            ((-18.0, -34.0, 6.6), (-6.0, -28.0, 9.6)),
            ((16.0, 14.0, 8.2), (29.0, 9.0, 11.0)),
            ((36.0, 18.0, 9.4), (49.0, 12.0, 12.2)),
            ((52.0, 14.0, 8.6), (64.0, 20.0, 11.4)),
            ((-68.0, 16.0, 6.8), (-54.0, 10.0, 9.2)),
            ((-86.0, -40.0, 13.8), (-75.0, -48.0, 16.5)),
            ((20.0, -26.0, 7.0), (34.0, -18.0, 9.6)),
            ((-44.0, 38.0, 7.4), (-32.0, 44.0, 10.2)),
            ((-74.0, 42.0, 7.0), (-62.0, 36.0, 9.6)),
            ((48.0, -24.0, 6.4), (60.0, -18.0, 8.8)),
            ((78.0, 8.0, 6.0), (90.0, 16.0, 8.6)),
        ]
        for a, b in beams:
            m.beam(a, b, 0.50, mats["timber"], sides=4)


if __name__ == "__main__":
    export("monte-cassino-abbey", SIZE, build, grade=(0.0, 0.0))
