# Combat Simulation, Armament & Structural Damage Research

- **Date:** 2026-12-13 (extended 2026-12-24)
- **Status:** Complete (pre-ADR research archive)
- **Related ADRs:** [ADR-0017](../../adr/0017-airframe-damage-and-ground-contact.md), [ADR-0019](../../adr/0019-weapons-ballistics-and-payloads.md), [ADR-0020](../../adr/0020-inflight-structural-failure-and-damage-model.md), [ADR-0021](../../adr/0021-combat-visuals-tracers-and-audio-sync.md), [ADR-0045](../../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md)
- **Rollout Spec:** [Spec 0034](../../specs/0034-combat-simulation-and-structural-damage.md), [Spec 0091](../../specs/0091-fleet-gun-placement-audit-and-alignment.md), [Spec 0092](../../specs/0092-ballistics-ammunition-belts-and-impact-fidelity.md), [Spec 0093](../../specs/0093-daylight-muzzle-flash-and-caliber-tracers.md)

## Archive Index

| Document | Scope | Key Outputs |
| --- | --- | --- |
| [`aircraft-payloads.md`](aircraft-payloads.md) | All 26 flyable aircraft | Historical gun fits, defensive turrets, bombs, rockets, drop tanks, *Rüstsätze*, and body-frame station mapping backing [`stores.json`](../../../game/assets/stores/stores.json) and per-aircraft `loadouts.json`. |
| [`weapon-ballistics-and-efficiency.md`](weapon-ballistics-and-efficiency.md) | 7.7 mm – 30 mm guns, rockets & bombs | Sourced muzzle velocity, projectile mass, G1 BC, range/drop tables, armor penetration, convergence geometry, and historical rounds-to-kill calibration. |
| [`weapon-visuals-and-tracers.md`](weapon-visuals-and-tracers.md) | Tracers, muzzle FX & sim comparison | Comparison of *IL-2 Great Battles*, *DCS World*, *War Thunder*, and *Cliffs of Dover* vs Iron Skies; nation tracer chemistry (*Leuchtspur*, *Glimmspur*, *Zerleger*, M1/M20/M21, RAF 4:1) and Godot 4.7 shader design. |
| [`damage-and-structural-failure.md`](damage-and-structural-failure.md) | Detailed damage & structural failure | 32-part structural hierarchy, `damage.json` multi-layer hitboxes, terminal ballistics, 3-stage overspeed flutter, over-G/weakened-spar snapping, CoG/inertia shift, and 64-player ENet sync budgets. |
| [`weapon-fire-visualization-and-ballistics.md`](weapon-fire-visualization-and-ballistics.md) | All 33 aircraft, 7.62–37 mm | Forensic 33-aircraft GLB gun/turret placement audit, airflow-sheared daylight/night muzzle-flash physics (archetypes A–G), verified WW2 belts & national tracer palettes, static + air-to-air ballistic tables, and caliber-proportional tracer sizing for [ADR-0045](../../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md). |

## Core Engineering Conclusions

1. **Fleet payload data (`Phase 0`):** Every combat and auxiliary type (25/26 aircraft; `c47` remains an unarmed transport) can be equipped with historically grounded presets using the existing `StoreSystem` and `LoadoutLoader` without engine or wire changes, adding 8 stores (`an-m57-250`, `an-m66-2000`, `uk-mc-250`, `sc-1000`, `wgr-21`, `tank-300l-lw`, `tank-30imp-slipper`, `tank-90imp-slipper`) to [`stores.json`](../../../game/assets/stores/stores.json).
2. **External ballistics & convergence:** Current `WeaponSystem` simulates gravity only (`a = -g`). Adding quadratic air drag (`DeterministicMath`) plus per-round belt composition and wing-gun convergence transforms weapon differentiation (e.g., flat-shooting `.50 M2` / `Hispano` out to 800 m vs rapid-drop `MK 108` limited to 100–350 m).
3. **Tracer & weapon-FX readability:** Screen-space minimum width clamping (`1.2–1.6 px`), shutter-exposure length clamping (`~1/55 s`), dark-ignition offset, burnout/self-destruct puffs, and lightweight smoke ribbons fix long-range sub-pixel aliasing without breaking 0 B/frame CPU invariants or requiring per-bullet network replication.
4. **In-flight structural failure & online feasibility:** Extending ADR-0017 §2 with parent-child part detachment, 3-stage `V_ne`/`M_crit`/`V_fe`/`V_le` flutter, and combat-weakened over-G failure stays deterministic (`DeterministicMath`, 0 B in `AircraftSimulator.Step`) and fits comfortably inside the existing multiplayer budget (`<= 45 B` event-driven state updates, `< 1.0 KB/s` per client at 64 players, server-confirmed irreversible detaches `<= 1 RTT`, client-only debris).
