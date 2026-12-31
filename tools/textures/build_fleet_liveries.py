#!/usr/bin/env python3
"""Generate geometry-verified modular 3-layer livery.json manifests for all 52 aircraft (Specs 0179 & 0180 / ADR-0073).

Protected project-original generator (ADR-0015). All rights reserved — never label CC BY.

For the 3 Bf 109 variants (`bf109-f2`, `bf109-g6`, `bf109-k4`), preserves their handcrafted
placements and 12 bespoke 2048x2048 BC7 camouflage PNGs while appending the `original-baked`
option so all 47 aircraft share identical UX.

For the 44 remaining aircraft, measures exact aircraft-root Godot coordinates directly from each
aircraft's `model/<id>_lod0.glb` triangle vertices and `damage.json` hit volumes, handling:
  - Single-fin fighters, dive bombers, jets, and biplanes
  - Twin-fin bombers & heavy fighters (`b24j`, `b25j`, `bf110-g4`, `halifax-b3`, `lancaster-b1`,
    `p38j`, `pe2`, `tu2`)
  - Twin-boom fuselage projection (`p38j`)
  - Tailless flying wing (`ho229-v3`, wing markings only)
  - Multi-engine nacelle clearance so wing roundels/stars never overlap engine cowlings
  - Swept-wing local chord centering (`me262-a1a`, `ho229-v3`, `me163-b1a`, `c47`, `il2m3`)
"""

from __future__ import annotations

import json
import math
import pathlib
import struct
import sys
from typing import Any

import numpy as np

_THIS_DIR = pathlib.Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from fleet_livery_rules import HISTORICAL_RULES, apply_historical_metadata

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
AIRCRAFT_ROOT = REPO_ROOT / "game" / "assets" / "aircraft"

BF109_IDS = {"bf109-f2", "bf109-g6", "bf109-k4"}


# ---------------------------------------------------------------------------
# Curated historical GPU procedural camouflage libraries (ADR-0015 original)
# ---------------------------------------------------------------------------

def _original_baked_entry() -> dict[str, Any]:
    return {
        "id": "original-baked",
        "displayName": "Original Shipped 4K Paint",
        "era": "Factory",
        "pattern": "original",
        "useOriginalTexture": True,
        "texture": "",
        "baseSpinnerHex": "#181E1A",
        "isBareMetal": False,
        "roughnessBias": 0.0,
    }


def _camo(
    cid: str,
    name: str,
    era: str,
    pattern: str,
    col_a: str,
    col_b: str,
    lower: str,
    accent: str = "#C4BA5A",
    demarc: float = -0.10,
    softness: float = 0.08,
    mottle: float = 0.0,
    extra_trim: str = "none",
    spinner_hex: str = "#181E1A",
    bare_metal: bool = False,
    rough_bias: float = 0.0,
) -> dict[str, Any]:
    return {
        "id": cid,
        "displayName": name,
        "era": era,
        "pattern": pattern,
        "texture": "",
        "colorAHex": col_a,
        "colorBHex": col_b,
        "lowerHex": lower,
        "accentHex": accent,
        "demarcationHeight": round(demarc, 3),
        "patternSoftness": round(softness, 3),
        "mottleStrength": round(mottle, 3),
        "extraTrim": extra_trim,
        "baseSpinnerHex": spinner_hex,
        "isBareMetal": bare_metal,
        "roughnessBias": round(rough_bias, 3),
        "useOriginalTexture": False,
    }


RAF_FIGHTER_CAMOS: list[dict[str, Any]] = [
    _camo("raf-day-fighter", "RAF Day Fighter (Dark Green / Ocean Grey)", "1941-1945",
          "raf_disruptive", "#3F4B36", "#596369", "#8E969A", accent="#B6C3AA",
          demarc=-0.16, softness=0.07, extra_trim="sky-tail-band", spinner_hex="#B6C3AA"),
    _camo("raf-day-fighter-dday", "RAF Day Fighter — D-Day Invasion Stripes", "June 1944",
          "raf_disruptive", "#3F4B36", "#596369", "#8E969A", accent="#D8D6CE",
          demarc=-0.16, softness=0.07, extra_trim="dday-stripes", spinner_hex="#B6C3AA"),
    _camo("raf-day-fighter-dday-lower", "RAF Day Fighter — Underside D-Day Stripes", "Late 1944",
          "raf_disruptive", "#3F4B36", "#596369", "#8E969A", accent="#D8D6CE",
          demarc=-0.16, softness=0.07, extra_trim="dday-lower", spinner_hex="#B6C3AA"),
    _camo("raf-bob-temperate", "Battle of Britain Temperate Land (Dark Green / Dark Earth)", "1940-1941",
          "raf_disruptive", "#3D4933", "#64533C", "#B4C0A6", accent="#B4C0A6",
          demarc=-0.16, softness=0.06, extra_trim="sky-tail-band", spinner_hex="#1B1E1C"),
    _camo("raf-desert-mto", "North Africa Desert (Middle Stone / Dark Earth / Azure)", "1941-1943",
          "raf_disruptive", "#A48A58", "#65513A", "#6D8EB0", accent="#C4BA5A",
          demarc=-0.12, softness=0.08, spinner_hex="#9E3028", rough_bias=0.05),
    _camo("raf-mediterranean-sicily", "Mediterranean / Italy Tactical (Dark Earth / Dark Green)", "1943-1944",
          "raf_disruptive", "#3F4A34", "#66543E", "#8A949A", accent="#B6C3AA",
          demarc=-0.14, softness=0.07, spinner_hex="#9E3028"),
    _camo("raf-pru-blue", "High-Altitude Photo Recon (PRU Blue)", "1941-1945",
          "usaaf_solid", "#536E86", "#4B647B", "#536E86",
          demarc=-0.50, softness=0.10, spinner_hex="#536E86", rough_bias=-0.06),
    _camo("raf-coastal-white", "Coastal Command Strike (Extra Dark Sea Grey / White)", "1942-1945",
          "raf_disruptive", "#434C52", "#525B53", "#CED0CB",
          demarc=0.22, softness=0.08, spinner_hex="#434C52"),
    _camo("raf-night-fighter", "Night Fighter / Intruder (Medium Sea Grey / Dark Green / Night)", "1941-1945",
          "night_bomber", "#3C4634", "#6B747A", "#1C1E22",
          demarc=0.30, softness=0.08, spinner_hex="#1C1E22", rough_bias=0.08),
    _camo("raf-seac-jungle", "SEAC Far East Jungle (Dark Green / Dark Earth / MSG)", "1943-1945",
          "raf_disruptive", "#3A4830", "#5F4D37", "#8B9397",
          demarc=-0.14, softness=0.07, spinner_hex="#D0D2CC"),
    _camo("raf-winter-whitewash", "Lend-Lease Eastern / Arctic Winter Whitewash", "1942-1944",
          "winter_whitewash", "#CCCAC2", "#3E4A35", "#96AAB6",
          demarc=-0.12, softness=0.10, spinner_hex="#C8CAC6", rough_bias=0.10),
    _camo("raf-high-speed-silver", "High-Speed Silver / Natural Aluminum", "1944-1945",
          "bare_metal", "#A8B0B6", "#90989F", "#9EA6AC",
          demarc=-0.50, softness=0.05, extra_trim="anti-glare", spinner_hex="#A8B0B6",
          bare_metal=True, rough_bias=-0.18),
    _original_baked_entry(),
]

