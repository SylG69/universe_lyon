class_name Train
extends Node3D
## Rame de tram-train de quatre caisses, dessinée par le code : caisses, portes, intérieur, pantographe.
## Dimensions de la famille Citadis Dualis, non confirmées pour les rames de Lyon (docs/FERROVIAIRE.md).
## Repère d'une caisse : avant vers -Z, droite vers +X, zéro sur le dessus du rail.

const CARS := 4
const CAR := 9.9
const GAP := 0.7  # soufflet
const PITCH := CAR + GAP
const HALF := CARS * PITCH / 2
const FLOOR := 0.38
const DOORS: Array[float] = [-2.5, 2.5]  # milieu des portes le long de la caisse
const DOOR_HALF := 0.65
const DOOR_TOP := 2.4
const WALL: Array[Vector2] = [Vector2(1.18, 0.22), Vector2(1.325, 0.42), Vector2(1.325, 0.95), Vector2(1.29, 2.25),
	Vector2(1.27, 2.4), Vector2(1.15, 2.95), Vector2(0.9, 3.25), Vector2(0.5, 3.4), Vector2(0.0, 3.43)]
const GLASS_BAND := 2  # rang dans WALL du tronçon vitré
const NOSE := 1.7

# Couleurs remplacées dans parts(), par livrée ; toutes inventées
const LIVERIES := {
	"train": {},
	"tramway": {"blanc": Color(0.86, 0.83, 0.75), "bleu": Color(0.04, 0.30, 0.25), "siege": Color(0.62, 0.30, 0.08)},
}

static var library := {}  # livrée: {pièce: maillage}
static var painting := "train"  # livrée des maillages en cours de dessin

var cars: Array[Node3D] = []
var leaves := {-1: [], 1: []}  # vantaux par côté de la rame : [nœud, caisse retournée, sens d'ouverture]
var openings := {-1: 0.0, 1: 0.0}
var cabin_lights: Array[OmniLight3D] = []


func _init(livery := "train") -> void:
	if livery not in library:
		painting = livery
		library[livery] = {"tete": build_car(true), "milieu": build_car(false), "porte": build_leaf(),
			"tete_interieur": build_inside(true), "milieu_interieur": build_inside(false)}
		painting = "train"
	var meshes: Dictionary = library[livery]
	for i in CARS:
		var car := Node3D.new()
		add_child(car)
		cars.append(car)
		var tail := i == CARS - 1
		var holder := Node3D.new()
		if tail:
			holder.rotation.y = PI  # même caisse de tête, retournée
		car.add_child(holder)
		var end := i == 0 or tail
		add_part(holder, meshes.tete if end else meshes.milieu, 0.0)
		add_part(holder, meshes.tete_interieur if end else meshes.milieu_interieur, 180.0)
		for side: int in [-1, 1]:
			for door in DOORS:
				for way: float in [-1.0, 1.0]:
					var leaf := add_part(holder, meshes.porte, 250.0)
					leaf.position = Vector3(side * 1.33, 0, door + way * DOOR_HALF / 2)
					leaf.scale.x = side
					leaves[side * (-1 if tail else 1)].append([leaf, way, leaf.position.z])
		var lamp := OmniLight3D.new()
		lamp.position.y = 2.7
		lamp.omni_range = 7.0
		lamp.light_energy = 0.8
		lamp.light_color = Color(1.0, 0.96, 0.88)
		lamp.visible = false
		car.add_child(lamp)
		cabin_lights.append(lamp)


func add_part(parent: Node3D, mesh: Mesh, visible_range: float) -> MeshInstance3D:
	var node := MeshInstance3D.new()
	node.mesh = mesh
	if visible_range > 0:
		node.visibility_range_end = visible_range
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(node)
	return node


func light(on: bool) -> void:
	for lamp in cabin_lights:
		lamp.visible = on


## Place chaque caisse sur la courbe. direction : 1 vers Fleurieux, -1 vers Saint-Paul.
func place_on(track: Track, s: float, way: int, direction: int) -> void:
	for i in CARS:
		var center := s + direction * (HALF - PITCH * (i + 0.5))
		var front := on_rail(track, center + direction * CAR * 0.36, way)
		var back := on_rail(track, center - direction * CAR * 0.36, way)
		cars[i].global_transform = Transform3D(Basis.looking_at(front - back, Vector3.UP), (front + back) / 2)


