shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spec 0088 Phase 2 (upgrading Spec 0057 / Spec 0066):
// Photoreal 6-way directional lit + optical-flow blended pyroclastic fireball, billowing soot
// plume, dust skirt, and aluminized Al2O3 smoke shader for DetonationFxSystem, StructureDamageFx,
// and StrategicPlumeRenderer.
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// Backward-compatible INSTANCE_CUSTOM & COLOR contract:
// INSTANCE_CUSTOM: r = normalised age (0..1),
//                  g = kind (0 = smoke column, 1 = dust/debris skirt,
//                            2 = fireball->soot core, 3 = aluminized Al2O3 plume),
//                  b = per-puff seed (0..1),
//                  a = opacity scale (0..1).
// COLOR: when use_palette_tint == true:  rgb = palette tint, a = throat under-glow weight [0..1].
//        when use_palette_tint == false: r = throat under-glow weight [0..1].

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;

// Atmosphere & ADR-0040 physical lighting contract (zero hardcoded 1.4 divisor).
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform float sun_energy_ref = 1.4;
uniform float ambient_energy = 1.0;
uniform float hdr_emission_scale = 1.0;
uniform float reduce_flashes : hint_range(0.0, 1.0) = 0.0;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);

// Existing caller toggles (StructureDamageFx & StrategicPlumeRenderer compatibility).
uniform bool steady_plume = false;
uniform bool use_palette_tint = false;
uniform bool apply_aerial_perspective = false;
uniform float fire_underglow : hint_range(0.0, 2.0) = 0.0;

// Top-4 active analytic blast core bounce lights (world/RenderOrigin space).
uniform vec4 blast_light_pos_rad[4];    // xyz = pos (m), w = effective radius (m, <= 0 inactive)
uniform vec4 blast_light_col_energy[4]; // rgb = linear blackbody color, w = HDR bounce energy

// Phase 0 baked 8x8 flipbook + optical-flow + 6-way lightmap contract (procedural fallback when false).
uniform bool use_baked_atlas = false;
uniform sampler2D fireball_billow_atlas : filter_linear, repeat_disable;
uniform sampler2D fireball_flow_atlas : filter_linear, repeat_disable;
uniform sampler2D plume_6way_pos_atlas : filter_linear, repeat_disable;
uniform sampler2D plume_6way_neg_atlas : filter_linear, repeat_disable;
uniform float flow_scale = 0.035;
uniform float detail_lod_dist_m = 5000.0;

#include "atmosphere.gdshaderinc"
#include "volumetric_cloud_overlay.gdshaderinc"
#include "cloud_shadow_map.gdshaderinc"

varying vec4 v_custom;
varying float v_sun_shade;
varying float v_top_shade;
varying vec2 v_sun_2d;
varying vec2 v_rot_uv;
varying float v_underglow;
varying vec3 v_palette;
varying float v_scale;
varying float v_cam_dist;
varying vec3 v_world_pos;
varying vec3 v_pseudo_nrm;
varying vec3 v_6way_r;
varying vec3 v_6way_u;
varying vec3 v_6way_f;
varying vec3 v_sun_6way;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

// Physical Kelvin blackbody chromaticity & HDR radiance curve (1000 K -> 4000 K) calibrated for AgX.
// Keeps fiery orange-gold billows rich and prevents flat white AgX saturation blow-out.
vec3 blackbody_kelvin_hdr(float temp_k) {
	float t = clamp((temp_k - 950.0) / 3150.0, 0.0, 1.0);
	if (t <= 0.001) {
		return vec3(0.0);
	}
	vec3 c_crimson = vec3(0.95, 0.075, 0.006);
	vec3 c_orange = vec3(1.00, 0.28, 0.022);
	vec3 c_gold = vec3(1.00, 0.60, 0.15);
	vec3 c_white = vec3(1.00, 0.89, 0.64);

	vec3 chroma = mix(c_crimson, c_orange, smoothstep(0.0, 0.34, t));
	chroma = mix(chroma, c_gold, smoothstep(0.30, 0.72, t));
	chroma = mix(chroma, c_white, smoothstep(0.68, 1.0, t));

	float lum = mix(0.20, 4.8, pow(t, 2.30));
	return chroma * lum;
}

