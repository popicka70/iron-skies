shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spec 0088 Phase 2 (upgrading Spec 0057 Layer 3): Ballistic debris chunks & incandescent
// sparks with tapered trailing dust/smoke whips ("rooster tails"), analytic blast-core bounce
// illumination, ADR-0040 physical sun scaling, and volumetric cloud overlay.
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// Instance transform encodes world-space ribbon:
//   MODEL_MATRIX[0].xyz = width marker (length = base ribbon width in metres),
//   MODEL_MATRIX[1].xyz = (headWorld - tailWorld) whip vector,
//   MODEL_MATRIX[3].xyz = midpoint (headWorld + tailWorld) * 0.5.
// INSTANCE_CUSTOM: r = normAge (0..1),
//                  g = kind (0 = earth/masonry/wood/snow clod + dust whip,
//                            1 = hot steel/aluminum spark streak,
//                            2 = thermite/incendiary blazing flare tail),
//                  b = seed (0..1),
//                  a = opacity (0..1).
// COLOR.rgb: debris/dust tint (kind 0) or spark core colour (kind 1/2).

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;

// Atmosphere & ADR-0040 physical lighting contract (zero hardcoded 1.4 divisor).
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform float sun_energy_ref = 1.4;
uniform float ambient_energy = 1.0;
uniform float hdr_emission_scale = 1.0;
uniform float reduce_flashes : hint_range(0.0, 1.0) = 0.0;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);

// Top-4 active analytic blast core bounce lights (world/RenderOrigin space).
uniform vec4 blast_light_pos_rad[4];    // xyz = pos (m), w = effective radius (m, <= 0 inactive)
uniform vec4 blast_light_col_energy[4]; // rgb = linear blackbody color, w = HDR bounce energy

uniform bool use_baked_atlas = false;

#include "volumetric_cloud_overlay.gdshaderinc"
#include "cloud_shadow_map.gdshaderinc"

varying vec4 v_custom;
varying vec3 v_tint;
varying float v_sun_shade;
varying vec3 v_world_pos;
varying vec3 v_world_nrm;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 41.37);
	return fract(p.x * p.y);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
		f.y);
}

vec3 blackbody_kelvin_hdr(float temp_k) {
	float t = clamp((temp_k - 950.0) / 3250.0, 0.0, 1.0);
	if (t <= 0.001) {
		return vec3(0.0);
	}
	vec3 c_red = vec3(1.00, 0.14, 0.015);
	vec3 c_orange = vec3(1.00, 0.42, 0.070);
	vec3 c_gold = vec3(1.00, 0.74, 0.36);
	vec3 c_white = vec3(1.00, 0.95, 0.85);
	vec3 chroma = mix(c_red, c_orange, smoothstep(0.0, 0.32, t));
	chroma = mix(chroma, c_gold, smoothstep(0.28, 0.68, t));
	chroma = mix(chroma, c_white, smoothstep(0.62, 1.0, t));
	return chroma * mix(0.45, 11.5, pow(t, 2.5));
}

