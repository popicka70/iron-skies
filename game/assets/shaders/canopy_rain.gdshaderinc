// Rain on the outside of cockpit glass, one copy for both glass shaders (spec 0086 step 5): drops that
// sit and trickle at a stand, rivulets that the air flow drives back from the nose in flight.
// CanopyWeatherFxModel gives the water on the glass, the stretch and the way the water has run.
// Protected project-original shader include (ADR-0015).

vec3 wx_hash32(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	p3 += dot(p3, p3.yxz + 33.33);
	return fract((p3.xxy + p3.yzz) * p3.zyx);
}

// Crisp liquid water beads + slow gravity trickles in cockpit angular radians (+v is gravity-down).
// Returns vec4(body_mask, dark_rim, caustic, spec_glint).
vec4 wx_eval_beads(vec2 uv, float t, float rain, float swept) {
	vec4 acc = vec4(0.0);
	// The air flow takes large drops first; only small ones hold on to the glass.
	float large = mix(1.0, 0.55, swept);

	// Layer 1: primary crisp water beads (~5-8.5 px at 720p windscreen)
	{
		vec2 gv = uv * 34.0;
		vec2 id = floor(gv);
		vec2 f = fract(gv) - 0.5;
		vec3 rnd = wx_hash32(id);
		if (rnd.z < 0.14 + 0.48 * rain) {
			vec2 c = (rnd.xy - 0.5) * 0.52;
			float life = fract(t * 0.040 * (0.7 + 0.6 * rnd.x) + rnd.y * 5.7);
			float vis = smoothstep(0.0, 0.08, life) * (1.0 - smoothstep(0.92, 1.0, life));
			float rad = mix(0.10, 0.21 * large, fract(rnd.x * 17.3)) * (0.76 + 0.24 * vis);
			float drop_gain = mix(0.65, 1.0, fract(rnd.y * 9.7));
			vec2 d = f - c;
			// Slight gravity teardrop profile (+v is down)
			d.y *= (d.y < 0.0 ? 0.80 : 1.12);
			float dist = length(d);
			float body = smoothstep(rad, rad * 0.78, dist);
			float dark_rim = smoothstep(rad * 1.06, rad * 0.84, dist) * smoothstep(rad * 0.56, rad * 0.88, dist);
			vec2 g = d / max(rad, 0.02);
			float ring_in = smoothstep(rad * 0.28, rad * 0.66, dist) * body;
			float caustic = pow(clamp(g.y * 0.90 + 0.12, 0.0, 1.0), 2.1) * ring_in;
			float spec = pow(clamp(-g.y * 0.78 + g.x * 0.46, 0.0, 1.0), 8.0) * body;
			acc = max(acc, vec4(body, dark_rim, caustic, spec) * drop_gain);
		}
	}

	// Layer 2: occasional slow gravity trickle drops with delicate hairline trails moving down (+v)
	{
		vec2 uv_s = vec2(uv.x, uv.y - t * 0.055);
		vec2 gv = uv_s * vec2(44.0, 14.0);
		vec2 id = floor(gv);
		vec2 f = fract(gv) - 0.5;
		vec3 rnd = wx_hash32(id + vec2(19.3, 7.1));
		if (rnd.z < (0.08 + 0.24 * rain) * (1.0 - swept)) {
			float wobble = sin(gv.y * 4.6 + rnd.x * 6.28318) * 0.075;
			float cx = (rnd.x - 0.5) * 0.54 + wobble;
			float cy = 0.15 + (rnd.y - 0.5) * 0.22;
			float rad = mix(0.095, 0.155, fract(rnd.y * 11.9));
			vec2 dh = vec2(f.x - cx, (f.y - cy) * 0.70);
			float d_head = length(dh);
			float head = smoothstep(rad, rad * 0.74, d_head);
			float h_rim = smoothstep(rad * 1.08, rad * 0.82, d_head) * smoothstep(rad * 0.50, rad * 0.84, d_head);
			vec2 gh = dh / max(rad, 0.02);
			float h_caustic = pow(clamp(gh.y * 0.92 + 0.10, 0.0, 1.0), 2.0) * smoothstep(rad * 0.25, rad * 0.68, d_head) * head;
			float h_spec = pow(clamp(-gh.y * 0.78 + gh.x * 0.45, 0.0, 1.0), 7.5) * head;
			float behind = cy - f.y;
			float tail_t = clamp(behind / 0.48, 0.0, 1.0);
			float tail_w = rad * mix(0.40, 0.09, tail_t);
			float dx_t = abs(f.x - cx);
			float in_tail = step(0.0, behind) * (1.0 - smoothstep(0.75, 1.0, tail_t));
			float tail = smoothstep(tail_w, tail_w * 0.48, dx_t) * in_tail * (1.0 - tail_t * 0.72) * 0.65;
			float t_rim = smoothstep(tail_w * 1.18, tail_w * 0.68, dx_t) * in_tail * (1.0 - tail_t * 0.75) * 0.38;
			float t_spec = smoothstep(tail_w, tail_w * 0.35, dx_t) * in_tail * clamp((f.x - cx) / max(tail_w, 0.015), 0.0, 1.0) * (1.0 - tail_t * 0.75) * 0.28;
			float cell_fade = smoothstep(-0.48, -0.34, f.y) * smoothstep(0.48, 0.34, f.y);
			acc = max(acc, vec4(max(head, tail), max(h_rim, t_rim), h_caustic, max(h_spec, t_spec)) * cell_fade);
		}
	}

	// Layer 3: fine micro-beads (~2.5-4 px) for authentic wet Perspex depth
	{
		vec2 gv = uv * 76.0 + vec2(5.3, 11.7);
		vec2 id = floor(gv);
		vec2 f = fract(gv) - 0.5;
		vec3 rnd = wx_hash32(id);
		if (rnd.z < 0.22 + 0.50 * rain) {
			vec2 c = (rnd.xy - 0.5) * 0.52;
			float rad = mix(0.11, 0.19, fract(rnd.z * 23.1));
			vec2 d = f - c;
			float dist = length(d);
			float body = smoothstep(rad, rad * 0.72, dist);
			float dark_rim = smoothstep(rad * 1.08, rad * 0.80, dist) * smoothstep(rad * 0.45, rad * 0.84, dist) * 0.78;
			vec2 g = d / max(rad, 0.02);
			float caustic = pow(clamp(g.y * 0.88 + 0.12, 0.0, 1.0), 2.0) * body * 0.65;
			float spec = pow(clamp(-g.y * 0.75 + g.x * 0.45, 0.0, 1.0), 6.0) * body * 0.85;
			acc = max(acc, vec4(body * 0.75, dark_rim, caustic, spec));
		}
	}

	return acc;
}

