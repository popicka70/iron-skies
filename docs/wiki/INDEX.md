# Iron Skies LLM Wikipedia Index (L1)

Distilled, feedback-driven engineering knowledge organized in four layers so every agent loads only what its task needs:

- **L0 — Constitution:** [`AGENTS.md`](../../AGENTS.md) (`<= 180` lines) — always read first; universal rules, git workflow, release gates, and the feedback triage rule.
- **L1 — Wiki Index:** this file (`docs/wiki/INDEX.md`, `<= 120` lines) — table of contents for all topic pages and deep links.
- **L2 — Curated Topic Pages:** `docs/wiki/*.md` (`<= 250` lines each) — living invariants, owner feedback, pitfalls, and verification entry points matched to code paths via `covers:` globs.
- **L3 — Deep Records:** [`docs/adr/README.md`](../adr/README.md) (why decisions were made), [`docs/specs/README.md`](../specs/README.md) (execution specs), `docs/architecture/`, `docs/research/`, [`aircraft-playbook.md`](../aircraft-playbook.md), [`structures-playbook.md`](../structures-playbook.md).

## Path-Aware Context Lookup

Before planning, coding, or briefing a worker/subagent, find the exact wiki pages covering the files you touch:

```bash
python3 tools/wiki_for_paths.py <path1> [path2 ...]
python3 tools/wiki_for_paths.py --git-diff origin/main
```

## Cross-Cutting Topic Pages (L2)

| Page | Purpose | Key Coverage |
| --- | --- | --- |
| [`owner-preferences.md`](owner-preferences.md) | Owner taste, UX defaults, model routing, and quality standards | Always included (`*`) |
| [`pitfalls-and-gotchas.md`](pitfalls-and-gotchas.md) | Verified operational traps, command flags, and workflow hazards | `tools/**`, `game/scripts/**` |
| [`agent-workflow-loop.md`](agent-workflow-loop.md) | How the workflow measures and improves itself: lessons, guards, retro, closed loops, jobs, status | `tools/workflow/**`, `.claude/**`, `.agents/hooks.json`, skills |

## Subsystem Topic Pages (L2)

| Page | Purpose | Links to L3 Deep Records |
| --- | --- | --- |
| [`cockpits-and-optics.md`](cockpits-and-optics.md) | Hero eye datums, gunsight alignment, armoured windscreen refraction | Spec [0016](../specs/0016-photoreal-cockpits.md), [refraction study](../research/armored-windscreen-refraction.md) |
| [`camera-and-hud.md`](camera-and-hud.md) | Chase/Fly-By/Track/Top contracts, cockpit shake stabilization, OpenTrack, HUD | Spec [0007](../specs/0007-chase-camera-orbit.md), Spec [0026](../specs/0026-opentrack-head-tracking.md) |
| [`flight-and-landing-physics.md`](flight-and-landing-physics.md) | Determinism, 6-DOF step loop, trim, stall/stability, landing & ground contact | ADR [0002](../adr/0002-flight-model.md), [0017](../adr/0017-airframe-damage-and-ground-contact.md), [0018](../adr/0018-inertial-translational-integration.md) |
| [`weather-and-clouds.md`](weather-and-clouds.md) | Drop-in external weather files, 36 ERA5 monthly maps, 3D volumetric clouds | Spec [0024](../specs/0024-regional-variable-weather.md), Spec [0028](../specs/0028-volumetric-3d-clouds.md), [`weather-presets.md`](../weather-presets.md) |
| [`rendering-and-performance.md`](rendering-and-performance.md) | Frame pacing, London High GPU budgets, Early-Z shaders, GC pooling | Specs [0029](../specs/0029-rendering-frame-pacing.md)–[0033](../specs/0033-forest-gc-and-megacity-gpu.md), [`rendering.md`](../architecture/rendering.md) |
| [`structures-and-landmarks.md`](structures-and-landmarks.md) | 1940s OSM buildings, landmarks, destruction, remote pop9 builds | ADR [0011](../adr/0011-world-structures.md), [`structures-playbook.md`](../structures-playbook.md) |
| [`aircraft-pipeline.md`](aircraft-pipeline.md) | Blueprint lofting, paint schemes, LODs, Gallery snapshot loop, ADR-0015 | ADR [0009](../adr/0009-aircraft-visual-review-loop.md), [0010](../adr/0010-blueprint-driven-aircraft.md), [`aircraft-playbook.md`](../aircraft-playbook.md) |
| [`multiplayer-and-globe.md`](multiplayer-and-globe.md) | Authoritative server, destruction sync, WGS84 `--globe` tangent transforms | ADR [0004](../adr/0004-networking.md), [0014](../adr/0014-round-earth-world.md), [`multiplayer.md`](../multiplayer.md) |
| [`colab-gpu-offload.md`](colab-gpu-offload.md) | Google AI Ultra Colab GPU offload: OptiX bakes, 3D/PBR/TTS, background RL | ADR [0015](../adr/0015-open-code-protected-assets.md), Specs [0036](../specs/0036-learned-ai-pilots.md), [0060](../specs/0060-multilingual-european-localization-and-atc-comms.md) |
