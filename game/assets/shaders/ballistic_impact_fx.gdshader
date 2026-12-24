// Procedural zero-texture shader for ballistic cannon/MG and defensive gunner impacts:
//   - Kind 0: Ground / soil MG dust kick-up & turf clod spray
//   - Kind 1: 20 mm / 30 mm HE ground flash + dark scorched soil & cordite smoke fountain
//   - Kind 2: Tall ballistic white sea/river water-column spray plume
//   - Kind 3: Target/armor incandescent white-amber spark burst + metallic smoke puff
//   - Kind 4: Expanding concentric white water surface foam splash ring (surface-tangent quad)
//   - Kind 5: Dedicated blazing HE detonation starburst flash core
//   - Kind 6: Incendiary (De Wilde / M23 / B-Patrone) bright white-blue/amber flash + crisp white smoke tuft
//   - Kind 7: Zerleger mid-air self-destruct spherical grey-white cottony smoke puff + millisecond flash
//   - Kind 8: Airframe HE / 30 mm Minengeschoss dark grey-black explosive blast cloud sphere
// Protected project-original shader (ADR-0015 / ADR-0045 / Spec 0093). Works identically in flat and --globe modes.
//
// Per-instance MultiMesh attributes:
//   INSTANCE_CUSTOM.r = normalized age [0..1]
//   INSTANCE_CUSTOM.g = visual kind code (0..8)
//   INSTANCE_CUSTOM.b = deterministic per-impact seed [0..1]
//   INSTANCE_CUSTOM.a = opacity scale [0..1]
//   COLOR.r           = flash / spark intensity [0..1]
//   COLOR.g           = sub-layer flag (0 = primary jet/sparks, 1 = secondary apron/smoke)
//   COLOR.b           = night visibility boost [1..2]
//   COLOR.a           = normalized caliber [0..1]
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);
uniform float night_factor = 0.0;

