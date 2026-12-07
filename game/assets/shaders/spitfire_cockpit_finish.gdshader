shader_type spatial;

// Dedicated showcase cockpit finish shader for Spitfire LF Mk IX.
// Smooth continuous multi-octave wrinkle enamel, contact-AO grime, and subtle
// worn-edge metallic patina without blocky hash speckle.

uniform vec3 paint : source_color;
uniform vec3 wear : source_color;
uniform float roughness = 0.58;
uniform float metalness = 0.12;
uniform float wrinkle = 0.25;
uniform float grain_scale = 520.0;
uniform float wear_amount = 0.35;
uniform float weave = 0.0;

varying vec3 local_pos;

float hash3(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float vnoise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash3(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash3(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash3(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash3(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash3(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash3(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash3(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash3(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	return mix(mix(nx00, nx10, f.y), mix(nx01, nx11, f.y), f.z);
}

void vertex() {
	local_pos = VERTEX;
}

void fragment() {
	float ao = clamp(UV2.x, 0.25, 1.0);
	float grime = 1.0 - smoothstep(0.42, 0.88, ao);
	AO = ao;

	// Macro tonal variation across painted panels & hand-rubbed regions
	float macro = vnoise(local_pos * 18.0) * 0.65 + vnoise(local_pos * 52.0) * 0.35;
	float tonal = (macro - 0.5) * 0.14;

	// Smooth 2-octave fine pebble / crackle enamel micro-texture
	vec3 p = local_pos * grain_scale;
	float pix = max(length(dFdx(p)), length(dFdy(p)));
	float cov = 1.0 - smoothstep(0.55, 1.65, pix);
	float fine1 = vnoise(p);
	float fine2 = vnoise(p * 2.15 + 17.3);
	float pebble = (fine1 * 0.65 + fine2 * 0.35) - 0.5;

	// Optional woven canvas micro-relief (Sutton harness webbing)
	float cloth = 0.0;
	if (weave > 0.01) {
		float wx = sin(local_pos.x * 1600.0) * sin(local_pos.y * 1600.0 + local_pos.z * 1600.0);
		cloth = wx * weave * cov;
	}

	// Physically plausible edge wear: only on exposed high-AO areas + continuous FBM mask
	float exposed = smoothstep(0.84, 0.99, ao);
	float scuff_noise = vnoise(local_pos * 64.0) * 0.6 + vnoise(local_pos * 180.0) * 0.4;
	float edge_rub = smoothstep(0.74, 0.92, scuff_noise) * exposed * wear_amount;

	vec3 base_col = paint * (1.0 + tonal - 0.30 * grime + (wrinkle * pebble * 0.42 + cloth * 0.16) * cov);
	// Warm oily dark tint inside deep corners
	base_col = mix(base_col, base_col * vec3(0.76, 0.74, 0.68), grime * 0.45);
	ALBEDO = mix(base_col, wear, edge_rub * 0.68);
	ROUGHNESS = clamp(
		roughness + 0.14 * wrinkle * pebble * cov + 0.08 * (macro - 0.5) - 0.22 * edge_rub - 0.06 * grime,
		0.18, 0.96
	);
	METALLIC = clamp(mix(metalness, 0.72, edge_rub * 0.75), 0.0, 0.85);
	SPECULAR = 0.48;

	// Subtle view-space bump from smooth pebble/weave relief
	float relief = (0.00018 * wrinkle * pebble + 0.00014 * cloth) * cov;
	vec3 a = dFdx(VERTEX);
	vec3 b = dFdy(VERTEX);
	vec3 n = normalize(NORMAL);
	float det = dot(a, cross(b, n));
	if (abs(det) > 0.0000000001) {
		vec3 gradient = (cross(b, n) * dFdx(relief) + cross(n, a) * dFdy(relief)) / det;
		NORMAL = normalize(n - gradient);
	}
}
