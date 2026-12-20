shader_type spatial;
render_mode blend_mix, depth_draw_never, depth_test_disabled, cull_front, unshaded, shadows_disabled;

// Spec 0057 Layer 6a: Surface-aware depth-projected BoxMesh bomb craters & runway spall marks.
// Project-original shader (LICENSE-ASSETS.md).
// INSTANCE_CUSTOM: r = style (1 = SoilPit, 2 = SandBowl, 3 = SnowPit, 4 = ConcreteSpall),
//                  g = seed (0..1),
//                  b = depth/rim intensity (0..1),
//                  a = opacity (0..1).

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);

#include "volumetric_cloud_overlay.gdshaderinc"

varying vec4 v_custom;
varying vec3 v_tangent_x;
varying vec3 v_tangent_y;
varying vec3 v_up;
varying mat4 v_inv_model;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 37.91);
	return fract(p.x * p.y);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
		f.y);
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_inv_model = inverse(MODEL_MATRIX);
	v_tangent_x = normalize(MODEL_MATRIX[0].xyz);
	v_up = normalize(MODEL_MATRIX[1].xyz);
	v_tangent_y = normalize(MODEL_MATRIX[2].xyz);
}

void fragment() {
	float style = v_custom.r;
	float seed = v_custom.g;
	float depth_k = clamp(v_custom.b, 0.3, 1.0);
	float op = v_custom.a;
	if (style < 0.5 || op <= 0.002) {
		discard;
	}

	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw <= 1e-4) {
		discard;
	}
	vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
	vec4 view_pos = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
	if (abs(view_pos.w) <= 1e-6) {
		discard;
	}
	view_pos.xyz /= view_pos.w;
	vec4 world_pos = INV_VIEW_MATRIX * vec4(view_pos.xyz, 1.0);
	vec3 local_p = (v_inv_model * world_pos).xyz;
	if (abs(local_p.x) > 0.5 || abs(local_p.y) > 0.5 || abs(local_p.z) > 0.5) {
		discard;
	}
	vec2 p = vec2(local_p.x, local_p.z) * 2.0;
	float y_fade = 1.0 - smoothstep(0.32, 0.50, abs(local_p.y));
	float ang = atan(p.y, p.x);
	float r_raw = length(p);
	if (r_raw >= 1.0) {
		discard;
	}

	// Organic asymmetric rim perturbation & radial ejecta rays.
	float ray_n = vnoise(vec2(ang * 3.5 + seed * 17.3, r_raw * 2.8 + seed * 9.1));
	float grit_n = vnoise(p * 11.5 + vec2(seed * 31.7, -seed * 13.3));
	float ray_streak = vnoise(vec2(ang * 7.64 + seed * 23.1, 1.5));
	float r = r_raw + (ray_n - 0.5) * 0.14;

	float pit_mask = 1.0 - smoothstep(0.18, 0.56, r);
	float rim_mask = smoothstep(0.40, 0.62, r) * (1.0 - smoothstep(0.68, 0.94, r));
	float apron_mask = (1.0 - smoothstep(0.55, 0.99, r_raw - ray_streak * 0.16)) * (0.45 + 0.55 * ray_streak);

	// Analytical concave pit + raised berm normal for directional sun shading.
	vec2 dir2 = r_raw > 1e-4 ? p / r_raw : vec2(0.0);
	float slope = 0.0;
	if (r < 0.55) {
		slope = -sin(r / 0.55 * 1.5708) * 0.78 * depth_k;
	} else if (r < 0.85) {
		slope = sin((r - 0.55) / 0.30 * 3.14159) * 0.52 * depth_k;
	}
	vec3 n_world = normalize(v_up + (v_tangent_x * dir2.x + v_tangent_y * dir2.y) * slope);
	vec3 sun_n = normalize(sun_dir);
	float ndl = clamp(dot(n_world, sun_n), 0.0, 1.0);
	vec3 light = sun_color * clamp(sun_energy / 1.4, 0.03, 1.15) * (0.28 + 0.72 * ndl)
		+ mix(sky_horizon, sky_top, 0.35) * 0.26 * mix(0.12, 1.0, smoothstep(0.0, 0.28, sun_energy));

	vec3 pit_col;
	vec3 rim_col;
	vec3 apron_col;
	float base_alpha;

	if (style < 1.5) {
		// 1: Soil / Grass deep excavated earth pit with raised brown berm.
		pit_col = mix(vec3(0.032, 0.025, 0.018), vec3(0.072, 0.056, 0.040), grit_n);
		rim_col = mix(vec3(0.115, 0.088, 0.058), vec3(0.20, 0.155, 0.105), grit_n);
		apron_col = mix(vec3(0.095, 0.078, 0.054), vec3(0.06, 0.05, 0.038), ray_streak);
		base_alpha = max(pit_mask * 0.94, max(rim_mask * 0.84, apron_mask * 0.42));
	} else if (style < 2.5) {
		// 2: Dry sand shallow ochre-tan bowl.
		pit_col = mix(vec3(0.20, 0.155, 0.095), vec3(0.32, 0.25, 0.155), grit_n);
		rim_col = mix(vec3(0.45, 0.36, 0.22), vec3(0.58, 0.46, 0.28), grit_n);
		apron_col = vec3(0.40, 0.32, 0.20);
		base_alpha = max(pit_mask * 0.86, max(rim_mask * 0.72, apron_mask * 0.35));
	} else if (style < 3.5) {
		// 3: Snow dark exposed earth core ringed by dirty grey displaced snow.
		pit_col = mix(vec3(0.042, 0.038, 0.035), vec3(0.095, 0.082, 0.068), grit_n);
		rim_col = mix(vec3(0.34, 0.35, 0.37), vec3(0.55, 0.57, 0.60), grit_n);
		apron_col = vec3(0.26, 0.27, 0.29);
		base_alpha = max(pit_mask * 0.94, max(rim_mask * 0.82, apron_mask * 0.44));
	} else {
		// 4: Concrete/tarmac compact pale-grey spall star with radial soot rays.
		float spall = 1.0 - smoothstep(0.08, 0.58, r_raw + (grit_n - 0.5) * 0.18);
		pit_col = mix(vec3(0.11, 0.11, 0.105), vec3(0.24, 0.235, 0.225), grit_n);
		rim_col = vec3(0.36, 0.355, 0.34);
		apron_col = vec3(0.055, 0.052, 0.050);
		base_alpha = max(spall * 0.88, apron_mask * 0.48 * (1.0 - smoothstep(0.2, 0.95, r_raw)));
	}

	vec3 albedo = mix(apron_col, rim_col, clamp(rim_mask * 1.25, 0.0, 1.0));
	albedo = mix(albedo, pit_col, clamp(pit_mask * 1.15, 0.0, 1.0));
	float alpha = base_alpha * op * y_fade;
	if (alpha <= 0.006) {
		discard;
	}
	ALBEDO = albedo * light;
	apply_volumetric_cloud_overlay_unshaded(SCREEN_UV, ALBEDO);
	ALPHA = clamp(alpha, 0.0, 0.94);
}
