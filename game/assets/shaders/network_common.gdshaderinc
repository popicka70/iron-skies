#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "ground_weather.gdshaderinc"
uniform float detail_distance = 450.0;
instance uniform vec4 fade = vec4(-2.0, -1.0, 1.0e9, 2.0e9);
uniform sampler2DArray net_albedo_arr : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray net_normal_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float net_textures_enabled = 0.0;

varying vec3 world_pos;

vec3 srgb_to_linear(vec3 c) {
	return pow(max(c, vec3(0.0)), vec3(2.2));
}

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float net_value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = hash12(i);
	float b = hash12(i + vec2(1.0, 0.0));
	float c = hash12(i + vec2(0.0, 1.0));
	float d = hash12(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// Beyond the first terrain LOD the ground is drawn from a 50-200 m lattice that can stand metres
// above roads and rails laid on the real surface (spec 0069). Sliding the vertex along its own view
// ray keeps it on the same pixel and only wins the depth test. Zero nearby, where the ribbon already
// clears the ground, so nothing shows through close hills, buildings or trains.
const float LOD_BIAS_START = 900.0;
const float LOD_BIAS_SLOPE = 0.014;
const float LOD_BIAS_MAX = 70.0;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 to_camera = CAMERA_POSITION_WORLD - world_pos;
	float camera_distance = length(to_camera);
	float bias = clamp((camera_distance - LOD_BIAS_START) * LOD_BIAS_SLOPE, 0.0, LOD_BIAS_MAX);
	if (bias > 0.0) {
		VERTEX += transpose(mat3(MODEL_MATRIX)) * (to_camera / camera_distance * bias);
	}
}

