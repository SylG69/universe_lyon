class_name Player
extends CharacterBody3D
## Marche, course, saut, vue à la 1re ou 3e personne et caméra libre.

signal fell_in_water
signal character_change_requested

const WALK_SPEED := 2.5
const RUN_SPEED := 8.0
const JUMP_SPEED := 4.5
const STEP_HEIGHT := 0.55  # bordures et petites marches franchies sans sauter
const LOWEST := -50.0
const FLY_SPEED := 30.0
const MOUSE_SENSITIVITY := 0.0025
const EYE_HEIGHT := 1.65
const SHOULDER := 0.45  # caméra décalée pour voir devant le personnage
const KEYS := {
	# Touches repérées par leur position : ZQSD en AZERTY, WASD en QWERTY
	"avancer": [KEY_W, KEY_UP], "reculer": [KEY_S, KEY_DOWN],
	"gauche": [KEY_A, KEY_LEFT], "droite": [KEY_D, KEY_RIGHT],
	"courir": [KEY_SHIFT], "sauter": [KEY_SPACE], "descendre": [KEY_CTRL],
}

var water_level := -INF
var city: City
var first_person := false
var flying := false
var last_dry := Vector3.ZERO
var dry_time := 0.0
var vehicle := false  # à bord d'un train : la position vient de railway.gd
var outside := false  # vue extérieure du train
var in_tunnel := false
var underground := false  # dans une station de métro : ni relief, ni eau, ni bord du monde

var arm := SpringArm3D.new()
var camera := Camera3D.new()
var body := Character.new()


func _init() -> void:
	for action: String in KEYS:
		if InputMap.has_action(action):
			continue
		InputMap.add_action(action)
		for key: Key in KEYS[action]:
			var event := InputEventKey.new()
			event.physical_keycode = key
			InputMap.action_add_event(action, event)


func _ready() -> void:
	floor_max_angle = deg_to_rad(50)
	floor_snap_length = 0.4
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.3
	capsule.height = 1.75
	var collision := CollisionShape3D.new()
	collision.shape = capsule
	collision.position.y = capsule.height / 2
	add_child(collision)
	add_child(body)

	arm.position.y = EYE_HEIGHT
	arm.spring_length = 3.0
	camera.h_offset = SHOULDER
	arm.margin = 0.2
	var probe := SphereShape3D.new()
	probe.radius = 0.2
	arm.shape = probe
	arm.add_excluded_object(get_rid())
	add_child(arm)
	camera.near = 0.1
	camera.far = 16000
	camera.fov = 65
	arm.add_child(camera)
	camera.make_current()


func set_character(path: String) -> bool:
	return body.load_model(path)


func place(at: Vector3, yaw := 0.0) -> void:
	global_position = at
	velocity = Vector3.ZERO
	last_dry = at
	dry_time = 0.0
	arm.rotation = Vector3(-0.1, yaw, 0)
	body.rotation.y = yaw


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		arm.rotation.y -= event.relative.x * MOUSE_SENSITIVITY
		arm.rotation.x = clampf(arm.rotation.x - event.relative.y * MOUSE_SENSITIVITY, -1.4, 1.4)
	elif event is InputEventKey and event.pressed and not event.echo:
		match event.keycode:
			KEY_V:
				if vehicle:  # derrière le personnage, par ses yeux, de l'extérieur
					var next := 0 if outside else 2 if first_person else 1
					first_person = next == 1
					outside = next == 2
				else:
					first_person = not first_person
				update_view()
			KEY_P:
				character_change_requested.emit()
			KEY_F:
				if not vehicle and not underground:
					set_flying(not flying)


func set_flying(value: bool) -> void:
	flying = value
	velocity = Vector3.ZERO
	if not flying:
		# La caméra libre traverse les murs : on reprend là où le personnage était au sec
		global_position = last_dry
	update_view()


func update_view() -> void:
	var hide_body := first_person or flying
	var away := 24.0 if outside and not in_tunnel else 1.5 if vehicle else 3.0
	arm.spring_length = 0.0 if hide_body else away
	camera.h_offset = 0.0 if hide_body or vehicle else SHOULDER
	body.visible = not hide_body


