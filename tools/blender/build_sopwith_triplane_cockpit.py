"""Build the Sopwith Triplane open-cockpit 3D hero cockpit GLB (Spec 0177).

100% original procedural geometry, seamless OpenGL +Y normal-mapped mahogany/spruce/brass/
leather PBR surface maps + baked ContactAO, and 2048x2048 RNAS Imperial Clerget 9B dial &
placard atlas calibrated 1:1 to `FighterCockpit.cs` `Fit.Ww1Scout` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_sopwith_triplane_cockpit.py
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
    metric=False, is_rotary=True, max_rpm=1250, vne_unit=155, fuel_litres=92, nation_tag="UK",
)
PLACARDS = {
    "Limits": ("SOPWITH TRIPLANE · CLERGET 9B 130 HP", "VNE 155 MPH · 1250 RPM MAX · TAIL TRIM", 4.2, "dark"),
    "Power": ("THROTTLE · FINE ADJUSTMENT", "SHIFT+E BLIP SWITCH", 3.4, "dark"),
    "Ignition": ("MAGNETO · CASTOR OIL", "M1 · M2 · PULSOMETER", 3.4, "dark"),
}

SPEC = Ww1CockpitSpec(
    aircraft_id="sopwith-triplane",
    display_name="Sopwith Triplane",
    seed=191703,
    metric=False,
    is_rotary=True,
    has_trim_wheel=True,
    twin_guns=False,
    aldis_sight=False,
    donor_has_guns=True,
    eye_blender=(0.0, -0.520, 0.675),
    tub_y_rear=-0.76,
    tub_y_front=0.00,
    tub_z_floor=-0.110,
    tub_z_top=0.470,
    tub_max_hw=0.285,
    panel_y_mid=-0.130,
    panel_z_mid=0.355,
    panel_hw=0.265,
    panel_z_bot=0.215,
    panel_z_top=0.495,
    panel_cant=0.44,
    # Exact match to upgrade_ww1_weapons_and_sights.py WW1_UPGRADE_SPECS["sopwith-triplane"]!
    ws_bot_z=0.505,
    ws_top_z=0.646,
    ws_ctr_hw_bot=0.114,
    ws_ctr_hw_top=0.102,
    ws_ctr_y_bot=-0.160,
    ws_ctr_y_top=-0.230,
    ws_side_hw_bot=0.204,
    ws_side_hw_top=0.180,
    ws_side_y_bot=-0.270,
    ws_side_y_top=-0.325,
    dials=DIALS,
    arcs=ARCS,
    placards=PLACARDS,
    wood_theme="mahogany",
    optical_disc_y=-0.100,
    optical_disc_r=0.0218,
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
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/sopwith-triplane/model/sopwith-triplane_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/sopwith-triplane/model/sopwith-triplane_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_ww1_cockpit_glb(SPEC, args.exterior, args.output, args.atlas)
