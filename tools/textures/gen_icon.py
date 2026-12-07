#!/usr/bin/env python3
"""Generate the Iron Skies application icon set (SVG, multi-size PNGs and ICO).

Writes under ``game/assets/ui/icon/``:
  * ``iron-skies.svg`` — standalone 512x512 vector master
  * ``iron-skies-{16,24,32,48,64,128,256,512}.png`` — 8-bit RGBA rasters
  * ``iron-skies.ico`` — multi-resolution Windows icon (16..256 px)

Pass ``--sheet`` to also regenerate the variant comparison sheet in
``docs/media/icon/icon-variants.png`` (1240x990, <= 1280 px).

Visual style matches ``tools/textures/gen_splash.py``: dusk slate-navy sky,
low amber sun over dark layered ridgelines, warm machined-brass aviation bezel
ring, and a generic elliptical-wing WW2 fighter silhouette in the splash title's
cream-steel ink. Everything is drawn procedurally here — no third-party
imagery, no political insignia, no fonts in the icon. Deterministic.

Protected asset generator per ADR-0015 (see ``tools/textures/LICENSE`` and
``LICENSE-ASSETS.md``).

Run from the repository root:
    python3 tools/textures/gen_icon.py [--sheet]
"""

from __future__ import annotations

import argparse
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
ICON_DIR = ROOT / "game" / "assets" / "ui" / "icon"
SHEET_OUT = ROOT / "docs" / "media" / "icon" / "icon-variants.png"
FONT_TITLE = ROOT / "game" / "assets" / "fonts" / "BlackOpsOne-Regular.ttf"

PNG_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
MASTER_RENDER_PX = 1024


def fighter_svg_path(scale: float = 1.0) -> str:
    """Symmetric generic single-engine WW2 fighter with sleek elliptical planform.

    Origin (0, 0) is near mid-fuselage; nose points +x (+0.535), tail -x (-0.495),
    elliptical wings along +-y (+-0.602). Built as a single closed cubic-Bezier
    contour so it scales cleanly from 16 px to 512 px+.
    """
    def p(x: float, y: float) -> tuple[float, float]:
        return (x * scale, y * scale)

    def fmt(pt: tuple[float, float]) -> str:
        return f"{pt[0]:.2f},{pt[1]:.2f}"

    upper_curves = [
        # Conical-ogive spinner to sleek inline-engine cowling
        ((0.506, -0.015), (0.456, -0.033), (0.378, -0.041)),
        # Cowling to wing leading-edge root
        ((0.308, -0.047), (0.246, -0.052), (0.202, -0.060)),
        # Wing leading edge: gentle elliptical curve out to tip
        ((0.186, -0.175), (0.162, -0.375), (0.114, -0.525)),
        # Graceful rounded elliptical wingtip
        ((0.092, -0.588), (0.048, -0.602), (0.016, -0.574)),
        # Wing trailing edge: fuller sweeping elliptical curve into root fillet
        ((-0.024, -0.526), (-0.066, -0.320), (-0.072, -0.118)),
        # Wing-root fillet blending into slender aft fuselage
        ((-0.074, -0.068), (-0.098, -0.046), (-0.155, -0.040)),
        # Slender aft fuselage taper to horizontal tailplane root
        ((-0.230, -0.033), (-0.292, -0.027), (-0.332, -0.025)),
        # Tailplane leading edge
        ((-0.346, -0.086), (-0.365, -0.168), (-0.392, -0.196)),
        # Tailplane rounded elliptical tip
        ((-0.414, -0.210), (-0.438, -0.195), (-0.446, -0.160)),
        # Tailplane trailing edge smoothly back to tail cone
        ((-0.454, -0.108), (-0.452, -0.045), (-0.460, -0.020)),
        # Rounded rudder sternpost
        ((-0.474, -0.015), (-0.492, -0.010), (-0.495, 0.000)),
    ]

    cmds = [f"M {fmt(p(0.535, 0.000))}"]
    for c1, c2, end in upper_curves:
        cmds.append(f"C {fmt(p(*c1))} {fmt(p(*c2))} {fmt(p(*end))}")

    prev_ends = [(0.535, 0.000)] + [seg[2] for seg in upper_curves[:-1]]
    for (c1, c2, _end), prev_end in zip(reversed(upper_curves), reversed(prev_ends)):
        mc1 = (c2[0], -c2[1])
        mc2 = (c1[0], -c1[1])
        mend = (prev_end[0], -prev_end[1])
        cmds.append(f"C {fmt(p(*mc1))} {fmt(p(*mc2))} {fmt(p(*mend))}")

    cmds.append("Z")
    return " ".join(cmds)


