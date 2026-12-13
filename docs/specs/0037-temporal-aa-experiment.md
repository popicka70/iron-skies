# 0037 — Temporal anti-aliasing experiment

**Status:** done
**Updated:** 2026-12-13
**Area:** rendering, tools

> **Related:** [`0033-forest-gc-and-megacity-gpu.md`](0033-forest-gc-and-megacity-gpu.md), [`../architecture/rendering.md`](../architecture/rendering.md), [`../wiki/rendering-and-performance.md`](../wiki/rendering-and-performance.md), [ADR-0006](../adr/0006-floating-origin.md).

## Goal

Decide with measurements whether a temporal technique (Godot TAA or FSR 2.2) should replace the `High` preset's MSAA 2× (and FXAA at 4K), then ship the owner's choice. The architecture document has planned "TAA and FSR 2.2" since M0, but the shipped presets never enabled either.

## Current state

Before this spec `High` used MSAA 2× below `4.5M` px and FXAA without SSAO above it, and no code path set `UseTaa` or `Scaling3DMode` on the main viewport.

**Shipped (owner decision 2026-12-13):** `High` now defaults to MSAA 4× below `4.5M` px (4K `High` stays on FXAA), and a persisted **Anti-aliasing** setting (`settings.cfg` `graphics/anti_aliasing`) in the launcher and in-game settings offers `Automatic`, `Off`, `FXAA`, `SMAA`, `MSAA 2×`, `MSAA 4×`, `TAA (experimental)` and `FSR 2 (experimental)`. `Automatic` follows the preset; any explicit choice applies at every resolution (`GraphicsQualityModel.ResolveAntiAliasing`).

## Method

- **Scene:** `capital-london`, `p47d-25`, `500 m`, `High`, clear weather, Chase Forward and Cockpit Sideways `90°` (`--look-yaw -1.5708 --look-pitch -0.18`). RX 9060 XT, RADV, one machine.
- **Diagnostics (off by default):** `--aa-mode none|fxaa|smaa|msaa2|msaa4|taa|fsr2|ssaa`, `--aa-scale`, `--aa-keep-ssao`, and `--frame-dump <dir>` (`--frame-dump-start`, `--frame-dump-count`) in `Main.cs`.
- **Performance:** `tools/aa_experiment.sh perf`, 25 s, VSync off, `--globe-profile --globe-profile-stages`.
- **Quality:** `tools/aa_experiment.sh dump` runs Godot with `--fixed-fps 60`, so every variant renders the same camera path; frames after a 600-frame warm-up are saved losslessly. `tools/aa_experiment_metrics.py` scores each variant against a supersampled reference (`ssaa`: 2× render scale + MSAA 4×).
- **Noise floor:** two identical MSAA 2× captures differ by `0.000` mean luma (`85.5 dB` PSNR); repeated performance runs agree within `0.01 ms` p50.
- **Metrics (8-bit luma):** `PSNR` against the reference; `shimmer` = mean frame-to-frame change of the error image (scene motion cancels, edge crawl remains); `sharp` = Laplacian energy relative to the reference (`> 1` residual aliasing, `< 1` blur).
- **"4K" caveat:** the windowed `3840×2160` request rendered at `3608×2030` (`88 %` of 4K pixels) on the 4K desktop.

## Results

### 1600×900 (`High`, SSAO on)

| Variant | Chase GPU p50 / p99 / max ms | Cockpit GPU p50 / p99 / max ms | Chase PSNR / shimmer / sharp | Cockpit PSNR / shimmer / sharp |
| --- | --- | --- | --- | --- |
| none | `3.74 / 4.45 / 4.69` | `4.58 / 4.80 / 4.83` | `23.32 / 6.68 / 1.61` | `25.52 / 3.98 / 1.59` |
| FXAA | `3.80 / 4.51 / 4.67` | `4.61 / 4.83 / 4.88` | `26.34 / 5.03 / 0.91` | `28.23 / 3.09 / 0.95` |
| SMAA | `3.87 / 4.60 / 4.82` | `4.70 / 4.92 / 4.94` | `25.07 / 5.68 / 1.19` | `27.14 / 3.42 / 1.19` |
| MSAA 2× (former `High` default) | `4.30 / 5.05 / 5.42` | `5.03 / 5.28 / 5.30` | `25.26 / 5.72 / 1.44` | `28.29 / 3.26 / 1.37` |
| **MSAA 4× (`High` default now)** | `4.92 / 5.75 / 6.17` | `5.70 / 5.97 / 6.01` | `26.53 / 4.90 / 1.31` | `30.05 / 2.67 / 1.24` |
| TAA | `4.28 / 5.43 / 6.95` | `5.01 / 5.73 / 6.98` | `26.26 / 5.10 / 0.45` | `29.80 / 2.64 / 0.63` |
| **FSR2 native (1.0)** | `4.35 / 5.69 / 7.37` | `5.14 / 5.90 / 7.34` | `27.97 / 4.87 / 0.94` | `30.58 / 3.01 / 1.15` |
| FSR2 0.77 | `3.89 / 4.99 / 6.75` | `4.69 / 5.40 / 6.53` | `27.39 / 5.14 / 0.80` | `30.02 / 3.05 / 1.00` |
| FSR2 0.67 | `3.73 / 4.98 / 6.37` | `4.53 / 5.01 / 6.31` | `26.93 / 5.44 / 0.78` | `29.47 / 3.24 / 0.96` |

### 3608×2030 (`High` UHD path: SSAO off unless noted)

