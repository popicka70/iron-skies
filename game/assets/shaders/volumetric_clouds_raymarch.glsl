#[compute]
#version 450

// Spherical-shell 3D volumetric cloud compute raymarcher (Specs 0028 & 0058).
// Evaluates concentric WGS84 Earth shells (R = 6,371 km) clipped by conservative 2x2
// reverse-Z depth, with Nyquist noise band-limiting, anti-skipping coarse-to-fine
// marching, smooth horizon completion, shimmer-free sun shadows, 1-tap vertical sky AO,
// 4-octave multiple scattering, dual-lobe HG phase, flow-aligned cirrus/cirrocumulus/
// cirrostratus veil, and full dawn/dusk/night/aurora/lightning parity.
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
layout(set = 0, binding = 4) uniform sampler2D tex_blue_noise;
layout(set = 0, binding = 5) uniform sampler2DArray tex_weather0;
layout(set = 0, binding = 6) uniform sampler2DArray tex_weather1;
layout(set = 0, binding = 7) uniform sampler2D tex_scene_depth;

layout(rgba16f, set = 0, binding = 8) uniform writeonly image2D out_raw_cloud;
layout(rg32f, set = 0, binding = 9) uniform writeonly image2D out_raw_meta;
layout(set = 0, binding = 10) uniform sampler2DArray tex_weather2;
layout(set = 0, binding = 11) uniform sampler2D tex_air_gas;
layout(set = 0, binding = 12) uniform sampler2D tex_air_haze;

const float PI = 3.14159265359;
const float GOLDEN_RATIO = 0.61803398875;

// Haze up to a distance, as atmo_air() in atmosphere.gdshaderinc: added light (rgb), lost share (a).
vec4 haze_to(vec3 dir, float distance_m, float cos_theta) {
    vec2 size = vec2(textureSize(tex_air_gas, 0));
    vec2 grid = vec2(
        sqrt(min(distance_m / u.fog_params.x, 1.0)),
        0.5 + 0.5 * sign(dir.y) * sqrt(abs(dir.y)));
    vec2 uv = (grid * (size - 1.0) + 0.5) / size;
    vec4 gas = textureLod(tex_air_gas, uv, 0.0);
    float side = dir.y * u.sun_dir_and_energy.y;
    float gas_phase = mix(1.0, (1.0 + cos_theta * cos_theta) / (1.0 + side * side), u.fog_params.y);
    float b = 1.3844 - 1.24 * cos_theta;
    float haze_phase = 0.387267 * (1.0 + cos_theta * cos_theta) / (b * sqrt(b));
    return vec4(gas.rgb * gas_phase + textureLod(tex_air_haze, uv, 0.0).rgb * haze_phase, 1.0 - gas.a);
}

float hg_phase(float cos_theta, float g) {
    float g2 = g * g;
    float denom = max(1.0 + g2 - 2.0 * g * cos_theta, 1e-4);
    return (1.0 - g2) / (4.0 * PI * denom * sqrt(denom));
}

float dual_hg_phase(float cos_theta, float g_fwd, float g_back, float fwd_weight) {
    float p_fwd = hg_phase(cos_theta, g_fwd);
    float p_back = hg_phase(cos_theta, g_back);
    return mix(p_back, p_fwd, fwd_weight);
}

vec2 intersect_sphere(vec3 ro, vec3 rd, vec3 center, float radius) {
    vec3 oc = ro - center;
    float b = dot(oc, rd);
    float c = dot(oc, oc) - radius * radius;
    float disc = b * b - c;
    if (disc < 0.0) {
        return vec2(-1.0, -1.0);
    }
    float s = sqrt(disc);
    return vec2(-b - s, -b + s);
}

