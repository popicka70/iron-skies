#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "ground_weather.gdshaderinc"
uniform bool instanced = true;
// Palette colours are pre-linearized on CPU in StructureStreamer.ColourTable / RoofColourTable.
uniform vec3 wall_colors[16];
uniform vec3 roof_colors[16];
// Explicit PBR Texture2DArray slice index per palette colour entry (ADR-0043 / Spec 0078).
uniform int wall_materials[16];
uniform int roof_materials[16];
// Kit facade grammar (x: ground_floor_h m, y: shopfront_chance, z: cornice_strength, w: shutter_chance).
uniform vec4 kit_facade_params = vec4(3.3, 0.42, 0.60, 0.25);
// Kit facade grammar 2 (x: attic_window_chance, y: glass_reflectivity, z: eave_overhang_m, w: reserved).
uniform vec4 kit_facade_params2 = vec4(0.50, 0.85, 0.34, 0.0);
uniform float window_fade_distance = 1650.0;
uniform bool lod_debug = false;
uniform float night_blackout = 0.0;
// Merged L2 block prisms (flat-topped) stand in for a block of real buildings, whose
// shadowed sides, pitched roofs and gaps read darker than a flat sunlit prism. Shades
// fitted with `tools/check_lod_continuity.py capture --reference` (band_dE ~2 against
// instanced buildings at the same pixels; docs/architecture/structures.md).
uniform float merged_roof_shade = 0.86;
uniform float merged_wall_shade = 0.77;
uniform float merged_normal_up = 0.0;
// Seen from a low angle the instanced buildings show their pitched roofs side-on, so a
// merged wall carries part of the roof colour to keep the block's overall hue.
uniform float merged_wall_roof_mix = 0.35;
// Seen from altitude at an oblique angle (30-60 deg down), a real city block exposes both
// pitched roofs and sunlit/shaded internal walls facing the camera. A small wall-colour
// contribution and a view-directed normal tilt reproduce that urban-canopy response smoothly
// across viewing angle and sun azimuth (zero at nadir).
uniform float merged_roof_wall_mix = 0.08;
uniform float merged_roof_view_tilt = 0.55;
// x,y: fade-in band (start, end); z,w: fade-out band (start, end), metres.
instance uniform vec4 fade = vec4(-2.0, -1.0, 1.0e9, 2.0e9);
instance uniform bool merged_block = false;
uniform bool has_damage_mask = false;
uniform sampler2D block_damage_mask : filter_linear, repeat_disable;
// Spec 0088 Phase 3: optional smooth L2 block damage blending (prevents 1-frame snap).
uniform bool has_prev_damage_mask = false;
uniform sampler2D prev_block_damage_mask : filter_linear, repeat_disable;
uniform float block_damage_blend = 1.0;
uniform sampler2DArray struct_albedo_arr : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray struct_normal_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float struct_textures_enabled = 0.0;

varying vec2 facade;          // metres along the wall, metres above base
varying flat float body_top;  // eave height above base, metres
varying flat vec4 palette;
varying vec3 world_pos;
#ifndef STRUCTURE_MERGED_BLOCK_INTACT
varying flat float scorch;
varying float interior_char;
varying vec2 block_mask_uv;
varying flat float collapse_dust;
varying flat float wall_span;
varying flat float wall_aspect_flag; // +1 long/normal wall, -1 narrow gable/end wall
varying vec2 roof_local_xz;
varying float roof_rise_norm;
#endif

// Pre-linearized sRGB colour constants (pow(c, 2.2)) to avoid runtime pow() ALU.
const vec3 RUBBLE_COL_LIN = vec3(0.0056363, 0.0047628, 0.0040775);
const vec3 BLACKOUT_WARM_LO_LIN = vec3(1.0000000, 0.3016766, 0.0289912);
const vec3 BLACKOUT_WARM_HI_LIN = vec3(1.0000000, 0.4854355, 0.0931652);
const vec3 COLOMBAGE_BEAM_LIN = vec3(0.0432977, 0.0202762, 0.0094232);
const vec3 PILASTER_BAND_LIN = vec3(0.0707403, 0.0289912, 0.0177445);
const vec3 GLASS_DARK_LIN = vec3(0.0038, 0.0055, 0.0085);
const vec3 GLASS_CURTAIN_LIN = vec3(0.048, 0.046, 0.040);
const vec3 GLASS_SKY_REFLECT_LIN = vec3(0.088, 0.138, 0.215);
const vec3 SHOPFRONT_FASCIA_LIN = vec3(0.032, 0.028, 0.025);
const vec3 SHUTTER_OLIVE_LIN = vec3(0.032, 0.056, 0.038);
const vec3 SHUTTER_SLATE_LIN = vec3(0.038, 0.052, 0.068);
const vec3 SHUTTER_WOOD_LIN = vec3(0.058, 0.038, 0.024);
const vec3 TRIM_CREAM_LIN = vec3(0.46, 0.44, 0.38);
const vec3 BROKEN_GLASS_LIN = vec3(0.0002989, 0.0002732, 0.0003258);
const vec3 FACADE_WARM_HI_LIN = vec3(1.0000000, 0.4854355, 0.1056490);
const vec3 CHAR_COL_LIN = vec3(0.0012553, 0.0010366, 0.0009357);
const vec3 ASH_COL_LIN = vec3(0.0006666, 0.0005505, 0.0004797);

// Mean roughness (alpha) of the 12 texture slices. Inside one slice it varies by only 0.02 to 0.07,
// so distant buildings use the mean. NORMAL and ROUGHNESS are calculated twice per frame when SSAO or
// SSIL is on (depth pre-pass); keep noise and texture samples out of them beyond close range.
const float SLICE_ROUGHNESS[12] = {0.891, 0.862, 0.835, 0.886, 0.804, 0.727, 0.671, 0.885, 0.596, 0.897, 0.813, 0.884};
const float ROUGHNESS_DETAIL_START_M = 450.0;
const float ROUGHNESS_DETAIL_END_M = 700.0;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

#ifndef STRUCTURE_MERGED_BLOCK_INTACT
float value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = hash12(i);
	float b = hash12(i + vec2(1.0, 0.0));
	float c = hash12(i + vec2(0.0, 1.0));
	float d = hash12(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}
#endif

