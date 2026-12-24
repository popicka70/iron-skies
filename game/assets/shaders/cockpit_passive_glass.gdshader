shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled;

#include "res://assets/shaders/cockpit_rigid.gdshaderinc"
#include "res://assets/shaders/canopy_rain.gdshaderinc"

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
// Where the air meets the glass, turned by sideslip (x, right) and angle of attack (y, down), radians.
uniform vec2 weather_flow = vec2(0.0);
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

void vertex() {
	MODELVIEW_MATRIX[3] = cockpit_rigid_origin(MODELVIEW_MATRIX[3]);
	vertex_local = VERTEX;
	eye_local = (inverse(MODELVIEW_MATRIX) * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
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
				vertex_local, weather_eye_ref, weather_time, weather_rain, weather_stretch, weather_flow);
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
