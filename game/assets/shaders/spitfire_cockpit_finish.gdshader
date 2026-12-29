shader_type spatial;

#include "res://assets/shaders/cockpit_rigid.gdshaderinc"

// Dedicated showcase cockpit finish shader for Spitfire LF Mk IX.
// Smooth continuous multi-octave wrinkle enamel, per-zone operational grime
// (footwell/pedal mud & boot-scuffing, side-console oily patina, hand-rubbed
// controls), brushed bare metal variation, and realistic contact-AO crevices
// without uniform satin CG metal or blocky hash speckle.

uniform vec3 paint : source_color;
uniform vec3 wear : source_color;
uniform float roughness = 0.58;
uniform float metalness = 0.12;
uniform float wrinkle = 0.25;
uniform float grain_scale = 520.0;
uniform float wear_amount = 0.35;
uniform float grime_strength = 0.45;
uniform float weave = 0.0;
uniform float brushed = 0.0;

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
	// Grounded contact AO + cabin-enclosure height falloff: deep panel recesses and
	// footwells drop into physical shadow without crushing dawn instrument legibility.
	float ao_uv = mix(0.20, 1.0, smoothstep(0.16, 0.96, UV2.x));
	float cabin_height = mix(0.68, 1.0, smoothstep(0.06, 0.76, local_pos.y));
	float ao = clamp(ao_uv * cabin_height, 0.16, 1.0);
	float grime = 1.0 - smoothstep(0.36, 0.88, UV2.x);
	AO = ao;
	AO_LIGHT_AFFECT = 0.62;

	// Godot cockpit local frame: X = starboard (+right), Y = up, Z = aft (-Z forward).
	// Spatially authentic operational wear zones:
	// - Footwell / pedals / stirrups / heel treads (Y < 0.14): boot scuffing & airfield mud/dust!
	// - Side consoles (|X| > 0.20, Y < 0.48): oily hand grime in corners & rubbed brackets!
	float footwell_zone = 1.0 - smoothstep(-0.02, 0.18, local_pos.y);
	float console_zone = smoothstep(0.18, 0.30, abs(local_pos.x)) * (1.0 - smoothstep(0.42, 0.54, local_pos.y));

	// Multi-scale organic patina & oily blotch noise
	float macro = vnoise(local_pos * 14.0) * 0.60 + vnoise(local_pos * 44.0) * 0.40;
	float oil_mottle = vnoise(local_pos * 28.0 + vec3(7.1, 3.4, 11.2));
	float tonal = (macro - 0.5) * 0.20;

	// Optional fine directional machined/brushed grain on bare steel, brass & fasteners
	float brush_g = 0.0;
	if (brushed > 0.01) {
		float b1 = vnoise(vec3(local_pos.x * 240.0, local_pos.y * 42.0, local_pos.z * 240.0));
		float b2 = vnoise(vec3(local_pos.x * 48.0, local_pos.y * 260.0, local_pos.z * 48.0));
		brush_g = ((b1 * 0.55 + b2 * 0.45) - 0.5) * brushed;
	}

	// Smooth 2-octave fine pebble / crackle enamel / rubber micro-texture
	vec3 p = local_pos * grain_scale;
	float pix = max(length(dFdx(p)), length(dFdy(p)));
	float cov = 1.0 - smoothstep(0.55, 1.65, pix);
	float fine1 = vnoise(p);
	float fine2 = vnoise(p * 2.15 + 17.3);
	float pebble = (fine1 * 0.65 + fine2 * 0.35) - 0.5;

	// Optional woven canvas micro-relief (Sutton harness webbing)
	float cloth = 0.0;
	if (weave > 0.01) {
		float wx = sin(local_pos.x * 1600.0) * sin(local_pos.y * 1600.0 + local_pos.z * 1600.0);
		cloth = wx * weave * cov;
	}

	// Physically plausible edge & boot-scuff wear: crisp fine micro-scratches on
	// exposed AO corners, bevelled stamped-metal edges (normal curvature), and footboard heel tracks.
	float exposed = smoothstep(0.84, 0.99, ao);
	float geom_edge = smoothstep(0.045, 0.24, length(fwidth(NORMAL)));
	float painted_metal = smoothstep(0.16, 0.24, metalness) * (1.0 - smoothstep(0.45, 0.60, metalness));
	float heel_track = footwell_zone * smoothstep(0.08, 0.13, abs(local_pos.x)) * (1.0 - smoothstep(0.22, 0.27, abs(local_pos.x)));
	float scuff_fine = vnoise(local_pos * 105.0) * 0.52 + vnoise(local_pos * 270.0) * 0.48;
	float scuff_patch = smoothstep(0.44, 0.76, vnoise(local_pos * 22.0 + vec3(3.1, 1.7, 5.4)));
	float edge_thresh = mix(0.74, 0.58, max(max(heel_track, brushed * 0.65), geom_edge * painted_metal * 0.90));
	float edge_mask = max(exposed, geom_edge * (0.55 + 0.45 * painted_metal));
	float edge_rub = clamp(
		smoothstep(edge_thresh, edge_thresh + 0.15, scuff_fine) * (0.35 + 0.65 * scuff_patch) * edge_mask * wear_amount
		* (1.0 + 0.55 * heel_track + 0.20 * console_zone + 0.45 * geom_edge * painted_metal),
		0.0, 1.0
	);

	// Per-part dirt & oily grease accumulation (heaviest in footwell grooves & side-console crevices!)
	float dirt_mask = clamp(
		(grime * (0.68 + 0.50 * oil_mottle) + footwell_zone * 0.28 * smoothstep(0.48, 0.84, oil_mottle)
		+ console_zone * 0.26 * grime) * grime_strength,
		0.0, 0.82
	);
	vec3 dust_col = vec3(0.22, 0.19, 0.14);    // dried grass/mud airfield boot dust
	vec3 grease_col = vec3(0.05, 0.045, 0.038); // dark hydraulic oil & grease in console crevices

	vec3 base_col = paint * (1.0 + tonal * 0.72 + brush_g * 0.24 - 0.18 * grime + (wrinkle * pebble * 0.36 + cloth * 0.16) * cov);
	vec3 grime_tint = mix(grease_col, dust_col, footwell_zone * 0.70);
	base_col = mix(base_col, grime_tint, dirt_mask * 0.34);

	ALBEDO = mix(base_col, wear, edge_rub * 0.70);

	// Rich material-family roughness & Spec 0080 physical class separation:
	// matte rubber/leather/webbing vs satin painted metal frames vs glossy Bakelite bezels vs brushed alloy.
	float is_bare_metal = smoothstep(0.52, 0.72, metalness);
	float is_bezel = (1.0 - smoothstep(0.01, 0.06, metalness))
		* (1.0 - smoothstep(0.32, 0.44, roughness))
		* (1.0 - smoothstep(0.18, 0.30, wrinkle))
		* (1.0 - smoothstep(0.02, 0.12, weave));
	float is_soft_organic = (1.0 - smoothstep(0.01, 0.05, metalness)) * smoothstep(0.26, 0.42, wrinkle);
	float sheen_breakup = (vnoise(local_pos * 19.0 + vec3(2.3, 5.1, 8.7)) - 0.5) * 0.18 * max(painted_metal, is_soft_organic * 0.85);
	float rough_var = roughness
		+ sheen_breakup
		+ 0.14 * wrinkle * pebble * cov
		+ 0.13 * (macro - 0.5)
		+ 0.16 * brush_g
		+ 0.24 * dirt_mask * footwell_zone
		- 0.10 * dirt_mask * console_zone  // oily console grime slightly glossier
		- 0.28 * edge_rub;
	ROUGHNESS = clamp(rough_var, 0.16, 0.96);

	// Bare metal stays metallic on scuffed high points, drops metallic where covered by mud/dust!
	float met_base = metalness * (1.0 - dirt_mask * 0.72);
	float wear_met = metalness >= 0.04 ? max(metalness, 0.84) : metalness;
	METALLIC = clamp(mix(met_base, wear_met, edge_rub * 0.82), 0.0, 0.92);
	SPECULAR = mix(0.48, 0.66, max(max(painted_metal, is_bezel), brushed * 0.5));

	// Satin enamel & Bakelite bezel clearcoat catches cockpit sky-probe highlights cleanly;
	// brushed bare alloy/steel/brass get procedural brushed grain + normal relief (avoid hardware
	// ANISOTROPY because procedural cockpit cylinders/brackets may lack UV tangents).
	float frame_coat = (painted_metal * 0.18 + is_bezel * 0.24) * (1.0 - dirt_mask * 0.74) * (1.0 - edge_rub * 0.85);
	CLEARCOAT = clamp(frame_coat, 0.0, 0.30);
	CLEARCOAT_ROUGHNESS = mix(0.28, 0.20, is_bezel);

	if (weave > 0.05) {
		float ndv_w = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
		float fuzz = pow(1.0 - ndv_w, 3.0) * weave * 0.10;
		ALBEDO = clamp(ALBEDO + vec3(0.14, 0.125, 0.095) * fuzz, vec3(0.0), vec3(1.0));
	}

	// Subtle view-space micro-bump from pebble enamel, tactile leather/rubber grain, cloth weave & brushing.
	float leather_grain = is_soft_organic > 0.01
		? (vnoise(local_pos * 180.0) * 0.60 + vnoise(local_pos * 62.0) * 0.40 - 0.5) * is_soft_organic
		: 0.0;
	float relief = (0.00018 * wrinkle * pebble + 0.00014 * cloth + 0.00009 * brush_g) * cov
		+ 0.00042 * leather_grain;
	vec3 a = dFdx(VERTEX);
	vec3 b = dFdy(VERTEX);
	vec3 n = normalize(NORMAL);
	float det = dot(a, cross(b, n));
	if (abs(det) > 0.0000000001) {
		vec3 gradient = (cross(b, n) * dFdx(relief) + cross(n, a) * dFdy(relief)) / det;
		NORMAL = normalize(n - gradient);
	}
}
