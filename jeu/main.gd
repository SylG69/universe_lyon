extends Node3D
## Point d'entrée : charge la ville puis lance la partie.
## godot --path jeu                  jouer
## godot --path jeu -- --zone fleurieux    commencer à Fleurieux, ou « tramway » : place Gabriel Péri (lieux de City.STARTS)
## godot --path jeu -- --captures    enregistrer des vues dans data/rendus/
## --sans-lod, avec tout le reste : géométrie complète à toute distance, pour juger l'effet de la simplification
## godot --path jeu -- --essai       parcours automatique de contrôle (essai.gd) ; avec --train, --tram ou --metro, une partie seulement


var city := City.new()
var ambiance := Ambiance.new()
var water := Water.new()
var hud := Hud.new()
var player := Player.new()
var horizon := Horizon.new()
var railway := Railway.new()
var metro := Metro.new()
var tramway := Tramway.new()
var playing := false
var character := ""
var zone_name := "lyon"
var offer := {}  # action possible dans les gares et les trains


func _ready() -> void:
	var arguments := OS.get_cmdline_user_args()
	if "--zone" in arguments:
		zone_name = arguments[(arguments.find("--zone") + 1) % arguments.size()]
		if zone_name not in City.STARTS:
			push_error("Zone inconnue : %s. Zones : %s" % [zone_name, ", ".join(City.STARTS.keys())])
			get_tree().quit(1)
			return
	if "--sans-lod" in arguments:
		get_viewport().mesh_lod_threshold = 0.0
	city.zone = City.STARTS[zone_name]
	player.city = city
	add_child(ambiance)
	add_child(city)
	add_child(hud)
	if not await load_city():
		return
	var mode := OS.get_cmdline_user_args()
	if "--captures" in mode:
		hud.hide()
		await load("res://captures_fleurieux.gd" if zone_name == "fleurieux" else "res://captures.gd").new().run(self)
		player.free()
		get_tree().quit()
		return
	start_game("--essai" not in mode)
	if "--essai" in mode:
		var ok: bool = await load("res://essai.gd").new().run(self)
		get_tree().quit(0 if ok else 1)


func load_city() -> bool:
	var found := city.find_tiles()
	if found.is_empty():
		return fail("Aucune tuile dans %s.\nVoir docs/PIPELINE.md pour les générer." % city.data_dir)
	var missing := found.keys().filter(func(path: String) -> bool:
		return TileCache.read(TileCache.folder(city.data_dir, path)).is_empty())
	for i in missing.size():
		hud.loading_text.text = "Préparation des tuiles, une seule fois… %d / %d" % [i + 1, missing.size()]
		print("Préparation %d / %d : %s" % [i + 1, missing.size(), missing[i].get_file()])
		await get_tree().process_frame
		await get_tree().process_frame
		if not TileCache.build(city.data_dir, missing[i]):
			return fail("Tuile illisible : %s\nVoir docs/PIPELINE.md pour la générer." % missing[i])

	add_child(water)
	water.setup(ambiance.environment)
	city.set_focus(start_point())
	for path: String in found:
		var added := city.add_tile(path, found[path])
		if found[path].mirror:
			added.scene_ready.connect(func(tile: CityTile) -> void:
				var mesh := tile.get_child(0).get_node_or_null("Water")
				if mesh:
					water.add_mesh(mesh))
	city.load_streets()
	city.find_bridge_ends()
	add_child(horizon)
	horizon.set_process(horizon.setup(city))
	add_child(railway)
	railway.set_process(railway.setup(city))
	add_child(metro)
	metro.set_process(metro.setup(city, railway))
	add_child(tramway)
	tramway.set_process(tramway.setup(city, railway))
	await wait_for_city()
	hud.loading.hide()
	return true


## Attend que tout soit chargé autour du point courant.
func wait_for_city() -> void:
	city.streamer.budget = 100000
	city.refresh()
	while city.progress() < 1.0:
		hud.loading_text.text = "Chargement de %s… %d %%" % [zone_name.capitalize(), 100 * city.progress()]
		await get_tree().process_frame
	city.streamer.budget = Streamer.APPLY_BUDGET_USEC
	await get_tree().create_timer(0.3).timeout
	city.refresh()
	print("Ville prête à %.1f s, mémoire vidéo %.0f Mo" % [Time.get_ticks_msec() / 1000.0,
		RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED) / 1e6])


func start_point() -> Vector3:
	var save := ConfigFile.new()
	if "--essai" not in OS.get_cmdline_user_args() and "--zone" not in OS.get_cmdline_user_args() and save.load(save_path()) == OK:
		return save.get_value("joueur", "position")
	return city.zone.start


func _process(_delta: float) -> void:
	if not playing:
		return
	city.set_focus(player.global_position)
	offer = metro.offer()
	if railway.boarded:
		offer = railway.offer()
	elif tramway.line and not metro.underground and (offer.is_empty() or tramway.boarded):
		offer = tramway.offer()
	if offer.is_empty() and not metro.underground and railway.is_processing():
		offer = railway.offer()
	if railway.is_processing() or metro.is_processing() or tramway.line:
		hud.offer.text = offer.get("text", "")
		hud.clock.text = Timetable.clock(railway.time)


func fail(text: String) -> bool:
	push_error(text)
	hud.loading_text.text = text
	if "--captures" in OS.get_cmdline_user_args() or "--essai" in OS.get_cmdline_user_args():
		get_tree().quit(1)  # contrôles automatiques : ne pas attendre devant l'écran d'erreur
	return false


