shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spec 0088 Phase 2 (upgrading Spec 0057 Layer 5): Cole/Glasstone hydrodynamic water
// detonation plume — instanced 3D open-cone/lathed water spire, parabolic droplet curtain,
// base spray dome, crown vent, and concentric surface foam rings with water_spire_8x8 atlas
// (plus deterministic procedural fallback), backlit Fresnel spray, blast bounce, and cloud overlay.
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// INSTANCE_CUSTOM: r = normAge (0..1),
//                  g = mode (0 = base spray dome,
//                            1 = hollow aerated water spire [3D lathed cone if use_3d_spire, else vertical billboard],
//                            2 = brief dark aerated crown gas vent,
//                            3 = water-surface aligned concentric foam ring,
//                            4 = 3D parabolic falling droplet curtain [when use_3d_spire = true]),
//                  b = seed (0..1),
//                  a = opacity (0..1).
// COLOR.rgb: optional sea-water / spray tint multiplier (default white 1,1,1).

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;

// Atmosphere & ADR-0040 physical lighting contract (zero hardcoded 1.4 divisor).
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform float sun_energy_ref = 1.4;
uniform float ambient_energy = 1.0;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);

// 3D lathed hydrodynamic spire toggle (false = legacy QuadMesh billboard fallback).
uniform bool use_3d_spire = false;

// Top-4 active analytic blast core bounce lights (world/RenderOrigin space).
uniform vec4 blast_light_pos_rad[4];    // xyz = pos (m), w = effective radius (m, <= 0 inactive)
uniform vec4 blast_light_col_energy[4]; // rgb = linear blackbody color, w = HDR bounce energy

// Phase 0 baked 8x8 water spire flipbook (R=foam/spray lum, G=jet streaks, B=droplet curtain, A=alpha).
uniform bool use_baked_atlas = false;
uniform sampler2D water_spire_atlas : filter_linear, repeat_disable;

#include "volumetric_cloud_overlay.gdshaderinc"
#include "cloud_shadow_map.gdshaderinc"

varying vec4 v_custom;
varying vec3 v_tint;
varying float v_sun_shade;
varying float v_top_shade;
varying float v_along;
varying vec3 v_world_pos;
varying vec3 v_world_nrm;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
		f.y);
}