// Sleek, subtle translucent aerodynamic slipstream rivulets (+v flows radially from nose up windscreen & aft along sides).
// Returns vec4(body_mask, dark_rim, caustic, spec_glint).
vec4 wx_eval_streaks(vec2 uv, float t, float rain, float stretch) {
	vec4 acc = vec4(0.0);

	// Primary organic translucent water rivulets (sparse & varied lengths — never uniform speed lines)
	{
		// The way run so far is not scaled: otherwise the pattern would race whenever the speed changes.
		vec2 gv = vec2(uv.x * 52.0, uv.y * mix(18.0, 4.6, stretch) - t * 1.38);
		vec2 id = floor(gv);
		vec2 f = fract(gv) - 0.5;
		vec3 rnd = wx_hash32(id + vec2(31.7, 13.9));
		if (rnd.z < 0.07 + 0.25 * rain) {
			float wobble = sin(gv.y * 4.8 + rnd.x * 6.28318) * mix(0.085, 0.042, stretch);
			float cx = (rnd.x - 0.5) * 0.62 + wobble;
			float cy = 0.22 + (rnd.y - 0.5) * 0.28;
			float rad = mix(0.080, 0.140, fract(rnd.x * 13.7)) * mix(1.0, 0.74, stretch);
			float intensity = mix(0.45, 0.92, fract(rnd.y * 17.1));
			vec2 dh = vec2(f.x - cx, (f.y - cy) * mix(0.85, 0.48, stretch));
			float d_head = length(dh);
			float head = smoothstep(rad, rad * 0.62, d_head);
			float h_rim = smoothstep(rad * 1.12, rad * 0.78, d_head) * smoothstep(rad * 0.40, rad * 0.82, d_head);
			vec2 gh = dh / max(rad, 0.02);
			float h_spec = pow(clamp(-gh.y * 0.65 + gh.x * 0.60, 0.0, 1.0), 5.5) * head;

			float behind = cy - f.y;
			float tail_len = mix(0.18, 0.64, stretch) * mix(0.38, 1.0, fract(rnd.x * 7.3 + rnd.y * 11.1));
			float tail_t = clamp(behind / max(tail_len, 0.05), 0.0, 1.0);
			float bead_ripple = 0.78 + 0.22 * sin(behind * 24.0 + rnd.x * 19.0);
			float tail_w = rad * mix(0.58, 0.10, tail_t) * bead_ripple;
			float dx_signed = f.x - cx;
			float dx_tail = abs(dx_signed);
			float in_tail = step(0.0, behind) * (1.0 - smoothstep(0.70, 1.0, tail_t));
			float tail = smoothstep(tail_w, tail_w * 0.48, dx_tail) * in_tail * (1.0 - tail_t * 0.68);
			float side_norm = clamp(dx_signed / max(tail_w, 0.015), -1.0, 1.0);
			float t_dark = smoothstep(tail_w * 1.16, tail_w * 0.62, dx_tail) * clamp(-side_norm * 0.85 + 0.20, 0.0, 1.0)
				* in_tail * (1.0 - tail_t * 0.72) * 0.64;
			float t_spec = smoothstep(tail_w * 1.05, tail_w * 0.35, dx_tail) * pow(clamp(side_norm * 0.90 + 0.15, 0.0, 1.0), 2.6)
				* in_tail * (1.0 - tail_t * 0.68) * 0.56;
			float t_caustic = tail * (1.0 - tail_t * 0.65) * 0.24;

			float cell_fade = smoothstep(-0.49, -0.35, f.y) * smoothstep(0.49, 0.35, f.y);
			acc = max(acc, vec4(max(head, tail), max(h_rim, t_dark), max(head * 0.42, t_caustic), max(h_spec * 0.80, t_spec)) * cell_fade * intensity);
		}
	}

	// Secondary delicate fine high-speed water threads (staggered & faster)
	{
		vec2 gv = vec2((uv.x + 0.041) * 96.0, uv.y * mix(28.0, 7.8, stretch) - t * 3.59);
		vec2 id = floor(gv);
		vec2 f = fract(gv) - 0.5;
		vec3 rnd = wx_hash32(id + vec2(71.2, 43.5));
		if (rnd.z < 0.05 + 0.20 * rain) {
			float wobble = sin(gv.y * 5.2 + rnd.y * 6.28318) * mix(0.06, 0.028, stretch);
			float cx = (rnd.x - 0.5) * 0.64 + wobble;
			float cy = 0.20 + (rnd.y - 0.5) * 0.28;
			float rad = mix(0.068, 0.110, fract(rnd.y * 19.1)) * mix(1.0, 0.72, stretch);
			float intensity = mix(0.35, 0.75, fract(rnd.x * 13.3));
			vec2 dh = vec2(f.x - cx, (f.y - cy) * mix(0.80, 0.44, stretch));
			float head = smoothstep(rad, rad * 0.58, length(dh));
			float behind = cy - f.y;
			float tail_len = mix(0.16, 0.56, stretch) * mix(0.35, 1.0, fract(rnd.y * 8.9 + rnd.x * 5.3));
			float tail_t = clamp(behind / max(tail_len, 0.05), 0.0, 1.0);
			float tail_w = rad * mix(0.54, 0.10, tail_t);
			float dx_signed = f.x - cx;
			float dx_tail = abs(dx_signed);
			float in_tail = step(0.0, behind) * (1.0 - smoothstep(0.70, 1.0, tail_t));
			float tail = smoothstep(tail_w, tail_w * 0.45, dx_tail) * in_tail * (1.0 - tail_t * 0.70);
			float side_norm = clamp(dx_signed / max(tail_w, 0.012), -1.0, 1.0);
			float t_dark = smoothstep(tail_w * 1.15, tail_w * 0.58, dx_tail) * clamp(-side_norm * 0.8 + 0.2, 0.0, 1.0)
				* in_tail * (1.0 - tail_t * 0.75) * 0.52;
			float t_spec = smoothstep(tail_w * 1.05, tail_w * 0.30, dx_tail) * pow(clamp(side_norm * 0.9 + 0.15, 0.0, 1.0), 2.4)
				* in_tail * (1.0 - tail_t * 0.70) * 0.46;
			float cell_fade = smoothstep(-0.49, -0.35, f.y) * smoothstep(0.49, 0.35, f.y);
			acc = max(acc, vec4(max(head, tail) * 0.70, t_dark, tail * 0.20, max(head * 0.55, t_spec)) * cell_fade * intensity);
		}
	}

	return acc;
}

