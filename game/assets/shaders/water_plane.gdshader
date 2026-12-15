// Sea and large-lake surface for the continental theatre (spec 0014 shading pass).
//
// The plane is larger than the map so the horizon is always hidden. A polder
// (negative land) must not be covered by it, so the shared sea/water mask
// discards fragments over land cells. Unknown cells keep the water surface,
// matching the height fallback for the sea, lakes and rivers.
//
// Lighting matches the river shader: wind-driven ripples from two tiling normal
// maps, Fresnel sky reflection, a sun glint, depth-based shallow colour and a
// soft shore, and a far fade to the orthophoto.
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled,
    diffuse_burley, specular_disabled, fog_disabled;

uniform sampler2D mask_tex : filter_linear, repeat_disable;
uniform vec4 mask_rect = vec4(-100000.0, -600000.0, 1.0, 1.0);
uniform float mask_enabled = 0.0;
uniform sampler2D inland_tex : filter_nearest, repeat_disable;
uniform vec4 inland_rect = vec4(0.0, 0.0, 1.0, 1.0);
uniform bool inland_enabled = false;
// Match the far terrain's earth curvature (spec 0015); the plane is subdivided so
// the sea sinks with the horizon instead of covering curved lowland.
uniform float curvature = 0.0;
uniform float globe_outer_m = 100000.0;
instance uniform vec3 globe_grid = vec3(0.0);
const float EARTH_RADIUS = 6371000.0;

uniform sampler2D normal_a : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D normal_b : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform sampler2D ortho_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec4 ortho_rect = vec4(-200000.0, -200000.0, 400000.0, 400000.0);
uniform float ortho_enabled = 0.0;
uniform float ortho_fade_start = 4500.0;
uniform float ortho_fade_end = 22000.0;

uniform vec3 sun_direction = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 0.94, 0.82);
uniform float sun_energy = 1.4;
uniform vec3 sky_top : source_color = vec3(0.16, 0.34, 0.66);
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_solar_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_antisolar_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 fog_light_color : source_color = vec3(0.65, 0.72, 0.80);
uniform float fog_sky_affect = 0.30;
uniform float fog_aerial_perspective = 0.65;
uniform float fog_begin = 55000.0;
uniform float fog_end = 100000.0;
uniform float fog_curve = 2.0;
uniform float fog_density = 1.0;
uniform float low_sun_weight = 0.0;
uniform float overcast_weight = 0.0;

uniform vec2 wind_dir = vec2(-0.707, 0.707);
uniform float wind_speed = 2.5;
uniform float wave_scale_a = 0.045;
uniform float wave_scale_b = 0.014;
uniform float wave_strength = 0.22;
uniform float surface_alpha = 0.93;
uniform float shore_fade_depth = 1.4;

// Night moonlight glitter path & storm rain surface effects (spec 0014).
// All active gains default to 0.0 so calm clear midday renders stay bit-identical.
uniform vec3 moon_direction = vec3(0.350, 0.410, -0.842);
uniform float moon_illumination = 0.0;
uniform vec3 moon_color : source_color = vec3(0.84, 0.90, 1.00);
uniform float moon_glint_gain = 0.0;
uniform float rain_dimple_strength = 0.0;
uniform float storm_darkening = 0.0;
uniform float lightning_water_flash = 0.0;
uniform float rain_ripple_time = 0.0;

#include "cloud_shadow_map.gdshaderinc"
// Dynamic sun-projected cumulus cloud shadows (legacy fallback when
// cloud_shadow_map_enabled < 0.5; 0.0 = strictly off / zero ALU).
uniform float cloud_shadow_strength = 0.0;
uniform float cloud_shadow_coverage = 0.0;
uniform float cloud_shadow_softness = 0.14;
uniform vec2 cloud_shadow_offset = vec2(0.0);

// PreTransparent volumetric 3D cloud buffer (RGB = inscattered radiance, A = transmittance).
// Composited after distance fog so clouds in front of the ocean (in-cloud, storms, and
// above-cloud flight over water) are never overwritten by the transparent water pass.
uniform sampler2D cloud_vol_tex : filter_linear, repeat_disable;
uniform float cloud_vol_enabled = 0.0;

varying vec3 world_pos;
varying vec2 source_pos;

