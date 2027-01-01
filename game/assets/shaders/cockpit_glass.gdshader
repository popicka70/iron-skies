shader_type spatial;
render_mode cull_disabled, shadows_disabled;

#include "res://assets/shaders/cockpit_rigid.gdshaderinc"
#include "res://assets/shaders/atmosphere.gdshaderinc"

// Shared optical combiner & cockpit glass shader across the 25 non-Spitfire-IX aircraft.
// Models physical dielectric Schlick Fresnel sky/horizon reflection, thin chamfered
// green-cyan optical border edge, and translucent warm-amber tungsten collimated reticle
// with soft optical bloom halo and ~10% rear-surface glass ghost reflection.

uniform vec3 tint : source_color = vec3(0.020, 0.048, 0.040);
uniform vec3 edge_tint : source_color = vec3(0.035, 0.135, 0.100);
uniform float opacity = 0.025;
uniform float env_refl_strength = 0.15;
uniform bool reflector = false;
uniform bool gyro_pattern = false;
uniform int ww1_tube_style = 0; // Spec 0188: 0=WW2 reflector, 1=Aldis 1x, 2=Oigee 1x, 3=Chretien 1x
uniform float weather_oil = 0.0; // Coupled from CanopyWeatherRig for rotary castor-oil lens fouling
uniform vec2 gyro_lead_rad = vec2(0.0, 0.0);
uniform float wingspan_stadia_rad = 0.030;
// Optional scene sky/sun/night reflection uniforms (safe midday defaults when unset).
uniform vec3 env_sky_zenith : source_color = vec3(0.15, 0.32, 0.62);
uniform vec3 env_sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 env_solar_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 env_ground_col : source_color = vec3(0.34, 0.34, 0.33);
uniform vec3 env_sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 env_sun_color : source_color = vec3(1.0, 0.94, 0.82);
uniform float env_low_sun = 0.0;
uniform float env_night = 0.0;
uniform vec3 env_moon_dir = vec3(0.350, 0.410, -0.842);
uniform float env_moon_illum = 0.0;

varying vec3 vertex_local;
varying vec3 eye_local;

float cg_hash3(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float cg_vnoise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = cg_hash3(i);
	float n100 = cg_hash3(i + vec3(1.0, 0.0, 0.0));
	float n010 = cg_hash3(i + vec3(0.0, 1.0, 0.0));
	float n110 = cg_hash3(i + vec3(1.0, 1.0, 0.0));
	float n001 = cg_hash3(i + vec3(0.0, 0.0, 1.0));
	float n101 = cg_hash3(i + vec3(1.0, 0.0, 1.0));
	float n011 = cg_hash3(i + vec3(0.0, 1.0, 1.0));
	float n111 = cg_hash3(i + vec3(1.0, 1.0, 1.0));
	return mix(
		mix(mix(n000, n100, f.x), mix(n010, n110, f.x), f.y),
		mix(mix(n001, n101, f.x), mix(n011, n111, f.x), f.y),
		f.z
	);
}

