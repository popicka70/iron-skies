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
varying float v_foreshorten;

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	vec4 mv_pos = MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	float dist = max(1.0, -mv_pos.z);
	// Screen-space minimum width + end-on axial capsule floor for cockpit daylight visibility.
	float px_expand = clamp(dist * 0.0038, 0.04, 1.15);
	vec3 seg_dir = normalize(mat3(MODELVIEW_MATRIX) * vec3(0.0, 0.0, 1.0));
	vec3 view_dir = normalize(-mv_pos.xyz);
	vec3 seg_screen = seg_dir - view_dir * dot(seg_dir, view_dir);
	float foreshorten = length(seg_screen);
	v_foreshorten = foreshorten;
	vec3 along_dir = foreshorten > 1e-4 ? (seg_screen / foreshorten) : vec3(0.0, 1.0, 0.0);
	vec3 right_dir = normalize(cross(along_dir, view_dir));
	float axial_pad = px_expand * mix(2.10, 0.35, smoothstep(0.0, 0.35, foreshorten));
	mv_pos.xyz += along_dir * ((UV.x - 0.5) * 2.0 * axial_pad);
	mv_pos.xyz += right_dir * ((UV.y - 0.5) * 2.0 * px_expand);
	VERTEX = mv_pos.xyz;
}

void fragment() {
	float is_mg = v_custom.r;
	float age = v_custom.g;
	float phase = v_custom.b;
	float op_mult = v_custom.a;

	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;
	float end_on = 1.0 - smoothstep(0.0, 0.25, v_foreshorten);

	// Taper width smoothly from bright head to wispy incandescent tail.
	float half_w = mix(1.0, 0.28, along);
	float radial = smoothstep(half_w, 0.0, across);
	float core = smoothstep(half_w * 0.50, 0.0, across) * smoothstep(0.82, 0.0, along);

	float tail_fade = smoothstep(1.0, mix(0.02, 0.12, end_on), along)
		* smoothstep(0.0, mix(0.015, 0.12, end_on), along);
	float spark = 0.88 + 0.12 * sin(along * 28.0 + phase * 6.2831853 + age * 85.0);

	// 20 mm / 30 mm cannon HEI-T / AP-T: high-luminance white-yellow-gold;
	// MG (.303 / .50 / MG 131): vivid crimson-orange with incandescent core for sunlit sky contrast.
	vec3 halo_col = mix(vec3(2.35, 1.55, 0.35), vec3(2.45, 0.48, 0.08), is_mg);
	vec3 core_col = mix(vec3(4.50, 4.20, 3.05), vec3(4.40, 2.40, 0.85), is_mg);

	float burnout = 1.0 - smoothstep(2.6, 3.8, age);
	float alpha = clamp(pow(radial, 0.70) * tail_fade * spark * burnout * op_mult, 0.0, 0.98);
	if (alpha <= 0.005) {
		discard;
	}
	vec3 col = mix(halo_col, core_col, core);
	ALBEDO = col * night_boost;
	ALPHA = alpha;
}