func enter_vehicle(yaw: float) -> void:
	vehicle = true
	outside = false
	velocity = Vector3.ZERO
	last_dry = global_position
	arm.rotation = Vector3(-0.05, yaw, 0)
	body.rotation.y = yaw
	update_view()


func leave_vehicle(at: Vector3) -> void:
	vehicle = false
	outside = false
	in_tunnel = false
	place(at, arm.rotation.y)
	update_view()


## Vitesse de marche voulue, dans le repère du monde.
func ride_input() -> Vector3:
	var input := Input.get_vector("gauche", "droite", "avancer", "reculer")
	return Basis(Vector3.UP, arm.rotation.y) * Vector3(input.x, 0, input.y) * WALK_SPEED


func ride(at: Vector3, delta: float) -> void:
	global_position = at
	var direction := ride_input()
	if direction.length() > 0.1:
		body.rotation.y = lerp_angle(body.rotation.y, atan2(-direction.x, -direction.z), 12.0 * delta)
	body.animate(delta, direction.length(), true)
	if outside and (arm.spring_length > 10.0) == in_tunnel:
		update_view()


func _physics_process(delta: float) -> void:
	if vehicle:
		return
	var input := Input.get_vector("gauche", "droite", "avancer", "reculer")
	if flying:
		var direction := arm.basis * Vector3(input.x, 0, input.y)
		direction.y += Input.get_axis("descendre", "sauter")
		var fast := 4.0 if Input.is_action_pressed("courir") else 1.0
		global_position += direction * FLY_SPEED * fast * delta
		var area := city.limits.grow(-2.0)
		global_position = global_position.clamp(
			Vector3(area.position.x, maxf(water_level, -50.0) + 0.5, area.position.y), Vector3(area.end.x, 600, area.end.y))
		return

	if not underground and not city.has_ground(global_position, 2.0):
		return  # le sol n'est pas encore chargé ici : attendre plutôt que tomber
	var direction := Basis(Vector3.UP, arm.rotation.y) * Vector3(input.x, 0, input.y)
	var target := direction * (RUN_SPEED if Input.is_action_pressed("courir") else WALK_SPEED)
	var acceleration := 40.0 if is_on_floor() else 8.0
	velocity.x = move_toward(velocity.x, target.x, acceleration * delta)
	velocity.z = move_toward(velocity.z, target.z, acceleration * delta)
	if not is_on_floor():
		velocity += get_gravity() * delta
	elif Input.is_action_just_pressed("sauter"):
		velocity.y = JUMP_SPEED
	if direction.length() > 0.1:
		body.rotation.y = lerp_angle(body.rotation.y, atan2(-direction.x, -direction.z), 12.0 * delta)
	climb_step(delta)
	var before := global_position
	move_and_slide()
	if not underground and not city.covers(global_position + velocity.normalized()):  # bord du monde construit
		global_position = Vector3(before.x, global_position.y, before.z)
		velocity = Vector3(0, velocity.y, 0)
	body.animate(delta, Vector2(velocity.x, velocity.z).length(), is_on_floor())

	if underground:
		return
	# Second cas : passé sous le sol, par exemple après une sauvegarde faite avec d'autres tuiles
	if global_position.y < maxf(water_level - 0.6, LOWEST):
		place(last_dry, arm.rotation.y)
		fell_in_water.emit()
	elif is_on_floor() and global_position.y > water_level + 0.3:
		# Retenu après une demi-seconde au sol, pour ne pas revenir en plein glissement vers l'eau
		dry_time += delta
		if dry_time > 0.5:
			last_dry = global_position
			dry_time = 0.0
	else:
		dry_time = 0.0


## Monte sur l'obstacle devant si son dessus est plat et à moins de STEP_HEIGHT.
func climb_step(delta: float) -> void:
	var motion := Vector3(velocity.x, 0, velocity.z) * delta
	if not is_on_floor() or motion.length() < 0.001 or not test_move(global_transform, motion):
		return
	var up := Vector3.UP * STEP_HEIGHT
	var ahead := motion.normalized() * maxf(motion.length(), 0.12)
	if test_move(global_transform, up) or test_move(global_transform.translated(up), ahead):
		return
	var hit := KinematicCollision3D.new()
	if not test_move(global_transform.translated(up + ahead), -up, hit):
		return
	if hit.get_angle() <= floor_max_angle:
		global_position += up + ahead + hit.get_travel()
