// Near forest tree trunk material (spec 0017): shares weather-driven wind sway,
// winter bark muting, and screen-door Bayer cross-fade with tree.gdshader so
// trunks sway and fade cleanly with crowns.
shader_type spatial;
render_mode diffuse_lambert, specular_disabled;

uniform vec2 wind_dir = vec2(0.0, 0.0);
uniform float wind_strength = 0.085;
uniform float wind_lean = 0.0;
uniform float wind_time = 0.0;
uniform int season_mode = 0;
uniform float winter_amount = 0.0;
uniform float fade_start = 380.0;
uniform float fade_end = 520.0;
uniform bool lod_debug = false;

varying float cam_dist;
varying float v_is_deciduous;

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
    v_is_deciduous = INSTANCE_CUSTOM.y;
    float phase = INSTANCE_CUSTOM.x * 6.2831853;
    float height = clamp(VERTEX.y / 18.0, 0.0, 1.6);
    float h2 = height * height;
    float t = wind_time > 0.0 ? wind_time : TIME;
    float gust = sin(t * 1.4 + phase) + 0.35 * sin(t * 2.9 + phase * 2.3);
    float cross_sway = cos(t * 1.1 + phase);
    if (wind_lean > 0.0001 || dot(wind_dir, wind_dir) > 0.0001) {
        vec3 w_dir_ws = vec3(wind_dir.x, 0.0, wind_dir.y);
        vec3 ax = MODEL_MATRIX[0].xyz;
        vec3 az = MODEL_MATRIX[2].xyz;
        vec2 local_dir = vec2(
            dot(w_dir_ws, ax / max(length(ax), 0.001)),
            dot(w_dir_ws, az / max(length(az), 0.001))
        );
        vec2 local_perp = vec2(-local_dir.y, local_dir.x);
        vec3 origin_ws = MODEL_MATRIX[3].xyz;
        float wave = sin(dot(origin_ws.xz, wind_dir) * 0.045 - t * 1.6) * 0.45;
        float along = (wind_lean + (gust + wave) * wind_strength * 2.0) * h2;
        float across = cross_sway * wind_strength * 1.1 * h2;
        VERTEX.x += local_dir.x * along + local_perp.x * across;
        VERTEX.z += local_dir.y * along + local_perp.y * across;
        VERTEX.y -= abs(along) * 0.08 * height;
    } else {
        VERTEX.x += gust * wind_strength * h2 * 2.0;
        VERTEX.z += cross_sway * wind_strength * h2 * 1.3;
    }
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
    vec3 col = COLOR.rgb;
    if (season_mode == 2 && v_is_deciduous > 0.5) {
        // BarkColour() vertex colours are authored in sRGB-like 0..1 values; convert
        // exposed winter trunks/limbs to linear albedo to match impostor_winter_atlas.
        vec3 linear_bark = pow(max(col, vec3(0.0)), vec3(2.2));
        float grey = dot(linear_bark, vec3(0.33, 0.50, 0.17));
        vec3 winter_bark = mix(linear_bark, vec3(grey) * vec3(0.95, 0.93, 0.89), 0.20);
        col = mix(col, winter_bark, winter_amount);
    }
    ALBEDO = lod_debug ? vec3(0.0, 0.92, 1.0) : col;
    ROUGHNESS = 0.96;
}
