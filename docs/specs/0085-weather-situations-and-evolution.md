# 0085 — Weather situations, variety and change over time

**Status:** proposed
**Updated:** 2026-12-23
**Area:** weather, UI, net, tools, localization

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) step W4,
> [spec 0082](0082-weather-data-and-shared-cloud-field.md) (needed first),
> [weather presets](../weather-presets.md),
> [spec 0060](0060-multilingual-european-localization-and-atc-comms.md).

## Goal

Every flight can have a different, plausible sky for its month and place, in every theatre, and the
weather develops while flying. The pilot can still choose exactly what they want.

## Current state

- 4 uniform presets, 7 curated and 36 monthly maps. Normandy and north-west France offer only the
  uniform four, because `WeatherPresetHelper.FilterForTheatre` hides the rest.
- A preset is fixed: same values, same clouds, every time. Only large pressure systems turn slowly.
- `data/weather/era5_europe_monthly_climatology.json` has 16 stations with cloud cover, wind, rain,
  snow, storm days, humidity and freezing level per month (CC BY 4.0).
- The launcher shows a list, a month picker and the forecast map only for `europe-1944`.

## Requirements and constraints

- Same situation, month, place, start time and seed give the same weather on server, client and replay.
- Existing preset names, files and `--weather <name>` keep working.
- Generating a weather takes at most 50 ms and never runs in the frame loop.
- All new texts in the 29 language files.

## Design

- **Situation** = a data file with ranges and a timeline:
  `game/assets/weather/situations/<id>.json` (months, start time, layers with type and ranges, wind,
  visibility, storm activity, steps over time). Players can add own files, as with presets.
- **First 24 situations**

| Group | Situations |
| --- | --- |
| High pressure | clear and dry; hazy heat; fair cumulus; cloud streets; morning valley fog; sea fog on the coast; winter gloom under inversion; clear frost |
| Warm front | cirrus ahead of a front; halo veil and altostratus; steady rain; warm sector with low cloud and drizzle |
| Cold front | squall line; ragged clearing; showers behind the front; bright broken stratocumulus |
| Convection | building cumulus; scattered thunderstorms; evening anvils; severe storm area |
| Winter and mountain | snow showers; steady snowfall; mountain wave clouds with föhn; upslope cloud on the Alps |

- **Generator:** picks a situation by month and climate zone, or takes the chosen one, then draws values
  inside its ranges and writes a normal version 3 weather. Extreme mixtures are refused by rules, for
  example snow with a freezing level at 3,000 m.
- **Change:** key times with smooth transitions. Sun height drives cumulus growth and fog clearing.
  Fronts move with the wind. Change is the default (owner, 2026-12-23); a switch keeps the weather
  constant.
- **Launcher:** three choices, "Typical for the month" (random), "Choose situation", "Classic preset",
  plus reroll, seed, time of day and constant or changing weather. A preview shows cloud layers by
  height and a short text: base, tops, visibility, wind, icing level, trend.

## Plan

1. [ ] Situation format, loader, rule checks and tests; three situations as proof.
2. [ ] Generator with seed; test 1,000 seeds per situation for valid values and real spread.
3. [ ] Month and place weights from the climatology; compare 1,000 draws per month with the station
   cloud cover, rain and storm days.
4. [ ] Timeline and sun-driven change in `CloudFieldState`; no visible jump at key times.
5. [ ] Remaining 21 situations, each with one checked capture.
6. [ ] Launcher and host lobby for all theatres; server options `--weather-situation`,
   `--weather-seed`, `--weather-constant`.
7. [ ] Briefing text and layer drawing, translated.
8. [ ] In-game report by radio when weather changes clearly (uses the existing message system).
9. [ ] Rebuild the 36 monthly maps with cloud types and local cells through
   `tools/build_monthly_weather_presets.py`; keep the names.
10. [ ] Update `docs/weather-presets.md` with a guide for own situations.

## Acceptance and verification

- Ten random June flights over Normandy show at least five clearly different skies (contact sheet for
  the owner).
- Monthly averages of generated cloud cover within 0.10 of the climatology at all 16 stations.
- Two-hour time-lapse per group without jumps; server, client and replay agree at the end.
- Preset and launcher tests, `net_smoke_test.sh`, `replay_smoke_test.sh`, localization tests.

## Risks and decisions

- Random weather can spoil a mission. Scripted missions keep a fixed weather unless they ask for one.
- Historic days (such as 6 June 1944) are later curated files, checked against sources, not generated.
- Until spec 0083 is ready, new types fall back to the nearest of today's shapes.

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
