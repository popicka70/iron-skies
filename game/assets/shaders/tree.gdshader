// Near forest tree crown & 3D bocage hedgerow material (spec 0017 / spec 0079):
// Multi-bough volumetric crowns + outer leaf-cluster tufts with per-species botanical
// palettes (11 European species), tree-local multi-cluster normal perturbation,
// crown-depth self-shadowing (AO + direct-sun interior occlusion), view/sun backlit
// subsurface translucency, weather wind/wetness/snow, and IGN LOD cross-fade.
// MultiMesh INSTANCE_CUSTOM:
//   x = phase [0..1], y = is_deciduous (0/1), z = species / 11.0, w = height_m / 40.0.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "ground_weather.gdshaderinc"

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D normal_tex : filter_linear_mipmap, repeat_disable;
uniform float normal_tex_enabled = 0.0;
uniform float sun_sss_strength = 0.30;
uniform vec2 wind_dir = vec2(0.0, 0.0);
uniform float wind_strength = 0.085;
uniform float wind_lean = 0.0;
uniform float wind_time = 0.0;
uniform int season_mode = 0;
uniform float autumn_amount = 0.0;
uniform float winter_amount = 0.0;
uniform float alpha_scissor = 0.40;
uniform float fade_start = 380.0;
uniform float fade_end = 520.0;
uniform float foliage_desaturate = 0.0;
uniform vec3 foliage_tint = vec3(1.0, 1.0, 1.0);
uniform float night_gain = 1.0;
uniform float shadow_fade_start = 380.0;
uniform float shadow_fade_end = 480.0;
uniform float shadow_alpha_scissor = 0.44;
uniform bool lod_debug = false;
#include "tree_blast_response.gdshaderinc"

varying vec3 crown_normal_ws;
varying vec3 v_world_pos;
varying vec3 v_local_pos;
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

// Per-species European botanical summer chlorophyll tinting (11 Spec 0079 species).
vec3 species_summer_tint(int sp_id, float is_deciduous) {
    if (is_deciduous < 0.5) {
        // 2 = spruce (deep blue-green), 3 = Scots pine (grey-blue-green), 4 = silver fir (darkest)
        if (sp_id == 3) return vec3(0.95, 1.01, 0.98);
        if (sp_id == 4) return vec3(0.84, 0.92, 0.89);
        return vec3(0.89, 0.96, 0.92);
    }
    if (sp_id == 0) return vec3(0.90, 0.97, 0.82); // beech: deep rich forest green
    if (sp_id == 1) return vec3(0.94, 0.96, 0.78); // oak: warm olive-oak green
    if (sp_id == 5) return vec3(1.06, 1.08, 0.84); // birch: bright fresh yellow-green
    if (sp_id == 6) return vec3(0.88, 0.96, 0.80); // elm: lush medium-deep English green
    if (sp_id == 7) return vec3(1.02, 1.05, 0.82); // ash: airy fresh olive-green
    if (sp_id == 8) return vec3(0.98, 1.03, 0.80); // lime: warm bright linden green
    if (sp_id == 9) return vec3(0.94, 0.95, 0.84); // orchard apple: muted sage-olive
    if (sp_id == 10) return vec3(1.02, 1.04, 0.82); // Lombardy poplar: olive-gold green
    return vec3(0.94, 0.98, 0.82);
}

vec3 apply_autumn_foliage(vec3 base_rgb, vec3 raw_texel, float phase, int sp_id, float is_deciduous, float amount) {
    if (amount <= 0.001 || is_deciduous < 0.5) {
        return base_rgb;
    }
    float is_leaf = smoothstep(0.0, 0.035, raw_texel.g - raw_texel.r * 1.03);
    if (is_leaf <= 0.001) {
        return base_rgb;
    }
    float tree_var = fract(phase * 7.31);
    vec3 target;
    float tree_mix;
    if (sp_id == 5 || sp_id == 10 || sp_id == 8) {
        // Birch, poplar, lime: luminous golden-yellow.
        target = mix(vec3(0.32, 0.175, 0.020), vec3(0.40, 0.245, 0.028), tree_var);
        tree_mix = 0.94;
    } else if (sp_id == 6 || sp_id == 7) {
        // Elm & ash: warm butter-gold to pale amber-olive.
        target = mix(vec3(0.29, 0.185, 0.026), vec3(0.36, 0.225, 0.030), tree_var);
        tree_mix = 0.88;
    } else if (sp_id == 0) {
        // Beech: fiery copper-russet.
        target = mix(vec3(0.25, 0.072, 0.014), vec3(0.34, 0.135, 0.020), tree_var);
        tree_mix = 0.88;
    } else {
        // Oak & orchard apple: bronze-russet with late-turning variety.
        target = mix(vec3(0.21, 0.068, 0.015), vec3(0.30, 0.145, 0.024), tree_var);
        tree_mix = 0.72 + 0.24 * smoothstep(0.08, 0.85, tree_var);
    }
    float lum = dot(base_rgb, vec3(0.24, 0.66, 0.10));
    vec3 autumn_col = target * clamp(lum / 0.135, 0.45, 1.35);
    return mix(base_rgb, autumn_col, amount * is_leaf * tree_mix);
}