RAF_BOMBER_CAMOS: list[dict[str, Any]] = [
    _camo("raf-night-bomber", "Bomber Command Night (Dark Green / Dark Earth / Matte Night)", "1941-1945",
          "night_bomber", "#3D4933", "#64533C", "#1A1B1E",
          demarc=0.38, softness=0.08, rough_bias=0.08),
    _camo("raf-night-dday", "Bomber Command Night — Underside D-Day Stripes", "June 1944",
          "night_bomber", "#3D4933", "#64533C", "#1A1B1E",
          demarc=0.38, softness=0.08, extra_trim="dday-lower", rough_bias=0.08),
    _camo("raf-coastal-gr-white", "Coastal Command Anti-Submarine (EDSG / White)", "1942-1945",
          "raf_disruptive", "#434C52", "#515A52", "#D2D4CF",
          demarc=0.32, softness=0.09, rough_bias=-0.04),
    _camo("raf-desert-night", "Middle East / Italy Night Bomber (Middle Stone / Dark Earth / Night)", "1942-1944",
          "night_bomber", "#9E8454", "#624E38", "#1A1B1E",
          demarc=0.36, softness=0.08, rough_bias=0.08),
    _camo("raf-tiger-force", "Tiger Force Far East (White Upper / Night Black Belly)", "1945",
          "night_bomber", "#CCCFC9", "#C2C6BF", "#181A1D",
          demarc=0.34, softness=0.08, rough_bias=0.02),
    _camo("raf-temperate-early", "Early-War Temperate Land Daylight (Dark Green / Dark Earth / Sky)", "1940-1941",
          "raf_disruptive", "#3E4A34", "#65533C", "#B0BC9F",
          demarc=-0.10, softness=0.07),
    _camo("raf-pathfinder-dark", "Pathfinder Force Overall Soot Black", "1943-1945",
          "night_bomber", "#25282B", "#1E2023", "#16171A",
          demarc=0.45, softness=0.10, rough_bias=0.12),
    _camo("raf-maritime-slate", "Maritime Strike (Extra Dark Sea Grey / Dark Slate Grey)", "1941-1945",
          "raf_disruptive", "#434D54", "#505A4D", "#B2BFA4",
          demarc=0.12, softness=0.08),
    _camo("raf-winter-whitewash", "Arctic / Northern Winter Whitewash", "1942-1944",
          "winter_whitewash", "#CCCAC2", "#3E4A34", "#1C1E22",
          demarc=0.28, softness=0.10, rough_bias=0.10),
    _camo("raf-postwar-silver", "Post-War High-Speed Silver", "1945",
          "bare_metal", "#A6AEB4", "#8E969D", "#9CA4AA",
          demarc=-0.50, softness=0.05, extra_trim="anti-glare", bare_metal=True, rough_bias=-0.18),
    _original_baked_entry(),
]

USAAF_FIGHTER_CAMOS: list[dict[str, Any]] = [
    _camo("usaaf-nmf-standard", "Natural Metal Alclad + Olive Drab Anti-Glare", "1944-1945",
          "bare_metal", "#AEB6BC", "#939BA2", "#A2AAB0",
          demarc=-0.50, softness=0.05, extra_trim="anti-glare", spinner_hex="#AEB6BC",
          bare_metal=True, rough_bias=-0.20),
    _camo("usaaf-nmf-dday", "Natural Metal — Operation Overlord D-Day Stripes", "June 1944",
          "bare_metal", "#AEB6BC", "#939BA2", "#A2AAB0",
          demarc=-0.50, softness=0.05, extra_trim="dday-stripes", spinner_hex="#B83228",
          bare_metal=True, rough_bias=-0.20),
    _camo("usaaf-nmf-red-tails", "Natural Metal — 332nd FG \"Red Tails\" Trim", "1944-1945",
          "bare_metal", "#AEB6BC", "#939BA2", "#A2AAB0", accent="#B62D24",
          demarc=-0.50, softness=0.05, extra_trim="anti-glare-trim", spinner_hex="#B62D24",
          bare_metal=True, rough_bias=-0.20),
    _camo("usaaf-nmf-yellow-nose", "Natural Metal — 361st FG \"Yellowjackets\" Trim", "1944-1945",
          "bare_metal", "#AEB6BC", "#939BA2", "#A2AAB0", accent="#CCA022",
          demarc=-0.50, softness=0.05, extra_trim="anti-glare-trim", spinner_hex="#CCA022",
          bare_metal=True, rough_bias=-0.20),
    _camo("usaaf-nmf-blue-nose", "Natural Metal — 352nd FG \"Blue-Nosed Bastards\" Trim", "1944-1945",
          "bare_metal", "#AEB6BC", "#939BA2", "#A2AAB0", accent="#244E8C",
          demarc=-0.50, softness=0.05, extra_trim="anti-glare-trim", spinner_hex="#244E8C",
          bare_metal=True, rough_bias=-0.20),
    _camo("usaaf-olive-drab", "ETO Olive Drab 41 / Neutral Grey 43", "1942-1944",
          "usaaf_solid", "#4A4E36", "#3E4A33", "#7F868B",
          demarc=-0.12, softness=0.09, spinner_hex="#4A4E36", rough_bias=0.04),
    _camo("usaaf-od-dday", "Olive Drab — Operation Overlord D-Day Stripes", "June 1944",
          "usaaf_solid", "#4A4E36", "#3E4A33", "#7F868B",
          demarc=-0.12, softness=0.09, extra_trim="dday-stripes", spinner_hex="#D2D0C8", rough_bias=0.04),
    _camo("usaaf-od-medium-green", "Olive Drab 41 + Medium Green 42 Wing Edges", "1942-1943",
          "usaaf_solid", "#4C5037", "#3D5137", "#7F868B",
          demarc=-0.12, softness=0.09, mottle=0.90, spinner_hex="#4C5037", rough_bias=0.04),
    _camo("usaaf-mto-desert", "North Africa / MTO Desert Sand / Neutral Grey", "1942-1943",
          "usaaf_solid", "#A88D66", "#8F744F", "#7F878E",
          demarc=-0.12, softness=0.10, spinner_hex="#A88D66", rough_bias=0.06),
    _camo("usaaf-raf-day-fighter", "RAF Lend-Lease Day Fighter (Dark Green / Ocean Grey)", "1943-1945",
          "raf_disruptive", "#3F4B36", "#596369", "#8E969A", accent="#B6C3AA",
          demarc=-0.16, softness=0.07, extra_trim="sky-tail-band", spinner_hex="#B6C3AA"),
    _camo("usaaf-vvs-lend-lease", "Soviet VVS Lend-Lease (AMT-4 Green / AMT-7 Blue)", "1942-1945",
          "vvs_wave", "#455436", "#38452C", "#78A0B8",
          demarc=-0.14, softness=0.12, spinner_hex="#B63228"),
    _camo("usaaf-winter-whitewash", "Ardennes / Eastern Front Winter Whitewash", "1944-1945",
          "winter_whitewash", "#CCCAC2", "#4A4E36", "#7F868B",
          demarc=-0.12, softness=0.10, spinner_hex="#C8CAC6", rough_bias=0.10),
    _original_baked_entry(),
]

