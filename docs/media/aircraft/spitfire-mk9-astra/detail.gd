extends SceneTree

func _initialize():
    call_deferred("capture")

func capture():
    var directory = OS.get_environment("SHOT_DIR")
    if not directory.is_absolute_path() or not DirAccess.dir_exists_absolute(directory):
        push_error("SHOT_DIR must name an existing absolute output directory")
        quit(1)
        return
    var gallery = load("res://scenes/Gallery.tscn").instantiate()
    root.add_child(gallery)
    await process_frame
    var air = gallery.get_node("AircraftRoot")
    for node in gallery.get_children():
        if node is CanvasLayer or node is Control:
            node.visible = false
    var cam = Camera3D.new()
    gallery.add_child(cam)
    cam.current = true
    cam.fov = 34
    cam.near = 0.04
    var views = {
        "exhaust": [Vector3(-.38,.29,-2.63), Vector3(-1.75,.39,1.04)],
        "radiator": [Vector3(1.42,-.64,-1.30), Vector3(.80,-.39,-1.62)],
        "walkway": [Vector3(-.76,-.22,-.66), Vector3(-1.62,1.76,1.52)],
        "gear": [Vector3(.94,-.92,-.98), Vector3(-1.37,-.10,-1.45)],
        "tail": [Vector3(.08,.47,4.32), Vector3(2.84,.93,.98)],
        "hood": [Vector3(-.08,.64,-.10), Vector3(-1.75,.65,-1.16)],
        "port-codes": [Vector3(0,.17,2.4), Vector3(-5.3,.22,.02)],
        "starboard-codes": [Vector3(0,.17,2.4), Vector3(5.3,.22,.02)]
    }
    for key in views:
        var target = air.to_global(views[key][0])
        cam.global_position = target + views[key][1]
        cam.look_at(target)
        await process_frame
        await RenderingServer.frame_post_draw
        var path = directory.path_join(key + ".jpg")
        if root.get_texture().get_image().save_jpg(path,.93) != OK:
            quit(1)
            return
    var ranges = OS.get_environment("RANGE_DIR")
    if not ranges.is_empty():
        var aim = air.to_global(Vector3(-.25, .18, -.4))
        for metres in [5, 15]:
            cam.global_position = aim + Vector3(-1, .52, .35).normalized() * metres
            cam.look_at(aim)
            await process_frame
            await RenderingServer.frame_post_draw
            if root.get_texture().get_image().save_jpg(ranges.path_join("skin-%dm.jpg" % metres), .93) != OK:
                quit(1)
                return
    quit()
