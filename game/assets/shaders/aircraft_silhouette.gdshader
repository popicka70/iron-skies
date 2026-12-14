shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled, fog_disabled, skip_vertex_transform;

// Aspect-preserving 3D oriented far aircraft silhouette (Protected, ADR-0015 / ADR-0024).
// Enforces a resolution- and FOV-independent angular thickness floor along outward
// normals while preserving true 3D bank, pitch, and planform proportions.
//
// COLOR:           rgb = base airframe silhouette tone, a = opacity (distance/atmo gated).
// INSTANCE_CUSTOM: r = min_half_thickness_m, g = contrast_darkening, b = 1.0 - transmittance, a = 1.0.

uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color = vec3(1.0, 1.0, 1.0);
uniform vec3 sky_horizon_color = vec3(0.68, 0.76, 0.84);
uniform vec3 fog_color = vec3(0.65, 0.72, 0.80);
uniform float night_factor = 0.0;
uniform float overcast_factor = 0.0;

varying vec4 v_color;
varying vec4 v_custom;
varying vec3 v_world_nrm;

void vertex() {
	v_color = COLOR;
	v_custom = INSTANCE_CUSTOM;

	vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 raw_nrm = mat3(MODEL_MATRIX) * NORMAL;
	float nrm_len = length(raw_nrm);
	vec3 world_nrm = nrm_len > 1e-5 ? (raw_nrm / nrm_len) : vec3(0.0, 1.0, 0.0);

	// Expand along outward normal in world meters so wings/fuselage never vanish sub-pixel
	// while keeping true aspect ratio and banking orientation intact.
	world_pos += world_nrm * INSTANCE_CUSTOM.r;

	v_world_nrm = world_nrm;
	VERTEX = (VIEW_MATRIX * vec4(world_pos, 1.0)).xyz;
	NORMAL = normalize((VIEW_MATRIX * vec4(world_nrm, 0.0)).xyz);
}

void fragment() {
	float alpha = clamp(v_color.a, 0.0, 1.0);
	if (alpha <= 0.008) {
		discard;
	}

	vec3 n = normalize(v_world_nrm);
	vec3 s_dir = normalize(sun_dir);
	float ndotl = clamp(dot(n, s_dir) * 0.5 + 0.5, 0.0, 1.0);
	float hemi = clamp(n.y * 0.5 + 0.5, 0.0, 1.0);

	// Preserve authentic lit-top vs dark-belly luminance split beyond shadow cascade cutoffs.
	float sun_weight = (1.0 - clamp(overcast_factor, 0.0, 1.0)) * (1.0 - clamp(night_factor, 0.0, 1.0));
	float lit_factor = mix(hemi, ndotl, 0.55 * sun_weight + 0.25);

	float darkening = clamp(v_custom.g, 0.0, 0.9);
	vec3 dark_belly = v_color.rgb * mix(0.28, 0.14, darkening) + sky_horizon_color * 0.03;
	vec3 lit_top = v_color.rgb * mix(0.85, 1.25, sun_weight) * sun_color + sky_horizon_color * 0.06;
	vec3 body_col = mix(dark_belly, lit_top, pow(lit_factor, 1.25));

	// Aerial perspective blend toward atmospheric horizon haze.
	float haze = clamp(v_custom.b * 0.82, 0.0, 0.92);
	vec3 final_col = mix(body_col, fog_color, haze);

	ALBEDO = final_col;
	ALPHA = alpha;
}
