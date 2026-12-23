shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled;

#include "res://assets/shaders/cockpit_rigid.gdshaderinc"

uniform vec3 tint : source_color = vec3(0.65, 0.78, 0.71);
uniform float opacity = 0.018;
// Cockpit canopy weather FX uniforms (driven by CanopyWeatherFxModel on exterior-facing
// canopy glazing only — GaugeGlazing stays strictly 0.0; default 0.0 preserves calm/clear
// and Gallery bit-identically).
uniform float weather_rain = 0.0;
uniform float weather_stretch = 0.0;
uniform float weather_frost = 0.0;
uniform float weather_cloud_mist = 0.0;
uniform float weather_flash = 0.0;
uniform float weather_time = 0.0;
uniform vec3 weather_eye_ref = vec3(0.0, 0.72, 0.05);
uniform vec3 weather_light_color : source_color = vec3(0.76, 0.83, 0.90);

varying vec3 vertex_local;
varying vec3 eye_local;

float wx_hash3(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float wx_vnoise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = wx_hash3(i);
	float n100 = wx_hash3(i + vec3(1.0, 0.0, 0.0));
	float n010 = wx_hash3(i + vec3(0.0, 1.0, 0.0));
	float n110 = wx_hash3(i + vec3(1.0, 1.0, 0.0));
	float n001 = wx_hash3(i + vec3(0.0, 0.0, 1.0));
	float n101 = wx_hash3(i + vec3(1.0, 0.0, 1.0));
	float n011 = wx_hash3(i + vec3(0.0, 1.0, 1.0));
	float n111 = wx_hash3(i + vec3(1.0, 1.0, 1.0));
	return mix(
		mix(mix(n000, n100, f.x), mix(n010, n110, f.x), f.y),
		mix(mix(n001, n101, f.x), mix(n011, n111, f.x), f.y),
		f.z
	);
}

vec3 wx_hash32(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	p3 += dot(p3, p3.yxz + 33.33);
	return fract((p3.xxy + p3.yzz) * p3.zyx);
}

