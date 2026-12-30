// Protected project-original shader (ADR-0015).
// Interior cabin smoke haze and thermal eye-sting vignette rendered strictly in cockpit view
// when EquipmentFailureFlags.CockpitSmoke or elevated CockpitTemperatureC is active (Spec 0160).
shader_type canvas_item;
render_mode unshaded, blend_mix;

uniform float smoke_intensity : hint_range(0.0, 1.0) = 0.0;
uniform float heat_sting : hint_range(0.0, 1.0) = 0.0;
uniform float time_sec = 0.0;

float cs_hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.53);
	return fract(p.x * p.y);
}

float cs_vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = cs_hash21(i);
	float b = cs_hash21(i + vec2(1.0, 0.0));
	float c = cs_hash21(i + vec2(0.0, 1.0));
	float d = cs_hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float cs_fbm(vec2 p) {
	float v = 0.55 * cs_vnoise(p);
	v += 0.28 * cs_vnoise(p * 2.11 + vec2(4.7, -2.3));
	v += 0.17 * cs_vnoise(p * 4.37 + vec2(-3.1, 5.9));
	return v;
}

void fragment() {
	float smk = clamp(smoke_intensity, 0.0, 1.0);
	float sting = clamp(heat_sting, 0.0, 1.0);
	if (smk <= 0.001 && sting <= 0.001) {
		COLOR = vec4(0.0);
	} else {
		vec2 p = UV * 2.0 - vec2(1.0);
		float r = length(p * vec2(1.08, 0.96));

		// Rising turbulent oil/electrical cabin smoke curling up from lower firewall and footwells.
		vec2 flow_a = UV * vec2(3.2, 2.4) + vec2(sin(time_sec * 0.28) * 0.18, time_sec * 0.24);
		vec2 flow_b = UV * vec2(5.6, 4.1) + vec2(-time_sec * 0.12, time_sec * 0.41);
		float n_a = cs_fbm(flow_a);
		float n_b = cs_fbm(flow_b + vec2(n_a * 0.9, -n_a * 0.6));
		float wisp = clamp(n_a * 0.58 + n_b * 0.42, 0.0, 1.0);

		// Keep central boresight modestly clearer at low-to-moderate smoke while edge vignette thickens.
		float edge_vig = smoothstep(0.26, 1.32, r);
		float lower_plume = smoothstep(0.15, 1.0, UV.y) * 0.24;
		float smoke_alpha = smk * (0.14 + 0.34 * wisp + 0.30 * edge_vig + lower_plume);
		smoke_alpha = clamp(smoke_alpha, 0.0, 0.72);

		// Acrid grey-brown cabin smoke tint warming slightly toward amber under cockpit heat sting.
		vec3 smoke_col = mix(vec3(0.22, 0.21, 0.19), vec3(0.36, 0.33, 0.29), wisp);
		float sting_edge = smoothstep(0.45, 1.35, r) * max(sting, smk * 0.35);
		vec3 sting_col = mix(vec3(0.38, 0.18, 0.08), vec3(0.55, 0.14, 0.05), sting);
		float sting_alpha = clamp(sting_edge * (0.18 + 0.34 * sting), 0.0, 0.48);

		float out_alpha = clamp(smoke_alpha + sting_alpha * (1.0 - smoke_alpha * 0.5), 0.0, 0.80);
		vec3 out_col = mix(smoke_col, sting_col, clamp(sting_alpha / max(out_alpha, 0.001), 0.0, 0.65));
		COLOR = vec4(out_col, out_alpha);
	}
}
