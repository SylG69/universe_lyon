class_name MetroLine
extends Track
## Une ligne de métro ou de funiculaire : tunnel à deux voies, stations et passages.
## Repère d'une station : u le long de la ligne, x vers la droite, y au-dessus du rail.
## Voie 0 : à droite, sens du tracé. Voie 1 : à gauche.

const DAY := 86400.0
const LAYER := 2  # collisions du sous-sol, à part : des fondations de la maquette descendent dans les stations
const WAY := 1.7  # m entre l'axe du tunnel et celui d'une voie
const EDGE := 3.2  # bord du quai
const WALL := 7.2
const MARGIN := 2.2  # de l'axe d'une voie à la paroi du tunnel
const CENTRAL_WAY := 5.0  # écart des voies autour d'un quai central
const CENTRAL_EDGE := 3.5
const SPREADING := 60.0  # m pour écarter les voies avant un quai central
const CENTRAL_STAIR := 1.2  # demi-largeur de l'escalier d'un quai central
const PLATFORM := 1.1  # au niveau du plancher des rames
const CEILING := 4.3
const HALL := 4.6  # sol de la mezzanine, où arrivent les ascenseurs
const HALL_TOP := 7.4
const HALL_HALF := 8.0
const STAIR_INNER := 5.4
const STAIR_END := 14.6  # pied de l'escalier
const STAIR_TOP_END := 13.6  # fin du plafond incliné au-dessus de l'escalier
const DOOR_SPOTS: Array[Vector2] = [Vector2(5, 1), Vector2(5, -1), Vector2(0, 1), Vector2(0, -1), Vector2(-5, 1), Vector2(-5, -1)]

var line_name: String
var info: Dictionary
var color: Color
var stations: Array = []
var half: float  # demi-longueur des quais
var platform_lights: Array[OmniLight3D] = []


func setup_line(name_: String, data: Dictionary, city: City, shared: Dictionary) -> void:
	line_name = name_
	info = data
	color = Color.html(data.couleur)
	stations = data.stations
	half = data.quai
	step = data.pas
	materials = shared.merged({"ligne": Track.flat_material(color, 0.5)})
	for p: Array in data.points:
		mains.append(city.to_local_position(p[0], p[1], p[2]))
		offsets.append(WAY)
	for i in mains.size():
		var along := mains[mini(i + 1, mains.size() - 1)] - mains[maxi(i - 1, 0)]
		sides.append(Vector3(-along.z, 0, along.x).normalized())
	length = (mains.size() - 1) * step
	for i in stations.size():
		if is_central(i):
			for k in mains.size():
				var far := (absf(k * step - stations[i].s) - half - step) / SPREADING
				offsets[k] = maxf(offsets[k], lerpf(CENTRAL_WAY, WAY, smoothstep(0.0, 1.0, far)))
	build_tunnel()
	for i in stations.size():
		build_station(i, city)


## Contrairement au train, les deux voies sont de part et d'autre de la courbe.
func corner(i: int, way: int) -> Vector3:
	return mains[i] + sides[i] * (offsets[i] if way == 0 else -offsets[i])


func is_central(station: int) -> bool:
	return stations[station].get("central", false)


## Où se tenir sur le quai de cette voie, en x.
func stand(station: int, way: int) -> float:
	return (2.6 if is_central(station) else 4.2) * (1.0 if way == 0 else -1.0)


## De l'axe du tunnel à sa paroi.
func tunnel_half(s: float) -> float:
	return point(s, 0).distance_to(point(s, 1)) / 2 + MARGIN


func center(s: float) -> Vector3:
	return (point(s, 0) + point(s, 1)) / 2


func spot(station: int, u: float, x: float, y: float) -> Vector3:
	var s: float = stations[station].s + u
	return center(s) + right(stations[station].s) * x + Vector3.UP * y


