shader_type spatial;
render_mode cull_disabled, shadows_disabled;

#include "res://assets/shaders/cockpit_rigid.gdshaderinc"
#include "res://assets/shaders/canopy_rain.gdshaderinc"
#include "res://assets/shaders/atmosphere.gdshaderinc"

// Shared fleet interior canopy, armoured windscreen, and instrument cover glass shader
// (Spec 0080 / 0134). Protected project-original shader (ADR-0015). Replaces flat unshaded tint with true dielectric Schlick Fresnel
// sky/horizon/sun/moon reflections, sun-facing fine Perspex micro-scratches, chamfered
// green-cyan laminated armour borders, glossy gauge cover optics, and full weather FX.

// glass_mode: 0 = Perspex canopy hood/quarter, 1 = thick laminated armour windscreen,
//             2 = instrument dial cover glass (ultra-clear, no scratches, no weather).
uniform int glass_mode = 0;
uniform vec3 tint : source_color = vec3(0.020, 0.046, 0.040);
uniform vec3 edge_tint : source_color = vec3(0.035, 0.135, 0.098);
uniform float opacity = 0.014;
uniform float fresnel_gain = 0.28;
uniform float env_refl_strength = 0.36;
uniform float glass_roughness = 0.034;
uniform float edge_strength = 0.0;
uniform float grime_strength = 0.014;
uniform float scratch_strength = 0.14;

// Scene atmosphere reflection uniforms (populated by SkyAtmosphereApplier.ApplyToCanopyMaterial).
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
// canopy glazing only — GaugeGlazing stays strictly 0.0).
uniform float weather_rain = 0.0;
uniform float weather_stretch = 0.0;
uniform float weather_frost = 0.0;
uniform float weather_cloud_mist = 0.0;
uniform float weather_oil = 0.0;
uniform float weather_flash = 0.0;
uniform float weather_time = 0.0;
uniform vec2 weather_flow = vec2(0.0);
uniform vec3 weather_eye_ref = vec3(0.0, 0.72, 0.05);
uniform vec3 weather_light_color : source_color = vec3(0.76, 0.83, 0.90);

varying vec3 vertex_local;
varying vec3 eye_local;