float reconstruct_scene_distance(vec2 uv, float raw_depth) {
    if (raw_depth <= 1e-8) {
        return 1e9;
    }
    vec4 clip = vec4(uv * 2.0 - 1.0, raw_depth, 1.0);
    vec4 view_p = u.inv_proj * clip;
    if (abs(view_p.w) < 1e-7) {
        return 1e9;
    }
    vec3 vp = view_p.xyz / view_p.w;
    return length(vp);
}

vec3 get_earth_center() {
    float cam_y = u.cam_pos_and_alt.y;
    float cam_alt = u.cam_pos_and_alt.w;
    float geoid_y = cam_y - cam_alt;
    return vec3(0.0, geoid_y - VC_EARTH_RADIUS_M, 0.0);
}

// Shimmer-free sun light march (4-6 smooth blue-noise jittered exponential steps up to ~2.2 km).
// Never fetches high-frequency dn_fine so rotating aircraft cameras never shimmer self-shadows.
float march_sun_optical_depth(
    vec3 start_pos,
    vec3 sun_dir,
    vec3 earth_center,
    float min_shell_m,
    float max_shell_m,
    int light_steps,
    float bn_jitter)
{
    float tau = 0.0;
    float step_len = 52.0;
    float dist = 28.0 + bn_jitter * 26.0;
    for (int i = 0; i < 6; i++) {
        if (i >= light_steps) {
            break;
        }
        vec3 p = start_pos + sun_dir * (dist + step_len * (0.35 + 0.18 * bn_jitter));
        float alt = length(p - earth_center) - VC_EARTH_RADIUS_M;
        if (alt >= min_shell_m - 30.0 && alt <= max_shell_m + 30.0) {
            vec2 pos_en = vec2(p.x, -p.z);
            CloudWeatherSample wf = vc_sample_weather_field(
                tex_weather0, tex_weather1, tex_weather2, pos_en,
                CLOUD_MAP_CENTERS);
            if (i >= 2) {
                tau += vc_smooth_density(wf, alt) * step_len;
                if (tau > 220.0) {
                    break;
                }
                dist += step_len;
                step_len *= (i >= 4) ? 2.15 : 1.88;
                continue;
            }
            float h_unused;
            float storm_unused;
            float sun_detail = (i == 0) ? 0.15 : 0.0;
            float sun_fp = (i == 0) ? 120.0 : 500.0;
            float d = vc_sample_cloud_density(
                pos_en, alt, wf,
                u.adv_low_mid.xy, u.adv_low_mid.zw,
                u.aurora_and_lightning.z, sun_detail, sun_fp,
                tex_base_noise, tex_detail_noise, tex_curl_noise,
                h_unused, storm_unused);
            tau += d * step_len;
            if (tau > 220.0) {
                break;
            }
        }
        dist += step_len;
        step_len *= (i >= 4) ? 2.15 : 1.88;
    }
    return tau * 0.042;
}

