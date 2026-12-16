class_name CityTile
extends Node3D
## Une tuile de 500 m : géométrie présente jusqu'à 4 km, photos plus ou moins fines et collisions
## selon la distance au joueur. Les demandes passent par Streamer, qui charge en arrière-plan.

const NEAR := 90.0  # distance à la tuile en dessous de laquelle les photos sont en pleine finesse
const MIDDLE := 600.0
const HYSTERESIS := 60.0  # évite de charger et décharger sans cesse à la limite
const LOAD := 4000.0  # au-delà, seul le relief lointain (horizon.gd) est dessiné
const UNLOAD := 4600.0
const GROUND := 130.0  # rayon des collisions
const GROUND_MARGIN := 40.0

signal scene_ready(tile: CityTile)

var cache: String
var summary: Dictionary
var streamer: Streamer
var terrain_material: Callable
var calculated_material: Callable  # nom du matériau -> matériau dessiné par un shader, ou null
var root: Node3D
var loaded := false
var level := -1  # finesse voulue
var materials := {}  # numéro de photo: [matériaux]
var shown := {}  # numéro de photo: finesse affichée
var grounds := {}  # Vector2i: StaticBody3D


func distance_to(point: Vector3) -> float:
	var d := Vector2(absf(point.x - position.x), absf(point.z - position.z)) - Vector2.ONE * TileCache.HALF_TILE
	return d.max(Vector2.ZERO).length()


func chunk_distance(key: Vector2i, point: Vector3) -> float:
	var half := TileCache.CHUNK / 2
	var center := Vector2(position.x, position.z) + Vector2(key) * TileCache.CHUNK + Vector2.ONE * (half - TileCache.HALF_TILE)
	return (Vector2(absf(point.x - center.x), absf(point.z - center.y)) - Vector2.ONE * half).max(Vector2.ZERO).length()


func on_scene(scene: PackedScene) -> void:
	root = scene.instantiate()
	for node: MeshInstance3D in root.get_children():
		if node.name == "Water":
			continue
		for i in node.mesh.get_surface_count():
			var material: BaseMaterial3D = node.mesh.surface_get_material(i)
			var photo := int(summary.photos.get(material.resource_name, -1))
			var target: Material = material
			if node.name == "Terrain":
				target = terrain_material.call()
				node.mesh.surface_set_material(i, target)
			elif calculated_material.call(material.resource_name):
				node.mesh.surface_set_material(i, calculated_material.call(material.resource_name))
			else:
				material.cull_mode = BaseMaterial3D.CULL_DISABLED  # les maquettes ont des murs à une seule face
				material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
			if photo >= 0:
				if photo not in materials:
					materials[photo] = []
				materials[photo].append(target)
	add_child(root)
	loaded = true
	scene_ready.emit(self)


func photo_count() -> int:
	return materials.size()


## fine : le budget de mémoire vidéo permet la pleine finesse.
func update(point: Vector3, fine: bool) -> void:
	var distance := distance_to(point)
	if distance > UNLOAD and loaded:
		unload()
	if not loaded:
		if distance < LOAD:
			streamer.request(cache + "/tuile.scn", self, "tuile", on_scene)
		else:
			streamer.cancel(self, "tuile")
		return
	var wanted := 2 if distance < NEAR and fine else 1 if distance < MIDDLE else 0
	if wanted >= level or (level == 2 and not fine) or distance > (NEAR if level == 2 else MIDDLE) + HYSTERESIS:
		level = wanted
	for photo: int in materials:
		if shown.get(photo, -1) == level:
			streamer.cancel(self, "photo%d" % photo)
		else:
			streamer.request("%s/%d_%d.res" % [cache, photo, level], self, "photo%d" % photo, show_photo.bind(photo, level))

	for pair: Array in summary.sols:
		var key := Vector2i(int(pair[0]), int(pair[1]))
		var away := chunk_distance(key, point)
		if away < GROUND and key not in grounds:
			streamer.request("%s/sol_%d_%d.res" % [cache, key.x, key.y], self, "sol%s" % key, add_ground.bind(key), true)
		elif away > GROUND + GROUND_MARGIN and key in grounds:
			grounds[key].queue_free()
			grounds.erase(key)


func unload() -> void:
	for photo: int in materials:
		streamer.cancel(self, "photo%d" % photo)
	root.queue_free()
	for body: StaticBody3D in grounds.values():
		body.queue_free()
	materials.clear()
	shown.clear()
	grounds.clear()
	loaded = false
	level = -1


func show_photo(texture: Texture2D, photo: int, for_level: int) -> void:
	shown[photo] = for_level
	for material: Material in materials[photo]:
		if material is ShaderMaterial:
			material.set_shader_parameter("photo", texture)
		else:
			material.albedo_texture = texture


func add_ground(shape: Shape3D, key: Vector2i) -> void:
	if key in grounds:
		return
	var collision := CollisionShape3D.new()
	collision.shape = shape
	var body := StaticBody3D.new()
	body.add_child(collision)
	add_child(body)
	grounds[key] = body


## Vrai si toutes les collisions à moins de radius du point sont en place.
func has_ground(point: Vector3, radius: float) -> bool:
	if distance_to(point) > radius:
		return true
	return loaded and summary.sols.all(func(pair: Array) -> bool:
		var key := Vector2i(int(pair[0]), int(pair[1]))
		return key in grounds or chunk_distance(key, point) > radius)


func is_settled(point: Vector3) -> bool:
	if distance_to(point) >= LOAD:
		return true
	return loaded and level >= 0 and has_ground(point, GROUND - 1.0) and materials.keys().all(func(photo: int) -> bool:
		return shown.get(photo, -1) == level)
