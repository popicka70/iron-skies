// Shared fleet layered exterior airframe PBR + battle-damage shader core (Spec 0080 / Spec 0071).
// Protected project-original shader (ADR-0015). All rights reserved — never label CC BY.
//
// Included by:
//   - airframe_exterior_pbr.gdshader (cull_back, intact LOD0, full hardware Early-Z, NextPass hull inside)
//   - airframe_damaged.gdshader      (cull_disabled + AIRFRAME_FRACTURE_CUTS, LOD1/2 + detached LOD0)
//
// Coordinates are aircraft model-local Godot space (+X right, +Y up, -Z forward).

#include "res://assets/shaders/atmosphere.gdshaderinc"
#include "res://assets/shaders/ground_weather.gdshaderinc"

// Source glTF / StandardMaterial3D PBR maps and scalar multipliers.
uniform sampler2D albedo_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic;
uniform sampler2D roughness_tex : hint_default_white, filter_linear_mipmap;
uniform sampler2D metallic_tex : hint_default_white, filter_linear_mipmap;
uniform sampler2D ao_tex : hint_default_white, filter_linear_mipmap;
uniform vec4 albedo_color : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float roughness_val = 0.65;
uniform float metallic_val = 0.15;
uniform float normal_scale = 1.0;
uniform bool has_albedo_tex = false;
uniform bool has_normal_tex = false;
uniform bool has_roughness_tex = false;
uniform bool has_metallic_tex = false;
uniform bool has_ao_tex = false;
uniform bool same_orm_tex = false; // true when roughness_tex packs glTF ORM (.r=AO, .g=R, .b=M)

// Surface role: 0 = airframe 4K skin, 1 = painted hardware, 2 = machined metal, 3 = rubber tyre.
uniform int material_mode = 0;

// Spec 0080 per-aircraft finish uniforms (uploaded once from AircraftMaterialFinishModel).
// finish_rough_params = (roughness_scale, roughness_min, roughness_max, bare_metal_rough_target)
uniform vec4 finish_rough_params = vec4(0.68, 0.24, 0.88, 0.28);
// finish_coat_params  = (clearcoat_strength, clearcoat_roughness, specular_strength, sky_fresnel_boost)
uniform vec4 finish_coat_params = vec4(0.30, 0.22, 0.60, 0.12);
// finish_skin_params  = (skin_waviness, rib_spacing_m, panel_variation, brushed_anisotropy)
uniform vec4 finish_skin_params = vec4(0.25, 0.44, 0.036, 0.0);
// finish_wear_params  = (edge_wear, exhaust_oil, grime, fabric_control_blend)
uniform vec4 finish_wear_params = vec4(0.42, 0.56, 0.44, 0.50);
// finish_bounds       = (wing_root_x, nose_z, tail_fabric_z, half_span)
uniform vec4 finish_bounds = vec4(0.75, -3.2, 2.4, 5.6);

// Per-instance deterministic wear & wetness (shared MergedMeshCache across formation aircraft!).
// x = wear_scale (0.35 New / 1.0 Used / 1.55 Worn), y = wear_seed [0..100), z = wetness_override [0..1], w = unused.
instance uniform vec4 instance_wear : instance_index(0) = vec4(1.0, 0.0, 0.0, 0.0);

// Battle damage uniforms (AirframeDamageVisualModel.ComputeShaderUniforms).
uniform uint detached_mask = 0u;
uniform vec4 wing_cut_x = vec4(-0.6, -2.5, 0.6, 2.5);   // (innerL, outerL, innerR, outerR)
uniform vec4 tail_cut_zy = vec4(2.2, 3.6, 0.85, -2.4);  // (rearFuseZ, tailplaneZ, finY, wingZMin)
uniform vec4 tail_shape = vec4(0.33, 0.0, 100.0, 3.6);  // (tail root half width, |x| of fin, half width of fin cut, finZ)
uniform float boom_x = 0.0;                             // |x| where tail booms begin, 0 = none
uniform vec4 damage_scorch = vec4(0.0, 0.0, 0.0, 0.0);  // (centerFire, wingLFire, wingRFire, overallScorch)
uniform vec4 panel_damage = vec4(0.0, 0.0, 0.0, 0.0);   // (wingL, wingR, tail, fuselage) 0..1

// Aerial wires whose tail end is gone.
uniform int lost_wire_count = 0;
uniform vec3 lost_wire_from[8];
uniform vec3 lost_wire_to[8];

// Place of the mesh in the model: merged hardware keeps the origin and rotation (quaternion) of its first piece.
instance uniform vec3 mesh_origin : instance_index(1) = vec3(0.0);
instance uniform vec4 mesh_rotation : instance_index(2) = vec4(0.0, 0.0, 0.0, 1.0);

// ADR-0073 / Spec 0178: Modular 3-layer livery projection (zero cost when livery_active == false).
uniform bool livery_active = false;
uniform bool livery_has_marking = false;
uniform bool livery_has_immat = false;
uniform sampler2D livery_marking_tex : source_color, hint_default_transparent, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D livery_immat_tex : source_color, hint_default_transparent, filter_linear_mipmap_anisotropic, repeat_disable;
// (wing_abs_x, wing_z, wing_upper_size, wing_lower_size)
uniform vec4 livery_wing_rect = vec4(3.25, -0.76, 0.88, 0.90);
// (wing_x_min, wing_x_max, wing_z_min, wing_z_max)
uniform vec4 livery_wing_bounds = vec4(1.85, 4.75, -1.55, 0.20);
// (fuse_z, fuse_y, fuse_size, fuse_abs_x_max)
uniform vec4 livery_fuse_rect = vec4(2.35, 0.09, 0.72, 0.48);
// (fin_z_min, fin_z_max, fin_y_min, fin_y_max)
uniform vec4 livery_fin_rect = vec4(4.70, 5.38, 0.24, 1.54);
// (wing_upper_on, wing_lower_on, fuse_on, fin_rudder_on) each 0 or 1
uniform vec4 livery_marking_flags = vec4(0.0, 0.0, 0.0, 0.0);
// rgb = optional field overpaint patch color, a = strength (0 = none)
uniform vec4 livery_overpaint : source_color = vec4(0.27, 0.30, 0.27, 0.0);
// (immat_z_min, immat_z_max, immat_y_min, immat_y_max)
uniform vec4 livery_immat_rect = vec4(0.75, 4.15, -0.34, 0.56);
// (fin_serial_z_min, fin_serial_z_max, fin_serial_y_min, fin_serial_y_max)
uniform vec4 livery_fin_serial_rect = vec4(4.16, 4.66, 0.98, 1.22);
// (band_z_min, band_z_max, band_style [0=none,1=solid,2=slovak,3=swiss], fin_abs_x_max)
uniform vec4 livery_band_params = vec4(3.30, 3.74, 0.0, 0.16);
uniform vec4 livery_band_color : source_color = vec4(0.80, 0.63, 0.14, 1.0);
// (nose_z_min, nose_z_max, nose_lower_y_max, nose_style [0=none,1=lower-cowl,2=full-nose])
uniform vec4 livery_nose_params = vec4(-3.04, -1.45, 0.04, 0.0);
uniform vec4 livery_nose_color : source_color = vec4(0.80, 0.63, 0.14, 1.0);
// (spinner_z_tip, spinner_z_back, spinner_center_y, spinner_style [0=default,1=spiral,2=solid,3=slovak,4=segmented])
uniform vec4 livery_spinner_params = vec4(-3.596, -3.026, 0.06, 0.0);
uniform vec4 livery_spinner_color : source_color = vec4(0.094, 0.118, 0.102, 1.0);
// (bare_metal_override [0..1], roughness_bias, unused, unused)
uniform vec4 livery_surface_params = vec4(0.0, 0.0, 0.0, 0.0);
// Spec 0179: GPU procedural camouflage synthesis (0=texture/original, 1=raf_disruptive,
// 2=lw_splinter, 3=vvs_wave, 4=usaaf_solid, 5=bare_metal, 6=desert_spots,
// 7=winter_whitewash, 8=night_bomber, 9=nachtjaeger_squiggle).
uniform int livery_camo_pattern = 0;
uniform vec4 livery_camo_col_a : source_color = vec4(0.26, 0.30, 0.24, 1.0);
uniform vec4 livery_camo_col_b : source_color = vec4(0.35, 0.38, 0.36, 1.0);
uniform vec4 livery_camo_col_lower : source_color = vec4(0.55, 0.60, 0.62, 1.0);
uniform vec4 livery_camo_col_accent : source_color = vec4(0.77, 0.73, 0.35, 1.0);
// (demarcation_height, pattern_softness, mottle_strength, extra_trim [0..6])
uniform vec4 livery_camo_params = vec4(0.0, 0.08, 0.0, 0.0);
// (airframe_half_span, airframe_nose_z, airframe_tail_z, airframe_wing_y)
uniform vec4 livery_airframe_bounds = vec4(5.0, -3.6, 5.4, -0.35);
// (fin_abs_x_center, fuse_abs_x_center, allow_fuse_mark, allow_fin_mark)
uniform vec4 livery_topo_params = vec4(0.0, 0.0, 1.0, 1.0);

