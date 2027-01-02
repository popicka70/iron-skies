#!/usr/bin/env python3
"""Generate original fleet-shared WW2 national aircraft markings atlases and livery catalogs.

Outputs (ADR-0015 Protected, 100% original procedural vector artwork, strictly zero banned
political emblems):
  - game/assets/liveries/markings/<id>.png      (1024x1024 RGBA8, 2x2 quadrants)
      Q0 (0..512, 0..512)      : Upper wing insignia
      Q1 (512..1024, 0..512)   : Lower wing insignia
      Q2 (0..512, 512..1024)   : Fuselage side insignia
      Q3 (512..1024, 512..1024): Fin / rudder national flash (transparent when clean)
  - game/assets/liveries/markings.json          (29 national marking sets incl. none)
  - game/assets/liveries/immatriculations.json  (50 curated presets + None + Custom)
  - game/assets/liveries/LICENSE

Usage:
    python3 tools/textures/build_livery_markings.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
LIVERIES_DIR = ROOT / "game" / "assets" / "liveries"
MARKINGS_DIR = LIVERIES_DIR / "markings"

# Calibrated matte WW2 aviation insignia paint colors (sRGB 0..255; never clipped 255 pure white).
WHITE = (218, 215, 206, 255)
BLACK = (24, 25, 26, 255)
RAF_BLUE = (24, 42, 82, 255)
RAF_RED = (146, 38, 34, 255)
RAF_YELLOW = (206, 162, 36, 255)
US_BLUE = (26, 40, 74, 255)
VVS_RED = (178, 34, 30, 255)
SLOVAK_BLUE = (24, 72, 148, 255)
SLOVAK_RED = (182, 34, 34, 255)
HUNGARIAN_RED = (176, 36, 36, 255)
HUNGARIAN_GREEN = (44, 114, 58, 255)
ROMANIAN_BLUE = (28, 62, 138, 255)
ROMANIAN_YELLOW = (218, 174, 34, 255)
ROMANIAN_RED = (184, 36, 36, 255)
SWISS_RED = (188, 30, 34, 255)
CZECH_BLUE = (26, 66, 142, 255)
CZECH_RED = (184, 36, 36, 255)
POLISH_RED = (184, 34, 36, 255)
FRENCH_BLUE = (26, 62, 138, 255)
FRENCH_RED = (182, 36, 36, 255)
ITALIAN_GREEN = (42, 118, 62, 255)
ITALIAN_RED = (178, 38, 38, 255)
ANR_YELLOW = (212, 168, 36, 255)
RA_SLATE = (42, 44, 46, 255)
FINNISH_BLUE = (34, 92, 168, 255)
IJN_RED = (166, 26, 28, 255)
IJA_RED = (176, 32, 28, 255)

SS = 2
QUAD = 512


def _new_quad() -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    s = QUAD * SS
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), s


def _finish_quad(img: Image.Image) -> Image.Image:
    return img.resize((QUAD, QUAD), Image.Resampling.LANCZOS)


def _star_points(cx: float, cy: float, r_outer: float, r_inner: float) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(10):
        ang = -math.pi * 0.5 + i * (math.pi / 5.0)
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def _draw_patriarchal_double_cross(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] | None = None,
    outline_px: float = 0.0,
) -> None:
    stem_half = radius * 0.105
    stem_top = cy - radius * 0.68
    stem_bot = cy + radius * 0.68
    upper_y = cy - radius * 0.25
    upper_half_w = radius * 0.36
    upper_half_h = radius * 0.095
    lower_y = cy + radius * 0.14
    lower_half_w = radius * 0.50
    lower_half_h = radius * 0.100

    def _bars(pad: float, col: tuple[int, int, int, int]) -> None:
        draw.rectangle([cx - stem_half - pad, stem_top - pad, cx + stem_half + pad, stem_bot + pad], fill=col)
        draw.rectangle([cx - upper_half_w - pad, upper_y - upper_half_h - pad,
                        cx + upper_half_w + pad, upper_y + upper_half_h + pad], fill=col)
        draw.rectangle([cx - lower_half_w - pad, lower_y - lower_half_h - pad,
                        cx + lower_half_w + pad, lower_y + lower_half_h + pad], fill=col)

    if outline is not None and outline_px > 0.0:
        _bars(outline_px, outline)
    _bars(0.0, fill)


# --- RAF Markings ---

def draw_raf_roundel(kind: str) -> Image.Image:
    """RAF roundels: 'B' (upper wing blue/red), 'C1' (1942-45 thin yellow/white), 'A1' (1940 wide yellow/white)."""
    img, draw, s = _new_quad()
    c = s * 0.5
    if kind == "B":
        rings = [(0.455, RAF_BLUE), (0.185, RAF_RED)]
    elif kind == "C1":
        rings = [(0.455, RAF_YELLOW), (0.405, RAF_BLUE), (0.215, WHITE), (0.165, RAF_RED)]
    elif kind == "C":
        rings = [(0.455, RAF_BLUE), (0.245, WHITE), (0.195, RAF_RED)]
    elif kind == "WW1_A":
        # WW1 RFC / RNAS Type A roundel (1:3:5 red:white:blue with crisp thin white rim on PC10)
        rings = [(0.460, WHITE), (0.432, RAF_BLUE), (0.278, WHITE), (0.132, RAF_RED)]
    else:  # A1 (1940 Battle of Britain)
        rings = [(0.455, RAF_YELLOW), (0.365, RAF_BLUE), (0.255, WHITE), (0.145, RAF_RED)]
    for rf, col in rings:
        r = s * rf
        draw.ellipse([c - r, c - r, c + r, c + r], fill=col)
    return _finish_quad(img)


def draw_ww1_rfc_rudder() -> Image.Image:
    """WW1 RFC / RNAS full-height vertical rudder tricolour (Red leading / White middle / Blue aft)."""
    img, draw, s = _new_quad()
    t1, t2 = s // 3, (2 * s) // 3
    draw.rectangle([0, 0, t1, s], fill=RAF_RED)
    draw.rectangle([t1, 0, t2, s], fill=WHITE)
    draw.rectangle([t2, 0, s, s], fill=RAF_BLUE)
    return _finish_quad(img)


def draw_raf_fin_flash(thin_white: bool = True) -> Image.Image:
    """RAF vertical fin flash (Red leading / White middle / Blue aft)."""
    img, draw, s = _new_quad()
    x0, x1 = int(s * 0.14), int(s * 0.86)
    y0, y1 = int(s * 0.16), int(s * 0.84)
    w = x1 - x0
    if thin_white:
        # 1942-45 Type C fin flash: wide red, thin white, wide blue
        r_end = x0 + int(w * 0.45)
        w_end = x0 + int(w * 0.55)
    else:
        # 1940 equal thirds
        r_end = x0 + w // 3
        w_end = x0 + (2 * w) // 3
    draw.rectangle([x0, y0, r_end, y1], fill=RAF_RED)
    draw.rectangle([r_end, y0, w_end, y1], fill=WHITE)
    draw.rectangle([w_end, y0, x1, y1], fill=RAF_BLUE)
    return _finish_quad(img)


# --- USAAF Markings ---

def draw_usaaf_star_bar(with_bars: bool = True) -> Image.Image:
    """USAAF 1943-45 Stars & Bars (or 1942-43 plain white star in Insignia Blue disc)."""
    img, draw, s = _new_quad()
    c = s * 0.5
    if with_bars:
        r_disc = s * 0.275
        bar_half_w = s * 0.475
        bar_half_h = s * 0.120
        border = s * 0.032
        # Blue border rectangle + circle
        draw.rectangle([c - bar_half_w, c - bar_half_h - border, c + bar_half_w, c + bar_half_h + border], fill=US_BLUE)
        draw.ellipse([c - r_disc - border, c - r_disc - border, c + r_disc + border, c + r_disc + border], fill=US_BLUE)
        # White horizontal side bars
        draw.rectangle([c - bar_half_w + border, c - bar_half_h, c + bar_half_w - border, c + bar_half_h], fill=WHITE)
        # Inner blue disc + white 5-point star
        draw.ellipse([c - r_disc, c - r_disc, c + r_disc, c + r_disc], fill=US_BLUE)
        draw.polygon(_star_points(c, c, r_disc * 0.96, r_disc * 0.37), fill=WHITE)
    else:
        r_disc = s * 0.440
        draw.ellipse([c - r_disc, c - r_disc, c + r_disc, c + r_disc], fill=US_BLUE)
        draw.polygon(_star_points(c, c, r_disc * 0.95, r_disc * 0.37), fill=WHITE)
    return _finish_quad(img)


# --- Soviet VVS Markings ---

def draw_vvs_star(late_border: bool = True) -> Image.Image:
    """Soviet VVS Red Star: 1943-45 white+red double outline, or 1941-43 black-outlined star."""
    img, draw, s = _new_quad()
    c = s * 0.5
    if late_border:
        draw.polygon(_star_points(c, c, s * 0.465, s * 0.182), fill=VVS_RED)
        draw.polygon(_star_points(c, c, s * 0.435, s * 0.170), fill=WHITE)
        draw.polygon(_star_points(c, c, s * 0.382, s * 0.148), fill=VVS_RED)
    else:
        draw.polygon(_star_points(c, c, s * 0.455, s * 0.178), fill=BLACK)
        draw.polygon(_star_points(c, c, s * 0.425, s * 0.165), fill=VVS_RED)
    return _finish_quad(img)


# --- Slovak Markings ---

def draw_slovak_snp_roundel() -> Image.Image:
    img, draw, s = _new_quad()
    c = s * 0.5
    r_outer = s * 0.455
    r_blue = s * 0.395
    draw.ellipse([c - r_outer, c - r_outer, c + r_outer, c + r_outer], fill=WHITE)
    draw.ellipse([c - r_blue, c - r_blue, c + r_blue, c + r_blue], fill=SLOVAK_BLUE)
    _draw_patriarchal_double_cross(draw, c, c, r_blue * 0.94, fill=SLOVAK_RED, outline=WHITE, outline_px=s * 0.020)
    return _finish_quad(img)


def draw_slovak_snp_rudder() -> Image.Image:
    img, draw, s = _new_quad()
    t1, t2 = s // 3, (2 * s) // 3
    draw.rectangle([0, 0, s, t1], fill=WHITE)
    draw.rectangle([0, t1, s, t2], fill=SLOVAK_BLUE)
    draw.rectangle([0, t2, s, s], fill=SLOVAK_RED)
    return _finish_quad(img)


def draw_slovak_svz_1941_cross() -> Image.Image:
    img, draw, s = _new_quad()
    c = s * 0.5
    arm_len = s * 0.455
    arm_half_w = s * 0.125
    border = s * 0.036
    draw.rectangle([c - arm_len, c - arm_half_w - border, c + arm_len, c + arm_half_w + border], fill=WHITE)
    draw.rectangle([c - arm_half_w - border, c - arm_len, c + arm_half_w + border, c + arm_len], fill=WHITE)
    inner_len = arm_len - border
    draw.rectangle([c - inner_len, c - arm_half_w, c + inner_len, c + arm_half_w], fill=SLOVAK_BLUE)
    draw.rectangle([c - arm_half_w, c - inner_len, c + arm_half_w, c + inner_len], fill=SLOVAK_BLUE)
    r_dot = s * 0.095
    draw.ellipse([c - r_dot, c - r_dot, c + r_dot, c + r_dot], fill=SLOVAK_RED)
    return _finish_quad(img)


def draw_slovak_svz_1939_roundel() -> Image.Image:
    img, draw, s = _new_quad()
    c = s * 0.5
    r_outer = s * 0.455
    r_blue = s * 0.390
    draw.ellipse([c - r_outer, c - r_outer, c + r_outer, c + r_outer], fill=WHITE)
    draw.ellipse([c - r_blue, c - r_blue, c + r_blue, c + r_blue], fill=SLOVAK_BLUE)
    _draw_patriarchal_double_cross(draw, c, c, r_blue * 0.90, fill=SLOVAK_RED, outline=None)
    return _finish_quad(img)


# --- Polish, Free French, Czechoslovak, Italian, Finnish ---

def draw_polish_checkerboard() -> Image.Image:
    """Polish Air Force Szachownica: red & white quartered checkerboard with inverted border."""
    img, draw, s = _new_quad()
    c = s * 0.5
    outer = s * 0.440
    inner = s * 0.380
    # Outer counter-colored rim
    draw.rectangle([c - outer, c - outer, c, c], fill=WHITE)
    draw.rectangle([c, c - outer, c + outer, c], fill=POLISH_RED)
    draw.rectangle([c - outer, c, c, c + outer], fill=POLISH_RED)
    draw.rectangle([c, c, c + outer, c + outer], fill=WHITE)
    # Inner checkerboard squares
    draw.rectangle([c - inner, c - inner, c, c], fill=POLISH_RED)
    draw.rectangle([c, c - inner, c + inner, c], fill=WHITE)
    draw.rectangle([c - inner, c, c, c + inner], fill=WHITE)
    draw.rectangle([c, c, c + inner, c + inner], fill=POLISH_RED)
    return _finish_quad(img)


def draw_french_roundel() -> Image.Image:
    """French Air Force / FAFL Armée de l'Air blue-white-red cocarde."""
    img, draw, s = _new_quad()
    c = s * 0.5
    for rf, col in ((0.455, FRENCH_RED), (0.310, WHITE), (0.165, FRENCH_BLUE)):
        r = s * rf
        draw.ellipse([c - r, c - r, c + r, c + r], fill=col)
    return _finish_quad(img)