def fighter_rim_path(scale: float = 1.0, side: int = 1) -> str:
    """Leading-edge + nose highlight stroke along one side (+1 starboard, -1 port)."""
    def p(x: float, y: float) -> tuple[float, float]:
        return (x * scale, y * side * scale)

    def fmt(pt: tuple[float, float]) -> str:
        return f"{pt[0]:.2f},{pt[1]:.2f}"

    return " ".join([
        f"M {fmt(p(0.530, 0.003))}",
        f"C {fmt(p(0.502, 0.015))} {fmt(p(0.454, 0.033))} {fmt(p(0.378, 0.041))}",
        f"C {fmt(p(0.308, 0.047))} {fmt(p(0.246, 0.052))} {fmt(p(0.202, 0.060))}",
        f"C {fmt(p(0.186, 0.175))} {fmt(p(0.162, 0.375))} {fmt(p(0.114, 0.525))}",
        f"C {fmt(p(0.094, 0.580))} {fmt(p(0.054, 0.594))} {fmt(p(0.022, 0.570))}",
    ])


def fighter_trailing_rim_path(scale: float = 1.0) -> str:
    """Warm sunset bounce-light along the starboard trailing edge."""
    def p(x: float, y: float) -> tuple[float, float]:
        return (x * scale, y * scale)

    def fmt(pt: tuple[float, float]) -> str:
        return f"{pt[0]:.2f},{pt[1]:.2f}"

    return " ".join([
        f"M {fmt(p(0.018, 0.570))}",
        f"C {fmt(p(-0.022, 0.522))} {fmt(p(-0.064, 0.316))} {fmt(p(-0.070, 0.118))}",
        f"C {fmt(p(-0.072, 0.068))} {fmt(p(-0.098, 0.046))} {fmt(p(-0.155, 0.040))}",
    ])


def fighter_canopy_path(scale: float = 1.0) -> str:
    """Cockpit canopy teardrop centered along the fuselage dorsal line."""
    def p(x: float, y: float) -> tuple[float, float]:
        return (x * scale, y * scale)

    def fmt(pt: tuple[float, float]) -> str:
        return f"{pt[0]:.2f},{pt[1]:.2f}"

    return " ".join([
        f"M {fmt(p(0.085, 0.0))}",
        f"C {fmt(p(0.065, -0.020))} {fmt(p(-0.040, -0.018))} {fmt(p(-0.125, 0.0))}",
        f"C {fmt(p(-0.040, 0.018))} {fmt(p(0.065, 0.020))} {fmt(p(0.085, 0.0))}",
        "Z",
    ])


def fighter_panel_details_svg(scale: float = 1.0, stroke: str = "#1A2432", opacity: float = 0.22) -> str:
    """Subtle high-res control-surface & spinner lines (crisp at 256-512 px, clean at 16 px)."""
    s = scale
    lines = [
        f'<line x1="{0.445*s:.1f}" y1="{-0.032*s:.1f}" x2="{0.445*s:.1f}" y2="{0.032*s:.1f}" stroke="{stroke}" stroke-width="1.6" opacity="{opacity*1.3:.2f}"/>',
        f'<path d="M {0.010*s:.1f},{-0.490*s:.1f} Q {-0.026*s:.1f},{-0.300*s:.1f} {-0.034*s:.1f},{-0.095*s:.1f}" fill="none" stroke="{stroke}" stroke-width="1.3" opacity="{opacity:.2f}"/>',
        f'<path d="M {0.010*s:.1f},{0.490*s:.1f} Q {-0.026*s:.1f},{0.300*s:.1f} {-0.034*s:.1f},{0.095*s:.1f}" fill="none" stroke="{stroke}" stroke-width="1.3" opacity="{opacity:.2f}"/>',
        f'<line x1="{0.125*s:.1f}" y1="{-0.420*s:.1f}" x2="{0.125*s:.1f}" y2="{0.420*s:.1f}" stroke="{stroke}" stroke-width="1.0" opacity="{opacity*0.65:.2f}"/>',
        f'<line x1="{-0.415*s:.1f}" y1="{-0.165*s:.1f}" x2="{-0.415*s:.1f}" y2="{0.165*s:.1f}" stroke="{stroke}" stroke-width="1.2" opacity="{opacity:.2f}"/>',
        f'<line x1="{-0.310*s:.1f}" y1="0" x2="{-0.488*s:.1f}" y2="0" stroke="{stroke}" stroke-width="2.0" stroke-linecap="round" opacity="{opacity*1.5:.2f}"/>',
    ]
    return "\n      ".join(lines)


def prop_disc_svg(scale: float = 1.0, grad_id: str = "prop-grad") -> str:
    """Subtle tapered spinning propeller disc integrated behind the spinner tip."""
    s = scale
    return (
        f'<ellipse cx="{0.468*s:.1f}" cy="0" rx="{0.010*s:.1f}" ry="{0.145*s:.1f}" '
        f'fill="url(#{grad_id})" opacity="0.62"/>'
    )


