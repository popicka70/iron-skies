#!/usr/bin/env python3
"""Generate original fleet-shared WW2 national aircraft markings atlases and livery catalogs.

Outputs (ADR-0015 Protected, 100% original procedural vector artwork, strictly zero banned
political tail emblems):
  - game/assets/liveries/markings/<id>.png      (1024x1024 RGBA8, 2x2 quadrants)
      Q0 (0..512, 0..512)     : Upper wing insignia
      Q1 (512..1024, 0..512)  : Lower wing insignia
      Q2 (0..512, 512..1024)  : Fuselage side insignia
      Q3 (512..1024, 512..1024): Fin / rudder national flash (transparent when clean)
  - game/assets/liveries/markings.json
  - game/assets/liveries/immatriculations.json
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

SS = 2  # 2x supersampling for crisp anti-aliased edges
QUAD = 512


def _new_quad() -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    s = QUAD * SS
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), s


def _finish_quad(img: Image.Image) -> Image.Image:
    return img.resize((QUAD, QUAD), Image.Resampling.LANCZOS)


def _draw_patriarchal_double_cross(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] | None = None,
    outline_px: float = 0.0,
) -> None:
    """Draw the Slovak patriarchal double cross (dvojkríž) centered inside a circle of radius R."""
    stem_half = radius * 0.105
    stem_top = cy - radius * 0.68
    stem_bot = cy + radius * 0.68

    upper_y = cy - radius * 0.25
    upper_half_w = radius * 0.36
    upper_half_h = radius * 0.095

    lower_y = cy + radius * 0.14
    lower_half_w = radius * 0.50
    lower_half_h = radius * 0.100

    # Slight outward flare on arm tips evokes the historic Slovak heraldic double cross.
    def _bars(pad: float, col: tuple[int, int, int, int]) -> None:
        # Vertical stem
        draw.rectangle(
            [cx - stem_half - pad, stem_top - pad, cx + stem_half + pad, stem_bot + pad],
            fill=col,
        )
        # Upper crossbar
        draw.rectangle(
            [cx - upper_half_w - pad, upper_y - upper_half_h - pad,
             cx + upper_half_w + pad, upper_y + upper_half_h + pad],
            fill=col,
        )
        # Lower wider crossbar
        draw.rectangle(
            [cx - lower_half_w - pad, lower_y - lower_half_h - pad,
             cx + lower_half_w + pad, lower_y + lower_half_h + pad],
            fill=col,
        )

    if outline is not None and outline_px > 0.0:
        _bars(outline_px, outline)
    _bars(0.0, fill)


def draw_slovak_snp_roundel() -> Image.Image:
    """1944 Slovak National Uprising (Kombinovaná letka, Tri Duby) insurgent roundel.

    White-outlined cobalt-blue circular disc bearing the red Slovak patriarchal double cross
    with crisp white inner outline for unmistakable visual identification over camouflage.
    """
    img, draw, s = _new_quad()
    c = s * 0.5
    r_outer = s * 0.455
    r_blue = s * 0.395
    draw.ellipse([c - r_outer, c - r_outer, c + r_outer, c + r_outer], fill=WHITE)
    draw.ellipse([c - r_blue, c - r_blue, c + r_blue, c + r_blue], fill=SLOVAK_BLUE)
    _draw_patriarchal_double_cross(
        draw, c, c, r_blue * 0.94, fill=SLOVAK_RED, outline=WHITE, outline_px=s * 0.020
    )
    return _finish_quad(img)


def draw_slovak_snp_rudder() -> Image.Image:
    """Slovak National Uprising horizontal White / Blue / Red tricolour rudder flash."""
    img, draw, s = _new_quad()
    t1 = s // 3
    t2 = (2 * s) // 3
    draw.rectangle([0, 0, s, t1], fill=WHITE)
    draw.rectangle([0, t1, s, t2], fill=SLOVAK_BLUE)
    draw.rectangle([0, t2, s, s], fill=SLOVAK_RED)
    return _finish_quad(img)


def draw_slovak_svz_1941_cross() -> Image.Image:
    """1941-1944 Slovak Air Force (SVZ, Letka 13): blue cross, white border, crimson centre dot."""
    img, draw, s = _new_quad()
    c = s * 0.5
    arm_len = s * 0.455
    arm_half_w = s * 0.125
    border = s * 0.036

    # White outer cross
    draw.rectangle([c - arm_len, c - arm_half_w - border, c + arm_len, c + arm_half_w + border], fill=WHITE)
    draw.rectangle([c - arm_half_w - border, c - arm_len, c + arm_half_w + border, c + arm_len], fill=WHITE)

    # Blue inner cross
    inner_len = arm_len - border
    draw.rectangle([c - inner_len, c - arm_half_w, c + inner_len, c + arm_half_w], fill=SLOVAK_BLUE)
    draw.rectangle([c - arm_half_w, c - inner_len, c + arm_half_w, c + inner_len], fill=SLOVAK_BLUE)

    # Crimson centre circular dot
    r_dot = s * 0.095
    draw.ellipse([c - r_dot, c - r_dot, c + r_dot, c + r_dot], fill=SLOVAK_RED)
    return _finish_quad(img)


def draw_slovak_svz_1939_roundel() -> Image.Image:
    """1939-1940 early Slovak Air Force (SVZ): red double cross on white-bordered blue disc."""
    img, draw, s = _new_quad()
    c = s * 0.5
    r_outer = s * 0.455
    r_blue = s * 0.390
    draw.ellipse([c - r_outer, c - r_outer, c + r_outer, c + r_outer], fill=WHITE)
    draw.ellipse([c - r_blue, c - r_blue, c + r_blue, c + r_blue], fill=SLOVAK_BLUE)
    _draw_patriarchal_double_cross(draw, c, c, r_blue * 0.90, fill=SLOVAK_RED, outline=None)
    return _finish_quad(img)


def draw_balkenkreuz(outline_only: bool = False, outer_black_trim: bool = False) -> Image.Image:
    """Authentic WW2 Luftwaffe Balkenkreuz proportions (arm width 0.25, white bracket 0.095)."""
    img, draw, s = _new_quad()
    c = s * 0.5
    half = s * 0.46
    black_w = half * 0.25
    white_w = black_w + half * 0.145
    white_len = half * 0.88
    trim_w = white_w + half * 0.065

    if outline_only:
        # Late-war 1944 upper-wing white L-brackets only (open camouflage core).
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
    """1942-1945 Royal Hungarian Air Force (MKHL): white cross inscribed in a black square."""
    img, draw, s = _new_quad()
    c = s * 0.5
    outer = s * 0.445
    inner = s * 0.420
    arm = s * 0.125
    draw.rectangle([c - outer, c - outer, c + outer, c + outer], fill=WHITE)
    draw.rectangle([c - inner, c - inner, c + inner, c + inner], fill=BLACK)
    draw.rectangle([c - inner, c - arm, c + inner, c + arm], fill=WHITE)
    draw.rectangle([c - arm, c - inner, c + arm, c + inner], fill=WHITE)
    return _finish_quad(img)


def draw_hungarian_rudder() -> Image.Image:
    """Hungarian Red / White / Green horizontal rudder tricolour."""
    img, draw, s = _new_quad()
    t1 = s // 3
    t2 = (2 * s) // 3
    draw.rectangle([0, 0, s, t1], fill=HUNGARIAN_RED)
    draw.rectangle([0, t1, s, t2], fill=WHITE)
    draw.rectangle([0, t2, s, s], fill=HUNGARIAN_GREEN)
    return _finish_quad(img)


def draw_romanian_arr_cross() -> Image.Image:
    """1941-1944 Royal Romanian Air Force (ARR): King Michael's yellow cross with tricolour cockade."""
    img, draw, s = _new_quad()
    c = s * 0.5
    arm_len = s * 0.445
    arm_w = s * 0.118
    tip_flare = s * 0.165
    tip_notch = s * 0.085
    pad = s * 0.016

    def _m_cross(extra: float, col: tuple[int, int, int, int]) -> None:
        # Four flared arms (right, left, up, down)
        for dx, dy in ((1, 0), (-1, 0), (0, -1), (0, 1)):
            px, py = -dy, dx
            # Inner stem rectangle + flared tip with subtle outer M-notch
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

    # Central blue-yellow-red tricolour cockade
    for r_frac, col in ((0.145, ROMANIAN_BLUE), (0.095, ROMANIAN_YELLOW), (0.048, ROMANIAN_RED)):
        r = s * r_frac
        draw.ellipse([c - r, c - r, c + r, c + r], fill=col)
    return _finish_quad(img)


