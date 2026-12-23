shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"

// Spec 0088 Phase 3: GPU-instanced animated collapse proxy shader for breaking buildings,
// landmarks, shearing roof slabs, hinged bridge spans, dam monolith blocks, and strategic
// facility debris spawned by TargetDestructionAnimator & EntityDestructionFx (ADR-0042).
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// INSTANCE_CUSTOM: r = collapse progress (0..1: 0 = intact at shock arrival, 1 = collapsed/settled),
//                  g = collapse mode (0 = pancake/implode building,
//                                     1 = directional topple building/tower,
//                                     2 = shearing roof slab / corrugated sheet,
//                                     3 = hinged bridge span buckle,
//                                     4 = dam monolith / concrete spall block),
//                  b = per-proxy seed (0..1),
//                  a = scorch & dust intensity (0..1).
// COLOR:           rgb = linear material base albedo (matched to struck building/bridge/dam/tank),
//                  a = base roughness (0.25..0.98; <= 0.01 defaults to 0.88).

uniform float hdr_emission_scale = 1.0;
uniform float reduce_flashes : hint_range(0.0, 1.0) = 0.0;
uniform float weather_wetness = 0.0;

// Top-4 active analytic blast core bounce lights (world/RenderOrigin space).
uniform vec4 blast_light_pos_rad[4];    // xyz = pos (m), w = effective radius (m, <= 0 inactive)
uniform vec4 blast_light_col_energy[4]; // rgb = linear blackbody color, w = HDR bounce energy

#include "cloud_shadow_map.gdshaderinc"

varying vec4 v_custom;
varying vec4 v_color;
varying vec3 v_world_pos;
varying vec3 v_local_pos;
varying vec3 v_scale_xyz;
varying float v_fracture_stress;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float hash31(vec3 p) {
	p = fract(p * vec3(127.1, 311.7, 74.7));
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float vnoise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash12(i), hash12(i + vec2(1.0, 0.0)), u.x),
		mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x),
		u.y);
}

vec3 eval_blast_bounce(vec3 world_pos, vec3 world_nrm) {
	vec3 accum = vec3(0.0);
	for (int i = 0; i < 4; i++) {
		float rad = blast_light_pos_rad[i].w;
		float energy = blast_light_col_energy[i].w;
		if (rad <= 0.001 || energy <= 0.001) {
			continue;
		}
		vec3 to_l = blast_light_pos_rad[i].xyz - world_pos;
		float d = length(to_l);
		if (d >= rad) {
			continue;
		}
		float att = 1.0 - d / rad;
		att = att * att;
		vec3 ldir = d > 1e-4 ? (to_l / d) : vec3(0.0, 1.0, 0.0);
		float ndl = clamp(dot(world_nrm, ldir) * 0.72 + 0.28, 0.0, 1.0);
		accum += blast_light_col_energy[i].rgb * (energy * att * ndl);
	}
	return accum;
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_color = COLOR;

	float prog = clamp(v_custom.r, 0.0, 1.0);
	float mode = v_custom.g;
	float seed = v_custom.b;

	v_scale_xyz = vec3(
		max(length(MODEL_MATRIX[0].xyz), 0.25),
		max(length(MODEL_MATRIX[1].xyz), 0.25),
		max(length(MODEL_MATRIX[2].xyz), 0.25));

	vec3 p = VERTEX;
	float stress = 0.0;

	if (prog > 0.001) {
		// Deterministic per-vertex structural fracture jitter scaled by collapse progress.
		vec3 cell = floor(p * 3.5 + vec3(seed * 19.3, seed * 7.1, -seed * 13.7));
		vec3 j = vec3(
			hash31(cell + vec3(1.1, 2.3, 3.7)) - 0.5,
			hash31(cell + vec3(5.3, 7.1, 1.9)) - 0.5,
			hash31(cell + vec3(9.7, 3.1, 6.3)) - 0.5);

		if (mode < 0.5) {
			// Mode 0: Pancake / implode building — walls bow outward slightly while buckling down.
			float h_norm = clamp(p.y, 0.0, 1.2);
			float bow = sin(clamp(h_norm, 0.0, 1.0) * 3.14159) * prog * 0.12;
			p.xz += normalize(p.xz + vec2(1e-4, 0.0)) * bow + j.xz * (prog * 0.07);
			p.y -= abs(j.y) * prog * 0.06 * h_norm;
			stress = clamp(prog * (0.45 + 0.55 * h_norm), 0.0, 1.0);
		} else if (mode < 1.5) {
			// Mode 1: Directional topple — shear twist & masonry edge fracture.
			float h_norm = clamp(p.y, 0.0, 1.2);
			float shear = prog * prog * 0.09 * h_norm;
			p.x += shear * (seed < 0.5 ? 1.0 : -1.0) + j.x * prog * 0.06;
			p.z += j.z * prog * 0.06;
			stress = clamp(prog * (0.35 + 0.65 * h_norm), 0.0, 1.0);
		} else if (mode < 2.5) {
			// Mode 2: Shearing roof slab / corrugated factory sheet — subtle aerodynamic warp/flutter.
			float warp = sin(p.x * 5.0 + seed * 12.0 + prog * 7.0) * 0.05 * prog;
			p.y += warp + j.y * 0.035 * prog;
			stress = clamp(0.35 + prog * 0.55, 0.0, 1.0);
		} else if (mode < 3.5) {
			// Mode 3: Hinged bridge span buckle — mid-span parabolic sag & girder twist.
			float span_u = clamp(abs(p.z) * 2.0, 0.0, 1.0);
			float sag = (1.0 - span_u * span_u) * prog * 0.11;
			p.y -= sag;
			p += j * (prog * 0.04);
			stress = clamp(prog * (0.50 + 0.50 * (1.0 - span_u)), 0.0, 1.0);
		} else {
			// Mode 4: Dam monolith / concrete spall block — sharp fractured corners.
			p += j * (0.065 * (0.35 + 0.65 * prog));
			stress = clamp(0.45 + prog * 0.55, 0.0, 1.0);
		}
	}

	VERTEX = p;
	v_local_pos = p;
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_fracture_stress = stress;
}

