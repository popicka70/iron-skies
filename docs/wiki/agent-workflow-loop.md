---
updated: 2027-01-02
covers:
  - "tools/workflow/**"
  - ".claude/**"
  - ".agents/hooks.json"
  - ".opencode/skills/**"
  - "tools/orchestration/**"
  - "docs/agent-orchestration.md"
related_adrs:
  - "0060"
related_specs:
  - "0110"
---

# Agent Workflow Loop

How the repository learns from its own work: mistakes become measured lessons, and lessons that do not
work are replaced. Owner, 2026-12-25: agents evaluate the workflow and change it themselves; the owner does
not review each change.

## The cycle

| Step | What happens | Where |
| --- | --- | --- |
| Prevent | A shell command that repeats a known mistake is stopped, with the better way in the message | `hook.py pretool`, rules in `lessons.toml` |
| Notice | At the end of a turn with enough friction the agent is asked once to reflect and to write notes | `hook.py stop`, `retro.py note` |
| Evaluate | Weekly, or after 8 sessions or 8 notes, a session runs the retro on all transcripts | skill `workflow-retro`, `retro.py report` |
| Change | Lessons that fail move up a stage; new ones get a rule; dead ones retire | pull request, merged when green |
| Remember | Rates per 1,000 commands, before and after each fix | `tools/workflow/scorecard.json` |

A lesson has a stage: **doc** (text), **tool** (the right way is the easy way), **guard** or **gate** (the wrong
way is impossible). Text that did not help is not rewritten, it moves up.

## Non-Negotiable Invariants

- **What the loop may change alone:** lessons, guards, hooks, skills, wiki pages, `tools/workflow/`,
  `tools/orchestration/`, loop definitions, and workflow text in `AGENTS.md` and `docs/agent-orchestration.md`.
- **What it may never change alone:** permission settings, the list "What needs the owner" in
  [`agent-orchestration.md`](../agent-orchestration.md), licensing, privacy and content rules, gate thresholds,
  tests and goldens to make something pass, and this list.
- **Transcripts are private, the repository is public.** Commit counts and causes, never quotes, paths of
  private files or owner messages.
- **Hooks fail open.** A hook that crashes or is missing must let the session go on. `python3 <missing file>`
  exits with 2, and Claude Code reads 2 as "block": `.claude/settings.json` and `.agents/hooks.json` test for the file
  (and `.agents/hooks.json` emits valid allow/empty JSON on missing or broken hooks).
- **A guard needs `block` and `allow` examples.** They are its tests. A lesson leaves the ledger only through a
  `[[retired]]` entry with a reason.

## Pitfalls

- **Check "last seen" first.** The first run showed the unit-test gate failing in 35 of 143 runs; almost all came
  from two wall-clock tests that had been fixed three days before.
- **The day of a fix belongs to neither side.** `since` is the day the fix is merged, and that day holds events from before
  and after it. Until 2026-12-27 the whole day counted as "after": two lessons were called "not working" for one event each,
  both minutes before the merge. Only stops after that day are subtracted, or old stops could hide a command that passes.
- **Match commands, not text.** Rules run on the parsed command (`shellscan.py`), so commit messages, heredocs and
  comments do not trigger them. A plain regex over the whole command line does. The scanner must also find the end of
  such text: until 2026-12-26 one apostrophe in a heredoc inside `"$(cat <<'EOF' ...)"` hid the rest of the line from all
  guards, and a pull request was merged 11 commits behind `main`. When a guard misses a command
  or stops a correct one, test it with `hook.py pretool --command` before you change the rule: the cause can be the scanner.
  Until 2026-12-27 the word "while" in any quoted text made every `$(ps ...)` of the line a wait loop, and `command -v godot`
  counted as a start of Godot. Known gap: `pgrep` in a shell function that a wait loop calls is not seen as a wait.
- **Hooks see Claude Code and Antigravity.** Both wire `.claude/settings.json` and `.agents/hooks.json` to
  `tools/workflow/hook.py`, and `transcripts.py` parses both transcript formats (filtering Antigravity sessions to this
  repo and skipping worker briefs for owner-message detection). `opencode` and Copilot workers are not hooked; briefs
  for them can use `python3 tools/workflow/hook.py pretool --command '<bash>'` as a check.