float sea_hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float cloud_shadow_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    vec2 i0 = mod(i, 128.0);
    vec2 i1 = mod(i + vec2(1.0, 0.0), 128.0);
    vec2 i2 = mod(i + vec2(0.0, 1.0), 128.0);
    vec2 i3 = mod(i + vec2(1.0, 1.0), 128.0);
    return mix(
        mix(sea_hash12(i0), sea_hash12(i1), u.x),
        mix(sea_hash12(i2), sea_hash12(i3), u.x),
        u.y);
}

float sample_cloud_shadow(vec2 p_source, float cam_dist) {
    float dist_fade = 1.0 - smoothstep(28000.0, 74000.0, cam_dist);
    if (dist_fade <= 0.001) {
        return 0.0;
    }
    // Matches terrain_common.gdshaderinc and CloudShadowModel.WrapPeriodMeters exactly so
    // cloud shadows align seamlessly across coastlines on land and open sea.
    vec2 u = (p_source + cloud_shadow_offset) * (1.0 / 6400.0);
    vec2 warp = vec2(
        cloud_shadow_noise(u + vec2(13.7, 29.3)),
        cloud_shadow_noise(u + vec2(57.1, 11.9))
    ) - vec2(0.5);
    vec2 p1 = vec2(u.x - 2.0 * u.y, 2.0 * u.x + u.y) + warp * 0.85;
    vec2 p2 = vec2(3.0 * u.x + 4.0 * u.y, -4.0 * u.x + 3.0 * u.y) + warp * 1.45;
    float n1 = cloud_shadow_noise(p1);
    float n2 = cloud_shadow_noise(p2 + vec2(31.4, 17.8));
    float fbm = n1 * 0.68 + n2 * 0.32;
    float thresh = mix(0.70, 0.28, clamp(cloud_shadow_coverage, 0.0, 1.0));
    float half_w = max(cloud_shadow_softness, 0.08);
    return smoothstep(thresh - half_w, thresh + half_w, fbm) * dist_fade;
}

float sea_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    vec2 i0 = mod(i, 2048.0);
    vec2 i1 = mod(i + vec2(1.0, 0.0), 2048.0);
    vec2 i2 = mod(i + vec2(0.0, 1.0), 2048.0);
    vec2 i3 = mod(i + vec2(1.0, 1.0), 2048.0);
    return mix(
        mix(sea_hash12(i0), sea_hash12(i1), u.x),
        mix(sea_hash12(i2), sea_hash12(i3), u.x),
        u.y);
}

vec2 sea_hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

// Single-scale concentric raindrop splash/impact dimple layer in world XZ.
// Returns vec3(slope_x, slope_z, crown_sparkle).
vec3 sea_rain_ring_layer(vec2 pos, float cell_size, float rate, float t, float seed_bias) {
    vec2 g = pos / cell_size;
    vec2 base = floor(g - 0.5);
    vec2 slope_sum = vec2(0.0);
    float crown_sum = 0.0;
    for (int dy = 0; dy <= 1; dy++) {
        for (int dx = 0; dx <= 1; dx++) {
            vec2 cell = base + vec2(float(dx), float(dy));
            vec2 wcell = mod(cell, 2048.0);
            float phase_off = sea_hash12(wcell + vec2(seed_bias, seed_bias * 1.73));
            float cycle = t * rate + phase_off * 6.0;
            float drop_id = floor(cycle);
            float age = fract(cycle);
            vec2 jitter = sea_hash22(wcell + vec2(mod(drop_id, 512.0) * 1.37 + seed_bias, 7.13));
            vec2 center = cell + vec2(0.18) + jitter * 0.64;
            vec2 delta = g - center;
            float dist = length(delta);
            float radius = 0.06 + age * 0.54;
            float band = dist - radius;
            float env = exp(-band * band * 26.0)
                * (1.0 - age)
                * smoothstep(0.0, 0.06, age)
                * (1.0 - smoothstep(0.42, 0.64, dist));
            float ripple = sin(band * 22.0) * env;
            vec2 dir = dist > 1e-4 ? delta / dist : vec2(0.0);
            slope_sum += dir * ripple;
            float ring_crest = max(sin(band * 22.0), 0.0) * env * 0.55;
            float crown = (1.0 - smoothstep(0.015, 0.11, dist))
                * (1.0 - smoothstep(0.0, 0.14, age))
                * smoothstep(0.0, 0.025, age);
            crown_sum += crown + ring_crest;
        }
    }
    return vec3(slope_sum, min(crown_sum, 1.0));
}

