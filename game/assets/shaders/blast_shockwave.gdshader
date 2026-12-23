shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spec 0088 Phase 1/2 (upgrading Spec 0057 Layer 1/2):
//   Mode 0: Expanding Mach-stem ground dust scour ring (supports both legacy ground QuadMesh
//           and terrain-conforming depth-projected BoxMesh decal via mode0_depth_decal = true).
//   Mode 1: 3D vertex-displaced hemispherical Mach-stem reflection collar & humidity-driven
//           Wilson adiabatic condensation dome (mode1_3d_dome = true; keeps billboard fallback).
//   Mode 2: Physical Kelvin blackbody HDR actinic detonation flash + turbulent HE fireball core
//           with Spec 0086 reduce_flashes clamp and ADR-0040 SkyAtmosphereState scaling.
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// INSTANCE_CUSTOM: r = normAge (0..1),
//                  g = mode (0 = ground dust scour ring,
//                            1 = Mach-stem / Wilson condensation dome,
//                            2 = spherical actinic flash + HE core fireball),
//                  b = per-event seed (0..1),
//                  a = opacity/intensity scale.
// COLOR.rgb: surface dust tint (mode 0), condensation/collar tint (mode 1), or flash tint (mode 2).
// COLOR.a:   optional per-instance Mach collar boost (mode 1) or temperature bias (mode 2); default 1.0.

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

// Mode switches & weather hooks (ADR-0041 humidity / Spec 0088 3D dome & decal).
uniform float humidity : hint_range(0.0, 1.0) = 0.65;
uniform bool mode0_depth_decal = false;
uniform bool mode1_3d_dome = false;

// Top-4 active analytic blast core bounce lights (world/RenderOrigin space).
uniform vec4 blast_light_pos_rad[4];    // xyz = pos (m), w = effective radius (m, <= 0 inactive)
uniform vec4 blast_light_col_energy[4]; // rgb = linear blackbody color, w = HDR energy

// Phase 0 baked fluid atlas contract (clean procedural fallback when false).
uniform bool use_baked_atlas = false;
uniform sampler2D fireball_billow_atlas : filter_linear, repeat_disable;
uniform sampler2D fireball_flow_atlas : filter_linear, repeat_disable;
uniform float flow_scale = 0.035;

#include "volumetric_cloud_overlay.gdshaderinc"
#include "cloud_shadow_map.gdshaderinc"

varying vec4 v_custom;
varying vec4 v_tint;
varying float v_sun_shade;
varying vec3 v_world_pos;
varying vec3 v_world_nrm;
varying float v_dome_y;
varying float v_cam_inside_box;
varying mat4 v_inv_model;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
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

float vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n0 = vnoise(i.xy + vec2(i.z * 19.37, i.z * 47.13));
	float n1 = vnoise(i.xy + vec2((i.z + 1.0) * 19.37, (i.z + 1.0) * 47.13));
	return mix(n0, n1, f.z);
}

// Physical Kelvin blackbody chromaticity & HDR radiance curve (1000 K -> 4200 K) calibrated for AgX.
// Preserves rich fiery orange/amber shoulders without bleaching the entire fireball to flat #FFFFFF.
vec3 blackbody_kelvin_hdr(float temp_k) {
	float t = clamp((temp_k - 950.0) / 3250.0, 0.0, 1.0);
	if (t <= 0.001) {
		return vec3(0.0);
	}
	vec3 c_crimson = vec3(0.95, 0.075, 0.006);
	vec3 c_orange = vec3(1.00, 0.28, 0.022);
	vec3 c_gold = vec3(1.00, 0.62, 0.16);
	vec3 c_white = vec3(1.00, 0.90, 0.66);

	vec3 chroma = mix(c_crimson, c_orange, smoothstep(0.0, 0.34, t));
	chroma = mix(chroma, c_gold, smoothstep(0.30, 0.72, t));
	chroma = mix(chroma, c_white, smoothstep(0.68, 1.0, t));

	// Calibrated AgX HDR curve: only thin inner core fissures peak at ~5.4 (warm yellow-white),
	// leaving rolling mid-zones vibrant incandescent orange-gold instead of clipped paper white.
	float lum = mix(0.22, 5.4, pow(t, 2.35));
	return chroma * lum;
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
		float wrap = clamp(dot(world_nrm, ldir) * 0.55 + 0.45, 0.15, 1.0);
		accum += blast_light_col_energy[i].rgb * (energy * att * wrap);
	}
	return accum;
}

