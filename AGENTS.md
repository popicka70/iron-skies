# Iron Skies — LLM agent instructions

Read this file first. It defines the project goal, layered knowledge model (`L0 -> L3`),
and mandatory workflow and safety rules. Human contributors should also read
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## Goal

Build a **free, open-source, photorealistic WW2 combat flight simulator** for Linux and
Windows, with single-player and authoritative multiplayer, engineering-grade 6-DOF
flight dynamics, and persistent maps derived from real, openly licensed geodata.

## Layered knowledge & sources of truth (`L0 -> L3`)

1. **L0 — Constitution ([`AGENTS.md`](AGENTS.md))**: timeless rules, git/test workflow, and feedback triage (`<= 180` lines).
2. **L1 — Wiki Index ([`docs/wiki/INDEX.md`](docs/wiki/INDEX.md))**: map of all curated topic pages (`docs/README.md` covers all docs).
3. **L2 — Curated Wiki (`docs/wiki/*.md`)**: living, distilled invariants, **owner feedback**, pitfalls, and entry points (`<= 250` lines/page). Find relevant pages for any files via:
   ```bash
   python3 tools/wiki_for_paths.py <path1> [path2 ...]
   ```
4. **L3 — Deep Records**: [`docs/SPEC.md`](docs/SPEC.md), [`docs/adr/README.md`](docs/adr/README.md), [`docs/specs/README.md`](docs/specs/README.md), [`docs/ROADMAP.md`](docs/ROADMAP.md), [`docs/architecture/`](docs/architecture/), `docs/research/`, [`aircraft-playbook.md`](docs/aircraft-playbook.md), and [`structures-playbook.md`](docs/structures-playbook.md).

If two documents disagree: **ADR > SPEC > Wiki L2 > active spec > older plan (`docs/plan-*.md`)**.
For structures work, follow [`docs/structures-playbook.md`](docs/structures-playbook.md); for aircraft work, follow [`docs/aircraft-playbook.md`](docs/aircraft-playbook.md). For parallel work, orchestrators follow [`docs/agent-orchestration.md`](docs/agent-orchestration.md) ("Orchestrator operating rules"); workers follow their brief and never push, merge, or publish.

### Feedback triage & learning rule (mandatory)

Before closing any task, **reflect** on owner corrections, stated preferences, recurring questions (e.g. "did we remember X?", "do we need to rebuild Y?"), and operational traps encountered during the session. Distill and **replace in place** — never append a chronological log — in the matching durable record:

- **Product taste / workflow preference** -> update [`docs/wiki/owner-preferences.md`](docs/wiki/owner-preferences.md) (or this file if global).
- **Subsystem invariant / operational pitfall** -> update the relevant `docs/wiki/<topic>.md` or [`docs/wiki/pitfalls-and-gotchas.md`](docs/wiki/pitfalls-and-gotchas.md).
- **Repeatable multi-step workflow** -> create or update `.opencode/skills/<name>/SKILL.md` and index it in [`docs/README.md`](docs/README.md).
- **Irreversible architectural decision** -> add a dated ADR in `docs/adr/` and index it in [`docs/adr/README.md`](docs/adr/README.md).
- **Deferred work** -> record it in [`docs/ROADMAP.md`](docs/ROADMAP.md) or the active spec (`docs/specs/NNNN-*.md`).

Every final task report and feature merge must include an explicit **Persistence / Wiki delta** (updated rule, doc, L2 wiki page, or skill — or confirmed none needed).

**This is measured and partly automatic** ([`docs/wiki/agent-workflow-loop.md`](docs/wiki/agent-workflow-loop.md), ADR-0060): `tools/workflow/lessons.toml` lists the known workflow mistakes with the rule that stops each one, hooks enforce them in Claude Code and Antigravity, and the `workflow-retro` skill checks which lessons work and changes those that do not.

## Mandatory workflow

