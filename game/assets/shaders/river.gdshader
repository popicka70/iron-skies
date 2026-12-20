// River, canal and lake water (spec 0014 shading pass).
//
// Geometry provides two attributes per vertex:
//   UV.x  = local water width in metres (2 x distance to the bank)
//   UV.y  = estimated flow speed in metres/second (0 = still water)
//   UV2   = downstream velocity in world XZ (zero = use the wind)
//
// The surface is lit from two scrolling tiling normal maps, the procedural sky
// is reflected with a Fresnel term, the directional sun produces a glint, the
// opaque depth buffer gives the water depth used for colour and a soft shore,
// and far water fades to the orthophoto so it matches the photo imagery.
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled,
    diffuse_burley, specular_disabled, fog_disabled;

uniform sampler2D normal_a : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D normal_b : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform sampler2D ortho_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec4 ortho_rect = vec4(-200000.0, -200000.0, 400000.0, 400000.0);
uniform float ortho_enabled = 0.0;
uniform float ortho_fade_start = 4500.0;
uniform float ortho_fade_end = 22000.0;

#include "river_light.gdshaderinc"
#include "cloud_shadow_map.gdshaderinc"
#include "volumetric_cloud_overlay.gdshaderinc"

uniform vec3 sky_solar_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_antisolar_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 fog_light_color : source_color = vec3(0.65, 0.72, 0.80);
uniform float fog_sky_affect = 0.30;
uniform float fog_aerial_perspective = 0.65;
uniform float fog_begin = 55000.0;
uniform float fog_end = 100000.0;
uniform float fog_curve = 2.0;
uniform float fog_density = 0.0;
uniform float low_sun_weight = 0.0;
uniform float overcast_weight = 0.0;

uniform vec2 wind_dir = vec2(-0.707, 0.707);
uniform float wind_speed = 2.5;

uniform float ripple_scale_a = 0.32;
uniform float ripple_scale_b = 0.09;
uniform float ripple_strength = 0.38;
uniform float surface_alpha = 0.90;
uniform float shore_fade_depth = 0.65;
uniform vec2 river_render_origin;
uniform bool globe_source = false;
instance uniform bool fade_to_bank_mask = false;
instance uniform bool mapped_surface = false;
uniform bool lod_debug = false;

// Night moonlight shimmer & storm rain surface effects (spec 0014).
// All active gains default to 0.0 so calm clear midday renders stay bit-identical.
uniform vec3 moon_direction = vec3(0.350, 0.410, -0.842);
uniform float moon_illumination = 0.0;
uniform vec3 moon_color : source_color = vec3(0.84, 0.90, 1.00);
uniform float moon_glint_gain = 0.0;
uniform float rain_dimple_strength = 0.0;
uniform float storm_darkening = 0.0;
uniform float lightning_water_flash = 0.0;
uniform float rain_ripple_time = 0.0;

