---
name: photoreal-review
description: Compare the whole game picture with real photographs and get a blind vote. Use before and after any change to light, exposure, sky, clouds, weather, ground, water or vegetation, and whenever a step of ADR-0040 or ADR-0041 needs its approval. Covers the 24 fixed views, repeatable captures, tone statistics, comparison sheets and the vote.
---

# Photoreal review

The question is always the same: does the new picture look more like a photograph than the old one?
The owner answers it without knowing which is which. Numbers only warn. Background:
[spec 0074](../../../docs/specs/0074-photoreal-reference-review.md),
[ADR-0040](../../../docs/adr/0040-photoreal-rendering-architecture.md).

## Steps

1. **Old pictures first.** Capture the build as it is before your change.

   ```bash
   dotnet build --disable-build-servers game/IronSkies.Game.csproj
   tools/photoreal_review.sh capture build/review/old            # both sets, Ultra, about 35 minutes
   tools/photoreal_review.sh capture build/review/old --set W    # weather only
   tools/photoreal_review.sh capture build/review/try --only dover-cliffs
   ```

2. **Make the change, build, import** (`godot --headless --path game --import` after changes to shaders,
   textures or models), then capture into `build/review/new` with the same options.
3. **Numbers:** `tools/photoreal_review.py stats build/review/new`. Compare with the old build and with
   [the baseline](../../../data/photoreal/baseline-2026-12-23.json). Look for more crushed or clipped
   pixels, contrast that no longer falls with distance, and GPU time.
4. **Look yourself:** `tools/photoreal_review.py sheet build/review/L.jpg --set L --old build/review/old
   --new build/review/new`. Photographs are needed once: `tools/photoreal_review.py fetch`.
5. **Vote, by the owner:** `tools/photoreal_review.py vote --set L --old build/review/old --new
   build/review/new --out build/review/vote`. It opens each pair and asks which side looks more like a
   photograph and whether one is clearly worse. Never vote for the owner and never tell them the order.
6. **Accept** only if the result says `accepted`: the new picture wins at least 9 of 12 views and is
   clearly worse in none. Then measure frame time with `tools/pacing_bench.sh` (budget in ADR-0040).

## Rules

- **Do not change a view to make a step look better.** Views, weather files and frame numbers in
  `data/photoreal/` stay fixed. If one must change, capture the old build again.
- **Two runs must match.** After changes to simulation, streaming or weather, run
  `tools/photoreal_review.sh repeat build/review/repeat --only <id>`; the limit is 0.1 of 255.
- **Same machine, same resolution, same quality** for old and new. GPU times in the log are for 1920×1080
  and compare builds only; they are not the budget numbers.
- **Photographs are for the eye only.** Nothing from them goes into a texture, palette or lookup table.
  They stay in the ignored `reference-photos/`. New entries in `data/photoreal/references.json` need
  author, licence and source; `tools/check_licenses.py` checks them.
- **Committed sheets** use `--public` (no share-alike photographs), stay below 400 KB and need a row in
  `docs/assets-and-licensing.md`.
- Judge light, colour, contrast and structure. Position, lens and season never match exactly.
