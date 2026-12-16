class_name Railway
extends Node3D
## Trains de l'ouest lyonnais : gares, circulation à l'heure de la fiche, attente, montée et descente.

signal message(text: String)

const VISIBLE := 1500.0  # distance à laquelle un train existe en 3D
const BOARDING := 3.5  # m entre le joueur et une porte
const PLATFORM_HALF := 30.0
const PLATFORM_TOP := 0.32  # au-dessus du rail
const DOOR_TIME := 2.0
const CLOSING := 6.0  # les portes se ferment avant le départ
const AISLE := 0.38
const START_TIME := 8 * 3600.0 + 120.0

var track := Track.new()
var timetable := Timetable.new()
var city: City
var player: Player
var time := START_TIME
var trains := {}  # Run: Train affiché
var boards: Array = []  # [rang de gare, Label3D]
var boarded: Timetable.Run = null
var seat := Vector2.ZERO  # place dans la rame : le long, puis vers la droite
var heading := 0.0
var since_board := 0.0


## Retourne faux si la voie n'a pas été préparée : le jeu marche alors sans trains.
func setup(for_city: City) -> bool:
	city = for_city
	var path := city.data_dir + "/rail/voie.json"
	var data: Variant = JSON.parse_string(FileAccess.get_file_as_string(path)) if FileAccess.file_exists(path) else null
	if data == null:
		print("Pas de trains : lancer tools/rail/prepare_voie.py")
		return false
	add_child(track)
	track.setup(data, city)
	timetable.setup(data, track.length)
	track.materials["quai"] = Track.flat_material(Color(0.44, 0.43, 0.42))
	track.materials["bande"] = Track.flat_material(Color(0.86, 0.84, 0.78))
	track.materials["panneau"] = Track.flat_material(Color(0.02, 0.10, 0.30), 0.5)
	track.materials["ecran"] = Track.flat_material(Color(0.02, 0.02, 0.02), 0.4)
	track.materials["abri"] = Train.paint(Color(0.35, 0.45, 0.48, 0.35), 0.1)
	track.materials.abri.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	Track.roughen(track.materials.quai, city, 1.0)
	for i in timetable.stations.size():
		build_station(i)
	Train.new().free()  # maillages prêts avant de jouer
	process_priority = -10  # avant le joueur, qui suit la rame
	return true


func _process(delta: float) -> void:
	time = fposmod(time + delta, Timetable.DAY)
	for run in timetable.runs:
		var place := timetable.locate(run, time)
		var near := not place.is_empty() and track.point(place.s).distance_to(city.streamer.focus) < VISIBLE
		if not near:
			if run in trains and run != boarded:
				trains[run].queue_free()
				trains.erase(run)
			if place.is_empty() or run != boarded:
				continue
		if run not in trains:
			trains[run] = Train.new()
			add_child(trains[run])
		update_train(run, place)
	if boarded:
		carry_player(delta)
	since_board += delta
	if since_board > 1.0:
		since_board = 0.0
		update_boards()


func way(run: Timetable.Run) -> int:
	return 0 if run.direction > 0 else 1


func update_train(run: Timetable.Run, place: Dictionary) -> void:
	var train: Train = trains[run]
	train.place_on(track, place.s, way(run), run.direction)
	var opening := 0.0
	if place.stop >= 0:
		var stop: Array = run.stops[place.stop]
		var since := fposmod(time - stop[1] + Timetable.DAY / 2, Timetable.DAY) - Timetable.DAY / 2
		var left := timetable.until_departure(run, place.stop, time)
		if place.stop == 0 and not run.enters_world:
			since = INF
		if place.stop == run.stops.size() - 1 and not run.leaves_world:
			left = INF
		opening = clampf(minf(since - 1.0, left - CLOSING + DOOR_TIME) / DOOR_TIME, 0.0, 1.0)
	train.set_doors(platform_side(run, place.get("stop", -1)), opening)


## Côté du quai vu de la rame : 1 à droite, -1 à gauche.
func platform_side(run: Timetable.Run, stop: int) -> int:
	if stop < 0:
		return 1
	var station: Dictionary = timetable.stations[run.stops[stop][0]]
	var side := int(station.cote)
	if station.croisement and way(run) == 1:
		side = -side
	return side * run.direction


# ---------------------------------------------------------------- Voyage

