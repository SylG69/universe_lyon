class_name Metro
extends Node3D
## Métro et funiculaires : accès en surface, stations, rames, attente, montée et descente.
## Le sous-sol n'existe à l'écran que lorsque le joueur y est ; la ville est alors masquée.

signal message(text: String)
signal underground_changed(under: bool)

const DOOR_REACH := 1.8  # m entre le joueur et une porte d'ascenseur
const KIOSK_REACH := 3.2
const KIOSK_FRONT := 2.6
const BOARDING := 2.4
const DOOR_TIME := 1.5
const CLOSING := 4.0
const AISLE := 0.7
const AHEAD := 12.0  # s gardées avant l'arrivée quand on avance l'heure

var lines: Array[MetroLine] = []
var complexes := {}  # nom de station: [[ligne, rang]]
var kiosks: Array = []  # {place, out, line, station}
var doors: Array = []  # {line, station, place, out, kiosk ou vers: [ligne, rang]}
var boards: Array = []  # [ligne, rang, voie, Label3D]
var trains := {}  # "ligne/mission/rang": {line, run, train}
var city: City
var player: Player
var railway: Railway  # tient l'horloge commune
var below := Node3D.new()
var underground := false
var boarded := {}  # entrée de trains
var last_platform := Vector3.ZERO  # dernier endroit sûr sous terre
var seat := Vector2.ZERO
var heading := 0.0
var since_board := 0.0


## Retourne faux si le réseau n'a pas été préparé : le jeu marche alors sans métro.
func setup(for_city: City, for_railway: Railway) -> bool:
	city = for_city
	railway = for_railway
	var data: Variant = city.read_json(city.data_dir + "/transports/metro.json")
	if data == null:
		print("Pas de métro : lancer tools/rail/prepare_metro.py")
		return false
	var materials := make_materials()
	below.visible = false
	add_child(below)
	for line_name: String in data.lignes:
		var line := MetroLine.new()
		below.add_child(line)
		line.setup_line(line_name, data.lignes[line_name], city, materials)
		lines.append(line)
		MetroModel.create(line, city.data_dir).free()  # lu maintenant, pour ne pas figer l'image à la première rame
		for i in line.stations.size():
			complexes.get_or_add(line.stations[i].nom, []).append([line, i])
	for line in lines:
		for i in line.stations.size():
			build_doors(line, i)
			build_boards(line, i)
	process_priority = -10
	return true


func make_materials() -> Dictionary:
	var materials := {
		"rail": Track.flat_material(Color(0.42, 0.40, 0.38), 0.4, 0.7), "lit": Track.flat_material(Color(0.20, 0.19, 0.18)),
		"tunnel": Track.flat_material(Color(0.25, 0.245, 0.24)), "noir": Track.flat_material(Color(0.01, 0.01, 0.01), 1.0),
		"beton": Track.flat_material(Color(0.42, 0.42, 0.41)), "quai": Track.flat_material(Color(0.36, 0.36, 0.37), 0.7),
		"marche": Track.flat_material(Color(0.30, 0.30, 0.31), 0.8), "bande": Track.flat_material(Color(0.85, 0.78, 0.45)),
		"mur": Track.flat_material(Color(0.78, 0.77, 0.73), 0.5), "plafond": Track.flat_material(Color(0.55, 0.55, 0.54)),
		"acier": Track.flat_material(Color(0.62, 0.64, 0.66), 0.35, 0.6), "sombre": Track.flat_material(Color(0.06, 0.06, 0.07), 0.6),
		"bois": Track.flat_material(Color(0.45, 0.28, 0.15), 0.7), "panneau": Track.flat_material(Color(0.05, 0.07, 0.14), 0.5),
		"sortie": Track.flat_material(Color(0.04, 0.30, 0.16), 0.5), "ecran": Track.flat_material(Color(0.02, 0.02, 0.02), 0.4),
		"lampe": Track.light_material(Color(1.0, 0.85, 0.6), 1.5), "neon": Track.light_material(Color(1.0, 0.98, 0.94), 2.0),
		"verre": Train.paint(Color(0.45, 0.60, 0.65, 0.35), 0.05),
	}
	materials.verre.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	for name_: String in ["quai", "beton", "tunnel", "lit"]:
		Track.roughen(materials[name_], city, 2.5)
	return materials


