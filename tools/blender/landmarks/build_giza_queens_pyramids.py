"""Giza Queens' Pyramids (G1-a, G1-b, G1-c, G3-a, G3-b, G3-c) — mid-1944 (spec 0025).

Shared parameterized builder generating all six Queens' Pyramid GLBs anchored
to their pinned OSM footprints:
  * G1-a Hetepheres I (way/198032492) — 30.25 m stepped limestone pyramid
  * G1-b Meritites I  (way/219797724) — 30.00 m stepped limestone pyramid
  * G1-c Henutsen     (way/219797726) — 29.60 m stepped limestone pyramid + Isis chapel
  * G3-a (Menkaure)   (way/25416060)  — 28.40 m cased/stepped pyramid w/ granite base
  * G3-b (Menkaure)   (way/25416067)  — 17.50 m 4-stepped unfinished mastaba pyramid
  * G3-c (Menkaure)   (way/25416093)  — 17.50 m 4-stepped unfinished mastaba pyramid
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import egypt_palette, stepped_pyramid_tiers  # noqa: E402
from landmark_mesh import export  # noqa: E402

QUEENS = (
    {
        "id": "giza-queen-g1a-hetepheres",
        "size": (50.589, 49.695),
        "grade": (25.2, 24.8),
        "base": 46.7,
        "apex": 30.25,
        "summit": 4.4,
        "tiers": (18, 10, 5),
        "style": "stepped_g1",
    },
    {
        "id": "giza-queen-g1b-meritites",
        "size": (53.365, 52.236),
        "grade": (26.6, 26.1),
        "base": 48.0,
        "apex": 30.0,
        "summit": 4.8,
        "tiers": (18, 10, 5),
        "style": "stepped_g1",
    },
    {
        "id": "giza-queen-g1c-henutsen",
        "size": (54.292, 52.600),
        "grade": (27.1, 26.3),
        "base": 46.5,
        "apex": 29.6,
        "summit": 5.2,
        "tiers": (18, 10, 5),
        "style": "stepped_g1_isis",
    },
    {
        "id": "giza-queen-g3a",
        "size": (39.981, 39.511),
        "grade": (19.9, 0.0),
        "base": 38.0,
        "apex": 28.4,
        "summit": 3.4,
        "tiers": (16, 9, 4),
        "style": "g3a_granite_base",
    },
    {
        "id": "giza-queen-g3b",
        "size": (35.384, 35.988),
        "grade": (17.6, 17.9),
        "base": 31.2,
        "apex": 17.5,
        "summit": 10.5,
        "tiers": (8, 4, 3),
        "style": "four_step_unfinished",
    },
    {
        "id": "giza-queen-g3c",
        "size": (31.443, 33.601),
        "grade": (15.7, 16.8),
        "base": 30.0,
        "apex": 17.5,
        "summit": 10.0,
        "tiers": (8, 4, 3),
        "style": "four_step_unfinished",
    },
)


def _make_builder(spec):
    sx, sy = spec["size"]
    base = spec["base"]
    apex = spec["apex"]
    summit = spec["summit"]
    style = spec["style"]
    tiers = spec["tiers"]

    def build(m, lod):
        pal = egypt_palette()
        # Pale limestone plateau apron & -9 m skirt
        m.block(0.0, 0.0, -9.0, sx - 0.1, sy - 0.1, 9.4,
                pal["plateau"], top=(min(sx - 0.5, base + 2.5), min(sy - 0.5, base + 2.5)))
        z0 = 0.4

        if style == "four_step_unfinished":
            # Authentic 4-stepped unfinished G3-b / G3-c mastaba-pyramid silhouette
            n_steps = 4 if lod < 2 else 3
            sub = 2 if lod == 0 else 1
            dz_step = (apex - z0) / n_steps
            for step_i in range(n_steps):
                t0 = step_i / n_steps
                w_step_bot = base * (1.0 - t0 * 0.66)
                w_step_top = w_step_bot * 0.90
                dz_sub = dz_step / sub
                for s in range(sub):
                    f0 = s / sub
                    f1 = (s + 1) / sub
                    w0 = w_step_bot * (1.0 - f0) + w_step_top * f0
                    w1 = w_step_bot * (1.0 - f1) + w_step_top * f1
                    mat = (pal["core_light"], pal["core_mid"], pal["core_dark"])[(step_i + s) % 3] if lod < 2 else pal["core_light"]
                    m.block(0.0, 0.0, z0 + step_i * dz_step + s * dz_sub, w0, w0, dz_sub + 0.04, mat, top=(w1, w1))
            # Eroded flat top platform
            m.block(0.0, 0.0, apex - 0.3, summit, summit, 0.35, pal["core_mid"])
            return

        if style == "g3a_granite_base":
            # Reddish Aswan granite lower casing band (z = 0.4 .. 2.8 m)
            gran_h = 2.4
            w_mid = base * (1.0 - gran_h / (apex - z0)) + summit * (gran_h / (apex - z0))
            m.block(0.0, 0.0, z0, base, base, gran_h + 0.04, pal["granite_red"], top=(w_mid, w_mid))
            stepped_pyramid_tiers(
                m, z0 + gran_h, apex, w_mid, summit, tiers[lod],
                (pal["tura_warm"], pal["core_light"], pal["core_mid"]), lod,
            )
            m.block(0.0, 0.0, apex - 0.25, summit + 0.3, summit + 0.3, 0.3, pal["core_light"])
            return

        # G1-a, G1-b, G1-c stepped limestone pyramids
        stepped_pyramid_tiers(
            m, z0, apex, base, summit, tiers[lod],
            (pal["core_light"], pal["core_mid"], pal["core_dark"]), lod,
        )
        m.block(0.0, 0.0, apex - 0.25, summit + 0.3, summit + 0.3, 0.3, pal["core_light"])
        if lod < 2:
            # Small eastern mortuary chapel ruin stub (-Y side)
            chapel_w = 12.0 if style == "stepped_g1_isis" else 7.5
            m.block(0.0, -(base * 0.5 + 1.6), z0 - 0.1, chapel_w, 3.0, 1.4, pal["core_mid"])

    return build


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    target_id = args[0] if args else None
    for spec in QUEENS:
        if target_id and spec["id"] != target_id:
            continue
        # Pass no trailing "--" overrides when exporting all
        if "--" in sys.argv and target_id:
            sys.argv = sys.argv[:sys.argv.index("--")]
        export(spec["id"], spec["size"], _make_builder(spec), grade=spec["grade"])


if __name__ == "__main__":
    main()
