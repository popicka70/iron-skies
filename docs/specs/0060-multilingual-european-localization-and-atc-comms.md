# 0060 — Multilingual European localization and structured ATC/radio comms

**Status:** done
**Updated:** 2026-12-20
**Area:** UI, flight-model, audio, localization, tools

## Goal

Provide complete, persisted multilingual support across Iron Skies for 29 European WW2
languages (including English, German, French, Polish, Czech, Slovak, Hungarian, Italian,
Russian, Finnish, and all remaining European theatre languages), covering every game
dialog plus an engine-free ATC/tactical radio communications framework with an independent
persisted radio language preference and verified Latin-Ext, Cyrillic, and Greek rendering.

## Current state

Before this workstream, `game/assets/locale/en.json` contained 427 keys, several dialogs
and tooltips remained hardcoded in English, `BlackOpsOne-Regular.ttf` (693 Latin glyphs)
lacked Cyrillic and Greek glyphs, and there was no structured radio/ATC model or
independent radio language setting.

After completion:
- **29 complete locale bundles** under `game/assets/locale/*.json` (`en`, `be`, `bg`, `cs`,
  `da`, `de`, `el`, `es`, `et`, `fi`, `fr`, `hr`, `hu`, `is`, `it`, `lt`, `lv`, `nb`,
  `nl`, `pl`, `pt`, `ro`, `ru`, `sk`, `sl`, `sq`, `sr`, `sv`, `uk`): **707** keys each in
  exact `en.json` key order, **1,192,238 B** (`1.14 MiB`) total uncompressed.
- **Pan-European font fallback:** `game/assets/fonts/NotoSans-Regular.ttf` (**621,572 B** /
  `607 KiB`, v2.015, 2,965 glyphs, SIL OFL 1.1) registered in
  `docs/assets-and-licensing.md`, wired globally in `game/project.godot` (`[gui]
  theme/custom_font`) and as `LoadingScreen.BuildHeadingFont()` bold fallback behind
  `BlackOpsOne-Regular.ttf` (keeping `allow_system_fallback=true` for `←↑→↓─✓`).
- **Engine-free localization & radio core:** `LocalizationCatalog` locale aliases +
  `RadioCommsModel` (`5` channels, `7` speaker roles, **31** `RadioMessageId` events,
  `RadioCommsLanguageResolver`, `RadioCommsCatalog`, `RadioCommsFeed` zero-alloc ring
  buffer, and `effective -> fallback -> en -> null` voice-clip fallback chain).
- **Persistence & dialog coverage:** `GameSettings.RadioLanguage` (`[general]
  radio_language`, default `"auto"`, CLI `--radio-lang`), `RadioCommsService`, live
  selectors in Launcher Settings and `InGameMenu` (with `InGameMenu.Localization.cs`
  extracting `InGameMenu.cs` from `1,206` to `1,016` lines), and localized `LoadingScreen`,
  `FlightInput`, `HotasInput`, `Launcher.ControlsOverlay`, `Launcher.SinglePlayerCatalog`
  (46 `country.*` keys across start locations and airfields), `Launcher.Missions`,
  `Gallery` + `Gallery.Localization.cs`, `MapEditorController` +
  `MapEditorController.Localization.cs`, `KneeboardMapPanel` (cached zero-alloc strings),
  and `MultiplayerMain` status labels.

## Requirements and constraints

- **Engine-free core & zero-alloc hot paths:** `LocalizationModel.cs` and
  `RadioCommsModel.cs` build/test without Godot; `TranslateForLocale` and
  `KneeboardMapPanel._Draw` allocate `0 B`.
- **Canonical compatibility:** keep internal English IDs (`ViewDefinition.Name`,
  `StartLocationEntry.Country`, `--single-country`, `--gallery-view`, `settings.cfg` keys).
- **File-size cap & baseline ratchet:** `<= 1,200` lines per C#/Python file
  (`InGameMenu.cs` pruned from `tools/file_size_baseline.json`).
- **Licensing (ADR-0015):** `NotoSans-Regular.ttf` is SIL OFL 1.1 with sidecar `.LICENSE`
  and `docs/assets-and-licensing.md` registration; locale JSON and C#/Python code are MIT.
- **Package footprint:** `+1.14 MiB` locale JSON + `+607 KiB` font (`~1.73 MiB`
  uncompressed total). `game/export_presets.cfg` already includes `assets/locale/*.json`.
- **User settings isolation:** never touch `~/.local/share/godot/app_userdata/Iron Skies/settings.cfg`.

## Plan

1. [x] Bundle `NotoSans-Regular.ttf` (SIL OFL 1.1), import resource, wire global GUI &
       heading fallback font, and register license (`80d9923d`).
2. [x] Extend `LocalizationModel.cs` with BCP-47/legacy aliases and add engine-free
       `RadioCommsModel.cs` (`c92d7e1f`).
3. [x] Add `GameSettings.RadioLanguage`, `RadioCommsService`, live UI selectors, and
       localize all remaining dialogs/tooltips/country labels (`890ddb26`).
4. [x] Expand `en.json` to 707 keys and translate/update all 29 European WW2 locale
       bundles (`18cfca87`).