## La rame peut dépasser le début de la voie : on prolonge alors en ligne droite.
func on_rail(track: Track, s: float, way: int) -> Vector3:
	var inner := clampf(s, 0.0, track.length)
	if s == inner:
		return track.point(s, way)
	var toward := track.point(absf(inner - 10.0), way) - track.point(inner, way)
	return track.point(inner, way) - toward / 10.0 * absf(s - inner)


func set_doors(side: int, opening: float) -> void:
	if openings[side] == opening:
		return
	openings[side] = opening
	for leaf: Array in leaves[side]:
		leaf[0].position.z = leaf[2] + leaf[1] * opening * 0.62
		leaf[0].position.x = signf(leaf[0].position.x) * (1.33 + 0.05 * minf(opening * 6.0, 1.0))


## Point de la rame : u le long de la rame (0 au milieu, positif vers l'avant), v vers la droite.
func place_inside(u: float, v: float) -> Transform3D:
	var i := clampi(int((HALF - u) / PITCH), 0, CARS - 1)
	var z := PITCH * (0.5 + i) - HALF + u  # position dans la caisse, positive vers l'avant
	return cars[i].global_transform * Transform3D(Basis(), Vector3(v, FLOOR + 0.01, -z))


## Distances le long de la rame des portes, de l'avant vers l'arrière.
static func door_positions() -> Array[float]:
	var found: Array[float] = []
	for i in CARS:
		for door in DOORS:
			found.append(HALF - PITCH * (i + 0.5) - door)
	return found


# ---------------------------------------------------------------- Maillages

static func paint(color: Color, roughness := 0.4, metallic := 0.0) -> StandardMaterial3D:
	return Track.flat_material(color, roughness, metallic)


static func parts() -> Dictionary:
	var glass := paint(Color(0.10, 0.14, 0.16, 0.42), 0.05, 0.3)
	glass.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	var found := {
		"blanc": paint(Color(0.82, 0.83, 0.84)), "bleu": paint(Color(0.03, 0.16, 0.42)),
		"sombre": paint(Color(0.07, 0.075, 0.08), 0.6), "toit": paint(Color(0.45, 0.46, 0.48), 0.7),
		"vitre": glass, "phare": Track.light_material(Color(1.0, 0.97, 0.9), 3.0),
		"feu": Track.light_material(Color(0.9, 0.05, 0.03), 1.5),
		"sol": paint(Color(0.22, 0.23, 0.25), 0.9), "paroi": paint(Color(0.74, 0.74, 0.72), 0.8),
		"siege": paint(Color(0.10, 0.22, 0.42), 0.9), "barre": paint(Color(0.85, 0.62, 0.08), 0.4),
		"plafonnier": Track.light_material(Color(1.0, 0.97, 0.9), 1.6),
	}
	for part: String in LIVERIES[painting]:
		found[part].albedo_color = LIVERIES[painting][part]
	return found


## Outil de dessin emprunté à Track, avec les matériaux de la rame.
static func pen() -> Track:
	var tool := Track.new()
	tool.materials = parts()
	return tool


static func finish(tool: Track) -> Mesh:
	var holder := Node3D.new()
	var mesh := tool.flush(0.0, holder).mesh
	holder.free()
	tool.free()
	return mesh


## Profil de la paroi à la position z. Près du nez, il se resserre et le pare-brise s'incline.
static func ring(z: float, head: bool) -> Array[Vector2]:
	var d := z + CAR / 2  # distance au bout avant
	if not head or d >= NOSE:
		return WALL
	var t := d / NOSE
	var width := lerpf(0.62, 1.0, sqrt(sin(t * PI / 2)))
	var top := lerpf(1.25, 3.43, pow(t, 0.75))
	var shape: Array[Vector2] = []
	for p in WALL:
		shape.append(Vector2(p.x * width, minf(p.y, top)))
	return shape


static func at(p: Vector2, side: float, z: float) -> Vector3:
	return Vector3(p.x * side, p.y, z)


