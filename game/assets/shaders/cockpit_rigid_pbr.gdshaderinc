// The subset of StandardMaterial3D the cockpit GLBs use, plus the rigid cockpit transform
// and Spec 0080 / 0134 physical cockpit surface response (true PBR AO, cabin-enclosure
// hemisphere occlusion, subtle organic patina, bevel-edge metallic wear, and crevice grime).
// Included by the variants CockpitRigidView.cs assembles (render_mode, NORMAL_MAPPED,
// VERTEX_TINT, TRANSPARENT, ALPHA_SCISSOR, HAS_AO_TEX, HAS_ORM_AO, COCKPIT_SURFACE).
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
#ifdef HAS_AO_TEX
uniform sampler2D texture_ao : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform vec4 ao_channel = vec4(1.0, 0.0, 0.0, 0.0);
uniform float ao_light_affect = 0.65;
#endif

varying vec3 local_pos;
varying vec3 local_normal;

#ifdef COCKPIT_SURFACE
float cp_hash3(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float cp_vnoise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = cp_hash3(i);
	float n100 = cp_hash3(i + vec3(1.0, 0.0, 0.0));
	float n010 = cp_hash3(i + vec3(0.0, 1.0, 0.0));
	float n110 = cp_hash3(i + vec3(1.0, 1.0, 0.0));
	float n001 = cp_hash3(i + vec3(0.0, 0.0, 1.0));
	float n101 = cp_hash3(i + vec3(1.0, 0.0, 1.0));
	float n011 = cp_hash3(i + vec3(0.0, 1.0, 1.0));
	float n111 = cp_hash3(i + vec3(1.0, 1.0, 1.0));
	return mix(
		mix(mix(n000, n100, f.x), mix(n010, n110, f.x), f.y),
		mix(mix(n001, n101, f.x), mix(n011, n111, f.x), f.y),
		f.z
	);
}
#endif

void vertex() {
	MODELVIEW_MATRIX[3] = cockpit_rigid_origin(MODELVIEW_MATRIX[3]);
	UV = UV * uv1_scale.xy + uv1_offset.xy;
	local_pos = VERTEX;
	local_normal = normalize(NORMAL);
}

