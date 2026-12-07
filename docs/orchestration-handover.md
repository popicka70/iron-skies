# Orchestration handover — reboot of the main PC (2026-12-07, written ~20:20 CET)

A snapshot for whoever orchestrates after the reboot (the same orchestrator in a new session, or another model). Standing rules live in
[`agent-orchestration.md`](agent-orchestration.md) (machine setup, merge routine, model tiers, lessons); this file is only the state at the
reboot and the steps to resume. Update or delete it once everything below is done.

## 1. State at the reboot

**Nothing that must finish runs on this PC except R34's own region build** (see 1.2). All other work is merged, or waits on detached pop9
builds that survive the reboot. The orchestrator's background pollers (bash loops watching agy/opencode/pop9) die with the reboot — restart
them as needed (recipes in section 3).

### 1.1 Waiting on pop9 builds (detached — they survive the reboot)

| Branch | Lane worktree | Region bundle | pop9 checkout / log | Next step |
|---|---|---|---|---|
| `feature/0010-landmarks-germany-south` | `agy-forests` | `germany-south-austria-1944` | `~/github/iron-skies-b`, `pop9:~/build-germany-south-austria-1944.log` | install bundle → merge (section 4) |
| `feature/0010-landmarks-yugoslavia` | `agy-icon` | `yugoslavia-nw-1944` | `~/github/iron-skies-c`, `pop9:~/build-yugoslavia-nw-1944.log` | **done**: installed and merged 2026-12-07 |

Both lanes are **reviewed and accepted** (captures checked by the orchestrator) and main was already merged into each branch (`e1f34c92`,
`c6401768`). A build is done when its log ends with a `Wrote … cells` line and no process remains:
`ssh -n pavel@pop9 'tail -2 ~/build-<r>.log; ps -eo args | grep "^/.*python.*build_structures"'`. Both builds write to the main pop9 clone's
`~/github/iron-skies/game/assets/terrain/<region>/structures` (the build worktrees symlink their terrain data into it).
Review notes to record at merge: Germany south — a tall generic block on Munich's St Peter's footprint (follow-up); Yugoslavia — the Neretva river
ribbon floats ~50 m above the valley at Mostar (water/terrain follow-up), Ljubljana Triple Bridge generic deck clears with the rebuild.

### 1.2 Lanes cut by the reboot (relaunch with a resume note — section 3)

| Lane (worktree) | Model | Branch | State | Brief(s) in `~/.cache/iron-skies/orchestration/briefs/` |
|---|---|---|---|---|
| `r34` | Antigravity Gemini (`launch_agy.sh r34 …`) | `feature/0010-r34-france-southeast` | handover from a stalled DeepSeek lane; merged main at `465afb58`; had started a **local** full build of `france-southeast-1944` at ~20:10 (killed by the reboot — redo it; the tile cache `~/.cache/iron-skies/tiles/france-southeast-1944` may shorten it); scratch `~/.cache/iron-skies/r34/` | `r34.md` (handover brief) + `r34-deepseek-launched.md` (original task) |
| `landmarks-france-sw` | Ollama DeepSeek (opencode, title `landmarks-balkans-south`) | `feature/0010-landmarks-balkans-south` | started ~19:15; Sofia/Belgrade/Rila/Ohrid landmarks | `landmarks-balkans-south.md` |

Logs: `~/.cache/iron-skies/orchestration/logs/<title or lane>.log` (agy: the last JSON line holds `result.response` when finished).

### 1.3 Merged today (for orientation; details in the merged-lane paragraph of `agent-orchestration.md`)

Spitfire rounds 4–9 (hero cockpit, living cockpit/exterior, combat FX, sound), airfield buildings r1–r2, single-mission dialog, destructible
buildings Phases 1–3 (spec 0022, ADR-0016), mountain LOD step 1 + rock surface step 2 (ROADMAP item ticked), landmark lanes: Italy north/central,
south-west France, Provence, Ukraine west, north-west Russia, Germany (Berlin/Dresden), UK, Greece, western Poland, Mediterranean islands,
Baltics, Scandinavia, Romania, model-only fixes; era rule `[drop] osm_ways`; allocation-probe test helper. Every installed bundle passed the
registry cross-check (latest: Scandinavia, 44 regions, 0 duplicate ids).

## 2. Infrastructure notes added today (also in `agent-orchestration.md`)

- **pop9:** GitHub access works; three checkouts — `~/github/iron-skies` + build worktrees `~/github/iron-skies-b`, `~/github/iron-skies-c` (terrain
  data symlinked per data set). Up to three builds at once on **different regions**. Lane branches go to pop9 over SSH:
  `GIT_LFS_SKIP_PUSH=1 git push pavel@pop9:github/iron-skies HEAD:refs/heads/orch-<lane>`, check out with `GIT_LFS_SKIP_SMUDGE=1`.
  **Always launch detached:** `ssh -n pavel@pop9 'cd github/iron-skies-<x> && setsid nohup ~/.venvs/iron-skies/bin/python tools/mapgen/build_structures.py --theatre <r> --workers 2 --max-rss-gib 16 --force > ~/build-<r>.log 2>&1 < /dev/null &'`
  (the ssh call may still hang until a timeout — the build survives; check with `ps`). `pgrep -f` inside an ssh command matches itself — use
  `ps -eo args | grep "^/.*python.*build_structures"`.
