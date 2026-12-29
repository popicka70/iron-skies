// Low-altitude 3D ground clutter grass & shrub ring shader (< 270 m AGL, Spec 0044 / 0135).
// INSTANCE_CUSTOM: x = random phase [0..1], y = normalized atlas cell (0..3)/4, z = hue shift, w = unused.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "ground_weather.gdshaderinc"

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec2 wind_dir = vec2(1.0, 0.0);
uniform float wind_strength = 0.085;
uniform float wind_time = 0.0;
uniform float agl_fade = 1.0;
uniform float fade_start = 155.0;
uniform float fade_end = 240.0;
uniform float alpha_scissor = 0.36;
uniform float night_gain = 1.0;
uniform float sun_sss_strength = 0.26;

varying vec3 v_world_pos;
varying float v_cam_dist;
varying float v_phase;
varying float v_tip;
varying float v_hue_shift;
varying vec2 v_atlas_uv;

float ign(vec2 p) {
	return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715))));
}

void vertex() {
	v_phase = INSTANCE_CUSTOM.x;
	float cell_idx = floor(INSTANCE_CUSTOM.y * 4.0 + 0.5);
	float col_i = mod(cell_idx, 2.0);
	float row_i = floor(cell_idx * 0.5);
	const float pad = 0.012;
	v_atlas_uv = vec2(
		(col_i + mix(pad, 1.0 - pad, UV.x)) * 0.5,
		(row_i + mix(pad, 1.0 - pad, UV.y)) * 0.5
	);
	v_hue_shift = INSTANCE_CUSTOM.z;
	v_tip = clamp(1.0 - UV.y, 0.0, 1.0);

	vec3 world_origin = MODEL_MATRIX[3].xyz;
	float origin_dist = length(world_origin - CAMERA_POSITION_WORLD);

	// Smooth height/scale taper across the outer distance & AGL fade bands so tufts sink
	// organically into the ground ortho rather than popping out via harsh screen-door grids.
	float dist_taper = 1.0 - smoothstep(fade_start, fade_end, origin_dist);
	float height_scale = clamp(dist_taper * smoothstep(0.0, 0.45, agl_fade), 0.0, 1.0);
	VERTEX.y *= mix(0.25, 1.0, height_scale);

	float t = wind_time > 0.0 ? wind_time : TIME;
	float phase = v_phase * 6.2831853;
	float bend = v_tip * v_tip;
	vec2 w_dir = dot(wind_dir, wind_dir) > 0.0001 ? normalize(wind_dir) : vec2(1.0, 0.0);
	float gust_wave = sin(dot(world_origin.xz, w_dir) * 0.14 - t * 2.4) * 0.48;
	float sway = (sin(t * 2.1 + phase) + 0.35 * sin(t * 4.3 + phase * 1.7) + gust_wave) * bend * wind_strength * 1.75;
	float cross_s = cos(t * 1.7 + phase) * bend * wind_strength * 0.85;
	vec3 ax = MODEL_MATRIX[0].xyz;
	vec3 az = MODEL_MATRIX[2].xyz;
	vec2 local_dir = vec2(
		dot(vec3(w_dir.x, 0.0, w_dir.y), ax / max(length(ax), 0.001)),
		dot(vec3(w_dir.x, 0.0, w_dir.y), az / max(length(az), 0.001))
	);
	vec2 local_perp = vec2(-local_dir.y, local_dir.x);
	VERTEX.x += local_dir.x * sway + local_perp.x * cross_s;
	VERTEX.z += local_dir.y * sway + local_perp.y * cross_s;
	VERTEX.y -= abs(sway) * 0.14 * v_tip;

	// Grounded upward tuft normal avoids dark back-face card seams.
	vec3 n_ws = normalize(vec3(VERTEX.x * 0.35, 0.90 + 0.30 * v_tip, VERTEX.z * 0.35));
	NORMAL = n_ws;

	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_pos = wp;
	v_cam_dist = length(wp - CAMERA_POSITION_WORLD);
	// Snow buries the tufts, one after the other.
	float buried = 1.05 * ground_weather(world_origin, 0.0).z;
	if (buried > 0.1 + 0.9 * fract(v_phase * 7.31) || agl_fade <= 0.005 || origin_dist > fade_end + 8.0) {
		VERTEX = vec3(0.0);
	}
}

