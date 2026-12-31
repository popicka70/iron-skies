shader_type spatial;
// Inside of the single-sided exterior skin for the outside view (AircraftVisual.HullLiner.cs): a second
// pass of the airframe material that draws only its back faces. Without it an open cockpit, a waist
// window or a wheel well shows the sky or the ground through the aircraft, and its shadow has a hole.
render_mode cull_front, diffuse_burley, specular_disabled, shadows_disabled;

uniform vec3 primer : source_color = vec3(0.17, 0.18, 0.175);

// First-person views have their own liner (cockpit_hull_liner.gdshader) and look out through the skin.
instance uniform bool first_person : instance_index(3) = false;

// LOD0 fades out from 130 m (AircraftVisual.ApplyLodRange). While it is half transparent, the inside
// would show through the paint and darken the whole aircraft; a hole is under a pixel by then.
const float MAX_DISTANCE_M = 100.0;

void vertex() {
	bool perspective = PROJECTION_MATRIX[3][3] == 0.0;
	if (first_person || (perspective && length(MODELVIEW_MATRIX[3].xyz) > MAX_DISTANCE_M)) {
		POSITION = vec4(0.0, 0.0, 0.0, 1.0);
	} else if (perspective) {
		// A little farther along the line of sight, so that a sheet modelled as two faces in one plane
		// shows its paint. Not in an orthographic (sun shadow) view, where this would move it sideways.
		vec3 seen = (MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
		POSITION = PROJECTION_MATRIX * vec4(seen * 1.001, 1.0);
	}
}

void fragment() {
	// Only back faces reach this pass: turn the outward normal towards the cabin.
	NORMAL = -NORMAL;
	ALBEDO = primer;
	ROUGHNESS = 0.95;
	// No daylight inside a closed fuselage except what the openings let in.
	AO = 0.35;
	AO_LIGHT_AFFECT = 0.85;
}
