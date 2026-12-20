// Shared PreTransparent volumetric 3D cloud overlay helper for transparent ground-plane
// shaders drawn after VolumetricCloudsCompositorEffect (Spec 0058 Phase 2).
// Under blend_mix, PreTransparent already wrote C_bg = C_terrain * T + L_cloud;
// premultiplying each transparent fragment as C_src * T + L_cloud yields
// ((1 - alpha) * C_terrain + alpha * C_src) * T + L_cloud for all alpha and T in [0, 1].
// Protected project-original shader (ADR-0015).

uniform sampler2D cloud_vol_tex : filter_linear, repeat_disable;
uniform float cloud_vol_enabled = 0.0;

float apply_volumetric_cloud_overlay(vec2 screen_uv, inout vec3 albedo, inout vec3 emission) {
    if (cloud_vol_enabled > 0.5) {
        vec4 vc = texture(cloud_vol_tex, screen_uv);
        float vc_t = clamp(vc.a, 0.0, 1.0);
        // Physical Beer-Lambert guard against Godot's fallback white texture (1,1,1,1):
        // full sky transmittance (>= 0.9995) cannot simultaneously carry RGB sum > 2.5.
        if (!(vc_t >= 0.9995 && (vc.r + vc.g + vc.b) > 2.5)) {
            albedo *= vc_t;
            emission = emission * vc_t + max(vc.rgb, vec3(0.0));
            return vc_t;
        }
    }
    return 1.0;
}

void apply_volumetric_cloud_overlay_unshaded(vec2 screen_uv, inout vec3 albedo) {
    if (cloud_vol_enabled > 0.5) {
        vec4 vc = texture(cloud_vol_tex, screen_uv);
        float vc_t = clamp(vc.a, 0.0, 1.0);
        if (!(vc_t >= 0.9995 && (vc.r + vc.g + vc.b) > 2.5)) {
            albedo = albedo * vc_t + max(vc.rgb, vec3(0.0));
        }
    }
}
