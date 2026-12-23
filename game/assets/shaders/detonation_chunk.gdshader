shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, unshaded, shadows_disabled;

// Spec 0088 Phase 2: Tumbling 3D solid ballistic debris shards (earth clods, brick/masonry
// chunks, charred timber splinters, and glowing red-hot steel casing fragments) driven by
// DetonationFxSystem.Chunks.cs MultiMesh pool.
// Protected project-original shader (LICENSE-ASSETS.md / ADR-0015).
//
// Mesh: unit-radius low-poly faceted shard/icosahedron centered at origin.
// INSTANCE_CUSTOM: r = normAge (0..1),
//                  g = materialKind (0 = earth/soil clod,
//                                    1 = brick/masonry/concrete chunk,
//                                    2 = charred timber splinter,
//                                    3 = glowing red-hot steel casing fragment),
//                  b = seed (0..1),
//                  a = initialHeat (0..1, incandescent glow / scorch intensity).
// COLOR:           rgb = surface/material albedo tint,
//                  a = opacity (0..1).

// Atmosphere & ADR-0040 physical lighting contract.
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
varying vec4 v_color;
varying vec3 v_world_pos;
varying vec3 v_world_nrm;
varying vec3 v_local_pos;

float hash31(vec3 p) {
	p = fract(p * vec3(127.1, 311.7, 74.7));
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	return mix(mix(nx00, nx10, f.y), mix(nx01, nx11, f.y), f.z);
}

vec3 blackbody_ember_hdr(float temp_k) {
	float t = clamp((temp_k - 850.0) / 2650.0, 0.0, 1.0);
	if (t <= 0.001) {
		return vec3(0.0);
	}
	vec3 c_cherry = vec3(0.95, 0.08, 0.008);
	vec3 c_orange = vec3(1.00, 0.36, 0.045);
	vec3 c_gold = vec3(1.00, 0.72, 0.28);
	vec3 c_white = vec3(1.00, 0.94, 0.80);

	vec3 chroma = mix(c_cherry, c_orange, smoothstep(0.0, 0.35, t));
	chroma = mix(chroma, c_gold, smoothstep(0.32, 0.72, t));
	chroma = mix(chroma, c_white, smoothstep(0.68, 1.0, t));
	return chroma * mix(0.28, 9.5, pow(t, 2.65));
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
		float ndl = clamp(dot(world_nrm, ldir) * 0.75 + 0.25, 0.0, 1.0);
		accum += blast_light_col_energy[i].rgb * (energy * att * ndl);
	}
	return accum;
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_color = COLOR;

	float kind = v_custom.g;
	float seed = v_custom.b;

	// Deterministic per-shard non-uniform silhouette sculpting so one low-poly shard mesh
	// produces clods, blocky masonry, elongated timber splinters, and jagged steel shrapnel.
	vec3 p = VERTEX;
	float sx = 0.72 + hash31(vec3(seed * 17.3, 1.1, 2.3)) * 0.58;
	float sy = 0.65 + hash31(vec3(seed * 29.1, 3.7, 5.1)) * 0.62;
	float sz = 0.72 + hash31(vec3(seed * 43.7, 7.3, 9.7)) * 0.58;

	if (kind > 1.5 && kind < 2.5) {
		// Timber splinter: elongated jagged plank.
		sx *= 1.85;
		sy *= 0.34;
		sz *= 0.48;
	} else if (kind >= 2.5) {
		// Steel casing shrapnel: thin angular jagged plate.
		sx *= 1.35;
		sy *= 0.26;
		sz *= 0.92;
	} else if (kind >= 0.5) {
		// Brick / masonry chunk: blocky fractured stone.
		sx *= 1.18;
		sy *= 0.76;
		sz *= 0.94;
	}

	float lump = vnoise3(normalize(p + vec3(1e-4)) * 2.4 + vec3(seed * 19.3, seed * 7.1, -seed * 13.7));
	p *= vec3(sx, sy, sz) * mix(0.78, 1.24, lump);
	VERTEX = p;
	v_local_pos = p;

	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_nrm = normalize(mat3(MODEL_MATRIX) * NORMAL);
}

