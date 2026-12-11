// Roads, railways and bridges (spec 0009 steps 11–12). Colours come from the
// vertex colour (sRGB); COLOR.a selects a detail pattern:
//   0.00 plain · 0.25 road (worn verges) · 0.50 track bed (rails, sleepers)
//   0.75 masonry (stone courses) · 1.00 painted steel
// UV = (metres across the ribbon, metres along) for roads/rails and
// (metres along, metres up) for masonry; UV2.x = ribbon half-width.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

uniform float detail_distance = 450.0;
instance uniform vec4 fade = vec4(-2.0, -1.0, 1.0e9, 2.0e9);
#include "cloud_shadow_map.gdshaderinc"

varying vec3 world_pos;

vec3 srgb_to_linear(vec3 c) {
	return pow(max(c, vec3(0.0)), vec3(2.2));
}

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 to_cam = CAMERA_POSITION_WORLD - world_pos;
	float d = length(to_cam);
	float d_lod = length(vec3(to_cam.x, to_cam.y * 0.35, to_cam.z));
	float visible = smoothstep(fade.x, fade.y, d_lod) * (1.0 - smoothstep(fade.z, fade.w, d_lod));
	float dither = fract(52.9829189 * fract(dot(FRAGCOORD.xy, vec2(0.06711056, 0.00583715))));
	if (dither >= visible) {
		discard;
	}

	vec3 n = normalize(cross(dFdx(VERTEX), dFdy(VERTEX)));
	if (dot(n, VERTEX) > 0.0) {
		n = -n;
	}
	NORMAL = n;

	vec3 colour = srgb_to_linear(COLOR.rgb);
	float material = COLOR.a;
	float near = 1.0 - smoothstep(detail_distance * 0.6, detail_distance, d);
	float roughness = 0.95;
	float metallic = 0.0;

	if (material > 0.12 && material < 0.37) {
		// Road: worn, lighter verges and a faint centre wear band; patchy repairs.
		float edge = smoothstep(0.62, 1.0, abs(UV.x) / max(UV2.x, 0.5));
		colour = mix(colour, colour * vec3(1.18, 1.12, 1.0), edge);
		float patch = hash12(floor(vec2(UV.x * 0.5, UV.y / 6.0)));
		colour *= 0.94 + 0.1 * patch * near;
	} else if (material > 0.37 && material < 0.62) {
		// Track bed: ballast, timber sleepers and two steel rails (standard gauge).
		float across = abs(UV.x);
		float sleeper = step(fract(UV.y / 0.65), 0.32) * step(across, 1.25);
		colour = mix(colour, srgb_to_linear(vec3(0.24, 0.19, 0.15)), sleeper * near);
		float rail = 1.0 - smoothstep(0.03, 0.06, abs(across - 0.7175));
		colour = mix(colour, srgb_to_linear(vec3(0.33, 0.31, 0.3)), rail * near);
		metallic = 0.6 * rail * near;
		roughness = mix(roughness, 0.4, rail * near);
		colour *= 0.92 + 0.12 * hash12(floor(UV * 3.0)) * near;
	} else if (material > 0.62 && material < 0.87) {
		// Masonry: coursed stone with staggered joints.
		float course = floor(UV.y / 0.42);
		float joint_h = step(0.88, fract(UV.y / 0.42));
		float joint_v = step(0.94, fract(UV.x / 0.9 + course * 0.5));
		colour *= 1.0 - 0.18 * max(joint_h, joint_v) * near;
		colour *= 0.92 + 0.14 * hash12(vec2(floor(UV.x / 0.9 + course * 0.5), course));
	} else if (material > 0.87) {
		metallic = 0.25;
		roughness = 0.7;
	}

	float cs_w = 0.0;
	if (cloud_shadow_map_enabled > 0.5) {
		cs_w = sample_volumetric_cloud_shadow(world_pos);
		if (cs_w > 0.001) {
			colour *= mix(vec3(1.0), vec3(0.44, 0.51, 0.61), cs_w);
		}
	}

	ALBEDO = colour;
	ROUGHNESS = roughness;
	METALLIC = metallic;
	SPECULAR = 0.2 * (1.0 - cs_w * 0.65);
}
