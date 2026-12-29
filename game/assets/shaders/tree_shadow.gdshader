// Opaque low-poly shadow-caster proxy shader for close 3D trees & bocage hedgerows (spec 0017 / spec 0079).
// Renders strictly in DirectionalLight3D Split 0 with zero texture lookups,
// zero alpha-scissor discard, and back-face culling for minimal GPU shadow cost.
shader_type spatial;
render_mode cull_back, depth_draw_opaque;

uniform float shadow_fade_end = 480.0;

void vertex() {
    vec3 main_cam_pos = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
    vec3 origin_ws = MODEL_MATRIX[3].xyz;
    float origin_dist = length(origin_ws - main_cam_pos);
    // Collapse outer PSSM cascades (width > ~1.6 km) and instances past the
    // tight near shadow radius before rasterization.
    if (origin_dist > shadow_fade_end + 14.0 || abs(PROJECTION_MATRIX[0][0]) < 0.0012) {
        VERTEX = vec3(0.0);
    }
}

void fragment() {
}
