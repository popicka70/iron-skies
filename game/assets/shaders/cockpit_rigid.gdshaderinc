// Keeps the cockpit rock-steady against the screen (spec 0056, CockpitRigidView.cs).
//
// The engine builds MODELVIEW from two float32 matrices whose translations are kilometres long
// (floating-origin cell) and cancel down to under a metre, so the cockpit trembles by 1-2 mm, i.e.
// several pixels at 4K. The rotation part is exact enough; only the translation column is replaced,
// with one computed on the CPU from cockpit-sized numbers.
//
// Any other pass (sun shadows, mirror, exterior cameras) sees a translation that does not match and
// keeps the engine's value. The previous frame's transform serves the motion-vector pass.
// Rows of cockpit-to-view: a matrix global would allocate on the C# side every frame.
global uniform vec4 cockpit_to_view_x;
global uniform vec4 cockpit_to_view_y;
global uniform vec4 cockpit_to_view_z;
global uniform vec4 cockpit_to_view_prev_x;
global uniform vec4 cockpit_to_view_prev_y;
global uniform vec4 cockpit_to_view_prev_z;
instance uniform vec3 cockpit_origin = vec3(1.0e9);

vec4 cockpit_rigid_origin(vec4 engine_origin) {
	vec4 origin = vec4(cockpit_origin, 1.0);
	vec3 now = vec3(dot(cockpit_to_view_x, origin), dot(cockpit_to_view_y, origin), dot(cockpit_to_view_z, origin));
	vec3 before = vec3(dot(cockpit_to_view_prev_x, origin), dot(cockpit_to_view_prev_y, origin), dot(cockpit_to_view_prev_z, origin));
	float to_now = distance(now, engine_origin.xyz);
	float to_before = distance(before, engine_origin.xyz);
	if (min(to_now, to_before) > 0.01) {
		return engine_origin;
	}
	return vec4(to_now <= to_before ? now : before, 1.0);
}