func build_doors(line: MetroLine, station: int) -> void:
	var info: Dictionary = line.stations[station]
	for other: Array in complexes[info.nom]:
		if other[0] != line:
			add_door(line, station, "%s %s" % ["Funiculaire" if other[0].is_funicular() else "Métro", other[0].line_name], "panneau", {"to": other})
	for access: Array in info.acces:
		var place := city.to_local_position(access[0], access[1], access[2])
		var out := Vector3(access[3], 0, -access[4])
		var street := city.street_at(place)
		var kiosk := {"place": place, "out": out, "line": line, "station": station}
		kiosks.append(kiosk)
		build_kiosk(kiosk)
		add_door(line, station, "Sortie " + (street if street else info.nom), "sortie", {"kiosk": kiosk})
	var node := line.flush(60.0, line, false)
	node.name = "Portes%d" % station


func add_door(line: MetroLine, station: int, text: String, tint: String, link: Dictionary) -> void:
	var rank := doors.filter(func(door: Dictionary) -> bool: return door.line == line and door.station == station).size()
	if rank >= MetroLine.DOOR_SPOTS.size():
		return
	line.build_door(station, rank, text, tint)
	var at := MetroLine.DOOR_SPOTS[rank]
	doors.append({"line": line, "station": station, "place": line.spot(station, at.x, at.y * (MetroLine.WALL - 0.9), MetroLine.HALL),
		"out": -line.right(line.stations[station].s) * at.y, "text": text}.merged(link))


## Accès en surface : un ascenseur vitré et un totem aux couleurs des lignes.
func build_kiosk(kiosk: Dictionary) -> void:
	var line: MetroLine = kiosk.line
	var up := Vector3.UP
	var z: Vector3 = kiosk.out
	var x := up.cross(z)
	var foot: Vector3 = kiosk.place
	line.box("beton", foot + up * -0.45, x * 1.35, up * 0.5, z * 1.35)
	line.box("acier", foot + up * 2.75, x * 1.4, up * 0.08, z * 1.5)
	for sx: float in [-1.0, 1.0]:
		for sz: float in [-1.0, 1.0]:
			line.box("acier", foot + x * sx * 1.2 + z * sz * 1.2 + up * 1.35, x * 0.06, up * 1.35, z * 0.06)
		line.box("verre", foot + x * sx * 1.2 + up * 1.4, x * 0.01, up * 1.3, z * 1.15)
		line.box("acier", foot + x * sx * 0.45 + z * 1.2 + up * 1.15, x * 0.43, up * 1.1, z * 0.02)
	line.box("verre", foot - z * 1.2 + up * 1.4, x * 1.15, up * 1.3, z * 0.01)
	line.box("ligne", foot + z * 1.25 + up * 2.5, x * 1.2, up * 0.16, z * 0.03)
	var pole := foot + x * 1.9 + z * 0.9
	line.box("acier", pole + up * 1.6, x * 0.05, up * 2.1, z * 0.05)
	var names: Array = complexes[line.stations[kiosk.station].nom].map(func(member: Array) -> String: return member[0].line_name)
	line.box("panneau", pole + up * 3.5, x * 0.42, up * 0.42, z * 0.05)
	var node := line.flush(500.0, self)
	city.add_collision(node)
	line.write(line.stations[kiosk.station].nom, foot + z * 1.29 + up * 2.5, z, 48, 2.2, self)
	for face: float in [-1.0, 1.0]:
		var label := line.write("F" if line.is_funicular() and names.size() == 1 else "M", pole + z * face * 0.06 + up * 3.56, z * face, 130, 0.6, self)
		label.visibility_range_end = 250.0
		line.write(" ".join(names), pole + z * face * 0.06 + up * 3.2, z * face, 34, 0.7, self)


func build_boards(line: MetroLine, station: int) -> void:
	var side_axis := line.right(line.stations[station].s)
	var along := Vector3.UP.cross(side_axis)
	# Contre le mur, ou suspendus au-dessus du bord d'un quai central
	var at := Vector2(MetroLine.WALL, 2.2)
	if line.is_central(station):
		at = Vector2(MetroLine.CENTRAL_EDGE - 0.2, 3.5)
	for way in 2:
		var side := 1.0 if way == 0 else -1.0
		for u: float in [-line.half + 3.0, 4.6]:
			line.box("ecran", line.spot(station, u, side * (at.x - 0.04), at.y), side_axis * 0.03, Vector3.UP * 0.36, along * 1.2)
			var label := line.write("", line.spot(station, u, side * (at.x - 0.08), at.y), -side_axis * side, 34, 0.0)
			label.modulate = Color(1.0, 0.78, 0.25)
			boards.append([line, station, way, label])
	line.flush(60.0, line, false)


