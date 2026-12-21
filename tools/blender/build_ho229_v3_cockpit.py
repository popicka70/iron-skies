"""Build the Horten Ho 229 V3 hero cockpit GLB (`Fit.Me262` twin jet RLM 66).

Conforms directly to `ho229-v3_lod0.glb` using `wave3_cockpit_lib.py`.
100% original procedural geometry and twin-jet Luftwaffe dial atlas (Protected, ADR-0015).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wave3_cockpit_lib import CockpitLayout, DialSpec, build_cockpit  # noqa: E402

HO229_DIALS = (
    # Top row: ASI, Horizon, VSI, Jumo 004B N1 L/R
    DialSpec("NeedleAirspeed", "FAHRT", "KM/H", ("200", "400", "600", "800", "1000"), (-135, -67, 0, 67, 135), 0, x_m=-0.165, z_m=0.740, radius_m=0.029),
    DialSpec("HorizonBall", "", "", (), (), 1, kind="horizon", x_m=-0.082, z_m=0.740, radius_m=0.031),
    DialSpec("NeedleClimb", "STEIG", "M/S", ("30", "15", "0", "15", "30"), (-120, -60, 0, 60, 120), 2, x_m=0.000, z_m=0.740, radius_m=0.029),
    DialSpec("NeedleRpmLeft", "N1 L", "x1000", ("0", "3", "6", "9"), (-125, -42, 42, 125), 6, x_m=0.082, z_m=0.740, radius_m=0.027),
    DialSpec("NeedleRpmRight", "N1 R", "x1000", ("0", "3", "6", "9"), (-125, -42, 42, 125), 6, x_m=0.162, z_m=0.740, radius_m=0.027),
    # Mid row: Alt, DirectionCard, EGT L/R, Fuel Front/Rear
    DialSpec("NeedleAltitude", "HOHE", "KM", ("0", "3", "6", "9", "12"), (0, 72, 144, 216, 288), 3, x_m=-0.165, z_m=0.660, radius_m=0.029, secondary_node="NeedleAltitudeThousands"),
    DialSpec("DirectionCard", "", "", (), (), 4, kind="direction", x_m=-0.082, z_m=0.660, radius_m=0.029),
    DialSpec("NeedleGasTempLeft", "EGT L", "C", ("400", "600", "800"), (-110, 0, 110), 9, x_m=0.000, z_m=0.660, radius_m=0.026, needle_color="amber"),
    DialSpec("NeedleGasTempRight", "EGT R", "C", ("400", "600", "800"), (-110, 0, 110), 9, x_m=0.082, z_m=0.660, radius_m=0.026, needle_color="amber"),
    DialSpec("NeedleFuelFront", "KRAFT V", "L", ("0", "400", "800"), (-110, 0, 110), 7, x_m=0.162, z_m=0.660, radius_m=0.025),
    # Bottom row: Fuel Rear, Stabiliser, Rudder Trim
    DialSpec("NeedleFuelRear", "KRAFT H", "L", ("0", "400", "800"), (-110, 0, 110), 7, x_m=-0.120, z_m=0.582, radius_m=0.024),
    DialSpec("NeedleStabiliser", "FLOSSE", "TRIM", ("D", "0", "U"), (-65, 0, 65), 10, x_m=-0.030, z_m=0.582, radius_m=0.024),
    DialSpec("NeedleRudderTrim", "SEITE", "TRIM", ("L", "0", "R"), (-65, 0, 65), 10, x_m=0.060, z_m=0.582, radius_m=0.024),
)

LAYOUT = CockpitLayout(
    aircraft_id="ho229-v3",
    title="Horten Ho 229 V3",
    palette_style="rlm66",
    eye_b=(0.0, 2.50, 0.90),
    tub_y_min=1.78,
    tub_y_max=3.02,
    tub_half_w=0.38,
    floor_z=0.12,
    sill_z=0.78,
    panel_y=2.82,
    panel_half_w=0.28,
    panel_z_bot=0.50,
    panel_z_top=0.77,
    seat_y=2.18,
    headrest_z=0.98,
    stick_y=2.70,
    pedal_y=2.92,
    throttle_side="port",
    throttle_count=2,
    sight_y=2.72,
    sight_z=0.888,
    dials=HO229_DIALS,
    placards=(
        ("Type", "HO 229 V3\n2x JUMO 004B"),
        ("Gun", "2x MK 103\n120 RPG"),
        ("Limit", "VNE 972 KM/H\nMAX +7.0 G"),
        ("Fuel", "J2 DIESEL\n1,700 KG"),
    ),
    panel_cant_rad=0.45,
)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--atlas", default=None)
    p.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/ho229-v3/model/ho229-v3_lod0.glb"))
    p.add_argument("--output", type=Path, default=Path("game/assets/aircraft/ho229-v3/model/ho229-v3_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = p.parse_args(argv)
    build_cockpit(LAYOUT, args.exterior, args.output, args.atlas)


if __name__ == "__main__":
    main()
