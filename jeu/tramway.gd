class_name Tramway
extends Node3D
## Tramway : rames à l'heure, attente sur le quai, montée, voyage et descente. Mêmes actions que Railway.

signal message(text: String)

const VISIBLE := 1200.0  # distance à laquelle une rame existe en 3D
const BOARDING := 2.6  # m entre le joueur et une porte
const DOOR_TIME := 1.5
const CLOSING := 4.0  # les portes se ferment avant le départ
const AHEAD := 12.0  # s gardées avant l'arrivée quand on avance l'heure
const AISLE := 0.38

var line: TramLine  # null si la ligne n'a pas été préparée
var city: City
var player: Player
var railway: Railway  # tient l'horloge commune
var trains := {}  # Vector2i (mission, passage): {run, train, stop}
var boarded := {}  # entrée de trains
var seat := Vector2.ZERO  # place dans la rame : le long, puis vers la droite
var heading := 0.0
var since_board := 0.0


## Retourne faux si le tramway n'a pas été préparé : le jeu marche alors sans lui.
func setup(for_city: City, for_railway: Railway) -> bool:
	city = for_city
	railway = for_railway
	var data: Variant = city.read_json(city.data_dir + "/transports/tramway.json")
	if data == null:
		print("Pas de tramway : lancer tools/rail/prepare_tram.py")
		return false
	for line_name: String in data.lignes:
		line = TramLine.new()
		add_child(line)
		line.setup_line(line_name, data.lignes[line_name], city, {})
	Train.new("tramway").free()  # maillages prêts avant de jouer
	process_priority = -10  # avant le joueur, qui suit la rame
	return true


func mission(entry: Dictionary) -> Dictionary:
	return line.info.missions[entry.run.x]


func _process(delta: float) -> void:
	var time := railway.time
	var seen := {}
	for run in line.active(time):
		var place := line.locate(run, time)
		if place.is_empty():
			continue
		if line.point(place.s).distance_to(city.streamer.focus) > VISIBLE and boarded.get("run") != run:
			continue
		seen[run] = true
		if run not in trains:
			var train := Train.new("tramway")
			add_child(train)
			trains[run] = {"run": run, "train": train, "stop": -1}
		update_train(trains[run], place, time)
	if boarded:
		carry_player(delta, seen)
	for run: Vector2i in trains.keys():
		if run not in seen:
			trains[run].train.queue_free()
			trains.erase(run)
	since_board += delta
	if since_board > 1.0:
		since_board = 0.0
		update_boards()


## Les quais sont à droite dans les deux sens.
func update_train(entry: Dictionary, place: Dictionary, time: float) -> void:
	var info := mission(entry)
	entry.train.place_on(line, place.s, int(info.voie), int(info.sens))
	entry.stop = place.stop
	var opening := 0.0
	if place.stop >= 0:
		var t := line.moment(entry.run, time)
		var stop: Array = info.arrets[place.stop]
		opening = clampf(minf(t - stop[1] - 1.0, stop[2] - t - CLOSING + DOOR_TIME) / DOOR_TIME, 0.0, 1.0)
	entry.train.set_doors(1, opening)


func carry_player(delta: float, seen: Dictionary) -> void:
	var stops: Array = mission(boarded).arrets
	if boarded.run not in seen or line.moment(boarded.run, railway.time) > stops[-1][2]:
		var last := int(stops[-1][0])
		message.emit("Fin de la ligne construite : descente à %s." % line.stations[last].nom)
		var way := int(mission(boarded).voie)
		put_down(line.edge(last, way, 3.0, line.width(last, way) / 2) + Vector3.UP * 0.1)
		return
	var train: Train = boarded.train
	var angle := train.place_inside(seat.x, seat.y).basis.get_euler().y
	player.arm.rotation.y += angle_difference(heading, angle)
	heading = angle
	var move := player.ride_input().rotated(Vector3.UP, -angle) * delta
	seat.x = clampf(seat.x - move.z, -Train.HALF + 2.6, Train.HALF - 2.6)
	seat.y = clampf(seat.y + move.x, -AISLE, AISLE)
	player.ride(train.place_inside(seat.x, seat.y).origin, delta)


