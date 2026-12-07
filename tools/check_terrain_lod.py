#!/usr/bin/env python3
"""Measure mountain terrain LOD shape stability across approaches (60 km -> 2 km).

Captures fixed-camera LOD transition pairs and approach sequences across 4 mountain
sites (Matterhorn/Valais Alps, Pic d'Aneto/Pyrenees, High Tatras, Ben Nevis/Highlands)
in both flat (europe-1944) and round-Earth (--globe) modes, and reports:
  - Skyline / ridge-line shift (pixels and arcminutes) before vs after each LOD switch
  - Mountain interior shading/appearance change (CIELAB dE76) capturing normal pops
  - Visible pop count per approach
  - Rendered mesh peak height error & upper-massif RMS height/normal error vs finest DEM

Usage:
  python3 tools/check_terrain_lod.py capture --out DIR [--mode flat|globe] [--site NAME ...]
  python3 tools/check_terrain_lod.py analyse DIR
  python3 tools/check_terrain_lod.py strip --before DIR_A --after DIR_B --out DIR_OUT
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]

# Exact WGS84 -> UTM Zone 30N (EPSG:32630) matching GlobeGeodesy.cs / mapgen.
EUROPE_ORIGIN_E = 691506.364
EUROPE_ORIGIN_N = 5455241.9

DEFAULT_FOV = 50.0
WIDTH = 1280
HEIGHT = 720

# Pop thresholds at 1280x720:
# A ridge-line shift > 3 px or interior p95 dE76 > 6.0 reads as a visible shape/shading pop.
POP_SKYLINE_PX = 3.0
POP_INTERIOR_DE = 6.0


def latlon_to_local(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    a = 6378137.0
    f = 1.0 / 298.257223563
    e2 = f * (2.0 - f)
    ep2 = e2 / (1.0 - e2)
    k0 = 0.9996
    lon0 = math.radians(-3.0)
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    n_rad = a / math.sqrt(1.0 - e2 * math.sin(lat) ** 2)
    t_val = math.tan(lat) ** 2
    c_val = ep2 * math.cos(lat) ** 2
    a_val = math.cos(lat) * (lon - lon0)
    m_val = a * (
        (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * lat
        - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * lat)
        + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * lat)
        - (35 * e2 ** 3 / 3072) * math.sin(6 * lat)
    )
    e = 500000.0 + k0 * n_rad * (
        a_val + (1 - t_val + c_val) * a_val ** 3 / 6
        + (5 - 18 * t_val + t_val ** 2 + 72 * c_val - 58 * ep2) * a_val ** 5 / 120
    )
    no = k0 * (
        m_val + n_rad * math.tan(lat) * (
            a_val ** 2 / 2
            + (5 - t_val + 9 * c_val + 4 * c_val ** 2) * a_val ** 4 / 24
            + (61 - 58 * t_val + t_val ** 2 + 600 * c_val - 330 * ep2) * a_val ** 6 / 720
        )
    )
    return e - EUROPE_ORIGIN_E, no - EUROPE_ORIGIN_N


# Four diverse European mountain massifs with installed 50 m patches + 30 m tiles + geodetic DEM.
# Approach headings are deliberately non-cardinal so the peak never artificially aligns with
# polar rays or chunk grid axes.
SITES: dict[str, dict] = {
    "matterhorn": {
        "label": "Matterhorn & Valais Alps",
        "lat": 45.9763,
        "lon": 7.6586,
        "peak_m": 4315.0,
        "heading_deg": 12.0,
        "alt_low_m": 3200.0,
        "alt_high_m": 5000.0,
        "layer": "alps-1944",
    },
    "aneto": {
        "label": "Pic d'Aneto (Pyrenees)",
        "lat": 42.6319,
        "lon": 0.6567,
        "peak_m": 3360.0,
        "heading_deg": 195.0,
        "alt_low_m": 2600.0,
        "alt_high_m": 4200.0,
        "layer": "pyrenees-1944",
    },
    "tatras": {
        "label": "High Tatras (Gerlachovsky stit)",
        "lat": 49.1642,
        "lon": 20.1339,
        "peak_m": 2595.0,
        "heading_deg": 15.0,
        "alt_low_m": 2000.0,
        "alt_high_m": 3400.0,
        "layer": "carpathians-west-1944",
    },
    "ben_nevis": {
        "label": "Ben Nevis (Scottish Highlands)",
        "lat": 56.7969,
        "lon": -5.0036,
        "peak_m": 1341.0,
        "heading_deg": 45.0,
        "alt_low_m": 1100.0,
        "alt_high_m": 2200.0,
        "layer": "uk-highlands-1944",
    },
}

# Fixed-camera LOD transition pairs along each approach:
# (id, cam_dist_m, focus_before_m, focus_after_m, rebuild_far, description)
# Note: cam is fixed at cam_dist_m looking at the peak; only focus moves across the LOD boundary.
TRANSITIONS: list[tuple[str, float, float, float, bool, str]] = [
    ("t01_far45", 45000.0, 45000.0, 43950.0, True, "Far rebuild ~45->44 km (1.5 km band)"),
    ("t02_far30", 30000.0, 30000.0, 28950.0, True, "Far rebuild ~30->29 km (1.5 km band)"),
    ("t03_far24", 24000.0, 25200.0, 23800.0, True, "Far band 25 km (1.5 km -> 500 m)"),
    ("t04_far15", 15000.0, 15000.0, 13950.0, True, "Far rebuild ~15->14 km (500 m band)"),
    ("t05_near10", 10000.0, 10800.0, 9200.0, True, "Far -> Near LOD3 handoff (10 km)"),
    ("t06_lod3_2", 8000.0, 8400.0, 7400.0, False, "Near LOD3 (200 m) -> LOD2 (100 m) at 8 km"),
    ("t07_lod2_1", 5000.0, 5400.0, 4400.0, False, "Near LOD2 (100 m) -> LOD1 (50 m) at 5 km"),
    ("t08_lod1_0", 2800.0, 3100.0, 2100.0, False, "Near LOD1 (50 m) -> LOD0 (25 m) at 2.5 km"),
]

# Distances for real approach sequence captures (camera + focus advance together)
APPROACH_DISTANCES = [50000.0, 30000.0, 18000.0, 10500.0, 8200.0, 5200.0, 2600.0]

# Distances for direct rendered-mesh height/normal accuracy probes
PROBE_DISTANCES = [55000.0, 40000.0, 28000.0, 18000.0, 12000.0, 9000.0, 6500.0, 3800.0, 1800.0]


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    c = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([
        116 * f[..., 1] - 16,
        500 * (f[..., 0] - f[..., 1]),
        200 * (f[..., 1] - f[..., 2]),
    ], axis=-1)


def terrain_mask(normal: np.ndarray, lod: np.ndarray) -> np.ndarray:
    """Boolean mask of rendered terrain pixels using the normal vs lod_debug pair."""
    return np.abs(lod - normal).max(axis=-1) > 0.035


def skyline_rows(mask: np.ndarray) -> np.ndarray:
    """For each column x, return the topmost terrain pixel row y (or NaN if sky-only)."""
    h, w = mask.shape
    has = mask.any(axis=0)
    top = np.argmax(mask, axis=0).astype(np.float64)
    top[~has] = np.nan
    return top


def build_site_plan(site_name: str, out_dir: Path) -> tuple[dict, float, float]:
    site = SITES[site_name]
    pe, pn = latlon_to_local(site["lat"], site["lon"])
    rad = math.radians(site["heading_deg"])
    # Flying along heading_deg toward peak: camera sits behind the peak at peak - d * (sin, cos)
    de, dn = math.sin(rad), math.cos(rad)
    target_alt = site["peak_m"] * 0.88

    shots: list[dict] = []
    for alt_tag, cam_alt in (("low", site["alt_low_m"]), ("high", site["alt_high_m"])):
        for tid, cam_d, f_bef, f_aft, reb_far, _desc in TRANSITIONS:
            ce, cn = pe - cam_d * de, pn - cam_d * dn
            for phase, fd, rf in (("before", f_bef, True), ("after", f_aft, reb_far)):
                fe, fn = pe - fd * de, pn - fd * dn
                shots.append({
                    "name": f"{alt_tag}_{tid}_{phase}",
                    "cam_east": round(ce, 2),
                    "cam_north": round(cn, 2),
                    "cam_alt": cam_alt,
                    "target_east": round(pe, 2),
                    "target_north": round(pn, 2),
                    "target_alt": round(target_alt, 2),
                    "fov": DEFAULT_FOV,
                    "focus_east": round(fe, 2),
                    "focus_north": round(fn, 2),
                    "rebuild_far": rf,
                    "lod_mask": True,
                    "outer_view_meters": 125000.0,
                })

    # Real approach sequence (low altitude) for visual strip comparison
    cam_alt = site["alt_low_m"]
    for d in APPROACH_DISTANCES:
        ce, cn = pe - d * de, pn - d * dn
        shots.append({
            "name": f"approach_{int(d):05d}m",
            "cam_east": round(ce, 2),
            "cam_north": round(cn, 2),
            "cam_alt": cam_alt,
            "target_east": round(pe, 2),
            "target_north": round(pn, 2),
            "target_alt": round(target_alt, 2),
            "fov": DEFAULT_FOV,
            "focus_east": round(ce, 2),
            "focus_north": round(cn, 2),
            "rebuild_far": True,
            "lod_mask": False,
            "outer_view_meters": 125000.0,
        })

    probes: list[dict] = []
    for d in PROBE_DISTANCES:
        fe, fn = pe - d * de, pn - d * dn
        probes.append({
            "name": f"d_{int(d):05d}m",
            "focus_east": round(fe, 2),
            "focus_north": round(fn, 2),
            "peak_east": round(pe, 2),
            "peak_north": round(pn, 2),
            "box_half_meters": 2000.0,
            "grid_step_meters": 200.0,
            "outer_view_meters": 125000.0,
        })

    plan = {
        "output_dir": str(out_dir),
        "site": site_name,
        "peak_east": round(pe, 2),
        "peak_north": round(pn, 2),
        "shots": shots,
        "probes": probes,
    }
    return plan, pe, pn


def capture_site(site_name: str, out_root: Path, mode: str) -> bool:
    site = SITES[site_name]
    site_dir = out_root / f"{site_name}_{mode}"
    site_dir.mkdir(parents=True, exist_ok=True)
    plan, pe, pn = build_site_plan(site_name, site_dir)
    plan_path = site_dir / "plan.json"
    plan_path.write_text(json.dumps(plan, indent=2))

    # Spawn 25 km south-back along approach so patches/tiles around the site are loaded on boot.
    rad = math.radians(site["heading_deg"])
    se = pe - 25000.0 * math.sin(rad)
    sn = pn - 25000.0 * math.cos(rad)

    xdg = Path(os.environ.get(
        "XDG_DATA_HOME",
        str(Path.home() / ".cache/iron-skies/agy-terrain-lod/xdg"),
    ))
    xdg.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, XDG_DATA_HOME=str(xdg))

    cmd = [
        "flock", "/tmp/iron-skies-gpu.lock",
        "godot", "--path", str(ROOT / "game"),
        "--resolution", f"{WIDTH}x{HEIGHT}",
        "scenes/Main.tscn", "--",
        "--no-fullscreen",
        "--theatre", "europe-1944",
        "--air-start", "--bandits", "0", "--wingmen", "0",
        "--no-hud", "--no-clouds", "--no-structures", "--no-forests",
        "--weather", "calm",
        "--spawn-east", f"{se:.1f}",
        "--spawn-north", f"{sn:.1f}",
        "--altitude", f"{site['alt_high_m']:.1f}",
        "--heading", f"{site['heading_deg']:.1f}",
        "--terrain-lod-capture", str(plan_path),
    ]
    if mode == "globe":
        cmd.append("--globe")

    log_path = site_dir / "capture.log"
    print(f"[capture] {site_name} ({mode}) -> {site_dir}", flush=True)
    with log_path.open("w") as handle:
        rc = subprocess.run(
            cmd, env=env, stdout=handle, stderr=subprocess.STDOUT, timeout=900
        ).returncode
    if rc != 0:
        print(f"FAIL {site_name} ({mode}): exit {rc}, see {log_path}", file=sys.stderr)
        return False
    return True


def analyse_pair(site_dir: Path, prefix: str) -> dict | None:
    p_bef = site_dir / f"{prefix}_before.png"
    p_aft = site_dir / f"{prefix}_after.png"
    m_bef = site_dir / f"{prefix}_before-lod.png"
    m_aft = site_dir / f"{prefix}_after-lod.png"
    if not (p_bef.exists() and p_aft.exists() and m_bef.exists() and m_aft.exists()):
        return None

    img_b = np.asarray(Image.open(p_bef).convert("RGB"), dtype=np.float64) / 255.0
    img_a = np.asarray(Image.open(p_aft).convert("RGB"), dtype=np.float64) / 255.0
    lod_b = np.asarray(Image.open(m_bef).convert("RGB"), dtype=np.float64) / 255.0
    lod_a = np.asarray(Image.open(m_aft).convert("RGB"), dtype=np.float64) / 255.0

    mask_b = terrain_mask(img_b, lod_b)
    mask_a = terrain_mask(img_a, lod_a)
    sky_b = skyline_rows(mask_b)
    sky_a = skyline_rows(mask_a)

    # Focus on central 80% of columns where the mountain ridge sits cleanly in frame.
    h, w = mask_b.shape
    c0, c1 = int(w * 0.10), int(w * 0.90)
    valid = ~np.isnan(sky_b[c0:c1]) & ~np.isnan(sky_a[c0:c1])
    if not valid.any():
        return {"pair": prefix, "valid_cols": 0}

    diff_sky = np.abs(sky_a[c0:c1][valid] - sky_b[c0:c1][valid])
    sky_max = float(diff_sky.max())
    sky_p95 = float(np.percentile(diff_sky, 95))
    sky_mean = float(diff_sky.mean())
    arcmin_per_px = (DEFAULT_FOV / h) * 60.0

    # Mountain body interior CIELAB difference (shared terrain pixels in central 80% columns).
    shared = mask_b & mask_a
    shared[:, :c0] = False
    shared[:, c1:] = False
    if shared.sum() > 100:
        lab_b = srgb_to_lab(img_b)
        lab_a = srgb_to_lab(img_a)
        de = np.linalg.norm(lab_a[shared] - lab_b[shared], axis=-1)
        de_mean = float(de.mean())
        de_p95 = float(np.percentile(de, 95))
        pop_pct = float((de > 5.0).mean() * 100.0)
    else:
        de_mean = de_p95 = pop_pct = 0.0

    visible_pop = (sky_max > POP_SKYLINE_PX) or (de_p95 > POP_INTERIOR_DE)
    return {
        "pair": prefix,
        "skyline_max_px": round(sky_max, 2),
        "skyline_p95_px": round(sky_p95, 2),
        "skyline_mean_px": round(sky_mean, 2),
        "skyline_max_arcmin": round(sky_max * arcmin_per_px, 2),
        "interior_mean_dE": round(de_mean, 2),
        "interior_p95_dE": round(de_p95, 2),
        "pop_pixels_pct": round(pop_pct, 2),
        "visible_pop": visible_pop,
    }


def analyse_dir(out_root: Path) -> dict:
    summary: dict = {"root": str(out_root), "sites": {}}
    site_dirs = sorted([p for p in out_root.iterdir() if p.is_dir() and (p / "plan.json").exists()])
    if not site_dirs and (out_root / "plan.json").exists():
        site_dirs = [out_root]

    for sdir in site_dirs:
        name = sdir.name
        transitions = []
        for alt_tag in ("low", "high"):
            for tid, *_ in TRANSITIONS:
                res = analyse_pair(sdir, f"{alt_tag}_{tid}")
                if res is not None:
                    transitions.append(res)

        probes = []
        probe_path = sdir / "mesh_errors.json"
        if probe_path.exists():
            probes = json.loads(probe_path.read_text())

        pops = sum(1 for t in transitions if t.get("visible_pop"))
        worst_sky = max((t.get("skyline_max_px", 0.0) for t in transitions), default=0.0)
        worst_de = max((t.get("interior_p95_dE", 0.0) for t in transitions), default=0.0)
        worst_peak_err = max((abs(p.get("peak_error_m", 0.0)) for p in probes), default=0.0)

        summary["sites"][name] = {
            "visible_pops": pops,
            "total_transitions": len(transitions),
            "worst_skyline_max_px": round(worst_sky, 2),
            "worst_interior_p95_dE": round(worst_de, 2),
            "worst_peak_error_m": round(worst_peak_err, 2),
            "transitions": transitions,
            "probes": probes,
        }

        print(f"\n=== {name} ===")
        print(f"  Visible pops: {pops}/{len(transitions)} | worst skyline jump: {worst_sky:.1f} px | worst interior p95 dE: {worst_de:.2f} | worst peak err: {worst_peak_err:.1f} m")
        for t in transitions:
            flag = "POP" if t.get("visible_pop") else "ok "
            print(
                f"  [{flag}] {t['pair']:18s} sky_max={t.get('skyline_max_px',0):5.1f}px "
                f"({t.get('skyline_max_arcmin',0):5.1f}') sky_p95={t.get('skyline_p95_px',0):4.1f}px "
                f"dE_mean={t.get('interior_mean_dE',0):4.2f} dE_p95={t.get('interior_p95_dE',0):5.2f} "
                f"pop_px={t.get('pop_pixels_pct',0):5.1f}%"
            )
        if probes:
            print("  Mesh accuracy vs finest DEM:")
            for p in probes:
                srcs = ",".join(f"{k}:{v}" for k, v in p.get("sources", {}).items())
                print(
                    f"    {p['name']:10s} peakErr={p['peak_error_m']:+6.1f}m "
                    f"ridgeRMS={p['ridge_rms_m']:5.1f}m ridgeP95={p['ridge_p95_abs_m']:5.1f}m "
                    f"normP95={p['normal_p95_deg']:4.1f}deg [{srcs}]"
                )

    (out_root / "report.json").write_text(json.dumps(summary, indent=2))
    return summary


def make_strip(before_dir: Path, after_dir: Path, out_dir: Path, sites: list[str], mode: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    # 4-panel horizontal approach strip (50 km, 30 km, 18 km, 10.5 km): top row BEFORE, bottom row AFTER.
    # Crop vertically to the panoramic mountain band (y=120..520 of 1280x720) so ridges are large,
    # legible, and free of any bottom instrument overlay. Width = 1280 px (4 x 320 px).
    dists = [50000, 30000, 18000, 10500]
    crop_box = (0, 120, WIDTH, 520)  # 1280x400 -> 320x100 per panel? Use y=60..520 -> 1280x460 -> 320x115
    crop_box = (0, 80, WIDTH, 520)   # 1280x440 -> 320x110 per panel
    pw, ph = 320, 110
    header_h = 26
    label_h = 20

    for site_name in sites:
        b_sdir = before_dir / f"{site_name}_{mode}"
        a_sdir = after_dir / f"{site_name}_{mode}"
        if not b_sdir.exists() or not a_sdir.exists():
            continue
        canvas = Image.new("RGB", (pw * len(dists), header_h + 2 * (ph + label_h)), (18, 20, 24))
        draw = ImageDraw.Draw(canvas)
        title = f"{SITES[site_name]['label']} ({mode}) - Top: BEFORE (polar/discrete)  |  Bottom: AFTER (clipmap + crest + geomorph)"
        draw.text((8, 6), title, fill=(235, 240, 245))
        for row_idx, (tag, sdir) in enumerate((("BEFORE", b_sdir), ("AFTER", a_sdir))):
            y0 = header_h + row_idx * (ph + label_h)
            for col_idx, d in enumerate(dists):
                x0 = col_idx * pw
                img_path = sdir / f"approach_{d:05d}m.png"
                if img_path.exists():
                    im = Image.open(img_path).convert("RGB").crop(crop_box).resize((pw, ph), Image.Resampling.LANCZOS)
                    canvas.paste(im, (x0, y0))
                draw.text((x0 + 6, y0 + ph + 3), f"{tag} {d/1000:.1f} km", fill=(210, 215, 220))
        out_path = out_dir / f"lod-{site_name}-{mode}-compare.jpg"
        canvas.save(out_path, quality=90)
        print(f"Wrote {out_path} ({canvas.size[0]}x{canvas.size[1]})")

    # Also build a 2x2 fixed-camera 30 km rebuild-pop comparison for Matterhorn (if present):
    # Top row: BEFORE (30 km vs 29 km rebuild — 14 px skyline pop); Bottom row: AFTER (2 px).
    b_m = before_dir / f"matterhorn_{mode}"
    a_m = after_dir / f"matterhorn_{mode}"
    if b_m.exists() and a_m.exists():
        pw2, ph2 = 640, 220
        canvas = Image.new("RGB", (pw2 * 2, header_h + 2 * (ph2 + label_h)), (18, 20, 24))
        draw = ImageDraw.Draw(canvas)
        draw.text((8, 6), f"Matterhorn fixed camera at 30 km ({mode}) - 1 km focus step (Top: BEFORE 14-15 px pop | Bottom: AFTER 2 px)", fill=(235, 240, 245))
        specs = [
            (0, 0, b_m / "low_t02_far30_before.png", "BEFORE: focus 30.0 km"),
            (0, 1, b_m / "low_t02_far30_after.png", "BEFORE: focus 29.0 km (polar rebuild pop)"),
            (1, 0, a_m / "low_t02_far30_before.png", "AFTER: focus 30.0 km"),
            (1, 1, a_m / "low_t02_far30_after.png", "AFTER: focus 29.0 km (world-locked clipmap)"),
        ]
        for r, c, p, lbl in specs:
            y0 = header_h + r * (ph2 + label_h)
            x0 = c * pw2
            if p.exists():
                im = Image.open(p).convert("RGB").crop(crop_box).resize((pw2, ph2), Image.Resampling.LANCZOS)
                canvas.paste(im, (x0, y0))
            draw.text((x0 + 8, y0 + ph2 + 3), lbl, fill=(210, 215, 220))
        out_path = out_dir / f"lod-matterhorn-{mode}-30km-rebuild.jpg"
        canvas.save(out_path, quality=90)
        print(f"Wrote {out_path} ({canvas.size[0]}x{canvas.size[1]})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("capture", help="capture mountain approaches & transitions (GPU lock)")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--mode", choices=("flat", "globe", "both"), default="flat")
    c.add_argument("--site", action="append", choices=sorted(SITES))
    c.add_argument("--analyse", action="store_true")

    a = sub.add_parser("analyse", help="analyse captured directories")
    a.add_argument("dir", type=Path)

    s = sub.add_parser("strip", help="build before/after comparison strips (<=1280px)")
    s.add_argument("--before", type=Path, required=True)
    s.add_argument("--after", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--mode", choices=("flat", "globe"), default="flat")
    s.add_argument("--site", action="append", choices=sorted(SITES))

    args = parser.parse_args()
    if args.cmd == "capture":
        sites = args.site or list(SITES)
        modes = ["flat", "globe"] if args.mode == "both" else [args.mode]
        ok = True
        for mode in modes:
            for site in sites:
                ok &= capture_site(site, args.out, mode)
        if args.analyse:
            analyse_dir(args.out)
        return 0 if ok else 1
    if args.cmd == "analyse":
        analyse_dir(args.dir)
        return 0
    if args.cmd == "strip":
        sites = args.site or list(SITES)
        make_strip(args.before, args.after, args.out, sites, args.mode)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