def draw_romanian_rudder() -> Image.Image:
    """Romanian Blue / Yellow / Red vertical rudder stripes."""
    img, draw, s = _new_quad()
    t1 = s // 3
    t2 = (2 * s) // 3
    draw.rectangle([0, 0, t1, s], fill=ROMANIAN_BLUE)
    draw.rectangle([t1, 0, t2, s], fill=ROMANIAN_YELLOW)
    draw.rectangle([t2, 0, s, s], fill=ROMANIAN_RED)
    return _finish_quad(img)


def draw_swiss_cross(square_bg: bool = True) -> Image.Image:
    """1944 Swiss Air Force neutrality cross: bold white cross on crimson-red square."""
    img, draw, s = _new_quad()
    c = s * 0.5
    if square_bg:
        half = s * 0.455
        draw.rectangle([c - half, c - half, c + half, c + half], fill=SWISS_RED)
        arm_len_x = s * 0.315
        arm_len_y = s * 0.315
        arm_w_x = s * 0.095
        arm_w_y = s * 0.095
    else:
        # Rudder projection box is ~1:2 tall, so widen horizontal arm in UV space to render square.
        draw.rectangle([0, 0, s, s], fill=SWISS_RED)
        arm_len_x = s * 0.410
        arm_len_y = s * 0.230
        arm_w_x = s * 0.125
        arm_w_y = s * 0.072
    draw.rectangle([c - arm_len_x, c - arm_w_y, c + arm_len_x, c + arm_w_y], fill=WHITE)
    draw.rectangle([c - arm_w_x, c - arm_len_y, c + arm_w_x, c + arm_len_y], fill=WHITE)
    return _finish_quad(img)


