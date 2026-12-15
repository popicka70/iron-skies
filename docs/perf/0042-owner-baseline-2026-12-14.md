# Spec 0042 S0 — Owner Reference Stutter Baseline (Brussels, 2026-12-14)

- **Branch / Commit:** `feature/0042-turn-fight-stutter` @ `09b37d55`
- **Recording:** `tools/launch.sh --record` (`DOTNET_GCgen0size=0x400000`, `4 MiB` Gen0 budget)
- **Hardware / Display:** `AMD Ryzen 7 5800X3D`, `AMD Radeon RX 9060 XT (RADV GFX1200)`, `3840×2160` fullscreen `159.98 Hz` (`VSync=Enabled`, variable refresh)
- **Scenario flown by owner:** Free flight over `capital-brussels`, Spitfire LF Mk IX, `Medium` quality, `06-azores-summer-fair` weather, live OpenTrack (`250.0 pkt/s`, yaw `-145.0°..+142.4°`, pitch `30.5°`, yaw rate RMS `78.8 deg/s`)

## Session Metrics (`88.20 s`, `11,192` frames)

| Metric | Value | Notes |
| --- | --- | --- |
| Effective FPS | `126.9 fps` | Fullscreen `3840×2160` (`canvas_items` UI `1600×900`) |
| Frame `p50 / p95 / p99 / max` | `7.96 / 9.16 / 9.95 / 200.86 ms` | `spike (p95 - p50) = 1.20 ms`, `<=8 ms: 52.8%`, `8-10 ms: 46.3%` |
| VRR hitches (`>=1.5×` 1 s med & `>=+4 ms`) | `13` (`8.8 / min`) | `0` bursts (`>=3` hitches within `100 ms`), `excess = 290.4 ms` |
| Judder (`shown - frame` RMS) | `1.95 ms` | Ticks/frame: `1:13%`, `2:85%`, `3:2%`, `4:2`, `8:1` |
| GPU (`main viewport`) | `p50 = 7.72 ms`, `max = 8.96 ms` | Range `4.74–8.96 ms`; draw calls `375–1644` (`p50 = 815`) |
| GC collections (`gc0 / gc1 / gc2`) | `23 / 6 / 0` | `92.13 ms` total pause, **`11.76 ms` max pause** |
| Managed allocation rate | `0.47 MB/s` main (`2.50 KB/f` p50), **`5.63 MB/s` total (`496.1 MB`)** | `71.0%` (`352.4 MB`) from `41` frames allocating `~8.96 MB` |
| Main-thread JIT | `50.77 ms` (`603` methods) | `36.35 ms` (`425` methods) inside frame `29` |
| Synchronous obstacle decodes | `0` (`0.00 ms`) | Ruled out as a cause here |
| Physics split (`p50 / p95 / max`) | `sim 0.057/0.087/0.237`, `ai 0.227/0.382/1.484`, **`vis 0.888/1.456/172.599 ms`** | `cpu_wait_ms`: `5.314/6.253/16.879 ms` |
| Mirror (`subviewports`) | `981` renders (`11.1 / s`) | Frame `+2` median `+0.53 ms` (`7.92 → 8.45 ms`) |

## Hitch Attribution Table (`pacing_report.py --hitches`)

| Cause | Count | `% count` | Excess (ms) | `% excess` | Frame sum (ms) | `% frame` | Max frame (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gc` | `8` | `61.5%` | `66.67` | `23.0%` | `127.26` | `32.8%` | `25.87` |
| `physics` (`phys_vis_ms`) | `4` | `30.8%` | `219.26` | `75.5%` | `248.80` | `64.1%` | `200.86` |
| `unattributed` | `1` | `7.7%` | `4.52` | `1.6%` | `12.28` | `3.2%` | `12.28` |
| `jit` / `obstacle` / `streaming` / `gpu` | `0` | `0.0%` | `0.00` | `0.0%` | `0.00` | `0.0%` | `0.00` |

## Ruled-Out vs Verified Root Causes

- **Ruled out:** synchronous obstacle decodes (`0` hits), city GPU spikes (`gpu_ms` max `8.96 ms`, `0` GPU hitches), main-thread world streaming (`0` streaming hitches), and missing/bad launch wrapper (`DOTNET_GCgen0size=0x400000` was active).
- **Cause 1 — `TiledDetailTerrain` `30 m` tile preload/evict thrashing (`61.5%` of hitches):**
  `ComputePreload()` depends on instantaneous travel direction (`TrackMotion`) and `UnloadOutsideDesired()` runs immediately after it (`TiledDetailTerrain.cs:718–719`). Turning circles near a `30 m` tile boundary preloaded tiles `35,26`, `36,26`, and `37,26` on every north-facing pass and evicted them seconds later when turning south — decoding and dropping **`8.96 MB`** `short[]` arrays over `30×` in `88 s` (`352.4 MB` = `71.0%` of all heap allocations). Combined with `496.1 MB` total allocation, this caused `23` Gen0 + `6` Gen1 pauses up to `11.76 ms` (producing `12.2–25.87 ms` hitches including a 4-tick cascade on frame `10166`).
- **Cause 2 — Lazy 3D cockpit creation + first-call JIT (`frame 29`, `200.86 ms` entry freeze):**
  At `t = 0.40 s` (`frame 29`), `phys_vis_ms` spiked to `172.60 ms` (including `36.35 ms` / `425` JIT-compiled methods) on `[cockpit] Spitfire LF IX 3D panel active`, immediately triggering an `8`-tick catch-up frame (`22.35 ms`). Combat/AI methods compiled lazily over the first `5 s` (`603` methods, `50.77 ms` total).
- **Cause 3 — Per-physics-tick visual updates + mirror cadence + `2.50 KB/f` steady alloc:**
  `phys_vis_ms` runs inside every `240 Hz` physics step and scales linearly with tick count (`0.47 ms` at 1 tick → `0.91 ms` at 2 ticks → `1.39 ms` at 3 ticks → `3.90–6.64 ms` at 4–8 ticks), ~60% of physics CPU time. SubViewport mirror renders (`11.1 / s`) add `+0.53 ms` at lag `+2`, and `2.50 KB/frame` steady main-thread allocation feeds background GC pressure.

## Action Plan (Spec 0042 S1–S5)

1. Fix `TiledDetailTerrain` preload/evict hysteresis and sample-buffer pool returns (`ApplyCompletedWork`).
2. Move visual, camera, weather, contrail, visibility, and audio updates out of `_PhysicsProcess` to once per rendered `_Process` frame (`S2`).
3. Prewarm AI/projectile obstacle cells asynchronously (`S3`) and prewarm the 3D cockpit + combat/AI/visual JIT paths during loading before `CompactHeapForFlight()`.
4. Eliminate steady main-thread per-frame allocations (`S4`) and gate headless combat allocation in `tools/run_gates.sh`.
5. Measure S1 `.NET` verdict (zero-GC / warmed JIT / marshalling) and S5 20 ms stall recovery, then record in ADR-0007 and `docs/wiki/rendering-and-performance.md`.
