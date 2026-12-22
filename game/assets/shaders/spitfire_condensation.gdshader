shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spitfire LF Mk IX seamless world-space volumetric trail ribbon shader (Protected, ADR-0015).
// Samples continuous 3D world-space multi-octave fBM so linked crossed-quad ribbon segments
// blend with zero UV seams and organic billowing cloud/vapour edges (never stiff rods or dots):
//   kind 0 = high-g wingtip vortex condensation filaments
//   kind 1 = high-altitude Schmidt-Appleman exhaust contrails
//   kind 2 = pressurized Merlin 66 white ethylene-glycol radiator steam stream
//   kind 3 = dark engine oil smoke stream
//   kind 4 = atomized fuel-leak vapor mist stream (pale translucent bluish-white)
// INSTANCE_CUSTOM: r = segment age along trail (0 fresh -> 1 old),
//                  g = kind (0=vortex, 1=contrail, 2=glycol, 3=oil smoke, 4=fuel vapor),
//                  b = segment age span (delta age across UV.x 0..1 for seamless per-pixel age),
//                  a = local intensity (0..1).

uniform vec3 sun_dir = vec3(0.4, 0.7, 0.5);

varying vec4 v_custom;
varying vec3 v_world_pos;
varying vec3 v_world_nrm;

float hash31(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	float nxy0 = mix(nx00, nx10, f.y);
	float nxy1 = mix(nx01, nx11, f.y);
	return mix(nxy0, nxy1, f.z);
}

