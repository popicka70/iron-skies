"""RAF Mk II* reflector sight (Stores Ref 8B/2361): engraving, scales and leather pad.

Shared by the Spitfire Mk IX and Mk IIa builders and their dial atlases. No bpy: the painters need
Pillow (system Python), the shapes return plain vertices, faces and UV fractions for `create_card`.
Layout and scale angles are measured on the FOF "Hud and windscreen" photo.
Frame: the cockpit builder frame (+x pilot's right, +y forward, +z up).
"""

from __future__ import annotations

import math
import random

AXIS_Y = 0.506                    # sight axis; the pilot looks along +y
CARD_GAP = 0.0004                 # a card stands this far proud of its casting
SCALE_HALF_ANGLE = math.radians(75)

# (radius, z) of the lower and upper edge of each surface that carries lettering.
NECK = ((0.042, 0.6272), (0.042, 0.6468))  # the crash pad hides everything above, seen from the seat
NECK_HALF_ANGLE = math.radians(46)
RANGE_CONE = ((0.0420, 0.5945), (0.0362, 0.6065))
BASE_BAND = ((0.0380, 0.5560), (0.0380, 0.5670))

# Angle from the pilot's side in degrees, + to starboard (right).
RANGE_MARKS = ((-46, "1.5"), (-34, "2"), (-11, "3"), (6, "4"), (18, "5"), (29, "6"))
RANGE_RED_MARK = 41
BASE_MARKS = ((-49, "100"), (-31, "80"), (-13, "60"), (12, "40"))

PAD_CENTRE = (0.0, 0.450, 0.670)
PAD_SIZE = (0.112, 0.024, 0.036)
PAD_EDGE = 0.007
PAD_WRAP = math.radians(40)         # how far the leather follows the rounded edge; more stretches the corners > 10 %


def _slant(edges) -> float:
    (r0, z0), (r1, z1) = edges
    return math.hypot(r1 - r0, z1 - z0)


def _arc(edges, half_angle: float) -> float:
    return (edges[0][0] + edges[1][0]) * half_angle


_SCALE_WIDTH = _arc(RANGE_CONE, SCALE_HALF_ANGLE)
_SCALE_HEIGHT = _slant(RANGE_CONE) + _slant(BASE_BAND)
RANGE_SHARE = _slant(RANGE_CONE) / _SCALE_HEIGHT  # upper part of the "SightScales" tile

def _pad_span(axis: int) -> float:
    """Length of leather across the pad, measured along the surface."""
    return PAD_SIZE[axis] - 2 * PAD_EDGE + 2 * (PAD_EDGE + CARD_GAP) * PAD_WRAP


ASPECTS = {
    "Sight": _arc(NECK, NECK_HALF_ANGLE) / _slant(NECK),
    "SightScales": _SCALE_WIDTH / _SCALE_HEIGHT,
    "SightPad": _pad_span(0) / _pad_span(2),
}


def arc_card(edges, half_angle: float, v_range=(0.0, 1.0), n: int = 24):
    """Lettered strip round the pilot's side of a cylinder or cone: (vertices, faces, uv fractions)."""
    verts, uvs = [], []
    for (radius, z), v in zip(edges, v_range):
        for i in range(n + 1):
            a = half_angle * (2 * i / n - 1)
            r = radius + CARD_GAP
            verts.append((r * math.sin(a), AXIS_Y - r * math.cos(a), z))
            uvs.append((i / n, v))
    return verts, [(i, i + 1, i + n + 2, i + n + 1) for i in range(n)], uvs


def cone(edges, n: int = 48):
    """Closed casting under a card: (vertices, faces)."""
    verts = [(r * math.cos(math.tau * i / n), AXIS_Y + r * math.sin(math.tau * i / n), z)
             for r, z in edges for i in range(n)]
    sides = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return verts, [*sides, tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]


def pad_card(nx: int = 28, nz: int = 12, roll: int = 4):
    """Leather front of the crash pad, following its rounded edge: (vertices, faces, uv fractions)."""
    cx, cy, cz = PAD_CENTRE
    radius = PAD_EDGE + CARD_GAP
    flat = (PAD_SIZE[0] / 2 - PAD_EDGE, PAD_SIZE[2] / 2 - PAD_EDGE)

    def samples(half: float, n: int) -> list[tuple[float, float]]:
        """(position on the flat front, signed roll angle round the edge)"""
        angles = [PAD_WRAP * k / roll for k in range(1, roll + 1)]
        return ([(-half, -a) for a in reversed(angles)] + [(half * (2 * i / n - 1), 0.0) for i in range(n + 1)]
                + [(half, a) for a in angles])

    xs, zs = samples(flat[0], nx), samples(flat[1], nz)
    verts, uvs = [], []
    for z, az in zs:
        for x, ax in xs:
            # Both angles at once (a corner) tilt towards the corner, by the larger one.
            tilt, length = max(abs(ax), abs(az)), math.hypot(ax, az) or 1.0
            out = radius * math.sin(tilt)
            verts.append((cx + x + out * ax / length, cy - PAD_SIZE[1] / 2 - CARD_GAP + radius * (1 - math.cos(tilt)),
                          cz + z + out * az / length))
            arc = radius * tilt / length
            uvs.append((0.5 + (x + arc * ax) / _pad_span(0), 0.5 + (z + arc * az) / _pad_span(2)))
    w = len(xs)
    faces = [(j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i)
             for j in range(len(zs) - 1) for i in range(w - 1)]
    return verts, faces, uvs


# --------------------------------------------------------------------------- painters (Pillow)

