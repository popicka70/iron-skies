shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Fleet-wide showcase exhaust plume shader (single batched draw call per aircraft;
// defaults preserve spitfire-mk9 Merlin 66 100% bit-identically).
//   1. Subtle refractive heat shimmer distorting background/airframe behind the stubs/nozzles.
//   2. Dusk/dawn/night combustion flame tongues (piston inline/radial) or axial turbine glow (jets).
// Driven by cached StringName uniforms from AircraftVisual (zero per-frame allocation).

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform float power_norm : hint_range(0.0, 1.0) = 0.4;
uniform float dusk_factor : hint_range(0.0, 1.0) = 0.0;
uniform float exhaust_time = 0.0;
uniform vec3 flame_core_color = vec3(0.48, 0.58, 1.45);
uniform vec3 flame_tip_color = vec3(0.76, 0.38, 1.05);
uniform float flame_intensity : hint_range(0.0, 2.0) = 1.0;
uniform float shimmer_intensity : hint_range(0.0, 2.5) = 1.0;
uniform float jet_mode : hint_range(0.0, 1.0) = 0.0;
uniform vec4 engine_powers = vec4(-1.0, -1.0, -1.0, -1.0);

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

void fragment() {
	// UV.x: 0 = stub/nozzle mouth, 1 = downstream tail
	// UV.y: 0..1 across plume width (0.5 = centreline)
	// COLOR.r: per-stub phase seed (0..1), COLOR.b: normalized engine index (0, 1/3, 2/3, 1)
	float p = power_norm;
	if (engine_powers.x >= 0.0) {
		int eng_idx = clamp(int(floor(COLOR.b * 3.0 + 0.5)), 0, 3);
		p = engine_powers[eng_idx];
		if (p <= 0.001) {
			discard;
		}
	}

	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;
	float seed = COLOR.r * 19.37;

	// Fast high-velocity turbulent exhaust stream scrolling aft
	float flow_speed = mix(mix(10.0, 26.0, p), mix(18.0, 42.0, p), jet_mode);
	vec2 flow_uv = vec2(along * mix(7.5, 5.5, jet_mode) - exhaust_time * flow_speed + seed, (UV.y - 0.5) * 3.8 + seed * 0.7);
	float n1 = vnoise2(flow_uv);
	float n2 = vnoise2(flow_uv * 2.3 + vec2(-exhaust_time * flow_speed * 0.6, 1.7));
	float turb = n1 * 0.65 + n2 * 0.35;

	// Smooth plume envelope (soft tapered mouth -> widening downstream shimmer -> clean fade)
	float radial_mask = smoothstep(1.0, 0.12, across);
	float axial_shimmer = smoothstep(0.0, 0.08, along) * smoothstep(1.0, 0.18, along);
	float shimmer_mask = radial_mask * axial_shimmer * (0.35 + 0.65 * p);

	// 1. Subtle refractive heat distortion of the background behind the exhaust stream
	vec2 refract_dir = vec2(n1 - 0.5, n2 - 0.5);
	float refract_amp = 0.0028 * shimmer_intensity * shimmer_mask * (0.45 + 0.55 * p);
	vec2 sample_uv = clamp(SCREEN_UV + refract_dir * refract_amp, vec2(0.001), vec2(0.999));
	vec3 refracted = texture(screen_tex, sample_uv).rgb;

	// Very faint translucent warm-grey exhaust haze tint on shimmer
	vec3 haze_col = mix(refracted, refracted * vec3(1.02, 1.01, 0.99) + vec3(0.015, 0.014, 0.012), 0.16 * shimmer_intensity * shimmer_mask);

	// 2. Combustion flame tongue (piston) or axial turbine exhaust glow (turbojet)
	float flame_vis;
	vec3 flame_col;
	if (jet_mode < 0.5) {
		float flame_len = mix(0.22, 0.52, p) * (0.82 + 0.34 * turb);
		float flame_axial = smoothstep(0.0, 0.035, along) * smoothstep(flame_len, 0.04, along);
		float flame_rad = smoothstep(0.68, 0.06, across * (0.85 + along * 0.9));
		// Per-stub combustion pulse flicker (cylinder firing strokes)
		float flicker = 0.72 + 0.28 * sin(exhaust_time * 52.0 + seed * 6.283 + n1 * 4.0);
		flame_vis = flame_axial * flame_rad * dusk_factor * (0.28 + 0.72 * p) * flicker * flame_intensity;
		flame_col = mix(flame_core_color, flame_tip_color, smoothstep(0.05, flame_len * 0.85, along));
	} else {
		// Axial Jumo 004 turbojet: smooth orange-blue turbine throat & tailcone glow at dusk/night
		float glow_len = mix(0.28, 0.64, p) * (0.88 + 0.22 * turb);
		float glow_axial = smoothstep(0.0, 0.035, along) * smoothstep(glow_len, 0.02, along);
		float glow_rad = smoothstep(0.78, 0.08, across * (0.78 + along * 0.65));
		float jet_flutter = 0.88 + 0.12 * turb;
		float night_boost = mix(0.12 * p * p, 1.0, dusk_factor);
		flame_vis = glow_axial * glow_rad * night_boost * (0.40 + 0.60 * p) * jet_flutter * flame_intensity;
		flame_col = mix(flame_core_color, flame_tip_color, smoothstep(0.03, glow_len * 0.68, along));
	}

	// Composite flame/glow onto refracted shimmer background (single draw call)
	vec3 final_col = haze_col + flame_col * (flame_vis * 0.88);
	float alpha = clamp(max(shimmer_mask * 0.72 * min(shimmer_intensity, 1.25), flame_vis * 0.85), 0.0, 0.92);

	ALBEDO = final_col;
	ALPHA = alpha;
}