## Coordonnées (u, x, y) d'un point dans le repère d'une station.
func local(station: int, place: Vector3) -> Vector3:
	var s: float = stations[station].s
	var d := place - center(s)
	var side := right(s)
	return Vector3(d.dot(Vector3.UP.cross(side)), d.dot(side), d.y)


## Rang de la station qui contient ce point, -1 sinon.
func station_at(place: Vector3) -> int:
	for i in stations.size():
		var p := local(i, place)
		if absf(p.x) < half + 1 and absf(p.y) < WALL + 0.5 and p.z > -1.0 and p.z < HALL_TOP:
			return i
	return -1


# ---------------------------------------------------------------- Passages
# Un passage est désigné par Vector2i(mission, rang du départ).

func moment(run: Vector2i, time: float) -> float:
	return fposmod(time - info.missions[run.x].departs[run.y] + DAY / 2, DAY) - DAY / 2


## Passages dont la rame est peut-être en ligne.
func active(time: float) -> Array[Vector2i]:
	var found: Array[Vector2i] = []
	for m in info.missions.size():
		var mission: Dictionary = info.missions[m]
		var departures: Array = mission.departs
		for now: float in [time, time + DAY]:
			var k := departures.bsearch(now - mission.arrets[-1][2] - 60.0)
			while k < departures.size() and departures[k] <= now - mission.arrets[0][1] + 60.0:
				found.append(Vector2i(m, k))
				k += 1
	return found


static func travelled(d: float, duration: float, t: float, a: float) -> float:
	var speed := (a * duration - sqrt(maxf(a * a * duration * duration - 4 * a * d, 0.0))) / 2
	var ramp := speed / a
	if t < ramp:
		return a * t * t / 2
	if t > duration - ramp:
		return d - a * (duration - t) * (duration - t) / 2
	return speed * (t - ramp / 2)


## Distance parcourue t secondes après un départ, sans dépasser la vitesse de la ligne.
func run_up(t: float) -> float:
	var ramp: float = info.vitesse / info.acceleration
	return info.acceleration * t * t / 2 if t < ramp else info.vitesse * (t - ramp / 2)


## {s, stop} : stop est le rang de l'arrêt si la rame est à quai, sinon -1. Vide hors de la ligne.
func locate(run: Vector2i, time: float) -> Dictionary:
	var mission: Dictionary = info.missions[run.x]
	var stops: Array = mission.arrets
	var t := moment(run, time)
	var a: float = info.acceleration
	var direction: float = mission.sens
	var place := NAN
	if t < stops[0][1]:
		place = stations[stops[0][0]].s - direction * run_up(stops[0][1] - t)
	elif t > stops[-1][2]:
		place = stations[stops[-1][0]].s + direction * run_up(t - stops[-1][2])
	else:
		for i in stops.size():
			var s: float = stations[stops[i][0]].s
			if t <= stops[i][2]:
				return {"s": s, "stop": i}
			if t < stops[i + 1][1]:
				var d: float = stations[stops[i + 1][0]].s - s
				return {"s": s + direction * travelled(absf(d), stops[i + 1][1] - stops[i][2], t - stops[i][2], a), "stop": -1}
	var margin := half - 2.0
	if is_funicular() or place < margin or place > length - margin:
		return {}
	return {"s": place, "stop": -1}


func is_funicular() -> bool:
	return info.type == "funiculaire"


## Prochains passages où l'on peut monter : [secondes avant l'arrivée, passage, rang de l'arrêt].
func next_departures(station: int, way: int, time: float) -> Array:
	var found := []
	for m in info.missions.size():
		var mission: Dictionary = info.missions[m]
		if way >= 0 and int(mission.voie) != way:
			continue
		for i in mission.arrets.size() - 1:
			if int(mission.arrets[i][0]) != station:
				continue
			var departures: Array = mission.departs
			var wanted := fposmod(time - mission.arrets[i][2], DAY)
			var first := departures.bsearch(wanted)
			for n in mini(2, departures.size()):
				var k := (first + n) % departures.size()
				var wait := fposmod(departures[k] + mission.arrets[i][2] - time, DAY)
				found.append([maxf(wait - (mission.arrets[i][2] - mission.arrets[i][1]), 0.0), Vector2i(m, k), i])
	found.sort_custom(func(p: Array, q: Array) -> bool: return p[0] < q[0])
	return found


