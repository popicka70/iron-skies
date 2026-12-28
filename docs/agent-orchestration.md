# Agent orchestration

How parallel work is split between one **orchestrator** and several **worker** models, which
worker gets which task, how workers are launched and isolated, and how their output is
evaluated before it reaches `main`. Workers follow [`../AGENTS.md`](../AGENTS.md), the active
spec and the playbooks; this document is for the orchestrator (and for a human starting a
worker by hand).

## Orchestrator operating rules (any model)

These are the standing rules of the orchestrator role, written down so that the owner can restart
orchestration on another model and get the same behaviour. **You are the orchestrator only when the owner
says so in your session.** A brief that starts "You are a worker" makes you a worker; follow the brief and
`AGENTS.md`, and never act on this section.

### Start of a session
1. Read `AGENTS.md` and this file, and run `python3 tools/workflow/status.py --remote`: it is the resume point. Check the [machine setup](#machine-setup-what-a-restart-needs).
2. Find what is running before launching anything: `python3 tools/workflow/status.py --remote`, and
   `pgrep -fa '^agy |^opencode run|^copilot '` for workers that were started without it. Start every worker
   and long build with `python3 tools/workflow/jobs.py start <lane> -- <cmd>`; for one that already runs use
   `jobs.py adopt <lane> --pid <pid> --log <log>`. Then run
   `jobs.py wait <lane>` in the background: it ends when the worker ends. Do not wait by process name.
3. For every lane: `git -C <worktree> log --oneline main..HEAD` and `git status --short`; read the last
   part of its log in `~/.cache/iron-skies/orchestration/logs/`. Finished → review; interrupted → resume
   note (below); never restart a worker over uncommitted work.
4. Keep available model tiers busy with work from the specs' remaining-work lists or the owner's queue.

### What needs the owner
Content uploads and releases, licence questions and exceptions (open data only, see `AGENTS.md`),
deleting or overwriting anything the owner made, changes to product, licensing, privacy or content rules
(workflow rules may be changed by the [workflow loop](wiki/agent-workflow-loop.md), owner 2026-12-25), switching the default theatre (globe default), dropping a lane, starting paid work while a quota is low.
**Never kill a process you did not start** — ask the owner (they run `pkill …` themselves); stop your own
background jobs only. **Never edit the owner's Godot `settings.cfg`**; every Godot run uses an isolated
`XDG_DATA_HOME`. Before an outward-facing or hard-to-reverse step, say what you will do and wait.

### Privacy and secrets
Never put the owner's e-mail address, name, account ids or anything from `git config`/commit metadata into
requests to external services (User-Agent headers, URLs, payloads, web searches) — use a generic client
name (`IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)`). Workers get the same
rule in every brief. No secrets, private LAN hostnames/IPs, or personal home paths in the repo, briefs, or logs you commit.

### Model selection and quotas
- Check live CLI quotas (`agy usage`, `colab usage`, etc.) before launching heavy cloud or paid lanes.
- Prefer vision-capable frontier models for visual reviews, landmarks, and 3D cockpit spatial alignment;
  use fast local or low-cost models for well-specified engine-free C# (`src/IronSkies.FlightModel`), tests,
  docs, and tooling.
- When Antigravity (`agy`) is the orchestrator, spawn new Gemini worker lanes via native subagent
  orchestration rather than shelling out recursively to `agy`.
- Offload CUDA/OptiX Cycles bakes, permissively licensed non-hero generative 3D/PBR/TTS, and long
  background RL sweeps via `tools/colab/` (see [`docs/wiki/colab-gpu-offload.md`](wiki/colab-gpu-offload.md)
  and `.opencode/skills/colab-gpu-offload/SKILL.md`), isolating parallel runs with global `--config <scratch>`
  and verifying `colab sessions` returns `0` after teardown.

### Machine limits (repeat them in every brief)
- At most **two `build_structures.py`** at once (count distinct `--theatre` values, not processes — each
  build has worker children), `--workers 2`, ≤ 16–24 GiB RSS cap.
- At most **one `check_structures.py --registry`** at once (12–21 GB RAM).
- When using a secondary remote build host for structure regions, keep each build ≤ 16 GiB RSS, run on
  distinct regions only, push lane branches with `GIT_LFS_SKIP_PUSH=1`, and always run bundle installation
  and registry cross-checks on the primary workstation. Cross-host builds can differ in ~1 in 300,000
  floating-point box fits; canonical whole-building IDs and `SourcePinFingerprint` remain compatible across hosts.
- GPU work through `flock /tmp/iron-skies-gpu.lock`, one windowed Godot run at a time; Blender one at a
  time (`flock /tmp/iron-skies-blender.lock`); check `free -g` first. A time limit goes behind the lock:
  `flock -w 1800 <lock> timeout 300 <cmd>`; in front it also counts the wait for the other session.
- Remote Colab runs (`tools/colab/`) use separate per-job `--config` files under
  `~/.cache/iron-skies/colab/sessions/`, never upload `reference-photos/` or `game/assets/terrain/*-1944/`,
  and never leave active VMs behind (`colab sessions`).
- **Never invoke `godot` bare**: run through `tools/run_gates.sh`, or with an absolute
  `XDG_DATA_HOME="$PWD/build/gates/xdg"` or `XDG_DATA_HOME="$HOME/.cache/iron-skies/<lane>/xdg"`.
- Durable files live under `~/.cache/iron-skies/` (briefs, logs, backups, scripts); `/tmp` and the
  session scratchpad are lost on reboot — long-running scripts must be resumable from `~/.cache/iron-skies/`.

### Briefs
Follow [Writing a brief](#writing-a-brief). Before writing type or region specifics, grep `AGENTS.md` and
the playbook for rules that apply and keep the brief consistent with them — workers treat the brief as
authoritative and will rewrite a rule the brief contradicts; a rule that looks wrong goes to the owner.
Never instruct a worker to open images larger than 1200 px (downscale or crop first). Every brief carries
the "Do not modify" list of other running lanes, the machine limits, the privacy rule and the report format.
Save briefs to `~/.cache/iron-skies/orchestration/briefs/<lane>.md` before launching.

### Review and merge
Follow [Evaluation](#evaluation): re-run the gates yourself, look at every image the worker produced
(downscaled), read the shared-code diff, and never merge on the report alone. Landmark lanes get a
real-scale render review **every round**. `git diff main...HEAD -- AGENTS.md docs/*playbook*.md` must
show no rule edits you did not ask for.

**Structures region merge routine** (spec 0010):
1. In the lane worktree: `git merge main`; resolve the usual conflicts by keeping both sides — the
   `regions` list in `theatres/structures-regions.toml` is the union (main's order first, the lane's new
   regions appended), spec 0010 table rows and changelog lines both stay, test classes both stay,
   `precincts.tres` both sides sorted. Check `git diff --name-only --diff-filter=U` is empty before any test.
2. `tools/run_gates.sh --only build,unittest,python,licenses`.
3. If main's structure code changed since the lane built, rebuild the lane's bundles with `--force` in its worktree first.
4. Install the lane's packs into the main checkout: **move** the old target to
   `~/.cache/iron-skies/backup/<timestamp>/`, then `cp -a --reflink=auto` the new one.
5. One registry cross-check (`check_structures.py <manifest> --registry theatres/structures-regions.toml`):
   0 duplicate object ids, else rebuild the later side with the earlier owner installed.
6. Push the branch, open a pull request (`gh pr create`); nobody pushes to `main` directly. Check
   `git fetch origin` and `git rev-list --count HEAD..origin/main` is `0`, then merge in a **standalone
   command** with the literal 40-character commit SHA written out:
   `gh pr merge <n> --merge --match-head-commit <40-hex-sha>` (never `$SHA`, `$(git rev-parse HEAD)`, or
   chained after `git push` / `gh pr create` / `run_gates.sh`).

### After every push
`ci.yml` is `workflow_dispatch`-only while conserving GitHub Actions minutes; the local
`tools/run_gates.sh` run on the merged tree is the authoritative merge gate. Trigger CI manually before a
release or when asked (`gh workflow run ci.yml --ref main`). Tests that need local-only content
(ADR-0013 packs, LFS models) must skip cleanly when it is absent.

### Reporting to the owner
Lead with the outcome and the decision needed, then the evidence (numbers, images looked at). Say plainly
when something failed, was skipped or is still running; never claim a gate passed that did not run. When
a worker's work is not accepted, give the verdict and the concrete defects.

### Persisting knowledge
Method and progress belong in the repo, not in a chat: specs keep their status table and changelog
current, playbooks and L2 wiki pages gain every new pitfall, and `tools/workflow/lessons.toml` tracks
repeatable workflow guards.

## Roles

| Role | Who | Does | Does not |
| --- | --- | --- | --- |
| **Owner** | the human | sets priorities, approves outward-facing steps (content uploads, releases, licence decisions), may start workers in their own sessions | — |
| **Orchestrator** | one session the owner names (any capable model) | picks the next work, writes briefs and specs, launches and watches workers, **evaluates** their branches, writes rework briefs, does small fixes, ticks specs, opens & merges green PRs, cleans worktrees | trusting a worker's report without re-checking it |
| **Worker** | a model in a CLI or subagent | implements one brief in one worktree on one feature branch, commits per step, writes a report | push, merge, switch branches, touch `main`, publish anything |
| **Arbiter** | a high-reasoning model, read-only | decides a stuck question (see [Escalation](#escalation)) | implementation |

## Worker pool

Workers run headless from a CLI or subagent in an isolated git worktree.

| Tier | Role / Profile | Best used for | Constraints |
| --- | --- | --- | --- |
| **L — Local LLM** | Local OpenAI-compatible inference server (`opencode`) | Engine-free C# (`src/IronSkies.FlightModel`), tests, docs, tooling with a crisp spec | Check vision support before assigning visual tasks; downscale images `<= 1200 px` |
| **C — Cloud Flash** | Fast cloud coding/pipeline model (`opencode`) | Long tool-heavy pipelines (structures regions, aircraft pipelines, packaging) | Always verify reported gate numbers and inspect renders directly |
| **G — Antigravity / Gemini** | `agy` CLI or native subagents | Visual reviews, multi-subsystem feature lanes, cross-file refactors | Monitor `agy usage`; keep image inputs `<= 1200 px` |
| **P / P+ — Frontier Reasoning** | Claude Code or Copilot CLI (`--deny-tool` on push/merge/release) | 3D cockpit geometry, spatial alignment, flagship landmarks, deep physics audits, escalation after 2 failed rounds | Higher quota/credit cost; cap credits when using Copilot CLI |
| **A — Arbiter** | High-reasoning read-only session | Settling a stuck architectural or reference disagreement with explicit options and evidence | Read-only; no edits |

## Routing

1. **Code with a crisp spec** (flight model, AI, net, tests, small tools) → **L** or **G**.
2. **Long, tool-heavy pipelines** (structures regions, aircraft roster entries, content packing) → **C** or **G**.
3. **Needs judgement on images** (masks, overlays, snapshots) → vision-capable **G / C / P**; the
   orchestrator **always** inspects the images itself during evaluation.
4. **Detailed 3D art (cockpits, gunsights, flagship landmarks) and hard physics/reasoning** → **P / P+**.
5. **Second failed review round** on the same defect → escalate to **P / P+** with review history attached,
   or have the orchestrator fix small defects directly.
6. **A decision nobody can settle** → **A**, once, with a written question.

## Lanes and conflicts

At most **one worker per lane**, and lanes must not share files. Every brief carries a
**"Do not modify"** list naming what other running lanes own. Typical lanes:

| Lane | Owns | Heavy resources |
| --- | --- | --- |
| Structures region (spec 0010) | `theatres/<region>/`, `tools/mapgen/*` rules, `docs/media/structures/`, spec 0010 row | `build_structures.py` (≤ 2 concurrent, ≤ 24 GiB RSS) |
| Aircraft roster entry (spec 0011) | `art/aircraft/<id>/`, `tools/blender/build_<id>.py`, `game/assets/aircraft/<id>/`, spec 0011 row | Blender (one at a time, `--threads 6`), Godot snapshots (GPU lock) |
| Flight-model systems | `src/IronSkies.FlightModel/**`, tests | CPU only |
| AI / missions | `src/IronSkies.FlightModel/Ai/`, mission wiring in `game/scripts/Main*.cs` | headless Godot |
| Content tooling (ADR-0013 / ADR-0028) | `tools/package_terrain.py`, `tools/build_pck_packs.py`, `tools/publish_*.sh` | disk (~10 GB per dry run), I/O |

Shared files (`game/scripts/AircraftVisual*.cs`, `Gallery.cs`, `export_presets.cfg`, the spec index)
are touched by several lanes in small, additive hunks; the orchestrator resolves those at merge time.

Machine rules (repeat in every brief): check `free -g` before Blender/Godot/builds; GPU work through
`flock -w 1800 /tmp/iron-skies-gpu.lock timeout 300 <cmd>` after `pgrep -fa '^godot '`; scratch only in `~/.cache/iron-skies/<lane>/`;
terrain sets are read-only symlinks; no `/tmp` for big files.

## Launching a worker

Create an isolated worktree per lane (`tools/new_worktree.sh` symlinks terrain sets, git-ignored
region data, `game/.godot`, `reference-photos`, and creates `~/.cache/iron-skies/<lane>/`):

```bash
tools/new_worktree.sh <lane> feature/<spec>-<topic>
# structures lanes rebuilding an existing region: add --local-region <region-id>
# lanes that never look at reference photos: add --no-photos
# a worktree that something else made (desktop app): run `tools/new_worktree.sh --here` in it
```

Launch workers with `python3 tools/workflow/jobs.py start <lane> -- <cmd>` and wait via
`jobs.py wait <lane>`. For CLI workers that support tool deny-lists (such as Copilot CLI), deny
`git push`, `git merge`, `git switch`, `git checkout main`, `gh release`, and `gh pr`.

If the orchestrator's session restarts, running jobs remain listed by `tools/workflow/jobs.py status`;
discover unmanaged processes with `pgrep -fa '^agy |^opencode run|^copilot '` and `jobs.py adopt` them.

## Writing a brief

A brief is the worker's whole context. Sections, in order:

1. **Where you are**: branch, worktree, read-only symlinks, what to read first (`AGENTS.md`,
   playbook, spec row, worked examples), and the matching L2 wiki pages returned by
   `python3 tools/wiki_for_paths.py <files...>` (always include `docs/wiki/owner-preferences.md`).
2. **Review gates the orchestrator will check** — stated as checks the worker can run itself.
3. **Specifics**: the type/region/feature, published data to cite, sources and licences.
4. **Do not modify**: files owned by other running lanes.
5. **Resource rules** (above) and the **image rule**: never open an image larger than 1200 px
   or ~1 MB; downscale or crop first.
6. **Rules**: commit as you go (one topic per commit, numbers in the body, the worker's
   `Co-Authored-By` trailer), no push/merge/branch switch, no uploads, wait for background jobs,
   leave nothing running.
7. **Report**: per step `file:line`, measured numbers, what was looked at, what is unsure.

A **rework brief** lists each defect with the evidence (image, number, `file:line`), says what to
keep, and is concatenated with the original brief. Work goes on in new commits on top.

## Evaluation

The orchestrator never merges on the report alone. Per branch:

1. `git log main..HEAD`, `git diff --stat main...HEAD`; merge `origin/main` into the branch and
   verify `git diff --name-only --diff-filter=U` is empty before running any test.
2. **Run `tools/run_gates.sh --changed origin/main`** (or full `tools/run_gates.sh` for flight model,
   aircraft data, `Main*.cs`, multiplayer, obstacles/destruction, or releases).
   `run_gates.sh` automates conflict checks, `dotnet build`, conditional `godot --headless --import`,
   parallel `.NET` / Python / license / docs / file-size / takeoff / mission / formation / strike /
   gunner / destruction / net / allocation gates under an isolated absolute
   `XDG_DATA_HOME=$ROOT/build/gates/xdg`, writing logs to `build/gates/<timestamp>/`.
3. **Look** at the evidence: masks-on-source and overlays regenerated from the branch's final
   blueprint on every review round, snapshots and zoomed crops, review screenshots, generated docs.
   Downscale first (`<= 1200 px`).
4. **Read the diff** of shared code for correctness: determinism, zero allocations, defaults-off,
   physical plausibility, licensing (ADR-0015), security (no secrets, safe extraction).
5. **Verdict**:
   - **accept** → tick the spec row, changelog line, apply any **Wiki delta**, push the branch, open
     the PR, check `behind=0`, and merge it in a **standalone command** with the literal 40-hex SHA
     (`gh pr merge <n> --merge --match-head-commit <40-hex-sha>`). GitHub deletes merged PR head
     branches automatically, so do not run `git push origin --delete` afterwards. Then in the main
     checkout run `git fetch origin`, `git pull --ff-only`, and `git lfs pull` as separate checked steps
     (never overlapping a `git fetch` in another worktree) and verify `HEAD == origin/main` before
     `dotnet build game/IronSkies.Game.csproj` and
     `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import` whenever
     `python3 tools/workflow/status.py --check-imports` fails or any assets/`.import`/shaders changed
     (reverting stray `game/assets/terrain` and `game/default_bus_layout.tres`; clear
     `game/.godot/imported/volumetric_clouds_*.{res,md5}` first when a `.glslinc` changed), confirm
     `python3 tools/workflow/status.py` reports a fresh build and import cache, and clean up with
     `git worktree remove` before `git branch -d` plus `git fetch --prune`.
   - **fix** small defects directly (orchestrator commit with numbers in the body);
   - **rework** with a rework brief (same worker, or escalate per [Routing](#routing));
   - **drop** if unusable — tell the owner first.

## Escalation

- Same defect after **two** rework rounds → escalate to tier **P / P+**, or the orchestrator fixes it.
- Worker crash (context/image/request size) → resume brief: inspect `git status`, commit what
  is sound, continue; never restart from scratch over uncommitted work.
- **Arbiter** (tier A) only for a decision: two credible options and evidence that does not settle it.
  Write the question with options, evidence, and decision needed; no edits. Record the answer in the
  spec's "Risks and decisions".
- Licence questions, uploads, releases, destructive or production-affecting steps → the owner.

## Machine setup (what a restart needs)

Credentials live in each tool's own local config and are never copied into the repository.

| Piece | Where / how | Check after a reboot |
| --- | --- | --- |
| Main checkout | `<repo-root>/iron-skies` (branch `main`) | `git status` clean |
| Worker worktrees | `<repo-root>/iron-skies-wt/<lane>` (created via `tools/new_worktree.sh`) | `git worktree list` |
| Generated content | `game/assets/terrain/<region>/…` in the main checkout (not in git; ADR-0013) | `python3 tools/check_structures.py --digest game/assets/terrain/<region>/structures/manifest.json` |
| Durable orchestration files | `~/.cache/iron-skies/orchestration/briefs/` and `…/logs/` | `ls ~/.cache/iron-skies/orchestration/briefs` |
| Worker scratch & backups | `~/.cache/iron-skies/<lane>/`, `~/.cache/iron-skies/backup/` | — |
| GitHub CLI | `gh auth status` (push, PRs, releases) | `gh auth status` |
| GPU & Blender locks | `flock /tmp/iron-skies-gpu.lock`, `flock /tmp/iron-skies-blender.lock` | — |
| Godot / Blender / .NET | `godot` 4.7.2 .NET, `blender` 4.5, `dotnet` 10 on `PATH` | `godot --version; blender --version \| head -1; dotnet --version` |

## Resume after a restart

1. Check the setup table above. `pgrep -fa '^agy |^opencode run|^copilot '` must be empty after a reboot.
2. Run `python3 tools/workflow/status.py --remote` to list worktrees, unmerged branches, open PRs, and lost jobs.
3. For each active lane worktree: inspect `git log --oneline main..HEAD` and `git status --short`. Keep
   uncommitted changes from interrupted workers and resume with the saved brief from
   `~/.cache/iron-skies/orchestration/briefs/`.
4. Finished lanes: evaluate per [Evaluation](#evaluation), open & merge PR, then remove the worktree.

## Lanes in flight (resume point)

**The live list is `python3 tools/workflow/status.py --remote`** (jobs, worktrees, unmerged branches, pull
requests). Do not maintain a manual lane table in this file; historical lane outcomes live in git history
and each feature's numbered spec under [`docs/specs/`](specs/README.md).