static func build_car(head: bool) -> Mesh:
	var tool := pen()
	var cuts: Array[float] = [-CAR / 2]
	if head:
		for d: float in [0.15, 0.4, 0.8, 1.2, NOSE]:
			cuts.append(-CAR / 2 + d)
	for door in DOORS:
		if door - DOOR_HALF > cuts[-1] + 0.05:
			cuts.append(door - DOOR_HALF)
		cuts.append(door + DOOR_HALF)
	cuts.append(CAR / 2)
	for c in cuts.size() - 1:
		var a := cuts[c]
		var b := cuts[c + 1]
		var doorway := DOORS.any(func(door: float) -> bool: return absf((a + b) / 2 - door) < 0.1)
		var ra := ring(a, head)
		var rb := ring(b, head)
		var nose := head and b <= -CAR / 2 + NOSE + 0.01
		for side: float in [-1.0, 1.0]:
			for k in WALL.size() - 1:
				if doorway and k >= 1 and k <= 3:
					continue
				var material := "blanc"
				if k >= 5:
					material = "toit"
				elif k == GLASS_BAND and b - a > 0.3 and not (nose and b < -CAR / 2 + 1.0):
					material = "vitre"
				elif nose and k >= GLASS_BAND:
					material = "sombre"
				elif k == 0 or k == 1:
					material = "bleu" if k == 1 else "sombre"
				tool.quad(material, at(ra[k], side, a), at(rb[k], side, b), at(rb[k + 1], side, b), at(ra[k + 1], side, a))
	if head:
		# Face avant, sous le pare-brise
		var front := ring(-CAR / 2, true)
		for k in WALL.size() - 1:
			tool.quad("blanc" if k < 2 else "sombre", at(front[k], -1, -CAR / 2), at(front[k], 1, -CAR / 2),
				at(front[k + 1], 1, -CAR / 2), at(front[k + 1], -1, -CAR / 2))
		for side: float in [-1.0, 1.0]:
			tool.box("phare", Vector3(side * 0.55, 0.78, -CAR / 2 - 0.01), Vector3.RIGHT * 0.13, Vector3.UP * 0.05, Vector3.BACK * 0.03)
			tool.box("feu", Vector3(side * 0.55, 0.64, -CAR / 2 - 0.01), Vector3.RIGHT * 0.10, Vector3.UP * 0.03, Vector3.BACK * 0.03)
		pantograph(tool)
	# Soufflets : demi-longueur à chaque bout relié à une autre caisse
	for end: float in ([1.0] if head else [-1.0, 1.0]):
		for side: float in [-1.0, 1.0]:
			for k in WALL.size() - 1:
				var p := WALL[k] * Vector2(0.9, 0.96)
				var q := WALL[k + 1] * Vector2(0.9, 0.96)
				tool.quad("sombre", at(p, side, end * CAR / 2), at(p, side, end * (CAR / 2 + GAP / 2 + 0.05)),
					at(q, side, end * (CAR / 2 + GAP / 2 + 0.05)), at(q, side, end * CAR / 2))
	# Coffres de toit et bogie
	tool.box("toit", Vector3(0, 3.5, 1.2), Vector3.RIGHT * 0.75, Vector3.UP * 0.13, Vector3.BACK * 2.2)
	tool.box("sombre", Vector3(0, 0.3, 0), Vector3.RIGHT * 1.1, Vector3.UP * 0.06, Vector3.BACK * (CAR / 2 - 0.4))
	for z: float in [-0.9, 0.9]:
		for side: float in [-1.0, 1.0]:
			wheel(tool, Vector3(side * 0.72, 0.29, z))
	tool.box("sombre", Vector3(0, 0.26, 0), Vector3.RIGHT * 1.0, Vector3.UP * 0.12, Vector3.BACK * 1.3)
	return finish(tool)


static func wheel(tool: Track, center: Vector3) -> void:
	for i in 14:
		var a := TAU * i / 14
		var b := TAU * (i + 1) / 14
		var p := center + Vector3(0, sin(a), cos(a)) * 0.29
		var q := center + Vector3(0, sin(b), cos(b)) * 0.29
		for x: float in [-0.06, 0.06]:
			tool.quad("sombre", center + Vector3.RIGHT * x, p + Vector3.RIGHT * x, q + Vector3.RIGHT * x, q + Vector3.RIGHT * x)
		tool.quad("sombre", p + Vector3.LEFT * 0.06, q + Vector3.LEFT * 0.06, q + Vector3.RIGHT * 0.06, p + Vector3.RIGHT * 0.06)


