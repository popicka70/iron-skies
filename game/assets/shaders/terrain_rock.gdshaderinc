// Dedicated regional mountain lithology, multi-archetype Voronoi rock, scree/talus,
// close-range steep-cliff POM + self-shadowing, distance-invariant alpine snow shedding,
// impermeable wet stone, and coastal cliff shading (Spec 0165).
// Protected project-original shader include (ADR-0015 / LICENSE-ASSETS.md).
#ifndef TERRAIN_ROCK_GD_INCLUDED
#define TERRAIN_ROCK_GD_INCLUDED

// Multi-archetype seamless 1024x1024 rock & scree Texture2DArrays (BC7 detail + BC5 normal).
// Cliff layers: 0=crystalline granite, 1=stratified limestone/dolomite, 2=dark gneiss/volcanic, 3=arid rilled.
// Scree layers: 0=angular granite talus, 1=pale sorted calcareous ghiaioni.
uniform sampler2DArray rock_cliff_detail_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray rock_cliff_normal_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray rock_scree_detail_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray rock_scree_normal_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float rock_atlas_enabled = 0.0;
uniform float rock_pom_enabled = 1.0;

// Active regional mountain lithology zones (up to 8 nearest zones uploaded by TerrainWorld.Mountains.cs).
// geom:    (centerX_render, centerZ_render, invRadiusU, invRadiusV)
// shape:   (cosRot, sinRot, innerFalloffFraction, priorityWeight)
// albedo:  (linearBaseR, G, B, strataStrength)
// crevice: (linearCreviceR, G, B, strataDip)
// scree:   (linearScreeR, G, B, waterStreakIntensity)
// arch:    (w0_granite, w1_limestone, w2_dark_gneiss, w3_arid_sed)
// env:     (snowShedSinSlope, treelineElevM, krummholzSpanM, screeBoost)
uniform int mtn_zone_count = 0;
uniform vec4 mtn_zone_geom[8];
uniform vec4 mtn_zone_shape[8];
uniform vec4 mtn_zone_albedo[8];
uniform vec4 mtn_zone_crevice[8];
uniform vec4 mtn_zone_scree[8];
uniform vec4 mtn_zone_arch[8];
uniform vec4 mtn_zone_env[8];

// Default Alpine/European fallback profile outside explicit range ellipsoids.
uniform vec4 mtn_def_albedo = vec4(0.162, 0.171, 0.180, 0.12);
uniform vec4 mtn_def_crevice = vec4(0.024, 0.027, 0.033, 0.05);
uniform vec4 mtn_def_scree = vec4(0.254, 0.254, 0.244, 0.30);
uniform vec4 mtn_def_arch = vec4(0.60, 0.20, 0.20, 0.00);
uniform vec4 mtn_def_env = vec4(0.719, 1850.0, 200.0, 1.10);

struct MountainLithologySample {
	vec3 base_albedo;
	vec3 crevice_albedo;
	vec3 scree_albedo;
	vec4 arch_weights;
	float strata_strength;
	float strata_dip;
	float water_streak;
	float snow_shed_sin;
	float treeline_m;
	float krummholz_m;
	float scree_boost;
};

MountainLithologySample eval_mountain_lithology(vec2 src_pos) {
	MountainLithologySample res;
	res.base_albedo = mtn_def_albedo.rgb;
	res.strata_strength = mtn_def_albedo.a;
	res.crevice_albedo = mtn_def_crevice.rgb;
	res.strata_dip = mtn_def_crevice.a;
	res.scree_albedo = mtn_def_scree.rgb;
	res.water_streak = mtn_def_scree.a;
	res.arch_weights = mtn_def_arch;
	res.snow_shed_sin = mtn_def_env.x;
	res.treeline_m = mtn_def_env.y;
	res.krummholz_m = mtn_def_env.z;
	res.scree_boost = mtn_def_env.w;

	if (mtn_zone_count <= 0) {
		return res;
	}

	float remain_uncov = 1.0;
	float sum_pw = 0.0;
	vec4 acc_alb = vec4(0.0);
	vec4 acc_crev = vec4(0.0);
	vec4 acc_scree = vec4(0.0);
	vec4 acc_arch = vec4(0.0);
	vec4 acc_env = vec4(0.0);

	for (int i = 0; i < mtn_zone_count && i < 8; i++) {
		vec4 geom = mtn_zone_geom[i];
		vec4 shape = mtn_zone_shape[i];
		// source_pos = (East - oe, -(North - on)), so dEast = src.x - cx, dNorth = cz - src.y.
		float d_east = src_pos.x - geom.x;
		float d_north = geom.y - src_pos.y;
		float u = (d_east * shape.x + d_north * shape.y) * geom.z;
		float v = (-d_east * shape.y + d_north * shape.x) * geom.w;
		float d2 = u * u + v * v;
		if (d2 >= 1.0) {
			continue;
		}
		float d = sqrt(d2);
		float raw_w = 1.0 - smoothstep(shape.z, 1.0, d);
		if (raw_w <= 0.0001) {
			continue;
		}
		remain_uncov *= (1.0 - raw_w);
		float pw = raw_w * shape.w;
		sum_pw += pw;
		acc_alb += mtn_zone_albedo[i] * pw;
		acc_crev += mtn_zone_crevice[i] * pw;
		acc_scree += mtn_zone_scree[i] * pw;
		acc_arch += mtn_zone_arch[i] * pw;
		acc_env += mtn_zone_env[i] * pw;
	}

	if (sum_pw <= 0.00001) {
		return res;
	}

	float cover = clamp(1.0 - remain_uncov, 0.0, 1.0);
	float inv_w = 1.0 / sum_pw;
	vec4 b_alb = mix(mtn_def_albedo, acc_alb * inv_w, cover);
	vec4 b_crev = mix(mtn_def_crevice, acc_crev * inv_w, cover);
	vec4 b_scree = mix(mtn_def_scree, acc_scree * inv_w, cover);
	vec4 b_arch = mix(mtn_def_arch, acc_arch * inv_w, cover);
	vec4 b_env = mix(mtn_def_env, acc_env * inv_w, cover);

	res.base_albedo = b_alb.rgb;
	res.strata_strength = b_alb.a;
	res.crevice_albedo = b_crev.rgb;
	res.strata_dip = b_crev.a;
	res.scree_albedo = b_scree.rgb;
	res.water_streak = b_scree.a;
	res.arch_weights = b_arch;
	res.snow_shed_sin = b_env.x;
	res.treeline_m = b_env.y;
	res.krummholz_m = b_env.z;
	res.scree_boost = b_env.w;
	return res;
}

// Smooth triplanar blending weights without hard step() discontinuities.
vec3 smooth_triplanar_weights(vec3 n_w) {
	vec3 w = pow(max(abs(n_w) - 0.14, vec3(0.0)), vec3(3.5));
	w *= smoothstep(vec3(0.015), vec3(0.14), w);
	return w / max(w.x + w.y + w.z, 0.0001);
}