- **Old reports lie.** The usage report said the Mosquito cockpit fails its gate; a fresh run gave 0 defects. `loop.py start`
  measures first for this reason.
- **Hooks load at session start.** A session that was open before a change keeps the old wiring, but reads the
  current `lessons.toml` of the checkout it started in.
- **Multi-host transcripts and secondary-host gate mismatches.** The primary Fedora host holds Claude Code transcripts,
  while a secondary Debian 13 build host holds both Antigravity and Claude Code transcripts. Each host sees
  only its own, so compare a review in `scorecard.json` with one of the same `host`; `finish` replaces only a review of the
  same date, window and host. `due_reason()` falls back to the latest scorecard date when local cache has no `finished`
  timestamp.
- **A result read too early is an old result** (`result-read-too-early`): a guard stopped `jobs.py start`, and the
  `jobs.py wait` sent in parallel returned the state and log of the previous run. In 14 days 40 files were opened in parallel
  with a command and did not exist yet; when an older one exists, nothing warns. `wait` now prints when
  the run took place and says so when it ended before the wait. Read results in the next message.
- **Documents must not teach what a guard stops:** `test_workflow_guard.py` runs the Bash blocks of `AGENTS.md`, the skills,
  the playbooks, `docs/wiki/*.md`, and the orchestration page through the guards.
- **Tests must give one answer on both hosts.** Four Python tests failed on Debian 13 only, so every gate there was red
  and hid other failures; fixed 2026-12-26. The branding tool now also renders through the librsvg library. The byte
  lock of the structures fixture stays strict, except for the GEOS versions listed in `OTHER_BYTES`
  (`tests/python/structures_fixture_content.py`): 3.13 starts merged rings at another corner, so there the decoded
  content is compared with `fixture_content.json` (1 mm). Never re-pin the digests on such a host, and prove host drift
  before you list a version: the code of the pin date must give the same bytes there as today's code.
- **A detect rule can miss what it should count.** Until 2026-12-31 `owner-finds-defect` matched none of the four sessions of 2026-12-30 in
  which the owner reported a defect, so the lesson looked better than it was (really 0.78 per 1,000 commands before and after its first fix). `retro.py report` now lists the newest owner messages that no
  lesson matches: read them before you believe a falling rate. Four of the five defects need a state without a standard picture (flaps
  down, a distant aircraft with the engine running, motion online); the skill `aircraft-visual-review` now covers these states.
- **A test helper that builds must look at all sources.** The training environment was rebuilt only for its own files, not for the flight
  model it contains. The `python` gate then tested an old model, and failed with 8 errors on 2026-12-30 when newer aircraft data came
  (reproduced and fixed 2026-12-31, `ensure_training_env_dll`). When a gate check fails and then passes, look for an old build first.
