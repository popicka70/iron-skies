---
name: colab-gpu-offload
description: Offload CUDA/OptiX, generative 3D/PBR/TTS, and heavy RL training jobs to Google AI Ultra Colab GPUs via the `colab` CLI and `tools/colab/`. Use when running 4K Cycles OptiX texture bakes, generating base meshes for props/vehicles/ships/landmarks, creating seamless PBR tiles or upscaled orthos, synthesizing 29-language WW2 radio voice packs, or running long background RL self-play sweeps.
---

# Google AI Ultra / Colab GPU Offload

Use the owner's Google AI Ultra Colab allocation (`colab` CLI v0.8.1+, ~2,000+ monthly compute units) via `tools/colab/` to offload CUDA/OptiX and long-running background workloads without blocking the local AMD RX 9060 XT / Ryzen 7 5800X3D workstation.

## When to offload vs stay local

| Workload | Where | Tool / Tier |
| --- | --- | --- |
| 4K Cycles AO / normal / EMIT bakes | **Colab GPU (`L4`)** | `tools/colab/blender_cycles_optix.py` (`OPTIX` -> `CUDA` fallback) |
| Base meshes: vehicles, ships, AAA, props, landmarks | **Colab GPU (`A100` / `L4`)** | `tools/colab/gen_3d_mesh.py` (`trellis` MIT / `instantmesh` Apache-2.0) |
| Seamless PBR maps & ortho super-resolution | **Colab GPU (`L4`)** | `tools/colab/gen_pbr_texture.py` (`Depth-Anything-V2` / `Real-ESRGAN`) |
| 29-language WW2 VHF radio voice packs (Spec 0060) | **Colab GPU (`L4`)** | `tools/colab/gen_radio_voices.py` (`Kokoro-82M` / `Piper` + `ffmpeg` VHF) |
| Background Spec 0036 RL curriculum / league | **Colab (`CPU --high-mem`)** | `tools/colab/run_ai_training.py --compute cpu-high-mem` (or `L4` for PyTorch CUDA) |
| Hero aircraft exteriors & cockpits (`IoU >= 0.93`) | **Local** | Blender lofting scripts (`aircraft-geometry-pass` skill) |
| Godot Vulkan rendering, gallery, perf benchmarks | **Local** | `flock /tmp/iron-skies-gpu.lock` + isolated `XDG_DATA_HOME` |
| C# builds, unit tests, `run_gates.sh`, `bmesh` lofts | **Local** | Local workstation / secondary build host |
| Continental DEM / OSM `.pck` baking | **Local** | Large local `game/assets/terrain/*-1944/` datasets |

## Non-negotiable safety rules

1. **Global `--config` comes BEFORE subcommands:** Always isolate parallel agents via `colab --config <scratch.json> <subcmd> ...` (`tools/colab/colab_runner.py` handles this automatically under `~/.cache/iron-skies/colab/sessions/`).
2. **Never leak a billable VM:** Prefer `colab run` (self-cleans) or `ColabSession` (`try/finally colab stop`). After every job, verify `colab sessions` shows `0` orphaned sessions.
3. **Budget guard:** Run `python3 tools/colab/colab_runner.py status` before heavy runs. `colab_runner.py` refuses to allocate when balance `< 50 CU` unless `--force` is passed.
4. **Never run interactive commands from agents:** Do not run bare `colab repl`, `colab auth`, `colab drivemount`, or `colab ssh` without `-- CMD`.
5. **ADR-0015 open-weights license allowlist:** Only `MIT`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`, `CC0-1.0`, `CC-BY-3.0`, `CC-BY-4.0`, and `PD` model weights are permitted. `NC`, `ND`, `GPL`, `AGPL`, `LGPL`, and `SA` weights are blocked by `validate_model_license()`.
6. **Upload hygiene & staging-first:** Never upload `.git/`, `reference-photos/`, `settings.cfg`, or `game/assets/terrain/*-1944/`. Stage all downloaded outputs under `build/colab_*/` for inspection and local cleanup before copying into `game/assets/`.
7. **Privacy:** Send generic User-Agent headers (`IronSkies-reference-fetch/1.0`) and never embed personal git metadata in remote requests or `provenance.json`.

## Quick commands

```bash
# Status, balance, active sessions, and tier matrix
python3 tools/colab/colab_runner.py status

# Ephemeral L4 CUDA smoke test (auto-releases VM)
python3 tools/colab/colab_runner.py smoke --gpu L4

# Remote Blender 4.5 LTS OptiX bake (stages in build/colab_blender/)
python3 tools/colab/blender_cycles_optix.py \
  --script tools/blender/build_spitfire.py \
  --inputs art/aircraft/spitfire-mk9 \
  --ao-samples 128

# Image -> 3D base mesh (vehicles/ships/AAA/landmarks only; NOT hero aircraft)
python3 tools/colab/gen_3d_mesh.py \
  --images path/to/open_photo.png --slug flak88-shield --backend trellis

# Seamless PBR maps or tiled ortho upscaling
python3 tools/colab/gen_pbr_texture.py from-image --image tile.png --slug brick-wall
python3 tools/colab/gen_pbr_texture.py upscale --image ortho.png --slug airfield-2x --scale 2

# 29-language WW2 VHF radio voice packs (preview plan first)
python3 tools/colab/gen_radio_voices.py --locales en,de,fr --dry-run
python3 tools/colab/gen_radio_voices.py --locales en,de,fr

# Background Spec 0036 RL curriculum / league run
python3 tools/colab/run_ai_training.py --mode autonomous --compute cpu-high-mem
```

## Related records

- L2 wiki: [`docs/wiki/colab-gpu-offload.md`](../../../docs/wiki/colab-gpu-offload.md)
- Toolkit: `tools/colab/`
- Tests: `tests/python/test_colab_tools.py`
