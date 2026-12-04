# Terrain and city LOD review

## Reproduce the comparison

Use the worker branch for after and `aca9386` with the original 120 m ortho tiles
for before. Both use the same height, hydrography, forest and structures bundles.
The positions below are local east/north metres in `europe-1944`. Altitudes are
MSL, not AGL.

| Site | East | North |
| --- | ---: | ---: |
| London | 7810 | 254922 |
| Paris | 201013 | -29902 |
| Normandy bocage, west of Caen | -19300 | -10600 |

```bash
lane="$HOME/.cache/iron-skies/lod-london"
pgrep -fa 'godot.*europe-1944'
XDG_DATA_HOME="$lane/xdg" flock /tmp/iron-skies-gpu.lock godot --path game \
  --resolution 1280x720 scenes/Main.tscn -- --theatre europe-1944 --air-start \
  --spawn-east 7810 --spawn-north 254922 --altitude 2743 --heading 270 \
  --camera chase --bandits 0 --no-hud --screenshot "$lane/review.png" --screenshot-delay 10
```

The review grid uses altitudes 1000, 2743 and 4000, headings 0/90/180/270, and
chase and cockpit cameras. For diagnostics, `--lod-debug` tints the terrain
geometry and water separately; `--lod-debug-ortho`, `--lod-debug-photo`,
`--lod-debug-canopy` and `--lod-debug-structures` isolate other contributors.

## Optional 30 m ortho upgrade

Build in separate scratch space, never over a shared terrain symlink:

```bash
TMPDIR="$lane" OPENBLAS_NUM_THREADS=1 python3 tools/build_ortho_batch.py \
  --source s2gm --quarter 2024/Q3 --resolution 30 --workers 2 \
  --tile 31,27 --tile 31,26 --tile 34,31 --tile 30,31 --tile 31,31 \
  --out "$lane/hires" --no-license
python3 tools/check_ortho_tiles.py "$lane/hires" --verbose
```

In a **local** copy of `game/assets/terrain/europe-30m-tiles-1944/ortho/`, replace
only `tile_31_27.jpg.bin`, `tile_31_26.jpg.bin`, `tile_34_31.jpg.bin`,
`tile_30_31.jpg.bin`, and `tile_31_31.jpg.bin` from `$lane/hires/ortho/`.
No `.jpg`, `.import`, catalog, height, water or structures replacement is needed.
The five generated runtime files total 6.5 MiB, a net increase of 6.04 MiB over
the files they replace. All five checked at 0.00% fill
and no-data, and the two same-resolution seams averaged 6.76 and 7.69/255.
The matching-source 30 m tiles, box-resampled to 535×535, differed from the
installed originals by at most 0.14/255 mean luma and 0.77/255 median luma.
The mean exposure already matches, so no additional gain was applied.

## What the captures show

[The west-facing layer diagnostics](london-2743-layer-diagnostics.jpg) put the
pale wedge on the blue near river, over an intact yellow terrain chunk. Much of
the bright smear survives in the unlit ortho; the detailed canopy mask follows
woodland rather than the bright patches. Disabling structures removes the dark
marks but does not remove the photo's bright patches.

| London at 2,743 m, chase | Matched preview observation |
| --- | --- |
| [270°, west](london-2743-chase-west.jpg) | The pale surface on the left resolves as dark water; visible ripples remain. The middle distance gains recognizable streets and fields rather than broad smears. There is still a visible handoff between near geometry and the photo, and some photographed roofs remain bright. |
| [90°, east](london-2743-chase-east.jpg) | The ground texture carries through more of the middle distance and the distant pink roof band is less saturated. Near and mid Thames shading still differ; the far reach is bluer than the foreground. |

These are previews from before the final procedural ground-grain filter. The
median of the logged `--perf-trace` `[pipe] frameMs` samples from 5 through 9 s
was **6.28 → 6.26 ms (−0.32%)** on each paired view, with VSync still enabled.
That measures delivered frame cadence, not uncapped render cost, so it does not
establish the +5% performance gate. For an uncapped rerun, add
`--disable-vsync --print-fps` before `scenes/Main.tscn` and compare the steady-state
milliseconds per frame at the same camera, heading and altitude.

The shared GPU lock remained held by another lane. The two London pairs above
are the only matched previews; the rest of the 72-view comparison, the 20/40 s
rechecks, the 300 m bank check and uncapped performance remain unverified.

Other gates on this branch: game build, 665 .NET tests, 442 Python tests, licence
audit, floating-origin precision (0.0252 mm worst), takeoff 612 m with hash
`CA807B7A96EA1777`, mission `landed=1`, and `net_smoke_test.sh 7951`.

Images contain modified Copernicus Sentinel data 2024 and OpenStreetMap data
© OpenStreetMap contributors.
