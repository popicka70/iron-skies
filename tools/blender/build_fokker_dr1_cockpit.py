"""Build the Fokker Dr.I open-cockpit 3D hero cockpit GLB (Spec 0176).

100% original procedural geometry, seamless OpenGL +Y normal-mapped birch/mahogany/brass/leather
PBR surface maps + baked ContactAO, and 2048x2048 Imperial German metric Oberursel Ur.II dial
& placard atlas calibrated 1:1 to `FighterCockpit.cs` `Fit.Ww1Scout` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_fokker_dr1_cockpit.py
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
    metric=True, is_rotary=True, max_rpm=1200, vne_unit=245, fuel_litres=79, nation_tag="DE",
)
PLACARDS = {
    "Limits": ("FOK. DR.I · OBERURSEL UR.II 110 PS", "VNE 245 KM/H · 1200 U/MIN MAX", 4.2, "dark"),
    "Power": ("GAS · LUFTHEBEL", "SHIFT+E KNUPPEL-KONTAKT", 3.4, "dark"),
    "Ignition": ("BOSCH ZUNDUNG · OL", "M1 · M2 · PULSATOR", 3.4, "dark"),
}

SPEC = Ww1CockpitSpec(
    aircraft_id="fokker-dr1",
    display_name="Fokker Dr.I",
    seed=191711,
    metric=True,
    is_rotary=True,
    has_trim_wheel=False,
    twin_guns=True,
    aldis_sight=False,
    eye_blender=(0.0, -0.730, 0.720),
    tub_y_rear=-0.92,
    tub_y_front=-0.22,
    tub_z_floor=-0.29,
    tub_z_top=0.515,
    tub_max_hw=0.285,
    panel_y_mid=-0.340,
    panel_z_mid=0.395,
    panel_hw=0.265,
    panel_z_bot=0.250,
    panel_z_top=0.540,
    panel_cant=0.44,
    # Exact match to upgrade_ww1_weapons_and_sights.py WW1_UPGRADE_SPECS["fokker-dr1"]!
    ws_bot_z=0.545,
    ws_top_z=0.702,
    ws_ctr_hw_bot=0.114,
    ws_ctr_hw_top=0.102,
    ws_ctr_y_bot=-0.382,
    ws_ctr_y_top=-0.452,
    ws_side_hw_bot=0.205,
    ws_side_hw_top=0.180,
    ws_side_y_bot=-0.500,
    ws_side_y_top=-0.555,
    dials=DIALS,
    arcs=ARCS,
    placards=PLACARDS,
    wood_theme="birch",
    optical_disc_y=-0.280,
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
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/fokker-dr1/model/fokker-dr1_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/fokker-dr1/model/fokker-dr1_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_ww1_cockpit_glb(SPEC, args.exterior, args.output, args.atlas)