5. [x] Add `tools/check_locales.py`, `tests/python/test_locales.py`, and expand
       `LocalizationModelTests.cs` + `RadioCommsModelTests.cs` (`3216b1f5`).
6. [x] Verify isolated runtime persistence (`--lang-selftest`) and GPU-locked screenshots
       across Latin-Ext, Cyrillic, Greek, Hungarian, Slovak, Italian, and Finnish.
7. [x] Document ADR-0029, Spec 0060, roadmap, and L2 wiki delta; merge `--no-ff` to
       `main` and run full `tools/run_gates.sh`.

## Acceptance and verification

- `python3 tools/check_locales.py` — `LOCALES OK: 29 locale(s), 707 keys each, 0 missing glyphs in NotoSans-Regular.ttf`.
- `python3 -m unittest tests/python/test_locales.py -v` — `2/2 OK` (`0.063s`).
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "Localization|RadioComms" --nologo` — `17/17` passed (`375 ms`), including `0 B` alloc check on `TranslateForLocale` and all 31 `RadioMessageId` templates across all 29 locales.
- `dotnet build game/IronSkies.Game.csproj --nologo` — `0` warnings, `0` errors.
- Isolated runtime `--lang-selftest` (`XDG_DATA_HOME="$PWD/build/gates/xdg-locale"`): **5/5 PASS**:
  - `lang=ru radio=auto effective_radio=ru title=НАСТРОЙКИ atc=Spitfire 1, взлёт разрешён, полоса 09, ветер 270/8.`
  - `lang=sk radio=de effective_radio=de title=NASTAVENIA atc=Spitfire 1, Start frei, Bahn 09, Wind 270/8.`
  - `lang=hu radio=auto effective_radio=hu title=BEÁLLÍTÁSOK atc=Spitfire 1, felszállás engedélyezve, 09 pálya, szél 270/8.`
  - `lang=fi radio=auto effective_radio=fi title=ASETUKSET atc=Spitfire 1, lupa lentoonlähtöön, kiitotie 09, tuuli 270/8.`
  - `lang=el radio=auto effective_radio=el title=ΡΥΘΜΙΣΕΙΣ atc=Spitfire 1, ελεύθερο απογείωσης, διάδρομος 09, άνεμος 270/8.`
  - Verified `settings.cfg` persisted `language="el"` and `radio_language="auto"`.
- GPU-locked screenshots (`1200×675`, `build/gates/locale-review/`): inspected 8 captures
  (`settings-{ru,sk,hu,el,fi}.jpg`, `single-{it,ru}.jpg`, `loading-ru.png`) — crisp
  Cyrillic, Greek, Hungarian double-acute, Slovak, and Finnish diacritics with zero missing
  glyph boxes.
- `python3 tools/check_docs.py`, `python3 tools/check_licenses.py`, and
  `python3 tools/check_file_sizes.py`.
- Full `./tools/run_gates.sh` on merged `main`.

## Risks and decisions

- See [ADR-0029](../adr/0029-multilingual-localization-and-radio-comms.md) for rationale
  and rejected alternatives (Godot-only `TranslationServer`, single coupled language knob,
  translating canonical IDs, per-script fonts).
- **Visual observations (non-blocking):** `Language` and `Radio / ATC language` rows sit
  below the initial fold of the Settings `ScrollContainer`, and the Single Player country
  list retains canonical English alphabetical sort order (matching stable keys rather than
  re-sorting per locale).

## Remaining work

None for text localization and ATC/radio infrastructure. Optional future work:
- Recorded/synthesized voice packs under `res://assets/audio/radio/{locale}/` (supported
  automatically by `RadioCommsService`'s fallback chain).
- Live AI/ATC radio callout hooks wired into `RadioCommsService`.
- Locale-aware collation for the Single Player country list if desired by the owner.

## Changelog

- 2026-12-20 — `80d9923d` — Bundled `NotoSans-Regular.ttf` (`607 KiB`, SIL OFL 1.1) and wired global GUI and `LoadingScreen` bold heading fallback.
- 2026-12-20 — `c92d7e1f` — Added BCP-47/legacy locale aliases in `LocalizationModel.cs` and engine-free `RadioCommsModel.cs` (31 events, voice-clip fallback chain, zero-alloc ring buffer).
- 2026-12-20 — `890ddb26` — Wired `GameSettings.RadioLanguage` (`"auto"` default), `RadioCommsService`, live Settings/InGameMenu selectors, and localized all remaining dialogs/tooltips; extracted `InGameMenu.Localization.cs`, `Gallery.Localization.cs`, and `MapEditorController.Localization.cs`.
- 2026-12-20 — `18cfca87` — Expanded `en.json` to 707 keys (incl. 46 `country.*` keys) and completed all 29 European WW2 locale bundles.
- 2026-12-20 — `3216b1f5` — Added `tools/check_locales.py`, `tests/python/test_locales.py`, and expanded `LocalizationModelTests.cs` + `RadioCommsModelTests.cs`.
- 2026-12-20 — docs — Added ADR-0029, Spec 0060, updated roadmap and L2 wiki (`owner-preferences.md`, `pitfalls-and-gotchas.md`).
