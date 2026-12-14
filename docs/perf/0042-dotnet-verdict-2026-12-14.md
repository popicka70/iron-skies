# Spec 0042 — Turning-Fight Stutter Fixes & `.NET` Runtime Verdict (2026-12-14)

- **Branch / Commit:** `feature/0042-turn-fight-stutter` @ `639810ee` (diagnostics & pre-S4b sweep @ `504a5ed3`)
- **Hardware / Display:** `AMD Ryzen 7 5800X3D`, `AMD Radeon RX 9060 XT (RADV GFX1200)`, `3840×2160` Fullscreen `159.98 Hz` (`VSync=Enabled`, variable refresh)
- **Runtime / Engine:** `.NET 10` (`TieredCompilation=false`, `GCLatencyMode.SustainedLowLatency`, `tools/launch.sh` default `DOTNET_GCgen0size=0x400000`), Godot `4.7.2-stable (official)`
- **Reference Baseline:** [Owner Brussels Baseline (`09b37d55`)](0042-owner-baseline-2026-12-14.md)
- **Specs / ADRs:** [Spec 0042](../specs/0042-turn-fight-stutter-and-runtime-verdict.md), [ADR-0007](../adr/0007-csharp-runtime.md)

## Verdict Summary

**Keep C#/.NET with `DOTNET_GCgen0size=0x400000`, enforce loading warm-up and the headless `alloc` merge gate (`0 B/frame` sim/combat/HUD), and defer any bounded native port unless the owner's confirmation flight still exhibits a hitch.**

On the fixed build (`639810ee`, `DOTNET_GCgen0size=0x400000`), the owner-reported turning fight over major cities dropped from **`8.8` hitches/min (`200.86 ms` max, `1.95 ms` judder, `5.63 MB/s` total alloc)** to **`0–2` hitches/min (`10.80–11.48 ms` max = `1.63×–1.73×` p50, `0.40–0.41 ms` judder, `2.47 MB/s` total alloc, `0` bursts)** over Brussels (`3 × 60 s`) and **`1–3` hitches/min (`10.70–13.84 ms` max = `1.64×–2.12×` p50, `0.39–0.42 ms` judder, `3.28–3.35 MB/s` total alloc, `0` bursts)** over London (`3 × 60 s`).

`.NET` Gen1 sweeps floor at `4.12–5.77 ms` pause duration under streaming load (`~2.47–3.35 MB/s` decoded structures/terrain across the background heap), which is above Spec 0042's initial `2.0 ms` pause goal; however, because the CPU frame budget has `~5 ms` slack behind the `~6.1–6.3 ms` 4K GPU cadence, `0x400000` produces **`0–1` minor GC hitches/min** (`<= 13.84 ms` worst frame, well under `2.5×` median) with **`0` bursts**.

## Before vs After (`Medium` Fullscreen `3840×2160`, VSync On)

Every scripted post-fix row is `3 × 60 s` (`8 s` warmup) with `DOTNET_GCgen0size=0x400000` and OpenTrack `±115°` `250 pkt/s` sweep (`turn-fight-brussels`, `turn-fight-london`).

| Run / Group | `p50` (ms) | `p95` (ms) | `max` (ms, `×p50`) | Judder (ms) | Hitches (/min) | Bursts | `gc0 / gc1 / gc2` | `gc_pause_max` (ms) | Alloc main / total (MB/s) | `obs_loads` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- | ---: |
| Owner baseline (`09b37d55`, `88.2 s`) | `7.96` | `9.16` | `200.86` (`25.2×`) | `1.95` | `8.8` (`8` gc, `4` vis) | `0` | `23 / 6 / 0` | `11.76` | `0.47 / 5.63` | `0` |
| Pre-S4b Brussels `gc4m` (`504a5ed3`, `3×60 s`) | `6.64–6.65` | `8.46` | `11.31–14.53` (`1.70×–2.19×`) | `0.41–0.42` | `1–3` (`0–1` gc, `1–2` str) | `0` | `17–18 / 3–6 / 0` | `4.44–5.17` | `0.56 / 2.62–2.70` | `0` |
| **Final Brussels `r1..r3` (`639810ee`, `3×60 s`)** | `6.64–6.65` | `8.45–8.51` | `10.80–11.48` (`1.63×–1.73×`) | `0.40–0.41` | **`0–2`** (`r2,r3 = 0`, `r1 = 1 gc, 1 str`) | **`0`** | `17 / 4–5 / 0` | `4.99–5.40` | `0.41 / 2.47` | `0` |
| **Final London `r1..r3` (`639810ee`, `3×60 s`)** | `6.52–6.53` | `8.08–8.10` | `10.70–13.84` (`1.64×–2.12×`) | `0.39–0.42` | `1–3` (`1–2` gc, `0–1` str, `0–1` unattr) | **`0`** | `25–27 / 6–7 / 0–1` | `4.35–5.00` | `0.32 / 3.28–3.35` | `0` |

