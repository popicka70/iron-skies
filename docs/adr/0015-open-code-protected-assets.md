# ADR-0015: open code, protected assets

- **Status:** Accepted and implemented (owner decision, 2026-12-06)
- **Date:** 2026-12-06
- **Supersedes:** the "Original models, textures, sounds — CC BY 4.0" and "Documentation — CC BY 4.0" rows of
  `docs/assets-and-licensing.md` → "Project output licences".

## Context

Until now the project's outbound licences were **MIT for code** and **CC BY 4.0 for original models,
textures, sounds and documentation**. CC BY lets anyone take our aircraft, cockpits, landmarks and
sounds into their own product — including a commercial one — with credit as the only condition. That
protects attribution, not the work.

The assets are becoming the project's most valuable and most expensive output (hero cockpits, the
photoreal exterior aircraft about to be researched, landmarks, engine sound synthesis). The owner wants
the code open and the assets protected, with the option to open anything later.

Facts that shape the decision:

- **The repository is private** and the only release so far (`content-2026.12.01`) is a private release.
  The CC BY grant has never reached anyone outside the project, so nothing has to be clawed back. Any
  build or file that *was* shared outside (an exported game given to a tester, a screenshot posted
  publicly) keeps the licence it was shared under; record such cases if they exist.
- **Licences are one-way generous.** Closed material can be opened at any time by relicensing; material
  published under an open licence cannot be closed again (earlier copies keep their licence forever).
  "Protected now, open later if useful" is therefore the reversible direction.
- **Inbound third-party material keeps its own licence** and is not ours to close: OpenStreetMap-derived
  data (ODbL), GHSL and Copernicus imagery (CC BY / open data), Godot (MIT), the CC BY reference models
  in `art/reference-models/`, OFL fonts.
- **AI-generated material may not be protected by copyright.** In the EU (including Czech law) the author
  must be a natural person and the work an own intellectual creation; the US Copyright Office refuses
  protection for material without human authorship. Purely AI-generated parts may be in the public domain
  in practice whatever licence we write on them. The owner's creative direction, selection, arrangement,
  review decisions and manual edits are what most clearly carries protection, and the git history, specs
  and review records document them.

## Decision

1. **Code stays MIT** — `src/`, `game/scripts/`, `tests/`, `tools/` (except the asset generators in 3),
   shaders, scenes and project files, build and CI scripts. Anyone may study, fork and reuse the engine.

2. **Project-original assets are protected: all rights reserved** by the project owner, under a new
   `LICENSE-ASSETS.md`, effective from the commit that adds it. This covers original 3D models
   (`art/**/*.blend`, `game/assets/**/*.glb`), textures and texture sources, cockpit and landmark art,
   sounds and synthesized engine sound tables, UI art (splash, icon), fonts we create, aircraft liveries
   and markings artwork, and the photoreal aircraft to come.
   `LICENSE-ASSETS.md` grants only what players need: install and run the game, keep copies of
   official builds, and make screenshots and videos of play (including monetised streams). Everything
   else — redistributing assets outside the game, using them in other projects, selling them — requires
   the owner's written permission.

3. **Asset generators follow the assets.** Scripts whose purpose is to produce a specific protected
   asset (the per-aircraft and per-landmark Blender builders in `tools/blender/`, cockpit and paint
   generators, `tools/textures/gen_*.py`, sound-synthesis presets) are licensed like the asset they
   produce: otherwise anyone could run MIT code and regenerate the protected asset. Generic engine and
   pipeline code (mesh utilities, fit checkers, exporters, the structures/terrain pipelines) stays MIT.
   The split is recorded per path in `docs/assets-and-licensing.md`.

4. **Not closable — stays open as required:**
   - generated terrain, structures, forest and water bundles: **ODbL 1.0** (OpenStreetMap) plus the
     source attributions — derived databases must stay ODbL; the game and screenshots are "produced
     works" that only need attribution;
   - procedural structure kit, palettes and shaders: MIT (code-generated geometry, as today);
   - third-party inputs keep their licences and credits (`THIRD_PARTY_NOTICES.txt`).
   A protected asset may *use* CC BY or CC0 inputs (CC BY allows any licence for our version as long as
   the credit stays). It must never use share-alike, GPL, NC or ND inputs — the existing inbound rule
   stays unchanged.

5. **Documentation text stays CC BY 4.0** (specs, playbooks, ADRs, guides): it explains the open code
   and invites contributions. **Images and videos of protected assets** (`docs/media/` renders of
   aircraft, cockpits, landmarks; store and README art) are all rights reserved, with a standing
   permission to share them **unmodified** for news, reviews and community posts with credit.
   Review shots that only show OSM/Copernicus-derived scenery keep CC BY 4.0 as today.

