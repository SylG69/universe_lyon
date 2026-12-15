extends Node3D
## Point d'entrée : charge la ville puis lance la partie.
## godot --path jeu                  jouer
## godot --path jeu -- --zone fleurieux    une autre zone de City.ZONES
## godot --path jeu -- --captures    enregistrer des vues dans data/rendus/
## godot --path jeu -- --essai       parcours automatique de contrôle (essai.gd)


var city := City.new()
var ambiance := Ambiance.new()
var water := Water.new()
var hud := Hud.new()
var player := Player.new()
var playing := false
var character := ""
var zone_name := "lyon"


func _ready() -> void:
	var arguments := OS.get_cmdline_user_args()
	if "--zone" in arguments:
		zone_name = arguments[(arguments.find("--zone") + 1) % arguments.size()]
		if zone_name not in City.ZONES:
			push_error("Zone inconnue : %s. Zones : %s" % [zone_name, ", ".join(City.ZONES.keys())])
			get_tree().quit(1)
			return
	city.zone = City.ZONES[zone_name]
	player.limit = city.zone.half - Vector2(2, 2)
	add_child(ambiance)
	add_child(city)
	add_child(hud)
	if not await load_city():
		return
	var mode := OS.get_cmdline_user_args()
	if "--captures" in mode:
		hud.hide()
		await load("res://captures.gd").new().run(self)
		player.free()
		get_tree().quit()
		return
	start_game("--essai" not in mode)
	if "--essai" in mode:
		var ok: bool = await load("res://essai.gd").new().run(self)
		get_tree().quit(0 if ok else 1)


func load_city() -> bool:
	var tiles := city.tiles()
	if tiles.is_empty():
		return fail("Aucune tuile dans %s.\nVoir docs/PIPELINE.md pour les générer." % city.data_dir)
	var done := 0
	for filename: String in tiles:
		done += 1
		hud.loading_text.text = "Chargement de %s… %d / %d" % [zone_name.capitalize(), done, tiles.size()]
		await get_tree().process_frame
		await get_tree().process_frame
		if not city.load_tile(filename, tiles[filename]):
			return fail("Tuile illisible : %s\nVoir docs/PIPELINE.md pour la générer." % filename)
		print("%s chargée à %.1f s" % [filename.get_basename(), Time.get_ticks_msec() / 1000.0])
	city.load_streets()
	city.add_limits()
	add_child(water)
	if city.zone.unified_water:
		water.setup(city.water_meshes, ambiance.environment)
	else:
		water.set_process(false)
	await get_tree().physics_frame
	await get_tree().physics_frame
	city.join_bridges()
	hud.loading.hide()
	return true


func fail(text: String) -> bool:
	push_error(text)
	hud.loading_text.text = text
	if "--captures" in OS.get_cmdline_user_args() or "--essai" in OS.get_cmdline_user_args():
		get_tree().quit(1)  # contrôles automatiques : ne pas attendre devant l'écran d'erreur
	return false


func start_game(resume: bool) -> void:
	if city.zone.unified_water and not city.water_meshes.is_empty():
		player.water_level = water.level
	add_child(player)
	go_to_start()
	var save := ConfigFile.new()
	if resume and save.load(save_path()) == OK:
		player.place(save.get_value("joueur", "position"), save.get_value("joueur", "direction"))
		character = save.get_value("joueur", "personnage", "")
	choose_character(0)
	player.character_change_requested.connect(choose_character.bind(1))
	player.fell_in_water.connect(hud.show_message.bind("Plouf ! Retour sur la berge."))
	hud.resumed.connect(set_paused.bind(false))
	hud.restarted.connect(func() -> void:
		player.set_flying(false)
		go_to_start()
		set_paused(false))
	hud.quit_requested.connect(quit_game)
	get_tree().auto_accept_quit = false
	playing = true
	if resume:
		set_paused(false)
	var timer := Timer.new()
	timer.wait_time = 0.3
	timer.timeout.connect(func() -> void: hud.street.text = city.street_at(player.global_position))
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
	return "user://partie_%s.cfg" % zone_name


func go_to_start() -> void:
	player.place(ground_below(city.zone.start + Vector3.UP * 5), city.zone.start_yaw)


func ground_below(point: Vector3) -> Vector3:
	var height := city.height_below(point)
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
