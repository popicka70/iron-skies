# Iron Skies documentation map

Documentation is organized into four layers (`L0 -> L3`) by abstraction depth and reading frequency. Start with [`../AGENTS.md`](../AGENTS.md), then use the indexes below.

## Knowledge layers

| Layer | Entry | Role |
| --- | --- | --- |
| **L0 — Constitution** | [`../AGENTS.md`](../AGENTS.md) | Always read first: universal rules, git/test workflow, determinism, licensing, feedback triage (`<= 180` lines). |
| **L1 — Wiki Index** | [`wiki/INDEX.md`](wiki/INDEX.md) | Table of contents for all curated L2 wiki pages plus `python3 tools/wiki_for_paths.py` usage (`<= 120` lines). |
| **L2 — Curated Wiki** | [`wiki/owner-preferences.md`](wiki/owner-preferences.md), [`wiki/pitfalls-and-gotchas.md`](wiki/pitfalls-and-gotchas.md), [`wiki/INDEX.md`](wiki/INDEX.md) | Living, compact subsystem pages (`<= 250` lines each) holding distilled invariants, owner feedback, and verification commands. |
| **L3 — Deep Records** | [`SPEC.md`](SPEC.md), [`adr/README.md`](adr/README.md), [`specs/README.md`](specs/README.md) | Product spec, numbered ADRs (`0001–0069`), execution specs (`0001–0164+`), playbooks, architecture, and research reports. |

## Core strategy & active work

| Document | Role |
| --- | --- |
| [`SPEC.md`](SPEC.md) | Product goal, scope, technology decisions, 1.0 acceptance. |
| [`adr/README.md`](adr/README.md) | Full index of Architecture Decision Records (`0001–0069`). |
| [`specs/README.md`](specs/README.md) | Spec convention, template, and complete index of specs (`0001–0164`). |
| [`ROADMAP.md`](ROADMAP.md) | Milestone backlog (`M0–M5`) for future work. |
| [`agent-orchestration.md`](agent-orchestration.md) | Parallel orchestration, model routing, briefs, evaluation, and wiki injection. |
| [`aircraft-playbook.md`](aircraft-playbook.md) | L3 recipe book for aircraft lofting, paint, LODs, FDM, and cockpits. |
| [`landing-gear.md`](landing-gear.md) | L3 recipe book for undercarriages: `gear.toml`, builder, audit, probe. |
| [`structures-playbook.md`](structures-playbook.md) | L3 recipe book for structures builds, palettes, era filters, and landmarks. |

## How the system works (`architecture/`)

| Document | Role |
| --- | --- |
| [`architecture/overview.md`](architecture/overview.md) | High-level runtime and data flow. |
| [`architecture/terrain-and-maps.md`](architecture/terrain-and-maps.md) | Height layers, ortho insets, streaming, map generation. |
| [`architecture/ortho-sources.md`](architecture/ortho-sources.md) | Ortho source measurements, batch runner, continental coverage plan. |
| [`architecture/flight-model.md`](architecture/flight-model.md) | 6-DOF flight dynamics, determinism, validation. |
| [`architecture/structures.md`](architecture/structures.md) | Settlements, infrastructure, landmarks: era filter, archetypes, LOD bands (ADR-0011). |
| [`architecture/rendering.md`](architecture/rendering.md) | Rendering, LOD, lighting, post-processing, in-engine visual review. |
| [`architecture/networking.md`](architecture/networking.md) | Authoritative server, prediction, snapshots. |
| [`architecture/combat.md`](architecture/combat.md) | Weapons, damage, hit zones. |
| [`audio/engine-sound.md`](audio/engine-sound.md) | Propulsion acoustics, synthesis, waveform comparisons. |

## Operating, content & assets