USAAF_BOMBER_CAMOS: list[dict[str, Any]] = [
    _camo("usaaf-nmf-standard", "Natural Metal Alclad + Anti-Glare (8th / 15th AF)", "1944-1945",
          "bare_metal", "#AEB6BC", "#929AA1", "#A0A8AE",
          demarc=-0.50, softness=0.05, extra_trim="anti-glare", bare_metal=True, rough_bias=-0.20),
    _camo("usaaf-nmf-dday", "Natural Metal — Operation Overlord D-Day Stripes", "June 1944",
          "bare_metal", "#AEB6BC", "#929AA1", "#A0A8AE",
          demarc=-0.50, softness=0.05, extra_trim="dday-stripes", bare_metal=True, rough_bias=-0.20),
    _camo("usaaf-nmf-red-tail-group", "Natural Metal — Red Tail Bomb Group Trim", "1944-1945",
          "bare_metal", "#AEB6BC", "#929AA1", "#A0A8AE", accent="#B62D24",
          demarc=-0.50, softness=0.05, extra_trim="anti-glare-trim", bare_metal=True, rough_bias=-0.20),
    _camo("usaaf-nmf-yellow-tail-group", "Natural Metal — Yellow Tail Bomb Group Trim", "1944-1945",
          "bare_metal", "#AEB6BC", "#929AA1", "#A0A8AE", accent="#CCA022",
          demarc=-0.50, softness=0.05, extra_trim="anti-glare-trim", bare_metal=True, rough_bias=-0.20),
    _camo("usaaf-olive-drab", "ETO Olive Drab 41 / Neutral Grey 43", "1942-1944",
          "usaaf_solid", "#4A4E36", "#3E4A33", "#7F868B",
          demarc=-0.12, softness=0.09, rough_bias=0.04),
    _camo("usaaf-od-dday", "Olive Drab — Operation Overlord D-Day Stripes", "June 1944",
          "usaaf_solid", "#4A4E36", "#3E4A33", "#7F868B",
          demarc=-0.12, softness=0.09, extra_trim="dday-stripes", rough_bias=0.04),
    _camo("usaaf-od-medium-green", "Olive Drab 41 + Medium Green 42 Scalloped Edges", "1942-1943",
          "usaaf_solid", "#4C5037", "#3D5137", "#7F868B",
          demarc=-0.12, softness=0.09, mottle=0.95, rough_bias=0.04),
    _camo("usaaf-mto-desert", "Mediterranean / North Africa Desert Sand", "1942-1943",
          "usaaf_solid", "#AA8E68", "#917552", "#7C8790",
          demarc=-0.12, softness=0.10, rough_bias=0.06),
    _camo("usaaf-night-carpetbagger", "OSS \"Carpetbagger\" Matte Night Black", "1944-1945",
          "night_bomber", "#242629", "#1D1F22", "#151619",
          demarc=0.45, softness=0.10, rough_bias=0.12),
    _camo("usaaf-pacific-sea-grey", "Maritime Patrol Sea Blue / Intermediate Blue / White", "1943-1945",
          "raf_disruptive", "#2B3D52", "#4B647A", "#CFD2CE",
          demarc=0.18, softness=0.10),
    _camo("usaaf-vvs-lend-lease", "Soviet VVS Lend-Lease (AMT-4 Green / AMT-7 Blue)", "1942-1945",
          "vvs_wave", "#455436", "#38462C", "#78A0B8",
          demarc=-0.14, softness=0.12),
    _camo("usaaf-winter-whitewash", "Arctic / Winter Distemper Whitewash", "1943-1945",
          "winter_whitewash", "#CCCAC2", "#4A4E36", "#7F868B",
          demarc=-0.12, softness=0.10, rough_bias=0.10),
    _original_baked_entry(),
]

LUFTWAFFE_CAMOS: list[dict[str, Any]] = [
    _camo("lw-rlm-74-75-76", "RLM 74/75/76 European Day Fighter", "1943-1944",
          "lw_splinter", "#444C46", "#64686C", "#9CAAB0",
          demarc=0.22, softness=0.04, mottle=0.72, spinner_hex="#181E1A"),
    _camo("lw-rlm-74-75-76-heavy", "RLM 74/75/76 Heavy Carpathian / Eastern Mottle", "1943-1944",
          "lw_splinter", "#444C46", "#64686C", "#9CAAB0",
          demarc=0.24, softness=0.04, mottle=1.22, spinner_hex="#181E1A"),
    _camo("lw-rlm-70-71-65", "RLM 70/71/65 Standard Dark Green Splinter", "1940-1944",
          "lw_splinter", "#2F3A2E", "#48523A", "#7DA3B5",
          demarc=-0.12, softness=0.03, mottle=0.0, spinner_hex="#181E1A"),
    _camo("lw-rlm-02-71-65", "RLM 02/71/65 Battle of France / Early Eastern", "1940-1941",
          "lw_splinter", "#787B64", "#48523A", "#7FA6B8",
          demarc=0.18, softness=0.035, mottle=0.45, spinner_hex="#181E1A"),
    _camo("lw-rlm-81-82-76", "RLM 81/82/76 Late-War Reich Defense", "1944-1945",
          "lw_splinter", "#4E4638", "#4D5F39", "#A2B0AE",
          demarc=0.20, softness=0.045, mottle=0.80, spinner_hex="#181E1A"),
    _camo("lw-rlm-81-83-76", "RLM 81/83/76 Late-War Dark Forest", "1944-1945",
          "lw_splinter", "#4B4335", "#3B4A32", "#9DAEA8",
          demarc=0.20, softness=0.045, mottle=0.90, spinner_hex="#181E1A"),
    _camo("lw-nachtjaeger-squiggle", "Nachtjäger RLM 76 Wellenmuster Squiggle", "1943-1945",
          "nachtjaeger_squiggle", "#A0AEB4", "#555C60", "#A0AEB4",
          demarc=-0.50, softness=0.08, mottle=1.05, spinner_hex="#181E1A"),
    _camo("lw-night-rlm-22", "Wilde Sau / Night Intruder (RLM 22 Black / RLM 75)", "1943-1944",
          "night_bomber", "#4C5256", "#373C3F", "#1A1C1E",
          demarc=0.35, softness=0.08, spinner_hex="#181E1A", rough_bias=0.10),
    _camo("lw-trop-spotted", "Mediterranean Trop RLM 79/80/78 Spotted", "1942-1943",
          "desert_spots", "#A48052", "#3C4B33", "#7AA2B8",
          demarc=-0.05, softness=0.08, mottle=1.0, spinner_hex="#C8C4BA", rough_bias=0.05),
    _camo("lw-trop-sand", "North Africa Trop RLM 79/78 Clean Desert Sand", "1941-1943",
          "usaaf_solid", "#A48052", "#937146", "#7AA2B8",
          demarc=-0.08, softness=0.09, spinner_hex="#C8C4BA", rough_bias=0.06),
    _camo("lw-maritime-72-73", "Maritime / Coastal RLM 72/73/65 Sea Splinter", "1941-1945",
          "lw_splinter", "#374440", "#4A5652", "#7CA2B4",
          demarc=-0.10, softness=0.03, mottle=0.0, spinner_hex="#181E1A"),
    _camo("lw-winter-whitewash", "Eastern Front / Carpathian Winter Whitewash", "1942-1945",
          "winter_whitewash", "#CCCAC2", "#3E4A39", "#98A8B0",
          demarc=0.05, softness=0.10, spinner_hex="#C8CAC6", rough_bias=0.10),
    _camo("lw-bare-metal", "Factory Natural Alclad / Unpainted Metal", "1944-1945",
          "bare_metal", "#A8B0B5", "#8E969C", "#9CA4AA",
          demarc=-0.50, softness=0.05, spinner_hex="#202424", bare_metal=True, rough_bias=-0.18),
    _original_baked_entry(),
]

VVS_CAMOS: list[dict[str, Any]] = [
    _camo("vvs-amt11-12-grey", "VVS Air-Superiority Grey (AMT-11 / AMT-12 / AMT-7)", "1943-1945",
          "vvs_wave", "#6C747A", "#464C52", "#78A4BC",
          demarc=-0.12, softness=0.11, spinner_hex="#B63228"),
    _camo("vvs-amt4-6-green-black", "VVS Forest Green / Black (AMT-4 / AMT-6 / AMT-7)", "1941-1943",
          "vvs_wave", "#465636", "#252826", "#78A2BA",
          demarc=-0.12, softness=0.11, spinner_hex="#3A482D"),
    _camo("vvs-nkap-3tone", "NKAP 1943 3-Tone Ground Attack (AMT-4 / AMT-1 / AMT-12)", "1943-1945",
          "vvs_wave", "#485838", "#484D52", "#78A4BC", accent="#8B7654",
          demarc=-0.12, softness=0.12, extra_trim="vvs-3tone", spinner_hex="#D0CECA"),
    _camo("vvs-a24m-solid-green", "Early-War Solid Protective Green (A-24m / A-18f)", "1941-1942",
          "usaaf_solid", "#435334", "#38472B", "#78A2B8",
          demarc=-0.14, softness=0.10, spinner_hex="#435334"),
    _camo("vvs-winter-whitewash", "Eastern Front / Carpathian Worn Winter Whitewash", "1941-1945",
          "winter_whitewash", "#CCCBC4", "#445436", "#78A2BA",
          demarc=-0.12, softness=0.10, spinner_hex="#C8CAC6", rough_bias=0.10),
    _camo("vvs-polar-winter-clean", "Northern Fleet Clean Arctic White / AMT-7 Blue", "1942-1944",
          "usaaf_solid", "#CECEC8", "#BFC0BA", "#78A4BC",
          demarc=-0.12, softness=0.10, spinner_hex="#B63228", rough_bias=0.06),
    _camo("vvs-night-witch", "Night Bomber / \"Night Witches\" Matte Black & Green", "1942-1945",
          "night_bomber", "#3B4A2E", "#232624", "#1A1B1E",
          demarc=0.34, softness=0.10, spinner_hex="#1A1B1E", rough_bias=0.10),
    _camo("vvs-naval-grey", "Baltic / Black Sea Naval Aviation Sea Grey", "1942-1945",
          "vvs_wave", "#596872", "#3E4A54", "#86A4B6",
          demarc=-0.10, softness=0.11, spinner_hex="#596872"),
    _camo("vvs-steppe-summer", "Kuban / Steppe Summer Ochre-Green / Dark Green", "1942-1943",
          "vvs_wave", "#6E6D44", "#405032", "#7AA2B6",
          demarc=-0.12, softness=0.12, spinner_hex="#B63228", rough_bias=0.04),
    _camo("vvs-czechoslovak-carpathian", "1st Czechoslovak Mixed Air Div. (Carpathians)", "1944-1945",
          "vvs_wave", "#5C686E", "#414D3A", "#7AA2B8",
          demarc=-0.12, softness=0.11, spinner_hex="#B63228"),
    _camo("vvs-postwar-silver", "Post-War / Parade Natural Aluminum Silver", "1945",
          "bare_metal", "#A8B0B6", "#90989F", "#9EA6AC",
          demarc=-0.50, softness=0.05, spinner_hex="#B63228", bare_metal=True, rough_bias=-0.18),
    _original_baked_entry(),
]


