shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spitfire LF Mk IX wing-gun muzzle flash shader (Protected, ADR-0015).
// Single batched MultiMesh draw call for all 6 C-wing gun muzzles (2x 20 mm Hispano + 4x Browning ports).
// Vertex COLOR.r: 0.0 = longitudinal gas cone (UV.x: 0 muzzle -> 1 tip, UV.y: 0..1 width),
//                 1.0 = transverse front muzzle star (UV: 0..1 centered at 0.5, 0.5).
// INSTANCE_CUSTOM: r = flash intensity (0..1), g = kind (0 = 20mm cannon, 1 = MG), b = shot phase (0..1).

varying vec4 v_custom;

void vertex() {
	v_custom = INSTANCE_CUSTOM;
}

void fragment() {
	float intensity = v_custom.r;
	if (intensity <= 0.002) {
		discard;
	}
	float is_mg = v_custom.g;
	float phase = v_custom.b * 6.28318;
	float is_star = COLOR.r;

	float mask = 0.0;
	float core = 0.0;

	if (is_star < 0.5) {
		float along = UV.x;
		float across = abs(UV.y - 0.5) * 2.0;
		float width_profile = mix(0.30, 1.0, smoothstep(0.0, 0.22, along)) * smoothstep(1.0, 0.06, along);
		float radial = smoothstep(max(0.05, width_profile), 0.0, across);
		float axial = smoothstep(0.0, 0.04, along) * smoothstep(1.0, 0.10, along);
		float flicker = 0.82 + 0.18 * sin(along * 18.0 + phase * 3.0 + UV.y * 9.0);
		mask = radial * axial * flicker;
		core = smoothstep(0.42, 0.0, across) * smoothstep(0.58, 0.02, along);
	} else {
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float r = length(p);
		float ang = atan(p.y, p.x) + phase;
		float petals = mix(5.0, 4.0, is_mg);
		float lobe = 0.52 + 0.48 * pow(max(0.0, cos(ang * petals)), 2.0);
		float rad = smoothstep(lobe, 0.04, r);
		mask = rad * 0.95;
		core = smoothstep(0.38, 0.0, r);
	}

	// Vivid daylight-legible propellant combustion: deep amber-orange rim -> fiery gold -> white-hot core.
	vec3 outer_col = mix(vec3(1.15, 0.36, 0.04), vec3(1.10, 0.28, 0.03), is_mg);
	vec3 mid_col = mix(vec3(1.65, 0.92, 0.18), vec3(1.55, 0.72, 0.14), is_mg);
	vec3 core_col = vec3(2.35, 2.15, 1.45);

	vec3 col = mix(outer_col, mid_col, smoothstep(0.12, 0.60, mask));
	col = mix(col, core_col, core);

	float alpha = clamp(pow(mask, 0.72) * intensity, 0.0, 0.96);
	if (alpha <= 0.005) {
		discard;
	}
	ALBEDO = col;
	ALPHA = alpha;
}
