extends RefCounted
## Parcours automatique avec les vraies commandes du joueur : suit des rues, tombe à l'eau, s'arrête aux limites.

const STREETS := ["Pont Bonaparte", "Rue Saint Jean", "Rue du Boeuf", "Quai Fulchiron", "Pont Alphonse Juin", "Montée Saint Barthélémy",
	"Place de Fourvière", "Montée du Chemin Neuf", "Place Bellecour", "Quai Saint Antoine",
	"Rue de la République", "Place des Terreaux", "Montée de la Grande Côte", "Boulevard de la Croix Rousse",
	"Quai Pierre Scize", "Grande Rue de Vaise"]
# Les altitudes des rues (BD TOPO) et du relief (LiDAR) diffèrent jusqu'à 5 m montée du Chemin Neuf
const HEIGHT_TOLERANCE := 5.0
const MAX_POINTS_PER_STREET := 12

var main: Node
var player: Player
var failures := 0


func run(game: Node) -> bool:
	main = game
	player = game.player
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	await wait(1.0)
	check(player.is_on_floor(), "au sol au départ %s" % player.global_position)
	if "--train" in OS.get_cmdline_user_args():
		await take_train()
		return report()
	if "--tram" in OS.get_cmdline_user_args():
		await take_tram()
		return report()
	if "--metro" in OS.get_cmdline_user_args():
		await take_metro()
		return report()
	await screenshot("depart")
	await show_characters()
	if main.zone_name == "lyon":
		for street: String in STREETS:
			await follow(street)
		await fall_in_water()
	else:
		var names := {}
		for street: Array in main.city.streets:
			if street[1].size() > 4 and Vector2(street[1][0].x - player.global_position.x, street[1][0].z - player.global_position.z).length() < 600:
				names[street[0]] = true
		for street: String in names.keys().slice(0, 8):
			await follow(street)
	await reach_limit()
	await cross_city()
	await take_train()
	await take_tram()
	await take_metro()
	return report()


func report() -> bool:
	print("ESSAI : %s" % ("réussi" if failures == 0 else "%d échec(s)" % failures))
	return failures == 0


func check(ok: bool, text: String) -> void:
	print("%s %s" % ["OK   " if ok else "ÉCHEC", text])
	if not ok:
		failures += 1


func teleport(point: Vector3) -> void:
	if not main.city.has_ground(point, 20.0):
		await main.load_around(point)
	player.place(main.ground_below(point))


func wait(seconds: float) -> void:
	for i in int(seconds * Engine.physics_ticks_per_second):
		await main.get_tree().physics_frame


func screenshot(label: String) -> void:
	for i in 3:
		await main.get_tree().process_frame
	await RenderingServer.frame_post_draw
	main.get_viewport().get_texture().get_image().save_png("%s/rendus/jeu_essai_%s.png" % [main.city.data_dir, label])


## Chaque personnage vu de face, puis en marche et en course.
func show_characters() -> void:
	var names := Character.available(main.city.data_dir)
	check(names.size() > 0, "%d personnages disponibles" % names.size())
	var camera := Camera3D.new()
	camera.fov = 30
	main.add_child(camera)
	camera.make_current()
	for i in names.size():
		for pose: Array in [["face", 0.0], ["marche", Player.WALK_SPEED], ["course", Player.RUN_SPEED]]:
			var moving: bool = pose[1] > 0.0
			if moving:
				Input.action_press("avancer")
				if pose[0] == "course":
					Input.action_press("courir")
				await wait(0.9)
			var p := player.global_position
			var forward := -player.body.global_basis.z
			var from := forward.cross(Vector3.UP) * -3.8 if moving else forward * 3.8
			camera.global_position = p + from + Vector3.UP * 1.3
			camera.look_at(p + Vector3.UP * 0.95)
			await screenshot("perso_%s_%s" % [main.character, pose[0]])
			Input.action_release("avancer")
			Input.action_release("courir")
			await wait(0.4)
		player.place(main.ground_below(main.city.zone.start + Vector3.UP * 5), main.city.zone.start_yaw)
		main.choose_character(1)
		await wait(0.3)
	camera.queue_free()
	player.camera.make_current()


