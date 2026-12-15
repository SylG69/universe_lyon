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
	await screenshot("depart")
	await show_characters()
	if main.city.zone.unified_water:
		for street: String in STREETS:
			await follow(street)
		await fall_in_water()
	else:
		var names := {}
		for street: Array in main.city.streets:
			if street[1].size() > 4 and absf(street[1][0].x) < 400 and absf(street[1][0].z) < 900:
				names[street[0]] = true
		for street: String in names.keys().slice(0, 8):
			await follow(street)
	await reach_limit()
	await cross_city()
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
func run_to(target: Vector3) -> bool:
	var flat := func() -> float: return Vector2(target.x - player.global_position.x, target.z - player.global_position.z).length()
	var left := int((flat.call() / Player.RUN_SPEED * 1.5 + 1.0) * Engine.physics_ticks_per_second)
	Input.action_press("avancer")
	Input.action_press("courir")
	while flat.call() > 1.5 and left > 0:
		var d := target - player.global_position
		player.arm.rotation.y = atan2(-d.x, -d.z)
		await main.get_tree().physics_frame
		left -= 1
	Input.action_release("avancer")
	Input.action_release("courir")
	return flat.call() <= 1.5


func follow(street: String) -> void:
	var total := 0
	var reached := 0
	var shot := false
	for item: Array in main.city.streets:
		if item[0].to_lower().replace("-", " ") != street.to_lower().replace("-", " "):
			continue
		var line: PackedVector3Array = item[1]
		var inside := Array(line).filter(func(p: Vector3) -> bool: return main.city.limits.grow(-5.0).has_point(Vector2(p.x, p.z)))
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
	var edge: float = main.city.limits.end.x
	await teleport(Vector3(edge - 4, 180, 300))
	await wait(0.5)
	await run_to(Vector3(edge + 20, 0, 300))
	check(player.global_position.x < edge and player.global_position.y > -5, "arrêt au bord de la zone")


## Vole d'un bout à l'autre sans écran de chargement, à la vitesse d'une voiture, et mesure les à-coups.
func cross_city() -> void:
	const SPEED := 14.0
	var area: Rect2 = main.city.limits.grow(-60.0)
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
