// Channel of a flash to the ground (spec 0086). A thin ribbon that turns to the eye and is never narrower
// than a pixel. VERTEX: point of the channel, NORMAL: its direction, UV.x: side, UV.y: share of the light.
// Protected project-original shader (ADR-0015).
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;

uniform float power = 0.0;
uniform float half_width_m = 1.5;
uniform float clear_air_m = 25000.0;

varying float seen;

void vertex() {
    vec3 at = (MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
    vec3 along = (MODELVIEW_MATRIX * vec4(NORMAL, 0.0)).xyz;
    vec3 side = normalize(cross(along, at) + vec3(1e-5, 0.0, 0.0));
    float pixel = 2.0 * length(at) / (abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y);
    float glow = 3.0 * max(half_width_m, 0.7 * pixel);
    at += side * (UV.x * glow);
    POSITION = PROJECTION_MATRIX * vec4(at, 1.0);
    // A channel thinner than a pixel gives less light to it.
    seen = UV.y * exp(-length(at) / clear_air_m) * clamp(half_width_m / (0.7 * pixel), 0.25, 1.0);
}

void fragment() {
    float core = exp(-10.0 * UV.x * UV.x) + 0.12 * (1.0 - abs(UV.x));
    ALBEDO = vec3(0.80, 0.86, 1.0) * (14.0 * power * seen * core);
}