// Multi-scale raindrop dimpling (< 1,600 m full, fading cleanly to 0 at 2,200 m).
vec3 sea_rain_dimples(vec2 pos, float camera_distance, float t) {
    float master_fade = 1.0 - smoothstep(1600.0, 2200.0, camera_distance);
    if (master_fade <= 0.001) {
        return vec3(0.0);
    }
    vec3 acc = vec3(0.0);
    float w_fine = 1.0 - smoothstep(110.0, 320.0, camera_distance);
    if (w_fine > 0.001) {
        acc += sea_rain_ring_layer(pos, 1.8, 1.80, t, 3.1) * (0.58 * w_fine);
    }
    float w_med = 1.0 - smoothstep(520.0, 1150.0, camera_distance);
    if (w_med > 0.001) {
        acc += sea_rain_ring_layer(pos, 4.6, 1.32, t, 17.7) * (0.54 * w_med);
    }
    float w_broad = smoothstep(70.0, 240.0, camera_distance);
    if (w_broad > 0.001) {
        acc += sea_rain_ring_layer(pos, 10.5, 0.96, t, 41.3) * (0.40 * w_broad);
    }
    return acc * master_fade;
}

// Exact azimuthal horizon colour + low-sun Mie glow matching sky_atmosphere.gdshader
// at EYEDIR.y = 0, so grazing reflections and the curved-horizon fade blend seamlessly
// into the sky on both the solar and antisolar sides.
vec3 azimuthal_horizon(vec3 ray_dir) {
    vec3 horizon_col = sky_horizon;
    if (low_sun_weight > 0.001) {
        float solar_glow = low_sun_weight * (1.0 - overcast_weight * 0.85);
        vec2 ray_h = ray_dir.xz;
        vec2 sun_h = sun_direction.xz;
        float ray_len = length(ray_h);
        float sun_len = length(sun_h);
        float cos_az = (ray_len > 1e-4 && sun_len > 1e-4)
            ? dot(ray_h / ray_len, sun_h / sun_len)
            : 0.0;
        float solar_w = smoothstep(-0.35, 0.92, cos_az);
        float anti_w = smoothstep(0.10, -0.85, cos_az);
        horizon_col = mix(sky_horizon, sky_solar_horizon, solar_w * 0.85);
        horizon_col = mix(horizon_col, sky_antisolar_horizon, anti_w * 0.80);

        vec3 h_dir = ray_len > 1e-4 ? vec3(ray_h.x / ray_len, 0.0, ray_h.y / ray_len) : vec3(0.0, 0.0, 1.0);
        float sun_dot_h = clamp(dot(normalize(sun_direction), h_dir), 0.0, 1.0);
        float mie_broad = pow(sun_dot_h, 3.0) * 0.38 + pow(sun_dot_h, 14.0) * 0.60;
        float mie_corona = pow(sun_dot_h, 110.0) * 1.45;
        horizon_col += sky_solar_horizon * mie_broad * solar_glow * 0.80;
        horizon_col += sun_color * mie_corona * solar_glow * 1.10;
    }
    return horizon_col;
}

vec3 sky_reflection(vec3 reflected) {
    float h = clamp(reflected.y, 0.0, 1.0);
    vec3 hor = azimuthal_horizon(reflected);
    vec3 colour = mix(hor, sky_top, pow(h, 0.45));
    float sun_disc_scale = moon_glint_gain > 0.001
        ? (1.0 - smoothstep(0.001, 0.30, moon_glint_gain))
        : 1.0;
    if (sun_disc_scale > 0.001) {
        float sun = max(dot(reflected, normalize(sun_direction)), 0.0);
        colour += sun_color * (pow(sun, 1400.0) * 26.0 + pow(sun, 36.0) * 0.22) * sun_disc_scale;
    }
    return colour;
}

void vertex() {
    vec3 world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    if (curvature > 0.0) {
        vec2 delta = world.xz - CAMERA_POSITION_WORLD.xz;
        float distance = length(delta);
        float ramp = smoothstep(10500.0, 18500.0, distance);
        float drop = dot(delta, delta) / (2.0 * EARTH_RADIUS) * ramp * curvature;
        VERTEX.y -= drop;
        world.y -= drop;
    }
    world_pos = world;
    source_pos = globe_grid.z > 0.5 ? UV + globe_grid.xy : world.xz;
}

uniform bool lod_debug = false;

