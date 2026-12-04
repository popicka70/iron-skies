"""Compatibility entry point for the full cockpit geometry gate."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_cockpit_geometry import main


if "--" in sys.argv:
    sys.argv.append("--no-render")
else:
    sys.argv.extend(["--", "--no-render"])
main()
