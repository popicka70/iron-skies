shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, shadows_disabled, skip_vertex_transform;

// Translucent daylight/twilight pyrotechnic smoke ribbon behind burning tracers (Protected, ADR-0015).
// UV.x: 0 = head, 1 = dispersed tail; UV.y: 0..1 across ribbon width.

varying vec4 v_custom;

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	vec4 mv_pos = MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	float dist = max(1.0, -mv_pos.z);
	float px_expand = clamp(dist * 0.0045, 0.08, 1.40);
	vec3 seg_dir = normalize(mat3(MODELVIEW_MATRIX) * vec3(0.0, 0.0, 1.0));
	vec3 view_dir = normalize(-mv_pos.xyz);
	vec3 seg_screen = seg_dir - view_dir * dot(seg_dir, view_dir);
	float foreshorten = length(seg_screen);
	vec3 along_dir = foreshorten > 1e-4 ? (seg_screen / foreshorten) : vec3(0.0, 1.0, 0.0);
	vec3 right_dir = normalize(cross(along_dir, view_dir));
	float axial_pad = px_expand * mix(1.40, 0.20, smoothstep(0.0, 0.35, foreshorten));
	mv_pos.xyz += along_dir * ((UV.x - 0.5) * 2.0 * axial_pad);
	mv_pos.xyz += right_dir * ((UV.y - 0.5) * 2.0 * px_expand);
	VERTEX = mv_pos.xyz;
}

void fragment() {
	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;
	float edge = smoothstep(1.0, 0.12, across);
	float tail_dissolve = smoothstep(1.0, 0.06, along) * smoothstep(0.0, 0.04, along);
	float puff = 0.80 + 0.20 * sin(along * 18.0 + v_custom.b * 6.2831853);
	float alpha = clamp(edge * tail_dissolve * puff * v_custom.a, 0.0, 0.48);
	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = vec3(0.84, 0.82, 0.78);
	ALPHA = alpha;
}
