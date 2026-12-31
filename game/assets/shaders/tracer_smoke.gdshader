shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled, skip_vertex_transform;

// Caliber-scaled sun-lit pyrotechnic smoke ribbon behind burning tracers (Protected, ADR-0015 / Spec 0093).
// Mesh: single camera-facing unit quad (VERTEX.x in [-0.5, +0.5] across, VERTEX.z in [-0.5, +0.5] head->tail).
// MODEL_MATRIX[0] length = caliber-scaled world smoke width (m); MODEL_MATRIX[2] length = trail length (m).
// INSTANCE_CUSTOM: r = caliber-scaled px_min floor, g = unused, b = phase seed, a = opacity scale.

uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform float night_factor = 0.0;

varying vec4 v_custom;
varying float v_sun_lit;

void vertex() {
	v_custom = INSTANCE_CUSTOM;

	float world_width = max(0.015, length(MODEL_MATRIX[0].xyz));
	float seg_len = max(0.05, length(MODEL_MATRIX[2].xyz));

	vec3 center_view = (MODELVIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 seg_dir_view = normalize(mat3(MODELVIEW_MATRIX) * vec3(0.0, 0.0, 1.0));
	vec3 end_view = center_view + seg_dir_view * (VERTEX.z * seg_len);

	vec3 view_dir = normalize(-end_view);
	vec3 seg_screen = seg_dir_view - view_dir * dot(seg_dir_view, view_dir);
	float foreshorten = length(seg_screen);
	vec3 along_dir = foreshorten > 1e-4 ? (seg_screen / foreshorten) : vec3(0.0, 1.0, 0.0);
	vec3 right_dir = normalize(cross(along_dir, view_dir));

	// 1080p-normalized screen-space floor matching tracer_streak.gdshader with gentle far taper.
	vec4 clip_pos = PROJECTION_MATRIX * vec4(end_view, 1.0);
	float w_clip = max(0.05, clip_pos.w);
	float proj_y = max(0.25, abs(PROJECTION_MATRIX[1][1]));
	float meters_per_px = (2.0 * w_clip) / (proj_y * max(1.0, VIEWPORT_SIZE.y));
	float ref_scale = max(1.0, VIEWPORT_SIZE.y / 1080.0);
	float dist_m = max(1.0, -end_view.z);
	float dist_taper = mix(1.0, 0.65, smoothstep(200.0, 900.0, dist_m));

	float px_min = max(0.6, INSTANCE_CUSTOM.r);
	// Ribbon expands gently as smoke disperses from head (UV.x = 0) to tail (UV.x = 1).
	float disperse = mix(0.85, 1.55, UV.x);
	float target_width = max(world_width * disperse, px_min * dist_taper * ref_scale * meters_per_px);

	float axial_pad = target_width * mix(0.75, 0.10, smoothstep(0.0, 0.35, foreshorten));
	VERTEX = end_view
		+ along_dir * ((UV.x - 0.5) * 2.0 * axial_pad)
		+ right_dir * (VERTEX.x * target_width);

	// Soft sun alignment across the ribbon width so daylight smoke reads sunlit rather than flat grey.
	vec3 right_world = normalize((INV_VIEW_MATRIX * vec4(right_dir, 0.0)).xyz);
	vec3 cam_fwd_world = normalize((INV_VIEW_MATRIX * vec4(0.0, 0.0, 1.0, 0.0)).xyz);
	vec3 pseudo_nrm = normalize(right_world * ((UV.y - 0.5) * 1.4) + cam_fwd_world * 0.75);
	v_sun_lit = clamp(dot(pseudo_nrm, normalize(sun_dir)) * 0.5 + 0.5, 0.0, 1.0);
}

void fragment() {
	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;
	float edge = smoothstep(1.0, 0.14, across);
	float tail_dissolve = smoothstep(1.0, 0.14, along) * smoothstep(0.0, 0.03, along);
	float puff = 0.80 + 0.20 * sin(along * 20.0 + v_custom.b * 6.2831853);

	float night = clamp(night_factor, 0.0, 1.0);
	float alpha = clamp(edge * tail_dissolve * puff * v_custom.a, 0.0, mix(0.48, 0.08, night));
	if (alpha <= 0.004) {
		discard;
	}

	// Sun-lit pyrotechnic smoke with a slightly denser shadowed underside so daylight trails
	// remain readable against both dark terrain/blue sky and bright pale horizon/clouds;
	// dim dark silhouette at night (never glowing grey at midnight).
	vec3 sun_term = sun_color * clamp(sun_energy / 1.4, 0.15, 1.10) * mix(1.0, 0.16, night);
	vec3 sky_term = sky_horizon * mix(0.44, 0.10, night);
	vec3 lit_col = vec3(0.84, 0.83, 0.80) * (sun_term * 0.74 + sky_term * 0.50);
	vec3 shadow_col = vec3(0.28, 0.31, 0.36) * (mix(0.50, 0.10, night) + sky_term * 0.58);
	float core_shade = mix(1.0, 0.82, smoothstep(0.65, 0.0, across) * (1.0 - night));
	ALBEDO = mix(shadow_col, lit_col, smoothstep(0.18, 0.85, v_sun_lit)) * core_shade;
	ALPHA = alpha;
}
