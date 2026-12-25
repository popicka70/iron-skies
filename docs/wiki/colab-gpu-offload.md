---
updated: 2026-12-22
covers:
  - "tools/colab/**"
  - ".opencode/skills/colab-gpu-offload/**"
  - "tools/ai_training/**"
  - "tools/blender/aircraft_common.py"
  - "tools/blender/aircraft_paint.py"
  - "tools/textures/**"
related_adrs:
  - "0010"
  - "0015"
  - "0027"
  - "0029"
related_specs:
  - "0036"
  - "0060"
  - "0063"
  - "0064"
  - "0065"
---

# Google AI Ultra / Colab GPU Offload

Compact L2 guide for utilizing the owner's Google AI Ultra Colab GPU/TPU allocation (`colab` CLI v0.8.1+, ~2,000+ monthly compute units) via `tools/colab/`. Full command recipes live in [`.opencode/skills/colab-gpu-offload/SKILL.md`](../../.opencode/skills/colab-gpu-offload/SKILL.md).

## Non-Negotiable Invariants

- **Opt-in remote Cycles GPU, untouched local default:** `tools/blender/aircraft_common.py:configure_cycles_device()` reads `IRON_SKIES_CYCLES_DEVICE` (default `CPU`) and tries `OPTIX -> CUDA -> CPU`; local AMD RX 9060 XT runs keep exact `CPU` behavior while Colab VMs bake with `OPTIX`. `IRON_SKIES_AO_SAMPLES` optionally boosts AO sample counts on remote GPUs.
- **Session isolation & guaranteed teardown:** Every parallel run uses global `--config <scratch>` **before** the subcommand (`~/.cache/iron-skies/colab/sessions/`). Use `colab run` or `ColabSession` (`try/finally colab stop`), enforce the 50 CU balance guard unless `--force`, and verify `colab sessions` reports `0` leftovers.
- **ADR-0015 open-weights gate:** `colab_runner.validate_model_license()` allows only `MIT`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`, `CC0-1.0`, `CC-BY-3.0`, `CC-BY-4.0`, and `PD`. It rejects `NC`, `ND`, `GPL`, `AGPL`, `LGPL`, and `SA` weights before provisioning.
- **Upload & staging hygiene:** `pack_inputs_tarball()` blocks `.git/`, `reference-photos/`, `settings.cfg`, and `game/assets/terrain/*-1944/`. All remote outputs stage under git-ignored `build/colab_*/` for local inspection, Blender decimation/normal review, and licence registration before entering `game/assets/`.
- **Hero aircraft boundary:** Generative 3D (`gen_3d_mesh.py`) is strictly for irregular props, vehicles, ships, AAA, rolling stock, and landmarks (Specs 0063–0065). Hero aircraft exteriors and cockpits remain blueprint-lofted (`IoU >= 0.93`, ADR-0010).

## Workload Routing Matrix

| Task | Host / Tier | Entry Point |
| --- | --- | --- |
| Quick CUDA probe | Colab `L4` | `python3 tools/colab/colab_runner.py smoke --gpu L4` |
| 4K Cycles AO / normal / emit bakes | Colab `L4` (`OPTIX`) | `tools/colab/blender_cycles_optix.py` |
| Image-to-3D base meshes (non-hero) | Colab `A100` / `L4` | `tools/colab/gen_3d_mesh.py` (`trellis` MIT / `instantmesh` Apache-2.0) |
| Seamless PBR maps & ortho upscale | Colab `L4` | `tools/colab/gen_pbr_texture.py` (`Depth-Anything-V2` / `Real-ESRGAN`) |
| 29-locale WW2 VHF radio voice packs | Colab `L4` | `tools/colab/gen_radio_voices.py` (`Kokoro-82M` / `Piper` + `ffmpeg`) |
| Background RL curriculum / league | Colab `CPU --high-mem` (or `L4` for PyTorch CUDA) | `tools/colab/run_ai_training.py` |
| Godot Vulkan, gallery, perf benchmarks | Local `RX 9060 XT` | `flock /tmp/iron-skies-gpu.lock` + absolute `XDG_DATA_HOME` |
| C# builds, tests, `bmesh` lofts, DEM/OSM `.pck` | Local workstation / secondary build host | `dotnet`, `tools/run_gates.sh`, `tools/mapgen/` |

## Key Entry Points

- Core CLI & safety guards: `tools/colab/colab_runner.py`
- Blender OptiX remote baker: `tools/colab/blender_cycles_optix.py`
- 3D base mesh generator: `tools/colab/gen_3d_mesh.py`
- PBR & ortho super-resolution: `tools/colab/gen_pbr_texture.py`
- 29-language radio voice pack builder: `tools/colab/gen_radio_voices.py`
- Spec 0036 RL offload wrapper: `tools/colab/run_ai_training.py`
- Offline unit tests: `tests/python/test_colab_tools.py`

## Verification

- Offline tests: `python3 -m unittest tests/python/test_colab_tools.py`
- Dry-run voice plan: `python3 tools/colab/gen_radio_voices.py --locales en --dry-run`
- Live GPU check: `python3 tools/colab/colab_runner.py smoke --gpu L4 && colab sessions`
