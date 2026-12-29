#[compute]
#version 450

// Cloud shadow maps, 128^2 spatial skylight map (Tile 0), and 128^2 full-sphere octahedral cloud
// reflection/irradiance dome (Tile 1) packed into one double-buffered atlas (specs 0084 & 0155).
//   Rows [0, dim):        left half = near shadow map (24.6 km), right half = far shadow map (163.8 km)
//                         r = low-deck sun share, g = mid/high sun share, b = low top m, a = low base m
//   Rows [dim, dim+128):  x in [0, 128)   = Tile 0 spatial skylight map (128 km, 1 km/texel):
//                                           r = sky_open, g = cloud_sun_base, b = storm_cover, a = base_alt_m
//                         x in [128, 256) = Tile 1 full-sphere cloud reflection dome (126^2 + 1 px border):
//                                           rgb = cloud radiance, a = transmittance
// Protected project-original shader (ADR-0015).

#include "volumetric_clouds_params.glslinc"
#include "volumetric_clouds_density.glslinc"
#include "volumetric_clouds_light.glslinc"

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(set = 0, binding = 1) uniform sampler3D tex_base_noise;
layout(set = 0, binding = 2) uniform sampler3D tex_detail_noise;
layout(set = 0, binding = 3) uniform sampler2D tex_curl_noise;
layout(set = 0, binding = 4) uniform sampler2DArray tex_weather0;
layout(set = 0, binding = 5) uniform sampler2DArray tex_weather1;
layout(rgba16f, set = 0, binding = 6) uniform writeonly image2D out_shadow_map;
layout(set = 0, binding = 7) uniform sampler2DArray tex_weather2;

const int VC_SKYLIGHT_DIM = 128;

CloudWeatherSample map_at(vec2 pos_en) {
    return vc_sample_weather_field(tex_weather0, tex_weather1, tex_weather2, pos_en, CLOUD_MAP_CENTERS);
}

// Optical depth of one deck, straight down, along the ray. Lowers and raises "hit" to the heights
// between which there is cloud.
float deck_depth(vec2 foot_en, vec2 slope, vec2 range_m, int steps, float detail, float texel_m, inout vec2 hit) {
    float step_m = (range_m.y - range_m.x) / float(steps);
    float depth = 0.0;
    for (int i = 0; i < steps; i++) {
        float alt_m = range_m.x + (float(i) + 0.5) * step_m;
        vec2 at_en = foot_en + slope * alt_m;
        float ext = vc_sample_matter(
            at_en, alt_m, map_at(at_en), u.adv_low_mid.xy, u.adv_low_mid.zw, u.glow_time_and_air.z,
            detail, texel_m * 3.0, texel_m * 3.0, tex_base_noise, tex_detail_noise, tex_curl_noise).ext;
        if (ext > 1.0e-4) {
            hit = vec2(min(hit.x, alt_m - 0.5 * step_m), max(hit.y, alt_m + 0.5 * step_m));
        }
        depth += ext * step_m;
    }
    return depth;
}

// Column optical depth and base height at one 1 km skylight sample.
void column_optical_depth(vec2 en, out float tau, out float storm_w, out float base_m) {
    CloudWeatherSample wf = map_at(en);
    tau = 0.0;
    storm_w = 0.0;
    base_m = 10000.0;
    if (vc_has_low(wf)) {
        float cover = smoothstep(-0.20, 0.55, wf.low_rim);
        float top_m = wf.storm_weight > 0.4 ? max(wf.low_top_m, wf.mid_top_m) : wf.low_top_m;
        float t_low = cover * max(top_m - wf.low_base_m, 0.0) * wf.low_ext * 0.65;
        tau += t_low;
        if (cover > 0.15) {
            base_m = min(base_m, wf.low_base_m);
        }
        storm_w = max(storm_w, smoothstep(0.35, 0.85, wf.storm_weight) * cover);
    }
    if (vc_has_mid(wf) && wf.storm_weight <= 0.4) {
        float cover = smoothstep(-0.20, 0.55, wf.mid_rim);
        tau += cover * max(wf.mid_top_m - wf.mid_base_m, 0.0) * wf.mid_ext * 0.55;
        if (cover > 0.15) {
            base_m = min(base_m, wf.mid_base_m);
        }
    }
    tau += vc_high_cover(wf) * wf.high_depth;
    storm_w = clamp(max(storm_w, smoothstep(32.0, 95.0, tau) * 0.85), 0.0, 1.0);
}

