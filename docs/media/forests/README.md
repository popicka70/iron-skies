# Forest review shots (spec 0017)

All shots are 1280×720 captures from the game's `--screenshot`, downscaled to 1100 px
wide for review. `after` has the forest bundle installed; `before` is the same build
with `--no-forests` (no streamer, no canopy). Both use the isolated data directory so a
user's `settings.cfg` is untouched.

Sites (densest 2 km forest block near the review point, from
`tools/forest_flight_paths.py`):

| Site | Local east, north | AGL | Ground |
| --- | --- | --- | --- |
| Ardennes | 413,000, 119,000 | 150 / 600 / 3,000 m | ≈520 m |
| Black Forest | 653,000, −79,000 | 150 / 600 / 3,000 m | ≈950 m |
| Normandy bocage | 1,000, −21,000 | 150 / 600 / 3,000 m | ≈150 m |

The 150 m and 600 m views use the chase camera; the 3,000 m views use a 500 m chase
distance at 55° pitch with `--no-clouds`, because the cloud layer sits at 1.4–3 km and
obscured the top-down camera. The Ardennes at 3,000 m is soft: outside the 30 m ortho
insets the background is the 120 m Sentinel-2 mosaic.

Files: `<site>-<height>-pair.jpg` (after left, before right), `contact-low-level.jpg`
(the six 150/600 m after views), `edge-150-pair.jpg` (forest edge close-up at the
Normandy wood near the airfield).

Measured (same commands in spec 0017):

```bash
python3 tools/forest_flight_paths.py --theatre europe-1944 \
  --sites ardennes,blackforest,normandy --agl 150 > paths-150.json
godot --path game --resolution 1280x720 scenes/Main.tscn -- \
  --theatre europe-1944 --forests-test paths-150.json
python3 tools/check_render_perf.py --baseline-dir before after/forests-150.log \
  --max-regression-pct 15
```

- 150 m: after 1.12 ms, baseline 0.97 ms, **+14.36 %** (PASS).
- 3,000 m: after 1.04 ms, baseline 1.04 ms, **+0.00 %** (PASS).
- `check_telemetry.py --budget forests --agl 150` (Normandy path): PASS, near 3,522,
  mid 7,521, build worst 4.3 ms / average 2.9 ms, 0 GC pauses, 0 hitches.
- The Ardennes 150 m telemetry run has a 66 ms GC pause / one hitch that the no-forest
  baseline also shows (terrain/structure streaming); the forest fields are inside
  budget (near 17,167, mid 60,067, build 4.2/3.1 ms).

The shots depict © OpenStreetMap contributors data and Copernicus Sentinel-2 imagery;
they are CC BY 4.0 like the other review snapshots.
