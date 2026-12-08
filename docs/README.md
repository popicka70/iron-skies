# Iron Skies documentation map

Start with [`../AGENTS.md`](../AGENTS.md) for the agent workflow, then read in this
order. If a document is not listed here, check the nearest index before treating it as
current.

## Goal and current work

| Document | Role |
| --- | --- |
| [`SPEC.md`](SPEC.md) | Product goal, scope, technology decisions, 1.0 acceptance. |
| [`specs/README.md`](specs/README.md) | Living-spec convention, template and index. |
| [`specs/0001-continental-terrain.md`](specs/0001-continental-terrain.md) | **Done:** full continental height/imagery, floating origin, streamed OSM, packaging, telemetry. |
| [`specs/0002-aircraft-art-pass.md`](specs/0002-aircraft-art-pass.md) | **Completed art workstream:** silhouettes, PBR detail, cockpits, damage, LODs, fleet expansion. |
| [`specs/0003-hero-aircraft-pass.md`](specs/0003-hero-aircraft-pass.md) | **Done:** per-aircraft hero geometry/detail pass against reference photos. |
| [`specs/0004-aircraft-gallery.md`](specs/0004-aircraft-gallery.md) | **Done:** in-game aircraft gallery, orbit/zoom, preset views, batch snapshots, chase-camera fixes. |
| [`specs/0005-aircraft-visual-differences.md`](specs/0005-aircraft-visual-differences.md) | **Active:** evidence-based aircraft difference list and the ordered next geometry pass. |
| [`specs/0009-world-structures-normandy.md`](specs/0009-world-structures-normandy.md) | **Active:** world structures (settlements, bridges, landmarks, LOD), Normandy slice. |
| [`specs/0010-europe-structures.md`](specs/0010-europe-structures.md) | **Proposed:** structures for the whole theatre — region rollout table and pipeline sub-tasks. |
| [`structures-playbook.md`](structures-playbook.md) | **How-to for structures work:** invariants, recipes, era/palette guides, debugging, lessons. Follow it instead of inventing approaches. |
| [`aircraft-playbook.md`](aircraft-playbook.md) | **How-to for a new aircraft:** drawing/licence decision table, blueprint loft, paint/codes review, LODs/damage, FDM validation, integration checklist, lessons. |
| [`agent-orchestration.md`](agent-orchestration.md) | **How parallel work is run:** orchestrator and worker roles, model tiers (local, cloud flash, Copilot, arbiter), routing, lanes, launch commands, briefs, evaluation and escalation. |
| [`ROADMAP.md`](ROADMAP.md) | Milestone backlog (M0–M5). Use for “what comes later.” |

## How the system works

| Document | Role |
| --- | --- |
| [`architecture/overview.md`](architecture/overview.md) | High-level runtime and data flow. |
| [`architecture/terrain-and-maps.md`](architecture/terrain-and-maps.md) | Height layers, ortho insets, streaming, map generation. |
| [`architecture/ortho-sources.md`](architecture/ortho-sources.md) | Ortho source measurements, batch runner and continental coverage plan. |
| [`architecture/flight-model.md`](architecture/flight-model.md) | 6-DOF model, determinism, validation. |
| [`architecture/structures.md`](architecture/structures.md) | Settlements, infrastructure, landmarks: era filter, archetypes, LOD bands (ADR-0011). Recipes: `structures-playbook.md`. |
| [`architecture/rendering.md`](architecture/rendering.md) | Rendering, LOD, lighting, post, in-engine visual review. |
| [`architecture/networking.md`](architecture/networking.md) | Authoritative server, prediction, snapshots. |
| [`architecture/combat.md`](architecture/combat.md) | Weapons, damage, hit zones. |
| [`audio/engine-sound.md`](audio/engine-sound.md) | Propulsion acoustics, player synthesis, waveform comparisons and listening guide. |
| [`adr/`](adr/) | Irreversible decisions with alternatives and consequences; see [`adr/0009-aircraft-visual-review-loop.md`](adr/0009-aircraft-visual-review-loop.md) for the art review loop. |

## Operating and contributing

| Document | Role |
| --- | --- |
| [`building.md`](building.md) | Build, export templates, packages, CI. |
| [`RELEASE-NOTES-1.0.md`](RELEASE-NOTES-1.0.md) | Version 1.0 release notes and verification summary. |
| [`dedicated-server.md`](dedicated-server.md) | Server package, ports, Docker. |
| [`multiplayer.md`](multiplayer.md) | Netcode, protocol, load tests. |
| [`missions.md`](missions.md) | Mission content and scripting. |
| [`weather-presets.md`](weather-presets.md) | Continental weather-map JSON schema, drop-in paths, launcher & multiplayer sync. |
| [`replay.md`](replay.md) | Replay format and determinism. |
| [`damage.md`](damage.md) | Damage model details. |
| [`ui.md`](ui.md) | Screen graph and Back/Escape navigation targets. |
| [`assets-and-licensing.md`](assets-and-licensing.md) | Asset/data licences and attribution. |
| [`art/aircraft-references.md`](art/aircraft-references.md) | Aircraft reference provenance and the in-engine snapshot review. |

## Agent skills (repeatable workflows)

| Skill | Role |
| --- | --- |
| `.opencode/skills/aircraft-visual-review/SKILL.md` | Capture and compare snapshots against the reference photos; severity rubric and evidence rules. |
| `.opencode/skills/structures-region/SKILL.md` | Build, extend or debug world structures for a region (spec 0010) by the playbook. |
| `.opencode/skills/aircraft-geometry-pass/SKILL.md` | Edit the Blender builders, validate/bake/LOD, reimport and verify a fix from spec 0005. |

## Archives and implementation logs

These are kept for detail and history. Their headers point at the current spec; do not
treat them as the active plan.

| Document | Status |
| --- | --- |
| [`plan-europe-heightmap.md`](plan-europe-heightmap.md) | Height/imagery build log; superseded by spec 0001. |
| [`plan-europe-mountains.md`](plan-europe-mountains.md) | Completed range catalog; see spec 0001 for current terrain work. |
| [`plan-mountains-rivers.md`](plan-mountains-rivers.md) | Early research; superseded. |
| [`plan-aircraft-art-pass.md`](plan-aircraft-art-pass.md) | Aircraft art implementation log; spec 0002 is closed. |
| [`retro/m0.md`](retro/m0.md) | M0 retrospective and delivered slice. |

Screenshots and previews live in [`media/`](media/).
