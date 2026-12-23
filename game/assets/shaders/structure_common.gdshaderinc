uniform bool instanced = true;
// Palette colours are pre-linearized on CPU in StructureStreamer.ColourTable.
uniform vec3 wall_colors[16];
uniform vec3 roof_colors[16];
uniform float window_fade_distance = 1600.0;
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
uniform float weather_wetness = 0.0;
uniform float weather_snow = 0.0;
#include "cloud_shadow_map.gdshaderinc"

varying vec2 facade;          // metres along the wall, metres above base
varying flat float body_top;  // eave height above base, metres
varying flat vec4 palette;
varying vec3 world_pos;
#ifndef STRUCTURE_MERGED_BLOCK_INTACT
varying flat float scorch;
varying float interior_char;
varying vec2 block_mask_uv;
varying flat float collapse_dust;
#endif

// Pre-linearized sRGB colour constants (pow(c, 2.2)) to avoid runtime pow() ALU.
const vec3 RUBBLE_COL_LIN = vec3(0.0056363, 0.0047628, 0.0040775);
const vec3 BLACKOUT_WARM_LO_LIN = vec3(1.0000000, 0.3016766, 0.0289912);
const vec3 BLACKOUT_WARM_HI_LIN = vec3(1.0000000, 0.4854355, 0.0931652);
const vec3 COLOMBAGE_BEAM_LIN = vec3(0.0432977, 0.0202762, 0.0094232);
const vec3 PILASTER_BAND_LIN = vec3(0.0707403, 0.0289912, 0.0177445);
const vec3 GLASS_DARK_LIN = vec3(0.0020508, 0.0028788, 0.0038619);
const vec3 GLASS_LIGHT_LIN = vec3(0.0289912, 0.0357544, 0.0432977);
const vec3 SHUTTER_LIN = vec3(0.0707403, 0.1189937, 0.0872430);
const vec3 BROKEN_GLASS_LIN = vec3(0.0002989, 0.0002732, 0.0003258);
const vec3 FACADE_WARM_HI_LIN = vec3(1.0000000, 0.4854355, 0.1056490);
const vec3 CHAR_COL_LIN = vec3(0.0012553, 0.0010366, 0.0009357);
const vec3 ASH_COL_LIN = vec3(0.0006666, 0.0005505, 0.0004797);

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
		if (UV2.y > 0.0) {
			v.y = 1.0 + UV2.y * roof_h / max(size_y, 0.01);
		}
		// Spec 0088 Phase 3: opt-in smooth reveal / collapse transition via unused INSTANCE_CUSTOM.zw.
		// Preserves 100% bit-identical rendering whenever INSTANCE_CUSTOM.z == 0 && INSTANCE_CUSTOM.w == 0.
		float collapse_t = clamp(INSTANCE_CUSTOM.z, 0.0, 1.0);
		float collapse_param = INSTANCE_CUSTOM.w;
		collapse_dust = 0.0;
		if (collapse_t > 0.0005) {
			float h_above = max(v.y, 0.0);
			if (collapse_param < -0.001) {
				// Permanent ruin emergence reveal (z: 1 -> 0 as ruin rises smoothly under dust veil;
				// abs(w) controls fresh masonry dust veil intensity [0..1]).
				v.y *= mix(1.0, 0.14, collapse_t);
				collapse_dust = collapse_t * clamp(-collapse_param, 0.0, 1.0);
			} else if (collapse_param > 0.001) {
				// Directional topple + fracture jitter (w in (0..1] encodes local horizontal push angle / 2*pi).
				float ang = collapse_param * 6.2831853;
				vec2 push_dir = vec2(cos(ang), sin(ang));
				float lean = collapse_t * collapse_t * 0.58 * h_above;
				float jitter = (hash12(vec2(v.x * 13.7 + v.z * 7.3, palette.a * 41.0)) - 0.5) * 0.08 * collapse_t;
				v.x += push_dir.x * lean * (size_y / max(size_x, 0.5)) + jitter;
				v.z += push_dir.y * lean * (size_y / max(size_z, 0.5)) - jitter;
				v.y *= mix(1.0, 0.24, collapse_t * collapse_t);
				collapse_dust = collapse_t * 0.72;
			} else {
				// Vertical pancake / implode collapse (w == 0, z: 0 -> 1).
				float bow = sin(clamp(h_above, 0.0, 1.0) * 3.14159) * collapse_t * 0.10;
				v.xz += normalize(v.xz + vec2(1e-4, 0.0)) * bow;
				v.y *= mix(1.0, 0.18, collapse_t);
				collapse_dust = collapse_t * 0.78;
			}
		}
		VERTEX = v;
		// Kit normals are axis-aligned on walls: pick the facade axis from them.
		float along = abs(NORMAL.z) > abs(NORMAL.x) ? v.x * size_x : v.z * size_z;
		facade = vec2(along, v.y * size_y);
		body_top = size_y;
		scorch = clamp(INSTANCE_CUSTOM.y, 0.0, 1.0);
		interior_char = clamp(-UV2.x, 0.0, 1.0);
		block_mask_uv = vec2(0.0);
	} else {
		facade = UV;
		body_top = UV2.x;
		scorch = clamp(UV2.y, 0.0, 1.0);
		interior_char = 0.0;
		collapse_dust = 0.0;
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
	float win_soot = 0.0;
#endif
	// Roof = above the wall top and not vertical (gable ends stay wall).
	bool is_roof = facade.y > body_top - 0.05 && n_world.y > 0.05;
	vec3 colour;
	float roughness = 0.92;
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
	}
	colour *= 0.94 + 0.12 * seed;
	if (flat_top) {
		float block_grain = hash12(floor(world_pos.xz * 0.065));
		colour *= 0.93 + 0.14 * block_grain;
	}
	roughness = flat_top ? 0.88 : 0.92;
	if (merged_normal_up > 0.0) {
		vec3 up = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
		NORMAL = normalize(mix(NORMAL, up, merged_normal_up));
	}
	if (night_blackout > 0.001 && !flat_top
			&& facade.y > 0.8 && facade.y < body_top - 0.8) {
		// Far L2 merged blocks: keep roofs dark moonlit silhouettes; ultra-sparse,
		// faint warm amber curtain-slit pinpricks on intact walls fading smoothly with distance.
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
		// True wall and roof colours of the dominant member building (the builder
		// stores its archetype/variant), shaded like the instanced buildings they replace.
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
		}
		colour *= 0.94 + 0.12 * seed;
		roughness = flat_top ? 0.88 : 0.92;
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
			// Far L2 merged blocks: keep roofs dark moonlit silhouettes; ultra-sparse,
			// faint warm amber curtain-slit pinpricks on intact walls fading smoothly with distance.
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
		colour *= 0.90 + 0.20 * seed;
		roughness = 0.86;
		bool flat_roof = abs(n_world.y) > 0.92;
		vec2 r_p = mod(world_pos.xz, 1000.0);
		float patina = value_noise(r_p * 0.02) * 0.55 + value_noise(r_p * 0.08) * 0.45;
		colour *= mix(0.84, 1.12, patina);
		roughness = clamp(roughness + (patina - 0.5) * 0.14, 0.30, 0.96);
		// PBR roof tile / slate / corrugated sheet atlas (ADR-0025 / Spec 0043).
		float tex_w = struct_textures_enabled > 0.5 ? (1.0 - smoothstep(2200.0, 3400.0, d)) : 0.0;
		if (tex_w > 0.005) {
			// Select clay_tile (4), corrugated (6), or slate (5) from colour + style.
			int roof_slice = 5;
			if (colour.r > colour.b * 1.35) {
				roof_slice = 4;
			} else if ((style == 4 || style == 7) || (colour.r > 0.16 && abs(colour.r - colour.b) < 0.04)) {
				roof_slice = 6;
			}
			vec2 roof_uv = flat_roof
				? world_pos.xz * 0.22
				: vec2(facade.x, facade.y - body_top) * 0.28;
			roof_uv += vec2(seed * 3.7, seed * 1.9);
			vec4 tex_alb = texture(struct_albedo_arr, vec3(roof_uv, float(roof_slice)));
			vec3 tex_mod = clamp(tex_alb.rgb / 0.80, vec3(0.45), vec3(1.45));
			colour *= mix(vec3(1.0), tex_mod, tex_w);
			roughness = mix(roughness, tex_alb.a, tex_w * 0.85);
			float nrm_w = 1.0 - smoothstep(800.0, 1350.0, d);
			if (nrm_w > 0.005) {
				vec2 t_nrm = texture(struct_normal_arr, vec3(roof_uv, float(roof_slice))).rg * 2.0 - 1.0;
				vec3 t_w = abs(n_world.y) < 0.92
					? normalize(cross(vec3(0.0, 1.0, 0.0), n_world))
					: vec3(1.0, 0.0, 0.0);
				vec3 b_w = normalize(cross(n_world, t_w));
				vec3 n_pert = (t_w * t_nrm.x + b_w * t_nrm.y) * (0.48 * nrm_w);
				vec3 n_ws = normalize(n_world + n_pert);
				NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
			}
		} else {
			float course = step(0.55, fract(facade.y * 2.6));
			colour *= 0.92 + 0.08 * course;
		}
		if (flat_roof && d < 1800.0) {
			// Procedural industrial skylight bays, felt/tar seams, and edge grime (Spec 0046).
			float roof_det_w = 1.0 - smoothstep(900.0, 1800.0, d);
			vec2 bay_pos = seed < 0.5 ? r_p : r_p.yx;
			vec2 bay_uv = vec2(bay_pos.x / 9.0, bay_pos.y / 5.4);
			vec2 bay_f = fract(bay_uv);
			float bay_h = hash12(floor(bay_uv) + seed * 31.7);
			colour *= mix(1.0, 0.88 + 0.24 * bay_h, roof_det_w * 0.65);
			float seam_x = 1.0 - smoothstep(0.0, 0.055, min(bay_f.x, 1.0 - bay_f.x));
			float seam_y = 1.0 - smoothstep(0.0, 0.070, min(bay_f.y, 1.0 - bay_f.y));
			float bay_seam = max(seam_x, seam_y) * roof_det_w;
			colour *= mix(1.0, 0.72, bay_seam * 0.55);
			bool has_skylights = style == 4 || style == 7 || (style == 2 && seed > 0.52);
			if (has_skylights) {
				float sky_x = smoothstep(0.18, 0.24, bay_f.x) * (1.0 - smoothstep(0.76, 0.82, bay_f.x));
				float sky_y = smoothstep(0.30, 0.36, bay_f.y) * (1.0 - smoothstep(0.64, 0.70, bay_f.y));
				float sky_strip = sky_x * sky_y * step(0.32, bay_h) * roof_det_w;
				colour = mix(colour, vec3(0.048, 0.062, 0.075), sky_strip * 0.78);
				roughness = mix(roughness, 0.38, sky_strip * 0.80);
			}
			if (d < 1100.0) {
				float rib_w = 1.0 - smoothstep(650.0, 1100.0, d);
				float rib_g = (bay_f.x < 0.5 ? -1.0 : 1.0) * seam_x * 0.18 * rib_w;
				vec3 rib_n = normalize(n_world + vec3(seed < 0.5 ? rib_g : 0.0, 0.0, seed < 0.5 ? 0.0 : rib_g));
				NORMAL = normalize(mix(NORMAL, (VIEW_MATRIX * vec4(rib_n, 0.0)).xyz, 0.45));
			}
		} else {
			// Subtle roof eave grime, moss streak, and weathered ridge-cap accent.
			float eave_dist = clamp((facade.y - body_top) * 0.35, 0.0, 1.0);
			colour *= mix(0.86, 1.03, eave_dist);
			float ridge_cap = smoothstep(0.76, 1.0, eave_dist);
			colour = mix(colour, colour * 1.12 + vec3(0.012), ridge_cap * 0.35);
			float streak = value_noise(vec2(facade.x * 0.45 + seed * 9.1, facade.y * 0.12));
			colour *= mix(1.0, 0.85 + 0.25 * streak, (1.0 - smoothstep(800.0, 1600.0, d)) * 0.45);
		}
	} else {
		colour = wall_colors[wall_index];
		colour *= 0.94 + 0.12 * seed;
		float tex_w = struct_textures_enabled > 0.5 ? (1.0 - smoothstep(2200.0, 3400.0, d)) : 0.0;
		float nrm_w = struct_textures_enabled > 0.5 ? (1.0 - smoothstep(800.0, 1350.0, d)) : 0.0;
		vec3 wall_perturbed_normal = NORMAL;
		if (tex_w > 0.005) {
			// Select timber (3), brick (1), concrete (7), stone (2), or plaster (0).
			int wall_slice = 0;
			if (style == 6 && colour.r < 0.18) {
				wall_slice = 3;
			} else if (colour.r > colour.b * 1.45 && colour.r > colour.g * 1.15) {
				wall_slice = 1;
			} else if (style == 4 || style == 7) {
				wall_slice = 7;
			} else if (style == 3 || (colour.r < 0.32 && abs(colour.r - colour.b) < 0.05)) {
				wall_slice = 2;
			}
			vec2 wall_uv = facade * 0.24 + vec2(seed * 5.3, 0.0);
			vec4 tex_alb = texture(struct_albedo_arr, vec3(wall_uv, float(wall_slice)));
			vec3 tex_mod = clamp(tex_alb.rgb / 0.80, vec3(0.45), vec3(1.45));
			colour *= mix(vec3(1.0), tex_mod, tex_w);
			roughness = mix(roughness, tex_alb.a, tex_w * 0.85);
			if (nrm_w > 0.005) {
				vec2 t_nrm = texture(struct_normal_arr, vec3(wall_uv, float(wall_slice))).rg * 2.0 - 1.0;
				vec3 t_w = abs(n_world.y) < 0.92
					? normalize(cross(vec3(0.0, 1.0, 0.0), n_world))
					: vec3(1.0, 0.0, 0.0);
				vec3 b_w = normalize(cross(n_world, t_w));
				vec3 n_pert = (t_w * t_nrm.x + b_w * t_nrm.y) * (0.45 * nrm_w);
				wall_perturbed_normal = normalize((VIEW_MATRIX * vec4(normalize(n_world + n_pert), 0.0)).xyz);
				NORMAL = wall_perturbed_normal;
			}
		}
		float near = 1.0 - smoothstep(window_fade_distance * 0.55, window_fade_distance, d);
		float y = facade.y;
		float win_top_limit = scorch > 0.74 ? body_top * 0.56 : body_top - 0.6;
		bool below_eave = y < win_top_limit;
		if (style == 5 && near > 0.0 && below_eave && y > 0.4) {
			// Normandy half-timbering (colombage): close studs and floor rails.
			float stud = smoothstep(0.79, 0.85, fract(facade.x / 0.75));
			float rail = smoothstep(0.87, 0.93, fract((y - 0.4) / 2.8));
			float beam = max(stud, rail);
			colour = mix(colour, COLOMBAGE_BEAM_LIN, beam * near);
		}
		if (style == 7 && near > 0.0 && below_eave) {
			// Industrial pilaster rhythm on long works walls: a darker 0.8 m band
			// every 8 m, encoded in the facade UV instead of extra geometry.
			float band = smoothstep(0.87, 0.93, fract(facade.x / 8.0));
			colour = mix(colour, PILASTER_BAND_LIN, band * near);
		}
		float night_win_fade = night_blackout > 0.001
			? (1.0 - smoothstep(2200.0, 5200.0, d)) : 0.0;
		if (style > 0 && style != 5 && style != 7 && (near > 0.0 || night_win_fade > 0.0)
				&& below_eave && y > 0.7 && interior_char <= 0.1
				&& !(scorch > 0.65 && body_top < 3.2)) {
			float floor_h = style == 2 ? 3.4 : 3.0;
			float bay = style == 4 ? 4.5 : style == 3 ? 4.0 : 3.1;
			vec2 cell = vec2(facade.x / bay, (y - 0.5) / floor_h);
			vec2 f = fract(cell);
			vec2 size = style == 3 ? vec2(0.18, 0.75)
				: style == 4 ? vec2(0.72, 0.55)
				: style == 6 ? vec2(0.22, 0.32)
				: vec2(0.36, 0.5);
			vec2 lo = vec2(0.5) - size * 0.5;
			vec2 hi = vec2(0.5) + size * 0.5;
			// Soft anti-aliased reveal + recessed frame & stone sill/lintel accent.
			float frame = smoothstep(lo.x - 0.06, lo.x - 0.02, f.x) * (1.0 - smoothstep(hi.x + 0.02, hi.x + 0.06, f.x))
				* smoothstep(lo.y + 0.03, lo.y + 0.07, f.y) * (1.0 - smoothstep(hi.y + 0.09, hi.y + 0.13, f.y));
			float inside = smoothstep(lo.x - 0.015, lo.x + 0.015, f.x) * (1.0 - smoothstep(hi.x - 0.015, hi.x + 0.015, f.x))
				* smoothstep(lo.y + 0.065, lo.y + 0.095, f.y) * (1.0 - smoothstep(hi.y + 0.065, hi.y + 0.095, f.y));
			float h = hash12(floor(cell) + seed * 113.0);
			if (near > 0.0) {
				vec3 glass = mix(GLASS_DARK_LIN, GLASS_LIGHT_LIN, h);
				float is_shutter = (style == 1 && h > 0.72) ? 1.0 : 0.0;
				if (is_shutter > 0.5) {
					glass = SHUTTER_LIN;   // closed shutters
				}
				float win_roughness = mix(0.22, 0.85, is_shutter);
				if (scorch > 0.001) {
					float brk = hash12(floor(cell) + seed * 73.1 + 19.3);
					if (brk < mix(0.25, 0.88, scorch)) {
						glass = BROKEN_GLASS_LIN;
						win_roughness = 0.96;
						broken_window_spec = mix(broken_window_spec, 0.15, inside * near);
						float plume_x = smoothstep(lo.x - 0.08, lo.x + 0.06, f.x)
							* (1.0 - smoothstep(hi.x - 0.06, hi.x + 0.08, f.x));
						float plume_y = step(lo.y + 0.08, f.y)
							* (1.0 - smoothstep(hi.y + 0.04, 0.98, f.y));
						win_soot = max(win_soot, plume_x * plume_y * near * scorch);
					}
				}
				// Subtle dark recessed surround before glass pane.
				colour = mix(colour, colour * 0.68, frame * (1.0 - inside) * near * 0.75);
				colour = mix(colour, glass, inside * near);
				roughness = mix(roughness, win_roughness, inside * near);
				// Flatten masonry/plaster normal inside smooth glass panes.
				NORMAL = normalize(mix(wall_perturbed_normal, n, inside * near * (1.0 - is_shutter)));
			}
			if (night_blackout > 0.001 && inside > 0.5 && scorch <= 0.25
					&& !(style == 1 && h > 0.72) && night_win_fade > 0.0) {
				float lit_h = hash12(floor(cell) + vec2(seed * 97.3, seed * 41.7));
				float threshold = (style == 3 || style == 6) ? 0.985 : 0.955;
				if (lit_h > threshold) {
					vec2 wuv = clamp((f - vec2(lo.x, lo.y + 0.08)) / max(size, vec2(0.05)), vec2(0.0), vec2(1.0));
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
		// Ground contact damp/dirt skirt (0..3.0 m) and soft eave shadow line.
		float base_dirt = 0.82 + 0.36 * value_noise(vec2(facade.x * 0.35, seed * 19.0));
		colour *= mix(0.62 * base_dirt, 1.0, smoothstep(0.0, 3.0, y));
		colour *= mix(1.0, 0.78, smoothstep(body_top - 1.1, body_top, y) * step(y, body_top + 0.01));
	}

	if (scorch > 0.001 || interior_char > 0.001) {
		vec2 soot_uv = facade * 0.45 + vec2(seed * 37.0, seed * 53.0);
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
		float d_mottle = value_noise(facade * 0.60 + vec2(seed * 19.3, seed * 43.1));
		vec3 fresh_dust = vec3(0.22, 0.20, 0.175) * (0.78 + 0.44 * d_mottle);
		colour = mix(colour, fresh_dust, clamp(collapse_dust * (0.45 + 0.45 * d_mottle), 0.0, 0.82));
		roughness = mix(roughness, 0.97, collapse_dust);
	}
#endif

	float wet_spec_boost = 0.0;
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

	float cs_w = 0.0;
	if (cloud_shadow_map_enabled > 0.5) {
		cs_w = sample_volumetric_cloud_shadow(world_pos);
		if (cs_w > 0.001) {
			colour *= mix(vec3(1.0), vec3(0.44, 0.51, 0.61), cs_w);
		}
	}

	ALBEDO = colour;
	ROUGHNESS = roughness;
	float base_spec = (is_roof ? 0.18 : 0.12) + wet_spec_boost;
#ifdef STRUCTURE_MERGED_BLOCK_INTACT
	float spec_out = base_spec;
#else
	float spec_out = (scorch > 0.001 || interior_char > 0.001)
		? mix(base_spec * broken_window_spec, 0.03, clamp(max(scorch * 0.75, interior_char), 0.0, 1.0))
		: base_spec * broken_window_spec;
#endif
	SPECULAR = spec_out * (1.0 - cs_w * 0.65);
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
}