WW1_CENTRAL_CAMOS: list[dict[str, Any]] = [
    _camo("ww1-richthofen-crimson", "Jasta 11 Richthofen Crimson Red (1918)", "1918 WW1",
          "usaaf_solid", "#8F1E1A", "#7A1815", "#8B1D19",
          demarc=-0.50, softness=0.06, spinner_hex="#8F1E1A", rough_bias=0.06),
    _camo("ww1-fokker-streaked-olive", "Fokker Factory Streaked Olive / Turquoise (1917)", "1917 WW1",
          "vvs_wave", "#4B5636", "#6A7049", "#8BB8C4",
          demarc=-0.12, softness=0.14, spinner_hex="#4B5636", rough_bias=0.08),
    _camo("ww1-jasta11-lothar", "Jasta 11 Lothar Red & Yellow Trim (1918)", "1918 WW1",
          "usaaf_solid", "#92221D", "#801C18", "#8AB4BE", accent="#CCA224",
          demarc=-0.15, softness=0.07, extra_trim="anti-glare-trim", spinner_hex="#CCA224", rough_bias=0.06),
    _camo("ww1-jasta7-jacobs-black", "Jasta 7 Josef Jacobs Matte Jet Black (1918)", "1918 WW1",
          "night_bomber", "#1E2022", "#17181A", "#151618",
          demarc=0.45, softness=0.08, spinner_hex="#18191A", rough_bias=0.10),
    _camo("ww1-jasta10-voss-olive", "Jasta 10 Werner Voss Streaked Olive & Yellow Nose", "1917 WW1",
          "vvs_wave", "#4E5939", "#696E48", "#8BB8C4", accent="#CCA224",
          demarc=-0.14, softness=0.12, extra_trim="anti-glare-trim", spinner_hex="#CCA224", rough_bias=0.08),
    _camo("ww1-jasta5-green-tail", "Jasta 5 Varnished Plywood & Emerald Green Trim", "1917 WW1",
          "usaaf_solid", "#B48B4E", "#9C753D", "#A88147", accent="#2B6B38",
          demarc=-0.40, softness=0.10, extra_trim="anti-glare-trim", spinner_hex="#2B6B38", rough_bias=-0.04),
    _camo("ww1-jasta18-rabens", "Jasta 18 Raben Red & White (1918)", "1918 WW1",
          "usaaf_solid", "#96201C", "#851B18", "#D0CEC6", accent="#D0CEC6",
          demarc=0.18, softness=0.06, extra_trim="anti-glare-trim", spinner_hex="#96201C", rough_bias=0.06),
    _camo("ww1-jasta15-blue", "Jasta 15 Prussian Blue & Crimson Trim (1918)", "1918 WW1",
          "usaaf_solid", "#223862", "#1B2E52", "#223862", accent="#98221D",
          demarc=-0.50, softness=0.06, extra_trim="anti-glare-trim", spinner_hex="#98221D", rough_bias=0.04),
    _camo("ww1-albatros-plywood-mauve", "Albatros Varnished Plywood / Mauve & Green (1917)", "1917 WW1",
          "raf_disruptive", "#5E4F5E", "#3F5438", "#B48C50",
          demarc=0.22, softness=0.08, spinner_hex="#4A4E38", rough_bias=-0.02),
    _camo("ww1-lozenge-5color", "Late-War Multi-Tone Tactical Lozenge (1918)", "1918 WW1",
          "vvs_wave", "#4B5D4A", "#685662", "#7FA4B4", accent="#8C7E52",
          demarc=-0.12, softness=0.04, extra_trim="vvs-3tone", spinner_hex="#363B34", rough_bias=0.08),
    _camo("ww1-winter-whitewash", "Western Front Winter Distemper Whitewash", "1917-1918 WW1",
          "winter_whitewash", "#CCCAC2", "#4B5636", "#8BB8C4",
          demarc=-0.12, softness=0.10, spinner_hex="#C8CAC6", rough_bias=0.10),
    _original_baked_entry(),
]


WW1_ENTENTE_CAMOS: list[dict[str, Any]] = [
    _camo("ww1-rfc-pc10-linen", "RFC / RNAS PC.10 Khaki-Olive & Clear-Doped Linen (1917)", "1917-1918 WW1",
          "usaaf_solid", "#4E4A34", "#44402C", "#D6CBB0",
          demarc=-0.10, softness=0.07, spinner_hex="#3A3828", rough_bias=0.08),
    _camo("ww1-nieuport-aluminum-dope", "Aéronautique Militaire Aluminum-Doped Silver (1916)", "1916-1917 WW1",
          "bare_metal", "#B5B9BC", "#9EA3A8", "#ADB2B6",
          demarc=-0.50, softness=0.05, spinner_hex="#2A2D30", bare_metal=True, rough_bias=-0.06),
    _camo("ww1-rnas-black-flight", "RNAS No. 10 (Naval) Black Flight — Collishaw (1917)", "1917 WW1",
          "usaaf_solid", "#4A4632", "#403C2A", "#D4C8AC", accent="#1A1B1D",
          demarc=-0.10, softness=0.07, extra_trim="anti-glare-trim", spinner_hex="#1A1B1D", rough_bias=0.08),
    _camo("ww1-escadrille-cigognes", "SPA 3 Les Cigognes — Guynemer Linen & Crimson Trim (1917)", "1917 WW1",
          "usaaf_solid", "#CFC3A4", "#BFA986", "#D6CBB0", accent="#8E2420",
          demarc=-0.45, softness=0.08, extra_trim="anti-glare-trim", spinner_hex="#8E2420", rough_bias=0.06),
    _camo("ww1-lafayette-escadrille", "Escadrille N.124 Lafayette — Olive & Tan Camouflage (1917)", "1917 WW1",
          "raf_disruptive", "#4B5836", "#8C7248", "#CFC4A8",
          demarc=-0.12, softness=0.09, spinner_hex="#3E482D", rough_bias=0.08),
    _camo("ww1-camel-209sqn-brown", "RAF No. 209 Sqn — Roy Brown PC.10 & Red Trim (1918)", "1918 WW1",
          "usaaf_solid", "#4B4530", "#3F3A28", "#D4C9AE", accent="#9A2622",
          demarc=-0.12, softness=0.07, extra_trim="anti-glare-trim", spinner_hex="#9A2622", rough_bias=0.08),
    _camo("ww1-camel-43sqn-white-tail", "RFC No. 43 Sqn — PC.10 & White Recognition Trim (1918)", "1918 WW1",
          "usaaf_solid", "#4D4832", "#423E2B", "#D5CAB0", accent="#D2D0C8",
          demarc=-0.12, softness=0.07, extra_trim="anti-glare-trim", spinner_hex="#D2D0C8", rough_bias=0.08),
    _camo("ww1-camel-night-comic", "Home Defence Night \"Comic\" — NIVO Dark Olive-Black (1918)", "1918 WW1",
          "night_bomber", "#2B3026", "#21251E", "#181A18",
          demarc=0.38, softness=0.08, spinner_hex="#181A18", rough_bias=0.10),
    _camo("ww1-rfc-pc12-red-brown", "RFC / Italian Front PC.12 Red-Brown & Linen (1917-1918)", "1917-1918 WW1",
          "usaaf_solid", "#664332", "#58392A", "#D6CBB0",
          demarc=-0.12, softness=0.07, spinner_hex="#58392A", rough_bias=0.08),
    _camo("ww1-french-5color-camo", "French 5-Colour Tactical Disruptive Camouflage (1918)", "1918 WW1",
          "vvs_wave", "#4A5634", "#6E5838", "#D2C7AC", accent="#7E7246",
          demarc=-0.12, softness=0.08, extra_trim="vvs-3tone", spinner_hex="#3E482C", rough_bias=0.08),
    _camo("ww1-rnas-shipboard-grey", "RNAS Grand Fleet Shipboard Battleship Grey (1917)", "1917 WW1",
          "usaaf_solid", "#6A7278", "#5B6369", "#C8CCC8",
          demarc=-0.14, softness=0.08, spinner_hex="#5B6369", rough_bias=0.04),
    _camo("ww1-entente-winter-whitewash", "Western Front Winter Distemper Whitewash (1917-1918)", "1917-1918 WW1",
          "winter_whitewash", "#CCCAC2", "#4D4832", "#D4C9AE",
          demarc=-0.12, softness=0.10, spinner_hex="#C8CAC6", rough_bias=0.10),
    _original_baked_entry(),
]


