class_name MetroModel
extends MetroTrain
## Rame modélisée (tools/blender/vehicules.py), utilisée comme une rame dessinée par MetroTrain.
## Noms et origines des objets : docs/VEHICULES.md.

const NOSE := 2.2  # m interdits au voyageur à chaque bout de voiture
const DOOR_MARGIN := 10.0  # m : les vantaux restent un peu plus loin que la caisse, peinte portes fermées ensuite

static var templates := {}  # chemin du .glb: PackedScene, ou null

var course: float
var recess: float
var axles: Array[Node3D] = []
var bogies: Array = []  # [nœud, écart au milieu de la voiture, vers l'avant, rang de la voiture]
var wheel_radius := 0.5
var last_s := NAN


func _init() -> void:
	super(0, 0.0, Color.WHITE)


## Modèle de la ligne s'il a été généré, rame dessinée sinon.
static func create(line: MetroLine, data_dir: String) -> MetroTrain:
	var template: PackedScene = load_template("%s/vehicules/metro_%s.glb" % [data_dir, line.line_name.to_lower()])
	if template == null:
		return MetroTrain.new(int(line.info.caisses), line.info.caisse, line.color)
	var train := MetroModel.new()
	train.assemble(template.instantiate())
	return train


static func load_template(path: String) -> PackedScene:
	if path not in templates:
		templates[path] = null
		var document := GLTFDocument.new()
		var state := GLTFState.new()
		if FileAccess.file_exists(path) and document.append_from_file(path, state) == OK:
			var scene := document.generate_scene(state)
			templates[path] = PackedScene.new()
			templates[path].pack(scene)
			scene.free()
	return templates[path]


func assemble(model: Node3D) -> void:
	var sizes := {}
	for node: Node in [model] + model.find_children("*", "", true, false):
		if node.has_meta("extras") and node.get_meta("extras").has("course_porte"):
			sizes = node.get_meta("extras")
	course = sizes.course_porte
	recess = sizes.recul_porte
	var found := model.find_children("Voiture_*", "", true, false)
	found.sort_custom(func(a: Node3D, b: Node3D) -> bool: return a.position.z < b.position.z)
	pitch = found[1].position.z - found[0].position.z if found.size() > 1 else float(sizes.get("longueur", 18.0))
	half = found.size() * pitch / 2
	for node: Node3D in found:
		node.get_parent().remove_child(node)
		node.owner = null
		node.position = Vector3.ZERO
		add_child(node)
		cars.append(node)
		add_lamp(node)
		for part: Node3D in node.find_children("*", "", true, false):
			part.owner = null
			sort_part(part, sizes.distances)
	# Les voitures ont toutes les mêmes portes : milieu de chaque paire de vantaux de la première
	var edges: Array = leaves[1].slice(0, leaves[1].size() / found.size()).map(func(leaf: Array) -> float: return leaf[2].z)
	edges.sort()
	for i in range(0, edges.size(), 2):
		doors.append((edges[i] + edges[i + 1]) / 2)
	model.queue_free()


## Range une pièce selon son nom. Godot choisit le niveau de détail d'après la distance.
func sort_part(part: Node3D, distances: Array) -> void:
	var words := part.name.split("_")
	var level := int(words[-1].right(1)) if words[-1] in ["N0", "N1", "N2"] else 0
	var until: float = distances[level]
	match words[0]:
		"Porte":
			leaves[1 if words[3] == "D" else -1].append([part, -1.0 if words[4] == "Av" else 1.0, part.position])
			until += DOOR_MARGIN
		"Bogie":
			bogies.append([part, -part.position.z, cars.size() - 1])
			pivot = absf(part.position.z)
		"Essieu":
			axles.append(part)
			wheel_radius = part.position.y
		"Phares":  # place_on tourne toujours la voiture 1 vers l'avant
			part.visible = words[1] == "Av"
		"Feux":
			part.visible = words[1] == "Ar"
	if part is GeometryInstance3D:
		part.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		part.visibility_range_begin = distances[level - 1] if level else 0.0
		part.visibility_range_end = until


func place_on(line: MetroLine, s: float, way: int, direction: int) -> void:
	super(line, s, way, direction)
	for bogie: Array in bogies:
		var at: float = s + direction * (half - pitch * (bogie[2] + 0.5) + bogie[1])
		var ahead := line.point(at + direction, way) - line.point(at - direction, way)
		bogie[0].global_basis = Basis.looking_at(ahead, Vector3.UP)
	if not is_nan(last_s):
		for axle in axles:
			axle.rotate_x(-absf(s - last_s) / wheel_radius)
	last_s = s


func set_doors(side: int, opening: float) -> void:
	if openings[side] == opening:
		return
	openings[side] = opening
	for leaf: Array in leaves[side]:
		leaf[0].position = leaf[2] + Vector3(side * recess * minf(opening * 6.0, 1.0), 0, leaf[1] * course * opening)


## Pas de passage entre les voitures : on reste dans la sienne.
func walkable(u: float) -> Vector2:
	var middle := half - pitch * (clampi(int((half - u) / pitch), 0, cars.size() - 1) + 0.5)
	return Vector2(middle - pitch / 2 + NOSE, middle + pitch / 2 - NOSE)