6. **Contributions.** Contributions of code are accepted under MIT (inbound = outbound). Contributions of
   assets require the contributor to grant the owner the right to use, modify and **relicense** them
   (a short contributor agreement in `CONTRIBUTING.md`), so the owner can later open them without
   tracking down every contributor. AI worker lanes act for the owner; their output is the owner's.

7. **Reversibility.** The owner may open any protected asset, folder or the whole asset set at any time,
   preferably to CC BY 4.0, by a commit that moves it into the open table and notes the date. Nothing in
   this ADR may be applied backwards to material already shared publicly under an open licence.

8. **Name and brand.** Licences do not protect the name. Before a public release, check the availability of
   "Iron Skies" (note the existing *Iron Sky* film and game franchise; EUIPO TMview and USPTO searches)
   and consider registering the name and logo as trademarks — the protection that does not depend on
   copyright authorship.

## Alternatives considered

- **Keep MIT + CC BY 4.0 (fully open).** Most adoption; no protection against reuse or sale of the art.
  Rejected by the owner.
- **CC BY-SA 4.0 for assets.** Others could reuse the art but must keep it open; still allows a competitor
  to ship it in an open game, and blocks closed uses. Rejected: protection too weak for the goal.
- **CC BY-NC 4.0 for assets.** Allows non-commercial reuse; "non-commercial" is vague (ads, donations,
  paid editions) and it still lets others build a free competing game. Kept as a possible *later*
  opening step (e.g. for modding), not as the default.
- **GPL/AGPL for code.** Would keep forks open; changes the long-standing MIT promise, needs every code
  author's agreement, and protects code — not the assets that matter here. Not chosen.

## Consequences

- Others can still fork and build the engine; a fork ships without our models, cockpits, landmarks and
  sounds unless the owner grants them. A clean clone must keep working with placeholder/procedural art
  (the minimal content profile already does) — the open code must not *depend* on protected assets to
  build and pass its tests.
- Content packs (ADR-0013) carry two kinds of payload: ODbL bundles (open) and protected art. Packs with
  protected art need the asset licence in the archive and stay private or are distributed only with the
  game; ODbL packs can be public.
- Builds bundle MIT code, ODbL data, third-party notices and protected assets: `THIRD_PARTY_NOTICES.txt`
  plus `LICENSE-ASSETS.md` are shipped in every build.
- `tools/check_licenses.py` must know which paths are protected, open or third-party, and refuse a
  protected asset that consumes a share-alike/GPL/NC/ND input.
- Publishing the repository later (making it public) publishes the code under MIT and the protected
  assets under `LICENSE-ASSETS.md` — visible, not licensed for reuse. If that exposure is unwanted,
  protected sources move to a private submodule or the content packs before the repo goes public.

## Implementation (done 2026-12-06 unless marked open)

1. Add `LICENSE-ASSETS.md` (all rights reserved; the player permissions in decision 2; the media-sharing
   permission in decision 5; contact via the repository). Holder: Pavel Opička (GitHub `popicka70`).
2. `LICENSE` (MIT): state its scope ("code; see LICENSE-ASSETS.md for assets and docs/assets-and-licensing.md
   for the per-path table").
3. `docs/assets-and-licensing.md` → "Project output licences": replace the CC BY rows with the per-path
   table (MIT / protected / ODbL / CC BY docs / third-party), including the generator split of decision 3.
4. `CONTRIBUTING.md`: inbound licences and the asset contributor grant (decision 6).
5. `AGENTS.md` + `docs/agent-orchestration.md`: one line — new art is protected; generators of a specific
   asset are protected; inbound rule unchanged.
6. `tools/check_licenses.py`: path classes and the inbound-licence guard; build `THIRD_PARTY_NOTICES.txt`
   and ship `LICENSE-ASSETS.md` with exports.
7. **Open:** the owner checks whether any build, pack or media was shared outside the project before this
   ADR; list them here (those copies keep CC BY 4.0).
8. **Open:** trademark availability check for the name (decision 8) before any public page or store listing.
9. **Open:** `THIRD_PARTY_NOTICES.txt` is referenced by the build docs but does not exist yet; generate it from
   `docs/assets-and-licensing.md` (`tools/export_builds.sh` ships it once present).

Found while implementing: the Fw 190 D-9 exterior was traced from a CC BY-SA 3.0 drawing but had no folder
`LICENSE`, so the parent CC BY notice covered it by mistake; `fw190-d9/LICENSE` (CC BY-SA 4.0) now records it.
