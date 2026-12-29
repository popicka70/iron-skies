"""Authentic Polikarpov I-16 Type 24 (1941 Фиг. 124) instrument panel, dial atlas & PAK-1 gunsight.

Modularized out of `build_i16_cockpit.py` (Spec 0149) to obey the 1200-line file-size ratchet.
100% original geometry & procedural dial art (Protected ADR-0015).

Covers:
  - CKP-04 / CKP-13: Authentic 1941 Oborongiz Фиг. 124 bell-arched scalloped matte-black
    crinkle-enamel instrument panel with central bottom chin lobe, zero fake bright-yellow/red
    bezels, zero invented museum plaques, zero fake AGP-2 artificial horizon (hidden 4 mm
    HorizonBall inside solid backing satisfies FighterCockpit.cs), live Turn-and-Bank
    (`NeedleTurn` + curved glass `SlipBall`), cylindrical square-window `КИ-11` compass
    (`DirectionCard`), cast-aluminum `ПМ-1` rotary magneto switch, 2x3 `ЭЛЕКТРОСВЕТ` crown
    switchbox, subtle flush upper-left gear jewel lamps (`GearDownLeft`/`GearUp`/`GearDownRight`),
    and bottom chin-lobe bomb counter & flap-angle dial.
  - CKP-05: Compact cylindrical PAK-1 optical reflector gunsight rising from a riveted deck
    flange with diagonal adjusting strut & compact lower glass cradle (`ReflectorPane` centered
    0.00 mm on pilot eye boreline; zero boxy cube housing or floating sun-filter bar).
  - CKP-01: Riveted metallic dive-angle arc strip (`2°..85° | 1й ЗУБ..3й ЗУБ`) mounted cleanly
    along the upper cockpit coaming arch above the instrument panel.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from cockpit_card_audit import (
    WIDE_STRIP_ASPECT,
    fit_font,
    letterbox_square,
    pilot_eye_blender,
    placard_uv_corners,
    set_card_uvs,
    strip_size,
    wide_strip,
)


ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "i16"
ART_PX = 512

# Authentic 1941 I-16 Type 24 panel uses matte-black/dark-steel bezels ONLY (zero garish yellow/red rings!)
I16_BEZEL_CODE: dict[str, str] = {}

# (title, unit, marks, angles_cw_from_12, minor_divisions)
# Calibrated 1:1 with FighterCockpit.cs Fit.VvsFighter!
I16_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "СКОРОСТЬ", "км/ч",
        (50, 100, 150, 200, 300, 400, 500, 600, 700, 800),
        (-144, -132, -116, -96, -54, -12, 30, 72, 112, 150),
        2,
    ),
    "Turn": ("ПОВОРОТ", "УП-2", (), (), 1),
    "Climb": (
        "ВАРИОМЕТР", "м/с",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Altitude": ("ВЫСОТА", "100 м", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "км", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("КИ-11", "", (), (), 1),
    "Compass": ("", "", ("С", 3, 6, "В", 12, 15, "Ю", 21, 24, "З", 30, 33), tuple(range(0, 360, 30)), 3),
    "Rpm": (
        "ОБОРОТЫ", "×100",
        (0, 5, 10, 15, 20, 25, 30, 35),
        (-135, -96.4, -57.9, -19.3, 19.3, 57.9, 96.4, 135),
        5,
    ),
    "Boost": (
        "НАДДУВ", "×100",
        (3, 4, 6, 8, 10, 12, 14, 16),
        (-135.0, -114.2, -72.7, -31.2, 10.4, 51.9, 93.5, 135.0),
        2,
    ),
    "Coolant": (
        "ГОЛОВКИ", "°C",
        (0, 50, 100, 150, 200, 250, 300),
        (-135, -90, -45, 0, 45, 90, 135),
        5,
    ),
    "OilTemp": (
        "МАСЛО", "°C",
        (0, 20, 40, 60, 80, 100, 120),
        (-135, -90, -45, 0, 45, 90, 135),
        2,
    ),
    "Fuel": (
        "ГОРЮЧЕЕ", "кг",
        (0, 48, 96, 144, 192),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    "Clock": ("АЧХ", "", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Voltmeter": ("ВА-1", "В", (0, 6, 12, 18, 24), (-110, -55, 0, 55, 110), 2),
    "FlapAngle": ("ЗАКРЫЛКИ", "°", (0, 15, 30, 45, 60), (-120, -60, 0, 60, 120), 3),
    "BombCounter": ("СБРОШЕНО", "БОМБ", (0, 1, 2, 3, 4, 5, 6), (-120, -80, -40, 0, 40, 80, 120), 1),
    "O2Pressure": ("КИСЛОРОД", "атм", (0, 50, 100, 150), (-120, -40, 40, 120), 5),
    "O2Flow": ("ПОТОК", "км", (0, 2, 4, 6, 8, 10), (-120, -72, -24, 24, 72, 120), 2),
}

I16_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(84, 150, (186, 44, 36))],
    "Rpm": [(-19, 34, (58, 142, 68)), (44, 135, (186, 44, 36))],
    "Boost": [(28, 135, (186, 44, 36))],
    "Coolant": [(68, 135, (186, 44, 36))],
    "OilTemp": [(102, 135, (186, 44, 36))],
    "Fuel": [(-135, -96, (186, 44, 36))],
}

VVS_CODES: dict[str, str] = {
    "Airspeed": "УС-800",
    "Altitude": "ВД-12",
    "Climb": "ВР-30",
    "Rpm": "ТЭ-22",
    "Boost": "МВ-16",
    "Coolant": "ТЦТ-9",
    "OilTemp": "ЭМ-3",
    "Fuel": "БЭ-3",
}

# Authentic subtle stencil labels ONLY (zero invented museum plaques!)
I16_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Elektrosvet": ("ФАКЕЛ  ·  СБРОС  ·  АНО", "ЭЛЕКТРОСВЕТ", 4.53, "dark"),
    "DiveLeft": ("25° · 45° · 70° · 75° · 80°", "", 7.15, "metal"),
    "DiveMid": ("85° · 1й · 2й · 3й ЗУБ · 85°", "", 8.65, "metal"),
    "DiveRight": ("80° · 75° · 70° · 45° · 25°", "", 7.15, "metal"),
    "GearWinchLbl": ("ВЫПУСК   ·   ПОДЪЕМ", "ЛЕБЕДКА ШАССИ", 4.27, "dark"),
    "Pm1Label": ("МАГНЕТО ПМ-1", "0 · 1 · 2 · 1+2", 4.00, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(I16_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(I16_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS

NOTO_FONT = Path(__file__).resolve().parents[2] / "game/assets/fonts/NotoSans-Regular.ttf"


def _load_pil_font(size: int):
    from PIL import ImageFont

    if NOTO_FONT.exists():
        return ImageFont.truetype(str(NOTO_FONT), size)
    from cockpit_card_audit import load_font

    return load_font(size)


def _draw_radial_bezel_shadow(tile, c: float) -> None:
    px = tile.load()
    inv_c = 1.0 / c
    for y in range(ART_PX):
        dy = (y - c) * inv_c
        dy2 = dy * dy
        for x in range(ART_PX):
            dx = (x - c) * inv_c
            r = math.sqrt(dx * dx + dy2)
            if r > 0.74:
                t = min(1.0, (r - 0.74) / 0.26)
                shade = 1.0 - 0.48 * (t * t)
            else:
                shade = 1.0 + 0.04 * (1.0 - r / 0.74)
            bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
            if r > 0.80:
                t2 = min(1.0, (r - 0.80) / 0.20)
                shade *= 1.0 - 0.22 * t2 * bezel_dir
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_i16_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 authentic 1941 I-16 Type 24 (Фиг. 124) dial & scale atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 20, 22))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 26, 28, 30, 34, 36, 38, 42)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(I16_DIALS.items()):
        rng = random.Random(idx * 116 + 1941)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(14, 22) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 5) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(9, v - 1), max(11, v), max(12, v + 1))

        draw = ImageDraw.Draw(tile)
        ink = (228, 236, 212)  # aged radium/phosphor off-white
        muted = (156, 168, 148)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 58, 62), width=2)
        for a0, a1, col in I16_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            if str(mark):
                if name in {"Airspeed", "Boost", "Coolant"}:
                    fsize, rad_txt = 26, 150
                elif len(marks) <= 7:
                    fsize, rad_txt = 34, 150
                else:
                    fsize, rad_txt = 28, 152
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 196 if is_half else 206
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=5 if is_half else 3,
                        )

        if name not in {"Turn", "Direction", "Compass", "AltitudeThousands"}:
            for sx, sy in ((c - 28, c + 50), (c + 28, c + 50)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(42, 46, 50), outline=(82, 88, 92), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(14, 16, 18), width=2)

        if label and name not in {"Turn", "Direction"}:
            f_lbl = fonts[22 if len(label) > 7 else 28]
            draw.text((c, 188), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"Turn", "Direction"}:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in VVS_CODES:
            draw.text((c, 392), VVS_CODES[name], font=fonts[16], fill=(116, 128, 120), anchor="mm")

        if name == "Turn":
            # Authentic Soviet УП-2 / ПД-1 Turn-and-Bank dial (Фиг. 124 central lower gauge!)
            draw.arc((54, 54, 458, 458), 215, 325, fill=ink, width=5)
            for ang, w_t in ((-45, 7), (-25, 11), (0, 12), (25, 11), (45, 7)):
                p_out = dial_pt(ang, 206)
                p_in = dial_pt(ang, 168)
                draw.line((p_out, p_in), fill=ink, width=w_t)
            draw.text((c - 92, 132), "Л", font=fonts[26], fill=ink, anchor="mm")
            draw.text((c + 92, 132), "П", font=fonts[26], fill=ink, anchor="mm")
            draw.text((c, 224), "УКАЗ. ПОВОРОТА", font=fonts[18], fill=muted, anchor="mm")
            # Curved inclinometer index bars in lower half behind the physical SlipBall glass tube
            draw.arc((88, 220, 424, 420), 25, 155, fill=(76, 86, 80), width=4)
            for bx in (c - 26, c + 26):
                draw.line((bx, 344, bx, 392), fill=ink, width=6)

        elif name == "Direction":
            # Authentic КИ-11 cylindrical liquid compass background with white lubber line
            draw.ellipse((c - 196, c - 196, c + 196, c + 196), fill=(15, 18, 20), outline=(140, 148, 142), width=6)
            draw.polygon([(c, 58), (c - 10, 78), (c + 10, 78)], fill=ink)

        elif name == "Compass":
            draw.ellipse((c - 134, c - 134, c + 134, c + 134), outline=(72, 80, 82), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 134), dial_pt(ang, 48)), fill=(116, 128, 120), width=3)
            draw.line((dial_pt(0, 144), dial_pt(0, 42)), fill=(236, 246, 214), width=6)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8, fill=(28, 34, 38), outline=muted, width=3)
            draw.text((c + 100, c), "760", font=fonts[20], fill=ink, anchor="mm")

        elif name in {"Clock", "Voltmeter", "FlapAngle", "BombCounter", "O2Pressure", "O2Flow"}:
            ang_park = {
                "Clock": 312.0,
                "Voltmeter": 32.0,
                "FlapAngle": -120.0,
                "BombCounter": -120.0,
                "O2Pressure": 54.0,
                "O2Flow": -92.0,
            }[name]
            px1, py1 = dial_pt(ang_park, 176)
            px0, py0 = dial_pt(ang_park + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 40, 42), outline=ink, width=3)
            if name == "Clock":
                draw.ellipse((c - 56, c + 36, c + 56, c + 148), outline=muted, width=3)
                draw.line((c, c + 92, c + 22, c + 64), fill=ink, width=4)
            elif name == "BombCounter":
                draw.ellipse((c - 196, c - 196, c + 196, c + 196), outline=(172, 46, 38), width=8)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, style) in I16_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "metal":
            # Brushed satin aluminum dive-angle scale strip with crisp black degree ticks & Cyrillic
            strip = Image.new("RGB", (w_px, h_px), (192, 198, 196))
            d = ImageDraw.Draw(strip)
            d.rectangle((4, 4, w_px - 4, h_px - 4), outline=(36, 40, 42), width=4)
            labels = [s.strip() for s in l1.split("·") if s.strip()]
            n_lbl = max(1, len(labels))
            f_sc = fit_font(_load_pil_font, d, max(labels, key=len), max(16, int(h_px * 0.48)), int(w_px / (n_lbl + 0.4)))
            for k, txt in enumerate(labels):
                tx = int((k + 0.5) * w_px / n_lbl)
                d.line((tx, 4, tx, int(h_px * 0.24)), fill=(22, 24, 26), width=4)
                d.line((tx, int(h_px * 0.80), tx, h_px - 4), fill=(22, 24, 26), width=4)
                d.text((tx, int(h_px * 0.52)), txt, font=f_sc, fill=(18, 20, 22), anchor="mm")
            paste_tile(slot, letterbox_square(strip, (192, 198, 196)))
            continue

        bg_map = {
            "dark": (24, 27, 30),
            "red": (124, 26, 22),
            "blue": (30, 66, 98),
        }
        fg_map = {
            "dark": ((228, 234, 218), (172, 182, 170), (124, 134, 138)),
            "red": ((248, 242, 232), (228, 208, 198), (220, 200, 190)),
            "blue": ((236, 242, 246), (192, 212, 228), (168, 194, 214)),
        }
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=10, outline=brd, width=4)
        for rx, ry in ((22, 22), (w_px - 22, 22), (22, h_px - 22), (w_px - 22, h_px - 22)):
            d.ellipse((rx - 6, ry - 6, rx + 6, ry + 6), fill=brd, outline=(16, 18, 20), width=2)
        f1 = fit_font(_load_pil_font, d, l1, max(18, int(h_px * 0.30)), w_px - 80)
        f2 = fit_font(_load_pil_font, d, l2, max(14, int(h_px * 0.21)), w_px - 80)
        d.text((w_px * 0.5, h_px * 0.35), l1, font=f1, fill=fg1, anchor="mm")
        d.line((38, h_px * 0.57, w_px - 38, h_px * 0.57), fill=brd, width=2)
        d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    atlas.save(path)


# ---------------------------------------------------------------------------
# Authentic 1941 Фиг. 124 Bell-Arched Panel, Dive-Angle Arc & Compact PAK-1
# ---------------------------------------------------------------------------


def build_panel_and_sight(c, ext: dict) -> None:
    """Build the 1941 Type 24 (Фиг. 124) bell-arched panel, dive-angle strip & compact PAK-1."""
    import bpy
    from mathutils import Matrix, Vector
    from gunsight_geometry import corner_ear

    panel_y = -0.948
    panel_objs_before = set(c.group.objects)

    # 1. Authentic 1941 Фиг. 124 bell-arched scalloped matte-black crinkle instrument panel
    # Rounded top crown -> broad cheeks -> scalloped waist -> central lower chin lobe!
    main_outline = [
        # Bottom chin lobe (-X -> +X)
        (-0.082, 0.228), (0.082, 0.228),
        (0.104, 0.252), (0.120, 0.288),
        # Lower starboard wing cheek
        (0.198, 0.294), (0.232, 0.320), (0.242, 0.365), (0.230, 0.422),
        # Upper starboard shoulder curving smoothly into rounded central crown
        (0.198, 0.478), (0.146, 0.524), (0.098, 0.554), (0.048, 0.568),
        (-0.048, 0.568), (-0.098, 0.554), (-0.146, 0.524), (-0.198, 0.478),
        # Lower port wing cheek
        (-0.230, 0.422), (-0.242, 0.365), (-0.232, 0.320), (-0.198, 0.294),
        (-0.120, 0.288), (-0.104, 0.252),
    ]
    c.panel_plate("Main instrument panel", main_outline, panel_y, .016, "panel", "frame", .0025)

    # Subtle recessed steel rear mounting clips tying panel edges cleanly into cockpit ring frame
    for side in (-1, 1):
        for sz in (0.335, 0.425):
            c.box(f"Panel clip {'R' if side > 0 else 'L'}", (side * .234, panel_y + .018, sz), (.024, .022, .022), "frame", .002)
            c.rivet("Panel mount rivet", (side * .224, panel_y - .001, sz), (0, -1, 0), .0020, "zinc")

    # Hidden 4 mm HorizonBall strictly inside solid panel backing (satisfies FighterCockpit.cs:289
    # without inventing an unauthentic AGP-2 artificial horizon on the I-16 Type 24!)
    c.live.append(c.face("HorizonBall", (0.0, panel_y + .010, 0.440), 0.004))

    # 2. TOP CROWN (`z = 0.494..0.542`): 2x3 ЭЛЕКТРОСВЕТ box, АЧХ clock, primer, ВА-1, flush gear lamps
    c.box("Elektrosvet switchbox", (0.0, panel_y - .007, 0.520), (.084, .013, .042), "black", .002)
    c.box("Elektrosvet trim ring", (0.0, panel_y - .013, 0.520), (.080, .003, .038), "steel", .001)
    for rx_i in (-0.025, 0.0, 0.025):
        # Upper row: 3 cylindrical fuse/switch collars (ФАКЕЛ / СБРОС / АНО)
        c.disk("Elektrosvet upper collar", (rx_i, panel_y - .016, 0.531), .0060, .006, "steel", 14)
        c.disk("Elektrosvet upper cap", (rx_i, panel_y - .020, 0.531), .0040, .005, "black", 12)
        # Lower row: 3 toggle switches
        c.disk("Elektrosvet toggle nut", (rx_i, panel_y - .015, 0.511), .0046, .005, "steel", 12)
        c.rod("Elektrosvet toggle", (rx_i, panel_y - .016, 0.511), (rx_i, panel_y - .027, 0.516), .0020, "alloy", 8)
    c.placard_front("Elektrosvet", 0.0, panel_y - .014, 0.489, 0.068, 0.015)

    # Upper-left: АЧХ clock + brushed aluminum fuel primer plunger
    c.instrument("Clock", -0.118, panel_y - .003, 0.506, .021, None, flange_mat="black")
    c.disk("Primer barrel", (-0.068, panel_y - .008, 0.526), .012, .014, "alloy", 18)
    c.disk("Primer plunger knob", (-0.068, panel_y - .019, 0.526), .009, .009, "steel", 16)

    # Subtle flush upper-left undercarriage indicator jewel lamps (`GearDownLeft`, `GearUp`, `GearDownRight`)
    # Authentic tiny knurled-bezel jewels matching i16_airworthy34_full_interior.jpg (NO fake ШАССИ box!)
    for gx, gname, gmat in (
        (-0.168, "GearDownLeft", "green"),
        (-0.150, "GearUp", "red"),
        (-0.132, "GearDownRight", "green"),
    ):
        c.disk("Gear jewel collar", (gx, panel_y - .006, 0.476), .0058, .008, "steel", 14)
        c.live.append(c.disk(gname, (gx, panel_y - .011, 0.476), .0040, .005, gmat, 14))

    # Upper-right: small ВА-1 Volt-Ammeter + cockpit lamp dimmer rheostat
    c.instrument("Voltmeter", 0.078, panel_y - .003, 0.518, .017, None, flange_mat="black")
    c.disk("Rheostat base", (0.122, panel_y - .006, 0.498), .012, .009, "black", 16)
    c.box("Rheostat pointer", (0.122, panel_y - .013, 0.498), (.005, .008, .020), "steel", .001)

    # 3. MIDDLE ROW (`z = 0.432..0.446`): RPM, ASI, КИ-11 Compass, Altimeter, CHT
    c.instrument("Rpm", -0.162, panel_y - .004, 0.430, .026, "needle", flange_mat="black")
    c.instrument("Airspeed", -0.092, panel_y - .004, 0.436, .027, "needle", flange_mat="black")

    # Iconic КИ-11 Magnetic Compass (`DirectionCard`) in cylindrical matte housing + square viewing hood!
    c.instrument("Direction", 0.000, panel_y - .005, 0.446, .026, "card", flange_mat="black")
    # Signature square chamfered viewing mask framing the rotating КИ-11 card
    for sx_m, sz_m, w_m, h_m in (
        (0.0, 0.464, 0.036, 0.008),
        (0.0, 0.428, 0.036, 0.008),
        (-0.017, 0.446, 0.008, 0.032),
        (0.017, 0.446, 0.008, 0.032),
    ):
        c.box("KI-11 square mask", (sx_m, panel_y - .018, sz_m), (w_m, .005, h_m), "black", .001)
    c.rod("KI-11 lubber wire", (0.0, panel_y - .020, 0.434), (0.0, panel_y - .020, 0.458), .0007, "ink", 6)

    c.instrument("Altitude", 0.092, panel_y - .004, 0.436, .027, "needle", flange_mat="black")
    c.needle("NeedleAltitudeThousands", (0.092, panel_y - .0155, 0.436), .027 * .58, width=.0019)
    c.instrument("Coolant", 0.162, panel_y - .004, 0.430, .026, "needle", flange_mat="black")

    # 4. LOWER ROW (`z = 0.342..0.364`): ПМ-1 Magneto, ЭМ-3 Oil, Boost, Turn-and-Bank, VSI, Fuel, Primer
    # Signature cast-aluminum ПМ-1 rotary magneto selector switch (far lower left)
    pm_x, pm_z = -0.196, 0.346
    c.disk("PM-1 cast housing", (pm_x, panel_y - .008, pm_z), .024, .016, "alloy", 24)
    c.disk("PM-1 inner boss", (pm_x, panel_y - .017, pm_z), .015, .008, "steel", 18)
    c.box("PM-1 rotary handle", (pm_x, panel_y - .024, pm_z), (.008, .012, .034), "alloy", .002, (0, math.radians(-22), 0))
    for k_b in range(4):
        ang_b = math.radians(-65 + k_b * 42)
        c.rivet("PM-1 position boss", (pm_x + .018 * math.sin(ang_b), panel_y - .016, pm_z + .018 * math.cos(ang_b)), (0, -1, 0), .0024, "black")
    c.placard_front("Pm1Label", pm_x + .004, panel_y - .010, pm_z - .030, 0.044, 0.011)

    c.instrument("OilTemp", -0.130, panel_y - .004, 0.344, .025, "needle", flange_mat="black")
    c.instrument("Boost", -0.066, panel_y - .004, 0.342, .025, "needle", flange_mat="black")

    # Central Turn-and-Bank (`Turn` -> live `NeedleTurn` + curved glass `SlipBall` inside lower dial!)
    c.instrument("Turn", 0.000, panel_y - .005, 0.362, .026, "needle", flange_mat="black")
    c.box("Slip inclinometer cradle", (0.0, panel_y - .014, 0.346), (.034, .006, .008), "black", .0015)
    c.rod("Slip glass tube", (-.014, panel_y - .0175, 0.346), (.014, panel_y - .0175, 0.346), .0028, "sight_glass", 12)
    slip_ball = c.knob_sculpted("SlipBall", 0.0, panel_y - .018, 0.346, .0030, .0030, .0030, "black")
    c.live.append(slip_ball)

    c.instrument("Climb", 0.066, panel_y - .004, 0.342, .025, "needle", flange_mat="black")
    c.instrument("Fuel", 0.130, panel_y - .004, 0.344, .025, "needle", flange_mat="black")

    # Far lower-right: pneumatic starter push-plunger & fuel selector rotary switch
    c.disk("Starter air flange", (0.194, panel_y - .007, 0.354), .016, .012, "steel", 18)
    c.disk("Starter air plunger", (0.194, panel_y - .017, 0.354), .011, .012, "black", 16)
    c.disk("Fuel selector bezel", (0.184, panel_y - .006, 0.312), .012, .009, "black", 16)
    c.box("Fuel selector knob", (0.184, panel_y - .013, 0.312), (.005, .008, .018), "steel", .001)

    # 5. BOTTOM CHIN LOBE (`z = 0.262`): Bomb/Rocket Counter + Central Fuse Strip + Flap Angle Dial
    c.instrument("BombCounter", -0.044, panel_y - .004, 0.264, .020, None, flange_mat="black")
    c.box("Chin fuse block", (0.0, panel_y - .006, 0.264), (.030, .008, .026), "steel", .0015)
    for fx in (-0.008, 0.0, 0.008):
        c.disk("Chin fuse button", (fx, panel_y - .012, 0.264), .0030, .005, "black", 10)
    c.instrument("FlapAngle", 0.044, panel_y - .004, 0.264, .020, None, flange_mat="black")

    # Ergonomic -20.5 deg panel tilt (passes <=25 deg pilot eye angle gate & ultra-crisp lower dials!)
    bpy.context.view_layer.update()
    panel_piv = Vector((0.0, panel_y, 0.415))
    panel_rot = (
        Matrix.Translation(panel_piv)
        @ Matrix.Rotation(math.radians(-20.5), 4, "X")
        @ Matrix.Translation(-panel_piv)
    )
    for o in c.group.objects:
        if o not in panel_objs_before and o.type == "MESH":
            o.matrix_world = panel_rot @ o.matrix_world

    # =========================================================================
    # ICONIC RIVETED METALLIC DIVE-ANGLE ARC STRIP (`25°..85° | 1й..3й ЗУБ`)
    # Split cleanly into 3 crisp 7.2:1 atlas arcs along the upper coaming brow!
    # =========================================================================
    arc_y = -0.962
    arc_r_x = 0.214
    arc_r_z = 0.145
    arc_z0 = 0.442
    arc_h = 0.0195
    for seg_key, a0_deg, a1_deg in (
        ("DiveLeft", -70.0, -23.33),
        ("DiveMid", -23.33, 23.33),
        ("DiveRight", 23.33, 70.0),
    ):
        n_seg = 6
        outer_pts = []
        inner_pts = []
        for k in range(n_seg + 1):
            u = k / n_seg
            th = math.radians(a0_deg + (a1_deg - a0_deg) * u)
            sx = arc_r_x * math.sin(th)
            sz = arc_z0 + arc_r_z * math.cos(th)
            # True inward normal of ellipse (x/a)^2 + (z/b)^2 = 1 -> (-x/a^2, -z/b^2)
            nx_r, nz_r = -math.sin(th) / arc_r_x, -math.cos(th) / arc_r_z
            n_len = math.hypot(nx_r, nz_r)
            nx, nz = nx_r / n_len, nz_r / n_len
            outer_pts.append((sx, arc_y, sz))
            inner_pts.append((sx + nx * arc_h, arc_y, sz + nz * arc_h))
        # Parameterize U by exact cumulative midline arc length -> 1.000 texel aspect on every quad!
        cum_s = [0.0]
        for k in range(n_seg):
            mx0 = 0.5 * (outer_pts[k][0] + inner_pts[k][0])
            mz0 = 0.5 * (outer_pts[k][2] + inner_pts[k][2])
            mx1 = 0.5 * (outer_pts[k + 1][0] + inner_pts[k + 1][0])
            mz1 = 0.5 * (outer_pts[k + 1][2] + inner_pts[k + 1][2])
            cum_s.append(cum_s[-1] + math.hypot(mx1 - mx0, mz1 - mz0))
        arc_verts = []
        for k in range(n_seg + 1):
            arc_verts.append(outer_pts[k])
            arc_verts.append(inner_pts[k])
        arc_faces = [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(n_seg)]
        dive_card = c.card(seg_key, arc_verts, arc_faces, "dial", facing="eye", kind="card")
        uv_corners = c.placard_uv_map(seg_key)
        u0, v0 = uv_corners[0]
        u1, v1 = uv_corners[2]
        uv_layer = dive_card.data.uv_layers.active or dive_card.data.uv_layers.new()
        total_s = max(1e-6, cum_s[-1])
        for poly in dive_card.data.polygons:
            for li in poly.loop_indices:
                vi = dive_card.data.loops[li].vertex_index
                seg = vi // 2
                is_in = vi % 2
                uu = u0 + (u1 - u0) * (cum_s[seg] / total_s)
                vv = v0 if is_in else v1
                uv_layer.data[li].uv = c.uv(seg_key, uu, vv)
        c.atlas_objects.add(dive_card)
    # Thin satin aluminum bezel rim directly behind dive-angle strip
    dive_rim_pts = [
        (arc_r_x * math.sin(math.radians(-72.0 + 144.0 * k / 18)), arc_y + 0.004,
         arc_z0 + arc_r_z * math.cos(math.radians(-72.0 + 144.0 * k / 18)))
        for k in range(19)
    ]
    c.tube("Dive-angle mounting arch", dive_rim_pts, .0045, "alloy", 3)

    # =========================================================================
    # COMPACT CYLINDRICAL PAK-1 REFLECTOR GUNSIGHT (CKP-05)
    # Centered strictly 0.00 mm on Pilot Eye Boreline (0.0, -1.340, 0.765)!
    # Zero blocky Lego cube, zero splayed crab arms, zero floating blue filter!
    # =========================================================================
    eye = pilot_eye_blender(CARD_AUDIT_ID)
    ez = eye.z  # 0.765 m
    sy = -1.072  # 268 mm ahead of pilot eye, cleanly aft of curved horseshoe windscreen!

    # 1. Circular riveted metal base flange on forward glare deck + slender pedestal & diagonal strut
    c.disk("PAK-1 deck mounting flange", (0.0, -0.922, 0.588), .030, .010, "frame", 24, (0, 0, 1))
    c.rod("PAK-1 vertical pedestal", (0.0, -0.945, 0.590), (0.0, -1.035, 0.654), .0080, "frame", 14)
    c.rod("PAK-1 diagonal brace strut", (0.0, -0.905, 0.596), (0.0, sy + .010, 0.668), .0055, "steel", 12)
    c.disk("PAK-1 clamp collar", (0.0, sy, 0.664), .023, .016, "frame", 24, (0, 0, 1))

    # 2. Compact vertical cylindrical anodized black optical collimator barrel (authentic PAK-1 silhouette!)
    c.disk("PAK-1 collimator barrel", (0.0, sy, 0.692), .021, .054, "black", 28, (0, 0, 1))
    c.disk("PAK-1 upper ferrule", (0.0, sy, 0.720), .023, .009, "steel", 28, (0, 0, 1))
    c.disk("PAK-1 optical lens", (0.0, sy, 0.724), .017, .004, "blue", 24, (0, 0, 1))
    # Compact side lamp socket & knurled brightness dimmer knob
    c.disk("PAK-1 lamp housing", (-0.025, sy, 0.686), .0095, .016, "black", 16, (1, 0, 0))
    c.disk("PAK-1 rheostat knob", (0.024, sy, 0.688), .0075, .009, "brass", 16, (1, 0, 0))
    coil_pts = [(0.018, sy + .014, 0.676), (0.024, sy + .040, 0.652), (0.020, -0.960, 0.620), (0.016, -0.922, 0.592)]
    c.tube("PAK-1 power lead", coil_pts, .0022, "rubber", 3)

    # 3. Open-top 45 deg ReflectorPane centered strictly at (0.0, -1.072, +0.765) — 0.00 mm boreline!
    reflector = [
        (-.038, sy - .016, ez - .022), (.038, sy - .016, ez - .022),
        (.038, sy + .016, ez + .022), (-.038, sy + .016, ez + .022),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0032) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)

    # Compact low-profile bottom glass cradle directly bridging collimator ferrule to ReflectorPane base
    c.box("PAK-1 combiner saddle", (0.0, sy - .014, 0.728), (.054, .010, .014), "black", .002)
    for side_ear in (-1, 1):
        ev, ef = corner_ear(
            reflector[0], reflector[1], reflector[3], side_ear, 0.0032,
            0.0005, 0.0032, 0.008, 0.014, 0.0028, 0.0020, 0.0020,
        )
        sfx = "R" if side_ear > 0 else "L"
        c.mesh(f"PAK-1 corner ear {sfx}", ev, ef, "black", smooth=False)
        px = side_ear * .0395
        c.rod(f"PAK-1 cradle post {sfx}", (side_ear * .024, sy - .014, 0.726), (px, sy - .015, ez - .020), .0030, "steel", 10)
        c.disk("PAK-1 thumbscrew", (px + side_ear * .0028, sy - .014, ez - .018), .0034, .004, "steel", 12, (1, 0, 0))
