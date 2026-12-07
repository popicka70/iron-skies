// Near forest tree crown material (spec 0017): volumetric low-poly crown lobes
// and outer foliage tufts with outward spherical canopy normals, wrapped leaf
// translucency, deterministic wind sway, and screen-door Bayer cross-fade into
// the impostor tier. MultiMesh INSTANCE_CUSTOM.x carries a stable phase.
shader_type spatial;
render_mode cull_disabled, diffuse_lambert, specular_disabled;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float wind_strength = 0.085;
uniform float alpha_scissor = 0.40;
uniform float fade_start = 380.0;
uniform float fade_end = 520.0;
uniform bool lod_debug = false;

varying vec3 crown_normal_ws;
varying float cam_dist;

float bayer4(vec2 p) {
    ivec2 c = ivec2(mod(floor(p), 4.0));
    int idx = c.y * 4 + c.x;
    const float m[16] = float[16](
        0.5/16.0,  8.5/16.0,  2.5/16.0, 10.5/16.0,
       12.5/16.0,  4.5/16.0, 14.5/16.0,  6.5/16.0,
        3.5/16.0, 11.5/16.0,  1.5/16.0,  9.5/16.0,
       15.5/16.0,  7.5/16.0, 13.5/16.0,  5.5/16.0
    );
    return m[idx];
}

void vertex() {
    float phase = INSTANCE_CUSTOM.x * 6.2831853;
    float height = clamp(VERTEX.y / 18.0, 0.0, 1.6);
    float gust = sin(TIME * 1.4 + phase) + 0.35 * sin(TIME * 2.9 + phase * 2.3);
    VERTEX.x += gust * wind_strength * height * height * 2.0;
    VERTEX.z += cos(TIME * 1.1 + phase) * wind_strength * height * height * 1.3;
    vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    cam_dist = length(world_pos - CAMERA_POSITION_WORLD);
    // Collapse triangles cleanly past the fade-out edge so out-of-range
    // instances pay zero rasterization or fragment cost.
    if (cam_dist > fade_end + 35.0) {
        VERTEX = vec3(0.0);
    }
    crown_normal_ws = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    if (cam_dist > fade_start) {
        float t = clamp((cam_dist - fade_start) / max(1.0, fade_end - fade_start), 0.0, 1.0);
        if (t >= 1.0 || bayer4(FRAGCOORD.xy) < t) {
            discard;
        }
    }
    vec4 texel = texture(albedo_tex, UV);
    ALPHA = texel.a;
    ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
    ALPHA_ANTIALIASING_EDGE = 0.35;
    ALPHA_TEXTURE_COORDINATE = UV * vec2(1024.0, 1024.0);
    // Volumetric crown normal: override back-face normal flip so foliage cards
    // light smoothly around the crown without dark back-face seams.
    NORMAL = normalize((VIEW_MATRIX * vec4(crown_normal_ws, 0.0)).xyz);
    vec3 col = texel.rgb * COLOR.rgb;
    ALBEDO = lod_debug ? vec3(0.0, 0.92, 1.0) : col;
    ROUGHNESS = 0.90;
}