varying vec3 v_local_pos;
varying vec3 v_local_n;
varying vec3 v_tangent_local;
varying vec3 v_binormal_local;
varying vec3 v_world_pos;

float af_hash31(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float af_vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = af_hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = af_hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = af_hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = af_hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = af_hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = af_hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = af_hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = af_hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	float nxy0 = mix(nx00, nx10, f.y);
	float nxy1 = mix(nx01, nx11, f.y);
	return mix(nxy0, nxy1, f.z);
}

float af_hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float af_vnoise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = af_hash21(i);
	float b = af_hash21(i + vec2(1.0, 0.0));
	float c = af_hash21(i + vec2(0.0, 1.0));
	float d = af_hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

#ifdef AIRFRAME_FRACTURE_CUTS
float af_tear_noise(vec3 p) {
	return af_vnoise3(p) * 0.62 + af_vnoise3(p * 2.37 + vec3(4.1, -2.7, 7.3)) * 0.38 - 0.5;
}
#endif

vec3 af_quat_rotate(vec4 q, vec3 v) {
	return v + 2.0 * cross(q.xyz, cross(q.xyz, v) + q.w * v);
}

void vertex() {
	v_local_pos = af_quat_rotate(mesh_rotation, VERTEX) + mesh_origin;
	v_local_n = normalize(af_quat_rotate(mesh_rotation, NORMAL));
	v_tangent_local = af_quat_rotate(mesh_rotation, TANGENT);
	v_binormal_local = af_quat_rotate(mesh_rotation, BINORMAL);
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float px = v_local_pos.x;
	float py = v_local_pos.y;
	float pz = v_local_pos.z;

	float inner_l = wing_cut_x.x;
	float outer_l = wing_cut_x.y;
	float inner_r = wing_cut_x.z;
	float outer_r = wing_cut_x.w;
	float rear_fuse_z = tail_cut_zy.x;
	float wing_z_min = tail_cut_zy.w;
	float inner_abs = max(0.25, max(abs(inner_l), abs(inner_r)));
	float outer_abs = max(inner_abs + 0.30, max(abs(outer_l), abs(outer_r)));
	float scale_ref = clamp(outer_abs / 2.75, 0.75, 2.60);

	float edge_dist = 100.0;

#ifdef AIRFRAME_FRACTURE_CUTS
	for (int i = 0; i < lost_wire_count; i++) {
		vec3 along = lost_wire_to[i] - lost_wire_from[i];
		vec3 to_point = v_local_pos - lost_wire_from[i];
		vec3 off = to_point - along * clamp(dot(to_point, along) / dot(along, along), 0.0, 1.0);
		if (dot(off, off) < 0.0006) {
			discard;
		}
	}

	float tailplane_z = tail_cut_zy.y;
	float fin_y = tail_cut_zy.z;
	float tail_root_x = tail_shape.x;

	if (detached_mask != 0u) {
		float wing_amp = clamp(outer_abs * 0.065, 0.14, 0.55);
		float fuse_amp = clamp(inner_abs * 0.16, 0.10, 0.34);
		float tail_amp = clamp(inner_abs * 0.14, 0.08, 0.28);
		bool in_wing_z = (pz > wing_z_min) && (pz < rear_fuse_z);

		if (in_wing_z && px < 0.0) {
			if ((detached_mask & (1u << 4u)) != 0u) {
				float n = af_tear_noise(vec3(py * 2.8, pz * 2.4 + 1.7, 3.1));
				float cut_x = inner_l + n * wing_amp;
				if (px < cut_x) { discard; }
				edge_dist = min(edge_dist, px - cut_x);
			} else if ((detached_mask & (1u << 5u)) != 0u) {
				float n = af_tear_noise(vec3(py * 3.1, pz * 2.6 + 8.3, 5.7));
				float cut_x = outer_l + n * wing_amp;
				if (px < cut_x) { discard; }
				edge_dist = min(edge_dist, px - cut_x);
			}
		}

		if (in_wing_z && px > 0.0) {
			if ((detached_mask & (1u << 6u)) != 0u) {
				float n = af_tear_noise(vec3(py * 2.9, pz * 2.5 + 13.7, -2.3));
				float cut_x = inner_r - n * wing_amp;
				if (px > cut_x) { discard; }
				edge_dist = min(edge_dist, cut_x - px);
			} else if ((detached_mask & (1u << 7u)) != 0u) {
				float n = af_tear_noise(vec3(py * 3.2, pz * 2.7 + 19.1, -6.9));
				float cut_x = outer_r - n * wing_amp;
				if (px > cut_x) { discard; }
				edge_dist = min(edge_dist, cut_x - px);
			}
		}

		if ((detached_mask & (1u << 2u)) != 0u) {
			float n = af_tear_noise(vec3(px * 2.6 + 5.1, py * 2.6 - 3.7, 11.3));
			float cut_z = rear_fuse_z + n * fuse_amp;
			if (pz > cut_z) { discard; }
			edge_dist = min(edge_dist, cut_z - pz);
		} else if (boom_x > 0.0 && pz >= rear_fuse_z
				&& (detached_mask & (px < 0.0 ? (1u << 4u) : (1u << 6u))) != 0u
				&& abs(px) > boom_x - tail_amp) {
			float cut_x = boom_x + af_tear_noise(vec3(py * 3.4, pz * 3.0 + 31.7, 6.1)) * tail_amp;
			if (abs(px) > cut_x) { discard; }
			edge_dist = min(edge_dist, cut_x - abs(px));
		} else if (pz > min(tailplane_z, tail_shape.w)) {
			if ((detached_mask & (1u << 12u)) != 0u && px < 0.0 && pz > tailplane_z) {
				float n = af_tear_noise(vec3(py * 3.4, pz * 3.0 + 23.3, 4.9));
				float cut_x = -tail_root_x + n * tail_amp;
				if (px < cut_x) { discard; }
				edge_dist = min(edge_dist, px - cut_x);
			}
			if ((detached_mask & (1u << 13u)) != 0u && px > 0.0 && pz > tailplane_z) {
				float n = af_tear_noise(vec3(py * 3.5, pz * 3.1 - 17.9, 9.2));
				float cut_x = tail_root_x - n * tail_amp;
				if (px > cut_x) { discard; }
				edge_dist = min(edge_dist, cut_x - px);
			}
			if ((detached_mask & (1u << 16u)) != 0u && pz > tail_shape.w && py > fin_y - tail_amp
					&& abs(abs(px) - tail_shape.y) < tail_shape.z) {
				float n = af_tear_noise(vec3(px * 3.8 + 14.3, pz * 2.8, 2.7));
				float cut_y = fin_y + n * tail_amp;
				if (py > cut_y) { discard; }
				edge_dist = min(edge_dist, cut_y - py);
			}
		}
	}
#endif

	// 1. Sample base 4K textures with single-tap ORM optimization when packed.
	vec4 base_sample = has_albedo_tex ? texture(albedo_tex, UV) : vec4(1.0);
	vec3 albedo = base_sample.rgb * albedo_color.rgb;
	float baked_ao = 1.0;
	float raw_rough = roughness_val;
	float raw_metal = metallic_val;
	if (same_orm_tex && has_roughness_tex) {
		vec3 orm = texture(roughness_tex, UV).rgb;
		baked_ao = has_ao_tex ? orm.r : 1.0;
		raw_rough = orm.g * roughness_val;
		raw_metal = orm.b * metallic_val;
	} else {
		if (has_roughness_tex) { raw_rough = texture(roughness_tex, UV).g * roughness_val; }
		if (has_metallic_tex) { raw_metal = texture(metallic_tex, UV).b * metallic_val; }
		if (has_ao_tex) { baked_ao = texture(ao_tex, UV).r; }
	}

	vec3 nm_sample = has_normal_tex ? texture(normal_tex, UV).xyz : vec3(0.5, 0.5, 1.0);
	float rough = raw_rough;
	float metal = raw_metal;
	float spec = 0.50;
	float ao_out = 1.0;
	float ao_light_affect = 0.35;
	vec3 emission = vec3(0.0);

	float view_dist = length(VERTEX);
	float detail_fade = 1.0 - smoothstep(18.0, 54.0, view_dist);
	float wave_fade = 1.0 - smoothstep(14.0, 40.0, view_dist);
	float wear_scale = max(instance_wear.x, 0.0);
	float wear_seed = instance_wear.y;

	// Dynamic rain/precipitation wetness (zero texture fetches when ground_weather_area.w == 0).
	float wetness = clamp(instance_wear.z, 0.0, 1.0);
	if (ground_weather_area.w > 0.0) {
		vec4 wx = ground_weather(v_world_pos, 0.0);
		float low_agl_wet = wx.x * smoothstep(80.0, 5.0, max(v_world_pos.y, 0.0));
		wetness = max(wetness, clamp(wx.w * 0.90 + low_agl_wet * 0.55, 0.0, 1.0));
	}

	if (FRONT_FACING) {
		if (material_mode == 0) {
			// --- Airframe 4K exterior skin (painted camo, bare Alclad metal, doped fabric, plywood) ---
			// ADR-0073 / Spec 0178 & 0179: Optional GPU-composed base camouflage, accents, markings & immatriculation.
			float livery_ink = 0.0;
			if (livery_active) {
				float abs_px = abs(px);
				float fuse_max_x = livery_fuse_rect.w;
				float fin_max_x = livery_band_params.w;
				float fin_x_center = livery_topo_params.x;
				float fuse_x_center = livery_topo_params.y;
				bool allow_fuse_mark = livery_topo_params.z > 0.5;
				bool allow_fin_mark = livery_topo_params.w > 0.5;
				float half_span = max(livery_airframe_bounds.x, 2.0);
				float af_nose_z = livery_airframe_bounds.y;
				float af_tail_z = livery_airframe_bounds.z;
				float af_wing_y = livery_airframe_bounds.w;
				float body_len = max(af_tail_z - af_nose_z, 4.0);

				// 1. Optional GPU procedural base camouflage (zero per-aircraft base PNG bloat across 44 aircraft).
				if (livery_camo_pattern > 0) {
					float nx = px / half_span;
					float nz = clamp((pz - af_nose_z) / body_len, 0.0, 1.0);
					float ny = (py - af_wing_y) / max(0.65, body_len * 0.11);
					float demarc_h = livery_camo_params.x;
					float softness = max(livery_camo_params.y, 0.015);
					float mottle_str = livery_camo_params.z;
					float extra_trim = livery_camo_params.w;

					vec3 col_a = livery_camo_col_a.rgb;
					vec3 col_b = livery_camo_col_b.rgb;
					vec3 col_lo = livery_camo_col_lower.rgb;
					vec3 col_ac = livery_camo_col_accent.rgb;

					// Smooth wing vs fuselage/fin classification for clean leading-edge vs flank demarcation.
					float wroot = max(finish_bounds.x, 0.55);
					float wing_zone = smoothstep(wroot * 0.85, wroot * 1.35, abs_px);
					float on_tail_fin = (abs(abs_px - fin_x_center) < max(fin_max_x * 1.5, 0.28)
						&& pz > livery_fin_rect.x - 0.85 && py > af_wing_y + 0.15) ? 1.0 : 0.0;
					float wing_upper = smoothstep(-0.08, 0.12, v_local_n.y);
					float demarc_wobble = (af_vnoise2(vec2(nz * 8.5 + 1.3, nx * 2.1)) - 0.5) * 0.16;
					float fuse_upper = smoothstep(demarc_h - 0.22 + demarc_wobble, demarc_h + 0.22 + demarc_wobble, ny + v_local_n.y * 0.28);
					float top_deck_upper = smoothstep(0.46, 0.72, v_local_n.y);
					float upper_mask = mix(max(fuse_upper, top_deck_upper), wing_upper, wing_zone * (1.0 - on_tail_fin));
					if (on_tail_fin > 0.5) {
						upper_mask = (livery_camo_pattern == 8) ? 0.0 : max(fuse_upper, 0.35);
					}

					// Shared low-frequency organic warp coordinates in normalized planform space.
					vec2 p2 = vec2(nx * 2.65, nz * 3.85);
					float w1 = af_vnoise2(p2 + vec2(3.7, 1.9)) - 0.5;
					float w2 = af_vnoise2(p2 * 2.15 + vec2(-5.2, 8.4)) - 0.5;
					vec3 upper_col = col_a;
					vec3 base_camo = col_lo;

					if (livery_camo_pattern == 1) {
						// RAF / Commonwealth sweeping curved A-scheme disruptive camouflage.
						float flow = sin((nx * 1.85 + nz * 3.05 + w1 * 1.25 + w2 * 0.38) * 3.14159);
						float band_m = smoothstep(-softness * 2.2, softness * 2.2, flow);
						upper_col = mix(col_a, col_b, band_m);
						base_camo = mix(col_lo, upper_col, upper_mask);
					} else if (livery_camo_pattern == 2) {
						// Luftwaffe crisp angular splinter polygons + optional airbrushed flank/fin mottle.
						float d1 = abs(nx) * 1.35 + nz * 2.25;
						float d2 = abs(nx) * 2.10 - nz * 1.45;
						float d3 = nx * 0.95 + nz * 3.10;
						float s1 = step(0.46, fract(d1 * 0.72 + 0.14));
						float s2 = step(0.52, fract(d2 * 0.65 + 0.37));
						float s3 = step(0.48, fract(d3 * 0.55 + 0.61));
						float facet = clamp((s1 + s2 + s3) - 1.0, 0.0, 1.0);
						float edge_d = min(abs(fract(d1 * 0.72 + 0.14) - 0.46), abs(fract(d2 * 0.65 + 0.37) - 0.52));
						float spl = mix(facet, 0.5, 1.0 - smoothstep(0.0, softness * 0.55, edge_d));
						upper_col = mix(col_a, col_b, spl);
						base_camo = mix(col_lo, upper_col, upper_mask);
						if (mottle_str > 0.04) {
							float flank_zone = (1.0 - wing_zone * (1.0 - on_tail_fin)) * (1.0 - upper_mask * 0.82) * smoothstep(-0.48, 0.05, ny);
							float m_hi = af_vnoise2(vec2(pz * 3.1 + 2.4, py * 3.7 - 1.1));
							float m_lo = af_vnoise2(vec2(pz * 1.55 - 4.3, py * 2.05 + 6.7));
							float dab_a = smoothstep(0.56 - mottle_str * 0.12, 0.78, m_hi * 0.62 + m_lo * 0.38);
							float dab_b = smoothstep(0.58 - mottle_str * 0.10, 0.82, af_vnoise2(vec2(pz * 2.6 - 7.1, py * 3.2 + 3.9)));
							base_camo = mix(base_camo, col_b, clamp(dab_b * flank_zone * mottle_str * 0.78, 0.0, 0.85));
							base_camo = mix(base_camo, col_a, clamp(dab_a * flank_zone * mottle_str * 0.72, 0.0, 0.82));
						}
					} else if (livery_camo_pattern == 3) {
						// Soviet VVS broad flowing 2- or 3-tone NKAP wave camouflage.
						float wave = sin((nx * 1.45 - nz * 2.75 + w1 * 1.35 + w2 * 0.45) * 3.14159);
						float m2 = smoothstep(-softness * 2.6, softness * 2.6, wave);
						upper_col = mix(col_a, col_b, m2);
						if (extra_trim > 4.5 && extra_trim < 5.5) {
							float wave3 = sin((nx * 2.15 + nz * 1.95 - w1 * 1.10 + 1.4) * 3.14159);
							float m3 = smoothstep(0.32 - softness, 0.32 + softness * 2.0, wave3);
							upper_col = mix(upper_col, col_ac, m3 * 0.90);
						}
						base_camo = mix(col_lo, upper_col, upper_mask);
					} else if (livery_camo_pattern == 4) {
						// USAAF / Solid upper (with subtle sun fade + optional Medium Green blotched wing edges).
						float sun_fade = smoothstep(0.35, 0.95, v_local_n.y) * (0.04 + 0.05 * (w1 + 0.5));
						upper_col = col_a * (1.0 + sun_fade);
						if (mottle_str > 0.08 && wing_zone > 0.25) {
							float wing_edge_n = af_vnoise2(vec2(nx * 9.0 + 1.7, nz * 12.0 - 2.3));
							float blotch = smoothstep(0.56, 0.78, wing_edge_n) * wing_zone * smoothstep(0.15, 0.65, abs(v_local_n.z) + 0.28);
							upper_col = mix(upper_col, col_b, clamp(blotch * mottle_str * 0.85, 0.0, 0.85));
						}
						base_camo = mix(col_lo, upper_col, upper_mask);
					} else if (livery_camo_pattern == 5) {
						// Natural Alclad bare metal: crisp per-sheet alloy tone & satin aluminum variation.
						vec3 sheet_id = floor(v_local_pos / vec3(0.72, 0.62, 0.95));
						float sh = af_hash31(sheet_id + vec3(7.3, 2.1, 13.7));
						float sh2 = af_hash31(sheet_id + vec3(23.1, 9.4, 4.2));
						vec3 alclad = mix(col_a, col_b, sh);
						alclad *= mix(vec3(0.96, 0.97, 1.02), vec3(1.03, 1.01, 0.96), sh2);
						base_camo = alclad;
					} else if (livery_camo_pattern == 6) {
						// Mediterranean / North Africa Trop sand base + sprayed irregular dark spots.
						float spot_n = af_vnoise2(vec2(nx * 8.5 + w1 * 1.4, nz * 11.5 + w2 * 1.4)) * 0.65
							+ af_vnoise2(vec2(nx * 16.0 - 3.1, nz * 21.0 + 5.7)) * 0.35;
						float spots = smoothstep(0.58 - mottle_str * 0.08, 0.74, spot_n);
						upper_col = mix(col_a, col_b, clamp(spots * max(mottle_str, 0.85), 0.0, 0.95));
						base_camo = mix(col_lo, upper_col, upper_mask);
					} else if (livery_camo_pattern == 7) {
						// Temporary Winter Whitewash worn along leading edges, panel seams, and airflow streaks.
						float streaky = af_vnoise2(vec2(px * 3.8 + py * 2.2, pz * 0.65 + 4.1));
						float macro_ch = af_vnoise2(vec2(nx * 4.2 + 2.3, nz * 5.8 - 1.7));
						float nm_seam = smoothstep(0.06, 0.22, length(nm_sample.xy - vec2(0.5)) * 2.0);
						float le_wear = smoothstep(-0.35, -0.78, v_local_n.z) * 0.42;
						float cover = clamp(0.84 - (1.0 - streaky) * 0.28 - (1.0 - macro_ch) * 0.24 - nm_seam * 0.22 - le_wear, 0.14, 0.96);
						upper_col = mix(col_b, col_a, cover);
						base_camo = mix(col_lo, upper_col, upper_mask);
					} else if (livery_camo_pattern == 8) {
						// Bomber Command / Wilde Sau Night: high-demarcation matte black flanks/belly + dark upper camo.
						float flow = sin((nx * 1.90 + nz * 2.95 + w1 * 1.20) * 3.14159);
						upper_col = mix(col_a, col_b, smoothstep(-softness * 2.2, softness * 2.2, flow));
						base_camo = mix(col_lo, upper_col, upper_mask);
					} else if (livery_camo_pattern == 9) {
						// Luftwaffe Nachtjaeger RLM 76 Wellenmuster sinuous dark squiggles over pale grey-blue.
						float qx = px * 2.35 + af_vnoise2(vec2(pz * 1.35 + 1.1, px * 1.35)) * 1.95;
						float qz = pz * 2.35 + af_vnoise2(vec2(px * 1.45 - 3.7, py * 1.65 + 2.1)) * 1.95;
						float squig1 = 1.0 - smoothstep(0.06, 0.26, abs(sin(qx * 2.2 + qz * 1.6 + py * 2.4)));
						float squig2 = 1.0 - smoothstep(0.05, 0.24, abs(sin(qx * 1.5 - qz * 2.5 - py * 1.8 + 1.7)));
						float squig = clamp(max(squig1, squig2 * 0.85) * max(mottle_str, 0.85), 0.0, 0.90);
						float top_and_flanks = smoothstep(-0.35, 0.15, v_local_n.y + 0.35) * (1.0 - smoothstep(-0.65, -0.92, v_local_n.y));
						base_camo = mix(col_a, col_b, squig * top_and_flanks);
					}

					// Subtle 4K normal-map panel-seam crevice darkening & baked AO seating for crisp surface realism.
					float nm_groove = smoothstep(0.055, 0.24, length(nm_sample.xy - vec2(0.5)) * 2.0);
					base_camo *= (1.0 - nm_groove * 0.24 * detail_fade);
					base_camo *= mix(0.84, 1.0, smoothstep(0.15, 0.85, baked_ao));

					// Optional historical camouflage trim overlays (D-Day stripes, Sky band, anti-glare, squadron trim).
					float trim_painted = 0.0;
					if (extra_trim > 0.5 && extra_trim < 1.5 || (extra_trim > 5.5 && extra_trim < 6.5)) {
						// Operation Overlord 5-stripe Black/White/Black/White/Black D-Day invasion stripes.
						bool lower_only = extra_trim > 5.5;
						vec3 dd_white = vec3(0.68, 0.67, 0.62);
						vec3 dd_black = vec3(0.015, 0.016, 0.018);
						// Inboard wing stripes cleanly inboard of wing insignia box.
						float dd_w_min = max(wroot * 1.08, half_span * 0.18);
						float dd_w_max = min(livery_wing_bounds.x - 0.06, half_span * 0.46);
						if (dd_w_max > dd_w_min + 0.35 && abs_px >= dd_w_min && abs_px <= dd_w_max
								&& pz > livery_wing_bounds.z - 0.35 && pz < livery_wing_bounds.w + 0.35
								&& (!lower_only || v_local_n.y < 0.05)) {
							float st = clamp((abs_px - dd_w_min) / (dd_w_max - dd_w_min), 0.0, 1.0);
							float se = smoothstep(0.0, 0.025, st) * (1.0 - smoothstep(0.975, 1.0, st));
							float idx = floor(st * 5.0);
							vec3 scol = (mod(idx, 2.0) < 0.5) ? dd_white : dd_black;
							base_camo = mix(base_camo, scol, se * 0.94);
							trim_painted = max(trim_painted, se * 0.92);
						}
						// Aft fuselage wrap-around invasion stripes positioned cleanly aft of fuselage insignia.
						float dd_f_half = clamp(body_len * 0.068, 0.40, 0.95);
						float dd_f_min = max(livery_fuse_rect.x + livery_fuse_rect.z * 0.64, livery_band_params.x - dd_f_half * 0.45);
						float dd_f_max = min(af_tail_z - body_len * 0.11, dd_f_min + dd_f_half * 2.0);
						if (allow_fuse_mark && dd_f_max > dd_f_min + 0.30 && abs(abs_px - fuse_x_center) < fuse_max_x
								&& pz >= dd_f_min && pz <= dd_f_max
								&& py < af_wing_y + body_len * 0.13
								&& (!lower_only || ny < 0.18)) {
							float st = clamp((pz - dd_f_min) / max(0.10, dd_f_max - dd_f_min), 0.0, 1.0);
							float se = smoothstep(0.0, 0.025, st) * (1.0 - smoothstep(0.975, 1.0, st));
							float idx = floor(st * 5.0);
							vec3 scol = (mod(idx, 2.0) < 0.5) ? dd_white : dd_black;
							base_camo = mix(base_camo, scol, se * 0.94);
							trim_painted = max(trim_painted, se * 0.92);
						}
					} else if (extra_trim > 1.5 && extra_trim < 2.5) {
						// RAF 18" Sky Type S aft fuselage band + outer wing yellow leading-edge ID strip.
						if (allow_fuse_mark && abs(abs_px - fuse_x_center) < fuse_max_x
								&& pz >= livery_band_params.x && pz <= livery_band_params.y
								&& py < af_wing_y + body_len * 0.13) {
							float bt = clamp((pz - livery_band_params.x) / max(0.05, livery_band_params.y - livery_band_params.x), 0.0, 1.0);
							float be = smoothstep(0.0, 0.05, bt) * (1.0 - smoothstep(0.95, 1.0, bt));
							base_camo = mix(base_camo, col_ac, be * 0.93);
							trim_painted = max(trim_painted, be * 0.85);
						}
						if (abs_px > half_span * 0.44 && abs_px < half_span * 0.96
								&& v_local_n.z < -0.58 && pz < livery_wing_bounds.z + 0.45 && pz > af_nose_z) {
							float le_m = smoothstep(-0.58, -0.78, v_local_n.z);
							base_camo = mix(base_camo, vec3(0.68, 0.52, 0.045), le_m * 0.90);
							trim_painted = max(trim_painted, le_m * 0.85);
						}
					} else if (extra_trim > 2.5 && extra_trim < 4.5) {
						// Matte Olive Drab anti-glare panel ahead of cockpit windscreen (essential for NMF).
						float ag_z_min = af_nose_z + body_len * 0.04;
						float ag_z_max = af_nose_z + body_len * 0.34;
						float ag_x_max = min(fuse_max_x * 0.58, 0.42);
						if (abs_px < ag_x_max && pz >= ag_z_min && pz <= ag_z_max && v_local_n.y > 0.36 && py > af_wing_y + 0.10) {
							float ag_e = (1.0 - smoothstep(ag_x_max * 0.78, ag_x_max, abs_px))
								* smoothstep(ag_z_min, ag_z_min + 0.06, pz)
								* (1.0 - smoothstep(ag_z_max - 0.08, ag_z_max, pz))
								* smoothstep(0.36, 0.54, v_local_n.y);
							base_camo = mix(base_camo, vec3(0.048, 0.058, 0.028), ag_e * 0.95);
							trim_painted = max(trim_painted, ag_e * 0.95);
						}
						// Optional squadron nose ring + tail fin color trim (Red Tails, Yellow Nose, Blue Nose).
						if (extra_trim > 3.5) {
							float nose_ring_end = af_nose_z + body_len * 0.125;
							if (abs_px < fuse_max_x * 1.15 && pz >= af_nose_z && pz <= nose_ring_end) {
								float ne = 1.0 - smoothstep(nose_ring_end - 0.05, nose_ring_end, pz);
								base_camo = mix(base_camo, col_ac, ne * 0.93);
								trim_painted = max(trim_painted, ne * 0.90);
							}
							if (allow_fin_mark && abs(abs_px - fin_x_center) < max(fin_max_x * 1.4, 0.25)
									&& pz >= livery_fin_rect.x - 0.45 && py >= livery_fin_rect.z - 0.12) {
								float fe = smoothstep(livery_fin_rect.z - 0.12, livery_fin_rect.z + 0.04, py);
								base_camo = mix(base_camo, col_ac, fe * 0.92);
								trim_painted = max(trim_painted, fe * 0.90);
							}
						}
					}

					albedo = base_camo;
					livery_ink = max(livery_ink, trim_painted * 0.92);

					// Enforce authentic metal vs matte-paint PBR response and suppress baked-in marking
					// roughness ghosts from shipped ORM while preserving 4K normals and Cycles AO.
					if (livery_surface_params.x > 0.01) {
						raw_metal = mix(raw_metal, livery_surface_params.x, 0.92) * (1.0 - trim_painted * 0.94);
						raw_rough = mix(mix(0.46, raw_rough, 0.12), 0.74, trim_painted);
					} else {
						raw_metal = min(raw_metal, 0.06);
						raw_rough = mix(0.70, raw_rough, 0.18);
					}
				} else if (livery_surface_params.x > 0.01) {
					// 1a. Optional bare-metal override for texture-backed camos (Bf 109 bare-metal-factory).
					float panel_metal = clamp(livery_surface_params.x * (1.0 - smoothstep(0.55, 0.85, abs_px < 0.35 && py > 0.40 && pz > -0.75 && pz < 0.72 ? 1.0 : 0.0)), 0.0, 0.88);
					raw_metal = max(raw_metal, panel_metal);
				}

				// 1b. Optional spinner cone paint / spiral / tricolour (only on single-engine nose-spinner aircraft).
				float sp_style = livery_spinner_params.w;
				bool has_nose_spinner = (livery_spinner_params.y > livery_spinner_params.x + 0.02);
				if (has_nose_spinner && sp_style > 0.5 && pz < livery_spinner_params.y + 0.008 && pz > livery_spinner_params.x - 0.05 && abs_px < 0.38) {
					float sp_t = clamp((livery_spinner_params.y - pz) / max(0.05, livery_spinner_params.y - livery_spinner_params.x), 0.0, 1.0);
					float sp_edge = smoothstep(livery_spinner_params.y + 0.008, livery_spinner_params.y - 0.008, pz);
					vec3 sp_col = livery_spinner_color.rgb;
					if (sp_style < 1.5) {
						// Classic Luftwaffe white spiral over dark RLM 70 base.
						float ang = atan(py - livery_spinner_params.z, px);
						float phase = fract((ang / 6.2831853) + sp_t * 1.42);
						float dist_band = abs(phase - 0.5);
						float spiral = (1.0 - smoothstep(0.14, 0.19, dist_band)) * smoothstep(0.95, 0.84, sp_t);
						sp_col = mix(livery_spinner_color.rgb, vec3(0.70, 0.69, 0.65), spiral);
					} else if (sp_style > 2.5 && sp_style < 3.5) {
						// Slovak SNP tricolour spinner (white tip, blue mid, red rear).
						vec3 sk_white = vec3(0.72, 0.71, 0.66);
						vec3 sk_blue = vec3(0.020, 0.075, 0.31);
						vec3 sk_red = vec3(0.48, 0.024, 0.024);
						sp_col = sp_t > 0.64 ? sk_white : (sp_t > 0.32 ? sk_blue : sk_red);
					} else if (sp_style > 3.5) {
						// Segmented 1/3 white, 2/3 dark spinner.
						float ang = atan(py - livery_spinner_params.z, px);
						float seg = step(0.35, fract(ang / 6.2831853));
						sp_col = mix(vec3(0.72, 0.71, 0.66), livery_spinner_color.rgb, seg);
					}
					albedo = mix(albedo, sp_col, sp_edge * 0.94);
					livery_ink = max(livery_ink, sp_edge * 0.85);
				}

				// 1c. Optional nose cowling tactical accent (lower cowl or full nose).
				float nose_style = livery_nose_params.w;
				if (nose_style > 0.5 && livery_nose_params.y > livery_nose_params.x + 0.05
						&& pz >= livery_nose_params.x && pz <= livery_nose_params.y && abs_px < min(fuse_max_x, 0.55)) {
					float z_fade = smoothstep(livery_nose_params.x, livery_nose_params.x + 0.025, pz)
						* (1.0 - smoothstep(livery_nose_params.y - 0.025, livery_nose_params.y, pz));
					float y_mask = nose_style > 1.5
						? 1.0
						: (1.0 - smoothstep(livery_nose_params.z - 0.025, livery_nose_params.z + 0.025, py));
					float n_w = z_fade * y_mask;
					if (n_w > 0.005) {
						albedo = mix(albedo, livery_nose_color.rgb, n_w * 0.92);
						livery_ink = max(livery_ink, n_w * 0.80);
					}
				}

				// 1d. Optional rear fuselage recognition / Reich Defense / SNP tricolour band.
				float band_style = livery_band_params.z;
				if (allow_fuse_mark && band_style > 0.5 && pz >= livery_band_params.x && pz <= livery_band_params.y
						&& abs(abs_px - fuse_x_center) < fuse_max_x && py < af_wing_y + body_len * 0.14) {
					float bt = clamp((pz - livery_band_params.x) / max(0.05, livery_band_params.y - livery_band_params.x), 0.0, 1.0);
					float b_edge = smoothstep(0.0, 0.04, bt) * (1.0 - smoothstep(0.96, 1.0, bt));
					vec3 b_col = livery_band_color.rgb;
					if (band_style > 1.5 && band_style < 2.5) {
						// Slovak SNP rear fuselage White / Blue / Red tricolour band.
						b_col = bt < 0.333 ? vec3(0.72, 0.71, 0.66) : (bt < 0.667 ? vec3(0.020, 0.075, 0.31) : vec3(0.48, 0.024, 0.024));
					} else if (band_style > 2.5) {
						// Swiss red / white / red neutrality stripes.
						b_col = (bt > 0.30 && bt < 0.70) ? vec3(0.72, 0.71, 0.66) : vec3(0.50, 0.020, 0.024);
					}
					albedo = mix(albedo, b_col, b_edge * 0.92);
					livery_ink = max(livery_ink, b_edge * 0.80);
				}

				// 2. Layer 2 — National Markings (fleet-shared 2x2 RGBA insignia atlas).
				if (livery_has_marking) {
					// 2a. Upper wing insignia (Q0: u in [0, 0.5], v in [0, 0.5]); top wing only on biplanes/triplanes.
					if (livery_marking_flags.x > 0.5 && v_local_n.y > 0.35
							&& (livery_surface_params.z < 0.5 || py > af_wing_y + 0.35)
							&& abs_px > livery_wing_bounds.x && abs_px < livery_wing_bounds.y
							&& pz > livery_wing_bounds.z && pz < livery_wing_bounds.w) {
						float sz = max(livery_wing_rect.z, 0.15);
						float lu = (abs_px - livery_wing_rect.x) / sz + 0.5;
						float lv = (pz - livery_wing_rect.y) / sz + 0.5;
						if (livery_overpaint.a > 0.01 && abs(lu - 0.5) < 0.58 && abs(lv - 0.5) < 0.58) {
							float op_e = (1.0 - smoothstep(0.46, 0.58, max(abs(lu - 0.5), abs(lv - 0.5))));
							albedo = mix(albedo, livery_overpaint.rgb, op_e * livery_overpaint.a);
						}
						if (lu > 0.004 && lu < 0.996 && lv > 0.004 && lv < 0.996) {
							vec4 mk = texture(livery_marking_tex, vec2(lu * 0.496 + 0.002, lv * 0.496 + 0.002));
							albedo = mix(albedo, mk.rgb, mk.a * 0.95);
							livery_ink = max(livery_ink, mk.a);
						}
					}

					// 2b. Lower wing insignia (Q1: u in [0.5, 1.0], v in [0, 0.5]); bottom wing only on biplanes/triplanes.
					if (livery_marking_flags.y > 0.5 && v_local_n.y < -0.35
							&& (livery_surface_params.z < 0.5 || py < af_wing_y - 0.35)
							&& abs_px > livery_wing_bounds.x && abs_px < livery_wing_bounds.y
							&& pz > livery_wing_bounds.z && pz < livery_wing_bounds.w) {
						float sz = max(livery_wing_rect.w, 0.15);
						float lu = (abs_px - livery_wing_rect.x) / sz + 0.5;
						float lv = (pz - livery_wing_rect.y) / sz + 0.5;
						if (livery_overpaint.a > 0.01 && abs(lu - 0.5) < 0.58 && abs(lv - 0.5) < 0.58) {
							float op_e = (1.0 - smoothstep(0.46, 0.58, max(abs(lu - 0.5), abs(lv - 0.5))));
							albedo = mix(albedo, livery_overpaint.rgb, op_e * livery_overpaint.a);
						}
						if (lu > 0.004 && lu < 0.996 && lv > 0.004 && lv < 0.996) {
							vec4 mk = texture(livery_marking_tex, vec2(0.502 + lu * 0.496, lv * 0.496 + 0.002));
							albedo = mix(albedo, mk.rgb, mk.a * 0.95);
							livery_ink = max(livery_ink, mk.a);
						}
					}

					// 2c. Fuselage side insignia (Q2: u in [0, 0.5], v in [0.5, 1.0])
					// Supports both single fuselage (fuse_x_center == 0) and twin booms (outer face only).
					bool fuse_outer_ok = (fuse_x_center < 0.1) || (px * v_local_n.x > 0.0);
					if (allow_fuse_mark && livery_marking_flags.z > 0.5 && abs(v_local_n.x) > 0.40
							&& fuse_outer_ok && abs(abs_px - fuse_x_center) < fuse_max_x
							&& abs(pz - livery_fuse_rect.x) < max(livery_fuse_rect.z * 0.78, 0.30)) {
						float sz = max(livery_fuse_rect.z, 0.15);
						float dz = v_local_n.x < 0.0 ? (pz - livery_fuse_rect.x) : (livery_fuse_rect.x - pz);
						float lu = dz / sz + 0.5;
						float lv = (livery_fuse_rect.y - py) / sz + 0.5;
						if (livery_overpaint.a > 0.01 && abs(lu - 0.5) < 0.58 && abs(lv - 0.5) < 0.58) {
							float op_e = (1.0 - smoothstep(0.46, 0.58, max(abs(lu - 0.5), abs(lv - 0.5))));
							albedo = mix(albedo, livery_overpaint.rgb, op_e * livery_overpaint.a);
						}
						if (lu > 0.004 && lu < 0.996 && lv > 0.004 && lv < 0.996) {
							vec4 mk = texture(livery_marking_tex, vec2(lu * 0.496 + 0.002, 0.502 + lv * 0.496));
							albedo = mix(albedo, mk.rgb, mk.a * 0.95);
							livery_ink = max(livery_ink, mk.a);
						}
					}

					// 2d. Fin / rudder national flash (Q3: u in [0.5, 1.0], v in [0.5, 1.0])
					// Supports both single fin (fin_x_center == 0) and twin fins (outboard faces).
					bool fin_outer_ok = (fin_x_center < 0.1) || (px * v_local_n.x > 0.0);
					if (allow_fin_mark && livery_marking_flags.w > 0.5 && abs(v_local_n.x) > 0.40
							&& fin_outer_ok && abs(abs_px - fin_x_center) < fin_max_x
							&& pz >= livery_fin_rect.x && pz <= livery_fin_rect.y
							&& py >= livery_fin_rect.z && py <= livery_fin_rect.w) {
						float lu = (pz - livery_fin_rect.x) / max(0.05, livery_fin_rect.y - livery_fin_rect.x);
						float lv = (livery_fin_rect.w - py) / max(0.05, livery_fin_rect.w - livery_fin_rect.z);
						vec4 mk = texture(livery_marking_tex, vec2(0.502 + clamp(lu, 0.0, 1.0) * 0.496, 0.502 + clamp(lv, 0.0, 1.0) * 0.496));
						albedo = mix(albedo, mk.rgb, mk.a * 0.94);
						livery_ink = max(livery_ink, mk.a);
					}
				}

				// 3. Layer 3 — Immatriculation & Tactical Strip (port top band, starboard mid band, fin serial bottom band).
				if (livery_has_immat && abs(v_local_n.x) > 0.38) {
					bool fuse_outer_ok = (fuse_x_center < 0.1) || (px * v_local_n.x > 0.0);
					if (allow_fuse_mark && fuse_outer_ok && abs(abs_px - fuse_x_center) < fuse_max_x
							&& pz >= livery_immat_rect.x && pz <= livery_immat_rect.y
							&& py >= livery_immat_rect.z && py <= livery_immat_rect.w) {
						float z_span = max(0.20, livery_immat_rect.y - livery_immat_rect.x);
						float y_span = max(0.15, livery_immat_rect.w - livery_immat_rect.z);
						bool is_port = v_local_n.x < 0.0;
						float u_side = is_port
							? (pz - livery_immat_rect.x) / z_span
							: (livery_immat_rect.y - pz) / z_span;
						float v_local = clamp((livery_immat_rect.w - py) / y_span, 0.004, 0.996);
						float v_band = is_port
							? mix(0.002, 198.0 / 512.0, v_local)
							: mix(202.0 / 512.0, 398.0 / 512.0, v_local);
						vec4 im = texture(livery_immat_tex, vec2(clamp(u_side, 0.002, 0.998), v_band));
						albedo = mix(albedo, im.rgb, im.a * 0.95);
						livery_ink = max(livery_ink, im.a);
					}
					bool fin_outer_ok = (fin_x_center < 0.1) || (px * v_local_n.x > 0.0);
					if (allow_fin_mark && fin_outer_ok && abs(abs_px - fin_x_center) < fin_max_x
							&& pz >= livery_fin_serial_rect.x && pz <= livery_fin_serial_rect.y
							&& py >= livery_fin_serial_rect.z && py <= livery_fin_serial_rect.w) {
						float z_span = max(0.10, livery_fin_serial_rect.y - livery_fin_serial_rect.x);
						float y_span = max(0.06, livery_fin_serial_rect.w - livery_fin_serial_rect.z);
						bool is_port = v_local_n.x < 0.0;
						float u_fin = is_port
							? (pz - livery_fin_serial_rect.x) / z_span
							: (livery_fin_serial_rect.y - pz) / z_span;
						float v_fin = mix(402.0 / 512.0, 0.996, clamp((livery_fin_serial_rect.w - py) / y_span, 0.004, 0.996));
						vec4 fs = texture(livery_immat_tex, vec2(clamp(u_fin, 0.002, 0.998), v_fin));
						albedo = mix(albedo, fs.rgb, fs.a * 0.92);
						livery_ink = max(livery_ink, fs.a);
					}
				}

				if (livery_ink > 0.05) {
					// Painted markings sit cleanly over metal; dampen underlying bare-metal gleam on painted symbols.
					raw_metal *= (1.0 - livery_ink * 0.88);
				}
				metal = raw_metal;
			}

			float rough_scale = finish_rough_params.x;
			float rough_min = finish_rough_params.y;
			float rough_max = finish_rough_params.z;
			float bare_metal_target = finish_rough_params.w;

			float coat_strength = finish_coat_params.x;
			float spec_base = finish_coat_params.z;

			float skin_waviness = finish_skin_params.x;
			float rib_spacing = max(finish_skin_params.y, 0.25);
			float panel_var = finish_skin_params.z;
			float brushed_aniso = finish_skin_params.w;

			float edge_wear_cfg = finish_wear_params.x;
			float exhaust_oil_cfg = finish_wear_params.y;
			float grime_cfg = finish_wear_params.z;
			float fabric_cfg = finish_wear_params.w;

			float wing_root_x = max(finish_bounds.x, 0.35);
			float nose_z = finish_bounds.y;
			float tail_fab_z = finish_bounds.z;

			// Per-texel material masks: bare Alclad panels vs painted camo/anti-glare vs doped fabric.
			float bare_metal_mask = smoothstep(0.38, 0.72, raw_metal);
			float fabric_zone = fabric_cfg >= 0.88
				? smoothstep(nose_z + 0.65, nose_z + 1.35, pz)
				: smoothstep(tail_fab_z - 0.35, tail_fab_z + 0.45, pz);
			float fabric_mask = clamp(fabric_zone * fabric_cfg * (1.0 - bare_metal_mask), 0.0, 1.0);

			// Protect high-chroma roundels, fin flashes, and yellow ID bands from muddy discoloration.
			float max_c = max(albedo.r, max(albedo.g, albedo.b));
			float min_c = min(albedo.r, min(albedo.g, albedo.b));
			float marking_protect = max(smoothstep(0.22, 0.46, max_c - min_c), livery_ink * 0.90);

			// Deeper structural self-shadowing from baked Cycles AO (wing roots, cowling scoops, tail fillets).
			float ao_clean = smoothstep(0.06, 0.96, baked_ao);
			ao_out = mix(0.28, 1.0, ao_clean);
			ao_light_affect = 0.44;

			// Object-space discrete sheet-metal panel cell hash (zero-mean tonal + roughness breakup).
			float on_wing = smoothstep(wing_root_x * 0.65, wing_root_x * 1.25, abs(px));
			vec3 cell_pitch = mix(vec3(0.55, 0.50, 0.88), vec3(0.95, 0.45, 0.72), on_wing);
			vec3 panel_cell = floor(v_local_pos / cell_pitch);
			float h_tone = af_hash31(panel_cell + vec3(wear_seed * 0.37, 1.3, 4.7));
			float h_rough = af_hash31(panel_cell + vec3(19.7 + wear_seed * 0.53, 8.1, 2.9));
			float h_dir = af_hash31(panel_cell + vec3(31.1 + wear_seed * 0.19, 3.7, 11.3));

			// Zero-mean panel variation: painted camo stays <= +/-3.8% (mean 0%), bare Alclad +/-9.5%.
			float effective_panel_var = mix(
				min(panel_var, 0.042) * (1.0 - 0.62 * marking_protect),
				max(panel_var, 0.088),
				bare_metal_mask);
			float panel_tone = (h_tone - 0.5) * 2.0 * effective_panel_var;
			albedo *= (1.0 + panel_tone);

			// Subtle cool/warm oxide hue variation across replacement Alclad sheets.
			if (bare_metal_mask > 0.02) {
				vec3 alloy_tint = mix(vec3(0.985, 0.992, 1.012), vec3(1.015, 1.005, 0.985), h_dir);
				albedo *= mix(vec3(1.0), alloy_tint, bare_metal_mask);
			}

			// Calibrated single-lobe physical roughness per material class (avoids double-lobe
			// clearcoat GPU overhead and automotive-gloss glare while preserving wartime satin sheen):
			//   - Bare Alclad metal remaps baked ~0.525 down to gleaming 0.18..0.34 brushed aluminum.
			//   - Painted camo scales baked ORM roughness + satin binder bias per historical scheme.
			//   - Doped fabric surfaces remain flatter and more diffuse than metal skin.
			float paint_rough = raw_rough * rough_scale + (livery_active ? livery_surface_params.y : 0.0) - coat_strength * 0.055 * (1.0 - fabric_mask);
			float metal_rough = mix(bare_metal_target * 0.80, bare_metal_target * 1.24,
				clamp((raw_rough - 0.38) * 1.8 + 0.5, 0.0, 1.0));
			rough = mix(paint_rough, metal_rough, bare_metal_mask);
			rough += (h_rough - 0.5) * mix(0.085, 0.135, bare_metal_mask);
			rough = mix(rough, max(rough, 0.72) + 0.08, fabric_mask);

			// Brushed bare-metal directional mill grain (cheap 2D projected noise, distance-faded).
			if (bare_metal_mask > 0.02 && detail_fade > 0.01) {
				float aniso_gain = max(brushed_aniso, 0.65) * bare_metal_mask;
				vec2 grain_uv = h_dir > 0.5
					? vec2((px + py) * 7.5, pz * 125.0)
					: vec2(px * 125.0, (pz + py) * 7.5);
				float brush = (af_vnoise2(grain_uv + vec2(wear_seed * 0.11, 3.7)) - 0.5) * detail_fade;
				albedo *= 1.0 + brush * 0.060 * aniso_gain;
				rough += brush * 0.090 * aniso_gain;
			}

			// Shared fast 2D organic weathering noise (reused for grime, streaks & oil-canning).
			float macro_w = 0.5;
			if (detail_fade > 0.01) {
				macro_w = af_vnoise2(vec2((px + py * 0.73) * 1.75, pz * 1.75) + vec2(wear_seed * 0.29, 1.9));
				float streak_n = af_vnoise2(vec2((px + py * 0.85) * 4.4, pz * 0.52 + wear_seed * 0.41));

				// Subtle sheen breakup across painted panels (sun oxidation & hand-polishing).
				rough += (macro_w - 0.5) * 0.085 * (1.0 - fabric_mask * 0.5) * detail_fade;

				// Crevice & fillet grime tied strictly to baked Cycles AO recesses.
				float crevice = 1.0 - smoothstep(0.28, 0.80, baked_ao);
				float grime_amt = clamp(
					crevice * (0.55 + 0.60 * macro_w) * grime_cfg * wear_scale * (1.0 - 0.45 * marking_protect),
					0.0, 0.34) * detail_fade;
				vec3 grime_col = vec3(0.068, 0.062, 0.052);
				albedo = mix(albedo, grime_col, grime_amt * 0.55);
				rough = mix(rough, 0.86, grime_amt * 0.45);
				metal *= (1.0 - grime_amt * 0.45);

				// Exhaust soot & oil airflow streaks trailing aft along +Z behind cowling & wing roots.
				float aft_cowling = smoothstep(nose_z + 0.55, nose_z + 1.35, pz)
					* (1.0 - smoothstep(nose_z + 2.8, nose_z + 5.6, pz));
				float flank_band = (1.0 - smoothstep(wing_root_x * 0.72, wing_root_x * 1.35, abs(px)))
					* smoothstep(-0.55, 0.05, py) * (1.0 - smoothstep(0.32, 0.68, py));
				float belly_oil = (1.0 - smoothstep(wing_root_x * 0.55, wing_root_x * 1.10, abs(px)))
					* smoothstep(0.15, -0.30, py)
					* smoothstep(nose_z + 0.9, nose_z + 2.2, pz)
					* (1.0 - smoothstep(tail_fab_z - 0.4, tail_fab_z + 0.8, pz));
				float exhaust_mask = clamp(
					aft_cowling * flank_band * smoothstep(0.36, 0.84, streak_n) * exhaust_oil_cfg * wear_scale,
					0.0, 0.25) * detail_fade;
				float oil_mask = clamp(
					belly_oil * smoothstep(0.44, 0.86, streak_n) * exhaust_oil_cfg * wear_scale * 0.85,
					0.0, 0.22) * detail_fade;

				albedo = mix(albedo, vec3(0.048, 0.044, 0.040), exhaust_mask * 0.74);
				rough = mix(rough, 0.90, exhaust_mask * 0.65);
				albedo = mix(albedo, vec3(0.062, 0.054, 0.042), oil_mask * 0.58);
				rough = mix(rough, 0.24, oil_mask * 0.55);

				// Restrained edge/fastener & wing-root walkway scuffing to bare duralumin (painted metal only).
				if (bare_metal_mask < 0.85 && fabric_mask < 0.85 && edge_wear_cfg > 0.01) {
					float nm_slope = length(nm_sample.xy - vec2(0.5)) * 2.0;
					float geom_edge = smoothstep(0.09, 0.30, length(fwidth(NORMAL)));
					float edge_signal = max(smoothstep(0.08, 0.34, nm_slope) * 0.85, geom_edge * 0.95);
					float walkway = smoothstep(wing_root_x * 0.45, wing_root_x * 0.85, abs(px))
						* (1.0 - smoothstep(wing_root_x * 1.15, wing_root_x * 1.75, abs(px)))
						* smoothstep(0.05, 0.40, v_local_n.y)
						* smoothstep(nose_z + 1.2, nose_z + 2.2, pz)
						* (1.0 - smoothstep(tail_fab_z - 1.2, tail_fab_z - 0.1, pz));
					float cluster = smoothstep(0.54, 0.84, macro_w * 0.62 + streak_n * 0.38 + walkway * 0.26);
					float chip = clamp(
						edge_signal * cluster * smoothstep(0.45, 0.90, baked_ao)
						* edge_wear_cfg * wear_scale * (1.0 - bare_metal_mask) * (1.0 - fabric_mask)
						* (1.0 - 0.65 * marking_protect),
						0.0, 0.42) * detail_fade;
					float primer_ring = smoothstep(0.04, 0.18, chip) * (1.0 - smoothstep(0.18, 0.32, chip));
					float bare_core = smoothstep(0.14, 0.36, chip);
					albedo = mix(albedo, vec3(0.30, 0.34, 0.21), primer_ring * 0.45);
					albedo = mix(albedo, vec3(0.56, 0.58, 0.61), bare_core * 0.72);
					metal = mix(metal, 0.78, bare_core * 0.82);
					rough = mix(rough, 0.30, bare_core * 0.75);
				}
			}

			// Stressed-skin micro-waviness (oil-canning between ribs & stringers): per-sheet phase
			// jitter + elongated rib pitch avoids any synthetic checkerboard while subtly undulating
			// specular highlights; projected onto vertex-precomputed local tangent/binormal.
			float wave_amp = skin_waviness * wave_fade * (1.0 - fabric_mask);
			if (wave_amp > 0.002) {
				float kz = 6.2831853 / rib_spacing;
				float kxy = 6.2831853 / (rib_spacing * 1.38);
				float env = (0.35 + 0.65 * macro_w) * (0.65 + 0.35 * h_rough);
				float phase_z = pz * kz + h_tone * 6.2831853 + macro_w * 2.1 + wear_seed * 0.73;
				float phase_xy = (px + py * 0.55) * kxy + h_dir * 6.2831853 + macro_w * 1.7 + wear_seed * 0.31;
				float sz = sin(phase_z);
				float cz = cos(phase_z);
				float sxy = sin(phase_xy);
				float cxy = cos(phase_xy);

				float gain = wave_amp * env * mix(0.024, 0.034, bare_metal_mask);
				vec3 grad_local = vec3(sz * cxy * 0.85 * gain, sz * cxy * 0.42 * gain, cz * sxy * gain);
				float inv_ns = 0.5 / max(normal_scale, 0.25);
				nm_sample.x = clamp(nm_sample.x - dot(grad_local, v_tangent_local) * inv_ns, 0.04, 0.96);
				nm_sample.y = clamp(nm_sample.y - dot(grad_local, v_binormal_local) * inv_ns, 0.04, 0.96);
			} else if (fabric_mask > 0.25 && wave_fade > 0.01) {
				float rib_k = 6.2831853 / max(rib_spacing * 0.72, 0.22);
				float rib_slope = cos(px * rib_k) * 0.015 * fabric_mask * wave_fade;
				float inv_ns = 0.5 / max(normal_scale, 0.25);
				nm_sample.x = clamp(nm_sample.x - rib_slope * v_tangent_local.x * inv_ns, 0.04, 0.96);
				nm_sample.y = clamp(nm_sample.y - rib_slope * v_binormal_local.x * inv_ns, 0.04, 0.96);
			}

			// Dielectric satin specular F0 + calibrated roughness (driven by physical sky/cloud IBL).
			spec = mix(clamp(spec_base + coat_strength * 0.06, 0.36, 0.64), 0.38, fabric_mask);
			rough = clamp(rough, rough_min, rough_max);
		} else if (material_mode == 1) {
			// --- Untextured painted exterior hardware (canopy frames, spinners, cowl flaps, gear doors) ---
			float macro_h = detail_fade > 0.01 ? af_vnoise2(vec2(px * 8.5 + py * 4.0, pz * 8.5 + wear_seed * 0.23)) : 0.5;
			float geom_edge = smoothstep(0.06, 0.26, length(fwidth(NORMAL))) * detail_fade;
			float chip = clamp(geom_edge * smoothstep(0.42, 0.78, macro_h) * finish_wear_params.x * wear_scale * 0.55, 0.0, 0.42);
			albedo *= 1.0 + (macro_h - 0.5) * 0.055;
			albedo = mix(albedo, vec3(0.56, 0.58, 0.61), chip * 0.65);
			rough = clamp(mix(raw_rough * 0.76 + (macro_h - 0.5) * 0.07, 0.26, chip * 0.80), 0.20, 0.88);
			metal = clamp(mix(raw_metal, 0.78, chip * 0.80), 0.0, 0.90);
			spec = 0.62;
		} else if (material_mode == 2) {
			// --- Machined bare metal hardware (oleo struts, wheel hubs, chrome, gun barrels) ---
			float brush = detail_fade > 0.01
				? (af_vnoise2(vec2((px + pz) * 85.0, py * 18.0 + wear_seed * 0.15)) - 0.5) * detail_fade
				: 0.0;
			albedo *= 1.0 + brush * 0.08;
			rough = clamp(raw_rough * 0.86 + brush * 0.09, 0.08, 0.72);
			metal = clamp(max(raw_metal, 0.55), 0.0, 0.98);
			spec = 0.60;
		} else if (material_mode == 3) {
			// --- Vulcanized rubber landing-gear tyres ---
			float dust = detail_fade > 0.01 ? af_vnoise2(vec2((px + py) * 18.0, pz * 18.0 + wear_seed * 0.31)) : 0.5;
			albedo = mix(albedo * (0.94 + dust * 0.12), vec3(0.14, 0.125, 0.105), 0.14 * dust * wear_scale);
			rough = clamp(max(raw_rough, 0.82) + (dust - 0.5) * 0.08, 0.72, 0.96);
			metal = 0.0;
			spec = 0.34;
		}

		// Dynamic rain wetness across all exterior roles: darkens porous paint/rubber/fabric and adds
		// glossy airflow-streaked specular water film.
		if (wetness > 0.01) {
			float rivulet = detail_fade > 0.01
				? af_vnoise2(vec2((px + py) * 8.5, pz * 1.4 - ground_weather_levels.z * 2.2))
				: 0.55;
			float wet_film = clamp(wetness * (0.68 + 0.48 * rivulet), 0.0, 1.0);
			float porosity = material_mode == 3 ? 0.30 : (1.0 - metal) * 0.22;
			albedo *= (1.0 - porosity * wet_film);
			rough = mix(rough, 0.10, wet_film * 0.76);
			spec = mix(spec, 0.82, wet_film * 0.75);
		}
	} else {
		// Double-sided hollow cavity interior tint on severed shells / LOD1-2 backfaces.
		albedo = vec3(0.085, 0.095, 0.070);
		rough = 0.88;
		metal = 0.16;
	}

	// 2. Battle damage scorching, engine oil wash, and (under AIRFRAME_FRACTURE_CUTS) sheared fracture lips.
	float max_scorch = max(max(damage_scorch.x, damage_scorch.y), max(damage_scorch.z, damage_scorch.w));
	float max_panel = max(max(panel_damage.x, panel_damage.y), max(panel_damage.z, panel_damage.w));

	if (detached_mask != 0u || max_scorch > 0.002 || max_panel > 0.002) {
		float in_wing_band = smoothstep(wing_z_min - 0.35, wing_z_min + 0.15, pz)
			* (1.0 - smoothstep(rear_fuse_z - 0.25, rear_fuse_z + 0.40, pz));
		float w_wing_l = smoothstep(inner_abs * 0.55, inner_abs * 1.15, -px) * in_wing_band;
		float w_wing_r = smoothstep(inner_abs * 0.55, inner_abs * 1.15, px) * in_wing_band;
		float w_tail = smoothstep(rear_fuse_z - 0.35, rear_fuse_z + 0.65, pz);
		float w_fuse = (1.0 - smoothstep(inner_abs * 0.70, inner_abs * 1.35, abs(px))) * (1.0 - w_tail);

		float local_dmg = clamp(
			w_wing_l * panel_damage.x + w_wing_r * panel_damage.y + w_tail * panel_damage.z + w_fuse * panel_damage.w,
			0.0, 1.0);
		float local_fire = clamp(
			w_fuse * damage_scorch.x + w_wing_l * damage_scorch.y + w_wing_r * damage_scorch.z,
			0.0, 1.0);

		float wash_n = af_vnoise3(vec3(px * 1.15, py * 1.35, pz * 0.42)) * 0.68
			+ af_vnoise3(vec3(px * 2.35 + 3.2, py * 2.40 - 1.9, pz * 0.90)) * 0.32;
		float aft_mask = smoothstep(wing_z_min - 0.50, wing_z_min + 0.75, pz);
		float oil_wash_drive = max(damage_scorch.w * 0.55, local_dmg * 0.48) * aft_mask;
		float oil_wash = mix(0.28, 0.82, wash_n) * oil_wash_drive * (0.35 + 0.65 * w_fuse);

		float scorch_amt = clamp(oil_wash * 0.52 + local_fire * mix(0.28, 0.62, wash_n), 0.0, 0.78);
		vec3 soot_col = vec3(0.042, 0.038, 0.034);
		albedo = mix(albedo, soot_col, scorch_amt);
		rough = mix(rough, 0.94, scorch_amt * 0.85);
		metal = mix(metal, 0.04, scorch_amt * 0.78);
		spec *= (1.0 - scorch_amt * 0.45);

#ifdef AIRFRAME_FRACTURE_CUTS
		float lip_width = 0.036 * scale_ref;
		float rim_width = 0.34 * scale_ref;
		if (edge_dist < rim_width) {
			float rim_noise = af_vnoise3(v_local_pos * 10.5);
			float rim_scorch = 1.0 - smoothstep(lip_width * 0.6, rim_width, edge_dist + (rim_noise - 0.5) * 0.14 * scale_ref);
			albedo = mix(albedo, vec3(0.038, 0.034, 0.030), rim_scorch * 0.88);
			rough = mix(rough, 0.92, rim_scorch * 0.80);
			metal = mix(metal, 0.10, rim_scorch * 0.70);
			spec *= (1.0 - rim_scorch * 0.45);

			float sheared_lip = 1.0 - smoothstep(0.0, lip_width, edge_dist);
			albedo = mix(albedo, vec3(0.58, 0.60, 0.63), sheared_lip * (FRONT_FACING ? 0.85 : 0.55));
			metal = mix(metal, 0.86, sheared_lip * 0.85);
			rough = mix(rough, 0.34, sheared_lip * 0.80);

			float ember_limit = 0.14 * scale_ref;
			if (edge_dist < ember_limit && local_fire > 0.02) {
				float ember_flicker = 0.78 + 0.22 * sin(TIME * 7.3 + pz * 3.1 + px * 2.7);
				float ember_band = (1.0 - smoothstep(0.0, ember_limit, edge_dist)) * (0.45 + 0.55 * rim_noise);
				emission += vec3(1.55, 0.36, 0.05) * ember_band * local_fire * ember_flicker;
			}
		}
#endif
	}

	if ((has_normal_tex || (material_mode == 0 && wave_fade > 0.01)) && FRONT_FACING) {
		NORMAL_MAP = nm_sample;
		NORMAL_MAP_DEPTH = normal_scale;
	}

	ALBEDO = albedo;
	ROUGHNESS = clamp(rough, 0.04, 1.0);
	METALLIC = clamp(metal, 0.0, 1.0);
	SPECULAR = clamp(spec, 0.0, 1.0);
	AO = ao_out;
	AO_LIGHT_AFFECT = ao_light_affect;
	EMISSION = emission;

	// Skip aerial-perspective fog math on close-up aircraft (< 25 m) and Gallery (atmo_range.w == 0);
	// always assign FOG unconditionally so Godot never substitutes default opaque black fog.
	if (atmo_range.w > 0.0 && view_dist > 25.0) {
		vec4 f = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
		f.a *= smoothstep(25.0, 60.0, view_dist);
		FOG = f;
	} else {
		FOG = vec4(0.0);
	}
}
