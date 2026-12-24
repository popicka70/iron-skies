# Contributing to Iron Skies

Thanks for helping build this. The project is at M0, so the most valuable contributions
right now are the flight model, terrain pipeline research, and asset sourcing.

## Setup

```bash
git clone https://github.com/popicka70/iron-skies
cd iron-skies

dotnet test                 # simulation library (no Godot needed)
dotnet build game/IronSkies.Game.csproj

# To run the game, install a Godot 4.7 .NET build and either put it on PATH:
godot --path game
```

Requirements: .NET SDK 10, Python 3.11+ (tooling), a Godot 4.7 .NET build (running the
game only).

## Architecture rules

1. **The simulation core never references Godot.** `src/IronSkies.FlightModel` must
   build and test on a machine with no engine installed. Conversions live in
   `game/scripts/SimBridge.cs`.
2. **Determinism is a contract.** In the sim core:
   - no `System.Math` transcendentals (use `DeterministicMath`),
   - no `float`, no FMA contraction, no parallelism inside one aircraft's step,
   - deterministic iteration order (arrays, not dictionaries),
   - CI runs a bit-exact replay test on Linux and Windows.
3. **No allocations in `AircraftSimulator.Step`.**
4. **Fixed timestep.** Never use render delta inside the simulation.
5. **Data, not code.** Aircraft, weather and maps are files, not hardcoded branches.
6. **Every irreversible choice gets an ADR** in `docs/adr/`, dated, with alternatives
   and consequences.

## Specs, branches and AI agents

Active work is tracked as a living spec in [`docs/specs/`](docs/specs/README.md). Start
with [`AGENTS.md`](AGENTS.md): it defines the read order, the spec template, and the
required branch/commit workflow for AI sessions. Humans should follow the same shape.

- One spec per workstream (`docs/specs/NNNN-kebab-case.md`), updated in place.
- Work on `feature/<spec-number>-<short-step>`, never directly on `main`.
- Commit and push after each step; keep one logical change per commit.
- Update the spec’s checklist, acceptance notes and changelog in the same change.
- Every change goes through a pull request; direct pushes to `main` are rejected. Merge it with a merge
  commit once the local checks and CI are green.

## Pull requests

- Keep changes scoped; one logical change per PR.
- Add or update tests. Physics changes need a validation number, not just "feels right".
- Run `dotnet test` and `dotnet build game/IronSkies.Game.csproj` before opening.
- Describe *what* and *why*, and attach a screenshot for visual changes. Aircraft
  visual changes must show a gallery capture taken **after**
  `godot --headless --path game --import` — a plain run loads cached GLBs
  (`docs/adr/0009-aircraft-visual-review-loop.md`).
- Do not commit build output, `.godot/`, generated theatres or `world/`.
- Sign off that you have the right to contribute the code (MIT) and any assets (see below).

## Licences of contributions (ADR-0015)

- **Code** is contributed under the MIT licence (`LICENSE`): inbound = outbound.
- **Assets** (models, textures, sounds, UI art, and scripts that generate one specific asset) are
  protected project assets (`LICENSE-ASSETS.md`, rights holder Pavel Opička, GitHub `popicka70`). By
  contributing an asset you confirm it is your own work (or third-party material registered as below)
  and you grant the rights holder a perpetual, worldwide, royalty-free, irrevocable licence to use,
  modify, distribute and **relicense** it — including releasing it later under an open licence. You keep
  your copyright and the credit.
- **Documentation text** is contributed under CC BY 4.0.

## Assets

Every third-party asset needs an entry in `docs/assets-and-licensing.md` **in the same
PR**. Only CC0, CC BY, MIT/BSD/Apache, or public-domain material is accepted. Run
`python3 tools/check_licenses.py` locally.

## Commit messages

Short imperative subject, optional body explaining the why:

```
flight-model: add post-stall flat-plate blending

Matches published behaviour above 16° AoA and keeps CL finite at 90°.
Refs #12.
```

## Code style

- C#: four spaces, file-scoped namespaces, `_camelCase` private fields, nullable enabled,
  warnings are errors in the sim core.
- Python: PEP 8, type hints, `ruff` if available.
- GDScript: use only for editor tooling, not gameplay.

## Reporting bugs

Include: build/commit, OS, GPU, reproduction steps, expected vs observed, and a replay or
log if possible. Physics bugs should include the aircraft, configuration and conditions.

## Conduct

Be direct, be kind, assume good faith. Harassment or exclusionary behaviour is not
tolerated.
