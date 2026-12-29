#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
// Packed authored landmark shader body (Spec 0029 Step 3 + Spec 0088 Phase 3 collapse).
// Protected project-original shader include (ADR-0015).
//
// Vertex attributes baked by tools/optimize_landmark_glbs.py:
//   COLOR.rgb : linear RGB base color (from glTF pbrMetallicRoughness.baseColorFactor)
//   UV.x      : roughnessFactor [0..1]
//   UV.y      : metallicFactor  [0..1]
//
// Spec 0088 Phase 3 opt-in animated landmark collapse (default collapse_progress == 0.0
// stays 100% unchanged for all intact and settled ruin landmarks):
//   collapse_progress  : [0..1] transition progress during 0.8-2.5 s collapse before ruin swap.
//   blast_origin_local : blast epicenter in landmark local space (m).
//   collapse_mode      : 0 = hybrid tilt + sink away from blast, 1 = vertical pancake/implode,
//                        2 = strong directional topple (spires/towers).

instance uniform float scorch_factor = 0.0;
instance uniform float collapse_progress = 0.0;
instance uniform vec3 blast_origin_local = vec3(0.0);
instance uniform float collapse_mode = 0.0;

// Optional top-4 active analytic blast core bounce lights (world/RenderOrigin space).
uniform vec4 blast_light_pos_rad[4];
uniform vec4 blast_light_col_energy[4];

varying vec3 v_lm_world_pos;
varying vec3 v_lm_world_nrm;
varying vec3 v_lm_stone_pos;
varying float v_lm_collapse_dust;

float landmark_hash31(vec3 p) {
	p = fract(p * vec3(127.1, 311.7, 74.7));
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float landmark_vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = p - i;
	f = f * f * (3.0 - 2.0 * f);
	float n000 = landmark_hash31(i);
	float n100 = landmark_hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = landmark_hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = landmark_hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = landmark_hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = landmark_hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = landmark_hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = landmark_hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	return mix(mix(nx00, nx10, f.y), mix(nx01, nx11, f.y), f.z);
}

vec3 landmark_linear_to_srgb(vec3 c) {
	vec3 clamped = max(c, vec3(0.0));
	vec3 lo = clamped * 12.92;
	vec3 hi = 1.055 * pow(clamped, vec3(1.0 / 2.4)) - vec3(0.055);
	return mix(lo, hi, step(vec3(0.0031308), clamped));
}

vec3 landmark_srgb_to_linear(vec3 c) {
	vec3 clamped = max(c, vec3(0.0));
	vec3 lo = clamped / 12.92;
	vec3 hi = pow((clamped + vec3(0.055)) / 1.055, vec3(2.4));
	return mix(lo, hi, step(vec3(0.04045), clamped));
}

void vertex() {
	float cp = clamp(collapse_progress, 0.0, 1.0);
	v_lm_collapse_dust = 0.0;

	if (cp > 0.0005) {
		vec3 v = VERTEX;
		float h = max(v.y, 0.0);
		vec2 away = v.xz - blast_origin_local.xz;
		float away_len = length(away);
		vec2 dir_xz = away_len > 0.05 ? (away / away_len) : vec2(1.0, 0.0);

		// Deterministic structural fracture tremor & masonry sag.
		vec3 cell = floor(v * 0.35);
		vec3 jitter = vec3(
			landmark_hash31(cell + vec3(1.3, 4.1, 2.7)) - 0.5,
			landmark_hash31(cell + vec3(6.7, 1.9, 5.3)) - 0.5,
			landmark_hash31(cell + vec3(3.1, 8.3, 9.1)) - 0.5);

		float ease = cp * cp;
		float tilt_amp = collapse_mode > 1.5 ? 0.62 : (collapse_mode > 0.5 ? 0.08 : 0.34);
		float sink_amp = collapse_mode > 1.5 ? 0.42 : (collapse_mode > 0.5 ? 0.78 : 0.64);

		// Upper sections tilt away from blast_origin_local while base pancakes smoothly into rubble.
		float lateral = h * tilt_amp * ease;
		v.x += dir_xz.x * lateral + jitter.x * (0.45 * cp);
		v.z += dir_xz.y * lateral + jitter.z * (0.45 * cp);
		v.y -= h * sink_amp * ease + abs(jitter.y) * (0.30 * cp);
		v.y = max(v.y, -2.5);

		VERTEX = v;
		v_lm_collapse_dust = cp;
	}

	v_lm_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_lm_world_nrm = normalize(mat3(MODEL_MATRIX) * NORMAL);
	vec3 lm_scale = vec3(
		length(MODEL_MATRIX[0].xyz),
		length(MODEL_MATRIX[1].xyz),
		length(MODEL_MATRIX[2].xyz));
	v_lm_stone_pos = VERTEX * lm_scale;
}

