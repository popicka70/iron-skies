extends SceneTree
# View-range evidence camera (spec 0015).
#
# Usage:
#   godot --path game --script tools/view_range_review.gd -- \
#     --theatre europe-1944 --air-start --spawn-east <e> --spawn-north <n> \
#     --altitude <msl> --heading <deg> --no-hud \
#     --review <out.png> <east> <north> <msl> <azimuth-deg> <pitch-deg> <fov>
#
# The aircraft spawns at the same point, so the far terrain LOD is centred there
# and its altitude drives the view range and fog. The review camera is static in
# that frame and the player meshes are hidden, leaving a clean landscape.

func _initialize() -> void:
	call_deferred("_review")


func _review() -> void:
	var args := OS.get_cmdline_user_args()
	var i := args.find("--review")
	if i < 0 or i + 7 >= args.size():
		push_error("view_range_review: missing --review output east north msl azimuth pitch fov")
		quit(2)
		return
	var output := args[i + 1]
	var east := float(args[i + 2])
	var north := float(args[i + 3])
	var altitude := float(args[i + 4])
	var azimuth := deg_to_rad(float(args[i + 5]))
	var pitch := deg_to_rad(float(args[i + 6]))
	var fov := float(args[i + 7])

	var status := change_scene_to_file("res://scenes/Main.tscn")
	if status != OK:
		push_error("view_range_review: cannot instantiate Main.tscn: %s" % status)
		quit(1)
		return
	await scene_changed

	# Let the streamed tiles, patches and the far mesh settle.
	await create_timer(4.0).timeout

	var gameplay := root.get_camera_3d()
	var world := current_scene.get_node("WorldRoot") as Node3D
	# The world root carries the floating-origin translation; absolute ENU metres
	# must go through it or the camera ends up a rendering-origin cell away.
	var position := world.to_global(Vector3(east, altitude, -north))

	# Hide the aircraft group (direct Node3D children of the scene) but keep the
	# sun and the world root.
	for child in current_scene.get_children():
		if child is Node3D and child.name.begins_with("@Node3D"):
			child.visible = false

	var camera := Camera3D.new()
	camera.near = gameplay.near
	camera.far = gameplay.far
	camera.fov = fov
	root.add_child(camera)
	camera.position = position
	var direction := Vector3(
		sin(azimuth) * cos(pitch), sin(pitch), -cos(azimuth) * cos(pitch))
	camera.look_at(position + direction * 1000.0, Vector3.UP)
	camera.make_current()

	await create_timer(0.5).timeout
	await RenderingServer.frame_post_draw
	var image := root.get_texture().get_image()
	var error := image.save_png(output)
	print("view_range_review position=%s azimuth=%.0f pitch=%.1f far=%.0f save=%s" % [
		position, rad_to_deg(azimuth), rad_to_deg(pitch), camera.far, error])
	quit(0 if error == OK else 1)
