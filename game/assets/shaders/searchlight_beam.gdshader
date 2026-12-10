// Procedural soft volumetric 1944 night air-raid searchlight cone shader.
// Protected project-original shader (ADR-0015). Zero external textures.
//
// Designed for a subdivided open-ended frustum cone (y in [0, 1], r0 ~ 0.9 m -> r1 ~ 165 m,
// radial_segments >= 24, rings >= 8) rendered via MultiMeshInstance3D:
//   - Grazing Fresnel pow(abs(dot(N, V)), 2.4) dissolves limb silhouettes completely so
//     ZERO crisp polygon/triangle edges ever appear from exterior or cockpit views.
//   - Smooth base lamp bloom -> bright carbon-arc shaft -> logarithmic/exponential high-sky fade.
//   - Seamless cylindrical 2-octave volumetric dust-mote shimmer (no UV.x seam).
//   - Soft reverse-Z safe depth-buffer intersection against terrain, buildings, and aircraft.
//
// MultiMesh per-instance attributes:
//   INSTANCE_CUSTOM.r = beam length in metres
//   INSTANCE_CUSTOM.g = per-beam intensity [0..1] (includes night_factor)
//   INSTANCE_CUSTOM.b = deterministic phase seed [0..1]
//   INSTANCE_CUSTOM.a = tip radius in metres
//   COLOR.rgb         = cool carbon-arc beam tint
shader_type spatial;
render_mode blend_add, depth_draw_never, cull_back, unshaded, shadows_disabled, fog_disabled;

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform float beam_time = 0.0;
uniform float night_factor : hint_range(0.0, 1.0) = 0.0;
uniform float beam_brightness = 0.48;

varying vec4 v_custom;
varying vec3 v_tint;
varying vec3 v_view_normal;
varying float v_height_norm;
varying float v_angle_rad;
varying float v_cam_dist;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.57);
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
	v_tint = COLOR.rgb;
	v_height_norm = clamp(UV.y, 0.0, 1.0);
	v_angle_rad = UV.x * 6.2831853;

	// Compute the true outward geometric cone normal directly from orthonormal basis axes,
	// avoiding non-uniform (tipRadius, length, tipRadius) MultiMesh normal skew.
	vec3 axis_x = normalize(MODEL_MATRIX[0].xyz);
	vec3 axis_y = normalize(MODEL_MATRIX[1].xyz);
	vec3 axis_z = normalize(MODEL_MATRIX[2].xyz);
	float beam_len = max(100.0, length(MODEL_MATRIX[1].xyz));
	float tip_r = max(1.0, length(MODEL_MATRIX[0].xyz));
	float slope = (tip_r * 0.993) / beam_len;

	vec3 world_normal = normalize(
		axis_x * cos(v_angle_rad)
		+ axis_z * sin(v_angle_rad)
		- axis_y * slope);
	v_view_normal = normalize((VIEW_MATRIX * vec4(world_normal, 0.0)).xyz);

	vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_cam_dist = length(CAMERA_POSITION_WORLD - world_pos);
}

void fragment() {
	float inst_intensity = v_custom.g * night_factor;
	if (inst_intensity <= 0.0005) {
		discard;
	}

	float beam_len = max(100.0, v_custom.r);
	float seed = v_custom.b;
	float h = clamp(v_height_norm, 0.0, 1.0);
	float height_m = h * beam_len;

	// Grazing Fresnel limb attenuation using exact analytical view-space cone normal:
	// bright soft luminous core down the center axis, dissolving to 0 well before the limb edge.
	float ndotv = clamp(abs(dot(normalize(v_view_normal), normalize(VIEW))), 0.0, 1.0);
	float limb_fade = pow(ndotv, 2.4) * smoothstep(0.05, 0.28, ndotv);
	if (limb_fade <= 0.0005) {
		discard;
	}
	// Subtle denser center-core boost right along the carbon-arc axis.
	float core_boost = 0.70 + 0.65 * pow(ndotv, 5.0);

	// Smooth lamp-aperture bloom right above ground (0..45 m) + graceful exponential
	// atmospheric scatter attenuation upward into the high night sky (strictly 0 before tip).
	float base_fade = smoothstep(0.0, 45.0, height_m);
	float throat_glow = 1.0 + 0.95 * exp(-height_m / 280.0);
	float sky_fade = exp(-h * 2.25) * pow(1.0 - smoothstep(0.16, 1.0, h), 1.55);
	float longitudinal = base_fade * throat_glow * sky_fade;

	// Seamless atmospheric dust-mote & humid-air shimmer drifting gently along the shaft.
	vec2 cyl = vec2(cos(v_angle_rad), sin(v_angle_rad));
	float t = beam_time;
	vec2 dust_uv1 = vec2(cyl.x * 1.45 + cyl.y * 0.85 + seed * 19.3, h * 9.5 - t * 0.085);
	vec2 dust_uv2 = vec2(cyl.y * 2.6 - cyl.x * 1.1 + seed * 37.1, h * 19.0 - t * 0.14 + 3.1);
	float dust = vnoise(dust_uv1) * 0.62 + vnoise(dust_uv2) * 0.38;
	float shimmer = 0.80 + 0.38 * dust;

	// Subtle carbon-arc lamp flicker.
	float arc_flicker = 0.96 + 0.04 * sin(t * 11.7 + seed * 62.83);

	// Soft camera near-plane dissolve (clean cockpit fly-past) & distant haze attenuation.
	float frag_depth = -VERTEX.z;
	float near_fade = smoothstep(14.0, 75.0, frag_depth);
	float dist_atten = exp(-v_cam_dist * 0.000080);

	// Reverse-Z safe soft intersection fade against opaque terrain, roofs, and cockpit frame.
	float depth_fade = 1.0;
	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-4) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		if (abs(scene_view.w) > 1e-6) {
			float scene_depth = -scene_view.z / scene_view.w;
			if (scene_depth > 0.0 && scene_depth < 22000.0) {
				float depth_diff = max(0.0, scene_depth - frag_depth);
				depth_fade = smoothstep(0.0, 14.0, depth_diff);
			}
		}
	}

	// Colour shift: warm-white carbon-arc throat near the ground cooling into pale silver-blue mist aloft.
	vec3 throat_col = vec3(0.98, 0.97, 0.91);
	vec3 shaft_col = mix(throat_col, v_tint, smoothstep(0.0, 0.18, h));

	float energy = limb_fade * core_boost * longitudinal * shimmer * arc_flicker
		* near_fade * dist_atten * depth_fade * inst_intensity * beam_brightness;

	if (energy <= 0.0004) {
		discard;
	}

	ALBEDO = shaft_col * energy;
	ALPHA = 1.0;
}
