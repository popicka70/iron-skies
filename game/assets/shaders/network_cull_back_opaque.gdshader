// Roads and railways (spec 0032): back-face culled opaque variant (no discard, Early-Z).
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;
#define NETWORK_NO_DITHER

#include "network_common.gdshaderinc"