- **Landmark merges:** `tools/orchestration/resolve_landmark_merge.py` (run mid-merge) resolves reference/spec docs, `precincts.tres`, the
  licensing table (main + lane rows, never keep-both), the `max_skirt` allowlist in `tests/python/test_structures.py` and the generated start list;
  then always `python3 tools/generate_landmark_starts.py` and commit the JSON.
- **Gates:** never chain a merge after `run_gates.sh … | tail` (the pipe hides the exit code); check for `GATE PASSED`. 49 tests still measure
  allocations once — move them to `AllocationProbe.MinAllocatedBytes` (chore lane).
- **Models:** the owner prefers Antigravity (plenty of quota) over the slow local DeepSeek; local lanes can stall silently — check log mtimes.

## 3. After the reboot — resume

1. Main checkout: `cd ~/GitHub/iron-skies && git status && git log --oneline -1` (expect detached at `main`, clean).
2. Nothing should be running: `pgrep -fa "^agy |opencode run|build_structures|check_structures|Multiplayer.tscn"`.
3. pop9: check the two builds (1.1); when one is done, install and merge it (section 4).
4. Relaunch the two cut lanes (1.2). Prepend a resume note to the brief, e.g.:

   ```text
   RESUME NOTE: the PC was rebooted while you worked; your previous session is gone. Your worktree still has your commits and any
   uncommitted changes — inspect them (git log main..HEAD, git status, git diff), keep what is good, finish the task below, and leave
   nothing running. Nothing was pushed or merged. Background processes you had started (builds, Godot runs) were killed — redo them.
   ```

   - agy (`r34`): `cd ~/.cache/iron-skies/orchestration/briefs && mv r34.md r34-r1-launched.md && { cat resume-note; cat r34-r1-launched.md; } > r34.md`
     then `~/.cache/iron-skies/orchestration/launch_agy.sh r34 gemini-4-neon-high`; waiter:
     `while pgrep -f "^agy .*--add-dir $HOME/GitHub/iron-skies-wt/r34 -p" >/dev/null; do sleep 60; done`.
   - Ollama DeepSeek (Balkans): `cd ~/GitHub/iron-skies-wt/landmarks-france-sw && nohup opencode run --title landmarks-balkans-south -m ollama-cloud/deepseek-v4.1-flash "$(cat <combined brief>)" > ~/.cache/iron-skies/orchestration/logs/landmarks-balkans-south-r1b.log 2>&1 &`.
5. Refresh the owner's checkout after the merges (section 4) and run one registry cross-check (only one at a time on the machine).

## 4. Recipes

- **Install a pop9 bundle:** `r=<region>; st=~/.cache/iron-skies/pop9-stage/$r; rm -rf $st; mkdir -p $st; rsync -a pavel@pop9:github/iron-skies/game/assets/terrain/$r/structures $st/;`
  `python3 tools/check_structures.py $st/structures/manifest.json` (0 issues), then in the main checkout: `test ! -L` on the region dir and on its
  `structures`, move the old bundle to `~/.cache/iron-skies/backup/$r-structures.<ts>`, move the new one in, check again.
- **Merge a landmark lane:** in the lane worktree `git merge main` → `python3 tools/orchestration/resolve_landmark_merge.py` (if conflicts) → commit →
  `python3 tools/generate_landmark_starts.py` (commit the JSON; `--check` must say OK) → `tools/run_gates.sh --only build,unittest,python,licenses`
  (confirm `GATE PASSED`) → in `~/GitHub/iron-skies-wt/merge-main`: `git merge --no-ff`, add the merged-lane paragraph to
  `agent-orchestration.md`, `git lfs push origin main`, `git push` → refresh the owner's checkout
  (`git checkout -q --detach main && git lfs pull && dotnet build game/IronSkies.Game.csproj && XDG_DATA_HOME=$HOME/.cache/iron-skies/orchestrator-xdg godot --headless --path game --import`)
  → one registry cross-check (`python3 tools/check_structures.py game/assets/terrain/<r>/structures/manifest.json --registry theatres/structures-regions.toml`).

## 5. Open owner decisions / next steps

- **Destructible buildings (spec 0022):** Phases 1–3 merged. **Phase 4** (rendering: ruin kit meshes, shader scorch, cell overlay — D4.1/D4.2) starts
  on the owner's go; then Phases 5–6, one at a time.
- **Earlier, still open:** the 41 orphaned images (delete or keep); purging the Alexios War Thunder rip from git history before the repo goes
  public; the Spitfire sound (`docs/media/showcase/audio/`) needs the owner's ears.
- **Offered, not started:** extra agy code lanes — export presets with the structure/forest bundles, the HOTAS idle-axis drift in the
  single-mission dialog, multi-airfield placement, the allocation-test chore.
- **Follow-ups logged in the merged-lane paragraphs:** Bergen Kommandantboligen generic block, Vorontsov Shuvalov wing, Marseille forts,
  Venice shoreline overrun, Mdina cliff/Valletta shoreline, Munich St Peter's generic block, Mostar floating river, terrain-rock snow–rock ΔE at
  10–24 km and a lowland terrain shader variant (Normandy frame p95 is at the +0.3 ms budget edge).