- **The merge guard asks the server** (`merge-behind-main`). `gh pr merge` passes only as its own standalone command, with the literal 40-character commit id written out (not `$SHA` or `$(git rev-parse HEAD)`), and when that commit contains `main` as it is on GitHub at that moment. A printed "behind 9" in the same line as the merge stopped nobody (2026-12-26). It does not check that the gate ran on that commit. Commands targeting another repository via `-R`/`--repo` (including repos whose names start with `iron-skies-`) or run from another repository's working directory are skipped.
- **Stop hook checks the owner's checkout after merges and `/swarm` runs (`owner-asks-for-status`).** `status.py` always prints the owner's checkout branch (flagging off-`main`, behind-`origin/main`, and stale build/import state, while rolling up failed/lost jobs older than 24 h into one line at session start), and `status.py --remote` compares `HEAD` against live GitHub `origin/main` via `git ls-remote` so unfetched merges cannot hide behind a stale local tracking ref. When a session runs `gh pr merge ... --match-head-commit <sha>` for this repository or coordinates a `/swarm` and tries to stop while the owner's checkout is off `main`, behind local or live GitHub `origin/main`, missing `<sha>`, or stale, `hook.py stop` prompts once per distinct merge/swarm batch (re-checking later merges in long multi-PR sessions) to pull/rebuild/reimport (if clean on `main`) or report its exact branch/HEAD/rebuild status.
- **Heavy cross-worktree gates serialize automatically (`tools/run_gates.sh`).** Running heavy gates from sibling worktrees simultaneously pushed CPU load above 30, timing out `test_airframe_skin.py` (300 s) and preempting `timing` (`LearnedPilotTests` 20 µs budget). `run_gates.sh` now wraps heavy checks in `flock -o /tmp/iron-skies-gate-runner.lock` with `DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER=1` (so MSBuild servers never inherit the lock fd); light `docs`/`licenses`/`sizes` runs and `--print-plan`/`--check-worktree` fail-fast checks bypass the lock (`--no-lock` opts out). Both `gate_unittest` and `gate_timing` also run with `DOTNET_TieredCompilation=0` (matching shipped `game/IronSkies.Game.csproj`, ADR-0007) so tiered-JIT OSR bookkeeping (~7 KiB) does not flake zero-allocation tests under parallel gate load.
- **Antigravity non-zero exit codes, background tasks, and swarm worktrees (`transcripts.py`, `retro.py`).** Antigravity `GENERIC` tool rows record `status: "DONE"` and `exit_code: null` with `Command exited with code <N>.` in `content` (sometimes preceded by a truncation notice), while backgrounded commands (`run_gates.sh`, `dotnet test`) report completions in `SYSTEM_MESSAGE` rows (`Task id "..." finished with result:`). `transcripts.py` parses leading non-zero exit headers from both `GENERIC` and `SYSTEM_MESSAGE` rows (ignoring `Showing lines ` file reads and exit-0 stdout), matches punctuated project paths and `/worktrees/<id>/*-<repo>` swarm worktrees while excluding sibling repos, and `retro.py` strips `Duration:` / `Log: file://` / truncation wrapper lines in `signature()` and scans live Antigravity worktree gate summaries in `gate_health()`.
- **GitHub deletes merged PR branches automatically (`delete-merged-remote-branch`).** Running `git push origin --delete <branch>` after a merged PR fails (`remote ref does not exist`) and aborts chained rebuild commands; the `remote-branch-gone` guard checks `git ls-remote --exit-code --heads origin refs/heads/<branch>` and reminds to clean up with `git worktree remove`, `git branch -d`, and `git fetch --prune`.
- **Unprepared worktrees fail fast in `run_gates.sh`.** Desktop-app worktrees start with LFS pointers and missing terrain sets/region links, which used to fail `python` (`BakedLodOrthoTests`) and `destruction` minutes into a gate. `run_gates.sh` now calls `status.py --check-worktree` up front for non-doc checks and exits 2 naming `tools/new_worktree.sh --here`.
- **Headless Main test flags need `scenes/Main.tscn`.** Flags not in `LauncherCommandLine.MainSceneFlags` (e.g. `--crew-station-test`, `--crew-autopilot-test`, `--bombing-test`, `--destruction-test`, `--alloc-probe`) launch `Launcher.tscn` and hang silently until killed when `scenes/Main.tscn` is omitted (guarded by `headless-test-missing-scene`).
- **A red gate is red.** The authority to merge covers `GATE PASSED` only: open the pull request, name the failed tests
  in it, report, and leave the merge to the owner. Do not try the merge "to see"; it is denied.
- **Inline Python and user-site packages:** use `python3 - <<'PY' ... PY` heredocs and alternate quote styles inside f-string `{...}` expressions (never `\"` or `\'` in either `-c` or heredocs, guarded by `inline-python-quote-escape`), and never pass `python3 -I` or `-s` on this host (`system-python-missing-module`:
  `numpy`, `rasterio`, `shapely`, and `osmium` live in `~/.local`; use `-P` if you only want to omit cwd). `shellscan.py` recognizes
  `source ...godot_profile.sh` followed by `isolate_godot_profile <name>` as an isolated absolute `XDG_DATA_HOME`.
- **GNU `tail -N` with multiple files & `git show` on Git LFS assets:** GNU `tail` rejects obsolete `-N` whenever more than one file,
  a glob, or another flag is given (`option used in invalid context`), leaving downstream checks silently empty — use `tail -n N`
  (`tail-obsolete-count-multi-file`). Extracting a past revision of a Git LFS asset with `git show REV:path > out` writes only the
  pointer text; pipe through `git lfs smudge` (`git-show-lfs-pointer`).
