// Shared synchronized 2D volumetric cloud shadow map uniforms & sampling helper
// (Spec 0028 Phase 3). Strictly bypassed when cloud_shadow_map_enabled < 0.5 so
// calm clear-sky, night, and --legacy-clouds renders stay 100% bit-identical.
// Protected project-original shader include (ADR-0015).

uniform sampler2D cloud_shadow_tex : filter_linear, repeat_disable;
uniform float cloud_shadow_map_enabled = 0.0;
uniform vec2 cloud_shadow_map_center = vec2(0.0);
uniform float cloud_shadow_map_extent_m = 140000.0;
uniform float cloud_shadow_map_strength = 0.0;

// Returns shadow darkening factor in [0, 1] (0 = clear sunlit, 1 = full cloud umbra)
// for a render-space world position world_pos_xyz (X = +East, -Z = +North).
float sample_volumetric_cloud_shadow(vec3 world_pos_xyz) {
    if (cloud_shadow_map_enabled < 0.5 || cloud_shadow_map_strength <= 0.001) {
        return 0.0;
    }
    vec2 en = vec2(world_pos_xyz.x, -world_pos_xyz.z);
    vec2 rel = en - cloud_shadow_map_center;
    float half_ext = max(cloud_shadow_map_extent_m * 0.5, 1.0);
    float rad = length(rel) / half_ext;
    if (rad >= 0.985) {
        return 0.0;
    }
    vec2 uv = rel / max(cloud_shadow_map_extent_m, 1.0) + 0.5;
    float trans = texture(cloud_shadow_tex, clamp(uv, vec2(0.002), vec2(0.998))).r;
    float edge_fade = 1.0 - smoothstep(0.80, 0.97, rad);
    return clamp((1.0 - trans) * edge_fade * cloud_shadow_map_strength, 0.0, 1.0);
}
