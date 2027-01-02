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

#include "atmosphere.gdshaderinc"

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
uniform float low_sun_weight = 0.0;
uniform float overcast_weight = 0.0;

uniform vec2 wind_dir = vec2(-0.707, 0.707);
uniform float wind_speed = 2.5;
uniform float wave_scale_a = 0.045;
uniform float wave_scale_b = 0.014;
uniform float wave_strength = 0.22;
uniform float surface_alpha = 0.93;
uniform float shore_fade_depth = 1.4;
uniform float tropical_sea = 0.0;
// Optional global latitude-modulated sea palette (Spec 0193). Defaults keep legacy
// Europe (tropical_sea = 0.0) and Solomons (tropical_sea = 1.0) bit-identical.
uniform float global_latitude_sea = 0.0;
uniform float tropical_sea_lat = 49.2;
uniform bool sea_use_uv2_lat = false;
uniform vec2 sea_render_origin = vec2(0.0);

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

#include "direct_sun.gdshaderinc"
#include "volumetric_cloud_overlay.gdshaderinc"
#include "water_surface_common.gdshaderinc"

varying vec3 world_pos;
varying vec2 source_pos;
varying vec2 local_wave_pos;
varying vec2 origin_wave_pos;
varying vec2 sea_geo_pos;

float sea_hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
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
    if (atmo_range.w > 0.75) {
        return atmo_mirrored(reflected);
    }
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
    local_wave_pos = globe_grid.z > 0.5 ? UV : world.xz;
    origin_wave_pos = globe_grid.z > 0.5 ? globe_grid.xy : sea_render_origin;
    sea_geo_pos = sea_use_uv2_lat ? UV2 : vec2(0.0, -tropical_sea_lat);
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
    // Compute continuous world-XZ screen derivatives once in uniform control flow for textureGrad.
    vec2 dpdx = dFdx(local_wave_pos);
    vec2 dpdy = dFdy(local_wave_pos);
    vec2 p_sea = local_wave_pos + origin_wave_pos;
    float camera_distance = length(CAMERA_POSITION_WORLD - world_pos);

    float wind_norm = clamp(wind_speed / 16.0, 0.0, 1.0);
    vec2 macro_swirl;
    vec4 wp = ws_wind_patches(p_sea, across, flow, TIME, wind_speed, macro_swirl);
    float gust_amp = wp.x;
    float calm_slick = wp.y;
    float wave_group = wp.z;
    float body_mottle = wp.w;
    float swell_noise = clamp((wave_group - 0.55) / 0.91, 0.0, 1.0);

    // Non-harmonic rotated cross-wind bases so wave cascades never beat into a square grid.
    vec2 flow_1 = normalize(flow + across * 0.34);
    vec2 across_1 = vec2(-flow_1.y, flow_1.x);
    vec2 flow_2 = normalize(flow - across * 0.51);
    vec2 across_2 = vec2(-flow_2.y, flow_2.x);
    vec2 flow_3 = normalize(flow + across * 0.78);
    vec2 across_3 = vec2(-flow_3.y, flow_3.x);

    // Distance-banded 4-cascade stochastic wave synthesis (fine chop -> medium wind waves
    // -> broad cross-swell -> long macro ocean undulation). Cascades 0 and 3 are disjoint
    // in range so every fragment samples at most 3 cascades (<= 9 cached L1/L2 taps).
    float w0 = 1.0 - smoothstep(380.0, 1150.0, camera_distance);
    float w1 = 1.0 - smoothstep(2800.0, 10500.0, camera_distance);
    float w2 = mix(0.52, 1.0, smoothstep(140.0, 850.0, camera_distance))
        * (1.0 - smoothstep(15000.0, 38000.0, camera_distance));
    float w3 = smoothstep(1350.0, 3400.0, camera_distance)
        * (1.0 - smoothstep(26000.0, 68000.0, camera_distance));

    vec2 warp_near = macro_swirl * 11.0;
    vec2 warp_broad = macro_swirl * 30.0;
    vec2 slope_c0 = vec2(0.0);
    vec2 slope_c1 = vec2(0.0);
    vec2 slope_c2 = vec2(0.0);
    vec2 slope_c3 = vec2(0.0);

    if (w0 > 0.005) {
        slope_c0 = ws_sample_stochastic(
            normal_a, local_wave_pos + warp_near, origin_wave_pos, dpdx, dpdy,
            across, flow, 23.0, 64.0, TIME * drift * 1.10, 0.36, 1.7);
    }
    if (w1 > 0.005) {
        slope_c1 = ws_sample_stochastic(
            normal_a, local_wave_pos + warp_near * 1.6, origin_wave_pos, dpdx, dpdy,
            across_1, flow_1, 71.0, 192.0, TIME * drift * 0.78, 0.42, 13.3);
    }
    if (w2 > 0.005) {
        slope_c2 = ws_sample_stochastic(
            normal_b, local_wave_pos + warp_broad, origin_wave_pos, dpdx, dpdy,
            across_2, flow_2, 223.0, 512.0, TIME * drift * 0.52, 0.52, 29.9);
    }
    if (w3 > 0.005) {
        slope_c3 = ws_sample_stochastic(
            normal_b, local_wave_pos + warp_broad * 1.6, origin_wave_pos, dpdx, dpdy,
            across_3, flow_3, 661.0, 1280.0, TIME * drift * 0.30, 0.62, 53.1);
    }

    // Wind gusts & calm slicks modulate fine/medium chop strongly while subtle long swells
    // persist underneath without creating pillowy macro domes at high altitude.
    float chop_mod = gust_amp * mix(1.0, 0.34, calm_slick);
    float swell_mod = mix(0.72, 1.20, swell_noise) * mix(1.0, 0.76, calm_slick);
    float strength = wave_strength
        * (0.48 + 0.52 * clamp(wind_speed / 8.0, 0.0, 1.0));
    if (storm_darkening > 0.001) {
        strength *= 1.0 + 0.28 * storm_darkening;
    }

    float eff_tropical_sea = (tropical_sea < -0.5 || global_latitude_sea > 0.5)
        ? (1.0 - smoothstep(18.0, 28.0, abs(sea_use_uv2_lat ? -sea_geo_pos.y : tropical_sea_lat)))
        : tropical_sea;

    vec2 raw_chop = slope_c0 * (0.98 * w0) + slope_c1 * (0.90 * w1);
    vec2 raw_swell = (slope_c2 * (0.56 * w2) + slope_c3 * (0.22 * w3)) * (1.0 + 0.18 * eff_tropical_sea);
    vec2 world_slope = (raw_chop * chop_mod + raw_swell * swell_mod) * strength;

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

    float water_depth = 20.0;
    float depth_sample_fade = 1.0 - smoothstep(6500.0, 9000.0, camera_distance);
    if (camera_distance < 9000.0) {
        float depth = texture(depth_texture, SCREEN_UV).r;
        vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, depth);
        vec4 view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
        float scene_depth = -view.z / view.w;
        water_depth = max(0.0, scene_depth + VERTEX.z);
    }

    // Deep sea is a dark blue-green in temperate waters and rich clear sapphire-cobalt in the
    // tropical South Pacific; shallow coastal shelves shift to turbid green in Europe or glowing
    // turquoise/aquamarine coral reef lagoons in the Solomon Islands (eff_tropical_sea = 1.0).
    vec3 deep_cool = mix(vec3(0.013, 0.049, 0.075), vec3(0.005, 0.030, 0.105), eff_tropical_sea);
    vec3 deep_warm = mix(vec3(0.021, 0.064, 0.084), vec3(0.009, 0.048, 0.128), eff_tropical_sea);
    vec3 body = mix(deep_cool, deep_warm, body_mottle);
    float shallow_range = mix(9.0, 16.5, eff_tropical_sea);
    float shallow = (1.0 - smoothstep(0.3, shallow_range, water_depth)) * depth_sample_fade;
    vec3 shallow_col = vec3(0.055, 0.115, 0.105);
    if (eff_tropical_sea > 0.001) {
        float reef_patch = sea_noise(p_sea * 0.0055) * 0.60 + sea_noise(p_sea * 0.019 + vec2(4.3, 7.1)) * 0.40;
        float sandbar = 1.0 - smoothstep(0.2, 4.8, water_depth);
        vec3 outer_reef = vec3(0.022, 0.215, 0.255);
        vec3 inner_lagoon = mix(vec3(0.042, 0.305, 0.315), vec3(0.115, 0.420, 0.365), sandbar);
        // Dark coral heads mottling bright sandy reef flats.
        vec3 trop_shallow = mix(outer_reef, inner_lagoon, smoothstep(0.15, 0.85, shallow))
            * mix(0.76, 1.14, smoothstep(0.24, 0.78, reef_patch));
        shallow_col = mix(shallow_col, trop_shallow, eff_tropical_sea);
    }
    body = mix(body, shallow_col, shallow * mix(0.75, 0.92, eff_tropical_sea));
    float gust_shade = mix(1.06, 0.91, clamp((gust_amp - 0.46) / 1.10, 0.0, 1.0));
    body *= mix(gust_shade, 1.05, calm_slick * 0.65);
    if (storm_darkening > 0.001) {
        vec3 storm_deep = mix(vec3(0.010, 0.026, 0.035), vec3(0.008, 0.028, 0.058), eff_tropical_sea);
        vec3 storm_shallow = mix(vec3(0.028, 0.050, 0.052), vec3(0.035, 0.145, 0.155), eff_tropical_sea);
        vec3 storm_body = mix(storm_deep, storm_shallow, shallow * 0.65);
        body = mix(body, storm_body, storm_darkening * 0.80);
    }

    vec3 reflected = reflect(-view_dir, n);
    // Rougher wind-gust patches scatter sky reflection slightly higher toward zenith; calm slicks
    // stay sleek and mirror-like, giving real aerial sea patch contrast away from the sun path too.
    float patch_rough = clamp((gust_amp - 0.46) / 1.10, 0.0, 1.0) * (1.0 - calm_slick * 0.75);
    vec3 refl_dir = normalize(mix(reflected, normalize(vec3(reflected.x, max(reflected.y, 0.0) + 0.14, reflected.z)),
        patch_rough * 0.20 * (0.35 + 0.65 * wind_norm)));
    vec3 reflection = sky_reflection(refl_dir) * fresnel * mix(1.03, 0.93, patch_rough * 0.60);

    vec3 light = normalize(sun_direction);
    vec3 half_vector = normalize(view_dir + light);
    // Energy-conserving distance-adaptive Toksvig roughness: unresolved sub-pixel chop
    // broadens the sun path gently while scaling peak brightness by (rough_base / rough)^2
    // so high-altitude sun glare never washes out into milky white or dark leopard spots.
    float rough_base = mix(0.070, 0.22, clamp(wind_speed / 14.0, 0.0, 1.0));
    float unresolved_var = (1.0 - w0) * 0.30 + (1.0 - w1) * 0.45;
    float gust_rough_scale = mix(0.88, 1.18, patch_rough) * mix(1.0, 0.78, calm_slick);
    float rough = clamp(
        rough_base * gust_rough_scale + unresolved_var * mix(0.025, 0.070, wind_norm),
        0.052, 0.32);
    float power = 2.0 / (rough * rough) - 2.0;
    float ndh_sun = max(dot(n, half_vector), 0.0);
    float energy_norm = clamp((rough_base * rough_base) / max(rough * rough, 1e-4), 0.35, 1.35);
    float glint = pow(ndh_sun, power) * energy_norm;
    glint *= (0.3 + 0.7 * fresnel) * (0.35 + 0.65 * clamp(wind_speed / 8.0, 0.0, 1.0));
    vec3 glint_colour = sun_color * glint * sun_energy * 3.5;

    // Night moonlit specular glitter path (GGX facets over rolling sea swells).
    // Strictly zero when moon_glint_gain <= 0.001 so daytime water stays bit-identical.
    vec3 moon_glint_colour = vec3(0.0);
    if (moon_glint_gain > 0.001 && moon_illumination > 0.01) {
        glint_colour *= 1.0 - smoothstep(0.001, 0.30, moon_glint_gain);
        vec3 m_dir = normalize(moon_direction);
        float m_above = smoothstep(-0.01, 0.04, m_dir.y);
        if (m_above > 0.001) {
            float facet_near = 1.0 - smoothstep(1400.0, 12000.0, camera_distance);
            vec2 moon_wslope = world_slope * mix(1.05, 1.40, facet_near);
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
            float facet_crest = 0.58 + 0.58 * clamp(length(raw_chop) * 0.85 + length(raw_swell) * 0.65, 0.0, 1.0);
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
        float trop_surf = mix(1.0, 1.32, eff_tropical_sea);
        surf_foam = clamp((swash_foam * 0.90 + breaker_foam * 1.25) * surf_wind * trop_surf * surf_dist * shore_slope_gate, 0.0, 0.96);
    }

    float whitecap_foam = 0.0;
    float wc_wind = smoothstep(3.2, 14.5, wind_speed);
    if (wc_wind > 0.001 && camera_distance < 7800.0 && vertical_depth > 0.35) {
        float wc_dist = (1.0 - smoothstep(1800.0, 7500.0, camera_distance))
            * smoothstep(0.35, 1.35, vertical_depth);
        float wc_detail = 1.0 - smoothstep(650.0, 2600.0, camera_distance);
        vec2 p_w = vec2(dot(p_sea, across), dot(p_sea, flow) - TIME * drift * 0.85);
        // 2D curved domain warp on BOTH axes so gale whitecaps & spindrift meander organically
        // inside gust patches instead of lining up as straight parallel scratches.
        vec2 wc_warp = vec2(
            ws_fbm2(p_w * vec2(0.011, 0.015) + macro_swirl * 1.4),
            ws_fbm2(p_w * vec2(0.015, 0.011) + vec2(17.3, 9.1) - macro_swirl * 1.2)
        ) - 0.5;
        vec2 slope_wc = raw_chop * (0.65 * wc_detail + 0.35) + raw_swell * 0.95;
        float raw_steep = length(slope_wc) * (0.65 + 0.50 * wave_group);
        float crest_noise = ws_fbm2(p_w * vec2(0.022, 0.068) + wc_warp * vec2(2.6, 2.2));
        float streak_noise = ws_fbm2(p_w * vec2(0.072, 0.018) + wc_warp * vec2(3.1, 2.0) + macro_swirl * 2.2);
        float foam_tex = mix(0.60, ws_fbm2(p_sea * 0.24 + flow * (TIME * 0.12) + wc_warp * 1.5), wc_detail);

        float gust_wc = clamp((gust_amp - 0.46) / 1.10, 0.0, 1.0) * (1.0 - calm_slick * 0.85);
        float crest_field = raw_steep * 0.52 + crest_noise * 0.54 + gust_wc * 0.38;
        float thresh = mix(1.06, 0.78, wc_wind);
        float soft_band = mix(0.38, 0.24, wc_detail);
        float crest_foam = smoothstep(thresh, thresh + soft_band, crest_field)
            * smoothstep(0.24, 0.72, foam_tex + 0.22);
        float spindrift = smoothstep(thresh - 0.04, thresh + soft_band + 0.08, crest_field * 0.66 + streak_noise * 0.46)
            * (0.34 * wc_wind * (0.45 + 0.75 * gust_wc)) * smoothstep(0.30, 0.78, foam_tex);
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

    // Glint and foam get the average sun below the clouds from the weather code; use the sun here.
    float here = cloud_sun_share(world_pos) * cloud_sun_light.z;
    glint_colour *= here;
    foam_scatter *= mix(1.0, here, 0.6);

    // Wind chop breaks up the horizon a little; a flat plane at range reads
    // like painted paper, so keep some normal variation at distance too.
    ALBEDO = body;
    ROUGHNESS = mix(0.9, 0.98, foam);
    METALLIC = 0.0;
    SPECULAR = 0.0;
    direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
    EMISSION = reflection + glint_colour + moon_glint_colour + foam_scatter + storm_fx_emission;

    float eff_shore_fade = mix(shore_fade_depth, 2.35, eff_tropical_sea);
    float shore = smoothstep(0.02, eff_shore_fade, water_depth);
    float alpha = clamp(surface_alpha * mix(0.08, 1.0, shore), 0.0, 1.0);
    alpha = max(alpha, surf_foam * 0.85);
    // Beyond the shallow shoreline shelf or 9 km depth-texture cutoff,
    // the open sea is fully opaque so underwater terrain/chunk boundaries never bleed through.
    float deep_opaque = max(
        smoothstep(mix(1.2, 2.2, eff_tropical_sea), mix(4.0, 7.5, eff_tropical_sea), water_depth),
        smoothstep(8000.0, 9500.0, camera_distance));
    alpha = mix(alpha, 1.0, deep_opaque);

    // The calculated haze reaches the colour of the sky by itself, and its far edge melts into it.
    if (atmo_range.w < 0.75 && (globe_grid.z > 0.5 || curvature > 0.5)) {
        vec3 sky_h_fog = azimuthal_horizon(normalize(world_pos - CAMERA_POSITION_WORLD));
        vec3 horizon_sky = mix(sky_h_fog, fog_light_color, fog_sky_affect);
        float height = max(CAMERA_POSITION_WORLD.y - 0.3, 1.0);
        float tangent = sqrt(height * (2.0 * EARTH_RADIUS + height));
        float haze = smoothstep(0.55 * tangent, 0.96 * tangent, camera_distance);
        ALBEDO *= 1.0 - haze;
        EMISSION = mix(EMISSION, horizon_sky, haze);
        alpha = mix(alpha, 1.0, haze);
    }

    // Haze comes before the clouds, so that clouds over the sea are not tinted by the haze behind them.
    atmo_apply(world_pos - CAMERA_POSITION_WORLD, ALBEDO, EMISSION);

    apply_volumetric_cloud_overlay(SCREEN_UV, ALBEDO, EMISSION);

    ALPHA = alpha;
    if (lod_debug) {
        ALBEDO = vec3(0.0);
        EMISSION = vec3(0.02, 0.85, 0.95);
    }
}