void vertex() {
    vec3 main_cam_pos = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
    vec3 origin_ws = MODEL_MATRIX[3].xyz;
    float origin_dist = length(origin_ws - main_cam_pos);
    float cull_dist = fade_end + 35.0;
    v_phase = INSTANCE_CUSTOM.x;
    v_is_deciduous = INSTANCE_CUSTOM.y;
    v_species_norm = INSTANCE_CUSTOM.z;
    float tree_h = INSTANCE_CUSTOM.w > 0.01 ? INSTANCE_CUSTOM.w * 40.0 : 22.0;
    v_crown_height = clamp(VERTEX.y / max(tree_h, 2.5), 0.0, 1.0);
    v_local_pos = VERTEX;
    if (origin_dist > cull_dist + 18.0) {
        VERTEX = vec3(0.0);
        cam_dist = cull_dist + 100.0;
        crown_normal_ws = vec3(0.0, 1.0, 0.0);
        v_world_pos = origin_ws;
        v_blast_defoliate = 0.0;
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
        bool blown_away = apply_tree_blast_response(VERTEX, NORMAL, MODEL_MATRIX, v_phase, false, b_defol, b_char);
        v_blast_defoliate = b_defol;
        v_blast_char = b_char;
        crown_normal_ws = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
        vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
        v_world_pos = world_pos;
        cam_dist = blown_away ? (cull_dist + 100.0) : length(world_pos - main_cam_pos);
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
    vec4 texel = texture(albedo_tex, UV);
    // Never write ALPHA_ANTIALIASING_EDGE here: keeps crowns in the opaque pass behind clouds/fog.
    ALPHA = texel.a;
    ALPHA_SCISSOR_THRESHOLD = v_blast_defoliate > 0.001
        ? mix(alpha_scissor, 0.95, clamp(v_blast_defoliate * 0.92, 0.0, 0.96))
        : alpha_scissor;

    // Tree-local multi-bough & leaf-cluster relief (locked in 3D to each tree so camera motion never swims).
    float fp_damp = clamp(1.0 - max(length(dFdx(v_local_pos)), length(dFdy(v_local_pos))) * 0.42, 0.15, 1.0);
    vec3 lp = v_local_pos;
    float p_off = v_phase * 23.0;
    float bough_x = sin(lp.x * 0.78 + lp.y * 0.55 + p_off) * cos(lp.z * 0.74 - lp.y * 0.48 + p_off * 0.7);
    float bough_z = cos(lp.x * 0.72 - lp.z * 0.68 + p_off * 1.3) * sin(lp.y * 0.82 + lp.z * 0.52);
    float clump_m = sin(lp.x * 2.10 + lp.y * 1.85 + p_off * 1.7) * cos(lp.z * 2.05 - lp.y * 1.65) * fp_damp;

    vec3 lit_normal_ws = crown_normal_ws;
    float leaf_thickness = 0.55;
    vec3 ref = abs(crown_normal_ws.y) < 0.94 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
    vec3 t_ws = normalize(cross(ref, crown_normal_ws));
    vec3 b_ws = normalize(cross(crown_normal_ws, t_ws));
    if (normal_tex_enabled > 0.5 && cam_dist < 540.0) {
        vec3 nrm_s = texture(normal_tex, UV).rgb;
        leaf_thickness = nrm_s.b;
        float n_fade = (1.0 - smoothstep(320.0, 540.0, cam_dist)) * fp_damp;
        vec2 t_xy = nrm_s.rg * 2.0 - 1.0;
        vec3 bough_n = t_ws * (t_xy.x * 0.72 * n_fade + bough_x * 0.34 + clump_m * 0.16)
            + b_ws * (t_xy.y * 0.72 * n_fade + bough_z * 0.34 - clump_m * 0.14);
        lit_normal_ws = normalize(crown_normal_ws + bough_n);
    } else {
        lit_normal_ws = normalize(crown_normal_ws + (t_ws * bough_x + b_ws * bough_z) * 0.36);
    }
    // Override back-face normal flip so foliage cards light coherently around each bough.
    NORMAL = normalize((VIEW_MATRIX * vec4(lit_normal_ws, 0.0)).xyz);

    int sp_id = int(floor(v_species_norm * 11.0 + 0.5));
    vec3 col = texel.rgb * COLOR.rgb;
    float tree_hue = (fract(v_phase * 13.73) - 0.5) * 2.0;
    float tree_val = (fract(v_phase * 5.17) - 0.5) * 0.24;
    col *= vec3(1.0 + tree_hue * 0.065, 1.0 + tree_hue * 0.025, 1.0 - tree_hue * 0.065) * (1.0 + tree_val);

    float is_leaf = smoothstep(0.0, 0.03, texel.g - texel.r * 0.95);
    if (season_mode == 0 && is_leaf > 0.01) {
        vec3 sp_tint = species_summer_tint(sp_id, v_is_deciduous);
        col *= mix(vec3(1.0), sp_tint, is_leaf);
        if (v_is_deciduous > 0.5) {
            float leaf_lum = dot(col, vec3(0.24, 0.66, 0.10));
            vec3 olive_nat = vec3(leaf_lum * 0.91, leaf_lum * 0.98, leaf_lum * 0.72);
            col = mix(col, olive_nat, 0.20 * is_leaf) * mix(1.0, 0.90, is_leaf);
        }
    }

    // Crown-depth self-shadowing: dark recessed interior bough crevices vs sunlit outer clusters.
    float height_grad = smoothstep(0.05, 0.80, v_crown_height);
    float cluster_cav = clamp(0.52 + 0.28 * bough_x + 0.18 * bough_z + 0.18 * clump_m, 0.0, 1.0);
    float up_exp = smoothstep(-0.32, 0.78, lit_normal_ws.y);
    float crown_ao = clamp(
        mix(0.30, 1.0, height_grad)
        * mix(0.62, 1.0, up_exp)
        * mix(0.68, 1.08, cluster_cav)
        * mix(1.0, 0.74, leaf_thickness * 0.70),
        0.22, 1.0);
    col *= mix(0.66, 1.08, height_grad) * mix(0.80, 1.12, cluster_cav);
    AO = crown_ao;
    AO_LIGHT_AFFECT = 0.64;

    if (season_mode == 1) {
        col = apply_autumn_foliage(col, texel.rgb, v_phase, sp_id, v_is_deciduous, autumn_amount);
    } else if (season_mode == 2 && v_is_deciduous > 0.5) {
        float grey = dot(col, vec3(0.30, 0.55, 0.15));
        col = mix(col, vec3(grey) * vec3(0.96, 0.92, 0.86), winter_amount * 0.25);
    }
    if (foliage_desaturate > 0.001 || night_gain < 0.999) {
        float lum = dot(col, vec3(0.24, 0.66, 0.10));
        col = mix(col, vec3(lum), foliage_desaturate) * foliage_tint * night_gain;
    }

    // View/sun-aware backlit chlorophyll subsurface translucency on thin outer leaf clusters.
    vec3 to_frag = mat3(INV_VIEW_MATRIX) * VERTEX;
    vec3 view_dir_ws = normalize(-to_frag);
    float backlit = pow(clamp(dot(-view_dir_ws, atmo_sun.xyz), 0.0, 1.0), 2.4);
    float species_sss_mult = v_is_deciduous > 0.5 ? (sp_id == 5 || sp_id == 7 ? 1.25 : 1.05) : 0.62;
    float thinness = normal_tex_enabled > 0.5 ? (1.0 - leaf_thickness * 0.56) : 0.68;
    float leaf_sss = (sun_sss_strength * 1.25 * species_sss_mult) * is_leaf * thinness
        * mix(0.40, 1.0, height_grad) * (1.0 + 1.15 * backlit)
        * (1.0 - winter_amount * v_is_deciduous * 0.85)
        * night_gain
        * (1.0 - foliage_desaturate * 0.65);

    float rough = mix(0.66, 0.86, 1.0 - is_leaf);
    float spec = mix(0.22, 0.12, 1.0 - is_leaf);
    vec2 snow_p = v_world_pos.xz * 0.0032;
    float canopy_ragged_m = sin(snow_p.x + 0.5 * cos(snow_p.y * 1.37))
        * cos(snow_p.y - 0.5 * sin(snow_p.x * 1.29)) * 190.0;
    vec4 on_ground = ground_weather_canopy(v_world_pos, canopy_ragged_m, winter_amount);
    float weather_wetness = on_ground.x, weather_snow = on_ground.z;
    if (weather_wetness > 0.001) {
        col *= mix(1.0, 0.84, weather_wetness);
        rough = mix(rough, 0.38, weather_wetness * 0.65);
        spec = mix(spec, 0.32, weather_wetness * 0.55);
    }
    if (weather_snow > 0.001) {
        float leaf_mottle = 0.52 + 0.48 * clamp(texel.g * 2.2 - texel.r * 0.8, 0.0, 1.0);
        float snow_w = clamp(
            weather_snow
            * smoothstep(0.30, 0.82, lit_normal_ws.y)
            * smoothstep(0.06, 0.40, v_crown_height)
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

    // Physical interior crown self-shadow attenuating direct sun while keeping sky ambient fill.
    float crown_sun_occ = mix(0.48, 1.0, smoothstep(0.24, 0.88, crown_ao));
    ALBEDO = lod_debug ? vec3(0.0, 0.92, 1.0) : col;
    ROUGHNESS = rough;
    SPECULAR = spec;
    BACKLIGHT = lod_debug ? vec3(0.0) : col * vec3(1.38, 1.54, 0.44) * leaf_sss;
    float frag_sun = cloud_sun_share(CAMERA_POSITION_WORLD + to_frag);
    FOG = atmo_fog_lit(to_frag, ALBEDO, frag_sun);
    direct_sun = vec2(frag_sun * cloud_sun_light.x * crown_sun_occ, SPECULAR);
}
