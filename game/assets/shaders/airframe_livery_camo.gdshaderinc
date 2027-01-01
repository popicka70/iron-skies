// GPU procedural camouflage synthesis & field-mod trim overlays (Specs 0179 & 0181 / ADR-0073).
// Protected project-original shader module (ADR-0015). All rights reserved — never label CC BY.
//
// Included by airframe_pbr_core.gdshaderinc after af_hash31 / af_vnoise2 helpers.
// Declares zero `instance uniform` slots (safe with Godot 4 merged-mesh instance_index layout).
//
// Patterns (livery_camo_pattern):
//   1 = raf_disruptive        2 = lw_splinter          3 = vvs_wave
//   4 = usaaf_solid           5 = bare_metal           6 = desert_spots
//   7 = winter_whitewash      8 = night_bomber         9 = nachtjaeger_squiggle
//  10 = ww1_lozenge          11 = ww1_streaked        12 = ww1_dazzle_stripes
//  13 = ww2_field_bicolor    14 = ww1_doped_linen     15 = ww1_aluminum_dope
//
// Extra trims (livery_camo_params.w):
//   1 = dday-stripes          2 = sky-tail-band        3 = anti-glare
//   4 = anti-glare-trim       5 = vvs-3tone            6 = dday-lower
//   7 = jv44-belly            8 = checker-nose         9 = ww1-bicolor-tail
//  10 = plywood-hull         11 = bob-black-white-belly 12 = plywood-hull-trim
//  13 = ww1-white-rudder

vec2 af_hash22(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.xx + p3.yz) * p3.zy);
}

// 2D Voronoi nearest-cell ID + edge distance for authentic printed WW1 polygon lozenge.
vec3 af_voronoi2(vec2 p) {
	vec2 n = floor(p);
	vec2 f = fract(p);
	float min_d = 8.0;
	float sec_d = 8.0;
	vec2 best_cell = vec2(0.0);
	for (int j = -1; j <= 1; j++) {
		for (int i = -1; i <= 1; i++) {
			vec2 g = vec2(float(i), float(j));
			vec2 cell = n + g;
			vec2 o = af_hash22(cell) * 0.78 + vec2(0.11);
			vec2 r = g + o - f;
			float d = dot(r, r);
			if (d < min_d) {
				sec_d = min_d;
				min_d = d;
				best_cell = cell;
			} else if (d < sec_d) {
				sec_d = d;
			}
		}
	}
	float edge = sqrt(sec_d) - sqrt(min_d);
	return vec3(af_hash21(best_cell + vec2(17.3, 41.9)), edge, sqrt(min_d));
}

