# Spec 0116 — Single Player Mission Settings Persistence, Forces & Starting Altitude

- **Status:** done
- **Area:** UI, settings, flight-model, mission, localization, tests
- **Date:** 2026-12-25

## Goal

1. **Persist every Single Player mission setting** in `user://settings.cfg` across restarts and in-session transitions, including weather (selected preset or generated situation, seed, changing-weather toggle, and weather map layer), month, time of day, scenario, mission date, start location, aircraft, loadout, theatre, and the new force/altitude controls.
2. **Add Number of Bandits, Number of Allies, and Starting Altitude** controls directly to the Single Player mission setup overlay, persist them, localize them across all 29 European locales, and wire them cleanly into single-player sortie initialization without altering automated CLI gates or replays.

## Scope & Rules

- **Full Single Player persistence (`[single_player]` + existing `[game]` keys):**
  - Existing `[game]` keys (`aircraft`, `loadout`, `theatre`, `start_location`, `weather_month`) remain in place for backward compatibility with existing `user://settings.cfg` files.
  - New `[single_player]` keys in `user://settings.cfg`:
    - `weather` — selected preset name or full `WeatherCode` string (`situation:<id>:seed=<seed>[:month=<m>][:constant]`); empty defaults to Typical weather of the month on first launch.
    - `weather_seed` — unsigned 64-bit string seed preserved across sessions and across temporary fixed-preset switches.
    - `weather_changing` — bool (`true` default); mirrored into `WeatherCode.Constant`.
    - `weather_map_layer` — `radar|clouds|wind|temperature` (`radar` default).
    - `time_of_day_hours` — UTC hours in `[0, 24]` (`12.0` default).
    - `scenario` — canonical `SingleMissionScenarioModel` key (`free-flight` default).
    - `mission_date` — ISO `YYYY-MM-DD` string or empty for All 1940–45 (`""` default).
    - `bandits` — integer in `[0, 12]` (`1` default for Free Flight).
    - `allies` — integer in `[0, 12]` (`2` default for Free Flight).
    - `start_altitude_m` — AGL metres in `[0, 12000]` (`0` = Runway at airfields / safe location default at non-airfield cities, landmarks, and mountains).
- **UI & scenario interaction:**
  - Every user change on the Single Player overlay persists immediately via `GameSettings.Save()` (guarded by sync flags so programmatic population and automated review shots never mutate `settings.cfg`).
  - Switching Scenario in the dropdown updates Bandits, Allies, and Starting Altitude to that scenario's defaults and saves; subsequent user edits to Bandits, Allies, or Starting Altitude override those defaults and persist verbatim across restarts.
  - Launcher initializes start location, date, scenario, weather seed/changing state, and weather choice from `GameSettings` **before** populating weather presets so climate-specific saved situations are never dropped against the default Normandy location.
  - Flying a scripted mission or quick duel resets `LaunchConfig.WeatherChosen` and never overwrites the user's persisted Single Player settings.
- **Runtime spawn semantics (`Main`):**
  - Precedence: automated test/replay flags > explicit CLI flags (`--bandits`, `--wingmen`/`--allies`, `--altitude`, `--altitude-agl`, `--air-start`, `--weather`, `--time-of-day`, `--mission-date`, `--scenario`) > `LaunchConfig` (from Single Player UI) > scenario/mission defaults.
  - Direct CLI launches (gates, takeoffs, replays, benchmarks, captures) leave `LaunchConfig` Single Player overrides `null` and stay byte-identical.
  - Explicit Allies (`LaunchConfig.Allies > 0` or CLI `--wingmen`/`--allies > 0`) spawn even when Bandits = 0 and Bombers = 0, use staggered per-slot formation offsets (preventing multi-wingman collisions), and maintain a safe ground-cleared orbit (`>= 250 m AGL`) while the player starts on a runway.
  - Explicit Bandits/Allies from Single Player also work on `--globe` start locations (unless `--globe-route milan` or `--record`).
  - Starting Altitude `> 0 m` starts airborne at `ground + start_altitude_m` (or Approach at `start_altitude_m` with clamped glideslope), with ISA-density-aware airborne spawn speed so all 36 aircraft trim safely up to 12,000 m.
  - Starting Altitude `== 0 m` starts on the runway at airfields (even for combat/approach scenarios, placing bandits/bombers/allies safely airborne at standoff altitude) and safely falls back to the entry's airborne AGL at non-airfield locations (cities, landmarks, mountains).

## Checklist

- [x] Pure engine-free `SinglePlayerMissionSettingsModel` & altitude-aware speed/glideslope helpers.
- [x] `GameSettings` & `LaunchConfig` persistence and clean reset semantics.
- [x] Launcher Single Player UI controls (Bandits, Allies, Starting Altitude) & full settings persistence + `--single-settings-selftest` / `--single-settings-verify` / `--single-fly-selftest`.
- [x] `Main` runtime spawn wiring (bandits, allies, starting altitude, runway/airborne safety, `--globe` parity).
- [x] 29-language localization parity (`tools/check_locales.py`, 29 locales × 888 keys, 0 missing glyphs).
- [x] Unit tests (`SinglePlayerMissionSettingsTests`) & Godot headless/GPU QA verification (cross-process persistence, Europe/Normandy/El Alamein `--globe` spawns, 1600×900 & 1280×720 English/German/Russian UI captures).
- [x] Full `tools/run_gates.sh`, PR, merge, and owner checkout rebuild.

## Changelog

- 2026-12-25 — initial spec created on `feature/0116-single-player-mission-settings`.
- 2026-12-25 — implemented full Single Player settings persistence (`[single_player]` + `[game]`), Bandits (`0–12`), Allies (`0–12`), and Starting Altitude (`0–12,000 m AGL`) controls, 29-locale translations, `SinglePlayerMissionSettingsTests`, cross-process Godot persistence/spawn QA, localized GPU UI captures, and full gate verification (`unittest` `4,234/4,234`, `takeoffs`, `mission`, `formation`, `strike`, `gunner`, `destruction`, `net`, `alloc` `120.4 B/f`, `replay`, `--hunt-test`, `--bomber-test`).
