#!/usr/bin/env python3
"""Generate the Iron Skies startup/loading artwork.

Writes ``game/assets/ui/splash.png`` (1920x1080): a dusk sky over dark
ridgelines, a three-ship fighter formation and the title set in Black Ops One
(SIL OFL 1.1, ``game/assets/fonts``). Everything is drawn here: no photos, no
third-party imagery. Deterministic (fixed seed), so the PNG is reproducible.

Used by ``project.godot`` (``application/boot_splash/image``) and by the
loading screen (``game/scripts/LoadingScreen.cs``).

Run from the repository root: python3 tools/textures/gen_splash.py
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
FONT = ROOT / "game" / "assets" / "fonts" / "BlackOpsOne-Regular.ttf"
OUT = ROOT / "game" / "assets" / "ui" / "splash.png"

W, H = 1920, 1080
HORIZON = 0.70  # fraction of the height where the sky meets the far ridge


def lerp(a, b, t):
    return a + (b - a) * t


def sky(rng: np.random.Generator) -> np.ndarray:
    """Vertical dusk gradient with a low sun glow, as float RGB 0..1."""
    y = np.linspace(0.0, 1.0, H)[:, None]
    x = np.linspace(0.0, 1.0, W)[None, :]
    stops = [  # (y, rgb)
        (0.00, (0.035, 0.055, 0.085)),
        (0.35, (0.085, 0.125, 0.175)),
        (0.55, (0.300, 0.270, 0.260)),
        (0.66, (0.760, 0.470, 0.250)),
        (0.72, (0.930, 0.640, 0.330)),
    ]
    img = np.zeros((H, W, 3))
    for c in range(3):
        img[..., c] = np.interp(y[:, 0], [s[0] for s in stops], [s[1][c] for s in stops])[:, None]

    # Sun glow low on the right of centre.
    sx, sy = 0.66, HORIZON - 0.015
    d = np.sqrt(((x - sx) * W / H) ** 2 + (y - sy) ** 2)
    glow = np.exp(-(d / 0.09) ** 2) * 0.55 + np.exp(-(d / 0.32) ** 2) * 0.28
    img += glow[..., None] * np.array([1.0, 0.72, 0.42])

    # Thin cloud streaks: blurred noise stretched horizontally.
    noise = rng.random((H // 24, W // 4))
    clouds = Image.fromarray((noise * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
    clouds = clouds.filter(ImageFilter.GaussianBlur(radius=14))
    c = np.asarray(clouds, dtype=np.float64) / 255.0
    band = np.exp(-((y - 0.50) / 0.13) ** 2)
    streak = np.clip((c - 0.52) * 4.0, 0.0, 1.0) * band
    lit = np.array([0.95, 0.62, 0.38]) * (0.35 + glow[..., None])
    img = img * (1 - streak[..., None] * 0.55) + lit * streak[..., None] * 0.55
    return img


def ridge(rng: np.random.Generator, base: float, amp: float, rough: int) -> np.ndarray:
    """A ridgeline height profile (pixels from the top) built from octaves."""
    xs = np.arange(W)
    h = np.zeros(W)
    for octave in range(rough):
        freq = (2 ** octave) / W * 3.0
        phase = rng.random() * math.tau
        h += np.sin(xs * freq * math.tau + phase) * amp / (2.6 ** octave)
    return base * H + h


def draw_ridges(img: Image.Image, rng: np.random.Generator) -> None:
    layers = [  # base, amplitude, roughness, colour
        (HORIZON + 0.005, 8, 4, (58, 50, 52)),
        (HORIZON + 0.045, 16, 4, (36, 34, 40)),
        (HORIZON + 0.105, 24, 4, (21, 22, 28)),
        (HORIZON + 0.190, 30, 3, (11, 13, 17)),
    ]
    draw = ImageDraw.Draw(img)
    for base, amp, rough, colour in layers:
        profile = ridge(rng, base, amp, rough)
        poly = [(0, H)] + [(x, float(profile[x])) for x in range(0, W, 4)] + [(W, H)]
        draw.polygon(poly, fill=colour)


def fighter(size: float) -> list[list[tuple[float, float]]]:
    """Plan-form polygons of a generic single-engine fighter (nose = +x)."""
    def ellipse(cx, cy, rx, ry, n=48):
        return [(cx + rx * math.cos(t), cy + ry * math.sin(t))
                for t in np.linspace(0, math.tau, n, endpoint=False)]

    s = size
    # Elliptical wing: span along y, a short chord along x (leading edge
    # fuller than the trailing edge).
    wing = [(0.10 * s + 0.085 * s * math.cos(t) * (1 if math.cos(t) > 0 else 0.7),
             0.56 * s * math.sin(t))
            for t in np.linspace(0, math.tau, 96, endpoint=False)]
    fuselage = ellipse(0.0, 0.0, 0.46 * s, 0.045 * s)
    tail = ellipse(-0.38 * s, 0.0, 0.045 * s, 0.17 * s)
    fin = ellipse(-0.36 * s, 0.0, 0.07 * s, 0.012 * s)
    spinner = ellipse(0.46 * s, 0.0, 0.025 * s, 0.025 * s, 16)
    return [wing, fuselage, tail, fin, spinner]


def draw_formation(img: Image.Image) -> None:
    scale = 3  # supersample the silhouettes for clean edges
    layer = Image.new("L", (W * scale, H * scale), 0)
    draw = ImageDraw.Draw(layer)
    heading = math.radians(-11)  # climbing towards the sun, below the title
    ships = [  # centre (fraction), size (px): a vic, leader ahead
        (0.330, 0.480, 150),
        (0.255, 0.535, 128),
        (0.280, 0.420, 124),
    ]
    for fx, fy, size in ships:
        cx, cy = fx * W * scale, fy * H * scale
        for poly in fighter(size * scale):
            pts = []
            for px, py in poly:
                # Foreshorten the plan view a little so it reads as seen from below.
                py *= 0.62
                rx = px * math.cos(heading) - py * math.sin(heading)
                ry = px * math.sin(heading) + py * math.cos(heading)
                pts.append((cx + rx, cy + ry))
            draw.polygon(pts, fill=255)
    layer = layer.resize((W, H), Image.LANCZOS)
    ink = Image.new("RGB", (W, H), (10, 12, 16))
    img.paste(ink, (0, 0), layer)


def draw_title(img: Image.Image) -> None:
    draw = ImageDraw.Draw(img)
    title = ImageFont.truetype(str(FONT), 168)
    sub = ImageFont.truetype(str(FONT), 30)
    text = "IRON SKIES"

    # Letter-spaced title, centred.
    spacing = 14
    widths = [draw.textlength(ch, font=title) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = (W - total) / 2
    y = H * 0.17

    shadow = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(shadow)
    cx = x
    for ch, w in zip(text, widths):
        sd.text((cx + 4, y + 6), ch, font=title, fill=200)
        cx += w + spacing
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=10))
    img.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), shadow)

    cx = x
    for ch, w in zip(text, widths):
        draw.text((cx, y), ch, font=title, fill=(232, 236, 224))
        cx += w + spacing

    # Rule and subtitle.
    rule_y = y + 200
    draw.rectangle([W / 2 - 330, rule_y, W / 2 + 330, rule_y + 2], fill=(196, 150, 92))
    label = "WW2 COMBAT FLIGHT SIMULATOR"
    sp = 6
    lw = [draw.textlength(ch, font=sub) for ch in label]
    lt = sum(lw) + sp * (len(label) - 1)
    lx = (W - lt) / 2
    for ch, w in zip(label, lw):
        draw.text((lx, rule_y + 22), ch, font=sub, fill=(176, 186, 170))
        lx += w + sp


def finish(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    a = np.asarray(img, dtype=np.float64) / 255.0
    y = np.linspace(-1, 1, H)[:, None]
    x = np.linspace(-1, 1, W)[None, :]
    vignette = 1.0 - 0.38 * np.clip((x ** 2 * 0.55 + y ** 2 * 0.9), 0, 1.4) ** 1.4
    a *= vignette[..., None]
    a += (rng.random((H, W, 1)) - 0.5) * 0.025  # fine grain against banding
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def main() -> None:
    rng = np.random.default_rng(1944)
    base = Image.fromarray((np.clip(sky(rng), 0, 1) * 255).astype(np.uint8))
    draw_formation(base)
    draw_ridges(base, rng)
    draw_title(base)
    out = finish(base, rng)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.save(OUT, optimize=True)
    print(f"wrote {OUT.relative_to(ROOT)} {out.size[0]}x{out.size[1]}")


if __name__ == "__main__":
    main()