vec4 sample_fireball_flipbook(vec2 cell_uv, float frame_f) {
	float f_clamped = clamp(frame_f, 0.0, 62.999);
	float f0 = floor(f_clamped);
	float f1 = min(f0 + 1.0, 63.0);
	float frac = f_clamped - f0;

	vec2 tile0 = vec2(mod(f0, 8.0), floor(f0 / 8.0));
	vec2 tile1 = vec2(mod(f1, 8.0), floor(f1 / 8.0));
	vec2 safe_uv = clamp(cell_uv, vec2(0.015), vec2(0.985));

	vec2 flow_uv0 = (tile0 + safe_uv) * 0.125;
	vec2 flow = (texture(fireball_flow_atlas, flow_uv0).rg - vec2(0.5)) * 2.0 * flow_scale;

	vec2 uv_a = (tile0 + clamp(safe_uv - flow * frac, vec2(0.01), vec2(0.99))) * 0.125;
	vec2 uv_b = (tile1 + clamp(safe_uv + flow * (1.0 - frac), vec2(0.01), vec2(0.99))) * 0.125;
	return mix(texture(fireball_billow_atlas, uv_a), texture(fireball_billow_atlas, uv_b), frac);
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_tint = COLOR;
	vec3 sun_n = normalize(sun_dir);
	float age = clamp(v_custom.r, 0.0, 1.0);
	float mode = v_custom.g;
	float seed = v_custom.b;

	v_inv_model = mat4(1.0);
	v_cam_inside_box = 0.0;
	v_dome_y = 0.0;

	if (mode < 0.5) {
		// Mode 0: Ground-aligned scour ring (either QuadMesh or terrain-conforming BoxMesh decal).
		if (mode0_depth_decal) {
			v_inv_model = inverse(MODEL_MATRIX);
			vec3 cam_local = (v_inv_model * vec4(INV_VIEW_MATRIX[3].xyz, 1.0)).xyz;
			v_cam_inside_box = (abs(cam_local.x) < 0.505 && abs(cam_local.y) < 0.505 && abs(cam_local.z) < 0.505) ? 1.0 : 0.0;
		}
		v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		v_world_nrm = normalize(MODEL_MATRIX[1].xyz);
		v_sun_shade = clamp(dot(v_world_nrm, sun_n) * 0.5 + 0.5, 0.25, 1.0);
	} else if (mode < 1.5 && mode1_3d_dome) {
		// Mode 1 (3D geodesic hemisphere): vertex-displaced Mach-stem collar + Wilson condensation dome.
		vec3 p_loc = VERTEX;
		float h_y = clamp(p_loc.y, 0.0, 1.0);
		v_dome_y = h_y;

		// Sculpt irregular turbulent skirt & crest in 3D + vertical Mach-stem reflection collar near ground.
		vec3 n_coord = p_loc * 3.4 + vec3(seed * 17.3, -age * 1.35, -seed * 11.7);
		float n1 = vnoise3(n_coord);
		float n2 = vnoise3(n_coord * 2.25 + vec3(n1 * 0.9, age * 0.9, -n1 * 0.7));
		float turb = (n1 - 0.5) * 0.14 + (n2 - 0.5) * 0.06;

		// Mach-stem vertical compression collar flares slightly outward right above ground contact.
		float collar_band = smoothstep(0.0, 0.05, h_y) * (1.0 - smoothstep(0.14, 0.34, h_y));
		float collar_bulge = collar_band * (0.065 + 0.045 * n1) * (1.0 - age * 0.45);
		// Ragged wavy bottom skirt so the dome never looks laser-sliced horizontally.
		float skirt_lift = (1.0 - smoothstep(0.0, 0.24, h_y)) * (n1 - 0.45) * 0.12;

		vec3 radial_dir = normalize(p_loc + vec3(0.0, 1e-4, 0.0));
		p_loc += radial_dir * (turb + collar_bulge);
		p_loc.y = max(0.0, p_loc.y + skirt_lift);
		VERTEX = p_loc;

		v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		v_world_nrm = normalize(mat3(MODEL_MATRIX) * normalize(NORMAL + radial_dir * 0.25));
		v_sun_shade = clamp(dot(v_world_nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
	} else {
		// Mode 1 (legacy billboard fallback) & Mode 2 (spherical actinic flash / HE fireball core).
		float scale = length(MODEL_MATRIX[0].xyz);
		vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
		vec3 cam_up = INV_VIEW_MATRIX[1].xyz;
		vec3 cam_fwd = INV_VIEW_MATRIX[2].xyz;
		MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
			vec4(cam_right * scale, 0.0),
			vec4(cam_up * scale, 0.0),
			vec4(cam_fwd * scale, 0.0),
			MODEL_MATRIX[3]);
		vec3 off_w = cam_right * (VERTEX.x * 2.0) + cam_up * (VERTEX.y * 2.0);
		vec3 nrm = normalize(off_w + cam_fwd * 0.6);
		v_world_pos = MODEL_MATRIX[3].xyz + off_w * (scale * 0.5);
		v_world_nrm = nrm;
		v_sun_shade = clamp(dot(nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
	}
}

void fragment() {
	float age = clamp(v_custom.r, 0.0, 1.0);
	float mode = v_custom.g;
	float seed = v_custom.b;
	float op = v_custom.a;
	if (op <= 0.002) {
		discard;
	}

	// Physical ADR-0040 lighting ratio (eliminates hardcoded sun_energy / 1.4).
	float sun_ratio = clamp(sun_energy / max(sun_energy_ref, 0.05), 0.02, 2.5);
	float cloud_shadow = sample_volumetric_cloud_shadow(v_world_pos);
	vec3 sun_light = sun_color * sun_ratio * (1.0 - cloud_shadow * 0.78);
	float sky_day = smoothstep(0.0, 0.24, sun_ratio);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.30) * 0.42 * ambient_energy * mix(0.10, 1.0, sky_day);
	vec3 blast_bounce = eval_blast_bounce(v_world_pos, normalize(v_world_nrm));

	vec3 col = vec3(0.0);
	float alpha = 0.0;
	float soft_m = 0.65;

	if (mode < 0.5) {
		// Mode 0: Expanding Mach-stem ground dust scour ring.
		vec2 p;
		float y_fade = 1.0;
		if (mode0_depth_decal) {
			// Single-pass box decal selection: avoids double-draw with cull_disabled.
			if ((v_cam_inside_box > 0.5 && FRONT_FACING) || (v_cam_inside_box <= 0.5 && !FRONT_FACING)) {
				discard;
			}
			float dec_raw = texture(depth_texture, SCREEN_UV).r;
			if (dec_raw <= 1e-4) {
				discard;
			}
			vec3 dec_ndc = vec3(SCREEN_UV * 2.0 - 1.0, dec_raw);
			vec4 dec_view = INV_PROJECTION_MATRIX * vec4(dec_ndc, 1.0);
			if (abs(dec_view.w) <= 1e-6) {
				discard;
			}
			vec4 dec_world = INV_VIEW_MATRIX * vec4(dec_view.xyz / dec_view.w, 1.0);
			vec3 local_p = (v_inv_model * dec_world).xyz;
			if (abs(local_p.x) > 0.5 || abs(local_p.y) > 0.5 || abs(local_p.z) > 0.5) {
				discard;
			}
			p = vec2(local_p.x, local_p.z) * 2.0;
			y_fade = 1.0 - smoothstep(0.32, 0.50, abs(local_p.y));
			// Re-evaluate cloud shadow & blast bounce at actual terrain contact point.
			float dec_cs = sample_volumetric_cloud_shadow(dec_world.xyz);
			sun_light = sun_color * sun_ratio * (1.0 - dec_cs * 0.78);
			blast_bounce = eval_blast_bounce(dec_world.xyz, normalize(v_world_nrm));
		} else {
			p = (UV - vec2(0.5)) * 2.0;
		}

		float r = length(p);
		if (r > 1.0) {
			discard;
		}

		vec2 wp = p * 3.2 + vec2(seed * 17.3, -seed * 9.7);
		float n1 = vnoise(wp);
		float n2 = vnoise(wp * 2.35 + vec2(n1 * 1.15 - 0.5, -age * 1.8));
		float n3 = vnoise(wp * 5.2 + vec2(-n2 * 0.8, n1 * 0.75 + age * 1.2));
		float turb = n1 * 0.48 + n2 * 0.34 + n3 * 0.18;

		// Sharp leading compression dust wave + trailing swirling scour apron.
		float rw = r + (n1 - 0.5) * 0.14 + (n2 - 0.5) * 0.08;
		float inner_r = mix(0.30, 0.68, age);
		float outer_r = 0.96;
		float lead_ring = smoothstep(inner_r, mix(inner_r, outer_r, 0.58), rw)
			* (1.0 - smoothstep(0.78, outer_r, rw));
		float inner_scour = smoothstep(inner_r * 0.72, inner_r + 0.10, rw)
			* (1.0 - smoothstep(inner_r + 0.12, 0.88, rw)) * 0.42;

		float fade = smoothstep(0.0, 0.06, age) * (1.0 - smoothstep(0.28, 1.0, age));
		col = v_tint.rgb * (sun_light * (0.52 + 0.48 * v_sun_shade) + sky_amb + blast_bounce * 0.65);
		alpha = (lead_ring + inner_scour) * fade * op * y_fade * smoothstep(0.20, 0.82, turb);
		soft_m = 0.65;
	} else if (mode < 1.5) {
		// Mode 1: Mach-stem collar & humidity-driven Wilson adiabatic condensation dome.
		float hum = clamp(humidity, 0.0, 1.0);
		if (mode1_3d_dome) {
			vec3 n_w = normalize(v_world_nrm);
			vec3 view_dir_w = normalize((INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz);
			float ndv = clamp(abs(dot(n_w, view_dir_w)), 0.0, 1.0);

			// 3D noise sculpted wispy condensation veil & vertical Mach-stem streaks.
			vec3 np = n_w * 4.6 + vec3(seed * 23.1, -age * 1.45, -seed * 14.3);
			float n1 = vnoise3(np);
			float n2 = vnoise3(np * 2.4 + vec3(n1 * 1.2, age * 0.95, -n1 * 0.85));
			float n3 = vnoise3(np * 5.2 + vec3(-n2 * 0.8, n1 * 0.7, seed * 7.1));
			float mist = n1 * 0.44 + n2 * 0.36 + n3 * 0.20;

			// Soft grazing silhouette feather: peaks on the mid-grazing condensation band (ndv ~ 0.30-0.55)
			// and feathers strictly to 0 at ndv -> 0 so the dome NEVER reads as a hard plastic bowl rim!
			float outer_feather = smoothstep(0.03, 0.36, ndv + (n1 - 0.5) * 0.14);
			float grazing_band = smoothstep(0.88, 0.24, ndv) * outer_feather;
			float inner_veil = smoothstep(0.08, 0.65, ndv) * 0.14;

			// Ragged 3D-eroded bottom skirt so ground transition dissolves organically into mist.
			float base_feather = smoothstep(0.03, 0.24, v_dome_y + (n1 - 0.5) * 0.16);
			float collar_mask = smoothstep(0.02, 0.12, v_dome_y + (n2 - 0.5) * 0.08)
				* (1.0 - smoothstep(0.18, 0.38, v_dome_y + (n1 - 0.5) * 0.14));
			float collar_boost = clamp(v_tint.a, 0.35, 1.35);
			float collar_vis = collar_mask * (0.28 + 0.72 * grazing_band) * collar_boost
				* smoothstep(0.32, 0.84, mist) * (0.32 + 0.58 * hum);

			// Adiabatic Wilson condensation veil gated by live humidity & strongly noise-eroded.
			float wilson_hum = smoothstep(0.24, 0.90, hum);
			float mist_erode = smoothstep(0.30, 0.82, mist);
			float shell_vis = base_feather * (grazing_band * 0.78 + inner_veil) * wilson_hum * mist_erode;

			float env = smoothstep(0.0, 0.12, age) * (1.0 - smoothstep(0.34, 1.0, age));
			vec3 base_vapor = mix(sky_horizon * 0.88, vec3(0.95, 0.97, 1.0), 0.68) * v_tint.rgb;
			vec3 lit_vapor = base_vapor * (sun_light * (0.42 + 0.58 * v_sun_shade) + sky_amb * 0.90);
			// Warm internal fireball scatter illuminating the underside/inside of the condensation veil.
			vec3 inner_glow = blast_bounce * mix(0.42, 0.92, 1.0 - v_dome_y) * 0.65;
			col = mix(lit_vapor * 0.72, lit_vapor * 1.05, v_sun_shade * 0.72 + mist * 0.28) + inner_glow;

			alpha = max(shell_vis * 0.68, collar_vis * 0.46) * env * op;
			// Wide soft ground fade (>= 3-9 m) eliminates any hard terrain intersection line.
			soft_m = mix(3.0, 9.0, smoothstep(0.04, 0.34, v_dome_y));
		} else {
			// Backward-compatible billboard fallback (existing QuadMesh caller before Wave 2).
			vec2 p = (UV - vec2(0.5)) * 2.0;
			float r = length(p);
			if (r > 1.0) {
				discard;
			}
			vec2 wp = p * 3.4 + vec2(seed * 23.1, -seed * 14.3);
			float n1 = vnoise(wp);
			float n2 = vnoise(wp * 2.25 + vec2(n1 * 1.2 - 0.5, age * 1.1));
			float n3 = vnoise(wp * 4.9 + vec2(-n2 * 0.9, n1 * 0.8));
			float mist = n1 * 0.46 + n2 * 0.34 + n3 * 0.20;

			float skirt_warp = (n1 - 0.5) * 0.36 + (n2 - 0.5) * 0.18;
			float hemi = smoothstep(-0.22, 0.42, -p.y + skirt_warp);
			vec2 q = p + vec2(n1 - 0.5, n2 - 0.5) * 0.16;
			float rw = length(q);
			float shell = smoothstep(0.28, 0.74, rw) * (1.0 - smoothstep(0.72, 0.98, rw));
			float cap = (1.0 - smoothstep(0.0, 0.92, rw)) * 0.22;
			float env = smoothstep(0.0, 0.14, age) * (1.0 - smoothstep(0.38, 1.0, age));

			vec3 mist_col = mix(sky_horizon * 0.88, vec3(0.95, 0.97, 1.0), 0.70) * (sky_amb * 0.95 + sun_light * 0.58);
			mist_col = mix(mist_col * 0.72, mist_col * 1.06, v_sun_shade * 0.75 + mist * 0.25) + blast_bounce * 0.55;
			col = mist_col;
			alpha = (shell * 0.92 + cap) * hemi * env * op * smoothstep(0.18, 0.86, mist) * mix(0.35, 1.0, hum);
			soft_m = 8.5;
		}
	} else {
		// Mode 2: Physical Kelvin blackbody HDR actinic detonation flash + turbulent HE fireball core.
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float r = length(p);
		if (r > 1.0) {
			discard;
		}

		float env = smoothstep(0.0, 0.035, age) * pow(max(0.0, 1.0 - age), 1.32);
		// Spec 0086 accessibility clamp on blinding actinic flash peaks.
		float flash_clamp = mix(1.0, 0.28, reduce_flashes);
		float exp_scale = clamp(hdr_emission_scale, 0.15, 6.0) * flash_clamp;

		float density_mask;
		float heat_norm;
		float soot_lum;

		if (use_baked_atlas) {
			// Early violent burst frames (0..26 of the 64-frame fireball flipbook).
			float frame_f = clamp(age * 26.0 + seed * 3.0, 0.0, 28.0);
			vec4 fb = sample_fireball_flipbook(UV, frame_f);
			float guard = (1.0 - smoothstep(0.76, 0.98, r)) * (1.0 - smoothstep(0.42, 0.90, p.y));
			soot_lum = fb.r;
			// Carve fiery orange-gold fissures inside wrapping dark charcoal soot so the
			// fireball never blows out into a solid flat white silhouette under AgX.
			float radial_core = 1.0 - smoothstep(0.10, 0.88, r);
			float fissure = smoothstep(0.24, 0.88, fb.g) * (0.42 + 0.58 * fb.b);
			heat_norm = clamp(pow(fissure, 1.25) * mix(0.55, 1.0, radial_core) * mix(1.05, 0.38, age), 0.0, 1.0);
			density_mask = fb.a * guard;
		} else {
			vec2 wp = p * 2.85 + vec2(seed * 31.7 + age * 0.5, -seed * 19.3 - age * 0.8);
			float n1 = vnoise(wp);
			float n2 = vnoise(wp * 2.25 + vec2(n1 * 1.15 - 0.5, -age * 1.4));
			float n3 = vnoise(wp * 4.8 + vec2(-n2 * 0.85, n1 * 0.85));
			float turb = n1 * 0.46 + n2 * 0.34 + n3 * 0.20;

			vec2 q = p + vec2(n1 - 0.5, n2 - 0.5) * 0.22;
			float rq = length(q);
			float guard = (1.0 - smoothstep(0.68, 0.97, r)) * (1.0 - smoothstep(0.36, 0.86, p.y));
			float outer = (1.0 - smoothstep(0.16, 0.94, rq)) * guard;
			float core = (1.0 - smoothstep(0.0, 0.62, rq)) * guard;
			float soot_veins = smoothstep(0.34, 0.84, turb);

			soot_lum = 0.30 + 0.70 * turb;
			heat_norm = clamp(pow(core * mix(1.08, 0.42, age) * (0.38 + 0.62 * soot_veins), 1.15), 0.0, 1.0);
			density_mask = outer * (0.58 + 0.42 * soot_veins);
		}

		// Map heat + age onto physical 4000 K -> 1000 K blackbody cooling curve with dark wrapping soot crust.
		float temp_bias = clamp(v_tint.a > 0.01 ? v_tint.a : 1.0, 0.55, 1.20);
		float peak_k = mix(3850.0, 1350.0, smoothstep(0.0, 0.92, age)) * temp_bias;
		float temp_k = mix(900.0, peak_k, heat_norm);
		vec3 bb_hdr = blackbody_kelvin_hdr(temp_k) * mix(vec3(1.0), v_tint.rgb, 0.30) * exp_scale * clamp(op * 0.45, 0.25, 1.25);

		// Thick dark charcoal soot crust wrapping the outer turbulent lobes around glowing fissures.
		vec3 soot_rim = vec3(0.032, 0.028, 0.025) * (0.45 + 0.55 * soot_lum) * (sun_light * 0.62 + sky_amb);
		float incand_w = smoothstep(0.14, 0.72, heat_norm * (1.0 - age * 0.30));
		col = mix(soot_rim, bb_hdr, incand_w);
		// Tight inner actinic flash nucleus only in the first ~100 ms (never washes out the outer rim).
		float actinic = (1.0 - smoothstep(0.0, 0.14, age)) * (1.0 - smoothstep(0.0, 0.36, r)) * heat_norm;
		col += vec3(1.0, 0.88, 0.58) * (actinic * 3.0 * exp_scale * clamp(op * 0.45, 0.2, 1.0));

		alpha = density_mask * env * clamp(op * 0.85, 0.0, 1.0);
		soft_m = 10.0;
	}

	// Reverse-Z safe soft intersection fade against opaque scene depth (skip for Mode 0 depth decal).
	if (!(mode < 0.5 && mode0_depth_decal)) {
		float scene_raw = texture(depth_texture, SCREEN_UV).r;
		if (scene_raw > 1e-4) {
			vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
			vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
			if (abs(scene_view.w) > 1e-6) {
				float scene_depth = -scene_view.z / scene_view.w;
				if (scene_depth > 0.0 && scene_depth < 15000.0) {
					float depth_diff = max(0.0, scene_depth + VERTEX.z);
					alpha *= smoothstep(0.0, soft_m, depth_diff);
				}
			}
		}
	}

	if (alpha <= 0.004) {
		discard;
	}
	apply_volumetric_cloud_overlay_unshaded(SCREEN_UV, col);
	ALBEDO = col;
	float max_a = mode < 0.5 ? 0.76 : (mode < 1.5 ? 0.44 : 0.96);
	ALPHA = clamp(alpha, 0.0, max_a);
}
