# ADR-0029: Multilingual European localization and structured ATC/radio comms

- **Status:** Accepted
- **Date:** 2026-12-20
- **Area:** UI, flight-model, audio, localization, tools

## Context

Iron Skies covers WW2 European and Mediterranean theatres spanning dozens of languages
using Latin, Latin-Extended (Czech, Slovak, Hungarian, Polish, Baltic, Nordic, Romanian,
Albanian, South Slavic), Cyrillic (Russian, Ukrainian, Belarusian, Bulgarian, Serbian), and
Greek scripts. Previously:

- Only `game/assets/locale/en.json` was complete (427 keys), alongside partial bundles,
  and many dialogs (InGameMenu graphics labels, LoadingScreen tips/progress, Gallery,
  MapEditor, KneeboardMapPanel, FlightInput/HOTAS labels, Launcher country/date/mission
  strings, multiplayer connect status) remained hardcoded in English.
- The heading/display font `game/assets/fonts/BlackOpsOne-Regular.ttf` contains only 693
  Latin glyphs and lacks all Cyrillic and Greek characters, causing missing-glyph boxes
  (`□`) for `ru`, `uk`, `be`, `bg`, `sr`, and `el`.
- Radio/ATC dialogue had no structured, engine-free event catalog, no independent audio/text
  language preference (e.g. English UI with German or Russian radio), and no deterministic
  voice-pack fallback convention.

## Decision

1. **29-locale JSON architecture with `NotoSans-Regular.ttf` OFL fallback:**
   - Ship 29 complete European WW2 locale bundles under `game/assets/locale/*.json` (`en`,
     `be`, `bg`, `cs`, `da`, `de`, `el`, `es`, `et`, `fi`, `fr`, `hr`, `hu`, `is`, `it`,
     `lt`, `lv`, `nb`, `nl`, `pl`, `pt`, `ro`, `ru`, `sk`, `sl`, `sq`, `sr`, `sv`, `uk`),
     each carrying the exact same canonical key set (`707` keys, `1,192,238 B` / `1.14 MiB`
     uncompressed) with `"fallback_code": "en"`.
   - Bundle `game/assets/fonts/NotoSans-Regular.ttf` (`621,572 B` / `607 KiB`, v2.015,
     2,965 glyphs, SIL OFL 1.1 with sidecar `.LICENSE` and `docs/assets-and-licensing.md`
     attribution) as the global `[gui] theme/custom_font` in `game/project.godot` and as
     the bold fallback font in `LoadingScreen.BuildHeadingFont()` behind `BlackOpsOne`.
   - Keep `allow_system_fallback=true` in `NotoSans-Regular.ttf.import` for the 6 UI
     symbols outside Noto Sans (`←↑→↓─✓`), enforced by `tools/check_locales.py`.
   - Preserve canonical English IDs/keys in `ViewDefinition.Name`,
     `StartLocationEntry.Country`, `--single-country`, `--gallery-view`, and `settings.cfg`
     so scripts, saves, and CLI flags remain language-independent.

2. **BCP-47 and legacy locale alias resolution:**
   - Extend engine-free `LocalizationCatalog` (`src/IronSkies.FlightModel/Control/LocalizationModel.cs`)
     with `LocaleAliases` (`no`/`nn`→`nb`, `cz`→`cs`, `gr`→`el`, `ua`→`uk`, `se`→`sv`,
     `dk`→`da`, `sh`/`bs`→`hr`, `me`→`sr`, `mo`→`ro`).
   - Resolution order is strictly deterministic: `exact -> alias(exact) -> primary ->
     alias(primary) -> en`. Zero-allocation cached lookup (`Translate`,
     `TranslateForLocale`) remains mandatory for per-frame/HUD paths.

3. **Independent persisted radio/ATC language preference:**
   - Persist `[general] radio_language` in `GameSettings.cs` independently of `[general]
     language`, defaulting to `"auto"` (follow UI language), with CLI override
     `--radio-lang <code|auto>`.
   - Both Launcher Settings and InGameMenu expose live `Language` and `Radio / ATC language`
     selectors with instant refresh across active dialogs, country names, date presets,
     control labels, and kneeboard cached strings.

4. **Engine-free `RadioCommsModel` and voice-clip fallback chain:**
   - Define `RadioChannel` (5), `RadioSpeakerRole` (7), `RadioMessageId` (31 events across
     tower/ground, approach, pilot, GCI, and flight), `RadioCommsLanguageResolver`,
     `RadioCommsCatalog`, `RadioCommsEntry`, and the zero-allocation ring buffer
     `RadioCommsFeed` in `src/IronSkies.FlightModel/Control/RadioCommsModel.cs`.
   - Wrap it in Godot via `game/scripts/RadioCommsService.cs`, probing optional future
     voice packs under `res://assets/audio/radio/{locale}/...` using deterministic
     `effective -> fallback -> en -> null` resolution (text subtitles remain guaranteed
     even without voice packs).

5. **Automated parity and glyph validation:**
   - Gate all locale JSON files with `tools/check_locales.py` (invoked by
     `tests/python/test_locales.py`): strict duplicate-key rejection, metadata check,
     100% key and `{placeholder}` parity with `en.json`, non-English translation sentinel
     check (`>= 11/14`), and `NotoSans-Regular.ttf` cmap glyph coverage.

## Alternatives Considered

- **Godot `.po`/`.csv` `TranslationServer` only:** Couples localization lookup to Godot,
  violating the engine-free `src/IronSkies.FlightModel` boundary (ADR-0001) and preventing
  headless C# unit tests and server-side/shared radio catalog validation without Godot.
- **Bundling separate per-script fonts (Latin, Cyrillic, Greek) or replacing `BlackOpsOne`
  everywhere:** Keeping `BlackOpsOne-Regular.ttf` for Latin headings preserves Iron Skies'
  WW2 stencil aesthetic while a single SIL OFL `NotoSans-Regular.ttf` (`607 KiB`) covers
  Latin-Ext, Cyrillic, and Greek uniformly with zero extra font-switching logic.
- **Single global language setting coupling UI and radio:** Rejected because flight-sim
  players frequently run English/native UI alongside German, Russian, or French ATC/radio
  for historical immersion.
- **Translating internal country/view/CLI identifiers:** Would break scripts, saved presets,
  `--single-country`, and `--gallery-view`; display-only `country.*` keys avoid breakage.

## Consequences

- Complete native-language UI coverage and ATC/radio message templates across **29**
  European WW2 languages with crisp Latin-Ext, Cyrillic, and Greek rendering (`0` missing
  glyphs in `NotoSans-Regular.ttf`).
- Modest package footprint: `+1.14 MiB` uncompressed locale JSON (`game/assets/locale/`)
  and `+607 KiB` OFL fallback font (`game/assets/fonts/NotoSans-Regular.ttf`).
- Future voice packs can drop into `res://assets/audio/radio/{locale}/` without changing
  `RadioCommsModel`, `GameSettings`, or Settings UI.
- Ongoing maintenance requirement: every new UI or radio key added to `en.json` must be
  propagated to all 29 locale files and pass `python3 tools/check_locales.py` and
  `RadioCommsModelTests`.
