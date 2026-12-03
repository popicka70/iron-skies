# Agent orchestration

How parallel work is split between one **orchestrator** and several **worker** models, which
worker gets which task, how workers are launched and isolated, and how their output is
evaluated before it reaches `main`. Workers follow [`../AGENTS.md`](../AGENTS.md), the active
spec and the playbooks; this document is for the orchestrator (and for a human starting a
worker by hand).

## Roles

| Role | Who | Does | Does not |
| --- | --- | --- | --- |
| **Owner** | the human | sets priorities, approves outward-facing steps (content uploads, releases, licence decisions), may start workers in their own sessions | — |
| **Orchestrator** | Claude Opus in Claude Code | picks the next work, writes briefs and specs, launches and watches workers, **evaluates** their branches, writes rework briefs, does small fixes, ticks specs, merges with `--no-ff`, watches CI, cleans worktrees | the bulk implementation; trusting a worker's report without re-checking it |
| **Worker** | a model in a CLI (below) | implements one brief in one worktree on one feature branch, commits per step, writes a report | push, merge, switch branches, touch `main`, publish anything |
| **Arbiter** | an expensive model, read-only | decides a stuck question (see [Escalation](#escalation)) | implementation |

## Worker pool

All workers run headless from a CLI in a git worktree. Cost and capability as observed in this
project (2026-12); re-rate when a model surprises in either direction.

| Tier | CLI and model id | Cost | Strengths seen | Weaknesses seen | Use for |
| --- | --- | --- | --- | --- | --- |
| **L — local** | `opencode run -m atomik/ernie-5.5-flash-exl3` (served by the LAN host `atomik:9000`; other local models there: `glm-5.3-flash-exl3`, `qwen3.8-27b`, `minimax-m3.1-flash-exl3`) | free | clean, well-scoped C# changes with tests (spec 0012 flight-model realism: five steps, defaults-off discipline, docs in step) | **no image input** (cannot look at renders, masks or screenshots — it checks them by statistics); the host serves two sessions | engine-free code (`src/IronSkies.FlightModel`), tests, docs, tooling with a crisp spec — **first choice for code** |
| **C — cloud flash** | `opencode run -m ollama-cloud/deepseek-v4.1-flash` (alternatives: `ollama-cloud/glm-5.3-flash`, `ollama-cloud/kimi-k2.7-code`; harder: `ollama-cloud/deepseek-v4-pro`) | low | long autonomous pipelines (structures regions R01–R10, aircraft P-47…B-26B), follows playbooks, runs builds for hours | over-claims in reports; misses visual defects (masks, paint, glazing) until shown; dismissed a good drawing; **session dies on images > ~1,700 px** | world-structures regions, aircraft art/FDM pipelines, packaging tooling — **first choice for long pipelines** |
| **P — Copilot, code** | `copilot -p … --model mai-code-2` (lighter: `mai-code-2-flash`; alternatives `gpt-5.3-codex`, `gpt-6.2-sol`) | Copilot credits | well-specified code and data at ~¼ of Sol's cost (takeoff determinism, formation gates, B-17G CoG fix) | failed a hard physics bug twice with threshold hacks; landmark art is massing-level (London: LOD0 4.5k–23k tris, far review shots) | a task a tier-L/C worker failed **twice** in review, or one that needs careful reasoning from the start (net protocol, determinism, numerical methods) |
| **P+ — Copilot, Sol** | `copilot -p … --model gpt-6.2-sol` | ~3–4× MAI Code 2 per task | **showpiece art and hard reasoning**: Paris authored landmarks (7, LOD0 38k–107k, accepted first pass twice), the gear-physics root cause in 21 min after two failed MAI rounds | cost (Paris 963 credits, gear 398); ran a structures build next to another (enforce the one-build rule in the brief) |
| **A — arbiter** | `copilot -p … --model gpt-6.2-astra` | **expensive** (draws credits fast) | — | — | **decisions only**, read-only, time-boxed, when tiers L/C/P and the orchestrator disagree or are stuck (see Escalation) |

The owner may also run a worker in a separate interactive session (for example spec 0013 in
Copilot). Treat it like any other lane: it gets a branch, a spec and an orchestrator review.

## Routing

1. **Code with a crisp spec** (flight model, AI, net, tests, small tools) → **L**.
2. **Long, tool-heavy pipelines** (structures regions, aircraft roster entries, content packing)
   → **C** (`deepseek-v4.1-flash`).
3. **Needs judgement on images** (masks, overlays, snapshots) → C or P, never L alone (tier L has no
   image input); the orchestrator **always** looks at the images itself during evaluation and, when an
   L worker produces images, writes exact camera framings into the brief and reviews them itself.
4. **Detailed art (landmarks, showpiece models) and hard physics/reasoning** → **P+ Sol** directly.
5. **Second failed review round** on the same defect → re-run the rework on **P** (`mai-code-2`), or **P+ Sol** if P already failed it,
   with the review history attached, or the orchestrator fixes it directly if it is small
   (< ~1 h, a few files: the C-47 paint, the B-26B nose).
6. **A decision nobody can settle** → **A**, once, with a written question.

## Lanes and conflicts

At most **one worker per lane**, and lanes must not share files. Every brief carries a
**"Do not modify"** list naming what other running lanes own. Typical lanes:

| Lane | Owns | Heavy resources |
| --- | --- | --- |
| Structures region (spec 0010) | `theatres/<region>/`, `tools/mapgen/*` rules, `docs/media/structures/`, spec 0010 row | `build_structures.py` (one at a time on the machine, ≤ 24 GiB RSS, hours) |
| Aircraft roster entry (spec 0011) | `art/aircraft/<id>/`, `tools/blender/build_<id>.py`, `game/assets/aircraft/<id>/`, spec 0011 row | Blender (one at a time, `--threads 6`), Godot snapshots (GPU lock) |
| Flight-model systems (0012, S1–S6) | `src/IronSkies.FlightModel/**`, tests | CPU only |
| AI / missions (0013) | `src/IronSkies.FlightModel/Ai/`, mission wiring in `game/scripts/Main.cs` | headless Godot |
| Content tooling (ADR-0013) | `tools/package_terrain.py`, `tools/fetch_*.py`, `tools/publish_content.sh` | disk (~10 GB per dry run), I/O |

Shared files (`game/scripts/AircraftVisual.cs`, `Gallery.cs`, `DamageDecals.cs`,
`export_presets.cfg`, the spec index) are touched by several lanes in small, additive hunks;
the orchestrator resolves those at merge time.

Machine rules (the briefs repeat them): check `free -g` before Blender/Godot/builds; GPU work
through `flock /tmp/iron-skies-gpu.lock` after `pgrep -fa "godot.*europe-1944"`; scratch only in
`~/.cache/iron-skies/<lane>/`; terrain sets are read-only symlinks; no `/tmp` for big files.

## Launching a worker

Worktree (once per lane):

```bash
M=/home/pavel/GitHub/iron-skies; W=/home/pavel/GitHub/iron-skies-wt/<lane>
git -C $M worktree add -q -b feature/<spec>-<topic> $W main
(cd $W/game/assets/terrain && for d in $M/game/assets/terrain/*/; do n=$(basename $d); [ -e "$n" ] || ln -s "$d" "$n"; done)
ln -s $M/reference-photos $W/reference-photos     # aircraft lanes
cp -a $M/game/.godot $W/game/                     # anything that runs Godot
mkdir -p ~/.cache/iron-skies/<lane>
```

Worker command (background, log to the orchestrator's scratch dir):

```bash
# tier L / C (opencode)
cd $W && opencode run -m atomik/ernie-5.5-flash-exl3 --auto --title <lane> -f brief.md \
  "Implement the attached brief exactly. …" > $LOG 2>&1
# tier P (Copilot CLI): credits capped, scratch dir allowed, push/merge/release denied
copilot -C $W -p "$(cat brief.md)" --model mai-code-2 --allow-all-tools \
  --deny-tool='shell(git push)' --deny-tool='shell(git merge)' \
  --deny-tool='shell(git switch)' --deny-tool='shell(git checkout main)' \
  --deny-tool='shell(gh release)' --deny-tool='shell(gh pr)' \
  --add-dir ~/.cache/iron-skies/<lane> --no-ask-user --max-ai-credits <n> \
  --share $SCRATCH/<lane>-session.md --usage-output-file $SCRATCH/<lane>-usage.json > $LOG 2>&1
# tier A (arbiter): no --allow-all-tools, so non-interactive mode denies every write and
# shell request that is not read-only; small credit cap
copilot -C $W -p "$(cat question.md)" --model gpt-6.2-astra --no-ask-user \
  --max-ai-credits <small> --usage-output-file $SCRATCH/arbiter-usage.json > $LOG 2>&1
```

Deny rules win over `--allow-all-tools`, so the Copilot tiers cannot push or merge even if a
brief is misread; opencode workers rely on the brief, and the orchestrator checks
`git log origin/<branch>` and `main` after every run.

If the orchestrator's session restarts, running workers keep going but are no longer tracked:
find them with `pgrep -fa "opencode run|copilot -p"` and re-attach a waiter
(`tail --pid=<pid> -f /dev/null`) so their exit is noticed.

## Writing a brief

A brief is the worker's whole context. Sections, in order:

1. **Where you are**: branch, worktree, read-only symlinks, what to read first (AGENTS.md,
   playbook, spec row, worked examples with `git log` commands).
2. **Review gates the orchestrator will check** — stated as checks the worker can run itself.
3. **Specifics**: the type/region/feature, published data to cite, sources and licences.
4. **Do not modify**: files owned by other running lanes.
5. **Resource rules** (above) and the **image rule**: never open an image larger than 1200 px
   or ~1 MB; downscale or crop first.
6. **Rules**: commit as you go (one topic per commit, numbers in the body, the worker's
   `Co-Authored-By` trailer), no push/merge/branch switch, no uploads, wait for background jobs,
   leave nothing running.
7. **Report**: per step `file:line`, measured numbers, what was looked at, what is unsure.

A **rework brief** lists each defect with the evidence (image, number, file:line), says what to
keep, and is concatenated with the original brief. Work goes on in new commits on top.

## Evaluation

The orchestrator never merges on the report alone. Per branch:

1. `git log main..HEAD`, `git diff --stat main...HEAD`; is the branch on current `main`, does it
   merge cleanly (`git merge-tree --write-tree main HEAD`)?
2. **Re-run the numbers** that gate the work, in the worktree: `dotnet build && dotnet test`,
   `python3 -m unittest discover -s tests/python`, `check_licenses.py`, plus the lane's own gate
   (blueprint score, takeoff tests, structures checker + digest, dry-run byte comparison).
   Compare with `main` where behaviour must not change (golden takeoffs; run the same test
   twice if a result looks flaky — the Ju 88 takeoff is).
3. **Look** at the evidence: masks-on-source and overlays **regenerated from the branch's final
   blueprint on every review round, not only the first** (a dimension or extension line touching
   the outline seals a region into the mask — the B-17G dorsal-fillet wedge and squared fin cap, the
   B-26B fin corners — and the model then matches the leak with a good-looking IoU), snapshots and zoomed crops (both
   sides, top, rear, bottom), review screenshots, generated docs. Downscale first.
4. **Read the diff** of shared code for correctness: determinism, allocations, defaults-off,
   physical plausibility, security (no secrets, safe extraction), absent key = unchanged output.
5. **Verdict**:
   - **accept** → tick the spec row, changelog line, merge `--no-ff`, push, watch CI
     (`gh run list --commit <sha>` → `gh run watch <id> --exit-status`), clean the worktree;
   - **fix** small defects directly (orchestrator commit with numbers in the body);
   - **rework** with a rework brief (same worker, or escalate per Routing);
   - **drop** if unusable — tell the owner first.
   Tell the owner the verdict before changing a branch the owner started.

Failure patterns seen so far, worth checking every time: dimension/extension lines leaking into a
flood-filled mask; typed polygons instead of the
drawing's lines; masks without nacelles or reversed nose-to-tail; a good drawing dismissed for
a worse one; drawings in ground attitude lofted as level; flat boxes stacked on curved
surfaces; noisy traced profiles lofted into washboards; markings outside the painted view or
clipped at the shoulder; soft gear; new behaviour switched on by a non-zero default; reports
that claim a gate passed when it did not run.

## Escalation

- Same defect after **two** rework rounds → tier P, or the orchestrator fixes it.
- Worker crash (context/image/request size) → resume brief: inspect `git status`, commit what
  is sound, continue; never restart from scratch over uncommitted work.
- **Arbiter** (tier A) only for a decision: two credible options and evidence that does not
  settle it (e.g. which drawing is authoritative when two PD sources disagree by metres, or
  whether a physics change is plausible). Write the question with the options, the evidence and
  the decision needed; ask for a short answer with reasons; no edits. Record the answer in the
  spec's "Risks and decisions".
- Licence questions, uploads, releases, destructive or production-affecting steps → the owner.

## Machine setup (what a restart needs)

Nothing below is secret; credentials live in each tool's own config and are never copied into the
repo.

| Piece | Where / how | Check after a reboot |
| --- | --- | --- |
| Main checkout | `/home/pavel/GitHub/iron-skies` (branch `main`) | `git status` clean |
| Worker worktrees | `/home/pavel/GitHub/iron-skies-wt/<lane>` (one per lane, see below) | `git worktree list` |
| Generated content | `game/assets/terrain/<region>/…` in the main checkout (not in git; ADR-0013) | `python3 tools/check_structures.py --digest game/assets/terrain/<region>/structures/manifest.json` |
| Durable orchestration files | `~/.cache/iron-skies/orchestration/briefs/` (every brief) and `…/logs/` (worker logs, Copilot usage/session exports). The orchestrator's live scratchpad under `/tmp` is lost on reboot — briefs are copied here | `ls ~/.cache/iron-skies/orchestration/briefs` |
| Worker scratch | `~/.cache/iron-skies/<lane>/`; structures tile cache `~/.cache/iron-skies/tiles/<region>`; backups of replaced bundles `~/.cache/iron-skies/backup/` | — |
| opencode (tiers L/C) | `/usr/local/bin/opencode`; providers in `~/.config/opencode/opencode.jsonc`: `atomik` (LAN host `http://atomik:9000/v1`, local models) and `ollama-cloud` | `opencode models \| grep -E "atomik/ernie-5.5\|ollama-cloud/deepseek-v4.1-flash"`; `curl -s http://atomik:9000/v1/models` |
| Copilot CLI (tiers P/A) | `/usr/local/bin/copilot`, logged in (`copilot login`); sessions in `~/.copilot/session-state/<id>/` (resumable with `--resume=<id>`) | `copilot --version` |
| GitHub | `gh auth status` (push, CI watch, releases) | `gh auth status` |
| GPU lock | `flock /tmp/iron-skies-gpu.lock <cmd>` (file is recreated on demand) | — |
| Godot / Blender / .NET | `godot` 4.7.2 .NET, `blender` 4.5, `dotnet` 10 on `PATH` | `godot --version; blender --version \| head -1; dotnet --version` |

New worktree for a lane (terrain sets are symlinks into the main checkout; a lane that rebuilds an
existing region's structures gets a **local copy** of that one region's `structures/` instead):

```bash
M=/home/pavel/GitHub/iron-skies; W=/home/pavel/GitHub/iron-skies-wt/<lane>
git -C $M worktree add -q -b <branch> $W main
(cd $W/game/assets/terrain && for d in $M/game/assets/terrain/*/; do n=$(basename $d); [ -e "$n" ] || ln -s "$d" "$n"; done)
cp -a $M/game/.godot $W/game/; ln -s $M/reference-photos $W/reference-photos; mkdir -p ~/.cache/iron-skies/<lane>
```

## Resume after a restart

1. Check the setup table above. `pgrep -fa "opencode run|copilot "` must be empty after a reboot.
2. For each lane below: `git -C <worktree> log --oneline main..HEAD` and `git -C <worktree> status
   --short`. Uncommitted changes of an interrupted worker are **kept** — the resume brief tells the
   worker to inspect them, commit what is sound and continue (never restart over uncommitted work).
3. Relaunch an interrupted lane with its brief from `~/.cache/iron-skies/orchestration/briefs/` plus a
   short resume note ("your previous session was interrupted by a reboot; inspect `git status`/`git log
   main..HEAD`, commit what is sound, continue the brief"). Copilot lanes can instead be resumed in their
   own session: `copilot --resume=<id> -C <worktree> -p "<resume note>" --model <model> …` with the
   same deny rules and credit cap as in [Launching a worker](#launching-a-worker).
4. Finished lanes: review per [Evaluation](#evaluation), merge, then remove the worktree.

## Lanes in flight (resume point, updated 2026-12-03 afternoon)

Relaunched after the reboot; logs in `~/.cache/iron-skies/orchestration/logs/<lane>-r*.log`.

| Lane | Worktree / branch | Model | Brief (full = rework + original) | Round in flight |
| --- | --- | --- | --- | --- |
| A-20G Havoc | `iron-skies-wt/a20g` / `feature/0011-a20g` (round-2 head `4ab4b23`) | C deepseek | `a20g-rework3-full.md` | **round 3**: prop-disc exclusion band in the plan score (top 0.924 → gate 0.93; side 0.934 passes), visual origin moved to the CoG (+0.835 m, re-seat gear), height 5.74 vs 5.36 m, bottom view. At merge: renumber its playbook lesson after main's. |
| S5b stores in the game | `iron-skies-wt/s5b` / `feature/0011-s5b-stores-game` (round-2 head `21286cc`) | C deepseek (vision) | `s5b-rework3-full.md` | **round 3, visuals only** (functionally accepted): bombs visible in release/falling shots, detonation = short flash + dust/smoke column sized to a 500 lb GP (not an opaque 60 m dome), aftermath smoke + readable trucks. Escalate to P+ Sol if it fails again. |
| S2a defensive gunners | `iron-skies-wt/s2a` / `feature/0011-s2a-gunners` (round-1 head `e670700`) | L ernie | `s2a-rework-full.md` | **round 2, calibration**: hits per 1,000 rounds to published WWII flexible-gunnery rates (was 100 % on some mounts); tail turret must fire at the 6 o'clock-high attack. |
| Spec 0012 data pass | `iron-skies-wt/fm-data` / `feature/0012-data-pass` | L ernie | `fm-data-rework-full.md` | **round 2**: orchestrator merged main (gear fix + weather); 3 tests failed after the merge (Fw 190/P-51D full-throttle roll, Bf 109 `hasTorque`). Diagnose per effect, re-measure all numbers on the new gear, try torque/gyro on Spitfire/Typhoon. |

| Bomber takeoffs | `iron-skies-wt/takeoffs` / `feature/0011-bomber-takeoffs` | P `mai-code-2` (cap 300) | `takeoffs.md` | He 111 takeoff fix (thrust/power, ~42 m/s in 45 s) + B-25J column 5 against a published run |
| Water and rivers (new spec 0014) | `iron-skies-wt/water` / `feature/water-rivers` | P+ Sol (cap 1200) | `water-rivers.md` | owner: rivers are disconnected pieces, misplaced, rough; water planes cut across land at Szczecin/Wrocław. OSM waterways + riverbanks, connected, smoothed, downhill surface profile |
| London detail pass | `iron-skies-wt/london-detail` / `feature/0010-london-detail` (local copy of `england-southeast-1944/structures`) | P+ Sol (cap 1000) | `london-detail.md` | **paused** by the orchestrator to limit sessions (one Sol lane at a time); resume after the water lane with `copilot --resume=0c8c6a50-c6e8-4f9e-aea9-c27dcab06374 -C <worktree> …`. Uncommitted: the old St Paul's build script deleted (being rewritten) |
| R19 east extension | `iron-skies-wt/r19-east` / `feature/0010-r19-east` (local copy of R19 `structures`) | C deepseek | `r19-east-full.md` | extend R19 east to the North Yorkshire coast (Whitby, Scarborough, Teesside) |

Queued after these (not started, in order): S2b gunners in the game (after S2a merges); London/Paris optional
landmarks; tier-A wave 2 fighters (Tempest V, Spitfire XIV, Fw 190 D-9, Bf 109 K-4 — cockpits); W2 bombers
Ju 52/3m, Bf 110 G-4, B-24J, Halifax; content release with the new regions (ADR-0013 incremental packs; the
first sharded upload is ~8 GiB once — needs owner approval).

**Owner requests, 2026-12-03 (on the list; order of the queue above unchanged):**
- **Vegetation / forests** — real forests over the whole theatre (OSM `landuse=forest`/`natural=wood` plus a
  land-cover fallback), GPU-instanced trees with near meshes, mid billboards and a far canopy layer on the terrain
  (today `OsmDetail.cs` scatters ≤ 1,500 trees per tile near the camera only). New spec.
- **Water surfaces and rivers** — started (spec 0014 lane above).
- **Photorealistic cockpits** — the current cockpits are generic. Per-type cockpits from manuals and reference
  photos (instrument layout, PBR wear, readable gauges driven by the sim), hero types first (Spitfire IX,
  Bf 109 G-6, P-51D, Fw 190 A-8), Sol for the art. New spec.
- **View range grows with altitude** — today the near terrain chunks end at 10 km (`TerrainWorld.NearRadiusMeters`)
  and the owner sees mountains only ~10 km away; wanted: 80–100 km distant mountains, simplified, at altitude
  (far terrain rings/clipmap from the 90/250/500 m sets, altitude-dependent radius and fog, horizon
  silhouettes). New spec.

Leftover worktrees safe to remove (merged): `iron-skies-wt/0013-formation-ai`,
`iron-skies-wt/fm-realism` (the owner's earlier sessions).