## Court tout droit vers le point. Retourne faux s'il n'est pas atteint dans le temps prévu.
func run_to(target: Vector3, tolerance := 1.5) -> bool:
	var flat := func() -> float: return Vector2(target.x - player.global_position.x, target.z - player.global_position.z).length()
	var left := int((flat.call() / Player.RUN_SPEED * 1.5 + 1.0) * Engine.physics_ticks_per_second)
	Input.action_press("avancer")
	Input.action_press("courir")
	while flat.call() > tolerance and left > 0:
		var d := target - player.global_position
		player.arm.rotation.y = atan2(-d.x, -d.z)
		await main.get_tree().physics_frame
		left -= 1
	Input.action_release("avancer")
	Input.action_release("courir")
	return flat.call() <= tolerance


func follow(street: String) -> void:
	var total := 0
	var reached := 0
	var shot := false
	for item: Array in main.city.streets:
		if item[0].to_lower().replace("-", " ") != street.to_lower().replace("-", " "):
			continue
		var line: PackedVector3Array = item[1]
		var inside := Array(line).filter(func(p: Vector3) -> bool: return main.city.covers(p))
		# Certains tronçons relient une rue basse au pont du dessus par une rampe impossible
		var steep := range(inside.size() - 1).any(func(i: int) -> bool:
			return absf(inside[i + 1].y - inside[i].y) > 0.39 * Vector2(inside[i + 1].x - inside[i].x, inside[i + 1].z - inside[i].z).length())
		if steep or inside.size() < 2 or total >= MAX_POINTS_PER_STREET:
			continue
		await teleport(inside[0] + Vector3.UP * 3)
		await wait(0.3)
		for p: Vector3 in inside.slice(1):
			total += 1
			if await run_to(p) and absf(player.global_position.y - p.y) < HEIGHT_TOLERANCE:
				reached += 1
			else:
				print("       bloqué vers %s, joueur en %s" % [p, player.global_position])
				await teleport(p + Vector3.UP * 3)
		if not shot:
			shot = true
			await screenshot(street.to_snake_case())
	if total == 0:
		print("IGNORÉE %s : absente de la zone ou altitudes de rue incohérentes" % street)
		return
	check(reached == total, "%s : %d / %d points atteints" % [street, reached, total])


func fall_in_water() -> void:
	await teleport(main.city.zone.start + Vector3.UP * 5)
	await wait(1.5)
	var dry := player.last_dry
	var fell := [false]
	player.fell_in_water.connect(func() -> void: fell[0] = true, CONNECT_ONE_SHOT)
	# Milieu de la Saône, 40 m au nord du pont Bonaparte
	player.global_position = Vector3(150, main.water.level + 2.0, 40)
	await wait(3.0)
	check(fell[0] and player.global_position.distance_to(dry) < 1.0, "chute dans l'eau, retour sur la berge")


func reach_limit() -> void:
	var edge: float = main.city.limits.end.x  # bord est de Lyon
	await teleport(Vector3(edge - 4, 180, 300))
	await wait(0.5)
	await run_to(Vector3(edge + 20, 0, 300))
	check(player.global_position.x < edge and player.global_position.y > -5, "arrêt au bord de la zone")


## Vole d'un bout à l'autre sans écran de chargement, à la vitesse d'une voiture, et mesure les à-coups.
func cross_city() -> void:
	const SPEED := 14.0
	var area := Rect2(-1940, -2440, 2880, 2880)  # la zone de Lyon
	var from := Vector3(area.position.x, 130, area.end.y)
	var to := Vector3(area.end.x, 130, area.position.y)
	await teleport(from)
	player.set_flying(true)
	var frames: Array[float] = []
	var late := 0
	var travelled := 0.0
	var last := Time.get_ticks_usec()
	var video := 0.0
	while travelled < minf(from.distance_to(to), 1500.0):
		await main.get_tree().process_frame
		var now := Time.get_ticks_usec()
		frames.append((now - last) / 1000.0)
		last = now
		travelled += SPEED * frames[-1] / 1000.0
		player.global_position = from.move_toward(to, travelled)
		late += 0 if main.city.has_ground(player.global_position, 2.0) else 1
		video = maxf(video, RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED) / 1e6)
	player.set_flying(false)
	frames.sort()
	print("Traversée : %.0f m, %.0f images/s en moyenne, 1 %% des images au-delà de %.0f ms, pire %.0f ms, mémoire vidéo %.0f Mo au plus" % [
		travelled, frames.size() * 1000.0 / frames.reduce(func(a: float, b: float) -> float: return a + b),
		frames[int(frames.size() * 0.99)], frames[-1], video])
	check(late == 0, "sol toujours chargé sous le joueur (%d images en retard)" % late)


