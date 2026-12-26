// Mid/impostor forest billboard material (spec 0017): 3-plane + top-cap crowns
// sampling the colour-matched 3-view impostor atlas. Uses the same spherical
// crown normals, weather-driven wind sway, and seasonal tinting as tree.gdshader
// plus complementary Bayer dither cross-fade across both LOD handovers.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "ground_weather.gdshaderinc"

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D normal_tex : filter_linear_mipmap, repeat_disable;
uniform float normal_tex_enabled = 0.0;
uniform float sun_sss_strength = 0.26;
uniform vec2 wind_dir = vec2(0.0, 0.0);
uniform float wind_strength = 0.035;
uniform float wind_lean = 0.0;
uniform float wind_time = 0.0;
uniform int season_mode = 0;
uniform float autumn_amount = 0.0;
uniform float winter_amount = 0.0;
uniform float alpha_scissor = 0.40;
uniform float fade_in_start = 380.0;
uniform float fade_in_end = 520.0;
uniform float fade_out_start = 5400.0;
uniform float fade_out_end = 6000.0;
uniform float colour_gain = 0.90;
uniform float foliage_desaturate = 0.0;
uniform vec3 foliage_tint = vec3(1.0, 1.0, 1.0);
uniform float night_gain = 1.0;
uniform bool lod_debug = false;
uniform vec3 lod_debug_color = vec3(1.0, 0.0, 0.85);
#include "tree_blast_response.gdshaderinc"

varying vec3 crown_normal_ws;
varying vec3 v_world_pos;
varying float cam_dist;
varying float v_phase;
varying float v_is_deciduous;
varying float v_species_norm;
varying float v_crown_height;
varying float v_blast_defoliate;
varying float v_blast_char;

float ign(vec2 p) {
    return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715))));
}

vec3 apply_autumn_foliage(vec3 base_rgb, vec3 raw_texel, float phase, float species_norm, float is_deciduous, float amount) {
    if (amount <= 0.001 || is_deciduous < 0.5) {
        return base_rgb;
    }
    float is_leaf = smoothstep(0.0, 0.035, raw_texel.g - raw_texel.r * 1.03);
    if (is_leaf <= 0.001) {
        return base_rgb;
    }
    float tree_var = fract(phase * 7.31);
    bool is_gold_species = species_norm > 0.78;
    vec3 target = is_gold_species
        ? mix(vec3(0.31, 0.16, 0.020), vec3(0.38, 0.23, 0.028), tree_var)
        : mix(vec3(0.21, 0.058, 0.013), vec3(0.32, 0.145, 0.020), tree_var);
    float lum = dot(base_rgb, vec3(0.24, 0.66, 0.10));
    vec3 autumn_col = target * clamp(lum / 0.135, 0.45, 1.35);
    float tree_mix = is_gold_species ? 0.94 : (0.72 + 0.24 * smoothstep(0.08, 0.85, tree_var));
    return mix(base_rgb, autumn_col, amount * is_leaf * tree_mix);
}

