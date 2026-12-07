shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

// Spitfire LF Mk IX Merlin 66 start-up exhaust smoke puff (opt-in, single draw call).
// Streams wispy, slipstream-elongated blue-grey oil-smoke wisps aft from the two
// exhaust banks over ~3.5 s on engine start, then hides completely (0.000 ms steady-state).

uniform float smoke_age : hint_range(0.0, 1.0) = 1.0;

varying float v_seed;
varying float v_puff_alpha;

float hash21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float vnoise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

void vertex() {
	// VERTEX holds stub mouth anchor; NORMAL holds unit quad corner offset;
	// COLOR.r = per-stub seed (0..1), COLOR.g = side (0 = port, 1 = starboard).
	v_seed = COLOR.r;
	float side = COLOR.g * 2.0 - 1.0;

	// Staggered cylinder cough so puffs merge into one organic slipstream trail
	float local_age = clamp((smoke_age - v_seed * 0.14) / max(0.01, 1.0 - v_seed * 0.14), 0.0, 1.0);

	// Swept aft (+Z) in propwash, fanning gently outward & slightly upward
	float drift_z = 0.25 + local_age * (2.60 + 0.85 * v_seed);
	float drift_x = side * (0.12 + 0.42 * pow(local_age, 0.78));
	float drift_y = -0.02 + 0.16 * pow(local_age, 0.90) + 0.06 * sin(local_age * 4.5 + v_seed * 6.28);

	// Stretch strongly along the slipstream (+Z) so overlapping puffs form a wispy plume,
	// never separate round balls!
	float r_cross = mix(0.10, 0.42 + 0.14 * v_seed, pow(local_age, 0.62));
	float r_long = r_cross * mix(2.1, 3.0, local_age);
	vec3 offset = vec3(NORMAL.x * r_cross, NORMAL.y * r_cross, NORMAL.z * r_long);
	VERTEX = VERTEX + vec3(drift_x, drift_y, drift_z) + offset;

	float fade_in = smoothstep(0.0, 0.10, local_age);
	float fade_out = smoothstep(1.0, 0.22, local_age);
	v_puff_alpha = fade_in * fade_out;
}

void fragment() {
	vec2 centered = UV * 2.0 - 1.0;
	// Soft elliptical falloff with domain-warped FBM wisps (zero hard circular boundary)
	float w1 = vnoise2(UV * 3.8 + vec2(v_seed * 13.7, smoke_age * 1.6));
	float w2 = vnoise2(UV * 8.2 + vec2(-smoke_age * 2.2, v_seed * 7.3) + vec2(w1 * 0.7));
	float w3 = vnoise2(UV * 16.0 + vec2(v_seed * 5.1, smoke_age * 3.1));
	float fbm = w1 * 0.52 + w2 * 0.33 + w3 * 0.15;

	float dist = length(centered + (vec2(w1, w2) - 0.5) * 0.45);
	float radial = pow(smoothstep(0.95, 0.05, dist), 1.75);
	float wisp = radial * smoothstep(0.22, 0.85, fbm);

	// Realistic translucent blue-grey Merlin cold-start oil smoke
	vec3 smoke_col = mix(vec3(0.30, 0.34, 0.40), vec3(0.50, 0.54, 0.59), fbm);
	ALBEDO = smoke_col;
	ROUGHNESS = 0.96;
	METALLIC = 0.0;
	ALPHA = clamp(wisp * v_puff_alpha * 0.32, 0.0, 0.38);
}