func _process(delta: float) -> void:
	if not railway.is_processing():  # pas de trains : le métro fait avancer l'heure
		railway.time = fposmod(railway.time + delta, MetroLine.DAY)
	if not underground:
		return
	var time := railway.time
	var seen := {}
	var here := MetroLine.DAY
	for line in lines:
		here = line.center(line.nearest(player.global_position)).distance_to(player.global_position)
		if here > 250.0 and boarded.get("line") != line:
			continue
		for run in line.active(time):
			var place := line.locate(run, time)
			if place.is_empty():
				continue
			var key := "%s/%d/%d" % [line.line_name, run.x, run.y]
			if line.center(place.s).distance_to(player.global_position) > 400.0 and boarded.get("key") != key:
				continue
			seen[key] = true
			if key not in trains:
				var train := MetroModel.create(line, city.data_dir)
				below.add_child(train)
				trains[key] = {"key": key, "line": line, "run": run, "train": train, "stop": -1}
			update_train(trains[key], place, time)
	if boarded:
		carry_player(delta, seen)
	else:
		keep_off_track()
	for key: String in trains.keys():
		if key not in seen:
			trains[key].train.queue_free()
			trains.erase(key)
	since_board += delta
	if since_board > 1.0:
		since_board = 0.0
		update_boards()


func mission(entry: Dictionary) -> Dictionary:
	return entry.line.info.missions[entry.run.x]


func update_train(entry: Dictionary, place: Dictionary, time: float) -> void:
	var line: MetroLine = entry.line
	var info := mission(entry)
	entry.train.place_on(line, place.s, int(info.voie), int(info.sens))
	entry.stop = place.stop
	entry.s = place.s
	var opening := 0.0
	if place.stop >= 0:
		var t := line.moment(entry.run, time)
		var stop: Array = info.arrets[place.stop]
		opening = clampf(minf(t - stop[1] - 1.0, stop[2] - t - CLOSING + DOOR_TIME) / DOOR_TIME, 0.0, 1.0)
	entry.train.set_doors(platform_side(entry), opening)
	entry.train.set_doors(-platform_side(entry), 0.0)


## Côté du quai vu de la rame : 1 à droite, -1 à gauche.
func platform_side(entry: Dictionary) -> int:
	var info := mission(entry)
	var side := (1 if int(info.voie) == 0 else -1) * int(info.sens)
	return -side if entry.stop >= 0 and entry.line.is_central(int(info.arrets[entry.stop][0])) else side


# ---------------------------------------------------------------- Voyage

func carry_player(delta: float, seen: Dictionary) -> void:
	var line: MetroLine = boarded.line
	var info := mission(boarded)
	var over: bool = line.moment(boarded.run, railway.time) > info.arrets[-1][2]
	if over or boarded.key not in seen:
		var station := int(info.arrets[-1][0])
		# La cabine d'un funiculaire repart dans l'autre sens : on reste à bord
		for key: String in seen:
			var entry: Dictionary = trains[key]
			if line.is_funicular() and entry.line == line and key != boarded.key and int(mission(entry).voie) == int(info.voie):
				boarded = entry
				seat = -seat
				heading += PI
				return
		if line.is_funicular() and over and line.moment(boarded.run, railway.time) < info.arrets[-1][2] + 1.0:
			return
		if not line.is_funicular():
			message.emit("Fin de la ligne construite : descente à %s." % line.stations[station].nom)
		put_down(line, station, line.spot(station, 3.0, line.stand(station, int(info.voie)), MetroLine.PLATFORM + 0.1))
		return
	var train: MetroTrain = boarded.train
	var angle := train.place_inside(seat.x, seat.y).basis.get_euler().y
	player.arm.rotation.y += angle_difference(heading, angle)
	heading = angle
	var move := player.ride_input().rotated(Vector3.UP, -angle) * delta
	var limits := train.walkable(seat.x)
	seat.x = clampf(seat.x - move.z, limits.x, limits.y)
	seat.y = clampf(seat.y + move.x, -AISLE, AISLE)
	player.in_tunnel = true
	player.ride(train.place_inside(seat.x, seat.y).origin, delta)


## Pas de promenade sur les voies : retour sur le quai le plus proche, ou dans la mezzanine si on est sorti de la station.
func keep_off_track() -> void:
	var at := here()
	if at.is_empty():
		player.place(last_platform, player.arm.rotation.y)
		return
	var line: MetroLine = at[0]
	var p := line.local(at[1], player.global_position)
	if p.z < 0.5:
		message.emit("Attention : il est interdit de descendre sur les voies.")
		player.place(line.spot(at[1], clampf(p.x, -line.half + 2, line.half - 2), line.stand(at[1], 0 if p.y > 0 else 1), MetroLine.PLATFORM + 0.05), player.arm.rotation.y)
	elif player.is_on_floor():
		last_platform = player.global_position


