# 0087 — Weather effects on flight and combat

**Status:** partly implemented (steps 1–4, 7, 10, 11)
**Updated:** 2026-12-24
**Area:** flight-model, AI, combat, net, UI

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) step W6,
> [spec 0082](0082-weather-data-and-shared-cloud-field.md) (needed first),
> [spec 0012](0012-flight-model-realism.md), [spec 0036](0036-learned-ai-pilots.md),
> [spec 0065](0065-destructible-integrated-aaa-and-radars.md),
> [ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md).

## Goal

Cloud is something a pilot plans with: cover from fighters and flak, rough air under a cumulus, danger
in a thunderstorm and ice above the freezing level. Player, AI and flak follow the same rules.

## State before this spec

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

1. [x] Research note [`weather-flight-effects.md`](../research/weather-flight-effects.md): vertical
   speeds, icing and runway numbers with sources and limits.
2. [x] Local turbulence from the cloud field.
3. [x] Vertical air for cumulus, storm cells and waves.
4. [x] Icing state per aircraft: growth, loss and aerodynamic effect; B-17G with boots, Spitfire Mk IX without.
5. [ ] De-icing data for the whole fleet with sources; cockpit controls and AI use of them. Today only the
   B-17G has protection, and it always works.
6. [ ] Frozen airspeed probe, windscreen ice (visual part with spec 0086), carburettor ice.
7. [x] AI sight from the shared field for everyone. Wingmen now take the nearest enemy in sight, follow a
   lost one on its last course for 20 s and then return to the formation.
8. [ ] Bomber and fighter AI avoid storm cells and use cloud cover when damaged; formations open up in
   cloud.
9. [ ] Learned pilots: measure behaviour with cloud first; retrain only if they fail.
10. [x] Runway friction by rain, snow and freezing rain.
11. [x] Replay version 8, weather message version 5, `--no-icing`, switch in the settings, warning on the HUD.

## How it works

- `CloudFieldModel.LocalAirAt` gives vertical wind, roughness and liquid water at a point.
  `AircraftWeather` (game) adds them to every aircraft in every step through `ApplyWeatherToSim`; server,
  client and solo game share this one path.
- The server decides (`WeatherEffects`) and sends its choice with the weather. A client uses the choice of
  the server, not its own setting. Without cloud and rain nothing is asked, so `calm` stays bit-identical.
- `IcingModel` holds three thicknesses: clear ice, rime and ice on the propeller. Stall angle, lift, drag and
  thrust follow from them. Skin heating by speed counts.
- A replay without recorded effects flies without them. A new recording and its replay end at the same bits,
  flat (`replay_smoke_test.sh`) and on the globe (`globe_replay_roundtrip.sh`, broken since the automatic trim).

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

## Results

| Check | Result |
| --- | --- |
| Cost of all weather effects per aircraft and step | 0.4–3.0 µs, no allocation (budget 5 µs) |
| 24 situations at 1,500 m | up to 19.7 m/s up and 11.8 m/s down, in severe storms only; fair cumulus ±2 m/s |
| Ordinary cumulus at cruise speed, 33 aircraft types | none breaks up, −0.32 to 2.50 g |
| Icing against three NASA flights | drag +60 / +39 / +18 %, measured +62 / +45 / +15 % |
| Spitfire Mk IX in cloud at −8 °C | 117 to 108 m/s in 10 minutes, back to 117 in warm air |
| Stop from 40 m/s, Me 262 | dry 318, wet 376, snow 372, ice 1,170 m |

## Remaining work

- Steps 5, 6, 8 and 9 above.
- Win rates of 200 seeded duels before and after vertical air are not compared.
- The weight of ice is left out (1–2 % of the aircraft). Updraughts below a blue sky do not exist.
- A client sees the server's icing choice when it joins, not in the server list.
- The predicted aircraft of a client grows its ice itself; the snapshot does not carry it.
- The session file stores no aircraft, so there is no ice to save.

## Changelog

- 2026-12-24 — Vertical air, turbulence, icing, runway grip, wingmen, replay 8 and weather message 5.
- 2026-12-23 — Proposed.
