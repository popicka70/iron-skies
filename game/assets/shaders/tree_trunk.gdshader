// Near forest tree trunk material (spec 0017 / spec 0079): shares weather-driven wind sway,
// bark crevice shading, grounded root-collar AO, winter bark muting, and IGN cross-fade
// with tree.gdshader so trunks sway and fade cleanly without Bayer checkerboard stipple.
shader_type spatial;
render_mode diffuse_burley, specular_disabled;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"

uniform vec2 wind_dir = vec2(0.0, 0.0);
uniform float wind_strength = 0.085;
uniform float wind_lean = 0.0;
uniform float wind_time = 0.0;
uniform int season_mode = 0;
uniform float winter_amount = 0.0;
uniform float fade_start = 380.0;
uniform float fade_end = 520.0;
uniform float foliage_desaturate = 0.0;
uniform vec3 foliage_tint = vec3(1.0, 1.0, 1.0);
uniform float night_gain = 1.0;
uniform float shadow_fade_start = 380.0;
uniform float shadow_fade_end = 480.0;
uniform bool lod_debug = false;
#include "tree_blast_response.gdshaderinc"

varying float cam_dist;
varying float v_is_deciduous;
varying float v_local_y;
varying float v_phase;
varying vec3 v_world_pos;
varying float v_blast_char;

float ign(vec2 p) {
    return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715))));
}

void vertex() {
    vec3 main_cam_pos = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
    vec3 origin_ws = MODEL_MATRIX[3].xyz;
    float origin_dist = length(origin_ws - main_cam_pos);
    float cull_dist = fade_end + 35.0;
    v_is_deciduous = INSTANCE_CUSTOM.y;
    v_phase = INSTANCE_CUSTOM.x;
    v_local_y = VERTEX.y;
    if (origin_dist > cull_dist + 12.0) {
        VERTEX = vec3(0.0);
        cam_dist = cull_dist + 100.0;
        v_world_pos = origin_ws;
        v_blast_char = 0.0;
    } else {
        float phase = v_phase * 6.2831853;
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
        float b_defol = 0.0;
        float b_char = 0.0;
        apply_tree_blast_response(VERTEX, NORMAL, MODEL_MATRIX, v_phase, true, b_defol, b_char);
        v_blast_char = b_char;
        vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
        v_world_pos = world_pos;
        cam_dist = length(world_pos - main_cam_pos);
        if (cam_dist > cull_dist) {
            VERTEX = vec3(0.0);
        }
    }
}

void fragment() {
    if (cam_dist > fade_start) {
        float t = clamp((cam_dist - fade_start) / max(1.0, fade_end - fade_start), 0.0, 1.0);
        if (t >= 1.0 || ign(FRAGCOORD.xy) < t) {
            discard;
        }
    }
    // BarkColour() vertex colours are authored in sRGB-like 0..1 values; square to
    // approximate linear albedo without pow() cost, matching impostor atlases.
    vec3 col = COLOR.rgb * COLOR.rgb;
    // Subtle vertical bark ridge variation & grounded root-collar shading.
    float bark_grain = 0.88 + 0.22 * sin(UV.x * 37.7 + v_phase * 19.0) * cos(v_local_y * 2.4 + UV.x * 12.6);
    float root_ao = mix(0.68, 1.0, smoothstep(0.0, 2.2, v_local_y));
    float under_crown_ao = mix(1.0, 0.72, smoothstep(4.5, 11.0, v_local_y));
    col *= bark_grain * root_ao * under_crown_ao;
    if (season_mode == 2 && v_is_deciduous > 0.5) {
        float grey = dot(col, vec3(0.33, 0.50, 0.17));
        vec3 winter_bark = mix(col, vec3(grey) * vec3(0.95, 0.93, 0.89), 0.20);
        col = mix(col, winter_bark, winter_amount);
    }
    if (foliage_desaturate > 0.001 || night_gain < 0.999) {
        float lum = dot(col, vec3(0.24, 0.66, 0.10));
        col = mix(col, vec3(lum), foliage_desaturate) * foliage_tint * night_gain;
    }
    if (v_blast_char > 0.001) {
        col = mix(col, vec3(0.026, 0.021, 0.017), clamp(v_blast_char * 0.86, 0.0, 0.90));
    }
    ALBEDO = lod_debug ? vec3(0.0, 0.92, 1.0) : col;
    AO = root_ao * under_crown_ao;
    AO_LIGHT_AFFECT = 0.50;
    ROUGHNESS = 0.95;
    vec3 to_frag = mat3(INV_VIEW_MATRIX) * VERTEX;
    float frag_sun = cloud_sun_share(CAMERA_POSITION_WORLD + to_frag);
    FOG = atmo_fog_lit(to_frag, ALBEDO, frag_sun);
    direct_sun = vec2(frag_sun * cloud_sun_light.x * mix(0.55, 1.0, under_crown_ao), SPECULAR);
}