float fbm3(vec3 p) {
	float v = 0.56 * vnoise3(p);
	v += 0.29 * vnoise3(p * 2.13 + vec3(7.3, -4.1, 2.9));
	v += 0.15 * vnoise3(p * 4.51 + vec3(-3.7, 6.2, -5.4));
	return v;
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_nrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	float base_age = clamp(v_custom.r, 0.0, 1.0);
	float kind = v_custom.g;
	float age_span = v_custom.b;
	float intensity = v_custom.a;

	if (intensity <= 0.002) {
		discard;
	}

	// Continuous per-pixel age across the segment (eliminates step jumps between segments).
	float age = clamp(base_age + (UV.x - 0.5) * age_span, 0.0, 1.0);
	float across_signed = (UV.y - 0.5) * 2.0;

	// Sunlit top vs cool sky-lit underside shading.
	float sun_dot = clamp(abs(dot(v_world_nrm, normalize(sun_dir))) * 0.45 + 0.55, 0.0, 1.0);
	float up_bias = clamp(v_world_nrm.y * 0.5 + 0.5, 0.0, 1.0);
	float lit_t = clamp(sun_dot * 0.65 + up_bias * 0.35, 0.0, 1.0);

	float alpha;
	vec3 col;

	if (kind < 0.5) {
		// 0: Delicate ethereal silky high-g wingtip vortex condensation filament.
		float n = fbm3(v_world_pos * 0.42);
		float n_hi = clamp((n - 0.25) * 1.9, 0.0, 1.0);
		float wobble = (n - 0.5) * mix(0.18, 0.55, age);
		float across = abs(across_signed + wobble);
		// Fine bright filament core + soft feathery translucent halo.
		float core = smoothstep(0.46, 0.0, across) * 0.58;
		float halo = smoothstep(0.95, 0.14, across + (0.55 - n_hi) * 0.55) * 0.38;
		float fade = smoothstep(0.0, 0.015, age) * (1.0 - smoothstep(0.16, 1.0, age));
		col = mix(vec3(0.86, 0.91, 0.97), vec3(1.00, 1.00, 1.00), clamp(lit_t * 0.8 + n_hi * 0.2, 0.0, 1.0));
		alpha = (core + halo) * fade * intensity * 0.48;
	} else if (kind < 1.5) {
		// 1: High-altitude billowing ice-crystal exhaust contrail (Schmidt-Appleman).
		float n_macro = vnoise3(v_world_pos * 0.14);
		float n_billow = fbm3(v_world_pos * 0.36);
		float puff = clamp((n_billow - 0.22) * 2.2, 0.0, 1.0);
		// Organic undulating cauliflower billows that widen & roughen downstream.
		float wobble = (n_macro - 0.5) * mix(0.24, 0.72, age);
		float across = abs(across_signed + wobble);
		float radius = mix(0.38, 0.96, puff);
		float body = smoothstep(radius, 0.06, across);
		float density = body * (0.46 + 0.54 * puff);
		float fade = smoothstep(0.0, 0.004, age) * (1.0 - smoothstep(0.45, 1.0, age));
		vec3 shadow_col = vec3(0.70, 0.80, 0.92);
		vec3 sun_col = vec3(1.00, 1.00, 1.00);
		col = mix(shadow_col, sun_col, clamp(lit_t * 0.48 + puff * 0.62, 0.0, 1.0));
		alpha = density * fade * intensity * 0.80;
	} else if (kind < 2.5) {
		// 2: Pressurized Merlin 66 white ethylene-glycol radiator steam stream.
		float n_macro = vnoise3(v_world_pos * 0.32);
		float n_billow = fbm3(v_world_pos * 0.82);
		float puff = clamp((n_billow - 0.20) * 2.3, 0.0, 1.0);
		float wobble = (n_macro - 0.5) * mix(0.22, 0.78, age);
		float across = abs(across_signed + wobble);
		float radius = mix(0.36, 0.96, puff);
		float body = smoothstep(radius, 0.05, across);
		float density = body * (0.42 + 0.58 * puff);
		float fade = smoothstep(0.0, 0.008, age) * (1.0 - smoothstep(0.22, 1.0, age));
		vec3 shadow_col = vec3(0.58, 0.66, 0.75);
		vec3 sun_col = vec3(0.97, 0.985, 1.00);
		col = mix(shadow_col, sun_col, clamp(lit_t * 0.46 + puff * 0.62, 0.0, 1.0));
		alpha = density * fade * intensity * 0.70;
	} else if (kind < 3.5) {
		// 3: Thick turbulent dark engine oil smoke stream.
		float n_macro = vnoise3(v_world_pos * 0.18);
		float n_billow = fbm3(v_world_pos * 0.48);
		float puff = clamp((n_billow - 0.24) * 2.0, 0.0, 1.0);
		float wobble = (n_macro - 0.5) * mix(0.22, 0.68, age);
		float across = abs(across_signed + wobble);
		float radius = mix(0.44, 0.96, puff);
		float body = smoothstep(radius, 0.08, across);
		float density = body * (0.50 + 0.50 * puff);
		float fade = smoothstep(0.0, 0.010, age) * (1.0 - smoothstep(0.28, 1.0, age));
		vec3 shadow_col = vec3(0.03, 0.03, 0.035);
		vec3 sun_col = vec3(0.19, 0.18, 0.17);
		col = mix(shadow_col, sun_col, clamp(lit_t * 0.45 + puff * 0.55, 0.0, 1.0));
		alpha = density * fade * intensity * 0.80;
	} else {
		// 4: Pale translucent bluish-white atomized aviation fuel-leak vapor stream.
		// Sleeker, lower wobble, cooler cyan-blue tint, and markedly thinner than opaque
		// white glycol steam (kind 2) or heavy black oil smoke (kind 3).
		float n_drift = vnoise3(v_world_pos * 0.52);
		float n_spray = fbm3(v_world_pos * 1.45 + vec3(3.7, -1.9, 5.3));
		float wisp = clamp((n_spray - 0.22) * 1.85, 0.0, 1.0);
		float wobble = (n_drift - 0.5) * mix(0.08, 0.28, age);
		float across = abs(across_signed + wobble);
		float core = (1.0 - smoothstep(0.0, 0.42, across)) * 0.56;
		float mist = (1.0 - smoothstep(0.12, 0.92, across + (0.52 - wisp) * 0.48)) * 0.44;
		float fade = smoothstep(0.0, 0.006, age) * (1.0 - smoothstep(0.14, 0.88, age));
		vec3 shadow_col = vec3(0.46, 0.63, 0.78);
		vec3 sun_col = vec3(0.80, 0.91, 0.99);
		col = mix(shadow_col, sun_col, clamp(lit_t * 0.55 + wisp * 0.45, 0.0, 1.0));
		alpha = (core + mist) * fade * intensity * 0.40;
	}

	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.92);
}