# ---------------------------------------------------------------- Dessin

func build_tunnel() -> void:
	# Points du profil : (écart à la paroi, hauteur), à gauche puis à droite
	const SHAPE: Array[Vector3] = [Vector3(-1, 0, -0.3), Vector3(-1, 0, 3.3), Vector3(-1, 1, CEILING), Vector3(1, 1, CEILING),
		Vector3(1, 0, 3.3), Vector3(1, 0, -0.3)]
	const BED: Array[Vector3] = [Vector3(-1, 0, -0.2), Vector3(1, 0, -0.2)]
	var ring := func(s: float, shape: Array) -> Array:
		var origin := center(s)
		var wide := tunnel_half(s)
		return shape.map(func(p: Vector3) -> Vector3: return origin + right(s) * p.x * (wide - p.y) + Vector3.UP * p.z)
	var in_station := func(s: float) -> bool:
		return stations.any(func(station: Dictionary) -> bool: return absf(s - station.s) < half - 0.01)
	var cuts: Array[float] = []
	for i in mains.size():
		cuts.append(i * step)
	for station: Dictionary in stations:
		cuts.append(station.s - half)
		cuts.append(station.s + half)
	cuts.sort()
	for k in cuts.size() - 1:
		var a := cuts[k]
		var b := minf(cuts[k + 1], length - 0.01)
		if b - a < 0.05:
			continue
		loft("lit", ring.call(a, BED), ring.call(b, BED))
		if not in_station.call((a + b) / 2):
			loft("tunnel", ring.call(a, SHAPE), ring.call(b, SHAPE))
			if k % 4 == 0:
				for side: float in [-1.0, 1.0]:
					box("lampe", center(a) + right(a) * side * (tunnel_half(a) - 0.05) + Vector3.UP * 2.6, right(a) * 0.04, Vector3.UP * 0.08,
						Vector3.UP.cross(right(a)) * 0.35)
		for way in 2:
			var p := point(a, way)
			var q := point(b, way)
			for rail: float in [-0.72, 0.72]:
				box("rail", (p + q) / 2 + right(a) * rail + Vector3.DOWN * 0.08, right(a) * 0.05, Vector3.UP * 0.08, (q - p) / 2)
		if k % 60 == 59:
			flush(400.0)
	for end: float in [0.0, length - 0.01]:
		var shape: Array = ring.call(end, SHAPE)
		quad("noir", shape[0], shape[1], shape[4], shape[5])
		quad("noir", shape[1], shape[2], shape[3], shape[4])
	flush(400.0)


## Face plane dans le repère de la station : quatre coins (u, x, y).
func face(station: int, material: String, corners: Array[Vector3]) -> void:
	var p := corners.map(func(c: Vector3) -> Vector3: return spot(station, c.x, c.y, c.z))
	quad(material, p[0], p[1], p[2], p[3])


## Rectangle dans le plan x = constante, ou y = constante si flat.
func wall(station: int, material: String, u0: float, u1: float, x: float, low: float, high: float) -> void:
	face(station, material, [Vector3(u0, x, low), Vector3(u1, x, low), Vector3(u1, x, high), Vector3(u0, x, high)])


func slab(station: int, material: String, u0: float, u1: float, x0: float, x1: float, y: float) -> void:
	face(station, material, [Vector3(u0, x0, y), Vector3(u1, x0, y), Vector3(u1, x1, y), Vector3(u0, x1, y)])


func across(station: int, material: String, u: float, x0: float, x1: float, low: float, high: float) -> void:
	face(station, material, [Vector3(u, x0, low), Vector3(u, x1, low), Vector3(u, x1, high), Vector3(u, x0, high)])