func press(key: Key) -> void:
	var event := InputEventKey.new()
	event.keycode = key
	event.pressed = true
	Input.parse_input_event(event)
	await wait(0.2)


func wait_until(condition: Callable, seconds: float) -> bool:
	for i in int(seconds * Engine.physics_ticks_per_second):
		if condition.call():
			return true
		await main.get_tree().physics_frame
	return false


func action() -> String:
	return main.offer.get("action", "")


## Attend le train à quai, monte, roule jusqu'à l'autre bout de la ligne et descend.
func take_train() -> void:
	var railway: Railway = main.railway
	check_trains(railway)
	var count := railway.timetable.stations.size()
	var from := 0 if main.zone_name == "lyon" else count - 1
	var to := count - 1 - from
	for station in count:  # chaque quai est accessible et solide
		var at := railway.edge(railway.timetable.stations[station].s + 12, railway.slabs(station)[0], 1.2)
		await teleport(at + Vector3.UP * 0.5)
		await wait(0.6)
		check(player.is_on_floor() and absf(player.global_position.y - at.y) < 0.3 and railway.station_at(player.global_position) == station,
			"quai de %s, écart de hauteur %.2f m" % [railway.name_of(station), player.global_position.y - at.y])
		await screenshot("gare_%d" % station)
	# Le quai du bon sens : le premier vers Fleurieux, le dernier vers Lyon
	var slabs := railway.slabs(from)
	var slab: Dictionary = slabs[0 if from == 0 else slabs.size() - 1]
	await teleport(railway.edge(railway.timetable.stations[from].s + 2.0, slab, 1.0) + Vector3.UP * 0.5)
	await wait(0.5)
	check(action() in ["attendre", "monter"], "départ annoncé : « %s »" % main.offer.get("text", ""))
	if action() == "attendre":
		await press(KEY_N)
	check(await wait_until(func() -> bool: return main.playing and action() != "attendre", 90.0), "attente passée")
	var ready := func() -> bool:
		# Se placer devant la porte ouverte la plus proche, comme le ferait un joueur
		for run: Timetable.Run in railway.trains:
			var place := railway.timetable.locate(run, railway.time)
			if place.get("stop", -1) >= 0 and run.stops[place.stop][0] == from and run.direction == (1 if from == 0 else -1):
				var train: Train = railway.trains[run]
				player.global_position = train.place_inside(Train.door_positions()[3], railway.platform_side(run, place.stop) * 2.4).origin + Vector3.UP * 0.1
		return action() == "monter"
	check(await wait_until(ready, 60.0), "porte ouverte à quai")
	await screenshot("train_a_quai")
	await press(KEY_E)
	check(railway.boarded != null and player.vehicle, "montée à bord")
	if railway.boarded == null:
		return
	await wait(1.0)
	await screenshot("train_interieur")
	await ride_along(railway, 120.0)
	var stops := 0
	while railway.boarded and stops < count + 2:
		if not await wait_until(func() -> bool: return action() in ["suivante", "descendre"] and main.playing, 60.0):
			break
		if action() == "descendre":
			var station: int = railway.boarded.stops[railway.timetable.locate(railway.boarded, railway.time).stop][0]
			print("       arrêt à %s à %s" % [railway.name_of(station), Timetable.clock(railway.time)])
			if station == to:
				break
		stops += 1
		await press(KEY_N)
		await wait_until(func() -> bool: return main.playing and action() == "suivante", 60.0)
		await screenshot("train_vers_%d" % stops)
		await wait_until(func() -> bool: return action() == "descendre", 60.0)
	await press(KEY_E)
	await wait(1.0)
	check(railway.boarded == null and railway.station_at(player.global_position) == to and player.is_on_floor(),
		"descente à %s, joueur en %s" % [railway.name_of(to), player.global_position])
	await screenshot("train_arrivee")