def draw_french_rudder() -> Image.Image:
    img, draw, s = _new_quad()
    t1, t2 = s // 3, (2 * s) // 3
    draw.rectangle([0, 0, t1, s], fill=FRENCH_BLUE)
    draw.rectangle([t1, 0, t2, s], fill=WHITE)
    draw.rectangle([t2, 0, s, s], fill=FRENCH_RED)
    return _finish_quad(img)


def draw_italian_roundel() -> Image.Image:
    """Italian Co-Belligerent Air Force (1943-45) green-white-red tricolour roundel."""
    img, draw, s = _new_quad()
    c = s * 0.5
    for rf, col in ((0.455, ITALIAN_RED), (0.305, WHITE), (0.160, ITALIAN_GREEN)):
        r = s * rf
        draw.ellipse([c - r, c - r, c + r, c + r], fill=col)
    return _finish_quad(img)


def draw_italian_rudder() -> Image.Image:
    """Italian green / white / red vertical rudder tricolour."""
    img, draw, s = _new_quad()
    t1, t2 = s // 3, (2 * s) // 3
    draw.rectangle([0, 0, t1, s], fill=ITALIAN_GREEN)
    draw.rectangle([t1, 0, t2, s], fill=WHITE)
    draw.rectangle([t2, 0, s, s], fill=ITALIAN_RED)
    return _finish_quad(img)


def draw_ra_wing_disc(upper: bool = True) -> Image.Image:
    """Regia Aeronautica (1940-43) clean neutral geometric wing disc (zero prohibited political symbols)."""
    img, draw, s = _new_quad()
    c = s * 0.5
    if upper:
        # Dark slate-charcoal disc with crisp matte white contrast rim and clean geometric inner ring
        rings = [
            (0.455, WHITE),
            (0.415, RA_SLATE),
            (0.305, WHITE),
            (0.280, RA_SLATE),
        ]
    else:
        # Light underside matte white disc with dark slate outer trim and clean geometric inner ring
        rings = [
            (0.455, RA_SLATE),
            (0.425, WHITE),
            (0.305, RA_SLATE),
            (0.278, WHITE),
        ]
    for rf, col in rings:
        r = s * rf
        draw.ellipse([c - r, c - r, c + r, c + r], fill=col)
    return _finish_quad(img)


def draw_ra_savoy_cross_rudder() -> Image.Image:
    """Regia Aeronautica (1940-43) clean matte white Savoy cross on rudder (zero prohibited symbols)."""
    img, draw, s = _new_quad()
    c = s * 0.5
    arm_half = s * 0.115
    pad = s * 0.014
    x0, x1 = s * 0.05, s * 0.95
    y0, y1 = s * 0.04, s * 0.96
    edge = (36, 38, 40, 220)
    # Subtle dark edge outline so the white Savoy cross stays crisp over pale desert tails
    draw.rectangle([x0 - pad, c - arm_half - pad, x1 + pad, c + arm_half + pad], fill=edge)
    draw.rectangle([c - arm_half - pad, y0 - pad, c + arm_half + pad, y1 + pad], fill=edge)
    draw.rectangle([x0, c - arm_half, x1, c + arm_half], fill=WHITE)
    draw.rectangle([c - arm_half, y0, c + arm_half, y1], fill=WHITE)
    return _finish_quad(img)