void fragment() {
    bool era_water = false;
    if (mask_enabled > 0.5) {
        vec2 mask_uv = (source_pos - mask_rect.xy) / mask_rect.zw;
        float mask_inside = step(0.0, mask_uv.x) * step(mask_uv.x, 1.0)
            * step(0.0, mask_uv.y) * step(mask_uv.y, 1.0);
        vec3 mask = texture(mask_tex, clamp(mask_uv, vec2(0.0), vec2(1.0))).rgb;
        era_water = mask_inside > 0.5 && mask.g > 0.5;
        if (mask_inside > 0.5 && mask.r > 0.5 && mask.g < 0.5) {
            discard;
        }
        if (inland_enabled && !era_water) {
            vec2 uv_inland = (source_pos - inland_rect.xy) / inland_rect.zw;
            if (all(greaterThanEqual(uv_inland, vec2(0.0))) && all(lessThan(uv_inland, vec2(1.0)))
                && texture(inland_tex, uv_inland).r > 0.5) {
                discard;
            }
        }
    }

    vec2 flow = normalize(wind_dir + vec2(1e-5, 0.0));
    vec2 across = vec2(-flow.y, flow.x);
    float drift = max(wind_speed, 1.0) * 0.28;
    vec2 p = world_pos.xz;
    vec2 p_sea = globe_grid.z > 0.5 ? source_pos : world_pos.xz;
    float camera_distance = length(CAMERA_POSITION_WORLD - world_pos);

    float wind_norm = clamp(wind_speed / 16.0, 0.0, 1.0);
    float swell_noise = (wind_speed > 3.0 && camera_distance < 24000.0)
        ? sea_noise(p_sea * 0.0045 - flow * (TIME * 0.012))
        : 0.5 + 0.5 * sin(world_pos.x * 0.0009 + world_pos.z * 0.0013);
    vec2 uv_warp = (wind_speed > 3.0 && camera_distance < 18000.0)
        ? vec2(swell_noise - 0.5, sea_noise(p_sea * 0.0061 + vec2(17.3, 9.7)) - 0.5) * (0.28 * wind_norm)
        : vec2(0.0);

    vec2 uv_a = vec2(dot(p, across), dot(p, flow) - TIME * drift) * wave_scale_a + uv_warp * 0.45;
    vec2 flow_b = normalize(flow + across * 0.55);
    vec2 across_b = vec2(-flow_b.y, flow_b.x);
    vec2 uv_b = vec2(dot(p, across_b), dot(p, flow_b) - TIME * drift * 0.7)
        * wave_scale_b + uv_warp;
    vec3 n_a = texture(normal_a, uv_a).xyz * 2.0 - 1.0;
    vec3 n_b = texture(normal_b, uv_b).xyz * 2.0 - 1.0;

    float swell = wind_speed > 3.0
        ? (0.68 + 0.56 * swell_noise)
        : (0.75 + 0.35 * sin(world_pos.x * 0.0009 + world_pos.z * 0.0013));
    float strength = wave_strength * swell
        * (0.45 + 0.55 * clamp(wind_speed / 8.0, 0.0, 1.0));
    if (storm_darkening > 0.001) {
        strength *= 1.0 + 0.28 * storm_darkening;
    }
    vec2 slope = (n_a.xy * 1.2 + n_b.xy) * strength;
    vec2 world_slope = vec2(
        across.x * slope.x + flow.x * slope.y,
        across.y * slope.x + flow.y * slope.y);
    float rain_crown = 0.0;
    if (rain_dimple_strength > 0.001 && camera_distance < 2200.0) {
        vec3 dimples = sea_rain_dimples(p_sea, camera_distance, rain_ripple_time);
        world_slope += dimples.xy * (0.62 * rain_dimple_strength);
        rain_crown = dimples.z * rain_dimple_strength;
    }
    vec3 n = normalize(vec3(world_slope.x, 1.0, world_slope.y));
    NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);

    vec3 view_dir = normalize(CAMERA_POSITION_WORLD - world_pos);
    float fresnel = 0.02 + 0.98 * pow(1.0 - clamp(dot(n, view_dir), 0.0, 1.0), 5.0);

    float water_depth = 8.0;
    if (camera_distance < 9000.0) {
        float depth = texture(depth_texture, SCREEN_UV).r;
        vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, depth);
        vec4 view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
        float scene_depth = -view.z / view.w;
        water_depth = max(0.0, scene_depth + VERTEX.z);
    }

    // Deep sea is a dark blue-green; the shelf turns greener and lighter.
    vec3 body = vec3(0.016, 0.055, 0.080);
    float shallow = 1.0 - smoothstep(0.3, 9.0, water_depth);
    body = mix(body, vec3(0.055, 0.115, 0.105), shallow * 0.75);
    body *= 0.94 + 0.12 * sin(world_pos.x * 0.0007 + world_pos.z * 0.0011);
    if (storm_darkening > 0.001) {
        vec3 storm_deep = vec3(0.010, 0.026, 0.035);
        vec3 storm_shallow = vec3(0.028, 0.050, 0.052);
        vec3 storm_body = mix(storm_deep, storm_shallow, shallow * 0.65);
        body = mix(body, storm_body, storm_darkening * 0.80);
    }

    vec3 reflected = reflect(-view_dir, n);
    vec3 reflection = sky_reflection(reflected) * fresnel;

    vec3 light = normalize(sun_direction);
    vec3 half_vector = normalize(view_dir + light);
    float rough = mix(0.07, 0.22, clamp(wind_speed / 14.0, 0.0, 1.0));
    float power = 2.0 / (rough * rough) - 2.0;
    float glint = pow(max(dot(n, half_vector), 0.0), power);
    glint *= (0.3 + 0.7 * fresnel) * (0.35 + 0.65 * clamp(wind_speed / 8.0, 0.0, 1.0));
    vec3 glint_colour = sun_color * glint * sun_energy * 3.6;

    // Night moonlit specular glitter path (GGX facets over rolling sea swells).
    // Strictly zero when moon_glint_gain <= 0.001 so daytime water stays bit-identical.
    vec3 moon_glint_colour = vec3(0.0);
    if (moon_glint_gain > 0.001 && moon_illumination > 0.01) {
        glint_colour *= 1.0 - smoothstep(0.001, 0.30, moon_glint_gain);
        vec3 m_dir = normalize(moon_direction);
        float m_above = smoothstep(-0.01, 0.04, m_dir.y);
        if (m_above > 0.001) {
            float facet_near = 1.0 - smoothstep(1400.0, 12000.0, camera_distance);
            vec2 moon_detail = (n_a.xy * 0.075 + n_b.xy * 0.055) * (0.45 + 0.55 * facet_near);
            vec2 moon_wslope = world_slope * mix(1.0, 1.30, facet_near)
                + vec2(across.x * moon_detail.x + flow.x * moon_detail.y,
                       across.y * moon_detail.x + flow.y * moon_detail.y);
            vec3 n_moon = normalize(vec3(moon_wslope.x, 1.0, moon_wslope.y));
            vec3 h_moon = normalize(view_dir + m_dir);
            float ndh_m = max(dot(n_moon, h_moon), 0.0);
            float vdh_m = max(dot(view_dir, h_moon), 0.0);
            float f_moon = 0.02 + 0.98 * pow(1.0 - vdh_m, 5.0);

            float dist_aa = smoothstep(5000.0, 28000.0, camera_distance);
            float alpha_sharp = mix(mix(0.032, 0.068, wind_norm), 0.088, dist_aa);
            float a2_sharp = alpha_sharp * alpha_sharp;
            float d_sharp_den = ndh_m * ndh_m * (a2_sharp - 1.0) + 1.0;
            float d_sharp = a2_sharp / max(3.14159265 * d_sharp_den * d_sharp_den, 1e-5);

            float alpha_swell = mix(0.088, 0.145, wind_norm);
            float a2_swell = alpha_swell * alpha_swell;
            float d_swell_den = ndh_m * ndh_m * (a2_swell - 1.0) + 1.0;
            float d_swell = a2_swell / max(3.14159265 * d_swell_den * d_swell_den, 1e-5);

            // Narrow corridor gate keeps shadowed ocean outside the glitter path dark.
            float corridor = smoothstep(mix(0.90, 0.83, wind_norm), 0.985, h_moon.y);
            float facet_crest = 0.58 + 0.58 * clamp(length(n_a.xy) * 0.95 + length(n_b.xy) * 0.65, 0.0, 1.0);
            float wave_breakup = (0.36 + 0.84 * clamp(swell_noise, 0.0, 1.0)) * facet_crest;
            float dist_fade = (1.0 - smoothstep(13000.0, 38000.0, camera_distance))
                * smoothstep(0.008, 0.045, abs(view_dir.y));
            float moon_spec = (d_sharp * 0.0058 + d_swell * 0.0036)
                * mix(0.32, 1.0, f_moon)
                * corridor * wave_breakup * dist_fade;
            moon_glint_colour = moon_color * moon_spec * moon_glint_gain * m_above;
        }
    }

    // Coastal breaking surf (0.04..2.2 m vertical depth, < 4200 m) and wind-driven open-ocean whitecaps.
    float vertical_depth = water_depth * clamp(abs(view_dir.y), 0.16, 1.0);
    // Screen-space depth gradient in uniform control flow so flat submerged coarse terrain
    // triangles far offshore cannot trigger false surf foam across open water.
    float world_px = max(length(vec2(dFdx(world_pos.x), dFdy(world_pos.z))), 0.25);
    float depth_slope = length(vec2(dFdx(vertical_depth), dFdy(vertical_depth))) / world_px;
    float shore_slope_gate = mix(1.0, smoothstep(0.008, 0.024, depth_slope),
        smoothstep(0.35, 0.85, vertical_depth));
    float surf_foam = 0.0;
    if (camera_distance < 4200.0 && vertical_depth > 0.03 && vertical_depth < 2.2) {
        float surf_dist = 1.0 - smoothstep(1400.0, 4200.0, camera_distance);
        float surf_detail = 1.0 - smoothstep(500.0, 2200.0, camera_distance);
        float n_macro = sea_noise(p_sea * 0.018);
        float n_med = sea_noise(p_sea * 0.068 + vec2(3.7, 9.1));
        float n_fine = sea_noise(p_sea * 0.24 - vec2(TIME * 0.06, TIME * 0.04));
        float n_lace = sea_noise(p_sea * 0.58 + vec2(n_med * 1.4, n_fine * 1.4));
        float lacy = mix(n_med * 0.60 + n_fine * 0.40, n_fine * 0.52 + n_lace * 0.48, surf_detail);

        float d_warp = vertical_depth + (n_macro - 0.5) * 0.78 + (n_med - 0.5) * 0.34;
        float swash_zone = smoothstep(0.04, 0.16, vertical_depth) * (1.0 - smoothstep(0.30, 0.95, d_warp));
        float swash_pulse = 0.74 + 0.26 * sin(TIME * 0.72 + n_macro * 6.283);
        float swash_foam = swash_zone * smoothstep(0.22, 0.66, lacy * swash_pulse + 0.20 * swash_zone);

        float crest_phase = d_warp * 5.80 + TIME * 0.65 + n_macro * 4.2 + n_med * 1.6;
        float wave_arc = pow(0.5 + 0.5 * sin(crest_phase), 2.6);
        float breaker_zone = smoothstep(0.14, 0.42, vertical_depth)
            * (1.0 - smoothstep(1.15, 1.85, vertical_depth))
            * (1.0 - smoothstep(1.20, 1.95, d_warp));
        float breaker_breakup = smoothstep(0.20, 0.70, lacy * 0.65 + n_med * 0.38 + wave_arc * 0.28);
        float breaker_foam = breaker_zone * wave_arc * breaker_breakup;

        float surf_wind = mix(0.62, 1.0, smoothstep(1.5, 13.0, wind_speed));
        surf_foam = clamp((swash_foam * 0.90 + breaker_foam * 1.25) * surf_wind * surf_dist * shore_slope_gate, 0.0, 0.94);
    }

    float whitecap_foam = 0.0;
    float wc_wind = smoothstep(3.2, 14.5, wind_speed);
    if (wc_wind > 0.001 && camera_distance < 7800.0 && vertical_depth > 0.35) {
        float wc_dist = (1.0 - smoothstep(1800.0, 7500.0, camera_distance))
            * smoothstep(0.35, 1.35, vertical_depth);
        float wc_detail = 1.0 - smoothstep(650.0, 2600.0, camera_distance);
        vec2 p_w = vec2(dot(p_sea, across), dot(p_sea, flow) - TIME * drift * 0.85);
        float gust = sea_noise(p_sea * 0.0055 - flow * (TIME * 0.015));
        vec2 slope_wc = mix(n_b.xy * 1.35, n_a.xy * 1.15 + n_b.xy, wc_detail);
        float raw_steep = length(slope_wc) * (0.75 + 0.45 * swell_noise);
        float crest_warp = sea_noise(p_w * vec2(0.014, 0.022));
        float crest_noise = sea_noise(p_w * vec2(0.024, 0.088) + vec2(crest_warp * 1.8, -crest_warp * 1.2));
        float streak_noise = sea_noise(p_w * vec2(0.11, 0.016) + vec2(0.0, crest_warp * 1.5));
        float foam_tex = mix(0.62, sea_noise(p_sea * 0.26 + flow * (TIME * 0.12)), wc_detail);

        float crest_field = raw_steep * 0.48 + crest_noise * 0.56 + gust * 0.34;
        float thresh = mix(1.06, 0.78, wc_wind);
        float soft_band = mix(0.38, 0.24, wc_detail);
        float crest_foam = smoothstep(thresh, thresh + soft_band, crest_field)
            * smoothstep(0.24, 0.72, foam_tex + 0.24);
        float spindrift = smoothstep(thresh - 0.06, thresh + soft_band + 0.06, crest_field * 0.72 + streak_noise * 0.48)
            * (0.42 * wc_wind) * smoothstep(0.28, 0.76, foam_tex);
        whitecap_foam = clamp((crest_foam + spindrift) * wc_wind * wc_dist, 0.0, 0.90);
    }

    float foam = clamp(max(surf_foam, whitecap_foam), 0.0, 0.94);

    float fade = 0.0;
    if (ortho_enabled > 0.5) {
        vec2 uv_raw = (source_pos - ortho_rect.xy) / ortho_rect.zw;
        float ortho_margin = smoothstep(0.0, 0.08, uv_raw.x) * (1.0 - smoothstep(0.92, 1.0, uv_raw.x))
            * smoothstep(0.0, 0.08, uv_raw.y) * (1.0 - smoothstep(0.92, 1.0, uv_raw.y));
        fade = smoothstep(ortho_fade_start, ortho_fade_end, camera_distance) * ortho_margin;
        if (fade > 0.001) {
            vec2 uv = clamp(uv_raw, vec2(0.0), vec2(1.0));
            vec3 photo = texture(ortho_tex, uv).rgb;
            vec3 photo_tint = storm_darkening > 0.001
                ? mix(vec3(0.82, 0.96, 1.04), vec3(0.50, 0.60, 0.66), storm_darkening * 0.68)
                : vec3(0.82, 0.96, 1.04);
            body = mix(body, photo * photo_tint, fade * 0.72);
            // Preserve grazing Fresnel sky reflection at distance so the far sea never
            // collapses into a dark band before reaching the curved horizon.
            reflection *= 1.0 - fade * 0.55 * (1.0 - fresnel);
            glint_colour *= 1.0 - fade;
        }
    }

    vec3 foam_scatter = vec3(0.0);
    if (foam > 0.001) {
        vec3 foam_albedo = mix(vec3(0.84, 0.88, 0.90), vec3(0.86, 0.87, 0.85), surf_foam / max(foam, 1e-4));
        body = mix(body, foam_albedo, foam);
        reflection *= 1.0 - foam * 0.88;
        glint_colour *= 1.0 - foam * 0.92;
        moon_glint_colour *= 1.0 - foam * 0.90;
        vec3 sky_amb = mix(sky_horizon, sky_top, 0.45);
        float sun_scatter = clamp(dot(n, light) * 0.55 + 0.45, 0.0, 1.0);
        foam_scatter = foam_albedo * (
            sun_color * (sun_energy * 0.14 * sun_scatter)
            + sky_amb * (0.10 * clamp(sun_energy, 0.02, 1.2))
        ) * foam;
        if (lightning_water_flash > 0.001) {
            foam_scatter += foam_albedo * vec3(0.78, 0.88, 1.00) * (lightning_water_flash * 0.30 * foam);
        }
    }

    vec3 storm_fx_emission = vec3(0.0);
    if (rain_crown > 0.001) {
        vec3 crown_tint = mix(sky_horizon, vec3(0.84, 0.90, 0.96), 0.42);
        storm_fx_emission += crown_tint * (rain_crown * (0.28 + 0.42 * lightning_water_flash))
            * (1.0 - foam * 0.85);
    }
    if (lightning_water_flash > 0.001) {
        vec3 flash_col = vec3(0.76, 0.86, 1.00);
        vec3 flash_half = normalize(view_dir + vec3(0.0, 0.88, 0.0));
        float flash_spec = pow(max(dot(n, flash_half), 0.0), 18.0);
        storm_fx_emission += flash_col * lightning_water_flash
            * ((0.14 + 0.48 * fresnel) + flash_spec * 0.52)
            * (1.0 - foam * 0.72);
    }

    float cs_w = 0.0;
    if (cloud_shadow_map_enabled > 0.5) {
        cs_w = sample_volumetric_cloud_shadow(world_pos);
    } else if (cloud_shadow_strength > 0.001) {
        cs_w = sample_cloud_shadow(source_pos, camera_distance) * cloud_shadow_strength;
    }
    if (cs_w > 0.001) {
        body *= mix(vec3(1.0), vec3(0.44, 0.52, 0.64), cs_w);
        float refl_shadow = cs_w * (1.0 - fresnel * 0.55);
        reflection *= mix(vec3(1.0), vec3(0.72, 0.78, 0.85), refl_shadow);
        glint_colour *= 1.0 - cs_w * 0.88;
        foam_scatter *= 1.0 - cs_w * 0.52;
    }

    // Wind chop breaks up the horizon a little; a flat plane at range reads
    // like painted paper, so keep some normal variation at distance too.
    ALBEDO = body;
    ROUGHNESS = mix(0.9, 0.98, foam);
    METALLIC = 0.0;
    SPECULAR = 0.0;
    EMISSION = reflection + glint_colour + moon_glint_colour + foam_scatter + storm_fx_emission;

    float shore = smoothstep(0.02, shore_fade_depth, water_depth);
    float alpha = clamp(surface_alpha * mix(0.08, 1.0, shore), 0.0, 1.0);
    alpha = max(alpha, surf_foam * 0.85);
    // Beyond the shallow shoreline shelf (1.2..4.0 m) or 9 km depth-texture cutoff,
    // the open sea is fully opaque so underwater terrain/chunk boundaries never bleed through.
    float deep_opaque = max(
        smoothstep(1.2, 4.0, water_depth),
        smoothstep(8000.0, 9500.0, camera_distance));
    alpha = mix(alpha, 1.0, deep_opaque);

    vec3 view_ray_fog = normalize(world_pos - CAMERA_POSITION_WORLD);
    vec3 sky_h_fog = azimuthal_horizon(view_ray_fog);
    vec3 horizon_sky = mix(sky_h_fog, fog_light_color, fog_sky_affect);

    if (globe_grid.z > 0.5 || curvature > 0.5) {
        float height = max(CAMERA_POSITION_WORLD.y - 0.3, 1.0);
        float tangent = sqrt(height * (2.0 * EARTH_RADIUS + height));
        float haze = smoothstep(0.55 * tangent, 0.96 * tangent, camera_distance);
        ALBEDO *= 1.0 - haze;
        EMISSION = mix(EMISSION, horizon_sky, haze);
        alpha = mix(alpha, 1.0, haze);
    }

    // Apply matching distance depth fog BEFORE volumetric clouds so thick clouds over the
    // sea never get re-tinted by distant water fog, eliminating horizon seams in-cloud.
    if (fog_density > 0.0001 && fog_end > fog_begin + 1.0) {
        float fog_t = clamp((camera_distance - fog_begin) / max(fog_end - fog_begin, 1.0), 0.0, 1.0);
        float env_fog = clamp(pow(fog_t, max(fog_curve, 0.01)) * fog_density, 0.0, 1.0);
        vec3 env_fog_col = mix(fog_light_color, horizon_sky, clamp(fog_aerial_perspective * 0.65, 0.0, 1.0));
        ALBEDO *= 1.0 - env_fog;
        EMISSION = mix(EMISSION, env_fog_col, env_fog);
    }

    if (cloud_vol_enabled > 0.5) {
        vec4 vc = texture(cloud_vol_tex, SCREEN_UV);
        float vc_t = clamp(vc.a, 0.0, 1.0);
        // Physical Beer-Lambert guard against Godot's fallback white texture (1,1,1,1):
        // full sky transmittance (>= 0.9995) cannot simultaneously carry RGB sum > 2.5.
        if (!(vc_t >= 0.9995 && (vc.r + vc.g + vc.b) > 2.5)) {
            ALBEDO *= vc_t;
            EMISSION = EMISSION * vc_t + max(vc.rgb, vec3(0.0));
        }
    }

    ALPHA = alpha;
    if (lod_debug) {
        ALBEDO = vec3(0.0);
        EMISSION = vec3(0.02, 0.85, 0.95);
    }
}