// Tile 0: 128x128 spatial skylight & cloud-base illumination map over 128 km (1 km/texel).
vec4 compute_skylight_texel(int ix, int iy) {
    vec2 center = u.shadow_centers.xy;
    vec2 en = center + ((vec2(float(ix), float(iy)) + 0.5) / float(VC_SKYLIGHT_DIM) - 0.5) * VC_NEAR_EXTENT_M;

    const vec2 offsets[9] = vec2[9](
        vec2(0.0, 0.0),
        vec2(1800.0, 0.0), vec2(-1800.0, 0.0), vec2(0.0, 1800.0), vec2(0.0, -1800.0),
        vec2(3200.0, 3200.0), vec2(-3200.0, 3200.0), vec2(3200.0, -3200.0), vec2(-3200.0, -3200.0));
    const float weights[9] = float[9](0.24, 0.11, 0.11, 0.11, 0.11, 0.08, 0.08, 0.08, 0.08);

    float sky_open = 0.0;
    float cover_sum = 0.0;
    float storm_sum = 0.0;
    float sunlit_base = 0.0;
    float min_base_m = 10000.0;
    float sun_sin = max(u.light_dir_and_elev.y, 0.0);
    float low_sun_w = 1.0 - smoothstep(0.08, 0.35, sun_sin);

    for (int k = 0; k < 9; k++) {
        float tau, st, bm;
        column_optical_depth(en + offsets[k], tau, st, bm);
        // Diffuse multi-scatter transmission through water clouds (1 / (1 + 0.14 * tau)).
        float trans = 1.0 / (1.0 + 0.14 * tau);
        float cloud_presence = 1.0 - exp(-tau * 0.45);
        sky_open += weights[k] * trans;
        cover_sum += weights[k] * cloud_presence;
        storm_sum += weights[k] * st;
        // Cloud base illumination is bright on thinner/sun-warmed bases and dark under deep storm cores.
        float base_trans = 1.0 / (1.0 + 0.16 * tau);
        sunlit_base += weights[k] * cloud_presence * base_trans;
        min_base_m = min(min_base_m, bm);
    }

    // Broken-cloud edge scatter: strongest when cloud and open sky coexist, plus low-sun horizontal underside bounce.
    float gap_scatter = sunlit_base * (0.45 + 0.85 * sky_open) * (1.0 + 0.55 * low_sun_w);
    float cloud_sun_base = clamp(gap_scatter * (1.0 - 0.65 * storm_sum), 0.0, 1.0);
    return vec4(clamp(sky_open, 0.04, 1.0), cloud_sun_base, clamp(storm_sum, 0.0, 1.0), min_base_m);
}

// Seamless octahedral border wrap & decode (Y-up unit direction).
vec2 oct_wrap_border(vec2 p) {
    if (abs(p.x) > 1.0) {
        p.x = sign(p.x) * (2.0 - abs(p.x));
        p.y = -p.y;
    }
    if (abs(p.y) > 1.0) {
        p.y = sign(p.y) * (2.0 - abs(p.y));
        p.x = -p.x;
    }
    return p;
}

vec3 oct_decode(vec2 e) {
    e = oct_wrap_border(e);
    vec3 v = vec3(e.x, 1.0 - abs(e.x) - abs(e.y), e.y);
    if (v.y < 0.0) {
        vec2 s = vec2(v.x >= 0.0 ? 1.0 : -1.0, v.z >= 0.0 ? 1.0 : -1.0);
        v.xz = (1.0 - abs(v.zx)) * s;
    }
    return normalize(v);
}

