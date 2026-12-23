shader_type spatial;
render_mode blend_mix, depth_draw_never, depth_test_disabled, cull_front, unshaded, shadows_disabled;

// Spec 0088 Phase 2 (upgrading Spec 0057 Layer 6a): Surface-aware depth-projected BoxMesh
// bomb craters & runway spall marks with 4-step radial Parallax Occlusion Mapping (POM),
// tangent normal-mapped lighting, smooth radial excavation reveal (0.08..0.45 s), cooling
// incandescent ember core (0..6 s), top-4 analytic blast bounce, steep-surface normal
// rejection (never projects onto walls/vehicles), cloud shadows, and volumetric cloud overlay.
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// INSTANCE_CUSTOM: r = style (1 = SoilPit, 2 = SandBowl, 3 = SnowPit, 4 = ConcreteSpall),
//                  g = seed (0..1),
//                  b = depth/rim relief intensity (0.3..1.0),
//                  a = opacity (0..1).
// COLOR (backward-compatible extension):
//   Legacy callers pass COLOR = (1, 1, 1, 1) -> b > 0.5 -> reveal = 1.0, emberHeat = 0.0.
//   Spec 0088 Wave 2 passes COLOR.b = 0.0 with:
//     r = reveal01 (0..1 smooth excavation reveal over 0.08..0.45 s),
//     g = emberHeat01 (0..1 cooling incandescent ember core over 0..6 s),
//     b = 0.0 (enables dynamic reveal & ember channels),
//     a = scorchScale (0..1, default 1.0).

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

// Phase 0 baked crater POM atlases (procedural fallback when use_baked_atlas = false).
uniform bool use_baked_atlas = false;
uniform sampler2D crater_pom_albedo : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D crater_pom_height_normal : filter_linear_mipmap, repeat_disable;
uniform float pom_depth_scale = 0.065;

#include "volumetric_cloud_overlay.gdshaderinc"
#include "cloud_shadow_map.gdshaderinc"

varying vec4 v_custom;
varying vec4 v_color;
varying vec3 v_tangent_x;
varying vec3 v_tangent_y;
varying vec3 v_up;
varying mat4 v_inv_model;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 37.91);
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

// Analytical crater heightfield in [0..1] (0 = pit floor, 0.5 = undisturbed ground, 1.0 = berm crest)
// used for 4-step POM in procedural fallback mode.
float procedural_crater_height(vec2 uv, float seed, float depth_k) {
	vec2 p = (uv - vec2(0.5)) * 2.0;
	float r_raw = length(p);
	float n_rim = vnoise(p * 3.8 + vec2(seed * 17.3, -seed * 9.1));
	float n_grit = vnoise(p * 11.5 + vec2(seed * 31.7, -seed * 13.3));
	float r = r_raw + (n_rim - 0.5) * 0.13;

	float h = 0.5;
	if (r < 0.54) {
		float u = r / 0.54;
		// Concave bowl descending to 0.02 at center.
		h = 0.5 - (1.0 - u * u) * 0.46 * depth_k;
	} else if (r < 0.86) {
		float u = (r - 0.54) / 0.32;
		// Raised displaced-earth berm crest peaking around r ~ 0.66.
		h = 0.5 + sin(u * 3.14159) * 0.42 * depth_k;
	}
	h += (n_grit - 0.5) * 0.06 * (1.0 - smoothstep(0.65, 0.96, r_raw));
	return clamp(h, 0.0, 1.0);
}

vec3 blackbody_ember_hdr(float temp_k) {
	float t = clamp((temp_k - 850.0) / 1850.0, 0.0, 1.0);
	if (t <= 0.001) {
		return vec3(0.0);
	}
	vec3 c_cherry = vec3(0.92, 0.075, 0.006);
	vec3 c_orange = vec3(1.00, 0.35, 0.040);
	vec3 c_gold = vec3(1.00, 0.72, 0.26);
	vec3 chroma = mix(c_cherry, c_orange, smoothstep(0.0, 0.48, t));
	chroma = mix(chroma, c_gold, smoothstep(0.45, 1.0, t));
	return chroma * mix(0.22, 6.2, pow(t, 2.4));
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
		float ndl = clamp(dot(world_nrm, ldir), 0.0, 1.0);
		accum += blast_light_col_energy[i].rgb * (energy * att * (0.20 + 0.80 * ndl));
	}
	return accum;
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_color = COLOR;
	v_inv_model = inverse(MODEL_MATRIX);
	v_tangent_x = normalize(MODEL_MATRIX[0].xyz);
	v_up = normalize(MODEL_MATRIX[1].xyz);
	v_tangent_y = normalize(MODEL_MATRIX[2].xyz);
}

