"""Great Pyramid of Giza (Khufu) — mid-1944 (spec 0025, egypt-delta-1944).

Stepped nummulitic limestone core courses rising from a broad Giza plateau
apron to the eroded 138.8 m flat summit platform, with surviving smooth
Tura white-limestone base casing blocks along the central face axes, the
north-face original entrance / Al-Ma'mun breach, the basalt-paved eastern
Mortuary Temple courtyard, and southern Solar Boat Pit trenches.

Anchor: way/4420397 (Great Pyramid of Giza / Khufu), 264.300 x 257.529 m
oriented envelope, long edge bearing 341.0951 deg (true North in UTM 30N).
Uses GRADE at the highest SW/W plateau rim corner (-131.8, +128.4 m, 65.76 m MSL)
so GLO-90's ~20 m radar hump at the pyramid centre is bypassed without needing
StructureStreamer's dark earth max_skirt curtain.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (264.300, 257.529)
GRADE = (-131.8, 128.4)
BASE_Z = -14.0
Z_GRADE = -1.2
APEX_Z = 137.6
PYRAMID_BASE = 230.34
SUMMIT_SIZE = 14.5


def build(m, lod):
    # Colour-only PBR palette (linear RGB, 0 textures)
    plateau_stone = material("Giza plateau nummulitic limestone", (0.545, 0.460, 0.308), 0.94)
    core_light = material("Khufu weathered buff limestone", (0.505, 0.415, 0.275), 0.93)
    core_mid = material("Khufu warm ochre limestone", (0.432, 0.340, 0.212), 0.94)
    core_dark = material("Khufu shadowed course stone", (0.335, 0.258, 0.160), 0.95)
    tura_casing = material("Tura fine pale limestone casing", (0.635, 0.565, 0.435), 0.86)
    basalt = material("Mortuary temple dark basalt", (0.068, 0.064, 0.058), 0.88)
    recess = material("Shadowed entrance & pit recess", (0.028, 0.025, 0.022), 0.97)

    # 1. Broad Giza plateau socket pavement & battered limestone talus skirt (-14 m)
    m.block(0.0, 0.0, BASE_Z, 262.0, 255.0, (Z_GRADE + 0.3) - BASE_Z,
            plateau_stone, top=(239.0, 239.0))
    # Slightly raised stepped socket plinth around the pyramid base
    m.block(0.0, 0.0, Z_GRADE + 0.2, 238.0, 238.0, 0.5, core_mid)

    # 2. Stepped core masonry tiers (LOD0: 46, LOD1: 22, LOD2: 9)
    n_tiers = (46, 22, 9)[lod]
    z0 = Z_GRADE + 0.6
    dz = (APEX_Z - z0) / n_tiers
    core_mats = (core_light, core_mid, core_dark)
    for i in range(n_tiers):
        t0 = i / n_tiers
        t1 = (i + 1) / n_tiers
        w0 = PYRAMID_BASE * (1.0 - t0) + SUMMIT_SIZE * t0
        w1 = PYRAMID_BASE * (1.0 - t1) + SUMMIT_SIZE * t1
        # Slight batter on each step course so aerial light catches horizontal risers
        w_top = w0 * 0.985 + w1 * 0.015
        mat = core_mats[(i // 2 + (i % 3 == 0)) % 3] if lod < 2 else core_light
        m.block(0.0, 0.0, z0 + i * dz, w0, w0, dz + 0.04, mat, top=(w_top, w_top))

    # Eroded flat summit platform + 1874 survey mast tripod silhouette
    m.block(0.0, 0.0, APEX_Z - 0.3, SUMMIT_SIZE + 1.0, SUMMIT_SIZE + 1.0, 0.45, core_light)
    if lod < 2:
        # Irregular topmost surviving masonry blocks on the summit
        for sx, sy, sw, sh in ((-3.5, -2.5, 4.2, 1.3), (2.8, 3.0, 3.8, 1.1),
                               (-2.0, 3.6, 3.2, 0.9), (3.4, -3.2, 3.0, 1.0)):
            m.block(sx, sy, APEX_Z + 0.1, sw, sw * 0.9, sh, core_mid)
        # Survey flagpole / Gill-mast silhouette on summit
        m.beam((0.0, 0.0, APEX_Z + 0.1), (0.0, 0.0, APEX_Z + 6.5), 0.22, recess, sides=4)

    # 3. Surviving smooth Tura limestone base casing blocks (centre of each face)
    if lod < 2:
        casing_w = 48.0
        casing_h = 4.6
        half_b = PYRAMID_BASE * 0.5
        for side in (-1.0, 1.0):
            # North/South faces (+X / -X)
            m.block(side * (half_b - 1.5), 0.0, z0, 5.5, casing_w, casing_h,
                    tura_casing, top=(2.2, casing_w - 2.0))
            # East/West faces (-Y / +Y)
            m.block(0.0, side * (half_b - 1.5), z0, casing_w, 5.5, casing_h,
                    tura_casing, top=(casing_w - 2.0, 2.2))

    # 4. North face (+X) original entrance chevron & Al-Ma'mun lower forced breach
    if lod < 2:
        # Sloped position on north face at z = 14 m and z = 4 m
        t_orig = (14.0 - z0) / (APEX_Z - z0)
        x_orig = 0.5 * (PYRAMID_BASE * (1.0 - t_orig) + SUMMIT_SIZE * t_orig)
        m.block(x_orig + 0.5, 7.2, 12.7, 3.2, 4.4, 3.8, recess)
        # Gabled lintel stone blocks above original entrance
        m.block(x_orig + 0.7, 7.2, 16.5, 3.6, 5.6, 1.6, tura_casing, top=(3.6, 1.2))
        t_mam = (4.0 - z0) / (APEX_Z - z0)
        x_mam = 0.5 * (PYRAMID_BASE * (1.0 - t_mam) + SUMMIT_SIZE * t_mam)
        m.block(x_mam + 0.4, 0.0, 3.0, 2.8, 3.6, 3.2, recess)

    # 5. East Mortuary Temple (-Y side, y = -116 .. -126 m) & basalt pavement
    m.block(0.0, -120.5, Z_GRADE + 0.3, 54.0, 14.0, 0.55, basalt)
    if lod < 2:
        # Flanking ruined limestone temple walls & granite/limestone pillar bases
        m.block(0.0, -126.0, Z_GRADE + 0.3, 56.0, 2.2, 2.4, core_mid)
        for sx in (-25.0, 25.0):
            m.block(sx, -120.5, Z_GRADE + 0.3, 2.2, 11.0, 2.2, core_mid)
        if lod == 0:
            for px in range(-20, 21, 5):
                for py in (-117.5, -123.5):
                    m.block(px, py, Z_GRADE + 0.8, 1.35, 1.35, 1.6, tura_casing)

    # 6. South Solar Boat Pits (-X side, x = -121 m) & East Queen's causeway stub
    if lod < 2:
        for by in (-42.0, 38.0):
            m.block(-122.0, by, Z_GRADE + 0.15, 5.8, 32.0, 0.85, core_dark)
            m.block(-122.0, by, Z_GRADE + 0.85, 4.2, 29.0, 0.25, recess)


if __name__ == "__main__":
    export("giza-great-pyramid", SIZE, build, grade=GRADE)