void fragment() {
	float age = clamp(v_custom.r, 0.0, 1.0);
	float kind = v_custom.g;
	float seed = v_custom.b;
	float init_heat = clamp(v_custom.a, 0.0, 1.0);
	float alpha = v_color.a * (1.0 - smoothstep(0.84, 1.0, age));
	if (alpha <= 0.02) {
		discard;
	}

	// Crisp per-facet normal from screen-space derivatives blended with interpolated vertex normal
	// for sharp fractured edges without needing high-poly meshes.
	vec3 n_smooth = normalize(v_world_nrm);
	vec3 n_flat = normalize(cross(dFdx(v_world_pos), dFdy(v_world_pos)));
	if (dot(n_flat, n_smooth) < 0.0) {
		n_flat = -n_flat;
	}
	vec3 n_w = normalize(mix(n_smooth, n_flat, kind < 0.5 ? 0.35 : 0.68));

	// Procedural micro-grit / wood grain / soot fracture pattern.
	vec3 gpos = v_local_pos * (kind > 1.5 && kind < 2.5 ? vec3(2.2, 11.0, 9.5) : vec3(7.5))
		+ vec3(seed * 23.1, -seed * 11.7, seed * 37.9);
	float grit = vnoise3(gpos);
	float fine = vnoise3(gpos * 2.3 + vec3(grit * 1.4));
	float tex = grit * 0.62 + fine * 0.38;

	// Physical ADR-0040 direct sun + cloud shadow + hemisphere ambient + blast bounce.
	float sun_ratio = clamp(sun_energy / max(sun_energy_ref, 0.05), 0.02, 2.5);
	float cloud_shadow = sample_volumetric_cloud_shadow(v_world_pos);
	vec3 sun_n = normalize(sun_dir);
	float ndl = clamp(dot(n_w, sun_n), 0.0, 1.0);
	vec3 sun_light = sun_color * sun_ratio * (1.0 - cloud_shadow * 0.78);

	float sky_day = smoothstep(0.0, 0.24, sun_ratio);
	vec3 sky_col = mix(sky_horizon, sky_top, clamp(n_w.y * 0.5 + 0.5, 0.0, 1.0));
	vec3 ground_col = sky_horizon * 0.32;
	vec3 hemi_amb = mix(ground_col, sky_col, clamp(n_w.y * 0.5 + 0.5, 0.0, 1.0))
		* 0.42 * ambient_energy * mix(0.12, 1.0, sky_day);
	vec3 blast_bounce = eval_blast_bounce(v_world_pos, n_w);

	vec3 base_albedo = v_color.rgb;
	float spec = 0.0;

	if (kind < 0.5) {
		// 0: Earth / soil clod (matte dark-to-mid clump with damp soil speckles).
		base_albedo *= mix(0.55, 1.18, tex);
	} else if (kind < 1.5) {
		// 1: Brick / masonry / concrete chunk (dusty light fracture face vs scorched face).
		float dust = smoothstep(0.45, 0.85, tex);
		base_albedo = mix(base_albedo * 0.72, mix(base_albedo, vec3(0.56, 0.53, 0.49), 0.35), dust);
	} else if (kind < 2.5) {
		// 2: Charred timber splinter (wood grain + blackened blast-charred ends).
		float char_mask = smoothstep(0.35, 0.85, abs(v_local_pos.x) * 0.75 + (1.0 - tex) * 0.45);
		base_albedo = mix(base_albedo * mix(0.68, 1.15, tex), vec3(0.035, 0.030, 0.026), char_mask * 0.82);
	} else {
		// 3: Steel casing shrapnel (dark scorched gunmetal iron with crisp metallic edge glint).
		base_albedo = mix(vec3(0.022, 0.024, 0.028), v_color.rgb * 0.20, tex);
		vec3 view_w = normalize(INV_VIEW_MATRIX[3].xyz - v_world_pos);
		vec3 half_v = normalize(sun_n + view_w);
		spec = pow(clamp(dot(n_w, half_v), 0.0, 1.0), 26.0) * 0.52;
	}

	vec3 lit = base_albedo * (sun_light * (0.14 + 0.86 * ndl) + hemi_amb + blast_bounce * 0.85)
		+ sun_light * spec;

	// Cooling incandescent ember glow restricted to thin hot fracture edges and attenuated
	// in bright daylight so shrapnel reads as dark jagged scorched iron, not peach diamonds.
	float flash_clamp = mix(1.0, 0.50, reduce_flashes);
	float day_atten = mix(1.0, 0.22, sky_day);
	float exp_scale = clamp(hdr_emission_scale, 0.25, 4.5) * flash_clamp * day_atten;
	float cool_curve = pow(max(0.0, 1.0 - age), kind >= 2.5 ? 1.85 : 2.15);
	float ember_weight = init_heat * cool_curve;
	if (ember_weight > 0.01) {
		float edge_mask = smoothstep(0.60, 0.92, fine) * (kind >= 2.5 ? 0.85 : 0.45);
		float peak_k = kind >= 2.5 ? 2150.0 : 1700.0;
		float temp_k = mix(820.0, peak_k, clamp(ember_weight * (0.45 + 0.55 * edge_mask), 0.0, 1.0));
		lit += blackbody_ember_hdr(temp_k) * edge_mask * ember_weight * exp_scale;
	}

	apply_volumetric_cloud_overlay_unshaded(SCREEN_UV, lit);
	ALBEDO = lit;
	ALPHA = clamp(alpha, 0.0, 1.0);
}
