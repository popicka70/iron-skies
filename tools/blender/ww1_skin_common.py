"""Shared pure-Python/NumPy 4K PBR texture synthesis utilities for WW1 aircraft skins.

Runs under system Python (no `bpy` dependency). Provides deterministic 3D world-space
value noise, doped-linen rib scalloping, OpenGL +Y tangent-space normal generation,
and clean analytical WW1 national insignia (1917 Eisernes Kreuz, 1918 Balkenkreuz,
French tricolor cocardes, British RFC/RNAS roundels & fin flashes — zero swastikas).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def _hash3(ix: np.ndarray, iy: np.ndarray, iz: np.ndarray, seed: int) -> np.ndarray:
    h = (
        ix.astype(np.int64) * 374761393
        + iy.astype(np.int64) * 668265263
        + iz.astype(np.int64) * 2147483647
        + seed * 1274126177
    )
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFF).astype(np.float32) / 65535.0


def value_noise_3d(x: np.ndarray, y: np.ndarray, z: np.ndarray, scale: float, seed: int) -> np.ndarray:
    xs = x * scale
    ys = y * scale
    zs = z * scale
    ix = np.floor(xs).astype(np.int32)
    iy = np.floor(ys).astype(np.int32)
    iz = np.floor(zs).astype(np.int32)
    fx = xs - ix
    fy = ys - iy
    fz = zs - iz
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)

    c000 = _hash3(ix, iy, iz, seed)
    c100 = _hash3(ix + 1, iy, iz, seed)
    c010 = _hash3(ix, iy + 1, iz, seed)
    c110 = _hash3(ix + 1, iy + 1, iz, seed)
    c001 = _hash3(ix, iy, iz + 1, seed)
    c101 = _hash3(ix + 1, iy, iz + 1, seed)
    c011 = _hash3(ix, iy + 1, iz + 1, seed)
    c111 = _hash3(ix + 1, iy + 1, iz + 1, seed)

    c00 = c000 + ux * (c100 - c000)
    c10 = c010 + ux * (c110 - c010)
    c01 = c001 + ux * (c101 - c001)
    c11 = c011 + ux * (c111 - c011)
    c0 = c00 + uy * (c10 - c00)
    c1 = c01 + uy * (c11 - c01)
    return c0 + uz * (c1 - c0)


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def load_bake_buffers(cache_dir: str, texture_dir: str, aircraft_id: str) -> dict:
    """Load 4K pos/nrm/tag buffers + 2K Cycles AO upsampled to 4K."""
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    pos = np.load(cache / "pos.npy") - 10.0
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0
    tag_buf = np.load(cache / "tag.npy")

    H, W = pos.shape[:2]
    X, Y, Z = pos[:, :, 0], pos[:, :, 1], pos[:, :, 2]
    Nx, Ny, Nz = nrm[:, :, 0], nrm[:, :, 1], nrm[:, :, 2]
    n_len = np.maximum(np.sqrt(Nx * Nx + Ny * Ny + Nz * Nz), 1e-6)
    Nx /= n_len
    Ny /= n_len
    Nz /= n_len

    tag = np.rint(tag_buf[:, :, 0] * 10.0).astype(np.int32)
    valid = tag_buf[:, :, 1] > 0.5

    ao_src = cache / "ao_raw.png"
    if not ao_src.exists():
        ao_src = out / f"{aircraft_id}_camo_ao.png"
    if ao_src.exists():
        ao_img = Image.open(ao_src).convert("L").resize((W, H), Image.Resampling.BILINEAR)
        ao_4k = np.asarray(ao_img, dtype=np.float32) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    return {
        "H": H, "W": W, "X": X, "Y": Y, "Z": Z, "absX": np.abs(X),
        "Nx": Nx, "Ny": Ny, "Nz": Nz, "tag": tag, "valid": valid,
        "ao_4k": ao_4k, "out": out,
    }


def paint_eisernes_kreuz(
    albedo: np.ndarray,
    mark_mask: np.ndarray,
    surface_mask: np.ndarray,
    du: np.ndarray,
    dv: np.ndarray,
    half_size: float,
    grain: np.ndarray,
    white_field: bool = False,
    border_frac: float = 0.14,
) -> tuple[np.ndarray, np.ndarray]:
    """Paint an authentic 1916–1917 Imperial German Eisernes Kreuz (flared cross pattée, zero swastikas)."""
    col_white = np.array([232, 228, 214], dtype=np.float32) / 255.0 * grain
    col_black = np.array([24, 24, 24], dtype=np.float32) / 255.0 * grain

    au = np.abs(du) / max(half_size, 1e-4)
    av = np.abs(dv) / max(half_size, 1e-4)
    aa = 0.015

    out = albedo
    m = mark_mask

    if white_field:
        sq = np.maximum(au, av)
        w_sq = np.where(surface_mask, 1.0 - smoothstep(1.06 - aa, 1.06 + aa, sq), 0.0)
        out = out * (1.0 - w_sq[:, :, None]) + col_white * w_sq[:, :, None]
        m = np.maximum(m, w_sq)

    # Flared Maltese-like arms: waist half-width 0.19 at center, flaring smoothly to 0.44 at tip (r=1.0)
    def cross_mask(scale: float) -> np.ndarray:
        su = au / scale
        sv = av / scale
        w_v = 0.19 + 0.25 * (sv * sv)
        w_u = 0.19 + 0.25 * (su * su)
        arm_v = (1.0 - smoothstep(w_v - aa, w_v + aa, su)) * (1.0 - smoothstep(1.0 - aa, 1.0 + aa, sv))
        arm_u = (1.0 - smoothstep(w_u - aa, w_u + aa, sv)) * (1.0 - smoothstep(1.0 - aa, 1.0 + aa, su))
        return np.where(surface_mask, np.maximum(arm_v, arm_u), 0.0)

    if not white_field and border_frac > 0.0:
        w_outer = cross_mask(1.0 + border_frac)
        out = out * (1.0 - w_outer[:, :, None]) + col_white * w_outer[:, :, None]
        m = np.maximum(m, w_outer)

    w_blk = cross_mask(1.0)
    out = out * (1.0 - w_blk[:, :, None]) + col_black * w_blk[:, :, None]
    m = np.maximum(m, w_blk)
    return out, m


def paint_balkenkreuz_1918(
    albedo: np.ndarray,
    mark_mask: np.ndarray,
    surface_mask: np.ndarray,
    du: np.ndarray,
    dv: np.ndarray,
    half_size: float,
    grain: np.ndarray,
    white_border: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """Paint an authentic April 1918 Imperial German straight-armed Balkenkreuz (zero swastikas)."""
    col_white = np.array([232, 228, 214], dtype=np.float32) / 255.0 * grain
    col_black = np.array([24, 24, 24], dtype=np.float32) / 255.0 * grain

    au = np.abs(du) / max(half_size, 1e-4)
    av = np.abs(dv) / max(half_size, 1e-4)
    aa = 0.015

    out = albedo
    m = mark_mask

    if white_border:
        w_arm_v = (1.0 - smoothstep(0.28 - aa, 0.28 + aa, au)) * (1.0 - smoothstep(1.08 - aa, 1.08 + aa, av))
        w_arm_u = (1.0 - smoothstep(0.28 - aa, 0.28 + aa, av)) * (1.0 - smoothstep(1.08 - aa, 1.08 + aa, au))
        w_m = np.where(surface_mask, np.maximum(w_arm_v, w_arm_u), 0.0)
        out = out * (1.0 - w_m[:, :, None]) + col_white * w_m[:, :, None]
        m = np.maximum(m, w_m)

    b_arm_v = (1.0 - smoothstep(0.18 - aa, 0.18 + aa, au)) * (1.0 - smoothstep(1.00 - aa, 1.00 + aa, av))
    b_arm_u = (1.0 - smoothstep(0.18 - aa, 0.18 + aa, av)) * (1.0 - smoothstep(1.00 - aa, 1.00 + aa, au))
    b_m = np.where(surface_mask, np.maximum(b_arm_v, b_arm_u), 0.0)
    out = out * (1.0 - b_m[:, :, None]) + col_black * b_m[:, :, None]
    m = np.maximum(m, b_m)
    return out, m


def paint_roundel(
    albedo: np.ndarray,
    mark_mask: np.ndarray,
    surface_mask: np.ndarray,
    du: np.ndarray,
    dv: np.ndarray,
    radius: float,
    rings: list[tuple[float, np.ndarray]],
    grain: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Paint concentric WW1 Entente roundel (`rings`: descending `(r_frac, rgb_float32)`)."""
    r = np.hypot(du, dv) / max(radius, 1e-4)
    aa = 0.015
    out = albedo
    m = mark_mask
    for r_frac, col in rings:
        w = np.where(surface_mask, 1.0 - smoothstep(r_frac - aa, r_frac + aa, r), 0.0)
        out = out * (1.0 - w[:, :, None]) + (col[None, None, :] * grain) * w[:, :, None]
        m = np.maximum(m, w)
    return out, m