void vertex() {
	MODELVIEW_MATRIX[3] = cockpit_rigid_origin(MODELVIEW_MATRIX[3]);
	vertex_local = VERTEX;
	eye_local = (inverse(MODELVIEW_MATRIX) * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
}

// Crisp liquid water beads + slow gravity trickles in cockpit angular radians (+v is gravity-down).
vec4 wx_eval_beads(vec2 uv, float t, float rain) {
	vec4 acc = vec4(0.0);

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
			float rad = mix(0.10, 0.21, fract(rnd.x * 17.3)) * (0.76 + 0.24 * vis);
			float drop_gain = mix(0.65, 1.0, fract(rnd.y * 9.7));
			vec2 d = f - c;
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

	// Layer 2: occasional slow gravity trickle drops with delicate hairline trails
	{
		vec2 uv_s = vec2(uv.x, uv.y - t * 0.055);
		vec2 gv = uv_s * vec2(44.0, 14.0);
		vec2 id = floor(gv);
		vec2 f = fract(gv) - 0.5;
		vec3 rnd = wx_hash32(id + vec2(19.3, 7.1));
		if (rnd.z < 0.08 + 0.24 * rain) {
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

	// Layer 3: fine micro-beads (~2.5-4 px)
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
vec4 wx_eval_streaks(vec2 uv, float t, float rain, float stretch) {
	vec4 acc = vec4(0.0);

	// Primary organic translucent water rivulets
	{
		vec2 uv_s = vec2(uv.x, uv.y - t * 0.30);
		vec2 scale = vec2(52.0, mix(18.0, 4.6, stretch));
		vec2 gv = uv_s * scale;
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

	// Secondary delicate fine high-speed water threads
	{
		vec2 uv_s = vec2(uv.x + 0.041, uv.y - t * 0.46);
		vec2 scale = vec2(96.0, mix(28.0, 7.8, stretch));
		vec2 gv = uv_s * scale;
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

vec4 wx_eval_rain_3d(vec3 pos_loc, vec3 eye_ref, float t, float rain, float stretch) {
	vec3 d_ref = pos_loc - eye_ref;
	float az = atan(d_ref.x, -d_ref.z);
	float horiz = max(length(d_ref.xz), 0.08);
	float elev = atan(d_ref.y, horiz);

	float streak_mix = smoothstep(0.12, 0.42, stretch);
	float bead_w = 1.0 - streak_mix * 0.78;
	vec4 out_fx = vec4(0.0);

	if (bead_w > 0.02) {
		out_fx = max(out_fx, wx_eval_beads(vec2(az, -elev), t, rain) * bead_w);
	}
	if (streak_mix > 0.02) {
		vec2 p_nose = vec2(az, elev + 0.38);
		float rho = length(p_nose);
		float theta = atan(p_nose.x, p_nose.y);
		out_fx = max(out_fx, wx_eval_streaks(vec2(theta * 0.60, rho), t, rain, stretch) * streak_mix);
	}

	return out_fx;
}

void fragment() {
	float grazing = 1.0 - abs(dot(normalize(NORMAL), VIEW));
	float fresnel = grazing * grazing;
	vec3 col = tint;
	float alpha = opacity + 0.09 * fresnel * fresnel;

	if (weather_rain > 0.001 || weather_frost > 0.001 || weather_cloud_mist > 0.001) {
		vec3 wx_flash_col = vec3(0.86, 0.93, 1.00) * weather_flash;

		if (weather_rain > 0.001) {
			vec4 rain_fx = wx_eval_rain_3d(
				vertex_local, weather_eye_ref, weather_time, weather_rain, weather_stretch);
			float body = clamp(rain_fx.x, 0.0, 1.0);
			float dark_rim = clamp(rain_fx.y, 0.0, 1.0);
			float caustic = clamp(rain_fx.z, 0.0, 1.0);
			float spec_glint = clamp(rain_fx.w, 0.0, 1.0);
			float rain_vis = smoothstep(0.0, 0.18, weather_rain);

			vec3 glint_col = weather_light_color * 1.32 + wx_flash_col * 1.05;
			vec3 rim_col = weather_light_color * 0.14;
			float bright = clamp(spec_glint * 1.40 + caustic * 0.78, 0.0, 1.0);
			vec3 water_col = mix(rim_col, glint_col, bright);

			float drop_alpha = (dark_rim * 0.34 + body * 0.03 + spec_glint * 0.42 + caustic * 0.26) * rain_vis;
			col = mix(col, water_col, clamp(drop_alpha * 3.0, 0.0, 1.0));
			alpha = clamp(alpha + drop_alpha, 0.0, 0.62);
		}

		if (weather_frost > 0.001) {
			// Keep a wide forward and side sightline cone (-Z) 100% frost-free for aiming,
			// landing, and situational awareness while lacy ice crystals kiss only the outer edges.
			vec3 view_ray = normalize(vertex_local - eye_local);
			float fwd_align = clamp(-view_ray.z, 0.0, 1.0);
			float upper_bias = max(view_ray.y - 0.24, 0.0) * 0.20;
			float central_clear = smoothstep(0.56, 0.84, fwd_align - upper_bias);
			float periphery = 1.0 - central_clear;

			if (periphery > 0.01) {
				vec3 d_ang = normalize(vertex_local - weather_eye_ref);
				float f_macro = wx_vnoise(d_ang * 14.0) * 0.58 + wx_vnoise(d_ang * 34.0) * 0.42;
				float c1 = 1.0 - abs(wx_vnoise(d_ang * 78.0 + vec3((f_macro - 0.5) * 3.0)) * 2.0 - 1.0);
				float c2 = 1.0 - abs(wx_vnoise(d_ang * 185.0 + vec3(c1 * 1.8)) * 2.0 - 1.0);
				float c3 = 1.0 - abs(wx_vnoise(d_ang * 340.0 + vec3(c2 * 1.2)) * 2.0 - 1.0);
				float crystal = pow(c1, 2.8) * 0.48 + pow(c2, 3.2) * 0.34 + pow(c3, 3.5) * 0.18;

				float edge_falloff = pow(periphery, 1.55);
				float drive = edge_falloff * weather_frost * 0.88;
				float rime = smoothstep(0.70 - drive * 0.38, 0.94 - drive * 0.26, f_macro * 0.50 + crystal * 0.68)
					* smoothstep(0.06, 0.34, periphery)
					* smoothstep(0.0, 0.14, weather_frost);
				float fern_edge = pow(c2, 4.0) * rime;
				float sparkle = pow(c3, 5.0) * rime;

				vec3 frost_base = vec3(0.84, 0.91, 0.98) * (0.48 + 0.52 * clamp(length(weather_light_color) * 0.72, 0.20, 1.0))
					+ wx_flash_col * 0.38;
				vec3 frost_col = frost_base * (0.80 + 0.35 * crystal + 0.48 * sparkle);
				float frost_alpha = rime * (0.16 + 0.14 * crystal + 0.08 * fern_edge);
				col = mix(col, frost_col, clamp(rime * 0.80, 0.0, 0.84));
				alpha = clamp(alpha + frost_alpha, 0.0, 0.30);
			}
		}

		if (weather_cloud_mist > 0.001) {
			vec3 m_ray = normalize(vertex_local - eye_local);
			float m_fwd = clamp(-m_ray.z, 0.0, 1.0);
			float m_up = max(m_ray.y - 0.22, 0.0) * 0.18;
			float m_clear = smoothstep(0.62, 0.88, m_fwd - m_up);
			float m_periph = 1.0 - m_clear;
			if (m_periph > 0.01) {
				vec3 m_ang = normalize(vertex_local - weather_eye_ref);
				float w1 = wx_vnoise(m_ang * 10.0 + vec3(0.0, 0.0, weather_time * 0.06));
				float w2 = wx_vnoise(m_ang * 26.0 - vec3(w1 * 1.4));
				float wisp = smoothstep(0.28, 0.86, w1 * 0.58 + w2 * 0.42);
				float mist = pow(m_periph, 1.45) * weather_cloud_mist * (0.45 + 0.55 * wisp);
				vec3 mist_col = vec3(0.78, 0.84, 0.90) * (0.42 + 0.48 * clamp(length(weather_light_color) * 0.72, 0.18, 1.0));
				col = mix(col, mist_col, clamp(mist * 0.65, 0.0, 0.55));
				alpha = clamp(alpha + mist * 0.14, 0.0, 0.22);
			}
		}
	}

	ALBEDO = col;
	ALPHA = alpha;
}
