shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx, cull_disabled;

// Fleet-wide battle-damaged exterior airframe PBR shader (Protected, ADR-0015).
// All rights reserved — project-original shader, never label CC BY.
//
// Preserves original glTF/StandardMaterial3D PBR textures and scalar factors
// (roughness_tex uses .g and metallic_tex uses .b to match Godot glTF ORM packing
// as well as single-channel greyscale maps), while adding:
//   - Deterministic jagged aluminum-tear fracture discard planes driven by
//     AirframeDamageState.DetachedMask (32-bit bitmask):
//       bit  2 = FuselageRear
//       bit  4 = WingInnerL    bit  5 = WingOuterL
//       bit  6 = WingInnerR    bit  7 = WingOuterR
//       bit 12 = TailplaneL    bit 13 = TailplaneR
//       bit 16 = Fin
//   - Exposed sheared duralumin lip glint + curled soot rim + tight embers on active burning seams
//   - Darkened matte interior cavity tint on !FRONT_FACING hollow backfaces
//   - Subtle low-frequency oil/soot darkening trailing aft along +Z from damaged engines & burning zones
//
// Coordinates are aircraft model-local Godot space (+X right, +Y up, -Z forward).

uniform sampler2D albedo_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic;
uniform sampler2D roughness_tex : hint_default_white, filter_linear_mipmap_anisotropic;
uniform sampler2D metallic_tex : hint_default_white, filter_linear_mipmap_anisotropic;
uniform vec4 albedo_color : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float roughness_val = 0.65;
uniform float metallic_val = 0.15;
uniform float normal_scale = 1.0;
uniform bool has_albedo_tex = false;
uniform bool has_normal_tex = false;
uniform bool has_roughness_tex = false;
uniform bool has_metallic_tex = false;

// Driven from AirframeDamageVisualModel.ComputeShaderUniforms:
uniform uint detached_mask = 0u;
uniform vec4 wing_cut_x = vec4(-0.6, -2.5, 0.6, 2.5);   // (innerL, outerL, innerR, outerR)
uniform vec4 tail_cut_zy = vec4(2.2, 3.6, 0.85, -2.4);  // (rearFuseZ, tailplaneZ, finY, wingZMin)
uniform vec4 tail_shape = vec4(0.33, 0.0, 100.0, 3.6);    // (tail root half width, |x| of the fin, half width of the fin cut, finZ)
uniform float boom_x = 0.0;                               // |x| where the tail booms begin, 0 = none
uniform vec4 damage_scorch = vec4(0.0, 0.0, 0.0, 0.0);  // (centerFire, wingLFire, wingRFire, overallScorch)
uniform vec4 panel_damage = vec4(0.0, 0.0, 0.0, 0.0);   // (wingL, wingR, tail, fuselage) 0..1

// Aerial wires whose tail end is gone: they are baked into the hardware meshes, so they are cut out by their path.
uniform int lost_wire_count = 0;
uniform vec3 lost_wire_from[8];
uniform vec3 lost_wire_to[8];

// Place of the mesh in the model: merged hardware keeps the origin and rotation (quaternion) of its first piece.
instance uniform vec3 mesh_origin = vec3(0.0);
instance uniform vec4 mesh_rotation = vec4(0.0, 0.0, 0.0, 1.0);

varying vec3 v_local_pos;

float hash31(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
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
	float nxy0 = mix(nx00, nx10, f.y);
	float nxy1 = mix(nx01, nx11, f.y);
	return mix(nxy0, nxy1, f.z);
}

float tear_noise(vec3 p) {
	return vnoise3(p) * 0.62 + vnoise3(p * 2.37 + vec3(4.1, -2.7, 7.3)) * 0.38 - 0.5;
}

void vertex() {
	v_local_pos = VERTEX + 2.0 * cross(mesh_rotation.xyz, cross(mesh_rotation.xyz, VERTEX) + mesh_rotation.w * VERTEX) + mesh_origin;
}