static func pantograph(tool: Track) -> void:
	var base := Vector3(0, 3.6, 3.2)
	var elbow := Vector3(0, 4.6, 4.3)
	var top := Vector3(0, Track.WIRE - 0.04, 3.3)
	for pair: Array in [[base, elbow], [elbow, top]]:
		var along: Vector3 = (pair[1] - pair[0]) / 2
		tool.box("sombre", (pair[0] + pair[1]) / 2, Vector3.RIGHT * 0.05, along.cross(Vector3.RIGHT).normalized() * 0.04, along)
	tool.box("sombre", top, Vector3.RIGHT * 0.8, Vector3.UP * 0.025, Vector3.BACK * 0.15)


## Vantail vu de la droite ; retourné par son échelle pour la gauche.
static func build_leaf() -> Mesh:
	var tool := pen()
	var half := DOOR_HALF / 2 - 0.01
	var bottom := FLOOR + 0.03
	var lean := func(y: float) -> float: return 0.0 if y < 0.95 else -(y - 0.95) * 0.035
	for part: Array in [["bleu", bottom, 0.9, half], ["vitre", 0.9, 2.1, half - 0.07], ["bleu", 2.1, DOOR_TOP, half]]:
		var low: float = part[1]
		var high: float = part[2]
		var w: float = part[3]
		tool.quad(part[0], Vector3(lean.call(low), low, -w), Vector3(lean.call(low), low, w),
			Vector3(lean.call(high), high, w), Vector3(lean.call(high), high, -w))
	for side: float in [-1.0, 1.0]:
		tool.box("bleu", Vector3(-0.02, 1.5, side * (half - 0.035)), Vector3.RIGHT * 0.015, Vector3(-0.02, 0.6, 0), Vector3.BACK * 0.035)
	return finish(tool)


static func build_inside(head: bool) -> Mesh:
	var tool := pen()
	var front := -CAR / 2 + (NOSE if head else -GAP / 2)
	var back := CAR / 2 + GAP / 2
	tool.box("sol", Vector3(0, FLOOR - 0.03, (front + back) / 2), Vector3.RIGHT * 1.2, Vector3.UP * 0.03, Vector3.BACK * (back - front) / 2)
	tool.box("paroi", Vector3(0, 2.72, (front + back) / 2), Vector3.RIGHT * 1.1, Vector3.UP * 0.02, Vector3.BACK * (back - front) / 2)
	for side: float in [-1.0, 1.0]:
		tool.box("plafonnier", Vector3(side * 0.55, 2.69, (front + back) / 2), Vector3.RIGHT * 0.06, Vector3.UP * 0.015, Vector3.BACK * (back - front - 0.8) / 2)
		for door in DOORS:
			for edge: float in [-1.0, 1.0]:
				tool.box("barre", Vector3(side * 0.95, 1.54, door + edge * (DOOR_HALF + 0.08)), Vector3.RIGHT * 0.018, Vector3.UP * 1.16, Vector3.BACK * 0.018)
		# Sièges vers l'avant, deux rangs au centre et un à chaque bout, sauf dans la cabine
		for z: float in [-4.2, -0.9, 0.2, 1.3, 4.2]:
			if head and z < -2.5:
				continue
			for x: float in [0.62, 1.04]:
				tool.box("siege", Vector3(side * x, FLOOR + 0.42, z), Vector3.RIGHT * 0.19, Vector3.UP * 0.05, Vector3.BACK * 0.21)
				tool.box("siege", Vector3(side * x, FLOOR + 0.80, z + 0.23), Vector3.RIGHT * 0.19, Vector3(0, 0.36, 0.05), Vector3.BACK * 0.035)
				tool.box("sombre", Vector3(side * x, FLOOR + 0.2, z), Vector3.RIGHT * 0.05, Vector3.UP * 0.2, Vector3.BACK * 0.1)
	if head:
		# Cloison vitrée de la cabine
		tool.box("paroi", Vector3(0, 0.9, front), Vector3.RIGHT * 1.15, Vector3.UP * 0.5, Vector3.BACK * 0.02)
		tool.box("vitre", Vector3(0, 2.05, front), Vector3.RIGHT * 1.1, Vector3.UP * 0.65, Vector3.BACK * 0.01)
	return finish(tool)
