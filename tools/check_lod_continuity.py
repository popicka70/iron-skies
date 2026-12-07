#!/usr/bin/env python3
"""Measure how seamlessly structure LODs hand over (spec 0009 "Level of detail").

The game's ``--lod-pair`` capture writes two pixel-identical frames of one pose:
``<name>.png`` (normal) and ``<name>-lod.png`` (structure LOD debug tint: cyan =
instanced L0/L1 buildings, amber = fading-in instanced geometry, magenta = merged L2
block prisms). The tint frame is only a mask; all colours are read from the normal
frame.

Fog and aerial perspective change colour with distance, so near buildings and merged
blocks are only compared where they share screen rows: in the 4-6 km handover band
both are present in the same rows at the same distance. For each 8 px row strip that
holds enough pixels of both, the script compares the mean CIELAB colour of the two
classes and reports the area-weighted colour difference (dE76), lightness (dL) and
chroma (dC) offsets, plus the structure coverage on either side of the band (how much
built-up area survives the change to merged prisms).

With ``--reference`` the capture also renders ``<name>-ref.png`` (and its ``-ref-lod``
mask): the same frozen pose with ``--lod-reference``, where instanced buildings reach
~10 km, so the near part of the merged band draws as the buildings it stands in for.
That is the ground truth the merged band should reproduce. Only pixels that are merged
in the normal frame and not merged in the reference are compared: ``ref_dE``/``ref_dL``/
``ref_dC`` on those prism pixels, and ``band_dE``/``band_dL`` on them dilated by 6 px
(blocks plus the ground between them, i.e. the overall impression at that distance).

Usage:
  python3 tools/check_lod_continuity.py analyse <name>.png [...]
  python3 tools/check_lod_continuity.py capture --out DIR [--pose NAME ...]
  python3 tools/check_lod_continuity.py capture --out DIR --analyse [--reference]

``capture`` runs the windowed game (GPU lock, isolated XDG_DATA_HOME) for each pose.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]

# Standard low-level review poses (flat europe-1944 theatre). The camera is fixed at the
# spawn point and aimed at the ground ``look`` metres ahead, inside the 4-6 km handover band.
POSES: dict[str, dict[str, float]] = {
    "caen": {"lat": 49.150, "lon": -0.360, "alt": 600.0, "heading": 0.0, "look": 4500.0},
    "rouen": {"lat": 49.400, "lon": 1.080, "alt": 700.0, "heading": 0.0, "look": 4500.0},
    "paris": {"lat": 48.800, "lon": 2.340, "alt": 1500.0, "heading": 0.0, "look": 4000.0},
    "bayeux": {"lat": 49.250, "lon": -0.700, "alt": 450.0, "heading": 0.0, "look": 4500.0},
}

# High-altitude city poses (1,500–5,000 m AGL, camera pitched down 35–48 deg) where the
# whole handover ring around nadir is visible at once. Headings face each city's densest
# 1–7 km urban corridor; regions all carry the final dominant-member L2 palette.
HIGH_POSES: dict[str, dict[str, float]] = {
    "london-1500": {"lat": 51.507, "lon": -0.128, "alt": 1500.0, "heading": 0.0, "look": 2140.0},
    "london-3000": {"lat": 51.507, "lon": -0.128, "alt": 3000.0, "heading": 0.0, "look": 3330.0},
    "london-5000": {"lat": 51.507, "lon": -0.128, "alt": 5000.0, "heading": 0.0, "look": 4500.0},
    "caen-1500": {"lat": 49.183, "lon": -0.370, "alt": 1500.0, "heading": 90.0, "look": 2140.0},
    "caen-3000": {"lat": 49.183, "lon": -0.370, "alt": 3000.0, "heading": 135.0, "look": 3330.0},
    "rouen-3000": {"lat": 49.443, "lon": 1.099, "alt": 3000.0, "heading": 180.0, "look": 3330.0},
    "amsterdam-3000": {"lat": 52.373, "lon": 4.893, "alt": 3000.0, "heading": 135.0, "look": 3330.0},
    "amsterdam-5000": {"lat": 52.373, "lon": 4.893, "alt": 5000.0, "heading": 0.0, "look": 4500.0},
    "lille-3000": {"lat": 50.637, "lon": 3.063, "alt": 3000.0, "heading": 45.0, "look": 3330.0},
    "brussels-3000": {"lat": 50.846, "lon": 4.352, "alt": 3000.0, "heading": 90.0, "look": 3330.0},
    "brussels-5000": {"lat": 50.846, "lon": 4.352, "alt": 5000.0, "heading": 90.0, "look": 4500.0},
}

ALL_POSES: dict[str, dict[str, float]] = {**POSES, **HIGH_POSES}

DEFAULT_FOV_DEG = 70.0   # Main.cs fixed screenshot camera vertical FOV
RADIAL_BIN_M = 500.0
RADIAL_MAX_M = 20000.0
MIN_RING_BIN_PX = 100

STRIP_PX = 8
MIN_PIXELS = 25          # per class per strip (after erosion)
CHANGED = 0.06           # min RGB difference (0..1) between the frames to count as structure
MIN_SAT = 0.22           # tinted pixels keep this saturation even through fog


@dataclass
class StripResult:
    row: int
    near_px: int
    merged_px: int
    d_e: float
    d_l: float
    d_c: float


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0..1, ...x3) to CIELAB (D65)."""
    c = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    lab = np.stack([116 * f[..., 1] - 16,
                    500 * (f[..., 0] - f[..., 1]),
                    200 * (f[..., 1] - f[..., 2])], axis=-1)
    return lab


