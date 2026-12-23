#[compute]
#version 450

// Spec 0088 Phase 1: PostTransparent optical shockwave refraction & compression edge glint
// (ADR-0042). Analytically intersects up to 16 expanding Friedlander blast shells against
// resolved reverse-Z scene depth, refracting both opaque world and transparent plumes/water
// without distorting closer cockpit struts, wings, or gun barrels.
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// Descriptor contract (set 0):
//   binding 0: std140 UBO ShockwaveParams (624 bytes = 156 floats)
//   binding 1: sampler2D tex_scene_color  (bilinear, clamp-to-edge snapshot of resolved color layer)
//   binding 2: sampler2D tex_scene_depth  (nearest, clamp-to-edge resolved reverse-Z depth layer)
//   binding 3: writeonly image2D out_color (rgba16f resolved color layer; untouched pixels early-out)

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

const int MAX_SHOCKWAVES = 16;

struct ShockwaveData {
    vec4 center_view_and_radius; // xyz = center in view space (m), w = outer shock front radius R (m)
    vec4 shell_and_strength;     // x = shell thickness (m), y = peak_refract_px, z = opacity_fade (0..1), w = glint_strength (0..1)
};

layout(std140, set = 0, binding = 0) uniform ShockwaveParams {
    mat4 inv_proj;
    vec4 viewport_and_inv;       // xy = viewport size (px), zw = 1.0 / viewport size
    vec4 sun_view_and_count;     // xyz = view-space sun dir (unit), w = active wave count (0..16)
    vec4 sun_color_and_energy;   // rgb = linear sun color, w = physical sun radiance ratio
    ShockwaveData waves[MAX_SHOCKWAVES];
} u;

layout(set = 0, binding = 1) uniform sampler2D tex_scene_color;
layout(set = 0, binding = 2) uniform sampler2D tex_scene_depth;
layout(rgba16f, set = 0, binding = 3) uniform writeonly image2D out_color;