// Seam-free cockpit-local 3D angular rain projection (uniform scale & zero seams across all 26 canopies).
vec4 wx_eval_rain_3d(vec3 pos_loc, vec3 eye_ref, float t, float rain, float stretch, vec2 flow) {
	vec3 d_ref = pos_loc - eye_ref;
	float az = atan(d_ref.x, -d_ref.z);
	float horiz = max(length(d_ref.xz), 0.08);
	float elev = atan(d_ref.y, horiz);

	float streak_mix = smoothstep(0.12, 0.42, stretch);
	float bead_w = 1.0 - streak_mix * 0.78;
	vec4 out_fx = vec4(0.0);

	if (bead_w > 0.02) {
		out_fx = max(out_fx, wx_eval_beads(vec2(az, -elev), t, rain, streak_mix) * bead_w);
	}
	if (streak_mix > 0.02) {
		// Streamlines radiate seamlessly from nose stagnation point (az=0, elev=-0.38):
		// straight UP the windscreen, diagonally UP+AFT across quarter panes, AFT along side hood.
		vec2 p_nose = vec2(az - flow.x, elev + 0.38 + flow.y);
		float rho = length(p_nose);
		float theta = atan(p_nose.x, p_nose.y);
		out_fx = max(out_fx, wx_eval_streaks(vec2(theta * 0.60, rho), t, rain, stretch) * streak_mix);
	}

	return out_fx;
}

#include "res://assets/shaders/canopy_oil.gdshaderinc"
