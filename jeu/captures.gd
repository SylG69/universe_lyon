extends RefCounted
## Enregistre des vues fixes dans data/rendus/ et mesure les images par seconde.

const VIEWS := [
	# nom, position, cible, focale (mm)
	["ponts", Vector3(330, 75, 190), Vector3(170, 8, 70), 30.0],
	["rue", Vector3(206, 14.5, 95), Vector3(40, 28, 35), 24.0],
	["vue_generale", Vector3(900, 560, 750), Vector3(-30, 20, -30), 35.0],
	["fourviere", Vector3(-200, 190, 60), Vector3(-355, 150, -205), 35.0],
	["quai", Vector3(150, 9.5, 60), Vector3(60, 22, -40), 24.0],
	["berge", Vector3(196, 4.5, 20), Vector3(100, 12, -60), 24.0],
]


func run(main: Node) -> void:
	var tree := main.get_tree()
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	DirAccess.make_dir_recursive_absolute(main.city.data_dir + "/rendus")
	var camera := Camera3D.new()
	camera.far = 5000
	camera.near = 0.3
	camera.keep_aspect = Camera3D.KEEP_WIDTH
	main.add_child(camera)
	camera.make_current()
	for view: Array in VIEWS:
		camera.position = view[1]
		camera.look_at(view[2])
		camera.fov = rad_to_deg(2 * atan(18.0 / view[3]))
		main.city.set_focus(view[1])
		await main.wait_for_city()
		for i in 30:
			await tree.process_frame
		var start := Time.get_ticks_usec()
		for i in 200:
			await tree.process_frame
		var fps := 200e6 / (Time.get_ticks_usec() - start)
		await RenderingServer.frame_post_draw
		main.get_viewport().get_texture().get_image().save_png("%s/rendus/jeu_%s.png" % [main.city.data_dir, view[0]])
		print("%s : %.0f images/s" % [view[0], fps])
	print("Mémoire vidéo : %.0f Mo" % (RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED) / 1e6))
