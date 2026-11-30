"""Write the committed Geofabrik-style .poly fixture for the ownership tests.

The ring is the local ±8 km fixture region projected to WGS84; the committed
file is what `tests/python/test_structures.py` and
`test_structures_fixture.py` read (no network). Rerun only when the fixture
region changes:

    python3 tests/data/structures/make_mini_poly.py

Data: © OpenStreetMap contributors (ODbL 1.0) — hand-authored, not a real place.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import structures_common as sc  # noqa: E402

# The fixture region's square, slightly outward so no object can fall outside
# because of a projection round-trip.
HALF = 8100.0


def main() -> int:
    from rasterio.warp import transform

    corners = [(-HALF, -HALF), (HALF, -HALF), (HALF, HALF), (-HALF, HALF)]
    xs = [sc.ORIGIN_EASTING + east for east, _ in corners]
    ys = [sc.ORIGIN_NORTHING + north for _, north in corners]
    lons, lats = transform(sc.CRS, "EPSG:4326", xs, ys)
    lines = ["mini", "1"]
    lines.extend(f"    {lon:.7f}    {lat:.7f}" for lon, lat in zip(lons, lats))
    lines.append("    " + f"{lons[0]:.7f}    {lats[0]:.7f}")
    lines.extend(["END", "END", ""])
    destination = HERE / "mini.poly"
    destination.write_text("\n".join(lines))
    print(f"wrote {destination}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
