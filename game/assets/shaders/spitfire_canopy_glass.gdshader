shader_type spatial;
render_mode cull_disabled, shadows_disabled;

#include "res://assets/shaders/cockpit_rigid.gdshaderinc"
#include "res://assets/shaders/canopy_rain.gdshaderinc"
#include "res://assets/shaders/atmosphere.gdshaderinc"
#include "res://assets/shaders/ground_weather.gdshaderinc"

// Dedicated showcase optical glass & Mk II reflector-sight combiner shader for
// Spitfire LF Mk IX (both interior cockpit glazing and exterior Canopy hood).
// Protected project-original shader (ADR-0015).
// Uses dark optical absorption (zero milky diffuse alpha box) paired with true
// world-space Schlick Fresnel sky/horizon environment reflection and delicate
// chamfered optical edge refraction.

uniform vec3 optical_tint : source_color = vec3(0.020, 0.045, 0.038);
uniform vec3 edge_tint : source_color = vec3(0.035, 0.13, 0.095);
uniform float base_opacity = 0.012;
uniform float fresnel_gain = 0.34;
uniform float env_refl_strength = 0.24;
uniform float glass_roughness = 0.035;
uniform float edge_strength = 0.0;
uniform float grime_strength = 0.015;
uniform bool reflector = false;
uniform bool exterior_mode = false;
uniform sampler2D local_refl_tex : source_color, filter_linear, repeat_enable;
uniform float local_refl_strength = 0.0;
// Optional scene sky/sun/night reflection uniforms (populated by SkyAtmosphereApplier).
// Defaults keep midday (env_low_sun == 0.0, env_night == 0.0) bit-identical to the pre-existing cool sky.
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
// Cockpit canopy weather FX uniforms (driven by CanopyWeatherFxModel on exterior-facing
// interior canopy glazing only; default 0.0 preserves clear/midday & Gallery bit-identically).
uniform float weather_rain = 0.0;
uniform float weather_stretch = 0.0;
uniform float weather_frost = 0.0;
uniform float weather_cloud_mist = 0.0;
uniform float weather_oil = 0.0;
uniform float weather_flash = 0.0;
uniform float weather_time = 0.0;
// Where the air meets the glass, turned by sideslip (x, right) and angle of attack (y, down), radians.
uniform vec2 weather_flow = vec2(0.0);
uniform vec3 weather_eye_ref = vec3(0.0, 0.72, 0.05);
// Glass behind this z (m, mesh space) went with the rear fuselage; only set on glass that also reaches the front.
instance uniform float lost_behind_z : instance_index(4) = 1000.0;

varying vec3 vertex_local;
varying vec3 eye_local;
varying vec3 world_pos;

