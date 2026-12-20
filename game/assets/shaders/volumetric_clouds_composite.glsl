#[vertex]
#version 450

// Fullscreen triangle vertex shader for depth-aware bilateral volumetric cloud composite
// (Spec 0028 Phase 2). Runs in PreTransparent directly onto the active HDR color buffer
// (supporting MSAA Disabled, 2x, 4x, and 8x seamlessly via hardware ONE + SRC_ALPHA blend).
// Protected project-original shader (ADR-0015).

layout(location = 0) out vec2 v_uv;

void main() {
    vec2 pos = vec2(
        (gl_VertexIndex == 1) ? 3.0 : -1.0,
        (gl_VertexIndex == 2) ? 3.0 : -1.0
    );
    gl_Position = vec4(pos, 0.0, 1.0);
    // Vulkan clip Y = -1 at top -> uv.y = 0 at top
    v_uv = pos * 0.5 + 0.5;
}

#[fragment]
#version 450

layout(location = 0) in vec2 v_uv;
layout(location = 0) out vec4 frag_color;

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

layout(set = 0, binding = 1) uniform sampler2D tex_cloud_history;
layout(set = 0, binding = 2) uniform sampler2D tex_cloud_meta;
layout(set = 0, binding = 3) uniform sampler2D tex_scene_depth;

void main() {
    ivec2 full_size = ivec2(u.screen_and_fog.xy);
    ivec2 low_size = ivec2(u.screen_and_fog.zw);

    // 4-tap depth-aware bilateral upsample: silky bilinear in open sky/clouds,
    // strict depth rejection around cockpit struts, aircraft wings, and mountain ridges.
    vec2 low_coord = v_uv * vec2(low_size) - 0.5;
    ivec2 p00 = clamp(ivec2(floor(low_coord)), ivec2(0), low_size - 1);
    vec2 frac = clamp(low_coord - vec2(p00), vec2(0.0), vec2(1.0));

    ivec2 sp0 = p00;
    ivec2 sp1 = min(p00 + ivec2(1, 0), low_size - 1);
    ivec2 sp2 = min(p00 + ivec2(0, 1), low_size - 1);
    ivec2 sp3 = min(p00 + ivec2(1, 1), low_size - 1);

    vec4 c0 = texelFetch(tex_cloud_history, sp0, 0);
    vec4 c1 = texelFetch(tex_cloud_history, sp1, 0);
    vec4 c2 = texelFetch(tex_cloud_history, sp2, 0);
    vec4 c3 = texelFetch(tex_cloud_history, sp3, 0);

    // Fast clear-pixel early-out: skips meta/depth fetches and MSAA HDR blending.
    if (c0.a >= 0.9995 && c1.a >= 0.9995 && c2.a >= 0.9995 && c3.a >= 0.9995) {
        vec3 max_rad = max(max(c0.rgb, c1.rgb), max(c2.rgb, c3.rgb));
        if (max(max(max_rad.r, max_rad.g), max_rad.b) < 1e-4) {
            discard;
        }
    }

    ivec2 fpx = clamp(ivec2(gl_FragCoord.xy), ivec2(0), full_size - 1);
    float full_depth = texelFetch(tex_scene_depth, fpx, 0).r;
    bool full_is_sky = full_depth <= 1e-8;

    float d0 = texelFetch(tex_cloud_meta, sp0, 0).g;
    float d1 = texelFetch(tex_cloud_meta, sp1, 0).g;
    float d2 = texelFetch(tex_cloud_meta, sp2, 0).g;
    float d3 = texelFetch(tex_cloud_meta, sp3, 0).g;

    float w00 = (1.0 - frac.x) * (1.0 - frac.y);
    float w10 = frac.x * (1.0 - frac.y);
    float w01 = (1.0 - frac.x) * frac.y;
    float w11 = frac.x * frac.y;

    vec4 cloud;
    if (full_is_sky && d0 <= 1e-8 && d1 <= 1e-8 && d2 <= 1e-8 && d3 <= 1e-8) {
        cloud = c0 * w00 + c1 * w10 + c2 * w01 + c3 * w11;
    } else {
        vec4 cols[4] = vec4[4](c0, c1, c2, c3);
        float depths[4] = float[4](d0, d1, d2, d3);
        float bil_w[4] = float[4](w00, w10, w01, w11);

        vec4 accum = vec4(0.0);
        float w_sum = 0.0;
        vec4 fallback = c0 * w00 + c1 * w10 + c2 * w01 + c3 * w11;

        for (int i = 0; i < 4; i++) {
            float d = depths[i];
            bool tap_is_sky = d <= 1e-8;

            float depth_w = 1.0;
            if (full_is_sky != tap_is_sky) {
                if (max(full_depth, d) > 2e-6) {
                    depth_w = 0.0005;
                }
            } else if (!full_is_sky) {
                float diff = abs(full_depth - d) / max(full_depth, 1e-5);
                depth_w = exp(-diff * 20.0);
            }

            float w = bil_w[i] * depth_w;
            accum += cols[i] * w;
            w_sum += w;
        }

        cloud = (w_sum > 0.005) ? (accum / w_sum) : fallback;
    }

    // Hardware blend state is:
    //   SrcColor = ONE, DstColor = SRC_ALPHA
    //   => color_out = cloud.rgb * 1.0 + scene_color * cloud.a
    // Where cloud.rgb = inscattered radiance and cloud.a = Beer-Lambert transmittance T.
    frag_color = vec4(max(cloud.rgb, vec3(0.0)), clamp(cloud.a, 0.0, 1.0));
}