# ---------------------------------------------------------------------------
# Per-aircraft family & default selection registry (all 49 non-Bf 109 models)
# ---------------------------------------------------------------------------

AIRCRAFT_PROFILES: dict[str, tuple[list[dict[str, Any]], str, str, str]] = {
    # WW1 Central Powers (2)
    "fokker-dr1":       (WW1_CENTRAL_CAMOS, "ww1-richthofen-crimson", "ww1-german-1917", "none"),
    "albatros-dva":     (WW1_CENTRAL_CAMOS, "ww1-albatros-plywood-mauve", "ww1-german-1917", "none"),
    # WW1 Entente (3)
    "nieuport-17":      (WW1_ENTENTE_CAMOS, "ww1-nieuport-aluminum-dope", "ww1-french-1916", "none"),
    "sopwith-triplane": (WW1_ENTENTE_CAMOS, "ww1-rfc-pc10-linen", "ww1-rfc-1917", "none"),
    "sopwith-camel":    (WW1_ENTENTE_CAMOS, "ww1-rfc-pc10-linen", "ww1-rfc-1917", "none"),
    # RAF Fighters (7)
    "spitfire-mk2a":  (RAF_FIGHTER_CAMOS, "raf-bob-temperate", "raf-1940", "raf-zd-b"),
    "spitfire-mk9":   (RAF_FIGHTER_CAMOS, "raf-day-fighter", "raf-1944", "raf-du-n-cz312"),
    "spitfire-mk14":  (RAF_FIGHTER_CAMOS, "raf-day-fighter-dday", "raf-1944", "raf-je-j"),
    "hurricane-mk2b": (RAF_FIGHTER_CAMOS, "raf-bob-temperate", "raf-1940", "raf-rf-d-pl303"),
    "typhoon-1b":     (RAF_FIGHTER_CAMOS, "raf-day-fighter-dday", "raf-1944", "raf-je-j"),
    "tempest-v":      (RAF_FIGHTER_CAMOS, "raf-day-fighter", "raf-1944", "raf-je-j"),
    "mosquito-fb6":   (RAF_FIGHTER_CAMOS, "raf-day-fighter", "raf-1944", "raf-eg-f"),
    # RAF Bombers (3)
    "lancaster-b1":   (RAF_BOMBER_CAMOS, "raf-night-bomber", "raf-1944", "raf-po-s-bomber"),
    "halifax-b3":     (RAF_BOMBER_CAMOS, "raf-night-bomber", "raf-1944", "raf-po-s-bomber"),
    "wellington-bx":  (RAF_BOMBER_CAMOS, "raf-night-bomber", "raf-1944", "raf-po-s-bomber"),
    # USAAF Fighters (5)
    "p51d-25":        (USAAF_FIGHTER_CAMOS, "usaaf-nmf-standard", "usaaf-1944", "usaaf-g4-c"),
    "p47d-25":        (USAAF_FIGHTER_CAMOS, "usaaf-nmf-standard", "usaaf-1944", "usaaf-hv-a"),
    "p47b":           (USAAF_FIGHTER_CAMOS, "usaaf-olive-drab", "usaaf-1942", "usaaf-hv-a"),
    "p38j":           (USAAF_FIGHTER_CAMOS, "usaaf-nmf-standard", "usaaf-1944", "usaaf-ki-s"),
    "p39q":           (USAAF_FIGHTER_CAMOS, "usaaf-olive-drab", "usaaf-1944", "usaaf-vf-t"),
    # USAAF Bombers & Transport (6)
    "b17g":           (USAAF_BOMBER_CAMOS, "usaaf-nmf-standard", "usaaf-1944", "usaaf-lg-w-bomber"),
    "b24j":           (USAAF_BOMBER_CAMOS, "usaaf-nmf-standard", "usaaf-1944", "usaaf-lg-w-bomber"),
    "b25j":           (USAAF_BOMBER_CAMOS, "usaaf-olive-drab", "usaaf-1944", "usaaf-lg-w-bomber"),
    "b26b":           (USAAF_BOMBER_CAMOS, "usaaf-od-dday", "usaaf-1944", "usaaf-lg-w-bomber"),
    "a20g":           (USAAF_BOMBER_CAMOS, "usaaf-olive-drab", "usaaf-1944", "usaaf-lg-w-bomber"),
    "c47":            (USAAF_BOMBER_CAMOS, "usaaf-od-dday", "usaaf-1944", "usaaf-lg-w-bomber"),
    # Luftwaffe (12 remaining besides Bf 109 F-2 / G-6 / K-4)
    "fw190-a8":       (LUFTWAFFE_CAMOS, "lw-rlm-74-75-76", "luftwaffe-1944", "lw-black-1-i"),
    "fw190-d9":       (LUFTWAFFE_CAMOS, "lw-rlm-81-82-76", "luftwaffe-1944", "lw-red-4-rv"),
    "bf110-g4":       (LUFTWAFFE_CAMOS, "lw-nachtjaeger-squiggle", "luftwaffe-1944", "lw-bomber-a1-af"),
    "me262-a1a":      (LUFTWAFFE_CAMOS, "lw-rlm-81-82-76", "luftwaffe-1944", "lw-white-1"),
    "me163-b1a":      (LUFTWAFFE_CAMOS, "lw-rlm-81-82-76", "luftwaffe-1944", "lw-white-1"),
    "ho229-v3":       (LUFTWAFFE_CAMOS, "lw-rlm-81-82-76", "luftwaffe-1944", "none"),
    "ju87d":          (LUFTWAFFE_CAMOS, "lw-rlm-70-71-65", "luftwaffe-1941", "lw-bomber-a1-af"),
    "hs129":          (LUFTWAFFE_CAMOS, "lw-rlm-70-71-65", "luftwaffe-1944", "lw-bomber-a1-af"),
    "ju88-a4":        (LUFTWAFFE_CAMOS, "lw-rlm-70-71-65", "luftwaffe-1941", "lw-bomber-a1-af"),
    "he111-h16":      (LUFTWAFFE_CAMOS, "lw-rlm-70-71-65", "luftwaffe-1941", "lw-bomber-a1-af"),
    "ar234-b2":       (LUFTWAFFE_CAMOS, "lw-rlm-81-82-76", "luftwaffe-1944", "lw-bomber-a1-af"),
    "ju52-3m":        (LUFTWAFFE_CAMOS, "lw-rlm-70-71-65", "luftwaffe-1941", "lw-bomber-a1-af"),
    # Soviet VVS (11)
    "yak1":           (VVS_CAMOS, "vvs-amt4-6-green-black", "vvs-1941", "vvs-white-14"),
    "yak3":           (VVS_CAMOS, "vvs-amt11-12-grey", "vvs-1943", "vvs-white-14"),
    "yak9":           (VVS_CAMOS, "vvs-amt11-12-grey", "vvs-1943", "vvs-white-14"),
    "la5fn":          (VVS_CAMOS, "vvs-amt11-12-grey", "vvs-1943", "vvs-white-14"),
    "la7":            (VVS_CAMOS, "vvs-amt11-12-grey", "vvs-1943", "vvs-red-01"),
    "i16":            (VVS_CAMOS, "vvs-a24m-solid-green", "vvs-1941", "vvs-white-14"),
    "il2m3":          (VVS_CAMOS, "vvs-nkap-3tone", "vvs-1943", "vvs-white-27"),
    "pe2":            (VVS_CAMOS, "vvs-amt4-6-green-black", "vvs-1943", "vvs-white-27"),
    "tu2":            (VVS_CAMOS, "vvs-amt4-6-green-black", "vvs-1943", "vvs-white-27"),
    "il4":            (VVS_CAMOS, "vvs-amt4-6-green-black", "vvs-1943", "vvs-white-27"),
    "po2":            (VVS_CAMOS, "vvs-night-witch", "vvs-1943", "vvs-white-27"),
}