def draw_anr_wing_bracket() -> Image.Image:
    """ANR (1943-45) clean geometric yellow/black two-bar square-bracket flash (zero prohibited symbols)."""
    img, draw, s = _new_quad()
    x_l0, x_l1 = s * 0.14, s * 0.37
    x_r0, x_r1 = s * 0.63, s * 0.86
    y0, y1 = s * 0.12, s * 0.88
    bar_t = s * 0.105
    pad = s * 0.024

    def _draw_bracket(outer_x: float, inner_x: float, extra: float, col: tuple[int, int, int, int]) -> None:
        # Left bracket opens right (outer_x < inner_x); right bracket opens left (outer_x > inner_x)
        if outer_x < inner_x:
            vx0, vx1 = outer_x - extra, outer_x + bar_t + extra
            hx0, hx1 = outer_x - extra, inner_x + extra
        else:
            vx0, vx1 = outer_x - bar_t - extra, outer_x + extra
            hx0, hx1 = inner_x - extra, outer_x + extra
        draw.rectangle([vx0, y0 - extra, vx1, y1 + extra], fill=col)
        draw.rectangle([hx0, y0 - extra, hx1, y0 + bar_t + extra], fill=col)
        draw.rectangle([hx0, y1 - bar_t - extra, hx1, y1 + extra], fill=col)

    _draw_bracket(x_l0, x_l1, pad, ANR_YELLOW)
    _draw_bracket(x_r1, x_r0, pad, ANR_YELLOW)
    _draw_bracket(x_l0, x_l1, 0.0, BLACK)
    _draw_bracket(x_r1, x_r0, 0.0, BLACK)
    return _finish_quad(img)


def draw_anr_fuselage_flag() -> Image.Image:
    """ANR (1943-45) clean rectangular green-white-red tricolour fuselage flash with yellow border."""
    img, draw, s = _new_quad()
    x0, x1 = int(s * 0.08), int(s * 0.92)
    y0, y1 = int(s * 0.22), int(s * 0.78)
    edge = int(s * 0.012)
    border = int(s * 0.036)
    draw.rectangle([x0 - edge, y0 - edge, x1 + edge, y1 + edge], fill=BLACK)
    draw.rectangle([x0, y0, x1, y1], fill=ANR_YELLOW)
    ix0, ix1 = x0 + border, x1 - border
    iy0, iy1 = y0 + border, y1 - border
    w = ix1 - ix0
    t1 = ix0 + w // 3
    t2 = ix0 + (2 * w) // 3
    draw.rectangle([ix0, iy0, t1, iy1], fill=ITALIAN_GREEN)
    draw.rectangle([t1, iy0, t2, iy1], fill=WHITE)
    draw.rectangle([t2, iy0, ix1, iy1], fill=ITALIAN_RED)
    return _finish_quad(img)


def draw_finnish_1945_roundel() -> Image.Image:
    """Post-1945 Finnish Air Force clean white-blue-white roundel (zero prohibited symbols)."""
    img, draw, s = _new_quad()
    c = s * 0.5
    for rf, col in ((0.455, WHITE), (0.330, FINNISH_BLUE), (0.175, WHITE)):
        r = s * rf
        draw.ellipse([c - r, c - r, c + r, c + r], fill=col)
    return _finish_quad(img)


# --- Axis & Neutral Markings ---

def draw_ww1_iron_cross() -> Image.Image:
    """WW1 Imperial German Luftstreitkraefte 1914-1918 Eisernes Kreuz (curved-arm cross on white)."""
    img, draw, s = _new_quad()
    c = s * 0.5

    def _curved_cross(scale: float, col: tuple[int, int, int, int]) -> None:
        r_outer = s * 0.44 * scale
        half_tip = s * 0.215 * scale
        half_waist = s * 0.082 * scale
        pts: list[tuple[float, float]] = []
        steps = 10
        for rot in range(4):
            ang = rot * math.pi * 0.5
            ca, sa = math.cos(ang), math.sin(ang)

            def _rot(x: float, y: float) -> tuple[float, float]:
                return (c + x * ca - y * sa, c + x * sa + y * ca)

            for i in range(steps + 1):
                t = i / steps
                y = half_waist + (r_outer - half_waist) * t
                x = half_waist + (half_tip - half_waist) * (t * t)
                pts.append(_rot(x, y))
            for i in range(steps, -1, -1):
                t = i / steps
                y = half_waist + (r_outer - half_waist) * t
                x = -(half_waist + (half_tip - half_waist) * (t * t))
                pts.append(_rot(x, y))
        draw.polygon(pts, fill=col)

    _curved_cross(1.06, WHITE)
    _curved_cross(0.93, BLACK)
    return _finish_quad(img)


def draw_balkenkreuz(outline_only: bool = False, outer_black_trim: bool = False) -> Image.Image:
    img, draw, s = _new_quad()
    c = s * 0.5
    half = s * 0.46
    black_w = half * 0.25
    white_w = black_w + half * 0.145
    white_len = half * 0.88
    trim_w = white_w + half * 0.065

    if outline_only:
        draw.rectangle([c - white_len, c - white_w, c + white_len, c + white_w], fill=WHITE)
        draw.rectangle([c - white_w, c - white_len, c + white_w, c + white_len], fill=WHITE)
        draw.rectangle([c - half, c - black_w, c + half, c + black_w], fill=(0, 0, 0, 0))
        draw.rectangle([c - black_w, c - half, c + black_w, c + half], fill=(0, 0, 0, 0))
    else:
        if outer_black_trim:
            draw.rectangle([c - half, c - trim_w, c + half, c + trim_w], fill=BLACK)
            draw.rectangle([c - trim_w, c - half, c + trim_w, c + half], fill=BLACK)
        draw.rectangle([c - white_len, c - white_w, c + white_len, c + white_w], fill=WHITE)
        draw.rectangle([c - white_w, c - white_len, c + white_w, c + white_len], fill=WHITE)
        draw.rectangle([c - half, c - black_w, c + half, c + black_w], fill=BLACK)
        draw.rectangle([c - black_w, c - half, c + black_w, c + half], fill=BLACK)
    return _finish_quad(img)


def draw_hungarian_mkhl_cross() -> Image.Image:
    img, draw, s = _new_quad()
    c = s * 0.5
    outer, inner, arm = s * 0.445, s * 0.420, s * 0.125
    draw.rectangle([c - outer, c - outer, c + outer, c + outer], fill=WHITE)
    draw.rectangle([c - inner, c - inner, c + inner, c + inner], fill=BLACK)
    draw.rectangle([c - inner, c - arm, c + inner, c + arm], fill=WHITE)
    draw.rectangle([c - arm, c - inner, c + arm, c + inner], fill=WHITE)
    return _finish_quad(img)


def draw_hungarian_rudder() -> Image.Image:
    img, draw, s = _new_quad()
    t1, t2 = s // 3, (2 * s) // 3
    draw.rectangle([0, 0, s, t1], fill=HUNGARIAN_RED)
    draw.rectangle([0, t1, s, t2], fill=WHITE)
    draw.rectangle([0, t2, s, s], fill=HUNGARIAN_GREEN)
    return _finish_quad(img)


def draw_romanian_arr_cross() -> Image.Image:
    img, draw, s = _new_quad()
    c = s * 0.5
    arm_len, arm_w, tip_flare, tip_notch, pad = s * 0.445, s * 0.118, s * 0.165, s * 0.085, s * 0.016

    def _m_cross(extra: float, col: tuple[int, int, int, int]) -> None:
        for dx, dy in ((1, 0), (-1, 0), (0, -1), (0, 1)):
            px, py = -dy, dx
            p0 = (c + px * (arm_w + extra), c + py * (arm_w + extra))
            p1 = (c + dx * (arm_len - tip_notch) + px * (arm_w + extra),
                  c + dy * (arm_len - tip_notch) + py * (arm_w + extra))
            p2 = (c + dx * (arm_len + extra) + px * (tip_flare + extra),
                  c + dy * (arm_len + extra) + py * (tip_flare + extra))
            p3 = (c + dx * (arm_len - tip_notch * 0.7 + extra),
                  c + dy * (arm_len - tip_notch * 0.7 + extra))
            p4 = (c + dx * (arm_len + extra) - px * (tip_flare + extra),
                  c + dy * (arm_len + extra) - py * (tip_flare + extra))
            p5 = (c + dx * (arm_len - tip_notch) - px * (arm_w + extra),
                  c + dy * (arm_len - tip_notch) - py * (arm_w + extra))
            p6 = (c - px * (arm_w + extra), c - py * (arm_w + extra))
            draw.polygon([p0, p1, p2, p3, p4, p5, p6], fill=col)

    _m_cross(pad, BLACK)
    _m_cross(0.0, ROMANIAN_YELLOW)
    for r_frac, col in ((0.145, ROMANIAN_BLUE), (0.095, ROMANIAN_YELLOW), (0.048, ROMANIAN_RED)):
        r = s * r_frac
        draw.ellipse([c - r, c - r, c + r, c + r], fill=col)
    return _finish_quad(img)