void fragment() {
	vec3 to_cam = CAMERA_POSITION_WORLD - world_pos;
	float d = length(to_cam);
#ifndef NETWORK_NO_DITHER
	float d_lod = length(vec3(to_cam.x, to_cam.y * 0.35, to_cam.z));
	float visible = smoothstep(fade.x, fade.y, d_lod) * (1.0 - smoothstep(fade.z, fade.w, d_lod));
	float dither = fract(52.9829189 * fract(dot(FRAGCOORD.xy, vec2(0.06711056, 0.00583715))));
	if (dither >= visible) {
		discard;
	}
#endif

	vec3 n = normalize(cross(dFdx(VERTEX), dFdy(VERTEX)));
	if (dot(n, VERTEX) > 0.0) {
		n = -n;
	}
	NORMAL = n;
	vec3 n_world = (INV_VIEW_MATRIX * vec4(n, 0.0)).xyz;
	vec3 n_geom = n_world;
	// Compute screen-space derivatives uniformly (outside non-uniform branches) for road tangent frames.
	vec3 world_dp1 = dFdx(world_pos);
	vec3 world_dp2 = dFdy(world_pos);
	vec2 uv_duv1 = dFdx(UV);
	vec2 uv_duv2 = dFdy(UV);

	vec3 colour = srgb_to_linear(COLOR.rgb);
	float material = COLOR.a;
	// Spec 0040: dark vertex tint triggers blast-scorch soot modulation while preserving material alpha.
	float luma = dot(COLOR.rgb, vec3(0.3333));
	float scorch_amt = smoothstep(0.24, 0.08, luma);
	float near = 1.0 - smoothstep(detail_distance * 0.6, detail_distance, d);
	float tex_w = net_textures_enabled > 0.5 ? (1.0 - smoothstep(1400.0, 2200.0, d)) : 0.0;
	float nrm_w = net_textures_enabled > 0.5 ? (1.0 - smoothstep(500.0, 900.0, d)) : 0.0;
	float roughness = mix(0.95, 0.99, scorch_amt);
	float metallic = 0.0;
	bool is_road = material > 0.12 && material < 0.37;
	int surface_type = 0;
	bool is_major_road = false;
	float wheel_rut_w = 0.0;
	float grass_crown_w = 0.0;

	if (is_road) {
		// Road (spec 0148): 4 surface types driven by UV2.y bitfield, world-space macro
		// weathering at all distances, analytical road-aligned tangent frame, and Early-Z verges.
		int road_code = max(int(round(UV2.y)), 0);
		surface_type = road_code & 3; // 0 Asphalt, 1 Paved, 2 Gravel, 3 Dirt
		bool is_urban = (road_code & 4) != 0;
		is_major_road = (road_code & 8) != 0;
		bool is_grassy_track = (road_code & 16) != 0;

		float half_w = max(UV2.x, 0.5);
		float u_signed = clamp(UV.x / half_w, -1.0, 1.0);
		float edge_norm = abs(u_signed);
		float verge_noise = (net_value_noise(vec2(UV.y * 0.22, UV.x * 0.45)) - 0.5) * 0.16;
		// Multi-scale world-space edge wobble (±0.24) so rural gravel/dirt verges stay organic.
		float rural_edge_wobble = (net_value_noise(world_pos.xz * 0.11 + vec2(7.3, 19.1)) - 0.5) * 0.28
			+ (net_value_noise(world_pos.xz * 0.31 + vec2(29.7, 3.4)) - 0.5) * 0.20;

		// Multi-scale world-space weathering: macro (~143 m) + medium (~24 m) at all distances,
		// plus ~7 m aerial patchiness (90-350 m) with exact 1.0 mean (zero 1400-2200 m fade pop).
		float macro_n = net_value_noise(world_pos.xz * 0.007);
		float med_n = net_value_noise(world_pos.xz * 0.042 + vec2(17.3, 41.9));
		float aerial_w = 1.0 - smoothstep(450.0, 1100.0, d);
		float fine_patch_n = net_value_noise(world_pos.xz * 0.14 + vec2(53.1, 11.7));
		float world_var = macro_n * 0.48 + med_n * 0.52;
		float aerial_mod = 1.0 + (world_var - 0.5) * 0.22 + (fine_patch_n - 0.5) * 0.26 * aerial_w;
		colour *= clamp(aerial_mod, 0.72, 1.28);
		colour *= mix(vec3(0.985, 0.995, 1.010), vec3(1.015, 1.000, 0.985), med_n);

		// Per-surface base far roughness (matches each texture slice mean alpha to prevent fade pops).
		float base_rough = surface_type == 0 ? 0.82
			: (surface_type == 1 ? 0.80 : (surface_type == 2 ? 0.92 : 0.94));
		roughness = mix(base_rough, 0.99, scorch_amt);

		// Organic meander for dirt tracks.
		float weave = surface_type == 3
			? (net_value_noise(vec2(UV.y * 0.03, world_pos.x * 0.01)) - 0.5) * 0.14
			: 0.0;
		float u_track = u_signed + weave;
		float track_abs = abs(u_track);

		// Road slice & UV mapping (6-slice atlas: 0 tarmac, 1 gravel, 4 paved, 5 dirt).
		// Divisors are the linearised means of each sRGB source_color slice (~0.79^2.2 = 0.59)
		// so tex_mod averages 1.0 with zero brightness jump across the 1400-2200 m fade band.
		float road_slice = 0.0;
		float slice_lin_mean = 0.59;
		vec2 road_uv;
		if (surface_type == 0) {
			road_slice = 0.0;
			slice_lin_mean = 0.59;
			road_uv = vec2(UV.x / max(half_w * 2.0, 3.0) + 0.5, UV.y * 0.075);
		} else if (surface_type == 1) {
			road_slice = 4.0;
			slice_lin_mean = 0.61;
			road_uv = vec2(UV.x * 0.17, UV.y * 0.17);
		} else if (surface_type == 2) {
			road_slice = 1.0;
			slice_lin_mean = 0.63;
			road_uv = vec2(UV.x / max(half_w * 2.0, 2.5) + 0.5, UV.y * 0.095);
		} else {
			road_slice = 5.0;
			slice_lin_mean = 0.57;
			road_uv = vec2((UV.x / max(half_w * 2.0, 2.0)) + 0.5 + weave, UV.y * 0.09);
		}

		if (tex_w > 0.005) {
			vec4 tex_alb = texture(net_albedo_arr, vec3(road_uv, road_slice));
			vec3 tex_mod = clamp(tex_alb.rgb / slice_lin_mean, vec3(0.48), vec3(1.45));
			colour *= mix(vec3(1.0), tex_mod, tex_w);
			roughness = mix(roughness, mix(tex_alb.a, 0.99, scorch_amt), tex_w * 0.88);
		} else {
			float patch = hash12(floor(vec2(UV.x * 0.5, UV.y / 6.0)));
			colour *= 0.95 + 0.08 * patch * near;
		}
		// Medium-scale aerial roughness patchiness (±0.07) to break up uniform reflections at 90-350 m.
		float rough_var = (med_n - 0.5) * 0.06 + (fine_patch_n - 0.5) * 0.14 * aerial_w;
		roughness = clamp(roughness + rough_var, 0.48, 0.99);

		// Surface-specific wear, markings, kerbs/verges and analytical normal perturbations.
		float road_edge = 0.0;
		float camber_tilt = 0.0;
		float nrm_str = 0.40;
		if (surface_type == 0) {
			// Asphalt: subtle repair patches, twin tire-wear paths, major centre seam, kerb or rural verge.
			float patch_cell = net_value_noise(floor(vec2(UV.x * 0.45, UV.y * 0.065)) * 1.37 + world_pos.xz * 0.002);
			float patch_mask = smoothstep(0.68, 0.82, patch_cell) * (1.0 - smoothstep(0.70, 0.88, edge_norm)) * tex_w;
			colour *= mix(1.0, 0.86, patch_mask * 0.55);
			roughness = mix(roughness, 0.72, patch_mask * 0.35);

			float tire_d = (edge_norm - 0.36) * 5.2;
			float tire_w = exp(-(tire_d * tire_d));
			wheel_rut_w = tire_w;
			colour *= mix(1.0, 0.90, tire_w * 0.65);
			roughness = clamp(roughness - 0.10 * tire_w * (0.40 + 0.60 * tex_w), 0.52, 0.98);

			if (is_major_road && half_w >= 3.0) {
				float seam = (1.0 - smoothstep(0.015, 0.055, abs(UV.x))) * tex_w;
				colour *= mix(1.0, 0.72, seam * 0.75);
				roughness = mix(roughness, 0.58, seam * 0.45);
				if (!is_urban) {
					float dash = smoothstep(0.42, 0.48, fract(UV.y * 0.10))
						* (1.0 - smoothstep(0.84, 0.90, fract(UV.y * 0.10)));
					float dash_wear = smoothstep(0.30, 0.75, net_value_noise(world_pos.xz * 0.18));
					float mark = (1.0 - smoothstep(0.04, 0.09, abs(UV.x))) * dash * dash_wear * near * 0.22;
					colour = mix(colour, vec3(0.28, 0.28, 0.27), mark);
				}
			}

			if (is_urban) {
				float gutter = smoothstep(0.79, 0.83, edge_norm) * (1.0 - smoothstep(0.86, 0.90, edge_norm));
				colour *= mix(1.0, 0.72, gutter * (0.45 + 0.55 * tex_w));
				float kerb = smoothstep(0.87, 0.92, edge_norm);
				float kerb_joint = smoothstep(0.92, 0.98, fract(UV.y / 1.2)) * near;
				vec3 kerb_col = mix(colour * 1.18, vec3(0.115, 0.115, 0.112), 0.55) * (1.0 - 0.22 * kerb_joint);
				colour = mix(colour, kerb_col, kerb * 0.62);
				roughness = mix(roughness, 0.88, kerb);
				road_edge = kerb;
			} else {
				float en = edge_norm + verge_noise * 1.15;
				float shoulder = smoothstep(0.76, 0.88, en);
				float verge = smoothstep(0.86, 1.0, en);
				vec3 shoulder_col = mix(colour * vec3(1.10, 1.08, 1.02), vec3(0.095, 0.094, 0.086), 0.50);
				vec3 verge_col = mix(shoulder_col * vec3(0.82, 0.90, 0.65), vec3(0.072, 0.086, 0.045), 0.60);
				colour = mix(colour, shoulder_col, shoulder * 0.55);
				colour = mix(colour, verge_col, verge * 0.86);
				roughness = mix(roughness, 0.95, clamp(shoulder * 0.65 + verge * 0.35, 0.0, 1.0));
				road_edge = max(shoulder * 0.45, verge);
			}
			camber_tilt = u_signed * 0.07 * (1.0 - road_edge);
			nrm_str = 0.40;
		} else if (surface_type == 1) {
			// Paved / cobblestone setts: world-scale stones, stone-patch contrast, kerb or rural pave edge.
			float stone_patch = net_value_noise(world_pos.xz * 0.18 + vec2(9.1, 3.7));
			colour *= 1.0 + (stone_patch - 0.5) * 0.20;
			colour *= mix(vec3(0.96, 0.97, 1.01), vec3(1.03, 1.01, 0.97), stone_patch);

			float tire_d = (edge_norm - 0.35) * 4.8;
			float tire_w = exp(-(tire_d * tire_d));
			wheel_rut_w = tire_w;
			colour *= mix(1.0, 0.94, tire_w * 0.45);
			roughness = clamp(roughness - 0.09 * tire_w * (0.40 + 0.60 * tex_w), 0.50, 0.96);

			if (is_urban) {
				float gutter = smoothstep(0.80, 0.84, edge_norm) * (1.0 - smoothstep(0.86, 0.90, edge_norm));
				colour *= mix(1.0, 0.76, gutter * (0.40 + 0.60 * tex_w));
				float kerb = smoothstep(0.87, 0.92, edge_norm);
				float kerb_joint = smoothstep(0.92, 0.98, fract(UV.y / 1.1)) * near;
				vec3 kerb_col = mix(colour * 1.10, vec3(0.135, 0.134, 0.130), 0.55) * (1.0 - 0.18 * kerb_joint);
				colour = mix(colour, kerb_col, kerb * 0.55);
				roughness = mix(roughness, 0.86, kerb);
				road_edge = kerb;
			} else {
				float verge = smoothstep(0.76, 1.0, edge_norm + verge_noise * 1.25);
				vec3 verge_col = mix(colour * vec3(0.86, 0.90, 0.72), vec3(0.088, 0.098, 0.056), 0.55);
				colour = mix(colour, verge_col, verge * 0.85);
				roughness = mix(roughness, 0.96, verge);
				road_edge = verge;
			}
			camber_tilt = u_signed * 0.05 * (1.0 - road_edge);
			nrm_str = 0.54;
		} else if (surface_type == 2) {
			// Gravel / macadam: brighter loose centre crown & shoulders, darker wheel tracks, matte stone.
			float crown = 1.0 - smoothstep(0.08, 0.24, edge_norm);
			float tire_d = (edge_norm - 0.36) * 5.0;
			float tire_w = exp(-(tire_d * tire_d));
			float loose_sh = smoothstep(0.62, 0.78, edge_norm) * (1.0 - smoothstep(0.84, 0.96, edge_norm));
			wheel_rut_w = tire_w;
			colour *= 1.0 + 0.08 * crown + 0.06 * loose_sh - 0.11 * tire_w;
			roughness = clamp(mix(roughness, 0.92, 0.35) - 0.05 * tire_w + 0.04 * (crown + loose_sh), 0.86, 0.97);

			if (is_grassy_track) {
				float crown_noise = (net_value_noise(vec2(UV.y * 0.28, world_pos.z * 0.14)) - 0.5) * 2.0;
				float grass_patch = smoothstep(0.22, 0.70, net_value_noise(world_pos.xz * 0.075 + vec2(3.1, 8.4)));
				float g_strip = (1.0 - smoothstep(0.10, 0.28, edge_norm + crown_noise * 0.12)) * (0.40 + 0.60 * grass_patch) * 0.72;
				grass_crown_w = g_strip;
				vec3 grass_col = mix(vec3(0.082, 0.105, 0.042), vec3(0.115, 0.128, 0.055), crown_noise * 0.5 + 0.5);
				colour = mix(colour, grass_col, g_strip);
				roughness = mix(roughness, 0.97, g_strip);
			}

			float verge = smoothstep(0.62, 1.0, edge_norm + rural_edge_wobble);
			vec3 verge_col = mix(colour * vec3(0.76, 0.80, 0.66), vec3(0.082, 0.092, 0.052), 0.58);
			colour = mix(colour, verge_col, verge * 0.88);
			roughness = mix(roughness, 0.97, verge);
			road_edge = verge;
			camber_tilt = u_signed * 0.05 * (1.0 - road_edge);
			nrm_str = 0.48;
		} else {
			// Dirt / earth track: meandering twin compacted wheel ruts, grassy centre strip, wide field verge.
			float rut_d = track_abs - 0.38;
			float rut_w = exp(-(rut_d * rut_d) * 34.0);
			wheel_rut_w = rut_w;
			colour *= mix(1.0, 0.76, rut_w * 0.80);
			roughness = clamp(roughness - 0.06 * rut_w, 0.86, 0.98);

			if (is_grassy_track) {
				float crown_noise = (net_value_noise(vec2(UV.y * 0.30, world_pos.x * 0.18)) - 0.5) * 2.0;
				float grass_patch = smoothstep(0.14, 0.62, net_value_noise(world_pos.xz * 0.085 + vec2(11.7, 5.3)));
				float g_strip = (1.0 - smoothstep(0.14, 0.34, track_abs + crown_noise * 0.14))
					* (0.55 + 0.45 * grass_patch);
				grass_crown_w = g_strip;
				vec3 grass_col = mix(vec3(0.082, 0.105, 0.042), vec3(0.115, 0.128, 0.055),
					net_value_noise(world_pos.xz * 0.19));
				colour = mix(colour, grass_col, g_strip * 0.92);
				roughness = mix(roughness, 0.97, g_strip);
			}

			float verge = smoothstep(0.54, 1.0, edge_norm + rural_edge_wobble);
			vec3 verge_col = mix(colour * vec3(0.78, 0.86, 0.62), vec3(0.078, 0.095, 0.044), 0.65);
			colour = mix(colour, verge_col, verge * 0.92);
			roughness = mix(roughness, 0.97, verge);
			road_edge = verge;
			float rut_slope = -sign(u_track) * rut_d * exp(-(rut_d * rut_d) * 55.0) * 1.8;
			camber_tilt = rut_slope * (0.35 + 0.65 * nrm_w) * (1.0 - road_edge * 0.75);
			nrm_str = 0.48;
		}

		// Road-aligned tangent frame from world/UV derivatives for accurate crown camber, rut troughs
		// and directional normal maps at any compass heading.
		if (nrm_w > 0.005 || abs(camber_tilt) > 0.002) {
			float det = uv_duv1.x * uv_duv2.y - uv_duv1.y * uv_duv2.x;
			vec3 t_w;
			vec3 b_w;
			if (abs(det) > 1e-8) {
				float inv_det = 1.0 / det;
				vec3 t_raw = (world_dp1 * uv_duv2.y - world_dp2 * uv_duv1.y) * inv_det;
				vec3 b_raw = (world_dp2 * uv_duv1.x - world_dp1 * uv_duv2.x) * inv_det;
				vec3 t_proj = t_raw - n_world * dot(n_world, t_raw);
				vec3 b_proj = b_raw - n_world * dot(n_world, b_raw);
				if (dot(t_proj, t_proj) > 1e-10 && dot(b_proj, b_proj) > 1e-10) {
					t_w = normalize(t_proj);
					b_w = normalize(b_proj);
				} else {
					t_w = abs(n_world.y) < 0.92
						? normalize(cross(vec3(0.0, 1.0, 0.0), n_world))
						: vec3(1.0, 0.0, 0.0);
					b_w = normalize(cross(n_world, t_w));
				}
			} else {
				t_w = abs(n_world.y) < 0.92
					? normalize(cross(vec3(0.0, 1.0, 0.0), n_world))
					: vec3(1.0, 0.0, 0.0);
				b_w = normalize(cross(n_world, t_w));
			}

			vec3 n_ws = n_world + t_w * camber_tilt;
			if (nrm_w > 0.005) {
				vec2 t_nrm = texture(net_normal_arr, vec3(road_uv, road_slice)).rg * 2.0 - 1.0;
				n_ws += (t_w * t_nrm.x + b_w * t_nrm.y) * (nrm_str * nrm_w * (1.0 - road_edge * 0.60));
			}
			n_ws = normalize(n_ws);
			n_world = n_ws;
			NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
		}
	} else if (material > 0.37 && material < 0.62) {
		// Track bed: PBR crushed-stone ballast (2), timber sleepers and two steel rails.
		if (tex_w > 0.005) {
			vec2 bal_uv = UV * 0.32;
			vec4 tex_alb = texture(net_albedo_arr, vec3(bal_uv, 2.0));
			vec3 tex_mod = clamp(tex_alb.rgb / 0.78, vec3(0.48), vec3(1.42));
			colour *= mix(vec3(1.0), tex_mod, tex_w);
			roughness = mix(roughness, tex_alb.a, tex_w * 0.80);
			if (nrm_w > 0.005) {
				vec2 t_nrm = texture(net_normal_arr, vec3(bal_uv, 2.0)).rg * 2.0 - 1.0;
				vec3 t_w = vec3(1.0, 0.0, 0.0);
				vec3 b_w = vec3(0.0, 0.0, 1.0);
				vec3 n_ws = normalize(n_world + (t_w * t_nrm.x + b_w * t_nrm.y) * (0.46 * nrm_w));
				NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
			}
		} else {
			colour *= 0.92 + 0.12 * hash12(floor(UV * 3.0)) * near;
		}
		float across = abs(UV.x);
		float sleeper = step(fract(UV.y / 0.65), 0.32) * step(across, 1.25);
		colour = mix(colour, srgb_to_linear(vec3(0.24, 0.19, 0.15)), sleeper * near);
		float rail = 1.0 - smoothstep(0.03, 0.06, abs(across - 0.7175));
		colour = mix(colour, srgb_to_linear(vec3(0.33, 0.31, 0.3)), rail * near);
		metallic = 0.6 * rail * near;
		roughness = mix(roughness, 0.4, rail * near);
	} else if (material > 0.62 && material < 0.87) {
		// Masonry: PBR coursed stone bridge/quay masonry (3).
		if (tex_w > 0.005) {
			vec2 mas_uv = UV * 0.25;
			vec4 tex_alb = texture(net_albedo_arr, vec3(mas_uv, 3.0));
			vec3 tex_mod = clamp(tex_alb.rgb / 0.79, vec3(0.45), vec3(1.42));
			colour *= mix(vec3(1.0), tex_mod, tex_w);
			roughness = mix(roughness, tex_alb.a, tex_w * 0.85);
			if (nrm_w > 0.005) {
				vec2 t_nrm = texture(net_normal_arr, vec3(mas_uv, 3.0)).rg * 2.0 - 1.0;
				vec3 t_w = abs(n_world.y) < 0.92
					? normalize(cross(vec3(0.0, 1.0, 0.0), n_world))
					: vec3(1.0, 0.0, 0.0);
				vec3 b_w = normalize(cross(n_world, t_w));
				vec3 n_ws = normalize(n_world + (t_w * t_nrm.x + b_w * t_nrm.y) * (0.48 * nrm_w));
				NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
			}
		} else {
			float course = floor(UV.y / 0.42);
			float joint_h = step(0.88, fract(UV.y / 0.42));
			float joint_v = step(0.94, fract(UV.x / 0.9 + course * 0.5));
			colour *= 1.0 - 0.18 * max(joint_h, joint_v) * near;
			colour *= 0.92 + 0.14 * hash12(vec2(floor(UV.x / 0.9 + course * 0.5), course));
		}
	} else if (material > 0.87) {
		metallic = 0.25;
		roughness = 0.7;
	}

	float net_spec = 0.20;
	vec4 on_ground = ground_weather(world_pos, 0.0);
	float weather_wetness = on_ground.x, weather_puddles = on_ground.y, weather_snow = on_ground.z;
	float weather_flow_time = on_ground.w > 0.02 ? ground_weather_levels.z : 0.0; // rings only while it rains
	if ((weather_wetness > 0.001 || weather_snow > 0.001) && material < 0.87) {
		if (weather_wetness > 0.001) {
			if (is_road) {
				// Medium-scale world-space wet film & puddle patchiness (~9 m + ~28 m) for broken-up rain sheen.
				float wet_patch = net_value_noise(world_pos.xz * 0.11 + vec2(31.4, 13.7));
				float wet_macro = net_value_noise(world_pos.xz * 0.035 + vec2(5.2, 23.8));
				float p_world = wet_patch * 0.65 + wet_macro * 0.35;
				float p_n = weather_puddles > 0.005
					? (net_value_noise(vec2(UV.x * 0.45, UV.y * 0.07)) * 0.45 + p_world * 0.55)
					: 0.0;
				float puddle = 0.0;
				if (surface_type == 0) {
					// Asphalt: impermeable — darkens 0.55x, patchy glossy sheen, prominent tire-track puddles.
					float wet_film = weather_wetness * (0.52 + 0.48 * p_world);
					colour *= mix(1.0, 0.55, weather_wetness * (0.82 + 0.14 * p_world));
					if (weather_puddles > 0.005) {
						puddle = clamp(weather_puddles * (0.50 * wheel_rut_w * (0.55 + 0.45 * wet_patch) + 0.65 * smoothstep(0.46, 0.76, p_n)), 0.0, 1.0);
					}
					roughness = mix(roughness, 0.14, clamp(wet_film * 0.70 + puddle * 0.52, 0.0, 0.94));
					net_spec = mix(net_spec, 0.54, clamp(wet_film * 0.58 + puddle * 0.50, 0.0, 1.0));
				} else if (surface_type == 1) {
					// Paved / cobblestone: semi-impermeable — darkens 0.60x, patchy wet crowns, pooled puddles.
					float wet_film = weather_wetness * (0.50 + 0.50 * p_world);
					colour *= mix(1.0, 0.60, weather_wetness * (0.80 + 0.14 * p_world));
					if (weather_puddles > 0.005) {
						puddle = clamp(weather_puddles * (0.28 * wheel_rut_w + 0.76 * smoothstep(0.48, 0.76, p_n)), 0.0, 1.0);
					}
					roughness = mix(roughness, 0.18, clamp(wet_film * 0.64 + puddle * 0.50, 0.0, 0.92));
					net_spec = mix(net_spec, 0.48, clamp(wet_film * 0.52 + puddle * 0.48, 0.0, 1.0));
				} else if (surface_type == 2) {
					// Gravel / macadam: permeable — darkens 0.70x, stays damp-matte, sparse wheel-track hollows.
					colour *= mix(1.0, 0.70, weather_wetness * 0.85);
					if (weather_puddles > 0.005) {
						puddle = clamp(weather_puddles * wheel_rut_w * smoothstep(0.45, 0.78, p_n) * 0.75, 0.0, 1.0);
					}
					roughness = mix(roughness, 0.50, weather_wetness * 0.75);
					roughness = mix(roughness, 0.24, puddle * 0.70);
					net_spec = mix(net_spec, 0.28, weather_wetness * 0.70);
					net_spec = mix(net_spec, 0.40, puddle * 0.70);
				} else {
					// Dirt / earth: permeable mud — darkens 0.50x, damp matte mud, standing glossy water in ruts.
					colour *= mix(1.0, 0.50, weather_wetness * 0.90);
					if (weather_puddles > 0.005) {
						puddle = clamp(weather_puddles * wheel_rut_w * (0.45 + 0.55 * smoothstep(0.38, 0.74, p_n)), 0.0, 1.0);
					}
					roughness = mix(roughness, 0.60, weather_wetness * 0.78);
					roughness = mix(roughness, 0.20, puddle * 0.85);
					net_spec = mix(net_spec, 0.24, weather_wetness * 0.55);
					net_spec = mix(net_spec, 0.42, puddle * 0.85);
				}
				if (puddle > 0.02) {
					vec3 n_ws = normalize(mix(n_world, n_geom, puddle * 0.85));
					if (d < 260.0 && puddle > 0.08 && weather_flow_time > 0.0) {
						float rp = sin(UV.x * 16.0 + weather_flow_time * 9.0) * cos(UV.y * 16.0 - weather_flow_time * 7.5);
						n_ws = normalize(n_ws + vec3(rp * 0.03 * puddle, 0.0, -rp * 0.03 * puddle));
					}
					NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
				}
			} else {
				colour *= mix(1.0, 0.58, weather_wetness * 0.88);
				float puddle = 0.0;
				if (material < 0.37 && weather_puddles > 0.005) {
					float rut = exp(-pow(abs(abs(UV.x) - 1.15) * 1.4, 2.0));
					float p_n = net_value_noise(vec2(UV.x * 0.45, UV.y * 0.07));
					puddle = clamp(weather_puddles * (0.45 * rut + 0.65 * smoothstep(0.52, 0.80, p_n)), 0.0, 1.0);
					if (d < 260.0 && puddle > 0.08 && weather_flow_time > 0.0) {
						float rp = sin(UV.x * 16.0 + weather_flow_time * 9.0) * cos(UV.y * 16.0 - weather_flow_time * 7.5);
						vec3 n_ws = normalize(n_world + vec3(rp * 0.03 * puddle, 0.0, -rp * 0.03 * puddle));
						NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
					}
				}
				roughness = mix(roughness, 0.16, clamp(weather_wetness * 0.65 + puddle * 0.45, 0.0, 0.92));
				net_spec = mix(net_spec, 0.48, clamp(weather_wetness * 0.55 + puddle * 0.45, 0.0, 1.0));
			}
		}
		if (weather_snow > 0.001) {
			float s_cov;
			if (is_road) {
				float half_w_s = max(UV2.x, 1.5);
				float verge_w = smoothstep(0.32, 0.92, abs(UV.x) / half_w_s);
				float cleared = surface_type <= 1
					? (is_major_road ? wheel_rut_w * 0.68 : wheel_rut_w * 0.42)
					: (surface_type == 2 ? wheel_rut_w * 0.30 : wheel_rut_w * 0.18);
				float base_snow = surface_type == 3 ? 0.58 : (surface_type == 2 ? 0.42 : (is_major_road ? 0.22 : 0.30));
				s_cov = clamp(weather_snow * (base_snow + 0.62 * max(verge_w, grass_crown_w * 0.85) - cleared * 0.45), 0.0, 0.94);
			} else {
				float half_w_s = max(UV2.x, 1.5);
				float verge_w = material < 0.37 ? smoothstep(0.32, 0.92, abs(UV.x) / half_w_s) : 0.75;
				s_cov = clamp(weather_snow * (0.30 + 0.68 * verge_w), 0.0, 0.92);
			}
			colour = mix(colour, vec3(0.58, 0.65, 0.76), s_cov);
			roughness = mix(roughness, 0.72, s_cov);
		}
	}


	ALBEDO = colour;
	ROUGHNESS = roughness;
	METALLIC = metallic;
	SPECULAR = net_spec;
	FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
	direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