- **Prove a new metric fires, and verify `Passed` counts on repeats:** Before trusting a new image or audit metric (especially one
  comparing rendered colours after tone-mapping), calibrate it once on a known defect and verify the reported number matches the
  picture. When counting repeated runs of a flaky test, check every run's `Passed` count — not only the failure count — so a run
  that executed zero tests cannot count as green.
- **Godot 4 shader lint (`tests/python/test_shader_lint.py`):** Rejects `return` directly inside `void fragment()` of `shader_type spatial;` shaders and function parameters in `.gdshader`/transitively `#include`d `.gdshaderinc` files that shadow shader `uniform`s (`SHADER ERROR: Redefinition of '<uniform>'`, where Godot exits 0 silently).
- **Manual `git worktree add` guard (`raw-git-worktree-add`):** Blocks creating branch worktrees in this repository with raw `git worktree add` (which omits terrain/region symlinks and `game/.godot/{editor,uid_cache.bin}`, causing `run_gates.sh` exit 2 or 6+ min imports) and points to `tools/new_worktree.sh <lane> feature/<topic> [--no-photos]` (or `--here`); `--detach` read-only checks and other repositories pass.
- **Generic guard-tag parsing (`transcripts.py`):** `GUARD_ID_RE` / `GUARD_DENY_RE` match `[<prefix>-guard:<id>]` pre-tool denial tags (not only `[workflow-guard:<id>]`) so hook denials from wrapper environments count under `stopped` instead of appearing as uncovered error groups.
- **Session handoff briefs are not owner messages:** `transcripts.py` skips `"Background (from the session..."` handoff preambles in
  `_owner_text()` so delegated continuations do not produce false `owner-asks-for-status` or `owner-finds-defect` hits.
- **Blender-only scripts, `--python-exit-code 1`, CLI flags, wrapper env placement & JSON/CSV schemas (`blender-script-under-python`, `blender-missing-exit-code`, `aircraft-tool-cli-args`, `cockpit-report-checks-list`, `pacing-trace-csv-header`):** Running
  Blender-only `tools/blender/*.py` scripts (except `*_skin.py`, `*_atlas.py`, `--gen-maps-dir`, `landmarks/`, `airfields/`, or
  `-m py_compile`) or misguessed paths (`tools/check_cockpit_geometry.py`, `tools/cockpit_geometry/check_cockpit_geometry.py`,
  `tools/audit_gear.py`, `tools/validate_aircraft.py`) under system `python3` fails with missing file or `No module named 'bpy*'`
  — invoke them under locked `blender --background --threads 6 --python-exit-code 1 --python tools/blender/<script>.py -- <args>`, and place new pure-Python (numpy/PIL) texture generators under `tools/textures/` rather than `tools/blender/`.
  Always place `--python-exit-code 1` *before* `--python` / `-P` / `--python-expr`: Blender parses flags left-to-right and exits 0 on Python exceptions by default, silently leaving stale GLBs behind.
  `aircraft-tool-cli-args` guards mismatched aircraft check flags before Blender/Python launches (`check_cockpit_geometry.py` and `blueprint_score.py` require `--aircraft <id>`, `validate_aircraft.py` requires `--glb`, `--id`, `--span`, and `--length` after `--`, while `measure_windscreen_geometry.py` takes positional `<id>` and rejects `--aircraft`).
  `shellscan.py` ignores `VAR=val` placed directly after `flock`/`timeout`/etc. unless preceded by `env`, so `flock ... timeout 60 XDG_DATA_HOME=... godot` is stopped by `godot-owner-profile` instead of failing at runtime.
  `build/cockpit_geometry/<id>.json` stores `checks` as a list of `{"name": ...}` dicts (index via `{c["name"]: c for c in d["checks"]}`,
  not `d["checks"]["<name>"]`); `--pacing-trace` CSVs start with a `# {...}` JSON metadata line and use `t_ms` (use `tools/pacing_report.py` or strip `#` lines before `csv.DictReader`). `tools/check_docs.py` checks concrete paths in `docs/*-playbook.md` File map tables, and `tests/python/test_wiki_tools.py` captures `check_docs.main` stdout so synthetic `[duplicate-number]` test fixtures do not pollute retro error scans.

## Open Proposals