void vertex() {
    v_phase = INSTANCE_CUSTOM.x;
    v_is_deciduous = INSTANCE_CUSTOM.y;
    v_species_norm = INSTANCE_CUSTOM.z;
    v_crown_height = clamp(VERTEX.y / 22.0, 0.0, 1.0);
    float phase = v_phase * 6.2831853;
    float height = clamp(VERTEX.y / 22.0, 0.0, 1.4);
    float h2 = height * height;
    float t = wind_time > 0.0 ? wind_time : TIME;
    float gust = sin(t * 1.2 + phase) + 0.3 * sin(t * 2.4 + phase);
    float cross_sway = cos(t * 0.9 + phase);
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
        float wave = sin(dot(origin_ws.xz, wind_dir) * 0.045 - t * 1.6) * 0.40;
        // Impostors share the same world lean amplitude as NearLod0 so the 380-520 m
        // handover shows matching tilt while using damped impostor gust sway.
        float along = (wind_lean * 0.90 + (gust + wave) * wind_strength * 1.8) * h2;
        float across = cross_sway * wind_strength * 1.0 * h2;
        VERTEX.x += local_dir.x * along + local_perp.x * across;
        VERTEX.z += local_dir.y * along + local_perp.y * across;
        VERTEX.y -= abs(along) * 0.07 * height;
    } else {
        VERTEX.x += gust * wind_strength * h2 * 1.8;
        VERTEX.z += cross_sway * wind_strength * h2 * 1.1;
    }
    float b_defol = 0.0;
    float b_char = 0.0;
    bool blown_away = apply_tree_blast_response(VERTEX, NORMAL, MODEL_MATRIX, v_phase, false, b_defol, b_char);
    v_blast_defoliate = b_defol;
    v_blast_char = b_char;
    vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_pos = world_pos;
    cam_dist = length(world_pos - CAMERA_POSITION_WORLD);
    if (blown_away
        || (fade_in_end > fade_in_start && cam_dist < fade_in_start - 35.0)
        || (fade_out_end > fade_out_start && cam_dist > fade_out_end + 35.0)) {
        VERTEX = vec3(0.0);
    }
    crown_normal_ws = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    if (fade_in_end > fade_in_start && cam_dist < fade_in_end) {
        float t = clamp((cam_dist - fade_in_start) / (fade_in_end - fade_in_start), 0.0, 1.0);
        if (t <= 0.0 || ign(FRAGCOORD.xy) >= t) {
            discard;
        }
    }
    if (fade_out_end > fade_out_start && cam_dist > fade_out_start) {
        float t = clamp((cam_dist - fade_out_start) / (fade_out_end - fade_out_start), 0.0, 1.0);
        if (t >= 1.0 || ign(FRAGCOORD.xy) < t) {
            discard;
        }
    }
    vec4 texel = texture(albedo_tex, UV);
    ALPHA = texel.a;
    ALPHA_SCISSOR_THRESHOLD = v_blast_defoliate > 0.001
        ? mix(alpha_scissor, 0.95, clamp(v_blast_defoliate * 0.92, 0.0, 0.96))
        : alpha_scissor;
    vec3 lit_normal_ws = crown_normal_ws;
    float leaf_thickness = 0.55;
    float bough_mod = sin(v_world_pos.x * 0.85 + v_phase * 17.0) * cos(v_world_pos.z * 0.85 - v_world_pos.y * 0.95);
    float clump_mod = sin(v_world_pos.x * 2.15 + v_world_pos.y * 1.90) * cos(v_world_pos.z * 2.10 + v_phase * 31.0);
    if (normal_tex_enabled > 0.5 && cam_dist < 1600.0) {
        vec3 nrm_s = texture(normal_tex, UV).rgb;
        leaf_thickness = nrm_s.b;
        float n_fade = 1.0 - smoothstep(950.0, 1600.0, cam_dist);
        if (n_fade > 0.01) {
            vec3 ref = abs(crown_normal_ws.y) < 0.94 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
            vec3 t_ws = normalize(cross(ref, crown_normal_ws));
            vec3 b_ws = normalize(cross(crown_normal_ws, t_ws));
            vec2 t_xy = nrm_s.rg * 2.0 - 1.0;
            vec3 bough_n = t_ws * (t_xy.x * 0.44 + bough_mod * 0.20)
                + b_ws * (t_xy.y * 0.44 + clump_mod * 0.18);
            lit_normal_ws = normalize(crown_normal_ws + bough_n * n_fade);
        }
    }
    NORMAL = normalize((VIEW_MATRIX * vec4(lit_normal_ws, 0.0)).xyz);
    vec3 col = texel.rgb * COLOR.rgb;
    float tree_hue = (fract(v_phase * 13.73) - 0.5) * 2.0;
    float tree_val = (fract(v_phase * 5.17) - 0.5) * 0.24;
    col *= vec3(1.0 + tree_hue * 0.065, 1.0 + tree_hue * 0.025, 1.0 - tree_hue * 0.065) * (1.0 + tree_val);
    float is_leaf = smoothstep(0.0, 0.03, texel.g - texel.r * 0.95);
    if (season_mode == 0 && v_is_deciduous > 0.5 && is_leaf > 0.01) {
        float leaf_lum = dot(col, vec3(0.24, 0.66, 0.10));
        vec3 olive_nat = vec3(leaf_lum * 0.90, leaf_lum * 0.98, leaf_lum * 0.72);
        col = mix(col, olive_nat, 0.22 * is_leaf) * mix(1.0, 0.88, is_leaf);
    }
    float height_grad = smoothstep(0.03, 0.74, v_crown_height);
    float bough_shadow = clamp(0.50 + 0.30 * bough_mod + 0.22 * clump_mod, 0.0, 1.0);
    float crown_ao = clamp(
        mix(0.32, 1.0, height_grad)
        * mix(0.68, 1.0, smoothstep(-0.25, 0.75, lit_normal_ws.y))
        * mix(0.76, 1.04, bough_shadow)
        * mix(1.0, 0.78, leaf_thickness * 0.65),
        0.24, 1.0);
    col *= mix(0.62, 1.06, height_grad) * mix(0.84, 1.08, bough_shadow);
    AO = crown_ao;
    AO_LIGHT_AFFECT = 0.58;
    if (season_mode == 1) {
        col = apply_autumn_foliage(col, texel.rgb, v_phase, v_species_norm, v_is_deciduous, autumn_amount);
    } else if (season_mode == 2 && v_is_deciduous > 0.5) {
        float grey = dot(col, vec3(0.30, 0.55, 0.15));
        col = mix(col, vec3(grey) * vec3(0.96, 0.92, 0.86), winter_amount * 0.25);
    }
    col *= colour_gain;
    if (foliage_desaturate > 0.001 || night_gain < 0.999) {
        float lum = dot(col, vec3(0.24, 0.66, 0.10));
        col = mix(col, vec3(lum), foliage_desaturate) * foliage_tint * night_gain;
    }
    float thinness = normal_tex_enabled > 0.5 ? (1.0 - leaf_thickness * 0.52) : 0.68;
    float leaf_sss = (sun_sss_strength * 1.25) * is_leaf * thinness * mix(0.45, 1.0, height_grad)
        * (1.0 - winter_amount * v_is_deciduous * 0.85)
        * night_gain
        * (1.0 - foliage_desaturate * 0.65);
    float rough = mix(0.72, 0.88, 1.0 - is_leaf);
    float spec = 0.16;
    vec4 on_ground = ground_weather(v_world_pos, 0.0);
    float weather_wetness = on_ground.x, weather_snow = on_ground.z;
    if (weather_wetness > 0.001) {
        col *= mix(1.0, 0.84, weather_wetness);
        rough = mix(rough, 0.42, weather_wetness * 0.65);
        spec = mix(spec, 0.26, weather_wetness * 0.55);
    }
    if (weather_snow > 0.001) {
        float leaf_mottle = 0.52 + 0.48 * clamp(texel.g * 2.2 - texel.r * 0.8, 0.0, 1.0);
        float snow_w = clamp(
            weather_snow
            * smoothstep(0.32, 0.84, crown_normal_ws.y)
            * smoothstep(0.04, 0.38, v_crown_height)
            * leaf_mottle,
            0.0, 0.78);
        col = mix(col, vec3(0.76, 0.80, 0.86), snow_w);
        rough = mix(rough, 0.65, snow_w);
        leaf_sss *= 1.0 - snow_w * 0.85;
    }
    if (v_blast_char > 0.001) {
        col = mix(col, vec3(0.042, 0.034, 0.026), clamp(v_blast_char * 0.84, 0.0, 0.88));
        rough = mix(rough, 0.95, v_blast_char);
        leaf_sss *= (1.0 - clamp(v_blast_char, 0.0, 1.0));
    }
    ALBEDO = lod_debug ? lod_debug_color : col;
    ROUGHNESS = rough;
    SPECULAR = spec;
    BACKLIGHT = lod_debug ? vec3(0.0) : col * vec3(1.32, 1.48, 0.52) * leaf_sss;
    FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
    direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