## Laisse rouler le train sans saut et mesure les à-coups.
func ride_along(railway: Railway, seconds: float) -> void:
	var frames: Array[float] = []
	var last := Time.get_ticks_usec()
	var from := player.global_position
	var start := last
	while Time.get_ticks_usec() - start < seconds * 1e6:
		await main.get_tree().process_frame
		var now := Time.get_ticks_usec()
		frames.append((now - last) / 1000.0)
		last = now
	frames.sort()
	print("Voyage : %.0f m, %.0f images/s en moyenne, 1 %% des images au-delà de %.0f ms, pire %.0f ms, mémoire vidéo %.0f Mo" % [
		from.distance_to(player.global_position), frames.size() / seconds, frames[int(frames.size() * 0.99)], frames[-1],
		RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED) / 1e6])


## Deux trains ne doivent jamais se toucher ni dépasser la vitesse de la ligne, sur toute la journée.
func check_trains(railway: Railway) -> void:
	var fastest := 0.0
	var clashes := {}
	var before := {}
	for minute_tenth in 8640:
		var time := minute_tenth * 10.0
		var places: Array = []
		for run in railway.timetable.runs:
			var place := railway.timetable.locate(run, time)
			if place.is_empty():
				before.erase(run)
				continue
			if run in before:
				fastest = maxf(fastest, absf(place.s - before[run]) / 10.0)
			before[run] = place.s
			places.append([run, place.s])
		for i in places.size():
			for j in i:
				if absf(places[i][1] - places[j][1]) < 2 * Train.HALF:
					var a := railway.track.point(places[i][1], railway.way(places[i][0]))
					var b := railway.track.point(places[i][1], railway.way(places[j][0]))
					if a.distance_to(b) < 3.0:
						clashes["%s et %s" % [places[j][0].number, places[i][0].number]] = "%s, s = %.0f" % [Timetable.clock(time), places[i][1]]
	check(fastest <= Timetable.TOP_SPEED + 0.1, "vitesse maximale %.0f km/h" % (fastest * 3.6))
	check(clashes.is_empty(), "aucun train n'en touche un autre (%d cas) %s" % [clashes.size(), str(clashes).left(600)])


# ---------------------------------------------------------------- Tramway

## Chaque quai, puis un voyage dans les deux sens, la fin de la ligne et la marche sur la voie.
func take_tram() -> void:
	var tram: Tramway = main.tramway
	if tram.line == null:
		check(false, "tramway préparé")
		return
	var line := tram.line
	check_metro(line)
	var last := line.stations.size() - 1
	for station in last + 1:
		for way in 2:
			var at := line.edge(station, way, 10.0, line.width(station, way) / 2)
			await teleport(at + Vector3.UP * 0.5)
			await wait(0.6)
			var gap := player.global_position.y - at.y
			check(player.is_on_floor() and absf(gap) < 0.2 and line.stop_at(player.global_position) == [station, way],
				"quai de %s, voie %d, écart de hauteur %.2f m : « %s »" % [line.stations[station].nom, way, gap, main.offer.get("text", "")])
			if way == 0:
				player.arm.rotation.y = atan2(-line.right(line.stations[station].s).z, line.right(line.stations[station].s).x) + 0.5
				await screenshot("tram_quai_%d" % station)
	# Du trottoir au quai et sur la voie, à pied
	var walk := line.stations.find_custom(func(station: Dictionary) -> bool: return station.nom == "Guillotière")
	await teleport(line.edge(walk, 0, line.half + 9.0, 0.5) + Vector3.UP)
	check(await run_to(line.edge(walk, 0, 12.0, 1.0)) and player.is_on_floor(), "montée sur le quai à pied")
	check(await run_to(line.edge(walk, 1, 12.0, 1.0)) and line.stop_at(player.global_position) == [walk, 1], "traversée des voies à pied")
	await check_clearance(line)
	await ride_tram(tram, 0, last, 0)
	await ride_tram(tram, last, 0, 1)
	if await catch_tram(tram, last - 1, 0):
		await press(KEY_N)
		check(await wait_until(func() -> bool: return main.playing and tram.boarded.is_empty(), 90.0), "fin de la ligne construite : déposé sur le quai")
		await wait(0.8)
		check(player.is_on_floor() and line.stop_at(player.global_position) == [last, 0], "       debout sur le quai")
	for view: Array in [["pont", 60.0, 250.0], ["tremie", 3130.0, 3200.0], ["rue", 1450.0, 1400.0]]:
		await look_at_tram(tram, view[0], view[1], view[2])