varying vec4 v_custom;
varying vec4 v_color;
varying float v_sun_shade;
varying float v_top_shade;
varying float v_scale;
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
	v_color = COLOR;

	float age = clamp(v_custom.r, 0.0, 1.0);
	float kind = v_custom.g;
	float seed = v_custom.b;

	vec3 sun_n = normalize(sun_dir);
	vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
	vec3 cam_up = INV_VIEW_MATRIX[1].xyz;
	vec3 cam_fwd = INV_VIEW_MATRIX[2].xyz;
	vec3 cam_pos = INV_VIEW_MATRIX[3].xyz;
	vec3 origin = MODEL_MATRIX[3].xyz;

	float width = max(0.05, length(MODEL_MATRIX[0].xyz));
	float height = max(0.05, length(MODEL_MATRIX[1].xyz));
	v_scale = max(width, height);

	if (kind > 3.5 && kind < 4.5) {
		// Kind 4: Horizontal tangent water-surface foam splash ring (aligned to local ENU/ECEF tangent).
		vec3 up_axis = normalize(MODEL_MATRIX[1].xyz);
		v_rot_uv = UV;
		v_sun_shade = clamp(dot(up_axis, sun_n) * 0.5 + 0.5, 0.0, 1.0);
		v_top_shade = 1.0;
		v_sun_2d = vec2(0.0);
		NORMAL = vec3(0.0, 1.0, 0.0);
	} else if (kind < 2.5) {
		// Kinds 0, 1, 2: Base-anchored vertical plumes / water columns aligned to local surface Up.
		vec3 up_axis = normalize(MODEL_MATRIX[1].xyz);
		vec3 to_cam = cam_pos - origin;
		float cam_dist = length(to_cam);
		vec3 view_dir = cam_dist > 1e-4 ? (to_cam / cam_dist) : cam_fwd;

		vec3 raw_right = cross(up_axis, view_dir);
		float rlen = length(raw_right);
		vec3 right_axis = rlen > 0.05 ? (raw_right / rlen) : cam_right;

		// Gently tilt upright billboard toward camera-up when viewed nearly straight down so columns stay full.
		vec3 cam_up_orth = normalize(cross(view_dir, right_axis));
		float top_down = smoothstep(0.62, 0.96, abs(dot(up_axis, view_dir)));
		vec3 axis_y = normalize(mix(up_axis, cam_up_orth, top_down * 0.46));
		vec3 axis_z = normalize(cross(right_axis, axis_y));

		MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
			vec4(right_axis * width, 0.0),
			vec4(axis_y * height, 0.0),
			vec4(axis_z * width, 0.0),
			MODEL_MATRIX[3]);
		NORMAL = vec3(0.0, 0.0, 1.0);

		float mirror_x = mix(1.0, -1.0, step(0.5, fract(seed * 19.37)));
		v_rot_uv = vec2((UV.x - 0.5) * mirror_x + 0.5, UV.y);

		vec3 off_world = right_axis * (VERTEX.x * 2.0) + axis_y * ((VERTEX.y - 0.35) * 1.4);
		vec3 pseudo_nrm = normalize(off_world * 0.95 + view_dir * 0.72);
		v_sun_shade = clamp(dot(pseudo_nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
		v_top_shade = clamp(dot(pseudo_nrm, up_axis) * 0.5 + 0.5, 0.0, 1.0);
		v_sun_2d = vec2(dot(sun_n, right_axis) * mirror_x, dot(sun_n, axis_y));
	} else {
		// Kinds 3 & 5: Centered spherical billboards (armor spark burst, metallic smoke, HE flash core).
		float spin_dir = mix(-1.0, 1.0, step(0.5, seed));
		float angle = seed * 6.2831853 + age * spin_dir * (kind > 4.5 ? 0.35 : 0.75);
		float ca = cos(angle);
		float sa = sin(angle);
		vec2 centered = vec2(VERTEX.x, VERTEX.y - 0.5);
		VERTEX.xy = vec2(centered.x * ca - centered.y * sa, centered.x * sa + centered.y * ca);
		VERTEX.z = 0.0;

		float fx = mix(1.0, -1.0, step(0.5, fract(seed * 23.71)));
		float fy = mix(1.0, -1.0, step(0.5, fract(seed * 41.13)));
		v_rot_uv = (UV - 0.5) * vec2(fx, fy) + 0.5;

		MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
			vec4(cam_right * width, 0.0),
			vec4(cam_up * height, 0.0),
			vec4(cam_fwd * width, 0.0),
			MODEL_MATRIX[3]);
		NORMAL = vec3(0.0, 0.0, 1.0);

		vec3 off_world = cam_right * (VERTEX.x * 2.0) + cam_up * (VERTEX.y * 2.0);
		vec3 pseudo_nrm = normalize(off_world * 1.15 + cam_fwd * 0.72);
		v_sun_shade = clamp(dot(pseudo_nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
		v_top_shade = clamp(pseudo_nrm.y * 0.5 + 0.5, 0.0, 1.0);

		vec2 sun_cam = vec2(dot(sun_n, cam_right), dot(sun_n, cam_up));
		vec2 sun_rot = vec2(sun_cam.x * ca + sun_cam.y * sa, -sun_cam.x * sa + sun_cam.y * ca);
		v_sun_2d = sun_rot * vec2(fx, fy);
	}
}

void fragment() {
	float age = clamp(v_custom.r, 0.0, 1.0);
	float kind = v_custom.g;
	float seed = v_custom.b;
	float op_scale = clamp(v_custom.a, 0.0, 1.0);

	float flash_or_spark = clamp(v_color.r, 0.0, 1.0);
	float sub_layer = clamp(v_color.g, 0.0, 1.0);
	float night_boost = max(1.0, v_color.b);

	if (op_scale <= 0.002 && flash_or_spark <= 0.002) {
		discard;
	}

	float night = clamp(night_factor, 0.0, 1.0);
	float night_dim = mix(1.0, 0.22, night);
	vec3 sun_light = sun_color * clamp(sun_energy / 1.4, 0.16, 1.10) * mix(1.0, 0.30, night);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.36) * mix(0.55, 0.24, night);

	vec3 col = vec3(0.0);
	float alpha = 0.0;
	float depth_fade_span = 0.55;

	if (kind > 3.5 && kind < 4.5) {
		// ── Kind 4: Expanding concentric white sea-foam splash ring on water surface ──
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float r = length(p);
		if (r >= 0.98) {
			discard;
		}
		float border = 1.0 - smoothstep(0.76, 0.97, r);
		float ang = atan(p.y, p.x);
		vec2 ang_uv = vec2(cos(ang), sin(ang));
		float n_ang = vnoise(ang_uv * 3.6 + vec2(seed * 19.3, age * 1.4));
		float n_fine = vnoise(p * 6.5 + vec2(seed * 41.7, -age * 2.1));
		float n_detail = vnoise(p * 13.0 + vec2(-seed * 27.1, age * 2.8));

		float r_warped = r + (n_ang - 0.5) * 0.12 + (n_fine - 0.5) * 0.07;

		// Primary expanding outer foam collar + secondary trailing ripple + central churning boil.
		float outer_r = mix(0.28, 0.80, pow(age, 0.58));
		float outer_band = exp(-pow((r_warped - outer_r) / mix(0.11, 0.075, age), 2.0));
		float inner_r = outer_r * 0.62;
		float inner_band = exp(-pow((r_warped - inner_r) / 0.085, 2.0)) * (1.0 - smoothstep(0.20, 0.85, age)) * 0.65;
		float center_boil = (1.0 - smoothstep(0.05, 0.42, r_warped)) * (1.0 - smoothstep(0.05, 0.58, age)) * 0.85;

		float froth_tex = smoothstep(0.24, 0.82, n_fine * 0.58 + n_detail * 0.42);
		float ring_mask = clamp((outer_band * (0.58 + 0.55 * froth_tex) + inner_band * froth_tex + center_boil * (0.45 + 0.65 * froth_tex)), 0.0, 1.0);
		alpha = ring_mask * border * op_scale * mix(1.0, 0.55, night);

		vec3 foam_lit = vec3(0.92, 0.96, 1.00) * (sun_light * 0.82 + sky_amb * 0.65);
		vec3 foam_shadow = vec3(0.42, 0.56, 0.66) * (0.35 * night_dim + sky_amb * 1.15);
		col = mix(foam_shadow, foam_lit, clamp(0.45 + 0.45 * froth_tex + 0.15 * v_sun_shade, 0.0, 1.0));
		depth_fade_span = 0.08;
	} else if (kind < 2.5) {
		// ── Kinds 0, 1, 2: Vertical ground dirt, HE fountain, or water column ──
		// UV.x in [0..1] across width, UV.y = 0 at ground/water base -> 1 at crest.
		float x = (UV.x - 0.5) * 2.0;
		float y = clamp(UV.y, 0.0, 1.0);

		// Strict unwarped quad-border guard so no straight quad boundary ever shows.
		float guard_x = smoothstep(0.0, 0.11, UV.x) * smoothstep(0.0, 0.11, 1.0 - UV.x);
		float guard_top = smoothstep(0.0, 0.13, 1.0 - y);
		float guard_base = smoothstep(0.0, 0.045, y);
		float border_mask = guard_x * guard_top * guard_base;
		if (border_mask <= 0.002) {
			discard;
		}

		if (kind > 1.5) {
			// ── Kind 2: Tall crisp white ballistic water-column spray plume ──
			// Vertically stretched droplet/jet streaks rising then cascading outward into feathery spray.
			float is_crown = sub_layer;
			vec2 nuv = vec2(v_rot_uv.x * mix(4.2, 3.2, is_crown), y * mix(2.6, 2.8, is_crown) - age * mix(1.65, 0.95, is_crown))
				+ vec2(seed * 37.3, seed * 19.1);
			float n1 = vnoise(nuv);
			float n2 = vnoise(nuv * vec2(2.4, 2.0) + vec2(n1 * 1.10 - 0.55, age * 0.65));
			float n3 = vnoise(vec2(v_rot_uv.x * 12.0, y * 6.4 - age * 2.2) + vec2(seed * 61.9, -seed * 13.7));
			float fbm = n1 * 0.45 + n2 * 0.35 + n3 * 0.20;

			// Feathery erupting sea-spray geyser: wide boiling skirt, cascading frothy spray plumes along upper spire.
			float fan_bloom = sin(y * 3.14159) * (0.18 + 0.26 * age);
			float spire_w = mix(
				mix(0.56, 0.26, pow(y, 0.72)) + fan_bloom,
				mix(0.84, 0.32, pow(y, 0.76)),
				is_crown);
			float x_warp = x + (n1 - 0.5) * mix(0.42, 0.72, y) + (n2 - 0.5) * mix(0.20, 0.34, y);
			float horiz = 1.0 - smoothstep(spire_w * 0.14, spire_w * 1.24, abs(x_warp));

			// Vertical ballistic jet envelope: denser bright spray core, ragged lacy mist crest breaking into droplets.
			float top_cut = mix(0.92, 0.80, age * 0.55) + (n1 - 0.5) * 0.28;
			float vert = smoothstep(0.0, 0.08, y) * (1.0 - smoothstep(top_cut * 0.42, top_cut, y));
			float erode_lo = mix(0.16, 0.48, age) + y * 0.16;
			float spray_wisps = smoothstep(erode_lo, erode_lo + 0.32, fbm * 0.86 + horiz * 0.38);
			// Fine sunlit droplet sparkle near upper falling spray edges.
			float droplets = smoothstep(0.54, 0.84, n3) * smoothstep(0.16, 0.88, y) * 0.36;

			alpha = clamp((horiz * vert * spray_wisps + horiz * vert * droplets) * border_mask * op_scale * mix(1.06, 0.80, is_crown), 0.0, 0.94);

			float n_sun = vnoise(nuv + v_sun_2d * 0.30);
			float lobe_lit = clamp((n1 - n_sun) * 2.8 + 0.54, 0.0, 1.0);
			float sunlit = smoothstep(0.14, 0.86, v_sun_shade * 0.44 + lobe_lit * 0.34 + v_top_shade * 0.22);

			vec3 water_shadow = vec3(0.34, 0.45, 0.54) * (0.38 * night_dim + 0.62 * sky_amb * 1.55);
			vec3 water_lit = vec3(0.92, 0.96, 1.00) * (sun_light * 0.86 + sky_amb * 0.52);
			col = mix(water_shadow, water_lit, sunlit);
			depth_fade_span = 0.45;
		} else {
			// ── Kind 0 (MG GroundDirt) & Kind 1 (20/30 mm GroundHeBurst) ──
			bool is_he = kind > 0.5;
			float is_apron = sub_layer;
			vec2 nuv = vec2(v_rot_uv.x * mix(3.4, 2.7, is_apron), y * mix(2.8, 2.2, is_apron) - age * mix(1.05, 0.55, is_apron))
				+ vec2(seed * 43.1, seed * 29.7);
			float n1 = vnoise(nuv);
			float n2 = vnoise(nuv * 2.25 + vec2(n1 * 1.05 - 0.52, -age * 0.42));
			float n3 = vnoise(nuv * 4.8 + vec2(-n2 * 0.75, n1 * 0.72));
			float fbm = n1 * 0.48 + n2 * 0.34 + n3 * 0.18;

			// Upward-flaring fountain silhouette (narrow root at impact crater, full turbulent crown aloft).
			float base_w = is_apron > 0.5
				? mix(0.84, 0.60, pow(y, 0.82))
				: mix(0.44, 0.84, pow(y, 0.48)) * (1.0 - 0.18 * smoothstep(0.72, 1.0, y));
			float x_warp = x + (n1 - 0.5) * mix(0.38, 0.62, y) + (n2 - 0.5) * 0.24;
			float horiz = 1.0 - smoothstep(base_w * 0.10, base_w * 1.18, abs(x_warp));

			float top_edge = mix(0.90, 0.76, is_apron) + (n1 - 0.5) * 0.22;
			float vert = smoothstep(0.0, 0.08, y) * (1.0 - smoothstep(top_edge * 0.42, top_edge, y));

			float erode_lo = mix(0.12, 0.52, age);
			float wisp = smoothstep(erode_lo, erode_lo + 0.30, fbm * 0.78 + horiz * 0.46);
			float plume_alpha = clamp(horiz * vert * wisp * border_mask * op_scale * mix(1.12, 0.84, is_apron), 0.0, 0.95);

			float n_sun = vnoise(nuv + v_sun_2d * 0.35);
			float lobe_lit = clamp((n1 - n_sun) * 3.1 + (n2 - 0.5) * 0.5 + 0.48, 0.0, 1.0);
			float sunlit = smoothstep(0.16, 0.86, v_sun_shade * 0.46 + lobe_lit * 0.40 + v_top_shade * 0.14);

			if (!is_he) {
				// MG GroundDirt: warm ochre earth dust + dark kicked-up turf/clod core flecks.
				float clod_mask = smoothstep(0.64, 0.88, n3) * (1.0 - smoothstep(0.15, 0.72, y)) * (1.0 - smoothstep(0.15, 0.58, age));
				vec3 earth_shadow = vec3(0.10, 0.072, 0.042);
				vec3 earth_lit = vec3(0.46, 0.33, 0.19);
				vec3 clod_col = vec3(0.045, 0.032, 0.020);
				vec3 base_shadow = mix(earth_shadow, clod_col, clod_mask * 0.75);
				vec3 base_lit = mix(earth_lit, clod_col * 1.6, clod_mask * 0.65);

				vec3 sh = base_shadow * (0.42 * night_dim + 0.58 * sky_amb * 1.5);
				vec3 lt = base_lit * (sun_light * 0.88 + sky_amb * 0.45);
				col = mix(sh, lt, sunlit);
				alpha = plume_alpha;
			} else {
				// 20/30 mm GroundHeBurst: dark scorched soil + charcoal cordite smoke + warm flash underglow.
				float age_lift = smoothstep(0.22, 0.92, age);
				vec3 he_shadow = mix(vec3(0.025, 0.022, 0.019), vec3(0.072, 0.064, 0.056), age_lift);
				vec3 he_lit = mix(vec3(0.145, 0.115, 0.088), vec3(0.22, 0.19, 0.16), age_lift);

				vec3 sh = he_shadow * (0.42 * night_dim + 0.58 * sky_amb * 1.45);
				vec3 lt = he_lit * (sun_light * 0.82 + sky_amb * 0.42);
				col = mix(sh, lt, sunlit);
				alpha = plume_alpha;

				// Warm orange blast bounce illuminating the lower fountain during the initial HE flash.
				if (flash_or_spark > 0.004) {
					float lower_r = length(vec2(x * 1.15, (y - 0.18) * 1.65));
					float under_glow = (1.0 - smoothstep(0.05, 0.82, lower_r)) * (0.45 + 0.55 * fbm);
					col += vec3(2.40, 0.82, 0.12) * (under_glow * flash_or_spark * night_boost * 0.95);
					alpha = max(alpha, clamp(under_glow * flash_or_spark * 0.85 * border_mask, 0.0, 0.96));
				}
			}
			depth_fade_span = 0.50;
		}
	} else if (kind > 7.5) {
		// ── Kind 8: Airframe HE / 30 mm Minengeschoss dense dark grey-black explosive blast cloud ──
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float r_unwarped = length(p);
		if (r_unwarped >= 0.98) {
			discard;
		}
		float border = 1.0 - smoothstep(0.68, 0.97, r_unwarped);
		vec2 nuv = v_rot_uv * 3.1 + vec2(seed * 33.7 + age * 0.42, seed * 19.3 - age * 0.35);
		float n1 = vnoise(nuv);
		float n2 = vnoise(nuv * 2.35 + vec2(n1 * 1.05 - 0.50, age * 0.48));
		float n3 = vnoise(nuv * 4.8 + vec2(-n2 * 0.72, n1 * 0.68));
		float fbm = n1 * 0.50 + n2 * 0.34 + n3 * 0.16;

		float r_cloud = length(p + (vec2(n1, n2) - 0.5) * 0.58);
		if (r_cloud >= 1.04) {
			discard;
		}
		float radial = (1.0 - smoothstep(0.08, 0.96, r_cloud)) * border;
		float erode_lo = mix(0.10, 0.54, age);
		float wisp = smoothstep(erode_lo, erode_lo + 0.30, fbm * 0.78 + radial * 0.48);
		alpha = clamp(radial * wisp * op_scale * mix(1.0, 0.62, night), 0.0, 0.94);

		float n_sun = vnoise(nuv + v_sun_2d * 0.34);
		float lobe_lit = clamp((n1 - n_sun) * 3.0 + 0.48, 0.0, 1.0);
		float sunlit = smoothstep(0.16, 0.86, v_sun_shade * 0.46 + lobe_lit * 0.38 + v_top_shade * 0.16);

		// Deep charcoal-black explosive smoke lifting slightly to dark slate as it disperses.
		float age_lift = smoothstep(0.25, 0.95, age);
		vec3 blast_shadow = mix(vec3(0.018, 0.018, 0.020), vec3(0.060, 0.062, 0.068), age_lift);
		vec3 blast_lit = mix(vec3(0.11, 0.105, 0.10), vec3(0.21, 0.21, 0.22), age_lift);
		vec3 sh = blast_shadow * (0.40 * night_dim + 0.60 * sky_amb * 1.45);
		vec3 lt = blast_lit * (sun_light * 0.82 + sky_amb * 0.42);
		col = mix(sh, lt, sunlit);

		// Fiery orange-white interior blast bounce lighting the cloud core during detonation.
		if (flash_or_spark > 0.006) {
			float core_glow = (1.0 - smoothstep(0.04, 0.74, r_unwarped)) * (0.48 + 0.52 * fbm);
			col += vec3(2.85, 1.10, 0.22) * (core_glow * flash_or_spark * night_boost * 1.10);
			alpha = max(alpha, clamp(core_glow * flash_or_spark * 0.85 * border, 0.0, 0.96));
		}
		depth_fade_span = 0.26;
	} else if (kind > 6.5) {
		// ── Kind 7: Zerleger mid-air self-destruct cottony grey-white smoke puff & millisecond flash ──
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float r_unwarped = length(p);
		if (r_unwarped >= 0.98) {
			discard;
		}
		float border = 1.0 - smoothstep(0.68, 0.97, r_unwarped);
		if (sub_layer < 0.5) {
			// Sub-layer 0: Millisecond crisp airburst ignition flash.
			float core = (1.0 - smoothstep(0.0, 0.42, r_unwarped)) * border;
			float halo = (1.0 - smoothstep(0.08, 0.92, r_unwarped)) * border;
			vec3 core_col = vec3(3.40, 2.75, 1.75);
			vec3 halo_col = vec3(2.10, 0.95, 0.25);
			col = (core_col * core + halo_col * halo * 0.65) * night_boost;
			alpha = clamp((core * 1.15 + halo * 0.55) * flash_or_spark * op_scale, 0.0, 0.96);
			depth_fade_span = 0.14;
		} else {
			// Sub-layer 1: Spherical mid-air grey-white cottony smoke puff (1.2-2.2 m).
			vec2 nuv = v_rot_uv * 3.4 + vec2(seed * 41.3 + age * 0.25, seed * 23.9 - age * 0.20);
			float n1 = vnoise(nuv);
			float n2 = vnoise(nuv * 2.25 + vec2(n1 * 0.95 - 0.45, age * 0.35));
			float fbm = n1 * 0.60 + n2 * 0.40;

			float r_puff = length(p + (vec2(n1, n2) - 0.5) * 0.52);
			if (r_puff >= 1.04) {
				discard;
			}
			float radial = (1.0 - smoothstep(0.08, 0.95, r_puff)) * border;
			float erode_lo = mix(0.14, 0.58, age);
			float cotton = smoothstep(erode_lo, erode_lo + 0.32, fbm * 0.72 + radial * 0.52);
			alpha = clamp(radial * cotton * op_scale * mix(1.0, 0.24, night), 0.0, 0.86);

			float n_sun = vnoise(nuv + v_sun_2d * 0.32);
			float lobe_lit = clamp((n1 - n_sun) * 2.6 + 0.52, 0.0, 1.0);
			float sunlit = smoothstep(0.14, 0.86, v_sun_shade * 0.48 + lobe_lit * 0.34 + v_top_shade * 0.18);

			vec3 puff_shadow = vec3(0.32, 0.34, 0.37) * (0.42 * night_dim + 0.58 * sky_amb * 1.45);
			vec3 puff_lit = vec3(0.84, 0.85, 0.86) * (sun_light * 0.85 + sky_amb * 0.50);
			col = mix(puff_shadow, puff_lit, sunlit);
			if (flash_or_spark > 0.01) {
				col += vec3(2.20, 1.15, 0.35) * (flash_or_spark * (1.0 - smoothstep(0.0, 0.62, r_unwarped)) * night_boost * 0.85);
			}
			depth_fade_span = 0.20;
		}
	} else if (kind > 5.5) {
		// ── Kind 6: Incendiary (De Wilde / M23 / B-Patrone) bright white-blue/amber flash + white tuft ──
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float r_unwarped = length(p);
		if (r_unwarped >= 0.98) {
			discard;
		}
		float border = 1.0 - smoothstep(0.68, 0.97, r_unwarped);
		if (sub_layer < 0.5) {
			// Sub-layer 0: Brilliant magnesium/barium-nitrate white-blue / white-amber hit flash.
			float ang = atan(p.y, p.x);
			vec2 ang_dir = vec2(cos(ang), sin(ang));
			float rays = vnoise(ang_dir * 6.5 + vec2(seed * 23.1, seed * 11.7)) * 0.42;
			float r_star = r_unwarped - (rays - 0.20) * 0.55;
			float core = (1.0 - smoothstep(0.0, 0.38, r_star)) * border;
			float corona = (1.0 - smoothstep(0.06, 0.88, r_star)) * border;

			// Subtle alternation between white-blue (De Wilde / Mg) and white-amber (M23 / API) by caliber/seed.
			float blue_mix = smoothstep(0.25, 0.75, fract(seed * 7.13));
			vec3 white_blue = vec3(3.60, 4.05, 4.45);
			vec3 white_amber = vec3(4.25, 3.65, 2.35);
			vec3 core_col = mix(white_amber, white_blue, blue_mix);
			vec3 halo_col = mix(vec3(2.40, 1.55, 0.55), vec3(1.65, 2.35, 3.20), blue_mix);

			col = (core_col * core + halo_col * corona * 0.78) * night_boost;
			alpha = clamp((core * 1.20 + corona * 0.76) * flash_or_spark * op_scale, 0.0, 0.98);
			depth_fade_span = 0.12;
		} else {
			// Sub-layer 1: Crisp tiny white magnesium/phosphorus incendiary smoke tuft.
			vec2 nuv = v_rot_uv * 3.6 + vec2(seed * 17.3 + age * 0.35, seed * 29.7 - age * 0.28);
			float n1 = vnoise(nuv);
			float n2 = vnoise(nuv * 2.3 + vec2(n1 * 0.90 - 0.45, age * 0.4));
			float fbm = n1 * 0.58 + n2 * 0.42;

			float r_tuft = length(p + (vec2(n1, n2) - 0.5) * 0.48);
			if (r_tuft >= 1.02) {
				discard;
			}
			float radial = (1.0 - smoothstep(0.06, 0.94, r_tuft)) * border;
			float erode_lo = mix(0.12, 0.56, age);
			float wisp = smoothstep(erode_lo, erode_lo + 0.28, fbm * 0.74 + radial * 0.48);
			alpha = clamp(radial * wisp * op_scale * mix(1.0, 0.32, night), 0.0, 0.86);

			vec3 tuft_shadow = vec3(0.55, 0.58, 0.62) * (0.45 * night_dim + 0.55 * sky_amb * 1.45);
			vec3 tuft_lit = vec3(0.95, 0.96, 0.98) * (sun_light * 0.88 + sky_amb * 0.52);
			col = mix(tuft_shadow, tuft_lit, smoothstep(0.16, 0.84, v_sun_shade * 0.55 + v_top_shade * 0.25 + n1 * 0.20));
			if (flash_or_spark > 0.01) {
				col += vec3(2.80, 2.95, 3.20) * (flash_or_spark * (1.0 - smoothstep(0.0, 0.58, r_unwarped)) * night_boost * 0.65);
			}
			depth_fade_span = 0.16;
		}
	} else if (kind > 4.5) {
		// ── Kind 5: Dedicated blazing 20/30 mm HE detonation flash core (centered spherical billboard) ──
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float r_unwarped = length(p);
		if (r_unwarped >= 0.98) {
			discard;
		}
		float border = 1.0 - smoothstep(0.68, 0.97, r_unwarped);
		float ang = atan(p.y, p.x);
		vec2 ang_dir = vec2(cos(ang), sin(ang));
		float rays = vnoise(ang_dir * 3.8 + vec2(seed * 17.1, seed * 9.3)) * 0.36
			+ vnoise(ang_dir * 7.5 + vec2(-seed * 29.3, seed * 15.7)) * 0.22;
		float n_body = vnoise(v_rot_uv * 4.5 + vec2(seed * 31.7, age * 1.6));

		float r_blast = r_unwarped - (rays - 0.26) * 0.65;
		float hot_core = (1.0 - smoothstep(0.0, 0.36, r_blast)) * border;
		float blast_crown = (1.0 - smoothstep(0.04, 0.78, r_blast)) * smoothstep(0.18, 0.76, n_body * 0.65 + rays * 0.65) * border;
		float outer_halo = (1.0 - smoothstep(0.08, 0.96, r_unwarped)) * border;

		vec3 core_col = vec3(3.90, 2.95, 1.55);
		vec3 crown_col = vec3(2.75, 0.88, 0.11);
		vec3 halo_col = vec3(1.30, 0.36, 0.04);

		float intensity = flash_or_spark * night_boost;
		col = (core_col * hot_core + crown_col * blast_crown * 0.95 + halo_col * outer_halo * 0.42) * (0.72 + 0.58 * intensity);
		alpha = clamp((hot_core * 1.15 + blast_crown * 0.92 + outer_halo * 0.38) * flash_or_spark * op_scale, 0.0, 0.98);
		depth_fade_span = 0.25;
	} else {
		// ── Kind 3: Target / armor incandescent spark burst & brief metallic smoke puff ──
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float r_unwarped = length(p);
		if (r_unwarped >= 0.98) {
			discard;
		}
		float border = 1.0 - smoothstep(0.68, 0.97, r_unwarped);

		if (sub_layer < 0.5) {
			// Sub-layer 0: Razor-sharp incandescent white-amber radial spark needles & fine hot flecks.
			float ang = atan(p.y, p.x);
			vec2 ang_dir = vec2(cos(ang), sin(ang));

			// Fine, high-frequency radial spark needles streaking sharply outward from impact point.
			float ray_hi = vnoise(ang_dir * 19.0 + vec2(seed * 37.1, seed * 13.7));
			float ray_mid = vnoise(ang_dir * 9.5 + vec2(-seed * 21.4, seed * 47.9));
			float ray_sharp = pow(clamp(ray_hi * 0.68 + ray_mid * 0.32, 0.0, 1.0), 4.0);

			// Radial dash break so sparks read as fast-moving streaks with bright leading tips.
			float streak_break = vnoise(vec2(ang * 8.5 + seed * 19.0, r_unwarped * 7.5 - age * 5.2));
			float spark_reach = mix(0.28, 0.94, pow(clamp(ray_mid, 0.0, 1.0), 0.75));
			float radial_env = (1.0 - smoothstep(0.05, spark_reach, r_unwarped)) * smoothstep(0.03, 0.14, r_unwarped);
			float sparks = ray_sharp * radial_env * smoothstep(0.28, 0.72, streak_break) * 4.6;

			// Fine pinpoint hot ember sparks flying off the armor plate (polar-aligned, never chunky).
			float fleck_noise = vnoise(vec2(ang * 14.0 + seed * 53.7, r_unwarped * 16.0 - age * 4.2));
			float flecks = pow(smoothstep(0.80, 0.95, fleck_noise), 2.5) * (1.0 - smoothstep(0.20, 0.92, r_unwarped)) * 1.9;

			// Blinding white-hot center point at moment of armor penetration/ricochet.
			float hot_core = (1.0 - smoothstep(0.0, 0.22, r_unwarped)) * border;
			float warm_halo = (1.0 - smoothstep(0.04, 0.50, r_unwarped)) * border;

			float spark_energy = clamp(sparks + flecks, 0.0, 1.6) * border;
			vec3 white_core = vec3(4.10, 3.45, 2.20);
			vec3 amber_spark = vec3(3.05, 1.28, 0.18);
			vec3 orange_halo = vec3(1.55, 0.50, 0.07);

			float boost = night_boost * (0.82 + 0.52 * flash_or_spark);
			col = (white_core * hot_core
				+ mix(amber_spark, white_core * 0.90, smoothstep(0.42, 0.92, spark_energy)) * spark_energy
				+ orange_halo * warm_halo * 0.30) * boost;
			alpha = clamp((hot_core * 1.15 + spark_energy * 0.96 + warm_halo * 0.24) * flash_or_spark * op_scale, 0.0, 0.98);
			depth_fade_span = 0.10;
		} else {
			// Sub-layer 1: Brief metallic blue-grey / charcoal impact smoke puff.
			vec2 nuv = v_rot_uv * 3.3 + vec2(seed * 29.3 + age * 0.45, seed * 17.9 - age * 0.38);
			float n1 = vnoise(nuv);
			float n2 = vnoise(nuv * 2.3 + vec2(n1 * 0.95 - 0.45, age * 0.5));
			float fbm = n1 * 0.58 + n2 * 0.42;

			float r_smoke = length(p + (vec2(n1, n2) - 0.5) * 0.62);
			if (r_smoke >= 1.04) {
				discard;
			}
			float radial = (1.0 - smoothstep(0.06, 0.96, r_smoke)) * border;
			float erode_lo = mix(0.15, 0.56, age);
			float wisp = smoothstep(erode_lo, erode_lo + 0.30, fbm * 0.76 + radial * 0.44);
			alpha = clamp(radial * wisp * op_scale * mix(1.0, 0.65, night), 0.0, 0.88);

			float n_sun = vnoise(nuv + v_sun_2d * 0.32);
			float lobe_lit = clamp((n1 - n_sun) * 2.8 + 0.50, 0.0, 1.0);
			float sunlit = smoothstep(0.16, 0.86, v_sun_shade * 0.46 + lobe_lit * 0.38 + v_top_shade * 0.16);

			vec3 metal_shadow = vec3(0.075, 0.082, 0.095) * (0.42 * night_dim + 0.58 * sky_amb * 1.45);
			vec3 metal_lit = vec3(0.32, 0.34, 0.37) * (sun_light * 0.82 + sky_amb * 0.46);
			col = mix(metal_shadow, metal_lit, sunlit);

			// Subtle early warm amber rim from the spark flash inside the metallic puff.
			if (flash_or_spark > 0.01) {
				col += vec3(1.80, 0.72, 0.14) * (flash_or_spark * (1.0 - smoothstep(0.05, 0.65, r_unwarped)) * night_boost * 0.55);
			}
			depth_fade_span = 0.22;
		}
	}

	// Soft view-space camera near fade + reverse-Z safe opaque depth intersection fade.
	float frag_depth = -VERTEX.z;
	alpha *= smoothstep(1.2, 4.5, frag_depth);

	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-5) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		if (abs(scene_view.w) > 1e-6) {
			float scene_depth = -scene_view.z / scene_view.w;
			if (scene_depth > 0.0 && scene_depth < 18000.0) {
				float depth_diff = max(0.0, scene_depth - frag_depth);
				alpha *= smoothstep(0.0, depth_fade_span, depth_diff);
			}
		}
	}

	if (alpha <= 0.004) {
		discard;
	}

	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.96);
}
