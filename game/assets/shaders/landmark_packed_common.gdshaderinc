// Packed authored landmark shader body (Spec 0029 Step 3).
// Protected project-original shader include (ADR-0015).
//
// Vertex attributes baked by tools/optimize_landmark_glbs.py:
//   COLOR.rgb : linear RGB base color (from glTF pbrMetallicRoughness.baseColorFactor)
//   UV.x      : roughnessFactor [0..1]
//   UV.y      : metallicFactor  [0..1]

instance uniform float scorch_factor = 0.0;

vec3 landmark_linear_to_srgb(vec3 c) {
	vec3 clamped = max(c, vec3(0.0));
	vec3 lo = clamped * 12.92;
	vec3 hi = 1.055 * pow(clamped, vec3(1.0 / 2.4)) - vec3(0.055);
	return mix(lo, hi, step(vec3(0.0031308), clamped));
}

vec3 landmark_srgb_to_linear(vec3 c) {
	vec3 clamped = max(c, vec3(0.0));
	vec3 lo = clamped / 12.92;
	vec3 hi = pow((clamped + vec3(0.055)) / 1.055, vec3(2.4));
	return mix(lo, hi, step(vec3(0.04045), clamped));
}

void fragment() {
	vec3 col = COLOR.rgb;
	float rough = UV.x;
	float metal = UV.y;
	float spec = 0.5;

#ifdef LANDMARK_FAR_CONTRAST
	float lum = 0.2126 * col.r + 0.7152 * col.g + 0.0722 * col.b;
	float factor;
	if (lum < 0.24) {
		float t = clamp((lum - 0.10) / (0.24 - 0.10), 0.0, 1.0);
		float smooth_t = t * t * (3.0 - 2.0 * t);
		factor = 0.85 + (1.28 - 0.85) * smooth_t;
	} else {
		float t = clamp((lum - 0.24) / (0.48 - 0.24), 0.0, 1.0);
		float smooth_t = t * t * (3.0 - 2.0 * t);
		factor = 1.28 + (1.00 - 1.28) * smooth_t;
	}
	col = clamp(col * factor, vec3(0.0), vec3(0.90));
	rough = max(rough, 0.90);
#endif

	if (scorch_factor > 0.001) {
		float s = clamp(scorch_factor, 0.0, 1.0);
		vec3 srgb = landmark_linear_to_srgb(col);
		float luma = srgb.r * 0.299 + srgb.g * 0.587 + srgb.b * 0.114;
		vec3 soot_target = vec3(luma * 0.34 + 0.04, luma * 0.32 + 0.036, luma * 0.30 + 0.034);
		srgb = mix(srgb, soot_target, clamp(s * 0.85, 0.25, 0.88));
		col = landmark_srgb_to_linear(srgb);
		rough = max(rough, 0.95);
		spec = 0.05;
	}

	ALBEDO = col;
	ROUGHNESS = rough;
	METALLIC = metal;
	SPECULAR = spec;
}