def ridge_path(
    y_base: float,
    amp: float,
    phase: float,
    freq1: float,
    freq2: float,
    x0: float = 0.0,
    x1: float = 512.0,
    steps: int = 48,
) -> str:
    """Deterministic layered mountain ridgeline polygon echoing ``gen_splash.py``."""
    pts = []
    for i in range(steps + 1):
        t = i / steps
        x = x0 + (x1 - x0) * t
        y = (
            y_base
            + math.sin(t * math.tau * freq1 + phase) * amp
            + math.sin(t * math.tau * freq2 + phase * 1.9 + 0.7) * (amp * 0.42)
            + math.sin(t * math.tau * (freq2 * 2.1) + phase * 0.5) * (amp * 0.16)
        )
        pts.append(f"{x:.1f},{y:.1f}")
    return f"M {x0:.1f},520 L " + " L ".join(pts) + f" L {x1:.1f},520 Z"


def bezel_ticks_svg(r_out: float, r_major: float, r_minor: float, stroke: str = "#F5C678") -> str:
    """Twelve radial aviation instrument ticks around the inner bezel."""
    ticks = []
    for deg in range(0, 360, 30):
        rad = math.radians(deg)
        major = (deg % 90 == 0)
        r_in = r_major if major else r_minor
        sw = 3.6 if major else 2.0
        op = 0.72 if major else 0.36
        x1, y1 = 256.0 + r_in * math.cos(rad), 256.0 + r_in * math.sin(rad)
        x2, y2 = 256.0 + r_out * math.cos(rad), 256.0 + r_out * math.sin(rad)
        ticks.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round" opacity="{op}"/>'
        )
    return "\n      ".join(ticks)


def optical_center_offset(scale: float, angle_deg: float) -> tuple[float, float]:
    """Optically center the fighter's bounding envelope inside the 512x512 frame."""
    rad = math.radians(angle_deg)
    local_dx = -0.045 * scale
    return (256.0 + local_dx * math.cos(rad), 256.0 + local_dx * math.sin(rad))


def variant_a_dusk_medallion() -> str:
    """Variant A: Dusk Medallion — dark fighter backlit by a high golden dusk sun."""
    scale = 336.0
    ang = -42.0
    cx, cy = optical_center_offset(scale, ang)
    f_path = fighter_svg_path(scale)
    f_rim = fighter_rim_path(scale, side=1)
    f_rim_top = fighter_rim_path(scale, side=-1)
    f_canopy = fighter_canopy_path(scale)
    r1 = ridge_path(364, 11, 0.6, 1.3, 2.7)
    r2 = ridge_path(398, 15, 2.1, 1.1, 2.3)
    r3 = ridge_path(434, 17, 4.0, 0.9, 2.1)
    ticks_svg = bezel_ticks_svg(226, 208, 216, "#F0C078")

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
  <defs>
    <clipPath id="clip-a">
      <circle cx="256" cy="256" r="226"/>
    </clipPath>
    <linearGradient id="sky-a" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#0E1726"/>
      <stop offset="24%" stop-color="#1D2E42"/>
      <stop offset="46%" stop-color="#7B5038"/>
      <stop offset="64%" stop-color="#DE8C42"/>
      <stop offset="76%" stop-color="#F7BC62"/>
      <stop offset="100%" stop-color="#12141B"/>
    </linearGradient>
    <radialGradient id="sun-glow-a" cx="0.52" cy="0.58" r="0.56">
      <stop offset="0%" stop-color="#FFF5C4" stop-opacity="0.98"/>
      <stop offset="30%" stop-color="#FFCA6E" stop-opacity="0.88"/>
      <stop offset="65%" stop-color="#DE8239" stop-opacity="0.42"/>
      <stop offset="100%" stop-color="#DE8239" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="bezel-brass-a" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#F1CB8A"/>
      <stop offset="48%" stop-color="#C9924A"/>
      <stop offset="100%" stop-color="#7C5526"/>
    </linearGradient>
    <linearGradient id="prop-grad-a" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FFF2C8" stop-opacity="0"/>
      <stop offset="50%" stop-color="#FFF2C8" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="#FFF2C8" stop-opacity="0"/>
    </linearGradient>
  </defs>

  <circle cx="256" cy="256" r="248" fill="#0B0F17"/>
  <circle cx="256" cy="256" r="236" fill="none" stroke="url(#bezel-brass-a)" stroke-width="14"/>

  <g clip-path="url(#clip-a)">
    <rect x="0" y="0" width="512" height="512" fill="url(#sky-a)"/>
    <rect x="0" y="0" width="512" height="512" fill="url(#sun-glow-a)"/>
    <circle cx="268" cy="306" r="106" fill="#FFF2B8" opacity="0.88"/>
    <ellipse cx="145" cy="188" rx="140" ry="9" fill="#F2AC60" opacity="0.24"/>
    <ellipse cx="372" cy="168" rx="125" ry="8" fill="#E6964F" opacity="0.20"/>
    <path d="{r1}" fill="#3D3238"/>
    <path d="{r2}" fill="#22212A"/>
    <path d="{r3}" fill="#0D0F15"/>
    <circle cx="256" cy="256" r="158" fill="none" stroke="#FFF0C4" stroke-width="1.6" opacity="0.25"/>
    <g>
      {ticks_svg}
    </g>

    <g transform="translate({cx:.1f}, {cy:.1f}) rotate({ang:.1f})">
      {prop_disc_svg(scale, "prop-grad-a")}
      <path d="{f_path}" fill="#0A0D13"/>
      <path d="{f_rim}" fill="none" stroke="#FCD285" stroke-width="3.0" stroke-linecap="round" opacity="0.88"/>
      <path d="{f_rim_top}" fill="none" stroke="#9DB0C8" stroke-width="1.8" stroke-linecap="round" opacity="0.45"/>
      <path d="{f_canopy}" fill="#5F728A" opacity="0.45"/>
    </g>
    <circle cx="256" cy="256" r="226" fill="none" stroke="#07090E" stroke-width="10" opacity="0.50"/>
  </g>
