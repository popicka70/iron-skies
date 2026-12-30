// Protected project-original shader include (ADR-0015).
// Viscous amber-black tractor-nose engine oil splatter and slipstream streaks for cockpit
// canopy glass (Spec 0160). Driven by AirframeDamageState.WindscreenOilFraction (0..0.92);
// callers short-circuit completely when weather_oil <= 0.001 for zero GPU cost when clean.

vec3 wx_oil_hash32(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	p3 += dot(p3, p3.yxz + 33.33);
	return fract((p3.xxy + p3.yzz) * p3.zyx);
}

float wx_oil_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = wx_oil_hash32(i).x;
	float b = wx_oil_hash32(i + vec2(1.0, 0.0)).x;
	float c = wx_oil_hash32(i + vec2(0.0, 1.0)).x;
	float d = wx_oil_hash32(i + vec2(1.0, 1.0)).x;
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float wx_oil_fbm(vec2 p) {
	float v = 0.56 * wx_oil_noise(p);
	v += 0.28 * wx_oil_noise(p * 2.17 + vec2(5.2, -3.7));
	v += 0.16 * wx_oil_noise(p * 4.43 + vec2(-2.9, 6.1));
	return v;
}

// Evaluates windscreen oil streaks and viscous blobs in cockpit-local 3D space.
// Returns vec4(coverage, core_thickness, amber_rim, oily_sheen).
vec4 wx_eval_oil_3d(vec3 pos_loc, vec3 eye_ref, float oil_frac, float stretch, vec2 flow, float t) {
	float frac_clamped = clamp(oil_frac, 0.0, 0.92);
	if (frac_clamped <= 0.001) {
		return vec4(0.0);
	}

	vec3 d_ref = pos_loc - eye_ref;
	vec3 d_dir = normalize(d_ref);
	// Tractor-nose oil splashes onto the forward windscreen first, then sweeps onto quarter panes.
	float fwd = clamp(-d_dir.z, 0.0, 1.0);
	float side_reach = mix(0.32, 0.85, frac_clamped / 0.92);
	float pane_mask = smoothstep(0.58 - side_reach * 0.48, 0.90 - side_reach * 0.22, fwd);
	if (pane_mask <= 0.005) {
		return vec4(0.0);
	}

	float az = atan(d_ref.x, -d_ref.z);
	float horiz = max(length(d_ref.xz), 0.08);
	float elev = atan(d_ref.y, horiz);

	// Streamlines radiate slowly up the armoured windscreen and aft along quarter glass.
	vec2 p_nose = vec2(az - flow.x * 0.85, elev + 0.36 + flow.y * 0.85);
	float rho = length(p_nose);
	float theta = atan(p_nose.x, p_nose.y);
	float creep = t * mix(0.015, 0.12, stretch);

	// Layer 1: viscous slipstream oil ribbons stretched along flow lines.
	vec2 streak_uv = vec2(theta * 14.0, rho * mix(8.5, 3.2, stretch) - creep);
	float warp = (wx_oil_noise(streak_uv * vec2(0.75, 1.4) + vec2(3.1, 1.7)) - 0.5) * 0.72;
	float s1 = wx_oil_fbm(vec2(streak_uv.x + warp, streak_uv.y * 0.65));
	float s2 = wx_oil_fbm(vec2(streak_uv.x * 2.1 - warp * 0.8, streak_uv.y * 1.15 - creep * 0.5) + vec2(11.4, -4.2));
	float streak_field = s1 * 0.62 + s2 * 0.38;

	// Layer 2: sticky impact splatter lobes & droplets on the lower/mid windscreen.
	float splat = 0.0;
	{
		vec2 gv = vec2(az * 13.5, (elev + 0.18) * 11.0 - creep * 0.18);
		vec2 id = floor(gv);
		vec2 f = fract(gv) - 0.5;
		vec3 rnd = wx_oil_hash32(id + vec2(41.7, 17.3));
		float density = 0.14 + 0.78 * (frac_clamped / 0.92);
		if (rnd.z < density) {
			vec2 c = (rnd.xy - 0.5) * 0.48;
			vec2 d = f - c;
			d.y *= mix(0.85, 0.42, stretch);
			float r_rad = mix(0.14, 0.36, fract(rnd.x * 19.3)) * (0.65 + 0.55 * frac_clamped);
			float lobe = 1.0 + 0.24 * sin(atan(d.y, d.x) * 4.0 + rnd.y * 6.28318);
			splat = smoothstep(r_rad * lobe, r_rad * lobe * 0.35, length(d));
		}
	}

	// Lower windscreen builds thicker film first (gravity + cowling lip spray).
	float lower_bias = smoothstep(0.55, -0.25, elev) * 0.18;
	float field = max(streak_field + lower_bias, splat * 0.92);
	float drive = clamp(frac_clamped / 0.92, 0.0, 1.0);
	float thresh = mix(0.86, 0.18, pow(drive, 0.82));
	float coverage = smoothstep(thresh, thresh + 0.20, field) * pane_mask * smoothstep(0.0, 0.08, frac_clamped);
	float core = smoothstep(thresh + 0.10, thresh + 0.34, field) * coverage;
	float amber_rim = clamp(coverage - core * 0.82, 0.0, 1.0);

	// Subtle glossy oil meniscus sheen along streak ridges.
	float ridge = smoothstep(0.54, 0.86, s2) * coverage;
	float sheen = clamp(ridge * 0.65 + amber_rim * 0.45, 0.0, 1.0);
	return vec4(coverage, core, amber_rim, sheen);
}