void fragment() {
	float px = v_local_pos.x;
	float py = v_local_pos.y;
	float pz = v_local_pos.z;

	for (int i = 0; i < lost_wire_count; i++) {
		vec3 along = lost_wire_to[i] - lost_wire_from[i];
		vec3 to_point = v_local_pos - lost_wire_from[i];
		vec3 off = to_point - along * clamp(dot(to_point, along) / dot(along, along), 0.0, 1.0);
		if (dot(off, off) < 0.0006) {
			discard;
		}
	}

	float inner_l = wing_cut_x.x;
	float outer_l = wing_cut_x.y;
	float inner_r = wing_cut_x.z;
	float outer_r = wing_cut_x.w;
	float rear_fuse_z = tail_cut_zy.x;
	float tailplane_z = tail_cut_zy.y;
	float fin_y = tail_cut_zy.z;
	float wing_z_min = tail_cut_zy.w;

	float inner_abs = max(0.25, max(abs(inner_l), abs(inner_r)));
	float outer_abs = max(inner_abs + 0.30, max(abs(outer_l), abs(outer_r)));
	float scale_ref = clamp(outer_abs / 2.75, 0.75, 2.60);
	float tail_root_x = tail_shape.x;

	// Distance (m) from the nearest active fracture seam on the surviving side.
	float edge_dist = 100.0;
	if (detached_mask != 0u) {
		float wing_amp = clamp(outer_abs * 0.065, 0.14, 0.55);
		float fuse_amp = clamp(inner_abs * 0.16, 0.10, 0.34);
		float tail_amp = clamp(inner_abs * 0.14, 0.08, 0.28);
		bool in_wing_z = (pz > wing_z_min) && (pz < rear_fuse_z);

		// WingInnerL (bit 4) / WingOuterL (bit 5) — bounded to wing Z band so fuselage/tail stay intact.
		if (in_wing_z && px < 0.0) {
			if ((detached_mask & (1u << 4u)) != 0u) {
				float n = tear_noise(vec3(py * 2.8, pz * 2.4 + 1.7, 3.1));
				float cut_x = inner_l + n * wing_amp;
				if (px < cut_x) {
					discard;
				}
				edge_dist = min(edge_dist, px - cut_x);
			} else if ((detached_mask & (1u << 5u)) != 0u) {
				float n = tear_noise(vec3(py * 3.1, pz * 2.6 + 8.3, 5.7));
				float cut_x = outer_l + n * wing_amp;
				if (px < cut_x) {
					discard;
				}
				edge_dist = min(edge_dist, px - cut_x);
			}
		}

		// WingInnerR (bit 6) / WingOuterR (bit 7).
		if (in_wing_z && px > 0.0) {
			if ((detached_mask & (1u << 6u)) != 0u) {
				float n = tear_noise(vec3(py * 2.9, pz * 2.5 + 13.7, -2.3));
				float cut_x = inner_r - n * wing_amp;
				if (px > cut_x) {
					discard;
				}
				edge_dist = min(edge_dist, cut_x - px);
			} else if ((detached_mask & (1u << 7u)) != 0u) {
				float n = tear_noise(vec3(py * 3.2, pz * 2.7 + 19.1, -6.9));
				float cut_x = outer_r - n * wing_amp;
				if (px > cut_x) {
					discard;
				}
				edge_dist = min(edge_dist, cut_x - px);
			}
		}

		// FuselageRear (bit 2) — tears the empennage off aft of rear_fuse_z without clipping wings.
		if ((detached_mask & (1u << 2u)) != 0u) {
			float n = tear_noise(vec3(px * 2.6 + 5.1, py * 2.6 - 3.7, 11.3));
			float cut_z = rear_fuse_z + n * fuse_amp;
			if (pz > cut_z) {
				discard;
			}
			edge_dist = min(edge_dist, cut_z - pz);
		} else if (boom_x > 0.0 && pz >= rear_fuse_z && (detached_mask & (px < 0.0 ? (1u << 4u) : (1u << 6u))) != 0u
				&& abs(px) > boom_x - tail_amp) {  // a lost inner wing takes its tail boom along
			float cut_x = boom_x + tear_noise(vec3(py * 3.4, pz * 3.0 + 31.7, 6.1)) * tail_amp;
			if (abs(px) > cut_x) {
				discard;
			}
			edge_dist = min(edge_dist, cut_x - abs(px));
		} else if (pz > min(tailplane_z, tail_shape.w)) {
			// TailplaneL (bit 12), TailplaneR (bit 13), and Fin (bit 16) when rear fuselage survives.
			if ((detached_mask & (1u << 12u)) != 0u && px < 0.0 && pz > tailplane_z) {
				float n = tear_noise(vec3(py * 3.4, pz * 3.0 + 23.3, 4.9));
				float cut_x = -tail_root_x + n * tail_amp;
				if (px < cut_x) {
					discard;
				}
				edge_dist = min(edge_dist, px - cut_x);
			}
			if ((detached_mask & (1u << 13u)) != 0u && px > 0.0 && pz > tailplane_z) {
				float n = tear_noise(vec3(py * 3.5, pz * 3.1 - 17.9, 9.2));
				float cut_x = tail_root_x - n * tail_amp;
				if (px > cut_x) {
					discard;
				}
				edge_dist = min(edge_dist, cut_x - px);
			}
			if ((detached_mask & (1u << 16u)) != 0u && pz > tail_shape.w && py > fin_y - tail_amp
					&& abs(abs(px) - tail_shape.y) < tail_shape.z) {  // not a tailplane with dihedral
				float n = tear_noise(vec3(px * 3.8 + 14.3, pz * 2.8, 2.7));
				float cut_y = fin_y + n * tail_amp;
				if (py > cut_y) {
					discard;
				}
				edge_dist = min(edge_dist, cut_y - py);
			}
		}
	}

	// Preserve original exterior PBR base textures and scalar multipliers.
	vec4 base_sample = has_albedo_tex ? texture(albedo_tex, UV) : vec4(1.0);
	vec3 albedo = base_sample.rgb * albedo_color.rgb;
	float rough = has_roughness_tex ? texture(roughness_tex, UV).g * roughness_val : roughness_val;
	float metal = has_metallic_tex ? texture(metallic_tex, UV).b * metallic_val : metallic_val;

	if (has_normal_tex && FRONT_FACING) {
		NORMAL_MAP = texture(normal_tex, UV).xyz;
		NORMAL_MAP_DEPTH = normal_scale;
	}

	vec3 emission = vec3(0.0);

	// Double-sided hollow cavity interior tint for severed wings/fuselage shells.
	if (!FRONT_FACING) {
		albedo = vec3(0.085, 0.095, 0.070);
		rough = 0.88;
		metal = 0.16;
	}

	float max_scorch = max(max(damage_scorch.x, damage_scorch.y), max(damage_scorch.z, damage_scorch.w));
	float max_panel = max(max(panel_damage.x, panel_damage.y), max(panel_damage.z, panel_damage.w));

	if (detached_mask != 0u || max_scorch > 0.002 || max_panel > 0.002) {
		// Smooth zone masks matching aircraft local coordinates.
		float in_wing_band = smoothstep(wing_z_min - 0.35, wing_z_min + 0.15, pz)
			* (1.0 - smoothstep(rear_fuse_z - 0.25, rear_fuse_z + 0.40, pz));
		float w_wing_l = smoothstep(inner_abs * 0.55, inner_abs * 1.15, -px) * in_wing_band;
		float w_wing_r = smoothstep(inner_abs * 0.55, inner_abs * 1.15, px) * in_wing_band;
		float w_tail = smoothstep(rear_fuse_z - 0.35, rear_fuse_z + 0.65, pz);
		float w_fuse = (1.0 - smoothstep(inner_abs * 0.70, inner_abs * 1.35, abs(px))) * (1.0 - w_tail);

		float local_dmg = clamp(
			w_wing_l * panel_damage.x +
			w_wing_r * panel_damage.y +
			w_tail * panel_damage.z +
			w_fuse * panel_damage.w,
			0.0, 1.0);
		float local_fire = clamp(
			w_fuse * damage_scorch.x +
			w_wing_l * damage_scorch.y +
			w_wing_r * damage_scorch.z,
			0.0, 1.0);

		// Subtle low-frequency oil/soot darkening trailing aft along +Z from damaged engines & burning zones.
		float wash_n = vnoise3(vec3(px * 1.15, py * 1.35, pz * 0.42)) * 0.68
			+ vnoise3(vec3(px * 2.35 + 3.2, py * 2.40 - 1.9, pz * 0.90)) * 0.32;
		float aft_mask = smoothstep(wing_z_min - 0.50, wing_z_min + 0.75, pz);
		float oil_wash_drive = max(damage_scorch.w * 0.55, local_dmg * 0.48) * aft_mask;
		float oil_wash = mix(0.28, 0.82, wash_n) * oil_wash_drive * (0.35 + 0.65 * w_fuse);

		// Matte carbonized soot darkening from fires and damaged-engine wash (no stripes or pitting).
		float scorch_amt = clamp(oil_wash * 0.52 + local_fire * mix(0.28, 0.62, wash_n), 0.0, 0.78);
		vec3 soot_col = vec3(0.042, 0.038, 0.034);
		albedo = mix(albedo, soot_col, scorch_amt);
		rough = mix(rough, 0.94, scorch_amt * 0.85);
		metal = mix(metal, 0.04, scorch_amt * 0.78);

		// Fracture-seam bare sheared aluminum lip + curled scorched edge.
		float lip_width = 0.036 * scale_ref;
		float rim_width = 0.34 * scale_ref;
		if (edge_dist < rim_width) {
			float rim_noise = vnoise3(v_local_pos * 10.5);
			float rim_scorch = (1.0 - smoothstep(lip_width * 0.6, rim_width, edge_dist + (rim_noise - 0.5) * 0.14 * scale_ref));
			albedo = mix(albedo, vec3(0.038, 0.034, 0.030), rim_scorch * 0.88);
			rough = mix(rough, 0.92, rim_scorch * 0.80);
			metal = mix(metal, 0.10, rim_scorch * 0.70);

			float sheared_lip = 1.0 - smoothstep(0.0, lip_width, edge_dist);
			albedo = mix(albedo, vec3(0.58, 0.60, 0.63), sheared_lip * (FRONT_FACING ? 0.85 : 0.55));
			metal = mix(metal, 0.86, sheared_lip * 0.85);
			rough = mix(rough, 0.34, sheared_lip * 0.80);

			// Tight warm ember glow strictly hugging an active burning fracture seam.
			float ember_limit = 0.14 * scale_ref;
			if (edge_dist < ember_limit && local_fire > 0.02) {
				float ember_flicker = 0.78 + 0.22 * sin(TIME * 7.3 + pz * 3.1 + px * 2.7);
				float ember_band = (1.0 - smoothstep(0.0, ember_limit, edge_dist)) * (0.45 + 0.55 * rim_noise);
				emission += vec3(1.55, 0.36, 0.05) * ember_band * local_fire * ember_flicker;
			}
		}
	}

	ALBEDO = albedo;
	ROUGHNESS = clamp(rough, 0.04, 1.0);
	METALLIC = clamp(metal, 0.0, 1.0);
	EMISSION = emission;
}
