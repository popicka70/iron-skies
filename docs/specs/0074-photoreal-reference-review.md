# 0074 — Reference photographs and blind review

**Status:** proposed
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

1. [ ] `data/photoreal/views.json`: id, set, start, height, camera, angles, aircraft, weather, date, UTC
   time, frame number, sky/ground/aircraft regions. Add a schema test in `tests/python`.
2. [ ] `tools/photoreal_review.sh capture <dir> [--set L|W] [--only id] [--quality high|ultra]`, using
   fixed frame time and frame dumps. Add a repeatability self-check that runs one view twice.
3. [ ] `tools/photoreal_review.py stats`: per region 5th, 50th and 95th percentile luminance, share of
   crushed and clipped pixels, saturation, zenith-to-horizon gradient, contrast against distance, and
   GPU p50/p95 from the log. Output JSON and a table.
4. [ ] Collect 2 to 4 photographs per view with source, author, licence, estimated height and sun
   height in `data/photoreal/references.json`. `check_licenses.py` must cover any committed photo.
5. [ ] `photoreal_review.py sheet` (reference, old, new) and `vote`: random left/right order, hidden key
   file, one answer per view (left, right, same) plus "clearly worse" flag, result as JSON.
6. [ ] **Recover the lost GPU time.** London sideways, clear, 3608×2030 measured 9.9 to 10.4 ms on `High`
   on 2026-12-23, against 7.05 ms in spec 0038. In the same runs the 95th percentile frame time on
   `Ultra` was about 39 ms, against 21 ms. Repeat with a Release build on an idle machine, then find the
   causing commits with `gpu_attribution.sh` and `git bisect`. Later specs start from the result.
7. [ ] Capture and score the current build on `High` and `Ultra`. Commit the numbers and one sheet per
   set as JPEG (at most 400 KB each).
8. [ ] Document the routine in `docs/wiki/rendering-and-performance.md` and add a skill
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

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
