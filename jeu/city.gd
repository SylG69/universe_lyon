class_name City
extends Node3D
## Données de la ville : tuiles 3D (avec collisions), noms de rues et limites de la zone.

# Mêmes zones que tools/zones.py. origin : centre en Lambert 93 ; half : demi-côtés en mètres.
# unified_water : toute l'eau est au même niveau, ce qu'exigent les reflets de water.gd.
const ZONES := {
	"lyon": {
		"origin": Vector2(842000, 6519500), "half": Vector2(500, 500), "z_offset": 160.0,
		"data": "", "unified_water": true,
		"start": Vector3(152, 10, 90), "start_yaw": 0.7,  # pont Bonaparte, face à la cathédrale
	},
	"fleurieux": {
		"origin": Vector2(828500, 6528000), "half": Vector2(500, 1000), "z_offset": 240.0,
		"data": "/zones/fleurieux", "unified_water": false,
		"start": Vector3(-285, 130, 400), "start_yaw": 0.0,  # près de la mairie
	},
}
const STREET_MAX_DISTANCE := 30.0
const BRIDGE_SIDEWALKS := 5.0  # trottoirs, ajoutés à la largeur de chaussée des ponts

var data_dir := ProjectSettings.globalize_path("res://").path_join("../data").simplify_path()
var zone: Dictionary = ZONES.lyon
var water_meshes: Array[MeshInstance3D] = []
var streets: Array = []  # [nom, PackedVector3Array]
var bridges: Array = []  # [PackedVector3Array, largeur]
var grain := make_grain()


func zone_dir() -> String:
	return data_dir + zone.data


func tiles() -> Dictionary:
	var text := FileAccess.get_file_as_string(zone_dir() + "/tiles_offsets.json")
	return JSON.parse_string(text) if text else {}


func to_local_position(x: float, y: float, altitude := NAN) -> Vector3:
	var height: float = 0.0 if is_nan(altitude) else altitude - zone.z_offset
	return Vector3(x - zone.origin.x, height, zone.origin.y - y)


func load_tile(filename: String, info: Dictionary) -> bool:
	var path := "%s/export_texture/%s.glb" % [zone_dir(), filename.get_basename().to_upper().replace("TILE", "Tile")]
	var document := GLTFDocument.new()
	var state := GLTFState.new()
	# Photos chargées à part, une par une : décompressées ensemble, elles occupent plus de 7 Go
	state.handle_binary_image_mode = GLTFState.HANDLE_BINARY_IMAGE_MODE_DISCARD_TEXTURES
	if document.append_from_file(path, state) != OK:
		push_error("Tuile illisible : " + path)
		return false
	var textures := load_textures(path)
	var tile := document.generate_scene(state)
	tile.position = to_local_position(info.offset_x, info.offset_y)
	add_child(tile)
	for node: MeshInstance3D in tile.find_children("*", "MeshInstance3D", true, false):
		if "Water" in node.name:
			water_meshes.append(node)
			continue
		for i in node.mesh.get_surface_count():
			var material: BaseMaterial3D = node.mesh.surface_get_material(i)
			if "Terrain" in node.name:
				node.mesh.surface_set_material(i, terrain_material(textures.get(material.resource_name)))
			else:
				prepare_material(material, textures)
		add_collision(node)
	return true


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


func prepare_material(material: BaseMaterial3D, textures: Dictionary) -> void:
	material.cull_mode = BaseMaterial3D.CULL_DISABLED  # les maquettes contiennent des murs à une seule face
	material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	if material.resource_name in textures:
		material.albedo_texture = textures[material.resource_name]


## Le terrain reste invisible vu de dessous : la caméra des reflets regarde à travers.
func terrain_material(photo: Texture2D) -> ShaderMaterial:
	var material := ShaderMaterial.new()
	material.shader = load("res://terrain.gdshader")
	material.set_shader_parameter("photo", photo)
	material.set_shader_parameter("grain", grain)
	return material


func make_grain() -> NoiseTexture2D:
	var noise := FastNoiseLite.new()
	noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	noise.frequency = 0.03
	noise.fractal_octaves = 5
	var texture := NoiseTexture2D.new()
	texture.seamless = true
	texture.generate_mipmaps = true
	texture.noise = noise
	return texture


func add_collision(node: MeshInstance3D) -> void:
	var shape := node.mesh.create_trimesh_shape()
	shape.backface_collision = true
	var collision := CollisionShape3D.new()
	collision.shape = shape
	var body := StaticBody3D.new()
	body.add_child(collision)
	node.add_child(body)


