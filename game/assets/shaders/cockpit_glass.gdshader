shader_type spatial;
render_mode cull_disabled, shadows_disabled;

uniform vec3 tint : source_color = vec3(0.62, 0.76, 0.68);
uniform float opacity = 0.025;
uniform bool reflector = false;
uniform bool gyro_pattern = false;

varying vec3 vertex_local;
varying vec3 eye_local;

void vertex() {
	vertex_local = VERTEX;
	eye_local = (inverse(MODELVIEW_MATRIX) * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
}

void fragment() {
	float fresnel = pow(1.0 - abs(dot(normalize(NORMAL), VIEW)), 4.0);
	float edge = reflector ? 1.0 - smoothstep(0.006, 0.048, min(min(UV.x, 1.0 - UV.x), min(UV.y, 1.0 - UV.y))) : 0.0;
	float dirt = smoothstep(0.80, 1.0,
		sin(vertex_local.x * 440.0 + vertex_local.y * 209.0) * sin(vertex_local.y * 318.0 + vertex_local.z * 524.0));
	float mark = 0.0;
	if (reflector) {
		// Intersect the view ray with an angular pattern, not a texture on the pane.
		// This fixes the virtual image along the aircraft axis as the eye moves.
		vec3 ray = normalize(vertex_local - eye_local);
		vec2 angular = ray.xy / max(-ray.z, 0.01);
		float radius = length(angular);
		float aa = max(fwidth(radius), 0.0004);
		float ring = 1.0 - smoothstep(0.0008, 0.0008 + aa, abs(radius - 0.024));
		float cross = (1.0 - smoothstep(0.0007, 0.0007 + aa, min(abs(angular.x), abs(angular.y))))
			* (1.0 - smoothstep(0.011, 0.013, radius));
		if (gyro_pattern) {
			// A virtual sight-picture pattern only; it does not calculate lead.
			float sector = PI / 3.0;
			float theta = atan(angular.y, angular.x);
			theta = mod(theta + sector * 0.5, sector) - sector * 0.5;
			vec2 local = radius * vec2(cos(theta), sin(theta)) - vec2(0.030, 0.0);
			float diamond = abs(abs(local.x) + 1.4 * abs(local.y) - 0.0026);
			mark = max(1.0 - smoothstep(0.00055, 0.00055 + aa, diamond),
				1.0 - smoothstep(0.0015, 0.0015 + aa, radius));
		} else {
			mark = max(ring, cross);
		}
		mark *= 1.0 - edge;
	}
	ALBEDO = tint;
	METALLIC = 0.12;
	ROUGHNESS = 0.20 + dirt * 0.15;
	SPECULAR = 0.25;
	EMISSION = vec3(0.90, 0.37, 0.05) * mark;
	ALPHA = clamp(opacity + 0.13 * fresnel + 0.013 * dirt + 0.22 * edge + mark, 0.0, 1.0);
}