void fragment() {
	float vis = agl_fade;
	if (v_cam_dist > fade_start) {
		vis *= 1.0 - clamp((v_cam_dist - fade_start) / max(1.0, fade_end - fade_start), 0.0, 1.0);
	}
	if (vis <= 0.005 || (vis < 0.995 && ign(FRAGCOORD.xy) >= vis)) {
		discard;
	}

	vec4 texel = texture(albedo_tex, v_atlas_uv);
	ALPHA = texel.a;
	ALPHA_SCISSOR_THRESHOLD = alpha_scissor;

	// Blend normal strongly upward so grass blades match the surrounding meadow terrain lighting
	// cleanly instead of appearing as dark scattered crumbs from 50-150 m AGL.
	vec3 up_view = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	NORMAL = normalize(mix(NORMAL, up_view, 0.58));

	vec3 col = texel.rgb;
	col *= vec3(1.0 + v_hue_shift * 0.08, 1.0 + v_hue_shift * 0.03, 1.0 - v_hue_shift * 0.06);
	vec2 cp = fract(v_world_pos.xz * 0.022) * 6.2831853;
	float patch_n = clamp(0.5 + 0.35 * sin(cp.x + cos(cp.y * 1.3)) * cos(cp.y - sin(cp.x * 0.9)) + v_hue_shift * 0.25, 0.0, 1.0);
	// Natural European meadow palette: muted olive-green turf matching ground ortho
	// (no bright neon-lime contrast against dark fields or airfield verges).
	col *= vec3(0.66, 0.72, 0.56);
	col *= mix(vec3(0.92, 0.98, 0.88), vec3(1.12, 1.04, 0.74), smoothstep(0.38, 0.86, patch_n) * (0.25 + 0.45 * v_tip));
	col *= mix(0.62, 1.02, smoothstep(0.0, 0.85, v_tip));
	col *= night_gain;

	float rough = 0.76;
	float spec = 0.16;
	vec3 to_frag = mat3(INV_VIEW_MATRIX) * VERTEX;
	float backlit = pow(clamp(dot(normalize(to_frag), atmo_sun.xyz), 0.0, 1.0), 2.2);
	float sss = sun_sss_strength * (0.28 + 0.72 * v_tip) * (1.0 + 0.90 * backlit) * night_gain;

	vec4 on_ground = ground_weather(v_world_pos, 0.0);
	float weather_wetness = on_ground.x, weather_snow = on_ground.z;
	if (weather_wetness > 0.001) {
		col *= mix(1.0, 0.80, weather_wetness);
		rough = mix(rough, 0.66, weather_wetness * 0.55);
		spec = mix(spec, 0.20, weather_wetness * 0.40);
	}
	if (weather_snow > 0.001) {
		float sn = clamp(weather_snow * smoothstep(0.20, 0.85, v_tip), 0.0, 0.92);
		col = mix(col, vec3(0.74, 0.78, 0.85), sn);
		rough = mix(rough, 0.68, sn);
		sss *= 1.0 - sn * 0.85;
	}

	ALBEDO = col;
	AO = mix(0.72, 1.0, smoothstep(0.0, 0.65, v_tip));
	AO_LIGHT_AFFECT = 0.35;
	ROUGHNESS = rough;
	SPECULAR = spec;
	BACKLIGHT = col * vec3(1.36, 1.50, 0.46) * sss;
	float frag_sun = cloud_sun_share(CAMERA_POSITION_WORLD + to_frag);
	FOG = atmo_fog_lit(to_frag, ALBEDO, frag_sun);
	direct_sun = vec2(frag_sun * cloud_sun_light.x, SPECULAR);
}