1. **Sync:** inspect `git status` first (never overwrite dirty work), `git fetch origin`, `git switch main`, `git pull --ff-only`.
2. **Read context:** check the active spec, matching `docs/wiki/*.md` via `wiki_for_paths.py`, and relevant ADRs. Start or update a numbered spec (`docs/specs/README.md`) if needed.
3. **Branch:** work in a feature branch/worktree (`feature/<spec-or-topic>`), created via `tools/new_worktree.sh <lane> feature/<topic> [--no-photos]` (or `tools/new_worktree.sh --here` in desktop-app worktrees; never raw `git worktree add` for branch work), never commit or push directly to `main`, never rewrite published history.
4. **Implement & test:** one logical change per commit. Run only targeted subsystem checks per intermediate commit (never full `run_gates.sh` on every commit). Never weaken tests, physics, or determinism to make a check pass.
5. **Update docs/specs/wiki:** update the spec checkboxes/changelog, impacted architecture/ADRs, and L2 wiki page(s).
6. **Always open a pull request** (owner rule 2026-12-24; GitHub rejects direct pushes to `main`): merge `origin/main` into the branch, run `tools/run_gates.sh --changed origin/main` (or full `tools/run_gates.sh` for flight-model, aircraft data, `Main.cs`, multiplayer, or releases) on that merged tree, push the branch, and open the PR with `gh pr create` (what, why, gate result, wiki delta). **Merge when green:** verify `git rev-list --count HEAD..origin/main` is `0`, then run `gh pr merge <n> --merge --match-head-commit <40-hex-sha>` as a **standalone command** with the literal 40-character SHA written out (never `$SHA`, `$(git rev-parse HEAD)`, or chained after `git push` / `gh pr create` / `run_gates.sh`); if `main` moved since the gate, merge it in and run the gate again. Never bypass the rule. Report PR, branch, commit(s), test numbers, changed files, and wiki delta.

## Autonomy (owner, 2026-12-25)

Decide and carry on; the owner does not review each step. Standing authority: implement, commit on a branch, open the pull request, **merge it when the gate is green**, rebuild the owner's checkout, and improve this workflow within the limits in the [workflow page](docs/wiki/agent-workflow-loop.md). Ask first only for the list "What needs the owner" in [`docs/agent-orchestration.md`](docs/agent-orchestration.md).

## Working rules that prevent known mistakes

- **Long jobs:** `python3 tools/workflow/jobs.py start <name> -- <cmd>`, then `jobs.py wait <name>` in the same command or the next message, never in a parallel call (if a guard stops the start, `wait` reports the run before it); also a `git push` with new LFS files, and create the pull request only after it exited 0. Never wait with `pgrep` or `ps` in a loop; anchor any other `pgrep -f` pattern (`'^godot '`).
- **Git:** stage explicit paths, then read `git diff --cached --stat`. No `git add -A` without a path, no `git commit -a`, no force push, no commit on `main`.
- **Gates:** never pipe a gate and continue with `&&` without `set -o pipefail`; look for `GATE PASSED`.
- **Build, then prove it is new:** before you judge a picture or number, confirm that the output changed (hash or time) and the script exited 0. A build that fails early leaves the old output, so do not open a result in the same message as the command that makes it.
- **Rebuild owner's checkout (after any merge to `main` or on pull/rebuild requests):** run all four steps — `git fetch origin`, `git pull --ff-only`, and `git lfs pull` as separate checked steps (never overlapping a `git fetch` in another worktree, and verify `HEAD == origin/main` before building), `dotnet build game/IronSkies.Game.csproj`, `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import` (clearing `game/.godot/imported/volumetric_clouds_*.{res,md5}` if any `.glslinc` changed, then restoring `game/assets/terrain` and `game/default_bus_layout.tres`), and verify `python3 tools/workflow/status.py` reports a fresh build and import cache. Never skip `--import` because your own PR did not touch assets — another merged PR may have changed `.import` formats (e.g. BC7 `.bptc.ctex`), causing missing textures and primitive fallback aircraft models.
- **Fleet:** check a shared fix on every aircraft, not only the reported one. A defect that the owner reports gets a gate check that fails on the old state. No metric may get worse to improve another. No swastikas, also not in briefs.
- **Measurable goals:** use the `closed-loop` skill; `tools/workflow/loop.py` decides keep or revert, not the author.
- **Final report and handover:** run `python3 tools/workflow/status.py --remote` and say per branch what is merged (commit), what is rebuilt, and what still runs. Never write state from memory.
- **Spec and ADR numbers:** take them from `python3 tools/workflow/status.py --next-number`, right before you create the file.
- **Installed data** (`game/assets/terrain/*`, `reference-photos/`) is not in Git: move it to `~/.cache/iron-skies/backup/<timestamp>/`, never delete it.
- **Agent environment:** Fedora, Wayland, AMD GPU (no `nvidia-smi`), no `rg` (use `git grep`, with `-e` for leading dashes). The second host is Debian 13, without `ffmpeg`, `ffprobe` and `xvfb-run`: encode video with GStreamer there, as `tools/render_major_target_demo.py` does. System Python has numpy, PIL, rasterio, shapely and osmium (the non-PIL ones live in `~/.local`, so do not pass `python3 -I`/`-s`; use `-P` if you only want to drop cwd), but not pyproj, scipy or cv2 (use `rasterio.warp` for projections). Use `python3 - <<'PY'` heredocs for multi-line or f-string inline Python (not `python3 -c '...'` with `\"`). `sudo` cannot prompt: give the owner the command for a separate terminal.

