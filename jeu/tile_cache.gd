class_name TileCache
extends RefCounted
## Prépare une tuile .glb pour un chargement rapide pendant la partie, une seule fois, dans data/cache_godot/.
##   tuile.scn        maillages allégés avec la distance, sans photo
##   <n>_<finesse>.res  chaque planche de photos en trois finesses
##   sol_<i>_<j>.res  collisions, par carrés de 100 m
##   pret.json        sommaire, écrit en dernier

const VERSION := 3
const DIVISORS := [8, 4, 1]  # finesse 0 : lointain, 1 : moyen, 2 : proche
const CHUNK := 100.0
const HALF_TILE := 250.0


## Dans le jeu exporté, les tuiles sont livrées déjà prêtes, sans .glb : seul l'éditeur sait compresser les photos.
static func shipped(data_dir: String, glb: String) -> String:
	return "%s/tuiles_pretes/%s" % [data_dir, glb.get_file().get_basename()]


static func folder(data_dir: String, glb: String) -> String:
	if DirAccess.dir_exists_absolute(shipped(data_dir, glb)):
		return shipped(data_dir, glb)
	return "%s/cache_godot/%s_%d_v%d" % [data_dir, glb.get_file().get_basename(), FileAccess.get_modified_time(glb), VERSION]


static func read(cache: String) -> Dictionary:
	var text := FileAccess.get_file_as_string(cache + "/pret.json") if FileAccess.file_exists(cache + "/pret.json") else ""
	return JSON.parse_string(text) if text else {}


static func build(data_dir: String, glb: String) -> bool:
	var cache := folder(data_dir, glb)
	remove_old(data_dir, glb)
	DirAccess.make_dir_recursive_absolute(cache)
	var document := GLTFDocument.new()
	var state := GLTFState.new()
	# Photos traitées à part, une par une : décompressées ensemble, elles occupent plusieurs Go
	state.handle_binary_image_mode = GLTFState.HANDLE_BINARY_IMAGE_MODE_DISCARD_TEXTURES
	if document.append_from_file(glb, state) != OK:
		return false
	var source := document.generate_scene(state)
	var root := Node3D.new()
	var faces := PackedVector3Array()
	for node: MeshInstance3D in source.find_children("*", "MeshInstance3D", true, false):
		var copy := MeshInstance3D.new()
		copy.name = String(node.name).get_slice("_", String(node.name).get_slice_count("_") - 1)  # Terrain, Water...
		copy.mesh = lighten(node.mesh)
		root.add_child(copy)
		copy.owner = root
		if copy.name != "Water":
			faces.append_array(node.mesh.get_faces())
	source.free()
	var scene := PackedScene.new()
	scene.pack(root)
	root.free()
	if ResourceSaver.save(scene, cache + "/tuile.scn", ResourceSaver.FLAG_COMPRESS) != OK:
		return false
	var summary := {"photos": save_photos(glb, cache), "sols": save_ground(faces, cache)}
	var file := FileAccess.open(cache + "/pret.json", FileAccess.WRITE)
	file.store_string(JSON.stringify(summary))
	return true


static func remove_old(data_dir: String, glb: String) -> void:
	var root := data_dir + "/cache_godot"
	for old in DirAccess.get_directories_at(root) if DirAccess.dir_exists_absolute(root) else PackedStringArray():
		if old.begins_with(glb.get_file().get_basename() + "_"):
			for file in DirAccess.get_files_at(root + "/" + old):
				DirAccess.remove_absolute("%s/%s/%s" % [root, old, file])
			DirAccess.remove_absolute(root + "/" + old)


## Ajoute les versions simplifiées que Godot choisit seul selon la distance.
static func lighten(mesh: ArrayMesh) -> ArrayMesh:
	var importer := ImporterMesh.new()
	for i in mesh.get_surface_count():
		var material := mesh.surface_get_material(i)
		importer.add_surface(Mesh.PRIMITIVE_TRIANGLES, mesh.surface_get_arrays(i), [], {}, material,
			material.resource_name, Mesh.ARRAY_FLAG_COMPRESS_ATTRIBUTES)
	if not City.CALCULATED.has(importer.get_surface_material(0).resource_name):
		importer.generate_lods(60.0, 25.0, [])  # les mesures portées par les façades ne supportent pas la simplification
	return importer.get_mesh()


## Retourne {nom du matériau: numéro de photo}.
static func save_photos(glb: String, cache: String) -> Dictionary:
	var file := FileAccess.open(glb, FileAccess.READ)
	file.seek(12)
	var json_size := file.get_32()
	file.seek(20)
	var gltf: Dictionary = JSON.parse_string(file.get_buffer(json_size).get_string_from_utf8())
	var binary_start := 20 + json_size + 8
	var found := {}
	var done := {}
	for material: Dictionary in gltf.materials:
		var slot: Dictionary = material.get("pbrMetallicRoughness", {}).get("baseColorTexture", {})
		if slot.is_empty():
			continue
		var index := int(gltf.textures[int(slot.index)].source)
		found[material.name] = index
		if index in done:
			continue
		done[index] = true
		var view: Dictionary = gltf.bufferViews[int(gltf.images[index].bufferView)]
		file.seek(binary_start + int(view.get("byteOffset", 0)))
		var bytes := file.get_buffer(int(view.byteLength))
		var image := Image.new()
		if gltf.images[index].mimeType == "image/png":
			image.load_png_from_buffer(bytes)
		else:
			image.load_jpg_from_buffer(bytes)
		var divisor := 1
		for level in [2, 1, 0]:
			while divisor < DIVISORS[level]:
				image.shrink_x2()
				divisor *= 2
			var version: Image = image.duplicate()
			version.resize(maxi(4, version.get_width() + 3 & ~3), maxi(4, version.get_height() + 3 & ~3))
			version.generate_mipmaps()
			version.compress(Image.COMPRESS_S3TC, Image.COMPRESS_SOURCE_SRGB)
			ResourceSaver.save(ImageTexture.create_from_image(version), "%s/%d_%d.res" % [cache, index, level])
	return found


static func save_ground(faces: PackedVector3Array, cache: String) -> Array:
	var chunks := {}
	for i in range(0, faces.size(), 3):
		var center := (faces[i] + faces[i + 1] + faces[i + 2]) / 3.0
		var key := chunk_at(center)
		if key not in chunks:
			chunks[key] = PackedVector3Array()
		chunks[key].append(faces[i])
		chunks[key].append(faces[i + 1])
		chunks[key].append(faces[i + 2])
	var names := []
	for key: Vector2i in chunks:
		var shape := ConcavePolygonShape3D.new()
		shape.backface_collision = true
		shape.set_faces(chunks[key])
		ResourceSaver.save(shape, "%s/sol_%d_%d.res" % [cache, key.x, key.y], ResourceSaver.FLAG_COMPRESS)
		names.append([key.x, key.y])
	return names


## Carré de 100 m contenant un point donné dans le repère de la tuile.
static func chunk_at(point: Vector3) -> Vector2i:
	var last := int(2 * HALF_TILE / CHUNK) - 1
	return Vector2i(clampi(int((point.x + HALF_TILE) / CHUNK), 0, last), clampi(int((point.z + HALF_TILE) / CHUNK), 0, last))
