#[compute]
#version 450

// Spec 0154: Lightweight PostTransparent optical finish pass (ADR-0067 / ADR-0040).
// Applies perceptual-space contrast-adaptive sharpening (CAS) with strict local min/max halo
// clamping, high-contrast silhouette/edge protection, and sub-pixel shimmer suppression, plus
// subtle exterior-only optical lens vignetting (5-7% at corners, strictly 0% inside cockpits).
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// Descriptor contract (set 0):
//   binding 0: std140 UBO OpticalFinishParams (32 bytes = 2 vec4s)
//   binding 1: sampler2D tex_scene_color  (nearest, clamp-to-edge snapshot of resolved HDR color)
//   binding 2: writeonly image2D out_color (rgba16f resolved HDR color layer)

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(std140, set = 0, binding = 0) uniform OpticalFinishParams {
    vec4 viewport_and_inv; // xy = viewport size (px), zw = 1.0 / viewport size
    vec4 params;           // x = cas_strength, y = vignette_linear_strength, z = aspect_x_scale, w = reserved
} u;

layout(set = 0, binding = 1) uniform sampler2D tex_scene_color;
layout(rgba16f, set = 0, binding = 2) uniform writeonly image2D out_color;

float linear_luma(vec3 rgb) {
    return max(dot(max(rgb, vec3(0.0)), vec3(0.2126, 0.7152, 0.0722)), 0.0);
}

// Smooth perceptual compression mapping HDR luminance [0, +inf) -> [0, 1) centered near mid-grey.
float perceptual_luma(vec3 rgb) {
    float l = linear_luma(rgb);
    return l / (l + 0.25);
}

void main() {
    ivec2 vp_size = ivec2(u.viewport_and_inv.xy);
    ivec2 px = ivec2(gl_GlobalInvocationID.xy);
    if (px.x >= vp_size.x || px.y >= vp_size.y) {
        return;
    }

    vec4 col = texelFetch(tex_scene_color, px, 0);
    float cas_strength = u.params.x;

    if (cas_strength > 1e-4) {
        ivec2 max_px = vp_size - 1;
        vec3 c_n = texelFetch(tex_scene_color, clamp(px + ivec2(0, -1), ivec2(0), max_px), 0).rgb;
        vec3 c_s = texelFetch(tex_scene_color, clamp(px + ivec2(0,  1), ivec2(0), max_px), 0).rgb;
        vec3 c_w = texelFetch(tex_scene_color, clamp(px + ivec2(-1, 0), ivec2(0), max_px), 0).rgb;
        vec3 c_e = texelFetch(tex_scene_color, clamp(px + ivec2( 1, 0), ivec2(0), max_px), 0).rgb;

        float l_c = linear_luma(col.rgb);
        float p_c = l_c / (l_c + 0.25);
        float p_n = perceptual_luma(c_n);
        float p_s = perceptual_luma(c_s);
        float p_w = perceptual_luma(c_w);
        float p_e = perceptual_luma(c_e);

        float p_min = min(p_c, min(min(p_n, p_s), min(p_w, p_e)));
        float p_max = max(p_c, max(max(p_n, p_s), max(p_w, p_e)));
        float local_range = p_max - p_min;

        // Contrast-adaptive weight attenuates near hard dark/bright transitions (no aircraft silhouette rings).
        float amp = sqrt(clamp(min(p_min, 1.0 - p_max) / max(p_max, 1e-4), 0.0, 1.0));
        // Anti-halo guard for high-contrast 1-px edges (aircraft against sky, canopy bars, rooflines).
        float edge_guard = 1.0 - smoothstep(0.18, 0.42, local_range);
        // Anti-shimmer deadzone suppresses sub-pixel noise on distant foliage/hedges/horizons.
        float noise_guard = smoothstep(0.008, 0.028, local_range);
        // Leave genuine HDR peaks (sun, silver-lining glare, tracers, explosions) completely untouched.
        float hdr_guard = 1.0 - smoothstep(0.80, 0.90, p_c);

        float k = cas_strength * amp * edge_guard * noise_guard * hdr_guard;
        if (k > 1e-4 && l_c > 1e-5) {
            float p_avg = 0.25 * (p_n + p_s + p_w + p_e);
            // Strict local-extrema clamp guarantees mathematically zero overshoot/undershoot halos.
            float p_out = clamp(p_c + (p_c - p_avg) * k, p_min, p_max);
            float l_out = 0.25 * p_out / max(1.0 - p_out, 0.005);
            float gain = clamp(l_out / l_c, 0.80, 1.25);
            col.rgb *= gain;
        }
    }

    // Subtle exterior-only optical lens falloff (5-7% perceptual at corners; 0% inside cockpit).
    float vig_strength = u.params.y;
    if (vig_strength > 1e-4) {
        vec2 uv = (vec2(px) + 0.5) * u.viewport_and_inv.zw;
        vec2 centered = (uv - 0.5) * vec2(u.params.z, 1.0);
        float r2 = dot(centered, centered);
        float vig_t = smoothstep(0.14, 0.52, r2);
        col.rgb *= 1.0 - vig_strength * vig_t;
    }

    imageStore(out_color, px, col);
}
