extends SceneTree
## Vues de contrôle d'un véhicule généré (tools/blender/vehicules.py), sans charger la ville :
## godot --path jeu --script captures_vehicule.gd -- metro_d [dossier de sortie]

const VIEWS := [
	# nom, position, cible, champ vertical (degrés), portes ouvertes, niveau de détail
	["trois_quarts", Vector3(6.5, 2.9, -26.5), Vector3(0.2, 1.5, -13.0), 40.0, false, 0],
	["face", Vector3(0, 2.0, -26.0), Vector3(0, 1.75, -18.0), 32.0, false, 0],
	["profil", Vector3(32, 1.9, 0), Vector3(0, 1.8, 0), 38.0, false, 0],
	["interieur", Vector3(0.35, 2.75, -1.6), Vector3(-0.15, 2.1, -12.0), 65.0, false, 0],
	["interieur_baie", Vector3(0.45, 2.75, -13.2), Vector3(0.0, 2.2, -18.5), 70.0, false, 0],
	["portes_ouvertes", Vector3(6.2, 2.7, -12.2), Vector3(0.6, 1.9, -8.6), 48.0, true, 0],
	["bogie", Vector3(4.2, 0.9, -16.6), Vector3(0.9, 0.75, -14.6), 42.0, false, 0],
	["entre_voitures", Vector3(5.0, 2.6, -3.2), Vector3(0.0, 1.7, 0.0), 45.0, false, 0],
	["niveau_1", Vector3(6.5, 2.9, -26.5), Vector3(0.2, 1.5, -13.0), 40.0, false, 1],
	["niveau_2", Vector3(6.5, 2.9, -26.5), Vector3(0.2, 1.5, -13.0), 40.0, false, 2],
]


func _initialize() -> void:
	run.call_deferred()


func run() -> void:
	var options := OS.get_cmdline_user_args()
	var vehicle := options[0] if options else "metro_d"
	var data := ProjectSettings.globalize_path("res://").path_join("../data")
	var output := options[1] if options.size() > 1 else data.path_join("rendus")
	DirAccess.make_dir_recursive_absolute(output)
	var document := GLTFDocument.new()
	var state := GLTFState.new()
	if document.append_from_file(data.path_join("vehicules/%s.glb" % vehicle), state) != OK:
		quit(1)
		return
	var model := document.generate_scene(state)
	root.add_child(model)
	for car in model.find_children("Voiture_*", "", true, false):
		for z: float in [-5.0, 0.0, 5.0]:
			light(car, Vector3(0, 2.6, z))
	stage()
	var camera := Camera3D.new()
	camera.near = 0.05
	root.add_child(camera)
	camera.make_current()
	for view: Array in VIEWS:
		camera.position = view[1]
		camera.look_at(view[2])
		camera.fov = view[3]
		pose(model, 1.0 if view[4] else 0.0, view[5])
		for i in 8:
			await process_frame
		await RenderingServer.frame_post_draw
		root.get_texture().get_image().save_png("%s/%s_%s.png" % [output, vehicle, view[0]])
		print("%s : %d triangles affichés, %d appels" % [view[0],
			RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME),
			RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)])
	quit()


## Ouverture des portes (0 à 1) et niveau de détail affiché, d'après les noms des objets.
func pose(model: Node, opening: float, level: int) -> void:
	var sizes := extras(model)
	for node: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		var parts := node.name.split("_")
		var rank := int(parts[-1].substr(1)) if parts[-1] in ["N0", "N1", "N2"] else 0
		node.visible = rank == level
		if parts[0] == "Phares":
			node.visible = parts[1] == "Av"
		elif parts[0] == "Feux":
			node.visible = parts[1] == "Ar"
		elif parts[0] == "Porte":
			if not node.has_meta("ferme"):
				node.set_meta("ferme", node.position)
			var side := 1.0 if parts[3] == "D" else -1.0
			var way := -1.0 if parts[4] == "Av" else 1.0
			var shift := Vector3(side * sizes.recul_porte * minf(opening * 6.0, 1.0), 0, way * sizes.course_porte * opening)
			node.position = node.get_meta("ferme") + shift


## Réglages écrits par Blender sur la racine du véhicule.
func extras(model: Node) -> Dictionary:
	for node: Node in [model] + model.find_children("*", "", true, false):
		if node.has_meta("extras") and node.get_meta("extras").has("course_porte"):
			return node.get_meta("extras")
	return {}


## Éclairage intérieur, comme celui de train.gd.
func light(car: Node, place: Vector3) -> void:
	var lamp := OmniLight3D.new()
	lamp.position = place
	lamp.omni_range = 6.0
	lamp.light_energy = 0.7
	lamp.light_color = Color(1.0, 0.96, 0.88)
	car.add_child(lamp)


## Sol, pistes de roulement et lumière neutres.
func stage() -> void:
	var sky := Sky.new()
	sky.sky_material = ProceduralSkyMaterial.new()
	var ambiance := Environment.new()
	ambiance.background_mode = Environment.BG_SKY
	ambiance.sky = sky
	ambiance.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	ambiance.ssao_enabled = true
	var world := WorldEnvironment.new()
	world.environment = ambiance
	root.add_child(world)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-42, 60, 0)
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 60
	root.add_child(sun)
	slab(Vector3(200, 0.1, 200), Vector3(0, -0.35, 0), Color(0.34, 0.34, 0.33))
	for side: float in [-1.0, 1.0]:
		slab(Vector3(0.32, 0.3, 60), Vector3(side * 0.99, -0.15, 0), Color(0.45, 0.45, 0.44))


func slab(size: Vector3, center: Vector3, color: Color) -> void:
	var node := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = size
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	box.material = material
	node.mesh = box
	node.position = center
	root.add_child(node)
