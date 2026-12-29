shader_type spatial;

#include "res://assets/shaders/cockpit_rigid.gdshaderinc"

// Shared fleet cockpit finish shader (25 non-Spitfire-IX/P-51D aircraft).
// Smooth continuous multi-octave vnoise patina, geometry-curvature bevel edge wear
// weighted by UV2.x contact AO exposure, directional brushed metal grain, woven harness
// relief, and anti-aliased view-space micro-bump without blocky hash cells.

uniform vec3 paint : source_color;
uniform vec3 wear : source_color;
uniform float roughness = 0.6;
uniform float metalness = 0.0;
uniform float wrinkle = 0.3;
uniform bool micro_normal = true;
uniform float grain_scale = 520.0;
uniform float wear_amount = 0.32;
uniform float grime_strength = 0.40;
uniform float brushed = 0.0;
uniform float weave = 0.0;

varying vec3 local_pos;

float hash3(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float vnoise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash3(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash3(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash3(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash3(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash3(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash3(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash3(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash3(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	return mix(mix(nx00, nx10, f.y), mix(nx01, nx11, f.y), f.z);
}

void vertex() {
	MODELVIEW_MATRIX[3] = cockpit_rigid_origin(MODELVIEW_MATRIX[3]);
	local_pos = VERTEX;
}

void fragment() {
	float ao_uv = mix(0.24, 1.0, smoothstep(0.16, 0.96, UV2.x));
	float cabin_height = mix(0.70, 1.0, smoothstep(0.06, 0.76, local_pos.y));
	float ao = clamp(ao_uv * cabin_height, 0.20, 1.0);
	float grime = 1.0 - smoothstep(0.36, 0.88, UV2.x);
	AO = ao;
	AO_LIGHT_AFFECT = 0.55;

	// Smooth multi-scale organic patina & oil mottle (reusing 3 continuous octaves for low ALU).
	float macro = vnoise(local_pos * 18.0);
	float mid = vnoise(local_pos * 112.0 + vec3(3.1, 1.7, 5.4));
	float oil_mottle = macro * 0.65 + mid * 0.35;
	float tonal = (oil_mottle - 0.5) * 0.18;

	// Optional fine directional brushed/machined grain on bare steel, brass & alloy.
	float brush_g = 0.0;
	if (brushed > 0.01) {
		float b1 = vnoise(vec3(local_pos.x * 230.0, local_pos.y * 46.0, local_pos.z * 230.0));
		brush_g = (b1 - 0.5) * brushed;
	}

	// Anti-aliased smooth micro-pebble (crinkle enamel, leather, vulcanized rubber).
	vec3 p = local_pos * grain_scale;
	float pix = max(length(dFdx(p)), length(dFdy(p)));
	float cov = 1.0 - smoothstep(0.55, 1.65, pix);
	float fine = cov > 0.02 ? vnoise(p) : 0.5;
	float pebble = (fine * 0.65 + mid * 0.35) - 0.5;

	// Optional woven canvas relief (harness webbing).
	float cloth = 0.0;
	if (weave > 0.01 && cov > 0.02) {
		float wx = sin(local_pos.x * 1600.0) * sin(local_pos.y * 1600.0 + local_pos.z * 1600.0);
		cloth = wx * weave * cov;
	}

	// Geometry-curvature bevel edge wear weighted by UV2.x contact AO exposure:
	// convex metal folds, frame edges & rubbed levers catch scuffed bare-aluminum highlights.
	float exposed = smoothstep(0.80, 0.98, ao);
	float geom_edge = smoothstep(0.045, 0.24, length(fwidth(NORMAL)));
	float painted_metal = smoothstep(0.08, 0.18, metalness) * (1.0 - smoothstep(0.42, 0.58, metalness));
	float scuff_fine = mid * 0.55 + fine * 0.45;
	float scuff_patch = smoothstep(0.38, 0.76, macro);
	float edge_thresh = mix(0.75, 0.56, max(brushed * 0.60, geom_edge * (0.65 + 0.35 * painted_metal)));
	float edge_mask = max(exposed * 0.42, geom_edge * exposed * (0.72 + 0.28 * painted_metal));
	float edge_rub = clamp(
		smoothstep(edge_thresh, edge_thresh + 0.16, scuff_fine)
		* (0.35 + 0.65 * scuff_patch) * edge_mask * wear_amount
		* (1.0 + 0.55 * geom_edge),
		0.0, 1.0);

	// Recessed contact grease/grime accumulation in corners & screw pockets.
	float dirt_mask = clamp(grime * (0.68 + 0.48 * oil_mottle) * grime_strength, 0.0, 0.76);
	vec3 grease_col = vec3(0.055, 0.050, 0.042);

	vec3 base_col = paint * (1.0 + tonal * 0.70 + brush_g * 0.22 - 0.18 * grime
		+ (wrinkle * pebble * 0.34 + cloth * 0.16) * cov);
	base_col = mix(base_col, grease_col, dirt_mask * 0.32);
	ALBEDO = mix(base_col, wear, edge_rub * 0.72);

	// Material-family roughness separation: matte crinkle/leather/rubber vs satin enamel vs
	// glossy phenolic Bakelite/anodized bezels vs brushed bare metal & scuffed bevel highlights.
	float is_bare_metal = smoothstep(0.52, 0.72, metalness);
	float is_bezel = (1.0 - smoothstep(0.01, 0.06, metalness))
		* (1.0 - smoothstep(0.32, 0.44, roughness))
		* (1.0 - smoothstep(0.18, 0.30, wrinkle))
		* (1.0 - smoothstep(0.02, 0.12, weave));
	float is_soft_organic = (1.0 - smoothstep(0.01, 0.05, metalness)) * smoothstep(0.26, 0.42, wrinkle);
	float sheen_breakup = (macro - 0.5) * mix(0.14, 0.18, is_soft_organic) * max(painted_metal, is_soft_organic);
	float rough_base = roughness
		+ sheen_breakup
		+ 0.12 * wrinkle * pebble * cov
		+ 0.11 * (oil_mottle - 0.5)
		+ 0.14 * brush_g
		+ 0.08 * dirt_mask;
	float wear_rough = metalness >= 0.04 ? 0.26 : max(roughness - 0.14, 0.28);
	ROUGHNESS = clamp(mix(rough_base, wear_rough, edge_rub * 0.80), 0.16, 0.96);

	// Painted metal & structural frames chip to scuffed bare aluminum (~0.80 metallic);
	// organic/dielectric surfaces (leather, rubber, webbing, Bakelite) stay non-metallic.
	float met_base = metalness * (1.0 - dirt_mask * 0.65);
	float wear_met = metalness >= 0.04 ? max(metalness, 0.80) : metalness;
	METALLIC = clamp(mix(met_base, wear_met, edge_rub * 0.85), 0.0, 0.92);
	SPECULAR = mix(0.46, 0.64, max(max(painted_metal, is_bezel), brushed * 0.5));

	// Spec 0080 physical class response: satin resin coat on painted frames & Bakelite bezels,
	// procedural brushed grain on machined alloy/steel/brass (avoid hardware ANISOTROPY because
	// procedural cockpit meshes may omit UV tangents), zero coat on leather/rubber/webbing.
	float coat_amt = (painted_metal * 0.18 + is_bezel * 0.24) * (1.0 - dirt_mask * 0.72) * (1.0 - edge_rub * 0.85);
	CLEARCOAT = clamp(coat_amt, 0.0, 0.30);
	CLEARCOAT_ROUGHNESS = mix(0.28, 0.20, is_bezel);

	// Subtle fibrous grazing velvet lift on woven harness webbing so cloth reads distinct from rubber.
	if (weave > 0.05) {
		float ndv_w = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
		float fuzz = pow(1.0 - ndv_w, 3.0) * weave * 0.10;
		ALBEDO = clamp(ALBEDO + vec3(0.14, 0.125, 0.095) * fuzz, vec3(0.0), vec3(1.0));
	}

	if (micro_normal) {
		// Add mid-scale leather/rubber pebble & crease relief so close-up crash pads and
		// grips retain tactile grain even when ultra-fine grain_scale anti-aliases out.
		float is_soft = (1.0 - smoothstep(0.01, 0.05, metalness)) * smoothstep(0.28, 0.42, wrinkle);
		float leather_grain = is_soft > 0.01
			? (vnoise(local_pos * 185.0) * 0.60 + vnoise(local_pos * 64.0) * 0.40 - 0.5) * is_soft
			: 0.0;
		float relief = (0.00022 * wrinkle * pebble + 0.00016 * cloth + 0.00010 * brush_g) * cov
			+ 0.00048 * leather_grain;
		vec3 a = dFdx(VERTEX);
		vec3 b = dFdy(VERTEX);
		vec3 n = normalize(NORMAL);
		float det = dot(a, cross(b, n));
		if (abs(det) > 0.0000000001) {
			vec3 gradient = (cross(b, n) * dFdx(relief) + cross(n, a) * dFdy(relief)) / det;
			NORMAL = normalize(n - gradient);
		}
	}
}