float hash3(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float vnoise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash3(i);
	float n100 = hash3(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash3(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash3(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash3(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash3(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash3(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash3(i + vec3(1.0, 1.0, 1.0));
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
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	if (vertex_local.z > lost_behind_z) {
		discard;
	}
	vec3 n = normalize(NORMAL);
	vec3 v = normalize(VIEW);
	// Handle double-sided panes cleanly so reflection vector always points outward
	vec3 n_face = dot(n, v) >= 0.0 ? n : -n;
	float ndv = clamp(dot(n_face, v), 0.0, 1.0);

	// True dielectric Schlick Fresnel (Perspex / crown glass IOR ~ 1.50 -> F0 = 0.04)
	float fresnel = 0.04 + 0.96 * pow(1.0 - ndv, 4.2);

	// Analytic world-space sky-to-horizon environment reflection (coupled to scene sun/sky).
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
		sun_glint = (pow(sdot, 36.0) * 0.65 + pow(sdot, 6.0) * 0.22) * day_sun_weight;
		if (env_night > 0.001 && env_moon_illum > 0.001) {
			vec3 moon_n = normalize(env_moon_dir);
			float mdot = max(dot(refl_world, moon_n), 0.0);
			moon_glint = (pow(mdot, 64.0) * 0.22 + pow(mdot, 12.0) * 0.035) * env_night * env_moon_illum;
		}
	}
	vec3 env_col = elev >= 0.0
		? mix(sky_horizon, sky_zenith, pow(clamp(elev, 0.0, 1.0), 0.55))
		: mix(sky_horizon * 0.72, ground_col, pow(clamp(-elev, 0.0, 1.0), 0.45));
	// Soft horizon glint band along curved Perspex dome
	float horiz_band = exp(-pow(elev / 0.16, 2.0)) * (0.22 + 0.16 * env_low_sun) * mix(1.0, 0.28, env_night);
	env_col += horiz_glint_col * horiz_band + env_sun_color * sun_glint + vec3(0.76, 0.84, 0.98) * moon_glint;

	// Couple live physical atmosphere sky/cloud reflections on canopy glazing (keep reflector combiner clear).
	if (!reflector && atmo_range.w > 0.0) {
		vec3 phys_sky = atmo_mirrored(refl_world);
		vec3 phys_mapped = phys_sky / (vec3(1.0) + phys_sky * 0.72);
		vec3 phys_col = elev >= 0.0
			? phys_mapped
			: mix(phys_mapped * 0.68, ground_col * mix(1.0, 0.30, env_night), pow(clamp(-elev, 0.0, 1.0), 0.45));
		float sdot_day = max(dot(refl_world, normalize(env_sun_dir)), 0.0);
		float day_glint = pow(sdot_day, 64.0) * 0.32 * (1.0 - env_night);
		env_col = mix(env_col, phys_col + env_sun_color * max(sun_glint, day_glint) + vec3(0.76, 0.84, 0.98) * moon_glint, 0.62);
	}

	// Aircraft-local reflection of the Spitfire's cowling, camo wings, roundels, and
	// cockpit instrument panel/coaming (baked 512x256 RGBA equirectangular panorama in
	// aircraft-local frame; alpha=0 keeps open sky reflections live in world space).
	float local_hit = 0.0;
	if (!reflector && local_refl_strength > 0.001) {
		// Canopy meshes carry pure rigid-body rotation+translation in MODEL_MATRIX.
		vec3 refl_local = normalize(transpose(mat3(MODEL_MATRIX)) * refl_world);
		float phi = atan(refl_local.x, -refl_local.z);
		float theta = asin(clamp(refl_local.y, -1.0, 1.0));
		vec2 env_uv = vec2(0.5 + phi * 0.15915494, 0.5 - theta * 0.31830989);
		vec4 local_sample = texture(local_refl_tex, env_uv);
		float local_night_strength = mix(1.0, 0.40, env_night);
		float local_night_luma = mix(1.0, 0.07, env_night);
		local_hit = clamp(local_sample.a * local_refl_strength * local_night_strength, 0.0, 1.0);
		vec3 local_col = local_sample.rgb * (exterior_mode ? 1.45 : 1.75) * local_night_luma;
		env_col = mix(env_col, local_col, local_hit);
	}

	// Very delicate chamfered optical edge on thick armoured windscreen / combiner rim only
	float uv_border = min(min(UV.x, 1.0 - UV.x), min(UV.y, 1.0 - UV.y));
	float edge = edge_strength > 0.001
		? (1.0 - smoothstep(0.002, 0.016, uv_border)) * edge_strength
		: 0.0;

	// Barely-there continuous Perspex micro-haze & sun-facing wipe/polishing micro-scratches (Spec 0080).
	float micro_haze = 0.0;
	float sun_scratch = 0.0;
	if (!reflector && grime_strength > 0.001) {
		float n1 = vnoise(vertex_local * 24.0);
		float n2 = vnoise(vertex_local * 88.0);
		micro_haze = smoothstep(0.60, 0.92, n1 * 0.65 + n2 * 0.35) * grime_strength;
		if (!exterior_mode && env_night < 0.85) {
			vec3 view_world = normalize((INV_VIEW_MATRIX * vec4(-v, 0.0)).xyz);
			float toward_sun = pow(max(dot(view_world, normalize(env_sun_dir)), 0.0), 6.0) * (1.0 - env_night);
			if (toward_sun > 0.008) {
				vec3 p_a = vec3(vertex_local.x * 190.0 + vertex_local.y * 55.0, vertex_local.y * 16.0, vertex_local.z * 140.0);
				vec3 p_b = vec3(vertex_local.x * 42.0 - vertex_local.z * 175.0, vertex_local.y * 165.0, vertex_local.z * 18.0);
				float swirl_r = length(vertex_local.xy - vec2(0.0, 0.72)) * 220.0 + vertex_local.z * 28.0;
				float sc_arc = smoothstep(0.88, 0.99, sin(swirl_r) * 0.5 + 0.5) * smoothstep(0.62, 0.88, n2);
				float sc = max(max(smoothstep(0.84, 0.97, vnoise(p_a)), smoothstep(0.86, 0.98, vnoise(p_b))), sc_arc * 0.82);
				sun_scratch = clamp((sc * 0.88 + smoothstep(0.76, 0.95, n2) * 0.28) * toward_sun * 0.14, 0.0, 0.26);
			}
		}
	}

	float mark = 0.0;
	if (reflector) {
		// Virtual infinity-collimated RAF Mk II* (GM2) reflector sight reticle.
		// Locked to the aircraft boresight (-Z in cockpit local frame) so it
		// tracks target boresight as the pilot's head moves and clips cleanly at
		// the physical reflector glass aperture.
		vec3 ray = normalize(vertex_local - eye_local);
		vec2 ang = ray.xy / max(-ray.z, 0.01);
		float r = length(ang);
		float aa = max(fwidth(r), 0.00042);

		// Primary RAF Mk II* reticle: central aiming pip, open inner clear zone,
		// 0.034 rad sighting ring, horizontal stadia & wingspan bars, vertical ticks.
		float dot_pip = 1.0 - smoothstep(0.0015, 0.0015 + aa * 1.15, r);
		float ring = 1.0 - smoothstep(0.00078, 0.00078 + aa, abs(r - 0.034));
		float h_bar = (1.0 - smoothstep(0.00066, 0.00066 + aa, abs(ang.y)))
			* smoothstep(0.009, 0.011, abs(ang.x))
			* (1.0 - smoothstep(0.056, 0.060, abs(ang.x)));
		float v_bar = (1.0 - smoothstep(0.00066, 0.00066 + aa, abs(ang.x)))
			* smoothstep(0.009, 0.011, abs(ang.y))
			* (1.0 - smoothstep(0.043, 0.046, abs(ang.y)));
		// Subtle wingspan range-gate ticks along the horizontal bar (at +/- 0.019 rad)
		float span_tick = (1.0 - smoothstep(0.00065, 0.00065 + aa, abs(abs(ang.x) - 0.019)))
			* (1.0 - smoothstep(0.0032, 0.0040, abs(ang.y)));

		float core = max(max(dot_pip, ring), max(max(h_bar, v_bar), span_tick));

		// Soft optical lens bloom + faint 10% secondary rear-surface glass ghost reflection
		vec2 ang_g = ang + vec2(0.0015, -0.0013);
		float r_g = length(ang_g);
		float ghost_ring = (1.0 - smoothstep(0.0011, 0.0011 + aa * 1.4, abs(r_g - 0.034))) * 0.11;
		float halo = (exp(-pow((r - 0.034) / 0.0034, 2.0)) * 0.14
			+ exp(-pow(r / 0.0038, 2.0)) * 0.18);

		mark = clamp(core + halo + ghost_ring, 0.0, 1.0);
		// Clip cleanly inside the chamfered physical combiner glass edges
		mark *= 1.0 - smoothstep(0.0, 0.020, 0.020 - uv_border);
	}

	vec3 col = mix(optical_tint, edge_tint, clamp(edge * 1.5, 0.0, 1.0));
	ALBEDO = col;
	METALLIC = 0.0;
	ROUGHNESS = clamp(glass_roughness + micro_haze * 2.0, 0.015, 0.24);
	SPECULAR = exterior_mode ? 1.0 : (reflector ? 0.55 : 0.95);
	CLEARCOAT = reflector ? 0.30 : 1.0;
	CLEARCOAT_ROUGHNESS = exterior_mode ? 0.020 : 0.030;

	// Physical dielectric Fresnel optics under blend_mix:
	// blend_mix computes: ALPHA * (ALBEDO_lit + EMISSION) + (1 - ALPHA) * background.
	// Because ALPHA already scales by Fresnel reflectance R(theta), avoid multiplying
	// EMISSION by R(theta) a second time (which squared reflections away to R^2).
	if (reflector) {
		float dawn_dim = mix(1.0, 0.72, env_low_sun) * mix(1.0, 0.72, env_night);
		float alpha_comb = 0.005 + 0.060 * fresnel + edge * 0.34;
		// Translucent optical tungsten reflection (not an opaque solid HUD sticker)
		ALPHA = clamp(max(alpha_comb, mark * 0.72 * dawn_dim), 0.0, 0.88);
		EMISSION = env_col * (env_refl_strength * fresnel)
			+ vec3(1.55, 0.50, 0.08) * (mark * dawn_dim);
	} else {
		// Local airframe/panel hits add subtle physical grazing reflectivity on curved Perspex
		float refl_amount = fresnel + local_hit * (exterior_mode ? 0.16 : 0.12) * (0.45 + 0.55 * fresnel);
		float alpha_glass = base_opacity + fresnel_gain * refl_amount + edge * 0.28 + micro_haze * 0.45 + sun_scratch * 0.40;
		float final_alpha = clamp(alpha_glass, 0.0, exterior_mode ? 0.68 : 0.42);
		// Weight EMISSION so screen-space reflection equals ~env_refl_strength * R(theta) * env_col
		float refl_gain = env_refl_strength * mix(0.65, 1.15, clamp(fresnel * 1.4 + local_hit * 0.45, 0.0, 1.0));
		vec3 final_emission = env_col * refl_gain + env_sun_color * (sun_scratch * 1.10);

		// Exterior canopy rain sheen when active rain hits the aircraft (zero cost when dry).
		if (exterior_mode && ground_weather_area.w > 0.0) {
			vec4 ext_wx = ground_weather(world_pos, 0.0);
			float ext_wet = clamp(ext_wx.w * 0.90 + ext_wx.x * smoothstep(80.0, 5.0, max(world_pos.y, 0.0)) * 0.50, 0.0, 1.0);
			if (ext_wet > 0.01) {
				ROUGHNESS = mix(ROUGHNESS, 0.010, ext_wet * 0.85);
				final_alpha = clamp(final_alpha + ext_wet * 0.08 * fresnel, 0.0, 0.72);
				final_emission += env_col * (0.18 * ext_wet * fresnel);
			}
		}

		if (!exterior_mode && (weather_rain > 0.001 || weather_frost > 0.001 || weather_cloud_mist > 0.001 || weather_oil > 0.001)) {
			// Scene-coupled optical illumination for water glints and frost crystals
			float night_dim = mix(1.0, 0.24, env_night);
			vec3 wx_sky = mix(sky_horizon, env_sky_horizon * 1.15, 0.45) * night_dim;
			vec3 wx_flash_col = vec3(0.86, 0.93, 1.00) * weather_flash;

			if (weather_rain > 0.001) {
				vec4 rain_fx = wx_eval_rain_3d(
					vertex_local, weather_eye_ref, weather_time, weather_rain, weather_stretch, weather_flow);
				float body = clamp(rain_fx.x, 0.0, 1.0);
				float dark_rim = clamp(rain_fx.y, 0.0, 1.0);
				float caustic = clamp(rain_fx.z, 0.0, 1.0);
				float spec_glint = clamp(rain_fx.w, 0.0, 1.0);
				float rain_vis = smoothstep(0.0, 0.18, weather_rain);

				// True refractive liquid water optics: transparent droplet interior, crisp dark
				// contact meniscus, glowing lower refracted sky caustic, and pinpoint upper sparkle.
				vec3 glint_col = mix(wx_sky * 1.35, env_sun_color * 1.45 * night_dim, 0.32) + wx_flash_col * 1.15;
				ALBEDO = mix(ALBEDO, vec3(0.008, 0.014, 0.018), clamp(dark_rim * 0.90 * rain_vis, 0.0, 0.90));
				ROUGHNESS = mix(ROUGHNESS, 0.012, body * rain_vis * 0.90);
				// Dampen diffuse sky reflection along the dark refractive meniscus so beads pop cleanly
				final_emission *= (1.0 - dark_rim * 0.62 * rain_vis);
				final_emission += glint_col * (spec_glint * 1.55 + caustic * 0.78 + dark_rim * 0.12 * weather_flash) * rain_vis;
				float drop_alpha = (dark_rim * 0.34 + body * 0.03 + spec_glint * 0.42 + caustic * 0.26) * rain_vis;
				final_alpha = clamp(final_alpha + drop_alpha, 0.0, 0.68);
			}

			if (weather_frost > 0.001) {
				// Keep a wide forward and side sightline cone (-Z) 100% frost-free for aiming,
				// landing, and situational awareness while lacy ice crystals kiss only the outer edges.
				vec3 view_ray = normalize(vertex_local - eye_local);
				float fwd_align = clamp(-view_ray.z, 0.0, 1.0);
				float upper_bias = max(view_ray.y - 0.24, 0.0) * 0.20;
				float central_clear = smoothstep(0.56, 0.84, fwd_align - upper_bias);
				float periphery = 1.0 - central_clear;

				if (periphery > 0.01) {
					vec3 d_ang = normalize(vertex_local - weather_eye_ref);
					float f_macro = vnoise(d_ang * 14.0) * 0.58 + vnoise(d_ang * 34.0) * 0.42;
					float c1 = 1.0 - abs(vnoise(d_ang * 78.0 + vec3((f_macro - 0.5) * 3.0)) * 2.0 - 1.0);
					float c2 = 1.0 - abs(vnoise(d_ang * 185.0 + vec3(c1 * 1.8)) * 2.0 - 1.0);
					float c3 = 1.0 - abs(vnoise(d_ang * 340.0 + vec3(c2 * 1.2)) * 2.0 - 1.0);
					float crystal = pow(c1, 2.8) * 0.48 + pow(c2, 3.2) * 0.34 + pow(c3, 3.5) * 0.18;

					float edge_falloff = pow(periphery, 1.55);
					float drive = edge_falloff * weather_frost * 0.88;
					float rime = smoothstep(0.70 - drive * 0.38, 0.94 - drive * 0.26, f_macro * 0.50 + crystal * 0.68)
						* smoothstep(0.06, 0.34, periphery)
						* smoothstep(0.0, 0.14, weather_frost);
					float fern_edge = pow(c2, 4.0) * rime;
					float sparkle = pow(c3, 5.0) * rime;
					vec3 frost_col = vec3(0.84, 0.91, 0.98) * (0.45 + 0.55 * clamp(length(wx_sky) * 0.72, 0.18, 1.0))
						+ wx_flash_col * 0.40;
					ALBEDO = mix(ALBEDO, frost_col * 0.80, rime * 0.65);
					ROUGHNESS = mix(ROUGHNESS, 0.48, rime);
					final_alpha = clamp(final_alpha + rime * (0.16 + 0.12 * crystal + 0.08 * fern_edge), 0.0, 0.34);
					final_emission = mix(final_emission, frost_col * (0.36 + 0.32 * crystal + 0.42 * sparkle), rime * 0.54);
				}
			}

			if (weather_cloud_mist > 0.001) {
				// Subtle peripheral condensation wisps when flying through moist dense cumulus:
				// strictly outside a wide forward sightline cone so the K-14 / Revi / Mk II*
				// reflector reticle stays 100% clear with zero bloom or obstruction.
				vec3 m_ray = normalize(vertex_local - eye_local);
				float m_fwd = clamp(-m_ray.z, 0.0, 1.0);
				float m_up = max(m_ray.y - 0.22, 0.0) * 0.18;
				float m_clear = smoothstep(0.62, 0.88, m_fwd - m_up);
				float m_periph = 1.0 - m_clear;
				if (m_periph > 0.01) {
					vec3 m_ang = normalize(vertex_local - weather_eye_ref);
					float w1 = vnoise(m_ang * 10.0 + vec3(0.0, 0.0, weather_time * 0.06));
					float w2 = vnoise(m_ang * 26.0 - vec3(w1 * 1.4));
					float wisp = smoothstep(0.28, 0.86, w1 * 0.58 + w2 * 0.42);
					float mist = pow(m_periph, 1.45) * weather_cloud_mist * (0.45 + 0.55 * wisp);
					vec3 mist_col = mix(vec3(0.76, 0.82, 0.88), wx_sky, 0.45) * 0.62;
					ALBEDO = mix(ALBEDO, mist_col, clamp(mist * 0.55, 0.0, 0.45));
					ROUGHNESS = mix(ROUGHNESS, 0.36, clamp(mist * 0.70, 0.0, 0.60));
					final_alpha = clamp(final_alpha + mist * 0.16, 0.0, 0.28);
					final_emission = mix(final_emission, mist_col * 0.28, clamp(mist * 0.40, 0.0, 0.35));
				}
			}

			if (weather_oil > 0.001) {
				vec4 oil_fx = wx_eval_oil_3d(
					vertex_local, weather_eye_ref, weather_oil, weather_stretch, weather_flow, weather_time);
				float oil_cov = clamp(oil_fx.x, 0.0, 1.0);
				if (oil_cov > 0.004) {
					float oil_core = clamp(oil_fx.y, 0.0, 1.0);
					float oil_amber = clamp(oil_fx.z, 0.0, 1.0);
					float oil_sheen = clamp(oil_fx.w, 0.0, 1.0);
					vec3 oil_col = mix(vec3(0.15, 0.075, 0.018), vec3(0.022, 0.013, 0.006), oil_core);
					ALBEDO = mix(ALBEDO, oil_col, clamp(oil_cov * 0.96, 0.0, 0.96));
					ROUGHNESS = mix(ROUGHNESS, 0.14, oil_cov * 0.80);
					final_emission *= (1.0 - oil_cov * 0.78);
					final_emission += (wx_sky * 0.30 + env_sun_color * 0.14 * night_dim) * oil_sheen
						+ vec3(0.12, 0.055, 0.012) * oil_amber * (0.28 + 0.50 * night_dim);
					float oil_alpha = oil_cov * (0.58 + 0.34 * oil_core);
					final_alpha = clamp(max(final_alpha, oil_alpha), 0.0, 0.94);
				}
			}
		}

		ALPHA = final_alpha;
		EMISSION = final_emission;
	}
}