def draw_romanian_rudder() -> Image.Image:
    img, draw, s = _new_quad()
    t1, t2 = s // 3, (2 * s) // 3
    draw.rectangle([0, 0, t1, s], fill=ROMANIAN_BLUE)
    draw.rectangle([t1, 0, t2, s], fill=ROMANIAN_YELLOW)
    draw.rectangle([t2, 0, s, s], fill=ROMANIAN_RED)
    return _finish_quad(img)


def draw_swiss_cross(square_bg: bool = True) -> Image.Image:
    img, draw, s = _new_quad()
    c = s * 0.5
    if square_bg:
        half = s * 0.455
        draw.rectangle([c - half, c - half, c + half, c + half], fill=SWISS_RED)
        arm_len_x, arm_len_y, arm_w_x, arm_w_y = s * 0.315, s * 0.315, s * 0.095, s * 0.095
    else:
        draw.rectangle([0, 0, s, s], fill=SWISS_RED)
        arm_len_x, arm_len_y, arm_w_x, arm_w_y = s * 0.410, s * 0.230, s * 0.125, s * 0.072
    draw.rectangle([c - arm_len_x, c - arm_w_y, c + arm_len_x, c + arm_w_y], fill=WHITE)
    draw.rectangle([c - arm_w_x, c - arm_len_y, c + arm_w_x, c + arm_len_y], fill=WHITE)
    return _finish_quad(img)


def draw_czechoslovak_roundel() -> Image.Image:
    img, draw, s = _new_quad()
    c = s * 0.5
    r_outer, r_inner = s * 0.455, s * 0.405
    draw.ellipse([c - r_outer, c - r_outer, c + r_outer, c + r_outer], fill=CZECH_BLUE)
    bbox = [c - r_inner, c - r_inner, c + r_inner, c + r_inner]
    draw.pieslice(bbox, start=120, end=240, fill=CZECH_BLUE)
    draw.pieslice(bbox, start=240, end=360, fill=WHITE)
    draw.pieslice(bbox, start=0, end=120, fill=CZECH_RED)
    return _finish_quad(img)


def draw_ijn_hinomaru(with_white_border: bool = False) -> Image.Image:
    """Imperial Japanese Navy Air Service Hinomaru (1941 plain crimson disc / 1943 white-bordered)."""
    img, draw, s = _new_quad()
    c = s * 0.5
    if with_white_border:
        r_outer = s * 0.455
        r_red = s * 0.388
        draw.ellipse([c - r_outer, c - r_outer, c + r_outer, c + r_outer], fill=WHITE)
        draw.ellipse([c - r_red, c - r_red, c + r_red, c + r_red], fill=IJN_RED)
    else:
        r_red = s * 0.445
        draw.ellipse([c - r_red, c - r_red, c + r_red, c + r_red], fill=IJN_RED)
    return _finish_quad(img)


def draw_ija_hinomaru(with_white_border: bool = False) -> Image.Image:
    """Imperial Japanese Army Air Service Hinomaru (vermilion-crimson disc, subtle contrast rim on dark camo)."""
    img, draw, s = _new_quad()
    c = s * 0.5
    if with_white_border:
        r_outer = s * 0.455
        r_red = s * 0.405
        draw.ellipse([c - r_outer, c - r_outer, c + r_outer, c + r_outer], fill=WHITE)
        draw.ellipse([c - r_red, c - r_red, c + r_red, c + r_red], fill=IJA_RED)
    else:
        r_red = s * 0.445
        draw.ellipse([c - r_red, c - r_red, c + r_red, c + r_red], fill=IJA_RED)
    return _finish_quad(img)


def compose_atlas(q0: Image.Image | None, q1: Image.Image | None, q2: Image.Image | None, q3: Image.Image | None) -> Image.Image:
    atlas = Image.new("RGBA", (QUAD * 2, QUAD * 2), (0, 0, 0, 0))
    if q0 is not None:
        atlas.paste(q0, (0, 0))
    if q1 is not None:
        atlas.paste(q1, (QUAD, 0))
    if q2 is not None:
        atlas.paste(q2, (0, QUAD))
    if q3 is not None:
        atlas.paste(q3, (QUAD, QUAD))
    return atlas


