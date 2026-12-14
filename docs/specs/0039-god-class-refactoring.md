# 0039 — Tier 1 God-Class Refactoring & 1,200-Line File-Size Gate

**Status:** done
**Updated:** 2026-12-14
**Area:** codebase, tools, rendering

> **Related:** [ADR-0001](../adr/0001-engine-and-language.md), [ADR-0007](../adr/0007-csharp-runtime.md), [`../wiki/owner-preferences.md`](../wiki/owner-preferences.md), [`../wiki/rendering-and-performance.md`](../wiki/rendering-and-performance.md).

## Goal

Eliminate the 7 Tier 1 C# mega-monoliths (`> 3,000` lines each) by decomposing them into cohesive, maintainable files strictly `<= 1,200` lines, and enforce a hard `1,200`-line file-size gate (`sizes` in `tools/run_gates.sh`) with a ratchet baseline so no C# or Python tool/test file can ever grow back into a god class, while preserving zero added per-frame allocations and zero Gen2 heap bloat.

## Current state (measured 2026-12-14 on `main` @ `d59dd392`)

Tier 1 C# mega-monoliths (`> 3,000` lines):

| File | Initial lines | After split (files) | Max file lines |
| --- | ---: | --- | ---: |
| `game/scripts/Main.cs` | 12,588 | 20 (`Main*.cs`, `MainSupportTypes.cs`) | 919 |
| `game/scripts/World/StructureStreamer.cs` | 7,743 | 11 (`StructureStreamer*.cs`) | 912 |
| `game/scripts/Launcher.cs` | 5,978 | 11 (`Launcher*.cs`) | 888 |
| `game/scripts/AircraftVisual.cs` | 4,617 | 8 (`AircraftVisual*.cs`) | 900 |
| `game/scripts/World/LandmarkKit.cs` | 3,502 | 5 (`LandmarkKit*.cs`) | 891 |
| `game/scripts/MultiplayerMain.cs` | 3,282 | 6 (`MultiplayerMain*.cs`) | 861 |
| `game/scripts/World/TerrainWorld.cs` | 3,228 | 5 (`TerrainWorld*.cs`) | 882 |

Baseline inventory: reduced from `46` baselined files (`40` C# + `6` Python) to `39` remaining Tier 2 C#/Python files (`1,201–2,903` lines), all locked against growth in `tools/file_size_baseline.json`. All 7 Tier 1 files were removed from the baseline.

## Requirements and constraints

- **Hard line cap (`<= 1,200` lines):** Enforced by `tools/check_file_sizes.py` and wired into `tools/run_gates.sh` (`sizes` check). Remaining files over `1,200` lines (`1,201–2,999` lines) are locked in `tools/file_size_baseline.json` so they can shrink (`--prune-baseline`) but never grow by even 1 line.
- **Hybrid zero-alloc decomposition:** Use `partial class` splits + giant-method decomposition for Godot scene roots and streamers (`Main`, `StructureStreamer`, `Launcher`, `AircraftVisual`, `MultiplayerMain`, `TerrainWorld`, `LandmarkKit`), plus promotion of existing self-contained nested types. Zero added per-frame heap allocations, zero added Gen2 managed references, zero LINQ/closures/delegates on hot paths, and exact preservation of Godot scene script bindings (`Main.tscn`, `Launcher.tscn`, `Multiplayer.tscn`), startup initialization order, `CompactHeapForFlight()` placement, and flight-model determinism.
- **Compiler server hygiene:** Build and test with `--disable-build-servers` (`UseSharedCompilation=false MSBUILDDISABLENODEREUSE=1` on `run_gates.sh`).

## Plan

1. [x] Add `tools/check_file_sizes.py`, `tools/file_size_baseline.json`, `sizes` gate in `tools/run_gates.sh`, and unit tests.
2. [x] Refactor `game/scripts/World/LandmarkKit.cs` (`<= 1,200` lines per file).
3. [x] Refactor `game/scripts/World/TerrainWorld.cs` (`<= 1,200` lines per file).
4. [x] Refactor `game/scripts/MultiplayerMain.cs` (`<= 1,200` lines per file).
5. [x] Refactor `game/scripts/AircraftVisual.cs` (`<= 1,200` lines per file).
6. [x] Refactor `game/scripts/Launcher.cs` (`<= 1,200` lines per file).
7. [x] Refactor `game/scripts/World/StructureStreamer.cs` (`<= 1,200` lines per file).
8. [x] Refactor `game/scripts/Main.cs` (`<= 1,200` lines per file).
9. [x] Update wiki `covers:` globs, `owner-preferences.md`, `AGENTS.md`, and close spec `0039`.

## Acceptance and verification

```bash
python3 tools/check_file_sizes.py
python3 tools/run_python_tests.py
python3 tools/check_docs.py
dotnet test tests/IronSkies.FlightModel.Tests -c Release --nologo --disable-build-servers
UseSharedCompilation=false MSBUILDDISABLENODEREUSE=1 ./tools/run_gates.sh
```

All 13 checks in `tools/run_gates.sh` must pass on the merged `main` tree, with all 7 Tier 1 files removed from `tools/file_size_baseline.json` and every newly created/refactored file `<= 1,200` lines.

## Risks and decisions

- **Why `partial class` + helper/struct extraction instead of wrapping everything in new heap-allocated sub-controller objects:** Godot scene roots and streamers (`Main`, `StructureStreamer`, `TerrainWorld`) have hot per-frame / per-tick paths where adding extra heap objects and cross-object references increases Gen1/Gen2 GC scanning pause times (see spec 0033 / 0038 lessons). `partial class` splits compile to the exact same CLR layout with zero runtime allocation or indirection while keeping every source file concise (`<= 1,200` lines).
- **Tier 2 backlog (deferred):** Remaining `1,201–2,999`-line files stay locked in `tools/file_size_baseline.json` and cannot grow; future specs can decompose them incrementally.

## Remaining work

- None for Tier 1 (`> 3,000`-line files) and the `1,200`-line gate. Remaining `1,201–2,903`-line files stay locked in `tools/file_size_baseline.json` for future incremental decomposition.

## Changelog

- 2026-12-14 — `02f1f578`..`34466616` — added `tools/check_file_sizes.py` (`1,200`-line cap + ratchet baseline) wired as `sizes` in `tools/run_gates.sh`, refactored all 7 Tier 1 C# god classes (`<= 919` lines/file), updated wiki/docs, and verified full 13-check gate.
