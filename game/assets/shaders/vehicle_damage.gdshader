shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;

// Spec 0088 Phase 4: Shared PBR damage shader for bombed/destroyed ground vehicle & train GLBs
// (ADR-0042). Replaces flat dark tinting with directional blast denting/chassis sag, soot &
// heat-blistered paint scorch gradients, decaying incandescent internal ember cracks under AgX,
// top-4 analytic blast bounce lighting, and volumetric cloud shadows.
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// Works on BOTH individual GLB MeshInstance3D nodes (via instance uniforms, 1 shared material)
// AND MultiMesh pools (via INSTANCE_CUSTOM = (damage, scorch, ember_heat, blast_sag)):
//   damage_amount   : [0..1] overall wreck charring / rust / blistered paint
//   scorch_amount   : [0..1] directional soot gradient & smoke streaks
//   ember_heat      : [0..1] internal glowing engine/hull ember cracks (decays smoothly under AgX)
//   blast_sag       : [0..1] directional hull denting & roof/chassis sag
//   blast_dir_local : unit direction from blast epicenter toward vehicle in local space
//   damage_seed     : [0..1] deterministic per-vehicle seed

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform bool has_albedo_tex = false;
uniform vec4 base_color : source_color = vec4(0.32, 0.34, 0.28, 1.0);
uniform float base_roughness : hint_range(0.05, 1.0) = 0.68;
uniform float base_metallic : hint_range(0.0, 1.0) = 0.22;

// Per-instance damage controls (zero material duplication across all wrecked vehicles/trains).
instance uniform float damage_amount : hint_range(0.0, 1.0) = 0.0;
instance uniform float scorch_amount : hint_range(0.0, 1.0) = 0.0;
instance uniform float ember_heat : hint_range(0.0, 1.0) = 0.0;
instance uniform float blast_sag : hint_range(0.0, 1.0) = 0.0;
instance uniform vec3 blast_dir_local = vec3(0.0, 1.0, 0.0);
instance uniform float damage_seed = 0.0;

// Atmosphere / HDR emission / weather / top-4 blast bounce lights.
uniform float hdr_emission_scale = 1.0;
uniform float reduce_flashes : hint_range(0.0, 1.0) = 0.0;
uniform float weather_wetness = 0.0;
uniform vec4 blast_light_pos_rad[4];    // xyz = pos (m), w = effective radius (m, <= 0 inactive)
uniform vec4 blast_light_col_energy[4]; // rgb = linear blackbody color, w = HDR bounce energy

#include "cloud_shadow_map.gdshaderinc"

varying vec3 v_world_pos;
varying vec3 v_world_nrm;
varying vec3 v_local_pos;
varying vec3 v_local_nrm;
varying vec4 v_dmg_pack; // x=damage, y=scorch, z=ember_heat, w=blast_sag

float hash31(vec3 p) {
	p = fract(p * vec3(127.1, 311.7, 74.7));
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	return mix(mix(nx00, nx10, f.y), mix(nx01, nx11, f.y), f.z);
}

vec3 blackbody_ember_hdr(float temp_k) {
	float t = clamp((temp_k - 850.0) / 1850.0, 0.0, 1.0);
	if (t <= 0.001) {
		return vec3(0.0);
	}
	vec3 c_cherry = vec3(0.95, 0.08, 0.007);
	vec3 c_orange = vec3(1.00, 0.36, 0.045);
	vec3 c_gold = vec3(1.00, 0.72, 0.28);
	vec3 chroma = mix(c_cherry, c_orange, smoothstep(0.0, 0.45, t));
	chroma = mix(chroma, c_gold, smoothstep(0.42, 1.0, t));
	return chroma * mix(0.25, 7.5, pow(t, 2.45));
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
		float ndl = clamp(dot(world_nrm, ldir) * 0.75 + 0.25, 0.0, 1.0);
		accum += blast_light_col_energy[i].rgb * (energy * att * ndl);
	}
	return accum;
}

void vertex() {
	float dmg = clamp(max(damage_amount, INSTANCE_CUSTOM.r), 0.0, 1.0);
	float scr = clamp(max(scorch_amount, INSTANCE_CUSTOM.g), 0.0, 1.0);
	float emb = clamp(max(ember_heat, INSTANCE_CUSTOM.b), 0.0, 1.0);
	float sag = clamp(max(blast_sag, INSTANCE_CUSTOM.a), 0.0, 1.0);
	v_dmg_pack = vec4(dmg, scr, emb, sag);

	vec3 p = VERTEX;
	vec3 n = NORMAL;
	if (sag > 0.001) {
		vec3 bdir = length(blast_dir_local) > 1e-4 ? normalize(blast_dir_local) : vec3(0.0, 1.0, 0.0);
		float n_dent = vnoise3(p * 1.65 + vec3(damage_seed * 19.3, 4.1, -damage_seed * 11.7));
		// Inward hull crush on blast-facing faces + crumpled sheet-metal warp + collapsed suspension sag.
		float facing_blast = clamp(dot(n, -bdir), 0.0, 1.0);
		float h_w = smoothstep(0.18, 1.65, p.y);
		float crush = (facing_blast * 0.16 + (n_dent - 0.5) * 0.14) * sag * (0.35 + 0.65 * h_w);
		p -= n * crush;
		p.y -= (0.08 + 0.14 * n_dent) * sag * h_w;
		VERTEX = p;
	}

	v_local_pos = VERTEX;
	v_local_nrm = normalize(n);
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_nrm = normalize(mat3(MODEL_MATRIX) * v_local_nrm);
}