The loop may not do these alone. Remove an entry when it is decided or done.

- **Uniform CLI flags & fresh-worktree error hints on aircraft tools:** Normalize `tools/blender/check_cockpit_geometry.py`,
  `tools/blueprint_score.py`, `tools/measure_windscreen_geometry.py`, and `tools/blender/validate_aircraft.py` so every aircraft
  check tool accepts both `--aircraft <id>` and positional `<id>` (with `validate_aircraft.py` auto-reading `--glb`/`--span`/`--length`
  from `aircraft.json` when `--aircraft` is passed), and make `check_cockpit_geometry.py` name the `build_<id>_cockpit.py` rebuild
  command when git-ignored `build/cockpit_parts/<id>_cockpit.glb` is absent in a fresh worktree.
- **Allocation tests with legacy bare brackets outside `run_gates.sh`:** `TrainConsistSim_LoopShuttleReversesInPlaceZeroAlloc`
  (3 gates), `DetonationAudioSynthTests.Next_AllocatesZeroBytesAndTerminatesCleanly` (2 gates on 2026-12-27),
  `GunnerStep_WithKinematicsDrumHeatAndTelemetry_AllocatesZeroBytesPerStep` (2 gates, including `6952 B` on 2026-12-29), and
  `Buffet_DoesNotAllocate` (1 gate). `tools/run_gates.sh` now disables tiered compilation (`DOTNET_TieredCompilation=0`, matching
  `IronSkies.Game.csproj`) in `gate_unittest`/`gate_timing` to eliminate OSR flakes in gates, and `tests/python/test_zero_alloc_probe.py`
  blocks any *new* bare `GetAllocatedBytesForCurrentThread()` usage outside `AllocationProbe.cs`; remaining work: migrate the legacy
  bare brackets in `tests/IronSkies.FlightModel.Tests/` to `AllocationProbe.MinAllocatedBytes` so standalone `dotnet test` runs are
  immune too. Never raise the 0 bytes.
- **Silent CLI fallbacks & gear-skin heal coverage check:** Validate `--gallery-view` against `Gallery.cs` `Views[]` (exit non-zero
  in batch mode on unknown view keys), reject or document `--ai-skill` values outside `novice|average|veteran` in
  `Main.CliOptions.cs`, and verify donor cutout extent / closed-gear underside coverage in `tools/blender/gear_skin.py:heal()`
  so patches crossing empty space inside a wider cutout do not leave flank holes.
- **Livery/camo generator hygiene & `RenderEngine.csproj` link parity:** Add `--only <id>` (or byte-identical skip) to
  `tools/textures/build_livery_markings.py` so adding a national atlas does not dirty untouched LFS PNGs; make
  `tools/textures/build_bf109_camos.py` preserve existing `schemaVersion >= 2` `livery.json` unless `--write-livery-json` is passed;
  and build `tools/audio/RenderEngine.csproj` (or assert its manual `<Compile Include=...>` links cover every `SpitfireAudioMath*.cs` /
  `SpitfireSoundscapeSynth*.cs` partial file) in `run_gates.sh` or `tests/python/`.

## Key Entry Points

- Jobs: `tools/workflow/jobs.py` (`start`, `adopt`, `wait`, `status`, `stop`), by PID, survives the session.
- State: `tools/workflow/status.py [--remote]`: running, merged, rebuilt. Use it for reports and handovers.
- Worktree of the desktop app (`.claude/worktrees/`): the session start names what it lacks, `tools/new_worktree.sh --here`
  adds it (LFS files, terrain links, import cache).
- Closed loop: `tools/workflow/loop.py`, definitions in `tools/workflow/loops/`, skill `closed-loop`.
- Local state: `~/.cache/iron-skies/workflow/` (notes, loop runs) and `~/.cache/iron-skies/jobs/`.
- Hooks: `.claude/settings.json` (Claude Code) and `.agents/hooks.json` (Antigravity) -> `tools/workflow/hook.py`.
- `.claude/skills` is a link to `.opencode/skills` and `.agents/skills.json` points there too: one set of skills for all agents.

## Verification

```bash
python3 tools/workflow/retro.py check
python3 -m unittest tests/python/test_workflow_guard.py tests/python/test_workflow_jobs_and_loop.py
```
