shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled, skip_vertex_transform;

// Calibrated caliber-proportional single-ribbon tracer shader (Protected, ADR-0015 / ADR-0045 / Spec 0093).
// Mesh: single camera-facing unit quad (VERTEX.x in [-0.5, +0.5] across, VERTEX.z in [-0.5, +0.5] head->tail).
// UV.x: 0 = head, 1 = tail; UV.y: 0..1 across width.
// MODEL_MATRIX[0] length = caliber-scaled world core width (m); MODEL_MATRIX[2] length = streak length (m).
// COLOR: rgb = pyrotechnic halo chromaticity (linear), a = intensity envelope (ignition/burnout).
// INSTANCE_CUSTOM: r = caliber-scaled px_min floor, g = single-applied HDR emissive mult,
//                  b = halo radius mult, a = packed phase + flicker time.

varying vec4 v_color;
varying vec4 v_custom;
varying float v_foreshorten;
varying float v_core_frac;

void vertex() {
	v_color = COLOR;
	v_custom = INSTANCE_CUSTOM;

	float world_width = max(0.005, length(MODEL_MATRIX[0].xyz));
	float seg_len = max(0.02, length(MODEL_MATRIX[2].xyz));

	vec3 center_view = (MODELVIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 seg_dir_view = normalize(mat3(MODELVIEW_MATRIX) * vec3(0.0, 0.0, 1.0));
	vec3 end_view = center_view + seg_dir_view * (VERTEX.z * seg_len);

	vec3 view_dir = normalize(-end_view);
	vec3 seg_screen = seg_dir_view - view_dir * dot(seg_dir_view, view_dir);
	float foreshorten = length(seg_screen);
	v_foreshorten = foreshorten;

	vec3 along_dir = foreshorten > 1e-4 ? (seg_screen / foreshorten) : vec3(0.0, 1.0, 0.0);
	vec3 right_dir = normalize(cross(along_dir, view_dir));

	// True viewport-normalized screen-space floor: max(w_world, px_min * w_clip / VIEWPORT_SIZE.y).
	vec4 clip_pos = PROJECTION_MATRIX * vec4(end_view, 1.0);
	float w_clip = max(0.05, clip_pos.w);
	float proj_y = max(0.25, abs(PROJECTION_MATRIX[1][1]));
	float meters_per_px = (2.0 * w_clip) / (proj_y * max(1.0, VIEWPORT_SIZE.y));

	float px_min = max(0.5, INSTANCE_CUSTOM.r);
	float halo_mult = clamp(INSTANCE_CUSTOM.b, 0.5, 3.2);
	float core_width = max(world_width, px_min * meters_per_px);
	// Ribbon spans both core and optical halo envelope proportionally to caliber.
	float ribbon_width = core_width * (1.0 + 0.55 * halo_mult);
	v_core_frac = clamp(core_width / max(0.001, ribbon_width), 0.16, 0.72);

	// Axial end-on capsule floor prevents zero-height horizontal slit collapse from cockpit view.
	float axial_pad = ribbon_width * mix(0.95, 0.12, smoothstep(0.0, 0.35, foreshorten));
	vec3 final_view = end_view
		+ along_dir * ((UV.x - 0.5) * 2.0 * axial_pad)
		+ right_dir * (VERTEX.x * ribbon_width);

	VERTEX = final_view;
}

void fragment() {
	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;
	float end_on = 1.0 - smoothstep(0.0, 0.28, v_foreshorten);

	float hdr_mult = max(0.05, v_custom.g);
	float phase = v_custom.a;

	// Tapered luminous streak: crisp incandescent core at head tapering smoothly down the tail.
	float half_w = mix(1.0, 0.26, along);
	float radial = smoothstep(half_w, 0.0, across);
	float core_w = half_w * v_core_frac;
	float core = smoothstep(core_w, 0.0, across) * smoothstep(0.84, 0.0, along);

	float tail_fade = smoothstep(1.0, mix(0.02, 0.14, end_on), along)
		* smoothstep(0.0, mix(0.015, 0.14, end_on), along);
	float spark = 0.92 + 0.08 * sin(along * 26.0 + phase * 6.2831853);

	float alpha = clamp(pow(radial, 0.85) * tail_fade * spark * v_color.a, 0.0, 0.98);
	if (alpha <= 0.004) {
		discard;
	}

	// Single-applied HDR scaling (night_boost already baked into hdr_mult on CPU).
	// Low-HDR Glimmspur (< 0.65) stays muted ember-amber with zero blinding white core.
	float white_hot_allow = smoothstep(0.55, 1.15, hdr_mult);
	vec3 halo_col = v_color.rgb * (0.95 * hdr_mult);
	vec3 hot_tint = mix(v_color.rgb * 1.15, v_color.rgb * 0.55 + vec3(0.48, 0.45, 0.38), white_hot_allow);
	vec3 core_col = hot_tint * (1.42 * hdr_mult);

	ALBEDO = mix(halo_col, core_col, core);
	ALPHA = alpha;
}