varying vec3 world_pos;
varying vec3 world_normal;
varying vec3 bank_edges;
varying vec2 source_pos;

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(mod(i, 2048.0));
    float b = hash12(mod(i + vec2(1.0, 0.0), 2048.0));
    float c = hash12(mod(i + vec2(0.0, 1.0), 2048.0));
    float d = hash12(mod(i + vec2(1.0, 1.0), 2048.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

vec3 river_rain_ring_layer(vec2 pos, float cell_size, float rate, float t, float seed_bias) {
    vec2 g = pos / cell_size;
    vec2 base = floor(g - 0.5);
    vec2 slope_sum = vec2(0.0);
    float crown_sum = 0.0;
    for (int dy = 0; dy <= 1; dy++) {
        for (int dx = 0; dx <= 1; dx++) {
            vec2 cell = base + vec2(float(dx), float(dy));
            vec2 wcell = mod(cell, 2048.0);
            float phase_off = hash12(wcell + vec2(seed_bias, seed_bias * 1.73));
            float cycle = t * rate + phase_off * 6.0;
            float drop_id = floor(cycle);
            float age = fract(cycle);
            vec2 jitter = hash22(wcell + vec2(mod(drop_id, 512.0) * 1.37 + seed_bias, 7.13));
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
            float ring_crest = max(sin(band * 22.0), 0.0) * env * 0.50;
            float crown = (1.0 - smoothstep(0.015, 0.11, dist))
                * (1.0 - smoothstep(0.0, 0.14, age))
                * smoothstep(0.0, 0.025, age);
            crown_sum += crown + ring_crest;
        }
    }
    return vec3(slope_sum, min(crown_sum, 1.0));
}

// Multi-scale concentric raindrop splash dimples (< 1,600 m full, fading to 0 at 2,200 m).
vec3 river_rain_dimples(vec2 pos, float camera_distance, float t) {
    float master_fade = 1.0 - smoothstep(1600.0, 2200.0, camera_distance);
    if (master_fade <= 0.001) {
        return vec3(0.0);
    }
    vec3 acc = vec3(0.0);
    float w_fine = 1.0 - smoothstep(90.0, 280.0, camera_distance);
    if (w_fine > 0.001) {
        acc += river_rain_ring_layer(pos, 1.3, 1.85, t, 5.3) * (0.60 * w_fine);
    }
    float w_med = 1.0 - smoothstep(460.0, 1080.0, camera_distance);
    if (w_med > 0.001) {
        acc += river_rain_ring_layer(pos, 3.6, 1.35, t, 19.9) * (0.52 * w_med);
    }
    float w_broad = smoothstep(60.0, 220.0, camera_distance);
    if (w_broad > 0.001) {
        acc += river_rain_ring_layer(pos, 8.5, 0.98, t, 47.1) * (0.36 * w_broad);
    }
    return acc * master_fade;
}

vec3 river_azimuthal_horizon(vec3 ray_dir) {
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

void vertex() {
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
    bank_edges = CUSTOM0.xyz;
    source_pos = CUSTOM1.xy;
}

void fragment() {
    float horizontal = distance(CAMERA_POSITION_WORLD.xz, world_pos.xz);
    if (fade_to_bank_mask && horizontal >= 7800.0) {
        discard;
    }
    vec2 flow = UV2;
    float flow_length = length(flow);
    if (flow_length < 0.01) {
        flow = wind_dir;
    } else {
        flow /= flow_length;
    }
    float width = max(UV.x, 1.0);
    float speed = max(UV.y, 0.0);
    // Slow turbidity variation so a long reach is not one flat colour.
    vec2 p = globe_source ? source_pos : world_pos.xz + river_render_origin;
    float tint = 0.5 + 0.5 * value_noise(p * 0.0035);

    // Keep the texture frame fixed while flow varies across the bank. Rotating
    // the world coordinates by the local flow made ripples jump at triangles.
    vec2 drift = UV2 * 0.75 + wind_dir * wind_speed * 0.08;
    float phase_a = fract(TIME / 6.0);
    float phase_b = fract(phase_a + 0.5);
    float flow_blend = 1.0 - abs(2.0 * phase_a - 1.0);
    vec2 base = p - (6.0 * phase_a) * drift;
    vec2 uv_b = (p - (6.0 * phase_b) * (drift * 0.65 + wind_dir * 0.12)) * ripple_scale_b;
    vec3 n_b = texture(normal_b, uv_b).xyz * 2.0 - 1.0;

    // Two staggered advected layers crossfade at their resets, so a varying
    // velocity field cannot accumulate minutes of distortion. The swell stays
    // wind-driven underneath them.
    vec2 uv_a = base * ripple_scale_a;
    vec3 n_a = texture(normal_a, uv_a).xyz * 2.0 - 1.0;
    vec2 uv_c = (p - TIME * wind_dir * 0.12) * ripple_scale_a * 0.16;
    vec3 n_c = texture(normal_a, uv_c).xyz * 2.0 - 1.0;

    float strength = ripple_strength * mix(1.35, 0.75, smoothstep(30.0, 220.0, width))
        * (0.65 + 0.35 * clamp(wind_speed / 6.0, 0.0, 1.0))
        * (0.55 + 0.9 * tint);
    if (storm_darkening > 0.001) {
        strength *= 1.0 + 0.20 * storm_darkening;
    }
    vec2 slope = (mix(n_b.xy, n_a.xy, flow_blend) * 1.55 + n_c.xy * 0.85) * strength;
    slope -= flow * dot(slope, flow) * (0.25 * smoothstep(0.1, 0.8, speed));
    float camera_distance = length(CAMERA_POSITION_WORLD - world_pos);
    float rain_crown = 0.0;
    if (rain_dimple_strength > 0.001 && camera_distance < 2200.0) {
        vec3 dimples = river_rain_dimples(p, camera_distance, rain_ripple_time);
        slope += dimples.xy * (0.56 * rain_dimple_strength);
        rain_crown = dimples.z * rain_dimple_strength;
    }
    vec3 world_normal_mapped = normalize(
        world_normal + vec3(slope.x, 0.0, slope.y));
    NORMAL = normalize((VIEW_MATRIX * vec4(world_normal_mapped, 0.0)).xyz);

    vec3 view_dir = normalize(CAMERA_POSITION_WORLD - world_pos);
    float view_dot = clamp(dot(world_normal_mapped, view_dir), 0.0, 1.0);
    float fresnel = river_fresnel(view_dot);

    // Water depth from the opaque scene; near the bank it approaches zero,
    // which softens the edge and turns the colour shallow/green.
    float water_depth = 2.0;
    if (camera_distance < 9000.0) {
        // VERTEX.z is the negative view-space distance of this fragment, so
        // scene + VERTEX.z is the thickness of water along the view ray.
        float depth = texture(depth_texture, SCREEN_UV).r;
        vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, depth);
        vec4 view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
        float scene_depth = -view.z / view.w;
        water_depth = max(0.0, scene_depth + VERTEX.z);
    }
    // At a grazing angle a shallow shelf can be many metres thick along
    // the sight ray. Blend the mapped bank by vertical depth instead.
    float bank_depth = mapped_surface && camera_distance < 9000.0
        ? water_depth * clamp(abs(view_dir.y), 0.15, 1.0) : water_depth;

    float wide = smoothstep(18.0, 180.0, width);
    vec3 narrow_colour = vec3(0.020, 0.040, 0.027); // green-brown, turbid
    vec3 broad_colour = vec3(0.009, 0.030, 0.042);  // blue-green, clearer
    vec3 body = mix(narrow_colour, broad_colour, wide);
    body *= 0.88 + 0.24 * tint;
    float bank_distance = min(bank_edges.x, min(bank_edges.y, bank_edges.z));
    float natural_shore = mapped_surface
        ? 1.0 - smoothstep(0.0, clamp(width * 0.08, 0.65, 3.0), bank_distance) : 0.0;
    // The interpolated edge distances describe only real natural banks, not
    // tile cuts or quays. Integrate their coverage over the projected pixel.
    float bank_softness = clamp(fwidth(bank_distance), 0.65, 12.0);
    float bank_coverage = mapped_surface ? smoothstep(0.0, bank_softness, bank_distance) : 1.0;

    float shore_n = value_noise(p * 0.28);
    float reed_patch = value_noise(p * 0.09) * 0.60 + shore_n * 0.40;
    float eff_depth = max(0.0, bank_depth + (shore_n - 0.5) * 0.22);
    // Beer-Lambert exponential absorption across shallow sand/silt shelves into deep water.
    vec3 absorb = exp(-eff_depth * vec3(1.05, 0.50, 0.36));
    body *= mix(1.0, 0.72, 1.0 - absorb.b);
    vec3 shelf_col = mix(vec3(0.115, 0.118, 0.080), vec3(0.082, 0.115, 0.095), wide);
    body = mix(body, shelf_col, clamp(absorb.r * 0.58, 0.0, 0.65));
    float reed_w = natural_shore * smoothstep(0.28, 0.78, reed_patch);
    body = mix(body, vec3(0.056, 0.088, 0.042), 0.30 * reed_w);
    if (storm_darkening > 0.001) {
        body = mix(body, vec3(0.010, 0.022, 0.025), storm_darkening * 0.55);
    }

    // A little wind chop on still water so lakes are not mirror-flat.
    float wind_chop = smoothstep(30.0, 220.0, width) * 0.35;

    vec3 reflected = reflect(-view_dir, world_normal_mapped);
    vec3 reflection = river_sky(reflected) * fresnel;

    // Dual-lobe wind-rippled specular glint (sparkle highlight + broad satin sheen).
    vec3 light = normalize(sun_direction);
    vec3 half_vector = normalize(view_dir + light);
    float rough = mix(0.055, 0.16, clamp(wind_speed / 12.0, 0.0, 1.0));
    float power = 2.0 / (rough * rough) - 2.0;
    float ndh = max(dot(world_normal_mapped, half_vector), 0.0);
    float glint = pow(ndh, power * 1.45) * 0.55
        + pow(ndh, power * 0.65) * 0.45
        + pow(ndh, 24.0) * 0.10;
    // One sun lobe, with Fresnel at the reflecting facet. A second hard
    // sun disc in the sky term used to wash out whole bends near the glint.
    glint *= river_fresnel(dot(view_dir, half_vector)) * (0.4 + wind_chop);
    vec3 glint_colour = sun_color * glint * sun_energy * 3.2;

    // Subtle night moonlight shimmer across flowing rivers and lakes (dark banks stay shadowed).
    vec3 moon_glint_colour = vec3(0.0);
    if (moon_glint_gain > 0.001 && moon_illumination > 0.01) {
        glint_colour *= 1.0 - smoothstep(0.001, 0.30, moon_glint_gain);
        vec3 m_dir = normalize(moon_direction);
        float m_above = smoothstep(-0.01, 0.04, m_dir.y);
        if (m_above > 0.001) {
            vec3 h_moon = normalize(view_dir + m_dir);
            float ndh_m = max(dot(world_normal_mapped, h_moon), 0.0);
            float f_moon = river_fresnel(dot(view_dir, h_moon));
            float w_norm = clamp(wind_speed / 14.0, 0.0, 1.0);
            float dist_aa = smoothstep(2500.0, 14000.0, camera_distance);

            float alpha_sharp = mix(mix(0.032, 0.064, w_norm), 0.085, dist_aa);
            float a2_sharp = alpha_sharp * alpha_sharp;
            float d_sharp_den = ndh_m * ndh_m * (a2_sharp - 1.0) + 1.0;
            float d_sharp = a2_sharp / max(3.14159265 * d_sharp_den * d_sharp_den, 1e-5);

            float alpha_sheen = mix(0.092, 0.150, w_norm);
            float a2_sheen = alpha_sheen * alpha_sheen;
            float d_sheen_den = ndh_m * ndh_m * (a2_sheen - 1.0) + 1.0;
            float d_sheen = a2_sheen / max(3.14159265 * d_sheen_den * d_sheen_den, 1e-5);

            float corridor = smoothstep(0.84, 0.975, h_moon.y);
            float bank_shadow = 1.0 - 0.58 * natural_shore;
            float horizon_fade = smoothstep(0.008, 0.045, abs(view_dir.y));
            float moon_spec = (d_sharp * 0.0044 + d_sheen * 0.0040)
                * mix(0.32, 1.0, f_moon)
                * corridor * bank_shadow * horizon_fade * (0.76 + 0.42 * wide);
            moon_glint_colour = moon_color * moon_spec * moon_glint_gain * m_above;
        }
    }

    // Fade far water to the orthophoto so it matches the photo imagery.
    float fade = 0.0;
    if (!fade_to_bank_mask && ortho_enabled > 0.5) {
        fade = smoothstep(ortho_fade_start, ortho_fade_end, camera_distance);
        if (fade > 0.001) {
            vec2 source_relative = globe_source ? source_pos - river_render_origin : world_pos.xz;
            vec2 uv = clamp((source_relative - ortho_rect.xy) / ortho_rect.zw,
                vec2(0.0), vec2(1.0));
            vec3 photo = texture(ortho_tex, uv).rgb;
            body = mix(body, photo * vec3(0.78, 0.95, 1.04), fade);
            reflection *= 1.0 - fade * 0.85;
            glint_colour *= 1.0 - fade;
            moon_glint_colour *= 1.0 - fade * 0.85;
        }
    }

    // Distance-faded bank-edge froth & fast-water ripple foam (speed > 1.2 m/s),
    // keyed to source-grid coordinates so floating-origin rebases never swim/pop.
    float river_foam = 0.0;
    vec3 river_foam_scatter = vec3(0.0);
    if (camera_distance < 1800.0 && speed > 0.55 && flow_length > 0.45 && width > 18.0) {
        float foam_dist = (1.0 - smoothstep(450.0, 1600.0, camera_distance))
            * smoothstep(18.0, 55.0, width);
        float foam_detail = 1.0 - smoothstep(120.0, 500.0, camera_distance);
        float flow_activity = smoothstep(0.55, 1.30, speed);
        float fast_factor = smoothstep(1.20, 1.95, speed);

        vec2 adv_a = p - (6.0 * phase_a) * UV2 * 0.85;
        vec2 adv_b = p - (6.0 * phase_b) * UV2 * 0.85;
        float n_bank_macro = value_noise(p * 0.032);
        float n_edge_a = value_noise(adv_a * 0.09);
        float n_edge_b = value_noise(adv_b * 0.09);
        float n_edge = mix(n_edge_b, n_edge_a, flow_blend);
        float n_lace = mix(0.58, value_noise(mix(adv_b, adv_a, flow_blend) * 0.22), foam_detail);

        float bank_froth = 0.0;
        if (mapped_surface) {
            float d_bank = bank_distance + (n_bank_macro - 0.5) * 0.95;
            float bank_band = smoothstep(0.22, 0.70, bank_distance)
                * (1.0 - smoothstep(0.85, 2.20, d_bank));
            bank_froth = bank_band * natural_shore
                * smoothstep(0.30, 0.78, n_edge * 0.60 + n_lace * 0.40)
                * (0.32 * flow_activity + 0.28 * fast_factor);
        }

        float rapid_foam = 0.0;
        if (fast_factor > 0.001) {
            vec2 across_f = vec2(-flow.y, flow.x);
            vec2 r_a = vec2(dot(adv_a, across_f) * 0.055, dot(adv_a, flow) * 0.018);
            vec2 r_b = vec2(dot(adv_b, across_f) * 0.055, dot(adv_b, flow) * 0.018);
            float riffle_a = value_noise(r_a + vec2(n_bank_macro * 1.4, 0.0));
            float riffle_b = value_noise(r_b + vec2(n_bank_macro * 1.4, 0.0));
            float riffle = mix(riffle_b, riffle_a, flow_blend);
            float steep_slope = clamp(length(slope) * 1.1, 0.0, 1.0);
            float patch_env = smoothstep(0.35, 0.80, n_bank_macro);
            rapid_foam = smoothstep(0.60, 0.94, riffle * 0.62 + steep_slope * 0.24 + patch_env * 0.20)
                * smoothstep(0.24, 0.76, n_lace + 0.24)
                * fast_factor * 0.42;
        }

        river_foam = clamp(max(bank_froth, rapid_foam) * foam_dist, 0.0, 0.58);
        if (river_foam > 0.001) {
            vec3 river_foam_albedo = vec3(0.76, 0.80, 0.78);
            body = mix(body, river_foam_albedo, river_foam);
            reflection *= 1.0 - river_foam * 0.85;
            glint_colour *= 1.0 - river_foam * 0.90;
            moon_glint_colour *= 1.0 - river_foam * 0.88;
            vec3 sky_amb = mix(sky_horizon, sky_top, 0.40);
            river_foam_scatter = river_foam_albedo * (
                sun_color * (sun_energy * 0.10)
                + sky_amb * (0.08 * clamp(sun_energy, 0.02, 1.2))
            ) * river_foam;
            if (lightning_water_flash > 0.001) {
                river_foam_scatter += river_foam_albedo * vec3(0.78, 0.88, 1.00)
                    * (lightning_water_flash * 0.25 * river_foam);
            }
        }
    }

    vec3 storm_fx_emission = vec3(0.0);
    if (rain_crown > 0.001) {
        vec3 crown_tint = mix(sky_horizon, vec3(0.84, 0.90, 0.96), 0.35);
        storm_fx_emission += crown_tint * (rain_crown * (0.20 + 0.36 * lightning_water_flash))
            * (1.0 - river_foam * 0.85);
    }
    if (lightning_water_flash > 0.001) {
        vec3 flash_col = vec3(0.76, 0.86, 1.00);
        vec3 flash_half = normalize(view_dir + vec3(0.0, 0.88, 0.0));
        float flash_spec = pow(max(dot(world_normal_mapped, flash_half), 0.0), 18.0);
        storm_fx_emission += flash_col * lightning_water_flash
            * ((0.12 + 0.42 * fresnel) + flash_spec * 0.45)
            * (1.0 - river_foam * 0.72);
    }

    if (cloud_shadow_map_enabled > 0.5) {
        float cs_w = sample_volumetric_cloud_shadow(world_pos);
        if (cs_w > 0.001) {
            body *= mix(vec3(1.0), vec3(0.44, 0.52, 0.64), cs_w);
            float refl_shadow = cs_w * (1.0 - fresnel * 0.55);
            reflection *= mix(vec3(1.0), vec3(0.74, 0.80, 0.86), refl_shadow);
            glint_colour *= 1.0 - cs_w * 0.88;
            river_foam_scatter *= 1.0 - cs_w * 0.52;
        }
    }

    ALBEDO = body;
    ROUGHNESS = mix(0.92, 0.98, river_foam);
    METALLIC = 0.0;
    SPECULAR = 0.0;
    EMISSION = reflection + glint_colour + moon_glint_colour + river_foam_scatter + storm_fx_emission;

    // Apply matching distance depth fog BEFORE volumetric clouds so thick clouds over
    // rivers never get re-tinted by distant fog or bleed dark silhouettes on white clouds.
    if (fog_density > 0.0001 && fog_end > fog_begin + 1.0) {
        vec3 view_ray_fog = normalize(world_pos - CAMERA_POSITION_WORLD);
        vec3 sky_h_fog = river_azimuthal_horizon(view_ray_fog);
        vec3 horizon_sky = mix(sky_h_fog, fog_light_color, fog_sky_affect);
        float fog_t = clamp((camera_distance - fog_begin) / max(fog_end - fog_begin, 1.0), 0.0, 1.0);
        float env_fog = clamp(pow(fog_t, max(fog_curve, 0.01)) * fog_density, 0.0, 1.0);
        vec3 env_fog_col = mix(fog_light_color, horizon_sky, clamp(fog_aerial_perspective * 0.65, 0.0, 1.0));
        ALBEDO *= 1.0 - env_fog;
        EMISSION = mix(EMISSION, env_fog_col, env_fog);
    }

    apply_volumetric_cloud_overlay(SCREEN_UV, ALBEDO, EMISSION);

    // Keep narrow centreline rivers legible even when the terrain beneath
    // them is coarser than their width, while eliminating hard polygon shore steps.
    float blend_depth = mapped_surface ? mix(0.42, 1.25, wide) : shore_fade_depth;
    float shore = smoothstep(0.02, blend_depth, eff_depth);
    float edge_feather = smoothstep(0.0, 0.14, eff_depth);
    float alpha = surface_alpha * shore * edge_feather * (1.0 - 0.35 * natural_shore);
    alpha = max(alpha, river_foam * 0.72 * smoothstep(0.02, 0.12, eff_depth));
    // Still water reflects more sky and reads slightly more transparent.
    float geometry = fade_to_bank_mask ? 1.0 - smoothstep(4500.0, 7800.0, horizontal) : 1.0;
    ALPHA = clamp(alpha * mix(0.94, 1.0, fresnel) * geometry * bank_coverage, 0.0, 1.0);
    if (lod_debug) {
        ALBEDO = vec3(0.0);
        EMISSION = vec3(0.03, 0.15, 0.95);
    }
}
