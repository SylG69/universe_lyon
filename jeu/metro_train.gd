class_name MetroTrain
extends Node3D
## Rame de métro ou cabine de funiculaire dessinée par le code. Formes et couleurs inspirées du réseau, non mesurées.
## Repère d'une caisse : avant vers -Z, droite vers +X, zéro sur le dessus du rail.

const GAP := 0.6
const FLOOR := 1.1  # au niveau du quai
const DOOR_HALF := 0.7
const DOOR_TOP := 2.95
const PROFILE: Array[Vector2] = [Vector2(1.30, 0.35), Vector2(1.44, 0.6), Vector2(1.44, 1.75), Vector2(1.40, 2.75),
	Vector2(1.36, 2.95), Vector2(1.10, 3.35), Vector2(0.0, 3.45)]
const GLASS := 2

static var library := {}

var car: float
var pitch: float
var half: float
var pivot: float  # du milieu de la caisse à ses points d'appui sur la voie
var doors: Array[float] = []  # milieu des portes le long de la caisse
var cars: Array[Node3D] = []
var leaves := {-1: [], 1: []}
var openings := {-1: 0.0, 1: 0.0}


func _init(count: int, car_length: float, color: Color) -> void:
	car = car_length
	pitch = car + GAP
	half = count * pitch / 2
	pivot = car * 0.36
	if count == 0:  # MetroModel fournit ses propres voitures
		return
	doors.assign([-car * 0.3, 0.0, car * 0.3] if car > 14 else [-car * 0.22, car * 0.22])
	var key := "%s%s" % [car, color.to_html()]
	if key not in library:
		library[key] = [build_car(true, color), build_car(false, color), build_leaf(color)]
	for i in count:
		var node := Node3D.new()
		add_child(node)
		cars.append(node)
		var tail := i == count - 1
		var holder := Node3D.new()
		holder.rotation.y = PI if tail else 0.0
		node.add_child(holder)
		add_mesh(holder, library[key][0 if i == 0 or tail else 1])
		for side: int in [-1, 1]:
			for door in doors:
				for way: float in [-1.0, 1.0]:
					var leaf := add_mesh(holder, library[key][2])
					leaf.position = Vector3(side * 1.445, 0, door + way * DOOR_HALF / 2)
					leaf.scale.x = side
					leaves[side * (-1 if tail else 1)].append([leaf, way, leaf.position.z])
		add_lamp(node)


func add_lamp(node: Node3D) -> void:
	var lamp := OmniLight3D.new()
	lamp.position.y = 2.7
	lamp.omni_range = 9.0
	lamp.light_energy = 0.6
	lamp.distance_fade_enabled = true
	lamp.distance_fade_begin = 60.0
	node.add_child(lamp)


func add_mesh(parent: Node3D, mesh: Mesh) -> MeshInstance3D:
	var node := MeshInstance3D.new()
	node.mesh = mesh
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(node)
	return node


func place_on(line: MetroLine, s: float, way: int, direction: int) -> void:
	for i in cars.size():
		var middle := s + direction * (half - pitch * (i + 0.5))
		var front := line.point(middle + direction * pivot, way)
		var back := line.point(middle - direction * pivot, way)
		cars[i].global_transform = Transform3D(Basis.looking_at(front - back, Vector3.UP), (front + back) / 2)


func set_doors(side: int, opening: float) -> void:
	if openings[side] == opening:
		return
	openings[side] = opening
	for leaf: Array in leaves[side]:
		leaf[0].position.z = leaf[2] + leaf[1] * opening * 0.66
		leaf[0].position.x = signf(leaf[0].position.x) * (1.445 + 0.04 * minf(opening * 6.0, 1.0))


## Point de la rame : u le long de la rame (0 au milieu, positif vers l'avant), v vers la droite.
func place_inside(u: float, v: float) -> Transform3D:
	var i := clampi(int((half - u) / pitch), 0, cars.size() - 1)
	var z := pitch * (0.5 + i) - half + u
	return cars[i].global_transform * Transform3D(Basis(), Vector3(v, FLOOR + 0.01, -z))


