#[compute]
#version 450

// Shimmer-free temporal checkerboard reprojection with wind-advected motion vectors,
// 5-tap clamped Catmull-Rom history sampling, exact per-pixel depth continuity, and
// Salvi YCoCg variance clipping (Specs 0028 & 0058 Phase 3).
// Protected project-original shader (ADR-0015).

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

#include "volumetric_clouds_params.glslinc"

layout(set = 0, binding = 1) uniform sampler2D tex_raw_cloud;
layout(set = 0, binding = 2) uniform sampler2D tex_raw_meta;
layout(set = 0, binding = 3) uniform sampler2D tex_prev_history;
layout(set = 0, binding = 4) uniform sampler2D tex_prev_meta;
layout(set = 0, binding = 5) uniform sampler2D tex_scene_depth;

layout(rgba16f, set = 0, binding = 6) uniform writeonly image2D out_history;
layout(rg32f, set = 0, binding = 7) uniform writeonly image2D out_meta;

vec3 rgb_to_ycocg(vec3 c) {
    float y  =  0.25 * c.r + 0.50 * c.g + 0.25 * c.b;
    float co =  0.50 * c.r              - 0.50 * c.b;
    float cg = -0.25 * c.r + 0.50 * c.g - 0.25 * c.b;
    return vec3(y, co, cg);
}

vec3 ycocg_to_rgb(vec3 ycc) {
    float tmp = ycc.x - ycc.z;
    return vec3(tmp + ycc.y, ycc.x + ycc.z, tmp - ycc.y); // below zero where haze lies in shadow
}

// 5-tap Jimenez/Filmic Catmull-Rom bicubic history lookup clamped to local 2x2 bilinear
// bounds to preserve crisp cloud rims without ringing or progressive frame-to-frame blur.
vec4 sample_history_catmull_rom(sampler2D tex, vec2 uv, ivec2 tex_size) {
    vec2 fsize = vec2(tex_size);
    vec2 inv_size = 1.0 / fsize;
    vec2 sample_pos = uv * fsize;
    vec2 tc1 = floor(sample_pos - 0.5) + 0.5;
    vec2 f = sample_pos - tc1;

    vec2 w0 = f * (-0.5 + f * (1.0 - 0.5 * f));
    vec2 w1 = 1.0 + f * f * (-2.5 + 1.5 * f);
    vec2 w2 = f * (0.5 + f * (2.0 - 1.5 * f));
    vec2 w3 = f * f * (-0.5 + 0.5 * f);

    vec2 w12 = w1 + w2;
    vec2 offset12 = w2 / max(w12, vec2(1e-5));

    vec2 tc0 = clamp((tc1 - 1.0) * inv_size, vec2(0.0), vec2(1.0));
    vec2 tc3 = clamp((tc1 + 2.0) * inv_size, vec2(0.0), vec2(1.0));
    vec2 tc12 = clamp((tc1 + offset12) * inv_size, vec2(0.0), vec2(1.0));

    vec4 s0 = textureLod(tex, vec2(tc12.x, tc0.y), 0.0);
    vec4 s1 = textureLod(tex, vec2(tc0.x, tc12.y), 0.0);
    vec4 s2 = textureLod(tex, vec2(tc12.x, tc12.y), 0.0);
    vec4 s3 = textureLod(tex, vec2(tc3.x, tc12.y), 0.0);
    vec4 s4 = textureLod(tex, vec2(tc12.x, tc3.y), 0.0);

    float c0 = w12.x * w0.y;
    float c1 = w0.x * w12.y;
    float c2 = w12.x * w12.y;
    float c3 = w3.x * w12.y;
    float c4 = w12.x * w3.y;
    float c_sum = max(c0 + c1 + c2 + c3 + c4, 1e-5);
    vec4 cr = (s0 * c0 + s1 * c1 + s2 * c2 + s3 * c3 + s4 * c4) / c_sum;

    // Anti-ringing clamp strictly inside the 2x2 bilinear footprint around uv.
    ivec2 b0 = clamp(ivec2(floor(sample_pos - 0.5)), ivec2(0), tex_size - 1);
    ivec2 b1 = min(b0 + ivec2(1, 0), tex_size - 1);
    ivec2 b2 = min(b0 + ivec2(0, 1), tex_size - 1);
    ivec2 b3 = min(b0 + ivec2(1, 1), tex_size - 1);
    vec4 t00 = texelFetch(tex, b0, 0);
    vec4 t10 = texelFetch(tex, b1, 0);
    vec4 t01 = texelFetch(tex, b2, 0);
    vec4 t11 = texelFetch(tex, b3, 0);
    vec4 lo = min(min(t00, t10), min(t01, t11));
    vec4 hi = max(max(t00, t10), max(t01, t11));
    return clamp(cr, lo, hi);
}

