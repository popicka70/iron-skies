shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spitfire LF Mk IX volumetric combat/damage plume shader (Protected, ADR-0015).
// Handles sunlit pressurized white glycol steam, black oil smoke, pale gun-bay cordite
// wisps, and flickering engine fire in one pooled MultiMesh draw call.
// INSTANCE_CUSTOM: r = normalised age (0..1), g = kind (0=glycol, 1=oil, 2=cordite, 3=fire),
//                  b = per-puff seed (0..1), a = opacity scale (0..1).

uniform vec3 sun_dir = vec3(0.4, 0.7, 0.5);

varying vec4 v_custom;
varying vec2 v_rot_uv;
varying float v_sun_shade;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	// Camera-facing spherical billboard preserving instance uniform scale.
	float scale = length(MODEL_MATRIX[0].xyz);
	vec3 world_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
	vec3 cam_up = INV_VIEW_MATRIX[1].xyz;

	float angle = (v_custom.b * 6.28318) + v_custom.r * mix(1.4, -1.4, step(0.5, v_custom.b));
	float ca = cos(angle);
	float sa = sin(angle);
	vec2 local = VERTEX.xy;
	vec2 rot_local = vec2(local.x * ca - local.y * sa, local.x * sa + local.y * ca);
	vec3 bill_world = world_pos + (cam_right * rot_local.x + cam_up * rot_local.y) * scale;
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(bill_world, 1.0);

	v_rot_uv = UV;
	// Soft directional top/side sunlit shading across the puff billboard.
	vec3 pseudo_nrm = normalize(cam_right * (UV.x - 0.5) * 1.4 + cam_up * (UV.y - 0.5) * 1.4 + INV_VIEW_MATRIX[2].xyz * 0.65);
	v_sun_shade = clamp(dot(pseudo_nrm, normalize(sun_dir)) * 0.5 + 0.5, 0.0, 1.0);
}

void fragment() {
	float age = clamp(v_custom.r, 0.0, 1.0);
	float kind = v_custom.g;
	float seed = v_custom.b * 23.7;
	float op_scale = v_custom.a;

	if (op_scale <= 0.002) {
		discard;
	}

	vec2 p = (v_rot_uv - vec2(0.5)) * 2.0;
	float r = length(p);
	if (r >= 1.0) {
		discard;
	}

	// Two-octave soft turbulent cloud noise to break up circular silhouette completely.
	vec2 nuv = v_rot_uv * 3.4 + vec2(seed, seed * 0.63 + age * 1.1);
	float n = vnoise(nuv) * 0.65 + vnoise(nuv * 2.25 + vec2(3.1, -1.7)) * 0.35;

	float edge = mix(0.68, 0.96, n);
	float body = smoothstep(edge, 0.14, r);
	float life_env = smoothstep(0.0, 0.04, age) * smoothstep(1.0, 0.20, age);

	vec3 col;
	float alpha;

	if (kind < 0.5) {
		// 0: Pressurized Merlin 66 white ethylene-glycol radiator steam plume.
		vec3 lit = vec3(0.95, 0.96, 0.98);
		vec3 shadow = vec3(0.62, 0.67, 0.74);
		col = mix(shadow, lit, smoothstep(0.15, 0.85, v_sun_shade * 0.75 + n * 0.35));
		alpha = body * life_env * op_scale * 0.68;
	} else if (kind < 1.5) {
		// 1: Thick dark engine oil smoke.
		vec3 lit = vec3(0.16, 0.15, 0.14);
		vec3 shadow = vec3(0.035, 0.035, 0.038);
		col = mix(shadow, lit, v_sun_shade * 0.65 + n * 0.25);
		alpha = body * life_env * op_scale * 0.78;
	} else if (kind < 2.5) {
		// 2: Sunlit pale grey-white cordite gun-bay / muzzle smoke (op_scale already calibrated
		// per archetype & day/night by MuzzleFlashVisualModel.EvaluateCorditePuff — no double attenuation).
		vec3 lit = vec3(0.86, 0.88, 0.90);
		vec3 shadow = vec3(0.54, 0.56, 0.60);
		col = mix(shadow, lit, v_sun_shade * 0.72 + n * 0.25);
		alpha = body * life_env * op_scale * 0.84;
	} else {
		// 3: Flickering engine cowling fire tongue (hot white-yellow -> fiery orange -> crimson).
		float hot = smoothstep(0.72, 0.08, r + (0.5 - n) * 0.35) * (1.0 - age * 0.65);
		vec3 outer_fire = vec3(1.15, 0.22, 0.03);
		vec3 mid_fire = vec3(1.85, 0.78, 0.12);
		vec3 core_fire = vec3(2.25, 1.85, 0.95);
		col = mix(outer_fire, mid_fire, smoothstep(0.12, 0.58, hot));
		col = mix(col, core_fire, smoothstep(0.62, 0.92, hot));
		alpha = smoothstep(0.88, 0.18, r + (0.5 - n) * 0.28) * (1.0 - smoothstep(0.55, 1.0, age)) * op_scale * 0.92;
	}

	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.95);
}
