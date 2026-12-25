// The subset of StandardMaterial3D the cockpit GLBs use, plus the rigid cockpit transform.
// Included by the variants CockpitRigidView.cs assembles (render_mode, NORMAL_MAPPED, VERTEX_TINT, TRANSPARENT).
#include "res://assets/shaders/cockpit_rigid.gdshaderinc"

uniform vec4 albedo : source_color = vec4(1.0);
uniform sampler2D texture_albedo : source_color, hint_default_white, filter_linear_mipmap, repeat_enable;
uniform float metallic = 0.0;
uniform sampler2D texture_metallic : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform vec4 metallic_channel = vec4(1.0, 0.0, 0.0, 0.0);
uniform float roughness = 1.0;
uniform sampler2D texture_roughness : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform vec4 roughness_channel = vec4(1.0, 0.0, 0.0, 0.0);
uniform float specular = 0.5;
uniform vec4 emission : source_color = vec4(0.0, 0.0, 0.0, 1.0);
uniform float emission_energy = 0.0;
uniform bool emission_multiply = false;
uniform sampler2D texture_emission : source_color, hint_default_black, filter_linear_mipmap, repeat_enable;
uniform vec3 uv1_scale = vec3(1.0);
uniform vec3 uv1_offset = vec3(0.0);
#ifdef ALPHA_SCISSOR
uniform float alpha_scissor_threshold = 0.5;
#endif
#ifdef NORMAL_MAPPED
uniform sampler2D texture_normal : hint_normal, filter_linear_mipmap, repeat_enable;
uniform float normal_scale = 1.0;
#endif

void vertex() {
	MODELVIEW_MATRIX[3] = cockpit_rigid_origin(MODELVIEW_MATRIX[3]);
	UV = UV * uv1_scale.xy + uv1_offset.xy;
}

void fragment() {
	vec4 base = texture(texture_albedo, UV);
#ifdef VERTEX_TINT
	base *= COLOR;
#endif
	ALBEDO = albedo.rgb * base.rgb;
#ifdef TRANSPARENT
	ALPHA = albedo.a * base.a;
#ifdef ALPHA_SCISSOR
	ALPHA_SCISSOR_THRESHOLD = alpha_scissor_threshold;
#endif
#endif
	METALLIC = dot(texture(texture_metallic, UV), metallic_channel) * metallic;
	ROUGHNESS = dot(texture(texture_roughness, UV), roughness_channel) * roughness;
	SPECULAR = specular;
	vec3 glow = texture(texture_emission, UV).rgb;
	EMISSION = (emission_multiply ? emission.rgb * glow : emission.rgb + glow) * emission_energy;
#ifdef NORMAL_MAPPED
	NORMAL_MAP = texture(texture_normal, UV).rgb;
	NORMAL_MAP_DEPTH = normal_scale;
#endif
}