def main() -> None:
    MARKINGS_DIR.mkdir(parents=True, exist_ok=True)

    raf_b = draw_raf_roundel("B")
    raf_c1 = draw_raf_roundel("C1")
    raf_c = draw_raf_roundel("C")
    raf_a1 = draw_raf_roundel("A1")
    ww1_rfc = draw_raf_roundel("WW1_A")
    ww1_rfc_rud = draw_ww1_rfc_rudder()
    raf_fin44 = draw_raf_fin_flash(thin_white=True)
    raf_fin40 = draw_raf_fin_flash(thin_white=False)
    us_44 = draw_usaaf_star_bar(with_bars=True)
    us_42 = draw_usaaf_star_bar(with_bars=False)
    vvs_43 = draw_vvs_star(late_border=True)
    vvs_41 = draw_vvs_star(late_border=False)
    snp_roundel = draw_slovak_snp_roundel()
    snp_rudder = draw_slovak_snp_rudder()
    svz41 = draw_slovak_svz_1941_cross()
    svz39 = draw_slovak_svz_1939_roundel()
    pol = draw_polish_checkerboard()
    fr_roundel = draw_french_roundel()
    fr_rudder = draw_french_rudder()
    it_roundel = draw_italian_roundel()
    it_rudder = draw_italian_rudder()
    fin_roundel = draw_finnish_1945_roundel()
    lw_outline = draw_balkenkreuz(outline_only=True)
    lw_solid = draw_balkenkreuz(outline_only=False, outer_black_trim=False)
    lw_early = draw_balkenkreuz(outline_only=False, outer_black_trim=True)
    ww1_iron = draw_ww1_iron_cross()
    hun_cross = draw_hungarian_mkhl_cross()
    hun_rudder = draw_hungarian_rudder()
    rom_cross = draw_romanian_arr_cross()
    rom_rudder = draw_romanian_rudder()
    swiss_sq = draw_swiss_cross(square_bg=True)
    swiss_rud = draw_swiss_cross(square_bg=False)
    cz_roundel = draw_czechoslovak_roundel()
    ijn_41 = draw_ijn_hinomaru(with_white_border=False)
    ijn_43 = draw_ijn_hinomaru(with_white_border=True)
    ija_bordered = draw_ija_hinomaru(with_white_border=True)
    ija_plain = draw_ija_hinomaru(with_white_border=False)
    ra_wing_upper = draw_ra_wing_disc(upper=True)
    ra_wing_lower = draw_ra_wing_disc(upper=False)
    ra_rudder = draw_ra_savoy_cross_rudder()
    anr_wing = draw_anr_wing_bracket()
    anr_fuse = draw_anr_fuselage_flag()

    atlases: dict[str, Image.Image] = {
        "raf-1944": compose_atlas(raf_b, raf_c, raf_c1, raf_fin44),
        "raf-1940": compose_atlas(raf_b, raf_c, raf_a1, raf_fin40),
        "usaaf-1944": compose_atlas(us_44, us_44, us_44, None),
        "usaaf-1942": compose_atlas(us_42, us_42, us_42, None),
        "vvs-1943": compose_atlas(vvs_43, vvs_43, vvs_43, vvs_43),
        "vvs-1941": compose_atlas(vvs_41, vvs_41, vvs_41, vvs_41),
        "slovak-snp-1944": compose_atlas(snp_roundel, snp_roundel, snp_roundel, snp_rudder),
        "slovak-svz-1941": compose_atlas(svz41, svz41, svz41, None),
        "slovak-svz-1939": compose_atlas(svz39, svz39, svz39, None),
        "czechoslovak-1945": compose_atlas(cz_roundel, cz_roundel, cz_roundel, None),
        "polish-1944": compose_atlas(pol, pol, pol, pol),
        "free-french-1944": compose_atlas(fr_roundel, fr_roundel, fr_roundel, fr_rudder),
        "luftwaffe-1944": compose_atlas(lw_outline, lw_solid, lw_solid, None),
        "luftwaffe-1941": compose_atlas(lw_early, lw_early, lw_early, None),
        "ijn-1941": compose_atlas(ijn_41, ijn_41, ijn_41, None),
        "ijn-1943": compose_atlas(ijn_43, ijn_41, ijn_43, None),
        "ija-1942": compose_atlas(ija_bordered, ija_plain, ija_bordered, None),
        "ww1-german-1917": compose_atlas(ww1_iron, ww1_iron, ww1_iron, None),
        "ww1-rfc-1917": compose_atlas(ww1_rfc, ww1_rfc, ww1_rfc, ww1_rfc_rud),
        "ww1-french-1916": compose_atlas(fr_roundel, fr_roundel, fr_roundel, fr_rudder),
        "hungarian-mkhl": compose_atlas(hun_cross, hun_cross, hun_cross, hun_rudder),
        "romanian-arr": compose_atlas(rom_cross, rom_cross, rom_cross, rom_rudder),
        "ra-1940": compose_atlas(ra_wing_upper, ra_wing_lower, None, ra_rudder),
        "anr-1944": compose_atlas(anr_wing, anr_wing, anr_fuse, None),
        "icbaf-1944": compose_atlas(it_roundel, it_roundel, it_roundel, it_rudder),
        "italian-anr": compose_atlas(it_roundel, it_roundel, it_roundel, it_rudder),
        "finnish-1945": compose_atlas(fin_roundel, fin_roundel, fin_roundel, None),
        "swiss-1944": compose_atlas(swiss_sq, swiss_sq, swiss_sq, swiss_rud),
    }

    for mid, img in atlases.items():
        out = MARKINGS_DIR / f"{mid}.png"
        img.save(out, optimize=True)
        print(f"  wrote {out.relative_to(ROOT)} ({out.stat().st_size / 1024:.1f} KiB)")

    markings_manifest = {
        "schemaVersion": 1,
        "markings": [
            {"id": "raf-1944", "displayName": "Royal Air Force (1942-1945 Type C1)", "nation": "United Kingdom", "era": "1942-1945", "atlas": "raf-1944.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "raf-1940", "displayName": "Royal Air Force (1940 Battle of Britain)", "nation": "United Kingdom", "era": "1940-1941", "atlas": "raf-1940.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "usaaf-1944", "displayName": "USAAF (1943-1945 Stars & Bars)", "nation": "United States", "era": "1943-1945", "atlas": "usaaf-1944.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "usaaf-1942", "displayName": "USAAF (1942-1943 Star)", "nation": "United States", "era": "1942-1943", "atlas": "usaaf-1942.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "vvs-1943", "displayName": "Soviet Air Forces (VVS 1943-1945)", "nation": "USSR", "era": "1943-1945", "atlas": "vvs-1943.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "vvs-1941", "displayName": "Soviet Air Forces (VVS 1941-1943)", "nation": "USSR", "era": "1941-1943", "atlas": "vvs-1941.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "slovak-snp-1944", "displayName": "Slovak National Uprising (1944 SNP)", "nation": "Slovakia (SNP)", "era": "1944", "atlas": "slovak-snp-1944.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True, "overpaintHex": "#464E46", "overpaintStrength": 0.36},
            {"id": "slovak-svz-1941", "displayName": "Slovak Air Force (SVZ 1941-1944)", "nation": "Slovakia (SVZ)", "era": "1941-1944", "atlas": "slovak-svz-1941.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "slovak-svz-1939", "displayName": "Slovak Air Force (SVZ 1939-1940)", "nation": "Slovakia (SVZ)", "era": "1939-1940", "atlas": "slovak-svz-1939.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "czechoslovak-1945", "displayName": "Czechoslovak Air Force (1945)", "nation": "Czechoslovakia", "era": "1945", "atlas": "czechoslovak-1945.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "polish-1944", "displayName": "Polish Air Force (Szachownica)", "nation": "Poland", "era": "1940-1945", "atlas": "polish-1944.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "free-french-1944", "displayName": "Free French Air Force (FAFL)", "nation": "France", "era": "1942-1945", "atlas": "free-french-1944.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "luftwaffe-1944", "displayName": "Luftwaffe (1944 Late-War)", "nation": "Germany", "era": "1944-1945", "atlas": "luftwaffe-1944.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "luftwaffe-1941", "displayName": "Luftwaffe (1941-1943 Mid-War)", "nation": "Germany", "era": "1941-1943", "atlas": "luftwaffe-1941.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "ijn-1941", "displayName": "Imperial Japanese Navy (1941-1942 Hinomaru)", "nation": "Japan", "era": "1941-1942", "atlas": "ijn-1941.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "ijn-1943", "displayName": "Imperial Japanese Navy (1943-1945 White-Bordered)", "nation": "Japan", "era": "1943-1945", "atlas": "ijn-1943.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "ija-1942", "displayName": "Imperial Japanese Army Air Service (IJAAF 1941-1945)", "nation": "Japan", "era": "1941-1945", "atlas": "ija-1942.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "ww1-german-1917", "displayName": "Luftstreitkräfte (WW1 1917 Eisernes Kreuz)", "nation": "German Empire (WW1)", "era": "1914-1918", "atlas": "ww1-german-1917.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "ww1-rfc-1917", "displayName": "RFC / RNAS (WW1 1916-1918 Type A Roundel)", "nation": "United Kingdom (WW1)", "era": "1914-1918", "atlas": "ww1-rfc-1917.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "ww1-french-1916", "displayName": "Aéronautique Militaire (WW1 1916-1918 Cocarde)", "nation": "France (WW1)", "era": "1914-1918", "atlas": "ww1-french-1916.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "hungarian-mkhl", "displayName": "Royal Hungarian Air Force (MKHL)", "nation": "Hungary", "era": "1942-1945", "atlas": "hungarian-mkhl.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "romanian-arr", "displayName": "Royal Romanian Air Force (ARR)", "nation": "Romania", "era": "1941-1944", "atlas": "romanian-arr.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "ra-1940", "displayName": "Regia Aeronautica (1940-1943)", "nation": "Italy", "era": "1940-1943", "atlas": "ra-1940.png", "wingUpper": True, "wingLower": True, "fuselage": False, "finRudder": True},
            {"id": "anr-1944", "displayName": "Aeronautica Nazionale Repubblicana (1943-1945)", "nation": "Italy", "era": "1943-1945", "atlas": "anr-1944.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "icbaf-1944", "displayName": "Italian Co-Belligerent Air Force (1943-1945)", "nation": "Italy", "era": "1943-1945", "atlas": "icbaf-1944.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "italian-anr", "displayName": "Italian Co-Belligerent Air Force (1944)", "nation": "Italy", "era": "1943-1945", "atlas": "italian-anr.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "finnish-1945", "displayName": "Finnish Air Force (1945 Roundel)", "nation": "Finland", "era": "1945", "atlas": "finnish-1945.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": False},
            {"id": "swiss-1944", "displayName": "Swiss Air Force (1944 Neutrality)", "nation": "Switzerland", "era": "1944", "atlas": "swiss-1944.png", "wingUpper": True, "wingLower": True, "fuselage": True, "finRudder": True},
            {"id": "none", "displayName": "None / Unmarked", "nation": "None", "era": "", "atlas": "", "wingUpper": False, "wingLower": False, "fuselage": False, "finRudder": False},
        ],
    }

    immatriculations_manifest = {
        "schemaVersion": 2,
        "immatriculations": [
            # --- Slovak SNP & SVZ ---
            {"id": "snp-white-2-bozik", "displayName": "SNP White 2 — R. Božík (W.Nr. 161742)", "era": "1944 SNP", "leadingText": "2", "trailingText": "", "finSerial": "161742", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "tricolour-slovak", "spinnerHex": "#184894", "compatibleMarkings": ["slovak-snp-1944"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["bf109-g6", "bf109-f2", "bf109-k4", "la5fn"]},
            {"id": "snp-white-1-tri-duby", "displayName": "SNP White 1 — Kombinovaná letka (Tri Duby)", "era": "1944 SNP", "leadingText": "1", "trailingText": "", "finSerial": "161725", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "tricolour-slovak", "fuselageBandHex": "#D6D4CA", "noseAccentStyle": "none", "spinnerStyle": "tricolour-slovak", "spinnerHex": "#184894", "compatibleMarkings": ["slovak-snp-1944"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["bf109-g6", "bf109-f2", "bf109-k4", "la5fn"]},
            {"id": "snp-b530", "displayName": "SNP B-530 — Insurgent Tactical Code", "era": "1944 SNP", "leadingText": "B", "trailingText": "530", "finSerial": "", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 3, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["slovak-snp-1944"], "compatibleRoles": ["fighter", "bomber"]},
            {"id": "svz-white-7", "displayName": "SVZ White 7 — Letka 13 (W.Nr. 161742)", "era": "1944 SVZ", "leadingText": "7", "trailingText": "", "finSerial": "161742", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "solid", "fuselageBandHex": "#CCA024", "noseAccentStyle": "lower-cowl", "noseAccentHex": "#CCA024", "spinnerStyle": "white-spiral", "spinnerHex": "#181E1A", "compatibleMarkings": ["slovak-svz-1941", "slovak-svz-1939"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["bf109-g6", "bf109-f2", "bf109-k4"]},
            {"id": "svz-white-13", "displayName": "SVZ White 13 — Letka 13", "era": "1943-44 SVZ", "leadingText": "13", "trailingText": "", "finSerial": "161718", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "solid", "fuselageBandHex": "#CCA024", "noseAccentStyle": "lower-cowl", "noseAccentHex": "#CCA024", "spinnerStyle": "solid", "spinnerHex": "#181E1A", "compatibleMarkings": ["slovak-svz-1941", "slovak-svz-1939"], "compatibleRoles": ["fighter", "bomber"]},
            # --- RAF / Commonwealth / Allied Exile Squadrons ---
            {"id": "raf-du-n-cz312", "displayName": "RAF DU-N — No. 312 (Czechoslovak) Sqn", "era": "1944 RAF", "leadingText": "DU", "trailingText": "N", "finSerial": "MJ291", "textColorHex": "#C8D0BE", "outlineColorHex": "#18191A", "outlineWidthPx": 1, "fuselageBandStyle": "solid", "fuselageBandHex": "#B8C4AA", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B8C4AA", "compatibleMarkings": ["raf-1944", "raf-1940", "czechoslovak-1945"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["spitfire-mk2a", "spitfire-mk9", "hurricane-mk2b"]},
            {"id": "raf-rf-d-pl303", "displayName": "RAF RF-D — No. 303 (Polish) Sqn", "era": "1940-44 RAF", "leadingText": "RF", "trailingText": "D", "finSerial": "BM144", "textColorHex": "#C8D0BE", "outlineColorHex": "#18191A", "outlineWidthPx": 1, "fuselageBandStyle": "solid", "fuselageBandHex": "#B8C4AA", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B8C4AA", "compatibleMarkings": ["raf-1944", "raf-1940", "polish-1944"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["spitfire-mk2a", "spitfire-mk9", "spitfire-mk14", "hurricane-mk2b", "p51d-25"]},
            {"id": "raf-je-j", "displayName": "RAF JE-J — No. 144 Wing (MK392)", "era": "1944 RAF", "leadingText": "JE", "trailingText": "J", "finSerial": "MK392", "textColorHex": "#C8D0BE", "outlineColorHex": "#18191A", "outlineWidthPx": 1, "fuselageBandStyle": "solid", "fuselageBandHex": "#B8C4AA", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B8C4AA", "compatibleMarkings": ["raf-1944", "raf-1940"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["spitfire-mk9", "spitfire-mk14", "typhoon-1b", "tempest-v", "p51d-25", "p47d-25"]},
            {"id": "raf-zd-b", "displayName": "RAF ZD-B — No. 222 Sqn", "era": "1940-44 RAF", "leadingText": "ZD", "trailingText": "B", "finSerial": "P7350", "textColorHex": "#C8D0BE", "outlineColorHex": "#18191A", "outlineWidthPx": 1, "fuselageBandStyle": "solid", "fuselageBandHex": "#B8C4AA", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B8C4AA", "compatibleMarkings": ["raf-1944", "raf-1940", "free-french-1944"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["spitfire-mk2a", "spitfire-mk9", "spitfire-mk14", "hurricane-mk2b", "typhoon-1b", "tempest-v", "p51d-25", "p47d-25"]},
            {"id": "raf-eg-f", "displayName": "RAF EG-F — No. 487 Sqn (Mosquito)", "era": "1944 RAF", "leadingText": "EG", "trailingText": "F", "finSerial": "HX922", "textColorHex": "#C8D0BE", "outlineColorHex": "#18191A", "outlineWidthPx": 1, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["raf-1944", "czechoslovak-1945", "polish-1944", "free-french-1944"], "compatibleRoles": ["heavy-fighter"], "compatibleAircraft": ["mosquito-fb6"]},
            {"id": "raf-po-s-bomber", "displayName": "RAF PO-S — No. 467 Sqn (R5868 Bomber)", "era": "1944 RAF", "leadingText": "PO", "trailingText": "S", "finSerial": "R5868", "textColorHex": "#9A3430", "outlineColorHex": "#141414", "outlineWidthPx": 1, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["raf-1944", "raf-1940", "polish-1944", "czechoslovak-1945", "free-french-1944"], "compatibleRoles": ["bomber"], "compatibleAircraft": ["lancaster-b1", "halifax-b3", "wellington-bx", "b17g", "b24j", "b25j", "b26b", "a20g", "c47"]},
            # --- USAAF ---
            {"id": "usaaf-g4-c", "displayName": "USAAF G4-C — 357th FG (44-14419)", "era": "1944 USAAF", "leadingText": "G4", "trailingText": "C", "finSerial": "414419", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 1, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B83228", "compatibleMarkings": ["usaaf-1944", "usaaf-1942"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["p51d-25", "spitfire-mk9"]},
            {"id": "usaaf-vf-t", "displayName": "USAAF VF-T — 4th FG (Debden)", "era": "1944 USAAF", "leadingText": "VF", "trailingText": "T", "finSerial": "413321", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B83228", "compatibleMarkings": ["usaaf-1944", "usaaf-1942"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["p51d-25", "p47d-25", "p47b", "p39q", "spitfire-mk9"]},
            {"id": "usaaf-hv-a", "displayName": "USAAF HV-A — 56th FG (Thunderbolt)", "era": "1944 USAAF", "leadingText": "HV", "trailingText": "A", "finSerial": "226641", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["usaaf-1944", "usaaf-1942"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["p47d-25", "p47b"]},
            {"id": "usaaf-ki-s", "displayName": "USAAF KI-S — 20th FG (Lightning)", "era": "1944 USAAF", "leadingText": "KI", "trailingText": "S", "finSerial": "267855", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["usaaf-1944", "usaaf-1942", "free-french-1944"], "compatibleRoles": ["heavy-fighter"], "compatibleAircraft": ["p38j"]},
            {"id": "usaaf-lg-w-bomber", "displayName": "USAAF LG-W — 91st BG (42-31909 Bomber)", "era": "1944 USAAF", "leadingText": "LG", "trailingText": "W", "finSerial": "231909", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["usaaf-1944", "usaaf-1942"], "compatibleRoles": ["bomber"], "compatibleAircraft": ["b17g", "b24j", "b25j", "b26b", "a20g", "c47"]},
            # --- Soviet VVS ---
            {"id": "vvs-white-14", "displayName": "VVS White 14 — Guards Fighter Regt.", "era": "1944 VVS", "leadingText": "14", "trailingText": "", "finSerial": "", "textColorHex": "#D8D6CC", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B63228", "compatibleMarkings": ["vvs-1943", "vvs-1941", "czechoslovak-1945", "polish-1944"], "compatibleRoles": ["fighter"]},
            {"id": "vvs-white-27", "displayName": "VVS White 27 — Ground-Attack / Bomber", "era": "1943-45 VVS", "leadingText": "27", "trailingText": "", "finSerial": "", "textColorHex": "#D8D6CC", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#D8D6CC", "compatibleMarkings": ["vvs-1943", "vvs-1941", "czechoslovak-1945", "polish-1944"], "compatibleRoles": ["bomber"], "compatibleAircraft": ["il2m3", "pe2", "tu2", "il4", "po2", "b25j", "a20g", "c47"]},
            {"id": "vvs-red-01", "displayName": "VVS Red 01 — Red-Nosed Interceptor", "era": "1944 VVS", "leadingText": "01", "trailingText": "", "finSerial": "", "textColorHex": "#B83228", "outlineColorHex": "#D8D6CC", "outlineWidthPx": 3, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B83228", "compatibleMarkings": ["vvs-1943", "vvs-1941", "czechoslovak-1945", "polish-1944"], "compatibleRoles": ["fighter"]},
            {"id": "vvs-normandie-6", "displayName": "Normandie-Niémen White 6 (Free French / VVS)", "era": "1944 VVS/FAFL", "leadingText": "6", "trailingText": "", "finSerial": "", "textColorHex": "#D8D6CC", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "tricolour-slovak", "spinnerHex": "#1A3E8A", "compatibleMarkings": ["vvs-1943", "vvs-1941", "free-french-1944"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["yak1", "yak3", "yak9"]},
            # --- Luftwaffe ---
            {"id": "lw-yellow-7-ii", "displayName": "Yellow 7 + II. Gruppe (W.Nr. 412358)", "era": "1944", "leadingText": "7", "trailingText": "-", "finSerial": "412358", "textColorHex": "#CCA024", "outlineColorHex": "#18191A", "outlineWidthPx": 3, "fuselageBandStyle": "none", "noseAccentStyle": "lower-cowl", "noseAccentHex": "#CCA024", "spinnerStyle": "white-spiral", "spinnerHex": "#181E1A", "compatibleMarkings": ["luftwaffe-1944", "luftwaffe-1941"], "compatibleRoles": ["fighter"]},
            {"id": "lw-black-1-i", "displayName": "Black 1 — I. Gruppe (W.Nr. 8102)", "era": "1941-44", "leadingText": "1", "trailingText": "", "finSerial": "8102", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 3, "fuselageBandStyle": "none", "noseAccentStyle": "lower-cowl", "noseAccentHex": "#CCA024", "spinnerStyle": "white-spiral", "spinnerHex": "#181E1A", "compatibleMarkings": ["luftwaffe-1944", "luftwaffe-1941"], "compatibleRoles": ["fighter"]},
            {"id": "lw-green-1-iii", "displayName": "Green 1 + III./JG 27 Wave (W.Nr. 330204)", "era": "1944-45", "leadingText": "1", "trailingText": "~", "finSerial": "330204", "textColorHex": "#34843A", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 3, "fuselageBandStyle": "solid", "fuselageBandHex": "#34843A", "noseAccentStyle": "none", "spinnerStyle": "white-spiral", "spinnerHex": "#181E1A", "compatibleMarkings": ["luftwaffe-1944", "luftwaffe-1941"], "compatibleRoles": ["fighter"]},
            {"id": "lw-white-1", "displayName": "White 1 — Eastern Front (W.Nr. 15919)", "era": "1943-44", "leadingText": "1", "trailingText": "", "finSerial": "15919", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "solid", "fuselageBandHex": "#CCA024", "noseAccentStyle": "none", "spinnerStyle": "white-spiral", "spinnerHex": "#181E1A", "compatibleMarkings": ["luftwaffe-1944", "luftwaffe-1941"], "compatibleRoles": ["fighter"]},
            {"id": "lw-black-8-iii", "displayName": "Black 8 + III. Gruppe Cross", "era": "1943-44", "leadingText": "8", "trailingText": "+", "finSerial": "163412", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 3, "fuselageBandStyle": "none", "noseAccentStyle": "lower-cowl", "noseAccentHex": "#CCA024", "spinnerStyle": "segmented", "spinnerHex": "#181E1A", "compatibleMarkings": ["luftwaffe-1944", "luftwaffe-1941"], "compatibleRoles": ["fighter"]},
            {"id": "lw-red-4-rv", "displayName": "Red 4 — Reich Defense Band", "era": "1944", "leadingText": "4", "trailingText": "-", "finSerial": "441082", "textColorHex": "#B63228", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 3, "fuselageBandStyle": "solid", "fuselageBandHex": "#B63228", "noseAccentStyle": "none", "spinnerStyle": "white-spiral", "spinnerHex": "#181E1A", "compatibleMarkings": ["luftwaffe-1944"], "compatibleRoles": ["fighter"]},
            {"id": "lw-chevron-stab", "displayName": "Black Chevron <+ — Geschwaderstab", "era": "1943-44", "leadingText": "<", "trailingText": "-", "finSerial": "140219", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 3, "fuselageBandStyle": "solid", "fuselageBandHex": "#D4D2C8", "noseAccentStyle": "none", "spinnerStyle": "white-spiral", "spinnerHex": "#181E1A", "compatibleMarkings": ["luftwaffe-1944", "luftwaffe-1941"], "compatibleRoles": ["fighter", "heavy-fighter"]},
            {"id": "lw-bomber-a1-af", "displayName": "Luftwaffe A1+AF — KG 53 Bomber Code", "era": "1942-44", "leadingText": "A1", "trailingText": "AF", "finSerial": "161420", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 2, "fuselageBandStyle": "solid", "fuselageBandHex": "#CCA024", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["luftwaffe-1944", "luftwaffe-1941"], "compatibleRoles": ["bomber", "heavy-fighter"]},
            {"id": "lw-bomber-f8-ap", "displayName": "Luftwaffe F8+AP — 6./KG 40 Maritime (He 177)", "era": "1944", "leadingText": "F8", "trailingText": "AP", "finSerial": "535550", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#282E26", "compatibleMarkings": ["luftwaffe-1944", "luftwaffe-1941"], "compatibleRoles": ["bomber"], "compatibleAircraft": ["he177", "he111-h16", "ju88-a4"]},
            {"id": "lw-bomber-6n-dn", "displayName": "Luftwaffe 6N+DN — II./KG 100 (He 177)", "era": "1944", "leadingText": "6N", "trailingText": "DN", "finSerial": "332215", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#282E26", "compatibleMarkings": ["luftwaffe-1944", "luftwaffe-1941"], "compatibleRoles": ["bomber"], "compatibleAircraft": ["he177", "he111-h16"]},
            # --- Imperial Japanese Navy Air Service ---
            {"id": "ijn-ai-101", "displayName": "IJN AI-101 — IJN Carrier Akagi (1st Air Fleet)", "era": "1941-42 IJN", "leadingText": "", "trailingText": "", "finSerial": "AI-101", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 0, "fuselageBandStyle": "solid", "fuselageBandHex": "#A61A1C", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B8BEC4", "compatibleMarkings": ["ijn-1941", "ijn-1943"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["a6m2", "a6m5"]},
            {"id": "ijn-bii-124", "displayName": "IJN BII-124 — IJN Carrier Hiryu (2nd CarDiv)", "era": "1941-42 IJN", "leadingText": "", "trailingText": "", "finSerial": "BII-124", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 0, "fuselageBandStyle": "solid", "fuselageBandHex": "#264688", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B8BEC4", "compatibleMarkings": ["ijn-1941", "ijn-1943"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["a6m2", "a6m5"]},
            {"id": "ijn-v-103", "displayName": "IJN V-103 — Tainan Kokutai (Lae / Rabaul)", "era": "1942-43 IJN", "leadingText": "", "trailingText": "", "finSerial": "V-103", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 1, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B8BEC4", "compatibleMarkings": ["ijn-1941", "ijn-1943"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["a6m2", "a6m5"]},
            {"id": "ijn-ai-208", "displayName": "IJN AI-208 — Carrier Akagi Dive-Bomber", "era": "1941-42 IJN", "leadingText": "", "trailingText": "", "finSerial": "AI-208", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 1, "fuselageBandStyle": "solid", "fuselageBandHex": "#A61A1C", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#242628", "compatibleMarkings": ["ijn-1941", "ijn-1943"], "compatibleRoles": ["fighter", "bomber"]},
            {"id": "ijn-aii-205", "displayName": "IJN AII-205 — Carrier Kaga Dive-Bomber (1st CarDiv)", "era": "1941-42 IJN", "leadingText": "", "trailingText": "", "finSerial": "AII-205", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 0, "fuselageBandStyle": "solid", "fuselageBandHex": "#264688", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B8BEC4", "compatibleMarkings": ["ijn-1941", "ijn-1943"], "compatibleRoles": ["bomber"], "compatibleAircraft": ["d3a1"]},
            {"id": "ijn-ei-201", "displayName": "IJN EI-201 — Carrier Shokaku Dive-Bomber (5th CarDiv)", "era": "1941-42 IJN", "leadingText": "", "trailingText": "", "finSerial": "EI-201", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 0, "fuselageBandStyle": "solid", "fuselageBandHex": "#D6D4CA", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#B8BEC4", "compatibleMarkings": ["ijn-1941", "ijn-1943"], "compatibleRoles": ["bomber"], "compatibleAircraft": ["d3a1"]},
            {"id": "ijn-k-310", "displayName": "IJN K-310 — Kanoya / Takao Kokutai", "era": "1941-43 IJN", "leadingText": "", "trailingText": "", "finSerial": "K-310", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 1, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#242628", "compatibleMarkings": ["ijn-1941", "ijn-1943"], "compatibleRoles": ["fighter", "bomber"]},
            # --- Imperial Japanese Army Air Service ---
            {"id": "ija-64-sentai-1", "displayName": "IJA 64th Sentai — White 1 (Burma / China)", "era": "1942-44 IJAAF", "leadingText": "", "trailingText": "", "finSerial": "64-1", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "solid", "fuselageBandHex": "#D6D4CA", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#3A3E38", "compatibleMarkings": ["ija-1942"], "compatibleRoles": ["fighter"]},
            {"id": "ija-50-sentai-24", "displayName": "IJA 50th Sentai — Yellow 24 (Burma)", "era": "1943-44 IJAAF", "leadingText": "", "trailingText": "", "finSerial": "50-24", "textColorHex": "#D6AC28", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "solid", "fuselageBandHex": "#D6AC28", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#4A3C2C", "compatibleMarkings": ["ija-1942"], "compatibleRoles": ["fighter"]},
            # --- Other European WW2 & Italian Air Forces ---
            {"id": "hungarian-v8", "displayName": "MKHL V.8+24 — 101. Puma Group", "era": "1944", "leadingText": "V.8", "trailingText": "24", "finSerial": "", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "solid", "fuselageBandHex": "#CCA024", "noseAccentStyle": "full-nose", "noseAccentHex": "#CCA024", "spinnerStyle": "solid", "spinnerHex": "#181E1A", "compatibleMarkings": ["hungarian-mkhl"], "compatibleRoles": ["fighter", "heavy-fighter", "bomber"]},
            {"id": "romanian-yellow-4", "displayName": "ARR Yellow 4 — Grupul 7 Vânătoare", "era": "1943-44", "leadingText": "4", "trailingText": "", "finSerial": "", "textColorHex": "#D8AA22", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "solid", "fuselageBandHex": "#D8AA22", "noseAccentStyle": "lower-cowl", "noseAccentHex": "#D8AA22", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["romanian-arr"], "compatibleRoles": ["fighter", "heavy-fighter", "bomber"]},
            {"id": "finnish-mt452", "displayName": "Ilmavoimat MT-452 — HLeLv 34", "era": "1945", "leadingText": "MT", "trailingText": "452", "finSerial": "452", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#181E1A", "compatibleMarkings": ["finnish-1945"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["bf109-g6"]},
            {"id": "ra-90-4", "displayName": "RA 90-4 — 90a Squadriglia (4° Stormo)", "era": "1941-43 RA", "leadingText": "90", "trailingText": "4", "finSerial": "", "textColorHex": "#1B1C1E", "outlineColorHex": "#D6D4CA", "outlineWidthPx": 2, "fuselageBandStyle": "solid", "fuselageBandHex": "#D6D4CA", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#D6D4CA", "compatibleMarkings": ["ra-1940"], "compatibleRoles": ["fighter"]},
            {"id": "ra-278-1", "displayName": "RA 278-1 — 278a Squadriglia Aerosiluranti", "era": "1941-43 RA", "leadingText": "278", "trailingText": "1", "finSerial": "", "textColorHex": "#1B1C1E", "outlineColorHex": "#D6D4CA", "outlineWidthPx": 2, "fuselageBandStyle": "solid", "fuselageBandHex": "#D6D4CA", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#D6D4CA", "compatibleMarkings": ["ra-1940"], "compatibleRoles": ["bomber"]},
            {"id": "anr-1-12", "displayName": "ANR 1-12 — 1° Gruppo Caccia", "era": "1944-45 ANR", "leadingText": "1", "trailingText": "12", "finSerial": "", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "white-spiral", "spinnerHex": "#181E1A", "compatibleMarkings": ["anr-1944"], "compatibleRoles": ["fighter", "bomber"]},
            {"id": "icbaf-51-4", "displayName": "ICBAF 51-4 — 51° Stormo Co-Belligerent", "era": "1943-45 ICBAF", "leadingText": "51", "trailingText": "4", "finSerial": "", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["icbaf-1944"], "compatibleRoles": ["fighter"]},
            {"id": "italian-51-4", "displayName": "ICAF 51-4 — 51° Stormo Co-Belligerent", "era": "1944", "leadingText": "51", "trailingText": "4", "finSerial": "", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["italian-anr"], "compatibleRoles": ["fighter"], "compatibleAircraft": ["spitfire-mk9", "p39q"]},
            {"id": "swiss-j704", "displayName": "Swiss J-704 — Neutrality Stripes", "era": "1944", "leadingText": "J", "trailingText": "704", "finSerial": "", "textColorHex": "#1B1C1E", "outlineColorHex": "#D4D2C8", "outlineWidthPx": 2, "fuselageBandStyle": "tricolour-swiss", "fuselageBandHex": "#BC1E22", "noseAccentStyle": "none", "spinnerStyle": "solid", "spinnerHex": "#BC1E22", "compatibleMarkings": ["swiss-1944"], "compatibleRoles": ["fighter", "bomber"]},
            # --- WW1 (1916-1918) ---
            {"id": "ww1-jasta11-425", "displayName": "Jasta 11 — 425/17 (Richthofen)", "era": "1918 WW1", "leadingText": "425", "trailingText": "17", "finSerial": "425", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["ww1-german-1917"], "compatibleRoles": ["ww1-fighter"]},
            {"id": "ww1-jasta5-4", "displayName": "Jasta 5 — White 4 (Western Front)", "era": "1917-18 WW1", "leadingText": "4", "trailingText": "", "finSerial": "", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["ww1-german-1917"], "compatibleRoles": ["ww1-fighter"]},
            {"id": "ww1-rfc-b6213", "displayName": "RFC / RNAS — A Flight (B6213)", "era": "1917-18 WW1", "leadingText": "A", "trailingText": "4", "finSerial": "B6213", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["ww1-rfc-1917"], "compatibleRoles": ["ww1-fighter"]},
            {"id": "ww1-spa3-2", "displayName": "SPA 3 Les Cigognes — White 2 (N1530)", "era": "1916-17 WW1", "leadingText": "2", "trailingText": "", "finSerial": "N1530", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 2, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "compatibleMarkings": ["ww1-french-1916"], "compatibleRoles": ["ww1-fighter"]},
            # --- Clean & Custom ---
            {"id": "none", "displayName": "None / Clean", "era": "", "leadingText": "", "trailingText": "", "finSerial": "", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 0, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A"},
            {"id": "custom", "displayName": "Custom Code...", "era": "", "leadingText": "", "trailingText": "", "finSerial": "", "textColorHex": "#D6D4CA", "outlineColorHex": "#18191A", "outlineWidthPx": 3, "fuselageBandStyle": "none", "noseAccentStyle": "none", "spinnerStyle": "default", "spinnerHex": "#181E1A", "isCustom": True},
        ],
    }

    (LIVERIES_DIR / "markings.json").write_text(
        json.dumps(markings_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (LIVERIES_DIR / "immatriculations.json").write_text(
        json.dumps(immatriculations_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (LIVERIES_DIR / "LICENSE").write_text(
        "Fleet aircraft livery markings and manifests (ADR-0073 / Spec 0178 / Spec 0179)\n"
        "================================================================================\n\n"
        "The national markings atlases generated by tools/textures/build_livery_markings.py\n"
        "and the livery manifests (markings.json, immatriculations.json) are original in-house work.\n"
        "Copyright (c) 2026 Pavel Opička (GitHub: popicka70). All rights reserved.\n"
        "Licence: LICENSE-ASSETS.md in the repository root (ADR-0015).\n\n"
        "No third-party skin, texture, or copyrighted artwork is included.\n",
        encoding="utf-8",
    )
    print(f"Done: wrote {len(atlases)} atlases + catalogs to {LIVERIES_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
