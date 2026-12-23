shader_type spatial;

#include "res://assets/shaders/cockpit_rigid.gdshaderinc"

uniform float roll;
uniform float pitch;
uniform vec3 night_lume_color : source_color = vec3(0.0);
uniform float night_lume_energy = 0.0;

void vertex() {
	MODELVIEW_MATRIX[3] = cockpit_rigid_origin(MODELVIEW_MATRIX[3]);
}

void fragment() {
	vec2 p = vec2(UV.x - 0.5, 0.5 - UV.y) * 2.0;
	float c = cos(roll);
	float s = sin(roll);
	vec2 gyro = vec2(c * p.x + s * p.y, -s * p.x + c * p.y);
	gyro.y += pitch;
	float aa = max(fwidth(gyro.y), 0.006);
	float r = length(p);
	// Calibrated matte dark Sperry / Fl 22415 hemispheres: readable slate-olive vs deep
	// matte black separation by day without blowing out into a bright grey/red bullseye.
	vec3 dark = vec3(0.020, 0.024, 0.026);
	vec3 light = vec3(0.056, 0.062, 0.064);
	vec3 ink = vec3(0.64, 0.60, 0.46);
	float horizon = 1.0 - smoothstep(0.018, 0.018 + aa, abs(gyro.y));
	float bars = (1.0 - smoothstep(0.015, 0.015 + aa, abs(abs(gyro.y) - 0.31)))
		* (1.0 - smoothstep(0.23, 0.29, abs(gyro.x)));
	float wings = (1.0 - smoothstep(0.024, 0.024 + aa, abs(p.y)))
		* smoothstep(0.17, 0.21, abs(p.x)) * (1.0 - smoothstep(0.61, 0.67, abs(p.x)));
	float hub = 1.0 - smoothstep(0.052, 0.064, r);
	float markings = max(max(horizon, bars), max(wings, hub));
	float dark_mask = smoothstep(-aa, aa, gyro.y);
	// Recessed bezel-shadow vignette and subtle diagonal cover-glass sheen (damped at night).
	float bezel_vig = 1.0 - 0.34 * smoothstep(0.62, 1.0, r);
	float night_fac = clamp(night_lume_energy, 0.0, 1.0);
	float glint_band = exp(-pow((p.x * 0.64 - p.y * 0.77 + 0.22) / 0.26, 2.0));
	float glint_mask = (1.0 - smoothstep(0.76, 0.96, r)) * (1.0 - night_fac * 0.85);
	vec3 glass_glint = vec3(0.022, 0.026, 0.030) * (glint_band * glint_mask);
	vec3 sphere = mix(light, dark, dark_mask) * bezel_vig + glass_glint;
	ALBEDO = mix(sphere, ink * mix(0.84, 1.0, bezel_vig), markings);
	if (night_lume_energy > 0.0001) {
		EMISSION = night_lume_color * markings * night_lume_energy;
	}
	ROUGHNESS = mix(0.72, 0.46, glint_band * glint_mask);
}
