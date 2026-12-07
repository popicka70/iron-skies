// Lowland terrain shading variant: Sentinel-2 orthophoto + landcover + canopy + rivers,
// omitting rock/scree/snow-ledge logic and rock samplers to minimize register pressure.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

#include "terrain_common.gdshaderinc"
