#[compute]
#version 450

// Synchronized 2D volumetric cloud shadow-map compute pass (Spec 0028 Phase 3).
// Shares volumetric_clouds_density.glslinc with the 3D raymarcher so ground, sea,
// river, airfield, structure, and forest shadows align 1:1 with overhead 3D clouds,
// sun elevation/azimuth, and wind advection across flat and --globe modes.
// Protected project-original shader (ADR-0015).

#include "volumetric_clouds_density.glslinc"

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(std140, set = 0, binding = 0) uniform CloudParams {
    mat4 inv_proj;
    mat4 cam_to_world;
    mat4 prev_vp_in_cur_space;

    vec4 cam_pos_and_alt;
    vec4 sun_dir_and_energy;
    vec4 sun_color_and_elev;
    vec4 sky_top_and_lowsun;
    vec4 sky_horizon_and_night;
    vec4 sky_solar_and_overcast;
    vec4 sky_antisolar_and_flash;
    vec4 fog_color_and_outer;
    vec4 ground_color_and_snow;
    vec4 moon_dir_and_silver;
    vec4 aurora_and_lightning;

    vec4 adv_low_mid;
    vec4 adv_high_and_wf_center;
    vec4 shell_bounds;
    vec4 screen_and_fog;
    vec4 fog_params;
    ivec4 frame_and_quality;
    ivec4 flags_and_bayer;
    vec4 shadow_params;
    vec4 adv_delta_and_cone;
} u;

layout(set = 0, binding = 1) uniform sampler3D tex_base_noise;
layout(set = 0, binding = 2) uniform sampler3D tex_detail_noise;
layout(set = 0, binding = 3) uniform sampler2D tex_curl_noise;
layout(set = 0, binding = 4) uniform sampler2DArray tex_weather0;
layout(set = 0, binding = 5) uniform sampler2DArray tex_weather1;

layout(r8, set = 0, binding = 6) uniform writeonly image2D out_shadow_map;
layout(set = 0, binding = 7) uniform sampler2DArray tex_weather2;

// Stratified sample positions across the active cloud deck (weighted toward lower/mid bulk).
const float STEP_FRACS[5] = float[5](0.10, 0.28, 0.48, 0.68, 0.88);
const float STEP_WEIGHTS[5] = float[5](0.18, 0.22, 0.22, 0.20, 0.18);

CloudWeatherSample map_towards_sun(vec2 ground_en, vec2 sun_en_dir, float cot_elev, float alt_m) {
    return vc_sample_weather_field(
        tex_weather0, tex_weather1, tex_weather2,
        ground_en + sun_en_dir * min(alt_m * cot_elev, 12000.0), CLOUD_MAP_CENTERS);
}

// Density times thickness of one deck along the way to the sun.
float deck_density(vec2 ground_en, vec2 sun_en_dir, float cot_elev, vec2 range_m) {
    float z_min = max(range_m.x - 80.0, 40.0);
    float z_max = max(range_m.y + 80.0, z_min + 260.0);
    float weighted_d = 0.0;
    for (int i = 0; i < 5; i++) {
        float alt_m = mix(z_min, z_max, STEP_FRACS[i]);
        vec2 sample_en = ground_en + sun_en_dir * min(alt_m * cot_elev, 12000.0);
        CloudWeatherSample wf = map_towards_sun(ground_en, sun_en_dir, cot_elev, alt_m);
        float h_unused;
        float storm_loc;
        float d = vc_sample_cloud_density(
            sample_en, alt_m, wf,
            u.adv_low_mid.xy, u.adv_low_mid.zw,
            u.aurora_and_lightning.z, 0.0, 500.0,
            tex_base_noise, tex_detail_noise, tex_curl_noise,
            h_unused, storm_loc);
        if (d > 0.002) {
            // Match raymarcher's wispy-fringe ramp so delicate wisps cast soft penumbras
            // while dense cumulus cores and storm towers cast crisp deep umbras.
            float eff_d = d * (0.48 + 0.52 * smoothstep(0.0, 0.26, d));
            weighted_d += eff_d * mix(1.0, 1.38, storm_loc) * STEP_WEIGHTS[i];
        }
    }
    return weighted_d * (z_max - z_min);
}

