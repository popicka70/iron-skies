"""Reproduce the MK392 pane measurements with the project's BVH implementation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "tools/blender"))
from check_cockpit_fit import distances, import_glb, object_bvh, reset

reset()
exterior, cockpit = sys.argv[sys.argv.index("--") + 1:]
import_glb(exterior)
canopy = object_bvh("Canopy")
import_glb(cockpit)
outside = []
for name in ("ArmourPane", "QuarterPanes", "HoodPane"):
    mm = [distance * 1000 for distance in distances(name, canopy)]
    print(f"{name}: {len(mm)} vertices, mean {sum(mm)/len(mm):.3f}, max {max(mm):.3f} mm")
    if max(mm) > 10:
        outside.append(name)
if outside:
    raise ValueError(f"Outside the 10 mm envelope: {', '.join(outside)}")
