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
layout(set = 0, binding = 4) uniform sampler2D tex_weather0;
layout(set = 0, binding = 5) uniform sampler2D tex_weather1;

layout(r8, set = 0, binding = 6) uniform writeonly image2D out_shadow_map;
layout(set = 0, binding = 7) uniform sampler2D tex_weather2;

// Stratified sample positions across the active cloud deck (weighted toward lower/mid bulk).
const float STEP_FRACS[5] = float[5](0.10, 0.28, 0.48, 0.68, 0.88);
const float STEP_WEIGHTS[5] = float[5](0.18, 0.22, 0.22, 0.20, 0.18);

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

    // Fast weather-field check at mid-deck projected position (skips clear-sky regions cheaply).
    float mid_shell_m = 0.5 * (u.shell_bounds.x + u.shell_bounds.y);
    vec2 mid_en = ground_en + sun_en_dir * min(mid_shell_m * cot_elev, 12000.0);
    CloudWeatherSample wf_mid = vc_sample_weather_field(
        tex_weather0, tex_weather1, tex_weather2, mid_en,
        u.adv_high_and_wf_center.zw, u.shell_bounds.z);

    if (wf_mid.low_cov <= 0.01 && wf_mid.mid_cov <= 0.01 && wf_mid.high_cov <= 0.02) {
        imageStore(out_shadow_map, px, vec4(1.0, 0.0, 0.0, 0.0));
        return;
    }

    float tau = 0.0;
    bool has_low = (wf_mid.low_cov > 0.01 && wf_mid.low_top_m > wf_mid.low_base_m + 50.0);
    bool has_mid = (wf_mid.mid_cov > 0.01 && wf_mid.mid_top_m > wf_mid.mid_base_m + 80.0);

    if (has_low || has_mid) {
        float z_min = has_low && has_mid
            ? min(wf_mid.low_base_m, wf_mid.mid_base_m)
            : (has_low ? wf_mid.low_base_m : wf_mid.mid_base_m);
        float z_max = has_low && has_mid
            ? max(wf_mid.low_top_m, wf_mid.mid_top_m)
            : (has_low ? wf_mid.low_top_m : wf_mid.mid_top_m);

        z_min = max(z_min - 80.0, 40.0);
        z_max = max(z_max + 80.0, z_min + 260.0);
        float thickness = z_max - z_min;

        float weighted_d = 0.0;
        for (int i = 0; i < 5; i++) {
            float alt_m = mix(z_min, z_max, STEP_FRACS[i]);
            float shift_m = min(alt_m * cot_elev, 12000.0);
            vec2 sample_en = ground_en + sun_en_dir * shift_m;

            // Re-sample weather field per step so regional front walls cast razor-aligned edges.
            CloudWeatherSample wf = (i == 2)
                ? wf_mid
                : vc_sample_weather_field(
                    tex_weather0, tex_weather1, tex_weather2, sample_en,
                    u.adv_high_and_wf_center.zw, u.shell_bounds.z);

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

        // Gentle slant optical-path boost at lower sun angles without crushing dawn shadows black.
        float slant = clamp(1.0 / max(sin_elev, 0.24), 1.0, 2.2);
        tau += weighted_d * thickness * 0.0032 * (0.76 + 0.24 * slant);
    }

    // Subtle high-altitude cirrus veil modulation (same pattern & wind advection as raymarcher).
    if (wf_mid.high_cov > 0.02) {
        float cirrus_alt = u.shell_bounds.w;
        vec2 cirrus_en = ground_en + sun_en_dir * min(cirrus_alt * cot_elev, 12000.0);
        CloudWeatherSample wf_hi = vc_sample_weather_field(
            tex_weather0, tex_weather1, tex_weather2, cirrus_en,
            u.adv_high_and_wf_center.zw, u.shell_bounds.z);
        if (wf_hi.high_cov > 0.02) {
            vec2 adv_hi = cirrus_en + u.adv_high_and_wf_center.xy;
            vec2 curl = textureLod(tex_curl_noise, adv_hi / (VC_CURL_TILE_M * 1.5), 0.0).rg * 2.0 - 1.0;
            vec2 c_uv1 = (adv_hi * vec2(0.75, 1.45)) / VC_CIRRUS_TILE_M + curl * 0.14;
            vec2 c_uv2 = (adv_hi * vec2(1.60, 0.85)) / (VC_CIRRUS_TILE_M * 0.5) - curl * 0.10;
            float n1 = textureLod(tex_base_noise, vec3(c_uv1, 0.22), 0.0).r;
            float n2 = textureLod(tex_base_noise, vec3(c_uv2, 0.68), 0.0).g;
            float wisp = n1 * 0.65 + n2 * 0.35;
            float thresh = mix(0.74, 0.28, wf_hi.high_cov);
            float cd = vc_remap_clamped(wisp, thresh, 0.96, 0.0, 1.0);
            tau += cd * wf_hi.high_cov * 0.18;
        }
    }

    // Diffuse multi-scattered ground transmittance (1.0 = sunlit, ~0.04 = deep storm umbra).
    float raw_trans = 0.04 + 0.96 * exp(-tau);
    float edge_fade = smoothstep(0.80, 0.97, rad);
    float final_trans = mix(raw_trans, 1.0, edge_fade);

    imageStore(out_shadow_map, px, vec4(clamp(final_trans, 0.0, 1.0), 0.0, 0.0, 0.0));
}