</svg>
'''


def variant_b_climbing_tile() -> str:
    """Variant B: Climbing Tile — rounded-square dusk tile echoing splash.png."""
    scale = 382.0
    ang = -42.0
    cx, cy = optical_center_offset(scale, ang)
    f_path = fighter_svg_path(scale)
    f_rim = fighter_rim_path(scale, side=1)
    f_rim_top = fighter_rim_path(scale, side=-1)
    f_canopy = fighter_canopy_path(scale)
    r1 = ridge_path(364, 11, 1.2, 1.4, 2.8)
    r2 = ridge_path(402, 16, 2.8, 1.1, 2.4)
    r3 = ridge_path(444, 18, 4.4, 0.9, 2.0)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
  <defs>
    <clipPath id="clip-b">
      <rect x="20" y="20" width="472" height="472" rx="96" ry="96"/>
    </clipPath>
    <linearGradient id="sky-b" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#0E1726"/>
      <stop offset="22%" stop-color="#1E3046"/>
      <stop offset="44%" stop-color="#7F5239"/>
      <stop offset="62%" stop-color="#DF8C42"/>
      <stop offset="75%" stop-color="#F7BC62"/>
      <stop offset="100%" stop-color="#0C0E14"/>
    </linearGradient>
    <radialGradient id="sun-glow-b" cx="0.52" cy="0.56" r="0.58">
      <stop offset="0%" stop-color="#FFF5C4" stop-opacity="0.98"/>
      <stop offset="30%" stop-color="#FFCA6A" stop-opacity="0.88"/>
      <stop offset="64%" stop-color="#DE8138" stop-opacity="0.44"/>
      <stop offset="100%" stop-color="#DE8138" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="frame-b" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#E8BC78"/>
      <stop offset="50%" stop-color="#9E743F"/>
      <stop offset="100%" stop-color="#454E5E"/>
    </linearGradient>
    <linearGradient id="prop-grad-b" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FFF2C8" stop-opacity="0"/>
      <stop offset="50%" stop-color="#FFF2C8" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="#FFF2C8" stop-opacity="0"/>
    </linearGradient>
  </defs>

  <rect x="10" y="10" width="492" height="492" rx="106" ry="106" fill="#0B0F17"/>

  <g clip-path="url(#clip-b)">
    <rect x="20" y="20" width="472" height="472" fill="url(#sky-b)"/>
    <rect x="20" y="20" width="472" height="472" fill="url(#sun-glow-b)"/>
    <circle cx="268" cy="294" r="118" fill="#FFF2B6" opacity="0.88"/>
    <ellipse cx="140" cy="176" rx="145" ry="9" fill="#F2AA5E" opacity="0.22"/>
    <ellipse cx="382" cy="158" rx="128" ry="8" fill="#E6944D" opacity="0.18"/>
    <path d="{r1}" fill="#3E3339"/>
    <path d="{r2}" fill="#22212A"/>
    <path d="{r3}" fill="#0D0F15"/>

    <g transform="translate({cx:.1f}, {cy:.1f}) rotate({ang:.1f})">
      {prop_disc_svg(scale, "prop-grad-b")}
      <path d="{f_path}" fill="#090C11"/>
      <path d="{f_rim}" fill="none" stroke="#FCD285" stroke-width="3.4" stroke-linecap="round" opacity="0.88"/>
      <path d="{f_rim_top}" fill="none" stroke="#9DB0C8" stroke-width="2.0" stroke-linecap="round" opacity="0.45"/>
      <path d="{f_canopy}" fill="#62758D" opacity="0.45"/>
    </g>
    <path d="M 20,20 L 492,20 L 492,155 C 360,115 152,115 20,155 Z" fill="#FFFFFF" opacity="0.04"/>
  </g>

  <rect x="20" y="20" width="472" height="472" rx="96" ry="96" fill="none" stroke="url(#frame-b)" stroke-width="10"/>
</svg>
'''