// Sample Texture2DArray triplanar rock detail + optional normal perturbation.
// Supports optional 2D UV rotation (for non-harmonic 37-deg near octave breaking grids).
void sample_triplanar_rock_arr(
	float layer, vec3 pos, vec3 dpx, vec3 dpy, vec3 w, vec3 n_base,
	float scale, bool do_normal, bool rotate_37, out vec4 det_out, out vec3 pert_out
) {
	det_out = vec4(0.0);
	pert_out = vec3(0.0);
	// Exact ~37 deg rotation matrix (cos 37 = 0.7986355, sin 37 = 0.6018150).
	const mat2 ROT37 = mat2(vec2(0.7986355, 0.6018150), vec2(-0.6018150, 0.7986355));
	const mat2 ROT37_T = mat2(vec2(0.7986355, -0.6018150), vec2(0.6018150, 0.7986355));

	if (w.x > 0.025) {
		vec2 uv = pos.zy * scale;
		vec2 du = dpx.zy * scale;
		vec2 dv = dpy.zy * scale;
		if (rotate_37) {
			uv = ROT37 * uv;
			du = ROT37 * du;
			dv = ROT37 * dv;
		}
		if (rock_atlas_enabled > 0.5) {
			det_out += textureGrad(rock_cliff_detail_arr, vec3(uv, layer), du, dv) * w.x;
		} else {
			det_out += textureGrad(rock_cliff_detail_tex, uv, du, dv) * w.x;
		}
		if (do_normal) {
			vec2 t = (rock_atlas_enabled > 0.5
				? textureGrad(rock_cliff_normal_arr, vec3(uv, layer), du, dv).rg
				: textureGrad(rock_cliff_normal_tex, uv, du, dv).rg) * 2.0 - 1.0;
			if (rotate_37) t = ROT37_T * t;
			pert_out += vec3(0.0, t.y, t.x) * w.x;
		}
	}
	if (w.y > 0.025) {
		vec2 uv = pos.xz * scale;
		vec2 du = dpx.xz * scale;
		vec2 dv = dpy.xz * scale;
		if (rotate_37) {
			uv = ROT37 * uv;
			du = ROT37 * du;
			dv = ROT37 * dv;
		}
		if (rock_atlas_enabled > 0.5) {
			det_out += textureGrad(rock_cliff_detail_arr, vec3(uv, layer), du, dv) * w.y;
		} else {
			det_out += textureGrad(rock_cliff_detail_tex, uv, du, dv) * w.y;
		}
		if (do_normal) {
			vec2 t = (rock_atlas_enabled > 0.5
				? textureGrad(rock_cliff_normal_arr, vec3(uv, layer), du, dv).rg
				: textureGrad(rock_cliff_normal_tex, uv, du, dv).rg) * 2.0 - 1.0;
			if (rotate_37) t = ROT37_T * t;
			pert_out += vec3(t.x, 0.0, t.y) * w.y;
		}
	}
	if (w.z > 0.025) {
		vec2 uv = pos.xy * scale;
		vec2 du = dpx.xy * scale;
		vec2 dv = dpy.xy * scale;
		if (rotate_37) {
			uv = ROT37 * uv;
			du = ROT37 * du;
			dv = ROT37 * dv;
		}
		if (rock_atlas_enabled > 0.5) {
			det_out += textureGrad(rock_cliff_detail_arr, vec3(uv, layer), du, dv) * w.z;
		} else {
			det_out += textureGrad(rock_cliff_detail_tex, uv, du, dv) * w.z;
		}
		if (do_normal) {
			vec2 t = (rock_atlas_enabled > 0.5
				? textureGrad(rock_cliff_normal_arr, vec3(uv, layer), du, dv).rg
				: textureGrad(rock_cliff_normal_tex, uv, du, dv).rg) * 2.0 - 1.0;
			if (rotate_37) t = ROT37_T * t;
			pert_out += vec3(t.x, t.y, 0.0) * w.z;
		}
	}
}

vec3 sample_triplanar_mega_normal(
	float layer, vec3 pos, vec3 dpx, vec3 dpy, vec3 w, vec3 n_base, float scale
) {
	vec3 pert = vec3(0.0);
	if (w.x > 0.04) {
		vec2 t = (rock_atlas_enabled > 0.5
			? textureGrad(rock_cliff_normal_arr, vec3(pos.zy * scale, layer), dpx.zy * scale, dpy.zy * scale).rg
			: textureGrad(rock_cliff_normal_tex, pos.zy * scale, dpx.zy * scale, dpy.zy * scale).rg) * 2.0 - 1.0;
		pert += vec3(0.0, t.y, t.x) * w.x;
	}
	if (w.y > 0.04) {
		vec2 t = (rock_atlas_enabled > 0.5
			? textureGrad(rock_cliff_normal_arr, vec3(pos.xz * scale, layer), dpx.xz * scale, dpy.xz * scale).rg
			: textureGrad(rock_cliff_normal_tex, pos.xz * scale, dpx.xz * scale, dpy.xz * scale).rg) * 2.0 - 1.0;
		pert += vec3(t.x, 0.0, t.y) * w.y;
	}
	if (w.z > 0.04) {
		vec2 t = (rock_atlas_enabled > 0.5
			? textureGrad(rock_cliff_normal_arr, vec3(pos.xy * scale, layer), dpx.xy * scale, dpy.xy * scale).rg
			: textureGrad(rock_cliff_normal_tex, pos.xy * scale, dpx.xy * scale, dpy.xy * scale).rg) * 2.0 - 1.0;
		pert += vec3(t.x, t.y, 0.0) * w.z;
	}
	return pert;
}

// Close-range (< 1,400 m) 3-step steep-cliff POM + 1-tap sun-offset height self-shadow
// on the dominant vertical cliff projection axis (off on Low quality; self-shadow folds
// into direct_sun so Ultra normal-roughness pre-pass drops it automatically).
void sample_close_cliff_pom(
	float layer, vec3 rock_pos, vec3 rpx, vec3 rpy, vec3 n_w, vec3 view_ws,
	float pom_fade, out vec4 close_det, out vec3 close_nrm, out float self_shadow
) {
	const float S_CLOSE = 1.0 / 12.0;
	bool use_zy = abs(n_w.x) >= abs(n_w.z);

	vec2 uv0 = (use_zy ? rock_pos.zy : rock_pos.xy) * S_CLOSE;
	vec2 du = (use_zy ? rpx.zy : rpx.xy) * S_CLOSE;
	vec2 dv = (use_zy ? rpy.zy : rpy.xy) * S_CLOSE;

	vec2 uv_use = uv0;
	self_shadow = 1.0;

	if (pom_fade > 0.01 && rock_pom_enabled > 0.5 && rock_atlas_enabled > 0.5) {
		// Unflipped ZY / XY projection: +u is always +Z (on ZY) or +X (on XY), +v is always +Y.
		vec3 t_u = use_zy ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0);
		vec3 t_v = vec3(0.0, 1.0, 0.0);
		float v_n = max(abs(dot(view_ws, n_w)), 0.34);
		vec2 p_dir = vec2(dot(view_ws, t_u), dot(view_ws, t_v)) / v_n;
		p_dir = clamp(p_dir, vec2(-1.6), vec2(1.6)) * (0.068 * pom_fade);

		// 3-step height-map parallax march against detail.g
		float layer_h = 1.0;
		float step_h = 1.0 / 3.0;
		vec2 delta_uv = p_dir * step_h;
		vec2 cur_uv = uv0;
		float h_map = textureLod(rock_cliff_detail_arr, vec3(cur_uv, layer), 0.0).g;
		for (int s = 0; s < 3; s++) {
			if (h_map < layer_h) {
				cur_uv -= delta_uv;
				layer_h -= step_h;
				h_map = textureLod(rock_cliff_detail_arr, vec3(cur_uv, layer), 0.0).g;
			}
		}
		uv_use = cur_uv;

		// 1-tap sun-offset height self-shadow along projected solar direction on the cliff wall.
		float sun_up = smoothstep(0.04, 0.22, atmo_sun.y);
		if (sun_up > 0.01) {
			vec2 sun_uv = vec2(dot(atmo_sun.xyz, t_u), dot(atmo_sun.xyz, t_v));
			float slen = max(length(sun_uv), 0.001);
			vec2 sun_step = (sun_uv / slen) * (0.042 * pom_fade);
			float h_sun = textureLod(rock_cliff_detail_arr, vec3(uv_use + sun_step, layer), 0.0).g;
			float occ = clamp((h_sun - h_map) * 2.9, 0.0, 0.68);
			self_shadow = 1.0 - occ * pom_fade * sun_up;
		}
	}

	if (rock_atlas_enabled > 0.5) {
		close_det = textureGrad(rock_cliff_detail_arr, vec3(uv_use, layer), du, dv);
		vec2 t = textureGrad(rock_cliff_normal_arr, vec3(uv_use, layer), du, dv).rg * 2.0 - 1.0;
		close_nrm = use_zy ? vec3(0.0, t.y, t.x) : vec3(t.x, t.y, 0.0);
	} else {
		close_det = textureGrad(rock_cliff_detail_tex, uv_use, du, dv);
		vec2 t = textureGrad(rock_cliff_normal_tex, uv_use, du, dv).rg * 2.0 - 1.0;
		close_nrm = use_zy ? vec3(0.0, t.y, t.x) : vec3(t.x, t.y, 0.0);
	}
}

