// Opaque 3D stone, alpine cliff buttress, ridge crag, stratified ledge & talus boulder shader
// (Spec 0044 / ADR-0070 / Spec 0167).
// Early-Z opaque (zero discard / zero ALPHA_SCISSOR): shrinks cleanly into rooted base past fade_end.
// Protected project-original shader (ADR-0015).
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "ground_weather.gdshaderinc"

uniform float agl_fade = 1.0;
uniform float fade_start = 175.0;
uniform float fade_end = 245.0;
uniform float night_gain = 1.0;
// 0.0 = legacy GroundClutterRing stones (INSTANCE_CUSTOM.x = seed),
// 1.0 = AlpineOutcropStreamer (INSTANCE_CUSTOM.rgb = linear albedo, a = 23-bit packed terrain normal XZ + strata + seed).
uniform float use_lithology_custom = 0.0;
// Node-to-world-render rotation basis (Identity in flat Europe; anchor tangent basis in --globe).
uniform mat3 outcrop_frame_basis = mat3(1.0);

varying vec3 v_world_pos;
varying vec3 v_world_nrm;
varying vec3 v_terrain_nrm_ws;
varying vec3 v_albedo_custom;
varying float v_cam_dist;
varying float v_seed;
varying float v_strata_w;
varying float v_vtx_ao;
varying float v_ledge_mask;
varying float v_facet_var;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float vnoise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = hash12(i);
	float b = hash12(i + vec2(1.0, 0.0));
	float c = hash12(i + vec2(0.0, 1.0));
	float d = hash12(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// Band-limited procedural triplanar rock grain & fracture micro-detail (no texture fetch).
float triplanar_rock_grain(vec3 wp, vec3 wn, float seed, float cam_d) {
	vec3 w = abs(wn);
	w = w / max(w.x + w.y + w.z, 1e-4);
	vec2 s_off = vec2(seed * 37.1, seed * 19.7);

	vec3 p_broad = wp * 0.22;
	float b_xy = vnoise2(p_broad.xy + s_off);
	float b_zy = vnoise2(p_broad.zy - s_off);
	float b_xz = vnoise2(p_broad.xz + s_off.yx);
	float broad = b_xy * w.z + b_zy * w.x + b_xz * w.y;

	float fine_w = 1.0 - smoothstep(400.0, 1600.0, cam_d);
	if (fine_w <= 0.01) {
		return broad;
	}
	vec3 p_fine = wp * 1.05;
	vec2 r_xy = vec2(p_fine.x * 0.80 - p_fine.y * 0.60, p_fine.x * 0.60 + p_fine.y * 0.80);
	vec2 r_zy = vec2(p_fine.z * 0.80 - p_fine.y * 0.60, p_fine.z * 0.60 + p_fine.y * 0.80);
	float f_xy = vnoise2(r_xy + s_off * 1.7);
	float f_zy = vnoise2(r_zy - s_off * 1.3);
	float f_xz = vnoise2(p_fine.xz + s_off * 0.9);
	float fine = f_xy * w.z + f_zy * w.x + f_xz * w.y;
	return mix(broad, broad * 0.56 + fine * 0.44, fine_w);
}

void vertex() {
	vec3 wp_origin = MODEL_MATRIX[3].xyz;
	float cam_d = length(wp_origin - CAMERA_POSITION_WORLD);
	v_cam_dist = cam_d;

	float dist_s = 1.0 - smoothstep(fade_start, fade_end, cam_d);
	float s = clamp(agl_fade * dist_s, 0.0, 1.0);
	if (s <= 0.01) {
		VERTEX = vec3(0.0, -5.0, 0.0);
	} else if (use_lithology_custom > 0.5) {
		VERTEX = mix(vec3(0.0, -0.40, 0.0), VERTEX, s);
	} else {
		VERTEX *= s;
	}

	if (use_lithology_custom > 0.5) {
		v_albedo_custom = INSTANCE_CUSTOM.rgb;
		float pk = floor(INSTANCE_CUSTOM.a + 0.5);
		float qnx = mod(pk, 256.0);
		float pk1 = floor(pk / 256.0);
		float qnz = mod(pk1, 256.0);
		float pk2 = floor(pk1 / 256.0);
		float strata_i = mod(pk2, 8.0);
		float seed_i = floor(pk2 / 8.0);
		v_strata_w = clamp(strata_i * 0.25, 0.0, 1.0);
		v_seed = clamp(seed_i / 15.0, 0.0, 1.0);
		vec2 tn_xz = vec2(qnx, qnz) * (2.0 / 255.0) - 1.0;
		float tn_y = sqrt(max(0.01, 1.0 - dot(tn_xz, tn_xz)));
		v_terrain_nrm_ws = normalize(outcrop_frame_basis * normalize(vec3(tn_xz.x, tn_y, tn_xz.y)));
	} else {
		v_albedo_custom = vec3(0.18, 0.175, 0.165);
		v_strata_w = 0.0;
		v_seed = INSTANCE_CUSTOM.x;
		v_terrain_nrm_ws = vec3(0.0, 1.0, 0.0);
	}

	v_vtx_ao = COLOR.r;
	v_ledge_mask = COLOR.g;
	v_facet_var = COLOR.b;
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_nrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 to_frag = mat3(INV_VIEW_MATRIX) * VERTEX;
	vec3 frag_ws = CAMERA_POSITION_WORLD + to_frag;

	vec3 col;
	float rough;
	float spec = 0.20;
	float ao_out = 1.0;
	float wall_sun_occ = 1.0;

	if (use_lithology_custom > 0.5) {
		float grain = triplanar_rock_grain(frag_ws, v_world_nrm, v_seed, v_cam_dist);
		float facet_mod = mix(0.76, 1.20, v_facet_var);
		float cavity_mod = mix(0.42, 1.08, v_vtx_ao);
		float grain_mod = mix(0.80, 1.18, grain);

		float strata_mod = 1.0;
		if (v_strata_w > 0.02) {
			float warp = (vnoise2(frag_ws.xz * 0.035 + vec2(v_seed * 13.0)) - 0.5) * 4.5;
			float band = sin((frag_ws.y + warp) * 1.15);
			float seam = smoothstep(-0.82, 0.40, band);
			strata_mod = mix(1.0, mix(0.64, 1.12, seam), v_strata_w * (1.0 - smoothstep(1100.0, 2400.0, v_cam_dist) * 0.45));
		}

		vec3 crevice_tint = mix(vec3(0.84, 0.89, 0.98), vec3(1.03, 1.01, 0.97), v_vtx_ao);
		col = v_albedo_custom * crevice_tint * (facet_mod * cavity_mod * grain_mod * strata_mod) * night_gain;
		rough = mix(0.80, 0.93, clamp(1.0 - grain * 0.45 + (1.0 - v_vtx_ao) * 0.25, 0.0, 1.0));
		spec = 0.18;
		ao_out = mix(0.38, 1.0, v_vtx_ao);

		// Physical mountain-wall self-shadowing: attenuate direct sunlight when the underlying cliff face
		// turns away from the sun so shadowed back-slopes never show bright glowing rock specks.
		float wall_ndl = dot(normalize(v_terrain_nrm_ws), atmo_sun.xyz);
		wall_sun_occ = smoothstep(-0.04, 0.20, wall_ndl);
	} else {
		float m = hash12(floor(v_world_pos.xz * 2.5 + v_seed * 31.0));
		vec3 stone_a = vec3(0.145, 0.140, 0.132);
		vec3 stone_b = vec3(0.225, 0.215, 0.195);
		col = mix(stone_a, stone_b, 0.35 + 0.65 * m) * night_gain;
		rough = mix(0.82, 0.94, m);
		spec = 0.18;
	}

	float frag_h = ground_height(frag_ws);
	float ragged_m = (vnoise2(frag_ws.xz * 0.0045) - 0.5) * 260.0;
	vec4 fresh_wx = vec4(0.0);
	if (ground_weather_area.w > 0.0) {
		vec2 wx_uv = (vec2(frag_ws.x, -frag_ws.z) - ground_weather_area.xy) * ground_weather_area.z + 0.5;
		fresh_wx = textureLod(ground_weather_map, wx_uv, 0.0);
		float cold = clamp((frag_h - ground_weather_levels.x) / GROUND_COLD_M, 0.0, 1.0);
		fresh_wx = vec4(fresh_wx.xy * (1.0 - cold), fresh_wx.z * cold, fresh_wx.w * (1.0 - cold));
	}
	float weather_wetness = fresh_wx.x;
	// Respect ground_weather_levels.w (winter share) & climatic snowline: in summer (.w ~ 0),
	// never frost rock tops white below 2,900 m MSL; in winter (.w -> 1), follow ground_weather_levels.y.
	float rock_snow_line = mix(
		max(ground_weather_levels.y, 2900.0),
		ground_weather_levels.y,
		smoothstep(0.05, 0.35, ground_weather_levels.w));
	float permanent_snow = 0.90 * smoothstep(-100.0, 380.0, frag_h + ragged_m - rock_snow_line);
	float weather_snow = max(fresh_wx.z, permanent_snow);

	if (weather_wetness > 0.001) {
		col *= mix(1.0, 0.56, weather_wetness);
		rough = mix(rough, 0.26, weather_wetness * 0.78);
		spec = mix(spec, 0.42, weather_wetness * 0.65);
	}

	if (weather_snow > 0.001) {
		float ledge_gate = use_lithology_custom > 0.5
			? smoothstep(0.72, 0.90, v_world_nrm.y) * mix(0.28, 1.0, v_ledge_mask)
			: smoothstep(0.48, 0.86, v_world_nrm.y);
		float sn = clamp(weather_snow * ledge_gate, 0.0, 0.90);
		vec3 snow_albedo = vec3(0.72, 0.76, 0.83) * night_gain;
		col = mix(col, snow_albedo, sn);
		rough = mix(rough, 0.68, sn);
		spec = mix(spec, 0.22, sn);
	}

	float cloud_lit = cloud_sun_share(frag_ws);
	float effective_lit = cloud_lit * wall_sun_occ;
	ALBEDO = col;
	ROUGHNESS = rough;
	SPECULAR = spec;
	AO = ao_out;
	AO_LIGHT_AFFECT = 0.38;
	FOG = atmo_fog_lit(to_frag, ALBEDO, cloud_lit);
	direct_sun = vec2(effective_lit * cloud_sun_light.x, SPECULAR);
}