vec2 dome_intersect_sphere(vec3 ro, vec3 rd, vec3 center, float radius) {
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

// Tile 1: 128x128 full-sphere physical cloud radiance + transmittance dome centered at the camera
// for Godot's sky reflection & irradiance cubemap (spec 0084 step 11 / spec 0155).
vec4 compute_reflection_dome_texel(int ix, int iy) {
    vec2 oct_e = ((vec2(float(ix), float(iy)) + 0.5) - 1.0) / 126.0 * 2.0 - 1.0;
    vec3 rd = oct_decode(oct_e);

    vec3 ro = u.cam_pos_and_alt.xyz;
    float cam_alt = u.cam_pos_and_alt.w;
    vec2 side = ro.xz;
    float sea = ro.y - cam_alt + dot(side, side) / (2.0 * VC_EARTH_RADIUS_M);
    vec3 earth_center = vec3(0.0, sea - VC_EARTH_RADIUS_M, 0.0);

    float shell_min_m = max(u.shell_bounds.x - 150.0, 40.0);
    float shell_max_m = max(u.shell_bounds.y + 340.0, shell_min_m + 340.0);
    const float DOME_MAX_M = 58000.0;

    vec2 hit_inner = dome_intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M + shell_min_m);
    vec2 hit_outer = dome_intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M + shell_max_m);
    vec2 hit_earth = dome_intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M - 150.0);
    float ray_limit = (hit_earth.y > 0.0 && hit_earth.x > 0.0) ? min(hit_earth.x, DOME_MAX_M) : DOME_MAX_M;

    float t_start = 0.0;
    float t_end = 0.0;
    bool has_interval = false;
    if (hit_outer.y > 0.0) {
        if (cam_alt < shell_min_m) {
            t_start = hit_inner.y > 0.0 ? max(hit_inner.y, 10.0) : 10.0;
            t_end = min(hit_outer.y, ray_limit);
            has_interval = (t_end > t_start + 20.0);
        } else if (cam_alt > shell_max_m) {
            if (hit_outer.x > 0.0) {
                t_start = max(hit_outer.x, 10.0);
                float exit_t = (hit_inner.y > 0.0 && hit_inner.x > t_start) ? hit_inner.x : hit_outer.y;
                t_end = min(exit_t, ray_limit);
                has_interval = (t_end > t_start + 20.0);
            }
        } else {
            t_start = 10.0;
            float exit_t = (hit_inner.y > 0.0 && hit_inner.x > 10.0) ? hit_inner.x : hit_outer.y;
            t_end = min(exit_t, ray_limit);
            has_interval = (t_end > t_start + 20.0);
        }
    }

    vec3 light_dir = u.light_dir_and_elev.xyz;
    float cos_theta = dot(rd, light_dir);
    vec4 phases = vc_sun_phases(cos_theta);
    float light_sin = max(light_dir.y, 0.0);
    vec3 sun_col = u.light_and_flash.rgb;
    vec3 sky_col = u.sky_light_and_night.rgb;
    vec3 ground_col = u.ground_light_and_outer.rgb;

    vec3 accum_col = vec3(0.0);
    float transmittance = 1.0;

    if (has_interval) {
        const int DOME_STEPS = 16;
        float span = t_end - t_start;
        float dt = span / float(DOME_STEPS);
        for (int i = 0; i < DOME_STEPS && transmittance > 0.03; i++) {
            float t = t_start + (float(i) + 0.5) * dt;
            vec3 p = ro + rd * t;
            vec2 pside = p.xz - earth_center.xz;
            float alt = p.y - sea + dot(pside, pside) / (2.0 * VC_EARTH_RADIUS_M);
            if (alt < shell_min_m - 30.0 || alt > shell_max_m + 30.0) {
                continue;
            }
            vec2 pos_en = vec2(p.x, -p.z);
            CloudWeatherSample wf = map_at(pos_en);
            if (!vc_has_low(wf) && !vc_has_mid(wf)) {
                continue;
            }
            CloudMatter m = vc_sample_matter(
                pos_en, alt, wf, u.adv_low_mid.xy, u.adv_low_mid.zw, u.glow_time_and_air.z,
                0.0, 280.0, 280.0,
                tex_base_noise, tex_detail_noise, tex_curl_noise);
            if (m.ext <= 1e-5) {
                continue;
            }
            // Fast 3-step smooth optical depth to light for crisp sunlit tops & dark storm undersides.
            float depth = 0.0;
            float lstep = 55.0;
            float ldist = 0.0;
            for (int k = 0; k < 3; k++) {
                vec3 lp = p + light_dir * (ldist + 0.5 * lstep);
                vec2 lside = lp.xz - earth_center.xz;
                float lalt = lp.y - sea + dot(lside, lside) / (2.0 * VC_EARTH_RADIUS_M);
                if (lalt > shell_max_m + 30.0) {
                    break;
                }
                depth += lstep * vc_smooth_density(map_at(vec2(lp.x, -lp.z)), lalt);
                ldist += lstep;
                lstep *= 3.0;
            }
            bool tower = wf.storm_weight > 0.4;
            bool in_low = tower || !vc_has_mid(wf) || alt < wf.mid_base_m;
            float deck_ext = in_low ? wf.low_ext : wf.mid_ext;
            vec2 around = vec2(m.above_m, m.below_m) * deck_ext * 0.72;
            float above_deck = wf.high_depth * vc_high_cover(wf);
            float from_sky = vc_sky_share(around.x + above_deck, around.y, m.sheet);
            vec3 ambient = mix(ground_col, sky_col, from_sky);
            float away = min(around.y / max(light_sin, 0.15), m.ext * mix(0.5, 4.0, m.sheet) * wf.low_cell_m);
            vec3 rad = ambient + sun_col * vc_sun_light(phases, depth + above_deck / max(light_sin, 0.15), away, light_sin, m.sheet);

            float fade = smoothstep(DOME_MAX_M, DOME_MAX_M * 0.52, t);
            float step_trans = exp(-m.ext * dt * fade);
            float alpha = 1.0 - step_trans;
            accum_col += rad * (transmittance * alpha);
            transmittance *= step_trans;
        }
    }

    // High cirrus contribution in reflections.
    if (transmittance > 0.03) {
        vec2 hit_ci = dome_intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M + u.shell_bounds.w);
        if (hit_ci.y > 50.0) {
            float tc = hit_ci.x > 50.0 ? hit_ci.x : hit_ci.y;
            if (tc > 50.0 && tc < ray_limit) {
                vec3 pc = ro + rd * tc;
                vec2 en_c = vec2(pc.x, -pc.z);
                CloudWeatherSample wf_c = map_at(en_c);
                if (wf_c.high_rim > -0.98) {
                    float cover = vc_cirrus(en_c, wf_c, u.adv_high_and_far_center.xy, 380.0, tex_detail_noise, tex_curl_noise);
                    if (cover > 0.004) {
                        vec3 up = normalize(pc - earth_center);
                        float c_depth = cover * 2.0 * wf_c.high_depth / max(abs(dot(rd, up)), 0.14);
                        c_depth *= smoothstep(DOME_MAX_M, DOME_MAX_M * 0.55, tc);
                        float c_trans = exp(-c_depth);
                        float c_phase = VC_PI * (0.6 * min(vc_hg(cos_theta, 0.93), 2.5) + 0.4 * vc_hg(cos_theta, 0.35));
                        vec3 c_rad = sun_col * (c_phase * smoothstep(-0.02, 0.04, light_dir.y + 0.04))
                            + 0.5 * (sky_col + ground_col);
                        accum_col += transmittance * c_rad * (1.0 - c_trans);
                        transmittance *= c_trans;
                    }
                }
            }
        }
    }

    // Clamp extreme solar fireflies so prefiltered specular cubemap mips stay smooth and artifact-free.
    return vec4(min(accum_col, vec3(6.0)), clamp(transmittance, 0.0, 1.0));
}