// Shear-free down-slope chute-aligned scree sampling (V = elev_m runs strictly downhill
// on every talus cone in 360 deg, blended smoothly across X- and Z-facing slopes).
void sample_chute_scree(
	float slice, vec3 rock_pos, vec3 rpx, vec3 rpy, vec3 n_w,
	float scale, bool do_normal, out vec4 det_out, out vec3 pert_out
) {
	vec2 horiz = vec2(n_w.x * n_w.x, n_w.z * n_w.z);
	float hsum = horiz.x + horiz.y;
	float wx = hsum > 0.0001 ? horiz.x / hsum : 0.5;
	float wz = 1.0 - wx;
	const float V_STRETCH = 1.35;

	det_out = vec4(0.0);
	pert_out = vec3(0.0);

	if (wx > 0.04) {
		vec2 uvx = vec2(rock_pos.z, rock_pos.y * V_STRETCH) * scale;
		vec2 dux = vec2(rpx.z, rpx.y * V_STRETCH) * scale;
		vec2 dvx = vec2(rpy.z, rpy.y * V_STRETCH) * scale;
		if (rock_atlas_enabled > 0.5) {
			det_out += textureGrad(rock_scree_detail_arr, vec3(uvx, slice), dux, dvx) * wx;
		} else {
			det_out += textureGrad(rock_scree_detail_tex, uvx, dux, dvx) * wx;
		}
		if (do_normal) {
			vec2 t = (rock_atlas_enabled > 0.5
				? textureGrad(rock_scree_normal_arr, vec3(uvx, slice), dux, dvx).rg
				: textureGrad(rock_scree_normal_tex, uvx, dux, dvx).rg) * 2.0 - 1.0;
			pert_out += vec3(0.0, t.y, t.x) * wx;
		}
	}
	if (wz > 0.04) {
		vec2 uvz = vec2(rock_pos.x, rock_pos.y * V_STRETCH) * scale;
		vec2 duz = vec2(rpx.x, rpx.y * V_STRETCH) * scale;
		vec2 dvz = vec2(rpy.x, rpy.y * V_STRETCH) * scale;
		if (rock_atlas_enabled > 0.5) {
			det_out += textureGrad(rock_scree_detail_arr, vec3(uvz, slice), duz, dvz) * wz;
		} else {
			det_out += textureGrad(rock_scree_detail_tex, uvz, duz, dvz) * wz;
		}
		if (do_normal) {
			vec2 t = (rock_atlas_enabled > 0.5
				? textureGrad(rock_scree_normal_arr, vec3(uvz, slice), duz, dvz).rg
				: textureGrad(rock_scree_normal_tex, uvz, duz, dvz).rg) * 2.0 - 1.0;
			pert_out += vec3(t.x, t.y, 0.0) * wz;
		}
	}
}

