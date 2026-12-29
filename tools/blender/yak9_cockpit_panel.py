"""Yakovlev Yak-9D (1944 M-105PF) 2K Cyrillic dial/placard atlas, authentic Рис. 81
instrument panel, upper coaming cross-bar & ducts, and olive-green PBP-1A gunsight.

Modular helper imported by ``build_yak9_cockpit.py`` (Spec 0152: CKP-01, CKP-02,
CKP-10, CKP-12). Preserves every ``FighterCockpit.cs`` ``Fit.VvsFighter`` moving
node and ``measure_windscreen_geometry.py`` sightline datum.

100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import random
from pathlib import Path

# ---------------------------------------------------------------------------
# 2048x2048 Authentic 1944 VVS Metric Yak-9D (Klimov M-105PF) Atlas Spec
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
ART_PX = 512

PANEL_Y = 0.105
PANEL_XZ = [
    (-.296, .256), (.296, .256), (.300, .380), (.280, .484),
    (.228, .540), (.135, .568), (-.135, .568), (-.228, .540),
    (-.280, .484), (-.300, .380),
]

# (title, unit, marks, angles_cw_from_12, minor_divisions)
# Sweeps calibrated 1:1 to FighterCockpit.cs Fit.VvsFighter!
YAK9_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "СКОРОСТЬ", "КМ/Ч · УС-800",
        (50, 100, 150, 200, 300, 400, 500, 600, 700, 800),
        (-144, -132, -116, -96, -54, -12, 30, 72, 112, 150),
        5,
    ),
    "Horizon": ("", "", (), (), 1),
    "Climb": (
        "ВАРИОМЕТР", "М/С · ВАР-30",
        ("30", "20", "10", "5", "0", "5", "10", "20", "30"),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Altitude": ("ВЫСОТА", "100 М · ВД-12", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "КМ", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("РПК", "КУРС", (), (), 1),
    "Turn": ("УП-37", "Л           П", (), (), 1),
    "Compass": (
        "", "",
        ("С", "3", "6", "В", "12", "15", "Ю", "21", "24", "З", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    "Rpm": (
        "ОБОРОТЫ", "ОБ/МИН ×100",
        (0, 5, 10, 15, 20, 25, 30, 35),
        tuple(-135.0 + 270.0 * k / 7.0 for k in range(8)),
        5,
    ),
    "Boost": (
        "НАДДУВ", "ММ РТ СТ ×100",
        (3, 5, 7, 9, 11, 13, 15, 16),
        tuple(-135.0 + 270.0 * (m * 100.0 - 300.0) / 1300.0 for m in (3, 5, 7, 9, 11, 13, 15, 16)),
        2,
    ),
    "Coolant": (
        "ВОДА", "°С · ТВЭ-41",
        (0, 20, 40, 60, 80, 100, 120),
        tuple(range(-135, 136, 45)),
        2,
    ),
    "OilTemp": (
        "МАСЛО", "°С · ЭМ-3",
        (0, 20, 40, 60, 80, 100, 120),
        tuple(range(-135, 136, 45)),
        2,
    ),
    "OilPressure": (
        "ДАВЛ. МАСЛА", "КГ/СМ²",
        (0, 2, 4, 6, 8, 10),
        (-135, -81, -27, 27, 81, 135),
        2,
    ),
    "Fuel": (
        "ТОПЛИВО", "ЛИТРЫ · 650",
        (0, 150, 300, 450, 650),
        (-135.0, -72.7, -10.4, 51.9, 135.0),
        3,
    ),
    "AirPressure": (
        "ВОЗДУХ", "АТМ",
        (0, 20, 40, 60, 80),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    "Clock": ("АЧХ", "ВВС", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "OxygenSupply": ("КИСЛОРОД", "АТМ", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OxygenFlow": ("ПОДАЧА", "ВЫС. КМ", (0, 4, 8, 12), (-120, -40, 40, 120), 4),
    "Rsi4Dial": (
        "РСИ-4Д", "МГЦ",
        ("3.7", "4.0", "4.5", "5.0", "5.5", "6.0"),
        (-130, -78, -26, 26, 78, 130),
        5,
    ),
}

YAK9_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(100, 150, (192, 44, 34))],
    "Rpm": [(4, 62, (56, 146, 66)), (62, 73, (206, 160, 44)), (73, 135, (192, 44, 34))],
    "Boost": [(-52, 10, (56, 146, 66)), (10, 31, (206, 160, 44)), (31, 135, (192, 44, 34))],
    "Coolant": [(0, 90, (56, 146, 66)), (90, 124, (206, 160, 44)), (124, 135, (192, 44, 34))],
    "OilTemp": [(0, 68, (56, 146, 66)), (68, 102, (206, 160, 44)), (102, 135, (192, 44, 34))],
    "OilPressure": [(-27, 40, (56, 146, 66)), (-135, -65, (192, 44, 34))],
    "Fuel": [(-135, -96, (192, 44, 34))],
    "AirPressure": [(-15, 85, (56, 146, 66))],
    "OxygenSupply": [(-135, -90, (192, 44, 34)), (-45, 135, (58, 138, 184))],
    "Rsi4Dial": [(-130, 130, (96, 164, 102))],
}

STATIC_POINTERS: dict[str, float] = {
    "OilPressure": 14.0,
    "AirPressure": 34.0,
    "OxygenSupply": 62.0,
    "OxygenFlow": -68.0,
    "Rsi4Dial": -18.0,
}

# Compact authentic period VVS Cyrillic stencils (NO museum plaques!)
# Aspect ratios match drawn placard w/h exactly for cockpit_card_audit.py!
YAK9_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "GearLamps": ("ШАССИ", "ПОДНЯТО · ОПУЩЕНО", 4.1, "dark"),
    "Magneto": ("ЗАЖИГАНИЕ", "0 · 1 · 2 · 1+2", 4.0, "dark"),
    "Recharge": ("ПЕРЕЗАРЯДКА", "ШВАК · УБС", 4.1, "dark"),
    "Power": ("ГАЗ · ШАГ · СМЕСЬ", "МАЛ · ФОРСАЖ", 4.1, "dark"),
    "Trim": ("ТРИММЕР Р.В.", "КАБР · ПИКИР", 3.8, "dark"),
    "Flaps": ("ЩИТКИ", "УБР · ВЫПУЩ", 3.4, "dark"),
    "Electrical": ("ЭЛЕКТРОЩИТОК", "АНО · ПРИБ · ПБП", 4.2, "dark"),
    "RadiatorOil": ("РАДИАТОР МАСЛА", "ОТКР · ЗАКР", 4.0, "dark"),
    "RadiatorWater": ("РАДИАТОР ВОДЫ", "ОТКР · ЗАКР", 4.0, "dark"),
    "RadioMode": ("РСИ-4", "ПРД · ПРМ", 3.5, "dark"),
    "OxygenReg": ("КПА-3бис", "НОРМ · АВАР", 2.8, "dark"),
}

assert not (set(YAK9_DIALS) & set(YAK9_PLACARDS)), "Dial and placard keys must stay distinct"
ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(YAK9_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(YAK9_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Atlas overflow: {len(ATLAS_SLOTS)}"


def _load_pil_font(size: int):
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


def generate_yak9_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 VVS Yak-9D (1944 M-105PF) Cyrillic dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 20, 22))
    fonts = {s: _load_pil_font(s) for s in (15, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 42)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(YAK9_DIALS.items()):
        rng = random.Random(idx * 173 + 1944)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(15, 24) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(10, v), max(11, v + 1), max(12, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (232, 240, 218)
        muted = (164, 178, 162)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)
        for a0, a1, col in YAK9_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            fsize = 34 if len(marks) <= 7 else (28 if len(marks) <= 10 else 24)
            num_r = 148 if len(marks) <= 10 else 156
            draw.text(dial_pt(angle, num_r), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 208
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "Rsi4Dial"}:
            for sx, sy in ((c - 26, c + 50), (c + 26, c + 50)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(44, 48, 52), outline=(80, 84, 88), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            f_lbl = fonts[22 if len(label) > 9 else 26]
            draw.text((c, 184), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[18 if len(unit) > 10 else 22], fill=muted, anchor="mm")

        if name == "Turn":
            # Authentic Soviet UP-37 turn-and-slip indicator: upper turn index + lower curved glass slip raceway
            draw.arc((82, 232, 430, 412), 34, 146, fill=(46, 52, 54), width=26)
            draw.arc((82, 232, 430, 412), 36, 144, fill=(176, 188, 170), width=7)
            for xx in (224, 288):
                draw.line((xx, 376, xx, 420), fill=ink, width=7)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 182 if ang in (-45, 0, 45) else 200
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=7 if ang == 0 else 5)
            # Winged miniature aircraft silhouette above slip raceway
            draw.line((c - 56, c + 12, c + 56, c + 12), fill=muted, width=5)
            draw.line((c, c - 14, c, c + 18), fill=muted, width=5)
        elif name == "Direction":
            draw.ellipse((c - 188, c - 188, c + 188, c + 188), outline=muted, width=3)
            draw.polygon([(c, 84), (c - 14, 114), (c + 14, 114)], fill=ink)
        elif name == "Compass":
            # KI-11 liquid magnetic compass card with bold luminous cardinal marks & parallel grid lines
            draw.ellipse((c - 122, c - 122, c + 122, c + 122), outline=(74, 80, 82), width=3)
            for off in (-18, 18):
                draw.line((c + off, c - 118, c + off, c + 118), fill=(170, 186, 162), width=4)
            draw.line((c - 58, c, c + 58, c), fill=(120, 128, 122), width=3)
            draw.polygon([(c, c - 126), (c - 11, c - 104), (c + 11, c - 104)], fill=ink)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 54, c - 24, c + 142, c + 24), radius=7,
                                   fill=(28, 32, 34), outline=muted, width=3)
            draw.text((c + 98, c), "760", font=fonts[20], fill=ink, anchor="mm")
        elif name == "Rsi4Dial":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(88, 146, 94), width=4)
            draw.line((c - 112, c, c + 112, c), fill=(76, 112, 82), width=3)

        if name in STATIC_POINTERS:
            pa = STATIC_POINTERS[name]
            px1, py1 = dial_pt(pa, 174)
            px0, py0 = dial_pt(pa + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 38, 40), outline=ink, width=3)
        elif name == "Clock":
            for ang, r_l, w_l in ((306.0, 118, 10), (68.0, 166, 7), (18.0, 190, 3)):
                draw.line((c, c, *dial_pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 13, c - 13, c + 13, c + 13), fill=(34, 38, 40), outline=ink, width=3)
            draw.ellipse((c - 48, c + 44, c + 48, c + 140), outline=muted, width=3)
            draw.line((c, c + 92, c + 20, c + 68), fill=ink, width=4)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, _style) in YAK9_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg = (22, 24, 26)
        fg1, fg2, brd = (232, 238, 222), (178, 188, 176), (132, 142, 146)
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(14, 16, 18), width=2)
        f1 = fit_font(_load_pil_font, d, l1, max(20, int(h_px * 0.34)), w_px - 88)
        f2 = fit_font(_load_pil_font, d, l2, max(15, int(h_px * 0.23)), w_px - 88)
        d.text((w_px * 0.5, h_px * 0.32), l1, font=f1, fill=fg1, anchor="mm")
        d.line((34, h_px * 0.55, w_px - 34, h_px * 0.55), fill=brd, width=3)
        d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


# ---------------------------------------------------------------------------
# Authentic Yak-9D Instrument Panel, Upper Cross-Bar/Ducts & Olive PBP-1A Sight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c) -> None:
    """CKP-01 / CKP-02: Authentic 1944 Yak-9D Рис. 81 panel, cross-bar, ducts & PBP-1A."""
    from mathutils import Vector
    from aircraft_common import join_meshes

    py = PANEL_Y

    # 1. Matte dark charcoal-slate instrument board (NO giant black sausage brow, NO fake museum
    #    plaque, NO floating chrome under-panel towel bar!)
    c.plate("Instrument panel carrier", PANEL_XZ, py, .022, "panel", .004)
    face_verts = [(x, py - 0.002 + (z - .256) * 0.145, z) for x, z in PANEL_XZ]
    c.mesh("Instrument panel face", face_verts, [tuple(range(len(PANEL_XZ)))], "panel_face")

    # Subtle recessed A-14 steel-grey side-wing mounting cheeks + center panel border trim
    for side in (-1, 1):
        c.box("Panel side flange", (side * .282, py + .001, .365), (.020, .012, .200), "paint", .002)

    # Hidden 4 mm HorizonBall card strictly inside solid panel carrier (satisfies FighterCockpit.cs:289
    # without displaying an unauthentic AGP-2 artificial horizon on the 1944 wartime Yak-9D!)
    c.live.append(c.face("HorizonBall", (0.0, py + .011, .450), 0.004))

    # 2. Authentic 1944 Yak-9D / M-105PF 3-Row Center + Wing Gauge Suite (Рис. 81 + UP-37 footnote)
    #    All outer wing bezels stay strictly inside |x| + 1.15*r <= 0.252 (z>0.44) / 0.276 (z<=0.44)
    #    so zero bezel clips Painted cockpit sidewall!
    gauges = (
        # Center Top Row: Altimeter VD-12 (#9), KI-11 Compass (#10 handled below), Clock AChKh (#11)
        ("Altitude", -.088, .516, .031, "needle", "black"),
        ("Clock", +.088, .516, .028, None, "black"),
        # Center Mid Row: Airspeed US-800 (#17), Turn-and-Slip UP-37 (#18), Variometer VAR-30 (#19)
        ("Airspeed", -.088, .436, .032, "needle", "black"),
        ("Turn", 0.000, .438, .033, "needle", "black"),
        ("Climb", +.088, .436, .031, "needle", "black"),
        # Center Bottom Engine Row: Manifold MV-12 (#28), Tachometer TE-22 (#27), Oil Temp EM-3 (#29)
        ("Boost", -.084, .356, .027, "needle", "black"),
        ("Rpm", 0.000, .356, .029, "needle", "black"),
        ("OilTemp", +.084, .356, .027, "needle", "black"),
        # Lower Center Pair: RPK Course Indicator (#26) & Oil Pressure M-10
        ("Direction", -.046, .292, .024, "card", "black"),
        ("OilPressure", +.046, .292, .021, None, "black"),
        # Upper-Left Wing: Oxygen Supply (#14) & Oxygen Flow Indicator (#15)
        ("OxygenSupply", -.172, .492, .021, None, "black"),
        ("OxygenFlow", -.222, .458, .016, None, "black"),
        # Upper-Right Wing: Water Temp TVE-41 (#20), Pneumatic Air Pressure, 650 L Fuel Gauge
        ("Coolant", +.172, .492, .024, "needle", "black"),
        ("AirPressure", +.222, .450, .019, None, "black"),
        ("Fuel", +.172, .416, .024, "needle", "black"),
    )
    for name, x, z, r, action, bmat in gauges:
        c.instrument(name, x, py - .005, z, r, action, bezel_mat=bmat)

    # Concentric 1000-m Altimeter sub-dial & live thousands needle
    c.face("Altimeter thousands inset", (-.088, py - .014, .503), .010, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.088, py - .017, .503), .010, .0008)

    # Live SlipBall seated cleanly inside UP-37 lower curved raceway
    c.live.append(c.disk("SlipBall", (0.000, py - .018, .421), .0038, .005, "ink", 16))

    # 3. Top-Center KI-11 Magnetic Compass (#10) — hollow chamfered bezel + live CompassCard (ZERO occlusion!)
    kx, ky, kz, kr = 0.000, py - .005, 0.522, 0.029
    # Hollow machined bezel ring (identical profile to c.instrument so CompassCard is 100% unobstructed!)
    ki_prof = [
        (1.14, .005), (1.14, -.005), (1.09, -.0095), (1.04, -.0125),
        (.98, -.0135), (.91, -.0092), (.87, -.003),
    ]
    n_k = 32
    ki_verts = [(kx + vx, yy, kz + vz) for rr, off in ki_prof for vx, yy, vz in c.circle(rr * kr, ky + off, n_k)]
    ki_bez = c.mesh(
        "KI-11 compass bezel",
        ki_verts,
        [(i * n_k + j, i * n_k + (j + 1) % n_k, (i + 1) * n_k + (j + 1) % n_k, (i + 1) * n_k + j)
         for i in range(len(ki_prof) - 1) for j in range(n_k)],
        "black", True,
    )
    ki_bez.data.materials.append(c.mat["steel"])
    for poly in list(ki_bez.data.polygons)[2 * n_k:3 * n_k]:
        poly.material_index = 1
    c.box("KI-11 compensator lug", (kx, ky - .006, kz - kr - .005), (.024, .014, .009), "black", .002)
    c.face("KI-11 compass backing", (kx, ky - .0035, kz), kr * 0.94, "Direction")
    c.live.append(c.face("CompassCard", (kx, ky - .0085, kz), kr * 0.89, "Compass"))
    c.box("KI-11 lubber hairline", (kx, ky - .0115, kz + kr * .68), (.0022, .0025, .009), "ink", .0004)
    c.covers.append(c.face("Compass glass", (kx, ky - .0140, kz), kr * 0.91))

    # 4. Twin RED Vertical Pneumatic Weapon-Recharging Push-Buttons (#23) flanking lower-center engine dials!
    for side, sfx in ((-1, "L"), (1, "R")):
        rx = side * 0.126
        c.box(f"Weapon recharge bracket {sfx}", (rx, py - .006, .360), (.018, .014, .042), "paint", .002)
        c.disk(f"Weapon recharge collar {sfx}", (rx, py - .013, .368), .0075, .008, "steel", 14, (0, 1, 0))
        c.disk(f"Weapon recharge button {sfx}", (rx, py - .020, .368), .0060, .010, "red", 14, (0, 1, 0))
        c.disk(f"Weapon safety guard {sfx}", (rx, py - .013, .348), .0052, .006, "steel", 12, (0, 1, 0))

    # 5. Upper-Left Panel: Authentic KPA-3bis Oxygen Regulator with Perforated Silver Mixing Wheel
    #    Raised cleanly above GearLamps label so zero placard text is clipped!
    ox_x, ox_y, ox_z = -0.190, py - .012, 0.418
    kpa_parts = [
        c.box("KPA-3bis housing", (ox_x, ox_y, ox_z), (.064, .022, .054), "blue", .004),
        c.disk("KPA-3bis perforated wheel", (ox_x - .006, ox_y - .015, ox_z - .003), .0185, .010, "alloy", 22, (0, 1, 0)),
        c.disk("KPA-3bis center hub", (ox_x - .006, ox_y - .021, ox_z - .003), .0075, .008, "black", 14, (0, 1, 0)),
        c.disk("KPA-3bis shutoff valve", (ox_x + .021, ox_y - .015, ox_z + .015), .0085, .012, "blue", 14, (0, 1, 0)),
        c.disk("KPA-3bis brass union", (ox_x - .026, ox_y - .004, ox_z - .022), .0065, .014, "brass", 12, (0, 0, 1)),
    ]
    for k in range(6):
        a = math.tau * k / 6.0
        kpa_parts.append(c.disk(
            "KPA-3bis wheel hole",
            (ox_x - .006 + .012 * math.cos(a), ox_y - .0205, ox_z - .003 + .012 * math.sin(a)),
            .0026, .003, "black", 8, (0, 1, 0),
        ))
    join_meshes("KPA-3bis oxygen regulator", kpa_parts, c.group)
    # Corrugated oxygen supply hose curving cleanly from KPA-3bis bottom toward port truss
    c.tube("Oxygen supply hose", [
        (ox_x - .026, ox_y - .004, ox_z - .026),
        (-.238, py - .022, .366),
        (-.262, py - .046, .320),
    ], .0060, "rubber", 3)

    # 6. Lower-Left Panel: Rectangular Gear Indicator Lamp Box (#35), Magneto Switch (#34) & GearLever (#24)
    gx, gy, gz = -0.172, py - .008, 0.334
    c.box("Gear indicator lamp box", (gx, gy, gz), (.068, .016, .036), "black", .003)
    c.box("Gear aircraft silhouette", (gx, gy - .009, gz + .002), (.038, .002, .004), "ink", .0004)
    for lx, lz, name, mat_k in (
        (gx - .018, gz - .008, "GearDownLeft", "green"),
        (gx, gz + .010, "GearUp", "red"),
        (gx + .018, gz - .008, "GearDownRight", "green"),
    ):
        c.live.append(c.disk(name, (lx, gy - .011, lz), .0048, .005, mat_k, 16))
        c.disk("Gear lamp rim", (lx, gy - .009, lz), .0064, .004, "steel", 14)
    c.placard_front("GearLamps", gx, py - .005, gz + .029, .058, .014)

    # Rotary Magneto Ignition Selector Switch (ЗАЖИГАНИЕ #34)
    mx, my, mz = -0.168, py - .008, 0.280
    c.disk("Magneto switch collar", (mx, my, mz), .017, .012, "black", 20, (0, 1, 0))
    c.disk("Magneto switch rim", (mx, my - .007, mz), .015, .004, "steel", 20, (0, 1, 0))
    c.box("Magneto rotary pointer", (mx, my - .013, mz), (.007, .012, .024), "bakelite_brown", .002, (0, .45, 0))
    c.placard_front("Magneto", mx, py - .005, mz + .024, .052, .013)

    # Animated Lower-Left Pneumatic Undercarriage Selector Lever (GearLever #24)
    gl_x, gl_y, gl_z = -0.236, py - .010, 0.304
    c.box("Gear selector gate", (gl_x, gl_y, gl_z), (.024, .018, .068), "steel", .002)
    c.box("Gear selector slot", (gl_x, gl_y - .009, gl_z), (.008, .006, .054), "black", .001)
    gear_arm = [
        c.strip("GearLever arm", (gl_x, gl_y - .004, gl_z), (gl_x + .004, gl_y - .058, gl_z + .018), .006, .006, "steel"),
        c.knob_sculpted("GearLever knob", gl_x + .005, gl_y - .062, gl_z + .020, .009, .010, .009, "red"),
    ]
    c.animated_specs.append(("GearLever", gear_arm, (gl_x, gl_y - .004, gl_z), None))

    # 7. Lower-Right Panel: Authentic RSI-4D Radio Receiver Remote Control Head (#30)
    rx, ry, rz = 0.194, py - .008, 0.318
    c.box("RSI-4D panel housing", (rx, ry, rz), (.094, .016, .088), "black", .003)
    c.box("RSI-4D faceplate trim", (rx, ry - .007, rz), (.088, .004, .082), "steel", .001)
    c.instrument("Rsi4Dial", rx, ry - .008, rz + .012, .024, None, bezel_mat="black")
    c.disk("RSI-4D tuning knob", (rx - .024, ry - .014, rz - .024), .0095, .012, "bakelite_brown", 16, (0, 1, 0))
    c.disk("RSI-4D volume knob", (rx + .024, ry - .014, rz - .024), .0080, .010, "black", 14, (0, 1, 0))
    c.rod("RSI-4D power toggle", (rx, ry - .009, rz - .024), (rx, ry - .022, rz - .020), .0022, "alloy", 8)
    for dx in (-.038, .038):
        for dz in (-.034, .034):
            c.screw((rx + dx, ry - .010, rz + dz), .0020)

    # 8. CKP-02: Authentic Curved A-14 Steel Cross-Bar with Corrugated Black Rubber Grips,
    #    Central Leather Forehead Crash Pad & Twin Rectangular Metal Ventilation/Breech Ducts (#6)!
    cross_pts = [
        (-.248, py - .014, .540),
        (-.185, py - .020, .568),
        (-.095, py - .024, .584),
        (0.000, py - .026, .590),
        (+.095, py - .024, .584),
        (+.185, py - .020, .568),
        (+.248, py - .014, .540),
    ]
    c.tube("Coaming steel cross-bar", cross_pts, .0095, "tubular", 4)
    # Corrugated black rubber hand-grips wrapped around left & right shoulders of cross-bar
    for side in (-1, 1):
        grip_pts = [
            (side * .080, py - .024, .584),
            (side * .135, py - .022, .576),
            (side * .190, py - .019, .565),
        ]
        c.tube("Cross-bar rubber grip", grip_pts, .0130, "rubber", 3)
        c.rod("Cross-bar support post", (side * .215, py - .017, .556), (side * .215, py + .004, .534), .007, "paint", 10)
    # Compact stitched dark leather forehead crash bolster mounted centrally on cross-bar
    pad_parts = [
        c.disk("Forehead crash pad core", (0.0, py - .030, .591), .0175, .052, "leather", 20, axis=(1, 0, 0)),
        c.knob_sculpted("Forehead crash pad L", -.026, py - .030, .591, .012, .017, .017, "leather"),
        c.knob_sculpted("Forehead crash pad R", +.026, py - .030, .591, .012, .017, .017, "leather"),
    ]
    join_meshes("Forehead crash pad", pad_parts, c.group)

    # Twin authentic sheet-metal rectangular ventilation / gun-breech ducts (#6) flanking PBP-1A!
    for side, sfx in ((-1, "L"), (1, "R")):
        dx = side * 0.098
        duct_parts = [
            c.box(f"Coaming vent duct outer {sfx}", (dx, py + .042, .594), (.054, .112, .028), "paint", .003, (-.09, 0, 0)),
            c.box(f"Coaming vent duct rim {sfx}", (dx, py - .014, .599), (.056, .010, .030), "steel", .0015, (-.09, 0, 0)),
            c.box(f"Coaming vent duct bore {sfx}", (dx, py - .018, .599), (.046, .005, .020), "black", .001, (-.09, 0, 0)),
        ]
        join_meshes(f"Coaming vent duct {sfx}", duct_parts, c.group)

    # 9. CKP-02: Authentic Olive-Green Cast PBP-1A Reflector Gunsight (Eye-Line Centered!)
    #    Preserves exact ReflectorPane center (0.000, -0.020, 0.720) & >= 64 mm clearance from ArmourPane!
    #    BOTH graduated metallic range drum (0..20) AND folding ring-and-bead backup sight on LEFT (-X)!
    sy, sz = -0.020, 0.720
    sight_parts = [
        # Tubular A-14 mounting frame anchored cleanly onto cross-bar & cowl coaming
        c.rod("PBP-1A mount leg L", (-.034, py - .022, .588), (-.026, sy + .018, .646), .0070, "tubular", 12),
        c.rod("PBP-1A mount leg R", (+.034, py - .022, .588), (+.026, sy + .018, .646), .0070, "tubular", 12),
        c.box("PBP-1A mount clamp L", (-.034, py - .022, .588), (.018, .022, .022), "paint", .002),
        c.box("PBP-1A mount clamp R", (+.034, py - .022, .588), (.018, .022, .022), "paint", .002),
        # Olive-green cast PBP-1A optical body & rear lamp barrel
        c.box("PBP-1A optical body", (0.0, sy + .010, .654), (.058, .076, .044), "sight_body", .005),
        c.disk("PBP-1A lamp barrel", (0.0, sy + .052, .650), .015, .028, "sight_body", 18, (0, 1, 0)),
        c.disk("PBP-1A collimator collar", (0.0, sy, .678), .023, .012, "steel", 24, (0, 0, 1)),
        c.disk("PBP-1A projector lens", (0.0, sy, .684), .019, .004, "refl_edge", 24, (0, 0, 1)),
        # LEFT-mounted graduated metallic range/wingspan drum (0..20 scale + engraved ticks + knurled knob)
        c.disk("PBP-1A range drum rim", (-.036, sy - .002, .656), .022, .012, "black", 24, (0, 1, 0)),
        c.disk("PBP-1A range drum face", (-.036, sy - .005, .656), .020, .010, "alloy", 24, (0, 1, 0)),
        c.disk("PBP-1A range knob collar", (-.036, sy - .011, .656), .010, .008, "black", 16, (0, 1, 0)),
        c.disk("PBP-1A range knob", (-.036, sy - .015, .656), .0075, .007, "sight_body", 16, (0, 1, 0)),
        c.box("PBP-1A range index", (-.036, sy - .012, .676), (.0026, .0035, .006), "black", .0004),
        # RIGHT-side bakelite dimmer rheostat knob
        c.disk("PBP-1A dimmer knob", (+.036, sy + .004, .652), .0095, .013, "bakelite_brown", 16, (1, 0, 0)),
        # LEFT-mounted folding vertical ring-and-bead backup mechanical iron sight!
        c.rod("PBP-1A backup stem", (-.043, sy + .008, .672), (-.043, sy + .008, .712), .0024, "steel", 8),
        c.tube("PBP-1A backup ring", [
            (-.043 + .0065 * math.cos(math.tau * i / 12), sy + .008, .718 + .0065 * math.sin(math.tau * i / 12))
            for i in range(13)
        ], .0015, "steel", 2),
        # Low-profile curved olive-green reflector glass cradle (NO blocky black saddle / triangular wings!)
        c.box("PBP-1A head casting", (0.0, sy - .016, .683), (.082, .016, .012), "sight_body", .003),
    ]
    for k in range(12):
        ang_t = math.tau * k / 12.0
        sight_parts.append(c.box(
            "PBP-1A range tick",
            (-.036 + .016 * math.cos(ang_t), sy - .011, .656 + .016 * math.sin(ang_t)),
            (.0014, .002, .0048 if k % 3 == 0 else .0032),
            "black", 0, (0, ang_t - math.pi * 0.5, 0),
        ))
    rw = 0.042
    for side in (-1, 1):
        sight_parts.append(c.strip(
            "PBP-1A glass clip",
            (side * (rw + .001), sy - .022, .686),
            (side * (rw + .001), sy + .002, .714),
            .0055, .0065, "sight_body",
        ))
    join_meshes("PBP-1A head casting", sight_parts, c.group)

    # Exact 45 deg raked ReflectorPane centered at (0.000, -0.020, 0.720) + green laminated edge
    refl_pane = [
        (-rw, sy - .025, sz - .025), (+rw, sy - .025, sz - .025),
        (+rw, sy + .025, sz + .025), (-rw, sy + .025, sz + .025),
    ]
    c.pane("ReflectorPane", refl_pane)
    rn = (Vector(refl_pane[1]) - Vector(refl_pane[0])).cross(Vector(refl_pane[3]) - Vector(refl_pane[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0032) for p in refl_pane]
    c.mesh("Reflector glass edge", [*refl_pane, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
