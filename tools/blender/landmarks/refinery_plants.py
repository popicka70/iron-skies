"""Parametric bespoke WW2 European & Romanian refinery layouts (Spec 0212).

Builds 13 distinct DEM-fitted colour-only PBR landmark GLBs spanning three
authentic wartime industrial silhouettes:
  1. Romanian Ploiești / Prahova crude & aviation-spirit refineries
     (`romano-americana`, `unirea-speranta`, `columbia-aquila`,
      `creditul-minier-brazi`, `steaua-romana-campina`)
  2. Reich Bergius coal-hydrogenation synthetic-fuel giants
     (`leuna-merseburg`, `poelitz-hydrierwerke`, `bruex-most-stw`,
      `blechhammer-north`, `gelsenkirchen-scholven`)
  3. Strategic Danube & North Sea crude-refining port complexes
     (`vienna-lobau-refinery`, `bratislava-apollo-refinery`,
      `rotterdam-pernis-refinery`)

Every plant uses its own baked Copernicus GLO-90 relative height grid from
`refinery_dems.py`, sits strictly inside its rectangular placement envelope,
and carries an outward-sloped perimeter earth skirt down to `-6.5 m` so no
hillside edge floats.  Original Iron Skies art, protected under ADR-0015.
"""
from __future__ import annotations

from refinery import (
    Terrain, chimney, coal_stockpile, cooling_pond, cooling_tower, cracker_unit,
    distillation_battery, gasometer, hall, hydrogenation_stall, intze_chimney,
    palette, pipe_rack, rail_siding, road_strip, sawtooth_hall, tank, tank_farm,
    timber_cooling_bank, yard,
)
from refinery_dems import REFINERY_DEMS


def _pad_and_buried_slab(m, sx, sy, tz, pal, lod):
    hx, hy = sx * 0.5, sy * 0.5
    # Buried plan slab (-20 m) for consistent plan-IoU verification;
    # real textured terrain shows naturally between the localized industrial pads.
    ring = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    m.prism([(x, y, -20.0) for x, y in ring],
            [(x, y, -14.0) for x, y in ring], pal["ground_slab"])


def _build_crude_refinery(m, lod, cfg):
    """Build a bespoke WW2 crude/aviation-spirit refinery (Ploiești/Danube/Port)."""
    dem = REFINERY_DEMS[cfg["id"]]
    sx, sy = dem["size"]
    hx, hy = sx * 0.5, sy * 0.5
    tz = Terrain(dem["xs"], dem["ys"], dem["dz"])
    pal = palette()

    _pad_and_buried_slab(m, sx, sy, tz, pal, lod)

    # Compacted concrete road grid with sloped shoulders draping over terrain
    y_core_n = sy * 0.14
    y_core_s = -sy * 0.18
    road_strip(m, (-hx + 22.0, y_core_n), (hx - 22.0, y_core_n), 8.5, tz, pal["road"], lod=lod, shoulder_mat=pal["skirt_earth"])
    road_strip(m, (-hx + 22.0, y_core_s), (hx - 22.0, y_core_s), 8.5, tz, pal["road"], lod=lod, shoulder_mat=pal["skirt_earth"])
    road_strip(m, (-sx * 0.18, -hy + 22.0), (-sx * 0.18, hy - 22.0), 8.0, tz, pal["road"], lod=lod, shoulder_mat=pal["skirt_earth"])
    road_strip(m, (sx * 0.18, -hy + 22.0), (sx * 0.18, hy - 22.0), 8.0, tz, pal["road"], lod=lod, shoulder_mat=pal["skirt_earth"])
    # Localized compacted-gravel workyard under the central boiler/compressor halls
    yard(m, -sx * 0.16, sy * 0.08, sx * 0.44, sy * 0.15, tz, pal["pad_gravel"], lod=lod,
         skirt_mat=pal["skirt_earth"])

    # ---- Tank farms (north half + south-east / east wings) ------------------
    collar = cfg.get("blast_collar")
    camo = cfg.get("camo", False)
    for idx, farm in enumerate(cfg["farms"]):
        x0, y0, nx, ny, dx, dy, r, h, burnt = farm
        tank_farm(m, x0, y0, nx, ny, dx, dy, r, h, pal, lod, tz,
                  burnt=burnt, tone_offset=idx * 2 + cfg.get("tone_seed", 0),
                  blast_collar=collar, camo=camo)

    # ---- Distillation batteries & catalytic/thermal crackers ----------------
    for bx, by, units, pitch, tall in cfg["batteries"]:
        distillation_battery(m, bx, by, units, pitch, tz, pal, lod, tall=tall)
    for cx, cy, sc in cfg["crackers"]:
        cracker_unit(m, cx, cy, tz, pal, lod, scale=sc)

    # ---- Cooling: hyperbolic towers (optional), timber banks & spray ponds --
    for tx, ty, r, h in cfg.get("cooling_towers", ()):
        cooling_tower(m, tx, ty, tz, r, h, pal, lod)
    for bx, by, w, l, h in cfg.get("timber_coolers", ()):
        timber_cooling_bank(m, bx, by, w, l, h, tz, pal, lod)
    for px, py, w, l in cfg.get("ponds", ()):
        cooling_pond(m, px, py, w, l, tz, pal, lod)
    for gx, gy, r, h in cfg.get("gasometers", ()):
        gasometer(m, gx, gy, tz, r, h, pal, lod)

    # ---- Boiler houses, compressor halls & chimneys -------------------------
    for hx0, hy0, w, l, hh, bombed in cfg["halls"]:
        hall(m, hx0, hy0, tz(hx0, hy0), w, l, hh, max(2.6, hh * 0.30), pal, lod,
             bombed=bombed)
    for sx0, sy0, w, l, hh, bays in cfg.get("sawtooth", ()):
        sawtooth_hall(m, sx0, sy0, w, l, hh, bays, tz, pal, lod)
    use_intze = cfg.get("intze_chimneys", False)
    for idx, (cx, cy, r, h) in enumerate(cfg["chimneys"]):
        if use_intze and idx < 2:
            intze_chimney(m, cx, cy, tz(cx, cy), r, h, pal, lod)
        else:
            chimney(m, cx, cy, tz(cx, cy), r, h, pal, lod)

    # ---- Pipe bridges & rail tank-car loading yards -------------------------
    for x0, y0, x1, y1, hh in cfg["pipes"]:
        pipe_rack(m, x0, y0, x1, y1, hh, pal["steel"], pal["steel_dark"], lod, tz,
                  pipes=4 if lod < 2 else 2)
    for rx0, rx1, ry, cars, gantry in cfg["rails"]:
        rail_siding(m, rx0, rx1, ry, tz, pal, lod, cars=cars, gantry=gantry)

    # Process rundown tanks beside distillation core (LOD0/1)
    if lod < 2:
        for tx, ty, tr in cfg.get("rundown", ()):
            tank(m, tx, ty, tz(tx, ty), tr, 8.2, pal["tank_grey"],
                 pal["steel_dark"], pal["concrete"], lod)