## Quais latéraux : deux escaliers le long des murs. Quai central : un seul au milieu, dessiné en deux moitiés.
func build_station(index: int, city: City) -> void:
	var central := is_central(index)
	var edge := CENTRAL_EDGE if central else EDGE
	var back := 0.0 if central else WALL
	var band := edge + (-0.45 if central else 0.45)
	var stair: Array[float] = stair_span(index)
	var partition := stair[1] if central else stair[0]
	var rest: Array[float] = [0.0, stair[0]]
	if central:
		rest = [stair[1], WALL]
	for side: float in [-1.0, 1.0]:
		var x := func(value: float) -> float: return value * side
		# Quai
		slab(index, "bande", -half, half, x.call(edge), x.call(band), PLATFORM)
		slab(index, "quai", -half, half, x.call(band), x.call(back), PLATFORM)
		wall(index, "beton", -half, half, x.call(edge), -0.3, PLATFORM)
		wall(index, "mur", -half, half, x.call(WALL), -0.3 if central else PLATFORM, CEILING)
		wall(index, "ligne", -half, half, x.call(WALL - 0.02), 2.75, 2.95)
		for end: float in [-half, half]:
			across(index, "mur", end, x.call(edge), x.call(back), -0.3, CEILING)
			if central:  # angle laissé par la voûte du tunnel
				face(index, "mur", [Vector3(end, x.call(WALL), 3.3), Vector3(end, x.call(WALL), CEILING),
					Vector3(end, x.call(WALL - 1), CEILING), Vector3(end, x.call(WALL - 1), CEILING)])
		# Plafond des quais, ouvert au-dessus de l'escalier
		slab(index, "plafond", -half, HALL_HALF, 0.0, x.call(WALL), CEILING)
		slab(index, "plafond", HALL_HALF, half, x.call(rest[0]), x.call(rest[1]), CEILING)
		slab(index, "plafond", STAIR_TOP_END, half, x.call(stair[0]), x.call(stair[1]), CEILING)
		# Volume de l'escalier
		face(index, "plafond", [Vector3(HALL_HALF, x.call(stair[0]), 7.35), Vector3(STAIR_TOP_END, x.call(stair[0]), CEILING),
			Vector3(STAIR_TOP_END, x.call(stair[1]), CEILING), Vector3(HALL_HALF, x.call(stair[1]), 7.35)])
		for along: float in ([stair[1]] if central else stair):
			face(index, "mur", [Vector3(HALL_HALF, x.call(along), CEILING), Vector3(STAIR_TOP_END, x.call(along), CEILING),
				Vector3(STAIR_TOP_END, x.call(along), CEILING), Vector3(HALL_HALF, x.call(along), 7.35)])
		wall(index, "mur", HALL_HALF, STAIR_END, x.call(partition), PLATFORM, CEILING)
		across(index, "mur", HALL_HALF, x.call(stair[0]), x.call(stair[1]), PLATFORM, CEILING)
		# Mezzanine
		slab(index, "quai", -HALL_HALF, HALL_HALF, 0.0, x.call(WALL), HALL)
		slab(index, "plafond", -HALL_HALF, HALL_HALF, 0.0, x.call(WALL), HALL_TOP)
		wall(index, "mur", -HALL_HALF, HALL_HALF, x.call(WALL), HALL, HALL_TOP)
		across(index, "mur", -HALL_HALF, 0.0, x.call(WALL), HALL, HALL_TOP)
		across(index, "mur", HALL_HALF, x.call(rest[0]), x.call(rest[1]), HALL, HALL_TOP)
		across(index, "mur", HALL_HALF, x.call(stair[0]), x.call(stair[1]), 7.35, HALL_TOP)
	var shell := flush(250.0)
	city.add_collision(shell)
	shell.get_child(0).collision_layer = LAYER
	for side: float in [-1.0, 1.0]:
		var x := func(value: float) -> float: return value * side
		const STEPS := 22
		for k in STEPS:
			var top := lerpf(HALL, PLATFORM, (k + 1.0) / STEPS)
			var a := lerpf(HALL_HALF, STAIR_END, float(k) / STEPS)
			var b := lerpf(HALL_HALF, STAIR_END, (k + 1.0) / STEPS)
			slab(index, "marche", a, b, x.call(stair[0]), x.call(stair[1]), top)
			across(index, "bande", a, x.call(stair[0]), x.call(stair[1]), top, top + (HALL - PLATFORM) / STEPS)
	furnish(index)
	var node := flush(250.0, self, false)
	node.name = "Mobilier%d" % index
	ramp(index)


