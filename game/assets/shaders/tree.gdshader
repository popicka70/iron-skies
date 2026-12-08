// Near forest tree crown material (spec 0017): volumetric low-poly crown lobes
// and outer foliage tufts with outward spherical canopy normals, wrapped leaf
// translucency, deterministic weather-driven wind sway, seasonal foliage tinting,
// and screen-door Bayer cross-fade into the impostor tier.
// MultiMesh INSTANCE_CUSTOM: x = phase [0..1], y = is_deciduous (0/1), z = species / 6.0.
shader_type spatial;
render_mode cull_disabled, diffuse_lambert, specular_disabled;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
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

varying vec3 crown_normal_ws;
varying float cam_dist;
varying float v_phase;
varying float v_is_deciduous;
varying float v_species_norm;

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

vec3 apply_autumn_foliage(vec3 base_rgb, vec3 raw_texel, float phase, float species_norm, float is_deciduous, float amount) {
    if (amount <= 0.001 || is_deciduous < 0.5) {
        return base_rgb;
    }
    // Keep woody interior twigs in bark tone while shifting green leaves.
    float is_leaf = smoothstep(0.0, 0.035, raw_texel.g - raw_texel.r * 1.03);
    if (is_leaf <= 0.001) {
        return base_rgb;
    }
    float tree_var = fract(phase * 7.31);
    bool is_gold_species = species_norm > 0.78; // birch (5/6 = 0.833) & poplar (6/6 = 1.0)
    // Calibrated linear-space autumn foliage reflectance (keeps highlights rich russet/amber
    // without clipping above 1.0 into pale yellow).
    vec3 target = is_gold_species
        ? mix(vec3(0.31, 0.16, 0.020), vec3(0.38, 0.23, 0.028), tree_var)
        : mix(vec3(0.21, 0.058, 0.013), vec3(0.32, 0.145, 0.020), tree_var);
    float lum = dot(base_rgb, vec3(0.24, 0.66, 0.10));
    vec3 autumn_col = target * clamp(lum / 0.135, 0.45, 1.35);
    float tree_mix = is_gold_species ? 0.94 : (0.72 + 0.24 * smoothstep(0.08, 0.85, tree_var));
    return mix(base_rgb, autumn_col, amount * is_leaf * tree_mix);
}

void vertex() {
    bool is_shadow_pass = PROJECTION_MATRIX[3][3] > 0.5;
    vec3 main_cam_pos = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
    vec3 origin_ws = MODEL_MATRIX[3].xyz;
    float origin_dist = length(origin_ws - main_cam_pos);
    float cull_dist = is_shadow_pass ? (shadow_fade_end + 10.0) : (fade_end + 35.0);
    v_phase = INSTANCE_CUSTOM.x;
    v_is_deciduous = INSTANCE_CUSTOM.y;
    v_species_norm = INSTANCE_CUSTOM.z;
    // Early-out outer cascades and out-of-range trees before any wind/normal math.
    if (origin_dist > cull_dist + 18.0 || (is_shadow_pass && abs(PROJECTION_MATRIX[0][0]) < 0.0012)) {
        VERTEX = vec3(0.0);
        cam_dist = cull_dist + 100.0;
        crown_normal_ws = vec3(0.0, 1.0, 0.0);
    } else {
        if (!is_shadow_pass) {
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
            crown_normal_ws = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
        } else {
            crown_normal_ws = vec3(0.0, 1.0, 0.0);
        }
        vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
        cam_dist = length(world_pos - main_cam_pos);
        if (cam_dist > cull_dist) {
            VERTEX = vec3(0.0);
        }
    }
}

void fragment() {
    bool is_shadow_pass = PROJECTION_MATRIX[3][3] > 0.5;
    if (is_shadow_pass) {
        vec4 texel = texture(albedo_tex, UV);
        float shadow_fade = 1.0 - smoothstep(shadow_fade_start, shadow_fade_end, cam_dist);
        ALPHA = texel.a * shadow_fade;
        ALPHA_SCISSOR_THRESHOLD = shadow_alpha_scissor;
    } else {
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
        if (season_mode == 1) {
            col = apply_autumn_foliage(col, texel.rgb, v_phase, v_species_norm, v_is_deciduous, autumn_amount);
        } else if (season_mode == 2 && v_is_deciduous > 0.5) {
            float grey = dot(col, vec3(0.30, 0.55, 0.15));
            col = mix(col, vec3(grey) * vec3(0.96, 0.92, 0.86), winter_amount * 0.25);
        }
        if (foliage_desaturate > 0.001 || night_gain < 0.999) {
            float lum = dot(col, vec3(0.24, 0.66, 0.10));
            col = mix(col, vec3(lum), foliage_desaturate) * foliage_tint * night_gain;
        }
        ALBEDO = lod_debug ? vec3(0.0, 0.92, 1.0) : col;
        ROUGHNESS = 0.90;
    }
}
