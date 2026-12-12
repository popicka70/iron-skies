// World structures (spec 0032): back-face culled opaque variant (no discard, Early-Z)
// for intact closed buildings and L2 prisms strictly inside the opaque LOD band.
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;
#define STRUCTURE_NO_DITHER

#include "structure_common.gdshaderinc"
