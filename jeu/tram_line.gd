class_name TramLine
extends MetroLine
## Une ligne de tramway : plateforme, rails, fil et arrêts dans la rue. Horaires et passages : ceux de MetroLine.
## Les deux voies sont de part et d'autre de l'axe, à un écart variable. Voie 0 : à droite, sens du tracé.

const SLAB_SIDE := 1.5  # plateforme au-delà de l'axe d'une voie
const TRACK_HALF := 1.4  # de l'axe d'une voie au bord du quai
const TOP := 0.30  # quai au-dessus du rail
const RAMP := 4.0  # pente à chaque bout du quai
const POLE_EVERY := 14  # points entre deux poteaux
const PIER_EVERY := 16
const TRAM_CHUNK := 40

var spans: Array = []  # [début, fin] des ponts
var screens: Array = []  # [rang d'arrêt, voie, Label3D]


func setup_line(name_: String, data: Dictionary, city: City, _shared: Dictionary) -> void:
	line_name = name_
	info = data
	color = Color.html(data.couleur)
	stations = data.stations
	half = data.quai
	step = data.pas
	spans = data.ponts
	for p: Array in data.points:
		mains.append(city.to_local_position(p[0], p[1], p[2]))
		offsets.append(p[3])
	for i in mains.size():
		var along := mains[mini(i + 1, mains.size() - 1)] - mains[maxi(i - 1, 0)]
		sides.append(Vector3(-along.z, 0, along.x).normalized())
	length = (mains.size() - 1) * step
	materials.merge({
		"ligne": flat_material(color, 0.5), "dalle": flat_material(Color(0.46, 0.44, 0.41)),
		"quai": flat_material(Color(0.40, 0.40, 0.40)), "bande": flat_material(Color(0.86, 0.84, 0.78)),
		"panneau": flat_material(Color(0.05, 0.07, 0.14), 0.5), "ecran": flat_material(Color(0.02, 0.02, 0.02), 0.4),
		"bois": flat_material(Color(0.45, 0.28, 0.15), 0.7), "verre": Train.paint(Color(0.45, 0.60, 0.65, 0.35), 0.05),
	})
	materials.verre.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	for rough: String in ["dalle", "quai", "beton"]:
		roughen(materials[rough], city, 1.0)
	for first in range(0, mains.size() - 1, TRAM_CHUNK):
		build_street(first, mini(first + TRAM_CHUNK, mains.size() - 1), city)
	for i in stations.size():
		for way in 2:
			build_stop(i, way, city)


func on_bridge(i: int) -> bool:
	return inside(i * step, spans)


func near_stop(i: int) -> bool:
	return stations.any(func(station: Dictionary) -> bool: return absf(station.s - i * step) < half + RAMP)


func build_street(first: int, last: int, city: City) -> void:
	for i in range(first, last):
		var bridge := on_bridge(i) and on_bridge(i + 1)
		var depth := 1.4 if bridge else 0.5
		var shape := func(j: int) -> Array:
			var wide := offsets[j] + SLAB_SIDE
			return [Vector2(-wide, -depth), Vector2(-wide, 0), Vector2(wide, 0), Vector2(wide, -depth)].map(
				func(p: Vector2) -> Vector3: return mains[j] + sides[j] * p.x + Vector3.UP * p.y)
		loft("dalle", shape.call(i), shape.call(i + 1))
		if bridge:
			var under := [shape.call(i), shape.call(i + 1)]
			quad("beton", under[0][3], under[1][3], under[1][0], under[0][0])
			for side: float in [-1.0, 1.0]:
				var a := mains[i] + sides[i] * side * (offsets[i] + SLAB_SIDE)
				var b := mains[i + 1] + sides[i + 1] * side * (offsets[i + 1] + SLAB_SIDE)
				box("acier", (a + b) / 2 + Vector3.UP * 1.0, sides[i] * 0.04, Vector3.UP * 0.04, (b - a) / 2)
				box("acier", (a + b) / 2 + Vector3.UP * 0.5, sides[i] * 0.02, Vector3.UP * 0.5, (b - a).normalized() * 0.04)
			if i % PIER_EVERY == 0:
				box("pierre", mains[i] + Vector3.DOWN * 7.0, sides[i] * (offsets[i] + 1.0), Vector3.UP * 5.7, sides[i].cross(Vector3.UP) * 0.9)
	city.add_collision(flush(RAILS_VISIBLE * 2))
	for i in range(first, last):
		for way in 2:
			var a := corner(i, way)
			var b := corner(i + 1, way)
			for rail: float in [-GAUGE / 2, GAUGE / 2]:
				box("rail", (a + b) / 2 + sides[i] * rail, sides[i] * 0.035, Vector3.UP * 0.012, (b - a) / 2)
			box("acier", (a + b) / 2 + Vector3.UP * WIRE, sides[i] * 0.012, Vector3.UP * 0.012, (b - a) / 2)
		if i % POLE_EVERY == 0 and not near_stop(i):
			pole(i)
	flush(RAILS_VISIBLE, self, false)


## Un poteau à droite porte les deux fils.
func pole(i: int) -> void:
	var along := sides[i].cross(Vector3.UP)
	var out := offsets[i] + SLAB_SIDE + 0.25
	box("acier", mains[i] + sides[i] * out + Vector3.UP * 2.8, sides[i] * 0.08, Vector3.UP * 3.1, along * 0.08)
	var reach := (out + offsets[i] + 0.3) / 2
	box("acier", mains[i] + sides[i] * (out - reach) + Vector3.UP * (WIRE + 0.2), sides[i] * reach, Vector3.UP * 0.03, along * 0.03)


