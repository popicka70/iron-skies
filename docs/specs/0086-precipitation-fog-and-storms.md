# 0086 — Rain, snow, fog, storms and optical effects

**Status:** implemented (2026-12-24), blind votes open
**Updated:** 2026-12-24
**Area:** rendering, weather, audio, terrain, aircraft

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) step W5,
> [spec 0083](0083-cloud-shapes-and-layers.md), [spec 0084](0084-cloud-light-and-shadows.md) (needed
> first), [spec 0044](0044-ground-photorealism-milestone-b1.md).

## Goal

Weather is visible from far away and convincing from inside: a shower can be seen, avoided, entered and
left. Fog lies in valleys, lightning belongs to a cloud, and the ground remembers the rain.

## Current state

- `PrecipitationController` draws particles in a box around the camera with a fixed fall speed. There
  are no rain shafts in the distance. In the 6,500 m thunderstorm view snow appears as a few white dots.
- Rain colour is mixed by hand and drops appear in clear gaps of the average layer.
- Lightning brightens the whole sky by a time-based value; it has no position.
- Low fog is a global haze below a height; it does not follow terrain.
- Wetness, puddles and snow are one value for the whole world. In the Christmas blizzard view the
  mountains around Innsbruck have no snow.
- The London storm costs 6.0 ms more on `Ultra` than clear weather even with clouds switched off. The
  cause is not known yet.

## Requirements and constraints

- Rain, fog and effects add at most 0.8 ms (`High`) to the cloud limit.
- Particle count and memory stay constant; no allocation per frame.
- Rain area, storm position and lightning time come from `CloudFieldModel`, equal for all players.
- Flash brightness is limited, with a "reduce flashes" option.

## Design

- **Shafts:** rain and snow below a cloud are part of the ray march, as streaked density that falls,
  bends with the wind and may dry out before the ground (virga). Snow turns to rain at the melting level.
- **Near the aircraft:** streak length from real relative speed; drops only where the field says rain;
  density follows the rain rate; snow, sleet and hail as own looks.
- **Glass:** drops run back with the air flow, clear with speed, mist in cloud, ice from spec 0087.
- **In cloud:** visibility from real extinction, with uneven density so that speed can be felt and
  other aircraft fade in and out.
- **Fog:** a height field over terrain fills valleys and coasts and burns off with the sun.
- **Lightning:** start point and time from the storm cell; light inside the cloud, visible channel when
  outside it, thunder after distance divided by the speed of sound.
- **Ground memory:** a 1 km map of water and snow collected per place, with drying and melting, feeds
  terrain, roads, roofs, trees, airfields and wheel friction display.
- **Optical effects:** rainbow opposite the sun in rain, 22° halo in cirrostratus, glory around the
  aircraft's shadow on cloud, sun pillar in ice haze. Cheap formulas, only where conditions fit.

## Plan

1. [x] Find the extra 6 ms in the storm with `gpu_attribution.sh profile` and reduce it first.
2. [x] Rain and snow shafts, virga and melting level, visible from 60 km.
3. [x] Particles from the local rain rate, correct streaks, sleet and hail.
4. [x] In-cloud view with uneven density; remove the average-layer mist.
5. [x] Canopy drops and run-back for both cockpit glass shaders.
6. [x] Terrain-following fog and its interaction with airfield lights and smoke.
7. [x] Lightning with position, cloud light and thunder delay; flash limit option.
8. [x] Snow line on mountains from the freezing level; ground memory map of rain and snowfall.
9. [x] Rainbow, halo, glory and sun pillar.
10. [x] Rain sound by rate, speed and canopy position; hail.

## Acceptance and verification

- Review views "shower with rain shaft", "thunderstorm with anvil", "valley fog", "warm front with
  halo" and "rain under nimbostratus" win.
- Flying through a shower: rain starts and stops within 300 m of the drawn shaft edge.
- Thunder delay within 0.1 s of distance divided by 340 m/s.
- After a 20-minute shower the ground is wet only along its path and dries later.
- December blizzard view shows snow above the calculated snow line.
- Two clients see the same lightning (`net_smoke_test.sh` with a log check); full `tools/run_gates.sh`.

## Risks and decisions

- Shafts lengthen rays below the cloud. Limit them to the 30 nearest cells; farther ones use a low
  number of steps.
- Real wheel friction on wet or icy runways changes physics and belongs to spec 0087.

## Remaining work

- Blind votes of the owner on the review views.
- Fog lies on the valley floor, but smoke and airfield lights react to it only through the visibility of the air.
- AI sight leaves out the lean of a shaft in the wind (some hundred metres).
- Ice haze needs -4 °C or less at the ground. The generator has no weather below about -8 °C, because its climate
  knows only the latitude; colder winters in the east belong to spec 0085.
- `Ultra` in the London storm is at 16.05 ms, at the limit of spec 0084 (16 ms).

## Changelog