float wx_hash3(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float wx_vnoise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = wx_hash3(i);
	float n100 = wx_hash3(i + vec3(1.0, 0.0, 0.0));
	float n010 = wx_hash3(i + vec3(0.0, 1.0, 0.0));
	float n110 = wx_hash3(i + vec3(1.0, 1.0, 0.0));
	float n001 = wx_hash3(i + vec3(0.0, 0.0, 1.0));
	float n101 = wx_hash3(i + vec3(1.0, 0.0, 1.0));
	float n011 = wx_hash3(i + vec3(0.0, 1.0, 1.0));
	float n111 = wx_hash3(i + vec3(1.0, 1.0, 1.0));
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
	vec3 n = normalize(NORMAL);
	vec3 v = normalize(VIEW);
	vec3 n_face = dot(n, v) >= 0.0 ? n : -n;
	float ndv = clamp(dot(n_face, v), 0.0, 1.0);

	// True dielectric Schlick Fresnel (Perspex / crown glass IOR ~ 1.50 -> F0 = 0.04).
	float fresnel = 0.04 + 0.96 * pow(1.0 - ndv, 4.2);

	// Analytic world-space sky-to-horizon-to-ground environment reflection coupled to live sky.
	vec3 refl_view = reflect(-v, n_face);
	vec3 refl_world = normalize((INV_VIEW_MATRIX * vec4(refl_view, 0.0)).xyz);
	float elev = refl_world.y;
	vec3 sky_zenith = vec3(0.24, 0.44, 0.78);
	vec3 sky_horizon = vec3(0.76, 0.83, 0.90);
	vec3 ground_col = vec3(0.18, 0.21, 0.19);
	vec3 horiz_glint_col = vec3(0.88, 0.92, 0.98);
	vec3 sun_n = normalize(env_sun_dir);
	float sun_glint = 0.0;
	float moon_glint = 0.0;
	if (env_low_sun > 0.001 || env_night > 0.001) {
		float atmo_blend = max(env_low_sun, env_night);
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
		sun_glint = (pow(sdot, 36.0) * 0.60 + pow(sdot, 6.0) * 0.20) * day_sun_weight;
		if (env_night > 0.001 && env_moon_illum > 0.001) {
			vec3 moon_n = normalize(env_moon_dir);
			float mdot = max(dot(refl_world, moon_n), 0.0);
			moon_glint = (pow(mdot, 64.0) * 0.22 + pow(mdot, 12.0) * 0.035) * env_night * env_moon_illum;
		}
	} else {
		// Subtle midday sun specular sheen on curved Perspex and flat armoured panes.
		float sdot = max(dot(refl_world, sun_n), 0.0);
		sun_glint = pow(sdot, 48.0) * 0.42;
	}
	vec3 env_col = elev >= 0.0
		? mix(sky_horizon, sky_zenith, pow(clamp(elev, 0.0, 1.0), 0.55))
		: mix(sky_horizon * 0.72, ground_col, pow(clamp(-elev, 0.0, 1.0), 0.45));
	float horiz_band = exp(-pow(elev / 0.16, 2.0)) * (0.22 + 0.16 * env_low_sun) * mix(1.0, 0.28, env_night);
	env_col += horiz_glint_col * horiz_band + env_sun_color * sun_glint + vec3(0.76, 0.84, 0.98) * moon_glint;

	// Couple live physical atmosphere sky/cloud-ceiling reflections when active (Spec 0075/0080).
	if (atmo_range.w > 0.0) {
		vec3 phys_sky = atmo_mirrored(refl_world);
		vec3 phys_mapped = phys_sky / (vec3(1.0) + phys_sky * 0.72);
		vec3 phys_col = elev >= 0.0
			? phys_mapped
			: mix(phys_mapped * 0.68, ground_col * mix(1.0, 0.30, env_night), pow(clamp(-elev, 0.0, 1.0), 0.45));
		env_col = mix(env_col, phys_col + env_sun_color * sun_glint + vec3(0.76, 0.84, 0.98) * moon_glint, 0.62);
	}

	// Subtle interior cockpit frame & dark coaming reflection on curved Perspex when reflection
	// vector dips into the cabin (Spec 0080 — never obstructs forward spotting).
	if (glass_mode == 0) {
		vec3 refl_local = normalize(transpose(mat3(MODEL_MATRIX)) * refl_world);
		float cabin_refl = smoothstep(-0.04, -0.42, refl_local.y) * (1.0 - smoothstep(0.55, 0.92, abs(refl_local.x)));
		vec3 coaming_col = vec3(0.065, 0.070, 0.062) * mix(1.0, 0.12, env_night);
		env_col = mix(env_col, coaming_col, cabin_refl * 0.58);
	}

	// Chamfered green-cyan optical border on thick laminated armoured windscreen panes,
	// plus whisper-thin rubber-seal perimeter haze on canopy glazing so glass planes read
	// as physical Perspex rather than open air without ever obscuring sightlines.
	float uv_border = min(min(UV.x, 1.0 - UV.x), min(UV.y, 1.0 - UV.y));
	float edge = edge_strength > 0.001
		? (1.0 - smoothstep(0.002, 0.022, uv_border)) * edge_strength
		: 0.0;
	float seal_haze = glass_mode == 0
		? (1.0 - smoothstep(0.006, 0.048, uv_border)) * 0.032
		: 0.0;

	// Subtle Perspex micro-haze & sun-facing wipe/polishing micro-scratches (Spec 0080): visible
	// strictly near the sun angle (~25 deg cone), 100% clear everywhere else for air spotting.
	float micro_haze = 0.0;
	float sun_scratch = 0.0;
	if (glass_mode != 2 && grime_strength > 0.001) {
		float n1 = wx_vnoise(vertex_local * 24.0);
		float n2 = wx_vnoise(vertex_local * 88.0);
		micro_haze = smoothstep(0.58, 0.92, n1 * 0.65 + n2 * 0.35) * grime_strength;
		if (glass_mode == 0 && scratch_strength > 0.001 && env_night < 0.85) {
			vec3 view_world = normalize((INV_VIEW_MATRIX * vec4(-v, 0.0)).xyz);
			float sun_cos = max(dot(view_world, sun_n), 0.0);
			float toward_sun = pow(sun_cos, 6.0) * (1.0 - env_night);
			if (toward_sun > 0.008) {
				// Crossed cloth-wipe streaks + fine concentric buffing swirl arcs on curved Perspex.
				vec3 p_a = vec3(vertex_local.x * 190.0 + vertex_local.y * 55.0, vertex_local.y * 16.0, vertex_local.z * 140.0);
				vec3 p_b = vec3(vertex_local.x * 42.0 - vertex_local.z * 175.0, vertex_local.y * 165.0, vertex_local.z * 18.0);
				float swirl_r = length(vertex_local.xy - vec2(0.0, 0.78)) * 220.0 + vertex_local.z * 28.0;
				float sc1 = smoothstep(0.84, 0.97, wx_vnoise(p_a));
				float sc2 = smoothstep(0.86, 0.98, wx_vnoise(p_b));
				float sc_arc = smoothstep(0.88, 0.99, sin(swirl_r) * 0.5 + 0.5) * smoothstep(0.62, 0.88, n2);
				float fine_dust = smoothstep(0.76, 0.95, n2) * 0.30;
				sun_scratch = clamp((max(max(sc1, sc2), sc_arc * 0.82) * 0.88 + fine_dust) * toward_sun * scratch_strength, 0.0, 0.28);
			}
		}
	}

	// Instrument cover glass (mode 2) sits recessed in shadow with crisp curved glass cover optics.
	vec3 glass_albedo = glass_mode == 1
		? mix(vec3(0.022, 0.056, 0.044), edge_tint, clamp(edge * 1.6, 0.0, 1.0))
		: mix(tint, edge_tint, clamp(edge * 1.5, 0.0, 1.0));
	ALBEDO = glass_albedo;
	METALLIC = 0.0;
	ROUGHNESS = clamp((glass_mode == 2 ? 0.018 : glass_roughness) + micro_haze * 2.0 + sun_scratch * 0.35, 0.014, 0.26);
	SPECULAR = glass_mode == 2 ? 0.90 : 0.94;
	CLEARCOAT = glass_mode == 2 ? 0.92 : 1.0;
	CLEARCOAT_ROUGHNESS = glass_mode == 2 ? 0.016 : 0.028;

	float refl_gain = env_refl_strength * mix(0.70, 1.18, clamp(fresnel * 1.4, 0.0, 1.0));
	vec3 final_emission = env_col * refl_gain + env_sun_color * (sun_scratch * 1.15);
	float final_alpha = clamp(
		opacity + fresnel_gain * fresnel + edge * 0.32 + seal_haze + micro_haze * 0.48 + sun_scratch * 0.42,
		0.0,
		glass_mode == 2 ? 0.24 : 0.42);

	if (glass_mode != 2 && (weather_rain > 0.001 || weather_frost > 0.001 || weather_cloud_mist > 0.001 || weather_oil > 0.001)) {
		float night_dim = mix(1.0, 0.24, env_night);
		vec3 wx_sky = mix(sky_horizon, weather_light_color * 1.10, 0.45) * night_dim;
		vec3 wx_flash_col = vec3(0.86, 0.93, 1.00) * weather_flash;

		if (weather_rain > 0.001) {
			vec4 rain_fx = wx_eval_rain_3d(
				vertex_local, weather_eye_ref, weather_time, weather_rain, weather_stretch, weather_flow);
			float body = clamp(rain_fx.x, 0.0, 1.0);
			float dark_rim = clamp(rain_fx.y, 0.0, 1.0);
			float caustic = clamp(rain_fx.z, 0.0, 1.0);
			float spec_glint = clamp(rain_fx.w, 0.0, 1.0);
			float rain_vis = smoothstep(0.0, 0.18, weather_rain);

			vec3 glint_col = mix(wx_sky * 1.35, env_sun_color * 1.45 * night_dim, 0.32) + wx_flash_col * 1.15;
			ALBEDO = mix(ALBEDO, vec3(0.008, 0.014, 0.018), clamp(dark_rim * 0.90 * rain_vis, 0.0, 0.90));
			ROUGHNESS = mix(ROUGHNESS, 0.012, body * rain_vis * 0.90);
			final_emission *= (1.0 - dark_rim * 0.62 * rain_vis);
			final_emission += glint_col * (spec_glint * 1.55 + caustic * 0.78 + dark_rim * 0.12 * weather_flash) * rain_vis;
			float drop_alpha = (dark_rim * 0.34 + body * 0.03 + spec_glint * 0.42 + caustic * 0.26) * rain_vis;
			final_alpha = clamp(final_alpha + drop_alpha, 0.0, 0.68);
		}

		if (weather_frost > 0.001) {
			vec3 view_ray = normalize(vertex_local - eye_local);
			float fwd_align = clamp(-view_ray.z, 0.0, 1.0);
			float upper_bias = max(view_ray.y - 0.24, 0.0) * 0.20;
			float central_clear = smoothstep(0.56, 0.84, fwd_align - upper_bias);
			float periphery = 1.0 - central_clear;

			if (periphery > 0.01) {
				vec3 d_ang = normalize(vertex_local - weather_eye_ref);
				float f_macro = wx_vnoise(d_ang * 14.0) * 0.58 + wx_vnoise(d_ang * 34.0) * 0.42;
				float c1 = 1.0 - abs(wx_vnoise(d_ang * 78.0 + vec3((f_macro - 0.5) * 3.0)) * 2.0 - 1.0);
				float c2 = 1.0 - abs(wx_vnoise(d_ang * 185.0 + vec3(c1 * 1.8)) * 2.0 - 1.0);
				float c3 = 1.0 - abs(wx_vnoise(d_ang * 340.0 + vec3(c2 * 1.2)) * 2.0 - 1.0);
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
			vec3 m_ray = normalize(vertex_local - eye_local);
			float m_fwd = clamp(-m_ray.z, 0.0, 1.0);
			float m_up = max(m_ray.y - 0.22, 0.0) * 0.18;
			float m_clear = smoothstep(0.62, 0.88, m_fwd - m_up);
			float m_periph = 1.0 - m_clear;
			if (m_periph > 0.01) {
				vec3 m_ang = normalize(vertex_local - weather_eye_ref);
				float w1 = wx_vnoise(m_ang * 10.0 + vec3(0.0, 0.0, weather_time * 0.06));
				float w2 = wx_vnoise(m_ang * 26.0 - vec3(w1 * 1.4));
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
