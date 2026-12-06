// World structures (spec 0009, ADR-0011). One shader for instanced kit buildings
// (StructureKit unit meshes in a MultiMesh) and baked meshes (extruded footprints,
// L2 block prisms). Facades are procedural: palette colours, window grid by style,
// half-timbering; normals are flat from screen-space derivatives. LOD bands
// cross-fade per pixel by camera distance with a dither (no transparent pass).
//
// Instanced:  INSTANCE_CUSTOM.x = roof height (m); COLOR = (wall, roof, style, seed)/15.
//             UV2 = (inset half-widths, rise) for roof vertices, 0 for walls.
// Baked:      UV = (metres along wall, metres above base); UV2.x = body top (m);
//             COLOR as above.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

uniform bool instanced = true;
// Palette colours are sRGB; converted to linear explicitly (the source_color hint is
// not applied to uniform arrays).
uniform vec3 wall_colors[16];
uniform vec3 roof_colors[16];
uniform float window_fade_distance = 1600.0;
uniform bool lod_debug = false;
// Merged L2 block prisms (flat-topped) stand in for a block of real buildings, whose
// shadowed sides, pitched roofs and gaps read darker than a flat sunlit prism. Shades
// fitted with `tools/check_lod_continuity.py capture --reference` (band_dE ~2 against
// instanced buildings at the same pixels; docs/architecture/structures.md).
uniform float merged_roof_shade = 0.86;
uniform float merged_wall_shade = 0.77;
uniform float merged_normal_up = 0.0;
// Seen from a low angle the instanced buildings show their pitched roofs side-on, so a
// merged wall carries part of the roof colour to keep the block's overall hue.
uniform float merged_wall_roof_mix = 0.35;
// Seen from altitude at an oblique angle (30-60 deg down), a real city block exposes both
// pitched roofs and sunlit/shaded internal walls facing the camera. A small wall-colour
// contribution and a view-directed normal tilt reproduce that urban-canopy response smoothly
// across viewing angle and sun azimuth (zero at nadir).
uniform float merged_roof_wall_mix = 0.08;
uniform float merged_roof_view_tilt = 0.55;
// x,y: fade-in band (start, end); z,w: fade-out band (start, end), metres.
instance uniform vec4 fade = vec4(-2.0, -1.0, 1.0e9, 2.0e9);
instance uniform bool merged_block = false;