vec3 eval_blast_bounce(vec3 world_pos, vec3 world_nrm) {
	vec3 accum = vec3(0.0);
	for (int i = 0; i < 4; i++) {
		float rad = blast_light_pos_rad[i].w;
		float energy = blast_light_col_energy[i].w;
		if (rad <= 0.001 || energy <= 0.001) {
			continue;
		}
		vec3 to_l = blast_light_pos_rad[i].xyz - world_pos;
		float d = length(to_l);
		if (d >= rad) {
			continue;
		}
		float att = 1.0 - d / rad;
		att = att * att;
		vec3 ldir = d > 1e-4 ? (to_l / d) : vec3(0.0, 1.0, 0.0);
		float wrap = clamp(dot(world_nrm, ldir) * 0.55 + 0.45, 0.18, 1.0);
		accum += blast_light_col_energy[i].rgb * (energy * att * wrap);
	}
	return accum;
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_tint = COLOR.rgb;

	vec3 center = MODEL_MATRIX[3].xyz;
	vec3 axis = MODEL_MATRIX[1].xyz;
	float axis_len = length(axis);
	vec3 axis_dir = axis_len > 1e-4 ? axis / axis_len : vec3(0.0, 1.0, 0.0);
	float width = max(0.06, length(MODEL_MATRIX[0].xyz));

	vec3 cam_pos = INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos - center;
	float cam_dist = length(to_cam);
	to_cam = cam_dist > 1e-4 ? to_cam / cam_dist : INV_VIEW_MATRIX[2].xyz;

	vec3 right = cross(to_cam, axis_dir);
	float r_len = length(right);
	right = r_len > 1e-4 ? right / r_len : INV_VIEW_MATRIX[0].xyz;
	vec3 fwd = cross(right, axis_dir);

	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(right * width, 0.0),
		vec4(axis, 0.0),
		vec4(fwd, 0.0),
		vec4(center, 1.0));
	NORMAL = vec3(0.0, 0.0, 1.0);

	v_world_pos = center + right * (VERTEX.x * width) + axis * VERTEX.y;
	v_world_nrm = normalize(axis_dir * 0.4 + to_cam * 0.6);
	vec3 sun_n = normalize(sun_dir);
	v_sun_shade = clamp(dot(v_world_nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
}

void fragment() {
	float age = clamp(v_custom.r, 0.0, 1.0);
	float kind = v_custom.g;
	float seed = v_custom.b;
	float op = v_custom.a;
	if (op <= 0.002) {
		discard;
	}

	// along = 0 at whip tail (-Y), 1 at debris head (+Y).
	float along = clamp(1.0 - UV.y, 0.0, 1.0);
	float across = abs(UV.x - 0.5) * 2.0;

	// Physical ADR-0040 lighting ratio + cloud shadow + top-4 analytic blast bounce.
	float sun_ratio = clamp(sun_energy / max(sun_energy_ref, 0.05), 0.03, 2.5);
	float cloud_shadow = sample_volumetric_cloud_shadow(v_world_pos);
	vec3 sun_light = sun_color * sun_ratio * (1.0 - cloud_shadow * 0.78);
	float sky_day = smoothstep(0.0, 0.24, sun_ratio);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.30) * 0.34 * ambient_energy * mix(0.12, 1.0, sky_day);
	vec3 blast_bounce = eval_blast_bounce(v_world_pos, normalize(v_world_nrm));

	float fade = smoothstep(0.0, 0.04, age) * (1.0 - smoothstep(0.68, 1.0, age));
	float flash_clamp = mix(1.0, 0.45, reduce_flashes);
	float exp_scale = clamp(hdr_emission_scale, 0.20, 6.0) * flash_clamp;

	vec3 col;
	float alpha;

	if (kind < 0.5) {
		// 0: Ballistic earth/masonry/timber/snow chunk trailing a soft feathery curved dust whip.
		float n = vnoise(vec2(along * 5.8 - age * 1.8 + seed * 19.3, (UV.x - 0.5) * 3.2 + seed * 11.7));
		float n2 = vnoise(vec2(along * 12.5 + seed * 7.1, UV.x * 5.0));
		float bend = (seed - 0.5) * 0.24 * sin(along * 3.14159);
		float across_w = abs(UV.x - 0.5 + bend + (n - 0.5) * 0.14) * 2.0;
		float whip_width = mix(0.96, 0.28, pow(along, 0.78));
		float body_mask = 1.0 - smoothstep(whip_width * 0.18, whip_width, across_w);
		float tail_fade = smoothstep(0.0, 0.50, along) * smoothstep(0.18, 0.85, n * 0.70 + n2 * 0.30);
		float head_chunk = smoothstep(0.84, 0.95, along) * (1.0 - smoothstep(0.16, 0.46, across_w));

		vec3 dust_col = v_tint * (sun_light * (0.45 + 0.55 * v_sun_shade) + sky_amb + blast_bounce * 0.85);
		vec3 chunk_col = v_tint * 0.34 * (sun_light * 0.65 + sky_amb + blast_bounce * 0.60);
		col = mix(dust_col, chunk_col, head_chunk);
		alpha = max(body_mask * tail_fade * 0.82, head_chunk * 1.05) * fade * op;
	} else {
		// 1: Hot steel/aluminum casing streak; 2: Thermite/incendiary blazing shower.
		float width = mix(0.55, 0.14, along);
		float streak = (1.0 - smoothstep(0.0, width, across)) * smoothstep(0.0, 0.65, along);
		float head = smoothstep(0.75, 0.96, along) * (1.0 - smoothstep(0.0, 0.45, across));

		float peak_k = kind > 1.5 ? mix(3900.0, 2200.0, age) : mix(3100.0, 1250.0, age);
		float tail_k = mix(1150.0, peak_k, clamp(along * 0.75 + head * 0.35, 0.0, 1.0));
		vec3 bb_col = blackbody_kelvin_hdr(tail_k) * mix(vec3(1.0), v_tint, 0.25) * exp_scale;
		col = bb_col * mix(0.55, 1.25, head);
		alpha = clamp((streak * 0.85 + head * 0.95) * fade * op, 0.0, 1.0);
	}

	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-4) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		if (abs(scene_view.w) > 1e-6) {
			float scene_depth = -scene_view.z / scene_view.w;
			if (scene_depth > 0.0 && scene_depth < 15000.0) {
				float depth_diff = max(0.0, scene_depth + VERTEX.z);
				alpha *= smoothstep(0.0, 0.75, depth_diff);
			}
		}
	}

	if (alpha <= 0.004) {
		discard;
	}
	apply_volumetric_cloud_overlay_unshaded(SCREEN_UV, col);
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.96);
}
