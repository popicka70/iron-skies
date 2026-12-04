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