def height_to_opengl_normal(height: np.ndarray, strength: float = 4.0, blur_px: float = 0.65) -> np.ndarray:
    """Convert scalar heightfield to OpenGL (+Y up) tangent-space normal RGB in [0, 1]."""
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(blur_px)), dtype=np.float32) / 255.0
    dy_n, dx_n = np.gradient(h_smooth)
    nx_t = -dx_n * strength
    ny_t = dy_n * strength
    nz_t = np.ones_like(nx_t)
    nl = np.sqrt(nx_t * nx_t + ny_t * ny_t + nz_t * nz_t)
    return np.stack([
        (nx_t / nl) * 0.5 + 0.5,
        (ny_t / nl) * 0.5 + 0.5,
        (nz_t / nl) * 0.5 + 0.5,
    ], axis=-1)


def add_groove(
    height: np.ndarray,
    cavity: np.ndarray,
    wear_edge_prox: np.ndarray,
    dist_m: np.ndarray,
    mask: np.ndarray,
    width_m: float,
    depth: float,
    cav: float,
    edge_wear: float = 0.0,
) -> None:
    g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
    height[:] -= g * depth
    cavity[:] *= 1.0 - g * cav
    if edge_wear > 0.0:
        ew = np.where(mask, np.exp(-((dist_m / (width_m * 3.8)) ** 2)) * edge_wear, 0.0)
        np.maximum(wear_edge_prox, ew, out=wear_edge_prox)