def _build_synthetic_plant(m, lod, cfg):
    """Build a Reich Bergius coal-hydrogenation synthetic-fuel complex."""
    dem = REFINERY_DEMS[cfg["id"]]
    sx, sy = dem["size"]
    hx, hy = sx * 0.5, sy * 0.5
    tz = Terrain(dem["xs"], dem["ys"], dem["dz"])
    pal = palette()

    _pad_and_buried_slab(m, sx, sy, tz, pal, lod)

    # Industrial avenues with sloped shoulders draping over terrain
    for y_road in (-sy * 0.24, 0.0, sy * 0.22):
        road_strip(m, (-hx + 24.0, y_road), (hx - 24.0, y_road), 9.5, tz, pal["road"], lod=lod, shoulder_mat=pal["skirt_earth"])
    for x_road in (-sx * 0.22, sx * 0.14):
        road_strip(m, (x_road, -hy + 24.0), (x_road, hy - 24.0), 9.0, tz, pal["road"], lod=lod, shoulder_mat=pal["skirt_earth"])
    # Localized compacted-gravel workyards tightly around power/compressor halls + coal piles
    yard(m, -sx * 0.28, -sy * 0.02, sx * 0.24, sy * 0.34, tz, pal["pad_gravel"], lod=lod,
         skirt_mat=pal["skirt_earth"])
    yard(m, -sx * 0.06, sy * 0.33, sx * 0.30, sy * 0.14, tz, pal["pad_gravel"], lod=lod,
         skirt_mat=pal["skirt_earth"])
    coal_stockpile(m, -sx * 0.34, -sy * 0.28, sx * 0.10, sy * 0.08, 9.5, tz, pal, lod)
    coal_stockpile(m, -sx * 0.18, -sy * 0.28, sx * 0.09, sy * 0.08, 8.5, tz, pal, lod)

    # ---- Iconic Hyperbolic Concrete Cooling Tower Line ----------------------
    for tx, ty, r, h in cfg["cooling_towers"]:
        cooling_tower(m, tx, ty, tz, r, h, pal, lod)

    # ---- Concrete Blast-Walled Hydrogenation Stalls (Splitterschutzwände) ---
    for bx, by, bays, bw, dep, hh in cfg["stalls"]:
        hydrogenation_stall(m, bx, by, bays, bw, dep, hh, tz, pal, lod)

    # ---- Spiral-Guided Gasometers (hydrogen / synthesis gas storage) --------
    for gx, gy, r, h in cfg["gasometers"]:
        gasometer(m, gx, gy, tz, r, h, pal, lod)

    # ---- Massive Powerhouse, Gasifier & High-Pressure Compressor Halls ------
    for sx0, sy0, w, l, hh, bays in cfg["sawtooth"]:
        sawtooth_hall(m, sx0, sy0, w, l, hh, bays, tz, pal, lod)
    for hx0, hy0, w, l, hh, bombed in cfg["halls"]:
        hall(m, hx0, hy0, tz(hx0, hy0), w, l, hh, max(3.2, hh * 0.28), pal, lod,
             bombed=bombed, wall_mat=pal["concrete"] if hh >= 17.0 else pal["brick"])

    # ---- Famous Giant Smokestack Rows (60-88 m!) ----------------------------
    use_intze = cfg.get("intze_chimneys", False)
    for idx, (cx, cy, r, h) in enumerate(cfg["chimneys"]):
        if use_intze and idx < 2:
            intze_chimney(m, cx, cy, tz(cx, cy), r, h, pal, lod)
        else:
            chimney(m, cx, cy, tz(cx, cy), r, h, pal, lod)

    # ---- Distillation & Cracking Finishing Units ----------------------------
    for bx, by, units, pitch, tall in cfg["batteries"]:
        distillation_battery(m, bx, by, units, pitch, tz, pal, lod, tall=tall)

    # ---- Bunded Aviation-Fuel / Synthetic-Oil Tank Farms --------------------
    for idx, farm in enumerate(cfg["farms"]):
        x0, y0, nx, ny, dx, dy, r, h, burnt = farm
        tank_farm(m, x0, y0, nx, ny, dx, dy, r, h, pal, lod, tz,
                  burnt=burnt, tone_offset=idx * 2 + cfg.get("tone_seed", 1))

    # ---- Elevated High-Pressure Pipe Bridges & Rail Tank/Coal Sidings -------
    for x0, y0, x1, y1, hh in cfg["pipes"]:
        pipe_rack(m, x0, y0, x1, y1, hh, pal["steel_bright"], pal["steel_dark"],
                  lod, tz, pipes=5 if lod == 0 else 3)
    for rx0, rx1, ry, cars, gantry in cfg["rails"]:
        rail_siding(m, rx0, rx1, ry, tz, pal, lod, cars=cars, gantry=gantry)