| Variant | Chase GPU p50 / p99 / max ms | Cockpit GPU p50 / p99 / max ms | Chase PSNR / shimmer / sharp | Cockpit PSNR / shimmer / sharp |
| --- | --- | --- | --- | --- |
| **FXAA (4K `High` default)** | `6.06 / 6.63 / 6.87` | `6.33 / 6.62 / 6.70` | `29.08 / 3.52 / 0.94` | `31.01 / 2.22 / 0.98` |
| FXAA + SSAO | `7.79 / 8.56 / 8.74` | `8.30 / 8.64 / 8.74` | — | — |
| SMAA | `6.60 / 7.18 / 7.37` | `6.78 / 7.09 / 7.15` | `28.11 / 3.79 / 1.13` | `30.02 / 2.36 / 1.16` |
| MSAA 2× | `7.57 / 8.30 / 9.32` | `7.71 / 8.04 / 8.13` | `27.98 / 3.72 / 1.35` | `30.87 / 2.22 / 1.33` |
| TAA | `7.43 / 9.06 / 11.35` | `7.63 / 8.65 / 10.90` | `28.17 / 4.44 / 0.47` | `31.83 / 2.28 / 0.60` |
| FSR2 native (1.0) | `8.80 / 10.55 / 14.25` | `9.08 / 10.39 / 13.75` | `30.31 / 3.92 / 0.97` | `33.05 / 2.50 / 1.20` |
| FSR2 0.77 | `7.15 / 8.85 / 12.04` | `7.49 / 8.72 / 11.15` | `29.49 / 4.26 / 0.83` | `32.33 / 2.64 / 1.03` |
| FSR2 0.67 | `6.56 / 8.14 / 10.98` | `6.89 / 8.02 / 10.50` | `28.65 / 4.75 / 0.80` | `31.44 / 2.93 / 0.97` |
| FSR2 0.67 + SSAO | `7.65 / 9.48 / 12.59` | `8.23 / 9.46 / 11.86` | — | — |

### Findings

1. **Godot TAA is rejected.** It removes about half of the image detail in motion (`sharp 0.45–0.63`); the city smears visibly ([crop](../media/aa-experiment/london-chase-crop-1600x900.png)).
2. **FSR2 native is the best image at 1600×900 for the same median cost as MSAA 2×** (`4.35` vs `4.30 ms`): `+2.3–2.7 dB` PSNR and `8–15 %` less shimmer, with near-reference sharpness. Its frame-time tail is worse (GPU max `7.4` vs `5.4 ms`).
3. **FSR2 is not worth it at 4K.** Native costs `+2.7 ms` (`+45 %`) over FXAA and scores better on PSNR but worse on shimmer. Upscaling from `0.67` is still slower than native FXAA (`6.56` vs `6.06 ms`), so it cannot pay for SSAO.
4. **FSR2 breaks on a render-origin rebase.** At the 16 km cell boundary its error jumps from `4.7` to `8.3` and takes about six frames (`100 ms`) to recover: the whole frame briefly reverts to raw aliased input ([frames](../media/aa-experiment/fsr2-origin-rebase.png)). MSAA is unaffected (`sd 0.03`).
5. **MSAA 4× is the low-risk alternative** at 1600×900: `+0.62 ms`, lowest absolute error, shimmer equal to FSR2, no temporal artefacts.

## Plan

1. [x] Diagnostic `--aa-mode`/`--frame-dump` flags, runner and metrics script.
2. [x] Performance and quality matrix at 1600×900 and 3608×2030; origin-rebase test.
3. [x] Owner decision (2026-12-13): `High` defaults to MSAA 4× below the UHD threshold.
4. [x] Anti-aliasing setting in the launcher and in-game settings (five locales), with TAA and FSR2 offered as experimental.
5. [x] Verified: the default `High` frame is bit-identical to `--aa-mode msaa4` (`MAE 0.000`), `2,735` unit tests, full gate.

## Acceptance and verification

```bash
dotnet build game/IronSkies.Game.csproj
tools/aa_experiment.sh dump <dir> && python3 tools/aa_experiment_metrics.py <dir>
tools/aa_experiment.sh perf <dir>
tools/aa_experiment.sh dump <dir> --scene london-rebase --warmup 30 --frames 240 --only ssaa --only msaa2 --only fsr2-100
```

## Risks and decisions

- **Scope of the evidence:** one megacity scene in clear weather on one AMD GPU. Alpha-tested forests, volumetric clouds, tracers and propeller discs — where temporal techniques differ most — are not measured.
- **The metrics are proxies.** They rank variants consistently with the crops, but the final call needs an eye check in motion (`--aa-mode fsr2`).
- **MSAA 4× costs `+0.62–0.67 ms` GPU on `High`.** Cockpit Sideways at 1600×900 then has frame p50/p99 `5.81 / 6.40 ms`, at the edge of a 160 Hz (`6.25 ms`) VSync budget on the RX 9060 XT; frame pacing on high-refresh displays is handled in spec 0038.
- **TAA and FSR2 ship as experimental choices** with their measured defects (blur; history loss on origin rebases); they are never selected by `Automatic`.
- **`--aa-mode` remains a diagnostic** layered on top of the setting for experiments (`ssaa`, `--aa-scale`).

## Remaining work

- None in this spec. Deferred to [`../ROADMAP.md`](../ROADMAP.md) (Post-1.0 candidates): root-cause the FSR2 rebase history break (likely previous-frame transforms or origin-dependent shader uniforms across `Main.UpdateRenderOrigin`) and repeat the matrix on forests, volumetric clouds and a true 3840×2160 fullscreen surface before FSR2 loses its experimental label.

## Changelog

- 2026-12-13 — `feature/0037-temporal-aa` — Added AA diagnostics, runner and metrics; measured 1600×900 and 3608×2030 matrices and the origin-rebase behaviour.
- 2026-12-13 — `feature/0037-temporal-aa` — `High` defaults to MSAA 4×; persisted Anti-aliasing setting in launcher and in-game settings (en/cs/de/fr/pl).
