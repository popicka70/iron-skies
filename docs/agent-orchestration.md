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

## Lanes in flight (resume point, updated 2026-12-03)

| Lane | Worktree / branch | Model | Brief(s) | State at the reboot request |
| --- | --- | --- | --- | --- |
| R16 Czechia + west Poland structures | `iron-skies-wt/r16` / `feature/0010-r16-czech-poland-west` | C `ollama-cloud/deepseek-v4.1-flash` | `r16.md` | building (may be split R16a/R16b); review per spec 0010 |
| A-20G Havoc rework (trace the AN 01-40AL-2 GA, gate 0.93) | `iron-skies-wt/a20g` / `feature/0011-a20g` (head `4ab4b23`, pushed) | C deepseek | `a20g-rework-full.md` | **round 2 finished, not merged.** Side 0.934 (passes), top 0.924 (the plan's prop/spinner disc seals the cowl mouth; erasing it breaks the fill). Next round (DeepSeek): (1) allow a documented **propeller-disc exclusion band** in the plan score — props are excluded from every other aircraft's masks, it is not a variant delta, record it in the playbook rule for `exclude_regions_m`; (2) **vertical CoG frame**: the model origin is on the thrust line but `engines[].positionM.z = −0.835` puts the sim CoG 0.835 m below it — move the visual origin to the CoG (shift +0.835 m, re-seat gear), the B-17G lesson in the vertical axis; (3) height 5.74 m drawn vs 5.36 m published — check the GA's own printed height and say which governs; (4) re-shoot the bottom view. At merge: do not merge main into the branch early; renumber its playbook lesson after main's (He 111 took 41). |
| S5b stores in the game, rework (player-path strike test, framed screenshots) | `iron-skies-wt/s5b` / `feature/0011-s5b-stores-game` (head `21286cc`, pushed) | L `atomik/ernie-5.5-flash-exl3` | `s5b-rework-full.md` | **round 2 finished, functionally accepted, visuals not**: the strike test now flies the real simulator, the HUD decrements (`STORES 1× 108 gal`), 3/3 hits, deterministic, 433 tests, all smoke tests unchanged. Visual defects (orchestrator review sheet `~/.cache/iron-skies/orchestration/s5b-review-sheet.jpg`): bombs not visible in `release.jpg`/`falling.jpg` (camera too far / wrong tick); detonation is an opaque ~60 m yellow dome (ERNIE enlarged it blind) — should be a short flash + dust/smoke plume sized to the bomb (500 lb GP: flash ~10–15 m, dust column tens of m); aftermath shows no smoke column, trucks tiny. **Next: a vision-capable worker (C DeepSeek or P+ Sol)** fixes the effect and re-frames the shots; then merge. |
| S2a defensive gunners (core + `gunners.json`) | `iron-skies-wt/s2a` / `feature/0011-s2a-gunners` (head `e670700`, pushed) | L ernie | `s2a.md` | **round 1 finished, not merged.** Architecture accepted: mounts as data for 6 bombers, threat-based targeting, iterative lead with drop, slew rates, arcs/occlusion, friendly-fire gate, crew damage, ammo, pooled zero-alloc projectiles, deterministic, server-owned (no wire change), 463 tests. **Calibration rejected:** (1) accuracy far too high — several mounts hit with 100 % of rounds (chin 118/118, 400/400 at 6 o'clock), 4.5–5.2k damage per pass; calibrate aim noise/dispersion/tracking error against published WWII bomber-gunner hit rates (8th AF / RAF operational-research figures: a few per cent of rounds or less — cite) and report hits per 1,000 rounds per skill; (2) **the tail turret fires 0 rounds at the 6 o'clock-high attack** it exists for — fix the tail arc/elevation limits or the scenario geometry. Next round: L ernie can do it (no images needed) or P `mai-code-2`. |
| Gear roll physics without per-aircraft thresholds (escalated) | `iron-skies-wt/takeoff-det` / `fix/ground-contact-tunnel` (head `37a210f`, pushed) | P `gpt-6.2-sol` (Copilot session `d80e9fdf-9a75-4a4c-a8e5-e8c759449dd6`) | `gear-physics.md` | **finished and accepted by the orchestrator, not yet merged.** Root cause: a 1 mm wheel overlap gave ~205 kN of damper force and the tyre law saturated at 0.33 m/s slip at any speed; replaced by unilateral terrain-normal suspension, progressive bump stop, combined-slip friction ellipse, sweep-based tunnel guard (no per-aircraft code; the threshold commit `e422971` is superseded). All 9 aircraft take off, 41 runs identical; the 6 pending data-pass fighters climb with torque/gyro. Takeoff distances change (Spitfire 832 → 686 m, P-51 808 → 707, Bf 109 → 805, Ju 88 1,170, Fw 190 1,154, P-47 1,170, Typhoon 880, B-26B 1,179, C-47 760; the old P-47/Fw 190/Typhoon numbers were not controlled takeoffs). **To do at merge:** merge main into the branch — conflicts in `AircraftSimulator.cs`, `GroundHandlingTests.cs`, specs 0011/0012 (main gained stores, Mach/buffet, weather, ground effect since its base `7318ac2`); keep both sides, rerun the full suite and every takeoff; update the `832 m` references in `AGENTS.md:125/203`, `docs/aircraft-playbook.md:22/495`, `docs/building.md:122` to the new Spitfire figure; then unblock the data pass. |
| Spec 0012 data pass (effects on for 9 aircraft) | `iron-skies-wt/fm-data` / `feature/0012-data-pass` | L ernie | `fm-data-pass.md` | **on hold until the gear fix is merged** (Sol showed the 6 fighters climb with this branch's torque/gyro data on the new gear model); then merge main in once and rework with numbers measured on current main |

Queued after these (not started): **London detail pass with Sol** (the MAI Code 2 models merged 6394202 are massing-level; raise St Paul's, Westminster, Tower Bridge to the Paris bar); S2b gunners in the game; R19 extension east to the North Yorkshire
coast; London/Paris optional landmarks; tier-A wave 2 fighters (Tempest V, Spitfire XIV, Fw 190 D-9,
Bf 109 K-4 — cockpits); W2 bombers Ju 52/3m, Bf 110 G-4, B-24J, Halifax; content release with the new
regions (ADR-0013 incremental packs; the first sharded upload is ~8 GiB once — needs owner approval).

Leftover worktrees safe to remove (merged): `iron-skies-wt/0013-formation-ai`,
`iron-skies-wt/fm-realism` (the owner's earlier sessions).
