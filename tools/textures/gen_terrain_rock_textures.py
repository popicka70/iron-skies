#!/usr/bin/env python3
"""Generate seamless multi-archetype procedural alpine rock & scree textures (Spec 0165).

Original project-authored procedural asset generator (ADR-0015 / LICENSE-ASSETS.md;
see tools/textures/LICENSE and game/assets/terrain/rock/LICENSE).

Outputs (1024x1024 linear data, tileable, deterministic, zero periodic waffle grids):
  Cliff Archetypes (4 pairs, detail RGBA + BC5 tangent normal RGB):
    0: rock_cliff_{detail,normal}.png             -- Crystalline granite / granodiorite
    1: rock_cliff_limestone_{detail,normal}.png   -- Stratified limestone / dolomite
    2: rock_cliff_gneiss_{detail,normal}.png      -- Dark gneiss / gabbro / volcanic
    3: rock_cliff_arid_{detail,normal}.png        -- Arid rilled sedimentary / volcanic
  Scree / Talus Variants (2 pairs, detail RGBA + BC5 tangent normal RGB):
    0: rock_scree_{detail,normal}.png             -- Angular granite / crystalline talus
    1: rock_scree_calcareous_{detail,normal}.png  -- Pale sorted calcareous ghiaioni scree

Detail RGBA channel packing:
  R = albedo / planar facet tonal variation (mean ~0.50)
  G = crisp geological height map [0..1] (for close-range POM & snow ledges)
  B = deep crevice / dihedral cavity AO (0.08..1.0)
  A = vertical water-streak / runoff & roughness mask [0..1]
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "game" / "assets" / "terrain" / "rock"


def periodic_fft_noise(
    size: int, freq_x: float, freq_y: float, rng: np.random.Generator,
    angle_deg: float = 0.0,
) -> np.ndarray:
    """Tileable smooth band-limited noise via FFT in [0, 1]."""
    white = rng.standard_normal((size, size))
    spec = np.fft.fft2(white)
    fx = np.fft.fftfreq(size) * size
    fy = np.fft.fftfreq(size) * size
    gx, gy = np.meshgrid(fx, fy)
    if angle_deg != 0.0:
        c = math.cos(math.radians(angle_deg))
        s = math.sin(math.radians(angle_deg))
        rx = gx * c - gy * s
        ry = gx * s + gy * c
    else:
        rx, ry = gx, gy
    sx = max(1.0, freq_x)
    sy = max(1.0, freq_y)
    r2 = (rx / sx) ** 2 + (ry / sy) ** 2
    kernel = np.exp(-0.5 * r2) * np.sqrt(np.maximum(0.0, 1.0 - np.exp(-2.5 * r2)))
    out = np.real(np.fft.ifft2(spec * kernel)).astype(np.float32)
    out -= out.mean()
    std = float(out.std())
    if std > 1e-8:
        out /= std * 2.5
    return np.clip(out * 0.5 + 0.5, 0.0, 1.0)


def periodic_fbm(
    size: int, base_fx: float, base_fy: float, octaves: int,
    lacunarity: float, gain: float, rng: np.random.Generator,
    ridged: bool = False, angle_deg: float = 0.0,
) -> np.ndarray:
    """Multi-octave periodic FBM or ridged multifractal in [0, 1]."""
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    fx, fy = base_fx, base_fy
    weight = np.ones((size, size), dtype=np.float32)
    for oct_idx in range(octaves):
        # Irrational per-octave rotation prevents axis-aligned grid harmonics.
        rot = angle_deg + (oct_idx * 29.0 if angle_deg == 0.0 else oct_idx * 13.0)
        n = periodic_fft_noise(size, fx, fy, rng, angle_deg=rot)
        if ridged:
            r = 1.0 - np.abs(n * 2.0 - 1.0)
            r = r * r * weight
            weight = np.clip(r * 1.75, 0.25, 1.0)
            acc += r * amp
        else:
            acc += n * amp
        norm += amp
        fx *= lacunarity
        fy *= lacunarity
        amp *= gain
    acc /= max(norm, 1e-8)
    lo, hi = np.percentile(acc, [0.5, 99.5])
    return np.clip((acc - lo) / max(hi - lo, 1e-6), 0.0, 1.0)


def periodic_voronoi_facets(
    size: int,
    nx: int,
    ny: int,
    rng: np.random.Generator,
    jitter: float = 0.78,
    tilt_amp: float = 0.55,
    warp_u: np.ndarray | None = None,
    warp_v: np.ndarray | None = None,
    warp_amp: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Periodic 2D Voronoi planar-facet rock generator.

    Returns (plane_height, edge_dist, f1_dist, cell_tone), all float32 in [0, 1].
    - plane_height: flat tilted polygonal facets with sharp dihedral intersections
    - edge_dist:    distance to nearest Voronoi dihedral crease (0 at fracture crack)
    - f1_dist:      normalized distance to facet center
    - cell_tone:    discrete per-facet mineral tonal value
    """
    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    if warp_u is not None and warp_v is not None and warp_amp > 0.0:
        u = (u + (warp_u - 0.5) * warp_amp) % 1.0
        v = (v + (warp_v - 0.5) * warp_amp) % 1.0
    else:
        u = np.broadcast_to(u, (size, size))
        v = np.broadcast_to(v, (size, size))

    gx = u * nx
    gy = v * ny
    ix0 = np.floor(gx).astype(np.int32)
    iy0 = np.floor(gy).astype(np.int32)
    fx = gx - ix0
    fy = gy - iy0

    # Toroidal cell seed parameters
    ox = 0.5 + (rng.random((ny, nx), dtype=np.float32) - 0.5) * jitter
    oy = 0.5 + (rng.random((ny, nx), dtype=np.float32) - 0.5) * jitter
    cell_h = rng.uniform(0.22, 0.88, size=(ny, nx)).astype(np.float32)
    cell_tx = rng.uniform(-tilt_amp, tilt_amp, size=(ny, nx)).astype(np.float32)
    cell_ty = rng.uniform(-tilt_amp, tilt_amp, size=(ny, nx)).astype(np.float32)
    cell_tone_grid = rng.uniform(0.18, 0.88, size=(ny, nx)).astype(np.float32)

    d1 = np.full((size, size), 1e9, dtype=np.float32)
    d2 = np.full((size, size), 1e9, dtype=np.float32)
    best_dx = np.zeros((size, size), dtype=np.float32)
    best_dy = np.zeros((size, size), dtype=np.float32)
    best_h = np.zeros((size, size), dtype=np.float32)
    best_tx = np.zeros((size, size), dtype=np.float32)
    best_ty = np.zeros((size, size), dtype=np.float32)
    best_tone = np.zeros((size, size), dtype=np.float32)

    for dy_cell in (-1, 0, 1):
        cy = (iy0 + dy_cell) % ny
        for dx_cell in (-1, 0, 1):
            cx = (ix0 + dx_cell) % nx
            rx = (dx_cell + ox[cy, cx]) - fx
            ry = (dy_cell + oy[cy, cx]) - fy
            dist2 = rx * rx + ry * ry

            closer1 = dist2 < d1
            closer2 = (~closer1) & (dist2 < d2)

            d2 = np.where(closer1, d1, np.where(closer2, dist2, d2))
            d1 = np.where(closer1, dist2, d1)

            best_dx = np.where(closer1, rx, best_dx)
            best_dy = np.where(closer1, ry, best_dy)
            best_h = np.where(closer1, cell_h[cy, cx], best_h)
            best_tx = np.where(closer1, cell_tx[cy, cx], best_tx)
            best_ty = np.where(closer1, cell_ty[cy, cx], best_ty)
            best_tone = np.where(closer1, cell_tone_grid[cy, cx], best_tone)

    f1 = np.sqrt(np.maximum(d1, 1e-10))
    f2 = np.sqrt(np.maximum(d2, 1e-10))
    edge = np.clip((f2 - f1) * 1.45, 0.0, 1.0)
    f1_norm = np.clip(f1 / 0.85, 0.0, 1.0)

    # Planar angular slab height: flat plane tilted uniquely per Voronoi facet
    plane = best_h + best_tx * best_dx + best_ty * best_dy
    lo, hi = np.percentile(plane, [1.0, 99.0])
    plane_norm = np.clip((plane - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    return plane_norm, edge, f1_norm, best_tone


def irregular_bedding_profile(
    size: int,
    num_beds: int,
    rng: np.random.Generator,
    fold_v: np.ndarray,
    fold_amp: float = 0.045,
    dip_cycles: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Non-periodic irregular stepped sedimentary bedding benches & undercut cracks.

    Returns (shelf_height, undercut_crack, bed_tone) all in [0, 1].
    """
    # Irregular bed thicknesses summing exactly to 1.0 for seamless vertical wrapping.
    raw_thick = rng.uniform(0.45, 1.85, size=num_beds).astype(np.float32)
    raw_thick /= raw_thick.sum()
    edges = np.concatenate([[0.0], np.cumsum(raw_thick)])
    edges[-1] = 1.0
    bed_hard = rng.uniform(0.28, 0.96, size=num_beds).astype(np.float32)
    bed_tone_val = rng.uniform(0.24, 0.86, size=num_beds).astype(np.float32)

    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    dip = dip_cycles * np.sin(2.0 * math.pi * u) if dip_cycles > 0.0 else 0.0
    bv = (v + dip + (fold_v - 0.5) * fold_amp) % 1.0

    # Locate which irregular bed each pixel lies inside
    bed_idx = np.searchsorted(edges[1:], bv, side="right")
    bed_idx = np.clip(bed_idx, 0, num_beds - 1)

    b0 = edges[bed_idx]
    b1 = edges[bed_idx + 1]
    local_t = np.clip((bv - b0) / np.maximum(b1 - b0, 1e-5), 0.0, 1.0)

    # Sharp overhang step near bottom of each bed, flat ledge shelf near top
    step_profile = np.clip((local_t - 0.07) / 0.93, 0.0, 1.0) ** 0.42
    shelf = bed_hard[bed_idx] * (0.48 + 0.52 * step_profile)
    # Sharp dark shadow undercut right at the bed seam
    dist_seam = np.minimum(local_t, 1.0 - local_t)
    crack = np.clip(dist_seam / 0.09, 0.0, 1.0) ** 0.72
    tone = bed_tone_val[bed_idx] * (0.86 + 0.14 * step_profile)
    return shelf.astype(np.float32), crack.astype(np.float32), tone.astype(np.float32)


def generate_water_streaks(
    size: int,
    rng: np.random.Generator,
    warp_u: np.ndarray,
    crack_mask: np.ndarray,
    density: float = 0.55,
) -> np.ndarray:
    """Non-periodic vertical dark water/algae runoff streaks down cliff faces."""
    # Strongly vertically elongated bands warped horizontally so streaks meander naturally
    band_a = periodic_fft_noise(size, 11.0, 1.5, rng, angle_deg=0.0)
    band_b = periodic_fft_noise(size, 23.0, 2.5, rng, angle_deg=3.0)
    band_c = periodic_fft_noise(size, 41.0, 4.0, rng, angle_deg=-2.0)
    v_break = periodic_fbm(size, 3.0, 2.0, 3, 2.0, 0.55, rng)

    # Subtle horizontal meander along vertical drop
    h_idx = (np.arange(size, dtype=np.float32)[None, :] + (warp_u - 0.5) * 28.0) % size
    v_idx = np.arange(size, dtype=np.float32)[:, None]
    x0 = np.floor(h_idx).astype(np.int32)
    y0 = v_idx.astype(np.int32)
    s_raw = 0.45 * band_a[y0, x0] + 0.35 * band_b[y0, x0] + 0.20 * band_c[y0, x0]

    # Concentrate into discrete runoff channels fed by upper fractures
    thresh = 0.62 - 0.14 * density
    streaks = np.clip((s_raw - thresh) / max(1.0 - thresh, 0.15), 0.0, 1.0) ** 1.45
    streaks *= (0.45 + 0.55 * v_break) * (0.65 + 0.35 * (1.0 - crack_mask))
    lo, hi = np.percentile(streaks, [5.0, 99.2])
    return np.clip((streaks - lo) / max(hi - lo, 1e-5), 0.0, 1.0).astype(np.float32)


def normal_from_height(height: np.ndarray, strength: float) -> np.ndarray:
    """Periodic Sobel tangent-space normal map (RGB uint8) from float32 height."""
    hl = np.roll(height, 1, axis=1)
    hr = np.roll(height, -1, axis=1)
    hu = np.roll(height, 1, axis=0)
    hd = np.roll(height, -1, axis=0)
    hul = np.roll(hu, 1, axis=1)
    hur = np.roll(hu, -1, axis=1)
    hdl = np.roll(hd, 1, axis=1)
    hdr = np.roll(hd, -1, axis=1)

    gx = ((hur + 2.0 * hr + hdr) - (hul + 2.0 * hl + hdl)) * (0.125 * strength)
    gy = ((hdl + 2.0 * hd + hdr) - (hul + 2.0 * hu + hur)) * (0.125 * strength)

    nx = -gx
    ny = -gy
    nz = np.ones_like(nx)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    rgb = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)


def normalize_percentile(arr: np.ndarray, p_lo: float = 0.5, p_hi: float = 99.5) -> np.ndarray:
    lo, hi = np.percentile(arr, [p_lo, p_hi])
    return np.clip((arr - lo) / max(hi - lo, 1e-6), 0.0, 1.0).astype(np.float32)


def save_pair(
    out_dir: Path,
    stem: str,
    albedo: np.ndarray,
    height: np.ndarray,
    cavity: np.ndarray,
    streak_mask: np.ndarray,
    normal_strength: float,
) -> None:
    albedo_norm = np.clip(albedo * (0.50 / max(float(albedo.mean()), 1e-5)), 0.06, 0.96)
    detail_rgba = np.stack([
        np.clip(albedo_norm * 255.0 + 0.5, 0, 255),
        np.clip(height * 255.0 + 0.5, 0, 255),
        np.clip(cavity * 255.0 + 0.5, 0, 255),
        np.clip(streak_mask * 255.0 + 0.5, 0, 255),
    ], axis=-1).astype(np.uint8)
    normal_rgb = normal_from_height(height, strength=normal_strength)

    det_path = out_dir / f"{stem}_detail.png"
    nrm_path = out_dir / f"{stem}_normal.png"
    Image.fromarray(detail_rgba, "RGBA").save(det_path, optimize=True)
    Image.fromarray(normal_rgb, "RGB").save(nrm_path, optimize=True)
    print(
        f"Wrote {det_path.name} & {nrm_path.name} ({height.shape[0]}x{height.shape[1]}, "
        f"alb={albedo_norm.mean():.3f}, h_std={height.std():.3f}, ao_min={cavity.min():.2f}, "
        f"streak={streak_mask.mean():.3f})"
    )


def generate_archetype_0_granite(out_dir: Path, size: int = 1024) -> None:
    """Archetype 0: Crystalline granite / granodiorite (Tatras, Western Alps).
    Sharp angular dihedral cliff buttresses, cleaved rock planes, and broken fault clefts
    (zero uniform cobblestone rings, zero horizontal sedimentary stripes).
    """
    rng = np.random.default_rng(194401)
    warp_u = periodic_fbm(size, 2.5, 2.5, 3, 2.0, 0.52, rng)
    warp_v = periodic_fbm(size, 2.5, 2.5, 3, 2.0, 0.52, rng)
    fine_u = periodic_fbm(size, 7.0, 7.0, 2, 2.0, 0.50, rng)
    fine_v = periodic_fbm(size, 7.0, 7.0, 2, 2.0, 0.50, rng)

    # Large cleaved planar rock facets (tilted slabs; cracks gated selectively so no cobblestone outlines!)
    p_macro, e_macro, _, t_macro = periodic_voronoi_facets(
        size, 5, 4, rng, jitter=0.88, tilt_amp=0.72, warp_u=warp_u, warp_v=warp_v, warp_amp=0.09)
    p_mid, e_mid, _, t_mid = periodic_voronoi_facets(
        size, 11, 9, rng, jitter=0.86, tilt_amp=0.62, warp_u=fine_u, warp_v=fine_v, warp_amp=0.055)

    # Steep conjugate angular cliff buttress ribs (+64 deg / -54 deg, non-periodic warped)
    rib_a = periodic_fbm(size, 5.5, 3.0, 5, 2.07, 0.54, rng, ridged=True, angle_deg=64.0)
    rib_b = periodic_fbm(size, 6.5, 3.5, 5, 2.05, 0.53, rng, ridged=True, angle_deg=-54.0)
    crag_fine = periodic_fbm(size, 22.0, 20.0, 4, 2.03, 0.55, rng, ridged=True, angle_deg=19.0)
    spall = periodic_fbm(size, 54.0, 54.0, 3, 2.0, 0.54, rng, ridged=True)

    # Selective deep fault clefts (only break open along major fracture zones, not around every cell)
    fault_zone = periodic_fbm(size, 3.5, 3.5, 3, 2.0, 0.50, rng)
    cleft_macro = 1.0 - (1.0 - np.clip(e_macro / 0.11, 0.0, 1.0) ** 0.70) * np.clip(fault_zone * 1.55 - 0.25, 0.15, 1.0)
    # Sharp dihedral valleys where steep conjugate ribs trough
    rib_blend = 0.56 * np.maximum(rib_a, rib_b * 0.92) + 0.44 * (0.5 * rib_a + 0.5 * rib_b)
    rib_valley = np.clip((rib_blend - 0.14) / 0.42, 0.0, 1.0) ** 0.80
    # Secondary jagged fractures strictly inside shadowed zones
    cleft_mid = 1.0 - (1.0 - np.clip(e_mid / 0.10, 0.0, 1.0) ** 0.80) * (1.0 - rib_blend) * 0.65

    all_cracks = (0.34 + 0.66 * cleft_macro) * (0.36 + 0.64 * rib_valley) * (0.62 + 0.38 * cleft_mid)

    # Combine planar tilted slabs with jagged angular ribs so faces have crisp flat facets + sharp arêtes
    height = (
        0.38 * rib_blend
        + 0.28 * p_macro
        + 0.16 * p_mid
        + 0.13 * crag_fine
        + 0.05 * spall
    )
    height = height * (0.52 + 0.48 * all_cracks)
    height = normalize_percentile(height)

    cavity = np.clip(all_cracks * (0.50 + 0.50 * height), 0.08, 1.0)
    cavity = np.clip((cavity - 0.04) / 0.92, 0.08, 1.0)

    exposed = np.clip((height - 0.52) / 0.48, 0.0, 1.0) ** 1.15
    albedo = (
        0.26
        + 0.22 * rib_blend
        + 0.18 * t_macro
        + 0.10 * t_mid
        + 0.22 * exposed
        + 0.08 * (crag_fine - 0.5)
        + 0.04 * (spall - 0.5)
    ) * (0.32 + 0.68 * cavity)

    streaks = generate_water_streaks(size, rng, warp_u, all_cracks, density=0.42)
    save_pair(out_dir, "rock_cliff", albedo, height, cavity, streaks, normal_strength=17.0)


def generate_archetype_1_limestone(out_dir: Path, size: int = 1024) -> None:
    """Archetype 1: Stratified limestone / dolomite (Dolomites, Nordkette, Pyrenees, Karst).
    Irregular stepped horizontal bedding benches (cenge/fajas) intersected by deep fluted
    vertical chimneys & protruding cathedral buttresses (zero stone-brick masonry grid).
    """
    rng = np.random.default_rng(194402)
    fold_u = periodic_fbm(size, 2.5, 2.5, 3, 2.0, 0.50, rng)
    fold_v = periodic_fbm(size, 2.5, 2.5, 3, 2.0, 0.50, rng)
    fine_v = periodic_fbm(size, 7.0, 7.0, 2, 2.0, 0.50, rng)

    # Irregular non-periodic stepped horizontal bedding benches
    shelf_a, bed_crack_a, bed_tone_a = irregular_bedding_profile(
        size, num_beds=9, rng=rng, fold_v=fold_v, fold_amp=0.055, dip_cycles=0.012)
    shelf_b, bed_crack_b, bed_tone_b = irregular_bedding_profile(
        size, num_beds=23, rng=rng, fold_v=fine_v, fold_amp=0.025, dip_cycles=0.0)

    # Fluted vertical cathedral pillars & irregular deep vertical chimneys (organic ridged, NOT brick cells)
    pillar_v = periodic_fbm(size, 8.5, 2.2, 5, 2.05, 0.54, rng, ridged=True, angle_deg=2.0)
    chimney_cut = periodic_fbm(size, 5.0, 1.5, 4, 2.08, 0.52, rng, ridged=True, angle_deg=-4.0)
    slab_p, _, _, slab_t = periodic_voronoi_facets(
        size, 7, 6, rng, jitter=0.85, tilt_amp=0.52, warp_u=fold_u, warp_v=fold_v, warp_amp=0.07)
    spall = periodic_fbm(size, 36.0, 32.0, 4, 2.03, 0.54, rng, ridged=True)

    # Discontinuous horizontal undercut shadows + deep vertical chimney clefts
    seam_mod = np.clip(0.30 + 0.90 * periodic_fbm(size, 4.0, 5.0, 3, 2.0, 0.5, rng), 0.20, 1.0)
    bed_crack = (1.0 - (1.0 - bed_crack_a) * seam_mod) * (0.70 + 0.30 * bed_crack_b)
    v_gully = np.clip((chimney_cut - 0.12) / 0.40, 0.0, 1.0) ** 0.72
    all_cracks = (0.34 + 0.66 * bed_crack) * (0.32 + 0.68 * v_gully)

    height = (
        0.34 * shelf_a
        + 0.12 * shelf_b
        + 0.28 * pillar_v
        + 0.16 * slab_p
        + 0.10 * spall
    )
    height = height * (0.50 + 0.50 * all_cracks)
    height = normalize_percentile(height)

    cavity = np.clip(all_cracks * (0.54 + 0.46 * height), 0.10, 1.0)
    cavity = np.clip((cavity - 0.05) / 0.90, 0.10, 1.0)

    overhang_bright = np.clip((shelf_a - 0.45) / 0.55, 0.0, 1.0)
    albedo = (
        0.28
        + 0.26 * bed_tone_a
        + 0.10 * bed_tone_b
        + 0.18 * pillar_v
        + 0.10 * slab_t
        + 0.14 * overhang_bright
        + 0.06 * (spall - 0.5)
    ) * (0.38 + 0.62 * cavity)

    streaks = generate_water_streaks(size, rng, fold_u, all_cracks, density=0.70)
    save_pair(out_dir, "rock_cliff_limestone", albedo, height, cavity, streaks, normal_strength=16.5)


def generate_archetype_2_gneiss(out_dir: Path, size: int = 1024) -> None:
    """Archetype 2: Dark Precambrian gneiss / gabbro / volcanic (Norway Fjords, Scotland).
    Massive glacially scoured steep buttress ribs, deep V-gullies, pale rockfall scars,
    and bold vertical jet-black water/algae runoff channels.
    """
    rng = np.random.default_rng(194403)
    warp_u = periodic_fbm(size, 2.5, 2.0, 3, 2.0, 0.52, rng)
    warp_v = periodic_fbm(size, 2.5, 2.0, 3, 2.0, 0.52, rng)

    # Massive steep glacial buttresses & deep vertical/steep V-gullies
    but_a = periodic_fbm(size, 6.5, 2.4, 5, 2.06, 0.54, rng, ridged=True, angle_deg=76.0)
    but_b = periodic_fbm(size, 7.5, 2.8, 5, 2.04, 0.53, rng, ridged=True, angle_deg=-71.0)
    p_slab, e_slab, _, t_slab = periodic_voronoi_facets(
        size, 6, 4, rng, jitter=0.86, tilt_amp=0.68, warp_u=warp_u, warp_v=warp_v, warp_amp=0.08)
    crag_mid = periodic_fbm(size, 18.0, 14.0, 4, 2.05, 0.55, rng, ridged=True, angle_deg=14.0)
    micro = periodic_fbm(size, 52.0, 52.0, 3, 2.0, 0.54, rng, ridged=True)

    buttress = 0.58 * np.maximum(but_a, but_b * 0.90) + 0.42 * (0.5 * but_a + 0.5 * but_b)
    v_gully = np.clip((buttress - 0.14) / 0.40, 0.0, 1.0) ** 0.72
    fault_gate = np.clip(periodic_fbm(size, 3.0, 2.5, 3, 2.0, 0.5, rng) * 1.6 - 0.35, 0.10, 1.0)
    slab_fault = 1.0 - (1.0 - np.clip(e_slab / 0.10, 0.0, 1.0) ** 0.65) * fault_gate
    all_cracks = (0.30 + 0.70 * v_gully) * (0.38 + 0.62 * slab_fault)

    height = (
        0.44 * buttress
        + 0.26 * p_slab
        + 0.22 * crag_mid
        + 0.08 * micro
    )
    height = height * (0.48 + 0.52 * all_cracks)
    height = normalize_percentile(height)

    cavity = np.clip(all_cracks * (0.46 + 0.54 * height), 0.07, 1.0)
    cavity = np.clip((cavity - 0.04) / 0.92, 0.07, 1.0)

    # Occasional paler fresh rockfall scars on select convex slabs
    fresh_scar = np.clip((t_slab - 0.74) / 0.14, 0.0, 1.0) * np.clip((height - 0.46) / 0.54, 0.0, 1.0)
    albedo = (
        0.24
        + 0.24 * buttress
        + 0.18 * t_slab
        + 0.14 * crag_mid
        + 0.14 * height
        + 0.26 * fresh_scar
        + 0.05 * (micro - 0.5)
    ) * (0.30 + 0.70 * cavity)

    streaks = generate_water_streaks(size, rng, warp_u, all_cracks, density=0.90)
    save_pair(out_dir, "rock_cliff_gneiss", albedo, height, cavity, streaks, normal_strength=18.0)


def generate_archetype_3_arid(out_dir: Path, size: int = 1024) -> None:
    """Archetype 3: Arid rilled sedimentary & volcanic crags (High Atlas).
    Dense dendritic down-slope rill gullies cutting irregular sedimentary strata & blocks.
    """
    rng = np.random.default_rng(194404)
    warp_u = periodic_fbm(size, 3.5, 3.5, 3, 2.0, 0.52, rng)
    warp_v = periodic_fbm(size, 3.5, 3.5, 3, 2.0, 0.52, rng)

    # Dendritic rill erosion ridges running primarily down-slope (vertical V)
    rill_macro = periodic_fbm(size, 10.0, 3.0, 4, 2.05, 0.54, rng, ridged=True, angle_deg=6.0)
    rill_fine = periodic_fbm(size, 24.0, 7.0, 4, 2.05, 0.56, rng, ridged=True, angle_deg=-9.0)
    shelf, bed_crack, bed_tone = irregular_bedding_profile(
        size, num_beds=15, rng=rng, fold_v=warp_v, fold_amp=0.055, dip_cycles=0.025)
    p_block, e_block, _, t_block = periodic_voronoi_facets(
        size, 16, 14, rng, jitter=0.84, tilt_amp=0.52, warp_u=warp_u, warp_v=warp_v, warp_amp=0.04)
    dust = periodic_fbm(size, 64.0, 64.0, 2, 2.0, 0.5, rng)

    c_block = np.clip(e_block / 0.16, 0.0, 1.0) ** 0.72
    rill_cut = np.clip(0.30 + 0.70 * rill_macro, 0.18, 1.0) * (0.55 + 0.45 * rill_fine)
    all_cracks = rill_cut * (0.48 + 0.52 * bed_crack) * (0.55 + 0.45 * c_block)

    height = (
        0.34 * rill_macro
        + 0.22 * rill_fine
        + 0.22 * shelf
        + 0.17 * p_block
        + 0.05 * dust
    )
    height = height * (0.46 + 0.54 * all_cracks)
    height = normalize_percentile(height)

    cavity = np.clip(all_cracks * (0.52 + 0.48 * height), 0.10, 1.0)
    albedo = (
        0.28
        + 0.26 * bed_tone
        + 0.20 * rill_macro
        + 0.14 * t_block
        + 0.10 * height
        + 0.05 * (dust - 0.5)
    ) * (0.36 + 0.64 * cavity)

    streaks = generate_water_streaks(size, rng, warp_u, all_cracks, density=0.25)
    save_pair(out_dir, "rock_cliff_arid", albedo, height, cavity, streaks, normal_strength=15.0)


def generate_scree_variant(
    out_dir: Path,
    stem: str,
    seed: int,
    coarse_n: int,
    mid_n: int,
    fine_n: int,
    chute_contrast: float,
    normal_strength: float,
    size: int = 1024,
) -> None:
    """Angular unsorted scree / talus cone with down-slope (V-aligned) debris chutes."""
    rng = np.random.default_rng(seed)
    warp_u = periodic_fbm(size, 4.0, 2.0, 3, 2.0, 0.52, rng)
    warp_v = periodic_fbm(size, 4.0, 2.0, 3, 2.0, 0.52, rng)

    # Non-periodic down-slope (vertical V) sorting chutes & debris tongues
    chutes = periodic_fbm(size, 6.0, 1.6, 4, 2.05, 0.52, rng, angle_deg=0.0)
    chute_fine = periodic_fbm(size, 16.0, 3.0, 3, 2.05, 0.54, rng, angle_deg=4.0)

    # Packed multi-scale angular talus rocks & cobbles via periodic Voronoi facets
    p_c, e_c, f1_c, t_c = periodic_voronoi_facets(
        size, coarse_n, coarse_n, rng, jitter=0.86, tilt_amp=0.58, warp_u=warp_u, warp_v=warp_v, warp_amp=0.025)
    p_m, e_m, f1_m, t_m = periodic_voronoi_facets(
        size, mid_n, mid_n, rng, jitter=0.86, tilt_amp=0.52, warp_u=warp_v, warp_v=warp_u, warp_amp=0.015)
    p_f, e_f, _, t_f = periodic_voronoi_facets(
        size, fine_n, fine_n, rng, jitter=0.84, tilt_amp=0.40)

    # Emergent angular boulders concentrated in boulder lobes
    boulder_mask = np.clip((chutes - 0.36) / 0.64, 0.0, 1.0)
    boulder_h = np.clip(1.0 - f1_c * 0.92, 0.0, 1.0) * (0.55 + 0.45 * p_c) * boulder_mask
    cobble_h = np.clip(1.0 - f1_m * 0.88, 0.0, 1.0) * (0.55 + 0.45 * p_m)

    gap_c = np.clip(e_c / 0.16, 0.0, 1.0) ** 0.70
    gap_m = np.clip(e_m / 0.18, 0.0, 1.0) ** 0.75
    gap_f = np.clip(e_f / 0.20, 0.0, 1.0) ** 0.82
    inter_stone = (1.0 - boulder_mask * 0.55 * (1.0 - gap_c)) * (0.45 + 0.55 * gap_m) * (0.72 + 0.28 * gap_f)

    height = (
        0.24 * chutes
        + 0.12 * chute_fine
        + 0.28 * boulder_h
        + 0.22 * cobble_h
        + 0.14 * p_f
    )
    height = height * (0.54 + 0.46 * inter_stone)
    height = normalize_percentile(height)

    cavity = np.clip(inter_stone * (0.50 + 0.50 * height), 0.12, 1.0)
    albedo = (
        0.30
        + chute_contrast * chutes
        + 0.12 * chute_fine
        + 0.16 * t_c * boulder_mask
        + 0.16 * t_m
        + 0.12 * t_f
    ) * (0.44 + 0.56 * cavity)

    # Channel A stores subtle down-slope damp/sorting mask
    damp_chute = np.clip((1.0 - chutes) * 0.65 + (1.0 - cavity) * 0.35, 0.0, 1.0)
    save_pair(out_dir, stem, albedo, height, cavity, damp_chute, normal_strength=normal_strength)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    generate_archetype_0_granite(OUT_DIR, size=1024)
    generate_archetype_1_limestone(OUT_DIR, size=1024)
    generate_archetype_2_gneiss(OUT_DIR, size=1024)
    generate_archetype_3_arid(OUT_DIR, size=1024)
    generate_scree_variant(
        OUT_DIR, "rock_scree", seed=194421,
        coarse_n=18, mid_n=42, fine_n=92, chute_contrast=0.22, normal_strength=13.0, size=1024)
    generate_scree_variant(
        OUT_DIR, "rock_scree_calcareous", seed=194422,
        coarse_n=26, mid_n=58, fine_n=116, chute_contrast=0.30, normal_strength=11.0, size=1024)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