void main() {
    ivec2 low_size = ivec2(u.screen.zw);
    ivec2 px = ivec2(gl_GlobalInvocationID.xy);
    if (px.x >= low_size.x || px.y >= low_size.y) {
        return;
    }

    int cb = u.frame_and_quality.y;
    int stride = max(cb, 1);
    ivec2 bayer = (cb > 1) ? ivec2(u.flags_and_bayer.y, u.flags_and_bayer.z) : ivec2(0);
    bool reset_history = (u.flags_and_bayer.x != 0);
    bool is_updated = (cb <= 1)
        || ((px.x % cb) == bayer.x && (px.y % cb) == bayer.y);

    vec2 uv = (vec2(px) + 0.5) / vec2(low_size);
    ivec2 full_size = ivec2(u.screen.xy);
    ivec2 fpx = clamp(ivec2(uv * vec2(full_size)), ivec2(0), full_size - 1);
    float raw_depth = texelFetch(tex_scene_depth, fpx, 0).r;
    // Match raymarch.glsl exactly: foreground stays exact, only distant terrain uses 2x2 conservative min.
    float cur_scene_depth = raw_depth;
    if (raw_depth <= 0.002) {
        float d01 = texelFetch(tex_scene_depth, min(fpx + ivec2(1, 0), full_size - 1), 0).r;
        float d10 = texelFetch(tex_scene_depth, min(fpx + ivec2(0, 1), full_size - 1), 0).r;
        float d11 = texelFetch(tex_scene_depth, min(fpx + ivec2(1, 1), full_size - 1), 0).r;
        cur_scene_depth = min(min(raw_depth, d01), min(d10, d11));
    }
    bool cur_is_sky = cur_scene_depth <= 1e-8;
    bool cur_is_fg = cur_scene_depth > 0.002;

    // Valid updated checkerboard bounds [bayer, max_valid]: clamping to this grid guarantees every raw fetch
    // is a freshly raymarched pixel from the current frame (never stale border texels from prior phases).
    ivec2 max_valid = ((low_size - 1 - bayer) / stride) * stride + bayer;
    ivec2 p0 = ivec2(floor(vec2(px - bayer) / float(stride))) * stride + bayer;
    vec2 bfrac = (cb > 1) ? clamp(vec2(px - p0) / float(stride), vec2(0.0), vec2(1.0)) : vec2(0.0);

    vec4 fresh_val = vec4(0.0, 0.0, 0.0, 1.0);
    vec2 fresh_meta = vec2(200000.0, cur_scene_depth);
    if (is_updated) {
        fresh_val = texelFetch(tex_raw_cloud, px, 0);
        fresh_meta = texelFetch(tex_raw_meta, px, 0).rg;
        cur_scene_depth = fresh_meta.y;
        cur_is_sky = cur_scene_depth <= 1e-8;
        cur_is_fg = cur_scene_depth > 0.002;
    }

    // Exact centered depth-aware bilinear interpolation of the 4 enclosing updated samples for disocclusion
    // fallback and accurate current-frame cloud distance (eliminates 6x6 Gaussian blur and Bayer shift).
    vec4 bil_col = vec4(0.0);
    float bil_dist = 0.0;
    float bil_w = 0.0;
    if (cb > 1 && !is_updated) {
        for (int dy = 0; dy <= 1; dy++) {
            for (int dx = 0; dx <= 1; dx++) {
                ivec2 np = clamp(p0 + ivec2(dx, dy) * stride, bayer, max_valid);
                vec4 nv = texelFetch(tex_raw_cloud, np, 0);
                vec2 nm = texelFetch(tex_raw_meta, np, 0).rg;
                bool nb_is_sky = nm.y <= 1e-8;
                float dw = 1.0;
                if (cur_is_sky != nb_is_sky) {
                    if (cur_is_fg) {
                        dw = 0.0;
                    } else if (max(cur_scene_depth, nm.y) > 2e-6) {
                        dw = 0.0;
                    }
                } else if (!cur_is_sky) {
                    float dz = abs(cur_scene_depth - nm.y) / max(cur_scene_depth, 1e-4);
                    dw = cur_is_fg ? (dz < 0.25 ? 1.0 : 0.0) : (dz < 0.25 ? 1.0 : 0.05);
                }
                float bw = ((dx == 0) ? (1.0 - bfrac.x) : bfrac.x) * ((dy == 0) ? (1.0 - bfrac.y) : bfrac.y);
                float w = bw * dw;
                bil_col += nv * w;
                bil_dist += nm.x * w;
                bil_w += w;
            }
        }
    }

    // Centered 3x3 fresh neighborhood moments (m1, m2) for Salvi YCoCg variance clipping.
    vec3 ycc_m1 = vec3(0.0);
    vec3 ycc_m2 = vec3(0.0);
    float t_m1 = 0.0;
    float t_m2 = 0.0;
    float stat_w = 0.0;

    ivec2 center_upd = is_updated
        ? px
        : clamp(ivec2(round(vec2(px - bayer) / float(stride))) * stride + bayer, bayer, max_valid);

    for (int dy = -1; dy <= 1; dy++) {
        for (int dx = -1; dx <= 1; dx++) {
            ivec2 np = clamp(center_upd + ivec2(dx, dy) * stride, bayer, max_valid);
            vec4 nv = texelFetch(tex_raw_cloud, np, 0);
            vec2 nm = texelFetch(tex_raw_meta, np, 0).rg;
            bool nb_is_sky = nm.y <= 1e-8;
            bool hard_sky_edge = (cur_is_sky != nb_is_sky) && max(cur_scene_depth, nm.y) > 2e-6;
            float depth_w = hard_sky_edge ? 0.0 : 1.0;
            if (!cur_is_sky && !nb_is_sky) {
                float dz = abs(cur_scene_depth - nm.y) / max(cur_scene_depth, 1e-4);
                depth_w = cur_is_fg ? (dz < 0.25 ? 1.0 : 0.0) : (dz < 0.25 ? 1.0 : 0.1);
            }

            if (depth_w > 0.2 || (is_updated && dx == 0 && dy == 0)) {
                float w = max(depth_w, 0.2);
                vec3 nycc = rgb_to_ycocg(nv.rgb);
                ycc_m1 += nycc * w;
                ycc_m2 += (nycc * nycc) * w;
                t_m1 += nv.a * w;
                t_m2 += (nv.a * nv.a) * w;
                stat_w += w;
            }
        }
    }

    vec4 fallback_val;
    float fallback_dist;
    if (is_updated) {
        fallback_val = fresh_val;
        fallback_dist = fresh_meta.x;
    } else if (bil_w > 1e-4) {
        fallback_val = bil_col / bil_w;
        fallback_dist = bil_dist / bil_w;
    } else if (cur_is_fg) {
        // Foreground pixel (cockpit strut/wing) with no matching foreground tap -> strictly no cloud.
        fallback_val = vec4(0.0, 0.0, 0.0, 1.0);
        fallback_dist = 50.0;
    } else {
        fallback_val = texelFetch(tex_raw_cloud, center_upd, 0);
        fallback_dist = texelFetch(tex_raw_meta, center_upd, 0).x;
    }

    bool has_stats = stat_w > 1e-4;
    float inv_stat = 1.0 / max(stat_w, 1e-5);
    vec3 ycc_mean = ycc_m1 * inv_stat;
    vec3 ycc_sigma = sqrt(max(ycc_m2 * inv_stat - ycc_mean * ycc_mean, vec3(0.0)));
    float t_mean = t_m1 * inv_stat;
    float t_sigma = sqrt(max(t_m2 * inv_stat - t_mean * t_mean, 0.0));

    if (reset_history) {
        imageStore(out_history, px, vec4(fallback_val.rgb, clamp(fallback_val.a, 0.0, 1.0)));
        imageStore(out_meta, px, vec4(fallback_dist, cur_scene_depth, 0.0, 0.0));
        return;
    }

    vec4 view_far = u.inv_proj * vec4(uv * 2.0 - 1.0, 0.0, 1.0);
    vec3 view_dir = normalize(view_far.xyz / max(abs(view_far.w), 1e-6));
    if (view_dir.z > 0.0) {
        view_dir = -view_dir;
    }
    vec3 rd = normalize(mat3(u.cam_to_world) * view_dir);

    float cloud_dist = clamp(fallback_dist, 50.0, 200000.0);

    // Wind-advected motion vector: subtract frame-to-frame cloud drift (dEast, 0, -dNorth).
    vec3 world_pos = u.cam_pos_and_alt.xyz + rd * cloud_dist
        - vec3(u.adv_delta_and_cone.x, 0.0, -u.adv_delta_and_cone.y);

    vec4 prev_clip = u.prev_vp_in_cur_space * vec4(world_pos, 1.0);
    bool valid_prev = prev_clip.w > 1e-4;
    vec2 prev_uv = valid_prev ? (prev_clip.xy / prev_clip.w) * 0.5 + 0.5 : vec2(-1.0);
    if (prev_uv.x < 0.001 || prev_uv.x > 0.999 || prev_uv.y < 0.001 || prev_uv.y > 0.999) {
        valid_prev = false;
    }

    vec4 result = fallback_val;
    float out_dist = fallback_dist;

    if (valid_prev) {
        vec4 prev_val = sample_history_catmull_rom(tex_prev_history, prev_uv, low_size);
        vec2 prev_meta = textureLod(tex_prev_meta, prev_uv, 0.0).rg;

        bool prev_sky = prev_meta.y <= 1e-8;
        bool depth_ok = (cur_is_sky == prev_sky) || max(cur_scene_depth, prev_meta.y) <= 2e-6;
        if (depth_ok && !cur_is_sky && !prev_sky) {
            float tol = cur_scene_depth > 0.01 ? 0.08 : 0.25;
            float rel_diff = abs(cur_scene_depth - prev_meta.y) / max(cur_scene_depth, 1e-4);
            depth_ok = (rel_diff < tol);
        }

        if (depth_ok) {
            float uv_delta = length(prev_uv - uv);
            vec4 hist_val = prev_val;
            if (has_stats) {
                // Updated pixels use a tight-enough variance box to kill ghosting; non-updated pixels use
                // a wider guard so sparse Bayer phase shifts never clip crisp cloud rims into 4-frame flicker.
                float gamma = is_updated
                    ? mix(1.75, 1.15, smoothstep(0.015, 0.060, uv_delta))
                    : mix(2.35, 1.35, smoothstep(0.015, 0.065, uv_delta));
                vec3 ycc_lo = ycc_mean - ycc_sigma * gamma;
                vec3 ycc_hi = ycc_mean + ycc_sigma * gamma;
                float t_lo = clamp(t_mean - t_sigma * gamma, 0.0, 1.0);
                float t_hi = clamp(t_mean + t_sigma * gamma, 0.0, 1.0);

                vec3 prev_ycc = rgb_to_ycocg(prev_val.rgb);
                vec4 clipped_prev = vec4(
                    ycocg_to_rgb(clamp(prev_ycc, ycc_lo, ycc_hi)),
                    clamp(prev_val.a, t_lo, t_hi));

                float clamp_w = is_updated
                    ? 1.0
                    : mix(0.35, 0.90, smoothstep(0.008, 0.045, uv_delta));
                hist_val = mix(prev_val, clipped_prev, clamp_w);
            }

            float sky_disocc = smoothstep(0.92, 0.985, fallback_val.a) * smoothstep(0.94, 0.78, prev_val.a);
            if (is_updated) {
                // Blend exact freshly marched ray directly without spatial rim blur; 0.14 static weight
                // integrates ~7 jittered samples per pixel to silence rim jitter while keeping edges sharp.
                float blend_new = mix(0.14, 0.58, smoothstep(0.004, 0.065, uv_delta));
                blend_new = max(blend_new, sky_disocc * 0.60);
                result = mix(hist_val, fresh_val, blend_new);
                out_dist = mix(prev_meta.x, fresh_meta.x, blend_new);
            } else {
                // Preserve crisp reprojected history on non-updated pixels; only mix spatial bilinear
                // fallback under fast motion or sky disocclusion so valid detail never degrades into blur.
                float blend_new = max(smoothstep(0.035, 0.12, uv_delta) * 0.35, sky_disocc * 0.45);
                result = mix(hist_val, fallback_val, blend_new);
                out_dist = mix(prev_meta.x, fallback_dist, max(blend_new, 0.10));
            }
        }
    }

    imageStore(out_history, px, vec4(result.rgb, clamp(result.a, 0.0, 1.0)));
    imageStore(out_meta, px, vec4(out_dist, cur_scene_depth, 0.0, 0.0));
}
