shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled, skip_vertex_transform;

// Calibrated multi-caliber tracer streak shader with view-space screen-space floor (Protected, ADR-0015).
// UV.x: 0 = head, 1 = tail; UV.y: 0..1 across width.
// COLOR: rgb = halo chromaticity, a = intensity scalar (after ignition/burnout/Glimmspur).

uniform float night_boost = 1.0;

varying vec4 v_color;
varying vec4 v_custom;

void vertex() {
	v_color = COLOR;
	v_custom = INSTANCE_CUSTOM;
	vec4 mv_pos = MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	float dist = max(1.0, -mv_pos.z);
	// True view-space perpendicular ribbon floor (~2.5+ px at 200-1000 m in daylight).
	float px_expand = clamp(dist * 0.0030, 0.0, 0.48);
	vec3 seg_dir = normalize(mat3(MODELVIEW_MATRIX) * vec3(0.0, 0.0, 1.0));
	vec3 view_dir = normalize(-mv_pos.xyz);
	vec3 side = cross(seg_dir, view_dir);
	float side_len = length(side);
	vec3 expand_dir = side_len > 1e-4 ? (side / side_len) : vec3(1.0, 0.0, 0.0);
	mv_pos.xyz += expand_dir * ((UV.y - 0.5) * 2.0 * px_expand);
	VERTEX = mv_pos.xyz;
}

void fragment() {
	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;

	float half_w = mix(1.0, 0.28, along);
	float radial = smoothstep(half_w, 0.0, across);
	float core = smoothstep(half_w * 0.48, 0.0, across) * smoothstep(0.82, 0.0, along);

	float tail_fade = smoothstep(1.0, 0.02, along) * smoothstep(0.0, 0.015, along);
	float spark = 0.90 + 0.10 * sin(along * 24.0 + v_custom.b * 6.2831853 + v_custom.g * 70.0);

	float alpha = clamp(pow(radial, 0.72) * tail_fade * spark * v_color.a, 0.0, 0.98);
	if (alpha <= 0.004) {
		discard;
	}

	vec3 halo_col = v_color.rgb * 1.25;
	vec3 core_col = halo_col * 1.65 + vec3(1.15, 1.10, 0.95);
	ALBEDO = mix(halo_col, core_col, core) * night_boost;
	ALPHA = alpha;
}