void fragment() {
	vec4 base = texture(texture_albedo, UV);
	vec4 rough_tex = texture(texture_roughness, UV);
	float met = dot(texture(texture_metallic, UV), metallic_channel) * metallic;
	float rough = dot(rough_tex, roughness_channel) * roughness;
	vec3 col = albedo.rgb * base.rgb;

#ifdef COCKPIT_SURFACE
	// True PBR ambient occlusion: combine baked vertex ContactAO (when present), ORM/AO
	// micro-occlusion, and physical cabin-enclosure hemisphere shadowing so crevices and
	// lower tub surfaces stop glowing with unoccluded outdoor sky-dome IBL.
	float contact_ao = 1.0;
#ifdef VERTEX_TINT
	float v_luma = clamp(dot(COLOR.rgb, vec3(0.3333, 0.3333, 0.3334)), 0.0, 1.0);
	// Cockpit builders clamp vertex AO around [0.42..1.0]; expand into a physically deep
	// crevice range for PBR AO while keeping diffuse tint balanced so shadows never crush black.
	contact_ao = smoothstep(0.42, 0.98, v_luma);
	col *= mix(COLOR.rgb, vec3(1.0), 0.22);
#endif
	float tex_ao = 1.0;
#ifdef HAS_AO_TEX
	tex_ao = clamp(dot(texture(texture_ao, UV), ao_channel), 0.0, 1.0);
#elif defined(HAS_ORM_AO)
	// glTF ORM packs micro-AO in the red channel of the roughness/metallic map.
	tex_ao = mix(0.58, 1.0, clamp(rough_tex.r, 0.0, 1.0));
#endif
	float cabin_height = mix(0.66, 1.0, smoothstep(0.06, 0.80, local_pos.y));
	float cabin_hemi = mix(0.80, 1.0, clamp(local_normal.y * 0.5 + 0.5, 0.0, 1.0));
	float ao = clamp(mix(0.25, 1.0, contact_ao) * tex_ao * cabin_height * cabin_hemi, 0.20, 1.0);
	AO = ao;
#ifdef HAS_AO_TEX
	AO_LIGHT_AFFECT = max(ao_light_affect, 0.56);
#else
	AO_LIGHT_AFFECT = 0.56;
#endif

	// Continuous 3D multi-scale patina, leather/enamel sheen breakup, and subtle curvature
	// bevel wear ("used" wartime finish per Spec 0080, never heavy toy-like chipping).
	float macro = cp_vnoise(local_pos * 18.0);
	float fine = cp_vnoise(local_pos * 135.0 + vec3(3.1, 1.7, 5.4));
	float oil_mottle = macro * 0.65 + fine * 0.35;

	// Recessed contact grease & airfield dust inside corners and panel seams.
	float grime = 1.0 - smoothstep(0.24, 0.72, mix(0.22, 1.0, contact_ao) * tex_ao);
	float dirt_mask = clamp(grime * (0.65 + 0.50 * oil_mottle) * 0.52, 0.0, 0.68);
	vec3 grease_col = vec3(0.038, 0.035, 0.030);

	// Curvature bevel edge wear: painted metal frames, bezels & brackets show fine scuffed
	// bare aluminum along convex normal edges; organic leather/rubber stay dielectric.
	float geom_edge = smoothstep(0.055, 0.25, length(fwidth(NORMAL)));
	float exposed = smoothstep(0.55, 0.95, contact_ao);
	float painted_or_metal = clamp(smoothstep(0.02, 0.08, met) + (1.0 - smoothstep(0.56, 0.72, rough)) * 0.68, 0.0, 1.0);
	float chip_noise = smoothstep(0.45, 0.80, macro * 0.52 + fine * 0.48);
	float edge_wear = clamp(geom_edge * exposed * chip_noise * painted_or_metal * 0.56, 0.0, 0.54);

	// Organic leather/rubber micro-creasing & hand-rubbed sheen variation on soft pads,
	// plus material-class differentiation: painted satin frames vs anodized/Bakelite bezels
	// vs brushed bare alloy vs matte leather/rubber grips (Spec 0080).
	float soft_dielectric = (1.0 - smoothstep(0.02, 0.08, met)) * smoothstep(0.54, 0.74, rough);
	float bare_alloy = smoothstep(0.52, 0.74, met);
	float glossy_bezel = (1.0 - smoothstep(0.02, 0.14, met)) * (1.0 - smoothstep(0.32, 0.46, rough));
	float satin_painted = smoothstep(0.03, 0.12, met) * (1.0 - smoothstep(0.40, 0.56, met)) * (1.0 - smoothstep(0.62, 0.78, rough));
	float sheen_var = (oil_mottle - 0.5) * mix(0.14, 0.22, soft_dielectric);

	// Directional brushed grain on bare metallic levers, linkages & structural channels.
	float brush_g = 0.0;
	if (bare_alloy > 0.02) {
		brush_g = (cp_vnoise(vec3(local_pos.x * 210.0, local_pos.y * 42.0, local_pos.z * 210.0)) - 0.5) * bare_alloy;
	}

	col *= 1.0 + (oil_mottle - 0.5) * 0.14 + brush_g * 0.14;
	col = mix(col, grease_col, dirt_mask * 0.34);
	col = mix(col, vec3(0.56, 0.58, 0.56), edge_wear * 0.65);

	rough = clamp(
		mix(rough + sheen_var + brush_g * 0.12 + dirt_mask * 0.08, 0.26, edge_wear * 0.82),
		0.16, 0.96);
	met = clamp(
		mix(met * (1.0 - dirt_mask * 0.58), max(met, 0.80), edge_wear * 0.82),
		0.0, 0.92);
	SPECULAR = mix(specular, max(specular, 0.60), max(max(edge_wear, satin_painted * 0.45), glossy_bezel * 0.60));
	CLEARCOAT = clamp((satin_painted * 0.16 + glossy_bezel * 0.24) * (1.0 - dirt_mask * 0.70) * (1.0 - edge_wear * 0.85), 0.0, 0.30);
	CLEARCOAT_ROUGHNESS = mix(0.28, 0.20, glossy_bezel);
#else
#ifdef VERTEX_TINT
	col *= COLOR.rgb;
#endif
	// Keep dial atlases, placards, and illuminated lamps razor-sharp with subtle cabin depth.
	AO = mix(0.72, 1.0, smoothstep(0.10, 0.75, local_pos.y));
	AO_LIGHT_AFFECT = 0.22;
	SPECULAR = specular;
#endif

	ALBEDO = col;
#ifdef TRANSPARENT
	ALPHA = albedo.a * base.a;
#ifdef ALPHA_SCISSOR
	ALPHA_SCISSOR_THRESHOLD = alpha_scissor_threshold;
#endif
#endif
	METALLIC = met;
	ROUGHNESS = rough;
	vec3 glow = texture(texture_emission, UV).rgb;
	EMISSION = (emission_multiply ? emission.rgb * glow : emission.rgb + glow) * emission_energy;
#ifdef NORMAL_MAPPED
	NORMAL_MAP = texture(texture_normal, UV).rgb;
#ifdef COCKPIT_SURFACE
	NORMAL_MAP_DEPTH = normal_scale * 1.18;
#else
	NORMAL_MAP_DEPTH = normal_scale;
#endif
#endif
}