func carry_player(delta: float) -> void:
	var train: Train = trains.get(boarded)
	if train == null:
		boarded = null
		player.leave_vehicle(player.last_dry)
		return
	var frame := train.place_inside(seat.x, seat.y)
	var angle := frame.basis.get_euler().y
	player.arm.rotation.y += angle_difference(heading, angle)
	heading = angle
	var move := player.ride_input().rotated(Vector3.UP, -angle) * delta
	seat.x = clampf(seat.x - move.z, -Train.HALF + 2.6, Train.HALF - 2.6)
	seat.y = clampf(seat.y + move.x, -AISLE, AISLE)
	frame = train.place_inside(seat.x, seat.y)
	var place := timetable.locate(boarded, time)
	player.in_tunnel = not place.is_empty() and track.inside(place.s, track.tunnels)
	player.ride(frame.origin, delta)
	# La voie construite s'arrête après Fleurieux
	if boarded.leaves_world and place.get("stop", -1) < 0 and _past_last_stop():
		message.emit("Fin de la ligne construite : descente à Fleurieux.")
		leave_at(boarded.stops[-1][0])


func _past_last_stop() -> bool:
	return timetable.until_departure(boarded, boarded.stops.size() - 1, time) < 0 and timetable.until_departure(boarded, boarded.stops.size() - 1, time) > -120


## Rang de la gare dont le quai est à portée du point, -1 sinon.
func station_at(place: Vector3) -> int:
	for i in timetable.stations.size():
		var station: Dictionary = timetable.stations[i]
		if track.point(station.s).distance_to(place) < PLATFORM_HALF + 25:
			for slab: Dictionary in slabs(i):
				for k in range(-int(PLATFORM_HALF), int(PLATFORM_HALF) + 1, 5):
					var center := edge(station.s + k, slab, slab.width / 2)
					if absf(center.y - place.y) < 2.5 and Vector2(center.x - place.x, center.z - place.z).length() < slab.width / 2 + 3.0:
						return i
	return -1


## Ce que le joueur peut faire ici : {action, text}. action : monter, descendre, attendre, suivante ou vide.
func offer() -> Dictionary:
	if boarded:
		var place := timetable.locate(boarded, time)
		var stop: int = place.get("stop", -1)
		if stop >= 0 and trains[boarded].openings[platform_side(boarded, stop)] > 0.8:
			return {"action": "descendre", "text": "%s   —   E : descendre%s" % [
				name_of(boarded.stops[stop][0]), "   N : arrêt suivant" if next_stop() >= 0 else ""]}
		var next := next_stop()
		if next < 0:
			return {}
		return {"action": "suivante", "text": "Prochain arrêt : %s, %s   —   N : y aller directement" % [
			name_of(boarded.stops[next][0]), Timetable.clock(boarded.stops[next][1])]}
	var station := station_at(player.global_position)
	if station < 0:
		return {}
	var found := open_door()
	if found:
		return {"action": "monter", "text": "Train pour %s   —   E : monter" % destination(found[0])}
	var departures := timetable.next_departures(station, time)
	if departures.is_empty():
		return {}
	var coming: Array = departures[0]
	var text := "%s   —   train pour %s à %s" % [name_of(station), destination(coming[1]), Timetable.clock(coming[1].stops[coming[2]][2])]
	if coming[0] > 40.0:
		return {"action": "attendre", "text": text + "   —   N : attendre"}
	return {"action": "", "text": text}


## [train, distance de la porte le long de la rame, côté] de la porte ouverte la plus proche, vide sinon.
func open_door() -> Array:
	var best := BOARDING
	var found := []
	for run: Timetable.Run in trains:
		var train: Train = trains[run]
		var place := timetable.locate(run, time)
		# Un train arrivé à son terminus ne repart pas : il ne prend plus personne
		if place.get("stop", -1) < 0 or place.stop == run.stops.size() - 1:
			continue
		for side: int in [-1, 1]:
			if train.openings[side] < 0.8:
				continue
			for u in Train.door_positions():
				var d := (train.place_inside(u, side * 1.6).origin - player.global_position).length()
				if d < best:
					best = d
					found = [run, u, side]
	return found


func board() -> bool:
	var found := open_door()
	if found.is_empty():
		return false
	boarded = found[0]
	seat = Vector2(found[1], found[2] * AISLE)
	heading = trains[boarded].place_inside(seat.x, 0).basis.get_euler().y
	trains[boarded].light(true)
	player.enter_vehicle(heading)
	return true