// Analytical flow-aligned high ice cloud layer (~8,400 m MSL):
// morphs smoothly between Cirrus fibratus/uncinus (high_type ~ 0), rippled Cirrocumulus (0.5),
// and milky Cirrostratus veil (1.0).
void evaluate_high_cirrus(
    vec3 ro,
    vec3 rd,
    vec3 earth_center,
    float scene_dist,
    float max_dist,
    vec3 sun_dir,
    vec3 sun_col,
    vec3 sky_top,
    vec3 sky_hor,
    float cos_theta,
    inout vec3 accum_col,
    inout float transmittance,
    inout float weighted_dist,
    inout float dist_weight)
{
    float cirrus_alt = u.shell_bounds.w;
    vec2 hit = intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M + cirrus_alt);
    if (hit.y <= 50.0) {
        return;
    }
    float t = hit.x > 50.0 ? hit.x : hit.y;
    if (t <= 50.0 || t >= min(scene_dist, max_dist)) {
        return;
    }

    vec3 p = ro + rd * t;
    vec2 pos_en = vec2(p.x, -p.z);
    CloudWeatherSample wf = vc_sample_weather_field(
        tex_weather0, tex_weather1, tex_weather2, pos_en,
        CLOUD_MAP_CENTERS);
    if (wf.high_rim <= -0.98) {
        return;
    }

    vec2 adv_en = pos_en + u.adv_high_and_wf_center.xy;
    vec2 flow = vec2(-sin(wf.flow_angle_rad), -cos(wf.flow_angle_rad));
    vec2 perp = vec2(-flow.y, flow.x);
    vec2 aligned = vec2(dot(adv_en, flow), dot(adv_en, perp));

    vec2 curl = textureLod(tex_curl_noise, aligned / (VC_CURL_TILE_M * 1.5), 0.0).rg * 2.0 - 1.0;
    float w_cc = smoothstep(0.22, 0.44, wf.high_type) * (1.0 - smoothstep(0.58, 0.78, wf.high_type));
    float w_cs = smoothstep(0.60, 0.86, wf.high_type);

    vec2 c_uv_fib = (aligned * vec2(0.48, 1.85)) / VC_CIRRUS_TILE_M + curl * 0.14;
    vec2 c_uv_fil = (aligned * vec2(0.95, 2.65)) / (VC_CIRRUS_TILE_M * 0.5) - curl * 0.08;
    vec2 c_uv_cc = (aligned * vec2(1.45, 1.65)) / (VC_CIRRUS_TILE_M * 0.35) + curl * 0.05;

    float n1 = textureLod(tex_base_noise, vec3(c_uv_fib, 0.22), 0.0).r;
    float n2 = textureLod(tex_base_noise, vec3(c_uv_fil, 0.68), 0.0).g;
    float n_cc = textureLod(tex_base_noise, vec3(c_uv_cc, 0.44), 0.0).r;
    float wisp = n1 * 0.64 + n2 * 0.36;
    float ripple = mix(wisp, wisp * 0.45 + n_cc * 0.55, w_cc);
    float veil = mix(ripple, 0.55 + 0.45 * n1, w_cs * 0.72);

    // The streaks fray the patch of the map, so its outline never shows.
    float high_cover = smoothstep(-0.55, 1.05, wf.high_rim + (ripple - 0.52) * mix(3.2, 1.4, w_cs));
    high_cover *= smoothstep(-0.98, -0.55, wf.high_rim);
    float thresh = mix(0.80, 0.24, high_cover);
    float d = vc_remap_clamped(veil, thresh, thresh + mix(0.62, 0.64, w_cs), 0.0, 1.0);
    if (d <= 0.002) {
        return;
    }

    float horizon_fade = smoothstep(max_dist, max_dist * 0.58, t);
    float optical_depth = d * high_cover * mix(0.38, 0.26, w_cs) * horizon_fade;
    float c_trans = exp(-optical_depth);
    float alpha = 1.0 - c_trans;

    float p_raw = dual_hg_phase(cos_theta, 0.72, -0.20, 0.80) * 4.0 * PI;
    float phase = 0.55 + 0.45 * (p_raw / (1.0 + 0.35 * p_raw));
    float day_vis = smoothstep(-5.0, 6.0, u.sun_color_and_elev.w);
    vec3 direct = sun_col * (u.sun_dir_and_energy.w * 0.58 * day_vis * phase);
    vec3 amb = mix(sky_top, sky_hor, 0.55) * 0.56;
    vec3 cirrus_col = direct + amb;

    accum_col += transmittance * cirrus_col * alpha;
    transmittance *= c_trans;
    weighted_dist += t * alpha;
    dist_weight += alpha;
}