void fragment() {
	float style = v_custom.r;
	float seed = v_custom.g;
	float depth_k = clamp(v_custom.b, 0.3, 1.0);
	float op = v_custom.a;

	// Dynamic excavation reveal & cooling ember channels (100% backward-compatible with COLOR = 1,1,1,1).
	bool has_dyn_color = (v_color.b <= 0.5);
	float reveal = has_dyn_color ? clamp(v_color.r, 0.0, 1.0) : 1.0;
	float ember_heat = has_dyn_color ? clamp(v_color.g, 0.0, 1.0) : 0.0;
	float scorch_scale = has_dyn_color ? clamp(v_color.a, 0.25, 1.5) : 1.0;

	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	bool valid_depth = (scene_raw > 1e-4);
	vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, max(scene_raw, 1e-4));
	vec4 view_pos = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
	vec3 vp_xyz = abs(view_pos.w) > 1e-6 ? (view_pos.xyz / view_pos.w) : vec3(0.0);
	vec4 world_pos = INV_VIEW_MATRIX * vec4(vp_xyz, 1.0);

	// Reconstruct scene surface normal from depth-buffer world_pos derivatives BEFORE any
	// non-uniform discard so helper pixels in 2x2 quads remain valid.
	vec3 dpdx = dFdx(world_pos.xyz);
	vec3 dpdy = dFdy(world_pos.xyz);
	vec3 raw_n = cross(dpdx, dpdy);
	float raw_n_len = length(raw_n);
	vec3 scene_nrm = raw_n_len > 1e-6 ? (raw_n / raw_n_len) : v_up;
	float up_align = abs(dot(scene_nrm, v_up));

	if (!valid_depth || style < 0.5 || op <= 0.002 || reveal <= 0.002 || abs(view_pos.w) <= 1e-6) {
		discard;
	}

	// Strict steep-surface normal rejection: craters NEVER project onto vertical walls,
	// trucks, tanks, or bridge piers (Spec 0088 Phase 2 Step 11).
	if (up_align < 0.55) {
		discard;
	}
	float slope_fade = smoothstep(0.55, 0.72, up_align);

	vec3 local_p = (v_inv_model * world_pos).xyz;
	if (abs(local_p.x) > 0.5 || abs(local_p.y) > 0.5 || abs(local_p.z) > 0.5) {
		discard;
	}

	// Random azimuthal rotation per crater so repeated bomb sticks never look stamped identically.
	float rot_ang = seed * 6.2831853;
	float ca = cos(rot_ang);
	float sa = sin(rot_ang);
	vec2 p_unrot = vec2(local_p.x, local_p.z) * 2.0;
	vec2 p_rot = vec2(p_unrot.x * ca - p_unrot.y * sa, p_unrot.x * sa + p_unrot.y * ca);
	vec3 tan_x = v_tangent_x * ca + v_tangent_y * sa;
	vec3 tan_y = -v_tangent_x * sa + v_tangent_y * ca;

	float y_fade = 1.0 - smoothstep(0.32, 0.50, abs(local_p.y));
	float r_init = length(p_rot);
	if (r_init >= 1.0) {
		discard;
	}

	// Smooth radial excavation reveal (0.08..0.45 s): pit opens outward behind lifting dust skirt.
	float reveal_r = mix(0.14, 1.08, smoothstep(0.0, 1.0, reveal));
	float reveal_mask = (1.0 - smoothstep(reveal_r - 0.16, reveal_r, r_init)) * smoothstep(0.0, 0.22, reveal);
	if (reveal_mask <= 0.004) {
		discard;
	}

	// 4-step radial Parallax Occlusion Mapping (POM) in crater tangent space.
	// Height convention: 0.0 = pit floor, 0.5 = ground plane, 1.0 = raised berm crest.
	vec2 uv0 = p_rot * 0.5 + vec2(0.5);
	vec3 view_w = normalize(INV_VIEW_MATRIX[3].xyz - world_pos.xyz);
	vec3 view_tan = vec3(dot(view_w, tan_x), dot(view_w, tan_y), max(dot(view_w, v_up), 0.22));
	float pom_amp = pom_depth_scale * depth_k * reveal * (style > 3.5 ? 0.55 : 1.0);
	vec2 delta_uv = (view_tan.xy / max(view_tan.z, 0.30)) * (pom_amp * 2.0);
	vec2 step_uv = delta_uv * 0.25;

	vec2 cur_uv = uv0 + delta_uv * 0.5;
	float cur_layer = 1.0;
	vec2 prev_uv = cur_uv;
	float prev_diff = 1.0;
	vec2 pom_uv = uv0;

	for (int s = 0; s < 4; s++) {
		vec2 sample_c = clamp(cur_uv, vec2(0.01), vec2(0.99));
		float h_samp = use_baked_atlas
			? texture(crater_pom_height_normal, sample_c).b
			: procedural_crater_height(sample_c, seed, depth_k);
		float diff = cur_layer - h_samp;
		if (diff <= 0.0) {
			float weight = clamp(prev_diff / max(prev_diff - diff, 1e-4), 0.0, 1.0);
			pom_uv = mix(prev_uv, cur_uv, weight);
			break;
		}
		prev_uv = cur_uv;
		prev_diff = diff;
		cur_uv -= step_uv;
		cur_layer -= 0.25;
		pom_uv = cur_uv;
	}
	pom_uv = clamp(pom_uv, vec2(0.005), vec2(0.995));
	vec2 p = (pom_uv - vec2(0.5)) * 2.0;
	float r_raw = length(p);
	if (r_raw >= 1.0) {
		discard;
	}

	float ang = atan(p.y, p.x);
	float ray_n = vnoise(vec2(ang * 3.5 + seed * 17.3, r_raw * 2.8 + seed * 9.1));
	float grit_n = vnoise(p * 11.5 + vec2(seed * 31.7, -seed * 13.3));
	float ray_streak = vnoise(vec2(ang * 7.64 + seed * 23.1, 1.5));
	float r = r_raw + (ray_n - 0.5) * 0.14;

	float pit_mask = 1.0 - smoothstep(0.18, 0.56, r);
	float rim_mask = smoothstep(0.40, 0.62, r) * (1.0 - smoothstep(0.68, 0.94, r));
	float apron_mask = (1.0 - smoothstep(0.55, 0.99, r_raw - ray_streak * 0.16)) * (0.45 + 0.55 * ray_streak);

	vec3 n_world;
	float atlas_mask = 1.0;
	vec3 atlas_detail = vec3(1.0);
	float ember_crack_mask = 0.0;
	float pit_ao = 1.0;

	if (use_baked_atlas) {
		vec4 alb_tex = texture(crater_pom_albedo, pom_uv);
		vec4 hn_tex = texture(crater_pom_height_normal, pom_uv);

		vec2 n_xy = (hn_tex.rg * 2.0 - vec2(1.0)) * mix(0.70, 1.30, depth_k);
		float n_z = sqrt(max(0.02, 1.0 - clamp(dot(n_xy, n_xy), 0.0, 0.96)));
		n_world = normalize(tan_x * n_xy.x + tan_y * n_xy.y + v_up * n_z);

		atlas_detail = alb_tex.rgb;
		atlas_mask = alb_tex.a;
		ember_crack_mask = hn_tex.a;
		pit_ao = mix(0.42, 1.05, smoothstep(0.05, 0.65, hn_tex.b));
	} else {
		// Analytical concave pit + raised berm normal + micro grit slope.
		vec2 dir2 = r_raw > 1e-4 ? p / r_raw : vec2(0.0);
		float slope = 0.0;
		if (r < 0.55) {
			slope = -sin(r / 0.55 * 1.5708) * 0.82 * depth_k;
		} else if (r < 0.85) {
			slope = sin((r - 0.55) / 0.30 * 3.14159) * 0.55 * depth_k;
		}
		float g_dx = (vnoise(p * 11.5 + vec2(0.18, 0.0) + vec2(seed * 31.7, -seed * 13.3)) - grit_n) * 0.85;
		float g_dy = (vnoise(p * 11.5 + vec2(0.0, 0.18) + vec2(seed * 31.7, -seed * 13.3)) - grit_n) * 0.85;
		n_world = normalize(v_up + tan_x * (dir2.x * slope + g_dx) + tan_y * (dir2.y * slope + g_dy));
		pit_ao = mix(0.48, 1.0, 1.0 - pit_mask * 0.65);

		float crack_n = vnoise(p * 16.0 + vec2(seed * 41.3, -seed * 23.7));
		float crack_v = 1.0 - abs(crack_n * 2.0 - 1.0);
		ember_crack_mask = smoothstep(0.52, 0.94, crack_v) * (1.0 - smoothstep(0.08, 0.58, r_raw));
	}

	// Physical ADR-0040 sun + volumetric cloud shadow + sky ambient + top-4 analytic blast bounce.
	float sun_ratio = clamp(sun_energy / max(sun_energy_ref, 0.05), 0.03, 2.5);
	float cloud_shadow = sample_volumetric_cloud_shadow(world_pos.xyz);
	vec3 sun_n = normalize(sun_dir);
	float ndl = clamp(dot(n_world, sun_n), 0.0, 1.0);
	vec3 sun_light = sun_color * sun_ratio * (1.0 - cloud_shadow * 0.78);
	float sky_day = smoothstep(0.0, 0.24, sun_ratio);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.35) * 0.28 * ambient_energy * mix(0.12, 1.0, sky_day);
	vec3 blast_bounce = eval_blast_bounce(world_pos.xyz, n_world);
	vec3 light = (sun_light * (0.22 + 0.78 * ndl) + sky_amb) * pit_ao + blast_bounce * 0.95;

	vec3 pit_col;
	vec3 rim_col;
	vec3 apron_col;
	float base_alpha;

	if (style < 1.5) {
		// 1: Soil / Grass deep excavated earth pit with raised brown berm.
		pit_col = mix(vec3(0.028, 0.022, 0.016), vec3(0.068, 0.052, 0.036), grit_n);
		rim_col = mix(vec3(0.115, 0.088, 0.058), vec3(0.20, 0.155, 0.105), grit_n);
		apron_col = mix(vec3(0.092, 0.075, 0.052), vec3(0.055, 0.046, 0.035), ray_streak);
		base_alpha = max(pit_mask * 0.94, max(rim_mask * 0.84, apron_mask * 0.44));
	} else if (style < 2.5) {
		// 2: Dry sand shallow ochre-tan bowl.
		pit_col = mix(vec3(0.20, 0.155, 0.095), vec3(0.32, 0.25, 0.155), grit_n);
		rim_col = mix(vec3(0.45, 0.36, 0.22), vec3(0.58, 0.46, 0.28), grit_n);
		apron_col = vec3(0.40, 0.32, 0.20);
		base_alpha = max(pit_mask * 0.86, max(rim_mask * 0.74, apron_mask * 0.36));
	} else if (style < 3.5) {
		// 3: Snow dark exposed earth core ringed by dirty grey displaced snow.
		pit_col = mix(vec3(0.040, 0.036, 0.032), vec3(0.092, 0.080, 0.066), grit_n);
		rim_col = mix(vec3(0.34, 0.35, 0.37), vec3(0.55, 0.57, 0.60), grit_n);
		apron_col = vec3(0.26, 0.27, 0.29);
		base_alpha = max(pit_mask * 0.94, max(rim_mask * 0.82, apron_mask * 0.44));
	} else {
		// 4: Concrete/tarmac compact pale-grey spall star with radial soot rays.
		float spall = 1.0 - smoothstep(0.08, 0.58, r_raw + (grit_n - 0.5) * 0.18);
		pit_col = mix(vec3(0.11, 0.11, 0.105), vec3(0.24, 0.235, 0.225), grit_n);
		rim_col = vec3(0.36, 0.355, 0.34);
		apron_col = vec3(0.052, 0.049, 0.047);
		base_alpha = max(spall * 0.88, apron_mask * 0.48 * (1.0 - smoothstep(0.2, 0.95, r_raw)));
	}

	vec3 albedo = mix(apron_col, rim_col, clamp(rim_mask * 1.25, 0.0, 1.0));
	albedo = mix(albedo, pit_col, clamp(pit_mask * 1.15, 0.0, 1.0));
	if (use_baked_atlas) {
		// Modulate per-medium tint with high-frequency neutral baked pit/ledge/ejecta detail.
		float det_lum = dot(atlas_detail, vec3(0.299, 0.587, 0.114));
		albedo *= mix(vec3(0.62), vec3(1.38), clamp(det_lum * 1.35, 0.0, 1.0));
		base_alpha = max(base_alpha * 0.45, atlas_mask * mix(0.85, 1.0, pit_mask));
	}
	// Scorch darkening in pit center.
	albedo *= mix(1.0, 0.58, pit_mask * clamp(scorch_scale, 0.0, 1.0) * 0.55);

	vec3 col = albedo * light;

	// Cooling incandescent ember core (0..6 s; richly visible at dusk/night under AgX).
	if (ember_heat > 0.004) {
		float flash_clamp = mix(1.0, 0.55, reduce_flashes);
		float exp_scale = clamp(hdr_emission_scale, 0.25, 6.0) * flash_clamp;
		float core_rad = 1.0 - smoothstep(0.06, 0.54, r_raw);
		float fissure = clamp(ember_crack_mask * 0.80 + core_rad * 0.35, 0.0, 1.0);
		float temp_k = mix(850.0, 2350.0, clamp(ember_heat * (0.45 + 0.75 * fissure), 0.0, 1.0));
		col += blackbody_ember_hdr(temp_k) * fissure * core_rad * ember_heat * exp_scale;
	}

	float alpha = base_alpha * op * y_fade * slope_fade * reveal_mask;
	if (alpha <= 0.006) {
		discard;
	}
	apply_volumetric_cloud_overlay_unshaded(SCREEN_UV, col);
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.95);
}