- **A/A noise floor (`639810ee`, `r1` vs `r2`):**
  - Brussels: `p50` `+0.009 ms` (`+0.1%`), `gpu50` `+0.005 ms` (`+0.1%`), `gc_pause_ms` `+0.252 ms` (`+0.6%`), `alloc_main_mb_s` `+0.000` (`0.0%`), `max` `-0.600 ms` (`-5.2%`).
  - London: `p50` `+0.008 ms` (`+0.1%`), `gpu50` `+0.019 ms` (`+0.3%`), `gc_pause_ms` `+2.832 ms` (`+5.7%`), `alloc_main_mb_s` `+0.001` (`+0.2%`), `max` `+3.137 ms` (`+29.3%`).

## S1 `.NET` Verdict Measurements

### 1. GC Budget Sweep (`turn-fight-brussels`, `Medium` Fullscreen, `60 s`, `--warmup 8`)

Pre-S4b (`504a5ed3`, `3 × 60 s`) and post-S4b (`s4b-sweep` after `StructureStreamer` LOH fixes) comparison:

| Configuration | `DOTNET_GCgen0size` | `p50` (ms) | `max` (ms, `×p50`) | `gc0 / gc1 / gc2` | `gc_pause_max` (ms) | Gen0-only max (ms) | GC Hitches (/min) | Longest no-GC (s) |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| Pre-S4b `default` (`3×60 s`) | *(unset)* | `6.64` | `18.32–20.38` (`2.76×–3.07×`) | `1 / 1 / 0` | `14.67–15.26` | — | `1` (`18.3–20.4 ms`) | `40.0` |
| Pre-S4b `nogc` (`3×60 s`) | `0x20000000` (`512 MiB`) | `6.64–6.65` | `43.48–49.25` (`6.54×–7.42×`) | `1 / 1 / 0` | `35.91–41.35` | — | `1` (`43.5–49.3 ms`) | `47.4–47.5` |
| Post-S4b `default` (`1×60 s`) | *(unset)* | `6.65` | `16.15` (`2.43×`) | `1 / 1 / 0` | `12.82` | — | `1` (`16.15 ms`) | `40.0` |
| Post-S4b `nogc` (`1×60 s`) | `0x20000000` (`512 MiB`) | `6.64` | `47.89` (`7.22×`) | `1 / 1 / 0` | `39.31` | — | `1` (`47.89 ms`) | `47.4` |
| Post-S4b `gc1m` (`1×60 s`) | `0x100000` (`1 MiB`) | `6.64` | `12.00` (`1.81×`) | `29 / 4 / 0` | `4.12` | `1.95` | `1` (`11.11 ms`) | `4.0` |
| Post-S4b `gc2m` (`1×60 s`) | `0x200000` (`2 MiB`) | `6.64` | `10.85` (`1.63×`) | `20 / 3 / 0` | `6.40` | `3.18` | `0` | `6.7` |
| **Post-S4b `gc4m` (`1×60 s`)** | **`0x400000` (`4 MiB`)** | `6.64` | `11.05` (`1.66×`) | `15 / 4 / 0` | `4.57` | `3.27` | **`0`** | `12.1` |

