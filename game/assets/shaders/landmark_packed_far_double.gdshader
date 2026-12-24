// Packed authored landmark shader: Far LOD contrast, double-sided (Spec 0029 Step 3).
shader_type spatial;
render_mode cull_disabled, diffuse_lambert_wrap, specular_schlick_ggx;

#define LANDMARK_FAR_CONTRAST
#define DIRECT_SUN_WRAP
#include "landmark_packed_common.gdshaderinc"
