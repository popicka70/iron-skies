# Orchestration handover

**State is generated, not written:** `python3 tools/workflow/status.py --remote` prints running jobs, worktrees,
unmerged branches, open pull requests, and whether the owner's checkout is rebuilt. Standing rules are in
[`agent-orchestration.md`](agent-orchestration.md). This page keeps only what cannot be generated.

## Before a reboot

1. `python3 tools/workflow/jobs.py status`: let jobs finish or stop your own. Remote build-host jobs survive a local reboot.
2. In every worktree that `status.py` shows with changed files, commit to its branch.
3. Push unmerged branches. Note decisions that wait for the owner in the active spec.

## After a reboot

1. `python3 tools/workflow/status.py --remote`. A job shown as `lost` was cut off by the reboot.
2. Relaunch a cut lane with its brief and this note: "The PC was rebooted while you worked. Your worktree still has your
   commits and uncommitted changes: inspect them (`git log main..HEAD`, `git status`, `git diff`), keep what is good, finish
   the task, and leave nothing running."

## Recipes

- **Install a remote-host bundle:** `r=<region>; st=~/.cache/iron-skies/remote-stage/$r; rm -rf $st; mkdir -p $st; rsync -a <remote-host>:<repo>/game/assets/terrain/$r/structures $st/;`
  `python3 tools/check_structures.py $st/structures/manifest.json` (0 issues), then in the main checkout: `test ! -L` on the region dir and on its
  `structures`, move the old bundle to `~/.cache/iron-skies/backup/$r-structures.<ts>`, move the new one in, check again.
- **Merge a landmark lane:** in the lane worktree `git merge main` → `python3 tools/orchestration/resolve_landmark_merge.py` (if conflicts) → commit →
  `python3 tools/generate_landmark_starts.py` (commit the JSON; `--check` must say OK) → `tools/run_gates.sh --only build,unittest,python,licenses`
  (confirm `GATE PASSED`) → add the merged-lane paragraph to `agent-orchestration.md` → `git push -u origin <branch>` (LFS files
  go with it), `gh pr create`, `gh pr merge <n> --merge` → refresh the owner's checkout
  (`git checkout -q --detach main && git lfs pull && dotnet build game/IronSkies.Game.csproj && XDG_DATA_HOME=$HOME/.cache/iron-skies/orchestrator-xdg godot --headless --path game --import`)
  → one registry cross-check (`python3 tools/check_structures.py game/assets/terrain/<r>/structures/manifest.json --registry theatres/structures-regions.toml`).

## Open owner decisions and next steps (from 2026-12-07; check before acting)

- **Destructible buildings (spec 0022):** Phases 1–3 merged. **Phase 4** (rendering: ruin kit meshes, shader scorch, cell overlay — D4.1/D4.2) starts
  on the owner's go; then Phases 5–6, one at a time.
- **Earlier, still open:** the 41 orphaned images (delete or keep); purging the Alexios War Thunder rip from git history before the repo goes
  public; the Spitfire sound (`docs/media/showcase/audio/`) needs the owner's ears.
- **Offered, not started:** extra agy code lanes — export presets with the structure/forest bundles, the HOTAS idle-axis drift in the
  single-mission dialog, multi-airfield placement, the allocation-test chore.
- **Follow-ups logged in the merged-lane paragraphs:** Bergen Kommandantboligen generic block, Vorontsov Shuvalov wing, Marseille forts,
  Venice shoreline overrun, Mdina cliff/Valletta shoreline, Munich St Peter's generic block, Mostar floating river, terrain-rock snow–rock ΔE at
  10–24 km and a lowland terrain shader variant (Normandy frame p95 is at the +0.3 ms budget edge).
