"""Build the Hawker Hurricane Mk IIb hero cockpit GLB (`Fit.Typhoon`).

Conforms directly to `hurricane-mk2b_lod0.glb` using `wave3_cockpit_lib.py`.
100% original procedural geometry and RAF Air Ministry dial atlas (Protected, ADR-0015).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wave3_cockpit_lib import CockpitLayout, DialSpec, build_cockpit  # noqa: E402

HURRICANE_DIALS = (
    # RAF Blind Flying Panel (top row z = 0.720)
    DialSpec("NeedleAirspeed", "AIR SPEED", "M.P.H.", ("40", "120", "200", "280", "360", "440"), (-144, -110, -51, 13, 75, 128), 0, x_m=-0.100, z_m=0.722, radius_m=0.036),
    DialSpec("HorizonBall", "", "", (), (), 1, kind="horizon", x_m=0.000, z_m=0.722, radius_m=0.038),
    DialSpec("NeedleClimb", "CLIMB", "1000 FPM", ("3", "2", "1", "0", "1", "2", "3"), (-135, -90, -45, 0, 45, 90, 135), 2, x_m=0.100, z_m=0.722, radius_m=0.036),
    # Mid row z = 0.625
    DialSpec("NeedleAltitude", "ALT", "1000 FT", ("0", "2", "4", "6", "8"), (0, 72, 144, 216, 288), 3, x_m=-0.100, z_m=0.626, radius_m=0.036, secondary_node="NeedleAltitudeThousands"),
    DialSpec("DirectionCard", "", "", (), (), 4, kind="direction", x_m=0.000, z_m=0.626, radius_m=0.036),
    DialSpec("NeedleTurn", "TURN", "BANK", ("L", "0", "R"), (-45, 0, 45), 5, x_m=0.100, z_m=0.626, radius_m=0.036),
    # Engine row z = 0.530 (Merlin XX)
    DialSpec("NeedleRpm", "RPM", "x1000", ("0", "1", "2", "3", "4"), (-135, -67, 0, 67, 135), 6, x_m=-0.145, z_m=0.530, radius_m=0.032),
    DialSpec("NeedleBoost", "BOOST", "LBS/SQ IN", ("-4", "0", "+4", "+8", "+12", "+16"), (-135, -80, -25, 30, 85, 135), 7, x_m=-0.055, z_m=0.530, radius_m=0.032, needle_color="amber"),
    DialSpec("NeedleOilTemp", "OIL TEMP", "DEG C", ("0", "40", "80", "120"), (-120, -40, 40, 120), 8, x_m=0.045, z_m=0.530, radius_m=0.030),
    DialSpec("NeedleCoolant", "RADIATOR", "DEG C", ("40", "80", "120", "140"), (-120, -40, 40, 120), 9, x_m=0.135, z_m=0.530, radius_m=0.030),
    # Lower center z = 0.448
    DialSpec("NeedleFuel", "FUEL", "GALLS", ("0", "25", "50", "75", "100"), (-120, -60, 0, 60, 120), 10, x_m=-0.048, z_m=0.450, radius_m=0.028),
    DialSpec("CompassCard", "", "", (), (), 11, kind="compass", x_m=0.048, z_m=0.450, radius_m=0.030),
)

LAYOUT = CockpitLayout(
    aircraft_id="hurricane-mk2b",
    title="Hawker Hurricane Mk IIb",
    palette_style="raf_green",
    eye_b=(0.0, -0.02, 0.920),
    tub_y_min=-0.52,
    tub_y_max=0.66,
    tub_half_w=0.39,
    floor_z=0.12,
    sill_z=0.77,
    panel_y=0.45,
    panel_half_w=0.22,
    panel_z_bot=0.40,
    panel_z_top=0.78,
    seat_y=-0.19,
    headrest_z=0.96,
    stick_y=0.16,
    pedal_y=0.52,
    throttle_side="port",
    throttle_count=3,
    sight_y=0.35,
    sight_z=0.915,
    dials=HURRICANE_DIALS,
    placards=(
        ("Type", "HURRICANE IIb\nMERLIN XX"),
        ("Guns", "12x .303\nBROWNING"),
        ("Limit", "VNE 395 MPH\nMAX +6.8 G"),
        ("Boost", "+12 LB 5 MIN\n3000 RPM"),
    ),
    panel_cant_rad=0.28,
)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--atlas", default=None)
    p.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/hurricane-mk2b/model/hurricane-mk2b_lod0.glb"))
    p.add_argument("--output", type=Path, default=Path("game/assets/aircraft/hurricane-mk2b/model/hurricane-mk2b_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = p.parse_args(argv)
    build_cockpit(LAYOUT, args.exterior, args.output, args.atlas)


if __name__ == "__main__":
    main()