func leave() -> void:
	var stop: int = timetable.locate(boarded, time).get("stop", -1)
	if stop < 0:
		return
	var side := platform_side(boarded, stop)
	var train: Train = trains[boarded]
	var doors := Train.door_positions()
	doors.sort_custom(func(a: float, b: float) -> bool: return absf(a - seat.x) < absf(b - seat.x))
	put_down(train.place_inside(doors[0], side * 2.5).origin + Vector3.UP * 0.15)


func leave_at(station: int) -> void:
	var slab: Dictionary = slabs(station)[0]
	put_down(edge(timetable.stations[station].s, slab, slab.width / 2) + Vector3.UP * 0.1)


func put_down(place: Vector3) -> void:
	trains[boarded].light(false)
	boarded = null
	player.leave_vehicle(place)


## Rang du prochain arrêt, sans compter celui où le train se trouve ; -1 après le dernier.
func next_stop() -> int:
	var stop: int = timetable.locate(boarded, time).get("stop", -1)
	if stop >= 0:
		return stop + 1 if stop + 1 < boarded.stops.size() else -1
	for i in boarded.stops.size():
		if timetable.until_departure(boarded, i, time) > 0:
			return i
	return -1


## Avance l'horloge jusqu'à l'arrivée du prochain train à quai, ou à l'approche de l'arrêt suivant.
func skip() -> Vector3:
	if boarded:
		var next := next_stop()
		time = fposmod(boarded.stops[next][1] - 12.0, Timetable.DAY)
		return track.point(timetable.stations[boarded.stops[next][0]].s)
	var station := station_at(player.global_position)
	var departures := timetable.next_departures(station, time)
	time = fposmod(time + maxf(departures[0][0] - 15.0, 0.0), Timetable.DAY)
	return player.global_position


# ---------------------------------------------------------------- Gares

func name_of(station: int) -> String:
	var text: String = timetable.stations[station].nom
	for prefix: String in ["Halte Ferroviaire de ", "Halte Ferroviaire du ", "Gare de ", "Gare d'", "Gare ", "Arrêt de la "]:
		text = text.trim_prefix(prefix)
	return {"T": "La ", "M": "Le "}.get(text[0], "") + text if text.begins_with("Tour") or text.begins_with("Méridien") else text


func destination(run: Timetable.Run) -> String:
	return "L'Arbresle" if run.leaves_world else name_of(run.stops[-1][0])


## Quais d'une gare : voie desservie, côté, largeur.
func slabs(station: int) -> Array:
	var info: Dictionary = timetable.stations[station]
	var found := [{"way": 0, "side": int(info.cote), "width": float(info.largeur), "central": info.central}]
	if info.croisement and not info.central:
		found.append({"way": 1, "side": -int(info.cote), "width": float(info.largeur), "central": false})
	return found


## Point du dessus du quai, à une distance donnée de son bord côté voie.
func edge(s: float, slab: Dictionary, depth: float) -> Vector3:
	return track.point(s, slab.way) + track.right(s) * slab.side * (1.5 + depth) + Vector3.UP * PLATFORM_TOP


func build_station(index: int) -> void:
	var s: float = timetable.stations[index].s
	for slab: Dictionary in slabs(index):
		var width: float = slab.width
		for k in range(-int(PLATFORM_HALF), int(PLATFORM_HALF), 5):
			var a := s + k
			var b := a + 5.0
			var down := Vector3.DOWN
			track.quad("bande", edge(a, slab, 0), edge(b, slab, 0), edge(b, slab, 0.5), edge(a, slab, 0.5))
			track.quad("quai", edge(a, slab, 0.5), edge(b, slab, 0.5), edge(b, slab, width), edge(a, slab, width))
			track.quad("beton", edge(a, slab, 0), edge(b, slab, 0), edge(b, slab, 0) + down, edge(a, slab, 0) + down)
			if slab.central:
				track.quad("beton", edge(a, slab, width), edge(b, slab, width), edge(b, slab, width) + down, edge(a, slab, width) + down)
			else:  # talus : on rejoint le sol à pied
				track.quad("quai", edge(a, slab, width), edge(b, slab, width), edge(b, slab, width + 3.2) + down * 1.4, edge(a, slab, width + 3.2) + down * 1.4)
		for end: float in [-1.0, 1.0]:  # rampes d'accès
			var e := s + end * PLATFORM_HALF
			track.quad("quai", edge(e, slab, 0), edge(e, slab, width), edge(e + end * 8, slab, width) + Vector3.DOWN * 1.1, edge(e + end * 8, slab, 0) + Vector3.DOWN * 1.1)
		var ground := track.flush(1200.0, self)
		city.add_collision(ground)
		build_furniture(index, slab)