void main() {
    ivec2 low_size = ivec2(u.screen_and_fog.zw);
    ivec2 dispatch_id = ivec2(gl_GlobalInvocationID.xy);
    int cb = u.frame_and_quality.y;

    ivec2 px = (cb > 1)
        ? dispatch_id * cb + ivec2(u.flags_and_bayer.y, u.flags_and_bayer.z)
        : dispatch_id;

    if (px.x >= low_size.x || px.y >= low_size.y) {
        return;
    }

    vec2 uv = (vec2(px) + 0.5) / vec2(low_size);

    // Depth-conservative 2x2 fetch: use farthest reverse-Z depth (min_raw_depth) for ray
    // clipping so subpixel mountain ridges/trees never cause flickering ray cuts, while
    // storing the center depth in out_raw_meta.g for exact bilateral upsampling.
    ivec2 full_size = ivec2(u.screen_and_fog.xy);
    ivec2 fpx = clamp(ivec2(uv * vec2(full_size)), ivec2(0), full_size - 1);
    float raw_depth = texelFetch(tex_scene_depth, fpx, 0).r;
    float d01 = texelFetch(tex_scene_depth, min(fpx + ivec2(1, 0), full_size - 1), 0).r;
    float d10 = texelFetch(tex_scene_depth, min(fpx + ivec2(0, 1), full_size - 1), 0).r;
    float d11 = texelFetch(tex_scene_depth, min(fpx + ivec2(1, 1), full_size - 1), 0).r;
    float min_raw_depth = min(min(raw_depth, d01), min(d10, d11));
    float scene_dist = reconstruct_scene_distance(uv, min_raw_depth);

    vec4 view_far = u.inv_proj * vec4(uv * 2.0 - 1.0, 0.0, 1.0);
    vec3 view_dir = normalize(view_far.xyz / max(abs(view_far.w), 1e-6));
    if (view_dir.z > 0.0) {
        view_dir = -view_dir;
    }
    vec3 rd = normalize(mat3(u.cam_to_world) * view_dir);
    vec3 ro = u.cam_pos_and_alt.xyz;
    float cam_alt = u.cam_pos_and_alt.w;
    vec3 earth_center = get_earth_center();

    float shell_min_m = max(u.shell_bounds.x - 150.0, 40.0);
    float shell_max_m = max(u.shell_bounds.y + 185.0, shell_min_m + 320.0);
    float outer_max_m = max(u.fog_color_and_outer.w, 130000.0);
    float max_march_dist = min(outer_max_m * 1.25, 220000.0);
    float cone_angle = max(u.adv_delta_and_cone.z, 1e-4);

    vec2 hit_inner = intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M + shell_min_m);
    vec2 hit_outer = intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M + shell_max_m);
    vec2 hit_earth = intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M - 300.0);

    bool inner_hit = (hit_inner.y > 0.0);
    bool earth_hit = (hit_earth.y > 0.0 && hit_earth.x > 0.0);
    float earth_clip = earth_hit ? hit_earth.x : max_march_dist;
    float ray_limit = min(scene_dist, min(max_march_dist, earth_clip));

    float t_start = 0.0;
    float t_end = 0.0;
    bool has_shell_interval = false;

    if (hit_outer.y > 0.0) {
        if (cam_alt < shell_min_m) {
            if (inner_hit) {
                t_start = max(hit_inner.y, 0.5);
                t_end = min(hit_outer.y, ray_limit);
                has_shell_interval = (t_end > t_start + 5.0);
            }
        } else if (cam_alt > shell_max_m) {
            if (hit_outer.x > 0.0) {
                t_start = max(hit_outer.x, 0.5);
                float exit_t = (inner_hit && hit_inner.x > t_start) ? hit_inner.x : hit_outer.y;
                t_end = min(exit_t, ray_limit);
                has_shell_interval = (t_end > t_start + 5.0);
            }
        } else {
            t_start = 0.5;
            float exit_t = (inner_hit && hit_inner.x > 0.5) ? hit_inner.x : hit_outer.y;
            t_end = min(exit_t, ray_limit);
            has_shell_interval = (t_end > t_start + 2.0);
        }
    }

    vec3 sun_dir = normalize(u.sun_dir_and_energy.xyz);
    vec3 moon_dir = normalize(u.moon_dir_and_silver.xyz);
    float cos_theta = dot(rd, sun_dir);
    float cos_moon = dot(rd, moon_dir);

    vec3 sun_col = u.sun_color_and_elev.rgb;
    float sun_elev = u.sun_color_and_elev.w;
    vec3 sky_top = u.sky_top_and_lowsun.rgb;
    float low_sun = u.sky_top_and_lowsun.w;
    vec3 sky_hor = u.sky_horizon_and_night.rgb;
    float night_w = u.sky_horizon_and_night.w;
    vec3 sky_solar = u.sky_solar_and_overcast.rgb;
    vec3 sky_antisolar = u.sky_antisolar_and_flash.rgb;
    float lightning_flash = u.sky_antisolar_and_flash.w;
    vec3 fog_col = u.fog_color_and_outer.rgb;
    vec3 ground_col = u.ground_color_and_snow.rgb;
    float snow_bias = u.ground_color_and_snow.w;

    vec2 rd_h = rd.xz;
    vec2 sun_h = sun_dir.xz;
    float cos_az = (length(rd_h) > 1e-4 && length(sun_h) > 1e-4)
        ? dot(normalize(rd_h), normalize(sun_h))
        : 0.0;
    vec3 az_horizon = sky_hor;
    if (low_sun > 0.001) {
        az_horizon = mix(az_horizon, sky_solar, smoothstep(-0.35, 0.90, cos_az) * 0.80);
        az_horizon = mix(az_horizon, sky_antisolar, smoothstep(0.10, -0.85, cos_az) * 0.72);
    }

    vec3 accum_col = vec3(0.0);
    float transmittance = 1.0;
    float weighted_dist = 0.0;
    float dist_weight = 0.0;

    bool cirrus_before_main = (cam_alt > u.shell_bounds.w);
    if (cirrus_before_main) {
        evaluate_high_cirrus(
            ro, rd, earth_center, scene_dist, max_march_dist,
            sun_dir, sun_col, sky_top, az_horizon, cos_theta,
            accum_col, transmittance, weighted_dist, dist_weight);
    }

    if (has_shell_interval && transmittance > 0.01) {
        int primary_steps = clamp(u.frame_and_quality.z, 16, 96);
        int light_steps = clamp(u.frame_and_quality.w, 3, 8);

        ivec2 bn_coord = px & 63;
        float bn = texelFetch(tex_blue_noise, bn_coord, 0).r;
        float jitter = fract(bn + float(u.frame_and_quality.x & 255) * GOLDEN_RATIO);

        float span = t_end - t_start;
        float march_span = min(span, 115000.0);
        float t_stop = min(t_end, t_start + march_span);
        bool inside_deck = (cam_alt >= shell_min_m && cam_alt <= shell_max_m);

        // 4-octave soft-knee Henyey-Greenstein phases (including crisp forward silver lining
        // and natural back-scatter opposition glow).
        float p0_raw = dual_hg_phase(cos_theta, 0.78, -0.24, 0.70) * 4.0 * PI;
        float phase0 = p0_raw / (1.0 + 0.36 * p0_raw);
        float p1_raw = dual_hg_phase(cos_theta, 0.44, -0.16, 0.65) * 4.0 * PI;
        float phase1 = p1_raw / (1.0 + 0.24 * p1_raw);
        float phase2 = dual_hg_phase(cos_theta, 0.16, -0.08, 0.60) * 4.0 * PI;
        float phase3 = hg_phase(cos_theta, -0.24) * 4.0 * PI;
        float day_sun_vis = smoothstep(-3.0, 5.0, sun_elev);
        float moon_phase_raw = dual_hg_phase(cos_moon, 0.80, -0.20, 0.78) * 4.0 * PI;
        float moon_phase = moon_phase_raw / (1.0 + 0.30 * moon_phase_raw);

        int max_iters = clamp(primary_steps * 2 + 44, 96, 156);
        float abs_rdy = abs(rd.y);
        float budget_step = march_span / max(float(max_iters) * 0.65, 48.0);
        float vert_coarse = 66.0 / max(abs_rdy, 0.05);
        float span_coarse = march_span / max(float(primary_steps) * 0.75, 24.0);
        float coarse_cap = max(budget_step, min(vert_coarse, span_coarse));
        float vert_fine_cap = max(18.0, 42.0 / max(abs_rdy, 0.20));
        float init_coarse = min(clamp(60.0 + t_start * 0.022, 32.0, 140.0), coarse_cap * 0.85);
        float t = t_start + jitter * (inside_deck ? 14.0 : init_coarse);
        bool in_cloud = inside_deck;
        int empty_steps_in_cloud = 0;
        // Everything before t_done was searched with fine steps. Stepping back further would search the
        // frayed rim of a cloud again and again, until the last few steps jump deep into it.
        float t_done = t_start;
        float t_hit = 0.0;

        for (int i = 0; i < 156; i++) {
            if (i >= max_iters || t >= t_stop || transmittance < 0.025) {
                break;
            }

            float dt_fine = clamp(16.0 + t * 0.0036, 16.0, 150.0);
            if (inside_deck) {
                dt_fine = mix(clamp(10.0 + t * 0.024, 10.0, 48.0), dt_fine, smoothstep(180.0, 950.0, t));
            }
            dt_fine = min(dt_fine, vert_fine_cap);
            float near_coarse_cap = min(coarse_cap, mix(180.0, 360.0, smoothstep(8000.0, 55000.0, t)));
            float dt_coarse = min(clamp(84.0 + t * 0.024, dt_fine * 1.5, 640.0), near_coarse_cap);
            dt_coarse = max(dt_coarse, dt_fine * 1.25);
            float dt = in_cloud ? dt_fine : dt_coarse;

            // Smooth horizon completion avoids abrupt truncation flicker at grazing angles.
            int iters_left = max_iters - i;
            if (iters_left <= 10) {
                float rem = max(t_stop - t, dt);
                dt = mix(dt, rem / float(max(iters_left, 1)), 0.65);
            }

            vec3 p = ro + rd * t;
            float alt = length(p - earth_center) - VC_EARTH_RADIUS_M;
            if (alt < shell_min_m - 40.0 || alt > shell_max_m + 40.0) {
                t += dt;
                continue;
            }

            vec2 pos_en = vec2(p.x, -p.z);
            CloudWeatherSample wf = vc_sample_weather_field(
                tex_weather0, tex_weather1, tex_weather2, pos_en,
                CLOUD_MAP_CENTERS);

            if (!vc_has_low(wf) && !vc_has_mid(wf)) {
                in_cloud = false;
                t += dt_coarse;
                continue;
            }

            float footprint_m = t * cone_angle;
            float detail_w = in_cloud ? (1.0 - smoothstep(28000.0, 95000.0, t) * 0.72) : 0.0;
            float h_frac;
            float storm_loc;
            float density = vc_sample_cloud_density(
                pos_en, alt, wf,
                u.adv_low_mid.xy, u.adv_low_mid.zw,
                u.aurora_and_lightning.z, detail_w, footprint_m,
                tex_base_noise, tex_detail_noise, tex_curl_noise,
                h_frac, storm_loc);

            if (density <= 0.002) {
                if (in_cloud) {
                    empty_steps_in_cloud++;
                    t_done = t + dt;
                    if (empty_steps_in_cloud >= 3 && t > t_hit && (!inside_deck || t > 260.0)) {
                        in_cloud = false;
                    }
                }
                t += dt;
                continue;
            }

            // Deterministic fractional step-back on entering cloud (no second random multiplier).
            if (!in_cloud) {
                in_cloud = true;
                empty_steps_in_cloud = 0;
                t_hit = t;
                t = max(t_done, t - dt_coarse * 0.90);
                continue;
            }

            empty_steps_in_cloud = 0;

            float step_dist = min(dt, t_stop - t);
            float near_ramp = smoothstep(2.0, 35.0, t);
            float wispy_density = density * (0.44 + 0.56 * smoothstep(0.0, 0.26, density));
            float sigma_t = wispy_density * mix(0.032, 0.040, storm_loc) * near_ramp;
            float step_tau = sigma_t * step_dist;
            if (step_tau <= 1e-5) {
                t += dt;
                continue;
            }

            float tau_sun = march_sun_optical_depth(
                p, sun_dir, earth_center, shell_min_m, shell_max_m, light_steps, bn);

            // Sky light from above: deep inside it only depends on the depth below the top of this
            // cloud, near the top one look upwards shows the pockets between the heads. The look alone
            // would paint a thick cloud with two flat greys, because it finds either cloud or none.
            float sky_ao = vc_sky_opening(wf, alt);
            float look_w = smoothstep(0.30, 0.65, h_frac);
            vec3 p_up = p + vec3(0.0, 200.0, 0.0);
            float alt_up = length(p_up - earth_center) - VC_EARTH_RADIUS_M;
            if (look_w > 0.01 && alt_up <= shell_max_m + 20.0) {
                vec2 en_up = vec2(p_up.x, -p_up.z);
                CloudWeatherSample wf_up = vc_sample_weather_field(
                    tex_weather0, tex_weather1, tex_weather2, en_up,
                    CLOUD_MAP_CENTERS);
                float h_up;
                float st_up;
                float d_up = vc_sample_cloud_density(
                    en_up, alt_up, wf_up,
                    u.adv_low_mid.xy, u.adv_low_mid.zw,
                    u.aurora_and_lightning.z, 0.0, 500.0,
                    tex_base_noise, tex_detail_noise, tex_curl_noise,
                    h_up, st_up);
                sky_ao = mix(sky_ao, exp(-d_up * 1.35), look_w);
            }

            // 4-octave Wrenninge/Oz multiple scattering.
            float ms0 = exp(-tau_sun * 1.25) * (0.36 + 0.64 * phase0);
            float ms1 = exp(-tau_sun * 0.44) * (0.52 + 0.48 * phase1) * 0.40;
            float ms2 = exp(-tau_sun * 0.18) * (0.68 + 0.32 * phase2) * 0.20;
            float ms3 = exp(-tau_sun * 0.08) * (0.72 + 0.28 * phase3) * 0.10;
            float multi_scatter = ms0 + ms1 + ms2 + ms3;

            // Gentle physical Beer-Powder term (floored >= 0.62 so thin cloud edges never turn into dark ink lines).
            float powder = 1.0 - 0.58 * exp(-2.2 * max(tau_sun, density * 0.65));
            float powder_mix = mix(0.76 + 0.28 * powder, 0.62 + 0.54 * powder, smoothstep(-0.20, 0.85, cos_theta));

            float top_exposure = mix(mix(0.56, 0.36, storm_loc), 1.06, smoothstep(0.05, 0.88, h_frac));
            float storm_absorb = mix(1.0, 0.44, storm_loc * (1.0 - smoothstep(0.35, 0.88, h_frac)) * (1.0 - 0.55 * snow_bias));
            vec3 direct_sun = sun_col * (u.sun_dir_and_energy.w * 0.64 * day_sun_vis
                * multi_scatter * powder_mix * top_exposure * storm_absorb);

            float day_lum = clamp(u.sun_dir_and_energy.w / 1.40, 0.06, 1.0);
            float day_floor = 1.0 - night_w;
            vec3 amb_top = mix(sky_top * 0.96 + vec3(0.20, 0.24, 0.28) * day_floor, az_horizon * 0.90, 0.40);
            vec3 neutral_sky = mix(az_horizon, vec3(dot(az_horizon, vec3(0.2126, 0.7152, 0.0722))), 0.46);
            vec3 amb_base_fair = mix(
                neutral_sky * 0.68 + vec3(0.19, 0.21, 0.24) * day_floor,
                ground_col * 0.46 + vec3(0.14, 0.16, 0.18) * day_floor,
                0.28);
            vec3 amb_base_storm = mix(
                vec3(0.075, 0.092, 0.122) * mix(0.22, 1.0, day_floor),
                vec3(0.28, 0.31, 0.36) * mix(0.28, 1.0, day_floor),
                snow_bias);
            vec3 amb_base = mix(amb_base_fair, amb_base_storm, clamp(storm_loc * 0.88, 0.0, 1.0));
            float underside_relief = mix(1.24, 0.68, clamp(density * 0.72, 0.0, 1.0));
            float amb_shadow = mix(mix(0.76, 0.58, storm_loc), 1.06, exp(-tau_sun * 0.34));
            float amb_gain = mix(
                0.35 + 0.36 * day_lum,
                0.10 + 0.18 * clamp(u.moon_dir_and_silver.w, 0.0, 1.0),
                night_w);
            vec3 ambient = mix(amb_base * underside_relief, amb_top, smoothstep(0.08, 0.78, h_frac))
                * amb_gain
                * amb_shadow
                * mix(0.62, 1.06, sky_ao);

            vec3 night_contrib = vec3(0.0);
            if (night_w > 0.005 || lightning_flash > 0.005) {
                float moon_silver = u.moon_dir_and_silver.w;
                if (moon_silver > 0.001) {
                    float edge_trans = exp(-tau_sun * 0.35);
                    night_contrib += vec3(0.68, 0.78, 1.00) * (moon_silver * 0.34 * moon_phase * edge_trans);
                }
                float aurora_g = u.aurora_and_lightning.x;
                if (aurora_g > 0.001) {
                    night_contrib += vec3(0.10, 0.62, 0.40) * (aurora_g * 0.30 * smoothstep(0.08, 0.85, h_frac));
                }
                float flash_core = max(lightning_flash, u.aurora_and_lightning.y);
                if (flash_core > 0.005 && storm_loc > 0.05) {
                    float core_glow = smoothstep(0.05, 0.65, density) * (0.40 + 0.60 * storm_loc);
                    night_contrib += vec3(0.76, 0.86, 1.05) * (flash_core * core_glow * 1.65);
                }
            }

            vec3 sample_radiance = direct_sun + ambient + night_contrib;

            float outer_fade = smoothstep(max_march_dist, max_march_dist * 0.65, t);
            float step_trans = exp(-step_tau * outer_fade);
            float step_alpha = 1.0 - step_trans;

            vec3 integ_scatter = sample_radiance * step_alpha;
            accum_col += transmittance * integ_scatter;
            weighted_dist += t * (transmittance * step_alpha);
            dist_weight += transmittance * step_alpha;
            transmittance *= step_trans;

            t += dt;
        }
    }

    if (!cirrus_before_main && transmittance > 0.01) {
        evaluate_high_cirrus(
            ro, rd, earth_center, scene_dist, max_march_dist,
            sun_dir, sun_col, sky_top, az_horizon, cos_theta,
            accum_col, transmittance, weighted_dist, dist_weight);
    }

    float mean_cloud_dist = dist_weight > 1e-4 ? (weighted_dist / dist_weight) : min(scene_dist, max_march_dist);
    vec4 air = haze_to(rd, mean_cloud_dist, cos_theta);
    accum_col = accum_col * (1.0 - air.a) + air.rgb * (1.0 - transmittance);
    imageStore(out_raw_cloud, px, vec4(accum_col, clamp(transmittance, 0.0, 1.0)));
    imageStore(out_raw_meta, px, vec4(mean_cloud_dist, raw_depth, 0.0, 0.0));
}