# ---------------------------------------------------------------------------
# glTF/GLB airframe vertex extraction (aircraft-root Godot space)
# ---------------------------------------------------------------------------

def _node_local_matrix(node: dict[str, Any]) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape((4, 4), order="F")
    m = np.eye(4, dtype=np.float64)
    if "scale" in node:
        sx, sy, sz = node["scale"]
        m = m @ np.diag([sx, sy, sz, 1.0])
    if "rotation" in node:
        qx, qy, qz, qw = node["rotation"]
        r = np.array([
            [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw), 0.0],
            [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw), 0.0],
            [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy), 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ], dtype=np.float64)
        m = r @ m
    if "translation" in node:
        tx, ty, tz = node["translation"]
        t = np.eye(4, dtype=np.float64)
        t[:3, 3] = [tx, ty, tz]
        m = t @ m
    return m


def load_airframe_vertices(glb_path: pathlib.Path) -> np.ndarray:
    """Return Nx3 float64 array of all 'airframe' material vertices in Godot root space."""
    raw = glb_path.read_bytes()
    json_len = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20:20 + json_len])
    bin_off = 20 + json_len + 8
    bin_data = memoryview(raw)[bin_off:]

    mats = gltf.get("materials", [])
    airframe_mat_idxs = {
        i for i, mt in enumerate(mats) if "airframe" in (mt.get("name", "") or "").lower()
    }

    nodes = gltf.get("nodes", [])
    children_set = {c for n in nodes for c in n.get("children", [])}
    roots = [i for i in range(len(nodes)) if i not in children_set]

    accessors = gltf.get("accessors", [])
    bvs = gltf.get("bufferViews", [])
    meshes = gltf.get("meshes", [])

    def read_vec3(acc_idx: int) -> np.ndarray:
        acc = accessors[acc_idx]
        bv = bvs[acc["bufferView"]]
        offset = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        count = acc["count"]
        stride = bv.get("byteStride", 12)
        if stride == 12:
            arr = np.frombuffer(bin_data[offset:offset + count * 12], dtype="<f4").reshape(count, 3)
            return arr.astype(np.float64)
        out = np.empty((count, 3), dtype=np.float64)
        for i in range(count):
            o = offset + i * stride
            out[i] = struct.unpack_from("<3f", bin_data, o)
        return out

    pts_airframe: list[np.ndarray] = []
    pts_all: list[np.ndarray] = []

    def walk(idx: int, parent_m: np.ndarray) -> None:
        node = nodes[idx]
        world_m = parent_m @ _node_local_matrix(node)
        if "mesh" in node:
            mesh = meshes[node["mesh"]]
            for prim in mesh.get("primitives", []):
                pos_idx = prim.get("attributes", {}).get("POSITION")
                if pos_idx is None:
                    continue
                v = read_vec3(pos_idx)
                v_h = np.concatenate([v, np.ones((v.shape[0], 1), dtype=np.float64)], axis=1)
                vt = (v_h @ world_m.T)[:, :3]
                pts_all.append(vt)
                if not airframe_mat_idxs or prim.get("material") in airframe_mat_idxs:
                    pts_airframe.append(vt)
        for c in node.get("children", []):
            walk(c, world_m)

    ident = np.eye(4, dtype=np.float64)
    for r in roots:
        walk(r, ident)

    chosen = pts_airframe if pts_airframe else pts_all
    return np.concatenate(chosen, axis=0)


# ---------------------------------------------------------------------------
# Exact placement derivation from LOD0 vertices + damage.json
# ---------------------------------------------------------------------------

def _dmg_boxes_godot(dmg: dict[str, Any]) -> dict[str, list[tuple[float, float, float, float, float, float]]]:
    """Convert damage.json body-frame boxes into Godot (x0, x1, y0, y1, z0, z1) boxes."""
    out: dict[str, list[tuple[float, float, float, float, float, float]]] = {}
    for v in dmg.get("volumes", []):
        if "center" not in v:
            continue
        c, h = v["center"], v["halfExtents"]
        # body: X=-godotZ, Y=+godotX, Z=-godotY
        bx = (c[1] - h[1], c[1] + h[1], -c[2] - h[2], -c[2] + h[2], -c[0] - h[0], -c[0] + h[0])
        out.setdefault(v["partId"], []).append(bx)
    return out


def _union_boxes(boxes: list[tuple[float, float, float, float, float, float]]) -> tuple[float, float, float, float, float, float] | None:
    if not boxes:
        return None
    return (
        min(b[0] for b in boxes), max(b[1] for b in boxes),
        min(b[2] for b in boxes), max(b[3] for b in boxes),
        min(b[4] for b in boxes), max(b[5] for b in boxes),
    )


def _r(v: float) -> float:
    return round(float(v), 3)