## Largeur de l'escalier de chaque côté de l'axe, en x.
func stair_span(index: int) -> Array[float]:
	var span: Array[float] = [0.0, CENTRAL_STAIR]
	if not is_central(index):
		span = [STAIR_INNER, WALL]
	return span


## Sols épais et pentes invisibles le long des escaliers : on y marche sans buter sur chaque marche.
func ramp(index: int) -> void:
	var central := is_central(index)
	var stair := stair_span(index)
	var partition := stair[1] if central else stair[0]
	var platforms_: Array = [[-CENTRAL_EDGE, CENTRAL_EDGE]] if central else [[-WALL, -EDGE], [EDGE, WALL]]
	for span: Array in platforms_:
		solid(index, [Vector2(-half, PLATFORM), Vector2(half, PLATFORM), Vector2(half, -0.5), Vector2(-half, -0.5)], span[0], span[1])
	solid(index, [Vector2(-HALL_HALF, HALL), Vector2(HALL_HALF, HALL), Vector2(HALL_HALF, HALL - 0.28), Vector2(-HALL_HALF, HALL - 0.28)], -WALL, WALL)
	solid(index, [Vector2(-half, -0.2), Vector2(half, -0.2), Vector2(half, -0.8), Vector2(-half, -0.8)], -WALL, WALL)
	for side: float in [-1.0, 1.0]:
		solid(index, [Vector2(HALL_HALF, HALL), Vector2(STAIR_END, PLATFORM), Vector2(HALL_HALF, PLATFORM)], side * stair[0], side * stair[1])
		# Murs lisses, 3 cm devant le dessin : on s'accroche parfois aux arêtes internes d'un maillage
		solid(index, [Vector2(HALL_HALF, PLATFORM), Vector2(STAIR_END, PLATFORM), Vector2(STAIR_END, CEILING), Vector2(HALL_HALF, HALL_TOP)],
			side * (partition - 0.03), side * (partition + 0.03))
		solid(index, [Vector2(-half, -0.5), Vector2(half, -0.5), Vector2(half, HALL_TOP), Vector2(-half, HALL_TOP)],
			side * (WALL - 0.03), side * (WALL + 0.3))


## Volume plein : profil (u, y) étendu de x0 à x1.
func solid(index: int, shape: Array[Vector2], x0: float, x1: float) -> void:
	var points := PackedVector3Array()
	for p in shape:
		points.append(spot(index, p.x, x0, p.y))
		points.append(spot(index, p.x, x1, p.y))
	var hull := ConvexPolygonShape3D.new()
	hull.points = points
	var collision := CollisionShape3D.new()
	collision.shape = hull
	var body := StaticBody3D.new()
	body.collision_layer = LAYER
	body.add_child(collision)
	add_child(body)


