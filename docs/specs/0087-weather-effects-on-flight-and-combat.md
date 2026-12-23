# 0087 — Weather effects on flight and combat

**Status:** proposed
**Updated:** 2026-12-23
**Area:** flight-model, AI, combat, net, UI

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) step W6,
> [spec 0082](0082-weather-data-and-shared-cloud-field.md) (needed first),
> [spec 0012](0012-flight-model-realism.md), [spec 0036](0036-learned-ai-pilots.md),
> [spec 0065](0065-destructible-integrated-aaa-and-radars.md),
> [ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md).

## Goal

Cloud is something a pilot plans with: cover from fighters and flak, rough air under a cumulus, danger
in a thunderstorm and ice above the freezing level. Player, AI and flak follow the same rules.

## Current state

- `DrydenTurbulence` uses one strength value from height above ground. It ignores cloud.
- Vertical air motion does not exist. There is no icing in the code.
- Fighters, gunners and flak use average cloud layers through `WeatherCloudLineOfSight` (spec 0082
  step 2). Wingmen have no perception model: they hold fire at a target behind cloud but still follow it.
- The replay format is at version 6. `calm` must stay bit-identical.

## Requirements and constraints

- Deterministic, no allocation, at most 5 µs per aircraft and step for all weather effects.
- Published sources for every number; validation table as in earlier flight-model work.
- Server decides which effects are active; clients see the setting before joining.
- Icing is on by default; the server's setting applies online (owner, 2026-12-23).
- AI fighters, gunners and optical flak never see through cloud (owner, 2026-12-23).

## Design

- **Rough air:** turbulence strength from cloud type, position in the cell, front and terrain wind. The
  Dryden model stays and gets a local strength.
- **Vertical air:** updraught under and in growing cumulus, sinking air between them, downdraught and
  gust front in mature and dissolving storm cells, waves near lenticular clouds. Added to
  `WindVelocityEnu` as the missing third component.
- **Icing:** growth depends on temperature, liquid water, drop size and speed. Clear ice dominates in
  heaped cloud and rime in layered cloud (see [FAA AC 91-74B](https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_91-74B.pdf)).
  Effects: less lift and earlier stall, more drag and mass, propeller loss, blocked airspeed reading,
  iced windscreen, carburettor ice where the engine type had it. De-icing boots, heaters and fluid as
  aircraft data. Ice melts or sublimates in warm or dry air.
- **Engine and runway:** air density already follows temperature. Wet, snowy and icy runways change
  brake and roll friction.
- **Sight:** AI uses optical depth along the line, plus haze and sun glare. A lost target is searched
  for near its last known course. Optical flak stops or fires blind barrages; radar-guided flak continues.
- **Navigation help:** briefing shows cloud base, tops, freezing level and icing layers (spec 0085).

## Plan

1. [ ] Research note `docs/research/weather-flight-effects.md`: vertical speeds, turbulence and icing
   numbers with sources and limits.
2. [ ] Local turbulence from the cloud field; validation of strength per type.
3. [ ] Vertical air for cumulus, storm cells and waves; glide and climb tests.
4. [ ] Icing state per aircraft: growth, loss and aerodynamic effect, first on Spitfire Mk IX and
   B-17G.
5. [ ] De-icing data for the whole fleet with sources; cockpit controls and AI use of them.
6. [ ] Frozen airspeed probe, windscreen ice (visual part with spec 0086), carburettor ice.
7. [ ] AI sight including wingmen, search after losing sight, and flak from the shared field; server and single-player
   the same.
8. [ ] Bomber and fighter AI avoid storm cells and use cloud cover when damaged; formations open up in
   cloud.
9. [ ] Learned pilots: measure behaviour with cloud first; retrain only if they fail.
10. [ ] Runway friction by surface water, snow and ice.
11. [ ] Replay version 7, session save, server options and launcher realism page.

## Acceptance and verification

- `calm` and all take-off reference values unchanged: `python3 tools/check_takeoffs.py`.
- Validation table: gust strength and vertical speed inside the source range for each cloud type.
- An aircraft in level flight in icing cloud loses speed over time, and recovers in warm air.
- A target inside a cloud with optical depth above 3 is never seen by AI or optical flak.
- No aircraft of the fleet breaks up in ordinary cumulus at cruise speed.
- `net_smoke_test.sh`, `replay_smoke_test.sh`, formation and mission tests, full `tools/run_gates.sh`.

## Risks and decisions

- Icing can frustrate new players. It is on by default, so a cockpit message must warn early, and the
  realism page has a clear switch.
- Vertical air changes AI energy fights. Compare win rates before and after on 200 seeded duels.
- Better cover in cloud lowers flak and AI hits. Tune by detection rules, not by hidden bonuses.

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
