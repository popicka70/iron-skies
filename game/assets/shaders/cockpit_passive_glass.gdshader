shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled;

uniform vec3 tint : source_color = vec3(0.65, 0.78, 0.71);
uniform float opacity = 0.018;

void fragment() {
	float grazing = 1.0 - abs(dot(normalize(NORMAL), VIEW));
	float fresnel = grazing * grazing;
	ALBEDO = tint;
	ALPHA = opacity + 0.09 * fresnel * fresnel;
}