func side_of(way: int) -> float:
	return 1.0 if way == 0 else -1.0


## Largeur du quai de cette voie.
func width(station: int, way: int) -> float:
	return stations[station].quais[way]


## Point du dessus du quai : u le long de l'arrêt, depth depuis le bord.
func edge(station: int, way: int, u: float, depth: float) -> Vector3:
	var s: float = stations[station].s + u
	return point(s, way) + right(s) * side_of(way) * (TRACK_HALF + depth) + Vector3.UP * TOP


## [rang de l'arrêt, voie] du quai où se trouve ce point, vide ailleurs.
func stop_at(place: Vector3) -> Array:
	for i in stations.size():
		if center(stations[i].s).distance_to(place) > half + 10:
			continue
		var s := nearest(place)
		var u: float = s - stations[i].s
		if absf(u) > half + RAMP:
			continue
		var d := place - center(s)
		var x := d.dot(right(s))
		var way := 0 if x > 0 else 1
		var depth := absf(x) - offsets[int(s / step)] - TRACK_HALF
		if depth > -0.8 and depth < width(i, way) + 1.5 and absf(d.y) < 2.0:
			return [i, way]
	return []


func build_stop(index: int, way: int, city: City) -> void:
	var wide := width(index, way)
	var down := Vector3.DOWN * 0.9
	var u := -half
	while u < half - 0.01:
		var v := minf(u + step, half)
		var at := func(along: float, depth: float) -> Vector3: return edge(index, way, along, depth)
		quad("bande", at.call(u, 0), at.call(v, 0), at.call(v, 0.4), at.call(u, 0.4))
		quad("quai", at.call(u, 0.4), at.call(v, 0.4), at.call(v, wide), at.call(u, wide))
		quad("beton", at.call(u, 0), at.call(v, 0), at.call(v, 0) + down, at.call(u, 0) + down)
		quad("beton", at.call(u, wide), at.call(v, wide), at.call(v, wide) + down, at.call(u, wide) + down)
		u = v
	for end: float in [-1.0, 1.0]:
		var a := end * half
		var b := end * (half + RAMP)
		var low := Vector3.DOWN * (TOP + 0.1)
		quad("quai", edge(index, way, a, 0), edge(index, way, a, wide), edge(index, way, b, wide) + low, edge(index, way, b, 0) + low)
	city.add_collision(flush(RAILS_VISIBLE))
	furnish_stop(index, way, city)


func furnish_stop(index: int, way: int, city: City) -> void:
	var wide := width(index, way)
	var up := Vector3.UP
	var axes := func(u: float) -> Array:  # le long du quai, puis vers l'arrière
		var across: Vector3 = right(stations[index].s + u) * side_of(way)
		return [up.cross(across), across]
	# Abri adossé au fond du quai
	var back := edge(index, way, 0, wide - 0.2)
	var along: Vector3 = axes.call(0.0)[0]
	var out: Vector3 = axes.call(0.0)[1]
	for x: float in [-2.4, 2.4]:
		box("acier", back + along * x + up * 1.25, along * 0.05, up * 1.25, out * 0.05)
	box("acier", back - out * 0.55 + up * 2.55, along * 2.8, up * 0.05, out * 0.7)
	box("verre", back + up * 1.35, along * 2.35, up * 0.95, out * 0.01)
	box("bois", back - out * 0.3 + up * 0.45, along * 1.2, up * 0.04, out * 0.2)
	box("acier", back - out * 0.3 + up * 0.22, along * 0.9, up * 0.2, out * 0.04)
	for u: float in [-14.0, 14.0]:
		along = axes.call(u)[0]
		out = axes.call(u)[1]
		var foot := edge(index, way, u, wide - 0.2)
		for x: float in [-1.4, 1.4]:
			box("acier", foot + along * x + up * 1.2, along * 0.03, up * 1.2, out * 0.03)
		box("panneau", foot + up * 2.15, along * 1.6, up * 0.26, out * 0.03)
		box("ligne", foot + up * 1.86, along * 1.6, up * 0.03, out * 0.035)
		box("lampe", foot - out * 0.3 + up * 2.6, along * 0.5, up * 0.03, out * 0.08)
		box("acier", foot - out * 0.12 + up * 2.64, along * 0.04, up * 0.02, out * 0.2)
		for face_: float in [-1.0, 1.0]:
			write("%s   %s" % [line_name, stations[index].nom], foot + out * face_ * 0.05 + up * 2.15, out * face_, 56, 2.9)
	# Écran des prochains passages
	along = axes.call(5.0)[0]
	out = axes.call(5.0)[1]
	var screen := edge(index, way, 5.0, wide - 0.2)
	box("acier", screen + up * 1.1, along * 0.04, up * 1.1, out * 0.04)
	box("ecran", screen + up * 2.1, along * 1.2, up * 0.36, out * 0.04)
	var label := write("", screen - out * 0.06 + up * 2.1, -out, 32, 0.0)
	label.modulate = Color(1.0, 0.78, 0.25)
	screens.append([index, way, label])
	var node := flush(500.0)
	city.add_collision(node)
