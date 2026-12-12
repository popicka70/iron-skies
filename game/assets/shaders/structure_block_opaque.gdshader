// World structures (spec 0033): back-face culled, no-discard Early-Z shader specialized
// for intact L2 merged city blocks (no L1/instanced facade, scorch, or damage mask paths).
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;
#define STRUCTURE_NO_DITHER
#define STRUCTURE_MERGED_BLOCK_INTACT

#include "structure_common.gdshaderinc"