def compute_placement(aircraft_id: str, aircraft_dir: pathlib.Path) -> dict[str, Any]:
    dmg = json.loads((aircraft_dir / "damage.json").read_text())
    boxes = _dmg_boxes_godot(dmg)
    verts = load_airframe_vertices(aircraft_dir / "model" / f"{aircraft_id}_lod0.glb")

    vx, vy, vz = verts[:, 0], verts[:, 1], verts[:, 2]
    ax = np.abs(vx)

    half_span = float(np.max(ax))
    nose_z = float(np.min(vz))
    tail_z = float(np.max(vz))
    body_len = max(4.0, tail_z - nose_z)

    # Engine & propeller configuration
    engine_keys = [k for k in boxes if k.startswith("Engine")]
    prop_keys = [k for k in boxes if k.startswith("Propeller")]
    eng_abs_xs = [abs(0.5 * (b[0] + b[1])) for k in engine_keys for b in boxes[k]]
    max_eng_x = max(eng_abs_xs) if eng_abs_xs else 0.0
    is_single_prop = (len(engine_keys) == 1 and len(prop_keys) == 1 and max_eng_x < 0.35)

    # Wing vertical reference & outer-wing box
    wing_boxes = boxes.get("WingInnerR", []) + boxes.get("WingOuterR", [])
    wing_u = _union_boxes(wing_boxes)
    wing_y = 0.5 * (wing_u[2] + wing_u[3]) if wing_u else 0.0

    # Wing marking spanwise center cleanly outboard of engine nacelles & inboard of wingtip
    if max_eng_x > 0.60:
        # Multi-engine: place cleanly outboard of the outermost engine nacelle
        outboard_start = max_eng_x + max(0.85, half_span * 0.08)
        outboard_end = half_span * 0.89
        wing_abs_x = 0.5 * (outboard_start + outboard_end)
        wing_abs_x = max(outboard_start + 0.35, min(wing_abs_x, half_span * 0.80))
    else:
        # Single-engine fighter / rocket / biplane
        wing_abs_x = half_span * 0.64

    # Sample actual wing vertices in a tight spanwise band around wing_abs_x to get exact chord
    band_hw = max(0.30, half_span * 0.055)
    wing_slice_mask = (np.abs(ax - wing_abs_x) <= band_hw)
    if wing_u is not None:
        wing_slice_mask &= (vz >= wing_u[4] - 0.6) & (vz <= wing_u[5] + 0.6)
    # For biplanes & triplanes, isolate the top wing chord (top half of wing Y range)
    if aircraft_id in ("po2", "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel") and wing_u is not None:
        wing_slice_mask &= (vy >= wing_y)
    wing_slice = verts[wing_slice_mask]
    if wing_slice.shape[0] >= 12:
        z_le = float(np.percentile(wing_slice[:, 2], 0.5))
        z_te = float(np.percentile(wing_slice[:, 2], 99.5))
    elif wing_u is not None:
        z_le, z_te = wing_u[4], wing_u[5]
    else:
        z_le, z_te = -1.5, 0.5

    chord = max(0.85, z_te - z_le)
    wing_z = 0.5 * (z_le + z_te) - 0.04 * chord
    wing_size = max(0.76, min(chord * 0.64, half_span * 0.22, 2.35))
    if aircraft_id == "ho229-v3":
        wing_size = min(wing_size, 1.45)

    wing_x_min = max(max_eng_x + 0.45 if max_eng_x > 0.60 else half_span * 0.28, wing_abs_x - wing_size * 0.78)
    wing_x_max = min(half_span - 0.12, wing_abs_x + wing_size * 0.78)
    wing_z_min = z_le - 0.18
    wing_z_max = z_te + 0.18

    # Topology flags: flying wing, twin-boom, twin-fin
    allow_fuse = aircraft_id != "ho229-v3"
    allow_fin = aircraft_id != "ho229-v3"
    fuse_x_center = 2.42 if aircraft_id == "p38j" else 0.0

    fin_boxes = boxes.get("Fin", []) + boxes.get("Rudder", [])
    fin_centers = [abs(0.5 * (b[0] + b[1])) for b in fin_boxes]
    twin_fin_vals = [x for x in fin_centers if x > 0.60]
    fin_x_center = float(np.mean(twin_fin_vals)) if (twin_fin_vals and allow_fin) else 0.0

    # Tailplane & fin Z limits (used to keep rear fuselage band/immat ahead of tailplane)
    tp_u = _union_boxes(boxes.get("TailplaneR", []) + boxes.get("TailplaneL", []))
    fin_u = _union_boxes(fin_boxes) if allow_fin else None
    cockpit_u = _union_boxes(boxes.get("Cockpit", []))
    fuse_r_u = _union_boxes(boxes.get("FuselageRear", []))

    # Fin box refined from actual fin vertices
    if allow_fin and fin_u is not None:
        fin_mask = (
            (np.abs(ax - fin_x_center) <= 0.45)
            & (vz >= fin_u[4] - 0.15) & (vz <= fin_u[5] + 0.15)
            & (vy >= fin_u[2] - 0.10) & (vy <= fin_u[3] + 0.15)
        )
        fin_pts = verts[fin_mask]
        if fin_pts.shape[0] >= 12:
            fz0 = float(np.percentile(fin_pts[:, 2], 4))
            fz1 = float(np.percentile(fin_pts[:, 2], 98))
            fy0 = float(np.percentile(fin_pts[:, 1], 4))
            fy1 = float(np.percentile(fin_pts[:, 1], 98))
            fx_hw = float(np.percentile(np.abs(np.abs(fin_pts[:, 0]) - fin_x_center), 96))
        else:
            fz0, fz1, fy0, fy1 = fin_u[4], fin_u[5], fin_u[2], fin_u[3]
            fx_hw = 0.14
        fin_dz = max(0.45, fz1 - fz0)
        fin_dy = max(0.55, fy1 - fy0)
        # Keep fin flash cleanly inside vertical tail fin/rudder silhouette
        fin_z_min = fz0 + 0.30 * fin_dz
        fin_z_max = fz1 - 0.08 * fin_dz
        fin_y_min = fy0 + 0.16 * fin_dy
        fin_y_max = fy1 - 0.14 * fin_dy
        fin_abs_x_max = max(0.22, fx_hw + 0.14)
        fin_ser_z_min = fz0 + 0.14 * fin_dz
        fin_ser_z_max = fz0 + 0.68 * fin_dz
        fin_ser_y_min = fy0 + 0.62 * fin_dy
        fin_ser_y_max = fy0 + 0.82 * fin_dy
    else:
        fin_z_min, fin_z_max = tail_z - 0.9, tail_z - 0.1
        fin_y_min, fin_y_max = 0.2, 1.2
        fin_abs_x_max = 0.18
        fin_ser_z_min, fin_ser_z_max = tail_z - 1.2, tail_z - 0.7
        fin_ser_y_min, fin_ser_y_max = 0.8, 1.1

    # Rear fuselage clean corridor between cockpit/wing TE and tailplane/fin LE
    if allow_fuse:
        z_after_wing = (wing_u[5] + 0.12) if wing_u is not None else (nose_z + 0.42 * body_len)
        z_after_cockpit = (cockpit_u[5] + 0.18) if cockpit_u is not None else (nose_z + 0.42 * body_len)
        z_before_tp = (tp_u[4] - 0.15) if tp_u is not None else (tail_z - 0.16 * body_len)
        z_before_fin = (fin_u[4] - 0.12) if (fin_u is not None and fin_x_center < 0.5) else z_before_tp

        if aircraft_id == "p38j":
            # Twin-boom corridor aft of wing trailing edge and ahead of tailplane
            rear_z0 = max(z_after_wing + 0.35, 2.05)
            rear_z1 = min(z_before_tp - 0.10, 6.25)
        elif aircraft_id == "me163-b1a":
            # Compact tailless rocket fuselage: side flank between wing root and fin
            rear_z0 = 0.40
            rear_z1 = 1.95
        elif aircraft_id == "i16":
            # Short stubby barrel fuselage
            rear_z0 = 0.95
            rear_z1 = 3.05
        else:
            rear_z0 = max(z_after_cockpit, fuse_r_u[4] + 0.15 if fuse_r_u else z_after_cockpit)
            rear_z1 = min(z_before_tp, z_before_fin)
            if rear_z1 - rear_z0 < max(1.35, body_len * 0.18):
                # Pull forward slightly toward wing TE if cockpit box extends far aft (e.g. bombers with dorsal turret)
                rear_z0 = min(rear_z0, max(z_after_wing, rear_z1 - max(1.85, body_len * 0.28)))

        rear_span = max(1.10, rear_z1 - rear_z0)
        fuse_z = rear_z0 + 0.50 * rear_span

        # Measure actual fuselage skin height & width right at z = fuse_z
        f_slice = verts[(np.abs(vz - fuse_z) <= max(0.32, rear_span * 0.12)) & (np.abs(ax - fuse_x_center) <= (0.65 if fuse_x_center > 0.1 else 1.55))]
        if f_slice.shape[0] >= 12:
            fy_bot = float(np.percentile(f_slice[:, 1], 4))
            fy_top = float(np.percentile(f_slice[:, 1], 96))
            fx_max = float(np.percentile(np.abs(np.abs(f_slice[:, 0]) - fuse_x_center), 96))
        elif fuse_r_u is not None:
            fy_bot, fy_top, fx_max = fuse_r_u[2], fuse_r_u[3], max(abs(fuse_r_u[0]), abs(fuse_r_u[1]))
        else:
            fy_bot, fy_top, fx_max = -0.5, 0.6, 0.45

        fuse_h = max(0.55, fy_top - fy_bot)
        fuse_y = fy_bot + 0.50 * fuse_h
        fuse_size = max(0.46, min(fuse_h * 0.64, rear_span * 0.28, 1.55))
        if aircraft_id == "p38j":
            fuse_size = min(fuse_size, 0.58)
        fuse_abs_x_max = max(0.34, fx_max + 0.14)

        immat_z_min = rear_z0
        immat_z_max = rear_z1
        immat_y_min = fuse_y - fuse_size * 0.62
        immat_y_max = fuse_y + fuse_size * 0.62

        # Rear recognition band cleanly aft of trailing immat text (u > 0.80) and ahead of tailplane
        band_w = max(0.34, min(rear_span * 0.15, 0.85))
        band_z_min = max(immat_z_min + 0.80 * rear_span, fuse_z + fuse_size * 0.68)
        band_z_max = min(z_before_tp + 0.05, band_z_min + band_w)
        if band_z_max < band_z_min + 0.24:
            band_z_min = band_z_max - 0.30
    else:
        fuse_z, fuse_y, fuse_size, fuse_abs_x_max = 0.0, 0.0, 0.60, 0.50
        immat_z_min, immat_z_max = 0.0, 1.0
        immat_y_min, immat_y_max = -0.3, 0.3
        band_z_min, band_z_max = 0.6, 0.9

    # Nose cowl & single-engine spinner
    fuse_f_u = _union_boxes(boxes.get("FuselageFront", []))
    if is_single_prop:
        prop_b = boxes[prop_keys[0]][0]
        prop_z = 0.5 * (prop_b[4] + prop_b[5])
        prop_y = 0.5 * (prop_b[2] + prop_b[3])
        spinner_z_tip = nose_z
        cowl_front_z = fuse_f_u[4] if fuse_f_u is not None else (prop_z + 0.08)
        spinner_z_back = max(nose_z + 0.22, min(cowl_front_z, nose_z + 0.78))
        spinner_center_y = prop_y
        nose_z_min = spinner_z_back
        nose_z_max = spinner_z_back + max(0.85, min(body_len * 0.16, 1.85))
        nose_lower_y_max = prop_y - 0.02
    else:
        # Multi-engine & jet aircraft: disable single-nose spinner paint (spinnerZBack == spinnerZTip)
        spinner_z_tip = 0.0
        spinner_z_back = 0.0
        spinner_center_y = 0.0
        nose_z_min = nose_z
        nose_z_max = nose_z + max(0.65, min(body_len * 0.08, 1.50))
        nose_lower_y_max = fuse_y - 0.10

    return {
        "wingAbsX": _r(wing_abs_x),
        "wingZ": _r(wing_z),
        "wingUpperSize": _r(wing_size),
        "wingLowerSize": _r(wing_size),
        "wingAbsXMin": _r(wing_x_min),
        "wingAbsXMax": _r(wing_x_max),
        "wingZMin": _r(wing_z_min),
        "wingZMax": _r(wing_z_max),
        "fuseZ": _r(fuse_z),
        "fuseY": _r(fuse_y),
        "fuseSize": _r(fuse_size),
        "fuseAbsXMax": _r(fuse_abs_x_max),
        "finZMin": _r(fin_z_min),
        "finZMax": _r(fin_z_max),
        "finYMin": _r(fin_y_min),
        "finYMax": _r(fin_y_max),
        "finAbsXMax": _r(fin_abs_x_max),
        "immatZMin": _r(immat_z_min),
        "immatZMax": _r(immat_z_max),
        "immatYMin": _r(immat_y_min),
        "immatYMax": _r(immat_y_max),
        "finSerialZMin": _r(fin_ser_z_min),
        "finSerialZMax": _r(fin_ser_z_max),
        "finSerialYMin": _r(fin_ser_y_min),
        "finSerialYMax": _r(fin_ser_y_max),
        "bandZMin": _r(band_z_min),
        "bandZMax": _r(band_z_max),
        "noseZMin": _r(nose_z_min),
        "noseZMax": _r(nose_z_max),
        "noseLowerYMax": _r(nose_lower_y_max),
        "spinnerZTip": _r(spinner_z_tip),
        "spinnerZBack": _r(spinner_z_back),
        "spinnerCenterY": _r(spinner_center_y),
        "finAbsXCenter": _r(fin_x_center),
        "fuseAbsXCenter": _r(fuse_x_center),
        "allowFuselageMarkings": allow_fuse,
        "allowFinMarkings": allow_fin,
        "airframeHalfSpan": _r(half_span),
        "airframeNoseZ": _r(nose_z),
        "airframeTailZ": _r(tail_z),
        "airframeWingY": _r(wing_y),
        "isMultiWing": aircraft_id in ("po2", "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel"),
    }