| Document | Role |
| --- | --- |
| [`building.md`](building.md) | Build, export templates, packages, CI. |
| [`RELEASE-NOTES-1.7.md`](RELEASE-NOTES-1.7.md) | Version 1.7 release notes and verification summary. |
| [`RELEASE-NOTES-1.6.md`](RELEASE-NOTES-1.6.md) | Version 1.6 release notes and verification summary. |
| [`RELEASE-NOTES-1.5.md`](RELEASE-NOTES-1.5.md) | Version 1.5 release notes and verification summary. |
| [`RELEASE-NOTES-1.4.md`](RELEASE-NOTES-1.4.md) | Version 1.4 release notes and verification summary. |
| [`RELEASE-NOTES-1.3.md`](RELEASE-NOTES-1.3.md) | Version 1.3 release notes and verification summary. |
| [`RELEASE-NOTES-1.2.md`](RELEASE-NOTES-1.2.md) | Version 1.2 release notes and verification summary. |
| [`RELEASE-NOTES-1.1.md`](RELEASE-NOTES-1.1.md) | Version 1.1 release notes and verification summary. |
| [`RELEASE-NOTES-1.0.md`](RELEASE-NOTES-1.0.md) | Version 1.0 release notes and verification summary. |
| [`dedicated-server.md`](dedicated-server.md) | Server package, ports, VPS deployment, host size, Docker. |
| [`multiplayer.md`](multiplayer.md) | Netcode, protocol, load tests. |
| [`missions.md`](missions.md) | Mission content and scripting. |
| [`weather-presets.md`](weather-presets.md) | Continental weather-map JSON schema, drop-in paths, launcher & multiplayer sync. |
| [`replay.md`](replay.md) | Replay format and determinism. |
| [`damage.md`](damage.md) | Damage model details. |
| [`ui.md`](ui.md) | Screen graph and Back/Escape navigation targets. |
| [`assets-and-licensing.md`](assets-and-licensing.md) | Asset/data licences and attribution. |
| [`art/aircraft-references.md`](art/aircraft-references.md) | Aircraft reference provenance and in-engine snapshot review. |
| [`media/youtube/CHANNEL-KIT.md`](media/youtube/CHANNEL-KIT.md) | YouTube channel branding kit, copy, playlists, 4K capture & OAuth2 upload workflow. |
| [`research/README.md`](research/README.md) | Index of deep research studies (photoreal cockpits, stability, optics, clouds, destruction, head tracking). |

## Repeatable agent skills

| Skill | Role |
| --- | --- |
| [`../.opencode/skills/aircraft-visual-review/SKILL.md`](../.opencode/skills/aircraft-visual-review/SKILL.md) | Capture and compare gallery snapshots against reference photos. |
| [`../.opencode/skills/photoreal-review/SKILL.md`](../.opencode/skills/photoreal-review/SKILL.md) | Compare the whole picture with photographs: 24 fixed views, numbers, sheets, blind vote. |
| [`../.opencode/skills/structures-region/SKILL.md`](../.opencode/skills/structures-region/SKILL.md) | Build, extend, or debug world structures for a region by the playbook. |
| [`../.opencode/skills/aircraft-geometry-pass/SKILL.md`](../.opencode/skills/aircraft-geometry-pass/SKILL.md) | Edit Blender builders, validate/bake/LOD, reimport, and verify fixes. |
| [`../.opencode/skills/release-publish/SKILL.md`](../.opencode/skills/release-publish/SKILL.md) | Bump version, verify release gates, export Minimal builds & installers, and publish a GitHub Release. |
| [`../.opencode/skills/closed-loop/SKILL.md`](../.opencode/skills/closed-loop/SKILL.md) | Improve a measured value step by step; a referee tool keeps or reverts each step. |
| [`../.opencode/skills/workflow-retro/SKILL.md`](../.opencode/skills/workflow-retro/SKILL.md) | Measure the agent workflow, change what does not work, merge the result. |
| [`../.opencode/skills/colab-gpu-offload/SKILL.md`](../.opencode/skills/colab-gpu-offload/SKILL.md) | Offload Cycles OptiX bakes, generative 3D/PBR/TTS, and background RL runs to Google AI Ultra Colab GPUs. |

## Archives and historical logs

Kept for reference; their headers point to the superseding spec.

| Document | Status |
| --- | --- |
| [`plan-europe-heightmap.md`](plan-europe-heightmap.md) | Height/imagery build log; superseded by spec 0001. |
| [`plan-europe-mountains.md`](plan-europe-mountains.md) | Completed range catalog; see spec 0001. |
| [`plan-mountains-rivers.md`](plan-mountains-rivers.md) | Early research; superseded. |
| [`plan-aircraft-art-pass.md`](plan-aircraft-art-pass.md) | Aircraft art log; spec 0002 is done. |
| [`retro/m0.md`](retro/m0.md) | M0 retrospective and delivered slice. |
| [`media/`](media/) | Screenshots, visual A/B comparisons, and gallery snapshots. |