- **Why `nogc` (`0x20000000`) still collected once:** CoreCLR triggered a single `gc1` (`35.9–41.4 ms`) at `t = 12.55–12.56 s` during dense `StructureCell.Decode` + streaming allocation bursts even with a `512 MiB` Gen0 budget (`longest no-GC = 47.4–47.5 s`). When forced into a single sweep, a large uncollected Gen0 produces a much worse stutter (`43.5–49.3 ms`) than `0x400000` (`0–1` minor GC hitches `<= 11.48 ms` Brussels, `<= 13.84 ms` London).
- **Why `gc_pause_max` floors at `4.1–5.8 ms`:** At `0x100000` (`1 MiB`), pure Gen0 pauses drop to `<= 1.95 ms`, whereas periodic Gen1 sweeps (`3–7 / min`) traverse surviving background streaming objects (`StructureCell.Decode`, `FarTerrainLod`) in `4.1–5.8 ms`.

### 2. JIT & Loading Warm-Up (`turn-fight-brussels`, `504a5ed3`, `0x400000`)

Measured with `--warmup 0` (`3 × 60 s` un-warmed vs loading warm-up):

- **Pre-fix owner baseline (`09b37d55`):** `frame 29` (`t = 0.40 s`) froze for **`200.86 ms`** (`172.60 ms` `phys_vis_ms`, including `36.35 ms` / `425` JIT methods creating the 3D Spitfire cockpit lazily on first frame); `50.77 ms` (`603` methods) total JIT.
- **After cockpit/combat loading warm-up (`ecbfe64d`, `--warmup 0`):** the `200.86 ms` frame-29 cockpit freeze is completely gone. Both `--warmup 0` variants still compile first-frame scene/OpenTrack child `_Process` paths during `t = 0–1 s` (`3` JIT hitches, `111.0–119.1 ms` max): `nowarm` compiled `729` methods (`68.7–71.7 ms`), whereas loading warm-up reduced that to `660` methods (`64.9 ms`, saving `69` cockpit/combat methods before handoff).
- **After `8 s` runway/airstart settle (`warmup=8`):** steady flight compiled only `5.1–5.9 ms` (`66–75` methods) per `60 s` over Brussels (`0` JIT hitches) and `5.4–5.8 ms` (`68` methods) over London (`0` JIT hitches on final `639810ee`).

### 3. C# <-> Godot Marshalling (`--marshal-probe`, `504a5ed3`, RADV Vulkan Windowed)

- `MultiMesh.Buffer` (`64` instances × `2,000` calls): **`1.389 µs / call`** (`mm64_us=1.389`).
- `MultiMesh.Buffer` (`4,096` instances × `200` calls): **`82.358 µs / call`** (`mm4096_us=82.358`).
- `Node3D.GlobalTransform` (`10,000` writes): **`0.071 µs / call`** (`global_xform_us=0.071`).
- **Verdict:** Steady per-frame C# <-> Godot marshalling for aircraft transforms and batched `MultiMesh` visibility buffers is **`< 0.10 ms / frame`**.

### 4. Headless & Windowed Allocation Audit (`S4` / `S4b`)

