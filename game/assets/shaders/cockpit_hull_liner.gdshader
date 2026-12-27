shader_type spatial;
// Inner face of the single-sided exterior skin, drawn only in cockpit view (AircraftVisual.HullLiner.cs).
render_mode cull_front, diffuse_burley, specular_disabled, shadows_disabled;

#include "res://assets/shaders/cockpit_rigid.gdshaderinc"

uniform vec3 primer : source_color = vec3(0.17, 0.18, 0.175);

// Bottom edge of the cockpit glazing, sampled along the aircraft (Godot aircraft frame, metres).
uniform mat4 hull_to_aircraft = mat4(1.0);
uniform float sill_start_z = 0.0;
uniform float sill_end_z = 0.0;
uniform float sill_y[48];

// Ball turret: no belly skin inside the ball itself (centre in the aircraft frame, radius; 0 = none).
uniform vec4 ball = vec4(0.0);

// For the surfaces of a hull mesh that are not skin (glass, frames): draw nothing.
uniform bool skip = false;

varying vec3 aircraft_position;

void vertex() {
	if (skip) {
		VERTEX = vec3(0.0);
	}
	MODELVIEW_MATRIX[3] = cockpit_rigid_origin(MODELVIEW_MATRIX[3]);
	aircraft_position = (hull_to_aircraft * vec4(VERTEX, 1.0)).xyz;
	// Farther along the line of sight: a sheet modelled as two faces in one plane (Tempest V nose, Ju 52
	// side) must show its paint, not a dark patch that comes and goes. The paint has the engine's
	// trembling translation, 1-2 mm off the one above, so 0.1 % as in exterior_hull_inside is too little.
	POSITION = PROJECTION_MATRIX * vec4((MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz * 1.005, 1.0);
}

void fragment() {
	if (distance(aircraft_position.xz, ball.xz) < ball.w && abs(aircraft_position.y - ball.y) < 2.0 * ball.w) {
		discard;
	}
	// Above the glazing's lower edge the pilot looks out of the window: no liner there.
	if (sill_end_z > sill_start_z && aircraft_position.z > sill_start_z && aircraft_position.z < sill_end_z) {
		float s = (aircraft_position.z - sill_start_z) / (sill_end_z - sill_start_z) * 47.0;
		int i = clamp(int(s), 0, 46);
		if (aircraft_position.y > mix(sill_y[i], sill_y[i + 1], s - float(i))) {
			discard;
		}
	}
	// Only back faces reach this pass: turn the outward normal towards the cabin.
	NORMAL = -NORMAL;
	ALBEDO = primer;
	ROUGHNESS = 0.95;
	// No daylight inside a closed fuselage except what leaks in around the cockpit.
	AO = 0.35;
	AO_LIGHT_AFFECT = 0.85;
}
