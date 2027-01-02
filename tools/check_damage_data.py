#!/usr/bin/env python3
"""Audit all 47 flyable aircraft damage & propulsion data against Spec 0160 §4 / ADR-0068.

Checks enforced across every flyable aircraft under ``game/assets/aircraft/*/``:
  1. Explicit ``coolingType`` (``liquid|air|jet|rocket``, zero misclassified radials or Sabres)
     and valid ``propGovernorType`` (``counterweight_hydraulic|hydromatic_double_acting|electric|fixed|none``).
  2. Explicit ``fuelTanks[]`` (``arm``, ``capacityKg``, optional ``initialKg``) with
     ``sum(initialKg ?? capacityKg) == fuelMassKg ± 0.1 kg`` and zero phantom
     ``FuelTankWingL`` / ``FuelTankWingR`` volumes on fuselage-only fighters.
  3. Explicit ``structuralArchetype``, armor/HP/self-sealing fields, and required
     ``Propeller*`` / ``Gear*`` / cooler ``subSystemVolumes[]`` presence (with proper
     exemptions for jets, rockets, and non-liquid engines).
  4. Historical ``extinguisherType`` / ``extinguisherCharges`` bounds (0 on single-engine
     fighters without bottles; 1-2 on bombers, twins, jets, and Tempest V) and
     ``hasUllageInerting`` flags (true on all 7 Soviet late-war exhaust-inerted types).
  5. Finite non-negative aero decomposition stability shares (``cmaWingBody``, ``cnbFuselage``)
     and valid ADR-0015 Protected shader registrations in ``docs/assets-and-licensing.md``.

Run from the repository root:
    python3 tools/check_damage_data.py [--root <repo_root>] [--verbose]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_FLEET_COUNT = 61

VALID_COOLING_TYPES = frozenset({"liquid", "air", "jet", "rocket"})
VALID_PROP_GOVERNOR_TYPES = frozenset({
    "counterweight_hydraulic",
    "hydromatic_double_acting",
    "electric",
    "fixed",
    "none",
})
VALID_FUEL_TYPES = frozenset({"avgas100", "j2_kerosene", "hypergolic_rocket"})
VALID_STRUCTURAL_ARCHETYPES = frozenset({
    "SingleSparMetal",
    "MultiSparMetal",
    "HeavyTrussBomber",
    "GeodeticFabric",
    "WoodMonocoque",
    "LightAlloy",
    "EarlyJet",
})
VALID_LINKAGE_TYPES = frozenset({"cable", "pushrod", "mixed"})
VALID_EXTINGUISHER_TYPES = frozenset({"none", "co2", "methyl_bromide"})

# Historical propulsion & airframe reference sets (ADR-0068 / Spec 0158 / Spec 0159 / Spec 0160).
KNOWN_AIR_COOLED_RADIALS = frozenset({
    "a20g", "a6m2", "a6m5", "b17g", "b24j", "b25j", "b26b", "c47", "cr42", "d3a1", "fokker-dr1", "fw190-a8", "g4m1", "halifax-b3", "hs129",
    "i16", "il4", "ju52-3m", "ki43", "la5fn", "la7", "nieuport-17", "p47b", "p47d-25", "po2",
    "sm79", "sopwith-camel", "sopwith-triplane", "tu2", "wellington-bx",
})
KNOWN_LIQUID_SABRES = frozenset({"tempest-v", "typhoon-1b"})
KNOWN_JETS = frozenset({"ar234-b2", "ho229-v3", "me262-a1a"})
KNOWN_ROCKETS = frozenset({"me163-b1a"})
KNOWN_FUSELAGE_ONLY_FIGHTERS = frozenset({
    "albatros-dva", "ar234-b2", "bf109-f2", "bf109-g6", "bf109-k4", "cr42", "fokker-dr1", "fw190-a8", "fw190-d9",
    "i16", "il2m3", "me262-a1a", "nieuport-17", "p47b", "p47d-25", "po2",
    "sopwith-camel", "sopwith-triplane", "spitfire-mk2a", "spitfire-mk9",
})
KNOWN_TAILLESS = frozenset({"ho229-v3", "me163-b1a"})
KNOWN_FINLESS = frozenset({"ho229-v3", "fokker-dr1", "nieuport-17"})
KNOWN_ULLAGE_INERTED = frozenset({"il2m3", "la5fn", "la7", "pe2", "tu2", "yak3", "yak9"})
KNOWN_EXTINGUISHER_EQUIPPED = frozenset({
    "a20g", "a6m5", "ar234-b2", "b17g", "b24j", "b25j", "b26b", "bf110-g4", "c47",
    "halifax-b3", "he111-h16", "he177", "ho229-v3", "hs129", "il4", "ju52-3m", "ju88-a4",
    "lancaster-b1", "me262-a1a", "mosquito-fb6", "p38j", "pe2", "sm79", "tempest-v", "tu2",
    "wellington-bx",
})
KNOWN_METHYL_BROMIDE = frozenset({
    "halifax-b3", "lancaster-b1", "mosquito-fb6", "tempest-v", "wellington-bx",
})
KNOWN_SINGLE_ENGINE_NO_EXTINGUISHER = frozenset({
    "a6m2", "albatros-dva", "bf109-f2", "bf109-g6", "bf109-k4", "cr42", "d3a1", "fokker-dr1", "fw190-a8", "fw190-d9", "hurricane-mk2b",
    "i16", "il2m3", "ju87d", "ki43", "la5fn", "la7", "mc202", "me163-b1a", "nieuport-17", "p39q", "p47b", "p47d-25",
    "p51d-25", "po2", "sopwith-camel", "sopwith-triplane", "spitfire-mk14", "spitfire-mk2a", "spitfire-mk9",
    "typhoon-1b", "yak1", "yak3", "yak9",
})

REQUIRED_DAMAGE_SHADERS = (
    "airframe_damaged.gdshader",
    "spitfire_condensation.gdshader",
)
OPTIONAL_SPEC0160_SHADERS = (
    "canopy_oil.gdshaderinc",
    "cockpit_smoke.gdshader",
)
CORE_ARMORED_PARTS = ("FuselageCenter", "WingInnerL", "WingInnerR", "Cockpit")

DEFAULT_CMA_WING_BODY = 0.38
DEFAULT_CNB_FUSELAGE = -0.055


def _is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _is_plain_cc_by(text: str) -> bool:
    lowered = text.lower()
    plain = (
        "attribution 4.0 international" in lowered
        or "licensed under cc by 4.0" in lowered
        or "licence: cc by 4.0" in lowered
        or ", cc by 4.0." in lowered
    )
    return plain and "sharealike" not in lowered and "share-alike" not in lowered


def _resolve_tank_zone(tank: dict[str, Any]) -> int:
    z = tank.get("zoneIndex")
    if isinstance(z, int) and not isinstance(z, bool) and z in (0, 1, 2):
        return z
    arm = tank.get("arm")
    if isinstance(arm, list) and len(arm) == 3 and _is_finite_number(arm[1]):
        y = float(arm[1])
        if y < -0.3:
            return 1
        if y > 0.3:
            return 2
    return 0


def audit_aircraft(ac_id: str, ac: dict[str, Any], dmg: dict[str, Any] | None) -> list[str]:
    """Validate one aircraft's ``aircraft.json`` and ``damage.json`` against all 5 Spec 0160 §4 checks."""
    errors: list[str] = []

    def err(check: int, msg: str) -> None:
        errors.append(f"{ac_id} [check {check}]: {msg}")

    # ---- Check 1: Explicit coolingType & propGovernorType (zero misclassified radials or Sabres) ----
    cooling = ac.get("coolingType")
    gov = ac.get("propGovernorType")
    fuel_type = ac.get("fuelType")
    engines = ac.get("engines")
    engine_count = len(engines) if isinstance(engines, list) and len(engines) > 0 else 1

    if not isinstance(cooling, str) or cooling not in VALID_COOLING_TYPES:
        err(1, f"coolingType must be one of {sorted(VALID_COOLING_TYPES)}, got {cooling!r}")
    if not isinstance(gov, str) or gov not in VALID_PROP_GOVERNOR_TYPES:
        err(1, f"propGovernorType must be one of {sorted(VALID_PROP_GOVERNOR_TYPES)}, got {gov!r}")

    if isinstance(engines, list):
        for idx, eng in enumerate(engines):
            if not isinstance(eng, dict):
                err(1, f"engines[{idx}] must be an object")
                continue
            ec = eng.get("coolingType")
            if ec is not None and (not isinstance(ec, str) or ec not in VALID_COOLING_TYPES):
                err(1, f"engines[{idx}].coolingType invalid: {ec!r}")
            eg = eng.get("propGovernorType")
            if eg is not None and (not isinstance(eg, str) or eg not in VALID_PROP_GOVERNOR_TYPES):
                err(1, f"engines[{idx}].propGovernorType invalid: {eg!r}")

    engine_sound = ac.get("engineSound")
    if isinstance(engine_sound, dict):
        sound_layout = str(engine_sound.get("layout", "")).lower()
    elif isinstance(engine_sound, list):
        sound_layout = " ".join(str(s.get("layout", "")).lower() for s in engine_sound if isinstance(s, dict))
    else:
        sound_layout = ""
    if ac_id in KNOWN_AIR_COOLED_RADIALS or "radial" in sound_layout or "rotary" in sound_layout:
        if cooling != "air":
            err(1, f"radial/rotary aircraft misclassified as coolingType={cooling!r} (must be 'air')")
    if ac_id in KNOWN_LIQUID_SABRES and cooling != "liquid":
        err(1, f"Napier Sabre aircraft misclassified as coolingType={cooling!r} (must be 'liquid')")
    if ac_id in KNOWN_JETS and cooling != "jet":
        err(1, f"jet aircraft misclassified as coolingType={cooling!r} (must be 'jet')")
    if ac_id in KNOWN_ROCKETS and cooling != "rocket":
        err(1, f"rocket aircraft misclassified as coolingType={cooling!r} (must be 'rocket')")

    if cooling in ("jet", "rocket"):
        if gov != "none":
            err(1, f"{cooling} aircraft must use propGovernorType='none', got {gov!r}")
    elif cooling in ("liquid", "air"):
        if gov == "none":
            err(1, f"{cooling} piston aircraft cannot use propGovernorType='none'")

    cap_kpa = ac.get("coolantCapPressureKpa")
    if cooling == "liquid":
        if cap_kpa is not None and (not _is_finite_number(cap_kpa) or float(cap_kpa) <= 0.0):
            err(1, f"liquid-cooled aircraft must have coolantCapPressureKpa > 0, got {cap_kpa!r}")
    elif cooling in ("air", "jet", "rocket"):
        if cap_kpa is not None and (not _is_finite_number(cap_kpa) or float(cap_kpa) != 0.0):
            err(1, f"{cooling} aircraft must have coolantCapPressureKpa == 0, got {cap_kpa!r}")

    if fuel_type is not None and (not isinstance(fuel_type, str) or fuel_type not in VALID_FUEL_TYPES):
        err(1, f"fuelType invalid: {fuel_type!r}")
    if cooling == "jet" and fuel_type != "j2_kerosene":
        err(1, f"jet aircraft must use fuelType='j2_kerosene', got {fuel_type!r}")
    if cooling == "rocket" and fuel_type != "hypergolic_rocket":
        err(1, f"rocket aircraft must use fuelType='hypergolic_rocket', got {fuel_type!r}")

    # ---- Check 2: fuelTanks[] sum == fuelMassKg ± 0.1 kg & zero phantom wing tanks ----
    fuel_mass = ac.get("fuelMassKg")
    fuel_tanks = ac.get("fuelTanks")
    zone_masses = {0: 0.0, 1: 0.0, 2: 0.0}
    if not _is_finite_number(fuel_mass) or float(fuel_mass) <= 0.0:
        err(2, f"fuelMassKg must be finite positive number, got {fuel_mass!r}")
    if not isinstance(fuel_tanks, list) or len(fuel_tanks) == 0:
        err(2, "fuelTanks[] must be a non-empty list")
    else:
        total_tank_kg = 0.0
        for idx, tank in enumerate(fuel_tanks):
            if not isinstance(tank, dict):
                err(2, f"fuelTanks[{idx}] must be an object")
                continue
            arm = tank.get("arm")
            if not isinstance(arm, list) or len(arm) != 3 or not all(_is_finite_number(v) for v in arm):
                err(2, f"fuelTanks[{idx}].arm must be [x, y, z] finite numbers")
            cap = tank.get("capacityKg")
            if not _is_finite_number(cap) or float(cap) <= 0.0:
                err(2, f"fuelTanks[{idx}].capacityKg must be > 0, got {cap!r}")
                continue
            init_kg = tank.get("initialKg", cap)
            if not _is_finite_number(init_kg) or float(init_kg) < 0.0 or float(init_kg) > float(cap) + 1e-6:
                err(2, f"fuelTanks[{idx}].initialKg={init_kg!r} out of range [0, {cap}]")
                continue
            z_raw = tank.get("zoneIndex")
            if z_raw is not None and (not isinstance(z_raw, int) or isinstance(z_raw, bool) or z_raw not in (0, 1, 2)):
                err(2, f"fuelTanks[{idx}].zoneIndex must be 0, 1, or 2, got {z_raw!r}")
            ss_raw = tank.get("selfSealing")
            if ss_raw is not None and not isinstance(ss_raw, bool):
                err(2, f"fuelTanks[{idx}].selfSealing must be bool, got {ss_raw!r}")
            mass = float(init_kg)
            total_tank_kg += mass
            zone_masses[_resolve_tank_zone(tank)] += mass

        if _is_finite_number(fuel_mass) and abs(total_tank_kg - float(fuel_mass)) > 0.1:
            err(2, f"sum(fuelTanks)={total_tank_kg:.3f} kg != fuelMassKg={float(fuel_mass):.3f} kg (tol 0.1 kg)")

        if ac_id in KNOWN_FUSELAGE_ONLY_FIGHTERS and (zone_masses[1] > 0.0 or zone_masses[2] > 0.0):
            err(2, f"fuselage-only fighter has non-zero wing fuel tank volume (L={zone_masses[1]}, R={zone_masses[2]})")

    # ---- Check 3: structuralArchetype, armor/HP/selfSealing, Propeller*/Gear*/cooler hitboxes ----
    if dmg is None:
        err(3, "missing damage.json")
    else:
        archetype = dmg.get("structuralArchetype") or ac.get("structuralArchetype")
        if not isinstance(archetype, str) or archetype not in VALID_STRUCTURAL_ARCHETYPES:
            err(3, f"structuralArchetype must be one of {sorted(VALID_STRUCTURAL_ARCHETYPES)}, got {archetype!r}")

        redundancy = dmg.get("cableRedundancy", ac.get("cableRedundancy"))
        if redundancy is not None:
            if (
                not isinstance(redundancy, list)
                or len(redundancy) != 3
                or not all(isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= 4 for x in redundancy)
            ):
                err(3, f"cableRedundancy must be 3 ints in [1, 4], got {redundancy!r}")

        linkage = dmg.get("controlLinkageType", ac.get("controlLinkageType"))
        if linkage is not None and (not isinstance(linkage, str) or linkage not in VALID_LINKAGE_TYPES):
            err(3, f"controlLinkageType invalid: {linkage!r}")

        volumes = dmg.get("volumes")
        if not isinstance(volumes, list) or len(volumes) == 0:
            err(3, "damage.json volumes[] must be a non-empty list")
            volumes = []

        by_part: dict[str, list[dict[str, Any]]] = {}
        for idx, vol in enumerate(volumes):
            if not isinstance(vol, dict):
                err(3, f"damage.json volumes[{idx}] must be an object")
                continue
            part = vol.get("partId")
            if not isinstance(part, str) or not part:
                err(3, f"damage.json volumes[{idx}] missing partId")
                continue
            by_part.setdefault(part, []).append(vol)
            if "armorMmRha" in vol and (not _is_finite_number(vol["armorMmRha"]) or float(vol["armorMmRha"]) < 0.0):
                err(3, f"damage.json {part} armorMmRha invalid: {vol['armorMmRha']!r}")
            if "structuralHp" in vol and (not _is_finite_number(vol["structuralHp"]) or float(vol["structuralHp"]) <= 0.0):
                err(3, f"damage.json {part} structuralHp invalid: {vol['structuralHp']!r}")
            if "selfSealing" in vol and not isinstance(vol["selfSealing"], bool):
                err(3, f"damage.json {part} selfSealing must be bool: {vol['selfSealing']!r}")

        # Phantom wing-tank hitbox guard (Check 2 cross-referenced against damage.json).
        if zone_masses[1] <= 0.0 and "FuelTankWingL" in by_part:
            err(2, "phantom FuelTankWingL hitbox in damage.json with zero port wing fuel")
        if zone_masses[2] <= 0.0 and "FuelTankWingR" in by_part:
            err(2, "phantom FuelTankWingR hitbox in damage.json with zero starboard wing fuel")
        if ac_id in KNOWN_FUSELAGE_ONLY_FIGHTERS and ("FuelTankWingL" in by_part or "FuelTankWingR" in by_part):
            err(2, "fuselage-only fighter has phantom FuelTankWingL/R volume in damage.json")

        # Armor & HP presence on core parts and engines.
        required_armored = list(CORE_ARMORED_PARTS) + [f"Engine{e}" for e in range(engine_count)]
        for part in required_armored:
            rows = by_part.get(part)
            if not rows:
                err(3, f"missing required core volume {part} in damage.json")
                continue
            if not any("armorMmRha" in r and "structuralHp" in r for r in rows):
                err(3, f"core volume {part} missing armorMmRha/structuralHp overrides in damage.json")

        # Fuel tank armor/HP/selfSealing fields on all present tank volumes and active zones.
        for zone_idx, tank_part in ((0, "FuelTankMain"), (1, "FuelTankWingL"), (2, "FuelTankWingR")):
            rows = by_part.get(tank_part)
            if zone_masses[zone_idx] > 0.0 and not rows:
                err(3, f"active fuel zone {zone_idx} missing {tank_part} armor/HP/selfSealing entry in damage.json")
            if rows:
                if not any("selfSealing" in r and "armorMmRha" in r and "structuralHp" in r for r in rows):
                    err(3, f"{tank_part} missing armorMmRha/structuralHp/selfSealing in damage.json")

        # Required Propeller* hitboxes on piston aircraft; exempted on jets and rockets.
        if cooling in ("liquid", "air"):
            for e in range(engine_count):
                if f"Propeller{e}" not in by_part:
                    err(3, f"missing required Propeller{e} hitbox in damage.json")

        # Required Gear* hitbox when aircraft defines landing gear.
        gear_legs = ac.get("gear")
        if isinstance(gear_legs, list) and len(gear_legs) > 0:
            if not any(p.startswith("Gear") for p in by_part):
                err(3, "missing Gear* hitbox volume in damage.json")

        # Required cooler subSystemVolumes per coolingType (proper exemptions for non-liquid/jets/rockets).
        sub_vols = dmg.get("subSystemVolumes")
        if sub_vols is None:
            sub_vols = []
        elif not isinstance(sub_vols, list):
            err(3, "damage.json subSystemVolumes must be a list")
            sub_vols = []

        subs_by_engine: dict[int, set[str]] = {}
        for idx, sv in enumerate(sub_vols):
            if not isinstance(sv, dict):
                err(3, f"subSystemVolumes[{idx}] must be an object")
                continue
            ss_name = sv.get("subSystem")
            e_idx = sv.get("engineIndex", 0)
            if not isinstance(ss_name, str) or not ss_name:
                err(3, f"subSystemVolumes[{idx}] missing subSystem")
                continue
            if not isinstance(e_idx, int) or isinstance(e_idx, bool) or not (0 <= e_idx < engine_count):
                err(3, f"subSystemVolumes[{idx}] engineIndex {e_idx!r} out of range 0..{engine_count - 1}")
                continue
            subs_by_engine.setdefault(e_idx, set()).add(ss_name)

        if cooling == "liquid":
            for e in range(engine_count):
                present = subs_by_engine.get(e, set())
                for req_sub in ("Radiator", "CoolantHeader", "OilCooler", "OilTank"):
                    if req_sub not in present:
                        err(3, f"liquid engine {e} missing {req_sub} in subSystemVolumes")
        elif cooling == "air":
            for e in range(engine_count):
                present = subs_by_engine.get(e, set())
                for forbidden in ("Radiator", "CoolantHeader"):
                    if forbidden in present:
                        err(3, f"air-cooled engine {e} must not have liquid {forbidden} in subSystemVolumes")
                for req_sub in ("OilCooler", "OilTank"):
                    if req_sub not in present:
                        err(3, f"air-cooled engine {e} missing {req_sub} in subSystemVolumes")
        elif cooling == "jet":
            for e in range(engine_count):
                present = subs_by_engine.get(e, set())
                for forbidden in ("Radiator", "CoolantHeader"):
                    if forbidden in present:
                        err(3, f"jet engine {e} must not have liquid {forbidden} in subSystemVolumes")
                if "OilTank" not in present:
                    err(3, f"jet engine {e} missing bearing OilTank in subSystemVolumes")
        elif cooling == "rocket":
            for e in range(engine_count):
                present = subs_by_engine.get(e, set())
                for forbidden in ("Radiator", "CoolantHeader"):
                    if forbidden in present:
                        err(3, f"rocket engine {e} must not have liquid {forbidden} in subSystemVolumes")

    # ---- Check 4: Historical extinguisherType/extinguisherCharges bounds & hasUllageInerting ----
    ext_type = ac.get("extinguisherType")
    ext_charges = ac.get("extinguisherCharges")
    ullage_inert = ac.get("hasUllageInerting")

    if not isinstance(ext_type, str) or ext_type not in VALID_EXTINGUISHER_TYPES:
        err(4, f"extinguisherType must be one of {sorted(VALID_EXTINGUISHER_TYPES)}, got {ext_type!r}")
    if not isinstance(ext_charges, int) or isinstance(ext_charges, bool):
        err(4, f"extinguisherCharges must be an int, got {ext_charges!r}")
    else:
        if ext_type == "none" and ext_charges != 0:
            err(4, f"extinguisherType='none' requires extinguisherCharges=0, got {ext_charges}")
        elif ext_type in ("co2", "methyl_bromide") and not (1 <= ext_charges <= 2):
            err(4, f"extinguisherType='{ext_type}' requires extinguisherCharges in [1, 2], got {ext_charges}")

    if ac_id in KNOWN_SINGLE_ENGINE_NO_EXTINGUISHER:
        if ext_type != "none" or ext_charges != 0:
            err(4, f"single-engine fighter without historical bottle must have none/0, got {ext_type!r}/{ext_charges!r}")
    elif ac_id in KNOWN_EXTINGUISHER_EQUIPPED:
        if ext_type not in ("co2", "methyl_bromide") or not isinstance(ext_charges, int) or not (1 <= ext_charges <= 2):
            err(4, f"extinguisher-equipped aircraft must have co2|methyl_bromide with 1-2 charges, got {ext_type!r}/{ext_charges!r}")
        if ac_id in KNOWN_METHYL_BROMIDE and ext_type != "methyl_bromide":
            err(4, f"RAF Graviner aircraft must have extinguisherType='methyl_bromide', got {ext_type!r}")

    if not isinstance(ullage_inert, bool):
        err(4, f"hasUllageInerting must be an explicit bool, got {ullage_inert!r}")
    else:
        expected_inert = ac_id in KNOWN_ULLAGE_INERTED
        if ullage_inert != expected_inert:
            err(4, f"hasUllageInerting={ullage_inert} != expected {expected_inert}")

    # ---- Check 5a: Finite non-negative aero decomposition stability shares (cmaWingBody, cnbFuselage) ----
    cma_raw = ac.get("cmaWingBody")
    cnb_raw = ac.get("cnbFuselage")
    if cma_raw is not None and not _is_finite_number(cma_raw):
        err(5, f"cmaWingBody must be finite number, got {cma_raw!r}")
    if cnb_raw is not None and not _is_finite_number(cnb_raw):
        err(5, f"cnbFuselage must be finite number, got {cnb_raw!r}")

    cm_alpha_raw = ac.get("cmAlphaPerRad", -0.60)
    cn_beta_raw = ac.get("cnBetaPerRad", 0.12)
    if not _is_finite_number(cm_alpha_raw) or not _is_finite_number(cn_beta_raw):
        err(5, f"cmAlphaPerRad={cm_alpha_raw!r} / cnBetaPerRad={cn_beta_raw!r} must be finite")
    elif (cma_raw is None or _is_finite_number(cma_raw)) and (cnb_raw is None or _is_finite_number(cnb_raw)):
        cma_wb = float(cma_raw) if cma_raw is not None else DEFAULT_CMA_WING_BODY
        cnb_fus = float(cnb_raw) if cnb_raw is not None else DEFAULT_CNB_FUSELAGE
        cm_alpha = float(cm_alpha_raw)
        cn_beta = float(cn_beta_raw)

        if not (-3.0 <= cma_wb <= 2.0):
            err(5, f"cmaWingBody={cma_wb} out of valid range [-3.0, 2.0]")
        if not (-1.0 <= cnb_fus <= 1.0):
            err(5, f"cnbFuselage={cnb_fus} out of valid range [-1.0, 1.0]")

        cma_tail = cm_alpha - cma_wb
        cnb_fin = cn_beta - cnb_fus
        tail_share = (-cma_tail) / max(1e-6, abs(cm_alpha))
        fin_share = cnb_fin / max(1e-6, abs(cn_beta))

        if not math.isfinite(tail_share) or tail_share < -1e-6:
            err(5, f"negative tail pitch stability share ({tail_share:.4f}) from cmAlpha={cm_alpha}, cmaWingBody={cma_wb}")
        if not math.isfinite(fin_share) or fin_share < -1e-6:
            err(5, f"negative fin directional stability share ({fin_share:.4f}) from cnBeta={cn_beta}, cnbFuselage={cnb_fus}")

        if ac_id not in KNOWN_TAILLESS and cma_wb < 0.0:
            err(5, f"tailed aircraft must have non-negative cmaWingBody, got {cma_wb}")
        if ac_id not in KNOWN_FINLESS and cnb_fus > 0.0:
            err(5, f"finned aircraft must have non-positive cnbFuselage, got {cnb_fus}")

    return errors


