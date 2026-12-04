"""Load and validate per-aircraft cockpit geometry TOML."""

from __future__ import annotations

from pathlib import Path
import tomllib


REQUIRED_SECTIONS = ("exterior", "glazing", "frames", "pilot")


def load_config(path: Path) -> dict:
    with path.open("rb") as stream:
        config = tomllib.load(stream)
    missing = [section for section in REQUIRED_SECTIONS if section not in config]
    if missing:
        raise ValueError(f"{path}: missing sections: {', '.join(missing)}")
    if len(config["pilot"].get("eye_m", [])) != 3:
        raise ValueError(f"{path}: pilot.eye_m must contain [x, y, z]")
    if "windscreen_bow_z_m" not in config["pilot"]:
        raise ValueError(f"{path}: pilot.windscreen_bow_z_m is required")
    return config
