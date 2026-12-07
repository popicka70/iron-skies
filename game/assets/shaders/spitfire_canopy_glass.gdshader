shader_type spatial;
render_mode cull_disabled, shadows_disabled;

// Dedicated showcase optical glass & Mk II reflector-sight combiner shader for
// Spitfire LF Mk IX (both interior cockpit glazing and exterior Canopy hood).
// Uses dark optical absorption (zero milky diffuse alpha box) paired with true
// world-space Schlick Fresnel sky/horizon environment reflection and delicate
// chamfered optical edge refraction.

uniform vec3 optical_tint : source_color = vec3(0.020, 0.045, 0.038);
uniform vec3 edge_tint : source_color = vec3(0.035, 0.13, 0.095);
uniform float base_opacity = 0.012;
uniform float fresnel_gain = 0.34;
uniform float env_refl_strength = 0.24;
uniform float glass_roughness = 0.035;
uniform float edge_strength = 0.0;
uniform float grime_strength = 0.015;
uniform bool reflector = false;
uniform bool exterior_mode = false;

varying vec3 vertex_local;
varying vec3 eye_local;

float hash3(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float vnoise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash3(i);
	float n100 = hash3(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash3(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash3(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash3(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash3(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash3(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash3(i + vec3(1.0, 1.0, 1.0));
	return mix(
		mix(mix(n000, n100, f.x), mix(n010, n110, f.x), f.y),
		mix(mix(n001, n101, f.x), mix(n011, n111, f.x), f.y),
		f.z
	);
}

void vertex() {
	vertex_local = VERTEX;
	eye_local = (inverse(MODELVIEW_MATRIX) * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
}

void fragment() {
	vec3 n = normalize(NORMAL);
	vec3 v = normalize(VIEW);
	// Handle double-sided panes cleanly so reflection vector always points outward
	vec3 n_face = dot(n, v) >= 0.0 ? n : -n;
	float ndv = clamp(dot(n_face, v), 0.0, 1.0);

	// True dielectric Schlick Fresnel (Perspex / crown glass IOR ~ 1.50 -> F0 = 0.04)
	float fresnel = 0.04 + 0.96 * pow(1.0 - ndv, 4.2);

	// Analytic world-space sky-to-horizon environment reflection (matches Iron Skies sky)
	vec3 refl_view = reflect(-v, n_face);
	vec3 refl_world = normalize((INV_VIEW_MATRIX * vec4(refl_view, 0.0)).xyz);
	float elev = refl_world.y;
	vec3 sky_zenith = vec3(0.24, 0.44, 0.78);
	vec3 sky_horizon = vec3(0.76, 0.83, 0.90);
	vec3 ground_col = vec3(0.18, 0.21, 0.19);
	vec3 env_col = elev >= 0.0
		? mix(sky_horizon, sky_zenith, pow(clamp(elev, 0.0, 1.0), 0.55))
		: mix(sky_horizon * 0.72, ground_col, pow(clamp(-elev, 0.0, 1.0), 0.45));
	// Soft horizon glint band along curved Perspex dome
	float horiz_band = exp(-pow(elev / 0.14, 2.0)) * 0.22;
	env_col += vec3(0.88, 0.92, 0.98) * horiz_band;

	// Very delicate chamfered optical edge on thick armoured windscreen / combiner rim only
	float uv_border = min(min(UV.x, 1.0 - UV.x), min(UV.y, 1.0 - UV.y));
	float edge = edge_strength > 0.001
		? (1.0 - smoothstep(0.002, 0.016, uv_border)) * edge_strength
		: 0.0;

	// Barely-there continuous Perspex micro-haze near grazing angles (no sine-grid dots!)
	float micro_haze = 0.0;
	if (!reflector && grime_strength > 0.001) {
		float n1 = vnoise(vertex_local * 24.0);
		float n2 = vnoise(vertex_local * 88.0);
		micro_haze = smoothstep(0.60, 0.92, n1 * 0.65 + n2 * 0.35) * grime_strength;
	}

	float mark = 0.0;
	if (reflector) {
		// Virtual infinity-collimated Mk II reflector sight reticle
		vec3 ray = normalize(vertex_local - eye_local);
		vec2 angular = ray.xy / max(-ray.z, 0.01);
		float radius = length(angular);
		float aa = max(fwidth(radius), 0.00038);
		float ring = 1.0 - smoothstep(0.00075, 0.00075 + aa, abs(radius - 0.024));
		float cross_arm = (1.0 - smoothstep(0.00068, 0.00068 + aa, min(abs(angular.x), abs(angular.y))))
			* (1.0 - smoothstep(0.011, 0.013, radius));
		float halo = exp(-pow((radius - 0.024) / 0.0032, 2.0)) * 0.18;
		mark = clamp(max(ring, cross_arm) + halo, 0.0, 1.0);
		mark *= 1.0 - smoothstep(0.0, 0.016, 0.016 - uv_border);
	}

	vec3 col = mix(optical_tint, edge_tint, clamp(edge * 1.5, 0.0, 1.0));
	ALBEDO = col;
	METALLIC = 0.0;
	ROUGHNESS = clamp(glass_roughness + micro_haze * 2.0, 0.015, 0.24);
	SPECULAR = exterior_mode ? 1.0 : (reflector ? 0.55 : 0.95);
	CLEARCOAT = reflector ? 0.30 : 1.0;
	CLEARCOAT_ROUGHNESS = exterior_mode ? 0.020 : 0.030;

	// Fresnel-modulated sky/horizon reflection (graceful curved glint without tint box!)
	// Note: because blend_mix multiplies EMISSION by ALPHA, weight env reflection so
	// straight-on stays clear while curved grazing glass shows a clean sky sheen.
	float refl_w = env_refl_strength * (exterior_mode ? (0.14 + 0.86 * fresnel) : pow(fresnel, 0.85));
	vec3 glass_refl = env_col * refl_w;
	vec3 reticle_emit = vec3(1.65, 0.60, 0.07) * mark;
	EMISSION = glass_refl + reticle_emit;

	if (reflector) {
		// Combiner center stays ultra-transparent (~0.6% + tiny grazing glint); ZERO alpha box!
		float alpha_comb = 0.004 + 0.055 * fresnel + edge * 0.32;
		ALPHA = clamp(max(alpha_comb, mark * 0.96), 0.0, 1.0);
	} else {
		float alpha_glass = base_opacity + fresnel_gain * fresnel + edge * 0.28 + micro_haze * 0.45;
		ALPHA = clamp(alpha_glass, 0.0, exterior_mode ? 0.68 : 0.44);
	}
}