vec4 sample_water_flipbook(vec2 cell_uv, float frame_f) {
	float fc = clamp(frame_f, 0.0, 62.999);
	float f0 = floor(fc);
	float f1 = min(f0 + 1.0, 63.0);
	float frac = fc - f0;
	vec2 safe_uv = clamp(cell_uv, vec2(0.015), vec2(0.985));
	vec2 uv0 = (vec2(mod(f0, 8.0), floor(f0 / 8.0)) + safe_uv) * 0.125;
	vec2 uv1 = (vec2(mod(f1, 8.0), floor(f1 / 8.0)) + safe_uv) * 0.125;
	return mix(texture(water_spire_atlas, uv0), texture(water_spire_atlas, uv1), frac);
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
		float wrap = clamp(dot(world_nrm, ldir) * 0.55 + 0.45, 0.20, 1.0);
		accum += blast_light_col_energy[i].rgb * (energy * att * wrap);
	}
	return accum;
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_tint = COLOR.rgb;
	float age = clamp(v_custom.r, 0.0, 1.0);
	float mode = v_custom.g;
	float seed = v_custom.b;
	vec3 sun_n = normalize(sun_dir);
	v_along = clamp(1.0 - UV.y, 0.0, 1.0);

	bool is_3d_mesh = use_3d_spire && (mode < 0.5 || (mode > 0.5 && mode < 1.5) || mode > 3.5);

	if (is_3d_mesh) {
		// Instanced 3D open-cone / lathed hydrodynamic spire (local Y in [0..1], XZ radial).
		vec3 p = VERTEX;
		float along = clamp(p.y, 0.0, 1.0);
		v_along = along;
		float az = atan(p.z, p.x);

		// Sculpt multi-jet vertical flutes + hydrodynamic radial/height bulge over lifetime.
		float flute = sin(az * 6.0 + seed * 19.3 + along * 2.2) * 0.11
			+ sin(az * 11.0 - seed * 31.7 - age * 3.5) * 0.06;

		if (mode < 0.5) {
			// Mode 0 (3D base spray dome): swells outward smoothly from waterline.
			float dome_bulge = 1.0 + sin(along * 3.14159) * 0.28 + flute * 0.65;
			p.xz *= dome_bulge;
			p.y *= mix(0.65, 1.08, smoothstep(0.0, 0.45, age));
		} else if (mode < 1.5) {
			// Mode 1 (3D hollow aerated water spire): broad base flare -> tapered jet -> fanning crown.
			float base_flare = mix(1.30, 0.55, pow(along, 0.62));
			float crown_fan = smoothstep(0.45, 1.0, along) * smoothstep(0.18, 0.85, age) * 0.58;
			float fall_bulge = smoothstep(0.32, 1.0, age) * (0.28 + 0.35 * along);
			p.xz *= max(0.22, (base_flare + crown_fan + fall_bulge) * (1.0 + flute));
			// Crown slumps slightly under gravity after peak rise.
			float sag = smoothstep(0.38, 1.0, age) * along * along * 0.22;
			p.y = max(0.0, p.y - sag);
		} else {
			// Mode 4 (3D parabolic falling droplet curtain): widens outward into a falling bell veil.
			float spread = mix(0.75, 1.65, pow(along, 0.75)) * (0.85 + 0.55 * age);
			float bell_arch = sin(along * 3.14159) * 0.32 * smoothstep(0.15, 0.85, age);
			p.xz *= (spread + bell_arch) * (1.0 + flute * 0.85);
			p.y = max(0.0, p.y * (1.0 - smoothstep(0.30, 1.0, age) * 0.38));
		}

		VERTEX = p;
		v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		v_world_nrm = normalize(mat3(MODEL_MATRIX) * normalize(NORMAL + vec3(p.x * 0.25, 0.15, p.z * 0.25)));
		v_sun_shade = clamp(dot(v_world_nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
		v_top_shade = clamp(v_world_nrm.y * 0.5 + 0.5, 0.0, 1.0);
	} else if (mode < 2.5) {
		// Legacy / billboard modes (0 = base dome, 1 = vertical spire quad, 2 = crown vent).
		vec3 center = MODEL_MATRIX[3].xyz;
		float sx = length(MODEL_MATRIX[0].xyz);
		float sy = length(MODEL_MATRIX[1].xyz);
		vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
		vec3 cam_up = mode > 0.5 && mode < 1.5 ? normalize(MODEL_MATRIX[1].xyz) : INV_VIEW_MATRIX[1].xyz;
		vec3 to_cam = normalize(INV_VIEW_MATRIX[3].xyz - center);
		if (mode > 0.5 && mode < 1.5) {
			vec3 side = cross(to_cam, cam_up);
			float sl = length(side);
			cam_right = sl > 1e-4 ? side / sl : INV_VIEW_MATRIX[0].xyz;
		}
		vec3 fwd = normalize(cross(cam_right, cam_up));
		MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
			vec4(cam_right * sx, 0.0),
			vec4(cam_up * sy, 0.0),
			vec4(fwd, 0.0),
			vec4(center, 1.0));
		v_world_pos = center + cam_right * (VERTEX.x * sx) + cam_up * (VERTEX.y * sy);
		vec3 nrm = normalize(cam_right * (VERTEX.x * 2.0) + cam_up * (VERTEX.y * 0.6) + fwd * 0.7);
		v_world_nrm = nrm;
		v_sun_shade = clamp(dot(nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
		v_top_shade = clamp(nrm.y * 0.5 + 0.5, 0.0, 1.0);
	} else {
		// Mode 3: water-surface aligned concentric foam ring.
		v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		v_world_nrm = normalize(MODEL_MATRIX[2].xyz);
		if (length(v_world_nrm) < 0.1) {
			v_world_nrm = vec3(0.0, 1.0, 0.0);
		}
		v_sun_shade = clamp(dot(v_world_nrm, sun_n) * 0.5 + 0.5, 0.35, 1.0);
		v_top_shade = 1.0;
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

	// Physical ADR-0040 lighting ratio + cloud shadow + backlit Fresnel sea-spray scatter + blast bounce.
	float sun_ratio = clamp(sun_energy / max(sun_energy_ref, 0.05), 0.03, 2.5);
	float cloud_shadow = sample_volumetric_cloud_shadow(v_world_pos);
	vec3 sun_n = normalize(sun_dir);
	vec3 sun_light = sun_color * sun_ratio * (1.0 - cloud_shadow * 0.78);
	float sky_day = smoothstep(0.0, 0.24, sun_ratio);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.25) * 0.48 * ambient_energy * mix(0.12, 1.0, sky_day);

	vec3 n_w = normalize(v_world_nrm);
	vec3 to_cam_w = normalize(INV_VIEW_MATRIX[3].xyz - v_world_pos);
	float ndv = abs(dot(n_w, to_cam_w));
	float fresnel = pow(clamp(1.0 - ndv, 0.0, 1.0), 2.1);
	// Forward Mie backlit sea-spray silver lining when looking toward the sun through mist.
	float back_mie = pow(clamp(dot(-to_cam_w, sun_n), 0.0, 1.0), 3.0);
	float spray_rim = fresnel * (0.28 + 0.72 * back_mie);
	vec3 blast_bounce = eval_blast_bounce(v_world_pos, n_w);

	vec3 spray_lit = vec3(0.93, 0.97, 1.0) * v_tint * (sun_light * (0.76 + 0.45 * spray_rim) + sky_amb * 0.55);
	vec3 spray_shadow = vec3(0.38, 0.47, 0.53) * v_tint * (0.45 + 0.55 * sky_amb * 1.9);

	vec3 col;
	float alpha;
	float soft_m = 1.5;

	if (mode < 0.5) {
		// 0: Base spray dome.
		if (use_3d_spire) {
			float along = v_along;
			float n1 = vnoise(vec2(UV.x * 10.0 + seed * 19.3, along * 4.5 - age * 2.2));
			float n2 = vnoise(vec2(UV.x * 20.0 - seed * 9.7, along * 8.5 + n1 * 0.7));
			float spray = n1 * 0.56 + n2 * 0.44;
			if (use_baked_atlas) {
				float frame_f = clamp(age * 42.0 + seed * 4.0, 0.0, 62.0);
				vec2 uA = vec2(fract(UV.x * 2.0), clamp(1.0 - along, 0.02, 0.98));
				vec2 uB = vec2(fract(UV.x * 2.0 + 0.5), clamp(1.0 - along, 0.02, 0.98));
				vec4 sA = sample_water_flipbook(uA, frame_f);
				vec4 sB = sample_water_flipbook(uB, min(frame_f + 5.0, 62.0));
				vec4 ws = mix(sA, sB, 0.5) + max(sA, sB) * 0.5;
				spray = clamp(ws.r * 0.70 + ws.g * 0.30, 0.0, 1.0);
			}
			float top_fade = 1.0 - smoothstep(0.52, 0.96, along + (1.0 - spray) * 0.28);
			float bot_fade = smoothstep(0.02, 0.16, along + (n1 - 0.5) * 0.10);
			// Feather grazing outer silhouette strictly to 0 with frothy noise (no hard dome shell).
			float edge_erode = smoothstep(0.08, 0.48, ndv + (spray - 0.5) * 0.34);
			float env = smoothstep(0.0, 0.06, age) * (1.0 - smoothstep(0.35, 1.0, age));
			col = mix(spray_shadow, spray_lit, clamp(v_sun_shade * 0.62 + spray * 0.38, 0.0, 1.0))
				+ blast_bounce * 0.55;
			alpha = top_fade * bot_fade * edge_erode * env * op * smoothstep(0.20, 0.84, spray);
			soft_m = 2.8;
		} else {
			vec2 p = (UV - 0.5) * 2.0;
			float r = length(p);
			if (r >= 1.0) discard;
			float n = vnoise(p * 3.5 + vec2(seed * 19.3, -age * 1.4));
			float n2 = vnoise(p * 7.2 + vec2(-seed * 9.7, n * 0.8));
			float hemi = smoothstep(-0.22, 0.14, -p.y);
			float edge = 1.0 - smoothstep(0.30, 0.98, r + (n - 0.5) * 0.18);
			float env = smoothstep(0.0, 0.06, age) * (1.0 - smoothstep(0.35, 1.0, age));
			col = mix(spray_shadow, spray_lit, clamp(v_sun_shade * 0.65 + n2 * 0.35, 0.0, 1.0))
				+ blast_bounce * 0.55;
			alpha = edge * hemi * env * op * (0.58 + 0.42 * n2);
		}
	} else if (mode < 1.5 || mode > 3.5) {
		// 1: Hollow aerated white water spire; 4: Parabolic falling droplet curtain.
		bool is_curtain = (mode > 3.5);
		float along = use_3d_spire ? v_along : clamp(1.0 - UV.y, 0.0, 1.0);
		float jet_lum = 0.6;
		float streaks = 0.6;
		float droplets = 0.0;
		float mask_alpha = 1.0;

		if (use_baked_atlas) {
			float frame_f = clamp(age * 60.0 + seed * 4.0, 0.0, 62.5);
			if (use_3d_spire) {
				// Dual-phase azimuthal wrap eliminates any 360-deg UV seam on the 3D lathed cone.
				vec2 uA = vec2(fract(UV.x * 2.0 + seed), clamp(1.0 - along, 0.015, 0.985));
				vec2 uB = vec2(fract(UV.x * 2.0 + 0.5 + seed), clamp(1.0 - along, 0.015, 0.985));
				vec4 sA = sample_water_flipbook(uA, frame_f);
				vec4 sB = sample_water_flipbook(uB, mod(frame_f + 7.0, 62.0));
				float wA = sin(uA.x * 3.14159);
				float wB = sin(uB.x * 3.14159);
				float wSum = max(wA + wB, 1e-4);
				vec4 ws = (sA * wA + sB * wB) / wSum;
				jet_lum = ws.r;
				streaks = ws.g;
				droplets = ws.b;
				mask_alpha = max(ws.a, max(sA.a, sB.a) * 0.72);
			} else {
				vec4 ws = sample_water_flipbook(UV, frame_f);
				jet_lum = ws.r;
				streaks = ws.g;
				droplets = ws.b;
				mask_alpha = ws.a;
			}
		} else {
			float scroll = is_curtain ? (age * 3.6) : (-age * 2.8);
			float u_coord = use_3d_spire ? (UV.x * 16.0) : (UV.x * 11.0);
			float s1 = vnoise(vec2(u_coord + seed * 29.1, along * 3.8 + scroll));
			float s2 = vnoise(vec2(u_coord * 2.1 - seed * 13.7, along * 8.2 + s1 * 0.75 + scroll * 1.4));
			streaks = s1 * 0.56 + s2 * 0.44;
			droplets = smoothstep(0.32, 0.85, s2) * smoothstep(0.15, 0.78, age);
			jet_lum = clamp(streaks * 0.75 + droplets * 0.35, 0.0, 1.0);
			if (!use_3d_spire) {
				float across = abs(UV.x - 0.5) * 2.0;
				float width = mix(0.95, 0.46, pow(along, 0.72)) * (0.85 + 0.30 * s1);
				mask_alpha = 1.0 - smoothstep(width * 0.45, width, across);
			}
		}

		// High-frequency vertical spray fingers erode grazing cone edges & crown into ragged splashes
		// (completely eliminates smooth pointy glass horns on 3D open-cone silhouettes!).
		float jet_fingers = vnoise(vec2(UV.x * 24.0 + seed * 17.3, along * 5.5 - age * 3.2));
		float fine_drops = vnoise(vec2(UV.x * 46.0 - seed * 29.7, along * 11.0 + age * (is_curtain ? 4.8 : -2.4)));
		float edge_noise = jet_fingers * 0.62 + fine_drops * 0.38;

		float top_feather = 1.0 - smoothstep(0.42, 0.96, along + (1.0 - streaks * 0.55 - edge_noise * 0.45) * 0.42);
		float bot_fade = smoothstep(0.0, 0.10, along + (jet_fingers - 0.5) * 0.08);
		float env = is_curtain
			? smoothstep(0.10, 0.26, age) * (1.0 - smoothstep(0.62, 1.0, age))
			: smoothstep(0.0, 0.04, age) * (1.0 - smoothstep(0.55, 1.0, age));

		// Invert grazing edge behavior: erode ndv -> 0 with ragged vertical spray streaks so edges
		// dissolve softly into spray droplets instead of outlining two sharp grazing spikes!
		float vol_rim = use_3d_spire
			? smoothstep(0.08, 0.56, ndv + (edge_noise - 0.48) * 0.42)
			: 1.0;
		float shade = clamp(v_sun_shade * 0.52 + jet_lum * 0.34 + v_top_shade * 0.14 + spray_rim * 0.24, 0.0, 1.0);
		vec3 core_tint = mix(spray_shadow * vec3(0.84, 0.93, 1.0), spray_lit, shade);
		col = core_tint + blast_bounce * 0.65;

		float density = is_curtain
			? (droplets * 0.72 + edge_noise * 0.36)
			: (0.48 + 0.52 * max(streaks, droplets * 0.72));
		alpha = mask_alpha * top_feather * bot_fade * vol_rim * env * op * density;
		soft_m = use_3d_spire ? 3.2 : 1.5;
	} else if (mode < 2.5) {
		// 2: Brief dark aerated gas/spray vent at the crown (never black smoke).
		vec2 p = (UV - 0.5) * 2.0;
		float r = length(p);
		if (r >= 1.0) discard;
		float n = vnoise(p * 3.2 + vec2(seed * 41.7, age * 1.1));
		float mask = 1.0 - smoothstep(0.18, 0.96, r + (n - 0.5) * 0.24);
		float env = smoothstep(0.0, 0.12, age) * (1.0 - smoothstep(0.32, 1.0, age));
		vec3 vent_col = mix(vec3(0.18, 0.22, 0.25), vec3(0.42, 0.46, 0.49), v_sun_shade * 0.7 + n * 0.3)
			* (sun_light * 0.65 + sky_amb * 0.5) + blast_bounce * 0.45;
		col = vent_col;
		alpha = mask * env * op * 0.58;
	} else {
		// 3: Persistent concentric white surface foam ring (Cartesian FBM — zero atan pinch/seam).
		vec2 p = (UV - 0.5) * 2.0;
		float r = length(p);
		if (r >= 1.0) discard;
		vec2 wp = p * 3.8 + vec2(seed * 15.1, -seed * 9.3);
		float n1 = vnoise(wp);
		float n2 = vnoise(wp * 2.35 + vec2(n1 * 1.15 - 0.5, -age * 1.4));
		float n3 = vnoise(wp * 5.2 + vec2(-n2 * 0.85, n1 * 0.90 + age * 0.8));
		float foam_noise = n1 * 0.46 + n2 * 0.34 + n3 * 0.20;

		float rw = r + (n1 - 0.5) * 0.18 + (n2 - 0.5) * 0.11;
		// Strict smooth radial feathering well inside quad bounds eliminates hard saucer rim.
		float outer_guard = 1.0 - smoothstep(0.58, 0.92, r);
		float outer_ring = smoothstep(mix(0.36, 0.58, age), mix(0.58, 0.74, age), rw)
			* (1.0 - smoothstep(0.66, 0.88, rw));
		float second_ring = smoothstep(mix(0.16, 0.38, age), mix(0.32, 0.50, age), rw)
			* (1.0 - smoothstep(mix(0.42, 0.58, age), mix(0.54, 0.70, age), rw)) * 0.52;
		float froth = smoothstep(0.32, 0.84, foam_noise);
		float inner_slick = (1.0 - smoothstep(0.06, 0.68, rw)) * (1.0 - age * 0.75) * 0.36 * froth;
		float env = smoothstep(0.0, 0.04, age) * (1.0 - smoothstep(0.36, 1.0, age));
		col = mix(spray_shadow, spray_lit, 0.72 + 0.28 * foam_noise) + blast_bounce * 0.55;
		alpha = ((outer_ring + second_ring) * froth * 0.78 + inner_slick) * outer_guard * env * op;
		soft_m = 0.65;
	}

	// Reverse-Z safe soft intersection fade against opaque scene depth.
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

	if (alpha <= 0.004) {
		discard;
	}
	apply_volumetric_cloud_overlay_unshaded(SCREEN_UV, col);
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.93);
}