## Murs invisibles au bord de la zone : au-delà, il n'y a pas de sol.
func add_limits() -> void:
	var body := StaticBody3D.new()
	for normal: Vector3 in [Vector3.RIGHT, Vector3.LEFT, Vector3.BACK, Vector3.FORWARD]:
		var shape := WorldBoundaryShape3D.new()
		shape.plane = Plane(normal, -((zone.half.x if normal.x else zone.half.y) - 1.0))
		var collision := CollisionShape3D.new()
		collision.shape = shape
		body.add_child(collision)
	add_child(body)


func load_streets() -> void:
	var data: Variant = JSON.parse_string(FileAccess.get_file_as_string(zone_dir() + "/rues.geojson"))
	if data == null:
		return
	for feature: Dictionary in data.features:
		if feature.geometry.type != "LineString":
			continue
		var line := PackedVector3Array()
		for p: Array in feature.geometry.coordinates:
			line.append(to_local_position(p[0], p[1], p[2] if p.size() > 2 else NAN))
		if str(feature.properties.get("position_par_rapport_au_sol")).to_int() > 0:
			var width: Variant = feature.properties.get("largeur_de_chaussee")
			bridges.append([line, (width if width else 0.0) + BRIDGE_SIDEWALKS])
		var street: Variant = feature.properties.get("nom_voie_ban_gauche")
		if not street:
			street = feature.properties.get("nom_voie_ban_droite")
		if street:
			streets.append([street, line])


## Comble le creux entre les tabliers de pont et le sol, qui viennent de sources différentes.
## À appeler une fois les collisions actives.
func join_bridges() -> void:
	for bridge: Array in bridges:
		var line: PackedVector3Array = bridge[0]
		for end: Array in [[line[0], line[1]], [line[-1], line[-2]]]:
			var tip: Vector3 = end[0]
			var continues := bridges.any(func(other: Array) -> bool:
				return other != bridge and (other[0][0].distance_to(tip) < 1.0 or other[0][-1].distance_to(tip) < 1.0))
			if not continues:
				join_bridge_end(tip, Vector3(tip.x - end[1].x, 0, tip.z - end[1].z).normalized(), bridge[1])


func join_bridge_end(tip: Vector3, outward: Vector3, width: float) -> void:
	# Profil du sol dans l'axe, tous les 25 cm, de 10 m sur le pont à 10 m au-delà
	const STEP := 0.25
	var heights: Array[float] = []
	for i in 81:
		heights.append(height_below(tip + outward * (i * STEP - 10.0) + Vector3.UP * 1.5))
	# Le raccord va du dernier point haut avant le creux au premier point haut après
	var top: float = heights.slice(0, 20).max()
	var first := -1
	var last := -1
	for i in heights.size():
		if heights[i] < top - 0.35 and heights[i] > -INF:
			if first < 0:
				first = i
		elif first >= 0 and absf(heights[i] - top) < 0.8:
			last = i
			break
	if first < 1 or last < 0:
		return
	first = maxi(first - 4, 0)
	last = mini(last + 4, heights.size() - 1)
	var side := outward.cross(Vector3.UP) * width / 2
	var a := tip + outward * (first * STEP - 10.0)
	var b := tip + outward * (last * STEP - 10.0)
	a.y = heights[first] + 0.02
	b.y = heights[last] + 0.02
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	tool.set_normal(Vector3.UP)
	for corner: Vector3 in [a - side, b - side, b + side, a - side, b + side, a + side]:
		tool.add_vertex(corner)
	var material := StandardMaterial3D.new()
	material.albedo_color = Color(0.42, 0.42, 0.43)
	material.roughness = 0.95
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	tool.set_material(material)
	var node := MeshInstance3D.new()
	node.mesh = tool.commit()
	add_child(node)
	add_collision(node)
	print("Raccord de pont : %.1f m vers %s" % [a.distance_to(b), a.round()])


func height_below(point: Vector3) -> float:
	var query := PhysicsRayQueryParameters3D.create(point, point + Vector3.DOWN * 200)
	var hit := get_world_3d().direct_space_state.intersect_ray(query)
	return hit.position.y if hit else -INF


## Nom de la rue la plus proche, vide à plus de 30 m.
func street_at(point: Vector3) -> String:
	var best := STREET_MAX_DISTANCE
	var found := ""
	var p := Vector2(point.x, point.z)
	for street: Array in streets:
		var line: PackedVector3Array = street[1]
		for i in line.size() - 1:
			var near := Geometry2D.get_closest_point_to_segment(
				p, Vector2(line[i].x, line[i].z), Vector2(line[i + 1].x, line[i + 1].z))
			var distance := near.distance_to(p)
			if distance < best:
				best = distance
				found = street[0]
	return found