void fragment() {
	float prog = clamp(v_custom.r, 0.0, 1.0);
	float mode = v_custom.g;
	float seed = v_custom.b;
	float scorch = clamp(v_custom.a, 0.0, 1.0);

	// Crisp flat-faceted normal from view-space derivatives for fractured masonry/concrete/steel.
	vec3 n_flat = normalize(cross(dFdx(VERTEX), dFdy(VERTEX)));
	if (dot(n_flat, VERTEX) > 0.0) {
		n_flat = -n_flat;
	}
	NORMAL = normalize(mix(NORMAL, n_flat, 0.68));
	vec3 n_world = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);

	// Metric local facade coordinates (matching WW2 European structure proportions).
	vec3 metric_p = v_local_pos * v_scale_xyz;
	bool is_top_face = abs(n_world.y) > 0.65;
	float along_m = abs(n_world.z) > abs(n_world.x) ? metric_p.x : metric_p.z;
	float up_m = metric_p.y + v_scale_xyz.y * 0.5;

	vec2 surf_uv = (is_top_face ? metric_p.xz : vec2(along_m, up_m))
		* 0.45 + vec2(seed * 27.3, -seed * 19.1);
	float n1 = vnoise2(surf_uv);
	float n2 = vnoise2(surf_uv * 2.85 + vec2(n1 * 1.25, seed * 11.7));
	float mottle = n1 * 0.62 + n2 * 0.38;
	// Thin dark hairline masonry fracture cracks (never neon orange lava!).
	float hairline_crack = (1.0 - smoothstep(0.0, 0.055, abs(n2 - 0.5))) * smoothstep(0.45, 0.85, n1);

	vec3 col = v_color.rgb * mix(0.84, 1.14, mottle);
	float rough = v_color.a > 0.01 ? clamp(v_color.a, 0.25, 0.98) : 0.88;

	// Architectural WW2 building & structural surface detail so proxies read as real structures.
	if (mode < 1.5) {
		// Modes 0 & 1: Collapsing WW2 buildings / towers.
		if (!is_top_face) {
			// Masonry / plaster horizontal floor cornice bands + dark blown-out window bays.
			float bay_w = 3.1;
			float floor_h = 3.0;
			vec2 cell = vec2((along_m + 30.0) / bay_w, max(up_m, 0.0) / floor_h);
			vec2 cf = fract(cell);
			float cornice = 1.0 - smoothstep(0.0, 0.08, min(cf.y, 1.0 - cf.y));
			col *= mix(1.0, 0.80, cornice * 0.55);

			// Recessed dark shattered window openings (skip very bottom plinth & top eave).
			if (up_m > 0.85 && up_m < v_scale_xyz.y - 0.65 && v_scale_xyz.y > 2.6) {
				float win_x = smoothstep(0.28, 0.33, cf.x) * (1.0 - smoothstep(0.67, 0.72, cf.x));
				float win_y = smoothstep(0.24, 0.29, cf.y) * (1.0 - smoothstep(0.72, 0.77, cf.y));
				float win_frame = smoothstep(0.24, 0.28, cf.x) * (1.0 - smoothstep(0.72, 0.76, cf.x))
					* smoothstep(0.20, 0.24, cf.y) * (1.0 - smoothstep(0.76, 0.80, cf.y));
				float win_in = win_x * win_y;
				// Dark interior cavity behind blown-out panes + soot plume above lintel.
				col = mix(col, col * 0.62, win_frame * (1.0 - win_in) * 0.65);
				col = mix(col, vec3(0.008, 0.008, 0.009), win_in * 0.92);
				rough = mix(rough, 0.96, win_in);
			}
			// Damp stone plinth & eave shadow line.
			col *= mix(0.68, 1.0, smoothstep(0.0, 1.6, up_m));
		} else {
			// Roof slate / terracotta tile course lines on upper roof deck.
			float course = step(0.50, fract(metric_p.x * 2.4 + metric_p.z * 0.4));
			col *= 0.90 + 0.12 * course;
		}
	} else if (mode < 2.5) {
		// Mode 2: Shearing roof slab / corrugated iron sheet — tile courses or corrugated flutes.
		float rib = sin(metric_p.x * 16.0 + seed * 12.0) * 0.5 + 0.5;
		float tile_row = step(0.55, fract(metric_p.z * 2.6));
		col *= mix(0.84, 1.12, rib * 0.55 + tile_row * 0.45);
	} else if (mode < 3.5) {
		// Mode 3: Hinged bridge span — riveted steel girder ribs / ashlar masonry deck joints.
		float girder = 1.0 - smoothstep(0.0, 0.14, abs(fract(metric_p.z * 0.45) - 0.5));
		col *= mix(1.0, 0.72, girder * 0.65);
	} else {
		// Mode 4: Dam monolith / concrete block — poured concrete lift joints & pale fracture dust.
		float lift = 1.0 - smoothstep(0.0, 0.08, abs(fract(up_m * 0.55) - 0.5));
		col *= mix(1.0, 0.78, lift * 0.55);
	}

	// Dark shadowed structural cracks & pale pulverized masonry/concrete fracture dust.
	col *= mix(1.0, 0.36, hairline_crack * (0.45 + 0.55 * v_fracture_stress));
	vec3 dust_col = mix(vec3(0.24, 0.22, 0.19), col * 1.15 + vec3(0.08), 0.35);
	float dust_w = clamp(v_fracture_stress * (0.24 + 0.38 * mottle) * (mode > 3.5 ? 0.78 : 0.52), 0.0, 0.68);
	col = mix(col, dust_col, dust_w);

	// Progressive dark blast soot mottling (strictly matte charcoal — never glowing neon stripes).
	float soot = clamp((scorch * 0.72 + prog * 0.26) * (0.40 + 0.60 * mottle), 0.0, 0.88);
	vec3 char_col = vec3(0.015, 0.013, 0.012);
	col = mix(col, char_col, soot);
	rough = mix(rough, 0.97, clamp(max(soot, dust_w), 0.0, 1.0));

	if (weather_wetness > 0.001) {
		col *= mix(1.0, 0.76, weather_wetness);
		rough = mix(rough, 0.44, weather_wetness * 0.45);
	}

	// Volumetric cloud shadow darkening.
	float cs_w = 0.0;
	if (cloud_shadow_map_enabled > 0.5) {
		cs_w = sample_volumetric_cloud_shadow(v_world_pos);
		if (cs_w > 0.001) {
			col *= mix(vec3(1.0), vec3(0.44, 0.51, 0.61), cs_w);
		}
	}

	// Dynamic top-4 analytic blast-core bounce light (catches fireball glow cleanly without fake lava stripes).
	vec3 emiss = col * eval_blast_bounce(v_world_pos, n_world) * 0.95;

	ALBEDO = col;
	ROUGHNESS = rough;
	METALLIC = (mode > 1.5 && mode < 3.5) ? 0.16 * (1.0 - soot) : 0.0;
	SPECULAR = mix(0.14, 0.03, soot) * (1.0 - cs_w * 0.65);
	if (dot(emiss, emiss) > 1e-7) {
		EMISSION = emiss;
	}
	FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
}