## Limites du voyageur qui marche à bord, selon u.
func walkable(_u: float) -> Vector2:
	return Vector2(-half + 2.8, half - 2.8)


func door_positions() -> Array[float]:
	var found: Array[float] = []
	for i in cars.size():
		for door in doors:
			found.append(half - pitch * (i + 0.5) - door)
	return found


# ---------------------------------------------------------------- Maillages

static func pen(color: Color) -> Track:
	var tool := Track.new()
	tool.materials = Train.parts()
	tool.materials.merge({"bande": Train.paint(color), "caisse": Train.paint(Color(0.80, 0.80, 0.79), 0.35),
		"siege": Train.paint(color.lerp(Color(0.25, 0.25, 0.27), 0.45), 0.9)}, true)
	return tool


func build_car(head: bool, color: Color) -> Mesh:
	var tool := pen(color)
	var at := func(p: Vector2, side: float, z: float) -> Vector3: return Vector3(p.x * side, p.y, z)
	var front := -car / 2
	var nose := 0.9 if head else 0.0
	var cuts: Array[float] = [front + nose]
	for door in doors:
		cuts.append(door - DOOR_HALF)
		cuts.append(door + DOOR_HALF)
	cuts.append(car / 2)
	for c in cuts.size() - 1:
		for side: float in [-1.0, 1.0]:
			for k in PROFILE.size() - 1:
				if c % 2 == 1 and k >= 1 and k <= 3:
					continue  # baie de porte
				var material: String = ["sombre", "caisse", "caisse", "bande", "toit", "toit"][k]
				var a := cuts[c]
				var b := cuts[c + 1]
				if k == GLASS and b - a > 0.8:
					for edge: Array in [[a, a + 0.2], [b - 0.2, b]]:
						tool.quad("caisse", at.call(PROFILE[k], side, edge[0]), at.call(PROFILE[k], side, edge[1]),
							at.call(PROFILE[k + 1], side, edge[1]), at.call(PROFILE[k + 1], side, edge[0]))
					a += 0.2
					b -= 0.2
					material = "vitre"
				tool.quad(material, at.call(PROFILE[k], side, a), at.call(PROFILE[k], side, b), at.call(PROFILE[k + 1], side, b), at.call(PROFILE[k + 1], side, a))
	if head:
		# Nez incliné : le pare-brise recule en montant
		var tip := func(p: Vector2, side: float) -> Vector3:
			return Vector3(p.x * 0.86 * side, p.y, front + 0.28 * maxf(p.y - 1.2, 0.0))
		for k in PROFILE.size() - 1:
			var p := PROFILE[k]
			var q := PROFILE[k + 1]
			var material: String = ["sombre", "caisse", "vitre", "bande", "toit", "toit"][k]
			for side: float in [-1.0, 1.0]:
				tool.quad("caisse" if k == GLASS else material, tip.call(p, side), at.call(p, side, front + nose), at.call(q, side, front + nose), tip.call(q, side))
			tool.quad(material, tip.call(p, -1.0), tip.call(p, 1.0), tip.call(q, 1.0), tip.call(q, -1.0))
		for side: float in [-1.0, 1.0]:
			tool.box("phare", Vector3(side * 0.85, 1.0, front - 0.01), Vector3.RIGHT * 0.16, Vector3.UP * 0.06, Vector3.BACK * 0.03)
			tool.box("feu", Vector3(side * 0.85, 0.82, front - 0.01), Vector3.RIGHT * 0.12, Vector3.UP * 0.03, Vector3.BACK * 0.03)
	for end: float in ([1.0] if head else [-1.0, 1.0]):
		for side: float in [-1.0, 1.0]:
			for k in PROFILE.size() - 1:
				var p := PROFILE[k] * Vector2(0.88, 0.96)
				var q := PROFILE[k + 1] * Vector2(0.88, 0.96)
				var far := end * (car / 2 + GAP / 2 + 0.06)
				tool.quad("sombre", at.call(p, side, end * car / 2), at.call(p, side, far), at.call(q, side, far), at.call(q, side, end * car / 2))
	# Châssis et pneus ou roues
	tool.box("sombre", Vector3(0, 0.45, 0), Vector3.RIGHT * 1.1, Vector3.UP * 0.12, Vector3.BACK * (car / 2 - 0.5))
	for bogie: float in [-car * 0.34, car * 0.34]:
		for z: float in [-0.9, 0.9]:
			for side: float in [-1.0, 1.0]:
				Train.wheel(tool, Vector3(side * 0.72, 0.29, bogie + z))
	furnish(tool, front + (nose + 0.9 if head else -GAP / 2), head)
	return Train.finish(tool)


