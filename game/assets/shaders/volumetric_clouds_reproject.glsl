#[compute]
#version 450

// Temporal checkerboard reprojection & variance-clamped denoiser for volumetric clouds
// (Spec 0028 Phase 2). Uses 4 km rebase-safe prev_vp_in_cur_space motion vectors,
// depth-edge rejection, 3x3 YCoCg neighborhood AABB clamp, and angular-velocity decay
// so rapid WW2 dogfight rolls produce zero ghost trails.
// Protected project-original shader (ADR-0015).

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
} u;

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
    return max(vec3(tmp + ycc.y, ycc.x + ycc.z, tmp - ycc.y), vec3(0.0));
}

void main() {
    ivec2 low_size = ivec2(u.screen_and_fog.zw);
    ivec2 px = ivec2(gl_GlobalInvocationID.xy);
    if (px.x >= low_size.x || px.y >= low_size.y) {
        return;
    }

    int cb = u.frame_and_quality.y;
    bool reset_history = (u.flags_and_bayer.x != 0);
    bool is_updated = (cb <= 1)
        || ((px.x % cb) == u.flags_and_bayer.y && (px.y % cb) == u.flags_and_bayer.z);

    vec2 uv = (vec2(px) + 0.5) / vec2(low_size);
    ivec2 full_size = ivec2(u.screen_and_fog.xy);
    ivec2 fpx = clamp(ivec2(uv * vec2(full_size)), ivec2(0), full_size - 1);
    float cur_scene_depth = texelFetch(tex_scene_depth, fpx, 0).r;

    // Gather fresh spatial sample (from self if updated, or nearest updated sub-pixel in 2x2 block)
    ivec2 active_px = px;
    if (!is_updated && cb > 1) {
        ivec2 block_origin = (px / cb) * cb;
        active_px = min(block_origin + ivec2(u.flags_and_bayer.y, u.flags_and_bayer.z), low_size - 1);
    }

    vec4 fresh_val = texelFetch(tex_raw_cloud, active_px, 0);
    vec2 fresh_meta = texelFetch(tex_raw_meta, active_px, 0).rg;

    // Build 3x3 neighborhood YCoCg + transmittance AABB and continuous per-pixel distance-weighted
    // spatial average (Gaussian relative to exact px, avoiding 2x2 block quantization artifacts!).
    vec3 ycc_min = vec3(1e9);
    vec3 ycc_max = vec3(-1e9);
    float t_min = 1.0;
    float t_max = 0.0;
    vec4 spatial_avg = vec4(0.0);
    float spatial_w = 0.0;

    int stride = max(cb, 1);
    ivec2 block_base = (px / stride) * stride + ivec2(u.flags_and_bayer.y, u.flags_and_bayer.z);

    for (int dy = -1; dy <= 1; dy++) {
        for (int dx = -1; dx <= 1; dx++) {
            ivec2 np = clamp(block_base + ivec2(dx, dy) * stride, ivec2(0), low_size - 1);
            vec4 nv = texelFetch(tex_raw_cloud, np, 0);
            vec2 nm = texelFetch(tex_raw_meta, np, 0).rg;
            // Reject across hard foreground/sky depth discontinuities (keep distant >25 km horizon continuous)
            bool cur_is_sky = cur_scene_depth <= 1e-8;
            bool nb_is_sky = nm.y <= 1e-8;
            bool hard_sky_edge = (cur_is_sky != nb_is_sky) && max(cur_scene_depth, nm.y) > 2e-6;
            float depth_w = hard_sky_edge ? 0.05 : 1.0;
            if (!cur_is_sky && !nb_is_sky) {
                float dz = abs(cur_scene_depth - nm.y) / max(cur_scene_depth, 1e-4);
                depth_w = (dz < 0.25) ? 1.0 : 0.1;
            }

            if (depth_w > 0.2 || (dx == 0 && dy == 0)) {
                vec3 nycc = rgb_to_ycocg(nv.rgb);
                ycc_min = min(ycc_min, nycc);
                ycc_max = max(ycc_max, nycc);
                t_min = min(t_min, nv.a);
                t_max = max(t_max, nv.a);
                vec2 dp = vec2(np - px);
                float dist_w = exp(-dot(dp, dp) * 0.32);
                float w = dist_w * depth_w;
                spatial_avg += nv * w;
                spatial_w += w;
            }
        }
    }
    vec4 fallback_val = spatial_w > 1e-4 ? (spatial_avg / spatial_w) : fresh_val;

    // Subtle spatial neighbor stabilization for thin semi-transparent fringes & overhead undersides
    // (low alpha) eliminates per-ray jitter stipple even on frame 1-2 while keeping opaque crowns crisp.
    float cloud_alpha = 1.0 - fallback_val.a;
    float low_alpha = smoothstep(0.74, 0.10, cloud_alpha) * smoothstep(0.008, 0.06, cloud_alpha);

    // On history reset (first frame / camera cut / preset change), fill smoothly with continuous
    // distance-weighted neighborhood interpolation (zero 2x2 blockiness).
    if (reset_history) {
        vec4 init_val = mix(fresh_val, fallback_val, mix(0.35, 0.80, low_alpha));
        imageStore(out_history, px, vec4(max(init_val.rgb, vec3(0.0)), clamp(init_val.a, 0.0, 1.0)));
        imageStore(out_meta, px, vec4(fresh_meta.x, cur_scene_depth, 0.0, 0.0));
        return;
    }

    // Reproject 3D cloud position into previous frame using rebase-safe prev_vp_in_cur_space
    vec4 view_far = u.inv_proj * vec4(uv * 2.0 - 1.0, 0.0, 1.0);
    vec3 view_dir = normalize(view_far.xyz / max(abs(view_far.w), 1e-6));
    if (view_dir.z > 0.0) {
        view_dir = -view_dir;
    }
    vec3 rd = normalize(mat3(u.cam_to_world) * view_dir);
    float cloud_dist = clamp(fresh_meta.x, 50.0, 200000.0);
    if (!is_updated && fresh_val.a > 0.99) {
        vec4 self_prev_hist = texelFetch(tex_prev_history, px, 0);
        vec2 self_prev_meta = texelFetch(tex_prev_meta, px, 0).rg;
        if (self_prev_hist.a < 0.99 && self_prev_meta.x > 50.0) {
            cloud_dist = clamp(self_prev_meta.x, 50.0, 200000.0);
        }
    }
    vec3 world_pos = u.cam_pos_and_alt.xyz + rd * cloud_dist;

    vec4 prev_clip = u.prev_vp_in_cur_space * vec4(world_pos, 1.0);
    bool valid_prev = prev_clip.w > 1e-4;
    vec2 prev_uv = valid_prev ? (prev_clip.xy / prev_clip.w) * 0.5 + 0.5 : vec2(-1.0);
    if (prev_uv.x < 0.001 || prev_uv.x > 0.999 || prev_uv.y < 0.001 || prev_uv.y > 0.999) {
        valid_prev = false;
    }

    vec4 result = fallback_val;
    float out_dist = fresh_meta.x;

    if (valid_prev) {
        vec4 prev_val = textureLod(tex_prev_history, prev_uv, 0.0);
        vec2 prev_meta = textureLod(tex_prev_meta, prev_uv, 0.0).rg;

        // Depth-edge rejection (cockpit canopy frames, wings, mountains)
        bool cur_sky = cur_scene_depth <= 1e-8;
        bool prev_sky = prev_meta.y <= 1e-8;
        bool depth_ok = (cur_sky == prev_sky) || max(cur_scene_depth, prev_meta.y) <= 2e-6;
        if (depth_ok && !cur_sky && !prev_sky) {
            // Near cockpit geometry (depth > 0.01 in reverse-Z, i.e., < ~5 m): stricter rejection
            float tol = cur_scene_depth > 0.01 ? 0.08 : 0.25;
            float rel_diff = abs(cur_scene_depth - prev_meta.y) / max(cur_scene_depth, 1e-4);
            depth_ok = (rel_diff < tol);
        }

        if (depth_ok) {
            // 3x3 YCoCg neighborhood variance AABB clamp prevents ghosting during fast rolls
            vec3 prev_ycc = rgb_to_ycocg(prev_val.rgb);
            vec3 clamped_ycc = clamp(prev_ycc, ycc_min, ycc_max);
            vec4 clamped_prev = vec4(
                ycocg_to_rgb(clamped_ycc),
                clamp(prev_val.a, t_min, t_max)
            );

            // Angular-velocity decay: keep converged non-updated pixels crisp when smooth/static,
            // blend fresh checkerboard samples smoothly, and decay rapidly during snap-rolls.
            // During smooth motion, non-updated pixels skip the sparse stride-2 3x3 clamp so
            // thin sub-stride cloud puffs do not blink out on alternating checkerboard frames.
            float uv_delta = length(prev_uv - uv);
            float clamp_w = is_updated ? 1.0 : smoothstep(0.012, 0.06, uv_delta);
            vec4 hist_val = mix(prev_val, clamped_prev, clamp_w);
            float blend_new = is_updated
                ? mix(0.12, 0.58, smoothstep(0.004, 0.07, uv_delta))
                : mix(0.00, 0.40, smoothstep(0.012, 0.09, uv_delta));

            vec4 cur_sample = is_updated
                ? mix(fresh_val, fallback_val, low_alpha * 0.26)
                : fallback_val;
            result = mix(hist_val, cur_sample, blend_new);
            result = mix(result, fallback_val, low_alpha * 0.07 * clamp_w);
            out_dist = mix(prev_meta.x, fresh_meta.x, blend_new);
        }
    }

    imageStore(out_history, px, vec4(max(result.rgb, vec3(0.0)), clamp(result.a, 0.0, 1.0)));
    imageStore(out_meta, px, vec4(out_dist, cur_scene_depth, 0.0, 0.0));
}
