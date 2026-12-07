# Orchestration handover — reboot of the main PC (2026-12-07, ~19:20 CET)

A snapshot for whoever orchestrates after the reboot (the same orchestrator in a new session, or another model). The standing rules are
in [`agent-orchestration.md`](agent-orchestration.md); this file is only the state at the moment of the reboot and the resume steps.
Update or delete it once everything below is resumed.

## 1. Before the reboot (checklist)

**Status 2026-12-07 ~20:15:** the only local build is R34's own `build_structures.py --theatre france-southeast-1944` (started ~20:10 by the `r34` agy lane, ~1 h); a reboot
kills it and the relaunched lane redoes it (tile cache `~/.cache/iron-skies/tiles/france-southeast-1944` may shorten the redo). The two pop9 builds are
detached and survive. Lanes that will be cut and need a resume relaunch afterwards: `r34` (agy) and `landmarks-france-sw` (Ollama DeepSeek, southern Balkans).

1. **Launch nothing new** (no lanes, no builds, no registry checks).
2. **(done 19:31)** ~~Wait for the pop9 build to finish:~~ `denmark-norway-1944` runs in pop9's `~/github/iron-skies-b` **through an SSH session from this
   PC** — a reboot drops the session and kills the build. Check: `ssh pavel@pop9 "ps -eo etime,args | grep 'python.*build_structures' | grep -v grep"`
   (empty = done). Log: `~/.cache/iron-skies/orchestration/l2-rebuild/build-denmark-norway-landmarks.log` (last line `Wrote … cells` = done).
   Then copy back and install (section 4, "Scandinavia").
3. **Wait for the local registry check** (`python3 tools/check_structures.py …balkans-romania-1944… --registry`, ~12–21 GB) to finish:
   `pgrep -fa "check_structures.py.*--registry"` empty.
4. **Lanes still running on this PC** (they die with the reboot; their worktrees keep every file, committed or not — only the agent's
   conversation is lost). For each, either wait for its final report or accept a relaunch with a resume brief after the reboot (section 3):

| Lane (worktree) | Model | Branch | State at snapshot | Brief |
|---|---|---|---|---|
| `agy-aircraft-research` | — | `feature/0022-destruction-phase3` | **done**: merged 2026-12-07 19:47 | — |
| `r34` | Antigravity Gemini | `feature/0010-r34-france-southeast` | handover from a stalled DeepSeek lane; 4 commits + 3 dirty | `briefs/r34.md` (+ original `briefs/r34-deepseek-launched.md`) |
| `agy-landmarks-east` | — | `feature/terrain-rock-surface` | **done**: merged 2026-12-07 19:27 | — |
| `agy-forests` | — | `feature/0010-landmarks-yugoslavia` | `agy-icon` | `yugoslavia-nw-1944` | reviewed + accepted, main merged in (`c6401768`); **detached** build on pop9 `~/github/iron-skies-c`, log `pop9:~/build-yugoslavia-nw-1944.log` — survives the reboot; then install, regenerate landmark starts, gate, merge |
| `feature/0010-landmarks-germany-south` | **done** (report in; waiting for the pop9 bundle, section 2) | — |
| `agy-icon` | — | `feature/0010-landmarks-yugoslavia` | **done** (report in; waiting for the pop9 bundle, section 2) | — |
| `landmarks-france-sw` | Ollama DeepSeek (opencode) | `feature/0010-landmarks-balkans-south` | just started | `briefs/landmarks-balkans-south.md` |

   Briefs live in `~/.cache/iron-skies/orchestration/briefs/`, logs in `~/.cache/iron-skies/orchestration/logs/<lane>.log` (agy: the last JSON
   line holds `result.response` when the lane has finished).
5. **Owner's own game sessions:** close Godot before rebooting (lanes' headless Godot runs end with their lanes).

## 2. Waiting for pop9 merges / installs

| Branch | Worktree | Bundle | Status |
|---|---|---|---|
| `feature/0010-landmarks-scandinavia` | `agy-lod-high` | `denmark-norway-1944` | **done**: installed and merged 2026-12-07 19:45 |
| `feature/0010-landmarks-germany-south` | `agy-forests` | `germany-south-austria-1944` | reviewed + accepted, main merged in (`e1f34c92`); **detached** build on pop9 `~/github/iron-skies-b`, log `pop9:~/build-germany-south-austria-1944.log` — survives the reboot; then install, regenerate landmark starts, gate, merge |

