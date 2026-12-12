// Bridges (spec 0032): double-sided opaque variant (no discard, Early-Z).
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
#define NETWORK_NO_DITHER

#include "network_common.gdshaderinc"
