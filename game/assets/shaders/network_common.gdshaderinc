#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "ground_weather.gdshaderinc"
uniform float detail_distance = 450.0;
instance uniform vec4 fade = vec4(-2.0, -1.0, 1.0e9, 2.0e9);
uniform sampler2DArray net_albedo_arr : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray net_normal_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float net_textures_enabled = 0.0;

varying vec3 world_pos;

vec3 srgb_to_linear(vec3 c) {
	return pow(max(c, vec3(0.0)), vec3(2.2));
}

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float net_value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = hash12(i);
	float b = hash12(i + vec2(1.0, 0.0));
	float c = hash12(i + vec2(0.0, 1.0));
	float d = hash12(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// Beyond the first terrain LOD the ground is drawn from a 50-200 m lattice that can stand metres
// above roads and rails laid on the real surface (spec 0069). Sliding the vertex along its own view
// ray keeps it on the same pixel and only wins the depth test. Zero nearby, where the ribbon already
// clears the ground, so nothing shows through close hills, buildings or trains.
const float LOD_BIAS_START = 900.0;
const float LOD_BIAS_SLOPE = 0.014;
const float LOD_BIAS_MAX = 70.0;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 to_camera = CAMERA_POSITION_WORLD - world_pos;
	float camera_distance = length(to_camera);
	float bias = clamp((camera_distance - LOD_BIAS_START) * LOD_BIAS_SLOPE, 0.0, LOD_BIAS_MAX);
	if (bias > 0.0) {
		VERTEX += transpose(mat3(MODEL_MATRIX)) * (to_camera / camera_distance * bias);
	}
}