void vertex() {
	MODELVIEW_MATRIX[3] = cockpit_rigid_origin(MODELVIEW_MATRIX[3]);
	vertex_local = VERTEX;
	eye_local = (inverse(MODELVIEW_MATRIX) * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
}

void fragment() {
	// Spec 0188: WW1 1x hollow optical collimator lens (Aldis / Oigee / Chretien).
	// Clips the square ReflectorPane quad cleanly to the circular inner bore of SightOpticalTube,
	// draws a crisp dark etched ink infinity-collimated reticle (never amber tungsten glow!),
	// adds physical exit-pupil eyebox vignetting as head moves off-axis, subtle green optical
	// lens Fresnel reflection, and rotary castor-oil fouling via weather_oil.
	if (ww1_tube_style > 0) {
		vec2 d_uv = (UV - vec2(0.5)) * 2.0;
		float r_uv = length(d_uv);
		if (r_uv > 0.985) {
			discard;
		}
		vec3 ray = normalize(vertex_local - eye_local);
		vec2 angular = ray.xy / max(-ray.z, 0.01);
		float radius = length(angular);
		float aa = max(fwidth(radius), 0.00040);

		float ink = 0.0;
		if (ww1_tube_style == 1) {
			// British Aldis Mk II/III 1x: outer 100-mph ring (30 mrad), inner 50-mph ring (15 mrad),
			// crisp crosshairs & central aiming dot seated comfortably inside the bright bore center.
			float r_out = 1.0 - smoothstep(0.00072, 0.00072 + aa, abs(radius - 0.030));
			float r_in = 1.0 - smoothstep(0.00064, 0.00064 + aa, abs(radius - 0.015));
			float cross_h = (1.0 - smoothstep(0.00052, 0.00052 + aa, abs(angular.y)))
				* smoothstep(0.0050, 0.0068, abs(angular.x)) * (1.0 - smoothstep(0.038, 0.041, abs(angular.x)));
			float cross_v = (1.0 - smoothstep(0.00052, 0.00052 + aa, abs(angular.x)))
				* smoothstep(0.0050, 0.0068, abs(angular.y)) * (1.0 - smoothstep(0.038, 0.041, abs(angular.y)));
			float dot_c = 1.0 - smoothstep(0.00135, 0.00135 + aa, radius);
			ink = max(max(r_out, r_in), max(max(cross_h, cross_v), dot_c));
		} else if (ww1_tube_style == 2) {
			// German Oigee 1x: stepped German 3-post crossbars + fine 16.5 mrad ring + central sharp pip
			// (fits cleanly inside both Fokker Dr.I 29 mrad and Albatros D.Va 23.6 mrad bores).
			float ring = 1.0 - smoothstep(0.00058, 0.00058 + aa, abs(radius - 0.0165));
			float post_h = (1.0 - smoothstep(0.00110, 0.00110 + aa, abs(angular.y)))
				* smoothstep(0.008, 0.010, abs(angular.x)) * (1.0 - smoothstep(0.028, 0.031, abs(angular.x)));
			float post_b = (1.0 - smoothstep(0.00120, 0.00120 + aa, abs(angular.x)))
				* smoothstep(-0.029, -0.026, angular.y) * (1.0 - smoothstep(-0.005, -0.0035, angular.y));
			float fine_x = (1.0 - smoothstep(0.00045, 0.00045 + aa, min(abs(angular.x), abs(angular.y))))
				* (1.0 - smoothstep(0.016, 0.018, radius));
			float pip = 1.0 - smoothstep(0.00105, 0.00105 + aa, radius);
			ink = max(max(ring, max(post_h, post_b)), max(fine_x, pip));
		} else {
			// French Chretien 1x: delicate crosshair + dual concentric rings (8.5 & 15.5 mrad) + fine dot
			// (fits cleanly inside the slender 20.1 mrad Nieuport 17 Chretien bore).
			float r1 = 1.0 - smoothstep(0.00052, 0.00052 + aa, abs(radius - 0.0085));
			float r2 = 1.0 - smoothstep(0.00058, 0.00058 + aa, abs(radius - 0.0155));
			float cross_f = (1.0 - smoothstep(0.00042, 0.00042 + aa, min(abs(angular.x), abs(angular.y))))
				* (1.0 - smoothstep(0.018, 0.0195, radius));
			float pip = 1.0 - smoothstep(0.00095, 0.00095 + aa, radius);
			ink = max(max(r1, r2), max(cross_f, pip));
		}

		// Authentic narrow optical eyebox exit-pupil shadow vignette (soft circular rim + off-axis darkening).
		float eye_off = length(eye_local.xy - vertex_local.xy);
		float pupil_vig = smoothstep(0.76, 0.985, r_uv) * 0.68
			+ smoothstep(0.036, 0.095, eye_off) * 0.65;
		pupil_vig = clamp(pupil_vig, 0.0, 0.92);

		// Rotary castor-oil splatter/haze on exposed front objective lens.
		float oil_haze = 0.0;
		if (weather_oil > 0.005) {
			float on = cg_vnoise(vec3(UV * 18.0, 2.7)) * 0.65 + cg_vnoise(vec3(UV * 44.0, 7.1)) * 0.35;
			oil_haze = clamp(weather_oil * smoothstep(0.28, 0.78, on) * 0.68, 0.0, 0.62);
		}

		// Subtle greenish-cyan uncoated 1917 crown-glass tint + crisp black etched reticle.
		vec3 glass_col = mix(vec3(0.025, 0.068, 0.052), vec3(0.09, 0.058, 0.020), oil_haze);
		vec3 final_col = mix(glass_col, vec3(0.004, 0.004, 0.005), max(ink * 0.96, pupil_vig * 0.94));
		ALBEDO = final_col;
		METALLIC = 0.0;
		ROUGHNESS = mix(0.04, 0.38, oil_haze);
		SPECULAR = 0.65;
		CLEARCOAT = 0.45;
		CLEARCOAT_ROUGHNESS = 0.05;
		ALPHA = clamp(max(max(0.07 + 0.06 * r_uv * r_uv + oil_haze * 0.45, pupil_vig), ink * 0.92), 0.0, 0.95);
		EMISSION = vec3(0.0);
	} else {

	vec3 n = normalize(NORMAL);
	vec3 v = normalize(VIEW);
	// Handle double-sided panes cleanly so reflection vector always points outward.
	vec3 n_face = dot(n, v) >= 0.0 ? n : -n;
	float ndv = clamp(dot(n_face, v), 0.0, 1.0);

	// Physical dielectric Schlick Fresnel (crown glass / Perspex IOR ~ 1.50 -> F0 = 0.04).
	float fresnel = 0.04 + 0.96 * pow(1.0 - ndv, 4.2);

	// Analytic world-space sky/horizon/ground reflection tint.
	vec3 refl_view = reflect(-v, n_face);
	vec3 refl_world = normalize((INV_VIEW_MATRIX * vec4(refl_view, 0.0)).xyz);
	float elev = refl_world.y;
	vec3 sky_zenith = vec3(0.24, 0.44, 0.78);
	vec3 sky_horizon = vec3(0.76, 0.83, 0.90);
	vec3 ground_col = vec3(0.18, 0.21, 0.19);
	vec3 horiz_glint_col = vec3(0.88, 0.92, 0.98);
	float sun_glint = 0.0;
	float moon_glint = 0.0;
	if (env_low_sun > 0.001 || env_night > 0.001) {
		float atmo_blend = max(env_low_sun, env_night);
		vec3 sun_n = normalize(env_sun_dir);
		vec2 rh = refl_world.xz;
		vec2 sh = sun_n.xz;
		float rl = length(rh);
		float sl = length(sh);
		float cos_az = (rl > 1e-4 && sl > 1e-4) ? dot(rh / rl, sh / sl) : 0.0;
		float solar_az = smoothstep(-0.35, 0.90, cos_az);
		float horizon_gain = mix(1.48, 0.62, env_night);
		float zenith_gain = mix(1.55, 0.68, env_night);
		float ground_gain = mix(0.78, 0.50, env_night);
		float glint_gain = mix(1.65, 0.45, env_night);
		vec3 warm_horizon = mix(env_sky_horizon, env_solar_horizon, solar_az * 0.85) * horizon_gain;
		sky_zenith = mix(sky_zenith, env_sky_zenith * zenith_gain, atmo_blend);
		sky_horizon = mix(sky_horizon, warm_horizon, atmo_blend);
		ground_col = mix(ground_col, env_ground_col * ground_gain, atmo_blend);
		horiz_glint_col = mix(horiz_glint_col, env_solar_horizon * glint_gain, atmo_blend);
		float sdot = max(dot(refl_world, sun_n), 0.0);
		float day_sun_weight = env_low_sun * (1.0 - env_night);
		sun_glint = (pow(sdot, 36.0) * 0.55 + pow(sdot, 6.0) * 0.18) * day_sun_weight;
		if (env_night > 0.001 && env_moon_illum > 0.001) {
			vec3 moon_n = normalize(env_moon_dir);
			float mdot = max(dot(refl_world, moon_n), 0.0);
			moon_glint = (pow(mdot, 64.0) * 0.20 + pow(mdot, 12.0) * 0.03) * env_night * env_moon_illum;
		}
	}
	vec3 env_col = elev >= 0.0
		? mix(sky_horizon, sky_zenith, pow(clamp(elev, 0.0, 1.0), 0.55))
		: mix(sky_horizon * 0.72, ground_col, pow(clamp(-elev, 0.0, 1.0), 0.45));
	float horiz_band = exp(-pow(elev / 0.16, 2.0)) * (0.20 + 0.14 * env_low_sun) * mix(1.0, 0.28, env_night);
	env_col += horiz_glint_col * horiz_band + env_sun_color * sun_glint + vec3(0.76, 0.84, 0.98) * moon_glint;

	// Couple live physical atmosphere sky/cloud reflections on canopy panes (keep reflector combiner clear).
	if (!reflector && atmo_range.w > 0.0) {
		vec3 phys_sky = atmo_mirrored(refl_world);
		vec3 phys_mapped = phys_sky / (vec3(1.0) + phys_sky * 0.72);
		vec3 phys_col = elev >= 0.0
			? phys_mapped
			: mix(phys_mapped * 0.68, ground_col * mix(1.0, 0.30, env_night), pow(clamp(-elev, 0.0, 1.0), 0.45));
		env_col = mix(env_col, phys_col + env_sun_color * sun_glint + vec3(0.76, 0.84, 0.98) * moon_glint, 0.62);
	}

	// Ultra-subtle sun-facing Perspex micro-scratches on non-reflector glass only (reflector optics stay clear).
	float sun_scratch = 0.0;
	if (!reflector && env_night < 0.85) {
		vec3 view_world = normalize((INV_VIEW_MATRIX * vec4(-v, 0.0)).xyz);
		float toward_sun = pow(max(dot(view_world, normalize(env_sun_dir)), 0.0), 6.0) * (1.0 - env_night);
		if (toward_sun > 0.008) {
			vec3 p_a = vec3(vertex_local.x * 190.0 + vertex_local.y * 55.0, vertex_local.y * 16.0, vertex_local.z * 140.0);
			vec3 p_b = vec3(vertex_local.x * 42.0 - vertex_local.z * 175.0, vertex_local.y * 165.0, vertex_local.z * 18.0);
			float sc = max(smoothstep(0.85, 0.97, cg_vnoise(p_a)), smoothstep(0.86, 0.98, cg_vnoise(p_b)));
			sun_scratch = clamp(sc * toward_sun * 0.12, 0.0, 0.24);
		}
	}

	// Thin chamfered green-cyan optical border edge (~1.4% UV border, never a thick grey box).
	float uv_border = min(min(UV.x, 1.0 - UV.x), min(UV.y, 1.0 - UV.y));
	float edge = reflector ? (1.0 - smoothstep(0.002, 0.014, uv_border)) * 0.42 : 0.0;

	float mark = 0.0;
	if (reflector) {
		// Intersect the view ray with an infinity-collimated angular pattern locked to boresight (-Z).
		vec3 ray = normalize(vertex_local - eye_local);
		vec2 angular = ray.xy / max(-ray.z, 0.01);
		float radius = length(angular);
		float aa = max(fwidth(radius), 0.00042);

		// Secondary rear-surface optical combiner glass ghost reflection (~10% intensity).
		vec2 ang_g = angular + vec2(0.0015, -0.0013);
		float r_g = length(ang_g);

		float core = 0.0;
		float halo = 0.0;
		float ghost = 0.0;
		if (gyro_pattern) {
			// K-14A / Mk IIC / Sperry K-3 & K-4 virtual gyro-ring diamond pattern + central pip.
			// When gyro_lead_rad is (0, 0) and wingspan_stadia_rad is 0.030 (fighter defaults),
			// this produces bit-identical output to the original fighter K-14A reticle.
			vec2 gyro_ang = angular - clamp(gyro_lead_rad, vec2(-0.085), vec2(0.085));
			float gyro_r = length(gyro_ang);
			float stadia_r = clamp(wingspan_stadia_rad, 0.008, 0.095);
			float sector = PI / 3.0;
			float theta = atan(gyro_ang.y, gyro_ang.x);
			theta = mod(theta + sector * 0.5, sector) - sector * 0.5;
			vec2 local = gyro_r * vec2(cos(theta), sin(theta)) - vec2(stadia_r, 0.0);
			float diamond = abs(abs(local.x) + 1.4 * abs(local.y) - 0.0026);
			float pip = 1.0 - smoothstep(0.00145, 0.00145 + aa * 1.15, gyro_r);
			float ring_diamonds = 1.0 - smoothstep(0.00055, 0.00055 + aa, diamond);
			core = max(ring_diamonds, pip);
			halo = exp(-pow(length(local) / 0.0046, 2.0)) * 0.16
				+ exp(-pow(gyro_r / 0.0038, 2.0)) * 0.18;

			// Faint fixed gun-bore reference pip when gyro lead deflects away from boresight.
			float lead_mag = length(gyro_lead_rad);
			if (lead_mag > 0.0015) {
				float bore_pip = (1.0 - smoothstep(0.0011, 0.0011 + aa * 1.1, radius)) * 0.32;
				core = max(core, bore_pip);
			}

			vec2 gyro_ang_g = gyro_ang + vec2(0.0015, -0.0013);
			float gyro_r_g = length(gyro_ang_g);
			float theta_g = atan(gyro_ang_g.y, gyro_ang_g.x);
			theta_g = mod(theta_g + sector * 0.5, sector) - sector * 0.5;
			vec2 local_g = gyro_r_g * vec2(cos(theta_g), sin(theta_g)) - vec2(stadia_r, 0.0);
			float diamond_g = abs(abs(local_g.x) + 1.4 * abs(local_g.y) - 0.0026);
			ghost = max(1.0 - smoothstep(0.00085, 0.00085 + aa * 1.3, diamond_g),
				1.0 - smoothstep(0.0016, 0.0016 + aa * 1.3, gyro_r_g)) * 0.10;
		} else {
			// Classic reflector sight: sighting ring + clean stadia cross + central pip.
			float ring = 1.0 - smoothstep(0.00078, 0.00078 + aa, abs(radius - 0.024));
			float cross = (1.0 - smoothstep(0.00068, 0.00068 + aa, min(abs(angular.x), abs(angular.y))))
				* (1.0 - smoothstep(0.011, 0.013, radius));
			float pip = 1.0 - smoothstep(0.0013, 0.0013 + aa * 1.1, radius);
			core = max(max(ring, cross), pip);
			halo = exp(-pow((radius - 0.024) / 0.0032, 2.0)) * 0.14
				+ exp(-pow(radius / 0.0036, 2.0)) * 0.18;
			ghost = (1.0 - smoothstep(0.0010, 0.0010 + aa * 1.4, abs(r_g - 0.024))) * 0.10;
		}

		mark = clamp(core + halo + ghost, 0.0, 1.0);
		// Clip cleanly inside the chamfered physical combiner glass aperture.
		mark *= 1.0 - smoothstep(0.0, 0.018, 0.018 - uv_border);
	}

	ALBEDO = mix(tint, edge_tint, clamp(edge * 1.5, 0.0, 1.0));
	METALLIC = 0.0;
	ROUGHNESS = reflector ? 0.022 : 0.040;
	SPECULAR = reflector ? 0.55 : 0.90;
	CLEARCOAT = reflector ? 0.30 : 0.85;
	CLEARCOAT_ROUGHNESS = 0.028;

	if (reflector) {
		float dawn_dim = mix(1.0, 0.72, env_low_sun) * mix(1.0, 0.72, env_night);
		float alpha_comb = 0.005 + 0.060 * fresnel + edge * 0.34;
		// Translucent warm-amber tungsten optical reflection (never an opaque decal sticker).
		ALPHA = clamp(max(alpha_comb, mark * 0.72 * dawn_dim), 0.0, 0.88);
		EMISSION = env_col * (env_refl_strength * fresnel)
			+ vec3(1.55, 0.50, 0.08) * (mark * dawn_dim);
	} else {
		ALPHA = clamp(opacity + 0.24 * fresnel + sun_scratch * 0.36, 0.0, 0.42);
		EMISSION = env_col * (env_refl_strength * mix(0.65, 1.15, clamp(fresnel * 1.4, 0.0, 1.0)))
			+ env_sun_color * (sun_scratch * 1.05);
	}
	}
}