void apply_terrain_rock_and_cliffs(
	vec3 n_w, vec3 up_w, vec2 rock_xz, float p_elev_m,
	vec3 dndx, vec3 dndy, vec3 rpx, vec3 rpy,
	vec2 p_source_pos, vec3 p_world_pos, vec3 p_cam_pos,
	vec3 p_photo, float p_water, float p_canopy_edge,
	vec4 p_mtn_vtx, mat4 p_view_mat,
	vec4 p_weather_fresh, float p_ragged_base_m,
	inout vec3 io_albedo, inout vec3 io_normal_vs,
	inout float io_rock_roughness, inout float io_rock_rough_w,
	inout float io_ao, inout float io_sun_occ,
	out float out_rock_mask, out float out_scree_mask,
	out float out_snow_mask, out float out_veg_green,
	out float out_forest_mask, out float out_snow_handled,
	out float out_impermeable_rock, out float out_wet_streak
) {
	out_rock_mask = 0.0;
	out_scree_mask = 0.0;
	out_snow_mask = 0.0;
	out_veg_green = 0.0;
	out_forest_mask = p_canopy_edge;
	out_snow_handled = 0.0;
	out_impermeable_rock = 0.0;
	out_wet_streak = 0.0;

	float slope_cos = clamp(dot(n_w, up_w), 0.0, 1.0);
	float raw_sin_slope = sqrt(max(0.0, 1.0 - slope_cos * slope_cos));

	// Shared vertex COLOR contract with Spec 0166 (mountain-geo):
	// a < 0.5 -> r = preserved true steepness, g = ridge convexity [0..1], b = cirque sky-AO.
	bool has_mtn_vtx = p_mtn_vtx.a < 0.5;
	float effective_sin_slope = has_mtn_vtx ? max(raw_sin_slope, p_mtn_vtx.r) : raw_sin_slope;
	float mountain_sky_ao = has_mtn_vtx ? clamp(p_mtn_vtx.b, 0.25, 1.0) : 1.0;

	// Fast scalar early-out for flat lowlands below alpine elevations & outside coastal cliffs.
	float slope_gate = coastal_cliff_count > 0 ? 0.11 : 0.22;
	if (p_water >= 0.5 || (effective_sin_slope < slope_gate && p_elev_m < 900.0)) {
		return;
	}

	float cam_dist = length(p_world_pos - p_cam_pos);
	vec3 rock_pos = vec3(rock_xz.x, p_elev_m, rock_xz.y);
	float rock_fp = sqrt(max(dot(rpx, rpx), dot(rpy, rpy)));

	// Regional lithology lookup (10 verified European & High Atlas ranges + Alpine fallback).
	MountainLithologySample lith = eval_mountain_lithology(p_source_pos);

	// Screen-space curvature fallback when Spec 0166 vertex convexity is absent.
	float curv_raw = dot(dndx, rpx) / max(dot(rpx, rpx), 1e-3)
		+ dot(dndy, rpy) / max(dot(rpy, rpy), 1e-3);
	float screen_curv = clamp(curv_raw * 80.0, -1.0, 1.0)
		* (1.0 - smoothstep(4500.0, 13000.0, cam_dist));
	float ridge_convexity = has_mtn_vtx ? (p_mtn_vtx.g * 2.0 - 1.0) : screen_curv;

	// Perceptual sRGB metrics of the clean underlying orthophoto.
	vec3 p_srgb = sqrt(max(p_photo, vec3(0.0)));
	float p_luma = dot(p_srgb, vec3(0.299, 0.587, 0.114));
	float p_max = max(p_srgb.r, max(p_srgb.g, p_srgb.b));
	float p_min = min(p_srgb.r, min(p_srgb.g, p_srgb.b));
	float p_sat = (p_max - p_min) / max(p_max, 0.001);
	float true_green = p_srgb.g - max(p_srgb.r, p_srgb.b);
	out_veg_green = smoothstep(0.006, 0.032, true_green);

	// Query OSM forest canopy if not already populated (e.g. below 450 m AGL),
	// then suppress green forest above the regional treeline + krummholz ceiling and on cliffs.
	float raw_forest = p_canopy_edge;
	if (canopy_enabled > 0.5 && raw_forest < 0.7) {
		if (forest_page_visible != 0) {
			vec2 fm = (p_source_pos + forest_page_origin) * vec2(1.0, -1.0) / 16000.0;
			vec2 pg = floor(fm);
			if (all(lessThanEqual(abs(pg - forest_page_center), vec2(1.0)))) {
				vec2 sl = mod(pg, vec2(3.0));
				int ly = int(sl.x + sl.y * 3.0);
				if ((forest_page_visible & (1 << ly)) != 0) {
					float f_cov = textureLod(forest_pages, vec3(fract(fm), float(ly)), 0.0).r;
					raw_forest = max(raw_forest, smoothstep(0.20, 0.75, f_cov));
				}
			}
		}
		if (raw_forest < 0.25) {
			vec4 c_far = sample_canopy_lod(p_source_pos);
			raw_forest = max(raw_forest, smoothstep(0.08, 0.55, c_far.r));
		}
	}

	float treeline_sup = 1.0 - smoothstep(lith.treeline_m - 40.0, lith.treeline_m + lith.krummholz_m, p_elev_m);
	float slope_forest_sup = 1.0 - smoothstep(0.50, 0.66, effective_sin_slope); // 30..41 deg
	float eff_forest_mask = raw_forest * treeline_sup * slope_forest_sup;
	out_forest_mask = eff_forest_mask;

	// Above regional treeline, undo coarse forest_pages / canopy.png.bin green paint so
	// krummholz transitions naturally to ochre-olive alpine turf & bare rock.
	float above_treeline_w = smoothstep(lith.treeline_m - 30.0, lith.treeline_m + lith.krummholz_m + 60.0, p_elev_m);
	float krumm_band = smoothstep(lith.treeline_m - 80.0, lith.treeline_m + 40.0, p_elev_m)
		* (1.0 - smoothstep(lith.treeline_m + lith.krummholz_m * 0.65, lith.treeline_m + lith.krummholz_m + 100.0, p_elev_m));
	float sub_tree_zone = 1.0 - smoothstep(lith.treeline_m - 60.0, lith.treeline_m + 90.0, p_elev_m);
	float sub_tree_wooded = sub_tree_zone * clamp(max(out_veg_green, smoothstep(0.06, 0.38, raw_forest)), 0.0, 1.0);
	float undo_slope_w = smoothstep(mix(0.52, 0.66, sub_tree_wooded), mix(0.68, 0.78, sub_tree_wooded), effective_sin_slope);
	if (p_canopy_edge > 0.02 && (above_treeline_w > 0.02 || undo_slope_w > 0.02)) {
		float undo_forest = clamp(max(above_treeline_w, undo_slope_w) * p_canopy_edge, 0.0, 1.0);
		// Warm russet-olive alpine tundra / heather turf above krummholz (authentic Tatras/Scotland/Alps).
		float photo_l = max(dot(p_photo, vec3(0.2126, 0.7152, 0.0722)), 0.015);
		vec3 alpine_turf = mix(p_photo, vec3(photo_l) * vec3(1.12, 1.04, 0.70), 0.35);
		vec3 krumm_olive = vec3(photo_l) * vec3(0.46, 0.58, 0.28);
		vec3 undo_target = mix(alpine_turf, krumm_olive, krumm_band * 0.65 * (1.0 - smoothstep(0.48, 0.66, effective_sin_slope)));
		io_albedo = mix(io_albedo, undo_target, undo_forest);
		io_sun_occ = mix(io_sun_occ, 1.0, undo_forest * 0.85);
	}

	// Sentinel-2 glacier / permanent snowfield detection (bright neutral pixels above high alpine snowline).
	float snow_photo = smoothstep(0.64, 0.80, p_luma)
		* (1.0 - smoothstep(0.13, 0.24, p_sat))
		* smoothstep(1450.0, 2250.0, p_elev_m);

	// Bare ortho cue (used only for lower sub-alpine outcrops; steep cliffs bypass green/sat blocking!).
	float sat_cap = mix(0.36, 0.48, smoothstep(600.0, 1800.0, p_elev_m));
	float ortho_bare = (1.0 - out_veg_green)
		* (1.0 - smoothstep(sat_cap - 0.14, sat_cap, p_sat))
		* (1.0 - snow_photo * 0.95);

	// De-smeared & de-greened bedrock/cliff mask (#9 B.1):
	// Steep bare mountain faces (> 30..42 deg) ALWAYS become bare lithology rock (bypassing nadir
	// Sentinel-2 green/sat dropouts), while vegetated sub-treeline wooded foothills stay lush green
	// up to ~41..53 deg so bare rock never leaks across lower forested spurs (leaving bare sub-treeline
	// fjord & canyon walls like Trollveggen and Gavarnie 100% crisp exposed rock).
	float water_suppress = 1.0 - smoothstep(0.05, 0.35, p_water);
	float steep_relief_elev = smoothstep(max(240.0, lith.treeline_m - 750.0), max(520.0, lith.treeline_m - 120.0), p_elev_m);
	float steep_bypass_veg = smoothstep(0.50, 0.65, effective_sin_slope); // 30..41 deg bypasses greenBlock
	float non_green_meadow = 1.0 - out_veg_green * (1.0 - steep_bypass_veg);
	float steep_lo = mix(0.49, 0.66, sub_tree_wooded); // 29 deg bare/alpine -> 41 deg wooded foothill
	float steep_hi = mix(0.66, 0.80, sub_tree_wooded); // 41 deg bare/alpine -> 53 deg wooded foothill
	float steep_rock = smoothstep(steep_lo, steep_hi, effective_sin_slope)
		* mix(0.35 + 0.65 * ortho_bare, 1.0, steep_relief_elev);
	float sheer_cliff = smoothstep(mix(0.61, 0.71, sub_tree_wooded), mix(0.75, 0.82, sub_tree_wooded), effective_sin_slope);
	float above_tree_rock = smoothstep(lith.treeline_m + lith.krummholz_m * 0.40, lith.treeline_m + lith.krummholz_m + 380.0, p_elev_m)
		* smoothstep(0.34, 0.54, effective_sin_slope + max(ridge_convexity, 0.0) * 0.10)
		* non_green_meadow;
	float bare_outcrop = smoothstep(mix(0.37, 0.56, sub_tree_wooded), mix(0.55, 0.70, sub_tree_wooded),
		effective_sin_slope + max(ridge_convexity, 0.0) * 0.08)
		* ortho_bare * smoothstep(380.0, 1050.0, p_elev_m) * (1.0 - sub_tree_wooded * 0.85);

	// Keep closed sub-alpine forest intact below treeline on non-cliff slopes (< 44 deg).
	float closed_subalpine_forest = raw_forest * (1.0 - smoothstep(lith.treeline_m - 60.0, lith.treeline_m + 140.0, p_elev_m));
	float forest_keep = mix(1.0 - max(eff_forest_mask, closed_subalpine_forest) * 0.94, 1.0,
		max(sheer_cliff, smoothstep(mix(0.60, 0.70, sub_tree_wooded), mix(0.73, 0.81, sub_tree_wooded), effective_sin_slope)));
	float non_snow_rock = max(max(steep_rock, sheer_cliff), max(above_tree_rock, bare_outcrop));

	// Prominent cliff-base scree / talus aprons (26-38 deg concave foot slopes below steep rock):
	// respect green alpine pastures and sub-alpine forest below treeline so talus cones form
	// cleanly below cliffs without painting pale halos across wooded foreground ridges.
	float scree_elev_gate = smoothstep(max(300.0, lith.treeline_m - 220.0), max(560.0, lith.treeline_m + 220.0), p_elev_m);
	float scree_slope = smoothstep(0.42, 0.51, effective_sin_slope)
		* (1.0 - smoothstep(0.59, 0.70, effective_sin_slope));
	float high_basin_scree = smoothstep(0.31, 0.44, effective_sin_slope)
		* (1.0 - smoothstep(0.57, 0.68, effective_sin_slope))
		* smoothstep(lith.treeline_m + 220.0, lith.treeline_m + 580.0, p_elev_m) * 0.75;
	float scree_veg_keep = 1.0 - out_veg_green * (1.0 - smoothstep(0.52, 0.64, effective_sin_slope)) * 0.92;
	float scree_forest_keep = 1.0 - clamp(max(eff_forest_mask, closed_subalpine_forest) * 1.10, 0.0, 1.0);
	float scree_sub_tree_keep = 1.0 - sub_tree_wooded * 0.94 * (1.0 - smoothstep(0.58, 0.70, effective_sin_slope));
	float scree_conc = 0.66 + 0.54 * smoothstep(0.24, -0.45, ridge_convexity);
	float scree_raw = max(scree_slope, high_basin_scree) * scree_conc * lith.scree_boost * scree_elev_gate
		* scree_veg_keep * scree_forest_keep * scree_sub_tree_keep * water_suppress;

	// Unified seasonal + fresh snow evaluation (distance-invariant steep-face shedding,
	// N-vs-S aspect +/-250 m offset, concave couloir & ledge retention, zero Nyquist sparkle).
	// In Iron Skies, Z = -North -> north-facing slope has n_w.z < 0 -> -n_w.z > 0 -> +250 m lowers snowline.
	float aspect_offset_m = clamp(-n_w.z, -1.0, 1.0) * 260.0 * smoothstep(0.14, 0.52, effective_sin_slope);
	float couloir_offset_m = clamp(-ridge_convexity, -0.5, 1.0) * 210.0;
	// Use exact pre-curvature orthometric elevation p_elev_m so flat-mode curvature drop past 18.5 km
	// never melts distant Alpine summit snowcaps.
	float seasonal_old = old_snow(p_elev_m, p_ragged_base_m + aspect_offset_m + couloir_offset_m);
	float fresh_snow = p_weather_fresh.z;
	float raw_wx_snow = max(fresh_snow, seasonal_old);

	float macro_fade = (1.0 - smoothstep(28.0, 145.0, rock_fp))
		* (1.0 - smoothstep(38000.0, 74000.0, cam_dist));
	float mega_nrm_fade = smoothstep(7000.0, 15000.0, cam_dist)
		* (1.0 - smoothstep(50000.0, 78000.0, cam_dist))
		* (1.0 - smoothstep(80.0, 340.0, rock_fp));

	float any_surface = max(max(non_snow_rock, scree_raw), max(snow_photo, raw_wx_snow));

	if ((rock_atlas_enabled > 0.5 || rock_textures_enabled > 0.5) && max(macro_fade, mega_nrm_fade) > 0.004 && any_surface > 0.004) {
		// Select primary rock archetype from regional lithology weights.
		int arch0 = 0;
		float best_a = lith.arch_weights.x;
		if (lith.arch_weights.y > best_a) { arch0 = 1; best_a = lith.arch_weights.y; }
		if (lith.arch_weights.z > best_a) { arch0 = 2; best_a = lith.arch_weights.z; }
		if (lith.arch_weights.w > best_a) { arch0 = 3; best_a = lith.arch_weights.w; }
		bool is_granite = arch0 == 0;
		float layer0 = float(arch0);
		// On crystalline granite (High Tatras / Western Alps), drive the macro 240 m skeleton from
		// steep dihedral vertical buttress ribs (layer 2) so mid-distance walls read as sharp vertical
		// granite spires & deep couloir clefts rather than uniform isotropic mottling, while keeping
		// angular diagonal granite cleavage (layer 0) at near/close scales.
		float layer_macro = is_granite ? 2.0 : layer0;
		// For stratified limestone (arch 1), use granite angular fracture layer (0) for the
		// 37-deg rotated near octave so horizontal macro bedding stays authentic without brickwork.
		float layer_near = arch0 == 1 ? 0.0 : layer0;
		float scree_slice = (lith.arch_weights.y > 0.45 || lith.strata_strength > 0.45) ? 1.0 : 0.0;

		vec3 tri_w = smooth_triplanar_weights(n_w);

		// Low-frequency non-periodic domain warp (breaks tiling repetition across multi-km faces).
		float warp_a = value_noise(rock_xz * 0.0017 + vec2(3.1, 17.4)) - 0.5;
		float warp_b = value_noise(rock_xz * 0.0047 + vec2(41.2, 9.7)) - 0.5;
		float vert_warp_damp = 1.0 - lith.strata_strength * 0.60;
		vec3 rock_pos_w = rock_pos + vec3(
			warp_a * 36.0 + warp_b * 14.0,
			(warp_a * 16.0 + warp_b * 6.0) * vert_warp_damp,
			warp_b * 36.0 - warp_a * 14.0);

		// 4-scale triplanar fades:
		//   12 m close (< 1.8 km, POM < 1.4 km), 48-60 m near rotated 37 deg (normals gated < 2.0 km!),
		//   220-250 m macro, 880 m mega (8..75 km).
		float near_fade = (1.0 - smoothstep(2.0, 12.0, rock_fp))
			* (1.0 - smoothstep(4800.0, 11500.0, cam_dist));
		float near_nrm_fade = near_fade * (1.0 - smoothstep(1300.0, 2000.0, cam_dist));
		float close_fade = (1.0 - smoothstep(0.45, 2.4, rock_fp))
			* (1.0 - smoothstep(1050.0, 1800.0, cam_dist));
		float pom_fade = (1.0 - smoothstep(820.0, 1400.0, cam_dist))
			* smoothstep(0.42, 0.68, effective_sin_slope);

		float s_macro = is_granite ? (1.0 / 260.0) : (1.0 / 220.0);
		float s_near = is_granite ? (1.0 / 62.0) : (1.0 / 48.0);
		const float S_MEGA = 1.0 / 880.0;

		vec4 det;
		vec3 n_pert_macro;
		sample_triplanar_rock_arr(layer_macro, rock_pos_w, rpx, rpy, tri_w, n_w, s_macro,
			true, false, det, n_pert_macro);

		vec3 n_pert_near = vec3(0.0);
		if (near_fade > 0.01) {
			vec4 det_n;
			bool do_near_nrm = near_nrm_fade > 0.01;
			sample_triplanar_rock_arr(layer_near, rock_pos_w + vec3(137.0, 29.0, 83.0),
				rpx, rpy, tri_w, n_w, s_near, do_near_nrm, true, det_n, n_pert_near);
			// On granite, keep the bold macro vertical buttress/dihedral structure dominant at
			// panoramic distances (softening isotropic mid-scale pebbliness) while blending
			// full angular cleavage detail up close.
			float near_alb_w = is_granite ? mix(0.22, 0.45, close_fade) : 0.48;
			det = vec4(
				mix(det.rgb, mix(det.rgb, det_n.rgb, near_alb_w), near_fade),
				mix(det.a, max(det.a, det_n.a * 0.55), near_fade * 0.35));
		}

		// Lithology-driven strata: strictly 0.0 on Tatras / Norway / Western Alps granite!
		float strata_tone = 1.0;
		vec3 strata_tint = vec3(1.0);
		float strata_shelf = 0.5;
		float strata_bevel = 0.0;
		if (lith.strata_strength > 0.02) {
			float v_fp = max(abs(rpx.y), abs(rpy.y));
			float fold_s = value_noise(rock_xz * 0.0008 + vec2(11.3, 29.1)) - 0.5;
			float fold_m = value_noise(rock_xz * 0.0029 + vec2(53.7, 17.9)) - 0.5;
			float dip_off = lith.strata_dip * (rock_xz.x * 0.78 - rock_xz.y * 0.62);
			float sy = p_elev_m + dip_off + fold_s * 95.0 + fold_m * 32.0;
			float s_vis = lith.strata_strength * (0.45 + 0.55 * (fold_m + 0.5))
				* (1.0 - smoothstep(22000.0, 48000.0, cam_dist));
			// Non-harmonic band-limited geological beds (113 m + 39 m + 14.5 m; zero 26 m waffle!)
			float b1 = sin(sy * (6.283185 / 113.0) + 0.4) * (1.0 - smoothstep(16.0, 56.0, v_fp));
			float b2 = sin(sy * (6.283185 / 39.0) + 1.9 + fold_s * 2.5) * (1.0 - smoothstep(5.5, 19.0, v_fp));
			float b3 = sin(sy * (6.283185 / 14.5) + 3.1) * (1.0 - smoothstep(2.0, 7.5, v_fp));
			strata_shelf = 0.5 + 0.5 * (0.55 * b1 + 0.45 * b2);
			strata_tone = 1.0 + (0.095 * b1 + 0.075 * b2 + 0.040 * b3) * s_vis;
			strata_tint = mix(vec3(0.94, 0.96, 1.01), vec3(1.06, 1.02, 0.94),
				clamp(0.5 + 0.5 * b1 * s_vis, 0.0, 1.0));
			strata_bevel = (cos(sy * (6.283185 / 39.0) + 1.9 + fold_s * 2.5) * (1.0 - smoothstep(5.5, 19.0, v_fp))
				+ 0.45 * cos(sy * (6.283185 / 14.5) + 3.1) * (1.0 - smoothstep(2.0, 7.5, v_fp)))
				* (0.20 * s_vis);
		}

		// Distance-invariant steep-face snow shedding + couloir/ledge snow retention!
		// Band-limit snow-edge breakup noise by rock_fp so zero Nyquist sparkle occurs at 5-10 km.
		float sn_lo_w = 1.0 - smoothstep(8.0, 24.0, rock_fp);
		float sn_hi_w = 1.0 - smoothstep(1.5, 4.8, rock_fp);
		float sn_n = 0.5
			+ (value_noise(rock_xz * 0.019 + vec2(7.3, 19.1)) - 0.5) * 0.65 * sn_lo_w
			+ (value_noise(rock_xz * 0.075 + vec2(23.1, 5.7)) - 0.5) * 0.35 * sn_hi_w;

		float ledge_bonus = ((det.g - 0.50) * 0.20 + (strata_shelf - 0.5) * 0.14 * lith.strata_strength
			+ clamp(-ridge_convexity, -0.35, 0.45) * 0.16) * smoothstep(0.32, 0.52, effective_sin_slope);
		// Shed cleanly off faces steeper than regional snow_shed_sin (~44-48 deg) out to 40+ km!
		float shed_lo = lith.snow_shed_sin - 0.16;
		float shed_hi = lith.snow_shed_sin + 0.04;
		float snow_slope_keep = 1.0 - smoothstep(shed_lo, shed_hi, effective_sin_slope - clamp(ledge_bonus, -0.10, 0.22));

		float photo_snow_kept = snow_photo * snow_slope_keep;
		float photo_snow_shed = snow_photo * (1.0 - snow_slope_keep);

		float wx_snow_edge = smoothstep(0.18, 0.72, sn_n + raw_wx_snow * 0.55);
		float wx_snow_kept = clamp(raw_wx_snow * snow_slope_keep * wx_snow_edge
			* water_suppress * (1.0 - eff_forest_mask * 0.82), 0.0, 1.0);

		// Authentic lingering early-summer snow tongues tucked strictly inside deep shaded concave
		// BARE-ROCK high-alpine couloirs on crystalline granite ranges (e.g. June High Tatras
		// >= treeline + 500 m, > 2,050 m; Western Alps >= 2,480 m), broken up along rock ribs and
		// NEVER frosting sunlit peaks, convex ridges, or green alpine meadows!
		if (is_granite && p_elev_m > max(2020.0, lith.treeline_m + 480.0)) {
			float c_elev = smoothstep(500.0, 720.0, p_elev_m - lith.treeline_m)
				* smoothstep(2050.0, 2240.0, p_elev_m);
			float c_season = 1.0 - smoothstep(860.0, 1220.0, ground_weather_levels.y - p_elev_m);
			float c_concave = smoothstep(-0.18, -0.40, ridge_convexity);
			float c_shelter = max(
				smoothstep(0.92, 0.72, mountain_sky_ao),
				smoothstep(-0.18, 0.28, -n_w.z) * 0.75);
			float c_slope = smoothstep(0.20, 0.34, effective_sin_slope)
				* (1.0 - smoothstep(0.65, 0.75, effective_sin_slope));
			float c_rock_only = (1.0 - out_veg_green) * (1.0 - eff_forest_mask)
				* smoothstep(0.22, 0.52, non_snow_rock);
			float c_pot = c_elev * c_season * c_concave * (0.35 + 0.65 * c_shelter) * c_slope * c_rock_only;
			// Break snowfields cleanly around protruding granite ribs & ledges for narrow organic ribbons.
			float c_edge = (sn_n - 0.5) * 0.30 + (0.45 - det.g) * 0.48 + (0.50 - det.b) * 0.22;
			float couloir_ribbon = smoothstep(0.36, 0.54, c_pot + c_edge * smoothstep(0.06, 0.26, c_pot))
				* water_suppress * 0.90;
			wx_snow_kept = max(wx_snow_kept, couloir_ribbon);
		}

		float combined_snow = max(photo_snow_kept, wx_snow_kept);
		out_snow_mask = combined_snow;
		out_snow_handled = 1.0;

		float raw_rock = max(non_snow_rock * (1.0 - combined_snow), photo_snow_shed);
		out_rock_mask = clamp(raw_rock * forest_keep * water_suppress, 0.0, 1.0);
		out_scree_mask = clamp(scree_raw * (1.0 - combined_snow) * (1.0 - out_rock_mask), 0.0, 1.0);

		// Organic fractured transition borders between rock, scree, and alpine turf.
		float edge_jit = (det.g - 0.5) * 0.22 * macro_fade;
		float rock_w = smoothstep(0.03, 0.94, out_rock_mask + edge_jit * smoothstep(0.0, 0.35, out_rock_mask));
		float scree_w = smoothstep(0.05, 0.88, out_scree_mask - edge_jit * 0.65 * smoothstep(0.0, 0.35, out_scree_mask));
		scree_w *= (1.0 - rock_w);

		vec3 rock_nrm_pert = vec3(0.0);

		// 1) Exposed regional bedrock / cliff faces
		if (rock_w > 0.005) {
			// Close-range (< 1.8 km) 12 m detail + 3-step steep-cliff POM & 1-tap sun self-shadow.
			vec3 n_pert_close = vec3(0.0);
			if (close_fade > 0.01 && rock_w > 0.12) {
				vec4 c_det;
				float pom_shadow = 1.0;
				vec3 view_ws = normalize(p_cam_pos - p_world_pos);
				sample_close_cliff_pom(layer0, rock_pos_w, rpx, rpy, n_w, view_ws,
					pom_fade * rock_w, c_det, n_pert_close, pom_shadow);
				det = vec4(
					mix(det.rgb, 0.56 * det.rgb + 0.44 * c_det.rgb, close_fade * 0.85),
					max(det.a, c_det.a * close_fade * 0.70));
				io_sun_occ *= mix(1.0, pom_shadow, rock_w);
			}

			// Regional lithology base color modulated by low-freq macro patch & sanitized ortho luma.
			float macro_patch = 0.86 + 0.28 * value_noise(rock_xz * 0.0019 + vec2(p_elev_m * 0.0011, 5.1));
			float p_lin_luma = dot(p_photo, vec3(0.2126, 0.7152, 0.0722));
			float lith_lum = max(dot(lith.base_albedo, vec3(0.2126, 0.7152, 0.0722)), 0.02);
			float ortho_macro_mod = clamp(sqrt(max(p_lin_luma, 0.022) / lith_lum), 0.78, 1.24);

			// Only allow clean bare non-green, non-snow, moderate-slope ortho to subtly tint rock;
			// steep sheer cliffs & snow-shed faces use pure lithology (bleed_strength >= 0.88!).
			float clean_ortho_hue = (1.0 - out_veg_green) * (1.0 - snow_photo)
				* smoothstep(0.035, 0.15, p_lin_luma)
				* (1.0 - smoothstep(0.42, 0.66, effective_sin_slope));
			vec3 rock_base = lith.base_albedo * mix(1.0, ortho_macro_mod, 0.55) * macro_patch;
			rock_base = mix(rock_base, mix(rock_base, p_photo, 0.32), clean_ortho_hue);

			float dist_soft = 1.0 - smoothstep(14000.0, 42000.0, cam_dist);
			float detail_str = macro_fade * (0.58 + 0.22 * dist_soft + 0.20 * near_fade);
			float alb_mod = mix(1.0, clamp(det.r * (is_granite ? 2.12 : 2.04),
				is_granite ? 0.24 : 0.28, is_granite ? 1.74 : 1.66), detail_str);

			// Deep crevices & concave couloirs blend cleanly into regional crevice/shadow bedrock color.
			// On crystalline granite, carve bolder ridge-vs-couloir architectural contrast using
			// Spec 0166 ridge_convexity and mountain_sky_ao.
			float cavity_factor = mix(1.0, det.b, detail_str);
			float conc_darken = smoothstep(0.10, -0.45, ridge_convexity) * (is_granite ? 0.56 : 0.36);
			float crev_blend = clamp((1.0 - cavity_factor) * (is_granite ? 0.96 : 0.86) + conc_darken, 0.0, 0.95);
			vec3 cliff_col = mix(rock_base * alb_mod, lith.crevice_albedo * (0.72 + 0.52 * det.r), crev_blend);

			// Apply lithology-driven strata variation (exact 1.0 on granite/gneiss!).
			cliff_col *= strata_tone * strata_tint;

			// Sharp weathered ridge/facet catch-light on convex arêtes and sunlit rock ribs.
			float ridge_hi = smoothstep(-0.02, 0.58, ridge_convexity);
			float weather_hi = smoothstep(0.56, 0.90, det.g) * (0.42 + 0.58 * ridge_hi) * detail_str;
			float rib_edge = is_granite ? (ridge_hi * 0.20 * macro_fade) : 0.0;
			cliff_col = mix(cliff_col, cliff_col * vec3(1.25, 1.23, 1.21) + vec3(0.010),
				clamp(weather_hi * (is_granite ? 0.46 : 0.38) + rib_edge, 0.0, 0.65));

			// Vertical dark water/algae runoff streaks (strong in Norway, Scotland, Dolomites, Tatras clefts!).
			float streak_macro = 0.50 + 0.50 * value_noise(rock_xz * 0.0055 + vec2(13.7, 3.3));
			float streak_w = clamp(det.a * lith.water_streak * streak_macro * 1.65
				* smoothstep(0.45, 0.72, effective_sin_slope) * macro_fade, 0.0, 0.86);
			cliff_col *= mix(vec3(1.0), vec3(0.24, 0.26, 0.30), streak_w);
			out_wet_streak = max(out_wet_streak, streak_w);

			// Cirque / gully sky-AO contrast from Spec 0166 vertex channel (or neutral 1.0).
			float sky_ao_eff = mix(is_granite ? 0.48 : 0.62, 1.0, mountain_sky_ao);
			cliff_col *= mix(1.0, sky_ao_eff, is_granite ? 0.52 : 0.38);
			io_ao = min(io_ao, mix(is_granite ? 0.44 : 0.52, 1.0, mountain_sky_ao * (0.45 + 0.55 * cavity_factor)));

			io_albedo = mix(io_albedo, cliff_col, rock_w * macro_fade);
			float dry_rock_rough = clamp(mix(0.95, 0.80, det.b * 0.65 + det.g * 0.25) - streak_w * 0.08, 0.74, 0.97);
			io_rock_roughness = mix(io_rock_roughness, dry_rock_rough, rock_w * macro_fade);
			io_rock_rough_w = max(io_rock_rough_w, rock_w * macro_fade);
			out_impermeable_rock = max(out_impermeable_rock, rock_w * 0.92);

			// 4-scale triplanar normals (near/close gated < 2.0 km for Ultra pre-pass budget).
			vec3 n_pert = n_pert_macro * ((is_granite ? 1.32 : 1.02) * macro_fade)
				+ n_pert_near * (0.90 * near_nrm_fade)
				+ n_pert_close * (0.76 * close_fade);
			if (mega_nrm_fade > 0.01) {
				n_pert += sample_triplanar_mega_normal(layer_macro,
					rock_pos_w + vec3(419.0, 173.0, 293.0), rpx, rpy, tri_w, n_w, S_MEGA)
					* (0.72 * mega_nrm_fade);
			}
			n_pert.y += strata_bevel * effective_sin_slope * 1.20;
			rock_nrm_pert += n_pert * rock_w;
		}

		// 2) Prominent cliff-base scree / talus aprons (slope-chute aligned, brighter lithology talus).
		if (scree_w > 0.005 && macro_fade > 0.01) {
			const float SC_MACRO = 1.0 / 150.0;
			const float SC_NEAR = 1.0 / 28.0;
			float sc_near_fade = (1.0 - smoothstep(1.2, 8.0, rock_fp))
				* (1.0 - smoothstep(2600.0, 7500.0, cam_dist));
			float sc_nrm_fade = sc_near_fade * (1.0 - smoothstep(1200.0, 2000.0, cam_dist));

			vec4 sc;
			vec3 sc_nrm_macro;
			sample_chute_scree(scree_slice, rock_pos, rpx, rpy, n_w, SC_MACRO, true, sc, sc_nrm_macro);
			vec3 sc_nrm = sc_nrm_macro * (0.58 * macro_fade);
			if (sc_near_fade > 0.01) {
				vec4 sc_n;
				vec3 sc_nn;
				sample_chute_scree(scree_slice, rock_pos + vec3(71.0, 19.0, 113.0), rpx, rpy, n_w,
					SC_NEAR, sc_nrm_fade > 0.01, sc_n, sc_nn);
				sc = mix(sc, 0.50 * sc + 0.50 * sc_n, sc_near_fade);
				sc_nrm += sc_nn * (0.65 * sc_nrm_fade);
			}

			float sc_str = macro_fade * (0.65 + 0.35 * sc_near_fade);
			float sc_macro_patch = 0.90 + 0.20 * value_noise(rock_xz * 0.0032 + vec2(9.1, 27.3));
			vec3 sc_base = lith.scree_albedo * sc_macro_patch;
			float sc_mod = mix(1.0, clamp(sc.r * 1.88, 0.42, 1.50), sc_str);
			float sc_ao = mix(1.0, 0.56 + 0.44 * sc.b, sc_str)
				* (1.0 - 0.14 * smoothstep(0.0, -0.50, ridge_convexity) * macro_fade);
			vec3 scree_col = sc_base * sc_mod * sc_ao;

			io_albedo = mix(io_albedo, scree_col, scree_w * macro_fade);
			io_rock_roughness = mix(io_rock_roughness, mix(0.88, 0.96, 1.0 - sc.b), scree_w * macro_fade);
			io_rock_rough_w = max(io_rock_rough_w, scree_w * macro_fade);
			out_impermeable_rock = max(out_impermeable_rock, scree_w * 0.45);
			rock_nrm_pert += sc_nrm * scree_w;
		}

		// 3) Unified alpine snow on ledges, couloirs, and gentle high bowls (never overwrites sheer walls!).
		if (wx_snow_kept > 0.002) {
			float s_grain = (det.g - 0.5) * 0.08 * near_fade;
			vec3 snow_albedo = vec3(0.76, 0.80, 0.86) * (0.91 + 0.12 * sn_n + s_grain);
			io_albedo = mix(io_albedo, snow_albedo, wx_snow_kept);
			io_rock_roughness = mix(io_rock_roughness, 0.66, wx_snow_kept);
			io_rock_rough_w = max(io_rock_rough_w, wx_snow_kept);
			// Dampen underlying forest crown sun occlusion where snow blankets alpine ground.
			io_sun_occ = mix(io_sun_occ, 1.0, wx_snow_kept * 0.72);
		} else if (photo_snow_kept > 0.05 && near_fade > 0.01) {
			float s_grain = (det.g - 0.5) * 0.08 * near_fade * photo_snow_kept;
			io_albedo *= 1.0 + s_grain;
			io_rock_roughness = mix(io_rock_roughness, 0.62, photo_snow_kept * near_fade * 0.7);
			io_rock_rough_w = max(io_rock_rough_w, photo_snow_kept * near_fade * 0.7);
		}

		if (dot(rock_nrm_pert, rock_nrm_pert) > 0.00001) {
			rock_nrm_pert -= n_w * dot(rock_nrm_pert, n_w);
			vec3 view_pert = (p_view_mat * vec4(rock_nrm_pert, 0.0)).xyz;
			io_normal_vs = normalize(io_normal_vs + view_pert);
		}
	}

	// Data-driven coastal cliff lithology (Dover chalk, limestone, dark granite, warm sandstone):
	// activates only when coastal_cliff_count > 0 and slopes face seaward.
	if (coastal_cliff_count > 0 && p_elev_m > 0.15 && p_elev_m < 420.0 && cam_dist < 72000.0) {
		float best_corridor_w = 0.0;
		vec4 best_meta = vec4(750.0, 180.0, 0.18, 0.32);
		vec4 best_dir = vec4(0.0, -1.0, 0.0, 0.0);
		for (int ci = 0; ci < coastal_cliff_count && ci < 16; ci++) {
			vec4 seg = coastal_cliff_seg[ci];
			vec4 meta = coastal_cliff_meta[ci];
			vec2 ab = seg.zw - seg.xy;
			float len2 = max(dot(ab, ab), 1.0);
			float t_seg = clamp(dot(p_source_pos - seg.xy, ab) / len2, 0.0, 1.0);
			float d_seg = length(p_source_pos - (seg.xy + t_seg * ab));
			float cw = 1.0 - smoothstep(meta.x * 0.45, meta.x, d_seg);
			if (cw > best_corridor_w) {
				best_corridor_w = cw;
				best_meta = meta;
				best_dir = coastal_cliff_dir[ci];
			}
		}
		if (best_corridor_w > 0.005) {
			float sea_dot = dot(normalize(vec2(n_w.x, n_w.z) + vec2(1e-5)), best_dir.xy);
			float sea_aspect = smoothstep(-0.35, 0.25, sea_dot);
			float far_relax = mix(1.0, 0.48, smoothstep(5000.0, 18000.0, cam_dist));
			float edge_jit = (value_noise(rock_xz * 0.028) - 0.5) * 0.07;
			float cliff_slope = smoothstep(best_meta.z * far_relax, best_meta.w * far_relax, effective_sin_slope + edge_jit);
			float elev_band = smoothstep(0.15, 2.2, p_elev_m)
				* (1.0 - smoothstep(best_meta.y * 0.85, best_meta.y * 1.15, p_elev_m));
			float dist_fade = 1.0 - smoothstep(38000.0, 72000.0, cam_dist);
			float chalk_w = clamp(best_corridor_w * sea_aspect * cliff_slope * elev_band
				* dist_fade * water_suppress * (1.0 - eff_forest_mask * 0.72), 0.0, 1.0);
			if (chalk_w > 0.005) {
				int cliff_mat = int(round(best_dir.z));
				vec3 cliff_base = vec3(0.71, 0.69, 0.61);
				vec3 cliff_talus = vec3(0.58, 0.56, 0.49);
				float strata_amp = 0.11;
				bool use_chalk_tex = true;
				if (cliff_mat == 1) {
					cliff_base = vec3(0.55, 0.51, 0.43);
					cliff_talus = vec3(0.46, 0.42, 0.35);
					strata_amp = 0.06;
				} else if (cliff_mat == 2) {
					cliff_base = vec3(0.10, 0.105, 0.115);
					cliff_talus = vec3(0.08, 0.085, 0.09);
					strata_amp = 0.0;
					use_chalk_tex = false;
				} else if (cliff_mat == 3) {
					cliff_base = vec3(0.27, 0.13, 0.075);
					cliff_talus = vec3(0.20, 0.095, 0.055);
					strata_amp = 0.08;
					use_chalk_tex = false;
				}
				float talus_w = 1.0 - smoothstep(3.5, 14.0, p_elev_m);
				vec3 cliff_col = mix(cliff_base, cliff_talus, talus_w);
				float cliff_rough = 0.90;
				float c_macro = 1.0 - smoothstep(22.0, 120.0, rock_fp);
				float c_near = (1.0 - smoothstep(1.8, 11.0, rock_fp)) * (1.0 - smoothstep(4200.0, 10500.0, cam_dist));
				bool has_cliff_tex = use_chalk_tex
					? (coastal_cliff_textures_enabled > 0.5)
					: (rock_atlas_enabled > 0.5 || rock_textures_enabled > 0.5);
				if (has_cliff_tex && c_macro > 0.005) {
					vec3 c_tri = smooth_triplanar_weights(n_w);
					vec4 cd;
					vec3 cn;
					if (use_chalk_tex) {
						sample_triplanar_rock(chalk_cliff_detail_tex, chalk_cliff_normal_tex,
							rock_pos, rpx, rpy, c_tri, n_w, 1.0 / 88.0, cd, cn);
					} else {
						sample_triplanar_rock_arr(cliff_mat == 2 ? 2.0 : 3.0,
							rock_pos, rpx, rpy, c_tri, n_w, 1.0 / 92.0, true, false, cd, cn);
					}
					if (c_near > 0.01) {
						vec4 cd_n;
						vec3 cn_n;
						if (use_chalk_tex) {
							sample_triplanar_rock(chalk_cliff_detail_tex, chalk_cliff_normal_tex,
								rock_pos + vec3(47.0, 19.0, 83.0), rpx, rpy, c_tri, n_w, 1.0 / 20.0, cd_n, cn_n);
						} else {
							sample_triplanar_rock_arr(cliff_mat == 2 ? 2.0 : 3.0,
								rock_pos + vec3(47.0, 19.0, 83.0), rpx, rpy, c_tri, n_w, 1.0 / 22.0,
								cam_dist < 2200.0, true, cd_n, cn_n);
						}
						cd = mix(cd, 0.45 * cd + 0.55 * cd_n, c_near);
						cn = mix(cn, cn * 0.45 + cn_n * 0.85, c_near);
					}
					// Crisp horizontal flint/chalk bands + subtle vertical chalk erosion fissures.
					float v_fp = max(abs(rpx.y), abs(rpy.y));
					float flint_band_w = 1.0 - smoothstep(1.2, 5.5, v_fp);
					float flint_phase = (p_elev_m + 2.6 * value_noise(rock_xz * 0.0045)) * (6.283185 / 6.2);
					float flint_strata = (1.0 - strata_amp * flint_band_w)
						+ strata_amp * flint_band_w * (0.65 * sin(flint_phase) + 0.35 * sin(flint_phase * 2.3 + 1.1));
					float v_joint = mix(1.0, 0.82 + 0.18 * smoothstep(0.18, 0.55, cd.b), c_macro * (use_chalk_tex ? 0.75 : 0.45));
					float mod_c = mix(1.0, clamp(cd.r * 1.24, 0.58, 1.28) * flint_strata * v_joint, c_macro * 0.82);
					cliff_col *= mod_c;
					cliff_rough = mix(0.90, clamp(0.84 + 0.12 * (1.0 - cd.b), 0.78, 0.96), c_macro);
					vec3 c_nrm = cn * (0.78 * c_macro + 0.50 * c_near) * chalk_w;
					c_nrm -= n_w * dot(c_nrm, n_w);
					if (dot(c_nrm, c_nrm) > 0.00001) {
						io_normal_vs = normalize(io_normal_vs + (p_view_mat * vec4(c_nrm, 0.0)).xyz);
					}
				}
				io_albedo = mix(io_albedo, cliff_col, chalk_w);
				io_rock_roughness = mix(io_rock_roughness, cliff_rough, chalk_w);
				io_rock_rough_w = max(io_rock_rough_w, chalk_w);
				out_impermeable_rock = max(out_impermeable_rock, chalk_w * 0.85);
			}
		}
	}
}

#endif