void fragment() {
	vec3 to_cam = CAMERA_POSITION_WORLD - world_pos;
	float d = length(to_cam);
#ifndef NETWORK_NO_DITHER
	float d_lod = length(vec3(to_cam.x, to_cam.y * 0.35, to_cam.z));
	float visible = smoothstep(fade.x, fade.y, d_lod) * (1.0 - smoothstep(fade.z, fade.w, d_lod));
	float dither = fract(52.9829189 * fract(dot(FRAGCOORD.xy, vec2(0.06711056, 0.00583715))));
	if (dither >= visible) {
		discard;
	}
#endif

	vec3 n = normalize(cross(dFdx(VERTEX), dFdy(VERTEX)));
	if (dot(n, VERTEX) > 0.0) {
		n = -n;
	}
	NORMAL = n;
	vec3 n_world = (INV_VIEW_MATRIX * vec4(n, 0.0)).xyz;

	vec3 colour = srgb_to_linear(COLOR.rgb);
	float material = COLOR.a;
	// Spec 0040: dark vertex tint triggers blast-scorch soot modulation while preserving material alpha.
	float luma = dot(COLOR.rgb, vec3(0.3333));
	float scorch_amt = smoothstep(0.24, 0.08, luma);
	float near = 1.0 - smoothstep(detail_distance * 0.6, detail_distance, d);
	float tex_w = net_textures_enabled > 0.5 ? (1.0 - smoothstep(1400.0, 2200.0, d)) : 0.0;
	float nrm_w = net_textures_enabled > 0.5 ? (1.0 - smoothstep(500.0, 900.0, d)) : 0.0;
	float roughness = mix(0.95, 0.99, scorch_amt);
	float metallic = 0.0;

	if (material > 0.12 && material < 0.37) {
		// Road: PBR tarmac (0) or rural gravel track (1) + organic Early-Z matte verge feathering.
		float half_w = max(UV2.x, 0.5);
		float edge_norm = abs(UV.x) / half_w;
		float verge_noise = (net_value_noise(vec2(UV.y * 0.22, UV.x * 0.45)) - 0.5) * 0.16;
		float edge = smoothstep(0.68, 1.0, edge_norm + verge_noise);
		bool is_gravel = (COLOR.r - COLOR.b) > 0.04 || luma > 0.42;
		int road_slice = is_gravel ? 1 : 0;
		if (tex_w > 0.005) {
			vec2 road_uv = vec2(UV.x / max(half_w * 2.0, 2.5) + 0.5, UV.y * 0.11);
			vec4 tex_alb = texture(net_albedo_arr, vec3(road_uv, float(road_slice)));
			vec3 tex_mod = clamp(tex_alb.rgb / 0.79, vec3(0.50), vec3(1.40));
			colour *= mix(vec3(1.0), tex_mod, tex_w);
			roughness = mix(roughness, tex_alb.a, tex_w * 0.85);
			if (nrm_w > 0.005) {
				vec2 t_nrm = texture(net_normal_arr, vec3(road_uv, float(road_slice))).rg * 2.0 - 1.0;
				vec3 t_w = abs(n_world.y) < 0.92
					? normalize(cross(vec3(0.0, 1.0, 0.0), n_world))
					: vec3(1.0, 0.0, 0.0);
				vec3 b_w = normalize(cross(n_world, t_w));
				vec3 n_ws = normalize(n_world + (t_w * t_nrm.x + b_w * t_nrm.y) * (0.42 * nrm_w * (1.0 - edge * 0.65)));
				NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
			}
		} else {
			float patch = hash12(floor(vec2(UV.x * 0.5, UV.y / 6.0)));
			colour *= 0.94 + 0.10 * patch * near;
		}
		// Organic verge blending (zero discard/alpha for Early-Z): dusty olive-earth rural shoulder
		// or weathered curb tone, softening the cutout edge against underlying terrain.
		vec3 verge_col = is_gravel
			? mix(colour * vec3(0.84, 0.88, 0.68), vec3(0.095, 0.105, 0.055), 0.45)
			: mix(colour * vec3(0.95, 0.93, 0.84), vec3(0.11, 0.11, 0.08), 0.32);
		colour = mix(colour, verge_col, edge * 0.85);
		roughness = mix(roughness, 0.96, edge);
	} else if (material > 0.37 && material < 0.62) {
		// Track bed: PBR crushed-stone ballast (2), timber sleepers and two steel rails.
		if (tex_w > 0.005) {
			vec2 bal_uv = UV * 0.32;
			vec4 tex_alb = texture(net_albedo_arr, vec3(bal_uv, 2.0));
			vec3 tex_mod = clamp(tex_alb.rgb / 0.78, vec3(0.48), vec3(1.42));
			colour *= mix(vec3(1.0), tex_mod, tex_w);
			roughness = mix(roughness, tex_alb.a, tex_w * 0.80);
			if (nrm_w > 0.005) {
				vec2 t_nrm = texture(net_normal_arr, vec3(bal_uv, 2.0)).rg * 2.0 - 1.0;
				vec3 t_w = vec3(1.0, 0.0, 0.0);
				vec3 b_w = vec3(0.0, 0.0, 1.0);
				vec3 n_ws = normalize(n_world + (t_w * t_nrm.x + b_w * t_nrm.y) * (0.46 * nrm_w));
				NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
			}
		} else {
			colour *= 0.92 + 0.12 * hash12(floor(UV * 3.0)) * near;
		}
		float across = abs(UV.x);
		float sleeper = step(fract(UV.y / 0.65), 0.32) * step(across, 1.25);
		colour = mix(colour, srgb_to_linear(vec3(0.24, 0.19, 0.15)), sleeper * near);
		float rail = 1.0 - smoothstep(0.03, 0.06, abs(across - 0.7175));
		colour = mix(colour, srgb_to_linear(vec3(0.33, 0.31, 0.3)), rail * near);
		metallic = 0.6 * rail * near;
		roughness = mix(roughness, 0.4, rail * near);
	} else if (material > 0.62 && material < 0.87) {
		// Masonry: PBR coursed stone bridge/quay masonry (3).
		if (tex_w > 0.005) {
			vec2 mas_uv = UV * 0.25;
			vec4 tex_alb = texture(net_albedo_arr, vec3(mas_uv, 3.0));
			vec3 tex_mod = clamp(tex_alb.rgb / 0.79, vec3(0.45), vec3(1.42));
			colour *= mix(vec3(1.0), tex_mod, tex_w);
			roughness = mix(roughness, tex_alb.a, tex_w * 0.85);
			if (nrm_w > 0.005) {
				vec2 t_nrm = texture(net_normal_arr, vec3(mas_uv, 3.0)).rg * 2.0 - 1.0;
				vec3 t_w = abs(n_world.y) < 0.92
					? normalize(cross(vec3(0.0, 1.0, 0.0), n_world))
					: vec3(1.0, 0.0, 0.0);
				vec3 b_w = normalize(cross(n_world, t_w));
				vec3 n_ws = normalize(n_world + (t_w * t_nrm.x + b_w * t_nrm.y) * (0.48 * nrm_w));
				NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
			}
		} else {
			float course = floor(UV.y / 0.42);
			float joint_h = step(0.88, fract(UV.y / 0.42));
			float joint_v = step(0.94, fract(UV.x / 0.9 + course * 0.5));
			colour *= 1.0 - 0.18 * max(joint_h, joint_v) * near;
			colour *= 0.92 + 0.14 * hash12(vec2(floor(UV.x / 0.9 + course * 0.5), course));
		}
	} else if (material > 0.87) {
		metallic = 0.25;
		roughness = 0.7;
	}

	float net_spec = 0.20;
	vec4 on_ground = ground_weather(world_pos, 0.0);
	float weather_wetness = on_ground.x, weather_puddles = on_ground.y, weather_snow = on_ground.z;
	float weather_flow_time = on_ground.w > 0.02 ? ground_weather_levels.z : 0.0; // rings only while it rains
	if ((weather_wetness > 0.001 || weather_snow > 0.001) && material < 0.87) {
		if (weather_wetness > 0.001) {
			colour *= mix(1.0, 0.58, weather_wetness * 0.88);
			float puddle = 0.0;
			if (material < 0.37 && weather_puddles > 0.005) {
				float rut = exp(-pow(abs(abs(UV.x) - 1.15) * 1.4, 2.0));
				float p_n = net_value_noise(vec2(UV.x * 0.45, UV.y * 0.07));
				puddle = clamp(weather_puddles * (0.45 * rut + 0.65 * smoothstep(0.52, 0.80, p_n)), 0.0, 1.0);
				if (d < 260.0 && puddle > 0.08 && weather_flow_time > 0.0) {
					float rp = sin(UV.x * 16.0 + weather_flow_time * 9.0) * cos(UV.y * 16.0 - weather_flow_time * 7.5);
					vec3 n_ws = normalize(n_world + vec3(rp * 0.03 * puddle, 0.0, -rp * 0.03 * puddle));
					NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
				}
			}
			roughness = mix(roughness, 0.16, clamp(weather_wetness * 0.65 + puddle * 0.45, 0.0, 0.92));
			net_spec = mix(net_spec, 0.48, clamp(weather_wetness * 0.55 + puddle * 0.45, 0.0, 1.0));
		}
		if (weather_snow > 0.001) {
			float half_w = max(UV2.x, 1.5);
			float verge_w = material < 0.37 ? smoothstep(0.32, 0.92, abs(UV.x) / half_w) : 0.75;
			float s_cov = clamp(weather_snow * (0.30 + 0.68 * verge_w), 0.0, 0.92);
			colour = mix(colour, vec3(0.58, 0.65, 0.76), s_cov);
			roughness = mix(roughness, 0.72, s_cov);
		}
	}


	ALBEDO = colour;
	ROUGHNESS = roughness;
	METALLIC = metallic;
	SPECULAR = net_spec;
	FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
	direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
