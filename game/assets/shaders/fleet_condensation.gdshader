shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Fleet-wide GPU-aged volumetric trail ribbon shader for wingtip vortices (kind 0)
// and Schmidt-Appleman exhaust contrails (kind 1).
//
// Segments are uploaded once upon emission and aged on the GPU via `sim_time` so
// 36+ multi-engine formations render with minimal CPU overhead. Vertex cross-section
// tapers continuously between endpoint ages (`age_a` at UV.x=0 .. `age_b` at UV.x=1).
//
// INSTANCE_CUSTOM: r = spawn_time_a (s),
//                  g = kind (0=vortex, 1=contrail),
//                  b = dt_a_to_b (s, spawn_time_a - spawn_time_b >= 0),
//                  a = intensity (0..1).
// Instance COLOR:  r = start_width (m),
//                  g = end_width (m),
//                  b = inv_lifetime (1/s),
//                  a = 1.0.

uniform vec3 sun_dir = vec3(0.4, 0.7, 0.5);
uniform float sim_time = 0.0;

varying vec4 v_custom;
varying float v_age;
varying vec3 v_world_pos;
varying vec3 v_world_nrm;

float hash21(vec2 p) {
	p = fract(p * vec2(0.1031, 0.1030));
	p += dot(p, p.yx + 33.33);
	return fract((p.x + p.y) * p.x);
}

float vnoise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n00 = hash21(i);
	float n10 = hash21(i + vec2(1.0, 0.0));
	float n01 = hash21(i + vec2(0.0, 1.0));
	float n11 = hash21(i + vec2(1.0, 1.0));
	return mix(mix(n00, n10, f.x), mix(n01, n11, f.x), f.y);
}

void vertex() {
	float inv_life = COLOR.b;
	float age_a = max(0.0, (sim_time - INSTANCE_CUSTOM.r) * inv_life);
	float age_span = max(0.0, INSTANCE_CUSTOM.b * inv_life);
	float age_b = age_a + age_span;

	if (INSTANCE_CUSTOM.a <= 0.002 || age_a >= 1.0 || inv_life <= 0.0) {
		VERTEX = vec3(0.0);
		v_age = 1.0;
		v_custom = vec4(1.0, INSTANCE_CUSTOM.g, 0.0, 0.0);
		v_world_pos = vec3(0.0);
		v_world_nrm = vec3(0.0, 1.0, 0.0);
	} else {
		float vert_age = clamp(mix(age_a, age_b, UV.x), 0.0, 1.0);
		float w_t = vert_age * (0.70 + 0.30 * vert_age);
		float width = mix(COLOR.r, COLOR.g, w_t);

		// Billboard single ribbon quad around its segment axis toward the camera.
		vec3 seg_center = MODEL_MATRIX[3].xyz;
		vec3 seg_axis = MODEL_MATRIX[2].xyz;
		float seg_len = length(seg_axis);
		vec3 z_dir = seg_len > 1e-4 ? seg_axis / seg_len : vec3(0.0, 0.0, 1.0);
		vec3 to_cam = CAMERA_POSITION_WORLD - seg_center;
		vec3 side = cross(z_dir, to_cam);
		float side_len = length(side);
		vec3 basis_x = MODEL_MATRIX[0].xyz;
		vec3 basis_y = MODEL_MATRIX[1].xyz;
		side = side_len > 1e-4 ? side / side_len : basis_x;
		float sx = dot(side, basis_x);
		float sy = dot(side, basis_y);

		vec3 local_pos = vec3(sx * VERTEX.x * width, sy * VERTEX.x * width, VERTEX.z);
		v_age = vert_age;
		v_custom = vec4(vert_age, INSTANCE_CUSTOM.g, age_span, INSTANCE_CUSTOM.a);
		v_world_pos = (MODEL_MATRIX * vec4(local_pos, 1.0)).xyz;
		v_world_nrm = normalize(to_cam);
		VERTEX = local_pos;
	}
}

void fragment() {
	float age = clamp(v_age, 0.0, 1.0);
	float kind = v_custom.g;
	float intensity = v_custom.a;

	if (intensity <= 0.002 || age >= 0.998) {
		discard;
	}

	float across_signed = (UV.y - 0.5) * 2.0;

	// Sunlit top vs cool sky-lit underside shading.
	float sun_dot = clamp(abs(dot(v_world_nrm, normalize(sun_dir))) * 0.45 + 0.55, 0.0, 1.0);
	float up_bias = clamp(v_world_nrm.y * 0.5 + 0.5, 0.0, 1.0);
	float lit_t = clamp(sun_dot * 0.65 + up_bias * 0.35, 0.0, 1.0);

	float alpha;
	vec3 col;

	if (kind < 0.5) {
		// 0: Delicate ethereal silky high-g wingtip vortex condensation filament.
		vec2 p2 = v_world_pos.xz * 0.42 + vec2(v_world_pos.y * 0.31, -v_world_pos.y * 0.27);
		float n = vnoise2(p2);
		float n_hi = clamp((n - 0.25) * 1.9, 0.0, 1.0);
		float wobble = (n - 0.5) * mix(0.18, 0.55, age);
		float across = abs(across_signed + wobble);
		float core = smoothstep(0.46, 0.0, across) * 0.58;
		float halo = smoothstep(0.95, 0.14, across + (0.55 - n_hi) * 0.55) * 0.38;
		float fade = smoothstep(0.0, 0.015, age) * (1.0 - smoothstep(0.16, 1.0, age));
		col = mix(vec3(0.86, 0.91, 0.97), vec3(1.00, 1.00, 1.00), clamp(lit_t * 0.8 + n_hi * 0.2, 0.0, 1.0));
		alpha = (core + halo) * fade * intensity * 0.48;
	} else {
		// 1: High-altitude billowing ice-crystal exhaust contrail (Schmidt-Appleman).
		vec2 p_macro = v_world_pos.xz * 0.22 + vec2(v_world_pos.y * 0.17, -v_world_pos.y * 0.19);
		float n_macro = vnoise2(p_macro);
		float puff = clamp((n_macro - 0.18) * 1.9, 0.0, 1.0);
		float wobble = (n_macro - 0.5) * mix(0.24, 0.70, age);
		float across = abs(across_signed + wobble);
		float radius = mix(0.42, 0.96, puff);
		float body = smoothstep(radius, 0.06, across);
		float density = body * (0.50 + 0.50 * puff);
		float fade = smoothstep(0.0, 0.005, age) * (1.0 - smoothstep(0.42, 1.0, age));
		vec3 shadow_col = vec3(0.70, 0.80, 0.92);
		vec3 sun_col = vec3(1.00, 1.00, 1.00);
		col = mix(shadow_col, sun_col, clamp(lit_t * 0.48 + puff * 0.62, 0.0, 1.0));
		alpha = density * fade * intensity * 0.80;
	}

	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.92);
}