def audit_shaders(root: Path = ROOT) -> list[str]:
    """Validate Check 5b: ADR-0015 Protected shader headers & registrations in docs/assets-and-licensing.md."""
    errors: list[str] = []
    license_assets = root / "LICENSE-ASSETS.md"
    register_path = root / "docs" / "assets-and-licensing.md"
    shaders_dir = root / "game" / "assets" / "shaders"

    if not license_assets.exists():
        errors.append("shaders [check 5]: LICENSE-ASSETS.md is missing (ADR-0015)")
    if not register_path.exists():
        errors.append("shaders [check 5]: docs/assets-and-licensing.md is missing")
        return errors

    register_text = register_path.read_text(encoding="utf-8", errors="replace")

    def check_shader(filename: str, required: bool) -> None:
        shader_path = shaders_dir / filename
        if not shader_path.exists():
            if required:
                errors.append(f"shaders [check 5]: required damage shader missing: game/assets/shaders/{filename}")
            return

        content = shader_path.read_text(encoding="utf-8", errors="replace")
        head = content[:600]
        if _is_plain_cc_by(content):
            errors.append(f"shaders [check 5]: game/assets/shaders/{filename} declares forbidden plain CC BY 4.0 (ADR-0015)")
        if "ADR-0015" not in head and "Protected" not in head:
            errors.append(f"shaders [check 5]: game/assets/shaders/{filename} missing ADR-0015 Protected header")
        if filename not in register_text:
            errors.append(f"shaders [check 5]: game/assets/shaders/{filename} not registered in docs/assets-and-licensing.md")

    for name in REQUIRED_DAMAGE_SHADERS:
        check_shader(name, required=True)
    for name in OPTIONAL_SPEC0160_SHADERS:
        check_shader(name, required=False)

    return errors