void main() {
    int dim = int(u.shadow_params.w + 0.5);
    ivec2 px = ivec2(gl_GlobalInvocationID.xy);
    if (px.x >= dim || px.y >= dim) {
        return;
    }

    vec2 uv = (vec2(px) + 0.5) / float(dim);
    float extent_m = max(u.shadow_params.z, 1.0);
    vec2 rel = (uv - 0.5) * extent_m;
    float half_ext = extent_m * 0.5;
    float rad = length(rel) / max(half_ext, 1.0);

    // Strictly clear outside the smooth circular outer border so square edges never appear.
    float sun_elev = u.sun_color_and_elev.w;
    if (rad >= 0.985 || sun_elev <= 2.0) {
        imageStore(out_shadow_map, px, vec4(1.0, 0.0, 0.0, 0.0));
        return;
    }

    vec2 ground_en = u.shadow_params.xy + rel;
    vec3 sun_dir = normalize(u.sun_dir_and_energy.xyz);
    vec2 sun_en = vec2(sun_dir.x, -sun_dir.z);
    float horiz_len = length(sun_en);
    vec2 sun_en_dir = horiz_len > 1e-4 ? (sun_en / horiz_len) : vec2(0.0);

    // Clamped sun slope matches CloudShadowModel.MinProjectionElevationDeg (8 deg)
    // and MaxProjectionShiftMeters (12,000 m) so low dawn/dusk sun casts long, bounded shadows.
    float clamped_elev_rad = radians(clamp(sun_elev, 8.0, 89.5));
    float sin_elev = max(sin(clamped_elev_rad), 0.139);
    float cot_elev = cos(clamped_elev_rad) / sin_elev;

    // The clouds on the way to the sun stand above other places than this one, and each cloud has its
    // own height. Four looks along the way find the range of the low and of the middle deck.
    float shell_lo = u.shell_bounds.x;
    float shell_hi = u.shell_bounds.y;
    CloudWeatherSample wf = map_towards_sun(ground_en, sun_en_dir, cot_elev, shell_lo);
    float looks[3] = float[3](
        clamp(wf.low_top_m, shell_lo, shell_hi),
        clamp(wf.mid_base_m, shell_lo, shell_hi),
        mix(shell_lo, shell_hi, 0.62));
    vec2 low_range = vec2(1.0e6, 0.0);
    vec2 mid_range = vec2(1.0e6, 0.0);
    for (int i = 0; ; i++) {
        bool storm = wf.storm_weight > 0.4;
        if (vc_has_low(wf)) {
            low_range = vec2(min(low_range.x, wf.low_base_m), max(low_range.y, storm ? wf.mid_top_m : wf.low_top_m));
        }
        if (vc_has_mid(wf) && !storm) {
            mid_range = vec2(min(mid_range.x, wf.mid_base_m), max(mid_range.y, wf.mid_top_m));
        }
        if (i >= 3) {
            break;
        }
        wf = map_towards_sun(ground_en, sun_en_dir, cot_elev, looks[i]);
    }

    float cirrus_alt = u.shell_bounds.w;
    CloudWeatherSample wf_hi = map_towards_sun(ground_en, sun_en_dir, cot_elev, cirrus_alt);

    float weighted = 0.0;
    if (low_range.y > low_range.x) {
        weighted += deck_density(ground_en, sun_en_dir, cot_elev, low_range);
    }
    if (mid_range.y > mid_range.x && mid_range.y > low_range.y) {
        mid_range.x = max(mid_range.x, low_range.y);
        weighted += deck_density(ground_en, sun_en_dir, cot_elev, mid_range);
    }

    // Gentle slant optical-path boost at lower sun angles without crushing dawn shadows black.
    float slant = clamp(1.0 / max(sin_elev, 0.24), 1.0, 2.2);
    float tau = weighted * 0.0032 * (0.76 + 0.24 * slant);

    // Subtle high-altitude cirrus veil modulation (same pattern & wind advection as raymarcher).
    {
        vec2 cirrus_en = ground_en + sun_en_dir * min(cirrus_alt * cot_elev, 12000.0);
        float high_cover = vc_high_cover(wf_hi);
        if (high_cover > 0.02) {
            vec2 adv_hi = cirrus_en + u.adv_high_and_wf_center.xy;
            vec2 curl = textureLod(tex_curl_noise, adv_hi / (VC_CURL_TILE_M * 1.5), 0.0).rg * 2.0 - 1.0;
            vec2 c_uv1 = (adv_hi * vec2(0.75, 1.45)) / VC_CIRRUS_TILE_M + curl * 0.14;
            vec2 c_uv2 = (adv_hi * vec2(1.60, 0.85)) / (VC_CIRRUS_TILE_M * 0.5) - curl * 0.10;
            float n1 = textureLod(tex_base_noise, vec3(c_uv1, 0.22), 0.0).r;
            float n2 = textureLod(tex_base_noise, vec3(c_uv2, 0.68), 0.0).g;
            float wisp = n1 * 0.65 + n2 * 0.35;
            float thresh = mix(0.74, 0.28, high_cover);
            float cd = vc_remap_clamped(wisp, thresh, 0.96, 0.0, 1.0);
            tau += cd * high_cover * 0.18;
        }
    }

    // Diffuse multi-scattered ground transmittance (1.0 = sunlit, ~0.04 = deep storm umbra).
    float raw_trans = 0.04 + 0.96 * exp(-tau);
    float edge_fade = smoothstep(0.80, 0.97, rad);
    float final_trans = mix(raw_trans, 1.0, edge_fade);

    imageStore(out_shadow_map, px, vec4(clamp(final_trans, 0.0, 1.0), 0.0, 0.0, 0.0));
}