void af_eval_procedural_camo(
	int pattern,
	vec3 local_pos,
	vec3 local_n,
	vec3 nm_sample,
	float baked_ao,
	float detail_fade,
	float finish_wing_root_x,
	vec3 col_a,
	vec3 col_b,
	vec3 col_lo,
	vec3 col_ac,
	vec4 camo_params,
	vec4 airframe_bounds,
	vec4 wing_bounds,
	vec4 fuse_rect,
	vec4 fin_rect,
	vec4 band_params,
	vec4 topo_params,
	float bare_metal_param,
	bool is_multi_wing,
	out vec3 out_camo,
	out float out_trim_painted,
	out float out_metal_override,
	out float out_rough_override
) {
	float px = local_pos.x;
	float py = local_pos.y;
	float pz = local_pos.z;
	float abs_px = abs(px);

	float half_span = max(airframe_bounds.x, 2.0);
	float af_nose_z = airframe_bounds.y;
	float af_tail_z = airframe_bounds.z;
	float af_wing_y = airframe_bounds.w;
	float body_len = max(af_tail_z - af_nose_z, 4.0);

	float fin_x_center = topo_params.x;
	float fuse_x_center = topo_params.y;
	bool allow_fuse_mark = topo_params.z > 0.5;
	bool allow_fin_mark = topo_params.w > 0.5;
	float fuse_max_x = fuse_rect.w;
	float fin_max_x = band_params.w;

	float nx = px / half_span;
	float nz = clamp((pz - af_nose_z) / body_len, 0.0, 1.0);
	float ny = (py - af_wing_y) / max(0.65, body_len * 0.11);
	float demarc_h = camo_params.x;
	float softness = max(camo_params.y, 0.015);
	float mottle_str = camo_params.z;
	float extra_trim = camo_params.w;

	// Smooth wing vs fuselage/fin classification for clean leading-edge vs flank demarcation.
	float wroot = max(finish_wing_root_x, 0.55);
	float wing_zone = smoothstep(wroot * 0.85, wroot * 1.35, abs_px);
	float on_tail_fin = (abs(abs_px - fin_x_center) < max(fin_max_x * 1.5, 0.28)
		&& pz > fin_rect.x - 0.85 && py > af_wing_y + 0.15) ? 1.0 : 0.0;
	// On biplanes and triplanes, the upper wing center-section sits strictly above the fuselage
	// top decking and inside the wing chord band: keep fuselage spine & cockpit decking strictly
	// out of wing_zone so Albatros plywood and fuselage paint never bleed onto or off the spine.
	if (is_multi_wing && on_tail_fin < 0.5 && pz > wing_bounds.z - 0.35 && pz < wing_bounds.w + 0.35) {
		float upper_wing_y = fuse_rect.y + max(fuse_rect.z * 1.38, 0.66);
		float above_deck = smoothstep(upper_wing_y - 0.05, upper_wing_y + 0.05, py);
		wing_zone = max(wing_zone, above_deck);
	}
	float wing_upper = smoothstep(-0.08, 0.12, local_n.y);
	float demarc_wobble = (af_vnoise2(vec2(nz * 8.5 + 1.3, nx * 2.1)) - 0.5) * 0.16;
	float fuse_upper = smoothstep(demarc_h - 0.22 + demarc_wobble, demarc_h + 0.22 + demarc_wobble, ny + local_n.y * 0.28);
	float top_deck_upper = smoothstep(0.46, 0.72, local_n.y);
	float upper_mask = mix(max(fuse_upper, top_deck_upper), wing_upper, wing_zone * (1.0 - on_tail_fin));
	if (on_tail_fin > 0.5) {
		upper_mask = (pattern == 8) ? 0.0 : max(fuse_upper, 0.35);
	}

	vec2 p2 = vec2(nx * 2.65, nz * 3.85);
	float w1 = af_vnoise2(p2 + vec2(3.7, 1.9)) - 0.5;
	float w2 = af_vnoise2(p2 * 2.15 + vec2(-5.2, 8.4)) - 0.5;
	vec3 upper_col = col_a;
	vec3 base_camo = col_lo;
	float local_metal = bare_metal_param;
	float local_rough = -1.0;

	if (pattern == 1) {
		// RAF / Commonwealth sweeping curved A-scheme disruptive camouflage.
		float flow = sin((nx * 1.85 + nz * 3.05 + w1 * 1.25 + w2 * 0.38) * 3.14159);
		float band_m = smoothstep(-softness * 2.2, softness * 2.2, flow);
		upper_col = mix(col_a, col_b, band_m);
		base_camo = mix(col_lo, upper_col, upper_mask);
	} else if (pattern == 2) {
		// Luftwaffe crisp angular splinter polygons + optional airbrushed flank/fin mottle.
		float d1 = abs(nx) * 1.35 + nz * 2.25;
		float d2 = abs(nx) * 2.10 - nz * 1.45;
		float d3 = nx * 0.95 + nz * 3.10;
		float s1 = step(0.46, fract(d1 * 0.72 + 0.14));
		float s2 = step(0.52, fract(d2 * 0.65 + 0.37));
		float s3 = step(0.48, fract(d3 * 0.55 + 0.61));
		float facet = clamp((s1 + s2 + s3) - 1.0, 0.0, 1.0);
		float edge_d = min(abs(fract(d1 * 0.72 + 0.14) - 0.46), abs(fract(d2 * 0.65 + 0.37) - 0.52));
		float spl = mix(facet, 0.5, 1.0 - smoothstep(0.0, softness * 0.55, edge_d));
		upper_col = mix(col_a, col_b, spl);
		base_camo = mix(col_lo, upper_col, upper_mask);
		if (mottle_str > 0.04) {
			float flank_zone = (1.0 - wing_zone * (1.0 - on_tail_fin)) * (1.0 - upper_mask * 0.82) * smoothstep(-0.48, 0.05, ny);
			float m_hi = af_vnoise2(vec2(pz * 3.1 + 2.4, py * 3.7 - 1.1));
			float m_lo = af_vnoise2(vec2(pz * 1.55 - 4.3, py * 2.05 + 6.7));
			float dab_a = smoothstep(0.56 - mottle_str * 0.12, 0.78, m_hi * 0.62 + m_lo * 0.38);
			float dab_b = smoothstep(0.58 - mottle_str * 0.10, 0.82, af_vnoise2(vec2(pz * 2.6 - 7.1, py * 3.2 + 3.9)));
			base_camo = mix(base_camo, col_b, clamp(dab_b * flank_zone * mottle_str * 0.78, 0.0, 0.85));
			base_camo = mix(base_camo, col_a, clamp(dab_a * flank_zone * mottle_str * 0.72, 0.0, 0.82));
		}
	} else if (pattern == 3) {
		// Soviet VVS broad flowing 2- or 3-tone NKAP wave camouflage.
		float wave = sin((nx * 1.45 - nz * 2.75 + w1 * 1.35 + w2 * 0.45) * 3.14159);
		float m2 = smoothstep(-softness * 2.6, softness * 2.6, wave);
		upper_col = mix(col_a, col_b, m2);
		if (extra_trim > 4.5 && extra_trim < 5.5) {
			float wave3 = sin((nx * 2.15 + nz * 1.95 - w1 * 1.10 + 1.4) * 3.14159);
			float m3 = smoothstep(0.32 - softness, 0.32 + softness * 2.0, wave3);
			upper_col = mix(upper_col, col_ac, m3 * 0.90);
		}
		base_camo = mix(col_lo, upper_col, upper_mask);
	} else if (pattern == 4) {
		// USAAF / Solid upper (with subtle sun fade + optional Medium Green blotched wing edges).
		float sun_fade = smoothstep(0.35, 0.95, local_n.y) * (0.04 + 0.05 * (w1 + 0.5));
		upper_col = col_a * (1.0 + sun_fade);
		if (mottle_str > 0.08 && wing_zone > 0.25) {
			float wing_edge_n = af_vnoise2(vec2(nx * 9.0 + 1.7, nz * 12.0 - 2.3));
			float blotch = smoothstep(0.56, 0.78, wing_edge_n) * wing_zone * smoothstep(0.15, 0.65, abs(local_n.z) + 0.28);
			upper_col = mix(upper_col, col_b, clamp(blotch * mottle_str * 0.85, 0.0, 0.85));
		}
		base_camo = mix(col_lo, upper_col, upper_mask);
	} else if (pattern == 5) {
		// Natural Alclad bare metal: crisp per-sheet alloy tone & satin aluminum variation.
		vec3 sheet_id = floor(local_pos / vec3(0.72, 0.62, 0.95));
		float sh = af_hash31(sheet_id + vec3(7.3, 2.1, 13.7));
		float sh2 = af_hash31(sheet_id + vec3(23.1, 9.4, 4.2));
		vec3 alclad = mix(col_a, col_b, sh);
		alclad *= mix(vec3(0.96, 0.97, 1.02), vec3(1.03, 1.01, 0.96), sh2);
		base_camo = alclad;
	} else if (pattern == 6) {
		// Mediterranean / North Africa Trop / WW1 Field Dapple: base + irregular dark spots.
		float spot_n = af_vnoise2(vec2(nx * 8.5 + w1 * 1.4, nz * 11.5 + w2 * 1.4)) * 0.65
			+ af_vnoise2(vec2(nx * 16.0 - 3.1, nz * 21.0 + 5.7)) * 0.35;
		float spots = smoothstep(0.58 - mottle_str * 0.08, 0.74, spot_n);
		upper_col = mix(col_a, col_b, clamp(spots * max(mottle_str, 0.85), 0.0, 0.95));
		base_camo = mix(col_lo, upper_col, upper_mask);
	} else if (pattern == 7) {
		// Temporary Winter Whitewash worn along leading edges, panel seams, and airflow streaks.
		float streaky = af_vnoise2(vec2(px * 3.8 + py * 2.2, pz * 0.65 + 4.1));
		float macro_ch = af_vnoise2(vec2(nx * 4.2 + 2.3, nz * 5.8 - 1.7));
		float nm_seam = smoothstep(0.06, 0.22, length(nm_sample.xy - vec2(0.5)) * 2.0);
		float le_wear = smoothstep(-0.35, -0.78, local_n.z) * 0.42;
		float cover = clamp(0.84 - (1.0 - streaky) * 0.28 - (1.0 - macro_ch) * 0.24 - nm_seam * 0.22 - le_wear, 0.14, 0.96);
		upper_col = mix(col_b, col_a, cover);
		base_camo = mix(col_lo, upper_col, upper_mask);
	} else if (pattern == 8) {
		// Bomber Command / Wilde Sau Night: high-demarcation matte black flanks/belly + dark upper camo.
		float flow = sin((nx * 1.90 + nz * 2.95 + w1 * 1.20) * 3.14159);
		upper_col = mix(col_a, col_b, smoothstep(-softness * 2.2, softness * 2.2, flow));
		base_camo = mix(col_lo, upper_col, upper_mask);
	} else if (pattern == 9) {
		// Luftwaffe Nachtjaeger RLM 76 Wellenmuster sinuous dark squiggles over pale grey-blue.
		float qx = px * 2.35 + af_vnoise2(vec2(pz * 1.35 + 1.1, px * 1.35)) * 1.95;
		float qz = pz * 2.35 + af_vnoise2(vec2(px * 1.45 - 3.7, py * 1.65 + 2.1)) * 1.95;
		float squig1 = 1.0 - smoothstep(0.06, 0.26, abs(sin(qx * 2.2 + qz * 1.6 + py * 2.4)));
		float squig2 = 1.0 - smoothstep(0.05, 0.24, abs(sin(qx * 1.5 - qz * 2.5 - py * 1.8 + 1.7)));
		float squig = clamp(max(squig1, squig2 * 0.85) * max(mottle_str, 0.85), 0.0, 0.90);
		float top_and_flanks = smoothstep(-0.35, 0.15, local_n.y + 0.35) * (1.0 - smoothstep(-0.65, -0.92, local_n.y));
		base_camo = mix(col_a, col_b, squig * top_and_flanks);
	} else if (pattern == 10) {
		// WW1 German 5-colour / 4-colour printed Flugzeugstoff polygon lozenge (Spec 0186):
		// Authentic 14-19 cm irregular polygons laid in 1.36 m chordwise bolts with stitched bolt
		// seams, roller-print ink bleed, muted Methuen organic dye palettes, and crisp 42 mm
		// chordwise rib tapes (Rippenbaender) every 24 cm breaking up the mosaic.
		float bolt_id = floor(abs_px / 1.36);
		float bolt_phase = fract(abs_px / 1.36);
		float bolt_off = af_hash21(vec2(bolt_id + 3.1, 7.7)) * 4.5;
		vec2 lp_raw = (abs(local_n.x) > 0.55 && wing_zone < 0.5)
			? vec2(pz * 6.0 + 1.3, py * 6.2 - 0.7)
			: vec2(px * 6.1 + pz * 0.42, (pz + bolt_off) * 6.4 - px * 0.22);
		vec3 vor = af_voronoi2(lp_raw);
		int cid = int(floor(vor.x * 5.0));
		bool dark_4col = dot(col_a, vec3(0.299, 0.587, 0.114)) < 0.065;
		// Linearized Methuen-derived organic Flugzeugstoff dye sets (yellowed under clear dope/varnish).
		vec3 u0 = dark_4col ? vec3(0.036, 0.062, 0.040) : vec3(0.048, 0.078, 0.042); // dark green
		vec3 u1 = dark_4col ? vec3(0.072, 0.048, 0.088) : vec3(0.115, 0.064, 0.095); // dusty mauve
		vec3 u2 = dark_4col ? vec3(0.105, 0.078, 0.044) : vec3(0.165, 0.066, 0.038); // spice brown
		vec3 u3 = dark_4col ? vec3(0.032, 0.048, 0.082) : vec3(0.038, 0.058, 0.105); // slate blue
		vec3 u4 = dark_4col ? vec3(0.072, 0.078, 0.045) : vec3(0.265, 0.185, 0.078); // ochre-tan
		vec3 loz_up = (cid == 0) ? u0 : ((cid == 1) ? u1 : ((cid == 2) ? u2 : ((cid == 3) ? u3 : u4)));

		vec3 d0 = vec3(0.195, 0.265, 0.165); // pale sage
		vec3 d1 = vec3(0.235, 0.175, 0.220); // pale mauve
		vec3 d2 = vec3(0.440, 0.355, 0.165); // warm tan
		vec3 d3 = vec3(0.160, 0.255, 0.365); // sky blue
		vec3 d4 = vec3(0.375, 0.195, 0.185); // dusty salmon
		vec3 loz_dn = (cid == 0) ? d0 : ((cid == 1) ? d1 : ((cid == 2) ? d2 : ((cid == 3) ? d3 : d4)));

		// Roller-print edge ink bleed + subtle organic dye mottling & woven linen micro-grain.
		float bleed = 1.0 - smoothstep(0.0, 0.065, vor.y);
		float dye_mottle = 0.92 + 0.16 * af_vnoise2(lp_raw * 0.55 + vec2(9.2, -4.1));
		loz_up *= (1.0 - bleed * 0.12) * dye_mottle;
		loz_dn *= (1.0 - bleed * 0.09) * dye_mottle;
		float weave = (sin(px * 210.0) * sin(pz * 210.0)) * 0.024 * detail_fade;
		base_camo = mix(loz_dn, loz_up, upper_mask) * (1.0 + weave);

		// Chordwise 1.36 m bolt-lap seam & crisp 42 mm rib tapes (Rippenbaender every 24 cm).
		if (wing_zone > 0.30 && on_tail_fin < 0.5) {
			float bolt_seam = 1.0 - smoothstep(0.0, 0.012, min(bolt_phase, 1.0 - bolt_phase));
			base_camo *= (1.0 - bolt_seam * 0.14 * detail_fade);
			float rib_p = fract(abs_px / 0.24);
			float rib_d = min(rib_p, 1.0 - rib_p);
			float rib_tape = (1.0 - smoothstep(0.052, 0.072, rib_d)) * smoothstep(-0.62, -0.35, local_n.z);
			vec3 tape_col = mix(vec3(0.20, 0.13, 0.12), vec3(0.16, 0.23, 0.28), upper_mask < 0.5 ? 0.72 : 0.18);
			// Blend subtle translucent salmon/blue doped rib tape over the lozenge & give it slight varnish sheen.
			base_camo = mix(base_camo, mix(base_camo * 1.04, tape_col, 0.36), rib_tape * 0.72 * detail_fade);
			local_rough = mix(0.70, 0.54, rib_tape * detail_fade);
		}
	} else if (pattern == 11) {
		// WW1 Fokker hand-brushed Wischtarnung streaking (Spec 0186):
		// Stiff 85 mm wide flat-brush passes dragged ~20 deg off chord on wings and near-vertical
		// on fuselage sides, with paint-depletion reload bands + 4 mm bristle hairlines exposing
		// warm clear-doped linen / pale turquoise primer beneath.
		bool on_wing_surf = (wing_zone > 0.35 && on_tail_fin < 0.5) || (pz > af_tail_z - body_len * 0.26 && abs(local_n.y) > 0.45);
		float u_across = on_wing_surf ? (px * 0.9397 + pz * 0.3420) : (pz * 0.985 - py * 0.174);
		float v_along = on_wing_surf ? (-px * 0.3420 + pz * 0.9397) : (py * 0.985 + pz * 0.174);
		// 85 mm wide brush passes (~11.8 passes/m) with per-pass phase jitter & dry-brush reload taper.
		float pass_id = floor(u_across * 11.8);
		float pass_f = fract(u_across * 11.8);
		float pass_jit = af_hash21(vec2(pass_id + 13.7, 5.3));
		float pass_env = smoothstep(0.0, 0.14, pass_f) * (1.0 - smoothstep(0.86, 1.0, pass_f));
		float reload = af_vnoise2(vec2(pass_id * 0.73 + 2.1, v_along * 1.45 + pass_jit * 6.0));
		float bristle_mid = af_vnoise2(vec2(u_across * 42.0 + 3.1, v_along * 2.8 - pass_jit * 4.0));
		float bristle_fine = af_vnoise2(vec2(u_across * 125.0 - 7.4, v_along * 5.5 + 1.9));
		float stroke = clamp(
			0.14 + reload * 0.46 * (0.55 + 0.45 * pass_env) + bristle_mid * 0.28 + bristle_fine * 0.18 * detail_fade,
			0.08, 0.96);
		// Heavier pigment buildup over wing rib tapes & slight warm linen show-through in thin tails.
		float rib_p = fract(abs_px / 0.22);
		float rib_d = min(rib_p, 1.0 - rib_p);
		float rib_build = on_wing_surf ? (1.0 - smoothstep(0.06, 0.10, rib_d)) * 0.14 : 0.0;
		stroke = clamp(stroke + rib_build, 0.08, 0.98);
		// Fokker streaking covers wings, tailplane, upper deck AND upper/mid fuselage flanks down to lower longeron,
		// while the metal rotary engine cowling is solidly olive-painted around its full perimeter.
		float fok_fuse_up = smoothstep(-0.55, -0.10, ny + local_n.y * 0.42);
		float fok_up = mix(max(fok_fuse_up, top_deck_upper), wing_upper, wing_zone * (1.0 - on_tail_fin));
		if (wing_zone < 0.5 && pz < af_nose_z + body_len * 0.145) {
			float cowl_m = 1.0 - smoothstep(af_nose_z + body_len * 0.115, af_nose_z + body_len * 0.145, pz);
			fok_up = mix(fok_up, 0.96, cowl_m);
			stroke = mix(stroke, 0.88, cowl_m * 0.72);
		}
		if (on_tail_fin > 0.5) { fok_up = 0.85; }
		upper_col = mix(col_b, col_a, stroke);
		base_camo = mix(col_lo, upper_col, fok_up);
		local_rough = mix(0.74, 0.54, stroke * 0.7 + rib_build * 2.0);
	} else if (pattern == 12) {
		// WW1 Ace / Jasta & RFC dazzle stripes: candy-striped wings, fuselage bands, or zebra dazzle.
		float stripe_m = 0.0;
		if (mottle_str < 0.45) {
			// Udet LO! candy-striped upper wings & tailplane, bold solid fuselage.
			float phase = fract((abs_px * 1.35 + pz * 0.58) * 1.45);
			float st = smoothstep(0.46, 0.52, phase) * (1.0 - smoothstep(0.94, 1.0, phase));
			float on_tail_wing = (pz > af_tail_z - body_len * 0.24 && abs(local_n.y) > 0.4) ? 1.0 : 0.0;
			stripe_m = st * max(wing_zone * (1.0 - on_tail_fin), on_tail_wing);
		} else if (mottle_str < 0.85) {
			// Jasta 26 / RFC fuselage recognition bands.
			float phase = fract((pz - af_nose_z) * 1.55);
			float st = smoothstep(0.46, 0.52, phase) * (1.0 - smoothstep(0.94, 1.0, phase));
			stripe_m = st * (1.0 - wing_zone) * smoothstep(af_nose_z + body_len * 0.14, af_nose_z + body_len * 0.18, pz);
		} else {
			// Kirschstein Jasta 6 / RFC full-airframe diagonal optical-illusion zebra dazzle.
			float phase = fract((px * 1.15 + pz * 1.35) * 1.25);
			stripe_m = smoothstep(0.46, 0.52, phase) * (1.0 - smoothstep(0.94, 1.0, phase));
		}
		float brush_v = 0.94 + 0.12 * af_vnoise2(vec2(px * 6.0 + pz * 2.5, pz * 14.0 - px * 3.0));
		upper_col = mix(col_a, col_b, stripe_m) * brush_v;
		float daz_fuse_up = smoothstep(-0.56, -0.16, local_n.y);
		float daz_up = mix(max(daz_fuse_up, top_deck_upper), wing_upper, wing_zone * (1.0 - on_tail_fin));
		if (on_tail_fin > 0.5) { daz_up = 1.0; }
		base_camo = mix(col_lo, upper_col, daz_up);
	} else if (pattern == 13) {
		// WW2 field-mod patchwork & stripped-Alclad transition schemes.
		if (mottle_str < 0.55) {
			// 1944 USAAF field paint-stripping: bare Alclad wings/lower hull + painted Olive Drab spine/cowling/tail.
			vec3 sheet_id = floor(local_pos / vec3(0.72, 0.62, 0.95));
			float sh = af_hash31(sheet_id + vec3(7.3, 2.1, 13.7));
			vec3 alclad = mix(col_b, col_lo, sh * 0.85);
			float painted_spine = (1.0 - wing_zone) * smoothstep(-0.08, 0.25, ny);
			float painted_cowl = (1.0 - wing_zone) * (1.0 - smoothstep(af_nose_z + body_len * 0.22, af_nose_z + body_len * 0.28, pz));
			float painted_ctrl = wing_zone * smoothstep(0.48, 0.62, nz) * upper_mask;
			float paint_m = clamp(max(max(painted_spine, painted_cowl), painted_ctrl), 0.0, 1.0);
			base_camo = mix(alclad, col_a, paint_m);
			local_metal = mix(0.84, 0.04, paint_m);
			local_rough = mix(0.44, 0.72, paint_m);
		} else {
			// 1945 late-war Luftwaffe/VVS mixed factory replacement-panel patchwork.
			vec3 panel_id = floor(local_pos / vec3(1.15, 0.75, 1.35));
			float ph = af_hash31(panel_id + vec3(11.3, 5.7, 19.1));
			float zone_nose = 1.0 - smoothstep(0.22, 0.26, nz);
			float zone_tail = smoothstep(0.74, 0.78, nz);
			vec3 panel_col = (ph < 0.38) ? col_a : ((ph < 0.74) ? col_b : col_ac);
			upper_col = mix(panel_col, col_a, zone_nose * 0.75);
			upper_col = mix(upper_col, col_ac, zone_tail * 0.65);
			float flank_m = (1.0 - wing_zone) * (1.0 - upper_mask) * smoothstep(-0.35, 0.12, ny);
			float dabs = smoothstep(0.55, 0.78, af_vnoise2(vec2(pz * 2.8 + 1.5, py * 3.4 - 2.2)));
			base_camo = mix(col_lo, upper_col, upper_mask);
			base_camo = mix(base_camo, col_b, dabs * flank_m * 0.70);
		}
	} else if (pattern == 14) {
		// WW1 Pigmented Doped Linen (Spec 0186): PC10 olive-brown, PC12, NIVO, Fokker crimson,
		// Prussian blue, clear linen. Wraps full fuselage flanks down to the lower longeron
		// (keeping clear-doped linen strictly on the belly & wing undersides), with hand-brushed
		// dope density streaks, sun bleaching on top surfaces, and subtle linen weave.
		float brush_broad = af_vnoise2(vec2(px * 4.2 + pz * 1.4, pz * 1.15 + py * 2.2));
		float brush_hair = af_vnoise2(vec2(px * 28.0 + pz * 8.0, pz * 4.5 + py * 18.0));
		float sun_bleach = smoothstep(0.30, 0.92, local_n.y) * (0.05 + 0.06 * brush_broad);
		float shade_low = smoothstep(0.15, -0.75, local_n.y) * 0.12;
		vec3 doped_up = mix(col_b, col_a, clamp(0.32 + brush_broad * 0.44 + brush_hair * 0.24, 0.0, 1.0));
		doped_up = doped_up * (1.0 + sun_bleach - shade_low);
		vec3 doped_lo = col_lo * (0.94 + 0.12 * brush_broad);
		// True WW1 flank wrap: fuselage sides carry upper pigmented dope down to the bottom longeron
		// (local_n.y ~ -0.52); demarc_h <= -0.35 wraps the belly too (overall crimson/black/blue/CDL).
		float ww1_fuse_up = (demarc_h <= -0.35)
			? 1.0
			: smoothstep(-0.56, -0.22, local_n.y + (brush_broad - 0.5) * 0.08);
		float ww1_up = mix(max(ww1_fuse_up, top_deck_upper), wing_upper, wing_zone * (1.0 - on_tail_fin));
		if (on_tail_fin > 0.5) { ww1_up = 1.0; }
		float weave = (sin(px * 205.0) * sin(pz * 205.0)) * 0.020 * detail_fade;
		base_camo = mix(doped_lo, doped_up, ww1_up) * (1.0 + weave);
		local_rough = mix(0.68, 0.62, brush_broad * 0.6 + brush_hair * 0.4);
	} else if (pattern == 15) {
		// WW1 French Aluminum-Doped Silver Linen (Spec 0186): pearlescent aluminum powder
		// suspended in cellulose dope — satin woven fabric sheen (M=0.26, R=0.52) with warm
		// unbleached-linen undertones on undersides, ZERO WW2 Alclad metal checkerboard tiles.
		float fab_b = af_vnoise2(vec2(px * 3.2 + py * 1.8, pz * 2.6 - 1.4));
		float fab_f = af_vnoise2(vec2(px * 24.0 + pz * 6.0, pz * 18.0 - py * 12.0));
		float warm_under = smoothstep(0.15, -0.78, local_n.y) * 0.34 + (1.0 - fab_b) * 0.14;
		vec3 sil = mix(col_a, col_b, clamp(warm_under, 0.0, 1.0));
		sil = mix(sil, col_lo, smoothstep(-0.15, -0.80, local_n.y) * 0.25);
		float weave = (sin(px * 210.0) * sin(pz * 210.0)) * 0.022 * detail_fade;
		base_camo = sil * (0.95 + 0.08 * fab_f + weave);
		local_metal = 0.26;
		local_rough = 0.52 + (fab_b - 0.5) * 0.10;
	}

	// Subtle 4K normal-map panel-seam crevice darkening & baked AO seating for crisp surface realism.
	float nm_groove = smoothstep(0.055, 0.24, length(nm_sample.xy - vec2(0.5)) * 2.0);
	base_camo *= (1.0 - nm_groove * 0.24 * detail_fade);
	base_camo *= mix(0.84, 1.0, smoothstep(0.15, 0.85, baked_ao));

	// Optional historical camouflage & field-mod trim overlays.
	float trim_painted = 0.0;
	if ((extra_trim > 0.5 && extra_trim < 1.5) || (extra_trim > 5.5 && extra_trim < 6.5)) {
		// Operation Overlord 5-stripe Black/White/Black/White/Black D-Day invasion stripes.
		bool lower_only = extra_trim > 5.5;
		vec3 dd_white = vec3(0.68, 0.67, 0.62);
		vec3 dd_black = vec3(0.015, 0.016, 0.018);
		float dd_w_min = max(wroot * 1.08, half_span * 0.18);
		float dd_w_max = min(wing_bounds.x - 0.06, half_span * 0.46);
		if (dd_w_max > dd_w_min + 0.35 && abs_px >= dd_w_min && abs_px <= dd_w_max
				&& pz > wing_bounds.z - 0.35 && pz < wing_bounds.w + 0.35
				&& (!lower_only || local_n.y < 0.05)) {
			float st = clamp((abs_px - dd_w_min) / (dd_w_max - dd_w_min), 0.0, 1.0);
			float se = smoothstep(0.0, 0.025, st) * (1.0 - smoothstep(0.975, 1.0, st));
			float idx = floor(st * 5.0);
			vec3 scol = (mod(idx, 2.0) < 0.5) ? dd_white : dd_black;
			base_camo = mix(base_camo, scol, se * 0.94);
			trim_painted = max(trim_painted, se * 0.92);
		}
		float dd_f_half = clamp(body_len * 0.068, 0.40, 0.95);
		float dd_f_min = max(fuse_rect.x + fuse_rect.z * 0.64, band_params.x - dd_f_half * 0.45);
		float dd_f_max = min(af_tail_z - body_len * 0.11, dd_f_min + dd_f_half * 2.0);
		if (allow_fuse_mark && dd_f_max > dd_f_min + 0.30 && abs(abs_px - fuse_x_center) < fuse_max_x
				&& pz >= dd_f_min && pz <= dd_f_max
				&& py < af_wing_y + body_len * 0.13
				&& (!lower_only || ny < 0.18)) {
			float st = clamp((pz - dd_f_min) / max(0.10, dd_f_max - dd_f_min), 0.0, 1.0);
			float se = smoothstep(0.0, 0.025, st) * (1.0 - smoothstep(0.975, 1.0, st));
			float idx = floor(st * 5.0);
			vec3 scol = (mod(idx, 2.0) < 0.5) ? dd_white : dd_black;
			base_camo = mix(base_camo, scol, se * 0.94);
			trim_painted = max(trim_painted, se * 0.92);
		}
	} else if (extra_trim > 1.5 && extra_trim < 2.5) {
		// RAF 18" Sky Type S aft fuselage band + outer wing yellow leading-edge ID strip.
		if (allow_fuse_mark && abs(abs_px - fuse_x_center) < fuse_max_x
				&& pz >= band_params.x && pz <= band_params.y
				&& py < af_wing_y + body_len * 0.13) {
			float bt = clamp((pz - band_params.x) / max(0.05, band_params.y - band_params.x), 0.0, 1.0);
			float be = smoothstep(0.0, 0.05, bt) * (1.0 - smoothstep(0.95, 1.0, bt));
			base_camo = mix(base_camo, col_ac, be * 0.93);
			trim_painted = max(trim_painted, be * 0.85);
		}
		if (abs_px > half_span * 0.44 && abs_px < half_span * 0.96
				&& local_n.z < -0.58 && pz < wing_bounds.z + 0.45 && pz > af_nose_z) {
			float le_m = smoothstep(-0.58, -0.78, local_n.z);
			base_camo = mix(base_camo, vec3(0.68, 0.52, 0.045), le_m * 0.90);
			trim_painted = max(trim_painted, le_m * 0.85);
		}
	} else if (extra_trim > 2.5 && extra_trim < 4.5) {
		// Matte Olive Drab anti-glare panel ahead of cockpit windscreen + optional squadron nose/tail trim.
		float ag_z_min = af_nose_z + body_len * 0.04;
		float ag_z_max = af_nose_z + body_len * 0.34;
		float ag_x_max = min(fuse_max_x * 0.58, 0.42);
		if (abs_px < ag_x_max && pz >= ag_z_min && pz <= ag_z_max && local_n.y > 0.36 && py > af_wing_y + 0.10) {
			float ag_e = (1.0 - smoothstep(ag_x_max * 0.78, ag_x_max, abs_px))
				* smoothstep(ag_z_min, ag_z_min + 0.06, pz)
				* (1.0 - smoothstep(ag_z_max - 0.08, ag_z_max, pz))
				* smoothstep(0.36, 0.54, local_n.y);
			base_camo = mix(base_camo, vec3(0.048, 0.058, 0.028), ag_e * 0.95);
			trim_painted = max(trim_painted, ag_e * 0.95);
		}
		if (extra_trim > 3.5) {
			float nose_ring_end = af_nose_z + body_len * 0.125;
			if (wing_zone < 0.5 && abs_px < fuse_max_x * 1.15 && pz >= af_nose_z && pz <= nose_ring_end) {
				float ne = 1.0 - smoothstep(nose_ring_end - 0.05, nose_ring_end, pz);
				base_camo = mix(base_camo, col_ac, ne * 0.93);
				trim_painted = max(trim_painted, ne * 0.90);
			}
			if (allow_fin_mark && abs(abs_px - fin_x_center) < max(fin_max_x * 1.4, 0.25)
					&& pz >= fin_rect.x - 0.45 && py >= fin_rect.z - 0.12) {
				float fe = smoothstep(fin_rect.z - 0.12, fin_rect.z + 0.04, py);
				base_camo = mix(base_camo, col_ac, fe * 0.92);
				trim_painted = max(trim_painted, fe * 0.90);
			}
		}
	} else if (extra_trim > 6.5 && extra_trim < 7.5) {
		// JV 44 Papagei Staffel crimson-red belly & wing undersides with crisp white longitudinal Flak stripes.
		float belly_m = (wing_zone > 0.20)
			? smoothstep(0.06, -0.18, local_n.y)
			: smoothstep(0.18, -0.18, ny) * smoothstep(0.28, -0.15, local_n.y);
		if (belly_m > 0.02 && pz > af_nose_z + body_len * 0.06) {
			float stripe_p = fract(abs_px * 1.75 + 0.25);
			float white_bar = smoothstep(0.26, 0.31, stripe_p) * (1.0 - smoothstep(0.56, 0.61, stripe_p));
			vec3 papagei = mix(col_ac, vec3(0.70, 0.69, 0.64), white_bar);
			base_camo = mix(base_camo, papagei, belly_m * 0.94);
			trim_painted = max(trim_painted, belly_m * 0.92);
		}
	} else if (extra_trim > 7.5 && extra_trim < 8.5) {
		// Crisp alternating checkerboard cowling / nose band (78th/357th FG, JG 1, 2nd TAF, RNAS/Jasta).
		float chk_z0 = af_nose_z + body_len * 0.035;
		float chk_z1 = af_nose_z + body_len * 0.185;
		if (wing_zone < 0.5 && abs_px < fuse_max_x * 1.28 && pz >= chk_z0 && pz <= chk_z1) {
			float ang = atan(py - af_wing_y, px);
			float u_c = floor(fract(ang / 6.2831853 + 1.0) * 12.0);
			float v_c = floor(clamp((pz - chk_z0) / max(0.08, chk_z1 - chk_z0), 0.0, 0.999) * 3.0);
			float odd = mod(u_c + v_c, 2.0);
			float ac_lum = dot(col_ac, vec3(0.299, 0.587, 0.114));
			vec3 alt_col = (ac_lum > 0.30) ? vec3(0.018, 0.019, 0.021) : vec3(0.72, 0.71, 0.66);
			float edge = smoothstep(chk_z0, chk_z0 + 0.03, pz) * (1.0 - smoothstep(chk_z1 - 0.03, chk_z1, pz));
			base_camo = mix(base_camo, mix(col_ac, alt_col, odd), edge * 0.94);
			trim_painted = max(trim_painted, edge * 0.92);
		}
	} else if (extra_trim > 8.5 && extra_trim < 9.5) {
		// WW1 Jasta / RNAS Flight / 56th FG contrast nose cowling + aft fuselage / tail trim.
		float nose_end = af_nose_z + body_len * 0.165;
		if (wing_zone < 0.5 && abs_px < fuse_max_x * 1.28 && pz >= af_nose_z && pz <= nose_end) {
			float ne = 1.0 - smoothstep(nose_end - 0.04, nose_end, pz);
			base_camo = mix(base_camo, col_ac, ne * 0.94);
			trim_painted = max(trim_painted, ne * 0.92);
		}
		float tail_start = af_nose_z + body_len * 0.66;
		if (pz >= tail_start && (abs(abs_px - fuse_x_center) < fuse_max_x * 1.35 || on_tail_fin > 0.5 || pz > af_tail_z - body_len * 0.22)) {
			float te = smoothstep(tail_start, tail_start + 0.06, pz);
			base_camo = mix(base_camo, col_ac, te * 0.93);
			trim_painted = max(trim_painted, te * 0.90);
		}
	} else if ((extra_trim > 9.5 && extra_trim < 10.5) || (extra_trim > 11.5 && extra_trim < 12.5)) {
		// Albatros varnished honey-birch plywood monocoque hull (Spec 0186):
		// Scarf-jointed birch veneer sheets (0.72 m bulkhead stations x 4 circumferential panels),
		// warm honey-to-amber per-panel shift, wavy cathedral birch grain, dark seams & brass tack
		// lines, satin spar varnish (R=0.34), pale grey-green enameled metal nose cowling (never
		// sky-blue!), and grey-green enameled tubular V-struts.
		float nose_cut_z = af_nose_z + body_len * 0.215;
		float tail_taper_x = mix(fuse_max_x * 0.74, 0.15, smoothstep(af_tail_z - body_len * 0.34, af_tail_z - body_len * 0.14, pz));
		float not_low_wing_root = 1.0 - smoothstep(0.66, 0.84, abs(local_n.y))
			* smoothstep(fuse_max_x * 0.44, fuse_max_x * 0.64, abs_px)
			* (1.0 - smoothstep(fuse_rect.y - 0.04, fuse_rect.y + 0.16, py));
		float not_tailplane = 1.0 - smoothstep(tail_taper_x * 0.82, tail_taper_x * 1.15, abs_px)
			* smoothstep(af_tail_z - body_len * 0.32, af_tail_z - body_len * 0.25, pz);
		float hull_m = (1.0 - wing_zone) * (1.0 - on_tail_fin) * not_low_wing_root * not_tailplane
			* smoothstep(nose_cut_z - 0.03, nose_cut_z + 0.03, pz)
			* (1.0 - smoothstep(af_tail_z - body_len * 0.17, af_tail_z - body_len * 0.11, pz));
		if (hull_m > 0.02) {
			float st_f = (pz - nose_cut_z) / 0.72;
			float st_id = floor(st_f);
			float ang_p = atan(py - fuse_rect.y, px);
			float circ_id = floor((ang_p + 3.14159) / 1.5708);
			float panel_h = af_hash21(vec2(st_id + 4.3, circ_id * 3.7 + 1.9));
			float panel_h2 = af_hash21(vec2(st_id * 2.1 - 7.3, circ_id + 11.1));
			// Longitudinal wavy cathedral birch veneer grain flowing along fuselage axis.
			float warp_g = af_vnoise2(vec2(pz * 2.2 + panel_h * 5.0, ang_p * 3.6 + panel_h2 * 4.0));
			float rings_g = sin((ang_p * 18.0 + py * 24.0) + warp_g * 5.8 + sin(pz * 2.6 + panel_h * 6.0) * 1.4) * 0.5 + 0.5;
			float fine_g = af_vnoise2(vec2(pz * 7.5 + 3.2, (py + px) * 52.0));
			float t_wood = clamp(0.18 + panel_h * 0.36 + rings_g * 0.32 + fine_g * 0.14, 0.0, 1.0);
			vec3 wood = mix(vec3(0.24, 0.115, 0.028), vec3(0.58, 0.34, 0.095), t_wood);
			// Subtle warm amber vs cooler honey-birch per-sheet tint.
			wood *= mix(vec3(0.92, 0.96, 1.04), vec3(1.06, 0.98, 0.88), panel_h2);
			// Bulkhead transverse scarf-joint seam + tiny brass tack line darkening.
			float st_edge = min(fract(st_f), 1.0 - fract(st_f));
			float seam_t = 1.0 - smoothstep(0.0, 0.022, st_edge);
			float circ_edge = abs(fract((ang_p + 3.14159) / 1.5708) - 0.5) * 2.0;
			float seam_c = 1.0 - smoothstep(0.965, 1.0, circ_edge);
			float tacks = (1.0 - smoothstep(0.024, 0.042, st_edge)) * smoothstep(0.65, 0.92, sin(ang_p * 48.0));
			wood *= (1.0 - max(seam_t, seam_c * 0.85) * 0.24 - tacks * 0.08 * detail_fade);
			base_camo = mix(base_camo, wood, hull_m * 0.96);
			local_rough = mix(0.68, 0.34 + (1.0 - rings_g) * 0.07, hull_m);
			local_metal = mix(local_metal, 0.02, hull_m);
			trim_painted = max(trim_painted, hull_m * 0.85);
		}
		// Forward aluminum engine cowling ahead of plywood bulkhead (pale grey-green enamel on default,
		// or squadron accent on plywood-hull-trim; never sky-blue underside paint!).
		if (wing_zone < 0.5 && abs_px < fuse_max_x * 1.28 && pz >= af_nose_z && pz <= nose_cut_z + 0.03) {
			float ne = 1.0 - smoothstep(nose_cut_z - 0.03, nose_cut_z + 0.03, pz);
			vec3 nose_enamel = (extra_trim > 11.5) ? col_ac : vec3(0.24, 0.27, 0.23);
			float nose_n = 0.94 + 0.12 * af_vnoise2(vec2(pz * 5.0 + 1.2, py * 6.0));
			base_camo = mix(base_camo, nose_enamel * nose_n, ne * 0.96);
			local_metal = mix(local_metal, (extra_trim > 11.5) ? 0.22 : 0.30, ne);
			local_rough = mix(local_rough > 0.0 ? local_rough : 0.68, 0.40, ne);
			trim_painted = max(trim_painted, ne * 0.92);
		}
		// Enamel-painted tubular interplane V-struts (pale grey-green steel, never lozenge/sky-blue).
		if (wing_zone > 0.5 && abs(local_n.y) < 0.34 && abs_px > 1.65 && py > af_wing_y - 0.18 && py < fuse_rect.y + 0.68) {
			base_camo = vec3(0.22, 0.25, 0.21);
			local_metal = 0.28;
			local_rough = 0.44;
			trim_painted = max(trim_painted, 0.85);
		}
		if (extra_trim > 11.5) {
			float tail_start = af_nose_z + body_len * 0.68;
			if (pz >= tail_start) {
				float te = smoothstep(tail_start, tail_start + 0.06, pz);
				base_camo = mix(base_camo, col_ac, te * 0.93);
				trim_painted = max(trim_painted, te * 0.90);
			}
		}
	} else if (extra_trim > 10.5 && extra_trim < 11.5) {
		// RAF 1940 Battle of Britain split Night-Black (port) / Off-White (starboard) IFF underside.
		float lower_m = 1.0 - upper_mask;
		if (lower_m > 0.05) {
			float stbd = smoothstep(-0.015, 0.015, px);
			vec3 bob_lo = mix(vec3(0.014, 0.015, 0.018), vec3(0.66, 0.65, 0.60), stbd);
			base_camo = mix(base_camo, bob_lo, lower_m * 0.96);
			trim_painted = max(trim_painted, lower_m * 0.88);
		}
	} else if (extra_trim > 12.5 && extra_trim < 13.5) {
		// WW1 Jasta 11 crisp off-white painted rudder (e.g. Fokker Dr.I tribute).
		if (on_tail_fin > 0.5 && pz >= fin_rect.x - 0.14) {
			float re = smoothstep(fin_rect.x - 0.14, fin_rect.x - 0.06, pz);
			float r_n = 0.95 + 0.10 * af_vnoise2(vec2(pz * 6.0, py * 6.0));
			base_camo = mix(base_camo, vec3(0.74, 0.71, 0.62) * r_n, re * 0.96);
			trim_painted = max(trim_painted, re * 0.92);
		}
	}

	out_camo = base_camo;
	out_trim_painted = trim_painted;
	out_metal_override = local_metal;
	out_rough_override = local_rough;
}
