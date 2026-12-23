# 0074 — Reference photographs and blind review

**Status:** done
**Updated:** 2026-12-23
**Area:** tools, rendering, docs

> **Related:** [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P0,
> [ADR-0041](../adr/0041-living-weather-and-cloud-light.md),
> [ADR-0009](../adr/0009-aircraft-visual-review-loop.md), [spec 0037](0037-temporal-aa-experiment.md).

## Goal

Decide every visual step by comparison with real photographs. One command captures fixed views, puts
them next to references, measures tone, colour and GPU time, and lets the owner vote without knowing
which picture is old or new.

## Current state

- No repeatable whole-scene review exists. The baselines in `docs/media/photoreal-baseline/` came from
  a temporary script.
- `--screenshot-delay` waits in real time, so clouds and position differ slightly between runs.
  `--fixed-fps 60` with `--frame-dump` was exactly repeatable in spec 0037.
- `tools/fetch_reference_photos.py` downloads openly licensed photographs into the ignored
  `reference-photos/`.

## Requirements and constraints

- Two runs of the same build must give the same picture (mean luma difference at most 0.1 of 255).
- Isolated `XDG_DATA_HOME`, GPU work under `flock /tmp/iron-skies-gpu.lock`, generic User-Agent.
- Photographs: CC0, CC BY, public domain or similar. Others stay in `reference-photos/` and are only
  listed by link. Nothing from a reference photograph goes into a game asset.
- A full run at 1920×1080 on `Ultra` should finish in about 40 minutes; one view can be run alone.

## View sets

**Set L, land (12):** Caen cockpit, London chase at 500 m, London cockpit sideways, London at 4,000 m,
London suburb at 150 m, Kent fields and hedges at 300 m, Dover cliffs and sea, Tyrol valley, Normandy
bocage at 200 m, aircraft close-up in flight, aircraft parked on grass, Normandy evening.

**Set W, weather (12):** fair cumulus from below and from above, cloud streets, broken stratocumulus,
grey stratus from below and from above, warm front with halo, rain under nimbostratus, shower with a
visible rain shaft, thunderstorm with anvil from 30 km, valley fog at sunrise, evening light under a
broken deck.

A view that the current game cannot show yet is still captured. It documents the starting point.

## Plan

1. [x] `data/photoreal/views.json`: id, set, start, height, camera, angles, aircraft, weather, date, UTC
   time, frame number, sky/ground/aircraft regions. Add a schema test in `tests/python`.
2. [x] `tools/photoreal_review.sh capture <dir> [--set L|W] [--only id] [--quality high|ultra]`, using
   fixed frame time and frame dumps. Add a repeatability self-check that runs one view twice.
3. [x] `tools/photoreal_review.py stats`: per region 5th, 50th and 95th percentile luminance, share of
   crushed and clipped pixels, saturation, zenith-to-horizon gradient, contrast against distance, and
   GPU p50/p95 from the log. Output JSON and a table.
4. [x] Collect 2 to 4 photographs per view with source, author, licence, estimated height and sun
   height in `data/photoreal/references.json`. `check_licenses.py` must cover any committed photo.
5. [x] `photoreal_review.py sheet` (reference, old, new) and `vote`: random left/right order, hidden key
   file, one answer per view (left, right, same) plus "clearly worse" flag, result as JSON.
6. [x] **Recover the lost GPU time.** London sideways, clear, 3608×2030 measured 9.9 to 10.4 ms on `High`
   on 2026-12-23, against 7.05 ms in spec 0038. In the same runs the 95th percentile frame time on
   `Ultra` was about 39 ms, against 21 ms. Repeat with a Release build on an idle machine, then find the
   causing commits with `gpu_attribution.sh` and `git bisect`. Later specs start from the result.
7. [x] Capture and score the current build on `High` and `Ultra`. Commit the numbers and one sheet per
   set as JPEG (at most 400 KB each).
8. [x] Document the routine in `docs/wiki/rendering-and-performance.md` and add a skill
   `.opencode/skills/photoreal-review/SKILL.md`.

## Acceptance and verification

- `tools/photoreal_review.sh capture build/review/a` twice: difference within the limit above.
- `python3 -m unittest discover tests/python` (stats, sheet and vote logic on small test images).
- `vote` never prints or stores the order in a visible place before the last answer.
- `check_docs.py`, `check_licenses.py`, `check_file_sizes.py`.

## Risks and decisions

- A photograph never matches exactly. Judge light, colour, contrast and structure, not position.
- Lens and film differ, especially for 1940s colour film. Prefer modern photographs for light and use
  period photographs only for content such as streets, fields and paint.
- Statistics warn about regressions. They never approve a step.

## Results (2026-12-23)

**Tool.** `tools/photoreal_review.sh` and `tools/photoreal_review.py`, 24 views in
`data/photoreal/views.json`, 62 photographs (CC0, public domain or CC BY; 2 or 3 per view) in
`data/photoreal/references.json`. Routine: `.opencode/skills/photoreal-review/SKILL.md`.

**Repeatability.** Four views captured twice: Dover 0.0002, London cockpit sideways 0.0000, thunderstorm
0.0000, evening deck 0.0002 of 255 (limit 0.1). The other 20 were not repeated.
A full `Ultra` run took 33 minutes.

**Lost frame time (step 6).** London sideways, clear, 3608×2030, VSync off. All values in ms.

| Build | High p50 / p95 / p99 | High GPU p50 | Ultra p50 / p95 / p99 | Ultra GPU p50 |
| --- | --- | --- | --- | --- |
| `97cece78`, before | 10.32 / 35.12 / 51.17 | 10.17 | 17.29 / 51.53 / 60.01 | 16.58 |
| `d038a0dc`, after | 7.31 / 9.24 / 11.21 | 7.00 | 16.17 / 19.67 / 21.12 | 15.93 |
| after, thunderstorm | 8.87 / 12.52 / 16.14 | 8.07 | 18.33 / 22.16 / 23.68 | 17.93 |

1. Ambient air traffic (spec 0072, `1fe655c9`) asks for obstacles around up to 24 aircraft in 300 km. That
   overflowed the 48-cell cache, and the player's cells were decoded again inside the simulation step
   (22 ms each, about 12 a second). Aircraft that cannot reach a roof no longer ask, the player has
   priority, and the cache holds 160 cells while ambient traffic is on.
2. All road vehicles moved in the same tick, ten times a second (5 to 6 ms). Each now has its own turn.

The GPU median fell with the stalls. The likely reason is a lower GPU clock while the frame waited; that
was not measured.

**With spec 0078 (building detail), merged the same day.** One run each on the merged tree `f5ba634d`:

| London sideways, 3608×2030 | High p50 / p95 / p99 | High GPU p50 | Ultra p50 / p95 / p99 | Ultra GPU p50 |
| --- | --- | --- | --- | --- |
| clear | 8.04 / 9.80 / 11.68 | 7.70 | 17.38 / 20.89 / 22.60 | 17.10 |
| thunderstorm | 9.15 / 12.00 / 13.71 | 8.87 | 19.59 / 23.27 / 24.53 | 19.16 |

The stalls stay away. The detail costs about 0.7 ms on `High` (ADR-0043 allows 0.6) and 1.2 ms on
`Ultra`, which is now above the 16 ms limit of ADR-0040. The pictures and numbers below were captured
before spec 0078, on `9b1d2eab`.

**`Ultra` back below 16 ms.** The depth pre-pass was the most expensive pass (5.8 ms): opaque objects within
7.5 km were drawn in no useful order, so hidden surfaces were shaded in full. Explicit draw priorities
(`WorldDrawOrder`) save 1.75 ms without changing a pixel (92.9 dB, noise floor 98.5 dB). Constant roughness
for distant buildings, shared vertices and roof furniture without `discard` save another 0.3 ms (57 dB, 0.02 %
of pixels differ). GPU p50 is now 14.81 ms (`Ultra`) and 7.16 ms (`High`) in clear weather, 16.81 and 8.24 ms
in the thunderstorm.

**Starting point.** Numbers for both qualities:
[`baseline-2026-12-23.json`](../../data/photoreal/baseline-2026-12-23.json). Sheets, photograph left and
game on `Ultra` right: [land](../media/photoreal-review/baseline-2026-12-23-L.jpg),
[weather](../media/photoreal-review/baseline-2026-12-23-W.jpg). GPU p50 at 1920×1080 is 4.1 to 8.5 ms on
`Ultra` and 3.3 to 7.8 ms on `High`; London at 4,000 m is the most expensive view.

| Seen in the comparison | Belongs to |
| --- | --- |
| Flat tone: median span between the 5th and 95th luma percentile is 116, photographs 155 (both reduced to 960×540). No game view has more than 0.1 % clipped pixels, 22 of 62 photographs do | 0075 |
| Clear sky is an even grey-blue; the ground keeps its colour to a hard horizon with little haze | 0075 |
| Airfield grass is a flat grey plane; Normandy lacks its dense hedge pattern; field colours are blotchy | 0077 |
| Trees are one bright green and stand apart from the ground | 0079 |
| The sea repeats a visible wave pattern | 0081 |
| Stratus and nimbostratus have no structure below; cumulus are small separate lumps | 0083 |
| Thunderstorm is a speckled block without an anvil; the warm front layer has holes | 0083, 0084 |
| No rain shaft below the shower and no halo in the warm front; the rain view has a bright line at the horizon | 0086 |
| Evening deck stays grey instead of taking the colour of the low sun | 0084 |

## Remaining work

- The blind vote has only been tested with small images. Its first real use is spec 0075, with these
  captures as the old side. The owner votes.
- Capture again before spec 0075 starts: the buildings changed after this baseline.
- Height and sun height of the photographs are estimated by eye.
- Captures at the owner's 4K `Ultra` setting are left to `--res`; the baseline is 1920×1080.

## Changelog

- 2026-12-23 — `Ultra` GPU time 17.1 → 14.8 ms with draw priorities.
- 2026-12-23 — Done: tool, views, photographs, frame time fix, baseline.
- 2026-12-23 — Proposed.
