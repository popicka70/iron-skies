shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Volumetric-style billowing detonation smoke, dust/debris skirt, and fireball-to-soot
// core plume shader for StoreVisual & StructureDamageFx.
// INSTANCE_CUSTOM: r = normalised age (0..1),
//                  g = kind (0 = smoke column, 1 = dust/debris skirt, 2 = fireball->soot core),
//                  b = per-puff seed (0..1),
//                  a = opacity scale (0..1).
// COLOR.r (when UseColors = true): per-puff throat under-glow weight [0..1] multiplied by fire_underglow.

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);
uniform bool steady_plume = false;
uniform bool use_palette_tint = false;
uniform float fire_underglow : hint_range(0.0, 2.0) = 0.0;

varying vec4 v_custom;
varying float v_sun_shade;
varying float v_top_shade;
varying vec2 v_sun_2d;
varying vec2 v_rot_uv;
varying float v_underglow;
varying vec3 v_palette;
varying float v_scale;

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

	// Macro spherical pseudo-normal for top/sunward directional shading & underside firelight.
	vec3 off_world = cam_right * (VERTEX.x * 2.0) + cam_up * (VERTEX.y * 2.0);
	vec3 pseudo_nrm = normalize(off_world * 1.15 + cam_fwd * 0.70);
	vec3 sun_n = normalize(sun_dir);
	v_sun_shade = clamp(dot(pseudo_nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
	v_top_shade = clamp(pseudo_nrm.y * 0.5 + 0.5, 0.0, 1.0);

	// Project sun vector into un-rotated/un-mirrored noise UV space for lobe self-shadowing.
	vec2 sun_cam = vec2(dot(sun_n, cam_right), dot(sun_n, cam_up));
	vec2 sun_rot = vec2(sun_cam.x * ca + sun_cam.y * sa, -sun_cam.x * sa + sun_cam.y * ca);
	v_sun_2d = sun_rot * vec2(fx, fy);
}

void fragment() {
	float age = clamp(v_custom.r, 0.0, 1.0);
	float kind = v_custom.g;
	float seed = v_custom.b;
	float op_scale = v_custom.a;

	if (op_scale <= 0.002) {
		discard;
	}

	// Domain-warped 3-octave FBM noise for turbulent billowing cauliflower silhouettes.
	vec2 nuv = v_rot_uv * 2.65 + vec2(seed * 37.3 + age * 0.35, seed * 19.7 - age * 0.65);
	float w1 = vnoise(nuv);
	float w2 = vnoise(nuv * 2.15 + vec2(w1 * 1.05 - 0.5, -age * 0.55));
	float w3 = vnoise(nuv * 4.35 + vec2(-w2 * 0.70, w1 * 0.75 + age * 0.40));
	float fbm = w1 * 0.48 + w2 * 0.34 + w3 * 0.18;

	// Stronger multi-octave asymmetric warp shatters spherical puff outlines into billowing lobes,
	// while a strict unwarped quad-border guard guarantees zero straight clipped billboard edges.
	vec2 p = (UV - vec2(0.5)) * 2.0;
	float quad_guard = (1.0 - smoothstep(0.68, 0.97, abs(p.x)))
		* (1.0 - smoothstep(0.68, 0.97, abs(p.y)));
	if (quad_guard <= 0.002) {
		discard;
	}
	vec2 warp_vec = vec2(w1 - 0.5, w2 - 0.5) * 0.64 + vec2(w2 - 0.5, w3 - 0.5) * 0.22;
	vec2 warped_p = p + warp_vec;
	float r = length(warped_p);
	if (r >= 1.04) {
		discard;
	}

	float radial = (1.0 - smoothstep(0.08, 1.00, r)) * quad_guard;

	// Directional lobe relief: 1 noise tap offset toward sun gives self-shadowed cloud crevices.
	float w_sun = vnoise(nuv + v_sun_2d * 0.34);
	float lobe_lit = clamp((w1 - w_sun) * 3.4 + (w2 - 0.5) * 0.55 + 0.50, 0.0, 1.0);
	float shade_mix = clamp(v_sun_shade * 0.46 + lobe_lit * 0.42 + v_top_shade * 0.12, 0.0, 1.0);
	float sunlit = smoothstep(0.14, 0.86, shade_mix);

	// Calibrated lighting for noon and dawn/dusk: never turns white in bright sun or glows at dusk.
	vec3 sun_light = sun_color * clamp(sun_energy / 1.4, use_palette_tint ? 0.03 : 0.32, 1.0);
	float amb_night = use_palette_tint ? (smoothstep(0.0, 0.25, sun_energy) * 0.85 + 0.15) : 1.0;
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.28) * 0.30 * amb_night;

	// Age-based noise erosion: fat coalescing cauliflower lobes early, ragged wispy tendrils late.
	float fade_in = smoothstep(0.0, 0.035, age);
	float fade_out = 1.0 - smoothstep(steady_plume ? 0.62 : 0.24, 1.0, age);
	float erode_lo = mix(steady_plume ? 0.08 : 0.12, steady_plume ? 0.36 : 0.58, age);
	float wisp = smoothstep(erode_lo, erode_lo + 0.34, fbm * 0.74 + radial * 0.46);
	float shape = radial * wisp;

	vec3 col;
	float alpha;

	if (kind < 0.5) {
		// 0: Smoke column (steady WWII timber/oil soot or palette-tinted HE/fuel/MgO soot).
		float age_shift = smoothstep(0.18, 0.92, age);
		vec3 soot_shadow;
		vec3 soot_lit;
		if (use_palette_tint) {
			soot_shadow = v_palette * mix(0.18, 0.28, age_shift);
			soot_lit = v_palette * mix(0.92, 1.16, age_shift);
		} else {
			soot_shadow = steady_plume
				? mix(vec3(0.008, 0.007, 0.008), vec3(0.035, 0.036, 0.040), age_shift)
				: mix(vec3(0.020, 0.019, 0.021), vec3(0.105, 0.110, 0.120), age_shift);
			soot_lit = steady_plume
				? mix(vec3(0.032, 0.030, 0.028), vec3(0.105, 0.105, 0.112), age_shift)
				: mix(vec3(0.20, 0.19, 0.18), vec3(0.34, 0.345, 0.355), age_shift);
		}
		vec3 shadow_col = soot_shadow * (0.45 + 0.55 * sky_amb * 2.2);
		vec3 lit_col = soot_lit * sun_light + soot_lit * sky_amb * 0.45;
		col = mix(shadow_col, lit_col, sunlit);

		// Warm amber-crimson under-lighting from active fires catching the turbulent lower belly.
		if (v_underglow > 0.001) {
			float underside = 1.0 - smoothstep(0.06, 0.84, v_top_shade);
			float crevice = smoothstep(0.20, 0.84, fbm * 0.65 + w2 * 0.35);
			float belly_lit = (0.24 + 0.76 * underside) * (0.38 + 0.62 * crevice) * (0.35 + 0.65 * radial);
			vec3 glow_col = mix(vec3(0.95, 0.18, 0.015), vec3(1.65, 0.54, 0.08), clamp(belly_lit * v_underglow * 1.4, 0.0, 1.0));
			col += glow_col * belly_lit * v_underglow;
		}

		alpha = shape * fade_in * fade_out * op_scale * (steady_plume ? 1.48 : 0.88);
	} else if (kind < 1.5) {
		// 1: Surface-tinted earth/sand/snow/masonry dust & debris skirt.
		vec3 dust_shadow = use_palette_tint ? v_palette * 0.25 : vec3(0.085, 0.072, 0.058);
		vec3 dust_lit = use_palette_tint ? v_palette : vec3(0.34, 0.28, 0.21);
		vec3 shadow_col = dust_shadow * (0.45 + 0.55 * sky_amb * 2.2);
		vec3 lit_col = dust_lit * sun_light + dust_lit * sky_amb * 0.45;
		col = mix(shadow_col, lit_col, sunlit);
		alpha = shape * fade_in * (1.0 - smoothstep(0.18, 1.0, age)) * op_scale * 0.72;
	} else if (kind < 2.5) {
		// 2: Core fireball cooling rapidly into dense turbulent dark blast soot.
		float cool = smoothstep(0.06, 0.54, age);
		vec3 soot_shadow = vec3(0.022, 0.021, 0.022);
		vec3 soot_lit = vec3(0.15, 0.14, 0.13);
		vec3 shadow_col = soot_shadow * (0.45 + 0.55 * sky_amb * 2.2);
		vec3 lit_col = soot_lit * sun_light + soot_lit * sky_amb * 0.45;
		vec3 base_col = mix(shadow_col, lit_col, sunlit);
		float turb_veins = smoothstep(0.28, 0.80, fbm * 0.62 + w2 * 0.38);
		float core_heat = (1.0 - cool) * (1.0 - smoothstep(0.08, 0.82, r)) * turb_veins;
		vec3 fire_col = use_palette_tint
			? mix(v_palette * 0.58, v_palette * 1.15, core_heat)
			: mix(vec3(1.25, 0.24, 0.02), vec3(2.35, 1.15, 0.26), core_heat);
		col = mix(base_col, fire_col, clamp(core_heat * 1.25, 0.0, 1.0));
		alpha = shape * smoothstep(0.0, 0.03, age) * (1.0 - smoothstep(0.28, 1.0, age)) * op_scale * 0.90;
	} else {
		// 3: Aluminized (Torpex/Trialen) plume marbling bright white Al2O3 oxide streaks through dark soot.
		float age_shift = smoothstep(0.20, 0.92, age);
		float oxide_streak = smoothstep(0.46, 0.78, w2 * 0.58 + w3 * 0.42);
		vec3 dark_soot = mix(vec3(0.04, 0.042, 0.046), vec3(0.16, 0.165, 0.175), age_shift);
		vec3 oxide_white = mix(vec3(0.62, 0.64, 0.67), vec3(0.84, 0.86, 0.89), sunlit);
		vec3 base_albedo = mix(use_palette_tint ? v_palette * 0.45 : dark_soot, oxide_white, oxide_streak * (1.0 - age_shift * 0.35));
		vec3 shadow_col = base_albedo * (0.28 + 0.55 * sky_amb * 2.0);
		vec3 lit_col = base_albedo * sun_light + base_albedo * sky_amb * 0.45;
		col = mix(shadow_col, lit_col, sunlit);
		if (v_underglow > 0.001) {
			float underside = 1.0 - smoothstep(0.06, 0.84, v_top_shade);
			float crevice = smoothstep(0.20, 0.84, fbm * 0.65 + w2 * 0.35);
			float belly_lit = (0.24 + 0.76 * underside) * (0.38 + 0.62 * crevice) * (0.35 + 0.65 * radial);
			col += vec3(1.55, 0.65, 0.16) * belly_lit * v_underglow * 0.9;
		}
		alpha = shape * fade_in * fade_out * op_scale * 0.90;
	}

	// Soft ground/target intersection fade using the opaque depth buffer (reverse-Z safe:
	// ignore far-plane/horizon texels where 1/w loses float32 precision).
	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-4) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		if (abs(scene_view.w) > 1e-6) {
			float scene_depth = -scene_view.z / scene_view.w;
			if (scene_depth > 0.0 && scene_depth < 15000.0) {
				float depth_diff = max(0.0, scene_depth + VERTEX.z);
				float soft_m = use_palette_tint ? clamp(v_scale * 0.35, 1.8, 14.0) : 1.8;
				alpha *= smoothstep(0.0, soft_m, depth_diff);
			}
		}
	}

	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.94);
}
