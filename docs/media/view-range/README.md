# View-range evidence (spec 0015)

Matched before/after captures of the camera-centred far terrain. Each JPEG is two
900-pixel-wide frames stacked: **top = before** (main's 20 km continental base mesh
and 0.000035 exponential fog, `--legacy-far`), **bottom = after** (far LOD,
altitude-dependent range and depth fog with aerial perspective). Rendered at
1280×720 on the shared GPU lock and downscaled for review.

| File | Camera (local east/north, MSL) | Look | What the after frame shows |
| --- | --- | --- | --- |
| `alps-500-compare.jpg` | 884017, −20180, 1,020 m (493 m AGL) | 199°, west of Munich | Alpine foothill ridge and a faint Zugspitze snow line at 92 km; before is a flat hazy horizon. |
| `alps-3000-compare.jpg` | 892017, −20180, 3,520 m (3,003 m AGL) | 199°, Munich | The Alps as a blue-grey snow-flecked ridge at 92 km, mid-field relief visible. |
| `alps-6000-compare.jpg` | 892017, −20180, 6,520 m (6,003 m AGL) | 199°, Munich | Clearer mid-field and the same ridge at 92 km; before is nearly washed out. |
| `monte-rosa-3000-compare.jpg` | 649724, −408613, 3,250 m (3,001 m AGL) | 351°, Turin / Po plain | Monte Rosa massif silhouette at 102 km, snow along the ridge. |
| `pyrenees-3000-compare.jpg` | 167178, −647669, 3,150 m (2,908 m AGL) | 208°, south of Toulouse | Pyrenees ridge at ~100 km, before is flat haze. |
| `normandy-low-compare.jpg` | 5572, −13158, 350 m (264 m AGL) | 340°, Normandy airfield | Unchanged low-level fields, clouds and coast; the horizon is slightly clearer. |
| `normandy-coast-compare.jpg` | −36875, 13528, 330 m (~300 m AGL) | 0°, Omaha beach | Unchanged beach, sea and horizon; the curved sea plane adds the wave texture without a step at the shore. |

## Reproduce

```bash
flock /tmp/iron-skies-gpu.lock \
  godot --path game --resolution 1280x720 \
    --script tools/view_range_review.gd -- \
    --theatre europe-1944 --air-start --bandits 0 --wingmen 0 \
    --spawn-east 892017 --spawn-north -20180 --altitude 3520 --heading 199 \
    --no-hud --no-fullscreen --legacy-far \
    --review before.png 892017 -20180 3520 199 -1 60
```

Remove `--legacy-far` for the after frame. `--review <out> <east> <north> <msl>
<azimuth> <pitch> <fov>` is read by `tools/view_range_review.gd`; the aircraft
spawns at the same point so the far LOD and view range are centred there, and the
player meshes are hidden.
