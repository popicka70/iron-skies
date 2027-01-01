"""Shared WW1 open-cockpit 3D hero cockpit generator (ADR-0072 / Specs 0176–0177).

Generates historically themed, BVH-fitted WW1 open-cockpit GLBs (varnished mahogany/birch
plywood dash & floorboards, steel-tube or spruce truss walls, padded leather coaming collar,
3-panel triplex aero windscreen, period brass/enamel gauges calibrated 1:1 to `FighterCockpit.cs`
`Fit.Ww1Scout`, authentic WW1 stick/spade grip with blip-switch thumb button, wooden rudder bar,
port throttle/air-mixture quadrant, glass castor-oil pulsometer or water temp gauge, brass fuel
hand-pump, twin/single synchronized MG breeches, and 3D ring-and-bead / Aldis optical sight).

100% original procedural geometry, seamless 512x512 OpenGL +Y normal-mapped wood/leather/brass
PBR surface maps + baked vertex ContactAO, and 2048x2048 dial & placard atlas (Protected ADR-0015).
"""

from __future__ import annotations

import dataclasses
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path


ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
ART_PX = 512


@dataclasses.dataclass(frozen=True)
class Ww1CockpitSpec:
    aircraft_id: str
    display_name: str
    seed: int
    metric: bool  # True = German/French (km/h, m); False = British RFC/RNAS (mph, ft)
    is_rotary: bool
    has_trim_wheel: bool
    twin_guns: bool
    aldis_sight: bool  # True = British Aldis 1x optical tube sight; False = iron ring-and-bead
    eye_blender: tuple[float, float, float]
    # Cockpit tub & panel bounds in Blender frame (+X stbd, +Y nose, +Z up)
    tub_y_rear: float
    tub_y_front: float
    tub_z_floor: float
    tub_z_top: float
    tub_max_hw: float
    panel_y_mid: float
    panel_z_mid: float
    panel_hw: float
    panel_z_bot: float
    panel_z_top: float
    panel_cant: float
    # Open-cockpit 3-panel windscreen (must match exterior builder WS_* constants!)
    ws_bot_z: float
    ws_top_z: float
    ws_ctr_hw_bot: float
    ws_ctr_hw_top: float
    ws_ctr_y_bot: float
    ws_ctr_y_top: float
    ws_side_hw_bot: float
    ws_side_hw_top: float
    ws_side_y_bot: float
    ws_side_y_top: float
    # Period dial titles & placards
    dials: dict[str, tuple]
    arcs: dict[str, list[tuple[float, float, tuple[int, int, int]]]]
    placards: dict[str, tuple[str, str, float, str]]
    # Material palette: "mahogany", "birch", or "olive_ply"
    wood_theme: str = "birch"
    donor_has_guns: bool = True  # Skip duplicate breeches/ring-sight when exterior GLB already has them
    # Spec 0188: Hollow WW1 optical tube exit-pupil `ReflectorPane` position & radius (Blender frame)
    optical_disc_y: float = 0.0
    optical_disc_r: float = 0.014