func board() -> void:
	var found := open_door()
	if found.is_empty():
		return
	boarded = found.entry
	seat = Vector2(found.u, found.side * AISLE)
	heading = boarded.train.place_inside(seat.x, 0).basis.get_euler().y
	player.in_tunnel = true
	player.enter_vehicle(heading)


func open_door() -> Dictionary:
	var best := BOARDING
	var found := {}
	for entry: Dictionary in trains.values():
		var side := platform_side(entry)
		if entry.stop < 0 or entry.stop == mission(entry).arrets.size() - 1 or entry.train.openings[side] < 0.8:
			continue
		for u: float in entry.train.door_positions():
			var d: float = (entry.train.place_inside(u, side * 1.7).origin - player.global_position).length()
			if d < best:
				best = d
				found = {"entry": entry, "u": u, "side": side}
	return found


func leave() -> void:
	if boarded.is_empty() or boarded.stop < 0:
		return
	var side := platform_side(boarded)
	var positions: Array[float] = boarded.train.door_positions()
	positions.sort_custom(func(a: float, b: float) -> bool: return absf(a - seat.x) < absf(b - seat.x))
	var line: MetroLine = boarded.line
	var station := int(mission(boarded).arrets[boarded.stop][0])
	put_down(line, station, boarded.train.place_inside(positions[0], side * 2.5).origin + Vector3.UP * 0.1)


func put_down(line: MetroLine, station: int, place: Vector3) -> void:
	boarded = {}
	player.leave_vehicle(place)
	remember_surface(line.stations[station].nom)


## En cas de départ du jeu ou de problème, le joueur se retrouve devant un accès de cette station.
func remember_surface(station_name: String) -> void:
	for kiosk: Dictionary in kiosks:
		if kiosk.line.stations[kiosk.station].nom == station_name:
			player.last_dry = front_of(kiosk)
			return


func front_of(kiosk: Dictionary) -> Vector3:
	return kiosk.place + kiosk.out * KIOSK_FRONT + Vector3.UP * 0.1


# ---------------------------------------------------------------- Actions du joueur

func set_underground(value: bool) -> void:
	underground = value
	below.visible = value
	player.underground = value
	player.collision_mask = MetroLine.LAYER if value else 1
	player.arm.collision_mask = player.collision_mask
	if not value:
		boarded = {}
		for entry: Dictionary in trains.values():
			entry.train.queue_free()
		trains.clear()
	underground_changed.emit(value)


func enter(kiosk: Dictionary) -> void:
	var line: MetroLine = kiosk.line
	set_underground(true)
	for door: Dictionary in doors:
		if is_same(door.get("kiosk"), kiosk):
			stand_at(door)
	player.last_dry = front_of(kiosk)
	message.emit("Station %s, %s %s" % [line.stations[kiosk.station].nom, "funiculaire" if line.is_funicular() else "métro", line.line_name])


func stand_at(door: Dictionary) -> void:
	last_platform = door.place + door.out * 1.3 + Vector3.UP * 0.05
	player.place(last_platform, atan2(-door.out.x, -door.out.z))


## Ligne et rang de la station où se trouve le joueur, vide ailleurs.
func here() -> Array:
	for line in lines:
		var station := line.station_at(player.global_position)
		if station >= 0:
			return [line, station]
	return []


func place_name() -> String:
	if boarded:
		return "%s %s vers %s" % ["Funiculaire" if boarded.line.is_funicular() else "Métro", boarded.line.line_name, mission(boarded).vers]
	var at := here()
	return "%s (%s)" % [at[0].stations[at[1]].nom, at[0].line_name] if at else ""


func near_door() -> Dictionary:
	for door: Dictionary in doors:
		if door.place.distance_to(player.global_position) < DOOR_REACH:
			return door
	return {}


func near_kiosk() -> Dictionary:
	for kiosk: Dictionary in kiosks:
		if front_of(kiosk).distance_to(player.global_position) < KIOSK_REACH:
			return kiosk
	return {}


## Rang du prochain arrêt à bord, sans compter celui où se trouve la rame ; -1 après le dernier.
func next_stop() -> int:
	var t: float = boarded.line.moment(boarded.run, railway.time)
	var stops: Array = mission(boarded).arrets
	for i in stops.size():
		if t < stops[i][1]:
			return i
	return -1


