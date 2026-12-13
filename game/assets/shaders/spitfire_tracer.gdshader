shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled, skip_vertex_transform;

// Spitfire LF Mk IX & fleet RAF/Luftwaffe/USAAF tracer streak shader (Protected, ADR-0015).
// Single batched MultiMesh draw call with view-space screen-space minimum pixel floor for daylight contrast.
// UV.x: 0 = luminous bullet head, 1 = trailing tail fade.
// UV.y: 0..1 across streak width (0.5 = centreline).
// INSTANCE_CUSTOM: r = kind (0 = cannon warm yellow-white, 1 = MG crimson-orange),
//                  g = projectile age (seconds),
//                  b = optional per-round phase offset (0..1),
//                  a = opacity multiplier (0..1, 1.0 for active ballistic rounds).

uniform float night_boost = 1.0;

varying vec4 v_custom;

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	vec4 mv_pos = MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	float dist = max(1.0, -mv_pos.z);
	// True view-space perpendicular expansion so daylight fighter & bomber tracers stay crisp at 100-1000 m.
	float px_expand = clamp(dist * 0.0028, 0.0, 0.45);
	vec3 seg_dir = normalize(mat3(MODELVIEW_MATRIX) * vec3(0.0, 0.0, 1.0));
	vec3 view_dir = normalize(-mv_pos.xyz);
	vec3 side = cross(seg_dir, view_dir);
	float side_len = length(side);
	vec3 expand_dir = side_len > 1e-4 ? (side / side_len) : vec3(1.0, 0.0, 0.0);
	mv_pos.xyz += expand_dir * ((UV.y - 0.5) * 2.0 * px_expand);
	VERTEX = mv_pos.xyz;
}

void fragment() {
	float is_mg = v_custom.r;
	float age = v_custom.g;
	float phase = v_custom.b;
	float op_mult = v_custom.a;

	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;

	// Taper width smoothly from bright head to wispy incandescent tail.
	float half_w = mix(1.0, 0.28, along);
	float radial = smoothstep(half_w, 0.0, across);
	float core = smoothstep(half_w * 0.50, 0.0, across) * smoothstep(0.82, 0.0, along);

	float tail_fade = smoothstep(1.0, 0.02, along) * smoothstep(0.0, 0.015, along);
	float spark = 0.88 + 0.12 * sin(along * 28.0 + phase * 6.2831853 + age * 85.0);

	// 20 mm / 30 mm cannon HEI-T / AP-T: high-luminance white-yellow-gold;
	// MG (.303 / .50 / MG 131): vivid crimson-orange with incandescent core for sunlit sky contrast.
	vec3 halo_col = mix(vec3(2.15, 1.45, 0.35), vec3(2.20, 0.48, 0.10), is_mg);
	vec3 core_col = mix(vec3(4.10, 3.85, 2.85), vec3(4.00, 2.35, 0.90), is_mg);

	float burnout = 1.0 - smoothstep(2.6, 3.8, age);
	float alpha = clamp(pow(radial, 0.70) * tail_fade * spark * burnout * op_mult, 0.0, 0.98);
	if (alpha <= 0.005) {
		discard;
	}
	vec3 col = mix(halo_col, core_col, core);
	ALBEDO = col * night_boost;
	ALPHA = alpha;
}
