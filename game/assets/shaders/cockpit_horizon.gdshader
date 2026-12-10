shader_type spatial;

uniform float roll;
uniform float pitch;
uniform vec3 night_lume_color : source_color = vec3(0.0);
uniform float night_lume_energy = 0.0;

void fragment() {
	vec2 p = vec2(UV.x - 0.5, 0.5 - UV.y) * 2.0;
	float c = cos(roll);
	float s = sin(roll);
	vec2 gyro = vec2(c * p.x + s * p.y, -s * p.x + c * p.y);
	gyro.y += pitch;
	float aa = max(fwidth(gyro.y), 0.006);
	vec3 dark = vec3(0.030, 0.044, 0.046);
	vec3 light = vec3(0.205, 0.192, 0.150);
	vec3 ink = vec3(0.60, 0.55, 0.42);
	float horizon = 1.0 - smoothstep(0.018, 0.018 + aa, abs(gyro.y));
	float bars = (1.0 - smoothstep(0.015, 0.015 + aa, abs(abs(gyro.y) - 0.31)))
		* (1.0 - smoothstep(0.23, 0.29, abs(gyro.x)));
	float wings = (1.0 - smoothstep(0.024, 0.024 + aa, abs(p.y)))
		* smoothstep(0.17, 0.21, abs(p.x)) * (1.0 - smoothstep(0.61, 0.67, abs(p.x)));
	float hub = 1.0 - smoothstep(0.052, 0.064, length(p));
	float markings = max(max(horizon, bars), max(wings, hub));
	float dark_mask = smoothstep(-aa, aa, gyro.y);
	ALBEDO = mix(mix(light, dark, dark_mask), ink, markings);
	if (night_lume_energy > 0.0001) {
		EMISSION = night_lume_color * markings * night_lume_energy;
	}
	ROUGHNESS = 0.74;
}