BLACK = (30, 28, 26)  # reads like the bakelite casting around the card
INK = (226, 222, 206)
RED = (196, 46, 40)
EDGE_LEATHER = (50, 40, 35)  # the plain CockpitLeather around the card


def _text(draw, xy, text, size, fill=INK):
    from PIL import ImageFont

    draw.text(xy, text, font=ImageFont.load_default(size=size), fill=fill, anchor="mm")


def _canvas(w: int, h: int):
    from PIL import Image, ImageDraw

    tile = Image.new("RGB", (w, h), BLACK)
    return tile, ImageDraw.Draw(tile)


def paint_engraving(w: int, h: int, lines):
    from PIL import ImageFont

    tile, draw = _canvas(w, h)
    step = h / (len(lines) + 0.4)
    for i, line in enumerate(lines):
        size = int(step * 0.92)
        while size > 8 and draw.textlength(line, font=ImageFont.load_default(size=size)) > 0.94 * w:
            size -= 1
        _text(draw, (w / 2, step * (i + 0.7)), line.rstrip("*"), size)
        if line.endswith("*"):  # the font's own asterisk is too small to read
            end = w / 2 + draw.textlength(line.rstrip("*"), font=ImageFont.load_default(size=size)) / 2
            _text(draw, (end + 0.30 * size, step * (i + 0.7) - 0.10 * size), "*", int(1.7 * size))
    return tile


def paint_scales(w: int, h: int):
    """Upper part: range scale with ticks at the outer edge and a red mark; lower part: base scale."""
    tile, draw = _canvas(w, h)
    split = RANGE_SHARE * h
    half = math.degrees(SCALE_HALF_ANGLE)

    def x_at(deg: float) -> float:
        return w * (0.5 + 0.5 * deg / half)

    stroke = max(3, round(w * 0.009))
    for deg, label in RANGE_MARKS:
        draw.line((x_at(deg), 0.58 * split, x_at(deg), 0.97 * split), fill=INK, width=stroke)
        _text(draw, (x_at(deg), 0.30 * split), label, int(0.50 * split))
    draw.line((x_at(RANGE_RED_MARK), 0.10 * split, x_at(RANGE_RED_MARK), 0.97 * split), fill=RED, width=stroke + 2)
    for deg, label in BASE_MARKS:
        _text(draw, (x_at(deg), split + 0.52 * (h - split)), label, int(0.56 * (h - split)))
    return tile


def paint_leather(w: int, h: int, seed: int = 2361):
    """Old crackled leather: uneven islands about 3 mm wide between bent cracks of varying depth."""
    import numpy as np
    from PIL import Image

    rng = random.Random(seed)
    mm = w / (PAD_SIZE[0] * 1000)
    cell = 2.9 * mm
    noise = np.random.default_rng(seed)

    def smooth_noise(size_mm: float):
        """Bilinear value noise, about -1 .. 1, with features of the given size."""
        gh, gw = int(h / (size_mm * mm)) + 2, int(w / (size_mm * mm)) + 2
        grid = Image.fromarray(noise.uniform(-1, 1, (gh, gw)).astype(np.float32))
        return np.asarray(grid.resize((w, h), Image.BICUBIC))

    points = [((i + rng.uniform(0.08, 0.92)) * cell, (j + rng.uniform(0.08, 0.92)) * cell)
              for j in range(-1, int(h / cell) + 2) for i in range(-1, int(w / cell) + 2)]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xx = xx + mm * (0.75 * smooth_noise(2.2) + 0.30 * smooth_noise(0.8))
    yy = yy + mm * (0.75 * smooth_noise(2.2) + 0.30 * smooth_noise(0.8))
    first = np.full((h, w), 1e9, np.float32)
    second = first.copy()
    owner = np.zeros((h, w), np.int32)
    for k, (px, py) in enumerate(points):
        d = np.hypot(xx - px, yy - py)
        nearer = d < first
        second = np.where(nearer, first, np.minimum(second, d))
        owner[nearer] = k
        first = np.where(nearer, d, first)
    crack = np.clip((second - first) / ((0.85 + 0.45 * smooth_noise(6.0)) * mm), 0.0, 1.0)
    crack = crack * crack * (3 - 2 * crack)
    crack = 1.0 - (1.0 - crack) * np.clip(0.80 + 0.45 * smooth_noise(4.0), 0.25, 1.0)
    tone = np.array([rng.uniform(0.92, 1.08) for _ in points], np.float32)[owner]
    dome = 1.0 - 0.16 * np.clip(first / cell, 0, 1)
    light = np.array((74, 62, 55), np.float32)
    dark = np.array((24, 19, 17), np.float32)
    grain = 1.0 + 0.10 * smooth_noise(0.5) + 0.10 * smooth_noise(12.0)
    rgb = dark + (light - dark) * (crack * tone * dome * grain)[..., None]
    # Worn smooth towards the rolled edge, where the plain leather of the block takes over.
    row, col = np.mgrid[0:h, 0:w].astype(np.float32)
    edge = np.minimum(np.minimum(col, w - 1 - col), np.minimum(row, h - 1 - row)) / (3.5 * mm)
    fade = np.clip(edge + 0.25 * smooth_noise(3.0), 0.0, 1.0)[..., None]
    rgb = EDGE_LEATHER + (rgb - EDGE_LEATHER) * fade
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))


def paint(key: str, w: int, h: int, lines):
    if key == "Sight":
        return paint_engraving(w, h, lines)
    return paint_scales(w, h) if key == "SightScales" else paint_leather(w, h)