def make_default_ww1_dials(metric: bool, is_rotary: bool, max_rpm: int, vne_unit: int, fuel_litres: int,
                           nation_tag: str) -> tuple[dict[str, tuple], dict[str, list]]:
    """Build calibrated 1:1 `Fit.Ww1Scout` dial definitions and operating arcs."""
    if metric:
        asi = (
            "FAHRTM." if nation_tag == "DE" else "ANEMOM.", "KM/H",
            (0, 40, 80, 120, 160, 200, 240, 260),
            tuple(-140.0 + 280.0 * v / 260.0 for v in (0, 40, 80, 120, 160, 200, 240, 260)),
            4,
        )
        alt_lbl = ("HOHENM.", "100 M") if nation_tag == "DE" else ("ALTIM.", "100 M")
        alt_k_lbl = ("", "KM")
        climb_lbl = ("VARIO", "M/S")
        climb_marks = ("30", "20", "10", "5", "0", "5", "10", "20", "30")
        cool_title = "ZYL. °C" if is_rotary else "WASSER"
        oil_title = "OL °C" if nation_tag == "DE" else "HUILE"
        rpm_title = "DREHZ." if nation_tag == "DE" else "TOURS"
        fuel_title = "BENZIN" if nation_tag == "DE" else "ESSENCE"
        vne_ang = -140.0 + 280.0 * min(vne_unit, 260) / 260.0
    else:
        asi = (
            "AIRSPEED", "M.P.H.",
            (0, 20, 40, 60, 80, 100, 120, 140, 160),
            tuple(-140.0 + 280.0 * v / 160.0 for v in (0, 20, 40, 60, 80, 100, 120, 140, 160)),
            4,
        )
        alt_lbl = ("ALTIMETER", "100 FT")
        alt_k_lbl = ("", "1000 FT")
        climb_lbl = ("CLIMB", "1000 FPM")
        climb_marks = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
        cool_title = "CYL °C"
        oil_title = "OIL °C"
        rpm_title = "REV. IND."
        fuel_title = "PETROL"
        vne_ang = -140.0 + 280.0 * min(vne_unit, 160) / 160.0

    cool_max = 250 if is_rotary else 120
    cool_marks = (0, 50, 100, 150, 200, 250) if is_rotary else (0, 20, 40, 60, 80, 100, 120)
    cool_angs = tuple(-135.0 + 270.0 * v / cool_max for v in cool_marks)
    fuel_marks = (0, fuel_litres // 4, fuel_litres // 2, (3 * fuel_litres) // 4, fuel_litres)

    dials = {
        "Airspeed": asi,
        "Horizon": ("INCLIN.", "", (), (), 1),
        "Climb": (climb_lbl[0], climb_lbl[1], climb_marks, (-139, -107, -71, -43, 0, 43, 71, 107, 139), 2),
        "Altitude": (alt_lbl[0], alt_lbl[1], tuple(range(10)), tuple(range(0, 360, 36)), 5),
        "AltitudeThousands": (alt_k_lbl[0], alt_k_lbl[1], tuple(range(10)), tuple(range(0, 360, 36)), 2),
        "Direction": ("KURS" if nation_tag == "DE" else "COURSE", "", (), (), 1),
        "Turn": ("LEVEL", "L           R", (), (), 1),
        "Compass": ("COMPASS", "", ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"), tuple(range(0, 360, 30)), 3),
        "Rpm": (
            rpm_title, "RPM x100",
            (0, 4, 8, 12, 16, 20),
            tuple(-135.0 + 270.0 * v / 20.0 for v in (0, 4, 8, 12, 16, 20)),
            4,
        ),
        "Boost": (
            "DRUCK" if nation_tag == "DE" else "PRESS.", "ATM",
            ("0.2", "0.4", "0.6", "0.8", "1.0", "1.2"),
            (-135, -81, -27, 27, 81, 135),
            2,
        ),
        "Coolant": (cool_title, "°C", cool_marks, cool_angs, 2),
        "OilTemp": (oil_title, "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 2),
        "Fuel": (fuel_title, "LITRES", fuel_marks, (-135, -67.5, 0, 67.5, 135), 4),
        "Clock": ("UHR" if nation_tag == "DE" else "WATCH", "1917", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    }

    rpm_red = -135.0 + 270.0 * (max_rpm / 2000.0)
    rpm_grn0 = -135.0 + 270.0 * ((max_rpm * 0.65) / 2000.0)
    arcs = {
        "Airspeed": [(vne_ang, 140.0, (198, 42, 34))],
        "Rpm": [(rpm_grn0, rpm_red, (54, 148, 68)), (rpm_red, 135.0, (198, 42, 34))],
        "Coolant": (
            [(-30.0, 65.0, (54, 148, 68)), (90.0, 135.0, (198, 42, 34))]
            if is_rotary
            else [(-10.0, 75.0, (54, 148, 68)), (85.0, 135.0, (198, 42, 34))]
        ),
        "OilTemp": [(-22.5, 67.5, (54, 148, 68)), (90.0, 135.0, (198, 42, 34))],
        "Fuel": [(-135.0, -92.0, (198, 42, 34))],
    }
    return dials, arcs


# ---------------------------------------------------------------------------
# Pure-Python / Pillow 2048x2048 Dial Atlas & 512x512 PBR Surface Maps
# ---------------------------------------------------------------------------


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
                shade = 1.0 - 0.44 * (t * t)
            else:
                shade = 1.0 + 0.03 * (1.0 - r / 0.74)
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_ww1_atlas(spec: Ww1CockpitSpec, path: str) -> None:
    """Paint the 2048x2048 period WW1 aged-ivory/dark-enamel dial & placard atlas."""
    from PIL import Image, ImageDraw
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, load_font, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (24, 22, 20))
    fonts = {s: load_font(s) for s in (15, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 42)}
    slots: dict[str, int] = {k: i for i, k in enumerate(spec.dials)}
    slots.update({k: i for i, k in enumerate(spec.placards, len(slots))})

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, dspec) in enumerate(spec.dials.items()):
        rng = random.Random(idx * 179 + spec.seed)
        # Authentic WW1 black-enamel instrument faces with warm aged radium/cream numerals
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(20, 30) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(12, v + 1), max(12, v), max(10, v - 2))

        draw = ImageDraw.Draw(tile)
        ink = (238, 228, 198)
        muted = (174, 162, 134)
        label, unit, marks, angles, divisions = dspec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(88, 76, 52), width=3)
        for a0, a1, col in spec.arcs.get(name, ()):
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

        if label:
            f_lbl = fonts[22 if len(label) > 10 else 28]
            draw.text((c, 186), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[20 if len(unit) > 8 else 24], fill=muted, anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                draw.line((dial_pt(ang, 214), dial_pt(ang, 188 if ang == 0 else 196)), fill=ink, width=5)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)
        elif name == "Turn":
            draw.arc((88, 174, 424, 376), 38, 142, fill=(64, 58, 48), width=22)
            draw.arc((88, 174, 424, 376), 39, 141, fill=muted, width=7)
            for xx in (216, 296):
                draw.line((xx, 336, xx, 380), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                draw.line((dial_pt(ang, 222), dial_pt(ang, 192)), fill=ink, width=5)
        elif name == "Direction":
            draw.rounded_rectangle((78, 140, 434, 356), radius=18, fill=(28, 26, 22), outline=muted, width=4)
            draw.polygon([(c, 152), (c - 12, 128), (c + 12, 128)], fill=ink)
            draw.text((c, 392), "BEARING", font=fonts[20], fill=muted, anchor="mm")
        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(92, 82, 62), width=3)
            for off in (-18, 18):
                draw.line((c + off, c - 122, c + off, c + 122), fill=(196, 182, 144), width=4)
            draw.line((c - 58, c, c + 58, c), fill=(138, 126, 100), width=3)
            draw.polygon([(c, c - 128), (c - 10, c - 108), (c + 10, c - 108)], fill=ink)
        elif name == "Clock":
            for ang, r_l, w_l in ((306.0, 120, 10), (68.0, 168, 7), (18.0, 192, 3)):
                draw.line((c, c, *dial_pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 13, c - 13, c + 13, c + 13), fill=(44, 38, 28), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, _style) in spec.placards.items():
        slot = slots[name]
        w_px, h_px = strip_size(aspect)
        bg = (30, 24, 18)
        fg1, fg2, brd = (238, 224, 186), (192, 174, 132), (176, 142, 74)
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(18, 16, 12), width=2)
        f1 = fit_font(load_font, d, l1, max(22, int(h_px * 0.36)), w_px - 88)
        f2 = fit_font(load_font, d, l2, max(16, int(h_px * 0.24)), w_px - 88)
        d.text((w_px * 0.5, h_px * 0.32), l1, font=f1, fill=fg1, anchor="mm")
        d.line((34, h_px * 0.55, w_px - 34, h_px * 0.55), fill=brd, width=3)
        d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(load_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def generate_ww1_surface_maps(tmp_dir: Path, seed: int, wood_theme: str = "birch") -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 OpenGL +Y normal-mapped wood / brass / leather / panel PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(seed)
    n = 512

    def _tile_noise(scale: int) -> np.ndarray:
        grid = rng.normal(0.0, 1.0, (scale, scale)).astype(np.float32)
        img = Image.fromarray(((grid - grid.min()) / max(1e-5, grid.max() - grid.min()) * 255).astype(np.uint8))
        up = np.asarray(img.resize((n, n), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        return up - up.mean()

    def _height_to_normal(h: np.ndarray, strength: float) -> np.ndarray:
        dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
        dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
        nz = np.ones_like(h)
        nx, ny = -dx, dy  # OpenGL +Y up
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
        return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)

    u = np.linspace(0.0, math.tau * 7.0, n, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, math.tau * 2.0, n, endpoint=False, dtype=np.float32)
    grain_wave = np.sin(u[None, :] + 1.8 * _tile_noise(10) + 0.5 * np.sin(v[:, None]))

    # 1. Instrument Panel Face (varnished dark mahogany or satin walnut dashboard)
    dash_h = 0.20 * grain_wave + 0.45 * _tile_noise(84) + 0.35 * _tile_noise(28)
    dash_rgb = (78, 42, 24) if wood_theme == "mahogany" else (58, 38, 22)
    dash_alb = np.zeros((n, n, 3), dtype=np.uint8)
    dash_alb[..., 0] = np.clip(dash_rgb[0] + dash_h * 14, 24, 118)
    dash_alb[..., 1] = np.clip(dash_rgb[1] + dash_h * 10, 16, 84)
    dash_alb[..., 2] = np.clip(dash_rgb[2] + dash_h * 7, 10, 56)
    dash_nrm = _height_to_normal(dash_h, 1.45)
    dash_orm = np.zeros((n, n, 3), dtype=np.uint8)
    dash_orm[..., 0] = 255
    dash_orm[..., 1] = np.clip(118 + dash_h * 22, 82, 168)
    dash_orm[..., 2] = 6

    # 2. Interior Birch/Ash Plywood Wall Lining
    ply_h = 0.26 * grain_wave + 0.42 * _tile_noise(64) + 0.32 * _tile_noise(20)
    ply_rgb = (138, 102, 60) if wood_theme == "birch" else (112, 80, 48)
    ply_alb = np.zeros((n, n, 3), dtype=np.uint8)
    ply_alb[..., 0] = np.clip(ply_rgb[0] + ply_h * 24, 72, 182)
    ply_alb[..., 1] = np.clip(ply_rgb[1] + ply_h * 20, 48, 142)
    ply_alb[..., 2] = np.clip(ply_rgb[2] + ply_h * 14, 28, 94)
    ply_nrm = _height_to_normal(ply_h, 1.75)
    ply_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ply_orm[..., 0] = 255
    ply_orm[..., 1] = np.clip(142 + ply_h * 24, 102, 188)
    ply_orm[..., 2] = 5

    # 3. Varnished Spruce Longerons & Floorboards
    wood_h = 0.44 * grain_wave + 0.32 * _tile_noise(64) + 0.24 * _tile_noise(14)
    wood_alb = np.zeros((n, n, 3), dtype=np.uint8)
    wood_alb[..., 0] = np.clip(104 + wood_h * 20, 62, 142)
    wood_alb[..., 1] = np.clip(72 + wood_h * 16, 42, 104)
    wood_alb[..., 2] = np.clip(40 + wood_h * 10, 22, 66)
    wood_nrm = _height_to_normal(wood_h, 1.65)
    wood_orm = np.zeros((n, n, 3), dtype=np.uint8)
    wood_orm[..., 0] = 255
    wood_orm[..., 1] = np.clip(154 + wood_h * 24, 114, 200)
    wood_orm[..., 2] = 4

    # 4. Darkened Oxidized Brass / Gunmetal Windscreen Frame (sleek WW1 trim, not bright yellow box)
    frame_h = 0.24 * _tile_noise(96) + 0.42 * _tile_noise(24)
    frame_alb = np.zeros((n, n, 3), dtype=np.uint8)
    frame_alb[..., 0] = np.clip(78 + frame_h * 14, 48, 108)
    frame_alb[..., 1] = np.clip(62 + frame_h * 11, 38, 86)
    frame_alb[..., 2] = np.clip(34 + frame_h * 8, 18, 52)
    frame_nrm = _height_to_normal(frame_h, 1.35)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(112 + frame_h * 22, 80, 158)
    frame_orm[..., 2] = 186

    # 5. Padded Brown Cowhide Leather (coaming rim & seat cushion)
    leath_h = 0.48 * _tile_noise(128) + 0.36 * _tile_noise(32) + 0.16 * _tile_noise(10)
    leath_alb = np.zeros((n, n, 3), dtype=np.uint8)
    leath_alb[..., 0] = np.clip(74 + leath_h * 18, 44, 108)
    leath_alb[..., 1] = np.clip(40 + leath_h * 12, 22, 62)
    leath_alb[..., 2] = np.clip(22 + leath_h * 8, 12, 38)
    leath_nrm = _height_to_normal(leath_h, 2.2)
    leath_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leath_orm[..., 0] = 255
    leath_orm[..., 1] = np.clip(178 + leath_h * 24, 138, 220)
    leath_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("dash", dash_alb, dash_nrm, dash_orm),
        ("plywood", ply_alb, ply_nrm, ply_orm),
        ("spruce", wood_alb, wood_nrm, wood_orm),
        ("frame", frame_alb, frame_nrm, frame_orm),
        ("leather", leath_alb, leath_nrm, leath_orm),
    ):
        p_a = str(tmp_dir / f"{key}_alb.png")
        p_n = str(tmp_dir / f"{key}_nrm.png")
        p_o = str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(p_a)
        Image.fromarray(nrm, "RGB").save(p_n)
        Image.fromarray(orm, "RGB").save(p_o)
        out[key] = (p_a, p_n, p_o)
    return out


# ---------------------------------------------------------------------------
# Blender 3D Hero Open-Cockpit Builder
# ---------------------------------------------------------------------------


def build_ww1_cockpit_glb(spec: Ww1CockpitSpec, exterior_path: Path, output_path: Path,
                          atlas_override: str | None = None) -> None:
    """Build and export a complete WW1 open-cockpit hero GLB fitted to `exterior_path`."""
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from aircraft_common import (
        box,
        cylinder,
        cylinder_between,
        export_glb,
        image_material,
        join_cockpit_meshes,
        join_meshes,
        material,
        mesh_object,
        new_collection,
        reset_scene,
        tube_from_points,
    )
    from cockpit_card_audit import (
        CardRegistry,
        audit_cards,
        create_card,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )
    from build_spitfire_cockpit import bake_contact_ao

    # 1. Extract exterior fuselage & canopy BVHs
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import {exterior_path}: {res}")

    def make_bvh(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            obj = bpy.data.objects.get(n)
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend(
                (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                for t in obj.data.loop_triangles
            )
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    fuse_bvh = make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear"))

    def fuse_outer_x(y: float, z: float) -> float:
        hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
        if hit is not None:
            return abs(hit.x)
        loc, _, _, _ = fuse_bvh.find_nearest(Vector((spec.tub_max_hw + 0.06, y, z)))
        return abs(loc.x) if loc is not None else spec.tub_max_hw + 0.06

    # 2. Generate 2K dial atlas & 512x512 surface maps via system python3 subprocess
    with tempfile.TemporaryDirectory(prefix=f"{spec.aircraft_id}_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / f"{spec.aircraft_id}_cockpit_atlas.png")
        caller_script = (
            Path(sys.argv[sys.argv.index("--python") + 1]).resolve()
            if "--python" in sys.argv and sys.argv.index("--python") + 1 < len(sys.argv)
            else Path(__file__).resolve().parent / f"build_{spec.aircraft_id.replace('-', '_')}_cockpit.py"
        )
        subprocess.run(
            [
                "python3",
                str(caller_script),
                "--gen-maps-dir", str(tmp_dir),
                "--atlas-out", atlas_path,
            ],
            check=True,
        )

        # 3. Build scene & materials
        reset_scene()
        group = new_collection("HeroCockpit")
        live: list[bpy.types.Object] = []
        covers: list[bpy.types.Object] = []
        animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        cards = CardRegistry()
        slots: dict[str, int] = {k: i for i, k in enumerate(spec.dials)}
        slots.update({k: i for i, k in enumerate(spec.placards, len(slots))})

        pfx = spec.aircraft_id.replace("-", "_")

        def s_paths(k: str):
            return (str(tmp_dir / f"{k}_alb.png"), str(tmp_dir / f"{k}_nrm.png"), str(tmp_dir / f"{k}_orm.png"))

        mats = {
            "panel_face": image_material(f"{pfx}CockpitPanelFace", s_paths("dash")[0], s_paths("dash")[1], uv_scale=4.0, orm_path=s_paths("dash")[2]),
            "panel": image_material(f"{pfx}PanelWood", s_paths("dash")[0], s_paths("dash")[1], uv_scale=4.0, orm_path=s_paths("dash")[2]),
            "plywood": image_material(f"{pfx}Plywood", s_paths("plywood")[0], s_paths("plywood")[1], uv_scale=2.2, orm_path=s_paths("plywood")[2]),
            "spruce": image_material(f"{pfx}Spruce", s_paths("spruce")[0], s_paths("spruce")[1], uv_scale=2.6, orm_path=s_paths("spruce")[2]),
            "frame": image_material(f"{pfx}WindscreenFrame", s_paths("frame")[0], s_paths("frame")[1], uv_scale=3.0, orm_path=s_paths("frame")[2]),
            "leather": image_material(f"{pfx}Leather", s_paths("leather")[0], s_paths("leather")[1], uv_scale=3.5, orm_path=s_paths("leather")[2]),
            "black": material(f"{pfx}Enamel", (.024, .024, .026), .38, .08),
            "steel": material(f"{pfx}Steel", (.26, .28, .30), .34, .82),
            "gun_metal": material(f"{pfx}GunMetal", (.09, .10, .11), .36, .86),
            "zinc": material(f"{pfx}Fasteners", (.34, .34, .32), .40, .70),
            "brass": material(f"{pfx}Brass", (.52, .36, .11), .30, .86),
            "copper": material(f"{pfx}Copper", (.56, .28, .12), .34, .86),
            "red": material(f"{pfx}Red", (.48, .042, .026), .42, .05),
            "webbing": material(f"{pfx}Webbing", (.36, .30, .19), .88, .0, double_sided=True),
            "rubber": material(f"{pfx}Rubber", (.048, .048, .046), .86, .02),
            "ink": material(f"{pfx}Needle", (.86, .84, .74), .48, .04),
            "glass": material("CockpitGlass", (.58, .76, .72), .12, alpha=.12, double_sided=True),
            "dial": image_material(f"{pfx}DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }

        for k, mat in mats.items():
            if k in {"glass", "dial"} or not mat.use_nodes:
                continue
            nodes = mat.node_tree.nodes
            links = mat.node_tree.links
            bsdf = nodes.get("Principled BSDF")
            if bsdf is None:
                continue
            vcol = nodes.new("ShaderNodeVertexColor")
            vcol.layer_name = "Color"
            mix = nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            base_in = bsdf.inputs["Base Color"]
            if base_in.is_linked:
                src = base_in.links[0].from_socket
                links.remove(base_in.links[0])
                links.new(src, mix.inputs["A"])
            else:
                mix.inputs["A"].default_value = base_in.default_value
            links.new(vcol.outputs["Color"], mix.inputs["B"])
            links.new(mix.outputs["Result"], base_in)

        def msh(name, verts, faces, mk, smooth=False):
            return mesh_object(name, verts, faces, group, mats[mk], smooth=smooth, split_angle_deg=36.0)

        def crd(name, verts, faces, mk, facing="eye", kind=None):
            obj = create_card(group, name, verts, faces, mats[mk])
            if kind is None:
                kind = ("needle" if name.startswith("Needle")
                        else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
            cards.add(obj, facing, kind)
            return obj

        def bev(obj, w, segs=2):
            if w > 0:
                mod = obj.modifiers.new("Machined edges", "BEVEL")
                mod.width, mod.segments = w, segs
            return obj

        def bx(name, xyz, sz, mk, edge=.0025, rot=(0, 0, 0), smooth=False):
            obj = bev(box(name, xyz, sz, group, mats[mk], rot), edge)
            if smooth:
                for p in obj.data.polygons:
                    p.use_smooth = True
            return obj

        def tb(name, pts, r, mk, res=2):
            return tube_from_points(name, pts, r, group, mats[mk], res)

        def rd(name, a, b, r, mk, n=14):
            return cylinder_between(name, a, b, r, group, mats[mk], vertices=n)

        def dsk(name, xyz, r, d, mk, n=22, ax=(0, 1, 0)):
            return cylinder(name, xyz, r, d, group, mats[mk], axis=ax, vertices=n)

        def plt(name, xz, y, depth, mk, edge=.002):
            n = len(xz)
            faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
            faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
            return bev(msh(name, [(x, y + off, z) for off in (0, depth) for x, z in xz], faces, mk), edge)

        def slb(name, outline, thick, mk):
            n = len(outline)
            faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
            faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
            return msh(name, [tuple(p) for p in outline] + [tuple(p + thick) for p in outline], faces, mk)

        def skn(name, rings, mk, thick=0.0, smooth=True):
            n = len(rings[0])
            obj = msh(
                name, [v for ring in rings for v in ring],
                [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j)
                 for i in range(len(rings) - 1) for j in range(n - 1)],
                mk, smooth,
            )
            if thick:
                mod = obj.modifiers.new("Skin gauge", "SOLIDIFY")
                mod.thickness, mod.offset = thick, 0
            return obj

        def circle(r, y=0.0, segs=32):
            return [(r * math.cos(math.tau * i / segs), y, r * math.sin(math.tau * i / segs)) for i in range(segs)]

        def uv_of(name, u, v):
            i = slots[name]
            return (
                ((i % ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * u) / ATLAS_SIZE,
                1.0 - ((i // ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * (1.0 - v)) / ATLAS_SIZE,
            )

        def badge(name, corners, key):
            obj = crd(name, corners, [(0, 1, 2, 3)], "dial")
            c_uvs = placard_uv_corners(spec.placards[key][2])
            set_card_uvs(obj, lambda vi: uv_of(key, *c_uvs[vi]))
            return obj

        def placard_front(key, x, y, z, w, h, tilt_deg=0.0):
            bx(f"{key} backing", (x, y + .0024, z), (w + .004, .004, h + .004), "brass", .0008, rot=(math.radians(tilt_deg), 0, 0))
            ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
            hw, hh = w * 0.5, h * 0.5
            pts = [
                (x - hw, y + hh * st, z - hh * ct),
                (x + hw, y + hh * st, z - hh * ct),
                (x + hw, y - hh * st, z + hh * ct),
                (x - hw, y - hh * st, z + hh * ct),
            ]
            return badge(f"{key} label", pts, key)

        def placard_side(key, x, y, z, ly, hz, nx=1.0):
            s = 1.0 if nx >= 0 else -1.0
            bx(f"{key} plate", (x - s * .0022, y, z), (.0036, ly + .004, hz + .004), "brass", .0008)
            hy, hh = ly * 0.5, hz * 0.5
            pts = (
                [(x, y - hy, z - hh), (x, y + hy, z - hh), (x, y + hy, z + hh), (x, y - hy, z + hh)]
                if s > 0 else
                [(x, y + hy, z - hh), (x, y - hy, z - hh), (x, y - hy, z + hh), (x, y + hy, z + hh)]
            )
            return badge(f"{key} label", pts, key)

        def pane(name, corners, add_live=True):
            obj = crd(name, corners, [tuple(range(len(corners)))], "glass", facing="any", kind="pane")
            uv = obj.data.uv_layers.new(name="UVMap").data
            c_uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
            for loop in obj.data.loops:
                uv[loop.index].uv = c_uvs[loop.vertex_index]
            if add_live:
                live.append(obj)
            return obj

        def face(name, xyz, r, tile=None):
            verts = circle(r)
            obj = crd(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
            obj.location = xyz
            uv = obj.data.uv_layers.new(name="UVMap").data
            for loop in obj.data.loops:
                vx, _, vz = verts[loop.vertex_index]
                u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
                uv[loop.index].uv = uv_of(tile, u, v) if tile else (u, v)
            return obj

        def needle(name, xyz, r, width=.0014):
            outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r), (0, .93 * r), (-width, .54 * r)]
            obj = crd(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
            obj.location = xyz
            live.append(obj)
            return obj

        def instrument(name, x, y, z, r, action=None, bmat="brass"):
            rear_depth = 0.024 + r * abs(spec.panel_cant) * 1.35
            profile = [
                (1.10, rear_depth), (1.10, -.004), (1.07, -.0085), (1.03, -.0118),
                (.98, -.0128), (.92, -.0085), (.88, -.002),
            ]
            n = 26
            verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in circle(rr * r, y + off, n)]
            msh(
                f"{name} bezel", verts,
                [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                 for i in range(len(profile) - 1) for j in range(n)],
                bmat, True,
            )
            face(f"{name} dial", (x, y - .003, z), .93 * r, name)
            covers.append(face(f"{name} glass", (x, y - .0136, z), .89 * r))
            for dx in (-.79, .79):
                for dz in (-.78, .78):
                    dsk("Screw head", (x + dx * r, y - .003, z + dz * r), .0018, .002, "zinc", 8, (0, -1, 0))
            if action == "horizon":
                live.append(face("HorizonBall", (x, y - .007, z), .77 * r))
            elif action == "card":
                live.append(face("DirectionCard", (x, y - .007, z), .78 * r, "Compass"))
                bx("Lubber index", (x, y - .0105, z + r * .68), (.0020, .003, .009), "ink", .0004)
            elif action:
                needle("Needle" + name, (x, y - .009, z), .89 * r)
                dsk("Pointer boss", (x, y - .011, z), .0032, .0022, "black", 12)

        def y_pan(z: float) -> float:
            return spec.panel_y_mid + (z - spec.panel_z_mid) * spec.panel_cant

        # 4. Cockpit Tub, Plywood Walls, Spruce Longerons, Floorboards, Coaming Rim & Seat
        y0, y1 = spec.tub_y_rear, spec.tub_y_front
        z_fl, z_top = spec.tub_z_floor, spec.tub_z_top
        hw_max = spec.tub_max_hw
        ys = [y0 + i * (y1 - y0) / 18 for i in range(19)]

        def tub_x(y: float, z: float) -> float:
            ox = fuse_outer_x(y, max(z_fl + 0.04, min(z_top - 0.04, z)))
            return min(hw_max, max(0.22, ox - 0.056))

        rings = []
        z_mid1 = z_fl + 0.28 * (z_top - z_fl)
        z_mid2 = z_fl + 0.56 * (z_top - z_fl)
        z_mid3 = z_fl + 0.80 * (z_top - z_fl)
        for y in ys:
            sb = [(0.0, y, z_fl)]
            for z in (z_fl + 0.025, z_mid1, z_mid2, z_mid3, z_top):
                sb.append((tub_x(y, z), y, z))
            pt = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
            rings.append(pt + sb)
        skn("Plywood cockpit tub", rings, "plywood", thick=.007, smooth=True)

        # Forward firewall & rear bulkhead
        fw_hw = hw_max - 0.008
        fw_xz = [
            (-fw_hw, z_fl + .005), (fw_hw, z_fl + .005), (fw_hw + .006, z_mid3),
            (fw_hw - .008, z_top), (fw_hw * 0.65, spec.ws_bot_z - .004),
            (-fw_hw * 0.65, spec.ws_bot_z - .004), (-fw_hw + .008, z_top), (-fw_hw - .006, z_mid3),
        ]
        plt("Forward bulkhead", fw_xz, y1 - .006, .012, "plywood", .002)
        plt("Rear bulkhead", fw_xz, y0 - .008, .014, "plywood", .002)

        # Forward arched coaming deck bridging instrument panel top to windscreen sill
        y_ptop = y_pan(spec.panel_z_top)
        coam_rings = [
            [(-spec.panel_hw, y_ptop, spec.panel_z_top - .030), (-spec.panel_hw * 0.72, y_ptop, spec.panel_z_top),
             (-spec.ws_ctr_hw_bot, y_ptop, spec.panel_z_top + .008), (spec.ws_ctr_hw_bot, y_ptop, spec.panel_z_top + .008),
             (spec.panel_hw * 0.72, y_ptop, spec.panel_z_top), (spec.panel_hw, y_ptop, spec.panel_z_top - .030)],
            [(-spec.ws_side_hw_bot - .008, spec.ws_ctr_y_bot, spec.ws_bot_z - .025),
             (-spec.ws_ctr_hw_bot - .04, spec.ws_ctr_y_bot, spec.ws_bot_z - .003),
             (-spec.ws_ctr_hw_bot, spec.ws_ctr_y_bot, spec.ws_bot_z - .001),
             (spec.ws_ctr_hw_bot, spec.ws_ctr_y_bot, spec.ws_bot_z - .001),
             (spec.ws_ctr_hw_bot + .04, spec.ws_ctr_y_bot, spec.ws_bot_z - .003),
             (spec.ws_side_hw_bot + .008, spec.ws_ctr_y_bot, spec.ws_bot_z - .025)],
        ]
        skn("Forward plywood coaming deck", coam_rings, "plywood", thick=.007, smooth=True)

        # Spruce floorboards & longerons
        y_mid = 0.5 * (y0 + y1)
        tub_len = y1 - y0
        bx("Spruce floor deck", (0.0, y_mid, z_fl + .014), (hw_max * 1.92, tub_len - .02, .020), "spruce", .003)
        for sx in (-0.18, -0.07, 0.07, 0.18):
            bx("Floor heel runner", (sx, y_mid + .02, z_fl + .028), (.034, tub_len - .08, .010), "spruce", .002)

        for side in (-1, 1):
            wx = side * (hw_max - 0.012)
            bx("Upper longeron", (wx, y_mid, z_top - .014), (.022, tub_len - .01, .024), "spruce", .002)
            bx("Mid stringer", (wx, y_mid, z_mid2), (.016, tub_len - .01, .018), "spruce", .002)
            bx("Lower longeron", (wx, y_mid, z_fl + .034), (.022, tub_len - .01, .024), "spruce", .002)
            for t in (0.08, 0.36, 0.64, 0.92):
                yf = y0 + t * tub_len
                bx("Fuselage rib", (wx, yf, 0.5 * (z_fl + z_top)), (.018, .020, (z_top - z_fl) * 0.94), "spruce", .002)
            rd("Rudder control cable", (side * .15, y0 + .02, z_fl + .036), (side * .145, spec.panel_y_mid + .02, z_fl + .095), .0026, "steel", 8)
            rd("Truss wire", (wx - side * .010, y0 + .06, z_fl + .04), (wx - side * .010, y_mid, z_top - .02), .0022, "steel", 6)

        # Padded brown cowhide leather open-cockpit horseshoe coaming collar (wraps around rear & sides
        # of the cockpit opening without crossing in front of the instrument panel!)
        coam_cy = 0.5 * (y0 + spec.ws_side_y_bot)
        coam_ry = max(0.22, 0.5 * (spec.ws_side_y_bot - y0))
        coam_rx = hw_max - 0.012
        a0, a1 = 0.30 * math.pi, 1.70 * math.pi
        coam_pts = [
            (coam_rx * math.sin(a0 + (a1 - a0) * i / 28),
             coam_cy + coam_ry * math.cos(a0 + (a1 - a0) * i / 28),
             z_top + 0.006 + 0.012 * (math.cos(a0 + (a1 - a0) * i / 28) ** 2))
            for i in range(29)
        ]
        tb("Leather cockpit coaming rim", coam_pts, .016, "leather", res=3)

        # Pilot bucket seat, leather cushion & headrest pad
        seat_y = y0 + 0.16
        tub_h = z_top - z_fl
        back_h = 0.450 if tub_h >= 0.70 else max(0.28, tub_h - 0.21)
        back_cz = z_fl + 0.400 if tub_h >= 0.70 else z_fl + 0.175 + 0.5 * back_h
        pad_h = 0.350 if tub_h >= 0.70 else max(0.22, back_h - 0.08)
        bx("Seat pan", (0.0, seat_y, z_fl + .145), (.350, .275, .034), "plywood", .010)
        bx("Seat leather cushion", (0.0, seat_y + .005, z_fl + .176), (.310, .245, .036), "leather", .012, smooth=True)
        bx("Seat backrest", (0.0, y0 + .040, back_cz), (.325, .032, back_h), "plywood", .008, (.05, 0, 0))
        bx("Seat back pad", (0.0, y0 + .062, back_cz + .005), (.280, .028, pad_h), "leather", .008, (.05, 0, 0), smooth=True)
        bx("Leather headrest cushion", (0.0, y0 + .032, z_top + .018), (.158, .042, .074), "leather", .010, smooth=True)
        for sx in (-.135, .135):
            for sy_s in (seat_y - .10, seat_y + .09):
                rd("Seat leg", (sx, sy_s, z_fl + .018), (sx, sy_s, z_fl + .138), .011, "steel", 10)

        # 5. Open-Cockpit 3-Panel Aero Windscreen (`ArmourPane` + `HoodPane` + brass U-channel frames)
        dy_in = -0.0020
        bl = (-spec.ws_side_hw_bot, spec.ws_side_y_bot + dy_in, spec.ws_bot_z)
        fl = (-spec.ws_ctr_hw_bot, spec.ws_ctr_y_bot + dy_in, spec.ws_bot_z)
        fr = (spec.ws_ctr_hw_bot, spec.ws_ctr_y_bot + dy_in, spec.ws_bot_z)
        br = (spec.ws_side_hw_bot, spec.ws_side_y_bot + dy_in, spec.ws_bot_z)
        tl = (-spec.ws_side_hw_top, spec.ws_side_y_top + dy_in, spec.ws_top_z)
        ufl = (-spec.ws_ctr_hw_top, spec.ws_ctr_y_top + dy_in, spec.ws_top_z)
        ufr = (spec.ws_ctr_hw_top, spec.ws_ctr_y_top + dy_in, spec.ws_top_z)
        tr = (spec.ws_side_hw_top, spec.ws_side_y_top + dy_in, spec.ws_top_z)

        pane("ArmourPane", [fl, fr, ufr, ufl], add_live=True)
        hp_l = create_card(group, "HoodPane", [bl, fl, ufl, tl], [(0, 1, 2, 3)], mats["glass"])
        hp_r = create_card(group, "HoodPaneR", [fr, br, tr, ufr], [(0, 1, 2, 3)], mats["glass"])
        hood_j = join_cockpit_meshes("HoodPane", [hp_l, hp_r], group)
        hood_j.data.name = "HoodPane"
        cards.add(hood_j, "any", "pane")
        live.append(hood_j)

        r_f = 0.0038
        tb("Windscreen top rail", [tl, ufl, ufr, tr], r_f, "frame", res=2)
        tb("Windscreen sill rail", [bl, fl, fr, br], r_f * 1.15, "frame", res=2)
        rd("Windscreen post OL", bl, tl, r_f, "frame", 10)
        rd("Windscreen post IL", fl, ufl, r_f * 0.85, "frame", 10)
        rd("Windscreen post IR", fr, ufr, r_f * 0.85, "frame", 10)
        rd("Windscreen post OR", br, tr, r_f, "frame", 10)
        rd("Windscreen sill mount L", (-(hw_max - 0.012), spec.ws_side_y_bot + dy_in, z_top - .012), bl, .0058, "frame", 10)
        rd("Windscreen sill mount R", (hw_max - 0.012, spec.ws_side_y_bot + dy_in, z_top - .012), br, .0058, "frame", 10)

        # Spec 0188: Optical exit-pupil reticle disc (`ReflectorPane`) seated cleanly inside the
        # hollow exterior `SightOpticalTube` at exact pilot eye Z (clipped circular in shader,
        # shown only when an optical tube sight is selected; hidden for iron sights!).
        ry = spec.optical_disc_y if abs(spec.optical_disc_y) > 1e-4 else (spec.ws_ctr_y_bot + 0.04)
        rz = spec.eye_blender[2]
        rh = spec.optical_disc_r
        pane("ReflectorPane", [(-rh, ry, rz - rh), (rh, ry, rz - rh), (rh, ry, rz + rh), (-rh, ry, rz + rh)], add_live=True)

        # Physical 3D WW1 gunsight (Aldis 1x optical tube OR iron ring-and-bead) & MG breeches
        # (Skip duplicate breeches/ring-sight when donor exterior GLB already renders crisp 3D guns + sight!)
        if spec.aldis_sight:
            rd("Aldis sight tube", (0.0, spec.ws_ctr_y_top - .05, spec.ws_bot_z + .072),
               (0.0, spec.ws_ctr_y_bot + .01, spec.ws_bot_z + .072), .014, "brass", 16)
            rd("Aldis sight post", (0.0, spec.ws_ctr_y_bot - .03, spec.ws_bot_z - .015),
               (0.0, spec.ws_ctr_y_bot - .03, spec.ws_bot_z + .065), .006, "brass", 10)
        elif not spec.donor_has_guns:
            s_y = spec.ws_ctr_y_bot - 0.03
            rd("Ring sight post", (0.0, s_y, spec.ws_bot_z - .015), (0.0, s_y, spec.ws_bot_z + .048), .004, "brass", 8)
            r_pts = [(0.020 * math.cos(math.tau * k / 24), s_y, spec.ws_bot_z + .068 + 0.020 * math.sin(math.tau * k / 24)) for k in range(25)]
            tb("Ring sight hoop", r_pts, .0024, "brass", res=2)

        if not spec.donor_has_guns:
            gun_xs = (-0.115, 0.115) if spec.twin_guns else (0.0,)
            for gx in gun_xs:
                bx("MG breech housing", (gx, spec.ws_ctr_y_bot - .060, spec.ws_bot_z - .022), (.052, .112, .058), "gun_metal", .004)
                rd("MG charging handle", (gx + (0.024 if gx >= 0 else -0.024), spec.ws_ctr_y_bot - .070, spec.ws_bot_z - .014),
                   (gx + (0.048 if gx >= 0 else -0.048), spec.ws_ctr_y_bot - .070, spec.ws_bot_z - .014), .006, "steel", 8)

        # 6. Animated WW1 Control Column (`ControlColumn` with twin-handle / spade grip + blip-switch button!)
        stick_y = y_mid + 0.02
        piv = (0.0, stick_y, z_fl + 0.026)
        bx("Stick gimbal box", (0.0, stick_y, z_fl + 0.022), (.078, .095, .038), "steel", .004)
        rd("Aileron torque tube", (0.0, y0 + .01, z_fl + .026), (0.0, y1 - .01, z_fl + .026), .015, "steel", 12)
        z_grip = z_top - 0.30
        stick_parts = [
            tb("Control stick shaft", [(0.0, stick_y, z_fl + .024), (0.0, stick_y + .010, 0.5 * (z_fl + z_grip)), (0.0, stick_y - .018, z_grip)], .013, "steel", 3),
            rd("Control stick crossbar", (-0.072, stick_y - .018, z_grip), (0.072, stick_y - .018, z_grip), .010, "steel", 12),
            rd("Control stick grip L", (-0.072, stick_y - .022, z_grip - .048), (-0.072, stick_y - .016, z_grip + .048), .014, "rubber", 14),
            rd("Control stick grip R", (0.072, stick_y - .022, z_grip - .048), (0.072, stick_y - .016, z_grip + .048), .014, "rubber", 14),
            # Brass blip-switch thumb button (coupe-contact) on port grip + twin gun firing triggers
            dsk("Blip switch button", (-0.062, stick_y - .018, z_grip + .032), .008, .016, "brass", 12, (1, 0, 0)),
            dsk("Gun trigger lever", (0.064, stick_y - .010, z_grip + .018), .007, .018, "brass", 12, (0, 1, 0)),
        ]
        animated_specs.append(("ControlColumn", stick_parts, piv, None))

        # 7. Animated Wooden Rudder Bar Pedals (`RudderPedalLeft` / `RudderPedalRight`)
        ry_bar = spec.panel_y_mid + 0.03
        rz_bar = z_fl + 0.105
        rd("Rudder bar pivot post", (0.0, ry_bar, z_fl + .020), (0.0, ry_bar, rz_bar + .018), .015, "steel", 12)
        bx("Rudder bar beam", (0.0, ry_bar, rz_bar), (.280, .030, .032), "spruce", .004)
        for side, pname in ((-1, "RudderPedalLeft"), (1, "RudderPedalRight")):
            px = side * 0.150
            ppiv = (px, ry_bar, rz_bar)
            ped_parts = [
                bx(f"{pname} footplate", (px, ry_bar - .012, rz_bar + .005), (.076, .015, .105), "spruce", .004, (-0.16, 0, 0)),
                bx(f"{pname} heel bar", (px, ry_bar - .024, rz_bar - .046), (.080, .032, .015), "steel", .003),
                rd(f"{pname} toe strap", (px - .032, ry_bar - .022, rz_bar + .028), (px + .032, ry_bar - .022, rz_bar + .028), .0055, "leather", 8),
            ]
            animated_specs.append((pname, ped_parts, ppiv, None))

        # 8. Instrument Panel (`CockpitPanelFace`) + 1:1 `Fit.Ww1Scout` Gauges
        phw, pz0, pz1 = spec.panel_hw, spec.panel_z_bot, spec.panel_z_top
        pz_mid = 0.5 * (pz0 + pz1)
        panel_xz = [
            (-phw, pz0), (phw, pz0), (phw + .008, pz_mid), (phw * 0.94, pz1 - .045),
            (phw * 0.72, pz1 - .010), (phw * 0.40, pz1), (-phw * 0.40, pz1),
            (-phw * 0.72, pz1 - .010), (-phw * 0.94, pz1 - .045), (-phw - .008, pz_mid),
        ]
        face_verts = [(x, y_pan(z) - .002, z) for x, z in panel_xz]
        slb("Instrument panel carrier", [Vector((x, y_pan(z), z)) for x, z in panel_xz], Vector((0.0, .026, 0.0)), "panel")
        msh("Instrument panel face", face_verts, [tuple(range(len(panel_xz)))], "panel_face")

        # Under-panel crossbar anchoring panel to both sidewalls
        y_bot = y_pan(pz0 + .004)
        bar_parts = [rd("Under-panel crossbar", (-hw_max, y_bot + .004, pz0 + .004), (hw_max, y_bot + .004, pz0 + .004), .011, "spruce", 12)]
        for sx in (-phw * 0.75, -phw * 0.28, phw * 0.28, phw * 0.75):
            bar_parts.append(bx("Crossbar saddle", (sx, y_bot + .012, pz0 + .008), (.020, .024, .022), "brass", .003))
        join_meshes("Under-panel crossbar", bar_parts, group)

        # Two crisp instrument rows + lower utility strip scaled to panel_hw / [pz0, pz1]
        z_r1 = pz0 + 0.76 * (pz1 - pz0)
        z_r2 = pz0 + 0.42 * (pz1 - pz0)
        z_r3 = pz0 + 0.14 * (pz1 - pz0)
        sx1, sx2 = phw * 0.40, phw * 0.76
        gauges = (
            ("Rpm", -sx2, z_r1 - .020, .028, "needle", "brass"),
            ("Direction", -sx1, z_r1, .028, "card", "brass"),
            ("Turn", 0.0, z_r1, .030, "needle", "brass"),
            ("Altitude", sx1, z_r1, .030, "needle", "brass"),
            ("Airspeed", sx2, z_r1 - .020, .028, "needle", "brass"),
            ("OilTemp", -sx2, z_r2, .024, "needle", "brass"),
            ("Boost", -sx1, z_r2, .026, "needle", "brass"),
            ("Horizon", 0.0, z_r2, .030, "horizon", "brass"),
            ("Climb", sx1, z_r2, .028, "needle", "brass"),
            ("Coolant", sx2, z_r2, .024, "needle", "brass"),
            ("Clock", -sx1, z_r3, .019, None, "brass"),
            ("Fuel", sx1, z_r3, .020, "needle", "brass"),
        )
        for gname, gx, gz, gr, gact, bmat in gauges:
            # Offset dial forward by r * panel_cant so the lower bezel/face clears the canted dashboard cleanly
            y_dial = y_pan(gz) - gr * abs(spec.panel_cant) - 0.0025
            instrument(gname, gx, y_dial, gz, gr, gact, bmat=bmat)

        # Altimeter thousands sub-dial & live needle
        y_alt = y_pan(z_r1) - 0.030 * abs(spec.panel_cant) - 0.0025
        face("Altimeter thousands inset", (sx1, y_alt - .010, z_r1 - .011), .010, "AltitudeThousands")
        needle("NeedleAltitudeThousands", (sx1, y_alt - .013, z_r1 - .011), .010, .0008)

        # Live SlipBall in inclinometer raceway
        y_trn = y_pan(z_r1) - 0.030 * abs(spec.panel_cant) - 0.0025
        live.append(dsk("SlipBall", (0.0, y_trn - .012, z_r1 - .013), .0032, .005, "ink", 14))

        # Limits brass placard + rotary magneto switch
        tilt_p = -math.degrees(math.atan(spec.panel_cant))
        if "Limits" in spec.placards:
            placard_front("Limits", 0.0, y_pan(z_r3) - .009, z_r3, .112, .026, tilt_deg=tilt_p)

        # Pedestal magnetic compass below panel
        comp_z = pz0 - 0.088
        c_ctr = Vector((0.0, spec.panel_y_mid - 0.075, comp_z))
        c_n = Vector((0.0, -math.cos(math.radians(66.0)), math.sin(math.radians(66.0)))).normalized()
        comp_parts = [
            rd("Compass floor post", (0.0, spec.panel_y_mid - .065, z_fl + .022), tuple(c_ctr - c_n * .018), .012, "spruce", 12),
            dsk("Magnetic compass bowl", tuple(c_ctr - c_n * .018), .040, .030, "brass", 24, tuple(c_n)),
            rd("Compass mount L", (-.036, spec.panel_y_mid - .068, comp_z), (-.040, y_bot + .004, pz0 + .004), .0055, "brass", 10),
            rd("Compass mount R", (.036, spec.panel_y_mid - .068, comp_z), (.040, y_bot + .004, pz0 + .004), .0055, "brass", 10),
        ]
        join_meshes("Magnetic compass assembly", comp_parts, group)
        cc_obj = face("CompassCard", tuple(c_ctr + c_n * .004), .032, "Compass")
        cc_obj.rotation_euler = (-math.radians(66.0), 0.0, 0.0)
        live.append(cc_obj)

        # 9. Port Sidewall Throttle / Air-Mixture Quadrant (+ Optional Trim Wheel) & Starboard Pulsometer / Hand Pump
        qy = y_mid + 0.04
        qz = z_top - 0.255
        wx_l = -tub_x(qy, qz)
        wx_r = tub_x(y_mid, z_top - 0.28)
        qx = wx_l + 0.036
        quad = [bx("Port throttle quadrant", (qx, qy, qz), (.060, .160, .064), "brass", .004)]
        for my in (qy - .055, qy + .055):
            quad.append(rd("Quadrant wall stay", (qx, my, qz), (wx_l - .004, my, qz), .007, "steel", 10))
        for lx, ly_t, lz_t, gmat, lname, anim in (
            (qx - .012, qy + .035, qz + .115, "black", "Throttle", "ThrottleLever"),
            (qx + .012, qy - .015, qz + .095, "red", "Mixture", "MixtureLever"),
        ):
            quad.append(bx("Quadrant slot", (lx, qy, qz + .032), (.009, .105, .008), "black", .002))
            arm = [rd(f"{lname} lever arm", (lx, qy, qz), (lx, ly_t, lz_t), .0055, "brass", 10)]
            arm.append(rd(f"{lname} grip", (lx - .016, ly_t, lz_t), (lx + .016, ly_t, lz_t), .010, gmat, 14))
            animated_specs.append((anim, arm, (lx, qy, qz), None))
        join_meshes("Port throttle quadrant assembly", quad, group)
        if "Power" in spec.placards:
            placard_side("Power", qx + .032, qy, qz + .014, .096, .028, nx=1.0)

        if spec.has_trim_wheel:
            tx, ty, tz = wx_l + 0.032, y_mid - 0.13, z_top - 0.33
            bx("Trim wheel housing", (tx, ty, tz), (.052, .120, .060), "spruce", .004)
            rd("Trim housing mount", (tx, ty, tz), (wx_l - .004, ty, tz), .008, "steel", 10)
            wx_w = tx + 0.032
            wr = 0.042
            r_pts = [(wx_w, ty + wr * math.cos(math.tau * i / 24), tz + .006 + wr * math.sin(math.tau * i / 24)) for i in range(25)]
            wp = [tb("Trim wheel rim", r_pts, .006, "black", 2), rd("Trim wheel axle", (tx, ty, tz + .006), (wx_w + .006, ty, tz + .006), .007, "brass", 10)]
            for k in range(4):
                a = math.tau * k / 4.0
                wp.append(rd("Trim wheel spoke", (wx_w, ty, tz + .006), (wx_w, ty + wr * math.cos(a), tz + .006 + wr * math.sin(a)), .0032, "brass", 8))
            animated_specs.append(("ElevatorTrimWheel", wp, (wx_w, ty, tz + .006), None))

        # Starboard sidewall: brass fuel pressure hand-pump + magneto switch box (+ glass castor-oil pulsometer on rotaries!)
        px_r = wx_r - 0.030
        pump_parts = [
            rd("Brass fuel hand pump", (px_r, y_mid + .06, z_top - .40), (px_r, y_mid + .06, z_top - .20), .015, "brass", 14),
            rd("Fuel pump stay", (px_r, y_mid + .06, z_top - .32), (wx_r + .004, y_mid + .06, z_top - .32), .007, "brass", 8),
            rd("Fuel pump stay top", (px_r, y_mid + .06, z_top - .22), (wx_r + .004, y_mid + .06, z_top - .22), .007, "brass", 8),
            rd("Fuel pump handle", (px_r - .024, y_mid + .06, z_top - .195), (px_r + .024, y_mid + .06, z_top - .195), .008, "spruce", 10),
        ]
        if spec.is_rotary:
            pump_parts.append(rd("Castor oil pulsometer", (px_r, y_mid - .06, z_top - .30), (px_r, y_mid - .06, z_top - .20), .016, "copper", 14))
            pump_parts.append(rd("Pulsometer stay", (px_r, y_mid - .06, z_top - .25), (wx_r + .004, y_mid - .06, z_top - .25), .007, "brass", 8))
            pump_parts.append(rd("Oil feed tube", (px_r, y_mid - .06, z_top - .25), (px_r, y_mid + .06, z_top - .25), .005, "copper", 8))
        join_meshes("Starboard fuel and oil fittings", pump_parts, group)
        if "Ignition" in spec.placards:
            placard_side("Ignition", px_r - .024, y_mid - .06, z_top - .17, .088, .026, nx=-1.0)

        # 10. Shadow Proxy
        s_rings = []
        for y in (y0 + .01, y_mid, y1 - .01):
            ox = min(hw_max - 0.004, fuse_outer_x(y, z_mid2) - 0.060)
            s_rings.append([(ox * 0.72, y, z_top - .01), (ox, y, z_mid2), (.78 * ox, y, z_fl + .01),
                            (-.78 * ox, y, z_fl + .01), (-ox, y, z_mid2), (-ox * 0.72, y, z_top - .01)])
        live.append(skn("CabinShadowTub", s_rings, "frame", smooth=False))
        live.append(plt("CabinShadowPanel", panel_xz, spec.panel_y_mid + .012, .010, "frame", 0))
        aft_xz = [(-hw_max + .01, z_fl + .01), (hw_max - .01, z_fl + .01), (hw_max - .01, z_top - .01), (-hw_max + .01, z_top - .01)]
        live.append(plt("CabinShadowHeadPlate", aft_xz, y0 + .005, .008, "frame", 0))

        # 11. Audit cards, join static/animated meshes, bake ContactAO, export GLB!
        stray = unregistered_atlas_objects(group, cards, [mats["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(cards, pilot_eye_blender(spec.aircraft_id), spec.aircraft_id)

        for obj in covers:
            obj.data.materials[0] = mats["glass"]
        live.append(join_cockpit_meshes("GaugeGlazing", covers, group))

        dial_mat_name = mats["dial"].name

        def assign_cubic_uvs(obj):
            mesh = obj.data
            uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
            uv_data = uv_layer.data
            dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == dial_mat_name), -1)
            mw = obj.matrix_world
            for poly in mesh.polygons:
                if poly.material_index == dial_idx:
                    continue
                n = poly.normal
                ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
                for li in poly.loop_indices:
                    v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                    uv_data[li].uv = (v.x, v.y) if (az >= ax and az >= ay) else ((v.y, v.z) if ax >= ay else (v.x, v.z))

        def bake_vtx_ao(obj):
            data = obj.data
            uv2 = data.uv_layers.get("ContactAO")
            if uv2 is None:
                return
            dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == dial_mat_name), -1)
            col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
            uv2_data = uv2.data
            rgba = [1.0] * (len(data.loops) * 4)
            for poly in data.polygons:
                is_dial = poly.material_index == dial_idx
                for li in poly.loop_indices:
                    ao = 1.0 if is_dial else max(0.45, min(1.0, uv2_data[li].uv[0] * 1.06))
                    base = li * 4
                    rgba[base] = rgba[base + 1] = rgba[base + 2] = ao
                    rgba[base + 3] = 1.0
            col_attr.data.foreach_set("color", rgba)

        for obj in list(group.objects):
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in live:
                assign_cubic_uvs(obj)

        animated_nodes = {}
        animated_pivots = {}
        for node_name, parts, pivot, parent_name in animated_specs:
            pvec = Vector(pivot)
            joined = join_cockpit_meshes(node_name, parts, group)
            joined.data.name = node_name
            bpy.context.view_layer.objects.active = joined
            for mod in list(joined.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pvec
            joined.matrix_world.identity()
            if parent_name is not None:
                joined.parent = animated_nodes[parent_name]
                joined.location = pvec - animated_pivots[parent_name]
            else:
                joined.location = pvec
            assign_cubic_uvs(joined)
            animated_nodes[node_name] = joined
            animated_pivots[node_name] = pvec
            live.append(joined)

        structure = join_cockpit_meshes("CockpitStructure", [o for o in group.objects if o not in live], group)
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.context.view_layer.update()

        ao_targets = [structure, *animated_nodes.values()]
        bvh_verts, bvh_tris, off = [], [], 0
        for ao_obj in ao_targets:
            ao_obj.data.calc_loop_triangles()
            mw = ao_obj.matrix_world
            bvh_verts.extend(mw @ v.co for v in ao_obj.data.vertices)
            bvh_tris.extend(tuple(idx + off for idx in t.vertices) for t in ao_obj.data.loop_triangles)
            off += len(ao_obj.data.vertices)
        combined_bvh = BVHTree.FromPolygons(bvh_verts, bvh_tris, all_triangles=True)
        for ao_obj in ao_targets:
            bake_contact_ao(ao_obj, combined_bvh)
            bake_vtx_ao(ao_obj)

        tris = sum(len(o.data.loop_triangles) for o in group.objects if o.type == "MESH" and (o.data.calc_loop_triangles() or True))
        print(f"[{spec.aircraft_id}-cockpit] {tris:,} triangles before export -> {output_path}")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output_path), list(group.objects))
