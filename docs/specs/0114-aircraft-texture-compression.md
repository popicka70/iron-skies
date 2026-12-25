# 0114 — GPU-compressed aircraft textures

**Status:** done
**Updated:** 2026-12-25
**Area:** performance, rendering, art, packaging

> **Related:** [spec 0112](0112-local-aircraft-mesh-cache.md), [ADR-0013](../adr/0013-content-distribution.md),
> [art plan](../plan-aircraft-art-pass.md)

## Goal

Remove the last long frames of an aircraft type first met in flight (26-42 ms at 4K Ultra).

## Cause

The art plan asks for BC7 textures and at most 80 MB of video memory per aircraft. But all 91 exterior textures
had the import settings that Godot gives to a new file: lossless. A 4096 x 4096 texture then

- takes 89 MB of video memory with its mipmaps, and a B-24J about 200 MB;
- takes 0.3-0.45 s to decode;
- costs one frame of about 6.5 ms more GPU time when it is uploaded, sometimes some frames after it is loaded.

New 256 MB memory blocks of the driver were suspected first; they cost nothing measurable.

## Solution

- All `*_lod0_*.png` of the aircraft are imported as BC7 (`compress/mode=2`, `high_quality=true`).
- `tools/aircraft_texture_import.py` sets this for a new aircraft; `test_aircraft_model_integrity.py` fails
  when it was forgotten.
- The export presets leave out the painted masters in `model/textures/` (138 of 140 files, about 300 MB), which only
  the Blender builders use. The two canopy reflection textures there stay.

Basis Universal was tried and rejected: the importer wrote uncompressed data, larger than before.

## Result

RX 9070 XT, London, `--globe`, Ultra, 4K, one type requested in flight, three runs each.

| | Lossless | BC7 |
| --- | ---: | ---: |
| B-24J: frames over 25 ms; worst | 2 / 2 / 2; 41 ms | 0 / 0 / 0; 23 ms |
| Lancaster B.I: frames over 25 ms; worst | 1 / 1 / 5; 38 ms | 0 / 0 / 0; 25 ms |
| Request until ready | 1.0-1.1 s | 0.26-0.30 s |
| Hand-off (loading) | 14.3-14.8 s | 13.4-14.1 s |
| Video memory of the whole computer, peak | 8.1-8.3 GB | 7.0-7.2 GB |
| Minimal Linux build, `tar.gz` (download) | 1,397 MB | 1,233 MB |
| Minimal Linux build, installed binary | 1,489 MB | 2,144 MB |

- Gallery, 297 pictures of 33 aircraft: PSNR at least 60.7 dB against the lossless textures. The textures
  themselves: 50-57 dB on average, the worst is the normal map of the Ju 52 with 42.6 dB.
- Size: BC7 alone makes the download about 140 MB larger; leaving out the masters (about 305 MB) more than
  pays for it. The installed game is 655 MB larger, because BC7 files are not packed inside the binary.
- The exported build draws the same pictures as the project.

## Remaining work

None planned. Terrain, structure and vehicle textures were not looked at.

## Changelog

- 2026-12-25 — measured, changed for all aircraft.
