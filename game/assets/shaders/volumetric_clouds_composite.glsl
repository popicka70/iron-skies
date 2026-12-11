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
} u;

layout(set = 0, binding = 1) uniform sampler2D tex_cloud_history;
layout(set = 0, binding = 2) uniform sampler2D tex_cloud_meta;
layout(set = 0, binding = 3) uniform sampler2D tex_scene_depth;

void main() {
    ivec2 full_size = ivec2(u.screen_and_fog.xy);
    ivec2 low_size = ivec2(u.screen_and_fog.zw);
    ivec2 fpx = clamp(ivec2(gl_FragCoord.xy), ivec2(0), full_size - 1);
    float full_depth = texelFetch(tex_scene_depth, fpx, 0).r;
    bool full_is_sky = full_depth <= 1e-6;

    // 4-tap depth-aware bilateral upsample: silky bilinear in open sky/clouds,
    // strict depth rejection around cockpit struts, aircraft wings, and mountain ridges.
    vec2 low_coord = v_uv * vec2(low_size) - 0.5;
    ivec2 p00 = clamp(ivec2(floor(low_coord)), ivec2(0), low_size - 1);
    vec2 frac = clamp(low_coord - vec2(p00), vec2(0.0), vec2(1.0));

    ivec2 offs[4] = ivec2[4](ivec2(0, 0), ivec2(1, 0), ivec2(0, 1), ivec2(1, 1));
    float bil_w[4] = float[4](
        (1.0 - frac.x) * (1.0 - frac.y),
        frac.x * (1.0 - frac.y),
        (1.0 - frac.x) * frac.y,
        frac.x * frac.y
    );

    vec4 accum = vec4(0.0);
    float w_sum = 0.0;
    vec4 fallback = vec4(0.0);
    float fallback_w = 0.0;

    for (int i = 0; i < 4; i++) {
        ivec2 sp = min(p00 + offs[i], low_size - 1);
        vec4 c = texelFetch(tex_cloud_history, sp, 0);
        float d = texelFetch(tex_cloud_meta, sp, 0).g;
        bool tap_is_sky = d <= 1e-6;

        float depth_w = 1.0;
        if (full_is_sky != tap_is_sky) {
            depth_w = 0.0005;
        } else if (!full_is_sky) {
            float diff = abs(full_depth - d) / max(full_depth, 1e-5);
            depth_w = exp(-diff * 20.0);
        }

        float w = bil_w[i] * depth_w;
        accum += c * w;
        w_sum += w;
        fallback += c * bil_w[i];
        fallback_w += bil_w[i];
    }

    vec4 cloud = (w_sum > 0.005) ? (accum / w_sum) : (fallback / max(fallback_w, 1e-5));

    // Hardware blend state is:
    //   SrcColor = ONE, DstColor = SRC_ALPHA
    //   => color_out = cloud.rgb * 1.0 + scene_color * cloud.a
    // Where cloud.rgb = inscattered radiance and cloud.a = Beer-Lambert transmittance T.
    frag_color = vec4(max(cloud.rgb, vec3(0.0)), clamp(cloud.a, 0.0, 1.0));
}
