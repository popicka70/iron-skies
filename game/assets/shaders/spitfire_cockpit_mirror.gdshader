shader_type spatial;
render_mode unshaded, cull_disabled;

#include "res://assets/shaders/cockpit_rigid.gdshaderinc"

// Live optical rear-view mirror shader for the Spitfire LF Mk IX cockpit.
// Displays the aft-facing low-resolution SubViewport texture horizontally flipped
// (true planar reflection: port on left, starboard on right) with authentic wartime
// silvered-glass reflectance and subtle recessed bevel shading.

uniform sampler2D mirror_tex : source_color, filter_linear, repeat_disable;

void vertex() {
	MODELVIEW_MATRIX[3] = cockpit_rigid_origin(MODELVIEW_MATRIX[3]);
}

void fragment() {
	// Horizontal reflection flip so port (-X) stays on the left of the mirror.
	vec2 muv = vec2(1.0 - UV.x, UV.y);
	vec3 refl = texture(mirror_tex, muv).rgb;

	// Authentic silvered/aluminised glass reflectance (~80%, faint cool-green cast)
	// so the reflected sky matches outdoor blue saturation without blowing out highlights.
	refl *= vec3(0.76, 0.81, 0.79);

	// Subtle recessed bezel vignette along the outer edge of the glass.
	vec2 edge = min(UV, 1.0 - UV);
	float bevel = smoothstep(0.0, 0.05, edge.x) * smoothstep(0.0, 0.10, edge.y);
	refl *= mix(0.68, 1.0, bevel);

	// Subtle viewing-angle glass sheen so the pane reads as physical glass.
	float ndotv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float sheen = pow(1.0 - ndotv, 4.0) * 0.05;

	ALBEDO = refl + vec3(sheen);
}