## Rien ne doit se trouver dans le gabarit des rames, tout le long de la ligne.
func check_clearance(line: TramLine) -> void:
	var box := PhysicsShapeQueryParameters3D.new()
	box.shape = BoxShape3D.new()
	box.shape.size = Vector3(2.6, 2.6, 4.8)
	var blocked := []
	var s := 5.0
	while s < line.length - 5.0:
		if not main.city.has_ground(line.center(s), 20.0):
			await main.load_around(line.center(s))
			await wait(0.1)
		for way in 2:
			var ahead := line.point(s + 1.0, way) - line.point(s - 1.0, way)
			box.transform = Transform3D(Basis.looking_at(ahead), line.point(s, way) + Vector3.UP * 1.85)
			var hits := player.get_world_3d().direct_space_state.intersect_shape(box).filter(func(hit: Dictionary) -> bool: return hit.collider != player)
			if hits:
				blocked.append("%d (voie %d, %s en %s)" % [s, way, hits[0].collider.get_parent().name, line.point(s, way)])
		s += 5.0
	check(blocked.is_empty(), "voie dégagée sur %.0f m, obstacles à s = %s" % [line.length, str(blocked)])


func catch_tram(tram: Tramway, from: int, way: int) -> bool:
	var line := tram.line
	await teleport(line.edge(from, way, 2.0, 1.0) + Vector3.UP * 0.5)
	await wait(0.5)
	if action() == "attendre":
		await press(KEY_N)
	await wait_until(func() -> bool: return main.playing, 60.0)
	var ready := func() -> bool:
		for entry: Dictionary in tram.trains.values():
			var info := tram.mission(entry)
			if entry.stop >= 0 and int(info.arrets[entry.stop][0]) == from and int(info.voie) == way:
				player.global_position = entry.train.place_inside(Train.door_positions()[3], 2.3).origin + Vector3.UP * 0.1
		return action() == "monter"
	check(await wait_until(ready, 90.0), "%s : rame à quai" % line.stations[from].nom)
	await screenshot("tram_a_quai_%d" % way)
	await press(KEY_E)
	check(not tram.boarded.is_empty() and player.vehicle, "       montée à bord")
	return not tram.boarded.is_empty()


func ride_tram(tram: Tramway, from: int, to: int, way: int) -> void:
	if not await catch_tram(tram, from, way):
		return
	await wait(12.0)
	await screenshot("tram_interieur_%d" % way)
	var line := tram.line
	for i in 2 * line.stations.size():
		if not await wait_until(func() -> bool: return main.playing and action() in ["suivante", "descendre"], 60.0):
			break
		if action() == "descendre" and int(tram.mission(tram.boarded).arrets[tram.boarded.stop][0]) == to:
			break
		await press(KEY_N)
		await wait_until(func() -> bool: return main.playing and action() == "suivante", 60.0)
		await wait_until(func() -> bool: return main.playing and action() == "descendre", 60.0)
	await press(KEY_E)
	await wait(0.8)
	check(tram.boarded.is_empty() and line.stop_at(player.global_position) == [to, way] and player.is_on_floor(),
		"de %s à %s, joueur en %s" % [line.stations[from].nom, line.stations[to].nom, player.global_position])


