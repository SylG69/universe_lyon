class_name City
extends Node3D
## La ville : tuiles chargées autour du joueur, noms de rues et limites de la zone.

# Mêmes zones que tools/zones.py ; leur étendue est lue dans tiles_offsets.json.
# origin : point de Lambert 93 placé à l'origine du jeu.
# unified_water : toute l'eau est au même niveau, ce qu'exigent les reflets de water.gd.
const ZONES := {
	"lyon": {
		"origin": Vector2(842000, 6519500), "z_offset": 160.0,
		"data": "", "unified_water": true,
		"start": Vector3(152, 10, 90), "start_yaw": 0.7,  # pont Bonaparte, face à la cathédrale
	},
	"fleurieux": {
		"origin": Vector2(828500, 6528000), "z_offset": 240.0,
		"data": "/zones/fleurieux", "unified_water": false,
		"start": Vector3(-285, 130, 400), "start_yaw": 0.0,  # près de la mairie
	},
}
const STREET_MAX_DISTANCE := 30.0
const FINE_PHOTOS := 170  # planches de 11 Mo en pleine finesse au plus, soit 1,9 Go de mémoire vidéo
const UPDATE_INTERVAL := 0.25
const BRIDGE_JOIN_RADIUS := 12.0  # collisions nécessaires pour mesurer le creux en bout de pont
const BRIDGE_SIDEWALKS := 5.0  # trottoirs, ajoutés à la largeur de chaussée des ponts

var data_dir := ProjectSettings.globalize_path("res://").path_join("../data").simplify_path()
var zone: Dictionary = ZONES.lyon
var tiles: Array[CityTile] = []
var streamer := Streamer.new()
var limits := Rect2()  # x et z du monde couverts par les tuiles
var since_update := 0.0
var streets: Array = []  # [nom, PackedVector3Array]
var bridges: Array = []  # [PackedVector3Array, largeur]
var bridge_ends: Array = []  # [extrémité, direction vers la rive, largeur], à raccorder
var grain := make_grain()


func _ready() -> void:
	add_child(streamer)


func zone_dir() -> String:
	return data_dir + zone.data


## Retourne {chemin du .glb: informations} pour les tuiles générées de la zone.
func find_tiles() -> Dictionary:
	var text := FileAccess.get_file_as_string(zone_dir() + "/tiles_offsets.json")
	var manifest: Dictionary = JSON.parse_string(text) if text else {}
	var found := {}
	for filename: String in manifest:
		var path := "%s/export_texture/%s.glb" % [zone_dir(), filename.get_basename().to_upper().replace("TILE", "Tile")]
		if FileAccess.file_exists(path):
			found[path] = manifest[filename]
	return found


func to_local_position(x: float, y: float, altitude := NAN) -> Vector3:
	var height: float = 0.0 if is_nan(altitude) else altitude - zone.z_offset
	return Vector3(x - zone.origin.x, height, zone.origin.y - y)


func add_tile(path: String, info: Dictionary) -> void:
	var tile := CityTile.new()
	tile.cache = TileCache.folder(data_dir, path)
	tile.summary = TileCache.read(tile.cache)
	tile.streamer = streamer
	tile.terrain_material = terrain_material
	tile.position = to_local_position(info.offset_x, info.offset_y)
	tiles.append(tile)
	add_child(tile)
	var area := Rect2(tile.position.x - TileCache.HALF_TILE, tile.position.z - TileCache.HALF_TILE,
		2 * TileCache.HALF_TILE, 2 * TileCache.HALF_TILE)
	limits = limits.merge(area) if tiles.size() > 1 else area
	tile.start()


## Point autour duquel charger : le joueur ou la caméra libre.
func set_focus(point: Vector3) -> void:
	streamer.focus = point


func _process(delta: float) -> void:
	since_update += delta
	if since_update >= UPDATE_INTERVAL:
		refresh()


func refresh() -> void:
	since_update = 0.0
	# Les plus proches d'abord, avec un avantage aux tuiles déjà fines pour éviter les allers-retours
	var order := tiles.duplicate()
	var rank := func(tile: CityTile) -> float: return tile.distance_to(streamer.focus) - (10.0 if tile.level == 2 else 0.0)
	order.sort_custom(func(a: CityTile, b: CityTile) -> bool: return rank.call(a) < rank.call(b))
	var left := FINE_PHOTOS
	for tile: CityTile in order:
		var cost: int = tile.photo_count()
		# La tuile où se trouve le joueur est toujours fine, même si elle dépasse à elle seule
		var fine: bool = cost <= left or tile == order[0]
		tile.update(streamer.focus, fine)
		if tile.level == 2:
			left -= cost
	join_bridges()


## Faux aussi là où aucune tuile n'a été générée : le joueur y resterait figé plutôt que de tomber.
func has_ground(point: Vector3, radius: float) -> bool:
	return tiles.any(func(tile: CityTile) -> bool: return tile.distance_to(point) == 0.0) and tiles.all(func(tile: CityTile) -> bool: return tile.has_ground(point, radius))


## Part de ce qui doit être chargé avant de jouer : tout, à la finesse voulue ici.
func progress() -> float:
	var ready := tiles.filter(func(tile: CityTile) -> bool: return tile.is_settled(streamer.focus)).size()
	return float(ready) / maxi(tiles.size(), 1)


## Le terrain reste invisible vu de dessous : la caméra des reflets regarde à travers.
func terrain_material() -> ShaderMaterial:
	var material := ShaderMaterial.new()
	material.shader = load("res://terrain.gdshader")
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
	var inside := limits.grow(-1.0)
	for plane: Plane in [Plane(Vector3.RIGHT, inside.position.x), Plane(Vector3.LEFT, -inside.end.x),
			Plane(Vector3.BACK, inside.position.y), Plane(Vector3.FORWARD, -inside.end.y)]:
		var shape := WorldBoundaryShape3D.new()
		shape.plane = plane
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


func find_bridge_ends() -> void:
	for bridge: Array in bridges:
		var line: PackedVector3Array = bridge[0]
		for end: Array in [[line[0], line[1]], [line[-1], line[-2]]]:
			var tip: Vector3 = end[0]
			var continues := bridges.any(func(other: Array) -> bool:
				return other != bridge and (other[0][0].distance_to(tip) < 1.0 or other[0][-1].distance_to(tip) < 1.0))
			if not continues and limits.grow(-BRIDGE_JOIN_RADIUS).has_point(Vector2(tip.x, tip.z)):
				bridge_ends.append([tip, Vector3(tip.x - end[1].x, 0, tip.z - end[1].z).normalized(), bridge[1]])


## Comble le creux entre les tabliers de pont et le sol, qui viennent de sources différentes,
## dès que les collisions voisines sont là.
func join_bridges() -> void:
	for end: Array in bridge_ends.duplicate():
		if end[0].distance_to(streamer.focus) < CityTile.GROUND and has_ground(end[0], BRIDGE_JOIN_RADIUS):
			bridge_ends.erase(end)
			# Les corps ajoutés à cette image ne répondent aux rayons qu'après une étape de physique
			get_tree().create_timer(0.1, true, true).timeout.connect(join_bridge_end.bindv(end))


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