varying vec2 facade;          // metres along the wall, metres above base
varying flat float body_top;  // eave height above base, metres
varying flat vec4 palette;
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
	palette = COLOR;
	if (instanced) {
		float size_x = length(MODEL_MATRIX[0].xyz);
		float size_y = length(MODEL_MATRIX[1].xyz);
		float size_z = length(MODEL_MATRIX[2].xyz);
		float roof_h = INSTANCE_CUSTOM.x;
		vec3 v = VERTEX;
		if (UV2.x > 0.0) {
			float inset = UV2.x * (size_z * 0.5) / max(size_x, 0.01);
			v.x = sign(v.x) * max(abs(v.x) - inset, 0.0);
		}
		if (UV2.y > 0.0) {
			v.y = 1.0 + UV2.y * roof_h / max(size_y, 0.01);
		}
		VERTEX = v;
		// Kit normals are axis-aligned on walls: pick the facade axis from them.
		float along = abs(NORMAL.z) > abs(NORMAL.x) ? v.x * size_x : v.z * size_z;
		facade = vec2(along, v.y * size_y);
		body_top = size_y;
	} else {
		facade = UV;
		body_top = UV2.x;
	}
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 to_cam = CAMERA_POSITION_WORLD - world_pos;
	float d = length(to_cam);
	// Compress vertical distance in the LOD fade so altitude does not pull the 4-6 km
	// handover ring directly underneath the aircraft, while very high flight still
	// transitions smoothly to L2.
	float d_lod = length(vec3(to_cam.x, to_cam.y * 0.35, to_cam.z));
	float fade_in = smoothstep(fade.x, fade.y, d_lod);
	float fade_out = 1.0 - smoothstep(fade.z, fade.w, d_lod);
	// Interleaved gradient noise: stable, screen-space dither.
	// Opposite sides of the threshold prevent correlated holes in overlapping LODs.
	float dither = fract(52.9829189 * fract(dot(FRAGCOORD.xy, vec2(0.06711056, 0.00583715))));
	if (dither < 1.0 - fade_in || dither >= fade_out) {
		discard;
	}

	vec3 n = normalize(cross(dFdx(VERTEX), dFdy(VERTEX)));
	if (dot(n, VERTEX) > 0.0) {
		n = -n;
	}
	NORMAL = n;
	vec3 n_world = (INV_VIEW_MATRIX * vec4(n, 0.0)).xyz;

	int wall_index = clamp(int(palette.r * 15.0 + 0.5), 0, 15);
	int roof_index = clamp(int(palette.g * 15.0 + 0.5), 0, 15);
	int style = int(palette.b * 15.0 + 0.5);
	float seed = palette.a;
	// Roof = above the wall top and not vertical (gable ends stay wall).
	bool is_roof = facade.y > body_top - 0.05 && n_world.y > 0.05;
	vec3 colour;
	float roughness = 0.92;

	if (merged_block) {
		// True wall and roof colours of the dominant member building (the builder
		// stores its archetype/variant), shaded like the instanced buildings they replace.
		bool flat_top = n_world.y > 0.7;
		vec3 roof_lin = srgb_to_linear(roof_colors[roof_index]);
		vec3 wall_lin = srgb_to_linear(wall_colors[wall_index]);
		if (flat_top) {
			float view_up = clamp(to_cam.y / max(d, 1.0), 0.0, 1.0);
			float wall_peek = merged_roof_wall_mix * (1.0 - view_up * 0.5);
			colour = mix(roof_lin * merged_roof_shade,
				wall_lin * merged_wall_shade, wall_peek);
			vec3 to_cam_xz = vec3(to_cam.x, 0.0, to_cam.z);
			float horiz = length(to_cam_xz);
			if (merged_roof_view_tilt > 0.0 && horiz > 1.0) {
				float tilt = merged_roof_view_tilt * (1.0 - view_up);
				vec3 tilted = normalize(n_world + (to_cam_xz / horiz) * tilt);
				NORMAL = normalize((VIEW_MATRIX * vec4(tilted, 0.0)).xyz);
			}
		} else {
			colour = mix(wall_lin * merged_wall_shade,
				roof_lin * merged_roof_shade,
				merged_wall_roof_mix);
		}
		colour *= 0.94 + 0.12 * seed;
		roughness = flat_top ? 0.88 : 0.92;
		if (merged_normal_up > 0.0) {
			vec3 up = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
			NORMAL = normalize(mix(NORMAL, up, merged_normal_up));
		}
	} else if (is_roof) {
		colour = srgb_to_linear(roof_colors[roof_index]);
		// Courses of tile/slate and a little per-building weathering.
		float course = step(0.55, fract(facade.y * 2.6));
		colour *= 0.92 + 0.08 * course;
		colour *= 0.9 + 0.2 * seed;
		roughness = 0.88;
	} else {
		colour = srgb_to_linear(wall_colors[wall_index]);
		colour *= 0.94 + 0.12 * seed;
		float near = 1.0 - smoothstep(window_fade_distance * 0.55, window_fade_distance, d);
		float y = facade.y;
		bool below_eave = y < body_top - 0.6;
		if (style == 5 && near > 0.0 && below_eave && y > 0.4) {
			// Normandy half-timbering (colombage): close studs and floor rails.
			float stud = step(0.82, fract(facade.x / 0.75));
			float rail = step(0.9, fract((y - 0.4) / 2.8));
			float beam = max(stud, rail);
			colour = mix(colour, srgb_to_linear(vec3(0.24, 0.17, 0.12)), beam * near);
		}
		if (style == 7 && near > 0.0 && below_eave) {
			// Industrial pilaster rhythm on long works walls: a darker 0.8 m band
			// every 8 m, encoded in the facade UV instead of extra geometry.
			float band = step(0.90, fract(facade.x / 8.0));
			colour = mix(colour, srgb_to_linear(vec3(0.30, 0.20, 0.16)), band * near);
		}
		if (style > 0 && style != 5 && style != 7 && near > 0.0 && below_eave && y > 0.7) {
			float floor_h = style == 2 ? 3.4 : 3.0;
			float bay = style == 4 ? 4.5 : style == 3 ? 4.0 : 3.1;
			vec2 cell = vec2(facade.x / bay, (y - 0.5) / floor_h);
			vec2 f = fract(cell);
			vec2 size = style == 3 ? vec2(0.18, 0.75)
				: style == 4 ? vec2(0.72, 0.55)
				: style == 6 ? vec2(0.22, 0.32)
				: vec2(0.36, 0.5);
			vec2 lo = vec2(0.5) - size * 0.5;
			vec2 hi = vec2(0.5) + size * 0.5;
			float inside = step(lo.x, f.x) * step(f.x, hi.x)
				* step(lo.y + 0.08, f.y) * step(f.y, hi.y + 0.08);
			float h = hash12(floor(cell) + seed * 113.0);
			vec3 glass = srgb_to_linear(mix(vec3(0.06, 0.07, 0.08), vec3(0.2, 0.22, 0.24), h));
			if (style == 1 && h > 0.72) {
				glass = srgb_to_linear(vec3(0.3, 0.38, 0.33));   // closed shutters
			}
			colour = mix(colour, glass, inside * near);
			roughness = mix(roughness, 0.25, inside * near);
		}
		// Ground contact darkening and a soft eave shadow line.
		colour *= mix(0.72, 1.0, clamp(y / 2.5, 0.0, 1.0));
		colour *= mix(1.0, 0.82, smoothstep(body_top - 0.9, body_top, y) * step(y, body_top + 0.01));
	}

	ALBEDO = colour;
	ROUGHNESS = roughness;
	SPECULAR = is_roof ? 0.18 : 0.12;
	if (lod_debug) {
		ALBEDO = vec3(0.0);
		EMISSION = merged_block ? vec3(0.8, 0.08, 0.58)
			: (fade.x > 0.0 ? vec3(0.5, 0.22, 0.03) : vec3(0.05, 0.66, 0.8));
	}
}