- 2026-12-24 — Showcase clips (`tools/render_weather_set.py`: 17 clips of 13 to 18 s and a reel) and what they showed.
  - **Storm towers were cylinders** with flat walls. The shared field now gives them an uneven outline, turrets of
    different height and a taper that fits their size; the anvil goes on over the tower in the cloud map, or a curtain
    hangs from it. Sight, rough air and picture use the same outline. `WeatherNetProtocol.Version` is 7.
  - The **halo** was drowned by the glow of the sun: ice cloud now throws its light into a narrower peak. The
    **glory** is 1.6 times brighter.
  - **Plain walls on some storms** (seen in the lightning clip) had two causes. The distance from the rim rose up to three
    times as fast as the shader assumed, which left no room for slope and heads: 16 % of the side of all towers, now 3 %.
    And altocumulus beside a tower cut its heads off along the map texels: 5,929 of 7,463 places around the towers of a
    test sky, now none. A test covers each. Weather messages: version 8. Frame times unchanged within the scatter.
  - 3608×2030 over London, median frame time of two runs each, `main` → branch: `severe-storms` `Ultra` 17.3 / 16.8 →
    16.3 / 17.0 ms, `evening-anvils` `Ultra` 17.8 / 17.7 → 17.7 / 15.0. Runs of the same build differ by up to 2.7 ms, so
    this shows no slowdown, but it does not prove the 16 ms target either.
  - `--weather-show-rate N` lets the sky (not the flight) pass N times faster, for time lapses.
- 2026-12-24 — Steps 3 to 6 and 8 to 10 finished.
  - **Fog** counts from the valley floor (`ValleyFloorMap`, `tools/build_valley_floors.py`, 1/60° grid); server, AI and
    picture share it. Murk ends above the inversion.
  - **Ground memory** (`CloudFieldModel.Ground.cs`, `GroundWeather.cs`): 128 × 128 km around the observer, rain and snow of
    about the last three hours, drying in 25 minutes. All ground, road, roof, tree and airfield shaders and the runway grip
    read it; the uniforms per material are gone. Snow lights the clouds and the flakes from below.
  - **Closed layers stay closed** while the weather changes (`WeatherTimeline.FadeShare`); holes in steady rain gone.
  - **Sleet and hail** with own looks and sounds; hail falls in the core of strong storms. Streaks are as long as the
    drop moves in 1/50 s.
  - **Inside cloud** lumps of 85 m and patches of 400 m change light and sight; only for an eye in cloud, because the
    same light looked like dirt from outside.
  - **Canopy** (`canopy_rain.gdshaderinc`, one copy for both glasses): water outlasts the rain, is blown off in about 5 s
    in flight and dries in minutes at a stand; sideslip and angle of attack move the streamlines. The pattern no longer
    races when the speed changes.
  - **Sun pillar** in ice veils and in ice haze.
  - **AI** no longer sees through rain and snow: 2 mm/h hides a target at about 8 km, snow of the same rate at 2 km.
  - Two older faults repaired: haze closer than 200 m was dark below a closed deck, and near **tree crowns were drawn in
    front of rain and cloud** (alpha antialiasing had moved them to the transparent pass).
  - 3608×2030 over London, GPU median, `main` → branch: clear `High` 6.88 → 6.90 ms, clear `Ultra` 14.33 → 14.40, storm
    `High` 7.78 → 7.82, storm `Ultra` 16.00 → 16.05.
- 2026-12-24 — Steps 1, 2 and 7 done, 3, 8, 9 and 10 in part.
  - `CloudFieldModel.Rain.cs`: rain rate per cloud, evaporation, melting level and extinction (ITU-R P.1814).
    Visibility in 2 mm/h rain 9.9 km, 15 mm/h 2.6 km, in 1 mm/h snow 4.5 km. The local rain uses the same lean
    of the shaft as the picture.
  - `CloudFieldModel.Lightning.cs`, `LightningWatch.cs`: flashes follow from storm cells and time, 25 % reach the
    ground, thunder comes at distance / 340 m/s. Server and two clients agree on 52 flashes in four minutes of
    `severe-storms` (`net_smoke_test.sh`). `--reduce-flashes` and a launcher option make one soft pulse.
  - Shafts, light of flashes in clouds, rainbow, halo of 22° and glory in the ray march; bolt as a mesh.
  - Snow line in the terrain shader.
  - Two older faults of the clouds repaired: patterns of noise in storms, and **all low clouds vanished** when
    the camera was up to about 30 m below the cloud shell and some kilometres away from the render origin.
  - 3608×2030 over London, GPU median: clear `High` 6.88 ms, clear `Ultra` 14.35, storm `High` 7.78, storm `Ultra`
    16.02 (15.85 to 15.92 with a still camera). The rain costs 0.15 ms. The extra 6 ms of the storm are 1.6 ms now,
    1.2 to 1.4 of them clouds; the largest single item is the city (3.8 ms).
- 2026-12-23 — Proposed.
