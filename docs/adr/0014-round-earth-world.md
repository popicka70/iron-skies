# ADR-0014: round-Earth world

- **Status:** Accepted direction; experimental implementation
- **Date:** 2026-12-05

## Context

The ±2,000 km EPSG:32630 square clips parts of the European theatre.
Transverse Mercator is conformal but not equidistant: extending the square
would also extend its eastward scale distortion. Shader curvature supplies a
horizon, not curved coordinates, gravity, distances or ground contact.

## Decision

Use WGS84 ellipsoidal ECEF doubles for authoritative positions, velocities and
attitude references. Integrate the existing aircraft model in local-level
frames; transform at the boundary, never inside the body-frame aerodynamics.
The renderer keeps a camera-local tangent frame and a floating-origin cell.

DEM orthometric height `H` is not ellipsoidal height `h`. For EGM2008
GLO-30 data use `h = H + N`, with a pinned EGM2008 geoid undulation grid
and consistent interpolation across tiles. Normalize other DEM vertical
datums before composing them; ETOPO1 is approximate nominal MSL and is not a
runway reference. The pinned crop is documented in
[assets and data licences](../assets-and-licensing.md). Legacy scenery outside
the crop extends its edge values; authoritative globe flight requires valid
grid coverage. Use Somigliana effective gravity along the ellipsoid normal,
including the first-order reduction at ellipsoidal height; this already
includes centrifugal acceleration. Add `−2 Ω × v` once, in Earth-fixed axes
with Earth-relative velocity. Radial down remains a diagnostic and would
otherwise introduce a horizontal acceleration on an ellipsoid-level runway.
ISA uses geopotential altitude integrated from orthometric MSL.

Re-anchor at the start of every integer physics tick, independent of scenery
and camera updates. The geodetic page catalog is the source for a separate
authoritative DEM read path: synchronously resolve the fixed fine level and
any installed GLO-30 inset, then evaluate the wheel's point and outward normal on a
cached bilinear ECEF patch. Spawn and tunnelling use that same surface. This
keeps runway grade and crossfall separate from the gravity vertical. Neither
render LOD nor ready-to-commit render tiles select the collision samples.

Keep existing region coordinates as source coordinates. Inverse-project
anchors and evaluate tangent similarities for small, disconnected objects;
use exact reprojection at shared boundaries. Large raster layers stay useful
as source samplers but not as single tangent-plane meshes; use paged layers
with an explicit geodetic tile index and common edge sampling. Do not bake
camera-relative curvature into globe terrain.

Phase 3 uses integer-degree geographic pages with nested sample lattices,
rather than a quadtree with latitude bands or cube faces. The bounded European
domain needs no polar topology; one consistent angular lattice makes height
ownership, nested levels, atlas stitching and cache keys straightforward.
Data extent does not limit the exact-projected render grid to the old square.
Extended zone 30 remains the authoring frame for new eastern region bundles:
the existing exact projection is accurate across the target area, but it does
not make grid distance equal to physical distance. Migrating existing asset
formats to per-region CRSs would introduce ownership and shared-edge conversion
for no placement gain in this phase.

At navigation boundaries, use WGS84 latitude/longitude and orthometric MSL
altitude. Convert existing EPSG:32630 ad-hoc starts and authored source points
at the boundary. En route, use WGS84 geodesic distance, azimuth and tangent
transport, not map-grid deltas. Globe heading instruments use true north;
the existing cards do not model magnetic declination.

For solo combat, aircraft keep their individual local integration frames.
Launches convert position, velocity and rocket thrust direction once to ECEF.
Free-flight updates use local-level forces expressed in that fixed Cartesian
basis, and ground contact and hit segments use the same persistent endpoints.
Targets publish ECEF pose at the fixed-step boundary, while turret
aim and dispersion stay in the shooter's level/body axes. This avoids
reframing the active projectile pools for every aircraft tick and keeps the
collision and render origins independent. A rotating shared engagement origin
would require rewriting every active point and vector and synchronizing all
shooters and collision targets to that origin on each re-anchor.

The opt-in multiplayer transport keeps these same ECEF positions and body
axes, with a separate network version and quantisation anchor per recipient.
The authoritative process uses bounded contact DEM residency independently
of each client's render origin. See [networking](../architecture/networking.md#10-implemented-globe-transport-spec-0021)
for the wire and replay contracts.

This supersedes [ADR-0006](0006-floating-origin.md)'s absolute planar simulation
frame and the assumption that changing origin only translates one static root,
on the globe path only. It preserves the render cell, double-to-float conversion
after subtracting the origin, and local anchors for snapshot quantisation.
The default flat path remains unchanged pending the gates in [spec 0021](../specs/0021-round-earth-world.md).

## Alternatives

| Option | Why not |
| --- | --- |
| Enlarge the flat square | More coverage but increasing scale distortion and memory; no continuous globe. |
| Separate flat theatre maps | Good local precision but hard boundaries, no uninterrupted transit and incompatible shared state. |
| Shader-only curvature (today) | Cheap visual horizon; distance, gravity, interaction and world extent stay flat. |
| Spherical globe | Simpler geodesics and truly radial down, but introduces directional scale errors against WGS84 survey coordinates and still needs vertical datum conversion. |
| WGS84 round Earth | Chosen; coordinate conversion and frame-aware consumers are explicit costs. |

## Consequences

Ground queries, weather, navigation, networking, replay and map UI need frame
contracts. Version globe data/protocols, keep old recordings readable, and
establish new globe goldens separately. Region builders need not change to
evaluate reuse. Profile conversion and frame-shift cost before committing to a
global paging format.
