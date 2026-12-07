"""Castel Nuovo (Maschio Angioino), Naples — mid-1944 state (spec 0010, italy-central-south-1944).

Founded 1279 by Charles I of Anjou; rebuilt 1443-1479 by Alfonso V of Aragon
into a massive trapezoidal fortress overlooking Naples Harbour (Molo Beverello)
and Piazza Municipio:
- Five colossal cylindrical Aragonese towers (~36-39 m tall) with battered
  volcanic piperno bases and bold corbeled machicolation crowns: four in dark
  charcoal-grey volcanic piperno stone (San Giorgio NW, Mezzo W-N, Guardia SW,
  Oro NE) and the contrasting golden-buff Neapolitan tufa Torre del Beverello
  (SE corner, topped by a dark piperno machicolation crown).
- Gleaming white Carrara marble Renaissance Triumphal Arch of Alfonso of Aragon
  (1453-68, ~35.5 m high) wedged dramatically between Torre di Mezzo and Torre
  di Guardia on the west entrance front.
- Four warm ochre-buff Neapolitan tufa palace ranges enclosing the trapezoidal
  inner courtyard, including the Gothic Cappella Palatina (east) and the tall
  cubic Sala dei Baroni hall (northeast) crowned by its pale Catalan-Gothic
  octagonal star-ribbed vault dome.

Mid-1944 state:
- Standing intact. Naples was liberated on 1 October 1943 following the Four
  Days of Naples and German port demolitions; Castel Nuovo survived WWII
  structurally intact (no flags added per repo rules).

Terrain height source note:
- Runtime europe-1944 uses 50 m ``apennines-south-1944``. Across relation/
  15009683, heights span 3.14..14.48 m MSL (11.34 m harbourfront slope from
  Piazza Municipio down toward the port quay; centre 9.26 m). Uses
  ``ground_fit = "max_skirt"`` with BASE = -14.0 m battered moat scarp walls.

OSM anchor: relation/15009683 in pinned sud-261204.osm.pbf (10,038.9 m2,
oriented envelope 123.582 x 115.376 m, heading 96.2675 deg: +X east toward
Naples harbour, -X west toward Piazza Municipio and the Triumphal Arch).
All five tower positions, inner courtyard and Cappella Palatina cross-checked
against OSM building:parts way/921479776..788 and way/248506380.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_castel_nuovo.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (123.582, 115.376)
BASE = -14.0

# Exact outer perimeter from relation/15009683 (for deep battered moat scarp footings)
OUTER_RING = [
    (-61.0, -22.8), (-58.6, -27.1), (-54.8, -30.4), (-50.2, -32.2),
    (-45.3, -32.5), (-37.8, -29.0), (6.5, -44.4), (9.7, -52.4),
    (13.4, -55.6), (18.1, -57.5), (23.0, -57.7), (27.8, -56.2),
    (31.8, -53.3), (34.6, -49.2), (35.7, -42.1), (45.1, -26.9),
    (56.0, -30.7), (61.8, -19.2), (58.2, -17.8), (58.0, -12.0),
    (60.0, -10.1), (58.9, -1.6), (60.3, 1.4), (57.0, 4.2),
    (56.2, 31.7), (60.5, 37.0), (61.8, 41.8), (61.4, 46.7),
    (59.4, 51.3), (52.7, 56.7), (45.3, 57.7), (41.7, 56.8),
    (35.6, 52.4), (33.7, 49.1), (32.4, 41.8), (33.2, 37.3),
    (19.5, 36.8), (19.3, 44.1), (-32.5, 41.5), (-34.0, 44.8),
    (-40.7, 50.3), (-48.1, 51.3), (-55.0, 48.5), (-59.7, 42.7),
    (-61.0, 35.4), (-57.8, 27.4), (-49.9, 22.5), (-49.9, 19.1),
    (-55.3, 16.8), (-58.0, 14.2), (-61.1, 7.4), (-60.5, 0.0),
    (-58.8, -3.1), (-60.7, -4.3), (-60.8, -8.4), (-59.3, -9.8),
    (-61.6, -15.4),
]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _poly_prism(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _aragonese_tower(m, cx, cy, r_shaft, r_base, h_top, lod, shaft_mat, crown_mat, base_mat, roof_mat):
    """Colossal cylindrical Aragonese artillery tower with steep battered volcanic scarp,
    bold projecting corbeled machicolation crown and dark recessed terrace deck."""
    segs = (28, 18, 10)[lod]
    # Massive steeply battered lower frustum skirt descending into the moat (BASE..9.5 m)
    section(m, cx, cy, [(BASE, r_base + 1.0), (0.0, r_base), (9.0, r_shaft + 0.5)], base_mat, segs)
    # Stone torus string-course collar (z = 8.8..9.9 m)
    section(m, cx, cy, [(8.8, r_shaft + 0.85), (9.9, r_shaft + 0.85)], crown_mat, segs)
    # Main cylindrical tower drum (z = 9.9..h_top - 4.4 m)
    z_mach = h_top - 4.4
    section(m, cx, cy, [(9.9, r_shaft), (z_mach, r_shaft)], shaft_mat, segs)
    # Bold stepped corbeled machicolation crown (signature silhouette in cn_aerial_ccby3.jpg!)
    section(m, cx, cy, [
        (z_mach, r_shaft),
        (z_mach + 1.3, r_shaft + 1.25),
        (h_top - 0.5, r_shaft + 1.25),
    ], crown_mat, segs)
    # Recessed terracotta-paved artillery terrace deck
    section(m, cx, cy, [(h_top - 0.6, r_shaft + 0.2), (h_top - 0.1, r_shaft + 0.2)], roof_mat, segs)
    if lod < 2:
        n_corb = 24 if lod == 0 else 12
        for i in range(n_corb):
            a = math.tau * i / n_corb
            px = cx + (r_shaft + 1.05) * math.cos(a)
            py = cy + (r_shaft + 1.05) * math.sin(a)
            _box(m, px - 0.52, px + 0.52, py - 0.52, py + 0.52, h_top - 0.5, h_top + 0.65, crown_mat)


def _triumphal_arch(m, lod, marble, marble_shade, void):
    """Renaissance White Carrara Marble Triumphal Arch of Alfonso of Aragon (1453-68),
    wedged cleanly in the 7.8 m gap between Torre di Mezzo and Torre di Guardia (y = -10.6..-2.8)."""
    y0, y1 = -10.6, -2.8
    ym = 0.5 * (y0 + y1)
    xf = -58.8
    xb = -47.0
    # Solid white marble lower gate pier frame (z = 0..14.5 m) with arched entrance
    _box(m, xb, xf, y0, y1, 0.0, 14.5, marble)
    _box(m, xf - 0.35, xf + 1.4, ym - 2.1, ym + 2.1, 0.0, 9.2, void)
    # Classical entablature & sculpted triumphal frieze band (z = 14.2..20.2 m)
    _box(m, xb, xf - 0.7, y0 - 0.2, y1 + 0.2, 14.2, 15.8, marble_shade)
    _box(m, xb, xf - 0.2, y0, y1, 15.8, 19.0, marble)
    _box(m, xb, xf - 0.8, y0 - 0.25, y1 + 0.25, 19.0, 20.4, marble_shade)
    # Upper triumphal arch loggia storey (z = 20.4..30.0 m) with deep recessed round arch
    _box(m, xb, xf, y0, y1, 20.4, 30.0, marble)
    _box(m, xf - 0.35, xf + 1.6, ym - 2.1, ym + 2.1, 21.0, 27.6, void)
    # Crowning semicircular marble lunette pediment + statue pinnacle reaching 36.2 m (cn_aerial_ccby3.jpg!)
    _box(m, xb, xf - 0.7, y0 - 0.2, y1 + 0.2, 29.8, 31.2, marble_shade)
    n_arc = 8 if lod == 0 else 5
    rad = 3.4
    pts_f = []
    for i in range(n_arc + 1):
        ang = math.pi * i / n_arc
        pts_f.append((ym - rad * math.cos(ang), 31.2 + rad * math.sin(ang)))
    # Extrude semicircular lunette in X (from xf to xb + 2.0) via stacked slabs for clean manifold faces
    for z_step, half_w in ((31.2, 3.4), (32.4, 3.0), (33.5, 2.3), (34.4, 1.4)):
        _box(m, xb + 1.5, xf, ym - half_w, ym + half_w, z_step, z_step + 1.25, marble)
    _box(m, xf - 0.2, xf + 0.8, ym - 0.65, ym + 0.65, 35.4, 37.2, marble)
    # Paired Corinthian marble columns framing both arch levels (LOD0/1)
    if lod < 2:
        col_s = 8 if lod == 0 else 6
        for cy_c in (y0 + 0.65, y0 + 1.65, y1 - 1.65, y1 - 0.65):
            section(m, xf - 0.35, cy_c, [(1.2, 0.36), (14.2, 0.32)], marble, col_s)
            section(m, xf - 0.35, cy_c, [(20.4, 0.34), (29.8, 0.30)], marble, col_s)


def build(m, lod):
    # Authentic Naples palette calibrated directly from cn_aerial_ccby3.jpg:
    # deep charcoal-brown volcanic piperno towers (4 of 5), warm golden-buff Neapolitan
    # tufa royal palace & SE Torre del Beverello, crisp white Carrara marble Triumphal Arch,
    # pale Catalan-Gothic Sala dei Baroni dome, terracotta courtyard roofs.
    piperno = material("Naples dark volcanic piperno", (0.145, 0.140, 0.135), 0.92)
    piperno_dark = material("Piperno machicolation and scarp", (0.105, 0.102, 0.098), 0.95)
    tufa = material("Neapolitan golden-buff tufa", (0.50, 0.41, 0.27), 0.90)
    tufa_warm = material("Weathered Neapolitan tufa", (0.42, 0.34, 0.22), 0.92)
    marble = material("Carrara white marble Triumphal Arch", (0.76, 0.75, 0.71), 0.78)
    marble_shade = material("Shaded marble arch relief", (0.62, 0.61, 0.57), 0.84)
    dome_stone = material("Sala dei Baroni pale stone vault", (0.64, 0.59, 0.50), 0.86)
    roof = material("Neapolitan terracotta palace roof", (0.34, 0.14, 0.08), 0.90)
    court_floor = material("Castle courtyard paving", (0.28, 0.26, 0.22), 0.95)
    void = material("Arch and window shadow", (0.040, 0.038, 0.036), 0.98, double_sided=True)

    # 1. MASSIVE BATTERED MOAT SCARP BASE & COURTYARD FLOOR (exact relation/15009683, CCW!)
    _poly_prism(m, OUTER_RING, BASE, 2.2, piperno_dark)
    _box(m, -33.0, 23.0, -24.0, 26.0, 1.8, 3.2, court_floor)

    # 2. FOUR ROYAL PALACE RANGES ENCLOSING THE TRAPEZOIDAL INNER COURTYARD
    #    (Distinct palace blocks with varied heights, dark piperno machicolated parapets & terracotta roofs!)
    #    West Gatehouse Range behind Triumphal Arch (x = -48.5..-29.8, y = -20..+24.5)
    _box(m, -48.5, -29.8, -20.0, 24.5, 0.0, 24.5, tufa)
    _box(m, -49.0, -29.4, -20.5, 25.0, 23.6, 25.2, piperno_dark)
    _box(m, -47.0, -31.0, -18.5, 23.0, 25.0, 26.4, roof)
    #    West curtain corbeled wall between NW San Giorgio and W-N Mezzo (y = 14..29)
    _box(m, -51.5, -44.0, 14.0, 29.0, 0.0, 22.8, tufa_warm)
    _box(m, -52.2, -43.5, 13.5, 29.5, 22.0, 23.8, piperno_dark)

    #    North Royal Range linking NW San Giorgio to NE Sala dei Baroni (x = -36..+22, y = +23.5..+42.5)
    _box(m, -36.0, 22.0, 23.5, 42.5, 0.0, 26.2, tufa)
    _box(m, -36.5, 22.5, 23.0, 43.0, 25.4, 26.8, piperno_dark)
    _box(m, -34.5, 20.5, 25.0, 41.0, 26.6, 28.4, roof)

    #    MASSIVE CUBIC SALA DEI BARONI HALL (NE keep: x = +19.5..+56.5, y = +4.0..+38.0, z = 0..34.0 m!)
    #    Tall ochre-tufa cube crowned by dark crenellated cornice & pale octagonal vault dome (cn_aerial_ccby3.jpg!)
    _box(m, 19.5, 56.5, 4.0, 38.0, 0.0, 33.2, tufa)
    _box(m, 19.0, 57.0, 3.5, 38.5, 32.4, 34.0, piperno_dark)
    _box(m, 21.0, 55.0, 5.5, 36.5, 33.8, 34.5, roof)
    if lod < 2:
        step = 3.2 if lod == 0 else 6.4
        for mx in [19.6 + i * step for i in range(int(36.8 / step) + 1)]:
            _box(m, mx - 0.6, mx + 0.6, 37.6, 38.6, 34.0, 35.1, piperno_dark)
            _box(m, mx - 0.6, mx + 0.6, 3.4, 4.4, 34.0, 35.1, piperno_dark)
        for my in [4.6 + i * step for i in range(int(32.8 / step) + 1)]:
            _box(m, 56.0, 57.0, my - 0.6, my + 0.6, 34.0, 35.1, piperno_dark)
            _box(m, 19.0, 20.0, my - 0.6, my + 0.6, 34.0, 35.1, piperno_dark)
    #    Pale Catalan-Gothic octagonal star-ribbed vault cupola rising above Sala dei Baroni roof
    dom_s = (8, 8, 6)[lod]
    section(m, 38.0, 21.0, [
        (34.0, 12.6), (36.0, 11.8), (37.8, 8.8), (39.0, 4.5), (39.6, 1.4),
    ], dome_stone, dom_s, math.pi / 8)

    #    East Cappella Palatina & Seaward Curtain Range (way/248506380: x = +21..+58, y = -12..+5)
    _box(m, 21.0, 58.0, -12.0, 5.0, 0.0, 27.6, tufa_warm)
    _box(m, 20.5, 58.5, -12.5, 5.5, 26.8, 28.2, piperno_dark)
    _box(m, 22.0, 56.5, -10.5, 3.5, 28.0, 30.0, roof)
    #    Projecting SE Harbour Curtain linking Cappella Palatina to Torre del Beverello (STRICTLY CCW!)
    se_wing = [(17.5, -26.8), (34.5, -42.0), (56.0, -30.5), (58.2, -18.5), (58.0, -12.0), (21.2, -11.0)]
    _poly_prism(m, se_wing, 0.0, 23.0, tufa_warm)
    _poly_prism(m, se_wing, 22.4, 23.8, piperno_dark)
    _poly_prism(m, [(22.0, -25.5), (35.0, -38.0), (53.5, -29.0), (55.5, -18.5), (55.5, -13.5), (23.0, -13.0)], 23.6, 24.8, roof)

    #    Diagonal South Curtain Range linking SW Torre di Guardia to SE Torre del Beverello (CCW!)
    s_wing = [(-38.0, -29.0), (10.5, -45.5), (18.0, -26.5), (-30.0, -10.8)]
    _poly_prism(m, s_wing, 0.0, 24.5, tufa)
    _poly_prism(m, s_wing, 23.8, 25.2, piperno_dark)
    _poly_prism(m, [(-35.5, -27.2), (9.0, -42.2), (15.5, -27.2), (-29.0, -12.6)], 25.0, 26.2, roof)

    #    Courtyard & outer royal palace Gothic/Renaissance windows (LOD0/1)
    if lod < 2:
        for wx in (-24.0, -14.0, -4.0, 6.0, 15.0):
            _box(m, wx - 1.2, wx + 1.2, 42.3, 42.8, 13.0, 18.0, void)
            _box(m, wx - 1.2, wx + 1.2, 23.2, 23.7, 13.0, 18.0, void)
        for wy in (12.0, 21.0, 30.0):
            _box(m, 56.3, 56.8, wy - 1.5, wy + 1.5, 16.0, 22.5, void)
            _box(m, 19.2, 19.7, wy - 1.5, wy + 1.5, 16.0, 22.5, void)
        for wy in (17.5, 22.0, 26.0):
            _box(m, -51.8, -51.3, wy - 0.7, wy + 0.7, 12.5, 17.0, void)

    # 3. FIVE COLOSSAL CYLINDRICAL ARAGONESE TOWERS (exact relation/15009683 positions!)
    #    Four dark charcoal volcanic piperno towers (sleek shafts above flared battered bases!):
    _aragonese_tower(m, -47.5, 37.2, 10.0, 13.8, 37.0, lod, piperno, piperno_dark, piperno_dark, roof)  # NW Torre di San Giorgio
    _aragonese_tower(m, -49.2, 7.2, 8.8, 12.0, 36.0, lod, piperno, piperno_dark, piperno_dark, roof)    # W-N Torre di Mezzo
    _aragonese_tower(m, -49.5, -20.6, 8.8, 12.0, 36.0, lod, piperno, piperno_dark, piperno_dark, roof)  # SW Torre di Guardia
    _aragonese_tower(m, 47.2, 43.2, 10.6, 14.4, 38.5, lod, piperno, piperno_dark, piperno_dark, roof)   # NE Torre dell'Oro
    #    Fifth tower — SE Torre del Beverello in distinctive pale GOLDEN-BUFF TUFA with dark piperno crown!
    _aragonese_tower(m, 21.8, -44.2, 10.0, 13.5, 39.5, lod, tufa, piperno_dark, piperno_dark, roof)

    # 4. WHITE CARRARA MARBLE TRIUMPHAL ARCH OF ALFONSO OF ARAGON (cleanly framed between Mezzo & Guardia!)
    _triumphal_arch(m, lod, marble, marble_shade, void)


if __name__ == "__main__":
    export("castel-nuovo", SIZE, build, grade=(0.0, 0.0))