## Ce que le joueur peut faire ici : {action, text}, comme Railway.offer.
func offer() -> Dictionary:
	if not underground:
		var kiosk := near_kiosk()
		if kiosk.is_empty():
			return {}
		return {"action": "entrer", "text": "%s   —   E : descendre au %s %s" % [kiosk.line.stations[kiosk.station].nom,
			"funiculaire" if kiosk.line.is_funicular() else "métro", kiosk.line.line_name]}
	if boarded:
		var line: MetroLine = boarded.line
		var stops: Array = mission(boarded).arrets
		var next := next_stop()
		if boarded.stop >= 0 and boarded.train.openings[platform_side(boarded)] > 0.8:
			return {"action": "descendre", "text": "%s   —   E : descendre%s" % [line.stations[int(stops[boarded.stop][0])].nom,
				"   N : arrêt suivant" if next >= 0 else ""]}
		if next < 0:
			return {}
		return {"action": "suivante", "text": "Prochain arrêt : %s   —   N : y aller directement" % line.stations[int(stops[next][0])].nom}
	var door := near_door()
	if door:
		return {"action": "porte", "text": "E : %s" % door.text}
	var at := here()
	if at.is_empty():
		return {}
	var line: MetroLine = at[0]
	var p := line.local(at[1], player.global_position)
	if p.z > 3.0:
		return {"action": "", "text": "%s   —   %s : %s à droite, %s à gauche" % [
			line.stations[at[1]].nom, "escalier vers le quai central" if line.is_central(at[1]) else "escaliers vers les quais", towards(line, 0), towards(line, 1)]}
	var found := open_door()
	if found:
		return {"action": "monter", "text": "%s vers %s   —   E : monter" % [line.line_name, mission(found.entry).vers]}
	var way := 0 if p.y > 0 else 1
	var departures := line.next_departures(at[1], way, railway.time)
	if departures.is_empty():
		return {"action": "", "text": "Quai d'arrivée : la ligne construite s'arrête ici. Prendre l'autre quai."}
	var wait: float = departures[0][0]
	var text := "%s vers %s dans %s" % [line.line_name, line.info.missions[departures[0][1].x].vers, countdown(wait)]
	return {"action": "attendre", "text": text + "   —   N : attendre"} if wait > AHEAD + 10.0 else {"action": "", "text": text}


func towards(line: MetroLine, way: int) -> String:
	if line.is_funicular():
		return "cabine %d" % (way + 1)
	for info: Dictionary in line.info.missions:
		if int(info.voie) == way:
			return info.vers
	return ""


static func countdown(seconds: float) -> String:
	return "%d min" % ceili(seconds / 60) if seconds >= 60 else "%d s" % int(seconds)


## Exécute l'action proposée. Retourne l'accès par lequel remonter en surface, vide sinon.
func use(key: Key, action: String) -> Dictionary:
	match [key, action]:
		[KEY_E, "entrer"]:
			enter(near_kiosk())
		[KEY_E, "porte"]:
			var door := near_door()
			if "kiosk" in door:
				return door.kiosk
			for other: Dictionary in doors:
				if other.line == door.to[0] and other.station == door.to[1] and other.get("to", [null])[0] == door.line:
					stand_at(other)
			remember_surface(door.line.stations[door.station].nom)
		[KEY_E, "monter"]:
			board()
		[KEY_E, "descendre"]:
			leave()
		[KEY_N, "attendre"]:
			var at := here()
			var way := 0 if at[0].local(at[1], player.global_position).y > 0 else 1
			advance(at[0].next_departures(at[1], way, railway.time)[0][0] - AHEAD)
		[KEY_N, "suivante"], [KEY_N, "descendre"]:
			var next := next_stop()
			if next >= 0:
				advance(mission(boarded).arrets[next][1] - boarded.line.moment(boarded.run, railway.time) - AHEAD)
	return {}


func advance(seconds: float) -> void:
	railway.time = fposmod(railway.time + maxf(seconds, 0.0), MetroLine.DAY)


## Remonte devant un accès, une fois la ville chargée autour.
func surface(kiosk: Dictionary, ground: Vector3) -> void:
	set_underground(false)
	player.place(ground, atan2(-kiosk.out.x, -kiosk.out.z))


func update_boards() -> void:
	for board_: Array in boards:
		var label: Label3D = board_[3]
		if label.global_position.distance_to(player.global_position) > 60.0:
			continue
		var rows := ["%s   %s" % [board_[0].line_name, Timetable.clock(railway.time)]]
		for departure: Array in board_[0].next_departures(board_[1], board_[2], railway.time).slice(0, 2):
			rows.append("%s   %s" % [String(board_[0].info.missions[departure[1].x].vers).left(22), countdown(departure[0])])
		if rows.size() == 1:
			rows.append("Arrivée seulement")
		label.text = "\n".join(rows)