Everything else reviewed today is merged and installed (see the merged-lane paragraph in `agent-orchestration.md`).

## 3. After the reboot — resume

1. Check the main checkout is on `main` and clean: `cd ~/GitHub/iron-skies && git status && git log --oneline -1`.
2. For each lane in the table above that had **not** delivered its final report: read its worktree state
   (`git -C ~/GitHub/iron-skies-wt/<lane> log --oneline main..HEAD; git -C … status --short`), then relaunch it with a short resume brief
   prepended to the original brief, e.g.:

   ```text
   RESUME NOTE: the PC was rebooted while you worked; your previous session is gone. Your worktree still has your commits and any
   uncommitted changes — inspect them (git log main..HEAD, git status, git diff), keep what is good, finish the task below, and leave
   nothing running. Nothing was pushed or merged.
   ```

   agy: write the combined brief to `briefs/<lane>.md` (rename the old one first) and run
   `~/.cache/iron-skies/orchestration/launch_agy.sh <lane> gemini-4-neon-high`; waiter:
   `while pgrep -f "^agy .*--add-dir $HOME/GitHub/iron-skies-wt/<lane> -p" >/dev/null; do sleep 60; done`.
   Ollama DeepSeek: `cd <worktree> && nohup opencode run --title <lane> -m ollama-cloud/deepseek-v4.1-flash "$(cat brief)" > logs/<lane>.log 2>&1 &`.
3. The `destruction Phase 3` lane runs net tests with headless Godot servers — after the reboot make sure no stale server holds a port
   (`pgrep -fa "Multiplayer.tscn"`).
4. pop9 survives the reboot. **From now on launch pop9 builds detached** so a main-PC reboot cannot kill them:
   `ssh -n pavel@pop9 'cd github/iron-skies-<x> && setsid nohup ~/.venvs/iron-skies/bin/python tools/mapgen/build_structures.py --theatre <r> --workers 2 --max-rss-gib 16 --force > ~/build-<r>.log 2>&1 < /dev/null &'` (the `< /dev/null` and `setsid` let the ssh call return at once)
   and poll the log/process instead of holding the SSH session open.

## 4. Recipes needed to finish the queue

- **Install a pop9 bundle** (example Scandinavia):
  `r=denmark-norway-1944; st=~/.cache/iron-skies/pop9-stage/$r; rm -rf $st; mkdir -p $st; rsync -a pavel@pop9:github/iron-skies/game/assets/terrain/$r/structures $st/;`
  `python3 tools/check_structures.py $st/structures/manifest.json` (0 issues), then in the main checkout: `test ! -L` on the region dir and its
  `structures`, move the old bundle to `~/.cache/iron-skies/backup/$r-structures.<ts>`, move the new one in, check again.
- **Merge a landmark lane:** in the lane worktree `git merge main` → `python3 tools/orchestration/resolve_landmark_merge.py` (if conflicts) →
  `python3 tools/generate_landmark_starts.py` (commit the JSON) → `tools/run_gates.sh --only build,unittest,python,licenses` → in
  `~/GitHub/iron-skies-wt/merge-main`: `git merge --no-ff`, add the merged-lane paragraph to `agent-orchestration.md`, `git lfs push origin main`,
  `git push`, then refresh the owner's checkout (`git checkout --detach main && git lfs pull && dotnet build game/IronSkies.Game.csproj &&
  XDG_DATA_HOME=$HOME/.cache/iron-skies/orchestrator-xdg godot --headless --path game --import`) and run one registry cross-check.

## 5. Open owner decisions / next steps

- **Destructible buildings (spec 0022):** Phase 3 running; Phase 4 (rendering: ruin kit meshes, shader scorch, cell overlay) and later phases
  start on the owner's go, one phase at a time.
- **Mountains:** step 2 (rock surface) running; step 1 merged.
- Earlier, still open: the 41 orphaned images (delete or keep), purging the Alexios War Thunder rip from git history before the repo goes
  public, the Spitfire sound needs the owner's ears.
- Offered, not yet started: 2–3 extra agy code lanes (export presets with structure/forest bundles, the HOTAS idle-axis drift in the
  single-mission dialog, multi-airfield placement).
- Landmark follow-ups (Bergen Kommandantboligen generic block, Vorontsov Shuvalov wing, Marseille forts, Venice shoreline, Mdina cliff) are in
  the merged-lane paragraphs.