def variant_c_gunsight_emblem() -> str:
    """Variant C (Selected): Gunsight Emblem — dusk sky & ridges inside a machined brass
    aviation bezel, with a high-contrast cream-steel elliptical-wing fighter climbing
    diagonally across the sight ring."""
    scale = 326.0
    ang = -42.0
    cx, cy = optical_center_offset(scale, ang)
    f_path = fighter_svg_path(scale)
    f_trail = fighter_trailing_rim_path(scale)
    f_canopy = fighter_canopy_path(scale)
    f_details = fighter_panel_details_svg(scale, stroke="#1A2432", opacity=0.22)
    r1 = ridge_path(364, 10, 1.5, 1.3, 2.6)
    r2 = ridge_path(396, 13, 3.0, 1.1, 2.2)
    r3 = ridge_path(428, 15, 4.3, 0.9, 2.0)
    ticks_svg = bezel_ticks_svg(212, 194, 202, "#F5C678")

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
  <defs>
    <clipPath id="clip-c">
      <circle cx="256" cy="256" r="218"/>
    </clipPath>
    <clipPath id="clip-fighter-upper-c">
      <rect x="-300" y="-300" width="600" height="300"/>
    </clipPath>
    <linearGradient id="sky-c" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#070C14"/>
      <stop offset="34%" stop-color="#111C2D"/>
      <stop offset="58%" stop-color="#352D35"/>
      <stop offset="73%" stop-color="#C47135"/>
      <stop offset="82%" stop-color="#F2AA52"/>
      <stop offset="100%" stop-color="#0E1016"/>
    </linearGradient>
    <radialGradient id="glow-c" cx="0.50" cy="0.72" r="0.48">
      <stop offset="0%" stop-color="#FFF2B4" stop-opacity="0.82"/>
      <stop offset="34%" stop-color="#F29E48" stop-opacity="0.48"/>
      <stop offset="72%" stop-color="#9A5328" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#090F19" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="ring-amber-c" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FAD893"/>
      <stop offset="45%" stop-color="#DA9643"/>
      <stop offset="100%" stop-color="#8A561E"/>
    </linearGradient>
    <linearGradient id="steel-bright-c" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#F6F8F0"/>
      <stop offset="100%" stop-color="#D8DFD1"/>
    </linearGradient>
    <linearGradient id="steel-shade-c" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#C8CFC0"/>
      <stop offset="100%" stop-color="#99A396"/>
    </linearGradient>
    <linearGradient id="prop-grad-c" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FAD893" stop-opacity="0"/>
      <stop offset="50%" stop-color="#FAD893" stop-opacity="0.95"/>
      <stop offset="100%" stop-color="#FAD893" stop-opacity="0"/>
    </linearGradient>
  </defs>

  <!-- Crisp dark gunmetal outer rim (guarantees clean separation on light and dark panels) -->
  <circle cx="256" cy="256" r="248" fill="#0B1018"/>
  <!-- Warm machined-brass neutral aviation ring -->
  <circle cx="256" cy="256" r="228" fill="none" stroke="url(#ring-amber-c)" stroke-width="20"/>
  <!-- Fine outer specular bevel on the brass ring -->
  <circle cx="256" cy="256" r="238" fill="none" stroke="#FFE6B0" stroke-width="1.8" opacity="0.48"/>

  <!-- Interior dusk sky, low sun and layered ridges (matching splash.png) -->
  <g clip-path="url(#clip-c)">
    <rect x="0" y="0" width="512" height="512" fill="url(#sky-c)"/>
    <rect x="0" y="0" width="512" height="512" fill="url(#glow-c)"/>
    <!-- Low dusk sun disc peeking over the far ridgeline -->
    <circle cx="258" cy="364" r="64" fill="#FFF1B4" opacity="0.82"/>

    <!-- Subtle horizontal dusk cloud wisps -->
    <ellipse cx="164" cy="210" rx="132" ry="8" fill="#E89A52" opacity="0.16"/>
    <ellipse cx="358" cy="186" rx="116" ry="7" fill="#D88844" opacity="0.14"/>

    <!-- Layered dark ridgelines -->
    <path d="{r1}" fill="#352D34"/>
    <path d="{r2}" fill="#1E1E27"/>
    <path d="{r3}" fill="#0B0E14"/>

    <!-- Subtle reflector-sight range ring & dial ticks -->
    <circle cx="256" cy="256" r="146" fill="none" stroke="#F4C476" stroke-width="1.8" opacity="0.26"/>
    <g>
      {ticks_svg}
    </g>
    <!-- Inner recessed bezel shadow -->
    <circle cx="256" cy="256" r="218" fill="none" stroke="#06090F" stroke-width="10" opacity="0.65"/>
  </g>

  <!-- Hero cream-steel elliptical-wing fighter (matching IRON SKIES title ink), optically centered -->
  <g transform="translate({cx:.1f}, {cy:.1f}) rotate({ang:.1f})">
    <!-- Soft dark drop shadow separating aircraft from sunset & ridges -->
    <path d="{f_path}" fill="#05080D" opacity="0.80" transform="translate(-5, 9)"/>
    <!-- Spinning propeller blur disc integrated behind the spinner -->
    {prop_disc_svg(scale, "prop-grad-c")}
    <!-- Starboard shaded wing/fuselage half -->
    <path d="{f_path}" fill="url(#steel-shade-c)"/>
    <!-- Port sunlit half (crisp aviation-badge centerline split) -->
    <g clip-path="url(#clip-fighter-upper-c)">
      <path d="{f_path}" fill="url(#steel-bright-c)"/>
    </g>
    <!-- Subtle aerospace panel/hinge lines (visible at 256-512 px, clean at 16 px) -->
    <g>
      {f_details}
    </g>
    <!-- Subtle warm sunset bounce highlight along starboard trailing edge -->
    <path d="{f_trail}" fill="none" stroke="#F8C87A" stroke-width="2.4" stroke-linecap="round" opacity="0.68"/>
    <!-- Dark cockpit canopy teardrop + specular frame glint -->
    <path d="{f_canopy}" fill="#1A2432" opacity="0.88"/>
    <line x1="{0.052*scale:.1f}" y1="{-0.005*scale:.1f}" x2="{-0.036*scale:.1f}" y2="{-0.005*scale:.1f}" stroke="#DCE8F4" stroke-width="1.8" stroke-linecap="round" opacity="0.65"/>
    <!-- Crisp dark outer keyline -->
    <path d="{f_path}" fill="none" stroke="#0A0E16" stroke-width="2.6" stroke-linejoin="round" opacity="0.58"/>
  </g>