// Energy-conserving squared-weight 6-way directional lightmap lookup.
float eval_6way_dir(vec3 l_local, vec3 pos_xyz, vec3 neg_xyz) {
	vec3 pw = max(l_local, vec3(0.0));
	vec3 nw = max(-l_local, vec3(0.0));
	return dot(pw * pw, pos_xyz) + dot(nw * nw, neg_xyz);
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	if (use_palette_tint) {
		v_underglow = COLOR.a * fire_underglow;
		v_palette = COLOR.rgb;
	} else {
		v_underglow = COLOR.r * fire_underglow;
		v_palette = vec3(1.0);
	}
	float age = clamp(v_custom.r, 0.0, 1.0);
	float seed = v_custom.b;

	float scale = length(MODEL_MATRIX[0].xyz);
	v_scale = scale;
	vec3 center_w = MODEL_MATRIX[3].xyz;
	vec3 cam_pos = INV_VIEW_MATRIX[3].xyz;
	v_cam_dist = length(cam_pos - center_w);

	vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
	vec3 cam_up = INV_VIEW_MATRIX[1].xyz;
	vec3 cam_fwd = INV_VIEW_MATRIX[2].xyz;

	// Per-particle initial angle + gentle swirl rotation over lifetime.
	float spin_dir = mix(-1.0, 1.0, step(0.5, seed));
	float angle = seed * 6.2831853 + age * spin_dir * 1.15;
	float ca = cos(angle);
	float sa = sin(angle);
	vec2 local = VERTEX.xy;
	VERTEX.xy = vec2(local.x * ca - local.y * sa, local.x * sa + local.y * ca);
	VERTEX.z = 0.0;

	// Random UV mirror per puff so neighbouring billboards never share identical lobes.
	float fx = mix(1.0, -1.0, step(0.5, fract(seed * 17.31)));
	float fy = mix(1.0, -1.0, step(0.5, fract(seed * 31.73)));
	v_rot_uv = (UV - 0.5) * vec2(fx, fy) + 0.5;

	// Spherical billboard preserving Godot's native view-space depth fog & aerial perspective.
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(cam_right * scale, 0.0),
		vec4(cam_up * scale, 0.0),
		vec4(cam_fwd * scale, 0.0),
		MODEL_MATRIX[3]);
	NORMAL = vec3(0.0, 0.0, 1.0);

	// Macro spherical pseudo-normal & world position for shadow map, bounce light, and fallback shading.
	vec3 off_world = cam_right * (VERTEX.x * 2.0) + cam_up * (VERTEX.y * 2.0);
	v_world_pos = center_w + off_world * (scale * 0.5);
	vec3 pseudo_nrm = normalize(off_world * 1.15 + cam_fwd * 0.70);
	v_pseudo_nrm = pseudo_nrm;

	vec3 sun_n = normalize(sun_dir);
	v_sun_shade = clamp(dot(pseudo_nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
	v_top_shade = clamp(pseudo_nrm.y * 0.5 + 0.5, 0.0, 1.0);

	// Orthonormal 6-way billboard texture basis (+X right, +Y top, +Z front toward camera)
	// aligned with the rotated & mirrored quad UV frame.
	vec3 rot_r = cam_right * ca + cam_up * sa;
	vec3 rot_u = -cam_right * sa + cam_up * ca;
	v_6way_r = rot_r * fx;
	v_6way_u = rot_u * fy;
	v_6way_f = cam_fwd;

	v_sun_6way = normalize(vec3(dot(sun_n, v_6way_r), dot(sun_n, v_6way_u), dot(sun_n, v_6way_f)));
	v_sun_2d = v_sun_6way.xy;
}

void fragment() {
	float age = clamp(v_custom.r, 0.0, 1.0);
	float kind = v_custom.g;
	float seed = v_custom.b;
	float op_scale = v_custom.a;

	if (op_scale <= 0.002) {
		discard;
	}

	// Physical ADR-0040 lighting ratio + volumetric cloud umbra shadow.
	float sun_ratio = clamp(sun_energy / max(sun_energy_ref, 0.05), use_palette_tint ? 0.03 : 0.30, 2.5);
	float cloud_shadow = sample_volumetric_cloud_shadow(v_world_pos);
	vec3 sun_light = sun_color * sun_ratio * (1.0 - cloud_shadow * 0.78);
	float amb_night = use_palette_tint ? (smoothstep(0.0, 0.22, sun_ratio) * 0.85 + 0.15) : 1.0;
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.28) * 0.30 * ambient_energy * amb_night;

	bool far_lod = (v_cam_dist > detail_lod_dist_m);
	float flash_clamp = mix(1.0, 0.42, reduce_flashes);
	float exp_scale = clamp(hdr_emission_scale, 0.15, 6.0) * flash_clamp;

	float shape = 0.0;
	float radial = 0.0;
	float sunlit = 0.5;
	float cavity_ao = 1.0;
	float core_scatter = 0.35;
	float back_rim = 0.0;
	float detail_turb = 0.5;
	float detail_fine = 0.5;
	float atlas_heat = 0.0;
	float atlas_soot_lum = 0.5;
	vec3 lmap_pos = vec3(0.5);
	vec3 lmap_neg = vec3(0.5);
	bool has_6way = false;

	if (use_baked_atlas) {
		// 8x8 flipbook frame selection tailored per plume kind.
		float f_start = (kind > 1.5 && kind < 2.5)
			? (seed * 3.0)
			: (kind > 0.5 && kind < 1.5 ? 22.0 + seed * 8.0 : 16.0 + seed * 8.0);
		float frame_f = clamp(mix(f_start, 62.95, age), 0.0, 62.999);
		float f0 = floor(frame_f);
		float f1 = min(f0 + 1.0, 63.0);
		float frac = frame_f - f0;

		vec2 tile0 = vec2(mod(f0, 8.0), floor(f0 / 8.0));
		vec2 tile1 = vec2(mod(f1, 8.0), floor(f1 / 8.0));
		vec2 safe_uv = clamp(v_rot_uv, vec2(0.015), vec2(0.985));

		// Soft unwarped border guard guarantees zero hard billboard edges.
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float quad_guard = (1.0 - smoothstep(0.76, 0.98, abs(p.x)))
			* (1.0 - smoothstep(0.76, 0.98, abs(p.y)));
		if (quad_guard <= 0.002) {
			discard;
		}
		radial = (1.0 - smoothstep(0.08, 1.0, length(p))) * quad_guard;

		vec4 billow;
		if (!far_lod) {
			// Optical-flow motion-vector sub-frame interpolation + 6-way directional lightmaps.
			vec2 flow_uv0 = (tile0 + safe_uv) * 0.125;
			vec4 flow_tex = texture(fireball_flow_atlas, flow_uv0);
			vec2 flow = (flow_tex.rg - vec2(0.5)) * 2.0 * flow_scale;

			vec2 uv_a = (tile0 + clamp(safe_uv - flow * frac, vec2(0.01), vec2(0.99))) * 0.125;
			vec2 uv_b = (tile1 + clamp(safe_uv + flow * (1.0 - frac), vec2(0.01), vec2(0.99))) * 0.125;

			billow = mix(texture(fireball_billow_atlas, uv_a), texture(fireball_billow_atlas, uv_b), frac);
			vec4 pos6 = mix(texture(plume_6way_pos_atlas, uv_a), texture(plume_6way_pos_atlas, uv_b), frac);
			vec4 neg6 = mix(texture(plume_6way_neg_atlas, uv_a), texture(plume_6way_neg_atlas, uv_b), frac);

			lmap_pos = pos6.rgb;
			lmap_neg = neg6.rgb;
			cavity_ao = mix(0.14, 1.0, pos6.a);
			core_scatter = neg6.a;
			has_6way = true;

			vec3 s6 = normalize(v_sun_6way);
			float sun_6 = eval_6way_dir(s6, lmap_pos, lmap_neg);
			sunlit = smoothstep(0.16, 0.84, clamp(sun_6 * 0.86 + v_sun_shade * 0.14, 0.0, 1.0));

			// Backlit silver-lining rim scatter when viewing smoke against the sun.
			float sun_behind = pow(clamp(-dot(normalize(sun_dir), normalize(v_6way_f)), 0.0, 1.0), 2.4);
			back_rim = lmap_neg.b * sun_behind * (1.0 - pos6.a * 0.40) * 0.55;
			detail_turb = clamp(billow.r * 0.65 + flow_tex.b * 0.35, 0.0, 1.0);
			detail_fine = billow.b;
		} else {
			// Distance LOD (> 5 km): single-tap billow atlas + vertex spherical lighting.
			vec2 uv_a = (tile0 + safe_uv) * 0.125;
			billow = texture(fireball_billow_atlas, uv_a);
			sunlit = smoothstep(0.14, 0.86, v_sun_shade * 0.78 + v_top_shade * 0.22);
			cavity_ao = mix(0.55, 1.0, billow.r);
			core_scatter = 0.30;
			detail_turb = billow.r;
			detail_fine = billow.b;
		}

		atlas_soot_lum = billow.r;
		atlas_heat = billow.g;

		float erode_lo = mix(steady_plume ? 0.04 : 0.06, steady_plume ? 0.32 : 0.52, age);
		float alpha_erode = smoothstep(erode_lo, erode_lo + 0.32, billow.a + detail_fine * 0.14 * (1.0 - age));
		shape = billow.a * alpha_erode * quad_guard;
	} else {
		// Deterministic procedural fallback (clean MIT clones without baked Protected atlases).
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float quad_guard = (1.0 - smoothstep(0.68, 0.97, abs(p.x)))
			* (1.0 - smoothstep(0.68, 0.97, abs(p.y)));
		if (quad_guard <= 0.002) {
			discard;
		}

		vec2 nuv = v_rot_uv * 2.65 + vec2(seed * 37.3 + age * 0.35, seed * 19.7 - age * 0.65);
		float w1 = vnoise(nuv);
		float w2 = vnoise(nuv * 2.15 + vec2(w1 * 1.05 - 0.5, -age * 0.55));
		float w3 = far_lod ? w2 : vnoise(nuv * 4.35 + vec2(-w2 * 0.70, w1 * 0.75 + age * 0.40));
		float fbm = w1 * 0.48 + w2 * 0.34 + w3 * 0.18;

		vec2 warp_vec = vec2(w1 - 0.5, w2 - 0.5) * 0.64 + vec2(w2 - 0.5, w3 - 0.5) * 0.22;
		float r = length(p + warp_vec);
		if (r >= 1.04) {
			discard;
		}
		radial = (1.0 - smoothstep(0.08, 1.00, r)) * quad_guard;

		float lobe_lit = 0.5;
		if (!far_lod) {
			float w_sun = vnoise(nuv + v_sun_2d * 0.34);
			lobe_lit = clamp((w1 - w_sun) * 3.4 + (w2 - 0.5) * 0.55 + 0.50, 0.0, 1.0);
		}
		float shade_mix = clamp(v_sun_shade * 0.46 + lobe_lit * 0.42 + v_top_shade * 0.12, 0.0, 1.0);
		sunlit = smoothstep(0.14, 0.86, shade_mix);
		cavity_ao = mix(0.42, 1.0, fbm * 0.65 + radial * 0.35);
		core_scatter = smoothstep(0.20, 0.82, fbm * 0.62 + w2 * 0.38);
		float sun_behind = pow(clamp(-dot(normalize(sun_dir), normalize(v_6way_f)), 0.0, 1.0), 2.4);
		back_rim = (1.0 - radial) * sun_behind * 0.32;

		float erode_lo = mix(steady_plume ? 0.08 : 0.12, steady_plume ? 0.36 : 0.58, age);
		float wisp = smoothstep(erode_lo, erode_lo + 0.34, fbm * 0.74 + radial * 0.46);
		shape = radial * wisp;
		detail_turb = fbm;
		detail_fine = w2 * 0.58 + w3 * 0.42;
		atlas_soot_lum = fbm;
		atlas_heat = (1.0 - smoothstep(0.08, 0.84, r)) * smoothstep(0.24, 0.80, fbm * 0.62 + w2 * 0.38);
	}

	// Top-4 active analytic blast core bounce lights (carves 3D orange glow into surrounding plumes).
	vec3 blast_bounce = vec3(0.0);
	for (int i = 0; i < 4; i++) {
		float rad = blast_light_pos_rad[i].w;
		float energy = blast_light_col_energy[i].w;
		if (rad <= 0.001 || energy <= 0.001) {
			continue;
		}
		vec3 to_l = blast_light_pos_rad[i].xyz - v_world_pos;
		float d = length(to_l);
		if (d >= rad) {
			continue;
		}
		float att = 1.0 - d / rad;
		att = att * att;
		vec3 l_w = d > 1e-4 ? (to_l / d) : vec3(0.0, -1.0, 0.0);
		float dir_resp;
		if (has_6way) {
			vec3 l_loc = normalize(vec3(dot(l_w, v_6way_r), dot(l_w, v_6way_u), dot(l_w, v_6way_f)));
			dir_resp = eval_6way_dir(l_loc, lmap_pos, lmap_neg) * 0.82 + core_scatter * 0.45;
		} else {
			float ndl = clamp(dot(normalize(v_pseudo_nrm), l_w) * 0.55 + 0.45, 0.15, 1.0);
			dir_resp = ndl * (0.45 + 0.55 * core_scatter);
		}
		blast_bounce += blast_light_col_energy[i].rgb * (energy * att * dir_resp);
	}

	float fade_in = smoothstep(0.0, 0.035, age);
	float fade_out = 1.0 - smoothstep(steady_plume ? 0.62 : 0.24, 1.0, age);

	vec3 col;
	float alpha;

	if (kind < 0.5) {
		// 0: Smoke column (steady WWII timber/oil soot or palette-tinted HE/fuel/MgO soot).
		float age_shift = smoothstep(0.18, 0.92, age);
		vec3 soot_shadow;
		vec3 soot_lit;
		if (use_palette_tint) {
			soot_shadow = v_palette * mix(0.09, 0.18, age_shift);
			soot_lit = v_palette * mix(0.68, 0.92, age_shift);
		} else {
			soot_shadow = steady_plume
				? mix(vec3(0.006, 0.006, 0.007), vec3(0.028, 0.030, 0.034), age_shift)
				: mix(vec3(0.014, 0.013, 0.015), vec3(0.078, 0.082, 0.090), age_shift);
			soot_lit = steady_plume
				? mix(vec3(0.028, 0.026, 0.025), vec3(0.092, 0.092, 0.098), age_shift)
				: mix(vec3(0.16, 0.155, 0.15), vec3(0.28, 0.285, 0.295), age_shift);
		}
		vec3 shadow_col = soot_shadow * cavity_ao * (0.34 + 0.66 * sky_amb * 2.0);
		vec3 lit_col = soot_lit * (0.68 + 0.32 * atlas_soot_lum) * sun_light + soot_lit * sky_amb * 0.38 * cavity_ao;
		col = mix(shadow_col, lit_col, sunlit) + soot_lit * sun_light * back_rim;

		// Strong internal & external fireball core bounce illumination (vivid day, dusk, and night).
		col += (soot_lit * 0.65 + vec3(0.22, 0.09, 0.022)) * blast_bounce * 1.45;

		// Warm amber-crimson under-lighting from active fires catching the turbulent lower belly.
		if (v_underglow > 0.001) {
			float underside = has_6way ? clamp(lmap_neg.g * 0.78 + (1.0 - v_top_shade) * 0.22, 0.0, 1.0)
				: (1.0 - smoothstep(0.06, 0.84, v_top_shade));
			float crevice = smoothstep(0.18, 0.84, detail_turb * 0.65 + core_scatter * 0.35);
			float belly_lit = (0.24 + 0.76 * underside) * (0.38 + 0.62 * crevice) * (0.35 + 0.65 * radial);
			vec3 glow_col = mix(vec3(0.95, 0.18, 0.015), vec3(1.85, 0.62, 0.10), clamp(belly_lit * v_underglow * 1.4, 0.0, 1.0));
			col += glow_col * belly_lit * v_underglow * clamp(hdr_emission_scale, 0.4, 2.5);
		}

		alpha = shape * fade_in * fade_out * op_scale * (steady_plume ? 1.48 : 0.90);
	} else if (kind < 1.5) {
		// 1: Surface-tinted earth/sand/snow/masonry dust & debris skirt.
		vec3 dust_shadow = use_palette_tint ? v_palette * 0.16 : vec3(0.065, 0.055, 0.044);
		vec3 dust_lit = use_palette_tint ? v_palette * 0.88 : vec3(0.30, 0.25, 0.19);
		vec3 shadow_col = dust_shadow * cavity_ao * (0.38 + 0.62 * sky_amb * 2.0);
		vec3 lit_col = dust_lit * sun_light + dust_lit * sky_amb * 0.38 * cavity_ao;
		col = mix(shadow_col, lit_col, sunlit) + dust_lit * sun_light * back_rim
			+ (dust_lit * 0.85 + vec3(0.18, 0.07, 0.018)) * blast_bounce * 1.35;
		alpha = shape * fade_in * (1.0 - smoothstep(0.18, 1.0, age)) * op_scale * 0.76;
	} else if (kind < 2.5) {
		// 2: Core fireball cooling along physical 3800 K -> 1000 K blackbody curve wrapped in dark charcoal soot.
		float cool = smoothstep(0.04, 0.64, age);
		vec3 soot_shadow = vec3(0.012, 0.011, 0.013) * cavity_ao;
		vec3 soot_lit = vec3(0.095, 0.088, 0.084) * (0.65 + 0.35 * atlas_soot_lum);
		vec3 shadow_col = soot_shadow * (0.36 + 0.64 * sky_amb * 2.0);
		vec3 lit_col = soot_lit * sun_light + soot_lit * sky_amb * 0.36 * cavity_ao;
		vec3 base_col = mix(shadow_col, lit_col, sunlit) + (soot_lit + vec3(0.18, 0.06, 0.015)) * blast_bounce * 1.15;

		// Concentrate peak temperature inside deep inner fissures so billowing outer soot lobes stay dark & sculpted.
		float inner_core = smoothstep(0.10, 0.78, radial);
		float raw_fissure = smoothstep(0.20, 0.90, atlas_heat) * (0.45 + 0.55 * detail_fine);
		float fissure_heat = clamp(pow(raw_fissure, 1.30) * mix(0.42, 1.0, inner_core) * (1.0 - cool * 0.90), 0.0, 1.0);
		float temp_k = mix(900.0, mix(3750.0, 1200.0, cool), fissure_heat);
		vec3 bb_col = blackbody_kelvin_hdr(temp_k) * exp_scale;
		if (use_palette_tint) {
			vec3 pal_norm = v_palette / max(max(v_palette.r, max(v_palette.g, v_palette.b)), 0.25);
			bb_col *= mix(vec3(1.0), pal_norm, 0.25);
		}
		float fire_mix = smoothstep(0.10, 0.66, fissure_heat * (1.0 - cool * 0.38));
		col = mix(base_col, bb_col, fire_mix);
		// Warm fiery orange-crimson internal scatter illuminating the surrounding dark soot crevices.
		col += vec3(1.10, 0.24, 0.022) * core_scatter * (1.0 - cool) * 0.38 * exp_scale;
		alpha = shape * smoothstep(0.0, 0.03, age) * (1.0 - smoothstep(0.28, 1.0, age)) * op_scale * 0.94;
	} else {
		// 3: Aluminized (Torpex/Trialen) plume marbling bright white Al2O3 oxide streaks through dark soot.
		float age_shift = smoothstep(0.20, 0.92, age);
		float oxide_streak = smoothstep(0.44, 0.78, detail_fine);
		vec3 dark_soot = mix(vec3(0.028, 0.030, 0.035), vec3(0.125, 0.130, 0.142), age_shift);
		vec3 oxide_white = mix(vec3(0.58, 0.60, 0.64), vec3(0.84, 0.86, 0.89), sunlit);
		vec3 base_albedo = mix(use_palette_tint ? v_palette * 0.36 : dark_soot, oxide_white, oxide_streak * (1.0 - age_shift * 0.35));
		vec3 shadow_col = base_albedo * cavity_ao * (0.24 + 0.55 * sky_amb * 1.9);
		vec3 lit_col = base_albedo * sun_light + base_albedo * sky_amb * 0.40 * cavity_ao;
		col = mix(shadow_col, lit_col, sunlit) + base_albedo * sun_light * back_rim
			+ (base_albedo * 0.70 + vec3(0.18, 0.08, 0.02)) * blast_bounce * 1.35;
		if (v_underglow > 0.001) {
			float underside = has_6way ? clamp(lmap_neg.g * 0.78 + (1.0 - v_top_shade) * 0.22, 0.0, 1.0)
				: (1.0 - smoothstep(0.06, 0.84, v_top_shade));
			float crevice = smoothstep(0.20, 0.84, detail_turb * 0.65 + core_scatter * 0.35);
			float belly_lit = (0.24 + 0.76 * underside) * (0.38 + 0.62 * crevice) * (0.35 + 0.65 * radial);
			col += vec3(1.65, 0.68, 0.18) * belly_lit * v_underglow * 0.9 * clamp(hdr_emission_scale, 0.4, 2.5);
		}
		alpha = shape * fade_in * fade_out * op_scale * 0.92;
	}

	// Reverse-Z safe soft ground/target intersection fade (>= 4-8 m for detonation plumes).
	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-4) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		if (abs(scene_view.w) > 1e-6) {
			float scene_depth = -scene_view.z / scene_view.w;
			if (scene_depth > 0.0 && scene_depth < 15000.0) {
				float depth_diff = max(0.0, scene_depth + VERTEX.z);
				float soft_m = use_palette_tint ? clamp(v_scale * 0.35, 4.0, 12.0) : 1.8;
				alpha *= smoothstep(0.0, soft_m, depth_diff);
			}
		}
	}

	if (apply_aerial_perspective) {
		alpha *= smoothstep(2.5, 14.0, v_cam_dist);
	}

	if (alpha <= 0.004) {
		discard;
	}
	if (apply_aerial_perspective) {
		vec3 atmo_tint;
		vec4 air = atmo_air_lit(v_world_pos - CAMERA_POSITION_WORLD, 1.0 - cloud_shadow * 0.65, atmo_tint);
		vec3 col_aerial = col * atmo_tint * (1.0 - air.a) + air.rgb;
		// Dense carbon-black hydrocarbon soot absorbs light strongly even at 20-50 km;
		// preserve atmospheric depth while preventing thick smoke cores from washing out pale.
		float aerial_blend = mix(0.62, 0.36, clamp(alpha, 0.0, 1.0));
		col = mix(col, col_aerial, aerial_blend);
	}
	apply_volumetric_cloud_overlay_unshaded(SCREEN_UV, col);
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.95);
}