func furnish(tool: Track, from: float, head: bool) -> void:
	var to := car / 2 + GAP / 2
	var middle := (from + to) / 2
	var reach := Vector3.BACK * (to - from) / 2
	tool.box("sol", Vector3(0, FLOOR - 0.03, middle), Vector3.RIGHT * 1.36, Vector3.UP * 0.03, reach)
	tool.box("paroi", Vector3(0, 3.02, middle), Vector3.RIGHT * 1.25, Vector3.UP * 0.02, reach)
	for side: float in [-1.0, 1.0]:
		tool.box("plafonnier", Vector3(side * 0.7, 2.99, middle), Vector3.RIGHT * 0.07, Vector3.UP * 0.015, reach * 0.94)
		tool.box("barre", Vector3(side * 0.55, 2.75, middle), Vector3.RIGHT * 0.016, Vector3.UP * 0.016, reach * 0.94)
		for door in doors:
			for edge: float in [-1.0, 1.0]:
				tool.box("barre", Vector3(side * 1.05, 1.98, door + edge * (DOOR_HALF + 0.1)), Vector3.RIGHT * 0.018, Vector3.UP * 0.98, Vector3.BACK * 0.018)
		# Banquettes le long des parois, entre les portes
		var spans: Array[float] = [from + 0.2]
		for door in doors:
			spans.append(door - DOOR_HALF - 0.25)
			spans.append(door + DOOR_HALF + 0.25)
		spans.append(to - 0.5)
		for k in range(0, spans.size(), 2):
			var long := (spans[k + 1] - spans[k]) / 2
			if long < 0.4:
				continue
			var z := (spans[k + 1] + spans[k]) / 2
			tool.box("siege", Vector3(side * 1.13, FLOOR + 0.44, z), Vector3.RIGHT * 0.22, Vector3.UP * 0.05, Vector3.BACK * long)
			tool.box("siege", Vector3(side * 1.34, FLOOR + 0.64, z), Vector3.RIGHT * 0.03, Vector3.UP * 0.16, Vector3.BACK * long)
			tool.box("sombre", Vector3(side * 1.2, FLOOR + 0.2, z), Vector3.RIGHT * 0.1, Vector3.UP * 0.2, Vector3.BACK * long * 0.95)
	if head:
		tool.box("paroi", Vector3(0, 2.0, from), Vector3.RIGHT * 1.3, Vector3.UP, Vector3.BACK * 0.02)


func build_leaf(color: Color) -> Mesh:
	var tool := pen(color)
	var w := DOOR_HALF / 2 - 0.01
	var lean := func(y: float) -> float: return 0.0 if y < 1.75 else -(y - 1.75) * 0.05
	for part: Array in [["bande", FLOOR - 0.1, 1.7, w], ["vitre", 1.7, 2.65, w - 0.06], ["bande", 2.65, DOOR_TOP, w]]:
		tool.quad(part[0], Vector3(lean.call(part[1]), part[1], -part[3]), Vector3(lean.call(part[1]), part[1], part[3]),
			Vector3(lean.call(part[2]), part[2], part[3]), Vector3(lean.call(part[2]), part[2], -part[3]))
	for side: float in [-1.0, 1.0]:
		tool.box("bande", Vector3(-0.025, 2.17, side * (w - 0.03)), Vector3.RIGHT * 0.012, Vector3(-0.024, 0.48, 0), Vector3.BACK * 0.03)
	return Train.finish(tool)