void fragment() {
	float dmg = v_dmg_pack.x;
	float scr = v_dmg_pack.y;
	float emb = v_dmg_pack.z;
	float sag = v_dmg_pack.w;

	vec3 col = base_color.rgb * COLOR.rgb;
	if (has_albedo_tex) {
		col *= texture(albedo_tex, UV).rgb;
	}
	float rough = base_roughness;
	float metal = base_metallic;

	vec3 n_world = normalize(v_world_nrm);
	float eff_scorch = max(scr, dmg * 0.85);

	// Procedural scorch mottling, heat-blistered oxidised rust, and internal ember fissures.
	float n1 = 0.5;
	float n2 = 0.5;
	float crack = 0.0;
	if (eff_scorch > 0.001 || emb > 0.001 || dmg > 0.001) {
		vec3 sp = v_local_pos * 1.45 + vec3(damage_seed * 23.1, -damage_seed * 13.7, damage_seed * 31.3);
		n1 = vnoise3(sp);
		n2 = vnoise3(sp * 3.1 + vec3(n1 * 1.35));
		float mottle = n1 * 0.62 + n2 * 0.38;
		crack = 1.0 - smoothstep(0.0, 0.16, abs(n2 - 0.5));

		vec3 bdir = length(blast_dir_local) > 1e-4 ? normalize(blast_dir_local) : vec3(0.0, 1.0, 0.0);
		float blast_face = clamp(dot(normalize(v_local_nrm), -bdir) * 0.5 + 0.5, 0.0, 1.0);
		// Vertical upward soot streaks rising from breached hatches/engine bays.
		float height_soot = 1.0 - smoothstep(0.15, 2.8, v_local_pos.y);

		// Burnt rust-oxide undercoat where paint blistered off.
		vec3 rust_oxide = vec3(0.145, 0.062, 0.028) * (0.70 + 0.60 * mottle);
		float rust_w = clamp(dmg * smoothstep(0.32, 0.82, mottle) * 0.68, 0.0, 0.72);
		col = mix(col, rust_oxide, rust_w);

		// Carbonized soot & scorch gradient.
		float soot = clamp(
			eff_scorch * (0.38 + 0.42 * mottle + 0.28 * blast_face + 0.22 * height_soot),
			0.0, 0.94);
		vec3 soot_col = vec3(0.015, 0.014, 0.013);
		col = mix(col, soot_col, soot);

		rough = mix(rough, 0.96, clamp(max(soot * 0.92, rust_w * 0.80), 0.0, 1.0));
		metal = mix(metal, 0.04, clamp(soot * 0.85, 0.0, 1.0));
	}

	if (weather_wetness > 0.001) {
		col *= mix(1.0, 0.78, weather_wetness);
		rough = mix(rough, 0.34, weather_wetness * (1.0 - eff_scorch * 0.55) * 0.55);
	}

	float cs_w = 0.0;
	if (cloud_shadow_map_enabled > 0.5) {
		cs_w = sample_volumetric_cloud_shadow(v_world_pos);
		if (cs_w > 0.001) {
			col *= mix(vec3(1.0), vec3(0.45, 0.52, 0.62), cs_w);
		}
	}

	// Top-4 analytic blast-core bounce light + decaying internal incandescent ember cracks.
	vec3 emiss = col * eval_blast_bounce(v_world_pos, n_world) * 0.85;
	if (emb > 0.004) {
		float flash_clamp = mix(1.0, 0.55, reduce_flashes);
		float exp_scale = clamp(hdr_emission_scale, 0.25, 6.0) * flash_clamp;
		// Embers concentrate in hull seams, hatch crevices, and lower engine deck.
		float crevice_mask = clamp(crack * 0.82 + smoothstep(0.55, 0.92, n2) * 0.32, 0.0, 1.0);
		float hull_core = 1.0 - smoothstep(0.6, 2.4, length(v_local_pos.xz));
		float hot_w = crevice_mask * mix(0.45, 1.0, hull_core) * emb;
		float temp_k = mix(880.0, 2480.0, clamp(hot_w * 1.25, 0.0, 1.0));
		emiss += blackbody_ember_hdr(temp_k) * hot_w * exp_scale;
	}

	ALBEDO = col;
	ROUGHNESS = rough;
	METALLIC = metal;
	SPECULAR = mix(0.45, 0.06, eff_scorch) * (1.0 - cs_w * 0.65);
	if (dot(emiss, emiss) > 1e-7) {
		EMISSION = emiss;
	}
}
