"""Build the Sopwith F.1 Camel open-cockpit 3D hero cockpit GLB (Spec 0177).

100% original procedural geometry, seamless OpenGL +Y normal-mapped varnished mahogany/
spruce/brass/leather PBR surface maps + baked ContactAO, and 2048x2048 RFC Imperial Clerget
9B dial & placard atlas calibrated 1:1 to `FighterCockpit.cs` `Fit.Ww1Scout` (Protected
ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_sopwith_camel_cockpit.py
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
    metric=False, is_rotary=True, max_rpm=1250, vne_unit=165, fuel_litres=118, nation_tag="UK",
)
PLACARDS = {
    "Limits": ("SOPWITH F.1 CAMEL · CLERGET 9B 130 HP", "VNE 165 MPH · 1250 RPM MAX · CW ROTARY", 4.2, "dark"),
    "Power": ("THROTTLE · FINE ADJUSTMENT", "SHIFT+E BLIP SWITCH", 3.4, "dark"),
    "Ignition": ("MAGNETO · CASTOR OIL", "M1 · M2 · PULSOMETER", 3.4, "dark"),
}

SPEC = Ww1CockpitSpec(
    aircraft_id="sopwith-camel",
    display_name="Sopwith F.1 Camel",
    seed=191706,
    metric=False,
    is_rotary=True,
    has_trim_wheel=False,
    twin_guns=True,
    aldis_sight=False,  # Donor exterior already renders authentic Aldis optical sight + twin Vickers!
    donor_has_guns=True,
    eye_blender=(0.0, -0.460, 0.770),
    tub_y_rear=-0.64,
    tub_y_front=0.04,
    tub_z_floor=-0.080,
    tub_z_top=0.550,
    tub_max_hw=0.295,
    panel_y_mid=-0.105,
    panel_z_mid=0.435,
    panel_hw=0.252,
    panel_z_bot=0.295,
    panel_z_top=0.575,
    panel_cant=0.44,
    # Exact match to upgrade_ww1_weapons_and_sights.py WW1_UPGRADE_SPECS["sopwith-camel"]!
    ws_bot_z=0.600,
    ws_top_z=0.740,
    ws_ctr_hw_bot=0.116,
    ws_ctr_hw_top=0.104,
    ws_ctr_y_bot=-0.072,
    ws_ctr_y_top=-0.145,
    ws_side_hw_bot=0.208,
    ws_side_hw_top=0.184,
    ws_side_y_bot=-0.185,
    ws_side_y_top=-0.240,
    dials=DIALS,
    arcs=ARCS,
    placards=PLACARDS,
    wood_theme="mahogany",
    optical_disc_y=-0.030,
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
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/sopwith-camel/model/sopwith-camel_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/sopwith-camel/model/sopwith-camel_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_ww1_cockpit_glb(SPEC, args.exterior, args.output, args.atlas)