func build_furniture(index: int, slab: Dictionary) -> void:
	var s: float = timetable.stations[index].s
	var depth: float = slab.width / 2 if slab.central else slab.width - 0.6
	var along := track.right(s).cross(Vector3.UP)
	var across: Vector3 = track.right(s) * slab.side
	var up := Vector3.UP
	# Abri : poteaux, toit, vitre au dos et banc
	var shelter := edge(s, slab, depth)
	for x: float in [-2.4, 2.4]:
		track.box("acier", shelter + along * x + up * 1.25, along * 0.05, up * 1.25, across * 0.05)
	track.box("acier", shelter - across * 0.4 + up * 2.55, along * 2.8, up * 0.05, across * 0.95)
	track.box("abri", shelter + up * 1.3, along * 2.35, up * 0.95, across * 0.01)
	track.box("beton", shelter - across * 0.3 + up * 0.45, along * 1.2, up * 0.04, across * 0.2)
	track.box("acier", shelter - across * 0.3 + up * 0.22, along * 0.9, up * 0.2, across * 0.04)
	for k: float in [-22.0, -9.0, 9.0, 22.0]:
		var mast := edge(s + k, slab, depth)
		track.box("acier", mast + up * 2.3, along * 0.05, up * 2.3, across * 0.05)
		track.box("lampe", mast - across * 0.5 + up * 4.6, along * 0.12, up * 0.03, across * 0.4)
	for k: float in [-14.0, 14.0]:
		var sign_place := edge(s + k, slab, depth)
		for x: float in [-1.5, 1.5]:
			track.box("acier", sign_place + along * x + up * 1.2, along * 0.03, up * 1.2, across * 0.03)
		track.box("panneau", sign_place + up * 2.1, along * 1.7, up * 0.3, across * 0.03)
		write(name_of(index), sign_place + up * 2.1, along, across, 64, 200.0, 2.9)
	# Écran des départs
	var screen := edge(s + 4.5, slab, depth)
	track.box("acier", screen + up * 1.2, along * 0.04, up * 1.2, across * 0.04)
	track.box("ecran", screen + up * 2.0, along * 1.05, up * 0.42, across * 0.04)
	for label in write("", screen + up * 2.0, along, across, 30, 60.0, 0.0):
		label.modulate = Color(1.0, 0.78, 0.25)
		boards.append([index, label])
	var node := track.flush(500.0, self)
	node.name = "Mobilier%d" % index
	city.add_collision(node)


## Texte lisible des deux côtés d'un panneau. fit : largeur à ne pas dépasser, en mètres.
func write(text: String, place: Vector3, along: Vector3, across: Vector3, size: int, visible_range: float, fit: float) -> Array[Label3D]:
	var made: Array[Label3D] = []
	for face: float in [-1.0, 1.0]:
		var label := Label3D.new()
		label.text = text
		label.font_size = size
		label.pixel_size = 0.005
		if fit > 0:
			var wide := ThemeDB.fallback_font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x * label.pixel_size
			label.pixel_size *= minf(1.0, fit / wide)
		label.outline_size = 0
		label.shaded = false
		label.double_sided = false
		label.visibility_range_end = visible_range
		label.transform = Transform3D(Basis.looking_at(-across * face, Vector3.UP), place + across * face * 0.06)
		add_child(label)
		made.append(label)
	return made


func update_boards() -> void:
	for pair: Array in boards:
		var label: Label3D = pair[1]
		if label.global_position.distance_to(city.streamer.focus) > 80.0:
			continue
		var lines := ["Départs      %s" % Timetable.clock(time)]
		for departure: Array in timetable.next_departures(pair[0], time).slice(0, 3):
			lines.append("%s  %s" % [Timetable.clock(departure[1].stops[departure[2]][2]), destination(departure[1])])
		label.text = "\n".join(lines)