// Reconstructs positive ray distance (metres) from Godot 4.7 reverse-Z depth.
// Sky / far-plane texels (raw_depth <= 1e-4) return 1e9 so shockwaves refract clouds/sky cleanly.
float reconstruct_scene_distance(vec2 uv, float raw_depth) {
    if (raw_depth <= 1e-4) {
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

void main() {
    ivec2 vp_size = ivec2(u.viewport_and_inv.xy);
    ivec2 px = ivec2(gl_GlobalInvocationID.xy);
    if (px.x >= vp_size.x || px.y >= vp_size.y) {
        return;
    }

    int wave_count = clamp(int(u.sun_view_and_count.w + 0.5), 0, MAX_SHOCKWAVES);
    if (wave_count <= 0) {
        return;
    }

    vec2 inv_size = u.viewport_and_inv.zw;
    vec2 uv = (vec2(px) + 0.5) * inv_size;

    // View-space primary ray (camera at origin looking down -Z).
    vec4 view_far = u.inv_proj * vec4(uv * 2.0 - 1.0, 0.0, 1.0);
    vec3 rd = normalize(view_far.xyz / max(abs(view_far.w), 1e-6));
    if (rd.z > 0.0) {
        rd = -rd;
    }

    float raw_depth = texelFetch(tex_scene_depth, px, 0).r;
    float scene_dist = reconstruct_scene_distance(uv, raw_depth);

    // Self-calibrating Vulkan/OpenGL screen-Y sign derived directly from inv_proj.
    float y_sign = (u.inv_proj[1][1] < 0.0) ? -1.0 : 1.0;
    vec3 sun_view = u.sun_view_and_count.xyz;
    float sun_len = length(sun_view);
    sun_view = (sun_len > 1e-4) ? (sun_view / sun_len) : vec3(0.0, 1.0, 0.0);

    vec2 total_offset_px = vec2(0.0);
    float total_glint = 0.0;
    float min_shell_t = 1e9;

    for (int i = 0; i < MAX_SHOCKWAVES; i++) {
        if (i >= wave_count) {
            break;
        }

        vec3 center = u.waves[i].center_view_and_radius.xyz;
        float radius = u.waves[i].center_view_and_radius.w;
        float thick = max(u.waves[i].shell_and_strength.x, 0.35);
        float peak_px = u.waves[i].shell_and_strength.y;
        float opacity = u.waves[i].shell_and_strength.z;
        float glint_k = u.waves[i].shell_and_strength.w;

        if (radius <= 0.25 || opacity <= 0.002 || (peak_px <= 0.01 && glint_k <= 0.002)) {
            continue;
        }

        // Exact ray-sphere intersection from ro = vec3(0.0).
        float t_ca = dot(center, rd);
        float c2 = dot(center, center);
        float d2 = c2 - t_ca * t_ca;
        float r2 = radius * radius;
        if (d2 >= r2) {
            continue;
        }

        float half_chord = sqrt(max(r2 - d2, 0.0));
        float t_near = t_ca - half_chord;
        float t_far = t_ca + half_chord;
        if (t_far <= 0.15) {
            continue;
        }

        // Camera outside sphere intersects front shell at t_near;
        // camera inside sphere intersects receding inner shell at t_far.
        bool cam_inside = (t_near <= 0.15);
        float t_shell = cam_inside ? t_far : t_near;

        // Strict foreground depth rejection: never refract cockpit frames, wings, or props
        // lying closer to the camera than the shockwave shell.
        if (scene_dist <= t_shell + 0.08) {
            continue;
        }

        // Normalized radial impact parameter s in [0..1] (1 = grazing tangent rim of wave).
        float s = sqrt(max(d2, 0.0)) / radius;
        float eps = clamp(thick / radius, 0.045, 0.40);

        // Friedlander N-wave optical density profile:
        //   - Positive compression crest near the leading front (s in [1 - eps, 1]) bends rays outward.
        //   - Trailing rarefaction trough (s in [1 - 2.35 * eps, 1 - eps]) bends rays slightly inward.
        float dist_from_edge = max(1.0 - s, 0.0);
        float u_shell = dist_from_edge / eps; // 0 at outer edge, 1 at inner compression boundary

        // Smooth grazing-limb taper + crisp positive compression spike + softer rarefaction return.
        float outer_taper = smoothstep(0.0, 0.14, u_shell);
        float comp_crest = outer_taper * exp(-pow((u_shell - 0.28) / 0.42, 2.0));
        float rare_trough = smoothstep(0.62, 1.10, u_shell)
            * (1.0 - smoothstep(1.30, 2.50, u_shell))
            * 0.42;
        float n_wave = comp_crest - rare_trough;

        // Also damp smoothly when camera is passing directly through the shock front.
        float cam_shell_dist = abs(sqrt(c2) - radius);
        float cam_fade = smoothstep(0.25, max(thick * 1.4, 2.0), cam_shell_dist);

        // Soft termination where the expanding sphere meets terrain / buildings / water.
        float depth_behind = scene_dist - t_shell;
        float ground_fade = smoothstep(0.0, max(thick * 0.75, 0.85), depth_behind);

        // Grazing-angle shell normal & screen-space radial deflection direction.
        vec3 hit_pos = rd * t_shell;
        vec3 n_view = normalize(hit_pos - center);
        if (cam_inside) {
            n_view = -n_view;
        }
        vec3 radial_perp = n_view - rd * dot(n_view, rd);
        float rp_len = length(radial_perp.xy);
        if (rp_len <= 1e-5) {
            continue;
        }
        vec2 dir_uv = vec2(radial_perp.x, radial_perp.y * y_sign) / rp_len;

        // Grazing-limb Fresnel weighting concentrates lensing on the physical refractive rim.
        float cos_inc = abs(dot(n_view, -rd));
        float limb_boost = mix(0.36, 1.0, pow(clamp(1.0 - cos_inc, 0.0, 1.0), 0.65));
        float env = opacity * ground_fade * cam_fade * limb_boost;

        total_offset_px += dir_uv * (n_wave * peak_px * env);

        // Crisp air-density specular edge glint along the Mach compression crest.
        float fresnel = pow(clamp(1.0 - cos_inc, 0.0, 1.0), 2.2);
        float sun_graze = 0.36 + 0.64 * pow(clamp(dot(n_view, sun_view) * 0.5 + 0.5, 0.0, 1.0), 1.8);
        float glint_band = comp_crest * fresnel * sun_graze * opacity * ground_fade * cam_fade * glint_k;
        total_glint += glint_band;

        min_shell_t = min(min_shell_t, t_shell);
    }

    // Fast zero-bandwidth early-out for pixels outside every active shockwave shell.
    float off_len_sq = dot(total_offset_px, total_offset_px);
    if (off_len_sq < 1e-4 && total_glint < 1e-4) {
        return;
    }

    // Clamp maximum displacement to avoid tearing across multiple shells in carpet-bombing sticks.
    float max_px = 28.0;
    if (off_len_sq > max_px * max_px) {
        total_offset_px *= max_px / sqrt(off_len_sq);
    }

    vec2 uv_min = inv_size * 0.5;
    vec2 uv_max = 1.0 - uv_min;
    vec2 sample_uv = clamp(uv + total_offset_px * inv_size, uv_min, uv_max);

    // Foreground bleed rejection: verify the refracted target pixel does not land on an
    // object closer than the shockwave shell (prevents cockpit struts/wings smearing outward).
    ivec2 sample_px = clamp(ivec2(sample_uv * vec2(vp_size)), ivec2(0), vp_size - 1);
    float sample_raw_depth = texelFetch(tex_scene_depth, sample_px, 0).r;
    float sample_dist = reconstruct_scene_distance(sample_uv, sample_raw_depth);
    if (sample_dist < min_shell_t - 0.35) {
        sample_uv = uv;
        total_glint *= 0.25;
    }

    vec4 col = textureLod(tex_scene_color, sample_uv, 0.0);

    // Subtle chromatic-free air-density compression shimmer (kept restrained so overlapping
    // waves in carpet sticks read as refracted compressed air, never milky-white sky rings).
    float sun_ratio = clamp(u.sun_color_and_energy.w, 0.04, 2.5);
    vec3 glint_tint = mix(vec3(0.88, 0.94, 1.0), u.sun_color_and_energy.rgb, 0.55);
    col.rgb += glint_tint * min(total_glint, 0.28) * (0.075 + 0.125 * sun_ratio);

    imageStore(out_color, px, col);
}
