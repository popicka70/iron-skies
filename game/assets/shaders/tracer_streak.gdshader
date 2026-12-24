shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled, skip_vertex_transform;

// Calibrated caliber-proportional single-ribbon tracer shader (Protected, ADR-0015 / ADR-0045 / Spec 0093).
// Mesh: single camera-facing unit quad (VERTEX.x in [-0.5, +0.5] across, VERTEX.z in [-0.5, +0.5] head->tail).
// UV.x: 0 = head, 1 = tail; UV.y: 0..1 across width.
// MODEL_MATRIX[0] length = caliber-scaled world core width (m); MODEL_MATRIX[2] length = streak length (m).
// COLOR: rgb = pyrotechnic halo chromaticity (linear), a = intensity envelope (ignition/burnout).
// INSTANCE_CUSTOM: r = caliber-scaled px_min floor, g = single-applied HDR emissive mult,
//                  b = halo radius mult, a = packed phase + flicker time.

varying vec4 v_color;
varying vec4 v_custom;
varying float v_foreshorten;

void vertex() {
	v_color = COLOR;
	v_custom = INSTANCE_CUSTOM;

	float world_width = max(0.005, length(MODEL_MATRIX[0].xyz));
	float seg_len = max(0.02, length(MODEL_MATRIX[2].xyz));

	vec3 center_view = (MODELVIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 seg_dir_view = normalize(mat3(MODELVIEW_MATRIX) * vec3(0.0, 0.0, 1.0));
	vec3 end_view = center_view + seg_dir_view * (VERTEX.z * seg_len);

	vec3 view_dir = normalize(-end_view);
	vec3 seg_screen = seg_dir_view - view_dir * dot(seg_dir_view, view_dir);
	float foreshorten = length(seg_screen);
	v_foreshorten = foreshorten;

	vec3 along_dir = foreshorten > 1e-4 ? (seg_screen / foreshorten) : vec3(0.0, 1.0, 0.0);
	vec3 right_dir = normalize(cross(along_dir, view_dir));

	// True viewport-normalized screen-space floor: max(w_world, px_min * 2 * w_clip / (proj_y * VIEWPORT_SIZE.y)).
	vec4 clip_pos = PROJECTION_MATRIX * vec4(end_view, 1.0);
	float w_clip = max(0.05, clip_pos.w);
	float proj_y = max(0.25, abs(PROJECTION_MATRIX[1][1]));
	float meters_per_px = (2.0 * w_clip) / (proj_y * max(1.0, VIEWPORT_SIZE.y));

	float px_min = max(0.5, INSTANCE_CUSTOM.r);
	float halo_mult = clamp(INSTANCE_CUSTOM.b, 0.5, 3.2);
	float core_width = max(world_width, px_min * meters_per_px);
	// Tight optical halo envelope keeps perceived width faithful to px_min without distant blobbing.
	float ribbon_width = core_width * (1.0 + 0.26 * halo_mult);

	// Modest end-on axial capsule floor prevents horizontal slit collapse without inflating distant dots.
	float axial_pad = ribbon_width * mix(0.62, 0.05, smoothstep(0.0, 0.35, foreshorten));
	vec3 final_view = end_view
		+ along_dir * ((UV.x - 0.5) * 2.0 * axial_pad)
		+ right_dir * (VERTEX.x * ribbon_width);

	VERTEX = final_view;
}

void fragment() {
	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;
	float end_on = 1.0 - smoothstep(0.0, 0.28, v_foreshorten);

	float hdr_mult = max(0.05, v_custom.g);
	float phase = v_custom.a;

	// Sleek rounded bullet/comet nose over along in [0..0.14] (eliminates blunt flat-nosed wedges)
	// tapering smoothly into a fine incandescent tail toward along = 1.0.
	float nose_len = mix(0.14, 0.32, end_on);
	float nose_t = clamp(along / max(0.02, nose_len), 0.0, 1.0);
	float nose_round = sqrt(nose_t * (2.0 - nose_t));
	float tail_taper = mix(1.0, 0.16, smoothstep(nose_len * 0.7, 1.0, along));
	float half_w = max(0.01, nose_round * tail_taper);

	float dist_norm = across / half_w;
	if (dist_norm >= 1.0) {
		discard;
	}

	float along_env = smoothstep(0.0, mix(0.045, 0.18, end_on), along)
		* smoothstep(1.0, mix(0.08, 0.20, end_on), along);

	// Tight Gaussian incandescent core + soft feathered chromatic halo (no solid polygon edges).
	float core = exp(-dist_norm * dist_norm * 7.8) * smoothstep(0.84, 0.06, along) * along_env;
	float halo = pow(1.0 - dist_norm, 2.25) * along_env;

	float spark = 0.93 + 0.07 * sin(along * 26.0 + phase * 6.2831853);
	float alpha = clamp((core * 0.96 + halo * 0.46) * spark * v_color.a, 0.0, 0.95);
	if (alpha <= 0.004) {
		discard;
	}

	// Single-applied HDR scaling preserving national chromaticity under AgX tonemapping
	// (avoids clipping 30 mm amber-orange streaks into flat white blobs at 600-1200 m).
	float white_hot_allow = smoothstep(0.55, 1.25, hdr_mult);
	vec3 halo_col = v_color.rgb * (0.74 * hdr_mult);
	vec3 core_tint = mix(v_color.rgb * 1.12, v_color.rgb * 0.74 + vec3(0.30, 0.26, 0.18), white_hot_allow);
	vec3 core_col = core_tint * (1.06 * hdr_mult);

	float core_weight = clamp(core / max(0.02, core + halo * 0.55), 0.0, 1.0);
	ALBEDO = mix(halo_col, core_col, core_weight);
	ALPHA = alpha;
}
