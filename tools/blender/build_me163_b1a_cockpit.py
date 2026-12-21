"""Build the Messerschmitt Me 163 B-1a Komet hero cockpit GLB (`Fit.Bf109K4` RLM 66).

Conforms directly to `me163-b1a_lod0.glb` using `wave3_cockpit_lib.py`.
100% original procedural geometry and Luftwaffe rocket-interceptor dial atlas
(Protected, ADR-0015).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wave3_cockpit_lib import CockpitLayout, DialSpec, build_cockpit  # noqa: E402

ME163_DIALS = (
    # Top row: ASI (to 1000 km/h), Horizon, VSI, HWK 509 thrust %, Chamber pressure
    DialSpec("NeedleAirspeed", "FAHRT", "KM/H", ("200", "400", "600", "800", "1000"), (-135, -67, 0, 67, 135), 0, x_m=-0.165, z_m=0.655, radius_m=0.029),
    DialSpec("HorizonBall", "", "", (), (), 1, kind="horizon", x_m=-0.082, z_m=0.655, radius_m=0.031),
    DialSpec("NeedleClimb", "STEIG", "M/S", ("80", "40", "0", "40", "80"), (-120, -60, 0, 60, 120), 2, x_m=0.000, z_m=0.655, radius_m=0.029),
    DialSpec("NeedleRpm", "SCHUB", "%", ("0", "25", "50", "75", "100"), (-135, -67, 0, 67, 135), 6, x_m=0.082, z_m=0.655, radius_m=0.027),
    DialSpec("NeedleBoost", "DRUCK", "AT", ("0", "10", "20", "30"), (-125, -42, 42, 125), 7, x_m=0.162, z_m=0.655, radius_m=0.027, needle_color="amber"),
    # Lower row: Alt, DirectionCard, T-Stoff temp/coolant, C-Stoff oil slot, Fuel
    DialSpec("NeedleAltitude", "HOHE", "KM", ("0", "3", "6", "9", "12"), (0, 72, 144, 216, 288), 3, x_m=-0.165, z_m=0.575, radius_m=0.029, secondary_node="NeedleAltitudeThousands"),
    DialSpec("DirectionCard", "", "", (), (), 4, kind="direction", x_m=-0.082, z_m=0.575, radius_m=0.029),
    DialSpec("NeedleCoolant", "T-STOFF", "C", ("0", "40", "80", "120"), (-120, -40, 40, 120), 9, x_m=0.000, z_m=0.575, radius_m=0.026, needle_color="amber"),
    DialSpec("NeedleOilTemp", "C-STOFF", "C", ("0", "40", "80", "120"), (-120, -40, 40, 120), 8, x_m=0.082, z_m=0.575, radius_m=0.026, needle_color="amber"),
    DialSpec("NeedleFuel", "VORRAT", "KG", ("0", "500", "1000", "2000"), (-120, -40, 40, 120), 7, x_m=0.162, z_m=0.575, radius_m=0.025),
)

LAYOUT = CockpitLayout(
    aircraft_id="me163-b1a",
    title="Me 163 B-1a Komet",
    palette_style="rlm66",
    eye_b=(0.0, 0.88, 0.82),
    tub_y_min=0.38,
    tub_y_max=1.38,
    tub_half_w=0.32,
    floor_z=0.10,
    sill_z=0.60,
    panel_y=1.24,
    panel_half_w=0.25,
    panel_z_bot=0.45,
    panel_z_top=0.69,
    seat_y=0.68,
    headrest_z=0.84,
    stick_y=1.08,
    pedal_y=1.32,
    throttle_side="port",
    throttle_count=2,
    sight_y=1.14,
    sight_z=0.808,
    dials=ME163_DIALS,
    placards=(
        ("Type", "ME 163 B-1a\nHWK 109-509A"),
        ("Gun", "2x MK 108\n60 RPG"),
        ("Limit", "VNE 1,000 KM/H\nMAX +7.5 G"),
        ("Fuel", "T-STOFF / C-STOFF\n2,010 KG"),
    ),
    panel_cant_rad=0.42,
)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--atlas", default=None)
    p.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/me163-b1a/model/me163-b1a_lod0.glb"))
    p.add_argument("--output", type=Path, default=Path("game/assets/aircraft/me163-b1a/model/me163-b1a_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = p.parse_args(argv)
    build_cockpit(LAYOUT, args.exterior, args.output, args.atlas)


if __name__ == "__main__":
    main()
