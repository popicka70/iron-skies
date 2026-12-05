"""Charles Bridge, west gate, with Judith's Tower."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_bridge_gate import gate_tower
from landmark_mesh import export


if __name__ == "__main__":
    export("charles-bridge-lesser-town-tower", (12.293, 12.797),
           lambda mesh, lod: gate_tower(mesh, lod, old_town=False))