def update_bf109_manifest(aid: str) -> None:
    """Append original-baked option and Spec 0180 historical rules to existing Bf 109 livery.json."""
    path = AIRCRAFT_ROOT / aid / "livery.json"
    data = json.loads(path.read_text())
    camos = data.get("camouflages", [])
    if not any(c.get("id") == "original-baked" for c in camos):
        camos.append(_original_baked_entry())
    role, allowed_markings, annotated_camos = apply_historical_metadata(aid, camos)
    data["schemaVersion"] = 2
    data["aircraftRole"] = role
    data["allowedMarkings"] = allowed_markings
    data["camouflages"] = annotated_camos
    # Ensure airframe bounds are populated for consistency
    pl = data.setdefault("placement", {})
    pl.setdefault("finAbsXCenter", 0.0)
    pl.setdefault("fuseAbsXCenter", 0.0)
    pl.setdefault("allowFuselageMarkings", True)
    pl.setdefault("allowFinMarkings", True)
    pl.setdefault("airframeHalfSpan", 4.96)
    pl.setdefault("airframeNoseZ", -3.60)
    pl.setdefault("airframeTailZ", 5.38)
    pl.setdefault("airframeWingY", -0.10)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def main() -> None:
    dirs = sorted(p for p in AIRCRAFT_ROOT.iterdir() if p.is_dir() and (p / "damage.json").exists())
    found_ids = {p.name for p in dirs}
    expected_ids = BF109_IDS | set(AIRCRAFT_PROFILES.keys())
    if found_ids != expected_ids:
        missing = sorted(found_ids - expected_ids)
        extra = sorted(expected_ids - found_ids)
        raise SystemExit(f"Fleet mismatch! missing_profiles={missing} extra_profiles={extra}")
    if set(HISTORICAL_RULES.keys()) != expected_ids:
        raise SystemExit(f"HISTORICAL_RULES mismatch: {sorted(expected_ids ^ set(HISTORICAL_RULES.keys()))}")

    for aid in sorted(BF109_IDS):
        update_bf109_manifest(aid)
        print(f"  [bf109] {aid:16s} preserved 12 bespoke BC7 PNGs + original-baked + historical metadata")

    for aid in sorted(AIRCRAFT_PROFILES.keys()):
        camos, def_camo, def_mark, def_immat = AIRCRAFT_PROFILES[aid]
        role, allowed_markings, annotated_camos = apply_historical_metadata(aid, camos)
        placement = compute_placement(aid, AIRCRAFT_ROOT / aid)
        manifest = {
            "schemaVersion": 2,
            "aircraftId": aid,
            "aircraftRole": role,
            "defaultCamouflage": def_camo,
            "defaultMarkings": def_mark,
            "defaultImmatriculation": def_immat,
            "allowedMarkings": allowed_markings,
            "camouflages": annotated_camos,
            "placement": placement,
        }
        out_path = AIRCRAFT_ROOT / aid / "livery.json"
        out_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
        print(
            f"  [fleet] {aid:16s} role={role:13s} marks={len(allowed_markings):2d} camos={len(annotated_camos):2d} "
            f"wing=({placement['wingAbsX']:.2f},{placement['wingZ']:.2f},sz={placement['wingUpperSize']:.2f}) "
            f"fuse=({placement['fuseZ']:.2f},y={placement['fuseY']:.2f},sz={placement['fuseSize']:.2f})"
        )

    print(f"DONE: Generated/updated {len(dirs)}/{len(expected_ids)} aircraft livery.json manifests.")


if __name__ == "__main__":
    main()
