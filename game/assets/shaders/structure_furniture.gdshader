// Roof furniture (chimneys, dormers, party walls, monitors; spec 0078). Each piece disappears as a
// whole with distance in the vertex stage, so the fragment stage needs no discard and keeps Early-Z.
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;
#define STRUCTURE_NO_DITHER
#define STRUCTURE_INSTANCE_FADE

#include "structure_common.gdshaderinc"
