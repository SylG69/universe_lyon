extends Node3D
## Charge les tuiles texturées et enregistre des captures dans data/rendus/.
## Lancement : godot --path tools/apercu_godot

const ORIGIN := Vector2(842000, 6519500)  # Lambert 93, centre de la zone
const VIEWS := [
	# nom, position, cible, focale (mm)
	["ponts", Vector3(330, 75, 190), Vector3(170, 8, 70), 30.0],
	["rue", Vector3(206, 14.5, 95), Vector3(40, 28, 35), 24.0],
	["vue_generale", Vector3(900, 560, 750), Vector3(-30, 20, -30), 35.0],
	["fourviere", Vector3(-200, 190, 60), Vector3(-355, 150, -205), 35.0],
	["quai", Vector3(150, 9.5, 60), Vector3(60, 22, -40), 24.0],
]

var data_dir := ProjectSettings.globalize_path("res://").path_join("../../data").simplify_path()
var water := ShaderMaterial.new()


func _ready() -> void:
	water.shader = load("res://water.gdshader")
	setup_light()
	var manifest: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(data_dir + "/tiles_offsets.json"))
	for filename: String in manifest:
		load_tile(filename.get_basename(), manifest[filename])
	await capture()
	get_tree().quit()


func load_tile(stem: String, info: Dictionary) -> void:
	var parts := stem.split("_")
	var path := "%s/export_texture/Tile_%s_%s.glb" % [data_dir, parts[1].to_upper(), parts[2].to_upper()]
	var document := GLTFDocument.new()
	var state := GLTFState.new()
	# Photos chargées à part, une par une : décompressées ensemble, elles occupent plus de 7 Go
	state.handle_binary_image_mode = GLTFState.HANDLE_BINARY_IMAGE_MODE_DISCARD_TEXTURES
	if document.append_from_file(path, state) != OK:
		push_error("Tuile illisible : " + path)
		return
	var textures := load_textures(path)
	var tile := document.generate_scene(state)
	tile.position = Vector3(info.offset_x - ORIGIN.x, 0, ORIGIN.y - info.offset_y)
	for node: MeshInstance3D in tile.find_children("*", "MeshInstance3D", true, false):
		for i in node.mesh.get_surface_count():
			prepare_material(node, i, textures)
	add_child(tile)
	print("Chargée : ", path.get_file())


## Retourne {nom du matériau: texture compressée}. Le résultat est gardé dans data/cache_godot/.
func load_textures(path: String) -> Dictionary:
	var file := FileAccess.open(path, FileAccess.READ)
	file.seek(12)
	var json_size := file.get_32()
	file.seek(20)
	var gltf: Dictionary = JSON.parse_string(file.get_buffer(json_size).get_string_from_utf8())
	var binary_start := 20 + json_size + 8
	var cache := "%s/cache_godot/%s_%d" % [data_dir, path.get_file().get_basename(), FileAccess.get_modified_time(path)]
	DirAccess.make_dir_recursive_absolute(cache)

	var textures := {}
	for material: Dictionary in gltf.materials:
		var slot: Dictionary = material.get("pbrMetallicRoughness", {}).get("baseColorTexture", {})
		if slot.is_empty():
			continue
		var index := int(gltf.textures[int(slot.index)].source)
		var cached := "%s/%d.res" % [cache, index]
		if not FileAccess.file_exists(cached):
			var view: Dictionary = gltf.bufferViews[int(gltf.images[index].bufferView)]
			file.seek(binary_start + int(view.get("byteOffset", 0)))
			var bytes := file.get_buffer(int(view.byteLength))
			var image := Image.new()
			if gltf.images[index].mimeType == "image/png":
				image.load_png_from_buffer(bytes)
			else:
				image.load_jpg_from_buffer(bytes)
			image.generate_mipmaps()
			image.compress(Image.COMPRESS_S3TC, Image.COMPRESS_SOURCE_SRGB)
			ResourceSaver.save(ImageTexture.create_from_image(image), cached)
		textures[material.name] = ResourceLoader.load(cached)
	return textures


func prepare_material(node: MeshInstance3D, surface: int, textures: Dictionary) -> void:
	var material: BaseMaterial3D = node.mesh.surface_get_material(surface)
	if "Water" in material.resource_name:
		node.set_surface_override_material(surface, water)
		return
	material.cull_mode = BaseMaterial3D.CULL_DISABLED  # les maquettes contiennent des murs à une seule face
	material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	if material.resource_name in textures:
		material.albedo_texture = textures[material.resource_name]


func setup_light() -> void:
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-38, 40, 0)
	sun.light_energy = 1.0
	sun.light_color = Color(1, 0.94, 0.85)
	sun.light_angular_distance = 0.5
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 1200
	add_child(sun)

	var sky_material := ProceduralSkyMaterial.new()
	sky_material.sky_top_color = Color(0.22, 0.42, 0.72)
	sky_material.sky_horizon_color = Color(0.72, 0.80, 0.88)
	sky_material.ground_horizon_color = Color(0.72, 0.80, 0.88)
	sky_material.ground_bottom_color = Color(0.60, 0.68, 0.75)
	var environment := Environment.new()
	environment.sky = Sky.new()
	environment.sky.sky_material = sky_material
	environment.background_mode = Environment.BG_SKY
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	environment.ambient_light_energy = 0.6
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	environment.tonemap_white = 1.6
	environment.ssao_enabled = true
	environment.ssao_radius = 3.0
	environment.ssr_enabled = true
	environment.ssr_max_steps = 512
	environment.ssr_depth_tolerance = 2.0
	environment.fog_enabled = true
	environment.fog_density = 0.00003
	environment.fog_light_color = Color(0.72, 0.80, 0.88)
	environment.fog_sky_affect = 0.0
	var world := WorldEnvironment.new()
	world.environment = environment
	add_child(world)


func capture() -> void:
	DirAccess.make_dir_recursive_absolute(data_dir + "/rendus")
	var camera := Camera3D.new()
	camera.far = 5000
	camera.near = 0.3
	camera.keep_aspect = Camera3D.KEEP_WIDTH
	add_child(camera)
	for view: Array in VIEWS:
		camera.position = view[1]
		camera.look_at(view[2])
		camera.fov = rad_to_deg(2 * atan(18.0 / view[3]))
		for i in 30:
			await get_tree().process_frame
		var start := Time.get_ticks_usec()
		for i in 200:
			await get_tree().process_frame
		var fps := 200e6 / (Time.get_ticks_usec() - start)
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("%s/rendus/godot_reel_%s.png" % [data_dir, view[0]])
		print("%s : %.0f images/s" % [view[0], fps])
	print("Mémoire vidéo : %.0f Mo" % (RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED) / 1e6))