void fragment() {
	vec3 col = COLOR.rgb;
	float rough = UV.x;
	float metal = UV.y;
	float spec = 0.5;

#ifndef LANDMARK_FAR_CONTRAST
	// Close-range colour-only mineral stone & bedding grain on matte masonry
	// (0 texture taps, 0 NORMAL/ROUGHNESS writes so Ultra pre-pass drops it cleanly).
	float lm_dist = length(VERTEX);
	float grain_fade = (1.0 - smoothstep(320.0, 820.0, lm_dist))
		* smoothstep(0.76, 0.88, rough)
		* (1.0 - smoothstep(0.02, 0.10, metal));
	if (grain_fade > 0.005) {
		float lum_base = dot(col, vec3(0.2126, 0.7152, 0.0722));
		// Skip near-black recessed openings so shadows stay crisp.
		float mask = grain_fade * smoothstep(0.035, 0.095, lum_base);
		if (mask > 0.005) {
			vec3 sp = v_lm_stone_pos;
			// Coarse geological mottling (~3.8 m) + fine weathered stone pitting (~0.85 m)
			// + subtle horizontal bedding-plane variation along Y (0.95 m vertical pitch).
			float n_macro = landmark_vnoise3(sp * vec3(0.26, 0.42, 0.26)) - 0.5;
			float n_fine = landmark_vnoise3(sp * vec3(1.18, 1.55, 1.18) + vec3(17.3, 9.1, 23.7)) - 0.5;
			float mod_val = (0.62 * n_macro + 0.38 * n_fine) * (0.14 * mask);
			col = max(col * (1.0 + mod_val), vec3(0.0));
		}
	}
#endif

#ifdef LANDMARK_FAR_CONTRAST
	float lum = 0.2126 * col.r + 0.7152 * col.g + 0.0722 * col.b;
	float factor;
	if (lum < 0.24) {
		float t = clamp((lum - 0.10) / (0.24 - 0.10), 0.0, 1.0);
		float smooth_t = t * t * (3.0 - 2.0 * t);
		factor = 0.85 + (1.28 - 0.85) * smooth_t;
	} else {
		float t = clamp((lum - 0.24) / (0.48 - 0.24), 0.0, 1.0);
		float smooth_t = t * t * (3.0 - 2.0 * t);
		factor = 1.28 + (1.00 - 1.28) * smooth_t;
	}
	col = clamp(col * factor, vec3(0.0), vec3(0.90));
	rough = max(rough, 0.90);
#endif

	float eff_scorch = max(clamp(scorch_factor, 0.0, 1.0), v_lm_collapse_dust * 0.72);
	if (eff_scorch > 0.001) {
		vec3 srgb = landmark_linear_to_srgb(col);
		float luma = srgb.r * 0.299 + srgb.g * 0.587 + srgb.b * 0.114;
		vec3 soot_target = vec3(luma * 0.34 + 0.04, luma * 0.32 + 0.036, luma * 0.30 + 0.034);
		srgb = mix(srgb, soot_target, clamp(eff_scorch * 0.85, 0.25, 0.88));
		col = landmark_srgb_to_linear(srgb);
		rough = max(rough, 0.95);
		spec = 0.05;
	}

	if (v_lm_collapse_dust > 0.001) {
		// Masonry dust coating builds smoothly right before atomic handover to ruin mesh.
		vec3 dust = vec3(0.20, 0.185, 0.165);
		col = mix(col, dust, clamp(v_lm_collapse_dust * 0.52, 0.0, 0.60));
		rough = max(rough, 0.96);
	}

	// Optional analytic blast-core bounce light (skipped at ~zero cost when all radii <= 0).
	vec3 blast_emiss = vec3(0.0);
	for (int i = 0; i < 4; i++) {
		float rad = blast_light_pos_rad[i].w;
		float energy = blast_light_col_energy[i].w;
		if (rad <= 0.001 || energy <= 0.001) {
			continue;
		}
		vec3 to_l = blast_light_pos_rad[i].xyz - v_lm_world_pos;
		float d = length(to_l);
		if (d >= rad) {
			continue;
		}
		float att = 1.0 - d / rad;
		att = att * att;
		vec3 ldir = d > 1e-4 ? (to_l / d) : vec3(0.0, 1.0, 0.0);
		float ndl = clamp(dot(normalize(v_lm_world_nrm), ldir) * 0.72 + 0.28, 0.0, 1.0);
		blast_emiss += col * blast_light_col_energy[i].rgb * (energy * att * ndl * 0.75);
	}

	ALBEDO = col;
	ROUGHNESS = rough;
	METALLIC = metal;
	SPECULAR = spec;
	if (dot(blast_emiss, blast_emiss) > 1e-7) {
		EMISSION = blast_emiss;
	}
	FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
	direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
