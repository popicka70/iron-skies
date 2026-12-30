// Opaque 3D stone, alpine cliff buttress, ridge crag, calcareous spur & talus boulder shader
// (Spec 0044 / ADR-0070 / Spec 0165 + 0167).
// Early-Z opaque (zero discard / zero ALPHA_SCISSOR): shrinks cleanly into rooted base past fade_end.
// Shares Spec 0165's BC7/BC5 rock_cliff_detail_arr & rock_cliff_normal_arr triplanar micro-relief
// so 3D crags blend invisibly into the underlying mountain bedrock walls.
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
// 1.0 = AlpineOutcropStreamer (INSTANCE_CUSTOM.rgb = linear lithology albedo,
//       a = 23-bit packed terrain normal XZ [16b] + rock_layer [2b] + has_strata [1b] + seed [4b]).
uniform float use_lithology_custom = 0.0;
// Node-to-world-render rotation basis (Identity in flat Europe; anchor tangent basis in --globe).
uniform mat3 outcrop_frame_basis = mat3(1.0);
// Shared Spec 0165 BC7 detail (R=albedo, G=height, B=crevice AO, A=water streaks) & BC5 normals.
uniform sampler2DArray rock_cliff_detail_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray rock_cliff_normal_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float rock_atlas_enabled = 0.0;

varying vec3 v_world_pos;
varying vec3 v_world_nrm;
varying vec3 v_terrain_nrm_ws;
varying vec3 v_albedo_custom;
varying float v_cam_dist;
varying float v_seed;
varying float v_rock_layer;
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

// Smooth triplanar weights matching terrain_rock.gdshaderinc.
vec3 smooth_triplanar_weights(vec3 n_w) {
	vec3 w = pow(max(abs(n_w) - 0.14, vec3(0.0)), vec3(3.5));
	w *= smoothstep(vec3(0.015), vec3(0.14), w);
	return w / max(w.x + w.y + w.z, 0.0001);
}

// Triplanar BC7/BC5 rock atlas sample matching terrain_rock.gdshaderinc's exact projection axes.
void sample_triplanar_outcrop_arr(
	float layer, vec3 pos, vec3 dpx, vec3 dpy, vec3 w, float scale, bool do_normal,
	out vec4 det_out, out vec3 pert_out
) {
	det_out = vec4(0.0);
	pert_out = vec3(0.0);
	if (w.x > 0.025) {
		vec2 uv = pos.zy * scale;
		vec2 du = dpx.zy * scale;
		vec2 dv = dpy.zy * scale;
		det_out += textureGrad(rock_cliff_detail_arr, vec3(uv, layer), du, dv) * w.x;
		if (do_normal) {
			vec2 t = textureGrad(rock_cliff_normal_arr, vec3(uv, layer), du, dv).rg * 2.0 - 1.0;
			pert_out += vec3(0.0, t.y, t.x) * w.x;
		}
	}
	if (w.y > 0.025) {
		vec2 uv = pos.xz * scale;
		vec2 du = dpx.xz * scale;
		vec2 dv = dpy.xz * scale;
		det_out += textureGrad(rock_cliff_detail_arr, vec3(uv, layer), du, dv) * w.y;
		if (do_normal) {
			vec2 t = textureGrad(rock_cliff_normal_arr, vec3(uv, layer), du, dv).rg * 2.0 - 1.0;
			pert_out += vec3(t.x, 0.0, t.y) * w.y;
		}
	}
	if (w.z > 0.025) {
		vec2 uv = pos.xy * scale;
		vec2 du = dpx.xy * scale;
		vec2 dv = dpy.xy * scale;
		det_out += textureGrad(rock_cliff_detail_arr, vec3(uv, layer), du, dv) * w.z;
		if (do_normal) {
			vec2 t = textureGrad(rock_cliff_normal_arr, vec3(uv, layer), du, dv).rg * 2.0 - 1.0;
			pert_out += vec3(t.x, t.y, 0.0) * w.z;
		}
	}
}

// Fallback procedural rock grain when rock_atlas_enabled == 0 (e.g. headless / missing textures).
float triplanar_rock_grain(vec3 wp, vec3 wn, float seed) {
	vec3 w = abs(wn);
	w = w / max(w.x + w.y + w.z, 1e-4);
	vec2 s_off = vec2(seed * 37.1, seed * 19.7);
	vec3 p = wp * 0.22;
	return vnoise2(p.xy + s_off) * w.z + vnoise2(p.zy - s_off) * w.x + vnoise2(p.xz + s_off.yx) * w.y;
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
		VERTEX = mix(vec3(0.0, -0.45, 0.0), VERTEX, s);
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
		float layer_i = mod(pk2, 4.0);
		float pk3 = floor(pk2 / 4.0);
		float strata_i = mod(pk3, 2.0);
		float seed_i = floor(pk3 / 2.0);
		v_rock_layer = clamp(layer_i, 0.0, 3.0);
		v_strata_w = clamp(strata_i, 0.0, 1.0);
		v_seed = clamp(seed_i / 15.0, 0.0, 1.0);
		vec2 tn_xz = vec2(qnx, qnz) * (2.0 / 255.0) - 1.0;
		float tn_y = sqrt(max(0.01, 1.0 - dot(tn_xz, tn_xz)));
		v_terrain_nrm_ws = normalize(outcrop_frame_basis * normalize(vec3(tn_xz.x, tn_y, tn_xz.y)));
	} else {
		v_albedo_custom = vec3(0.18, 0.175, 0.165);
		v_rock_layer = 0.0;
		v_strata_w = 0.0;
		v_seed = INSTANCE_CUSTOM.x;
		v_terrain_nrm_ws = vec3(0.0, 1.0, 0.0);
	}

	v_vtx_ao = COLOR.r;
	v_ledge_mask = COLOR.g;
	v_facet_var = COLOR.b;
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_nrm = normalize(MODEL_NORMAL_MATRIX * NORMAL);
}