def hue_sat(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Vectorised HSV hue (degrees) and saturation of sRGB pixels (...x3, 0..1)."""
    mx = rgb.max(axis=-1)
    mn = rgb.min(axis=-1)
    delta = mx - mn
    sat = np.where(mx > 0, delta / np.maximum(mx, 1e-9), 0.0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    safe = np.maximum(delta, 1e-9)
    hue = np.where(mx == r, ((g - b) / safe) % 6.0,
                   np.where(mx == g, (b - r) / safe + 2.0, (r - g) / safe + 4.0)) * 60.0
    return np.where(delta > 0, hue, 0.0), sat


def classify(normal: np.ndarray, tinted: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Masks of instanced (cyan/amber) and merged (magenta) structure pixels."""
    changed = np.abs(tinted - normal).max(axis=-1) > CHANGED
    hue, sat = hue_sat(tinted)
    ok = changed & (sat > MIN_SAT)
    merged = ok & (hue > 285) & (hue < 345)
    near = ok & (((hue > 165) & (hue < 215)) | ((hue > 10) & (hue < 50)))
    # Anti-aliasing bleeds the tint into the neighbouring ground pixels; merged prisms
    # are only a few pixels wide in the handover band, so a fringe of ground pixels would
    # pull their mean toward the terrain. Keep only pixels whose 4-neighbours share the class.
    return erode(near), erode(merged)


def erode(mask: np.ndarray) -> np.ndarray:
    core = mask.copy()
    core[1:, :] &= mask[:-1, :]
    core[:-1, :] &= mask[1:, :]
    core[:, 1:] &= mask[:, :-1]
    core[:, :-1] &= mask[:, 1:]
    return core


def dilate(mask: np.ndarray, steps: int) -> np.ndarray:
    out = mask.copy()
    for _ in range(steps):
        grown = out.copy()
        grown[1:] |= out[:-1]
        grown[:-1] |= out[1:]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        out = grown
    return out


def compare_lab(lab: np.ndarray, ref_lab: np.ndarray, mask: np.ndarray) -> tuple[float, float, float]:
    a = ref_lab[mask].mean(axis=0)
    b = lab[mask].mean(axis=0)
    return (float(np.linalg.norm(b - a)), float(b[0] - a[0]),
            float(np.hypot(b[1], b[2]) - np.hypot(a[1], a[2])))


def ground_radius_grid(height: int, width: int, alt_m: float, look_m: float,
                       fov_deg: float = DEFAULT_FOV_DEG) -> np.ndarray:
    """Horizontal ground distance (m) from camera nadir for every pixel on a flat plane.

    Matches Main.cs fixed screenshot camera (vertical FOV 70 deg, KeepAspect=Height,
    at height ``alt_m`` looking at the ground ``look_m`` ahead). Sky pixels are NaN.
    """
    alpha = math.atan2(alt_m, look_m)
    t = math.tan(math.radians(fov_deg * 0.5))
    u = np.arange(width, dtype=np.float64) + 0.5
    v = np.arange(height, dtype=np.float64) + 0.5
    x_ndc = (u - width * 0.5) / (height * 0.5)
    y_ndc = (height * 0.5 - v) / (height * 0.5)
    dx = np.broadcast_to(x_ndc[None, :] * t, (height, width))
    dy = np.broadcast_to((y_ndc[:, None] * t) * math.cos(alpha) - math.sin(alpha), (height, width))
    dz = np.broadcast_to((y_ndc[:, None] * t) * math.sin(alpha) + math.cos(alpha), (height, width))
    denom = np.where(dy < -1e-4, -dy, np.nan)
    s = alt_m / denom
    return s * np.hypot(dx, dz)


def edge_density_map(lab_l: np.ndarray) -> np.ndarray:
    """Per-pixel Sobel luminance gradient magnitude (CIELAB dL per pixel)."""
    if lab_l.shape[0] < 3 or lab_l.shape[1] < 3:
        return np.zeros_like(lab_l)
    gx = (-lab_l[:-2, :-2] + lab_l[:-2, 2:]
          - 2.0 * lab_l[1:-1, :-2] + 2.0 * lab_l[1:-1, 2:]
          - lab_l[2:, :-2] + lab_l[2:, 2:]) / 8.0
    gy = (-lab_l[:-2, :-2] - 2.0 * lab_l[:-2, 1:-1] - lab_l[:-2, 2:]
          + lab_l[2:, :-2] + 2.0 * lab_l[2:, 1:-1] + lab_l[2:, 2:]) / 8.0
    mag = np.hypot(gx, gy)
    return np.pad(mag, 1, mode="edge")


def radial_ring_analysis(
    lab: np.ndarray,
    near: np.ndarray,
    merged: np.ndarray,
    alt_m: float,
    look_m: float,
    ref_lab: np.ndarray | None = None,
    ref_merged: np.ndarray | None = None,
    fov_deg: float = DEFAULT_FOV_DEG,
    bin_m: float = RADIAL_BIN_M,
    max_m: float = RADIAL_MAX_M,
) -> dict:
    """Radial-bin CIELAB and edge-density profile around the camera nadir point.

    Reports per-bin stats and the handover ring step:
      - ``ring_dE`` / ``ring_dL`` / ``ring_dC``: area-weighted colour error across the
        radial bins where merged L2 prisms stand in for instanced buildings (vs reference),
        measured on the dilated built-up mask (including the cross-fade overlap).
      - ``ring_max_dE`` / ``ring_max_dL``: worst single radial bin in that L2 annulus.
      - ``ring_edge_ratio``: mean luminance edge density relative to reference in the annulus.
      - ``ring_step_dE`` / ``ring_step_dL``: single-frame step from the last two near-dominant
        bins to the first two merged-dominant bins (and ``ring_did_dE`` / ``ring_did_dL``
        subtracting the reference's own geographic radial step when available).
    """
    h, w = lab.shape[:2]
    r_horiz = ground_radius_grid(h, w, alt_m, look_m, fov_deg)
    edge = edge_density_map(lab[..., 0])
    ref_edge = edge_density_map(ref_lab[..., 0]) if ref_lab is not None else None

    struct_mask = dilate(near | merged, 4)
    if ref_lab is not None and ref_merged is not None:
        ref_merged_dil = dilate(ref_merged, 2)
        compared = merged & ~ref_merged_dil
        ring_band = dilate(compared, 6) & ~ref_merged_dil
    else:
        ring_band = None

    bins: list[dict] = []
    n_bins = int(math.ceil(max_m / bin_m))
    for i in range(n_bins):
        r0 = i * bin_m
        r1 = (i + 1) * bin_m
        in_bin = (r_horiz >= r0) & (r_horiz < r1)
        px = int(in_bin.sum())
        if px < MIN_RING_BIN_PX:
            continue
        r_mid = r0 + 0.5 * bin_m
        near_px = int((in_bin & near).sum())
        merged_px = int((in_bin & merged).sum())
        entry: dict = {
            "r_m": round(r_mid, 1),
            "d3d_m": round(math.hypot(r_mid, alt_m), 1),
            "px": px,
            "near_frac": round(near_px / px, 4),
            "merged_frac": round(merged_px / px, 4),
            "lab": [round(float(v), 2) for v in lab[in_bin].mean(axis=0)],
            "edge": round(float(edge[in_bin].mean()), 3),
        }
        sb = in_bin & struct_mask
        if int(sb.sum()) >= MIN_PIXELS:
            entry["struct_px"] = int(sb.sum())
            entry["struct_lab"] = [round(float(v), 2) for v in lab[sb].mean(axis=0)]
            entry["struct_edge"] = round(float(edge[sb].mean()), 3)
            if ref_lab is not None:
                entry["ref_struct_lab"] = [round(float(v), 2) for v in ref_lab[sb].mean(axis=0)]
        if ring_band is not None and ref_lab is not None and ref_edge is not None:
            rb = in_bin & ring_band
            rb_px = int(rb.sum())
            if rb_px >= MIN_PIXELS and merged_px >= 10:
                d_e, d_l, d_c = compare_lab(lab, ref_lab, rb)
                b_edge = float(edge[rb].mean())
                r_edge = float(ref_edge[rb].mean())
                entry.update(
                    ring_px=rb_px,
                    ring_dE=round(d_e, 2),
                    ring_dL=round(d_l, 2),
                    ring_dC=round(d_c, 2),
                    ring_edge=round(b_edge, 3),
                    ref_ring_edge=round(r_edge, 3),
                    edge_ratio=round(b_edge / max(r_edge, 1e-6), 3),
                )
        bins.append(entry)

    out: dict = {"radial_bins": bins}

    # Handover radius span where merged share crosses 10% -> 90% of structure pixels.
    shares = []
    for b in bins:
        tot = b["near_frac"] + b["merged_frac"]
        if tot >= 0.005:
            shares.append((b["r_m"], b["merged_frac"] / tot))
    crossed_lo = [r for r, s in shares if s >= 0.10]
    crossed_hi = [r for r, s in shares if s >= 0.90]
    if crossed_lo and crossed_hi:
        out["ring_handover_r_m"] = [crossed_lo[0], crossed_hi[0]]

    # Single-frame radial step across the handover (last 2 near-dominant vs first 2 merged-dominant).
    near_dom = [b for b in bins if "struct_lab" in b and b["near_frac"] > 3 * b["merged_frac"]
                and b["near_frac"] >= 0.005]
    merged_dom = [b for b in bins if "struct_lab" in b and b["merged_frac"] > 3 * b["near_frac"]
                  and b["merged_frac"] >= 0.005]
    if near_dom and merged_dom:
        inner = near_dom[-2:]
        outer = merged_dom[:2]
        w_in = np.array([b["struct_px"] for b in inner], dtype=np.float64)
        w_out = np.array([b["struct_px"] for b in outer], dtype=np.float64)
        lab_in = np.average([b["struct_lab"] for b in inner], axis=0, weights=w_in)
        lab_out = np.average([b["struct_lab"] for b in outer], axis=0, weights=w_out)
        step = lab_out - lab_in
        out["ring_step_dE"] = round(float(np.linalg.norm(step)), 2)
        out["ring_step_dL"] = round(float(step[0]), 2)
        if all("ref_struct_lab" in b for b in inner + outer):
            ref_in = np.average([b["ref_struct_lab"] for b in inner], axis=0, weights=w_in)
            ref_out = np.average([b["ref_struct_lab"] for b in outer], axis=0, weights=w_out)
            did = step - (ref_out - ref_in)
            out["ring_did_dE"] = round(float(np.linalg.norm(did)), 2)
            out["ring_did_dL"] = round(float(did[0]), 2)

    # Reference-grounded ring metric across all radial bins in the L2 annulus.
    ring_bins = [b for b in bins if "ring_dE" in b]
    if ring_bins:
        w = np.array([b["ring_px"] for b in ring_bins], dtype=np.float64)
        out["ring_bins_scored"] = len(ring_bins)
        out["ring_dE"] = round(float(np.average([b["ring_dE"] for b in ring_bins], weights=w)), 2)
        out["ring_dL"] = round(float(np.average([b["ring_dL"] for b in ring_bins], weights=w)), 2)
        out["ring_dC"] = round(float(np.average([b["ring_dC"] for b in ring_bins], weights=w)), 2)
        out["ring_edge_ratio"] = round(
            float(np.average([b["edge_ratio"] for b in ring_bins], weights=w)), 3)
        robust = [b for b in ring_bins if b["ring_px"] >= MIN_RING_BIN_PX] or ring_bins
        worst = max(robust, key=lambda b: b["ring_dE"])
        out["ring_max_dE"] = worst["ring_dE"]
        out["ring_max_dL"] = worst["ring_dL"]
        out["ring_max_r_m"] = worst["r_m"]

    return out


def resolve_pose_geometry(path: Path, alt_m: float | None = None,
                          look_m: float | None = None) -> tuple[float, float] | None:
    if alt_m is not None and look_m is not None:
        return alt_m, look_m
    meta_path = path.with_name(path.stem + "-meta.json")
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        if "alt" in meta and "look" in meta:
            return float(meta["alt"]), float(meta["look"])
    pose = ALL_POSES.get(path.stem)
    if pose is not None:
        return float(pose["alt"]), float(pose["look"])
    return None


def analyse(path: Path, alt_m: float | None = None, look_m: float | None = None,
            include_bins: bool = False) -> dict:
    debug_path = path.with_name(path.stem + "-lod.png")
    normal = np.asarray(Image.open(path).convert("RGB"), dtype=np.float64) / 255.0
    tinted = np.asarray(Image.open(debug_path).convert("RGB"), dtype=np.float64) / 255.0
    near, merged = classify(normal, tinted)
    lab = srgb_to_lab(normal)
    height = normal.shape[0]

    strips: list[StripResult] = []
    coverage = []
    for top in range(0, height - STRIP_PX + 1, STRIP_PX):
        n = near[top:top + STRIP_PX]
        m = merged[top:top + STRIP_PX]
        coverage.append((top, n.mean(), m.mean()))
        if n.sum() < MIN_PIXELS or m.sum() < MIN_PIXELS:
            continue
        block = lab[top:top + STRIP_PX]
        a = block[n].mean(axis=0)
        b = block[m].mean(axis=0)
        ca, cb = np.hypot(a[1], a[2]), np.hypot(b[1], b[2])
        strips.append(StripResult(top, int(n.sum()), int(m.sum()),
                                  float(np.linalg.norm(a - b)), float(b[0] - a[0]),
                                  float(cb - ca)))

    result: dict = {"image": str(path), "near_px": int(near.sum()), "merged_px": int(merged.sum()),
                    "handover_strips": len(strips)}
    if near.any():
        result["near_lab"] = [round(float(v), 1) for v in lab[near].mean(axis=0)]
    if merged.any():
        result["merged_lab"] = [round(float(v), 1) for v in lab[merged].mean(axis=0)]
    if strips:
        w = np.array([min(s.near_px, s.merged_px) for s in strips], dtype=np.float64)
        result["dE"] = round(float(np.average([s.d_e for s in strips], weights=w)), 2)
        result["dL"] = round(float(np.average([s.d_l for s in strips], weights=w)), 2)
        result["dC"] = round(float(np.average([s.d_c for s in strips], weights=w)), 2)

    ref_path = path.with_name(path.stem + "-ref.png")
    ref_lab = None
    ref_merged = None
    if ref_path.exists() and merged.sum() >= MIN_PIXELS:
        ref = np.asarray(Image.open(ref_path).convert("RGB"), dtype=np.float64) / 255.0
        ref_tint = np.asarray(Image.open(ref_path.with_name(ref_path.stem + "-lod.png"))
                              .convert("RGB"), dtype=np.float64) / 255.0
        _, ref_merged = classify(ref, ref_tint)
        ref_lab = srgb_to_lab(ref)
        compared = merged & ~dilate(ref_merged, 2)
        result["ref_px"] = int(compared.sum())
    if ref_lab is not None and ref_merged is not None and result.get("ref_px", 0) >= MIN_PIXELS:
        d_e, d_l, d_c = compare_lab(lab, ref_lab, compared)
        result.update(ref_dE=round(d_e, 2), ref_dL=round(d_l, 2), ref_dC=round(d_c, 2))
        band = dilate(compared, 6) & ~near & ~dilate(ref_merged, 2)
        if band.sum() >= MIN_PIXELS:
            d_e, d_l, _ = compare_lab(lab, ref_lab, band)
            result.update(band_dE=round(d_e, 2), band_dL=round(d_l, 2))

    # Coverage across the band: the structure fraction of the nearest five strips where
    # merged prisms dominate vs the farthest five where instanced buildings dominate.
    near_rows = [c for c in coverage if c[1] > 3 * c[2] and c[1] > 0.01]
    merged_rows = [c for c in coverage if c[2] > 3 * c[1] and c[2] > 0.01]
    if near_rows and merged_rows:
        # Screen rows grow downward = nearer; "farthest near" = smallest row index.
        far_near = sorted(near_rows, key=lambda c: c[0])[:5]
        near_merged = sorted(merged_rows, key=lambda c: -c[0])[:5]
        cov_near = float(np.mean([c[1] for c in far_near]))
        cov_merged = float(np.mean([c[2] for c in near_merged]))
        result["coverage_near"] = round(cov_near, 3)
        result["coverage_merged"] = round(cov_merged, 3)
        result["coverage_ratio"] = round(cov_merged / cov_near, 2) if cov_near > 0 else None

    geom = resolve_pose_geometry(path, alt_m, look_m)
    if geom is not None:
        radial = radial_ring_analysis(lab, near, merged, geom[0], geom[1],
                                      ref_lab=ref_lab, ref_merged=ref_merged)
        if not include_bins:
            radial.pop("radial_bins", None)
        result.update(radial)
    return result


def capture(out: Path, poses: list[str], delay: int, reference: bool = False) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    xdg_default = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".cache/iron-skies/lod-check/xdg"))
    xdg = Path(os.environ.get("IRON_SKIES_XDG", xdg_default))
    xdg.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, XDG_DATA_HOME=str(xdg))
    shots = []
    for name in poses:
        pose = ALL_POSES[name]
        shot = out / f"{name}.png"
        cmd = ["flock", "/tmp/iron-skies-gpu.lock", "godot", "--path", str(ROOT / "game"), "--",
               "--theatre", "europe-1944", "--air-start", "--autopilot", "--bandits", "0",
               "--no-hud", "--spawn-lat", str(pose["lat"]), "--spawn-lon", str(pose["lon"]),
               "--altitude", str(pose["alt"]), "--heading", str(pose["heading"]),
               "--screenshot", str(shot), "--screenshot-delay", str(delay), "--lod-pair",
               "--screenshot-look", f"{pose['heading']},{pose['look']}"]
        runs = [(cmd, out / f"{name}.log", shot)]
        if reference:
            ref = out / f"{name}-ref.png"
            ref_cmd = [ref if arg == str(shot) else arg for arg in cmd]
            runs.append(([str(a) for a in ref_cmd] + ["--lod-reference"], out / f"{name}-ref.log", ref))
        ok = True
        for run_cmd, log, image in runs:
            with log.open("w") as handle:
                rc = subprocess.run(run_cmd, env=env, stdout=handle, stderr=subprocess.STDOUT,
                                    timeout=600).returncode
            if rc != 0 or not image.exists():
                print(f"{name}: capture failed (exit {rc}), see {log}", file=sys.stderr)
                ok = False
                break
        if ok:
            (out / f"{name}-meta.json").write_text(json.dumps(pose))
            shots.append(shot)
    return shots


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("analyse", help="analyse existing --lod-pair captures")
    a.add_argument("images", nargs="+", type=Path)
    a.add_argument("--alt", type=float, default=None, help="camera altitude AGL (m) for radial bins")
    a.add_argument("--look", type=float, default=None, help="ground look distance (m) for radial bins")
    a.add_argument("--bins", action="store_true", help="include per-bin radial profile in JSON output")
    c = sub.add_parser("capture", help="capture the standard poses (windowed, GPU lock)")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--set", dest="pose_set", choices=("low", "high", "all"), default="low",
                   help="pose set to capture when --pose is omitted (default: low)")
    c.add_argument("--pose", action="append", choices=sorted(ALL_POSES))
    c.add_argument("--delay", type=int, default=14, help="seconds of flight before the capture")
    c.add_argument("--analyse", action="store_true")
    c.add_argument("--reference", action="store_true",
                   help="also capture the all-instanced --lod-reference frame")
    c.add_argument("--bins", action="store_true", help="include per-bin radial profile in JSON output")
    args = parser.parse_args()

    if args.command == "capture":
        if args.pose:
            chosen = args.pose
        elif args.pose_set == "high":
            chosen = list(HIGH_POSES)
        elif args.pose_set == "all":
            chosen = list(ALL_POSES)
        else:
            chosen = list(POSES)
        shots = capture(args.out, chosen, args.delay, args.reference)
        if not args.analyse:
            return 0 if shots else 1
        images = shots
    else:
        images = args.images

    alt = getattr(args, "alt", None)
    look = getattr(args, "look", None)
    results = [analyse(path, alt_m=alt, look_m=look, include_bins=args.bins) for path in images]
    for r in results:
        print(json.dumps(r))
    scored = [r["dE"] for r in results if "dE" in r]
    if scored:
        print(f"mean handover dE76 over {len(scored)} pose(s): {np.mean(scored):.2f}")
    for key in ("ref_dE", "band_dE", "ring_dE", "ring_max_dE"):
        values = [r[key] for r in results if key in r]
        if values:
            print(f"mean {key} vs the all-instanced reference over {len(values)} pose(s): "
                  f"{np.mean(values):.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