## Vue fixe depuis la voie, au moment où une rame arrive face à la caméra.
func look_at_tram(tram: Tramway, label: String, from: float, toward: float) -> void:
	var line := tram.line
	await main.load_around(line.center(from))
	var direction := signf(toward - from)
	for k in 7200:  # avance l'heure jusqu'à ce qu'une rame soit à l'endroit visé
		main.railway.time = fposmod(main.railway.time + 1.0, MetroLine.DAY)
		if line.active(main.railway.time).any(func(run: Vector2i) -> bool:
				var place := line.locate(run, main.railway.time)
				return not place.is_empty() and absf(place.s - toward) < 8.0 and signf(line.info.missions[run.x].sens) == -direction):
			break
	var camera := Camera3D.new()
	camera.far = 5000
	camera.fov = 60
	main.add_child(camera)
	camera.global_position = line.center(from) + Vector3.UP * 3.2 + line.right(from) * 4.0
	camera.look_at(line.center(toward) + Vector3.UP * 1.5)
	camera.make_current()
	await wait(0.2)
	await screenshot("tram_%s" % label)
	camera.queue_free()
	player.camera.make_current()


# ---------------------------------------------------------------- Métro

func take_metro() -> void:
	var metro: Metro = main.metro
	if metro.lines.is_empty():
		check(false, "métro préparé")
		return
	for line in metro.lines:
		check_metro(line)
	var seen := {}
	for kiosk: Dictionary in metro.kiosks:
		if "--rames" in OS.get_cmdline_user_args() and not kiosk.line.is_central(kiosk.station):
			continue  # essai court : seulement les stations à quai central
		if "--acces" in OS.get_cmdline_user_args() or "%s (%s)" % [kiosk.line.stations[kiosk.station].nom, kiosk.line.line_name] not in seen:
			await visit(metro, kiosk, seen)
	if "--acces" in OS.get_cmdline_user_args():
		return
	await ride_metro(metro, "D", "Gare de Vaise", "Bellecour", 0)
	await ride_metro(metro, "D", "Bellecour", "Vieux Lyon", 1)
	await ride_metro(metro, "D", "Valmy", "Gare de Vaise", 1)
	await ride_metro(metro, "C", "Hénon", "Hôtel de Ville", 1)
	await ride_metro(metro, "A", "Bellecour", "Hôtel de Ville", 0)
	await ride_metro(metro, "F2", "Vieux Lyon", "Fourvière", -1)
	await ride_metro(metro, "F1", "Saint-Just", "Vieux Lyon", -1)
	await stay_on_funicular(metro)
	await overrun(metro)