func furnish(index: int) -> void:
	var s: float = stations[index].s
	var side_axis := right(s)
	var along := Vector3.UP.cross(side_axis)
	var up := Vector3.UP
	var central := is_central(index)
	var bench_x := 0.3 if central else WALL - 0.35  # dos à dos, ou contre le mur
	for side: float in [-1.0, 1.0]:
		var x := func(value: float) -> float: return value * side
		# Rampes lumineuses, bancs adossés au mur
		var u := -half + 3.0
		while u < half - 2.0:
			if central or u < HALL_HALF - 1 or u > 13.5:
				box("neon", spot(index, u, x.call(2.4 if central else 4.6), CEILING - 0.06), side_axis * 0.09, up * 0.04, along * 1.2)
			u += 3.4
		for bench: float in [-half + 6.0, -4.0]:
			box("bois", spot(index, bench, x.call(bench_x), PLATFORM + 0.45), side_axis * 0.25, up * 0.04, along * 1.1)
			box("acier", spot(index, bench, x.call(bench_x), PLATFORM + 0.2), side_axis * 0.06, up * 0.22, along * 0.9)
		for sign_u: float in [-half + 9.5, 0.5]:
			box("panneau", spot(index, sign_u, x.call(WALL - 0.04), 2.25), side_axis * 0.03, up * 0.3, along * 1.7)
			write(stations[index].nom, spot(index, sign_u, x.call(WALL - 0.08), 2.25), -side_axis * side, 64, 3.1)
		for lamp_u: float in [-half * 0.6, 2.0, half * 0.75]:
			lamp(spot(index, lamp_u, x.call(2.6 if central else 5.0), 3.7), 9.0, 0.7)
	for k in 3:
		for x: float in [-3.2, 3.2]:
			box("neon", spot(index, -5.0 + 5.0 * k, x, HALL_TOP - 0.05), side_axis * 1.1, up * 0.04, along * 0.09)
		lamp(spot(index, -5.0 + 5.0 * k, 0, HALL_TOP - 0.6), 10.0, 0.6)
	# Plaque de la ligne, au-dessus des escaliers ou à côté
	var plate := CENTRAL_STAIR + 1.0 if central else 0.0
	box("ligne", spot(index, HALL_HALF - 0.05, plate, 6.6), side_axis * 0.5, up * 0.45, along * 0.03)
	write(line_name, spot(index, HALL_HALF - 0.1, plate, 6.6), -along, 120, 0.7)


func lamp(place: Vector3, reach: float, energy: float) -> void:
	var light := OmniLight3D.new()
	light.omni_range = reach
	light.light_energy = energy
	light.light_color = Color(1.0, 0.96, 0.9)
	light.distance_fade_enabled = true
	light.distance_fade_begin = 70.0
	light.distance_fade_length = 20.0
	add_child(light)
	light.global_position = place


## Texte tourné vers toward. fit : largeur à ne pas dépasser, en mètres.
func write(text: String, place: Vector3, toward: Vector3, size: int, fit: float, parent: Node3D = self) -> Label3D:
	var label := Label3D.new()
	label.text = text
	label.font_size = size
	label.pixel_size = 0.005
	if fit > 0 and text:
		var wide := ThemeDB.fallback_font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x * label.pixel_size
		label.pixel_size *= minf(1.0, fit / wide)
	label.outline_size = 0
	label.shaded = false
	label.double_sided = false
	label.visibility_range_end = 80.0
	parent.add_child(label)
	label.global_transform = Transform3D(Basis.looking_at(-toward, Vector3.UP), place)
	return label


## Porte d'ascenseur dans la mezzanine, avec sa destination au-dessus.
func build_door(index: int, rank: int, text: String, tint: String) -> void:
	var at := DOOR_SPOTS[rank]
	var side_axis := right(stations[index].s)
	var along := Vector3.UP.cross(side_axis)
	var out := -side_axis * at.y
	var foot := spot(index, at.x, at.y * WALL, HALL)
	box("sombre", foot + out * 0.04 + Vector3.UP * 1.15, along * 0.95, Vector3.UP * 1.15, out * 0.04)
	for leaf: float in [-1.0, 1.0]:
		box("acier", foot + out * 0.09 + along * leaf * 0.41 + Vector3.UP * 1.08, along * 0.4, Vector3.UP * 1.06, out * 0.02)
	box(tint, foot + out * 0.05 + Vector3.UP * 2.5, along * 1.3, Vector3.UP * 0.17, out * 0.03)
	write(text, foot + out * 0.1 + Vector3.UP * 2.5, out, 48, 2.4)