## Entrée et abscisse de la porte ouverte la plus proche, vide sinon.
func open_door() -> Dictionary:
	var best := BOARDING
	var found := {}
	for entry: Dictionary in trains.values():
		# Au dernier arrêt construit, la rame ne prend plus personne
		if entry.stop < 0 or entry.stop == mission(entry).arrets.size() - 1 or entry.train.openings[1] < 0.8:
			continue
		for u in Train.door_positions():
			var d: float = (entry.train.place_inside(u, 1.6).origin - player.global_position).length()
			if d < best:
				best = d
				found = {"entry": entry, "u": u}
	return found


func board() -> void:
	var found := open_door()
	if found.is_empty():
		return
	boarded = found.entry
	seat = Vector2(found.u, AISLE)
	heading = boarded.train.place_inside(seat.x, 0).basis.get_euler().y
	boarded.train.light(true)
	player.enter_vehicle(heading)


func leave() -> void:
	if boarded.is_empty() or boarded.stop < 0:
		return
	var doors := Train.door_positions()
	doors.sort_custom(func(a: float, b: float) -> bool: return absf(a - seat.x) < absf(b - seat.x))
	put_down(boarded.train.place_inside(doors[0], 2.3).origin + Vector3.UP * 0.15)


func put_down(place: Vector3) -> void:
	boarded.train.light(false)
	boarded = {}
	player.leave_vehicle(place)


func place_name() -> String:
	return "Tramway %s vers %s" % [line.line_name, mission(boarded).vers]


func name_of(stop: Array) -> String:
	return line.stations[int(stop[0])].nom


## Rang du prochain arrêt à bord, sans compter celui où se trouve la rame ; -1 après le dernier.
func next_stop() -> int:
	var t := line.moment(boarded.run, railway.time)
	var stops: Array = mission(boarded).arrets
	for i in stops.size():
		if t < stops[i][1]:
			return i
	return -1


## Ce que le joueur peut faire ici : {action, text}, comme Railway.offer.
func offer() -> Dictionary:
	if boarded:
		var stops: Array = mission(boarded).arrets
		var next := next_stop()
		if boarded.stop >= 0 and boarded.train.openings[1] > 0.8:
			return {"action": "descendre", "text": "%s   —   E : descendre%s" % [name_of(stops[boarded.stop]),
				"   N : arrêt suivant" if next >= 0 else ""]}
		if next < 0:
			return {}
		return {"action": "suivante", "text": "Prochain arrêt : %s   —   N : y aller directement" % name_of(stops[next])}
	var at := line.stop_at(player.global_position)
	if at.is_empty():
		return {}
	var found := open_door()
	if found:
		return {"action": "monter", "text": "Tramway %s vers %s   —   E : monter" % [line.line_name, mission(found.entry).vers]}
	var departures := line.next_departures(at[0], at[1], railway.time)
	var title := "%s   —   " % line.stations[at[0]].nom
	if departures.is_empty():
		return {"action": "", "text": title + "arrivée seulement : la ligne construite s'arrête ici. Prendre le quai d'en face."}
	var wait: float = departures[0][0]
	var text := "%s%s vers %s dans %s" % [title, line.line_name, line.info.missions[departures[0][1].x].vers, Metro.countdown(wait)]
	return {"action": "attendre", "text": text + "   —   N : attendre"} if wait > AHEAD + 10.0 else {"action": "", "text": text}


## Avance l'horloge jusqu'à l'approche de la prochaine rame, ou de l'arrêt suivant. Retourne le lieu à charger.
func skip() -> Vector3:
	var seconds: float
	var there := player.global_position
	if boarded:
		var stop: Array = mission(boarded).arrets[next_stop()]
		seconds = stop[1] - line.moment(boarded.run, railway.time)
		there = line.point(line.stations[int(stop[0])].s)
	else:
		var at := line.stop_at(player.global_position)
		seconds = line.next_departures(at[0], at[1], railway.time)[0][0]
	railway.time = fposmod(railway.time + maxf(seconds - AHEAD, 0.0), MetroLine.DAY)
	return there


func update_boards() -> void:
	for screen: Array in line.screens:
		var label: Label3D = screen[2]
		if label.global_position.distance_to(city.streamer.focus) > 80.0:
			continue
		var rows := ["%s   %s" % [line.line_name, Timetable.clock(railway.time)]]
		for departure: Array in line.next_departures(screen[0], screen[1], railway.time).slice(0, 2):
			rows.append("%s   %s" % [String(line.info.missions[departure[1].x].vers).left(22), Metro.countdown(departure[0])])
		if rows.size() == 1:
			rows.append("Arrivée seulement")
		label.text = "\n".join(rows)