func start_game(resume: bool) -> void:
	player.water_level = water.level
	player.process_mode = Node.PROCESS_MODE_PAUSABLE
	add_child(player)
	var save := ConfigFile.new()
	if resume and "--zone" not in OS.get_cmdline_user_args() and save.load(save_path()) == OK:
		player.place(save.get_value("joueur", "position") + Vector3.UP * 0.1, save.get_value("joueur", "direction"))
		character = save.get_value("joueur", "personnage", "")
	else:
		go_to_start()
	choose_character(0)
	player.character_change_requested.connect(choose_character.bind(1))
	player.fell_in_water.connect(hud.show_message.bind("Plouf ! Retour sur la berge."))
	railway.player = player
	railway.message.connect(hud.show_message)
	tramway.player = player
	tramway.message.connect(hud.show_message)
	metro.player = player
	metro.message.connect(hud.show_message)
	metro.underground_changed.connect(show_underground)
	hud.resumed.connect(set_paused.bind(false))
	hud.restarted.connect(func() -> void:
		player.set_flying(false)
		set_paused(false)
		go_to_start())
	hud.quit_requested.connect(quit_game)
	get_tree().auto_accept_quit = false
	playing = true
	if resume:
		set_paused(false)
	var timer := Timer.new()
	timer.wait_time = 0.3
	timer.timeout.connect(func() -> void:
		hud.street.text = metro.place_name() if metro.underground else tramway.place_name() if tramway.boarded else city.street_at(player.global_position))
	add_child(timer)
	timer.start()


## Charge le personnage en cours, ou le suivant avec step = 1.
func choose_character(step: int) -> void:
	var names := Character.available(city.data_dir)
	if names.is_empty():
		hud.show_message("Aucun personnage : lancer tools/blender/personnages.py")
		return
	character = names[(maxi(names.find(character), 0) + step) % names.size()]
	if player.set_character("%s/personnages/%s.glb" % [city.data_dir, character]):
		hud.show_message(character.capitalize())


func save_path() -> String:
	return "user://partie_lyon.cfg"


func go_to_start() -> void:
	if railway.boarded:
		railway.put_down(player.last_dry)
	if tramway.boarded:
		tramway.put_down(player.last_dry)
	if metro.underground:
		if player.vehicle:
			player.leave_vehicle(player.last_dry)
		metro.set_underground(false)
	if not city.has_ground(city.zone.start, 5.0):
		await load_around(city.zone.start)
	player.place(ground_below(city.zone.start + Vector3.UP * 5), city.zone.start_yaw)


## La ville est masquée sous terre : rien n'en est visible.
func show_underground(under: bool) -> void:
	for node: Node3D in [city, horizon, railway, tramway]:
		node.visible = not under
	ambiance.set_underground(under)
	water.set_process(not under)
	if under:
		water.viewport.render_target_update_mode = SubViewport.UPDATE_DISABLED


## E : monter ou descendre. N : avancer l'heure jusqu'au prochain train ou au prochain arrêt.
func use_transport(key: Key) -> void:
	if metro.underground or offer.get("action", "") == "entrer":
		var kiosk := metro.use(key, offer.get("action", ""))
		if kiosk:
			var front := metro.front_of(kiosk)
			if not city.has_ground(front, 5.0):
				await load_around(front)
			metro.surface(kiosk, ground_below(front + Vector3.UP * 2))
		return
	var line: Node3D = railway  # Railway et Tramway proposent les mêmes actions
	if tramway.boarded or (tramway.line and not railway.boarded and tramway.offer()):
		line = tramway
	match [key, offer.get("action", "")]:
		[KEY_E, "monter"]:
			line.board()
		[KEY_E, "descendre"]:
			line.leave()
		[KEY_N, "attendre"], [KEY_N, "suivante"], [KEY_N, "descendre"]:
			if line.boarded and line.next_stop() < 0:
				return
			var was_playing := playing
			playing = false
			var moving := [railway, metro, tramway].filter(func(node: Node3D) -> bool: return node.is_processing())
			for node: Node3D in moving:
				node.set_process(false)
			var there: Vector3 = line.skip()
			hud.loading.show()
			city.set_focus(there)
			await wait_for_city()
			hud.loading.hide()
			for node: Node3D in moving:
				node.set_process(true)
			playing = was_playing


## Écran de chargement pendant un saut vers un lieu éloigné.
func load_around(point: Vector3) -> void:
	var was_playing := playing
	playing = false
	hud.loading.show()
	city.set_focus(point)
	await wait_for_city()
	player.place(point, player.arm.rotation.y)
	hud.loading.hide()
	playing = was_playing


func ground_below(point: Vector3) -> Vector3:
	var height := city.height_below(point)
	if height == -INF:  # point sous le relief : rues et LiDAR diffèrent parfois de quelques mètres
		height = city.height_below(point + Vector3.UP * 30)
	return Vector3(point.x, height + 0.1, point.z) if height > -INF else point


func set_paused(value: bool) -> void:
	get_tree().paused = value
	hud.menu.visible = value
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if value else Input.MOUSE_MODE_CAPTURED


func quit_game() -> void:
	var save := ConfigFile.new()
	save.set_value("joueur", "position", player.last_dry)
	save.set_value("joueur", "direction", player.arm.rotation.y)
	save.set_value("joueur", "personnage", character)
	save.save(save_path())
	get_tree().quit()


func _notification(what: int) -> void:
	if not playing:
		return
	if what == NOTIFICATION_WM_CLOSE_REQUEST:
		quit_game()
	elif what == NOTIFICATION_APPLICATION_FOCUS_OUT and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		set_paused(true)


func _input(event: InputEvent) -> void:
	if playing and event.is_action_pressed("ui_cancel"):
		set_paused(not get_tree().paused)
		get_viewport().set_input_as_handled()
	elif playing and event is InputEventKey and event.pressed and not event.echo and event.keycode in [KEY_E, KEY_N]:
		use_transport(event.keycode)