void main() {
    int dim = int(u.shadow_job.x + 0.5);
    int shadow_rows = int(u.beam_share.y + 0.5);
    int strip_first = int(u.beam_share.z + 0.5);
    int strip_rows = int(u.beam_share.w + 0.5);
    ivec2 gid = ivec2(gl_GlobalInvocationID.xy);

    // Bottom 128-row strip: Tile 0 (Spatial Skylight) and Tile 1 (Full-Sphere Cloud Reflection Dome).
    if (gid.y >= shadow_rows) {
        int sub_y = gid.y - shadow_rows;
        if (sub_y >= strip_rows || gid.x >= 2 * VC_SKYLIGHT_DIM) {
            return;
        }
        int sy = strip_first + sub_y;
        if (sy >= VC_SKYLIGHT_DIM) {
            return;
        }
        if (gid.x < VC_SKYLIGHT_DIM) {
            imageStore(out_shadow_map, ivec2(gid.x, dim + sy), compute_skylight_texel(gid.x, sy));
        } else {
            imageStore(out_shadow_map, ivec2(gid.x, dim + sy), compute_reflection_dome_texel(gid.x - VC_SKYLIGHT_DIM, sy));
        }
        return;
    }

    ivec2 px = gid + ivec2(0, int(u.shadow_job.y + 0.5));
    if (px.x >= 2 * dim || px.y >= dim) {
        return;
    }

    bool far = px.x >= dim;
    float extent_m = far ? VC_SHADOW_FAR_M : VC_SHADOW_NEAR_M;
    float texel_m = extent_m / float(dim);
    vec2 center = far ? u.shadow_centers.zw : u.shadow_centers.xy;
    vec2 foot_en = center + ((vec2(px.x - (far ? dim : 0), px.y) + 0.5) / float(dim) - 0.5) * extent_m;
    vec2 slope = u.shadow_job.zw;

    // The clouds on the ray stand above other places than its foot, and each has its own height. A few
    // looks along the ray find the range of the low and of the middle deck.
    float shell_lo = u.shell_bounds.x;
    float shell_hi = u.shell_bounds.y;
    CloudWeatherSample wf = map_at(foot_en + slope * shell_lo);
    float looks[3] = float[3](
        clamp(wf.low_top_m, shell_lo, shell_hi),
        clamp(wf.mid_base_m, shell_lo, shell_hi),
        mix(shell_lo, shell_hi, 0.62));
    vec2 low_range = vec2(1.0e6, 0.0);
    vec2 mid_range = vec2(1.0e6, 0.0);
    vec2 usual = vec2(wf.low_base_m, max(wf.low_top_m, wf.low_base_m + 50.0));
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
        wf = map_at(foot_en + slope * looks[i]);
    }

    float low = 0.0;
    float high = 0.0;
    vec2 hit = vec2(1.0e6, 0.0);
    vec2 unused = hit;
    if (low_range.y > low_range.x) {
        low_range += vec2(-30.0, 60.0);
        low = deck_depth(foot_en, slope, low_range, far ? 5 : 6, far ? 0.0 : 0.6, texel_m, hit);
    }
    if (mid_range.y > mid_range.x && mid_range.y > low_range.y) {
        mid_range.x = max(mid_range.x, low_range.y);
        high = deck_depth(foot_en, slope, mid_range, far ? 3 : 4, far ? 0.0 : 0.6, texel_m, unused);
    }

    vec2 cirrus_en = foot_en + slope * u.shell_bounds.w;
    CloudWeatherSample wf_hi = map_at(cirrus_en);
    high += vc_cirrus(cirrus_en, wf_hi, u.adv_high_and_far_center.xy, texel_m * 2.0, tex_detail_noise, tex_curl_noise)
        * 2.0 * wf_hi.high_depth;

    // The ray is longer than the deck is high.
    float slant = sqrt(1.0 + dot(slope, slope));
    vec2 deck = hit.y > hit.x ? hit : usual;
    imageStore(out_shadow_map, px, vec4(exp(-vec2(low, high) * slant), deck.y, deck.x));
}
