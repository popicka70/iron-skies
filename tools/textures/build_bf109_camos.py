#!/usr/bin/env python3
"""Generate 12 historically researched, 100% unmarked base camouflages for the Bf 109 family.

Consumes the cached 4K UV geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`, `ao_raw.png`)
from each Bf 109 variant (`bf109-g6`, `bf109-f2`, `bf109-k4`), downsamples geometry cleanly
to 2048x2048, computes shared panel seams, rivets, exhaust soot, wing-root scuffing, Alclad
chipping, oil seepage, and neutral factory stencils ONCE per variant, and writes 12 clean
unmarked base camouflage PNGs under:

    game/assets/aircraft/<id>/camo/<camo_id>.png
    game/assets/aircraft/<id>/camo/LICENSE
    game/assets/aircraft/<id>/livery.json

Strictly zero national insignia, zero tactical numbers, zero coloured theatre bands, zero
yellow cowls, and zero spinner spirals are baked into these base camouflages — all markings
and immatriculations compose dynamically on the GPU (ADR-0073 / Spec 0178).

All outputs are 100% original procedural artwork under ADR-0015 (LICENSE-ASSETS.md).

Usage:
    python3 tools/textures/build_bf109_camos.py [--aircraft bf109-g6]
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Calibrated WW2 RLM & field paint colors (sRGB 0..1, daylight-calibrated)
# ---------------------------------------------------------------------------

def _rgb(r: int, g: int, b: int) -> np.ndarray:
    return np.array([r, g, b], dtype=np.float32) / 255.0


RLM_02 = _rgb(112, 114, 92)     # Grau (1940 grey-green / primer)
RLM_22 = _rgb(30, 32, 35)       # Schwarz (night fighter matte charcoal)
RLM_65 = _rgb(122, 166, 188)    # Hellblau (early-war sky blue)
RLM_66 = _rgb(56, 60, 62)       # Schwarzgrau (canopy frame)
RLM_70 = _rgb(38, 52, 42)       # Schwarzgrün (early dark black-green)
RLM_70_SPIN = _rgb(24, 30, 26)  # Deep RLM 70 spinner base
RLM_71 = _rgb(66, 80, 56)       # Dunkelgrün (early dark olive green)
RLM_74 = _rgb(76, 84, 76)       # Graugrün (mid-war dark grey-green)
RLM_75 = _rgb(104, 108, 114)    # Grauviolett (mid-war grey-violet)
RLM_76 = _rgb(154, 170, 178)    # Lichtblau (mid/late-war light blue-grey)
RLM_76_LATE = _rgb(160, 172, 168)  # Late-war pale green-grey RLM 76
RLM_78 = _rgb(118, 164, 194)    # Himmelblau (Mediterranean desert underside)
RLM_79 = _rgb(176, 134, 82)     # Sandgelb (North Africa desert sand)
RLM_80 = _rgb(68, 76, 54)       # Olivgrün (desert green blotches)
RLM_81 = _rgb(86, 68, 54)       # Braunviolett (late-war brown-violet)
RLM_82 = _rgb(82, 108, 58)      # Hellgrün (late-war bright green)
RLM_83 = _rgb(54, 68, 48)       # Dunkelgrün (late-war dark forest green)
WINTER_KALK = _rgb(206, 208, 204)  # Washable winter whitewash distemper
ALCLAD_BASE = _rgb(166, 172, 178)  # Unpainted natural Alclad aluminium
ALCLAD_DARK = _rgb(138, 144, 150)  # Alternate sheet-alloy panel tone
COL_SOOT_DARK = _rgb(20, 19, 18)
COL_SOOT_BROWN = _rgb(54, 42, 32)
COL_OIL = _rgb(24, 20, 15)
COL_DIRT = _rgb(84, 76, 60)
COL_WHEEL_WELL = _rgb(62, 66, 54)
COL_CHALK = _rgb(156, 154, 148)
COL_STENCIL_RED = _rgb(142, 42, 36)
COL_STENCIL_WHITE = _rgb(204, 202, 194)


@dataclass(frozen=True)
class CamoRecipe:
    id: str
    display_name: str
    era: str
    upper_a: np.ndarray          # Primary splinter color
    upper_b: np.ndarray          # Secondary splinter color
    lower: np.ndarray            # Flanks & undersides color
    mottle_a: np.ndarray         # Primary fuselage/fin mottle color
    mottle_b: np.ndarray         # Secondary fuselage/fin mottle color
    mottle_strength: float       # 0 = clean demarcation, 0.75 = standard, 1.35 = heavy Eastern mottle
    demarcation_low: float       # 0 = high spine demarcation (1943-45), 1 = low belly wrap (1940/desert)
    splinter_style: str          # "mid44", "early40", "late44", "trop_spots", "solid", "bare_metal"
    winter_wash: float = 0.0     # >0 applies weathered washable white distemper over base camo
    is_bare_metal: bool = False
    is_night: bool = False
    base_spinner_hex: str = "#181E1A"
    roughness_bias: float = 0.0


BF109_CAMO_RECIPES: tuple[CamoRecipe, ...] = (
    CamoRecipe(
        id="rlm-74-75-76-standard",
        display_name="RLM 74/75/76 European Day Fighter",
        era="1943-1944",
        upper_a=RLM_74,
        upper_b=RLM_75,
        lower=RLM_76,
        mottle_a=RLM_75,
        mottle_b=RLM_74,
        mottle_strength=0.78,
        demarcation_low=0.0,
        splinter_style="mid44",
    ),
    CamoRecipe(
        id="rlm-74-75-76-heavy-mottle",
        display_name="RLM 74/75/76 Heavy Carpathian / Eastern Mottle",
        era="1943-1944",
        upper_a=RLM_74,
        upper_b=RLM_75,
        lower=RLM_76,
        mottle_a=RLM_74,
        mottle_b=RLM_02,
        mottle_strength=1.35,
        demarcation_low=0.18,
        splinter_style="mid44",
    ),
    CamoRecipe(
        id="rlm-70-71-65-early",
        display_name="RLM 70/71/65 Early-War Dark Splinter",
        era="1940-1941",
        upper_a=RLM_70,
        upper_b=RLM_71,
        lower=RLM_65,
        mottle_a=RLM_71,
        mottle_b=RLM_70,
        mottle_strength=0.15,
        demarcation_low=0.65,
        splinter_style="early40",
    ),
    CamoRecipe(
        id="rlm-02-71-65-bof",
        display_name="RLM 02/71/65 Battle of France / Early Eastern",
        era="1940-1941",
        upper_a=RLM_71,
        upper_b=RLM_02,
        lower=RLM_65,
        mottle_a=RLM_02,
        mottle_b=RLM_71,
        mottle_strength=0.68,
        demarcation_low=0.25,
        splinter_style="early40",
    ),
    CamoRecipe(
        id="rlm-79-80-78-trop",
        display_name="RLM 79/80/78 Mediterranean Trop Spotted",
        era="1942-1943",
        upper_a=RLM_79,
        upper_b=RLM_79,
        lower=RLM_78,
        mottle_a=RLM_80,
        mottle_b=RLM_80,
        mottle_strength=0.95,
        demarcation_low=0.45,
        splinter_style="trop_spots",
        base_spinner_hex="#C8C4BA",
        roughness_bias=0.05,
    ),
    CamoRecipe(
        id="rlm-79-78-sand",
        display_name="RLM 79/78 Desert Sand Clean",
        era="1941-1943",
        upper_a=RLM_79,
        upper_b=RLM_79 * 0.96,
        lower=RLM_78,
        mottle_a=RLM_79,
        mottle_b=RLM_79,
        mottle_strength=0.10,
        demarcation_low=0.52,
        splinter_style="solid",
        base_spinner_hex="#C8C4BA",
        roughness_bias=0.06,
    ),
    CamoRecipe(
        id="rlm-81-82-76-late",
        display_name="RLM 81/82/76 Late-War Reich Defense",
        era="1944-1945",
        upper_a=RLM_81,
        upper_b=RLM_82,
        lower=RLM_76_LATE,
        mottle_a=RLM_82,
        mottle_b=RLM_81,
        mottle_strength=0.88,
        demarcation_low=0.0,
        splinter_style="late44",
    ),
    CamoRecipe(
        id="rlm-81-83-76-forest",
        display_name="RLM 81/83/76 Late-War Dark Forest",
        era="1944-1945",
        upper_a=RLM_81,
        upper_b=RLM_83,
        lower=RLM_76_LATE,
        mottle_a=RLM_83,
        mottle_b=RLM_81,
        mottle_strength=0.98,
        demarcation_low=0.15,
        splinter_style="late44",
    ),
    CamoRecipe(
        id="winter-whitewash",
        display_name="Winter Whitewash (Carpathians / Eastern Front)",
        era="1943-1945",
        upper_a=RLM_74,
        upper_b=RLM_75,
        lower=RLM_76,
        mottle_a=RLM_75,
        mottle_b=RLM_74,
        mottle_strength=0.72,
        demarcation_low=0.0,
        splinter_style="mid44",
        winter_wash=0.86,
        base_spinner_hex="#C8CAC6",
        roughness_bias=0.10,
    ),
    CamoRecipe(
        id="rlm-76-75-high-alt",
        display_name="RLM 76/75 High-Altitude Pale Low-Vis",
        era="1944",
        upper_a=RLM_76 * 0.92 + RLM_75 * 0.08,
        upper_b=RLM_76,
        lower=RLM_76 * 1.02,
        mottle_a=RLM_75,
        mottle_b=RLM_74,
        mottle_strength=0.48,
        demarcation_low=0.0,
        splinter_style="solid",
    ),
    CamoRecipe(
        id="night-rlm-22-75",
        display_name="RLM 22/75 Wilde Sau Night Fighter",
        era="1943-1944",
        upper_a=RLM_22,
        upper_b=RLM_74 * 0.45 + RLM_22 * 0.55,
        lower=RLM_22,
        mottle_a=RLM_75 * 0.55 + RLM_22 * 0.45,
        mottle_b=RLM_22,
        mottle_strength=0.45,
        demarcation_low=0.65,
        splinter_style="mid44",
        is_night=True,
        roughness_bias=0.10,
    ),
    CamoRecipe(
        id="bare-metal-factory",
        display_name="Factory Natural Alclad / Unpainted Metal",
        era="1944-1945",
        upper_a=ALCLAD_BASE,
        upper_b=ALCLAD_DARK,
        lower=ALCLAD_BASE * 1.03,
        mottle_a=RLM_02,
        mottle_b=ALCLAD_DARK,
        mottle_strength=0.0,
        demarcation_low=0.0,
        splinter_style="bare_metal",
        is_bare_metal=True,
        base_spinner_hex="#202424",
        roughness_bias=-0.20,
    ),
)

VARIANTS = {
    "bf109-g6": {
        "cache": Path.home() / ".cache/iron-skies/agy-bf109/skin_bake",
        "default_camo": "rlm-74-75-76-standard",
        "default_markings": "luftwaffe-1944",
        "default_immat": "lw-yellow-7-ii",
        "placement": {
            "wingAbsX": 3.25, "wingZ": -0.76, "wingUpperSize": 0.88, "wingLowerSize": 0.90,
            "wingAbsXMin": 1.85, "wingAbsXMax": 4.75, "wingZMin": -1.55, "wingZMax": 0.20,
            "fuseZ": 2.35, "fuseY": 0.09, "fuseSize": 0.72, "fuseAbsXMax": 0.48,
            "finZMin": 4.70, "finZMax": 5.38, "finYMin": 0.24, "finYMax": 1.54, "finAbsXMax": 0.16,
            "immatZMin": 0.75, "immatZMax": 4.15, "immatYMin": -0.34, "immatYMax": 0.56,
            "finSerialZMin": 4.16, "finSerialZMax": 4.66, "finSerialYMin": 0.98, "finSerialYMax": 1.22,
            "bandZMin": 3.52, "bandZMax": 3.94,
            "noseZMin": -3.04, "noseZMax": -1.45, "noseLowerYMax": 0.04,
            "spinnerZTip": -3.596, "spinnerZBack": -3.026, "spinnerCenterY": 0.06,
        },
    },
    "bf109-f2": {
        "cache": Path.home() / ".cache/iron-skies/agy-bf109-f2/skin_bake",
        "default_camo": "rlm-70-71-65-early",
        "default_markings": "luftwaffe-1941",
        "default_immat": "lw-black-1-i",
        "placement": {
            "wingAbsX": 3.25, "wingZ": -0.76, "wingUpperSize": 0.88, "wingLowerSize": 0.90,
            "wingAbsXMin": 1.85, "wingAbsXMax": 4.75, "wingZMin": -1.55, "wingZMax": 0.20,
            "fuseZ": 2.35, "fuseY": 0.09, "fuseSize": 0.72, "fuseAbsXMax": 0.48,
            "finZMin": 4.70, "finZMax": 5.38, "finYMin": 0.24, "finYMax": 1.54, "finAbsXMax": 0.16,
            "immatZMin": 0.75, "immatZMax": 4.15, "immatYMin": -0.34, "immatYMax": 0.56,
            "finSerialZMin": 4.16, "finSerialZMax": 4.66, "finSerialYMin": 0.98, "finSerialYMax": 1.22,
            "bandZMin": 3.52, "bandZMax": 3.94,
            "noseZMin": -3.04, "noseZMax": -1.45, "noseLowerYMax": 0.04,
            "spinnerZTip": -3.591, "spinnerZBack": -3.022, "spinnerCenterY": 0.06,
        },
    },
    "bf109-k4": {
        "cache": Path.home() / ".cache/iron-skies/agy-bf109-k4/skin_bake",
        "default_camo": "rlm-81-82-76-late",
        "default_markings": "luftwaffe-1944",
        "default_immat": "lw-green-1-iii",
        "placement": {
            "wingAbsX": 3.25, "wingZ": -0.76, "wingUpperSize": 0.88, "wingLowerSize": 0.90,
            "wingAbsXMin": 1.85, "wingAbsXMax": 4.75, "wingZMin": -1.55, "wingZMax": 0.20,
            "fuseZ": 2.22, "fuseY": 0.09, "fuseSize": 0.72, "fuseAbsXMax": 0.48,
            "finZMin": 4.70, "finZMax": 5.42, "finYMin": 0.24, "finYMax": 1.70, "finAbsXMax": 0.16,
            "immatZMin": 0.72, "immatZMax": 4.12, "immatYMin": -0.34, "immatYMax": 0.56,
            "finSerialZMin": 4.14, "finSerialZMax": 4.66, "finSerialYMin": 1.12, "finSerialYMax": 1.38,
            "bandZMin": 3.52, "bandZMax": 3.94,
            "noseZMin": -3.04, "noseZMax": -1.45, "noseLowerYMax": 0.04,
            "spinnerZTip": -3.596, "spinnerZBack": -3.026, "spinnerCenterY": 0.06,
        },
    },
}


# ---------------------------------------------------------------------------
# Fast deterministic 3D noise & projection helpers (same basis as build_bf109_skin.py)
# ---------------------------------------------------------------------------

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
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def sample_2d(tex: np.ndarray, u: np.ndarray, v: np.ndarray, u_range: tuple[float, float], v_range: tuple[float, float]) -> np.ndarray:
    th, tw = tex.shape
    u0, u1 = u_range
    v0, v1 = v_range
    fx = np.clip((u - u0) / (u1 - u0), 0.0, 0.999999) * (tw - 1)
    fy = np.clip((v1 - v) / (v1 - v0), 0.0, 0.999999) * (th - 1)
    x0 = np.floor(fx).astype(np.int32)
    y0 = np.floor(fy).astype(np.int32)
    x1 = np.minimum(x0 + 1, tw - 1)
    y1 = np.minimum(y0 + 1, th - 1)
    tx = fx - x0
    ty = fy - y0
    return (tex[y0, x0] * (1.0 - tx) + tex[y0, x1] * tx) * (1.0 - ty) + (tex[y1, x0] * (1.0 - tx) + tex[y1, x1] * tx) * ty


def build_splinter_plan(style: str, u_range=(-5.2, 5.2), v_range=(-5.6, 3.8), ppm=140) -> np.ndarray:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        draw.polygon([((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts], fill=255)

    if style == "early40":
        # Crisp angular 1940-41 RLM 70/71/02 hard-edged geometric splinter
        poly_m([(0.38, 1.65), (1.85, 1.55), (1.15, -0.60), (0.38, -0.72)])
        poly_m([(2.75, 1.46), (4.65, 1.28), (4.95, 0.05), (2.25, -0.20)])
        poly_m([(-0.38, 1.65), (-2.20, 1.50), (-1.55, -0.60), (-0.38, -0.72)])
        poly_m([(-3.10, 1.42), (-5.10, 1.25), (-5.10, 0.08), (-3.55, -0.05)])
        poly_m([(-0.46, 3.60), (0.46, 3.60), (0.46, 1.50), (-0.46, 1.85)])
        poly_m([(-0.42, -0.60), (0.42, -0.60), (0.36, -2.60), (-0.36, -2.20)])
        poly_m([(-1.55, -3.75), (-0.35, -3.75), (-0.65, -5.25), (-1.55, -5.25)])
        poly_m([(0.15, -3.75), (1.20, -3.75), (1.55, -5.25), (0.45, -5.25)])
        img = img.filter(ImageFilter.GaussianBlur(1.4))
    elif style == "late44":
        # Late-war MTT-Regensburg asymmetric RLM 81/82 splinter
        poly_m([(0.38, 1.65), (2.15, 1.52), (1.55, -0.58), (0.38, -0.72)])
        poly_m([(3.05, 1.42), (5.10, 1.25), (5.10, 0.12), (2.65, -0.18)])
        poly_m([(-0.38, 1.65), (-1.75, 1.52), (-2.35, -0.58), (-0.38, -0.72)])
        poly_m([(-3.35, 1.40), (-5.10, 1.25), (-5.10, 0.10), (-3.75, -0.02)])
        poly_m([(-0.46, 3.60), (0.46, 3.60), (0.46, 1.95), (-0.05, 1.72), (-0.46, 2.15)])
        poly_m([(-0.46, 1.10), (0.46, 1.10), (0.46, 0.32), (-0.46, 0.32)])
        poly_m([(-0.42, -0.72), (0.42, -0.72), (0.36, -2.45), (-0.36, -2.45)])
        poly_m([(-1.55, -3.80), (-0.25, -3.80), (-0.55, -5.25), (-1.55, -5.25)])
        poly_m([(0.35, -3.80), (1.55, -3.80), (1.55, -5.25), (0.65, -5.25)])
        img = img.filter(ImageFilter.GaussianBlur(4.2))
    else:
        # Mid-war 1943-44 Erla/WNF RLM 74/75 splinter
        poly_m([(0.38, 1.65), (2.35, 1.48), (1.75, -0.60), (0.38, -0.72)])
        poly_m([(3.25, 1.40), (5.10, 1.25), (5.10, 0.10), (2.85, -0.15)])
        poly_m([(-0.38, 1.65), (-1.95, 1.52), (-2.55, -0.58), (-0.38, -0.72)])
        poly_m([(-3.55, 1.38), (-5.10, 1.25), (-5.10, 0.12), (-3.95, 0.00)])
        poly_m([(-0.46, 3.60), (0.46, 3.60), (0.46, 1.80), (-0.46, 1.95)])
        poly_m([(-0.42, -0.70), (0.42, -0.70), (0.36, -2.35), (-0.36, -2.35)])
        poly_m([(-1.55, -3.75), (-0.15, -3.75), (-0.48, -5.25), (-1.55, -5.25)])
        poly_m([(0.48, -3.75), (1.55, -3.75), (1.55, -5.25), (0.85, -5.25)])
        img = img.filter(ImageFilter.GaussianBlur(3.6))

    return np.asarray(img, dtype=np.float32) / 255.0


def build_side_demarcation(side_sign: int, low_frac: float, u_range=(-5.6, 3.8), v_range=(-1.0, 1.8), ppm=140) -> tuple[np.ndarray, np.ndarray]:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    drop = 0.42 * low_frac
    img_upper = Image.new("L", (W, H), 0)
    du = ImageDraw.Draw(img_upper)
    if side_sign > 0:
        pts = [
            (3.25, 0.14 - drop), (2.55, 0.18 - drop), (1.90, 0.16 - drop), (1.20, 0.24 - drop),
            (0.65, 0.30 - drop), (-0.60, 0.30 - drop), (-1.35, 0.28 - drop), (-2.15, 0.22 - drop),
            (-3.05, 0.24 - drop), (-3.85, 0.30 - drop), (-4.65, 0.42 - drop * 0.7), (-5.45, 0.55 - drop * 0.6),
            (-5.45, 1.80), (3.25, 1.80),
        ]
    else:
        pts = [
            (3.25, 0.16 - drop), (2.45, 0.14 - drop), (1.75, 0.22 - drop), (1.15, 0.26 - drop),
            (0.65, 0.32 - drop), (-0.60, 0.32 - drop), (-1.45, 0.26 - drop), (-2.30, 0.24 - drop),
            (-3.20, 0.26 - drop), (-3.95, 0.34 - drop), (-4.70, 0.44 - drop * 0.7), (-5.45, 0.56 - drop * 0.6),
            (-5.45, 1.80), (3.25, 1.80),
        ]
    du.polygon([((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts], fill=255)
    blur = 10.0 if low_frac < 0.4 else 5.0
    img_upper = img_upper.filter(ImageFilter.GaussianBlur(blur))

    img_band = Image.new("L", (W, H), 0)
    db = ImageDraw.Draw(img_band)
    for poly in (
        [(3.25, 0.12 - drop), (2.10, 0.12 - drop), (1.75, 1.55), (3.25, 1.55)],
        [(-0.80, 0.20 - drop), (-2.45, 0.20 - drop), (-2.60, 1.55), (-0.95, 1.55)],
        [(-3.55, 0.25 - drop), (-4.70, 0.35 - drop), (-4.85, 1.75), (-3.65, 1.75)],
    ):
        db.polygon([((y - u0) * ppm, (v1 - z) * ppm) for y, z in poly], fill=255)
    img_band = img_band.filter(ImageFilter.GaussianBlur(8.5))
    return np.asarray(img_upper, dtype=np.float32) / 255.0, np.asarray(img_band, dtype=np.float32) / 255.0


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    t = np.clip((abs_x - 0.45) / (4.80 - 0.45), 0.0, 1.0)
    return 1.54 - 0.28 * t, -0.56 + 0.80 * (t ** 0.72)


def generate_variant(aircraft_id: str, cfg: dict) -> None:
    cache: Path = cfg["cache"]
    if not (cache / "pos.npy").is_file():
        raise FileNotFoundError(f"Missing bake cache for {aircraft_id}: {cache}")

    ac_dir = ROOT / "game" / "assets" / "aircraft" / aircraft_id
    camo_dir = ac_dir / "camo"
    camo_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n[bf109-camos] Loading 4K bake buffers for {aircraft_id} (downsampling cleanly to 2048x2048)...")
    # Stride-2 subsampling preserves exact mesh tags & world coordinates with zero boundary interpolation bleed.
    pos_raw = np.load(cache / "pos.npy")[::2, ::2]
    nrm_raw = np.load(cache / "nrm.npy")[::2, ::2]
    tag_raw = np.load(cache / "tag.npy")[::2, ::2]
    H, W, _ = pos_raw.shape

    pos = pos_raw - 10.0
    nrm = nrm_raw * 2.0 - 1.0
    nrm /= np.maximum(1e-6, np.linalg.norm(nrm, axis=-1, keepdims=True))
    X, Y, Z = pos[:, :, 0], pos[:, :, 1], pos[:, :, 2]
    absX = np.abs(X)
    Nx, Nz = nrm[:, :, 0], nrm[:, :, 2]
    tag = np.rint(tag_raw[:, :, 0] * 10.0).astype(np.uint8)
    del pos, pos_raw, nrm, nrm_raw, tag_raw

    src_ao = cache / "ao_raw.png"
    if src_ao.exists():
        ao = np.asarray(
            Image.open(src_ao).convert("L").resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao = np.ones((H, W), dtype=np.float32)

    print(f"[bf109-camos] Computing shared geometry, noise, panel-tone & weathering fields for {aircraft_id}...")
    n_broad = value_noise_3d(X, Y, Z, 1.40, 2101)
    n_mid = value_noise_3d(X, Y, Z, 5.5, 2202)
    n_fine = value_noise_3d(X, Y, Z, 28.0, 2303)
    n_micro = value_noise_3d(X, Y, Z, 120.0, 2404)
    n_stream = value_noise_3d(X * 6.8, Y * 0.55, Z * 6.8, 2.1, 2707)
    n_stream_fine = value_noise_3d(X * 14.5, Y * 1.15, Z * 14.5, 2.3, 2808)

    # Spraygun mottle fields
    m_a = value_noise_3d(X * 1.1, Y * 2.5, Z * 3.2, 2.0, 3001) * 0.58 + value_noise_3d(X * 1.3, Y * 4.0, Z * 4.6, 2.8, 3002) * 0.42
    m_b = value_noise_3d(X * 1.2, Y * 2.8, Z * 3.5, 2.1, 3003) * 0.58 + value_noise_3d(X * 1.4, Y * 4.4, Z * 5.0, 3.1, 3004) * 0.42
    m_cluster = value_noise_3d(X, Y * 0.70, Z * 1.2, 1.10, 3005)
    m_trop = value_noise_3d(X * 2.6, Y * 2.4, Z * 2.8, 2.1, 3099) * 0.65 + value_noise_3d(X * 4.8, Y * 4.6, Z * 4.8, 2.4, 3101) * 0.35

    plan_u, plan_v = (-5.2, 5.2), (-5.6, 3.8)
    side_u, side_v = (-5.6, 3.8), (-1.0, 1.8)
    splinters = {
        s: sample_2d(build_splinter_plan(s, plan_u, plan_v), X, Y, plan_u, plan_v)
        for s in ("mid44", "early40", "late44")
    }

    is_fuse = tag == 0
    is_wing = tag == 1
    is_fabric = tag == 2
    is_spinner = tag == 3
    is_canopy_frame = tag == 4
    is_control = tag == 5
    is_gear_door = tag == 6
    is_fin = tag == 7
    is_tailplane = tag == 8
    is_cowl = is_fuse & (Y > 0.68) & (Y < 3.03)
    is_wing_skin = is_wing & (absX > 0.38) & (Y > -0.75) & (Y < 1.60)
    fuse_or_fin = is_fuse | is_fin | (is_fabric & (absX < 0.14))
    wing_or_tail = is_wing | is_control | is_tailplane | (is_fabric & (absX >= 0.14))
    fin_mottle_boost = np.where(is_fin | (is_fabric & (absX < 0.14)), 0.18, 0.0)

    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.45, le_y - te_y)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    # Panel tonal variation (distinct per fuselage former & wing bay)
    fuse_stations = np.array([-4.05, -3.50, -2.95, -2.35, -1.78, -1.25, -0.70, 0.68, 1.48, 2.28, 3.03], dtype=np.float32)
    f_bin = np.searchsorted(fuse_stations, Y)
    w_x_bin = np.searchsorted(np.array([0.85, 1.45, 2.10, 2.80, 3.55, 4.25], dtype=np.float32), absX)
    w_c_bin = np.searchsorted(np.array([0.14, 0.42, 0.72], dtype=np.float32), c_frac)
    panel_id = np.where(is_fuse, f_bin * 3 + (X > 0).astype(np.int32), w_x_bin * 7 + w_c_bin * 2 + (X > 0).astype(np.int32))
    panel_hash = (((panel_id.astype(np.int64) * 1103515245 + 12345) >> 8) & 0xFF).astype(np.float32) / 255.0
    panel_tone = 1.0 + (panel_hash - 0.5) * 0.075

    # Crisp panel-line seam darkening mask (aligns 1:1 with 4K normal_tex seams!)
    seam_dark = np.zeros((H, W), dtype=np.float32)
    for st in fuse_stations:
        d = np.abs(Y - st)
        seam_dark = np.maximum(seam_dark, np.where(is_fuse, 1.0 - smoothstep(0.0020, 0.0055, d), 0.0) * 0.52)
    # Wing chordwise/spanwise seams
    for xst in (0.85, 1.45, 2.10, 2.80, 3.55, 4.25):
        d = np.abs(absX - xst)
        seam_dark = np.maximum(seam_dark, np.where(is_wing_skin, 1.0 - smoothstep(0.0020, 0.0055, d), 0.0) * 0.42)
    for cf in (0.14, 0.42, 0.72):
        d = np.abs(c_frac - cf) * chord
        seam_dark = np.maximum(seam_dark, np.where(is_wing_skin, 1.0 - smoothstep(0.0018, 0.0050, d), 0.0) * 0.36)
    # Cowl hinge line
    cowl_line = np.where(is_cowl & (absX > 0.14), 1.0 - smoothstep(0.0022, 0.0060, np.abs(Z - 0.08)), 0.0)
    seam_dark = np.maximum(seam_dark, cowl_line * 0.56)

    # DB 605 exhaust soot plume (both sides, aft of manifolds)
    exh_aft = 2.55 - Y
    in_plume = smoothstep(0.0, 0.06, exh_aft) * (1.0 - smoothstep(0.85, 2.35, exh_aft))
    plume_zc = 0.07 - 0.055 * np.clip(exh_aft, 0.0, 2.0)
    plume_w = 0.075 + 0.085 * np.clip(exh_aft, 0.0, 2.0)
    exh_z = np.exp(-((Z - plume_zc) / plume_w) ** 2)
    exh_mask = (is_fuse & (np.abs(Nx) > 0.30)) | (is_wing & (absX < 1.05) & (Y > -0.5) & (Y < 1.5))
    soot_core = np.where(exh_mask, in_plume * exh_z * 0.70 * (0.68 + 0.48 * n_stream), 0.0)
    soot_halo = np.where(exh_mask, in_plume * np.exp(-((Z - plume_zc) / (plume_w * 1.65)) ** 2) * 0.34 * (0.6 + 0.5 * n_mid), 0.0)

    # MG 131 cowling trough cordite
    mg_aft = 2.65 - Y
    mg_soot = np.where(
        is_cowl & (Nz > 0.35),
        smoothstep(0.0, 0.04, mg_aft) * (1.0 - smoothstep(0.35, 1.05, mg_aft))
        * np.exp(-((absX - 0.105) / (0.036 + 0.032 * np.clip(mg_aft, 0.0, 1.0))) ** 2)
        * 0.42 * (0.65 + 0.50 * n_stream_fine),
        0.0,
    )

    # Wing-root boot dirt & Alclad edge chipping
    port_root = is_wing & (Nz > 0.30) & (X < -0.36) & (X > -1.25) & (Y > -0.55) & (Y < 1.35)
    stbd_root = is_wing & (Nz > 0.30) & (X > 0.36) & (X < 1.10) & (Y > -0.50) & (Y < 1.25)
    root_fall = (1.0 - smoothstep(0.42, 1.15, absX)) * smoothstep(-0.55, 0.0, Y) * (1.0 - smoothstep(0.85, 1.35, Y))
    dirt_w = np.where(
        port_root, np.clip(root_fall * 0.42 * (0.55 + 0.55 * n_mid), 0.0, 0.46),
        np.where(stbd_root, root_fall * 0.12 * (0.5 + 0.5 * n_mid), 0.0),
    )
    chip_grain = 0.40 * n_fine + 0.60 * n_micro
    chip_cluster = smoothstep(0.44, 0.74, n_mid * 0.70 + n_broad * 0.30)
    chip_le = np.where(
        is_wing_skin & (c_frac < 0.036) & (absX > 0.48) & (absX < 4.75),
        smoothstep(0.64, 0.75, chip_grain) * (1.0 - c_frac / 0.036) * (0.5 + 0.5 * chip_cluster) * 0.60,
        0.0,
    )
    chip_root = np.where(port_root, smoothstep(0.66, 0.77, chip_grain + 0.08 * root_fall) * root_fall * 0.55, 0.0)
    chips_metal = np.clip(np.maximum(chip_le, chip_root), 0.0, 1.0)

    # Lower cowl oil seepage & wheel-well shadow rim
    is_belly = is_fuse & (Nz < -0.18) & (Y > -1.4) & (Y < 2.95)
    oil_belly = np.where(
        is_belly & (absX < 0.34),
        smoothstep(-1.4, 0.9, Y) * smoothstep(0.54, 0.77, n_stream * 0.6 + n_stream_fine * 0.4) * 0.42,
        0.0,
    )
    ww_dist = np.sqrt((absX - 1.18) ** 2 + (Y - 0.92) ** 2)
    ww_rim = np.where(is_wing & (Nz < -0.55) & (absX > 0.50) & (absX < 1.65) & (Y > 0.45) & (Y < 1.45),
                      1.0 - smoothstep(0.28, 0.38, ww_dist), 0.0)

    # Neutral factory wing-root walkway stencil line (not a national marking!)
    walk_y = np.abs(Y - (-0.18)) < 0.012
    walk_x = (absX > 0.46) & (absX < 1.32)
    walkway = np.where(is_wing & (Nz > 0.45) & walk_x & walk_y, 0.65, 0.0)

    # Cache demarcation side masks by low_frac
    side_cache: dict[float, tuple[np.ndarray, np.ndarray]] = {}
    for lf in sorted({r.demarcation_low for r in BF109_CAMO_RECIPES}):
        u_s, b_s = build_side_demarcation(+1, lf, side_u, side_v)
        u_p, b_p = build_side_demarcation(-1, lf, side_u, side_v)
        side_up = np.where(X >= 0, sample_2d(u_s, Y, Z, side_u, side_v), sample_2d(u_p, Y, Z, side_u, side_v))
        side_bd = np.where(X >= 0, sample_2d(b_s, Y, Z, side_u, side_v), sample_2d(b_p, Y, Z, side_u, side_v))
        side_cache[lf] = (side_up, side_bd)

    upper_wing_w = np.where(wing_or_tail, smoothstep(-0.08, 0.14, Nz), 0.0)

    camo_manifest_entries = []
    for recipe in BF109_CAMO_RECIPES:
        side_up, side_bd = side_cache[recipe.demarcation_low]
        upper_fuse_w = np.where(fuse_or_fin, side_up, 0.0)
        upper_w = np.where(is_gear_door, 0.0, np.maximum(upper_fuse_w, upper_wing_w))

        if recipe.splinter_style == "bare_metal":
            # Brushed unpainted Alclad aluminium with panel-by-panel tonal shifts & RLM 02 primer panels
            base_metal = recipe.upper_a * (0.86 + 0.24 * panel_hash[:, :, None])
            # Subtle brushed lengthwise grain
            grain = (n_stream_fine - 0.5) * 0.055 + (n_fine - 0.5) * 0.03
            albedo = np.clip(base_metal + grain[:, :, None], 0.0, 1.0)
            # Authentic late-war unpainted factory touch: RLM 02 primer on control surfaces / cowling access panels
            primer_panels = is_control | is_fabric | (is_fuse & (Y > -2.35) & (Y < -1.78) & (Z > 0.12))
            albedo = np.where(primer_panels[:, :, None], RLM_02 * (0.94 + 0.12 * n_mid[:, :, None]), albedo)
        else:
            if recipe.splinter_style == "trop_spots":
                # Mediterranean RLM 79 Sandgelb with soft sprayed RLM 80 Olivgrün blotches over upper surfaces
                spot_field = smoothstep(0.56, 0.72, m_trop) * smoothstep(0.32, 0.65, m_cluster)
                upper_col = (
                    recipe.upper_a[None, None, :] * (1.0 - spot_field[:, :, None] * 0.88)
                    + recipe.mottle_a[None, None, :] * (spot_field[:, :, None] * 0.88)
                )
            elif recipe.splinter_style == "solid":
                mix_f = smoothstep(0.35, 0.70, n_broad) * 0.55
                upper_col = (
                    recipe.upper_a[None, None, :] * (1.0 - mix_f[:, :, None])
                    + recipe.upper_b[None, None, :] * mix_f[:, :, None]
                )
            else:
                spl = splinters[recipe.splinter_style]
                spl_fuse = np.where(fuse_or_fin, side_bd, spl)
                upper_col = (
                    recipe.upper_b[None, None, :] * (1.0 - spl_fuse[:, :, None])
                    + recipe.upper_a[None, None, :] * spl_fuse[:, :, None]
                )

            albedo = (
                recipe.lower[None, None, :] * (1.0 - upper_w[:, :, None])
                + upper_col * upper_w[:, :, None]
            )

            # Fuselage & vertical fin airbrush mottle
            if recipe.mottle_strength > 0.01:
                env_low = -0.26 - 0.12 * recipe.demarcation_low
                mottle_env = np.where(
                    fuse_or_fin & (np.abs(Nx) > 0.30) & (Z > env_low) & (Z < 1.65) & (Y < 2.90),
                    (1.0 - upper_w * 0.82) * smoothstep(env_low, env_low + 0.24, Z) * (0.52 + 0.55 * m_cluster),
                    0.0,
                )
                mottle_env = np.clip(mottle_env + fin_mottle_boost * (1.0 - upper_w * 0.6), 0.0, 1.0)
                thresh_a = 0.56 - 0.08 * min(recipe.mottle_strength, 1.4)
                thresh_b = 0.60 - 0.08 * min(recipe.mottle_strength, 1.4)
                ma_w = np.clip(mottle_env * smoothstep(thresh_a, thresh_a + 0.19, m_a) * 0.72 * recipe.mottle_strength, 0.0, 0.86)
                mb_w = np.clip(mottle_env * smoothstep(thresh_b, thresh_b + 0.19, m_b) * 0.68 * recipe.mottle_strength, 0.0, 0.84)
                albedo = albedo * (1.0 - ma_w[:, :, None]) + recipe.mottle_a[None, None, :] * ma_w[:, :, None]
                albedo = albedo * (1.0 - mb_w[:, :, None]) + recipe.mottle_b[None, None, :] * mb_w[:, :, None]

        # Optional winter washable whitewash distemper worn over upper surfaces & fuselage flanks
        if recipe.winter_wash > 0.01:
            wash_zone = np.where(is_gear_door, 0.0, np.maximum(upper_w, np.where(fuse_or_fin & (Z > -0.18), 0.72, 0.0)))
            wash_wear = (
                0.55
                + 0.35 * n_broad
                + 0.22 * (n_stream - 0.5)
                - 0.28 * smoothstep(0.60, 0.85, n_mid)
                - 0.35 * seam_dark
            )
            wash_w = np.clip(wash_zone * wash_wear * recipe.winter_wash, 0.0, 0.90)
            # Wear off along wing leading edges and panel seams so underlying RLM 74/75 peeks through!
            le_strip = np.where(is_wing_skin & (c_frac < 0.08), (1.0 - c_frac / 0.08) * 0.62, 0.0)
            wash_w = np.clip(wash_w * (1.0 - le_strip), 0.0, 0.90)
            albedo = albedo * (1.0 - wash_w[:, :, None]) + WINTER_KALK[None, None, :] * wash_w[:, :, None]

        # Sun-fading / slight upper chalking + panel tonal modulation
        if not recipe.is_bare_metal:
            albedo *= panel_tone[:, :, None]
            sun_fade = np.clip(upper_w * smoothstep(0.20, 0.85, Nz) * (0.04 + 0.04 * n_broad), 0.0, 0.09)
            if not recipe.is_night:
                albedo = albedo * (1.0 - sun_fade[:, :, None]) + COL_CHALK[None, None, :] * sun_fade[:, :, None]

        # Canopy frames (RLM 66 dark grey or camo-tinted)
        frame_col = RLM_66 * 0.70 + recipe.upper_a * 0.30 if not recipe.is_bare_metal else RLM_66
        albedo = np.where(is_canopy_frame[:, :, None], frame_col[None, None, :], albedo)

        # Clean base spinner (no spiral — Layer 3 immatriculation paints spirals/tricolours cleanly!)
        sp_hex = recipe.base_spinner_hex.lstrip("#")
        sp_col = _rgb(int(sp_hex[0:2], 16), int(sp_hex[2:4], 16), int(sp_hex[4:6], 16))
        albedo = np.where(is_spinner[:, :, None], sp_col[None, None, :], albedo)

        # Wheel well shadow rim
        albedo = albedo * (1.0 - ww_rim[:, :, None]) + COL_WHEEL_WELL[None, None, :] * ww_rim[:, :, None]

        # Subtle neutral wing-root walkway stencil line
        walk_col = COL_STENCIL_WHITE if (recipe.is_night or recipe.id == "rlm-70-71-65-early") else COL_STENCIL_RED
        albedo = albedo * (1.0 - walkway[:, :, None]) + walk_col[None, None, :] * walkway[:, :, None]

        # Exhaust soot, cordite, wing-root boot scuffing, Alclad chips & belly oil
        albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
        albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
        albedo = albedo * (1.0 - mg_soot[:, :, None]) + COL_SOOT_DARK[None, None, :] * mg_soot[:, :, None]
        albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT[None, None, :] * dirt_w[:, :, None]
        if not recipe.is_bare_metal:
            albedo = albedo * (1.0 - chips_metal[:, :, None]) + ALCLAD_BASE[None, None, :] * chips_metal[:, :, None]
        albedo = albedo * (1.0 - oil_belly[:, :, None]) + COL_OIL[None, None, :] * oil_belly[:, :, None]

        # Panel-line crevice & Cycles AO darkening
        albedo *= (1.0 - seam_dark * 0.28)[:, :, None]
        albedo *= (0.86 + 0.14 * ao)[:, :, None]

        out_path = camo_dir / f"{recipe.id}.png"
        u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
        Image.fromarray(u8, mode="RGB").save(out_path, optimize=True)
        print(f"  [{aircraft_id}] wrote camo/{recipe.id}.png ({out_path.stat().st_size / (1024 * 1024):.2f} MiB)")

        camo_manifest_entries.append({
            "id": recipe.id,
            "displayName": recipe.display_name,
            "era": recipe.era,
            "texture": f"{recipe.id}.png",
            "baseSpinnerHex": recipe.base_spinner_hex,
            "isBareMetal": recipe.is_bare_metal,
            "roughnessBias": recipe.roughness_bias,
        })

    # Write ADR-0015 directory LICENSE and per-aircraft livery.json
    (camo_dir / "LICENSE").write_text(
        f"{aircraft_id} unmarked base camouflages (ADR-0073 / Spec 0178)\n"
        "=============================================================\n\n"
        "These unmarked base camouflage textures generated by tools/textures/build_bf109_camos.py\n"
        "are original in-house procedural artwork.\n"
        "Copyright (c) 2026 Pavel Opička (GitHub: popicka70). All rights reserved.\n"
        "Licence: LICENSE-ASSETS.md in the repository root (ADR-0015).\n\n"
        "No third-party skin, texture, or copyrighted artwork is included.\n",
        encoding="utf-8",
    )

    livery_json = {
        "schemaVersion": 1,
        "aircraftId": aircraft_id,
        "defaultCamouflage": cfg["default_camo"],
        "defaultMarkings": cfg["default_markings"],
        "defaultImmatriculation": cfg["default_immat"],
        "camouflages": camo_manifest_entries,
        "placement": cfg["placement"],
    }
    (ac_dir / "livery.json").write_text(
        json.dumps(livery_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"  [{aircraft_id}] wrote livery.json ({len(camo_manifest_entries)} camos)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aircraft", choices=sorted(VARIANTS), help="Generate one variant only")
    args = parser.parse_args()
    targets = [args.aircraft] if args.aircraft else ["bf109-g6", "bf109-f2", "bf109-k4"]
    for ac in targets:
        generate_variant(ac, VARIANTS[ac])


if __name__ == "__main__":
    main()