void vertex() {
	palette = COLOR;
#ifdef STRUCTURE_MERGED_BLOCK_INTACT
	facade = UV;
	body_top = UV2.x;
#else
	if (instanced) {
		float size_x = length(MODEL_MATRIX[0].xyz);
		float size_y = length(MODEL_MATRIX[1].xyz);
		float size_z = length(MODEL_MATRIX[2].xyz);
		float roof_h = INSTANCE_CUSTOM.x;
		vec3 v = VERTEX;
		if (UV2.x > 0.0) {
			float inset = UV2.x * (size_z * 0.5) / max(size_x, 0.01);
			v.x = sign(v.x) * max(abs(v.x) - inset, 0.0);
		}
		if (UV2.y > 0.0 && roof_h > 0.0001) {
			v.y = 1.0 + UV2.y * roof_h / max(size_y, 0.01);
		}
		// ADR-0043 metric-offset L0a near kit: UV = (radial_out_m, vertical_m).
		// Simple L0b/L1 meshes have UV = (0, 0) -> bit-identical.
		if (abs(UV.x) > 0.0001) {
			float dx = abs(v.x) > 0.01 ? sign(v.x) * UV.x / max(size_x, 1.5) : 0.0;
			float dz = abs(v.z) > 0.01 ? sign(v.z) * UV.x / max(size_z, 1.5) : 0.0;
			v.x += clamp(dx, -0.18, 0.14);
			v.z += clamp(dz, -0.18, 0.14);
		}
		if (abs(UV.y) > 0.0001) {
			v.y += clamp(UV.y / max(size_y, 2.0), -0.12, 0.22);
		}
		// Spec 0088 Phase 3: opt-in smooth reveal / collapse transition via unused INSTANCE_CUSTOM.zw.
		// Preserves 100% bit-identical rendering whenever INSTANCE_CUSTOM.z == 0 && INSTANCE_CUSTOM.w == 0.
		float collapse_t = clamp(INSTANCE_CUSTOM.z, 0.0, 1.0);
		float collapse_param = INSTANCE_CUSTOM.w;
		collapse_dust = 0.0;
		if (collapse_t > 0.0005) {
			float h_above = max(v.y, 0.0);
			if (collapse_param < -0.001) {
				v.y *= mix(1.0, 0.14, collapse_t);
				collapse_dust = collapse_t * clamp(-collapse_param, 0.0, 1.0);
			} else if (collapse_param > 0.001) {
				float ang = collapse_param * 6.2831853;
				vec2 push_dir = vec2(cos(ang), sin(ang));
				float lean = collapse_t * collapse_t * 0.58 * h_above;
				float jitter = (hash12(vec2(v.x * 13.7 + v.z * 7.3, palette.a * 41.0)) - 0.5) * 0.08 * collapse_t;
				v.x += push_dir.x * lean * (size_y / max(size_x, 0.5)) + jitter;
				v.z += push_dir.y * lean * (size_y / max(size_z, 0.5)) - jitter;
				v.y *= mix(1.0, 0.24, collapse_t * collapse_t);
				collapse_dust = collapse_t * 0.72;
			} else {
				float bow = sin(clamp(h_above, 0.0, 1.0) * 3.14159) * collapse_t * 0.10;
				v.xz += normalize(v.xz + vec2(1e-4, 0.0)) * bow;
				v.y *= mix(1.0, 0.18, collapse_t);
				collapse_dust = collapse_t * 0.78;
			}
		}
		VERTEX = v;
		// Kit normals are axis-aligned on walls: pick the facade axis and span from them.
		bool along_x = abs(NORMAL.z) > abs(NORMAL.x);
		float along = along_x ? v.x * size_x : v.z * size_z;
		wall_span = along_x ? size_x : size_z;
		wall_aspect_flag = (!along_x && size_z < size_x * 0.78 && size_z < 11.5) ? -1.0 : 1.0;
		roof_local_xz = v.xz * vec2(size_x, size_z);
		roof_rise_norm = UV2.y;
		facade = vec2(along, v.y * size_y);
		body_top = size_y;
		scorch = clamp(INSTANCE_CUSTOM.y, 0.0, 1.0);
		interior_char = clamp(-UV2.x, 0.0, 1.0);
		block_mask_uv = vec2(0.0);
#ifdef STRUCTURE_INSTANCE_FADE
		float camera_m = distance(MODEL_MATRIX[3].xyz, CAMERA_POSITION_WORLD);
		if (camera_m > mix(fade.z, fade.w, fract(palette.a * 17.31))) {
			VERTEX = vec3(0.0);
		}
#endif
	} else {
		facade = UV;
		body_top = UV2.x;
		scorch = clamp(UV2.y, 0.0, 1.0);
		interior_char = 0.0;
		collapse_dust = 0.0;
		wall_span = 0.0;
		wall_aspect_flag = 1.0;
		roof_local_xz = VERTEX.xz;
		roof_rise_norm = max(0.0, (facade.y - body_top) * 0.30);
		if (merged_block && has_damage_mask) {
			vec2 mask_uv = clamp(vec2(VERTEX.x, -VERTEX.z) * (1.0 / 8000.0) + 0.5, vec2(0.0), vec2(1.0));
			block_mask_uv = mask_uv;
			float blk_cur = textureLod(block_damage_mask, mask_uv, 0.0).r;
			float blk_dmg = has_prev_damage_mask
				? mix(textureLod(prev_block_damage_mask, mask_uv, 0.0).r, blk_cur, clamp(block_damage_blend, 0.0, 1.0))
				: blk_cur;
			if (blk_dmg > 0.02 && body_top > 0.1) {
				float collapsed_h = min(body_top, max(3.8, body_top * 0.24));
				float collapse_t = smoothstep(0.14, 0.92, blk_dmg);
				float h_scale = mix(1.0, collapsed_h / body_top, collapse_t);
				VERTEX.y -= max(facade.y * (1.0 - h_scale), 0.0);
			}
		} else {
			block_mask_uv = vec2(0.0);
		}
	}
#endif
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 to_cam = CAMERA_POSITION_WORLD - world_pos;
	float d = length(to_cam);
	vec3 view_dir = to_cam / max(d, 0.001);
#ifndef STRUCTURE_NO_DITHER
	// Compress vertical distance in the LOD fade so altitude does not pull the 4-6 km
	// handover ring directly underneath the aircraft, while very high flight still
	// transitions smoothly to L2.
	float d_lod = length(vec3(to_cam.x, to_cam.y * 0.35, to_cam.z));
	float fade_in = smoothstep(fade.x, fade.y, d_lod);
	float fade_out = 1.0 - smoothstep(fade.z, fade.w, d_lod);
	// Interleaved gradient noise: stable, screen-space dither.
	// Opposite sides of the threshold prevent correlated holes in overlapping LODs.
	float dither = fract(52.9829189 * fract(dot(FRAGCOORD.xy, vec2(0.06711056, 0.00583715))));
	if (dither < 1.0 - fade_in || dither >= fade_out) {
		discard;
	}
#endif

	vec3 n = normalize(cross(dFdx(VERTEX), dFdy(VERTEX)));
	if (dot(n, VERTEX) > 0.0) {
		n = -n;
	}
	NORMAL = n;
	vec3 n_world = (INV_VIEW_MATRIX * vec4(n, 0.0)).xyz;

	int wall_index = clamp(int(palette.r * 15.0 + 0.5), 0, 15);
	int roof_index = clamp(int(palette.g * 15.0 + 0.5), 0, 15);
	float seed = palette.a;
#ifndef STRUCTURE_MERGED_BLOCK_INTACT
	int style = int(palette.b * 15.0 + 0.5);
	float broken_window_spec = 1.0;
	float glass_spec_override = -1.0;
	float win_soot = 0.0;
	bool is_parapet_coping = instanced && roof_rise_norm < 0.0001
		&& facade.y > body_top + 0.15 && n_world.y > 0.7;
	bool is_roof = n_world.y > 0.05 && (
		(instanced && roof_rise_norm > 0.0002)
		|| (facade.y > body_top - 0.05 && !is_parapet_coping)
	);
#else
	bool is_roof = facade.y > body_top - 0.05 && n_world.y > 0.05;
#endif
	vec3 colour;
	float roughness = 0.92;
	float roof_spec_class = 0.18;
	vec3 blackout_emission = vec3(0.0);

#ifdef STRUCTURE_MERGED_BLOCK_INTACT
	bool flat_top = n_world.y > 0.7;
	vec3 roof_lin = roof_colors[roof_index];
	vec3 wall_lin = wall_colors[wall_index];
	if (flat_top) {
		float view_up = clamp(to_cam.y / max(d, 1.0), 0.0, 1.0);
		float wall_peek = merged_roof_wall_mix * (1.0 - view_up * 0.5);
		colour = mix(roof_lin * merged_roof_shade,
			wall_lin * merged_wall_shade, wall_peek);
		vec3 to_cam_xz = vec3(to_cam.x, 0.0, to_cam.z);
		float horiz = length(to_cam_xz);
		if (merged_roof_view_tilt > 0.0 && horiz > 1.0) {
			float tilt = merged_roof_view_tilt * (1.0 - view_up);
			vec3 tilted = normalize(n_world + (to_cam_xz / horiz) * tilt);
			NORMAL = normalize((VIEW_MATRIX * vec4(tilted, 0.0)).xyz);
		}
	} else {
		colour = mix(wall_lin * merged_wall_shade,
			roof_lin * merged_roof_shade,
			merged_wall_roof_mix);
		// Ground-contact AO cradle on merged urban blocks (zero noise / zero discard).
		colour *= mix(0.66, 1.0, smoothstep(0.0, 3.6, facade.y));
	}
	colour *= 0.94 + 0.12 * seed;
	if (flat_top) {
		float block_grain = hash12(floor(world_pos.xz * 0.065));
		colour *= 0.91 + 0.18 * block_grain;
	}
	roughness = flat_top ? 0.84 : 0.92;
	if (merged_normal_up > 0.0) {
		vec3 up = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
		NORMAL = normalize(mix(NORMAL, up, merged_normal_up));
	}
	if (night_blackout > 0.001 && !flat_top
			&& facade.y > 0.8 && facade.y < body_top - 0.8) {
		float blk_dist_fade = 1.0 - smoothstep(6500.0, 14500.0, d);
		if (blk_dist_fade > 0.001) {
			vec2 bcell = vec2(facade.x / 6.2, (facade.y - 0.5) / 3.4);
			vec2 bf = fract(bcell);
			float b_inside = step(0.32, bf.x) * step(bf.x, 0.68)
				* step(0.28, bf.y) * step(bf.y, 0.72);
			float b_hash = hash12(floor(bcell) + vec2(seed * 131.7, seed * 59.3));
			if (b_inside > 0.5 && b_hash > 0.982) {
				float var = hash12(floor(bcell) + vec2(seed * 23.1, 17.9));
				vec3 warm = mix(BLACKOUT_WARM_LO_LIN, BLACKOUT_WARM_HI_LIN, var);
				blackout_emission = warm * (0.30 + 0.25 * var) * night_blackout * blk_dist_fade;
			}
		}
	}
#else
	if (merged_block) {
		bool flat_top = n_world.y > 0.7;
		vec3 roof_lin = roof_colors[roof_index];
		vec3 wall_lin = wall_colors[wall_index];
		float blk_cur = has_damage_mask ? texture(block_damage_mask, block_mask_uv).r : 0.0;
		float blk_dmg = (has_damage_mask && has_prev_damage_mask)
			? mix(texture(prev_block_damage_mask, block_mask_uv).r, blk_cur, clamp(block_damage_blend, 0.0, 1.0))
			: blk_cur;
		if (flat_top) {
			float view_up = clamp(to_cam.y / max(d, 1.0), 0.0, 1.0);
			float wall_peek = merged_roof_wall_mix * (1.0 - view_up * 0.5);
			colour = mix(roof_lin * merged_roof_shade,
				wall_lin * merged_wall_shade, wall_peek);
			vec3 to_cam_xz = vec3(to_cam.x, 0.0, to_cam.z);
			float horiz = length(to_cam_xz);
			if (merged_roof_view_tilt > 0.0 && horiz > 1.0) {
				float tilt = merged_roof_view_tilt * (1.0 - view_up)
					* (1.0 - smoothstep(0.10, 0.85, blk_dmg));
				vec3 tilted = normalize(n_world + (to_cam_xz / horiz) * tilt);
				NORMAL = normalize((VIEW_MATRIX * vec4(tilted, 0.0)).xyz);
			}
		} else {
			colour = mix(wall_lin * merged_wall_shade,
				roof_lin * merged_roof_shade,
				merged_wall_roof_mix);
			colour *= mix(0.66, 1.0, smoothstep(0.0, 3.6, facade.y));
		}
		colour *= 0.94 + 0.12 * seed;
		roughness = flat_top ? 0.84 : 0.92;
		if (merged_normal_up > 0.0) {
			vec3 up = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
			NORMAL = normalize(mix(NORMAL, up, merged_normal_up));
		}
		if (blk_dmg > 0.01) {
			vec2 rubble_uv = block_mask_uv * 220.0 + vec2(seed * 19.0, seed * 37.0);
			float mottle = value_noise(rubble_uv) * 0.65 + value_noise(rubble_uv * 2.7 + 7.1) * 0.35;
			float luma = dot(colour, vec3(0.299, 0.587, 0.114));
			colour = mix(colour, vec3(luma * 0.65), smoothstep(0.05, 0.55, blk_dmg) * 0.72);
			vec3 rubble_col = RUBBLE_COL_LIN * (0.65 + 0.65 * mottle);
			colour = mix(colour, rubble_col, smoothstep(0.08, 0.92, blk_dmg) * 0.88);
			roughness = mix(roughness, 0.97, blk_dmg);
			broken_window_spec = mix(broken_window_spec, 0.20, blk_dmg);
		}
		if (night_blackout > 0.001 && !flat_top && blk_dmg <= 0.25 && scorch <= 0.25
				&& facade.y > 0.8 && facade.y < body_top - 0.8) {
			float blk_dist_fade = 1.0 - smoothstep(6500.0, 14500.0, d);
			if (blk_dist_fade > 0.001) {
				vec2 bcell = vec2(facade.x / 6.2, (facade.y - 0.5) / 3.4);
				vec2 bf = fract(bcell);
				float b_inside = step(0.32, bf.x) * step(bf.x, 0.68)
					* step(0.28, bf.y) * step(bf.y, 0.72);
				float b_hash = hash12(floor(bcell) + vec2(seed * 131.7, seed * 59.3));
				if (b_inside > 0.5 && b_hash > 0.982) {
					float var = hash12(floor(bcell) + vec2(seed * 23.1, 17.9));
					vec3 warm = mix(BLACKOUT_WARM_LO_LIN, BLACKOUT_WARM_HI_LIN, var);
					float intact = 1.0 - smoothstep(0.10, 0.25, max(blk_dmg, scorch));
					blackout_emission = warm * (0.30 + 0.25 * var) * night_blackout * blk_dist_fade * intact;
				}
			}
		}
	} else if (is_roof) {
		colour = roof_colors[roof_index];
		// Per-house age/soot variation (preserves coherent terrace rows without clone look).
		colour *= 0.84 + 0.28 * seed;
		int roof_slice_base = clamp(roof_materials[roof_index], 0, 11);
		bool is_slate_roof = roof_slice_base == 5;
		bool is_metal_roof = roof_slice_base == 6 || roof_slice_base == 8;
		bool is_clay_roof = roof_slice_base == 4 || roof_slice_base == 10;
		// Differentiate slate/metal grazing specular sheen vs warm matte-satin terracotta clay
		// (Spec 0154; scalar constants only so depth pre-pass pays zero extra noise/texture work).
		roughness = is_metal_roof ? 0.56 : is_slate_roof ? 0.62 : is_clay_roof ? 0.84 : 0.85;
		roof_spec_class = is_metal_roof ? 0.36 : is_slate_roof ? 0.30 : is_clay_roof ? 0.15 : 0.18;
		bool flat_roof = abs(n_world.y) > 0.94;
		if (flat_roof && is_clay_roof) {
			roughness = 0.88;
			roof_spec_class = 0.16;
		}
		bool is_monitor_cap = instanced && style == 4 && body_top < 2.45;
		if (is_monitor_cap) {
			// Industrial roof-monitor cap reads as weathered galvanized metal/skylight over dark tar decks.
			colour = mix(colour, vec3(0.12, 0.14, 0.16), 0.52);
		}
		vec2 r_p = mod(world_pos.xz, 1000.0);
		float patina = value_noise(r_p * 0.028) * 0.55 + value_noise(r_p * 0.095) * 0.45;
		colour *= mix(0.80, 1.16, patina);
		float rough_detail = 1.0 - smoothstep(ROUGHNESS_DETAIL_START_M, ROUGHNESS_DETAIL_END_M, d);
		if (rough_detail > 0.0) {
			roughness = clamp(roughness + (patina - 0.5) * 0.18 * rough_detail, 0.30, 0.96);
		}

		// Explicit 12-slice PBR roof atlas (ADR-0043).
		float tex_w = struct_textures_enabled > 0.5 ? (1.0 - smoothstep(2200.0, 3500.0, d)) : 0.0;
		if (tex_w > 0.005) {
			int roof_slice = roof_slice_base;
			if (flat_roof && (roof_slice == 4 || roof_slice == 10)) {
				// Never paint curved clay roof tiles onto a dead-flat horizontal deck.
				roof_slice = 9;
			}
			// Align flat roof textures to building-local XZ on instanced meshes, and project
			// pitched roof courses along true slope run so shallow Mediterranean roofs never stretch.
			float slope_sin = max(sqrt(max(1.0 - n_world.y * n_world.y, 0.04)), 0.28);
			float slope_run = (facade.y - body_top) / slope_sin;
			vec2 roof_uv = flat_roof
				? (instanced ? roof_local_xz : r_p) * 0.18
				: vec2(facade.x, slope_run) * 0.23;
			roof_uv += vec2(seed * 3.7, seed * 1.9);
			vec4 tex_alb = texture(struct_albedo_arr, vec3(roof_uv, float(roof_slice)));
			vec3 tex_mod = clamp(tex_alb.rgb / 0.80, vec3(0.42), vec3(1.48));
			colour *= mix(vec3(1.0), tex_mod, tex_w);
			float slice_rough = SLICE_ROUGHNESS[roof_slice];
			if (is_slate_roof) {
				slice_rough = min(slice_rough, 0.62);
			} else if (is_metal_roof) {
				slice_rough = min(slice_rough, 0.56);
			}
			if (rough_detail > 0.0) {
				float det_r = is_slate_roof ? min(tex_alb.a, 0.66) : tex_alb.a;
				slice_rough = mix(slice_rough, det_r, rough_detail);
			}
			roughness = mix(roughness, slice_rough, tex_w * 0.88);
			float nrm_w = 1.0 - smoothstep(850.0, 1450.0, d);
			if (nrm_w > 0.005) {
				vec2 t_nrm = texture(struct_normal_arr, vec3(roof_uv, float(roof_slice))).rg * 2.0 - 1.0;
				vec3 t_w = abs(n_world.y) < 0.94
					? normalize(cross(vec3(0.0, 1.0, 0.0), n_world))
					: vec3(1.0, 0.0, 0.0);
				vec3 b_w = normalize(cross(n_world, t_w));
				vec3 n_pert = (t_w * t_nrm.x + b_w * t_nrm.y) * (0.54 * nrm_w);
				vec3 n_ws = normalize(n_world + n_pert);
				NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
			}
		} else {
			float course = step(0.55, fract(facade.y * 2.6));
			colour *= 0.92 + 0.08 * course;
		}

		if (flat_roof && d < 1900.0) {
			// Flat-roof felt strips & ballast variation aligned to building axes (instanced)
			// or subtle non-directional weathering (extruded); skylights ONLY on industrial roofs!
			float roof_det_w = 1.0 - smoothstep(950.0, 1900.0, d);
			if (instanced) {
				vec2 bay_uv = vec2(roof_local_xz.x / 8.5, roof_local_xz.y / 5.2);
				vec2 bay_f = fract(bay_uv);
				float bay_h = hash12(floor(bay_uv) + seed * 31.7);
				colour *= mix(1.0, 0.88 + 0.20 * bay_h, roof_det_w * 0.65);
				float seam_x = 1.0 - smoothstep(0.0, 0.05, min(bay_f.x, 1.0 - bay_f.x));
				float seam_y = 1.0 - smoothstep(0.0, 0.06, min(bay_f.y, 1.0 - bay_f.y));
				float bay_seam = max(seam_x, seam_y) * roof_det_w;
				colour *= mix(1.0, 0.74, bay_seam * 0.52);
				bool has_skylights = style == 4 || style == 7;
				if (has_skylights) {
					float sky_x = smoothstep(0.18, 0.24, bay_f.x) * (1.0 - smoothstep(0.76, 0.82, bay_f.x));
					float sky_y = smoothstep(0.28, 0.34, bay_f.y) * (1.0 - smoothstep(0.66, 0.72, bay_f.y));
					float sky_strip = sky_x * sky_y * step(0.40, bay_h) * roof_det_w;
					colour = mix(colour, vec3(0.048, 0.068, 0.090), sky_strip * 0.78);
					roughness = mix(roughness, 0.28, sky_strip * 0.85);
				}
				if (d < 1150.0) {
					float rib_w = 1.0 - smoothstep(650.0, 1150.0, d);
					float rib_g = (bay_f.x < 0.5 ? -1.0 : 1.0) * seam_x * 0.18 * rib_w;
					vec3 rib_n = normalize(n_world + vec3(rib_g, 0.0, 0.0));
					NORMAL = normalize(mix(NORMAL, (VIEW_MATRIX * vec4(rib_n, 0.0)).xyz, 0.40));
				}
			} else {
				// Extruded flat deck: realistic gravel/tar patchiness without world-rotated stripes.
				float gravel_patch = value_noise(r_p * 0.16 + seed * 17.3);
				colour *= mix(1.0, 0.86 + 0.24 * gravel_patch, roof_det_w * 0.65);
			}
		} else {
			// Pitched roof articulation: deepened eave gutter shadow, crisp ridge cap spine,
			// and down-slope weathering for clear roof separation from medium altitude (Spec 0154).
			float rise_t = instanced
				? clamp(roof_rise_norm, 0.0, 1.0)
				: clamp((facade.y - body_top) / 3.2, 0.0, 1.0);
			// Gutter / eave drip darkening at bottom of slope.
			colour *= mix(0.70, 1.05, smoothstep(0.0, 0.28, rise_t));
			// Crisp ridge-cap stone/tile spine along top ridge.
			float ridge_cap = smoothstep(0.86, 0.992, rise_t);
			colour = mix(colour, colour * 1.24 + vec3(0.018), ridge_cap * 0.56);
			// Down-slope rain & moss streak variation.
			if (d < 2200.0) {
				float streak = value_noise(vec2(facade.x * 0.42 + seed * 9.1, facade.y * 0.11));
				colour *= mix(1.0, 0.78 + 0.34 * streak, (1.0 - smoothstep(1050.0, 2200.0, d)) * 0.58);
			}
		}
	} else {
		colour = wall_colors[wall_index];
		// Coherent terraces share wall_index while retaining subtle per-house soot/age drift.
		colour *= 0.91 + 0.16 * seed;
		float tex_w = struct_textures_enabled > 0.5 ? (1.0 - smoothstep(2200.0, 3500.0, d)) : 0.0;
		float nrm_w = struct_textures_enabled > 0.5 ? (1.0 - smoothstep(850.0, 1450.0, d)) : 0.0;
		vec3 wall_perturbed_normal = NORMAL;
		vec3 t_w_wall = abs(n_world.y) < 0.92
			? normalize(cross(vec3(0.0, 1.0, 0.0), n_world))
			: vec3(1.0, 0.0, 0.0);
		vec3 b_w_wall = normalize(cross(n_world, t_w_wall));

		if (tex_w > 0.005) {
			int wall_slice = clamp(wall_materials[wall_index], 0, 11);
			vec2 wall_uv = vec2(abs(facade.x), facade.y) * 0.22 + vec2(seed * 5.3, 0.0);
			vec4 tex_alb = texture(struct_albedo_arr, vec3(wall_uv, float(wall_slice)));
			vec3 tex_mod = clamp(tex_alb.rgb / 0.80, vec3(0.45), vec3(1.45));
			colour *= mix(vec3(1.0), tex_mod, tex_w);
			float slice_rough = SLICE_ROUGHNESS[wall_slice];
			if (d < ROUGHNESS_DETAIL_END_M) {
				slice_rough = mix(tex_alb.a, slice_rough,
					smoothstep(ROUGHNESS_DETAIL_START_M, ROUGHNESS_DETAIL_END_M, d));
			}
			roughness = mix(roughness, slice_rough, tex_w * 0.88);
			if (nrm_w > 0.005) {
				vec2 t_nrm = texture(struct_normal_arr, vec3(wall_uv, float(wall_slice))).rg * 2.0 - 1.0;
				vec3 n_pert = (t_w_wall * t_nrm.x + b_w_wall * t_nrm.y) * (0.48 * nrm_w);
				wall_perturbed_normal = normalize((VIEW_MATRIX * vec4(normalize(n_world + n_pert), 0.0)).xyz);
				NORMAL = wall_perturbed_normal;
			}
		}

		// Under-eave soffit darkening and parapet coping highlight.
		if (n_world.y < -0.45) {
			colour *= 0.48;
		} else if (is_parapet_coping) {
			colour = colour * 1.12 + vec3(0.015);
		}

		float near = 1.0 - smoothstep(window_fade_distance * 0.55, window_fade_distance, d);
		float y = facade.y;
		float gf_h = kit_facade_params.x;
		float shop_chance = kit_facade_params.y;
		float cornice_str = kit_facade_params.z;
		float kit_shutter = kit_facade_params.w;
		float attic_chance = kit_facade_params2.x;
		float glass_refl = kit_facade_params2.y;

		// Light painted sash / dressed stone trim tone tuned cleanly against the wall albedo.
		vec3 trim_col = mix(TRIM_CREAM_LIN, colour * 1.38 + vec3(0.045), 0.45);
		float arch_roll = hash12(vec2(seed * 173.3, 29.1));
		float bldg_floor_var = hash12(vec2(seed * 91.7, 53.9));
		bool blank_extruded_jog = !instanced && facade.x < -0.5;
		bool is_dormer = instanced && style == 1 && body_top < 2.35 && wall_span < 2.35;
		bool is_monitor = instanced && style == 4 && body_top < 2.45 && wall_span > 2.2;

		// Compact rooftop dormer glazing & industrial roof-monitor clerestory ribbon.
		if ((is_dormer || is_monitor) && near > 0.0 && abs(n_world.y) < 0.35 && interior_char <= 0.1) {
			if (is_dormer && abs(facade.x) < wall_span * 0.36 && y > body_top * 0.10 && y < body_top * 0.60) {
				vec2 duv = vec2((facade.x / max(wall_span * 0.62, 0.2)) + 0.5,
					(y - body_top * 0.12) / max(body_top * 0.46, 0.2));
				float d_trim = smoothstep(0.02, 0.08, duv.x) * (1.0 - smoothstep(0.92, 0.98, duv.x))
					* smoothstep(0.02, 0.08, duv.y) * (1.0 - smoothstep(0.92, 0.98, duv.y));
				float d_glass = smoothstep(0.14, 0.20, duv.x) * (1.0 - smoothstep(0.80, 0.86, duv.x))
					* smoothstep(0.14, 0.20, duv.y) * (1.0 - smoothstep(0.80, 0.86, duv.y));
				float fres = pow(1.0 - clamp(abs(dot(n_world, view_dir)), 0.0, 1.0), 3.2);
				vec3 dcol = mix(GLASS_DARK_LIN, GLASS_SKY_REFLECT_LIN, clamp((0.08 + 0.52 * fres) * glass_refl, 0.0, 0.60));
				colour = mix(colour, trim_col, d_trim * (1.0 - d_glass) * near * 0.82);
				colour = mix(colour, dcol, d_glass * near);
				roughness = mix(roughness, 0.16, d_glass * near);
				glass_spec_override = mix(0.12, 0.55 * glass_refl, d_glass * near);
			} else if (is_monitor && abs(facade.x) < wall_span * 0.45 && y > body_top * 0.14 && y < body_top * 0.56) {
				float m_frame = smoothstep(0.14, 0.18, y / max(body_top, 0.5))
					* (1.0 - smoothstep(0.52, 0.56, y / max(body_top, 0.5)));
				float mull = 1.0 - smoothstep(0.0, 0.10, min(fract(facade.x * 0.85), 1.0 - fract(facade.x * 0.85)));
				float m_glass = m_frame * (1.0 - mull * 0.85);
				float fres = pow(1.0 - clamp(abs(dot(n_world, view_dir)), 0.0, 1.0), 3.0);
				vec3 mcol = mix(GLASS_DARK_LIN, GLASS_SKY_REFLECT_LIN, clamp((0.12 + 0.55 * fres) * glass_refl, 0.0, 0.65));
				colour = mix(colour, trim_col * 0.65, m_frame * near * 0.70);
				colour = mix(colour, mcol, m_glass * near);
				roughness = mix(roughness, 0.18, m_glass * near);
				glass_spec_override = mix(0.12, 0.55 * glass_refl, m_glass * near);
			}
		} else {
			float win_top_limit = scorch > 0.74 ? body_top * 0.56 : body_top - 0.52;
			bool below_eave = y < win_top_limit && abs(n_world.y) < 0.35;

			// Per-building facade grammar variant (breaks the identical punch-card grid!).
			// Urban style==2: 0 classic tall, 1 paired/double bays, 2 arched historic, 3 wide Georgian/sash.
			int urban_var = arch_roll < 0.38 ? 0 : arch_roll < 0.66 ? 1 : arch_roll < 0.88 ? 2 : 3;
			bool is_narrow_gable_end = instanced && wall_aspect_flag < 0.0 && (style == 1 || style == 2);
			bool blank_gable_party = is_narrow_gable_end && hash12(vec2(seed * 137.3, 41.9)) < 0.30;

			// Corner margins / quoins on instanced walls so windows never clip at corners.
			bool in_corner_margin = blank_extruded_jog || blank_gable_party;
			float corner_quoin = 0.0;
			float snapped_x = facade.x;
			float eff_bay;
			if (!instanced) {
				// Matches StructureStreamer.MeshBuild.cs per-edge snapped bay multiple!
				eff_bay = style == 4 ? 4.4 : style == 3 ? 3.8 : style == 2 ? 3.0 : 3.1;
			} else if (style == 4) {
				eff_bay = mix(4.2, 5.2, arch_roll);
			} else if (style == 3) {
				eff_bay = 3.8;
			} else if (style == 2) {
				eff_bay = urban_var == 1 ? mix(3.7, 4.3, bldg_floor_var)
					: urban_var == 3 ? 3.45
					: mix(2.75, 3.25, bldg_floor_var);
			} else {
				eff_bay = mix(3.15, 3.70, arch_roll);
			}
			if (is_narrow_gable_end) {
				eff_bay *= 1.32;
			}

			if (instanced && wall_span > 2.4 && !in_corner_margin) {
				float u_wall = facade.x + wall_span * 0.5;
				float margin = is_narrow_gable_end
					? clamp(wall_span * 0.16, 0.80, 1.80)
					: clamp(wall_span * 0.08, 0.45, 0.90);
				if (u_wall < margin || u_wall > wall_span - margin) {
					in_corner_margin = true;
					float q_band = step(0.45, fract(y * 1.55));
					corner_quoin = (style == 2 || style == 1) ? cornice_str * (0.16 + 0.12 * q_band) : 0.0;
				} else {
					float inner_span = max(wall_span - 2.0 * margin, 1.0);
					float n_bays = max(1.0, floor(inner_span / eff_bay + 0.5));
					float actual_bay = inner_span / n_bays;
					snapped_x = (u_wall - margin) / actual_bay;
					eff_bay = 1.0;
				}
			}

			if (near > 0.0 && abs(n_world.y) < 0.35) {
				// Corner quoin / vertical stone pilaster trim.
				if (corner_quoin > 0.01 && y < body_top) {
					colour = mix(colour, trim_col, corner_quoin * near * 0.42);
				}
				// Ground-floor stone plinth & horizontal storey string-courses / top cornice.
				if (y < 0.90) {
					colour *= mix(0.74, 1.0, smoothstep(0.62, 0.90, y));
				}
				if (cornice_str > 0.05 && style >= 1 && style <= 3 && y > 1.8 && y < body_top) {
					float floor_h_c = style == 2 ? mix(3.15, 3.65, bldg_floor_var) : mix(2.75, 3.10, bldg_floor_var);
					float belt_gf = 1.0 - smoothstep(0.0, 0.28, abs(y - gf_h));
					float belt_top = 1.0 - smoothstep(0.0, 0.32, abs(y - (body_top - 0.22)));
					float belt_mid = 1.0 - smoothstep(0.0, 0.14, abs(fract((y - gf_h) / floor_h_c) - 0.02) * floor_h_c);
					float belt = max(max(belt_gf * 0.90, belt_top * 0.85), belt_mid * 0.38) * cornice_str * near;
					colour = mix(colour, trim_col, belt * 0.42);
				}
			}

			if (style == 5 && near > 0.0 && below_eave && y > 0.4) {
				// Half-timbering (colombage / Fachwerk): studs, floor rails, and subtle infill darkening.
				float stud = smoothstep(0.79, 0.85, fract(abs(facade.x) / 0.75));
				float rail = smoothstep(0.87, 0.93, fract((y - 0.4) / 2.8));
				float beam = max(stud, rail);
				colour = mix(colour, COLOMBAGE_BEAM_LIN, beam * near);
			}
			if (style == 7 && near > 0.0 && below_eave) {
				// Industrial pilaster rhythm on long works walls.
				float band = smoothstep(0.87, 0.93, fract(abs(facade.x) / 8.0));
				colour = mix(colour, PILASTER_BAND_LIN, band * near);
			}

			// Ground-floor architectural differentiation on urban townhouses/apartments (style == 2).
			bool has_urban_gf = style == 2 && body_top >= 6.2;
			bool is_shopfront_bldg = has_urban_gf && hash12(vec2(seed * 71.3, 19.7)) < shop_chance;
			if (has_urban_gf && near > 0.0 && abs(n_world.y) < 0.35 && y > 0.25 && y < gf_h) {
				if (is_shopfront_bldg) {
					// Rich dark painted timber/iron shopfront bay with signboard fascia & light pilasters.
					float fascia_band = smoothstep(gf_h - 0.68, gf_h - 0.54, y) * (1.0 - smoothstep(gf_h - 0.12, gf_h, y));
					colour = mix(colour, SHOPFRONT_FASCIA_LIN, fascia_band * near * 0.86);
					if (!in_corner_margin && y > 0.55 && y < gf_h - 0.70) {
						float shop_u = eff_bay == 1.0 ? snapped_x * 0.5 : (facade.x / 5.4);
						float shop_f = fract(shop_u);
						float shop_frame = smoothstep(0.08, 0.12, shop_f) * (1.0 - smoothstep(0.88, 0.92, shop_f));
						float shop_pane = smoothstep(0.13, 0.17, shop_f) * (1.0 - smoothstep(0.83, 0.87, shop_f));
						if (shop_frame > 0.01) {
							colour = mix(colour, SHOPFRONT_FASCIA_LIN * 1.4, shop_frame * (1.0 - shop_pane) * near * 0.85);
						}
						if (shop_pane > 0.01) {
							float fres = pow(1.0 - clamp(abs(dot(n_world, view_dir)), 0.0, 1.0), 3.4);
							vec3 shop_glass = mix(GLASS_DARK_LIN * 0.75, GLASS_SKY_REFLECT_LIN, clamp((0.06 + 0.58 * fres) * glass_refl, 0.0, 0.65));
							colour = mix(colour, shop_glass, shop_pane * near);
							roughness = mix(roughness, 0.16, shop_pane * near);
							glass_spec_override = mix(0.12, 0.56 * glass_refl, shop_pane * near);
							if (d < ROUGHNESS_DETAIL_END_M) {
								NORMAL = normalize(mix(wall_perturbed_normal, n, shop_pane * near));
							}
						}
					}
				} else {
					// Rusticated darker masonry plinth zone on non-shopfront residential/civic ground floors.
					float rust_course = step(0.14, fract(y * 1.8));
					colour *= mix(0.84, 0.92, rust_course);
				}
			}

			float night_win_fade = night_blackout > 0.001
				? (1.0 - smoothstep(2200.0, 5200.0, d)) : 0.0;
			float min_win_y = is_shopfront_bldg ? (gf_h + 0.15) : (style == 4 ? 1.50 : 0.85);
			bool standard_window_zone = below_eave && y > min_win_y && !in_corner_margin;
			// Gable-end attic window zone: clean loft window(s) on lifted vertical gable triangles.
			bool attic_window_zone = instanced && abs(n_world.y) < 0.25
				&& y > body_top + 0.35 && y < body_top + 2.65
				&& wall_span > 4.2 && abs(facade.x) < wall_span * 0.24
				&& hash12(vec2(seed * 47.1, 83.3)) < attic_chance;

			if (style > 0 && style != 5 && style != 7 && (near > 0.0 || night_win_fade > 0.0)
					&& (standard_window_zone || attic_window_zone) && interior_char <= 0.1
					&& !(scorch > 0.65 && body_top < 3.2)) {
				float floor_h = style == 4 ? mix(3.75, 4.45, bldg_floor_var)
					: style == 2 ? mix(3.15, 3.65, bldg_floor_var)
					: mix(2.75, 3.10, bldg_floor_var);
				vec2 cell;
				vec2 size;
				bool arched_win = false;
				bool paired_win = false;
				if (attic_window_zone) {
					float attic_span = max(wall_span * 0.26, 2.2);
					cell = vec2((facade.x + attic_span * 0.5) / attic_span, (y - body_top - 0.35) / 2.25);
					size = vec2(0.34, 0.52);
				} else {
					float cell_x = eff_bay == 1.0 ? snapped_x : (facade.x / eff_bay);
					float y_origin = is_shopfront_bldg ? gf_h : (style == 4 ? 1.35 : 0.55);
					float floor_coord = (y - y_origin) / floor_h;
					float floor_idx = floor(floor_coord);
					cell = vec2(cell_x, floor_coord);
					if (style == 3) {
						size = vec2(0.24, 0.72);
						arched_win = true;
					} else if (style == 4) {
						size = vec2(0.60, 0.64);
						arched_win = arch_roll > 0.58;
					} else if (style == 6) {
						size = vec2(0.24, 0.34);
					} else if (style == 2) {
						if (urban_var == 0) {
							size = vec2(0.35, 0.60);
						} else if (urban_var == 1) {
							size = vec2(0.56, 0.56);
							paired_win = true;
						} else if (urban_var == 2) {
							size = vec2(0.36, 0.60);
							arched_win = true;
						} else {
							size = vec2(0.46, 0.50);
						}
						// Piano nobile (floor 1 above ground) slightly taller; top attic floor slightly shorter.
						if (!is_shopfront_bldg && floor_idx < 0.5) {
							size.y *= 1.06;
							arched_win = arched_win || (urban_var == 0);
						} else if (y > body_top - floor_h * 0.88 && body_top > 9.5) {
							size.y *= 0.82;
						}
					} else {
						size = vec2(0.38, 0.48);
						paired_win = arch_roll > 0.68;
						if (paired_win) {
							size.x = 0.48;
						}
					}
				}
				vec2 f = fract(cell);
				vec2 lo = vec2(0.5) - size * 0.5;
				vec2 hi = vec2(0.5) + size * 0.5;

				// Screen-space pixel footprint for shimmer-free anti-aliased windows & fine mullions.
				vec2 cell_fw = fwidth(cell);
				float aa_x = clamp(cell_fw.x * 0.75, 0.012, 0.14);
				float aa_y = clamp(cell_fw.y * 0.75, 0.012, 0.14);
				float detail_aa = 1.0 - smoothstep(0.055, 0.16, max(cell_fw.x, cell_fw.y));

				// Optional curved arch top for historic, civic, church, and warehouse openings.
				float fx_norm = clamp((f.x - lo.x) / max(size.x, 0.05), 0.0, 1.0);
				float arch_drop = arched_win
					? (4.0 * (fx_norm - 0.5) * (fx_norm - 0.5)) * (size.y * 0.15)
					: 0.0;
				float hi_y_eff = hi.y - arch_drop;

				// Light painted/stone outer surround trim + prominent bottom sill + recessed lintel shadow.
				float surround = smoothstep(lo.x - 0.065 - aa_x, lo.x - 0.020, f.x) * (1.0 - smoothstep(hi.x + 0.020, hi.x + 0.065 + aa_x, f.x))
					* smoothstep(lo.y - 0.01 - aa_y, lo.y + 0.03, f.y) * (1.0 - smoothstep(hi_y_eff + 0.025, hi_y_eff + 0.070 + aa_y, f.y));
				float lintel_sh = smoothstep(lo.x - 0.04, lo.x, f.x) * (1.0 - smoothstep(hi.x, hi.x + 0.04, f.x))
					* smoothstep(hi_y_eff + 0.01, hi_y_eff + 0.04, f.y) * (1.0 - smoothstep(hi_y_eff + 0.06, hi_y_eff + 0.10 + aa_y, f.y));
				float sill = smoothstep(lo.x - 0.075 - aa_x, lo.x - 0.025, f.x) * (1.0 - smoothstep(hi.x + 0.025, hi.x + 0.075 + aa_x, f.x))
					* smoothstep(lo.y - 0.045 - aa_y, lo.y - 0.005, f.y) * (1.0 - smoothstep(lo.y + 0.025, lo.y + 0.055 + aa_y, f.y));
				float inside = smoothstep(lo.x - aa_x, lo.x + aa_x, f.x) * (1.0 - smoothstep(hi.x - aa_x, hi.x + aa_x, f.x))
					* smoothstep(lo.y + 0.040 - aa_y, lo.y + 0.040 + aa_y, f.y) * (1.0 - smoothstep(hi_y_eff - aa_y, hi_y_eff + aa_y, f.y));

				// For paired/double windows, carve a crisp anti-aliased central masonry/timber mullion pillar.
				float center_pier = 0.0;
				if (paired_win) {
					center_pier = (1.0 - smoothstep(0.036, 0.036 + aa_x * 1.4, abs(f.x - 0.5)))
						* mix(0.45, 1.0, detail_aa);
					inside *= (1.0 - center_pier);
				}

				float h = hash12(floor(cell) + seed * 113.0);
				// Rare natural blank bay on houses/barns so small facades aren't 100% rigid.
				bool skip_bay = (style == 6 && h < 0.35) || (is_narrow_gable_end && !attic_window_zone && h < 0.22);

				if (near > 0.0 && !skip_bay) {
					vec2 wuv = clamp((f - vec2(lo.x, lo.y + 0.05)) / max(size, vec2(0.05)), vec2(0.0), vec2(1.0));
					// 1-step interior parallax + per-window curtain/blind depth variety (no uniform clone dots).
					vec2 par_uv = wuv + vec2(dot(view_dir, t_w_wall), dot(view_dir, b_w_wall)) * 0.16;
					float shade_roll = hash12(floor(cell) + seed * 43.7 + 11.1);
					float blind_drop = shade_roll > 0.52 ? smoothstep(0.45, 0.88, par_uv.y) * (0.45 + 0.35 * h) : 0.0;
					float side_curtain = (shade_roll > 0.25 && shade_roll <= 0.65)
						? smoothstep(0.62, 0.92, abs(wuv.x - 0.5) * 2.0) * 0.42 : 0.0;
					vec3 room_col = mix(GLASS_DARK_LIN, GLASS_CURTAIN_LIN * (0.65 + 0.55 * h),
						clamp(max(blind_drop, side_curtain) * 0.62, 0.0, 0.68));

					// Physical grazing Fresnel sky reflection (deep dark head-on, crisp sky glint obliquely).
					float fres = pow(1.0 - clamp(abs(dot(n_world, view_dir)), 0.0, 1.0), 3.4);
					float sky_mix = clamp((0.06 + 0.58 * fres) * glass_refl, 0.0, 0.64);
					vec3 glass = mix(room_col, GLASS_SKY_REFLECT_LIN, sky_mix);

					// Crisp anti-aliased casement/sash crossbars & factory multi-pane steel grids (< 600 m).
					if (d < 600.0 && detail_aa > 0.02 && (style == 1 || style == 2 || style == 4)) {
						float mul_w = (1.0 - smoothstep(320.0, 600.0, d)) * detail_aa * 0.56;
						float m_aa = max(0.055, aa_x * 1.8);
						float vbar;
						float hbar;
						if (style == 4) {
							// 3x2 industrial steel-sash grid.
							vbar = max(1.0 - smoothstep(0.0, m_aa, abs(wuv.x - 0.333)),
								1.0 - smoothstep(0.0, m_aa, abs(wuv.x - 0.667)));
							hbar = max(1.0 - smoothstep(0.0, m_aa, abs(wuv.y - 0.35)),
								1.0 - smoothstep(0.0, m_aa, abs(wuv.y - 0.68)));
						} else if (paired_win) {
							// Horizontal transom bar across paired panes.
							vbar = 0.0;
							hbar = 1.0 - smoothstep(0.0, m_aa, abs(wuv.y - 0.62));
						} else {
							// Classic European casement vertical + upper transom bar.
							vbar = 1.0 - smoothstep(0.0, m_aa, abs(wuv.x - 0.5));
							hbar = 1.0 - smoothstep(0.0, m_aa, abs(wuv.y - 0.58));
						}
						float mullion = max(vbar, hbar) * mul_w;
						vec3 mul_col = style == 4 ? (trim_col * 0.42) : (trim_col * 0.72);
						glass = mix(glass, mul_col, mullion);
					}

					// Authentic FLANKING open wooden shutters (muted per-building timber/slate/olive,
					// flanking the left & right edges of the window rather than painting solid green squares!).
					float bldg_has_shutters = ((style == 1 || style == 2) && !paired_win
						&& hash12(vec2(seed * 61.3, 13.7)) < kit_shutter) ? 1.0 : 0.0;
					vec3 shut_col = arch_roll < 0.38 ? SHUTTER_OLIVE_LIN
						: arch_roll < 0.72 ? SHUTTER_SLATE_LIN : SHUTTER_WOOD_LIN;
					if (bldg_has_shutters > 0.5 && d < 1050.0) {
						float sh_w = min(size.x * 0.42, 0.14);
						float sh_left = smoothstep(lo.x - sh_w - 0.01, lo.x - sh_w + 0.015, f.x)
							* (1.0 - smoothstep(lo.x - 0.02, lo.x, f.x));
						float sh_right = smoothstep(hi.x, hi.x + 0.02, f.x)
							* (1.0 - smoothstep(hi.x + sh_w - 0.015, hi.x + sh_w + 0.01, f.x));
						float sh_y = smoothstep(lo.y + 0.02, lo.y + 0.05, f.y)
							* (1.0 - smoothstep(hi_y_eff - 0.01, hi_y_eff + 0.02, f.y));
						float flank = max(sh_left, sh_right) * sh_y * (1.0 - smoothstep(650.0, 1050.0, d));
						colour = mix(colour, shut_col * (0.85 + 0.30 * seed), flank * near * 0.85);
					}
					// Occasional closed shutter (~7% on shuttered buildings) in matching muted timber colour.
					float is_closed_shutter = (bldg_has_shutters > 0.5 && h > 0.93) ? 1.0 : 0.0;
					if (is_closed_shutter > 0.5) {
						glass = shut_col * (0.85 + 0.30 * seed);
					}

					float win_roughness = mix(0.15, 0.86, is_closed_shutter);
					float win_spec = mix(0.62 * glass_refl, 0.10, is_closed_shutter);
					if (scorch > 0.001) {
						float brk = hash12(floor(cell) + seed * 73.1 + 19.3);
						if (brk < mix(0.25, 0.88, scorch)) {
							glass = BROKEN_GLASS_LIN;
							win_roughness = 0.96;
							win_spec = 0.04;
							broken_window_spec = mix(broken_window_spec, 0.15, inside * near);
							float plume_x = smoothstep(lo.x - 0.08, lo.x + 0.06, f.x)
								* (1.0 - smoothstep(hi.x - 0.06, hi.x + 0.08, f.x));
							float plume_y = step(lo.y + 0.08, f.y)
								* (1.0 - smoothstep(hi.y + 0.04, 0.98, f.y));
							win_soot = max(win_soot, plume_x * plume_y * near * scorch);
						}
					}

					// Apply bright painted/stone surround frame, lintel shadow, sill, and recessed glass.
					float trim_str = (style == 4 || style == 6) ? 0.38 : 0.68;
					colour = mix(colour, trim_col, surround * (1.0 - inside) * near * trim_str);
					colour = mix(colour, colour * 0.64, lintel_sh * (1.0 - inside) * near * 0.78);
					colour = mix(colour, trim_col * 1.08, sill * (1.0 - inside) * near * 0.78);
					if (paired_win && center_pier > 0.01) {
						colour = mix(colour, trim_col, center_pier * surround * near * 0.65);
					}
					colour = mix(colour, glass, inside * near);
					roughness = mix(roughness, win_roughness, inside * near);
					if (inside * near > 0.1) {
						glass_spec_override = mix(glass_spec_override < 0.0 ? 0.12 : glass_spec_override, win_spec, inside * near);
					}
					if (d < ROUGHNESS_DETAIL_END_M) {
						NORMAL = normalize(mix(wall_perturbed_normal, n, inside * near * (1.0 - is_closed_shutter)));
					}
				}
				if (night_blackout > 0.001 && !skip_bay && inside > 0.5 && scorch <= 0.25 && night_win_fade > 0.0) {
					float lit_h = hash12(floor(cell) + vec2(seed * 97.3, seed * 41.7));
					float threshold = (style == 3 || style == 6) ? 0.985 : 0.955;
					if (lit_h > threshold) {
						vec2 wuv = clamp((f - vec2(lo.x, lo.y + 0.05)) / max(size, vec2(0.05)), vec2(0.0), vec2(1.0));
						float slit_var = hash12(floor(cell) + vec2(seed * 53.7, 11.3));
						float seam = exp(-pow((wuv.x - (0.35 + 0.30 * slit_var)) * 3.2, 2.0));
						float hem = smoothstep(0.65, 0.0, wuv.y);
						float curtain_mask = clamp(0.35 + 0.45 * max(seam, hem * 0.85), 0.25, 1.0);
						float intact = 1.0 - smoothstep(0.10, 0.25, scorch);
						vec3 warm = mix(BLACKOUT_WARM_LO_LIN, FACADE_WARM_HI_LIN, slit_var);
						float intensity = (0.65 + 0.55 * slit_var) * curtain_mask * intact;
						blackout_emission = warm * intensity * night_blackout * night_win_fade;
					}
				}
			}
		}
		// Deepened ground-contact AO cradle (0..1.15 m), damp/dirt plinth skirt (0..3.2 m),
		// and crisp eave overhang self-shadow under body_top (Spec 0154).
		if (y < 3.2) {
			float base_dirt = 0.84 + 0.32 * value_noise(vec2(abs(facade.x) * 0.35, seed * 19.0));
			float contact_ao = mix(0.46, 1.0, smoothstep(0.0, 1.15, y));
			float plinth_ao = mix(0.68 * base_dirt, 1.0, smoothstep(0.0, 3.2, y));
			colour *= contact_ao * plinth_ao;
		}
		float eave_overhang = clamp(kit_facade_params2.z * 2.0, 0.0, 1.0);
		float eave_soft = smoothstep(body_top - 1.35, body_top, y) * step(y, body_top + 0.02);
		float eave_core = smoothstep(body_top - 0.45, body_top, y) * step(y, body_top + 0.02);
		colour *= mix(1.0, mix(0.70, 0.52, eave_overhang), eave_soft);
		colour *= mix(1.0, mix(0.84, 0.72, eave_overhang), eave_core);
	}

	if (scorch > 0.001 || interior_char > 0.001) {
		vec2 soot_uv = vec2(abs(facade.x), facade.y) * 0.45 + vec2(seed * 37.0, seed * 53.0);
		float mottle = value_noise(soot_uv) * 0.65 + value_noise(soot_uv * 2.7 + 11.3) * 0.35;
		float luma = dot(colour, vec3(0.299, 0.587, 0.114));
		colour = mix(colour, vec3(luma * 0.72), scorch * 0.55);
		float upper_start = scorch > 0.74 ? body_top * 0.38 : body_top - 2.4;
		float upper_end = scorch > 0.74 ? body_top * 0.85 : body_top;
		float eave_char = (!is_roof && !merged_block)
			? smoothstep(upper_start, upper_end, facade.y) * step(facade.y, body_top + 0.02)
			: 0.0;
		float base_char = (!is_roof && !merged_block)
			? (1.0 - smoothstep(0.0, 2.2, facade.y))
			: 0.0;
		float roof_char = is_roof ? (0.38 + 0.55 * mottle) : 0.0;
		float soot = clamp(
			scorch * (0.42 + 0.48 * mottle + 0.36 * eave_char + 0.25 * base_char + roof_char)
			+ win_soot * 0.60,
			0.0, 0.94);
		colour = mix(colour, CHAR_COL_LIN, soot);
		if (interior_char > 0.001) {
			vec3 ash_col = ASH_COL_LIN * (0.75 + 0.50 * mottle);
			colour = mix(colour, ash_col, clamp(interior_char, 0.0, 1.0));
		}
		roughness = mix(roughness, 0.97, clamp(max(scorch * 0.85, interior_char), 0.0, 1.0));
	}
	if (collapse_dust > 0.001) {
		float d_mottle = value_noise(vec2(abs(facade.x), facade.y) * 0.60 + vec2(seed * 19.3, seed * 43.1));
		vec3 fresh_dust = vec3(0.22, 0.20, 0.175) * (0.78 + 0.44 * d_mottle);
		colour = mix(colour, fresh_dust, clamp(collapse_dust * (0.45 + 0.45 * d_mottle), 0.0, 0.82));
		roughness = mix(roughness, 0.97, collapse_dust);
	}
#endif

	float wet_spec_boost = 0.0;
	vec4 on_ground = ground_weather(world_pos, 0.0);
	float weather_wetness = on_ground.x, weather_snow = on_ground.z;
	if (weather_wetness > 0.001) {
		if (is_roof) {
			colour *= mix(1.0, 0.68, weather_wetness);
			roughness = mix(roughness, 0.24, weather_wetness * 0.80);
			wet_spec_boost = 0.22 * weather_wetness;
		} else {
			colour *= mix(1.0, 0.86, weather_wetness);
			roughness = mix(roughness, 0.62, weather_wetness * 0.35);
		}
	}
	if (weather_snow > 0.001 && is_roof) {
		float roof_up = smoothstep(0.32, 0.85, n_world.y);
#ifdef STRUCTURE_MERGED_BLOCK_INTACT
		float s_mottle = 0.84 + 0.16 * hash12(floor(world_pos.xz * 0.25) + vec2(seed * 19.0));
#else
		float s_mottle = 0.80 + 0.20 * value_noise(world_pos.xz * 0.22 + vec2(seed * 19.0));
#endif
		float roof_snow = clamp(weather_snow * roof_up * s_mottle, 0.0, 0.90);
		colour = mix(colour, vec3(0.56, 0.63, 0.74), roof_snow);
		roughness = mix(roughness, 0.68, roof_snow);
	}


	ALBEDO = colour;
	ROUGHNESS = roughness;
	float base_spec = (is_roof ? roof_spec_class : 0.12) + wet_spec_boost;
#ifdef STRUCTURE_MERGED_BLOCK_INTACT
	float spec_out = base_spec;
#else
	if (glass_spec_override >= 0.0) {
		base_spec = max(base_spec, glass_spec_override);
	}
	float spec_out = (scorch > 0.001 || interior_char > 0.001)
		? mix(base_spec * broken_window_spec, 0.03, clamp(max(scorch * 0.75, interior_char), 0.0, 1.0))
		: base_spec * broken_window_spec;
#endif
	SPECULAR = spec_out;
	if (night_blackout > 0.001) {
		EMISSION = blackout_emission;
	}
	if (lod_debug) {
		ALBEDO = vec3(0.0);
#ifdef STRUCTURE_MERGED_BLOCK_INTACT
		EMISSION = vec3(0.8, 0.08, 0.58);
#else
		EMISSION = merged_block ? vec3(0.8, 0.08, 0.58)
			: (fade.x > 0.0 ? vec3(0.5, 0.22, 0.03) : vec3(0.05, 0.66, 0.8));
#endif
	}
	vec3 to_frag = mat3(INV_VIEW_MATRIX) * VERTEX;
	float frag_sun = cloud_sun_share(CAMERA_POSITION_WORLD + to_frag);
	FOG = atmo_fog_lit(to_frag, ALBEDO, frag_sun);
	direct_sun = vec2(frag_sun * cloud_sun_light.x, SPECULAR);
}
