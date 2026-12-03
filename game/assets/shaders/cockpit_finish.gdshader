shader_type spatial;

uniform vec3 paint : source_color;
uniform vec3 wear : source_color;
uniform float roughness = 0.6;
uniform float metalness = 0.0;
uniform float wrinkle = 0.3;

varying vec3 local_pos;

float grain(vec3 p) {
	return fract(sin(dot(mod(p, 289.0), vec3(127.1, 311.7, 74.7))) * 43758.5453);
}

void vertex() {
	local_pos = VERTEX;
}

void fragment() {
	vec3 p = local_pos * 620.0;
	vec3 cell = floor(p);
	vec3 f = fract(p);
	float ridge = min(min(f.x, f.y), f.z);
	float wrinkles = smoothstep(0.0, 0.21, ridge) * (grain(cell) - 0.35);
	float patches = sin(local_pos.x * 42.0 + local_pos.z * 57.0)
		* sin(local_pos.y * 68.0 - local_pos.z * 73.0);
	float chip = smoothstep(0.976, 1.0, grain(floor(local_pos * 390.0))) * smoothstep(0.2, 0.85, patches);
	float coverage = 1.0 - smoothstep(0.6, 1.5, max(length(dFdx(p)), length(dFdy(p))));
	ALBEDO = mix(paint * (0.95 + 0.08 * patches + wrinkle * wrinkles * coverage), wear, chip * coverage);
	ROUGHNESS = clamp(roughness + 0.12 * wrinkles * coverage - 0.16 * chip * coverage, 0.2, 1.0);
	METALLIC = mix(metalness, 0.65, chip * coverage);
	AO = UV2.x;
}
