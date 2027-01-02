# ADR-0078 — Universal Globe Regional Scenery Mounting

- **Status:** Accepted
- **Date:** 2027-01-02
- **Extends:** [ADR-0076](0076-single-universal-round-earth-globe.md)
- **Specs:** [0209](../specs/0209-universal-globe-scenery-and-pacific-vegetation.md), [0210](../specs/0210-pacific-structures.md)

## Context

Under `earth-globe` (`GlobeCoordinateMode.UniversalTangent`, ADR-0076), terrain height/imagery and
airfields operate projection-free around a recentering `GlobeTangentAnchor` (`±512 km` window,
`320 km` hysteresis). However, existing world scenery bundles remain stored in native regional
Projected CRS frames:

- Europe & North Africa (`europe-1944`, 49 structure regions + forests) in `EPSG:32630` (UTM 30N).
- Solomon Islands (`solomons-1942` forests) in `EPSG:32757` (UTM 57S).
- New Pacific battlefields (`singapore-1942`, `manila-1942`, `leyte-1942`, `rabaul-1942`,
  `port-moresby-1942`, `guam-marianas-1942`, `iwo-jima-1942`, `midway-1942`, `pearl-harbor-1942`)
  each span a single compact UTM zone (`EPSG:32648`, `32651`, `32756`, `32755`, `32655`, `32654`,
  `32601`, `32604`) well inside the `±180 km` activation envelope.

Re-baking all 49 European structure bundles into a new global binary format would waste dozens of
gigabytes and break existing `StructureCell` / `ForestTile` tooling, while running Europe's UTM 30N
grid on Pacific islands would introduce extreme projection distortion.

## Decision

1. **Generalized multi-UTM regional adapter (zero leak into universal flight):** Extend
   `GlobeGeodesy.ProjectionForCrs` to support any standard WGS84 UTM EPSG code
   (`32601–32660` North, `32701–32760` South) via `TryProjectRegionalZone`,
   `TryUnprojectRegionalZone`, and `AnchorRegionalZone`, explicitly **excluding** regional scenery
   adapter calls from `_universalModeUtmCalls` so `--universal-globe-transit-check` continues to
   enforce `utmCalls == 0` for flight, terrain, and global airfields.
2. **ECEF-anchored placement (`GlobeRender.PlaceAtUnit`):** Streamers (`ForestStreamer`,
   `StructureStreamer`) convert the universal observer focus `(x, y)` into the active zone's
   native local metres `(zoneE, zoneN)`, sample terrain + graded runways via
   `RegionalZoneTerrainAdapter`, cull airfields via zone-local `RegionalZoneAirfieldClearance`,
   and place all generated meshes/MultiMeshes in WGS84 ECEF via `GlobeRender.ZoneUnitAt` /
   `PlaceAtUnit`. Because placements store ECEF frames, anchor rebases preserve alignment with zero
   re-streaming of zone meshes.
3. **One active scenery zone mounted at a time:** `Main.UniversalGlobeScenery.cs` selects the
   closest installed regional scenery zone (excluding the generic `pacific-1942` DEM envelope)
   whenever `RegionalZoneManager` updates, mounting/re-mounting `_forests` and `_structures`
   cleanly for that zone's manifest and CRS. `GroundClutterRing` runs directly in universal
   tangent metres and clears its cell cache on anchor rebase.

## Consequences

- Zero re-baking of existing European (49 regions) or Solomons forest packs; all work immediately
  inside `earth-globe`.
- Zero binary format bump (`StructureCell` v2 and `ForestTile` ISF1 remain unchanged).
- Pacific vegetation and OSM structure regions stay compact, modular, and independently
  installable via ADR-0013 / ADR-0028 `.pck` packs.
- At a seam between two overlapping Pacific zones (`manila-1942` vs `leyte-1942` are > 450 km
  apart, well beyond the `180 km` activation radius), switching cleanly at the midpoint avoids
  dual-zone memory doubling.

## Alternatives rejected

- **Re-bake all global scenery into a new degree-indexed binary format:** High rebuild cost,
  format churn across C# and Python, and breaks existing Europe PCK packs.
- **Force Pacific islands into `EPSG:32630`:** Catastrophic Transverse Mercator distortion beyond
  ±55° from the prime meridian.