void fragment() {
	vec3 to_frag = mat3(INV_VIEW_MATRIX) * VERTEX;
	vec3 frag_ws = CAMERA_POSITION_WORLD + to_frag;
	vec3 dpx = dFdx(frag_ws);
	vec3 dpy = dFdy(frag_ws);
	vec3 n_w = normalize(v_world_nrm);

	vec3 col;
	float rough;
	float spec = 0.18;
	float ao_out = 1.0;
	float wall_sun_occ = 1.0;

	if (use_lithology_custom > 0.5) {
		// Raised cavity floor (0.68..1.05) + gentle facet variation match terrain_rock.gdshaderinc 1:1
		// so sunlit Dolomite cream, Tatras silver granite, and Norway blue-slate never read darker.
		float cavity_mod = mix(0.68, 1.05, v_vtx_ao);
		float facet_mod = mix(0.92, 1.08, v_facet_var);

		if (rock_atlas_enabled > 0.5) {
			float layer = floor(v_rock_layer + 0.5);
			vec3 tri_w = smooth_triplanar_weights(n_w);
			// Gate BC5 normal perturbation < 1.9 km for Ultra normal-roughness pre-pass budget.
			float nrm_fade = 1.0 - smoothstep(1200.0, 1900.0, v_cam_dist);
			bool do_nrm = nrm_fade > 0.01;
			vec4 det;
			vec3 n_pert_ws;
			sample_triplanar_outcrop_arr(layer, frag_ws, dpx, dpy, tri_w, 1.0 / 12.0, do_nrm, det, n_pert_ws);

			// Match terrain_rock.gdshaderinc micro-albedo, crevice tint, and subtle vertical water streaks.
			float detail_str = 0.85 * (1.0 - smoothstep(1400.0, 2500.0, v_cam_dist) * 0.45);
			float alb_mod = mix(1.0, clamp(det.r * 2.04, 0.36, 1.60), detail_str);
			float crev_blend = clamp((1.0 - det.b) * 0.68 * detail_str, 0.0, 0.78);
			vec3 crevice_col = v_albedo_custom * vec3(0.32, 0.34, 0.38) * (0.76 + 0.48 * det.r);
			col = mix(v_albedo_custom * alb_mod, crevice_col, crev_blend);

			float streak_w = clamp(det.a * 0.42 * smoothstep(0.35, 0.75, 1.0 - abs(n_w.y)), 0.0, 0.52);
			col *= mix(vec3(1.0), vec3(0.28, 0.30, 0.34), streak_w);

			if (v_strata_w > 0.5) {
				float warp = (vnoise2(frag_ws.xz * 0.008 + vec2(v_seed * 11.0)) - 0.5) * 6.0;
				float sy = frag_ws.y + warp;
				float b1 = sin(sy * (6.283185 / 39.0) + 1.9);
				float b2 = sin(sy * (6.283185 / 14.5) + 3.1);
				col *= 1.0 + (0.065 * b1 + 0.045 * b2);
			}

			col *= cavity_mod * facet_mod * night_gain;
			rough = clamp(mix(0.94, 0.78, det.b * 0.65 + det.g * 0.25) - streak_w * 0.08, 0.76, 0.96);
			ao_out = mix(0.60, 1.0, v_vtx_ao * (0.48 + 0.52 * det.b));

			if (do_nrm && dot(n_pert_ws, n_pert_ws) > 0.00001) {
				n_pert_ws -= n_w * dot(n_pert_ws, n_w);
				vec3 view_pert = (VIEW_MATRIX * vec4(n_pert_ws * (1.02 * nrm_fade), 0.0)).xyz;
				NORMAL = normalize(NORMAL + view_pert);
			}
		} else {
			float grain = triplanar_rock_grain(frag_ws, n_w, v_seed);
			float grain_mod = mix(0.84, 1.14, grain);
			col = v_albedo_custom * (cavity_mod * facet_mod * grain_mod) * night_gain;
			rough = mix(0.82, 0.94, 1.0 - grain * 0.45);
			ao_out = mix(0.62, 1.0, v_vtx_ao);
		}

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

	float ragged_m = (vnoise2(frag_ws.xz * 0.0045) - 0.5) * 260.0;
	vec4 on_ground = ground_weather(frag_ws, ragged_m);
	float weather_wetness = on_ground.x;
	float weather_snow = on_ground.z;

	if (weather_wetness > 0.001) {
		col *= mix(1.0, 0.56, weather_wetness);
		rough = mix(rough, 0.26, weather_wetness * 0.78);
		spec = mix(spec, 0.42, weather_wetness * 0.65);
	}

	if (weather_snow > 0.001) {
		float ledge_gate = use_lithology_custom > 0.5
			? smoothstep(0.72, 0.90, n_w.y) * mix(0.28, 1.0, v_ledge_mask)
			: smoothstep(0.48, 0.86, n_w.y);
		float sn = clamp(weather_snow * ledge_gate, 0.0, 0.90);
		vec3 snow_albedo = vec3(0.74, 0.78, 0.85) * night_gain;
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
	AO_LIGHT_AFFECT = 0.32;
	FOG = atmo_fog_lit(to_frag, ALBEDO, cloud_lit);
	direct_sun = vec2(effective_lit * cloud_sun_light.x, SPECULAR);
}
