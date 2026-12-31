"""Build the Nieuport 17 C.1 open-cockpit 3D hero cockpit GLB (Spec 0177).

100% original procedural geometry, seamless OpenGL +Y normal-mapped birch/spruce/brass/leather
PBR surface maps + baked ContactAO, and 2048x2048 French Aéronautique Militaire metric
Le Rhône 9J dial & placard atlas calibrated 1:1 to `FighterCockpit.cs` `Fit.Ww1Scout`
(Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_nieuport17_cockpit.py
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
    metric=True, is_rotary=True, max_rpm=1250, vne_unit=235, fuel_litres=78, nation_tag="FR",
)
PLACARDS = {
    "Limits": ("NIEUPORT 17 C.1 · LE RHONE 9J 110 CV", "VNE 235 KM/H · 1250 TR/MIN MAX", 4.2, "dark"),
    "Power": ("GAZ · AIR · MANETTE", "SHIFT+E COUPE-CONTACT", 3.4, "dark"),
    "Ignition": ("MAGNETO · HUILE RICIN", "M1 · M2 · PULSATEUR", 3.4, "dark"),
}

SPEC = Ww1CockpitSpec(
    aircraft_id="nieuport-17",
    display_name="Nieuport 17 C.1",
    seed=191617,
    metric=True,
    is_rotary=True,
    has_trim_wheel=False,
    twin_guns=False,
    aldis_sight=False,
    donor_has_guns=True,
    eye_blender=(0.0, -0.450, 0.715),
    tub_y_rear=-0.67,
    tub_y_front=0.04,
    tub_z_floor=-0.220,
    tub_z_top=0.510,
    tub_max_hw=0.275,
    panel_y_mid=-0.075,
    panel_z_mid=0.388,
    panel_hw=0.255,
    panel_z_bot=0.245,
    panel_z_top=0.530,
    panel_cant=0.44,
    # Exact match to build_nieuport17.py WS_* constants!
    ws_bot_z=0.555,
    ws_top_z=0.775,
    ws_ctr_hw_bot=0.114,
    ws_ctr_hw_top=0.102,
    ws_ctr_y_bot=0.020,
    ws_ctr_y_top=-0.075,
    ws_side_hw_bot=0.205,
    ws_side_hw_top=0.182,
    ws_side_y_bot=-0.125,
    ws_side_y_top=-0.195,
    dials=DIALS,
    arcs=ARCS,
    placards=PLACARDS,
    wood_theme="birch",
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
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/nieuport-17/model/nieuport-17_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/nieuport-17/model/nieuport-17_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_ww1_cockpit_glb(SPEC, args.exterior, args.output, args.atlas)
