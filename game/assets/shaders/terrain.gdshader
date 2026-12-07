// Terrain shading with Sentinel-2 orthophoto + landcover masks + rock/scree/snow-ledge surface.
// The ortho is north-up and mapped through a world-space rect; no per-chunk UVs.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

#define TERRAIN_ROCK_SURFACE
#include "terrain_common.gdshaderinc"
