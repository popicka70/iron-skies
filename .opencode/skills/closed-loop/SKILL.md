---
name: closed-loop
description: Improve something measurable in small steps while a referee tool builds, measures and keeps or reverts each step, without asking the owner between steps. Use for cockpit geometry defects, frame-time spikes, managed allocations, or any goal with a gate number, for one target or for a whole fleet with one agent per aircraft.
---

# Closed loop

You change files; `tools/workflow/loop.py` measures and decides. Do not judge your own step.

## One target

1. `python3 tools/workflow/loop.py list` shows the loops. For a new goal write
   `tools/workflow/loops/<name>.toml` first and merge it by itself: the referee does not let a loop
   change its own definition.
2. `tools/new_worktree.sh <lane> feature/<topic>`, then in the worktree:

   ```bash
   python3 tools/workflow/loop.py start cockpit-geometry --set aircraft=me262-a1a --set builder=me262
   ```

   DONE at the start means only that this metric is satisfied. Check that every object in the config was
   measured and look at the picture (step 4) before you report success; `cockpit-see-through` finds holes
   that `cockpit-geometry` does not, `cockpit-bar-ends` finds canopy bars that stop in the air, and
   `cockpit-sight-view` compares the gunsight with a photo.
3. Repeat until it prints DONE or STOP:
   - Take the largest cause from the last log. Make **one** small change for it.
   - `python3 tools/workflow/loop.py step -m "<what and why>"`. If a step takes minutes, run it with
     `python3 tools/workflow/jobs.py start <lane>-step -- python3 tools/workflow/loop.py step -m "..."`.
   - `KEEP`: it is committed. `REVERT`: it is undone and saved; try a different idea, not the same one
     with another number. A new `start` on the same branch moves the saved attempts and prints where they are.
     `PROBLEM` (exit 3): fix what it says; your work is still there.
4. **Look at the result.** A number can improve while the picture gets worse, and a new image metric can miss
   tone-mapped colours. Before trusting a new visual metric, show once that it fires on a known defect and matches
   the picture; for visual work capture before and after, and have an agent that did not write the change compare
   them with the reference without your conclusion (skills `aircraft-visual-review`, `photoreal-review`).
5. Run the gate, open the pull request with the table from `loop.py report`, merge when green.
6. A kept step that the reviewer rejects means a metric is missing. Record it:
   `python3 tools/workflow/retro.py note --lesson owner-finds-defect --what "..." --fix "metric for ..."`.

## A fleet

One worktree, branch and agent per target, started only for targets whose gate fails now (measure first,
old reports are often out of date). Blender and GPU steps queue behind their locks, so more than three
agents bring nothing. Each agent opens its own pull request; merge one at a time and re-run the gate on
the merged tree.
