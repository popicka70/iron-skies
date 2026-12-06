// Mid/impostor forest billboard material (spec 0017): 3-plane + top-cap crowns
// sampling the colour-matched 3-view impostor atlas. Uses the same spherical
// crown normals and backlight as tree.gdshader plus complementary Bayer dither
// cross-fade across both the near->impostor and impostor->mid boundaries.
shader_type spatial;
render_mode cull_disabled, diffuse_lambert, specular_disabled;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float wind_strength = 0.035;
uniform float alpha_scissor = 0.40;
uniform float fade_in_start = 380.0;
uniform float fade_in_end = 520.0;
uniform float fade_out_start = 5400.0;
uniform float fade_out_end = 6000.0;
uniform float colour_gain = 0.90;
uniform bool lod_debug = false;
uniform vec3 lod_debug_color = vec3(1.0, 0.0, 0.85);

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
    float height = clamp(VERTEX.y / 22.0, 0.0, 1.4);
    float gust = sin(TIME * 1.2 + phase) + 0.3 * sin(TIME * 2.4 + phase);
    VERTEX.x += gust * wind_strength * height * height * 1.8;
    VERTEX.z += cos(TIME * 0.9 + phase) * wind_strength * height * height * 1.1;
    vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    cam_dist = length(world_pos - CAMERA_POSITION_WORLD);
    if ((fade_in_end > fade_in_start && cam_dist < fade_in_start - 35.0)
        || (fade_out_end > fade_out_start && cam_dist > fade_out_end + 35.0)) {
        VERTEX = vec3(0.0);
    }
    crown_normal_ws = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    if (fade_in_end > fade_in_start && cam_dist < fade_in_end) {
        float t = clamp((cam_dist - fade_in_start) / (fade_in_end - fade_in_start), 0.0, 1.0);
        if (t <= 0.0 || bayer4(FRAGCOORD.xy) >= t) {
            discard;
        }
    }
    if (fade_out_end > fade_out_start && cam_dist > fade_out_start) {
        float t = clamp((cam_dist - fade_out_start) / (fade_out_end - fade_out_start), 0.0, 1.0);
        if (t >= 1.0 || bayer4(FRAGCOORD.xy) < t) {
            discard;
        }
    }
    vec4 texel = texture(albedo_tex, UV);
    ALPHA = texel.a;
    ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
    NORMAL = normalize((VIEW_MATRIX * vec4(crown_normal_ws, 0.0)).xyz);
    vec3 col = texel.rgb * COLOR.rgb * colour_gain;
    ALBEDO = lod_debug ? lod_debug_color : col;
    ROUGHNESS = 0.90;
}