## Entre par un accès ; la première fois, marche jusqu'aux deux quais ; puis ressort par le même accès.
func visit(metro: Metro, kiosk: Dictionary, seen: Dictionary) -> void:
	var line: MetroLine = kiosk.line
	var name_: String = "%s (%s)" % [line.stations[kiosk.station].nom, line.line_name]
	var front := metro.front_of(kiosk)
	await teleport(front + Vector3.UP * 2)
	await wait(0.5)
	var gap: float = player.global_position.y - kiosk.place.y
	check(action() == "entrer" and player.is_on_floor() and absf(gap) < 1.0, "accès %s en %s, écart de hauteur %.2f m" % [name_, front, gap])
	# La sortie doit donner sur un espace ouvert, pas au milieu d'un bâtiment
	var box := PhysicsShapeQueryParameters3D.new()
	box.shape = BoxShape3D.new()
	box.shape.size = Vector3(2.2, 1.4, 2.2)
	box.transform = Transform3D(Basis.looking_at(kiosk.out), kiosk.place + Vector3.UP * 1.9)
	var walls := player.get_world_3d().direct_space_state.intersect_shape(box).filter(func(hit: Dictionary) -> bool: return main.city.is_ancestor_of(hit.collider))
	check(walls.is_empty(), "       accès hors des murs, position %s" % [str([kiosk.place.x + City.ORIGIN.x, City.ORIGIN.y - kiosk.place.z])])
	var sight := PhysicsRayQueryParameters3D.create(front + Vector3.UP * 1.4, kiosk.place + Vector3.UP * 1.4)
	var seen_first := player.get_world_3d().direct_space_state.intersect_ray(sight)
	check(seen_first.is_empty() or not main.city.is_ancestor_of(seen_first.collider), "       porte visible de devant")
	var free := 0
	for k in 16:
		var ray := PhysicsRayQueryParameters3D.create(front + Vector3.UP * 1.5, front + Vector3.UP * 1.5 + Vector3.FORWARD.rotated(Vector3.UP, TAU * k / 16) * 12)
		free += 1 if player.get_world_3d().direct_space_state.intersect_ray(ray).is_empty() else 0
	check(free >= 3, "       dégagement devant l'accès : %d directions sur 16" % free)
	if "--acces" in OS.get_cmdline_user_args():  # contrôle rapide : sans marcher dans les stations
		seen[name_] = true
	if name_ not in seen:
		player.arm.rotation.y = atan2(kiosk.out.x, kiosk.out.z)
		await screenshot("acces_%s" % name_.to_snake_case().validate_filename())
	await press(KEY_E)
	await wait(0.4)
	check(metro.underground and metro.here() == [line, kiosk.station] and player.is_on_floor(), "       descente")
	if name_ not in seen:
		seen[name_] = true
		var stair := 0.0 if line.is_central(kiosk.station) else 6.3
		for way in 2:
			var side := 1.0 if way == 0 else -1.0
			var quay := line.stand(kiosk.station, way)
			for p: Vector2 in [Vector2(2, 0), Vector2(4, side * stair), Vector2(16, side * stair), Vector2(17, quay), Vector2(2, quay)]:
				if not await run_to(line.spot(kiosk.station, p.x, p.y, 0), 0.5):
					check(false, "       bloqué vers %s en %s, vitesse %s, commande %s, à bord %s, vol %s, sol %s" % [p, line.local(kiosk.station, player.global_position),
						player.velocity, Input.get_vector("gauche", "droite", "avancer", "reculer"), player.vehicle, player.flying, player.is_on_floor()])
			await wait(0.3)
			if way == 0 and line.is_central(kiosk.station):
				player.arm.rotation.y = atan2(-line.right(line.stations[kiosk.station].s).z, line.right(line.stations[kiosk.station].s).x) + 0.3
				await screenshot("quai_central_%s" % name_.to_snake_case().validate_filename())
			check(player.is_on_floor() and absf(line.local(kiosk.station, player.global_position).z - MetroLine.PLATFORM) < 0.15,
				"       quai atteint à pied : « %s »" % main.offer.get("text", ""))
			for p: Vector2 in [Vector2(17, quay), Vector2(16.5, side * stair), Vector2(4.5, side * stair), Vector2(3, 0)]:
				await run_to(line.spot(kiosk.station, p.x, p.y, 0), 0.5)
	for door: Dictionary in metro.doors:
		if is_same(door.get("kiosk"), kiosk):
			if not await run_to(door.place):
				print("       bloqué en %s" % line.local(kiosk.station, player.global_position))
	await wait(0.2)
	if action() != "porte":
		print("       joueur en %s" % line.local(kiosk.station, player.global_position))
	check(action() == "porte", "       porte de sortie : « %s »" % main.offer.get("text", ""))
	await press(KEY_E)
	await wait_until(func() -> bool: return main.playing and not metro.underground, 30.0)
	await wait(0.5)
	check(not metro.underground and player.global_position.distance_to(front) < 2.0, "       remontée")
	if metro.underground:
		metro.surface(kiosk, front)


func metro_at(metro: Metro, line_name: String, station_name: String) -> Dictionary:
	for kiosk: Dictionary in metro.kiosks:
		if kiosk.line.line_name == line_name and kiosk.line.stations[kiosk.station].nom == station_name:
			return kiosk
	return {}


## Se rend sur un quai et monte dans la première rame. way : -1 pour le quai où l'attente est la plus courte.
func catch_metro(metro: Metro, line_name: String, station_name: String, way: int) -> bool:
	var kiosk := metro_at(metro, line_name, station_name)
	var line: MetroLine = kiosk.line
	var station: int = kiosk.station
	if not metro.underground:
		metro.enter(kiosk)
	if way < 0:
		var waits := [0, 1].map(func(w: int) -> float: return line.next_departures(station, w, main.railway.time)[0][0])
		way = 0 if waits[0] <= waits[1] else 1
	player.place(line.spot(station, 0.0, line.stand(station, way), MetroLine.PLATFORM + 0.1))
	await wait(0.3)
	if action() == "attendre":
		await press(KEY_N)
	var ready := func() -> bool:
		for entry: Dictionary in metro.trains.values():
			if entry.line == line and entry.stop >= 0 and int(metro.mission(entry).voie) == way:
				var door: float = entry.train.door_positions()[2]
				player.global_position = entry.train.place_inside(door, metro.platform_side(entry) * 2.3).origin
		return action() == "monter"
	check(await wait_until(ready, 60.0), "%s à %s : rame à quai" % [line_name, station_name])
	if "--rames" in OS.get_cmdline_user_args():
		player.arm.rotation.y += PI / 3
		await screenshot("quai_%s_%d" % [line_name, way])
	await press(KEY_E)
	check(not metro.boarded.is_empty() and player.vehicle, "       montée à bord")
	return not metro.boarded.is_empty()


