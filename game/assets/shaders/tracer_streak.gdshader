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

	// Resolution-independent 1080p-normalized screen-space core floor with gentle far-range
	// perspective taper so close/mid-range tracers read crisply on 1080p/1440p/4K displays
	// without piling into fat blobs at 500-700 m convergence.
	vec4 clip_pos = PROJECTION_MATRIX * vec4(end_view, 1.0);
	float w_clip = max(0.05, clip_pos.w);
	float proj_y = max(0.25, abs(PROJECTION_MATRIX[1][1]));
	float meters_per_px = (2.0 * w_clip) / (proj_y * max(1.0, VIEWPORT_SIZE.y));
	float ref_scale = max(1.0, VIEWPORT_SIZE.y / 1080.0);
	float dist_m = max(1.0, -end_view.z);
	// Hold full cockpit readability through the 0-220 m close zone and taper smoothly to 0.68x
	// at 900 m so mid/far-range deflection bursts remain crisp glowing needles rather than 1-px dust.
	float dist_taper = mix(1.0, 0.68, smoothstep(220.0, 900.0, dist_m));

	float px_min = max(0.5, INSTANCE_CUSTOM.r);
	float halo_mult = clamp(INSTANCE_CUSTOM.b, 0.5, 3.2);
	float core_width = max(world_width, px_min * dist_taper * ref_scale * meters_per_px);
	// Optical halo envelope preserves sleek needle proportions and strong caliber separation.
	float ribbon_width = core_width * (1.22 + 0.22 * halo_mult);

	// Modest end-on axial elongation keeps boreline cockpit fire crisp without fat teardrop blobs.
	float axial_pad = ribbon_width * mix(0.62, 0.08, smoothstep(0.0, 0.30, foreshorten));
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

	// Sleek burning comet needle: crisp rounded tip tapering gracefully into a fiery tail.
	float nose_len = mix(0.07, 0.16, end_on);
	float nose_t = clamp(along / max(0.02, nose_len), 0.0, 1.0);
	float nose_round = sqrt(nose_t * (2.0 - nose_t));
	float tail_taper = mix(1.0, 0.26, smoothstep(0.14, 1.0, along));
	float half_w = max(0.01, nose_round * tail_taper);

	float dist_norm = across / half_w;
	if (dist_norm >= 1.0) {
		discard;
	}

	// Hold luminous streak body down the bolt while tapering smoothly to a sharp glowing tip/tail.
	float head_in = smoothstep(0.0, mix(0.022, 0.08, end_on), along);
	float tail_out = smoothstep(1.0, mix(0.12, 0.24, end_on), along);
	float along_env = head_in * tail_out;

	// Smooth optical profile: intense pinpoint filament inside a vividly saturated chromatic glow.
	// Zero hard flat cutout edge (prevents cartoonish candy-corn teardrops while blocking sky washout).
	float core = exp(-dist_norm * dist_norm * 6.8) * smoothstep(0.92, 0.10, along) * head_in;
	float glow = exp(-dist_norm * dist_norm * 2.1) * along_env;
	float halo = pow(1.0 - dist_norm, 1.55) * along_env;

	float spark = 0.94 + 0.06 * sin(along * 26.0 + phase * 6.2831853);
	float alpha = clamp((core * 0.95 + glow * 0.88 + halo * 0.28) * spark * v_color.a, 0.0, 0.98);
	if (alpha <= 0.004) {
		discard;
	}

	// Two-zone AgX-resilient HDR color:
	// - Saturated chromatic fire glow (0.82 * hdr_mult) carries pure crimson, amber, gold, and
	//   emerald hues cleanly against pale horizon haze and bright clouds.
	// - Pinpoint incandescent center filament (1.36 * hdr_mult) adds crisp luminance pop & bloom
	//   only along the narrow spine so tracers read as fiery light rather than opaque cream blobs.
	float hot_core = smoothstep(0.52, 0.96, core) * smoothstep(0.95, 2.80, hdr_mult);
	vec3 halo_col = v_color.rgb * (0.82 * hdr_mult);
	vec3 core_tint = mix(v_color.rgb * 1.12, v_color.rgb * 0.98 + vec3(0.32, 0.24, 0.09), hot_core);
	vec3 core_col = core_tint * (1.36 * hdr_mult);

	float core_weight = smoothstep(0.24, 0.86, core);
	ALBEDO = mix(halo_col, core_col, core_weight);
	ALPHA = alpha;
}
