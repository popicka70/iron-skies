shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_back, unshaded, shadows_disabled;

// Spec 0088 Phase 1 fallback: Depth-gated instanced 3D geodesic hemisphere shockwave
// refraction dome sampling hint_screen_texture (ADR-0042 fallback if PostTransparent
// MSAA 4x compute exceeds 0.35 ms at 4K High).
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// Mesh: unit-radius geodesic hemisphere/sphere centered at origin (+Y up).
// INSTANCE_CUSTOM: r = normAge (0..1),
//                  g = relative shell thickness (0.04..0.38, default 0.14),
//                  b = peak refraction displacement in pixels (e.g. 4..18 px),
//                  a = opacity/fade scale (0..1).
// COLOR:           rgb = subtle compression glint tint,
//                  a = glint strength (0..1).

uniform sampler2D screen_texture : hint_screen_texture, filter_linear_mipmap;
uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform float sun_energy_ref = 1.4;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform bool use_baked_atlas = false;

#include "volumetric_cloud_overlay.gdshaderinc"

varying vec4 v_custom;
varying vec4 v_color;
varying vec3 v_world_nrm;
varying float v_radius_m;

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_color = COLOR;
	v_radius_m = max(length(MODEL_MATRIX[0].xyz), 0.5);
	v_world_nrm = normalize(mat3(MODEL_MATRIX) * NORMAL);
}

void fragment() {
	float opacity = v_custom.a;
	if (opacity <= 0.002) {
		discard;
	}

	// Reverse-Z depth check: reject pixels closer than the shockwave shell surface
	// (protects foreground cockpit struts, wings, and nearby aircraft).
	float frag_depth = -VERTEX.z;
	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	float scene_depth = 1e9;
	if (scene_raw > 1e-4) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		if (abs(scene_view.w) > 1e-6) {
			float sd = -scene_view.z / scene_view.w;
			if (sd > 0.0) {
				scene_depth = sd;
			}
		}
	}
	if (scene_depth <= frag_depth + 0.08) {
		discard;
	}

	float eps = clamp(v_custom.g > 0.005 ? v_custom.g : 0.14, 0.04, 0.38);
	float peak_px = clamp(v_custom.b > 0.01 ? v_custom.b : 10.0, 0.0, 26.0);
	float glint_k = v_color.a;

	// Viewing grazing factor maps cleanly to normalized shell impact parameter s = sin(theta).
	float cos_inc = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float s = sqrt(max(0.0, 1.0 - cos_inc * cos_inc));
	float u_shell = max(1.0 - s, 0.0) / eps;

	// Friedlander N-wave: positive outward compression crest + trailing rarefaction band.
	float outer_taper = smoothstep(0.0, 0.18, u_shell);
	float comp_crest = outer_taper * exp(-pow((u_shell - 0.28) / 0.38, 2.0));
	float rare_trough = smoothstep(0.65, 1.15, u_shell)
		* (1.0 - smoothstep(1.35, 2.45, u_shell))
		* 0.36;
	float n_wave = comp_crest - rare_trough;

	// Soft ground/target intersection fade so the dome terminates cleanly on hills/structures.
	float thick_m = max(v_radius_m * eps, 1.5);
	float ground_fade = smoothstep(0.0, max(thick_m * 0.9, 4.0), scene_depth - frag_depth);
	float env = opacity * ground_fade;
	if (env <= 0.003) {
		discard;
	}

	// Screen-space radial deflection along view-space normal XY (respecting Vulkan projection Y sign).
	vec3 n_view = normalize(NORMAL);
	float y_sign = (INV_PROJECTION_MATRIX[1][1] < 0.0) ? -1.0 : 1.0;
	vec2 radial_xy = vec2(n_view.x, n_view.y * y_sign);
	float rxy_len = length(radial_xy);
	vec2 dir_uv = rxy_len > 1e-4 ? (radial_xy / rxy_len) : vec2(0.0);

	vec2 inv_vp = 1.0 / max(VIEWPORT_SIZE, vec2(1.0));
	vec2 offset_uv = dir_uv * (n_wave * peak_px * env) * inv_vp;
	vec2 sample_uv = clamp(SCREEN_UV + offset_uv, inv_vp, vec2(1.0) - inv_vp);

	// Foreground bleed guard: do not pull closer foreground objects into the refracted rim.
	float samp_raw = texture(depth_texture, sample_uv).r;
	if (samp_raw > 1e-4) {
		vec3 s_ndc = vec3(sample_uv * 2.0 - 1.0, samp_raw);
		vec4 s_view = INV_PROJECTION_MATRIX * vec4(s_ndc, 1.0);
		if (abs(s_view.w) > 1e-6) {
			float samp_depth = -s_view.z / s_view.w;
			if (samp_depth > 0.0 && samp_depth < frag_depth - 0.35) {
				sample_uv = SCREEN_UV;
			}
		}
	}

	vec3 refracted = texture(screen_texture, sample_uv).rgb;

	// Subtle crisp air-density specular edge glint along the Mach compression front.
	float sun_ratio = clamp(sun_energy / max(sun_energy_ref, 0.05), 0.04, 2.5);
	vec3 sun_n = normalize(sun_dir);
	float fresnel = pow(clamp(1.0 - cos_inc, 0.0, 1.0), 2.6);
	float sun_graze = 0.30 + 0.70 * pow(clamp(dot(normalize(v_world_nrm), sun_n) * 0.5 + 0.5, 0.0, 1.0), 2.0);
	float glint = comp_crest * fresnel * sun_graze * env * glint_k;
	vec3 glint_tint = mix(mix(sky_horizon, vec3(0.95, 0.97, 1.0), 0.72), sun_color * v_color.rgb, 0.50);

	vec3 final_col = refracted + glint_tint * min(glint, 0.42) * (0.14 + 0.24 * sun_ratio);
	apply_volumetric_cloud_overlay_unshaded(SCREEN_UV, final_col);

	float vis = clamp(max(abs(n_wave) * 1.15, glint * 2.4) * env, 0.0, 0.96);
	if (vis <= 0.004) {
		discard;
	}
	ALBEDO = final_col;
	ALPHA = vis;
}
