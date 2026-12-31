# Spec 0180 — Optional Historical Livery Combination Filtering

- **Status:** done
- **Date:** 2026-12-31
- **Related ADR:** [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)
- **Builds on:** [Spec 0178](0178-bf109-modular-camouflage-markings-and-immatriculation.md), [Spec 0179](0179-fleet-wide-modular-camouflages-markings-and-immatriculation.md)
- **Scope:** Engine-free livery model (`src/IronSkies.FlightModel/Aircraft`), all 52 aircraft `livery.json` manifests, `markings.json`, `immatriculations.json`, `GameSettings`, Single Player / Online / Gallery livery selectors, 29-language localization, tests, and L2 wiki docs.

## Problem

Specs 0178 and 0179 unlocked independent selection of **Basic Camouflage**, **National Markings** (23 sets across WW1 and WW2), and **Immatriculation** (30+ curated squadron/tactical codes plus `Custom Code...` and `None`) across all 52 flyable aircraft. Currently, every dropdown shows the entire unfiltered fleet catalog regardless of which aircraft is chosen — allowing historically nonsensical combinations (such as WW1 markings on a Me 262, Luftwaffe Balkenkreuz on a Spitfire, North Africa desert camouflage on a Slovak National Uprising Bf 109 G-6, or bomber squadron codes on single-seat fighters) to clutter the picker by default.

Players should get **historically meaningful combinations by default**, with aircraft selection automatically filtering out inappropriate markings, camouflages, and immatriculations, while keeping an **optional toggle** so anyone who wants unconstrained sandbox combinations can disable the filter with one click.

## Goals & Non-Negotiable Invariants

1. **Historical filter ON by default, optional toggle everywhere:**
   - Persisted setting `GameSettings.LiveryHistoricalFilter` (default `true`, saved under `[livery] historical_filter` in `user://settings.cfg`).
   - Exposed as a checkbox (`livery.historical_filter`) in Single Player, Online (`Launcher.LiveryUi.cs`), and Gallery (`Gallery.LiveryUi.cs`).
   - Toggling OFF immediately unlocks all camouflages on the aircraft, all 23 national markings, and all immatriculations. Toggling ON immediately filters and coerces any now-inappropriate active layer to a valid historical combination.
2. **Dead-end-free hierarchical cascade (`Aircraft -> National Markings -> Camouflage & Immatriculation`):**
   - **Aircraft -> National Markings (`allowedMarkings`):** Each of the 52 `livery.json` manifests declares its `aircraftRole` (`fighter`, `heavy-fighter`, `bomber`, `ww1-fighter`, `flying-wing`) and exact historically meaningful `allowedMarkings` (always including `defaultMarkings` and `"none"`).
   - **Aircraft + Markings -> Camouflage (`historicalForAircraft`, `allowedMarkings`):** Variant-inappropriate schemes (e.g. 1940 Battle of Britain on a 1944 Tempest V or Spitfire Mk XIV, Camel schemes on a Nieuport 17) carry `historicalForAircraft: false`; theatre/operator-specific schemes (e.g. North Africa desert, Soviet Lend-Lease, RAF Lend-Lease) declare `allowedMarkings`. Choosing `"none"` (unmarked) exposes all historically valid camouflages for that aircraft without dead-ends.
   - **Aircraft + Markings -> Immatriculation (`compatibleMarkings`, `compatibleRoles`, `compatibleAircraft`):** Curated unit codes filter by matching markings, aircraft role, and optional specific aircraft list. `"none"` is always allowed; `"custom"` is allowed on every aircraft with fuselage or fin markings (`ho229-v3` flying wing filters to `"none"` only when historical filter is ON).
   - **Automatic coercion on aircraft or marking switch:** `AircraftLiveryCatalog.CoerceSelection(aircraftId, selection, historicalOnly)` keeps compatible choices intact and cleanly updates incompatible choices — when switching national markings while a curated preset was active (e.g. Bf 109 G-6 from `luftwaffe-1944` + `lw-yellow-7-ii` to `slovak-snp-1944`), it automatically promotes the first historical preset for the new nation (`snp-white-2-bozik`) while respecting explicit `"none"` or `"custom"` selections.
3. **Zero broken defaults, zero orphaned assets, CLI & MP safety:**
   - All 52 aircraft `defaultSelection` values pass the historical filter.
   - Every `(aircraft, allowedMarking)` pair has `>= 1` valid camouflage and `>= 1` valid immatriculation.
   - Every marking in `markings.json` and every immatriculation in `immatriculations.json` is reachable by at least one aircraft with historical filtering ON (including newly added WW1, Romanian, Finnish, and Italian Co-Belligerent historical presets).
   - Raw `AircraftLiveryCatalog.TryResolve(...)` continues to resolve any combination so multiplayer peers or explicit CLI overrides (`--camo`, `--markings`, `--immatriculation`, `--livery-all`) always render cleanly regardless of the local filter toggle.
4. **Determinism, licensing & localization:**
   - Pure `double` (zero `float`) in `src/IronSkies.FlightModel/Aircraft/AircraftLiveryModel.cs` (ADR-0007).
   - All generated manifests remain ADR-0015 Protected original work with zero prohibited symbols.
   - New UI strings (`livery.historical_filter`, `livery.historical_filter_tooltip`) translated across all 29 locales (`tools/check_locales.py` green).

## Implementation Checklist

- [x] Reserve Spec 0180 and create `feature/0180-livery-historical-filter` branch.
- [x] Extend `AircraftLiveryModel.cs` with role/compatibility metadata, `GetAllowedMarkings`, `GetAllowedCamouflages`, `GetAllowedImmatriculations`, `IsSelectionHistoricallyValid`, and `CoerceSelection` (pure `double`, zero `float`).
- [x] Add historical compatibility metadata (`tools/textures/fleet_livery_rules.py` + `build_fleet_liveries.py`) and curated WW1/Romanian/Finnish/Italian immatriculation presets (`build_livery_markings.py`), regenerating `immatriculations.json` and all 52 `livery.json` manifests (zero dead-ends, zero orphaned markings or immatriculations).
- [x] Add `GameSettings.LiveryHistoricalFilter` (default `true`, `[livery] historical_filter`, CLI `--livery-all` / `--no-livery-historical-filter` / `--livery-historical-only`) and coerce non-CLI selections cleanly.
- [x] Wire the optional checkbox (`livery.historical_filter`) and `Markings -> Camouflage -> Immatriculation` cascading dropdowns (`FitToLongestItem = false`) in `Launcher.LiveryUi.cs` (Single Player & Online) and `Gallery.LiveryUi.cs`.
- [x] Add 29-locale translations for `livery.historical_filter` and `livery.historical_filter_tooltip` (`1,375` keys each, `0` missing glyphs).
- [x] Expand `AircraftLiveryTests.cs` and `tests/python/test_livery_assets.py` (52/52 zero-dead-end, default validity, coercion, sandbox unlock, and zero-orphan invariants).
- [x] Visually verify `1280×720` Single Player, Online, and Gallery (EN & SK) UI captures (caught & fixed Godot 4 `OptionButton.FitToLongestItem` panel overflow).
- [x] Update `docs/wiki/aircraft-pipeline.md`, run full 15-check `tools/run_gates.sh`, merge PR, and rebuild `main`.