</svg>
'''


def rasterize_svg(svg_text: str, master_px: int = MASTER_RENDER_PX) -> Image.Image:
    """Rasterize an SVG string to an 8-bit RGBA Pillow Image at ``master_px``."""
    with tempfile.TemporaryDirectory() as tmp:
        svg_path = Path(tmp) / "icon.svg"
        png_path = Path(tmp) / "icon.png"
        svg_path.write_text(svg_text, encoding="utf-8")

        if shutil.which("rsvg-convert"):
            subprocess.run(
                ["rsvg-convert", "-w", str(master_px), "-h", str(master_px), str(svg_path), "-o", str(png_path)],
                check=True,
            )
            return Image.open(png_path).convert("RGBA")

        if shutil.which("magick"):
            density = int(round(96 * master_px / 512))
            subprocess.run(
                [
                    "magick",
                    "-background", "none",
                    "-density", str(density),
                    str(svg_path),
                    "-resize", f"{master_px}x{master_px}",
                    "-depth", "8",
                    f"PNG32:{png_path}",
                ],
                check=True,
            )
            return Image.open(png_path).convert("RGBA")

        try:
            import cairosvg  # type: ignore
            cairosvg.svg2png(
                bytestring=svg_text.encode("utf-8"),
                write_to=str(png_path),
                output_width=master_px,
                output_height=master_px,
            )
            return Image.open(png_path).convert("RGBA")
        except ImportError as exc:
            raise RuntimeError(
                "Need rsvg-convert, ImageMagick (`magick`), or cairosvg to rasterize icon SVG."
            ) from exc


def downsample_premul(img: Image.Image, size: int) -> Image.Image:
    """Premultiplied-alpha Lanczos downsample for crisp, halo-free small icons."""
    if img.size == (size, size):
        return img.copy()
    arr = np.asarray(img, dtype=np.float32) / 255.0
    alpha = arr[..., 3:4]
    rgb_pre = arr[..., :3] * alpha
    out = np.zeros((size, size, 4), dtype=np.float32)
    for c in range(3):
        ch = Image.fromarray(rgb_pre[..., c], mode="F").resize((size, size), Image.LANCZOS)
        out[..., c] = np.asarray(ch, dtype=np.float32)
    ch_a = Image.fromarray(alpha[..., 0], mode="F").resize((size, size), Image.LANCZOS)
    out[..., 3] = np.clip(np.asarray(ch_a, dtype=np.float32), 0.0, 1.0)
    mask = out[..., 3] > 1e-4
    safe_a = np.where(mask, out[..., 3], 1.0)
    for c in range(3):
        out[..., c] = np.where(mask, np.clip(out[..., c] / safe_a, 0.0, 1.0), 0.0)
    return Image.fromarray((np.clip(out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), mode="RGBA")


def _load_ui_font(bold: bool, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/google-noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/google-noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
        ]
    )
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _draw_mock_app_icon(size: int, kind: str) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = max(2, size // 5)
    pad = max(1, size // 12)
    if kind == "term":
        d.rounded_rectangle([pad, pad, size - pad - 1, size - pad - 1], radius=r, fill=(36, 40, 48, 255), outline=(90, 98, 112, 255))
        m = size // 3
        d.line([(m - 2, m), (m + 3, size // 2), (m - 2, size - m)], fill=(120, 210, 140, 255), width=max(1, size // 14))
    elif kind == "files":
        d.rounded_rectangle([pad, pad + size // 8, size - pad - 1, size - pad - 1], radius=r, fill=(68, 136, 206, 255))
        d.rounded_rectangle([pad, pad, size // 2, pad + size // 4], radius=max(1, r // 2), fill=(95, 162, 228, 255))
    elif kind == "web":
        d.ellipse([pad, pad, size - pad - 1, size - pad - 1], fill=(56, 118, 184, 255), outline=(140, 195, 240, 255))
        d.ellipse([size // 4, pad + 1, size - size // 4, size - pad - 2], outline=(215, 236, 252, 200))
    elif kind == "code":
        d.rounded_rectangle([pad, pad, size - pad - 1, size - pad - 1], radius=r, fill=(44, 66, 98, 255))
        d.rectangle([pad + size // 5, size // 3, size - pad - size // 5, size // 3 + max(2, size // 12)], fill=(195, 215, 235, 255))
        d.rectangle([pad + size // 5, size // 2 + 2, size - pad - size // 3, size // 2 + 2 + max(2, size // 12)], fill=(130, 175, 215, 255))
    return im


def generate_comparison_sheet(out_path: Path = SHEET_OUT) -> None:
    """Render the 3-variant comparison sheet (1240x990, <= 1280 px)."""
    variants = [
        ("A", "Variant A - Dusk Medallion", variant_a_dusk_medallion()),
        ("B", "Variant B - Climbing Tile", variant_b_climbing_tile()),
        ("C", "Variant C - Gunsight Emblem", variant_c_gunsight_emblem()),
    ]
    masters = {key: (label, rasterize_svg(svg_text, MASTER_RENDER_PX)) for key, label, svg_text in variants}
    winner = "C"

    w, h = 1240, 990
    sheet = Image.new("RGB", (w, h), (22, 25, 31))
    draw = ImageDraw.Draw(sheet)

    font_title = ImageFont.truetype(str(FONT_TITLE), 28) if FONT_TITLE.is_file() else _load_ui_font(True, 26)
    font_h = _load_ui_font(True, 16)
    font_b = _load_ui_font(True, 13)
    font_s = _load_ui_font(False, 13)

    draw.text((26, 16), "IRON SKIES  -  GAME ICON VARIANTS", font=font_title, fill=(232, 236, 224))
    draw.text(
        (26, 52),
        "Standalone SVG masters rasterised at 256, 64, 32 and 16 px on dark (#181B22) and light (#ECEFF4) surfaces, plus mock taskbars.",
        font=font_s,
        fill=(168, 176, 188),
    )

    col_w = 386
    gap = 18
    x_starts = [24 + i * (col_w + gap) for i in range(3)]
    keys = list(masters.keys())

    for idx, key in enumerate(keys):
        label, master = masters[key]
        x0 = x_starts[idx]
        is_win = key == winner
        border = (218, 162, 82) if is_win else (62, 68, 80)
        draw.rounded_rectangle([x0, 82, x0 + col_w, 774], radius=12, fill=(30, 34, 42), outline=border, width=2 if is_win else 1)
        draw.text((x0 + 16, 92), label, font=font_h, fill=(244, 222, 178) if is_win else (220, 226, 234))
        if is_win:
            draw.rounded_rectangle([x0 + col_w - 94, 90, x0 + col_w - 14, 114], radius=5, fill=(198, 140, 64))
            draw.text((x0 + col_w - 84, 94), "SELECTED", font=font_b, fill=(16, 20, 28))

        ic256 = downsample_premul(master, 256)
        sx = x0 + 294

        # Dark panel
        dark_y, panel_h = 124, 310
        draw.rounded_rectangle([x0 + 12, dark_y, x0 + col_w - 12, dark_y + panel_h], radius=8, fill=(24, 27, 34))
        draw.text((x0 + 22, dark_y + 8), "Dark surface (#181B22)", font=font_s, fill=(140, 148, 162))
        sheet.paste(ic256, (x0 + 22, dark_y + 36), ic256)
        sy = dark_y + 42
        for sz in (64, 32, 16):
            ic = downsample_premul(master, sz)
            sheet.paste(ic, (sx, sy), ic)
            lbl_x = sx + sz + 8 if sz < 64 else sx + 22
            lbl_y = sy + sz + 4 if sz == 64 else sy + max(0, (sz - 16) // 2)
            draw.text((lbl_x, lbl_y), f"{sz}", font=font_s, fill=(154, 162, 174))
            sy += sz + (34 if sz == 64 else 24)

        # Light panel
        light_y = dark_y + panel_h + 14
        draw.rounded_rectangle([x0 + 12, light_y, x0 + col_w - 12, light_y + panel_h], radius=8, fill=(236, 239, 244))
        draw.text((x0 + 22, light_y + 8), "Light surface (#ECEFF4)", font=font_s, fill=(75, 82, 95))
        sheet.paste(ic256, (x0 + 22, light_y + 36), ic256)
        sy = light_y + 42
        for sz in (64, 32, 16):
            ic = downsample_premul(master, sz)
            sheet.paste(ic, (sx, sy), ic)
            lbl_x = sx + sz + 8 if sz < 64 else sx + 22
            lbl_y = sy + sz + 4 if sz == 64 else sy + max(0, (sz - 16) // 2)
            draw.text((lbl_x, lbl_y), f"{sz}", font=font_s, fill=(80, 88, 102))
            sy += sz + (34 if sz == 64 else 24)

    # Mock taskbar / dock comparison strip
    bar_y = 792
    draw.rounded_rectangle([24, bar_y, w - 24, h - 18], radius=12, fill=(30, 34, 42), outline=(62, 68, 80))
    draw.text((40, bar_y + 10), "Mock Taskbar / Dock Comparison (32 px dock, 24 px taskbar & 16 px titlebar)", font=font_h, fill=(232, 236, 224))

    dock_y = bar_y + 42
    draw.rounded_rectangle([40, dock_y, w - 40, dock_y + 54], radius=10, fill=(20, 23, 29), outline=(55, 62, 74))
    draw.text((54, dock_y + 18), "Dark Dock (32 px)", font=font_s, fill=(145, 155, 170))
    cx = 216
    for key in keys:
        _, master = masters[key]
        for nb in ("files", "term"):
            ni = _draw_mock_app_icon(32, nb)
            sheet.paste(ni, (cx, dock_y + 11), ni)
            cx += 44
        ic32 = downsample_premul(master, 32)
        draw.rounded_rectangle([cx - 5, dock_y + 6, cx + 37, dock_y + 48], radius=6, fill=(44, 52, 66))
        sheet.paste(ic32, (cx, dock_y + 11), ic32)
        draw.rectangle([cx + 6, dock_y + 46, cx + 26, dock_y + 49], fill=(238, 178, 92))
        draw.text((cx + 43, dock_y + 18), key, font=font_h, fill=(244, 222, 178) if key == winner else (196, 204, 214))
        cx += 74
        for nb in ("web", "code"):
            ni = _draw_mock_app_icon(32, nb)
            sheet.paste(ni, (cx, dock_y + 11), ni)
            cx += 44
        cx += 26

    bar2_y = dock_y + 66
    draw.rounded_rectangle([40, bar2_y, w - 40, bar2_y + 48], radius=8, fill=(236, 239, 244), outline=(195, 202, 212))
    draw.text((54, bar2_y + 15), "Light / Titlebar (24 / 16 px)", font=font_s, fill=(65, 72, 85))
    cx = 248
    for key in keys:
        _, master = masters[key]
        ic24 = downsample_premul(master, 24)
        ic16 = downsample_premul(master, 16)
        draw.rounded_rectangle([cx - 6, bar2_y + 8, cx + 124, bar2_y + 40], radius=6, fill=(220, 226, 236), outline=(182, 190, 204))
        sheet.paste(ic24, (cx, bar2_y + 12), ic24)
        draw.text((cx + 30, bar2_y + 15), f"Iron Skies ({key})", font=font_s, fill=(28, 34, 44))

        tx = cx + 136
        draw.rounded_rectangle([tx, bar2_y + 11, tx + 136, bar2_y + 37], radius=5, fill=(38, 42, 50))
        sheet.paste(ic16, (tx + 7, bar2_y + 16), ic16)
        draw.text((tx + 28, bar2_y + 15), f"Iron Skies ({key})", font=font_s, fill=(225, 230, 236))
        cx += 314

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, optimize=True)
    print(f"wrote {out_path.relative_to(ROOT)} {sheet.size[0]}x{sheet.size[1]}")


def generate_icons(out_dir: Path = ICON_DIR) -> None:
    """Write the canonical SVG master, all PNG sizes and the Windows .ico."""
    out_dir.mkdir(parents=True, exist_ok=True)
    svg_text = variant_c_gunsight_emblem()
    svg_path = out_dir / "iron-skies.svg"
    svg_path.write_text(svg_text, encoding="utf-8")
    print(f"wrote {svg_path.relative_to(ROOT)}")

    master = rasterize_svg(svg_text, MASTER_RENDER_PX)
    rasters: dict[int, Image.Image] = {}
    for size in PNG_SIZES:
        img = downsample_premul(master, size)
        rasters[size] = img
        png_path = out_dir / f"iron-skies-{size}.png"
        img.save(png_path, format="PNG", optimize=True)
        print(f"wrote {png_path.relative_to(ROOT)} {size}x{size}")

    ico_path = out_dir / "iron-skies.ico"
    ico_frames = [rasters[s] for s in sorted(ICO_SIZES, reverse=True)]
    ico_frames[0].save(ico_path, format="ICO", append_images=ico_frames[1:])
    print(f"wrote {ico_path.relative_to(ROOT)} ({','.join(str(s) for s in ICO_SIZES)} px)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the Iron Skies game icon set.")
    parser.add_argument("--sheet", action="store_true", help="Also write docs/media/icon/icon-variants.png")
    args = parser.parse_args()
    generate_icons()
    if args.sheet:
        generate_comparison_sheet()


if __name__ == "__main__":
    main()
