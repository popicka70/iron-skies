"""Charles Bridge, east gate."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_bridge_gate import gate_tower
from landmark_mesh import export


if __name__ == "__main__":
    export("charles-bridge-old-town-tower", (11.137, 14.061),
           lambda mesh, lod: gate_tower(mesh, lod, old_town=True))
