shader_type spatial;
// Inner face of the single-sided exterior skin, drawn only in cockpit view (AircraftVisual.HullLiner.cs).
render_mode cull_front, diffuse_burley, specular_disabled, shadows_disabled;

uniform vec3 primer : source_color = vec3(0.17, 0.18, 0.175);

void fragment() {
	// Only back faces reach this pass: turn the outward normal towards the cabin.
	NORMAL = -NORMAL;
	ALBEDO = primer;
	ROUGHNESS = 0.95;
	// No daylight inside a closed fuselage except what leaks in around the cockpit.
	AO = 0.35;
	AO_LIGHT_AFFECT = 0.85;
}