func ride_metro(metro: Metro, line_name: String, from: String, to: String, way: int) -> void:
	if not await catch_metro(metro, line_name, from, way):
		return
	await wait(8.0)
	await screenshot("metro_%s" % line_name)
	var line: MetroLine = metro.boarded.line
	for i in 12:
		if not await wait_until(func() -> bool: return action() in ["suivante", "descendre"], 60.0):
			break
		if action() == "descendre" and line.stations[int(metro.mission(metro.boarded).arrets[metro.boarded.stop][0])].nom == to:
			break
		await press(KEY_N)
		await wait_until(func() -> bool: return action() == "descendre", 40.0)
	await press(KEY_E)
	await wait(0.8)
	var at := metro.here()
	check(metro.boarded.is_empty() and at.size() == 2 and at[0] == line and line.stations[at[1]].nom == to and player.is_on_floor(),
		"%s de %s à %s : arrivé à « %s »" % [line_name, from, to, metro.place_name()])


## À bord d'un funiculaire arrivé au terminus, on repart avec lui sans descendre.
func stay_on_funicular(metro: Metro) -> void:
	if not await catch_metro(metro, "F2", "Vieux Lyon", -1):
		return
	var direction: int = int(metro.mission(metro.boarded).sens)
	for i in 2:
		await press(KEY_N)
		await wait_until(func() -> bool: return action() == "descendre", 60.0)
		await wait(1.0)
	check(not metro.boarded.is_empty() and int(metro.mission(metro.boarded).sens) == direction, "funiculaire : aller et retour sans descendre")
	await press(KEY_E)
	await wait(0.5)


## Sans descendre au dernier arrêt construit, on est déposé sur le quai.
func overrun(metro: Metro) -> void:
	if not await catch_metro(metro, "A", "Cordeliers", 0):
		return
	await press(KEY_N)
	check(await wait_until(func() -> bool: return metro.boarded.is_empty(), 90.0), "fin de la ligne construite : déposé à « %s »" % metro.place_name())
	await wait(0.5)
	check(player.is_on_floor() and not player.vehicle, "       debout sur le quai")
	var at := metro.here()
	player.place(at[0].spot(at[1], -3, 0, 1.5))
	await wait(1.0)
	check(at[0].local(at[1], player.global_position).z > 0.8 and player.is_on_floor(), "chute sur les voies : retour sur le quai")
	main.go_to_start()
	await wait_until(func() -> bool: return main.playing and not metro.underground, 60.0)
	await wait(1.0)
	check(not metro.underground and main.city.visible and player.is_on_floor(), "retour au départ du jeu depuis le métro")


## Deux rames ne se touchent jamais et ne dépassent pas la vitesse de la ligne, sur toute la journée.
func check_metro(line: MetroLine) -> void:
	var fastest := 0.0
	var clashes := 0
	var before := {}
	for tick in 17280:
		var time := tick * 5.0
		var now := {}
		for run in line.active(time):
			var place := line.locate(run, time)
			if place:
				now[run] = place.s
				if run in before:
					fastest = maxf(fastest, absf(place.s - before[run]) / 5.0)
		var runs := now.keys()
		for i in runs.size():
			for j in i:
				if line.info.missions[runs[i].x].voie == line.info.missions[runs[j].x].voie and absf(now[runs[i]] - now[runs[j]]) < 2 * line.half - 4:
					clashes += 1
		before = now
	check(fastest <= line.info.vitesse + 0.5 and clashes == 0, "ligne %s : %.0f km/h au plus, %d rames trop proches" % [line.line_name, fastest * 3.6, clashes])