def draw_czechoslovak_roundel() -> Image.Image:
    """1945 Liberated Czechoslovak Air Force: blue-white-red 120-deg wedge roundel with blue rim."""
    img, draw, s = _new_quad()
    c = s * 0.5
    r_outer = s * 0.455
    r_inner = s * 0.405
    draw.ellipse([c - r_outer, c - r_outer, c + r_outer, c + r_outer], fill=CZECH_BLUE)

    # Three 120-degree sectors (PIL pieslice angles: 0 deg = 3 o'clock, clockwise):
    # Blue wedge on left/forward (150..270? No: classic Czech roundel has blue wedge pointing left/nose:
    # 120..240 blue, 240..360 white upper, 0..120 red lower).
    bbox = [c - r_inner, c - r_inner, c + r_inner, c + r_inner]
    draw.pieslice(bbox, start=120, end=240, fill=CZECH_BLUE)
    draw.pieslice(bbox, start=240, end=360, fill=WHITE)
    draw.pieslice(bbox, start=0, end=120, fill=CZECH_RED)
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

    snp_roundel = draw_slovak_snp_roundel()
    snp_rudder = draw_slovak_snp_rudder()
    svz41 = draw_slovak_svz_1941_cross()
    svz39 = draw_slovak_svz_1939_roundel()
    lw_outline = draw_balkenkreuz(outline_only=True)
    lw_solid = draw_balkenkreuz(outline_only=False, outer_black_trim=False)
    lw_early = draw_balkenkreuz(outline_only=False, outer_black_trim=True)
    hun_cross = draw_hungarian_mkhl_cross()
    hun_rudder = draw_hungarian_rudder()
    rom_cross = draw_romanian_arr_cross()
    rom_rudder = draw_romanian_rudder()
    swiss_sq = draw_swiss_cross(square_bg=True)
    swiss_rud = draw_swiss_cross(square_bg=False)
    cz_roundel = draw_czechoslovak_roundel()

    atlases: dict[str, Image.Image] = {
        "slovak-snp-1944": compose_atlas(snp_roundel, snp_roundel, snp_roundel, snp_rudder),
        "slovak-svz-1941": compose_atlas(svz41, svz41, svz41, None),
        "slovak-svz-1939": compose_atlas(svz39, svz39, svz39, None),
        "luftwaffe-1944": compose_atlas(lw_outline, lw_solid, lw_solid, None),
        "luftwaffe-1941": compose_atlas(lw_early, lw_early, lw_early, None),
        "hungarian-mkhl": compose_atlas(hun_cross, hun_cross, hun_cross, hun_rudder),
        "romanian-arr": compose_atlas(rom_cross, rom_cross, rom_cross, rom_rudder),
        "swiss-1944": compose_atlas(swiss_sq, swiss_sq, swiss_sq, swiss_rud),
        "czechoslovak-1945": compose_atlas(cz_roundel, cz_roundel, cz_roundel, None),
    }

    for mid, img in atlases.items():
        out = MARKINGS_DIR / f"{mid}.png"
        img.save(out, optimize=True)
        print(f"  wrote {out.relative_to(ROOT)} ({out.stat().st_size / 1024:.1f} KiB)")

    markings_manifest = {
        "schemaVersion": 1,
        "markings": [
            {
                "id": "slovak-snp-1944",
                "displayName": "Slovak National Uprising (1944 SNP)",
                "nation": "Slovakia (SNP)",
                "era": "1944",
                "atlas": "slovak-snp-1944.png",
                "wingUpper": True,
                "wingLower": True,
                "fuselage": True,
                "finRudder": True,
                "overpaintHex": "#464E46",
                "overpaintStrength": 0.36,
            },
            {
                "id": "slovak-svz-1941",
                "displayName": "Slovak Air Force (SVZ 1941-1944)",
                "nation": "Slovakia (SVZ)",
                "era": "1941-1944",
                "atlas": "slovak-svz-1941.png",
                "wingUpper": True,
                "wingLower": True,
                "fuselage": True,
                "finRudder": False,
            },
            {
                "id": "slovak-svz-1939",
                "displayName": "Slovak Air Force (SVZ 1939-1940)",
                "nation": "Slovakia (SVZ)",
                "era": "1939-1940",
                "atlas": "slovak-svz-1939.png",
                "wingUpper": True,
                "wingLower": True,
                "fuselage": True,
                "finRudder": False,
            },
            {
                "id": "luftwaffe-1944",
                "displayName": "Luftwaffe (1944 Late-War)",
                "nation": "Germany",
                "era": "1944-1945",
                "atlas": "luftwaffe-1944.png",
                "wingUpper": True,
                "wingLower": True,
                "fuselage": True,
                "finRudder": False,
            },
            {
                "id": "luftwaffe-1941",
                "displayName": "Luftwaffe (1941-1943 Mid-War)",
                "nation": "Germany",
                "era": "1941-1943",
                "atlas": "luftwaffe-1941.png",
                "wingUpper": True,
                "wingLower": True,
                "fuselage": True,
                "finRudder": False,
            },
            {
                "id": "hungarian-mkhl",
                "displayName": "Royal Hungarian Air Force (MKHL)",
                "nation": "Hungary",
                "era": "1942-1945",
                "atlas": "hungarian-mkhl.png",
                "wingUpper": True,
                "wingLower": True,
                "fuselage": True,
                "finRudder": True,
            },
            {
                "id": "romanian-arr",
                "displayName": "Royal Romanian Air Force (ARR)",
                "nation": "Romania",
                "era": "1941-1944",
                "atlas": "romanian-arr.png",
                "wingUpper": True,
                "wingLower": True,
                "fuselage": True,
                "finRudder": True,
            },
            {
                "id": "swiss-1944",
                "displayName": "Swiss Air Force (1944 Neutrality)",
                "nation": "Switzerland",
                "era": "1944",
                "atlas": "swiss-1944.png",
                "wingUpper": True,
                "wingLower": True,
                "fuselage": True,
                "finRudder": True,
            },
            {
                "id": "czechoslovak-1945",
                "displayName": "Czechoslovak Air Force (1945)",
                "nation": "Czechoslovakia",
                "era": "1945",
                "atlas": "czechoslovak-1945.png",
                "wingUpper": True,
                "wingLower": True,
                "fuselage": True,
                "finRudder": False,
            },
            {
                "id": "none",
                "displayName": "None / Unmarked",
                "nation": "None",
                "era": "",
                "atlas": "",
                "wingUpper": False,
                "wingLower": False,
                "fuselage": False,
                "finRudder": False,
            },
        ],
    }

    immatriculations_manifest = {
        "schemaVersion": 1,
        "immatriculations": [
            {
                "id": "snp-white-2-bozik",
                "displayName": "SNP White 2 — R. Božík (W.Nr. 161742)",
                "era": "1944 SNP",
                "leadingText": "2",
                "trailingText": "",
                "finSerial": "161742",
                "textColorHex": "#D6D4CA",
                "outlineColorHex": "#18191A",
                "outlineWidthPx": 2,
                "fuselageBandStyle": "none",
                "noseAccentStyle": "none",
                "spinnerStyle": "tricolour-slovak",
                "spinnerHex": "#184894",
            },
            {
                "id": "snp-white-1-tri-duby",
                "displayName": "SNP White 1 — Kombinovaná letka (Tri Duby)",
                "era": "1944 SNP",
                "leadingText": "1",
                "trailingText": "",
                "finSerial": "161725",
                "textColorHex": "#D6D4CA",
                "outlineColorHex": "#18191A",
                "outlineWidthPx": 2,
                "fuselageBandStyle": "tricolour-slovak",
                "fuselageBandHex": "#D6D4CA",
                "noseAccentStyle": "none",
                "spinnerStyle": "tricolour-slovak",
                "spinnerHex": "#184894",
            },
            {
                "id": "snp-b530",
                "displayName": "SNP B-530 — Insurgent Tactical Code",
                "era": "1944 SNP",
                "leadingText": "B",
                "trailingText": "530",
                "finSerial": "",
                "textColorHex": "#D6D4CA",
                "outlineColorHex": "#18191A",
                "outlineWidthPx": 3,
                "fuselageBandStyle": "none",
                "noseAccentStyle": "none",
                "spinnerStyle": "default",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "svz-white-7",
                "displayName": "SVZ White 7 — Letka 13 (W.Nr. 161742)",
                "era": "1944 SVZ",
                "leadingText": "7",
                "trailingText": "",
                "finSerial": "161742",
                "textColorHex": "#D6D4CA",
                "outlineColorHex": "#18191A",
                "outlineWidthPx": 2,
                "fuselageBandStyle": "solid",
                "fuselageBandHex": "#CCA024",
                "noseAccentStyle": "lower-cowl",
                "noseAccentHex": "#CCA024",
                "spinnerStyle": "white-spiral",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "svz-white-13",
                "displayName": "SVZ White 13 — Letka 13",
                "era": "1943-44 SVZ",
                "leadingText": "13",
                "trailingText": "",
                "finSerial": "161718",
                "textColorHex": "#D6D4CA",
                "outlineColorHex": "#18191A",
                "outlineWidthPx": 2,
                "fuselageBandStyle": "solid",
                "fuselageBandHex": "#CCA024",
                "noseAccentStyle": "lower-cowl",
                "noseAccentHex": "#CCA024",
                "spinnerStyle": "solid",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "lw-yellow-7-ii",
                "displayName": "Yellow 7 + II. Gruppe (W.Nr. 412358)",
                "era": "1944",
                "leadingText": "7",
                "trailingText": "-",
                "finSerial": "412358",
                "textColorHex": "#CCA024",
                "outlineColorHex": "#18191A",
                "outlineWidthPx": 3,
                "fuselageBandStyle": "none",
                "noseAccentStyle": "lower-cowl",
                "noseAccentHex": "#CCA024",
                "spinnerStyle": "white-spiral",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "lw-black-1-i",
                "displayName": "Black 1 — I. Gruppe (W.Nr. 8102)",
                "era": "1941-44",
                "leadingText": "1",
                "trailingText": "",
                "finSerial": "8102",
                "textColorHex": "#1B1C1E",
                "outlineColorHex": "#D4D2C8",
                "outlineWidthPx": 3,
                "fuselageBandStyle": "none",
                "noseAccentStyle": "lower-cowl",
                "noseAccentHex": "#CCA024",
                "spinnerStyle": "white-spiral",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "lw-green-1-iii",
                "displayName": "Green 1 + III./JG 27 Wave (W.Nr. 330204)",
                "era": "1944-45",
                "leadingText": "1",
                "trailingText": "~",
                "finSerial": "330204",
                "textColorHex": "#34843A",
                "outlineColorHex": "#D4D2C8",
                "outlineWidthPx": 3,
                "fuselageBandStyle": "solid",
                "fuselageBandHex": "#34843A",
                "noseAccentStyle": "none",
                "spinnerStyle": "white-spiral",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "lw-white-1",
                "displayName": "White 1 — Eastern Front (W.Nr. 15919)",
                "era": "1943-44",
                "leadingText": "1",
                "trailingText": "",
                "finSerial": "15919",
                "textColorHex": "#D6D4CA",
                "outlineColorHex": "#18191A",
                "outlineWidthPx": 2,
                "fuselageBandStyle": "solid",
                "fuselageBandHex": "#CCA024",
                "noseAccentStyle": "none",
                "spinnerStyle": "white-spiral",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "lw-black-8-iii",
                "displayName": "Black 8 + III. Gruppe Cross",
                "era": "1943-44",
                "leadingText": "8",
                "trailingText": "+",
                "finSerial": "163412",
                "textColorHex": "#1B1C1E",
                "outlineColorHex": "#D4D2C8",
                "outlineWidthPx": 3,
                "fuselageBandStyle": "none",
                "noseAccentStyle": "lower-cowl",
                "noseAccentHex": "#CCA024",
                "spinnerStyle": "segmented",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "lw-red-4-rv",
                "displayName": "Red 4 — Reich Defense Band",
                "era": "1944",
                "leadingText": "4",
                "trailingText": "-",
                "finSerial": "441082",
                "textColorHex": "#B63228",
                "outlineColorHex": "#D4D2C8",
                "outlineWidthPx": 3,
                "fuselageBandStyle": "solid",
                "fuselageBandHex": "#B63228",
                "noseAccentStyle": "none",
                "spinnerStyle": "white-spiral",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "lw-chevron-stab",
                "displayName": "Black Chevron <+ — Geschwaderstab",
                "era": "1943-44",
                "leadingText": "<",
                "trailingText": "-",
                "finSerial": "140219",
                "textColorHex": "#1B1C1E",
                "outlineColorHex": "#D4D2C8",
                "outlineWidthPx": 3,
                "fuselageBandStyle": "solid",
                "fuselageBandHex": "#D4D2C8",
                "noseAccentStyle": "none",
                "spinnerStyle": "white-spiral",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "hungarian-v8",
                "displayName": "MKHL V.8+24 — 101. Puma Group",
                "era": "1944",
                "leadingText": "V.8",
                "trailingText": "24",
                "finSerial": "",
                "textColorHex": "#D6D4CA",
                "outlineColorHex": "#18191A",
                "outlineWidthPx": 2,
                "fuselageBandStyle": "solid",
                "fuselageBandHex": "#CCA024",
                "noseAccentStyle": "full-nose",
                "noseAccentHex": "#CCA024",
                "spinnerStyle": "solid",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "swiss-j704",
                "displayName": "Swiss J-704 — Neutrality Stripes",
                "era": "1944",
                "leadingText": "J",
                "trailingText": "704",
                "finSerial": "",
                "textColorHex": "#1B1C1E",
                "outlineColorHex": "#D4D2C8",
                "outlineWidthPx": 2,
                "fuselageBandStyle": "tricolour-swiss",
                "fuselageBandHex": "#BC1E22",
                "noseAccentStyle": "none",
                "spinnerStyle": "solid",
                "spinnerHex": "#BC1E22",
            },
            {
                "id": "none",
                "displayName": "None / Clean",
                "era": "",
                "leadingText": "",
                "trailingText": "",
                "finSerial": "",
                "textColorHex": "#D6D4CA",
                "outlineColorHex": "#18191A",
                "outlineWidthPx": 0,
                "fuselageBandStyle": "none",
                "noseAccentStyle": "none",
                "spinnerStyle": "default",
                "spinnerHex": "#181E1A",
            },
            {
                "id": "custom",
                "displayName": "Custom Code...",
                "era": "",
                "leadingText": "",
                "trailingText": "",
                "finSerial": "",
                "textColorHex": "#D6D4CA",
                "outlineColorHex": "#18191A",
                "outlineWidthPx": 3,
                "fuselageBandStyle": "none",
                "noseAccentStyle": "none",
                "spinnerStyle": "default",
                "spinnerHex": "#181E1A",
                "isCustom": True,
            },
        ],
    }

    (LIVERIES_DIR / "markings.json").write_text(
        json.dumps(markings_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (LIVERIES_DIR / "immatriculations.json").write_text(
        json.dumps(immatriculations_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (LIVERIES_DIR / "LICENSE").write_text(
        "Fleet aircraft livery markings and manifests (ADR-0073 / Spec 0178)\n"
        "====================================================================\n\n"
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
