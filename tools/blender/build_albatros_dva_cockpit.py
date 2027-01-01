"""Build the Albatros D.Va open-cockpit 3D hero cockpit GLB (Spec 0176).

100% original procedural geometry, seamless OpenGL +Y normal-mapped birch-plywood/mahogany/
brass/leather PBR surface maps + baked ContactAO, and 2048x2048 Imperial German metric
Mercedes D.IIIaü dial & placard atlas calibrated 1:1 to `FighterCockpit.cs` `Fit.Ww1Scout`
(Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_albatros_dva_cockpit.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ww1_cockpit_common import (  # noqa: E402
    Ww1CockpitSpec,
    build_ww1_cockpit_glb,
    generate_ww1_atlas,
    generate_ww1_surface_maps,
    make_default_ww1_dials,
)

DIALS, ARCS = make_default_ww1_dials(
    metric=True, is_rotary=False, max_rpm=1400, vne_unit=240, fuel_litres=103, nation_tag="DE",
)
PLACARDS = {
    "Limits": ("ALBATROS D.VA · MERCEDES D.IIIAU 180 PS", "VNE 240 KM/H · 1400 U/MIN MAX", 4.2, "dark"),
    "Power": ("GASHEBEL · GEMISCH", "KUHLER · HAUPTBEHALTER", 3.4, "dark"),
    "Ignition": ("BOSCH MAGNET · WASSER", "MAX 98 C · DRUCKPUMPE", 3.4, "dark"),
}

SPEC = Ww1CockpitSpec(
    aircraft_id="albatros-dva",
    display_name="Albatros D.Va",
    seed=191753,
    metric=True,
    is_rotary=False,
    has_trim_wheel=False,
    twin_guns=True,
    aldis_sight=False,
    eye_blender=(0.0, -0.890, 0.775),
    tub_y_rear=-1.18,
    tub_y_front=-0.28,
    tub_z_floor=-0.33,
    tub_z_top=0.595,
    tub_max_hw=0.310,
    panel_y_mid=-0.430,
    panel_z_mid=0.455,
    panel_hw=0.285,
    panel_z_bot=0.300,
    panel_z_top=0.610,
    panel_cant=0.44,
    # Exact match to upgrade_ww1_weapons_and_sights.py WW1_UPGRADE_SPECS["albatros-dva"]!
    ws_bot_z=0.630,
    ws_top_z=0.758,
    ws_ctr_hw_bot=0.116,
    ws_ctr_hw_top=0.104,
    ws_ctr_y_bot=-0.435,
    ws_ctr_y_top=-0.505,
    ws_side_hw_bot=0.208,
    ws_side_hw_top=0.184,
    ws_side_y_bot=-0.555,
    ws_side_y_top=-0.610,
    dials=DIALS,
    arcs=ARCS,
    placards=PLACARDS,
    wood_theme="birch",
    optical_disc_y=-0.330,
    optical_disc_r=0.0132,
)


if __name__ == "__main__":
    if "--gen-maps-dir" in sys.argv:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_ww1_atlas(SPEC, gargs.atlas_out)
        generate_ww1_surface_maps(gargs.gen_maps_dir, SPEC.seed, SPEC.wood_theme)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/albatros-dva/model/albatros-dva_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/albatros-dva/model/albatros-dva_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_ww1_cockpit_glb(SPEC, args.exterior, args.output, args.atlas)