- **`run_gates.sh --only alloc` (`639810ee`, headless 2-bandit combat):** `avg_b_per_frame = 743.8 B/f`, **`physics = 0.0 B/f`**, **`combat = 0.0 B/f`**, **`hud = 0.0 B/f`**, **`gc0 = 0 / gc1 = 0 / gc2 = 0`**.
- **Root fixes landed:**
  - `S2` (`bd29410b`): moved `AircraftVisual.UpdateFrom`, contrails, `AircraftVisibilityFx`, weather, camera, and audio from every `240 Hz` `_PhysicsProcess` tick to once per rendered `_Process` frame (`phys_vis_ms` `0.888 → 0.000 ms` median, `172.60 → 0.000 ms` max).
  - `S3` (`ecbfe64d`): async obstacle `QueuePrewarm` covering every AI aircraft (`Rotate` look-ahead) and falling store (`TryEcefToObstacleSpace`); `obs_loads = 0` across every run.
  - `TiledDetailTerrain` (`03f166ec`): preload hysteresis (`8 km / 12 km`) + sample buffer pool fix, eliminating `352.4 MB` (`8.96 MB` × `>30` thrash) per flight.
  - `S4` (`a267a93c`): cached shader `StringName` params (`DamReservoirAndFloodRenderer`, `TerrainWorld.Insets`, `ForestAssets`), cached `IsHeadlessDisplay`, disabled idle child `_Process` nodes (`SetProcess(false)`), and added the headless `--alloc-probe` merge gate (`<= 0 B/f` sim/combat/HUD, `<= 900 B/f` total, `0` GCs).
  - `S4b` (`639810ee`): eliminated `2.82 MB` + `5.63 MB` main-thread `NetMesh` list doublings (`BlockQuadCapacities` pre-computed in `StructureStreamer.Worker.Decode`, exact quadrant sizing in `StepPartitionNetworkQuadrants`) and reused full-surface zero byte arrays in `StructureStreamer.CommitAndPools`, cutting London main-thread allocs `0.84 → 0.32 MB/s` (`-62%`) and Brussels `0.56 → 0.41 MB/s` (`-27%`).

## S5 Bandit Scaling & Stall Recovery

- **Bandit tick cost (`504a5ed3` + `639810ee`, Brussels `Medium`, `0x400000`, `60 s`):**
  - `0` bandits (`b0`): `phys_sim p50 = 0.081 ms`, `phys_ai p50 = 0.001 ms`, median `(sim+ai)/tick = 0.045 ms`, `hitches = 2 (1 gc, 1 str)`, `max = 12.38 ms`, `bursts = 0`.
  - `2` bandits (`final r1..r3`): `phys_sim p50 = 0.054–0.055 ms`, `phys_ai p50 = 0.144–0.145 ms`, median **`0.111–0.113 ms/tick`** (acceptance limit `<= 0.45 ms`, down from `0.75 ms`).
  - `8` bandits (`b8`): `phys_sim p50 = 0.050 ms`, `phys_ai p50 = 0.363 ms`, median **`0.231 ms/tick`**, `hitches = 3 (1 gc, 2 str)`, `max = 12.75 ms` (`1.88×` p50), `bursts = 0`.
- **20 ms stall injection (`504a5ed3`, `--inject-stall-ms 20`, Brussels `Medium`, `0x400000`):**
  - Frame `591`: `26.527 ms` (`20.00 ms` stall injected at `t = 12.0 s`).
  - Frame `592`: **`3.020 ms`** (`5` physics ticks, `phys_sim = 0.120 ms`, `phys_ai = 0.307 ms`, `phys_vis = 0.000 ms`, back within `<= 1.5×` median `p50 = 6.63 ms`, **`0` cascade**).

## Quality Sanity (`High` & `Ultra`, `504a5ed3`, `1 × 60 s`, Fullscreen `VSync=Enabled`)

| Scenario | `p50` (ms) | `p95` (ms) | `max` (ms, `×p50`) | Hitches (/min) | Bursts | `gc_pause_max` (ms) | `obs_loads` |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| Brussels `High` | `6.80` | `8.99` | `15.33` (`2.25×`) | `5` (`2` gc, `3` str; `0` gpu) | `0` | `7.38` | `0` |
| London `High` | `6.65` | `8.55` | `10.84` (`1.63×`) | `0` (`0.0/min`) | `0` | `5.95` | `0` |
| Brussels `Ultra` | `15.15` | `20.10` | `22.81` (`1.51×`) | `1` (`1` gc; `0` gpu) | `0` | `5.01` | `0` |
| London `Ultra` | `14.37` | `19.10` | `22.11` (`1.54×`) | `13` (`12` gpu max `18.68`, `1` gc `15.19`) | `1` (`9` gpu) | `3.81` | `0` |

Note: At 4K `Ultra`, London GPU time saturates around `p50 = 14.37 ms` (`~70 fps`, `p95 = 19.10 ms`), producing `12` GPU-attributed VRR frames (not CPU/.NET); `Medium` and `High` have **`0` GPU hitches** over both Brussels and London.
