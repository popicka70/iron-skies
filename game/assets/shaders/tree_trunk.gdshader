// Near forest tree trunk material (spec 0017): shares wind sway and screen-door
// Bayer cross-fade with tree.gdshader so trunks sway and fade cleanly with crowns.
shader_type spatial;
render_mode diffuse_lambert, specular_disabled;

uniform float wind_strength = 0.085;
uniform float fade_start = 380.0;
uniform float fade_end = 520.0;
uniform bool lod_debug = false;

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
    if (cam_dist > fade_end + 35.0) {
        VERTEX = vec3(0.0);
    }
}

void fragment() {
    if (cam_dist > fade_start) {
        float t = clamp((cam_dist - fade_start) / max(1.0, fade_end - fade_start), 0.0, 1.0);
        if (t >= 1.0 || bayer4(FRAGCOORD.xy) < t) {
            discard;
        }
    }
    ALBEDO = lod_debug ? vec3(0.0, 0.92, 1.0) : COLOR.rgb;
    ROUGHNESS = 0.96;
}
