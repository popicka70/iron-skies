shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Airflow-sheared daylight/night aircraft muzzle flash shader (Protected, ADR-0015 / ADR-0045 / Spec 0093).
// Shared across fixed wing/nose/cowl/hub/flash-hider batteries (archetypes A-E, G) and bomber turrets (F).
// Vertex COLOR.r: 0.0 = longitudinal gas plume (UV.x: 0 muzzle -> 1 tip, UV.y: 0..1 across),
//                 1.0 = transverse muzzle-crown star (UV: 0..1 centered at 0.5, 0.5).
// INSTANCE_CUSTOM: r = flash intensity (0..1, already photopic/scotopic & convex-decay scaled),
//                  g = normalized caliber (0 = 7.7 mm -> 1 = 30 mm),
//                  b = shot phase (0..1),
//                  a = archetype mode (0.0..0.5 = normal mount A-F, > 0.5 = Archetype G night flash hider).

uniform float night_factor = 0.0;
uniform float slipstream_shear = 0.0;

varying vec4 v_custom;
varying float v_shear;

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	float shear = clamp(slipstream_shear, 0.0, 1.4);
	v_shear = shear;

	// Airflow slipstream shearing: in flight, expanding outer gas skirts are swept aft (+Z in
	// barrel-local space where -Z is forward along the bore) instead of hanging ahead of the lip.
	if (COLOR.r < 0.5) {
		float along = UV.x;
		float radial = abs(UV.y - 0.5) * 2.0;
		float aft_pull = shear * (0.28 * along + 0.42 * radial * along);
		VERTEX.z += aft_pull;
		// Slight radial compression of the supersonic Mach core under high dynamic pressure.
		VERTEX.xy *= mix(1.0, 0.82, clamp(shear * 0.65, 0.0, 1.0) * along);
	} else {
		// Pull the muzzle-crown star slightly tighter to the port lip under slipstream.
		VERTEX.z += shear * 0.04;
	}
}

void fragment() {
	float intensity = v_custom.r;
	if (intensity <= 0.002) {
		discard;
	}
	float cal_norm = clamp(v_custom.g, 0.0, 1.0);
	float phase = v_custom.b * 6.2831853;
	float is_flash_hider = step(0.5, v_custom.a);
	float night = clamp(night_factor, 0.0, 1.0);
	float is_star = COLOR.r;

	float mask = 0.0;
	float core = 0.0;

	if (is_star < 0.5) {
		float along = UV.x;
		float across = abs(UV.y - 0.5) * 2.0;
		// Quenched compact Mach bottle: narrows sharply toward the tip when slipstream is high.
		float tip_cut = mix(0.95, 0.72, clamp(v_shear * 0.65, 0.0, 1.0));
		float width_profile = mix(0.28, 0.96, smoothstep(0.0, 0.20, along))
			* smoothstep(tip_cut, 0.04, along);
		float radial = smoothstep(max(0.04, width_profile), 0.0, across);
		float axial = smoothstep(0.0, 0.035, along) * smoothstep(tip_cut, 0.08, along);
		float flicker = 0.80 + 0.20 * sin(along * 22.0 + phase * 3.0 + UV.y * 11.0);
		mask = radial * axial * flicker;
		core = smoothstep(0.36, 0.0, across) * smoothstep(0.46, 0.02, along);
	} else {
		vec2 p = (UV - vec2(0.5)) * 2.0;
		float r = length(p);
		float ang = atan(p.y, p.x) + phase;
		float petals = mix(4.0, 6.0, cal_norm);
		float lobe = 0.44 + 0.56 * pow(max(0.0, cos(ang * petals)), 2.4);
		float rad = smoothstep(lobe, 0.03, r);
		mask = rad * 0.90;
		core = smoothstep(0.32, 0.0, r);
	}

	// Daylight: brief pale translucent yellow-white lip glint (never an opaque orange fireball).
	// Night: crisp compact white-yellow core with warm amber-orange sheared skirt (or muted deep
	// amber on Archetype G Mündungsfeuerdämpfer flash hiders with zero blinding white glare).
	vec3 day_outer = vec3(1.05, 0.78, 0.42);
	vec3 day_core = vec3(1.55, 1.42, 1.10);

	vec3 night_outer = mix(vec3(1.18, 0.34, 0.04), vec3(1.35, 0.46, 0.07), cal_norm);
	vec3 night_mid = mix(vec3(1.75, 0.86, 0.18), vec3(2.05, 1.08, 0.26), cal_norm);
	vec3 night_core = mix(vec3(2.35, 2.05, 1.35), vec3(2.85, 2.55, 1.75), cal_norm);

	// Archetype G flash hider: deep suppressed amber-orange, no white-hot glare.
	vec3 hider_outer = vec3(0.75, 0.20, 0.03);
	vec3 hider_core = vec3(1.15, 0.44, 0.08);

	vec3 normal_day = mix(day_outer, day_core, core);
	vec3 normal_night = mix(night_outer, night_mid, smoothstep(0.15, 0.62, mask));
	normal_night = mix(normal_night, night_core, core);

	vec3 active_col = mix(normal_day, normal_night, smoothstep(0.10, 0.80, night));
	vec3 hider_col = mix(hider_outer, hider_core, core);
	vec3 col = mix(active_col, hider_col, is_flash_hider);

	// Crisp feathered silhouette (no fattened pow(mask, 0.72) blob edges).
	float shape = pow(clamp(mask, 0.0, 1.0), mix(1.35, 1.05, night));
	float alpha = clamp(shape * intensity, 0.0, mix(0.65, 0.94, night));
	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = col;
	ALPHA = alpha;
}