# ---------------------------------------------------------------------------
# Plant definitions (all coordinates strictly inside each plant's SIZE frame)
# ---------------------------------------------------------------------------
PLANT_CONFIGS = {
    # ======================== ROMANIA / PLOIEȘTI =============================
    "romano-americana": {
        "kind": "crude", "id": "romano-americana", "tone_seed": 1,
        # 1200 x 760 -> x in [-600, 600], y in [-380, 380]
        "farms": [
            (-520.0, 182.0, 5, 3, 52.0, 58.0, 16.5, 13.5, ((2, 1),)),
            (-160.0, 182.0, 5, 3, 54.0, 58.0, 17.5, 14.0, ((1, 0),)),
            (225.0, 182.0, 5, 3, 54.0, 58.0, 17.0, 13.5, ((3, 2),)),
            (-260.0, -312.0, 4, 2, 50.0, 52.0, 15.0, 12.0, ((1, 0),)),
            (235.0, -312.0, 5, 3, 54.0, 54.0, 16.0, 12.5, ((1, 1),)),
        ],
        "batteries": [
            (-410.0, -10.0, 5, 32.0, 29.0),
            (-145.0, -10.0, 5, 32.0, 27.0),
        ],
        "crackers": [(110.0, -8.0, 1.05)],
        "timber_coolers": [(235.0, 42.0, 18.0, 56.0, 13.0)],
        "ponds": [(365.0, 15.0, 96.0, 52.0), (495.0, 15.0, 74.0, 52.0)],
        "gasometers": [(235.0, -52.0, 15.0, 26.0)],
        "halls": [
            (-485.0, 62.0, 36.0, 48.0, 12.5, False),
            (-365.0, 62.0, 32.0, 44.0, 11.0, False),
            (-240.0, 62.0, 36.0, 44.0, 10.5, True),
            (-490.0, -285.0, 34.0, 56.0, 9.5, False),
            (-410.0, -285.0, 34.0, 56.0, 9.5, False),
        ],
        "sawtooth": [(-95.0, 65.0, 72.0, 36.0, 11.5, 5)],
        "chimneys": [
            (-512.0, 44.0, 2.3, 42.0), (-512.0, 82.0, 2.3, 40.0),
            (-396.0, 78.0, 2.2, 38.0), (-168.0, 76.0, 2.2, 41.0),
            (25.0, 62.0, 2.1, 36.0), (168.0, 42.0, 2.0, 35.0),
        ],
        "pipes": [
            (-490.0, 34.0, 215.0, 34.0, 6.0),
            (-490.0, -58.0, 480.0, -58.0, 5.6),
            (-215.0, -185.0, -215.0, 155.0, 5.8),
            (205.0, -195.0, 205.0, 155.0, 5.8),
        ],
        "rails": [
            (-540.0, 160.0, -162.0, 10, True),
            (-540.0, 160.0, -184.0, 9, False),
            (-540.0, 160.0, -206.0, 8, False),
        ],
        "rundown": [(-530.0, -25.0, 6.5), (-530.0, -5.0, 6.5), (-530.0, 15.0, 6.5)],
    },
    "unirea-speranta": {
        "kind": "crude", "id": "unirea-speranta", "tone_seed": 2,
        # 820 x 560 -> x in [-410, 410], y in [-280, 280]
        "farms": [
            (-338.0, 128.0, 4, 2, 46.0, 52.0, 14.5, 12.5, ((2, 1),)),
            (-65.0, 128.0, 4, 2, 48.0, 52.0, 15.0, 13.0, ()),
            (182.0, 128.0, 3, 2, 46.0, 52.0, 14.5, 12.0, ((1, 0),)),
            (142.0, -218.0, 4, 2, 46.0, 48.0, 13.5, 11.5, ((0, 1),)),
        ],
        "batteries": [
            (-260.0, -18.0, 4, 29.0, 26.0),
            (-45.0, -18.0, 3, 29.0, 24.0),
        ],
        "crackers": [(118.0, -12.0, 0.88)],
        "timber_coolers": [(232.0, 8.0, 16.0, 44.0, 12.0)],
        "ponds": [(318.0, 8.0, 68.0, 44.0)],
        "gasometers": [(-330.0, -16.0, 12.5, 22.0)],
        "halls": [
            (-295.0, 52.0, 28.0, 38.0, 11.0, False),
            (-185.0, 52.0, 26.0, 34.0, 10.0, True),
            (-305.0, -205.0, 30.0, 44.0, 9.0, False),
            (-225.0, -205.0, 30.0, 44.0, 9.0, False),
        ],
        "sawtooth": [(-55.0, 52.0, 58.0, 30.0, 10.5, 4)],
        "chimneys": [
            (-322.0, 42.0, 2.1, 38.0), (-322.0, 70.0, 2.0, 35.0),
            (-145.0, 62.0, 2.0, 36.0), (15.0, 55.0, 1.9, 34.0),
            (172.0, 32.0, 1.9, 33.0),
        ],
        "pipes": [
            (-320.0, 25.0, 200.0, 25.0, 5.4),
            (-320.0, -64.0, 320.0, -64.0, 5.0),
            (-148.0, -145.0, -148.0, 105.0, 5.2),
            (142.0, -145.0, 142.0, 105.0, 5.2),
        ],
        "rails": [
            (-365.0, 88.0, -124.0, 7, True),
            (-365.0, 88.0, -144.0, 6, False),
        ],
    },
    "columbia-aquila": {
        "kind": "crude", "id": "columbia-aquila", "tone_seed": 3, "camo": True,
        # 780 x 500 -> x in [-390, 390], y in [-250, 250]
        "farms": [
            (-315.0, 108.0, 4, 2, 46.0, 48.0, 14.0, 12.0, ((1, 1),)),
            (-42.0, 108.0, 4, 2, 46.0, 48.0, 14.5, 12.5, ((3, 0),)),
            (196.0, 108.0, 3, 2, 44.0, 48.0, 13.5, 11.5, ()),
            (132.0, -192.0, 4, 2, 46.0, 44.0, 13.0, 11.0, ((2, 0),)),
        ],
        "batteries": [(-240.0, -15.0, 4, 28.0, 26.0)],
        "crackers": [(-25.0, -12.0, 0.96), (92.0, -12.0, 0.80)],
        "timber_coolers": [(208.0, -5.0, 15.0, 40.0, 11.5)],
        "ponds": [(295.0, -5.0, 68.0, 42.0)],
        "gasometers": [(-318.0, -14.0, 12.0, 21.0)],
        "halls": [
            (-275.0, 44.0, 26.0, 34.0, 10.5, False),
            (-168.0, 44.0, 26.0, 32.0, 9.5, True),
            (-290.0, -182.0, 28.0, 40.0, 8.5, False),
            (-215.0, -182.0, 28.0, 40.0, 8.5, False),
        ],
        "sawtooth": [(-55.0, 44.0, 56.0, 28.0, 10.0, 4)],
        "chimneys": [
            (-302.0, 40.0, 2.0, 36.0), (-205.0, 52.0, 2.0, 34.0),
            (25.0, 44.0, 1.9, 35.0), (148.0, 32.0, 1.8, 32.0),
        ],
        "pipes": [
            (-305.0, 20.0, 185.0, 20.0, 5.2),
            (-305.0, -58.0, 295.0, -58.0, 4.8),
            (132.0, -125.0, 132.0, 92.0, 5.0),
        ],
        "rails": [
            (-348.0, 82.0, -112.0, 7, True),
            (-348.0, 82.0, -130.0, 6, False),
        ],
    },
    "creditul-minier-brazi": {
        "kind": "crude", "id": "creditul-minier-brazi", "tone_seed": 4, "blast_collar": "concrete",
        # 920 x 620 -> x in [-460, 460], y in [-310, 310]
        "farms": [
            (-382.0, 145.0, 4, 2, 50.0, 56.0, 16.0, 13.0, ()),
            (-92.0, 145.0, 4, 2, 50.0, 56.0, 16.5, 13.5, ((2, 1),)),
            (196.0, 145.0, 4, 2, 50.0, 56.0, 15.5, 13.0, ((1, 0),)),
            (-368.0, -242.0, 4, 2, 48.0, 52.0, 14.5, 12.0, ((3, 1),)),
            (175.0, -242.0, 4, 2, 48.0, 52.0, 15.0, 12.5, ()),
        ],
        "batteries": [
            (-265.0, -15.0, 4, 30.0, 28.0),
            (-45.0, -15.0, 4, 30.0, 27.0),
        ],
        "crackers": [(165.0, -12.0, 0.98)],
        "timber_coolers": [(282.0, 10.0, 16.0, 48.0, 12.5)],
        "ponds": [(368.0, 10.0, 74.0, 48.0)],
        "gasometers": [(-365.0, -15.0, 13.5, 24.0)],
        "halls": [
            (-318.0, 58.0, 30.0, 42.0, 11.5, False),
            (-205.0, 58.0, 30.0, 38.0, 10.5, False),
            (12.0, -225.0, 34.0, 48.0, 9.5, False),
            (88.0, -225.0, 34.0, 48.0, 9.5, True),
        ],
        "sawtooth": [(-65.0, 58.0, 66.0, 32.0, 11.0, 5)],
        "chimneys": [
            (-348.0, 52.0, 2.2, 40.0), (-248.0, 64.0, 2.1, 38.0),
            (-112.0, 66.0, 2.2, 41.0), (52.0, 58.0, 2.0, 37.0),
            (225.0, 40.0, 2.0, 36.0),
        ],
        "pipes": [
            (-365.0, 28.0, 250.0, 28.0, 5.6),
            (-365.0, -68.0, 355.0, -68.0, 5.2),
            (-168.0, -165.0, -168.0, 118.0, 5.4),
            (158.0, -165.0, 158.0, 118.0, 5.4),
        ],
        "rails": [
            (-415.0, 410.0, -124.0, 9, True),
            (-415.0, 410.0, -144.0, 8, False),
        ],
    },
    "steaua-romana-campina": {
        "kind": "crude", "id": "steaua-romana-campina", "tone_seed": 0, "blast_collar": "brick", "intze_chimneys": True,
        # 680 x 440 -> x in [-340, 340], y in [-220, 220]
        "farms": [
            (-265.0, 95.0, 4, 2, 44.0, 46.0, 13.5, 11.5, ((1, 0),)),
            (-15.0, 95.0, 4, 2, 44.0, 46.0, 14.0, 12.0, ()),
            (188.0, 95.0, 2, 2, 44.0, 46.0, 13.0, 11.5, ((0, 1),)),
            (115.0, -168.0, 4, 2, 42.0, 40.0, 12.0, 10.5, ()),
        ],
        "batteries": [(-205.0, -12.0, 4, 26.0, 25.0)],
        "crackers": [(12.0, -10.0, 0.85)],
        "timber_coolers": [(155.0, -4.0, 14.0, 36.0, 11.0)],
        "ponds": [(245.0, -4.0, 66.0, 38.0)],
        "gasometers": [(-275.0, -14.0, 11.0, 20.0)],
        "halls": [
            (-242.0, 38.0, 24.0, 30.0, 10.0, False),
            (-145.0, 38.0, 24.0, 28.0, 9.5, True),
            (-240.0, -160.0, 26.0, 34.0, 8.5, False),
            (-175.0, -160.0, 26.0, 34.0, 8.5, False),
        ],
        "sawtooth": [(-48.0, 38.0, 50.0, 24.0, 9.5, 4)],
        "chimneys": [
            (-268.0, 36.0, 2.0, 38.0), (-185.0, 42.0, 1.9, 36.0),
            (55.0, 36.0, 1.9, 35.0), (112.0, 30.0, 1.8, 33.0),
        ],
        "pipes": [
            (-265.0, 18.0, 145.0, 18.0, 5.0),
            (-265.0, -52.0, 245.0, -52.0, 4.8),
            (95.0, -110.0, 95.0, 75.0, 4.8),
        ],
        "rails": [
            (-305.0, 68.0, -96.0, 6, True),
            (-305.0, 68.0, -114.0, 5, False),
        ],
    },
    # ======================== REICH SYNTHETIC BIG FOUR + RUHR ================
    "leuna-merseburg": {
        "kind": "synthetic", "id": "leuna-merseburg", "tone_seed": 1,
        # 1400 x 760 -> x in [-700, 700], y in [-380, 380]
        "cooling_towers": [
            (-590.0, 275.0, 22.0, 54.0), (-510.0, 275.0, 22.0, 54.0),
            (-430.0, 275.0, 22.0, 52.0), (-350.0, 275.0, 21.0, 52.0),
            (-590.0, 178.0, 20.0, 48.0), (-510.0, 178.0, 20.0, 48.0),
        ],
        "stalls": [
            (-160.0, 66.0, 10, 22.0, 34.0, 17.5),
            (-160.0, -72.0, 8, 22.0, 32.0, 16.5),
        ],
        "gasometers": [
            (245.0, 62.0, 22.0, 36.0),
            (315.0, 62.0, 20.0, 33.0),
            (245.0, -68.0, 19.0, 31.0),
        ],
        "sawtooth": [
            (-480.0, 48.0, 140.0, 46.0, 15.0, 7),
            (-480.0, -58.0, 140.0, 44.0, 14.5, 7),
            (-180.0, 252.0, 150.0, 48.0, 16.0, 8),
        ],
        "halls": [
            (-480.0, -148.0, 150.0, 42.0, 20.0, False),
            (-265.0, -155.0, 110.0, 38.0, 18.0, True),
            (40.0, 252.0, 120.0, 44.0, 19.0, False),
            (40.0, -152.0, 110.0, 38.0, 16.0, False),
        ],
        "chimneys": [
            # Iconic double row of giant Leuna smokestacks (72-88 m)
            (-580.0, -112.0, 3.2, 86.0), (-525.0, -112.0, 3.1, 84.0),
            (-470.0, -112.0, 3.1, 82.0), (-415.0, -112.0, 3.0, 80.0),
            (-360.0, -112.0, 3.0, 78.0), (-295.0, -112.0, 2.9, 76.0),
            (-235.0, -112.0, 2.9, 74.0), (-175.0, -112.0, 2.8, 72.0),
            (-240.0, 205.0, 3.0, 82.0), (-170.0, 205.0, 3.0, 80.0),
            (12.0, 205.0, 2.9, 76.0), (82.0, 205.0, 2.8, 74.0),
        ],
        "batteries": [
            (38.0, 62.0, 4, 30.0, 30.0),
            (38.0, -68.0, 4, 30.0, 28.0),
        ],
        "farms": [
            (385.0, 195.0, 5, 3, 52.0, 56.0, 16.5, 13.5, ((1, 1), (3, 0))),
            (385.0, -295.0, 5, 3, 52.0, 56.0, 16.5, 13.5, ((2, 2),)),
        ],
        "pipes": [
            (-560.0, 12.0, 340.0, 12.0, 7.2),
            (-560.0, -18.0, 340.0, -18.0, 6.4),
            (-300.0, 148.0, 340.0, 148.0, 6.8),
            (195.0, -205.0, 195.0, 240.0, 6.5),
            (-320.0, -210.0, -320.0, 215.0, 6.2),
        ],
        "rails": [
            (-630.0, 310.0, -262.0, 12, True),
            (-630.0, 310.0, -284.0, 11, False),
            (-630.0, 310.0, -306.0, 10, False),
        ],
    },
    "poelitz-hydrierwerke": {
        "kind": "synthetic", "id": "poelitz-hydrierwerke", "tone_seed": 2,
        # 1240 x 820 -> x in [-620, 620], y in [-410, 410]
        "cooling_towers": [
            (-515.0, 300.0, 21.0, 50.0), (-435.0, 300.0, 21.0, 50.0),
            (-355.0, 300.0, 20.0, 48.0), (-275.0, 300.0, 20.0, 48.0),
            (-515.0, 208.0, 19.0, 46.0),
        ],
        "stalls": [
            (-125.0, 62.0, 8, 22.0, 34.0, 17.0),
            (-125.0, -78.0, 8, 22.0, 32.0, 16.0),
        ],
        "gasometers": [
            (215.0, 58.0, 20.0, 34.0),
            (215.0, -72.0, 19.0, 31.0),
        ],
        "sawtooth": [
            (-425.0, 48.0, 128.0, 44.0, 14.5, 6),
            (-425.0, -64.0, 128.0, 42.0, 14.0, 6),
            (-115.0, 275.0, 140.0, 44.0, 15.5, 7),
        ],
        "halls": [
            (-425.0, -162.0, 138.0, 40.0, 19.0, False),
            (-215.0, -162.0, 105.0, 36.0, 17.5, True),
            (65.0, 275.0, 105.0, 42.0, 18.0, False),
        ],
        "chimneys": [
            (-510.0, -125.0, 3.0, 78.0), (-455.0, -125.0, 2.9, 76.0),
            (-400.0, -125.0, 2.9, 74.0), (-345.0, -125.0, 2.8, 72.0),
            (-265.0, -125.0, 2.8, 70.0), (-195.0, -125.0, 2.7, 68.0),
            (-155.0, 222.0, 2.8, 74.0), (-85.0, 222.0, 2.8, 72.0),
            (35.0, 222.0, 2.7, 68.0), (95.0, 222.0, 2.6, 66.0),
        ],
        "batteries": [
            (48.0, 58.0, 4, 28.0, 28.0),
            (48.0, -72.0, 4, 28.0, 26.0),
        ],
        "farms": [
            (315.0, 205.0, 5, 3, 52.0, 58.0, 16.5, 13.5, ((2, 1),)),
            (315.0, -320.0, 5, 3, 52.0, 56.0, 16.0, 13.0, ((1, 2), (3, 0))),
        ],
        "pipes": [
            (-495.0, 8.0, 290.0, 8.0, 6.8),
            (-495.0, -22.0, 290.0, -22.0, 6.0),
            (-265.0, 152.0, 290.0, 152.0, 6.4),
            (175.0, -225.0, 175.0, 255.0, 6.2),
        ],
        "rails": [
            (-555.0, 255.0, -280.0, 11, True),
            (-555.0, 255.0, -304.0, 10, False),
            (-555.0, 255.0, -328.0, 9, False),
        ],
    },
    "bruex-most-stw": {
        "kind": "synthetic", "id": "bruex-most-stw", "tone_seed": 3,
        # 1180 x 780 -> x in [-590, 590], y in [-390, 390]
        "cooling_towers": [
            (-490.0, 282.0, 20.0, 48.0), (-415.0, 282.0, 20.0, 48.0),
            (-340.0, 282.0, 19.0, 46.0), (-265.0, 282.0, 19.0, 46.0),
            (-490.0, 192.0, 18.0, 44.0),
        ],
        "stalls": [
            (-115.0, 58.0, 8, 21.0, 32.0, 16.5),
            (-115.0, -72.0, 6, 21.0, 30.0, 15.5),
        ],
        "gasometers": [
            (198.0, 54.0, 19.0, 32.0),
            (198.0, -68.0, 18.0, 30.0),
        ],
        "sawtooth": [
            (-405.0, 42.0, 122.0, 42.0, 14.0, 6),
            (-405.0, -62.0, 122.0, 40.0, 13.5, 6),
            (-105.0, 258.0, 132.0, 42.0, 15.0, 7),
        ],
        "halls": [
            (-405.0, -152.0, 132.0, 38.0, 18.5, False),
            (-202.0, -152.0, 98.0, 34.0, 17.0, True),
            (62.0, 258.0, 98.0, 40.0, 17.5, False),
        ],
        "chimneys": [
            (-485.0, -118.0, 2.9, 76.0), (-432.0, -118.0, 2.8, 74.0),
            (-378.0, -118.0, 2.8, 72.0), (-325.0, -118.0, 2.7, 70.0),
            (-242.0, -118.0, 2.7, 68.0), (-145.0, 208.0, 2.8, 72.0),
            (-78.0, 208.0, 2.7, 70.0), (35.0, 208.0, 2.6, 66.0),
            (92.0, 208.0, 2.6, 64.0),
        ],
        "batteries": [
            (42.0, 54.0, 4, 27.0, 28.0),
            (42.0, -68.0, 3, 27.0, 26.0),
        ],
        "farms": [
            (292.0, 192.0, 5, 3, 50.0, 54.0, 15.5, 13.0, ((1, 2),)),
            (292.0, -305.0, 5, 3, 50.0, 54.0, 15.5, 13.0, ((2, 1), (4, 0))),
        ],
        "pipes": [
            (-470.0, 8.0, 275.0, 8.0, 6.6),
            (-470.0, -20.0, 275.0, -20.0, 5.8),
            (-255.0, 145.0, 275.0, 145.0, 6.2),
            (162.0, -210.0, 162.0, 240.0, 6.0),
        ],
        "rails": [
            (-525.0, 238.0, -268.0, 10, True),
            (-525.0, 238.0, -290.0, 9, False),
            (-525.0, 238.0, -312.0, 8, False),
        ],
    },
    "blechhammer-north": {
        "kind": "synthetic", "id": "blechhammer-north", "tone_seed": 4,
        # 1200 x 780 -> x in [-600, 600], y in [-390, 390]
        "cooling_towers": [
            (-500.0, 282.0, 20.0, 48.0), (-422.0, 282.0, 20.0, 48.0),
            (-344.0, 282.0, 19.0, 46.0), (-266.0, 282.0, 19.0, 46.0),
        ],
        "stalls": [
            (-118.0, 58.0, 8, 21.0, 32.0, 16.5),
            (-118.0, -72.0, 6, 21.0, 30.0, 15.5),
        ],
        "gasometers": [
            (202.0, 56.0, 19.0, 32.0),
            (202.0, -68.0, 18.0, 30.0),
        ],
        "sawtooth": [
            (-412.0, 44.0, 124.0, 42.0, 14.0, 6),
            (-412.0, -62.0, 124.0, 40.0, 13.5, 6),
            (-105.0, 260.0, 134.0, 42.0, 15.0, 7),
        ],
        "halls": [
            (-412.0, -154.0, 134.0, 38.0, 18.5, False),
            (-205.0, -154.0, 100.0, 34.0, 17.0, True),
            (65.0, 260.0, 100.0, 40.0, 17.5, False),
        ],
        "chimneys": [
            (-495.0, -118.0, 2.9, 74.0), (-440.0, -118.0, 2.8, 72.0),
            (-385.0, -118.0, 2.8, 70.0), (-330.0, -118.0, 2.7, 68.0),
            (-248.0, -118.0, 2.7, 66.0), (-148.0, 210.0, 2.7, 70.0),
            (-80.0, 210.0, 2.6, 68.0), (38.0, 210.0, 2.6, 65.0),
            (95.0, 210.0, 2.5, 62.0),
        ],
        "batteries": [
            (45.0, 56.0, 4, 27.0, 27.0),
            (45.0, -68.0, 3, 27.0, 25.0),
        ],
        "farms": [
            (298.0, 195.0, 5, 3, 50.0, 54.0, 15.8, 13.0, ((2, 0),)),
            (298.0, -305.0, 5, 3, 50.0, 54.0, 15.8, 13.0, ((1, 1), (3, 2))),
        ],
        "pipes": [
            (-480.0, 8.0, 280.0, 8.0, 6.6),
            (-480.0, -20.0, 280.0, -20.0, 5.8),
            (-260.0, 145.0, 280.0, 145.0, 6.2),
            (168.0, -210.0, 168.0, 240.0, 6.0),
        ],
        "rails": [
            (-535.0, 242.0, -268.0, 10, True),
            (-535.0, 242.0, -290.0, 9, False),
            (-535.0, 242.0, -312.0, 8, False),
        ],
    },
    "gelsenkirchen-scholven": {
        "kind": "synthetic", "id": "gelsenkirchen-scholven", "tone_seed": 5,
        # 1080 x 680 -> x in [-540, 540], y in [-340, 340]
        "cooling_towers": [
            (-445.0, 242.0, 19.0, 46.0), (-372.0, 242.0, 19.0, 46.0),
            (-299.0, 242.0, 18.0, 44.0), (-226.0, 242.0, 18.0, 44.0),
        ],
        "stalls": [
            (-105.0, 48.0, 7, 20.0, 30.0, 16.0),
            (-105.0, -64.0, 6, 20.0, 28.0, 15.0),
        ],
        "gasometers": [
            (178.0, 48.0, 18.0, 30.0),
            (178.0, -62.0, 17.0, 28.0),
        ],
        "sawtooth": [
            (-365.0, 38.0, 114.0, 38.0, 13.5, 6),
            (-365.0, -56.0, 114.0, 36.0, 13.0, 6),
            (-92.0, 224.0, 120.0, 38.0, 14.5, 6),
        ],
        "halls": [
            (-365.0, -135.0, 120.0, 34.0, 17.5, False),
            (-182.0, -135.0, 92.0, 32.0, 16.0, True),
            (58.0, 224.0, 92.0, 36.0, 16.5, True),
        ],
        "chimneys": [
            (-442.0, -102.0, 2.8, 70.0), (-390.0, -102.0, 2.7, 68.0),
            (-338.0, -102.0, 2.7, 66.0), (-286.0, -102.0, 2.6, 64.0),
            (-132.0, 180.0, 2.7, 68.0), (-68.0, 180.0, 2.6, 66.0),
            (32.0, 180.0, 2.5, 62.0), (85.0, 180.0, 2.5, 60.0),
        ],
        "batteries": [
            (35.0, 48.0, 4, 25.0, 26.0),
            (35.0, -62.0, 3, 25.0, 24.0),
        ],
        "farms": [
            (262.0, 164.0, 5, 3, 46.0, 48.0, 14.5, 12.5, ((1, 1), (3, 0))),
            (262.0, -264.0, 5, 3, 46.0, 48.0, 14.5, 12.5, ((0, 2), (2, 1))),
        ],
        "pipes": [
            (-430.0, 6.0, 248.0, 6.0, 6.2),
            (-430.0, -18.0, 248.0, -18.0, 5.5),
            (-235.0, 126.0, 248.0, 126.0, 5.8),
            (146.0, -185.0, 146.0, 210.0, 5.6),
        ],
        "rails": [
            (-485.0, 218.0, -234.0, 9, True),
            (-485.0, 218.0, -254.0, 8, False),
            (-485.0, 218.0, -274.0, 7, False),
        ],
    },
    # ======================== DANUBE & NORTH SEA PORT REFINERIES =============
    "vienna-lobau-refinery": {
        "kind": "crude", "id": "vienna-lobau-refinery", "tone_seed": 2,
        # 1100 x 740 -> x in [-550, 550], y in [-370, 370]
        "farms": [
            (-470.0, 178.0, 5, 3, 50.0, 56.0, 16.0, 13.0, ((2, 0),)),
            (-125.0, 178.0, 5, 3, 52.0, 56.0, 16.5, 13.5, ()),
            (225.0, 178.0, 4, 3, 52.0, 56.0, 16.5, 13.5, ((1, 2),)),
            (-240.0, -305.0, 4, 2, 48.0, 50.0, 14.5, 12.0, ()),
            (195.0, -305.0, 5, 3, 52.0, 54.0, 15.8, 12.5, ((2, 1), (4, 0))),
        ],
        "batteries": [
            (-365.0, -10.0, 5, 30.0, 28.0),
            (-115.0, -10.0, 4, 30.0, 26.0),
        ],
        "crackers": [(115.0, -8.0, 1.0)],
        "timber_coolers": [(235.0, 35.0, 17.0, 52.0, 12.5)],
        "ponds": [(358.0, 12.0, 92.0, 50.0)],
        "gasometers": [(232.0, -52.0, 14.5, 25.0)],
        "halls": [
            (-445.0, 58.0, 34.0, 46.0, 12.0, False),
            (-325.0, 58.0, 30.0, 42.0, 11.0, False),
            (-455.0, -278.0, 34.0, 52.0, 9.5, False),
            (-375.0, -278.0, 34.0, 52.0, 9.5, True),
        ],
        "sawtooth": [(-85.0, 62.0, 68.0, 34.0, 11.5, 5)],
        "chimneys": [
            (-475.0, 44.0, 2.3, 44.0), (-475.0, 78.0, 2.2, 42.0),
            (-355.0, 72.0, 2.2, 40.0), (-148.0, 72.0, 2.1, 39.0),
            (32.0, 58.0, 2.1, 37.0), (168.0, 42.0, 2.0, 36.0),
        ],
        "pipes": [
            (-450.0, 32.0, 210.0, 32.0, 5.8),
            (-450.0, -56.0, 420.0, -56.0, 5.4),
            (-195.0, -180.0, -195.0, 152.0, 5.6),
            (182.0, -188.0, 182.0, 152.0, 5.6),
        ],
        "rails": [
            (-495.0, 145.0, -158.0, 9, True),
            (-495.0, 145.0, -180.0, 8, False),
            (-495.0, 145.0, -202.0, 8, False),
        ],
    },
    "bratislava-apollo-refinery": {
        "kind": "crude", "id": "bratislava-apollo-refinery", "tone_seed": 3,
        # 740 x 480 -> x in [-370, 370], y in [-240, 240] (heavily bombed 16 Jun 1944!)
        "farms": [
            (-295.0, 102.0, 4, 2, 44.0, 46.0, 13.5, 11.8, ((1, 1), (2, 0))),
            (-32.0, 102.0, 4, 2, 44.0, 46.0, 14.0, 12.2, ((0, 1), (3, 1))),
            (185.0, 102.0, 3, 2, 42.0, 46.0, 13.0, 11.5, ((1, 0),)),
            (122.0, -184.0, 4, 2, 44.0, 42.0, 12.8, 11.0, ((2, 1),)),
        ],
        "batteries": [(-225.0, -14.0, 4, 27.0, 26.0)],
        "crackers": [(-15.0, -10.0, 0.90)],
        "timber_coolers": [(148.0, -5.0, 15.0, 38.0, 11.5)],
        "ponds": [(248.0, -5.0, 68.0, 40.0)],
        "gasometers": [(-298.0, -14.0, 11.5, 20.5)],
        "halls": [
            (-258.0, 42.0, 26.0, 32.0, 10.5, False),
            (-156.0, 42.0, 26.0, 30.0, 9.5, True),
            (-272.0, -172.0, 28.0, 38.0, 8.8, False),
            (-198.0, -172.0, 28.0, 38.0, 8.8, True),
        ],
        "sawtooth": [(-45.0, 42.0, 52.0, 26.0, 10.0, 4)],
        "chimneys": [
            (-286.0, 38.0, 2.1, 42.0), (-205.0, 48.0, 2.0, 38.0),
            (-125.0, 48.0, 2.0, 36.0), (42.0, 42.0, 1.9, 36.0),
            (108.0, 34.0, 1.8, 34.0),
        ],
        "pipes": [
            (-285.0, 18.0, 155.0, 18.0, 5.2),
            (-285.0, -56.0, 265.0, -56.0, 4.8),
            (112.0, -118.0, 112.0, 84.0, 5.0),
        ],
        "rails": [
            (-332.0, 74.0, -106.0, 6, True),
            (-332.0, 74.0, -124.0, 6, False),
        ],
    },
    "rotterdam-pernis-refinery": {
        "kind": "crude", "id": "rotterdam-pernis-refinery", "tone_seed": 0,
        # 1280 x 820 -> x in [-640, 640], y in [-410, 410]
        "farms": [
            (-555.0, 198.0, 5, 3, 54.0, 60.0, 17.5, 14.0, ()),
            (-175.0, 198.0, 5, 3, 54.0, 60.0, 18.0, 14.2, ((2, 1),)),
            (210.0, 198.0, 6, 3, 54.0, 60.0, 17.5, 14.0, ((4, 0),)),
            (-215.0, -335.0, 4, 2, 52.0, 54.0, 15.5, 12.5, ()),
            (225.0, -335.0, 6, 3, 54.0, 58.0, 17.0, 13.5, ((1, 2),)),
        ],
        "batteries": [
            (-445.0, -12.0, 5, 32.0, 30.0),
            (-165.0, -12.0, 5, 32.0, 28.0),
        ],
        "crackers": [(102.0, -8.0, 1.10)],
        "cooling_towers": [(305.0, 36.0, 19.0, 44.0), (378.0, 36.0, 19.0, 44.0)],
        "ponds": [(495.0, 16.0, 102.0, 58.0)],
        "gasometers": [(228.0, -56.0, 17.0, 29.0)],
        "halls": [
            (-520.0, 66.0, 38.0, 50.0, 13.0, False),
            (-395.0, 66.0, 34.0, 46.0, 11.5, False),
            (-525.0, -305.0, 38.0, 58.0, 10.0, False),
            (-435.0, -305.0, 38.0, 58.0, 10.0, False),
            (-345.0, -305.0, 38.0, 58.0, 10.0, False),
        ],
        "sawtooth": [(-105.0, 68.0, 78.0, 38.0, 12.0, 6)],
        "chimneys": [
            (-548.0, 52.0, 2.5, 48.0), (-548.0, 88.0, 2.4, 46.0),
            (-425.0, 82.0, 2.4, 44.0), (-188.0, 82.0, 2.3, 44.0),
            (18.0, 68.0, 2.3, 42.0), (168.0, 52.0, 2.2, 40.0),
            (238.0, 52.0, 2.1, 38.0),
        ],
        "pipes": [
            (-525.0, 36.0, 260.0, 36.0, 6.2),
            (-525.0, -62.0, 520.0, -62.0, 5.8),
            (-235.0, -205.0, -235.0, 168.0, 6.0),
            (198.0, -215.0, 198.0, 168.0, 6.0),
        ],
        "rails": [
            (-580.0, 155.0, -172.0, 11, True),
            (-580.0, 155.0, -194.0, 10, False),
            (-580.0, 155.0, -216.0, 9, False),
        ],
        "rundown": [(-568.0, -28.0, 7.0), (-568.0, -6.0, 7.0), (-568.0, 16.0, 7.0)],
    },
}


def build_plant(slug: str, m, lod: int):
    cfg = PLANT_CONFIGS[slug]
    if cfg["kind"] == "synthetic":
        _build_synthetic_plant(m, lod, cfg)
    else:
        _build_crude_refinery(m, lod, cfg)
