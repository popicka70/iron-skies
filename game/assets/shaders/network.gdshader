// Roads, railways and bridges (spec 0009 steps 11–12). Colours come from the
// vertex colour (sRGB); COLOR.a selects a detail pattern:
//   0.00 plain · 0.25 road (worn verges) · 0.50 track bed (rails, sleepers)
//   0.75 masonry (stone courses) · 1.00 painted steel
// UV = (metres across the ribbon, metres along) for roads/rails and
// (metres along, metres up) for masonry; UV2.x = ribbon half-width.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

#include "network_common.gdshaderinc"
