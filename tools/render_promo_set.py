#!/usr/bin/env python3
"""Curated 40-video WW2 promotional showcase batch renderer for Iron Skies.

Renders 40 1080p60 MP4 videos in ``build/youtube-clips/promo-set-40/`` covering:
- Group A (01-12): Cockpit views across diverse aircraft, altitudes, and weather
  combining steady forward holds with natural pilot look-around sequences.
- Group B (13-22): Low-altitude cockpit ground-object fixation flybys past iconic
  historical landmarks.
- Group C (23-36): 4-engine heavy bomber (B-17G, B-24J, Lancaster B.I, Halifax B.III)
  open bomb-bay sequential intervalometer stick drops over urban areas with visible
  building destruction.
- Group D (37-40): Exterior open bomb-bay stick bombing passes and 4-engine bomber
  cockpit look-around flights.

Usage:
    python3 tools/render_promo_set.py --list
    python3 tools/render_promo_set.py --dry-run --only 1,13,23
    python3 tools/render_promo_set.py --resume
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAPTURE_SCRIPT = ROOT / "tools" / "capture_showcase_clip.sh"
DEFAULT_OUT_DIR = ROOT / "build" / "youtube-clips" / "promo-set-40"

GRAVITY = 9.80665
CRUISE_SPEED_MS = 120.0

# Exact grid centres (EPSG:32630 relative to europe-1944 origin)
POS = {
    "dover_cliffs": (112600.0, 217800.0),
    "normandy_omaha": (-37600.0, 15500.0),
    "alps_zermatt": (640300.0, -302400.0),
    "alps_montblanc": (785000.0, -214000.0),
    "tatras": (1481880.0, 250690.0),
    "berlin_mitte": (917150.0, 490820.0),
    "cologne_center": (507600.0, 235030.0),
    "edinburgh": (-203260.0, 745650.0),
    "caen_center": (385.0, -4000.0),
    "caen_castle_town": (680.0, -3920.0),
    "rome_center": (1095385.0, -698505.0),
    "norway_fjord": (323720.0, 1356520.0),
    "london_city": (9200.0, 254900.0),
    "vienna_center": (1244340.0, 68520.0),
    "hamburg_center": (667140.0, 557230.0),
    "essen_center": (503300.0, 292940.0),
    "plzen_center": (985520.0, 185330.0),
    "munich_center": (892020.0, -20180.0),
    "bremen_center": (597470.0, 491210.0),
    "nuremberg_center": (827070.0, 118450.0),
    "le_havre_center": (33540.0, 31820.0),
    "dresden_center": (977960.0, 334750.0),
    "frankfurt_center": (642730.0, 161390.0),
    "rotterdam_center": (322350.0, 323850.0),
    # Exact built landmark centres from landmarks.json
    "lm_tower_bridge": (11457.75, 254859.58),
    "lm_eiffel_tower": (196769.84, -30014.18),
    "lm_cologne_cathedral": (507391.30, 235431.89),
    "lm_prague_castle": (1049592.04, 240116.08),
    "lm_colosseum": (1095302.85, -699964.34),
    "lm_brandenburg": (915744.56, 490306.53),
    "lm_antwerp_cathedral": (325064.83, 245155.69),
    "lm_vienna_stephansdom": (1244275.00, 68537.70),
}


@dataclass
class PromoClip:
    index: int
    slug: str
    group: str
    title: str
    aircraft: str
    weather: str
    seconds: int
    altitude_agl: float
    heading_deg: float
    sun_elevation: float
    camera: str
    spawn_east: float | None = None
    spawn_north: float | None = None
    spawn_lat: float | None = None
    spawn_lon: float | None = None
    globe: bool = False
    loadout: str | None = None
    release_at: float | None = None
    release_interval: float | None = None
    cockpit_fov: float = 72.0
    cockpit_keyframes: str | None = None
    cockpit_sway: str | None = None
    cockpit_fixate_offset: str | None = None
    cockpit_fixate_latlon: str | None = None
    bombbay_open: bool = False
    bombbay_cut_at: float | None = None
    cam_fixed_offset: str | None = None
    cam_fixed_target: str | None = None
    cam_fixed_post_pan: str | None = None
    extra_flags: list[str] = field(default_factory=list)


def _ballistic_fall_time(alt_agl: float) -> float:
    """Drag-adjusted bomb fall time from level cruise."""
    t_vac = math.sqrt(2.0 * max(20.0, alt_agl) / GRAVITY)
    drag_scale = 1.06 + min(0.05, alt_agl / 40000.0)
    return t_vac * drag_scale


def _ballistic_range(alt_agl: float) -> float:
    t_vac = math.sqrt(2.0 * max(20.0, alt_agl) / GRAVITY)
    return CRUISE_SPEED_MS * t_vac * 0.96


def make_cockpit_look_clip(
    index: int,
    slug: str,
    title: str,
    aircraft: str,
    weather: str,
    pos_key: str,
    altitude_agl: float,
    heading_deg: float,
    sun_elevation: float,
    seconds: int = 18,
    keyframes: str = "0:0:-5,3:0:-5,6:-52:-9,8.5:-52:-9,12:48:-7,14.5:48:-7,17:0:-5,18:0:-5",
    fov: float = 72.0,
) -> PromoClip:
    e, n = POS[pos_key]
    return PromoClip(
        index=index,
        slug=slug,
        group="A_cockpit_look",
        title=title,
        aircraft=aircraft,
        weather=weather,
        seconds=seconds,
        altitude_agl=altitude_agl,
        heading_deg=heading_deg,
        sun_elevation=sun_elevation,
        camera="cockpit",
        spawn_east=e,
        spawn_north=n,
        cockpit_fov=fov,
        cockpit_keyframes=keyframes,
    )


def make_fixation_clip(
    index: int,
    slug: str,
    title: str,
    aircraft: str,
    weather: str,
    lm_key: str,
    altitude_agl: float,
    sun_elevation: float,
    side_m: float = 290.0,
    fwd_m: float = 820.0,
    target_h_m: float = 35.0,
    seconds: int = 16,
    return_at: float = 11.2,
    heading_deg: float = 0.0,
) -> PromoClip:
    te, tn = POS[lm_key]
    hdg = math.radians(heading_deg)
    fwd_e, fwd_n = math.sin(hdg), math.cos(hdg)
    right_e, right_n = fwd_n, -fwd_e
    se = te - right_e * side_m - fwd_e * fwd_m
    sn = tn - right_n * side_m - fwd_n * fwd_m
    return PromoClip(
        index=index,
        slug=slug,
        group="B_lowalt_fixate",
        title=title,
        aircraft=aircraft,
        weather=weather,
        seconds=seconds,
        altitude_agl=altitude_agl,
        heading_deg=heading_deg,
        sun_elevation=sun_elevation,
        camera="cockpit",
        spawn_east=round(se, 1),
        spawn_north=round(sn, 1),
        cockpit_fov=72.0,
        cockpit_fixate_offset=f"{side_m:.0f},{fwd_m:.0f},{target_h_m:.0f},1.2,{return_at:.1f}",
    )


def make_bombbay_urban_clip(
    index: int,
    slug: str,
    title: str,
    aircraft: str,
    loadout: str,
    n_bombs: int,
    interval_s: float,
    weather: str,
    target_key: str,
    altitude_agl: float,
    sun_elevation: float,
    continuous_bay: bool = False,
    heading_deg: float = 0.0,
    side_vantage_m: float = 280.0,
    release_at: float = 2.0,
) -> PromoClip:
    te, tn = POS[target_key]
    t_fall = _ballistic_fall_time(altitude_agl)
    horiz_drop = _ballistic_range(altitude_agl)
    stick_dur = max(0.0, (n_bombs - 1) * interval_s)
    lead_m = (release_at + 0.5 * stick_dur) * CRUISE_SPEED_MS + horiz_drop

    hdg = math.radians(heading_deg)
    fwd_e, fwd_n = math.sin(hdg), math.cos(hdg)
    se = te - fwd_e * lead_m
    sn = tn - fwd_n * lead_m

    t_first_impact = release_at + t_fall
    t_last_impact = release_at + stick_dur + t_fall
    seconds = int(math.ceil(t_last_impact + 6.5))

    cut_at = None
    cam_fixed = None
    cam_target = None
    post_pan = None
    if not continuous_bay:
        cut_at = round(max(release_at + min(stick_dur, 6.0) + 1.0, t_first_impact - 3.3), 1)
        cut_at = round(min(cut_at, t_first_impact - 2.0), 1)
        vantage_fwd = round(lead_m + 360.0, 1)
        vantage_up = round(-0.50 * altitude_agl, 1)
        cam_fixed = f"{side_vantage_m:.0f},{vantage_fwd:.0f},{vantage_up:.0f},42"
        cam_target = "bombs"
        post_pan = "0,140,0,4.5,6.0"

    return PromoClip(
        index=index,
        slug=slug,
        group="C_bombbay_urban",
        title=title,
        aircraft=aircraft,
        loadout=loadout,
        weather=weather,
        seconds=seconds,
        altitude_agl=altitude_agl,
        heading_deg=heading_deg,
        sun_elevation=sun_elevation,
        camera="bombbay",
        spawn_east=round(se, 1),
        spawn_north=round(sn, 1),
        release_at=release_at,
        release_interval=interval_s,
        bombbay_open=True,
        bombbay_cut_at=cut_at,
        cam_fixed_offset=cam_fixed,
        cam_fixed_target=cam_target,
        cam_fixed_post_pan=post_pan,
    )


def make_external_openbay_clip(
    index: int,
    slug: str,
    title: str,
    aircraft: str,
    loadout: str,
    n_bombs: int,
    interval_s: float,
    weather: str,
    target_key: str,
    altitude_agl: float,
    sun_elevation: float,
    heading_deg: float = 0.0,
    release_at: float = 2.0,
) -> PromoClip:
    te, tn = POS[target_key]
    t_fall = _ballistic_fall_time(altitude_agl)
    horiz_drop = _ballistic_range(altitude_agl)
    stick_dur = max(0.0, (n_bombs - 1) * interval_s)
    lead_m = (release_at + 0.5 * stick_dur) * CRUISE_SPEED_MS + horiz_drop

    hdg = math.radians(heading_deg)
    fwd_e, fwd_n = math.sin(hdg), math.cos(hdg)
    se = te - fwd_e * lead_m
    sn = tn - fwd_n * lead_m
    t_last_impact = release_at + stick_dur + t_fall
    seconds = int(math.ceil(t_last_impact + 6.0))
    vantage_fwd = 1220.0
    vantage_up = -160.0

    return PromoClip(
        index=index,
        slug=slug,
        group="D_ext_and_bomber_cockpit",
        title=title,
        aircraft=aircraft,
        loadout=loadout,
        weather=weather,
        seconds=seconds,
        altitude_agl=altitude_agl,
        heading_deg=heading_deg,
        sun_elevation=sun_elevation,
        camera="chase",
        spawn_east=round(se, 1),
        spawn_north=round(sn, 1),
        release_at=release_at,
        release_interval=interval_s,
        bombbay_open=True,
        cam_fixed_offset=f"155,{vantage_fwd:.0f},{vantage_up:.0f},40",
        cam_fixed_target="bombs",
        cam_fixed_post_pan="0,120,0,4.5,5.5",
    )


def build_roster() -> list[PromoClip]:
    return [
        # --- Group A: 12 Cockpit Still + Look-Around across aircraft, altitudes & weather ---
        make_cockpit_look_clip(
            1, "cockpit_spitfire_mk9_dover_cliffs",
            "Spitfire LF Mk IX low coastal patrol past White Cliffs of Dover",
            "spitfire-mk9", "channel-front", "dover_cliffs",
            altitude_agl=320, heading_deg=35, sun_elevation=16, seconds=17,
            keyframes="0:0:-5,3:0:-5,6:-55:-10,8.5:-55:-10,11.5:48:-6,14:48:-6,16:0:-5,17:0:-5",
        ),
        make_cockpit_look_clip(
            2, "cockpit_p51d_normandy_overlord",
            "P-51D-25 Mustang cockpit sweep along Normandy Overlord coast",
            "p51d-25", "06-normandy-overlord-front", "normandy_omaha",
            altitude_agl=560, heading_deg=110, sun_elevation=18, seconds=18,
            keyframes="0:0:-4,2.8:0:-4,6.2:62:-8,9:62:-8,12.5:-58:-6,15:-58:-6,17.2:0:-4,18:0:-4",
        ),
        make_cockpit_look_clip(
            3, "cockpit_bf109g6_alps_winter",
            "Bf 109 G-6 cockpit above snowstorm Alpine ridges",
            "bf109-g6", "alpine-winter-snowstorm", "alps_zermatt",
            altitude_agl=1250, heading_deg=70, sun_elevation=20, seconds=18,
            keyframes="0:0:-4,3:0:-4,6.5:-48:-7,9:-48:-7,12.5:44:-5,15.5:0:-4,18:0:-4",
        ),
        make_cockpit_look_clip(
            4, "cockpit_fw190d9_tatras_thunderstorms",
            "Fw 190 D-9 cockpit among High Tatras volumetric thunderheads",
            "fw190-d9", "08-rhine-elba-thunderstorms", "tatras",
            altitude_agl=1450, heading_deg=65, sun_elevation=11, seconds=18,
            keyframes="0:0:-5,2.5:0:-5,6:55:-8,8.8:55:-8,12.2:-52:-9,15:-52:-9,17.5:0:-5,18:0:-5",
        ),
        make_cockpit_look_clip(
            5, "cockpit_me262_berlin_highalt",
            "Me 262 A-1a jet high-altitude cruise over Berlin",
            "me262-a1a", "03-continental-spring-high", "berlin_mitte",
            altitude_agl=4500, heading_deg=85, sun_elevation=19, seconds=19,
            keyframes="0:0:-6,3.2:0:-6,6.8:-50:-12,9.5:-50:-12,13.2:50:-10,16:0:-6,19:0:-6",
        ),
        make_cockpit_look_clip(
            6, "cockpit_p47d_rhine_morning_mist",
            "P-47D-25 Thunderbolt cockpit over misty Cologne & Rhine",
            "p47d-25", "09-indian-summer-morning-mist", "cologne_center",
            altitude_agl=780, heading_deg=20, sun_elevation=14, seconds=17,
            keyframes="0:0:-5,2.6:0:-5,6:-60:-10,8.5:-60:-10,12:55:-8,14.8:0:-5,17:0:-5",
        ),
        make_cockpit_look_clip(
            7, "cockpit_spitfire_mk14_edinburgh_gale",
            "Spitfire Mk XIVe Griffon cockpit in North Sea gale over Edinburgh",
            "spitfire-mk14", "north-sea-gale", "edinburgh",
            altitude_agl=1100, heading_deg=295, sun_elevation=15, seconds=18,
            keyframes="0:0:-5,3:0:-5,6.2:52:-9,9:52:-9,12.5:-48:-7,15.5:0:-5,18:0:-5",
        ),
        make_cockpit_look_clip(
            8, "cockpit_bf110g4_caen_night_uv",
            "Bf 110 G-4 UV Schwarzlicht twilight cockpit over blackout Caen",
            "bf110-g4", "10-central-inversion-fog", "caen_center",
            altitude_agl=680, heading_deg=12, sun_elevation=-3.5, seconds=18,
            keyframes="0:0:-7,3.5:0:-7,7:-42:-10,10:-42:-10,13.5:38:-8,16.5:0:-7,18:0:-7",
        ),
        make_cockpit_look_clip(
            9, "cockpit_p38j_rome_sunset",
            "P-38J Lightning twin-boom cockpit view over Rome at sunset",
            "p38j", "08-mediterranean-meltemi-high", "rome_center",
            altitude_agl=920, heading_deg=286, sun_elevation=9, seconds=18,
            keyframes="0:0:-5,2.8:0:-5,6.2:-64:-8,9:-64:-8,12.5:64:-8,15.5:0:-5,18:0:-5",
        ),
        make_cockpit_look_clip(
            10, "cockpit_mosquito_norway_fjord",
            "Mosquito FB Mk VI winter flight along Norwegian fjord",
            "mosquito-fb6", "01-siberian-high-frost", "norway_fjord",
            altitude_agl=650, heading_deg=55, sun_elevation=12, seconds=18,
            keyframes="0:0:-5,3:0:-5,6.5:58:-7,9.5:58:-7,13:-54:-7,16:0:-5,18:0:-5",
        ),
        make_cockpit_look_clip(
            11, "cockpit_tempest_v_london_rain",
            "Hawker Tempest V low-level cockpit flight over rain-swept Thames & London",
            "tempest-v", "04-april-showers-polar-trough", "london_city",
            altitude_agl=220, heading_deg=90, sun_elevation=17, seconds=17,
            keyframes="0:0:-8,2.8:0:-8,6:-56:-12,8.5:-56:-12,12:52:-10,15:0:-8,17:0:-8",
        ),
        make_cockpit_look_clip(
            12, "cockpit_ar234_vienna_stratosphere",
            "Ar 234 B-2 glazed nose cockpit high above Vienna & Danube",
            "ar234-b2", "07-heatwave-continental-dome", "vienna_center",
            altitude_agl=5200, heading_deg=45, sun_elevation=25, seconds=19,
            keyframes="0:0:-8,3.2:0:-8,6.8:48:-14,9.8:48:-14,13.5:-48:-14,16.5:0:-8,19:0:-8",
        ),

        # --- Group B: 10 Low-Altitude Cockpit Ground-Object Fixation Flybys ---
        make_fixation_clip(
            13, "fixate_spitfire_mk9_london_tower_bridge",
            "Spitfire Mk IX low-altitude cockpit fixation past Tower Bridge",
            "spitfire-mk9", "clear-summer", "lm_tower_bridge",
            altitude_agl=135, sun_elevation=22, side_m=290, fwd_m=800, target_h_m=32, seconds=16, return_at=10.8,
        ),
        make_fixation_clip(
            14, "fixate_p51d_paris_eiffel_tower",
            "P-51D Mustang low-altitude cockpit fixation past Eiffel Tower",
            "p51d-25", "04-azores-ridge-fair", "lm_eiffel_tower",
            altitude_agl=175, sun_elevation=15, side_m=-310, fwd_m=860, target_h_m=140, seconds=16, return_at=11.4,
        ),
        make_fixation_clip(
            15, "fixate_fw190a8_cologne_cathedral",
            "Fw 190 A-8 low-altitude cockpit fixation past Cologne Cathedral",
            "fw190-a8", "05-channel-warm-front", "lm_cologne_cathedral",
            altitude_agl=170, sun_elevation=21, side_m=285, fwd_m=800, target_h_m=42, seconds=16, return_at=10.8,
        ),
        make_fixation_clip(
            16, "fixate_bf109k4_prague_castle",
            "Bf 109 K-4 low-altitude cockpit fixation past Prague Castle",
            "bf109-k4", "09-indian-summer-morning-mist", "lm_prague_castle",
            altitude_agl=160, sun_elevation=19, side_m=-295, fwd_m=820, target_h_m=25, seconds=16, return_at=10.9,
        ),
        make_fixation_clip(
            17, "fixate_typhoon_caen_abbey",
            "Typhoon Mk Ib low-altitude cockpit fixation across Caen city centre",
            "typhoon-1b", "06-normandy-overlord-front", "caen_center",
            altitude_agl=125, sun_elevation=24, side_m=265, fwd_m=780, target_h_m=24, seconds=16, return_at=9.8,
        ),
        make_fixation_clip(
            18, "fixate_p47d_rome_colosseum",
            "P-47D Thunderbolt low-altitude cockpit fixation past Roman Colosseum",
            "p47d-25", "08-mediterranean-meltemi-high", "lm_colosseum",
            altitude_agl=145, sun_elevation=18, side_m=-280, fwd_m=820, target_h_m=24, seconds=16, return_at=11.2,
        ),
        make_fixation_clip(
            19, "fixate_me262_berlin_brandenburg",
            "Me 262 A-1a low-level cockpit fixation past Brandenburg Gate",
            "me262-a1a", "03-continental-spring-high", "lm_brandenburg",
            altitude_agl=155, sun_elevation=20, side_m=295, fwd_m=840, target_h_m=18, seconds=16, return_at=11.2,
        ),
        make_fixation_clip(
            20, "fixate_mosquito_antwerp_cathedral",
            "Mosquito FB Mk VI low-level cockpit fixation past Antwerp Cathedral",
            "mosquito-fb6", "autumn-fog-and-squalls", "lm_antwerp_cathedral",
            altitude_agl=145, sun_elevation=23, side_m=-285, fwd_m=800, target_h_m=32, seconds=16, return_at=10.9,
        ),
        PromoClip(
            index=21,
            slug="fixate_b25j_giza_pyramids",
            group="B_lowalt_fixate",
            title="B-25J Mitchell low-altitude --globe fixation past Great Pyramid of Giza",
            aircraft="b25j",
            weather="desert-clear",
            seconds=17,
            altitude_agl=220,
            heading_deg=0.0,
            sun_elevation=13.5,
            camera="cockpit",
            spawn_lat=29.9690,
            spawn_lon=31.1400,
            globe=True,
            cockpit_fov=72.0,
            cockpit_fixate_latlon="29.97917,31.134212,70,1.2,11.4",
        ),
        make_fixation_clip(
            22, "fixate_he111_vienna_stephansdom",
            "He 111 H-16 glazed-nose cockpit fixation past Vienna Stephansdom",
            "he111-h16", "04-azores-ridge-fair", "lm_vienna_stephansdom",
            altitude_agl=175, sun_elevation=21, side_m=305, fwd_m=840, target_h_m=42, seconds=17, return_at=11.4,
        ),

        # --- Group C: 14 Heavy 4-Engine Bomber Open Bomb-Bay Urban Stick Bombing ---
        make_bombbay_urban_clip(
            23, "bombbay_b17g_berlin_12x500_stick",
            "B-17G 12x500 lb intervalometer stick over central Berlin (open bay -> impact)",
            "b17g", "12x500lb", 12, 0.50, "clear-summer", "berlin_mitte",
            altitude_agl=1150, sun_elevation=22, side_vantage_m=280,
        ),
        make_bombbay_urban_clip(
            24, "bombbay_b17g_hamburg_20x250_carpet",
            "B-17G 20x250 lb rapid 2.5/s intervalometer stick over Hamburg",
            "b17g", "20x250lb", 20, 0.40, "05-channel-warm-front", "hamburg_center",
            altitude_agl=950, sun_elevation=20, side_vantage_m=-270,
        ),
        make_bombbay_urban_clip(
            25, "bombbay_lancaster_cologne_cookie_stick",
            "Lancaster B.I 4,000 lb Cookie + 12x500 lb stick over Cologne",
            "lancaster-b1", "cookie+12x500lb", 13, 0.55, "breezy", "cologne_center",
            altitude_agl=1100, sun_elevation=21, side_vantage_m=290,
        ),
        make_bombbay_urban_clip(
            26, "bombbay_lancaster_essen_ruhr_14x1000",
            "Lancaster B.I 14x1,000 lb heavy stick over Essen (Ruhr)",
            "lancaster-b1", "14x1000lb", 14, 0.60, "06-normandy-overlord-front", "essen_center",
            altitude_agl=1250, sun_elevation=18, side_vantage_m=-310,
        ),
        make_bombbay_urban_clip(
            27, "bombbay_b24j_plzen_12x500_stick",
            "B-24J Liberator 12x500 lb roll-up bay stick over Plzen",
            "b24j", "12x500lb", 12, 0.50, "03-continental-spring-high", "plzen_center",
            altitude_agl=1100, sun_elevation=23, side_vantage_m=280,
        ),
        make_bombbay_urban_clip(
            28, "bombbay_b24j_munich_20x250_highalt",
            "B-24J Liberator high-altitude (2,000 m) 20x250 lb stick over Munich",
            "b24j", "20x250lb", 20, 0.42, "04-azores-ridge-fair", "munich_center",
            altitude_agl=2000, sun_elevation=26, side_vantage_m=-360,
        ),
        make_bombbay_urban_clip(
            29, "bombbay_halifax_bremen_12x500",
            "Halifax B.III 12x500 lb stick over Bremen",
            "halifax-b3", "12x500lb", 12, 0.50, "05-channel-warm-front", "bremen_center",
            altitude_agl=1050, sun_elevation=19, side_vantage_m=280,
        ),
        make_bombbay_urban_clip(
            30, "bombbay_halifax_nuremberg_dusk",
            "Halifax B.III 4,000 lb Cookie + 500 lb dusk raid over Nuremberg",
            "halifax-b3", "1x4000lb+6x500lb", 7, 0.65, "clear-summer", "nuremberg_center",
            altitude_agl=900, sun_elevation=4.5, side_vantage_m=-265,
        ),
        make_bombbay_urban_clip(
            31, "bombbay_continuous_lancaster_caen",
            "Lancaster B.I continuous open bomb-bay 14x500 lb stick destroying Caen",
            "lancaster-b1", "14x500lb", 14, 0.45, "breezy", "caen_center",
            altitude_agl=480, sun_elevation=24, continuous_bay=True,
        ),
        make_bombbay_urban_clip(
            32, "bombbay_continuous_b17g_le_havre",
            "B-17G continuous open bomb-bay 20x250 lb carpet stick over Le Havre",
            "b17g", "20x250lb", 20, 0.40, "channel-front", "le_havre_center",
            altitude_agl=520, sun_elevation=22, continuous_bay=True,
        ),
        make_bombbay_urban_clip(
            33, "bombbay_lancaster_dresden_twilight",
            "Lancaster B.I twilight Cookie + 12x500 lb stick over Dresden",
            "lancaster-b1", "cookie+12x500lb", 13, 0.55, "01-siberian-high-frost", "dresden_center",
            altitude_agl=1000, sun_elevation=2.0, side_vantage_m=285,
        ),
        make_bombbay_urban_clip(
            34, "bombbay_b17g_frankfurt_storm_highalt",
            "B-17G high-altitude (1,800 m) 6x1,000 lb storm-break stick over Frankfurt",
            "b17g", "6x1000lb", 6, 0.65, "07-cold-front-squall-line", "frankfurt_center",
            altitude_agl=1800, sun_elevation=21, side_vantage_m=-340,
        ),
        make_bombbay_urban_clip(
            35, "bombbay_b24j_vienna_8x1000_mist",
            "B-24J Liberator 8x1,000 lb morning-mist stick over Vienna",
            "b24j", "8x1000lb", 8, 0.65, "09-indian-summer-morning-mist", "vienna_center",
            altitude_agl=1350, sun_elevation=16, side_vantage_m=300,
        ),
        make_bombbay_urban_clip(
            36, "bombbay_lancaster_rotterdam_24x250",
            "Lancaster B.I 24x250 lb dense urban stick over Rotterdam",
            "lancaster-b1", "24x250lb", 24, 0.40, "channel-front", "rotterdam_center",
            altitude_agl=850, sun_elevation=20, side_vantage_m=-275,
        ),

        # --- Group D: 4 Exterior Open-Bay Bombing & 4-Engine Bomber Cockpits ---
        make_external_openbay_clip(
            37, "external_b17g_openbay_essen_impact",
            "B-17G exterior open bomb-bay 12x500 lb stick demolition in Essen",
            "b17g", "12x500lb", 12, 0.50, "clear-summer", "essen_center",
            altitude_agl=620, sun_elevation=21,
        ),
        make_external_openbay_clip(
            38, "external_lancaster_openbay_caen_stick",
            "Lancaster B.I exterior open bomb-bay Cookie + stick demolition in Caen",
            "lancaster-b1", "cookie+12x500lb", 13, 0.55, "breezy", "caen_castle_town",
            altitude_agl=560, sun_elevation=24,
        ),
        make_cockpit_look_clip(
            39, "cockpit_b17g_alps_clouds",
            "B-17G flight-deck cockpit look-around over Alpine cloud peaks",
            "b17g", "03-continental-spring-high", "alps_montblanc",
            altitude_agl=1050, heading_deg=60, sun_elevation=24, seconds=18,
            keyframes="0:0:-5,3:0:-5,6.5:-62:-8,9.2:-62:-8,12.8:58:-8,15.5:0:-5,18:0:-5",
            fov=68.0,
        ),
        make_cockpit_look_clip(
            40, "cockpit_lancaster_channel_dusk",
            "Lancaster B.I flight-deck cockpit dusk cruise over Normandy Channel coast",
            "lancaster-b1", "09-indian-summer-morning-mist", "normandy_omaha",
            altitude_agl=750, heading_deg=82, sun_elevation=6.0, seconds=18,
            keyframes="0:0:-6,3:0:-6,6.5:58:-9,9.2:58:-9,12.8:-58:-9,15.5:0:-6,18:0:-6",
            fov=68.0,
        ),
    ]


def build_extra_args(clip: PromoClip, resolution: str) -> list[str]:
    args = [
        "--theatre", "europe-1944",
        "--resolution", resolution,
        "--aircraft", clip.aircraft,
        "--weather", clip.weather,
        "--bandits", "0",
        "--wingmen", "0",
        "--altitude-agl", f"{clip.altitude_agl:g}",
        "--heading", f"{clip.heading_deg:g}",
        "--sun-elevation", f"{clip.sun_elevation:g}",
        "--camera", clip.camera,
    ]
    if clip.globe:
        args.append("--globe")
    if clip.spawn_lat is not None and clip.spawn_lon is not None:
        args += ["--spawn-lat", f"{clip.spawn_lat:.6f}", "--spawn-lon", f"{clip.spawn_lon:.6f}"]
    elif clip.spawn_east is not None and clip.spawn_north is not None:
        args += ["--spawn-east", f"{clip.spawn_east:g}", "--spawn-north", f"{clip.spawn_north:g}"]
    if clip.loadout:
        args += ["--loadout", clip.loadout]
    if clip.release_at is not None:
        args += ["--release-at", f"{clip.release_at:g}"]
    if clip.release_interval is not None:
        args += ["--release-mode", "train", "--release-interval", f"{clip.release_interval:g}"]
    if clip.camera == "cockpit":
        args += ["--cockpit-fov", f"{clip.cockpit_fov:g}"]
    if clip.cockpit_keyframes:
        args += ["--cockpit-look-keyframes", clip.cockpit_keyframes]
    if clip.cockpit_sway:
        args += ["--cockpit-look-sway", clip.cockpit_sway]
    if clip.cockpit_fixate_offset:
        args += ["--cockpit-fixate-offset", clip.cockpit_fixate_offset]
    if clip.cockpit_fixate_latlon:
        args += ["--cockpit-fixate-latlon", clip.cockpit_fixate_latlon]
    if clip.bombbay_open:
        args.append("--bomb-bay-open")
    if clip.bombbay_cut_at is not None:
        args += ["--bombbay-cut-at", f"{clip.bombbay_cut_at:g}"]
    if clip.cam_fixed_offset:
        args += ["--cam-fixed-offset", clip.cam_fixed_offset]
    if clip.cam_fixed_target:
        args += ["--cam-fixed-target", clip.cam_fixed_target]
    if clip.cam_fixed_post_pan:
        args += ["--cam-fixed-post-pan", clip.cam_fixed_post_pan]
    args.extend(clip.extra_flags)
    return args


def make_contact_sheet(mp4_path: Path, sheet_path: Path, duration_s: int) -> None:
    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    fps_expr = f"4/{max(1, duration_s)}"
    cmd = [
        "ffmpeg", "-y", "-v", "warning",
        "-i", str(mp4_path),
        "-vf", f"fps={fps_expr},scale=580:-1,tile=2x2",
        "-frames:v", "1", "-update", "1",
        str(sheet_path),
    ]
    subprocess.run(cmd, check=True)


def probe_mp4(mp4_path: Path) -> dict:
    out = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate",
        "-of", "json", str(mp4_path),
    ], text=True)
    return json.loads(out)


def parse_only(spec: str | None) -> set[int] | None:
    if not spec:
        return None
    selected: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a_s, b_s = part.split("-", 1)
            for k in range(int(a_s), int(b_s) + 1):
                selected.add(k)
        else:
            selected.add(int(part))
    return selected


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--list", action="store_true", help="List all 40 promo clips and exit")
    ap.add_argument("--only", help="Comma-separated indices/ranges to render (e.g. 1-5,23,31)")
    ap.add_argument("--resume", action="store_true", help="Skip clips whose MP4 already exists and passes ffprobe")
    ap.add_argument("--dry-run", action="store_true", help="Print planned commands without rendering")
    ap.add_argument("--resolution", default="1920x1080")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--codec", default="auto", choices=["auto", "libsvtav1", "libopenh264", "libvpx-vp9"])
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = ap.parse_args()

    roster = build_roster()
    if args.list:
        for c in roster:
            print(f"{c.index:02d} [{c.group}] {c.slug:44s} {c.aircraft:14s} {c.seconds:2d}s {c.weather}")
        return 0

    only = parse_only(args.only)
    selected = [c for c in roster if only is None or c.index in only]
    if not selected:
        print("No matching clip indices.", file=sys.stderr)
        return 2

    args.out_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir = args.out_dir / "thumbs"
    sheets_dir = args.out_dir / "contact-sheets"
    manifest_path = args.out_dir / "manifest.json"
    manifest: dict[str, dict] = {}
    if manifest_path.exists():
        try:
            existing = json.loads(manifest_path.read_text())
            for item in existing.get("clips", []):
                manifest[item["id"]] = item
        except Exception:
            pass

    for clip in selected:
        clip_id = f"{clip.index:02d}_{clip.slug}"
        mp4_path = args.out_dir / f"{clip_id}.mp4"
        thumb_path = thumbs_dir / f"{clip_id}.jpg"
        sheet_path = sheets_dir / f"{clip_id}_sheet.jpg"

        if args.resume and mp4_path.exists() and mp4_path.stat().st_size > 100_000:
            try:
                probe = probe_mp4(mp4_path)
                if not sheet_path.exists():
                    make_contact_sheet(mp4_path, sheet_path, clip.seconds)
                manifest[clip_id] = {
                    "id": clip_id,
                    "index": clip.index,
                    "group": clip.group,
                    "title": clip.title,
                    "aircraft": clip.aircraft,
                    "weather": clip.weather,
                    "altitude_agl_m": clip.altitude_agl,
                    "seconds": clip.seconds,
                    "file": str(mp4_path.relative_to(args.out_dir)),
                    "thumbnail": str(thumb_path.relative_to(args.out_dir)) if thumb_path.exists() else None,
                    "contact_sheet": str(sheet_path.relative_to(args.out_dir)),
                    "probe": probe,
                }
                print(f"[skip] {clip_id} already exists ({mp4_path.stat().st_size // 1024} KiB)")
                continue
            except Exception:
                pass

        extra = build_extra_args(clip, args.resolution)
        cmd = [
            str(CAPTURE_SCRIPT),
            "--preset", "custom",
            "--resolution", args.resolution,
            "--fps", str(args.fps),
            "--seconds", str(clip.seconds),
            "--codec", args.codec,
            "--out", str(mp4_path),
            "--thumbnail", str(thumb_path),
        ]
        if args.dry_run:
            cmd.append("--dry-run")
        cmd.append("--")
        cmd.extend(extra)

        t0 = time.monotonic()
        print(f"\n=== [{clip.index:02d}/40] {clip_id} ({clip.aircraft}, {clip.seconds}s, {clip.weather}) ===", flush=True)
        subprocess.run(cmd, check=True)
        if not args.dry_run:
            make_contact_sheet(mp4_path, sheet_path, clip.seconds)
            probe = probe_mp4(mp4_path)
            elapsed = time.monotonic() - t0
            manifest[clip_id] = {
                "id": clip_id,
                "index": clip.index,
                "group": clip.group,
                "title": clip.title,
                "aircraft": clip.aircraft,
                "weather": clip.weather,
                "altitude_agl_m": clip.altitude_agl,
                "seconds": clip.seconds,
                "render_wall_s": round(elapsed, 1),
                "file": str(mp4_path.relative_to(args.out_dir)),
                "thumbnail": str(thumb_path.relative_to(args.out_dir)),
                "contact_sheet": str(sheet_path.relative_to(args.out_dir)),
                "probe": probe,
            }
            ordered = [manifest[k] for k in sorted(manifest.keys())]
            manifest_path.write_text(json.dumps({"count": len(ordered), "clips": ordered}, indent=2) + "\n")
            print(f"[done] {clip_id} in {elapsed:.1f}s -> {mp4_path.stat().st_size / (1024 * 1024):.1f} MiB", flush=True)

    if not args.dry_run and manifest:
        ordered = [manifest[k] for k in sorted(manifest.keys())]
        manifest_path.write_text(json.dumps({"count": len(ordered), "clips": ordered}, indent=2) + "\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