def audit_fleet(root: Path = ROOT, expect_count: int = EXPECTED_FLEET_COUNT) -> tuple[int, int, list[str]]:
    """Audit the entire flyable aircraft fleet and damage shaders under ``root``.

    Returns ``(passed_aircraft, total_aircraft, errors)``.
    """
    aircraft_root = root / "game" / "assets" / "aircraft"
    if not aircraft_root.exists():
        return 0, 0, [f"fleet: directory not found: {aircraft_root}"]

    aircraft_dirs = sorted(
        d for d in aircraft_root.iterdir() if d.is_dir() and (d / "aircraft.json").exists()
    )
    total = len(aircraft_dirs)
    passed = 0
    errors: list[str] = []

    if expect_count > 0 and total != expect_count:
        errors.append(f"fleet: expected {expect_count} flyable aircraft, found {total}")

    for ac_dir in aircraft_dirs:
        ac_id = ac_dir.name
        try:
            ac_data = json.loads((ac_dir / "aircraft.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{ac_id}: failed to parse aircraft.json: {exc}")
            continue

        dmg_path = ac_dir / "damage.json"
        dmg_data: dict[str, Any] | None = None
        if dmg_path.exists():
            try:
                dmg_data = json.loads(dmg_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                errors.append(f"{ac_id}: failed to parse damage.json: {exc}")
                continue

        ac_errors = audit_aircraft(ac_id, ac_data, dmg_data)
        if ac_errors:
            errors.extend(ac_errors)
        else:
            passed += 1

    errors.extend(audit_shaders(root))
    return passed, total, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit 47-aircraft Spec 0160 / ADR-0068 damage & propulsion data.")
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root path (default: auto-detected).")
    parser.add_argument("--expect-count", type=int, default=EXPECTED_FLEET_COUNT, help="Expected flyable aircraft count (0 to skip).")
    parser.add_argument("--verbose", action="store_true", help="Print per-check summary details.")
    args = parser.parse_args(argv)

    passed, total, errors = audit_fleet(root=args.root, expect_count=args.expect_count)
    if errors:
        for msg in errors:
            print(f"ERROR: {msg}", file=sys.stderr)
        print(f"{passed}/{total} PASS, {len(errors)} errors")
        return 1

    print(f"{passed}/{total} PASS, 0 errors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
