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
datums before composing them. Gravity must use the same local vertical
convention as terrain/altimetry; ellipsoid-normal effective gravity (later
optionally corrected for geoid deflection) is preferable to literal geocentric
gravity on WGS84. Radial gravity and the ellipsoid normal differ away from the
equator and poles; a radial gravity vector silently combined with normal up
would introduce a horizontal acceleration on a level runway.

Keep existing region coordinates as source coordinates. Inverse-project
anchors and evaluate tangent similarities for small, disconnected objects;
use exact reprojection at shared boundaries. Large raster layers stay useful
as source samplers but not as single tangent-plane meshes; use paged layers
with an explicit geodetic tile index and common edge sampling. Do not bake
camera-relative curvature into globe terrain.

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