## Required checks

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py
python3 tools/check_docs.py            # docs links, indexes, line caps
python3 tools/check_file_sizes.py      # <= 1200-line file-size ratchet
python3 tools/check_takeoffs.py        # all-aircraft take-off goldens
python3 tools/workflow/retro.py check  # lessons ledger and guard rules
./tools/net_smoke_test.sh 7801         # server + 2 clients
```

**Gate tiers (`tools/run_gates.sh`):**
- **Per-commit:** run only targeted unit/doc/tool checks for the touched files.
- **Per-merge (`tools/run_gates.sh --changed main`):** docs-only -> `docs` (+`licenses`); tools/Python/theatres -> `python,licenses,docs,sizes`; non-FM game/UI/art -> `build,unittest,licenses,docs,sizes,timing`; flight model, aircraft data, `Main*.cs`, multiplayer, obstacles/destruction, or build tooling -> full 15-check gate.
- **Release / integration sweep:** full `tools/run_gates.sh` (`--quick` runs `build,unittest,python,licenses,docs,sizes,timing`; `--force-import` forces `godot --import`). Runs headless under isolated absolute `XDG_DATA_HOME=$PWD/build/gates/xdg`, logs under `build/gates/<timestamp>/`, aborts on build failure or conflicts (exit 2). See [`docs/agent-orchestration.md`](docs/agent-orchestration.md) §Evaluation.

Visual/art changes require a reimport first (`XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import`, then revert stray `game/default_bus_layout.tres` / `game/assets/terrain/*.import`) before `--gallery` or `./tools/capture_aircraft_snapshots.sh`. Wrap windowed GPU captures in `flock /tmp/iron-skies-gpu.lock` and Blender runs in `flock /tmp/iron-skies-blender.lock`; a time limit goes behind the lock (`flock -w 1800 <lock> timeout 300 <cmd>`). For Cycles OptiX bakes, generative 3D/PBR/TTS, and heavy background RL runs, offload to Google AI Ultra Colab GPUs via `tools/colab/` (`.opencode/skills/colab-gpu-offload/SKILL.md`) with isolated `--config`, ADR-0015 open-weights checks, and mandatory VM teardown. Terrain generators: `tools/build_height_tiles.py`, `tools/check_height_tiles.py`, `tools/build_ortho_tiles.py`, `tools/mapgen/mapgen.py`. Packaging: `./tools/export_builds.sh` (keep Windows sidecar `.pck`).

## Repo rules

- **Simulation core is engine-free:** `src/IronSkies.FlightModel` builds/tests without Godot; conversions live in `game/scripts/SimBridge.cs`.
- **Determinism & zero allocation:** no `System.Math` transcendentals, `float`, FMA, or parallelism anywhere in `src/IronSkies.FlightModel` (including data/livery types; verified by `Category7_FlightModelCoreAssembly`), and fixed timestep with zero heap allocations in `AircraftSimulator.Step` (use `DeterministicMath`; measure zero-alloc tests with `AllocationProbe.MinAllocatedBytes`, never bare `GC.GetAllocatedBytesForCurrentThread`). Physics changes require validation numbers.
- **Art review loop:** loft from PD/CC0 3-view drawings (`blueprint_score.py` IoU >= 0.93), data-authored paint (`scheme.json`), and judge visuals only from reimported snapshots (ADR-0009, ADR-0010, `.opencode/skills/`).
- **Data, not code:** aircraft, weather presets, and maps are data files.
- **Every irreversible decision gets an ADR** in `docs/adr/`, dated with alternatives and consequences.
- **Open/free input data only:** CC0, CC BY, MIT/BSD/Apache, PD, or Copernicus/Sentinel; record attribution in `docs/assets-and-licensing.md` and pass `check_licenses.py`.
- **Outbound licensing (ADR-0015):** code is MIT; project-original art (models, textures, cockpits, landmarks, sounds, UI art) and single-asset builder scripts (`tools/blender/**/build_*.py`, `tools/textures/gen_*.py`) are all rights reserved (`LICENSE-ASSETS.md`). Never label new art CC BY, never feed share-alike/GPL/NC/ND inputs, and never commit `reference-photos/`.
- **Generated terrain is local:** `game/assets/terrain/*-1944/` is git-ignored; use symlinks/worktrees and export presets instead.
- **No personal data in network requests:** external fetch scripts send a generic User-Agent (`IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)`) — never email/name from `git config` or env.
- **Linux first & preserve user settings:** Windows exports must build; dedicated server is headless Linux; never edit `settings.cfg` in commits.
- **Keep package size visible** in the spec; prefer compressed/optional packs (ADR-0013).
- **Tone:** be direct, verify before claiming, leave the tree clean, and prefer the smallest change preserving determinism, licensing, and the playable build.
