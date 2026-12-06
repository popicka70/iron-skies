# Iron Skies asset licence

Copyright © 2026 Pavel Opička (GitHub: [popicka70](https://github.com/popicka70)). **All rights reserved.**

This licence covers the project-original **assets** of Iron Skies, as decided in
[ADR-0015](docs/adr/0015-open-code-protected-assets.md). The **code** is licensed separately under the
MIT licence in [`LICENSE`](LICENSE). The per-path table in
[`docs/assets-and-licensing.md`](docs/assets-and-licensing.md#project-output-licences) says which licence
applies to which files.

## What this licence covers ("the Assets")

Original work created for Iron Skies, including:

- 3D models and their sources: aircraft exteriors and cockpits, landmarks, and any other authored
  geometry (`art/**`, `game/assets/**/*.glb`, Blender scenes);
- textures, texture masters, paint schemes, liveries, markings artwork, decals and atlases;
- sounds, synthesized engine-sound tables and music created for the project;
- UI art: splash screens, icons, logos;
- the scripts whose purpose is to produce one specific Asset (the per-aircraft and per-landmark builders
  in `tools/blender/` and the texture generators `tools/textures/gen_*.py`, as listed in
  `docs/assets-and-licensing.md`);
- images and videos showing the Assets (renders and screenshots under `docs/media/`, store and README art).

**Not covered** (these keep their own licences): the code (MIT); generated terrain, structures, forest
and water bundles (ODbL 1.0, OpenStreetMap); documentation text (CC BY 4.0); third-party material
(see `docs/assets-and-licensing.md` and the licence files next to it, e.g. `art/reference-models/`); and
the aircraft that are recorded CC BY-SA 4.0 exceptions because they were traced from share-alike
drawings (Bf 109 G-6, Bf 109 K-4, Me 262 A-1a, Ar 234 B-2, Fw 190 D-9 — see their `LICENSE`
files).

## What you may do

1. **Play.** Download, install and run official Iron Skies builds and keep copies of them, together with
   the Assets they contain, for your own use.
2. **Show the game.** Take screenshots and record videos of the game, and publish them — including
   monetised streams and videos — as long as the game is credited ("Iron Skies").
3. **Share our media unmodified.** Share the images and videos we publish (renders, screenshots, store
   and README art) unmodified, for news, reviews and community posts, with the credit "Iron Skies".

## What needs written permission

Anything else, in particular: extracting the Assets from the game or the repository and redistributing
them; using them, or modified versions of them, in other games, mods, products, datasets or AI training;
selling them; and removing or altering copyright notices. To ask for permission, open an issue in the
project repository or contact the rights holder through GitHub.

## Opening later

The rights holder may release any Asset under an open licence (preferably CC BY 4.0) at any time. Such a
release is recorded in `docs/assets-and-licensing.md` with its date and does not affect the other Assets.

## No warranty

The Assets are provided "as is", without warranty of any kind. In no event shall the rights holder be
liable for any claim, damages or other liability arising from the use of the Assets.
