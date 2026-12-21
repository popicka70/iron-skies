"""Build the Vickers Wellington B Mk X hero cockpit GLB (`Fit.Mosquito` twin RAF).

Conforms directly to `wellington-bx_lod0.glb` using `wave3_cockpit_lib.py`.
100% original procedural geometry and RAF twin-radial dial atlas (Protected, ADR-0015).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wave3_cockpit_lib import CockpitLayout, DialSpec, build_cockpit  # noqa: E402

WELLINGTON_DIALS = (
    # Top row (z = 0.24): RAF Blind Flying Trio + twin RPM
    DialSpec("NeedleAirspeed", "AIR SPEED", "KTS", ("40", "120", "200", "280", "360"), (-144, -110, -51, 13, 75), 0, x_m=-0.220, z_m=0.250, radius_m=0.034),
    DialSpec("HorizonBall", "", "", (), (), 1, kind="horizon", x_m=-0.125, z_m=0.250, radius_m=0.036),
    DialSpec("NeedleClimb", "CLIMB", "1000 FPM", ("3", "2", "1", "0", "1", "2", "3"), (-135, -90, -45, 0, 45, 90, 135), 2, x_m=-0.030, z_m=0.250, radius_m=0.034),
    DialSpec("NeedleRpmLeft", "RPM P", "x1000", ("0", "1", "2", "3", "4"), (-135, -67, 0, 67, 135), 6, x_m=0.075, z_m=0.250, radius_m=0.030),
    DialSpec("NeedleRpmRight", "RPM S", "x1000", ("0", "1", "2", "3", "4"), (-135, -67, 0, 67, 135), 6, x_m=0.165, z_m=0.250, radius_m=0.030),
    # Mid row (z = 0.16)
    DialSpec("NeedleAltitude", "ALT", "1000 FT", ("0", "2", "4", "6", "8"), (0, 72, 144, 216, 288), 3, x_m=-0.220, z_m=0.155, radius_m=0.034, secondary_node="NeedleAltitudeThousands"),
    DialSpec("DirectionCard", "", "", (), (), 4, kind="direction", x_m=-0.125, z_m=0.155, radius_m=0.034),
    DialSpec("NeedleBoostLeft", "BOOST P", "LBS", ("-4", "0", "+4", "+8", "+12"), (-135, -67, 0, 67, 135), 7, x_m=-0.025, z_m=0.155, radius_m=0.030, needle_color="amber"),
    DialSpec("NeedleBoostRight", "BOOST S", "LBS", ("-4", "0", "+4", "+8", "+12"), (-135, -67, 0, 67, 135), 7, x_m=0.068, z_m=0.155, radius_m=0.030, needle_color="amber"),
    DialSpec("NeedlePitchTrim", "ELEV", "TRIM", ("D", "0", "U"), (-65, 0, 65), 10, x_m=0.165, z_m=0.155, radius_m=0.028),
    # Lower row (z = 0.065): twin cyl/oil temps + roll/yaw trims
    DialSpec("NeedleCoolantLeft", "CYL P", "DEG C", ("0", "100", "200", "300"), (-120, -40, 40, 120), 9, x_m=-0.220, z_m=0.065, radius_m=0.027),
    DialSpec("NeedleCoolantRight", "CYL S", "DEG C", ("0", "100", "200", "300"), (-120, -40, 40, 120), 9, x_m=-0.145, z_m=0.065, radius_m=0.027),
    DialSpec("NeedleOilTempLeft", "OIL P", "DEG C", ("0", "40", "80", "120"), (-120, -40, 40, 120), 8, x_m=-0.068, z_m=0.065, radius_m=0.027),
    DialSpec("NeedleOilTempRight", "OIL S", "DEG C", ("0", "40", "80", "120"), (-120, -40, 40, 120), 8, x_m=0.008, z_m=0.065, radius_m=0.027),
    DialSpec("NeedleRollTrim", "AIL", "TRIM", ("L", "0", "R"), (-65, 0, 65), 10, x_m=0.088, z_m=0.065, radius_m=0.026),
    DialSpec("NeedleYawTrim", "RUD", "TRIM", ("L", "0", "R"), (-65, 0, 65), 10, x_m=0.165, z_m=0.065, radius_m=0.026),
)

LAYOUT = CockpitLayout(
    aircraft_id="wellington-bx",
    title="Vickers Wellington B Mk X",
    palette_style="raf_green",
    eye_b=(0.0, 5.92, 0.45),
    tub_y_min=5.20,
    tub_y_max=6.78,
    tub_half_w=0.62,
    floor_z=-0.52,
    sill_z=0.22,
    panel_y=6.42,
    panel_half_w=0.34,
    panel_z_bot=-0.02,
    panel_z_top=0.30,
    seat_y=5.72,
    headrest_z=0.46,
    stick_y=6.16,
    pedal_y=6.58,
    throttle_side="port",
    throttle_count=4,
    sight_y=6.32,
    sight_z=0.438,
    dials=WELLINGTON_DIALS,
    placards=(
        ("Type", "WELLINGTON B.X\n2x HERCULES"),
        ("Load", "MAX 4,500 LB\nCOOKIE / MC"),
        ("Limit", "VNE 285 KT\nMAX +4.2 G"),
        ("Crew", "PILOT / NAV\nGUNNERS x4"),
    ),
    panel_cant_rad=0.22,
)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--atlas", default=None)
    p.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/wellington-bx/model/wellington-bx_lod0.glb"))
    p.add_argument("--output", type=Path, default=Path("game/assets/aircraft/wellington-bx/model/wellington-bx_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = p.parse_args(argv)
    build_cockpit(LAYOUT, args.exterior, args.output, args.atlas)


if __name__ == "__main__":
    main()
