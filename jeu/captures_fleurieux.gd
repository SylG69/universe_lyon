extends RefCounted
## Vues fixes de Fleurieux dans data/rendus/fleurieux_*.png : godot --path jeu -- --zone fleurieux --captures
## Repère de Lambert 93 du jeu : x = X - 842000, z = 6519500 - Y, y = altitude - 160.

const VIEWS := [
	# nom, position, cible, focale (mm)
	["bourg", Vector3(-13640, 232, -7990), Vector3(-13790, 192, -8110), 28.0],
	["eglise_pres", Vector3(-13826, 193.4, -8127), Vector3(-13803, 194.5, -8134), 28.0],
	["eglise_haut", Vector3(-13740, 208, -8090), Vector3(-13795, 196, -8132), 40.0],
	["eglise_loin", Vector3(-13690, 215, -8040), Vector3(-13792, 197, -8132), 40.0],
	["rue", Vector3(-13774, 187.2, -8056), Vector3(-13764, 190, -8097), 24.0],  # route de Bel-Air, vers le nord
	["halte", Vector3(-13180, 150, -9050), Vector3(-13150, 124, -9110), 28.0],
]


func run(main: Node) -> void:
	var tree := main.get_tree()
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
		await RenderingServer.frame_post_draw
		main.get_viewport().get_texture().get_image().save_png("%s/rendus/fleurieux_%s.png" % [main.city.data_dir, view[0]])
		print("capture ", view[0])