def save_pbr_outputs(
    out: Path,
    aircraft_id: str,
    albedo: np.ndarray,
    normal_rgb: np.ndarray,
    ao_final: np.ndarray,
    rough: np.ndarray,
    metal: np.ndarray,
    valid: np.ndarray,
    bg_col: np.ndarray,
) -> None:
    albedo = np.where(valid[:, :, None], albedo, bg_col[None, None, :])
    normal_rgb = np.where(valid[:, :, None], normal_rgb, np.array([0.5, 0.5, 1.0], dtype=np.float32))
    ao_final = np.where(valid, ao_final, 1.0)
    rough = np.where(valid, rough, 0.78)
    metal = np.where(valid, metal, 0.02)

    Image.fromarray(np.uint8(np.clip(albedo * 255.0, 0, 255))).save(out / f"{aircraft_id}_paint_albedo.png")
    Image.fromarray(np.uint8(np.clip(normal_rgb * 255.0, 0, 255))).save(out / f"{aircraft_id}_camo_normal.png")

    ao_2k = Image.fromarray(np.uint8(np.clip(ao_final * 255.0, 0, 255))).resize((2048, 2048), Image.Resampling.LANCZOS)
    r_2k = Image.fromarray(np.uint8(np.clip(rough * 255.0, 0, 255))).resize((2048, 2048), Image.Resampling.LANCZOS)
    m_2k = Image.fromarray(np.uint8(np.clip(metal * 255.0, 0, 255))).resize((2048, 2048), Image.Resampling.LANCZOS)
    ao_2k.save(out / f"{aircraft_id}_camo_ao.png")
    Image.merge("RGB", (ao_2k, r_2k, m_2k)).save(out / f"{aircraft_id}_camo_orm.png")
    print(f"[{aircraft_id}-skin] Done -> {out}")
