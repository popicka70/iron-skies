// Procedural domain-warped FBM heavy AA flak burst shader (88 mm / 3.7-inch cordite soot
// cloud + brief incandescent amber-orange / white-hot detonation flash core).
// Protected project-original shader (ADR-0015). Zero external textures.
//
// MultiMesh per-instance attributes:
//   INSTANCE_CUSTOM.r = normalized age [0..1] over lifecycle (25-40 s heavy, 6-10 s Zerleger)
//   INSTANCE_CUSTOM.g = flash intensity [0..1] (crisp peak in 0..0.15 s, 0 afterwards)
//   INSTANCE_CUSTOM.b = deterministic per-puff seed [0..1]
//   INSTANCE_CUSTOM.a = opacity scale [0..1]
//   COLOR.r           = nearby burst flash illumination [0..1] (night bounce)
//   COLOR.g           = night factor [0..1]
//   COLOR.b           = cordite smoke tint (0.0 = Axis charcoal-black, 0.5 = Allied grey-tan, 1.0 = Zerleger white)
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);

varying vec4 v_custom;
varying float v_nearby_flash;
varying float v_night;
varying float v_cordite_tint;
varying float v_sun_shade;
varying float v_top_shade;
varying vec2 v_sun_2d;
varying vec2 v_rot_uv;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 43.27);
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
	v_nearby_flash = COLOR.r;
	v_night = COLOR.g;
	v_cordite_tint = clamp(COLOR.b, 0.0, 1.0);

	float age = clamp(v_custom.r, 0.0, 1.0);
	float seed = v_custom.b;

	float scale = length(MODEL_MATRIX[0].xyz);
	vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
	vec3 cam_up = INV_VIEW_MATRIX[1].xyz;
	vec3 cam_fwd = INV_VIEW_MATRIX[2].xyz;

	// Per-puff random orientation + subtle turbulent twist as the cordite cloud disperses.
	float spin_dir = mix(-1.0, 1.0, step(0.5, seed));
	float angle = seed * 6.2831853 + age * spin_dir * 0.65;
	float ca = cos(angle);
	float sa = sin(angle);
	vec2 local = VERTEX.xy;
	VERTEX.xy = vec2(local.x * ca - local.y * sa, local.x * sa + local.y * ca);
	VERTEX.z = 0.0;

	// Random UV mirror so neighbouring puffs never share identical outlines.
	float fx = mix(1.0, -1.0, step(0.5, fract(seed * 19.37)));
	float fy = mix(1.0, -1.0, step(0.5, fract(seed * 37.91)));
	v_rot_uv = (UV - 0.5) * vec2(fx, fy) + 0.5;

	// Spherical billboard preserving Godot's native view-space depth fog & aerial perspective.
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(cam_right * scale, 0.0),
		vec4(cam_up * scale, 0.0),
		vec4(cam_fwd * scale, 0.0),
		MODEL_MATRIX[3]);
	NORMAL = vec3(0.0, 0.0, 1.0);

	// Spherical pseudo-normal for directional sun lighting & cloud-lobe relief.
	vec3 off_world = cam_right * (VERTEX.x * 2.0) + cam_up * (VERTEX.y * 2.0);
	vec3 pseudo_nrm = normalize(off_world * 1.15 + cam_fwd * 0.72);
	vec3 sun_n = normalize(sun_dir);
	v_sun_shade = clamp(dot(pseudo_nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
	v_top_shade = clamp(pseudo_nrm.y * 0.5 + 0.5, 0.0, 1.0);

	vec2 sun_cam = vec2(dot(sun_n, cam_right), dot(sun_n, cam_up));
	vec2 sun_rot = vec2(sun_cam.x * ca + sun_cam.y * sa, -sun_cam.x * sa + sun_cam.y * ca);
	v_sun_2d = sun_rot * vec2(fx, fy);
}

void fragment() {
	float age = clamp(v_custom.r, 0.0, 1.0);
	float flash = clamp(v_custom.g, 0.0, 1.0);
	float seed = v_custom.b;
	float op_scale = clamp(v_custom.a, 0.0, 1.0);

	if (op_scale <= 0.002 && flash <= 0.002) {
		discard;
	}

	// Strict unwarped quad-border guard (margin = 0.08) so no straight quad boundary ever clips.
	vec2 edge_d = min(UV, 1.0 - UV);
	float quad_guard = smoothstep(0.0, 0.08, edge_d.x) * smoothstep(0.0, 0.08, edge_d.y);
	float soft_margin = smoothstep(0.08, 0.22, edge_d.x) * smoothstep(0.08, 0.22, edge_d.y);
	float border_mask = quad_guard * mix(0.45, 1.0, soft_margin);
	if (border_mask <= 0.002) {
		discard;
	}

	// Domain-warped 3-octave FBM noise for jagged explosive cordite smoke tendrils.
	vec2 nuv = v_rot_uv * 3.15 + vec2(seed * 41.7 + age * 0.28, seed * 23.1 - age * 0.44);
	float n1 = vnoise(nuv);
	float n2 = vnoise(nuv * 2.18 + vec2(n1 * 1.15 - 0.55, -age * 0.45));
	float n3 = vnoise(nuv * 4.45 + vec2(-n2 * 0.80, n1 * 0.82 + age * 0.32));
	float fbm = n1 * 0.46 + n2 * 0.35 + n3 * 0.19;

	// Angular starburst lobe modulation breaks circular symmetry into ragged AA burst fingers.
	vec2 p = (UV - vec2(0.5)) * 2.0;
	float ang = atan(p.y, p.x);
	vec2 ang_dir = vec2(cos(ang), sin(ang));
	float starburst = vnoise(ang_dir * 2.2 + vec2(seed * 17.3, seed * 9.1)) * 0.34
		+ vnoise(ang_dir * 4.7 + vec2(seed * 31.7, -seed * 13.4)) * 0.20;

	vec2 warp = vec2(n1 - 0.5, n2 - 0.5) * 0.74 + vec2(n2 - 0.5, n3 - 0.5) * 0.30;
	float r_smoke = length(p + warp) - (starburst - 0.24);
	if (r_smoke >= 1.04 && flash <= 0.002) {
		discard;
	}

	float radial = (1.0 - smoothstep(0.04, 0.98, r_smoke)) * border_mask;

	// Age-based dispersion erosion: dense ragged cordite knot early -> wispy soot tendrils late.
	float erode_lo = mix(0.11, 0.54, age);
	float wisp = smoothstep(erode_lo, erode_lo + 0.30, fbm * 0.78 + radial * 0.48);
	float smoke_alpha = clamp(radial * wisp * op_scale * 1.12, 0.0, 0.96);

	// Directional lobe relief shading (charcoal-black cordite soot illuminated by sun / sky).
	float n_sun = vnoise(nuv + v_sun_2d * 0.35);
	float lobe_lit = clamp((n1 - n_sun) * 3.2 + (n2 - 0.5) * 0.55 + 0.48, 0.0, 1.0);
	float shade_mix = clamp(v_sun_shade * 0.48 + lobe_lit * 0.40 + v_top_shade * 0.12, 0.0, 1.0);
	float sunlit = smoothstep(0.16, 0.86, shade_mix);

	vec3 sun_light = sun_color * clamp(sun_energy / 1.4, 0.0, 1.05);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.42);

	// Faction & caliber cordite tinting (Spec 0164):
	//   0.0 = Axis 88/105/128 mm dense charcoal-black cordite soot
	//   0.5 = Allied 90 mm / 3.7-in / 5-in lighter slate-grey/tan smoke
	//   1.0 = 20/37/40 mm Zerleger crisp light-grey/white self-destruct puff
	float age_soften = smoothstep(0.22, 0.95, age);
	vec3 axis_shadow = mix(vec3(0.016, 0.016, 0.020), vec3(0.044, 0.046, 0.054), age_soften);
	vec3 axis_lit = mix(vec3(0.058, 0.058, 0.064), vec3(0.128, 0.132, 0.142), age_soften);

	vec3 allied_shadow = mix(vec3(0.088, 0.086, 0.082), vec3(0.145, 0.142, 0.136), age_soften);
	vec3 allied_lit = mix(vec3(0.245, 0.238, 0.222), vec3(0.355, 0.348, 0.334), age_soften);

	vec3 zerleger_shadow = mix(vec3(0.320, 0.335, 0.355), vec3(0.420, 0.435, 0.455), age_soften);
	vec3 zerleger_lit = mix(vec3(0.680, 0.700, 0.725), vec3(0.810, 0.825, 0.845), age_soften);

	float t_allied = clamp(v_cordite_tint * 2.0, 0.0, 1.0);
	float t_zerleger = clamp((v_cordite_tint - 0.5) * 2.0, 0.0, 1.0);
	vec3 soot_shadow = mix(mix(axis_shadow, allied_shadow, t_allied), zerleger_shadow, t_zerleger);
	vec3 soot_lit = mix(mix(axis_lit, allied_lit, t_allied), zerleger_lit, t_zerleger);

	vec3 day_shadow = soot_shadow * (0.45 + 0.55 * sky_amb * 1.4);
	vec3 day_lit = soot_lit * (0.35 + 0.65 * sun_light) + soot_lit * sky_amb * 0.32;
	vec3 smoke_col = mix(day_shadow, day_lit, sunlit);

	// Night rim/sky tint + subtle warm orange bounce from nearby fresh bursts.
	if (v_night > 0.01) {
		float night_lift = mix(1.0, 2.4, v_cordite_tint);
		vec3 night_soot = mix(vec3(0.016, 0.018, 0.026), vec3(0.042, 0.048, 0.068), v_top_shade * 0.6 + fbm * 0.4) * night_lift
			+ sky_top * (0.18 + 0.14 * v_cordite_tint) * (0.4 + 0.6 * fbm);
		smoke_col = mix(smoke_col, night_soot, v_night);
		if (v_nearby_flash > 0.005) {
			float rim = smoothstep(0.15, 0.85, fbm) * (0.4 + 0.6 * radial);
			smoke_col += vec3(0.75, 0.28, 0.05) * (v_nearby_flash * rim * 0.65);
		}
	}

	// Crisp brief incandescent detonation flash core (0..0.14 s): jagged white-hot center + amber blast crown.
	vec3 col = smoke_col;
	float alpha = smoke_alpha;
	if (flash > 0.002) {
		float r_flash = length(p + warp * 0.42) - (starburst - 0.20) * 0.55;
		float hot_core = (1.0 - smoothstep(0.0, 0.38, r_flash)) * border_mask;
		float blast_crown = (1.0 - smoothstep(0.05, 0.80, r_flash)) * smoothstep(0.22, 0.78, fbm * 0.72 + n2 * 0.28) * border_mask;
		float inner_glow = (1.0 - smoothstep(0.08, 0.94, r_flash)) * border_mask;

		vec3 core_col = vec3(3.40, 2.55, 1.45);
		vec3 crown_col = vec3(2.45, 0.76, 0.09);
		vec3 glow_col = vec3(1.15, 0.34, 0.04);

		vec3 flash_hdr = core_col * hot_core + crown_col * blast_crown * 0.95 + glow_col * inner_glow * 0.45;
		float flash_mix = clamp((hot_core * 1.15 + blast_crown * 0.85) * flash, 0.0, 1.0);
		col = mix(col + glow_col * inner_glow * flash * 0.65, flash_hdr * (0.65 + 0.75 * flash), flash_mix);
		alpha = max(alpha, clamp((hot_core * 1.10 + blast_crown * 0.88 + inner_glow * 0.35) * flash, 0.0, 0.98));
	}

	// Soft view-space camera near fade + reverse-Z safe opaque depth intersection fade.
	float frag_depth = -VERTEX.z;
	alpha *= smoothstep(6.0, 24.0, frag_depth);

	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-4) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		if (abs(scene_view.w) > 1e-6) {
			float scene_depth = -scene_view.z / scene_view.w;
			if (scene_depth > 0.0 && scene_depth < 18000.0) {
				float depth_diff = max(0.0, scene_depth - frag_depth);
				alpha *= smoothstep(0.0, 2.5, depth_diff);
			}
		}
	}

	if (alpha <= 0.004) {
		discard;
	}

	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.96);
}
