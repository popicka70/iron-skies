// World structures (spec 0009, ADR-0011, spec 0030): back-face culled variant for
// intact closed StructureKit unit meshes.
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

#include "structure_common.gdshaderinc"
