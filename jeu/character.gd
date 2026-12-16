class_name Character
extends Node3D
## Personnage articulé de data/personnages/ (voir tools/blender/personnages.py), animé par le calcul.
## Le modèle regarde vers -Z, comme tous les nœuds Godot.

const WALK_STRIDE := 1.5  # mètres parcourus en deux pas
const RUN_STRIDE := 3.4
const RUN_SPEED := 8.0

var skeleton: Skeleton3D
var model: Node3D
var phase := 0.0
var run := 0.0
var moving := 0.0
var air := 0.0
var ankle_height := 0.0


static func available(data_dir: String) -> PackedStringArray:
	var names := PackedStringArray()
	for file in DirAccess.get_files_at(data_dir + "/personnages"):
		if file.ends_with(".glb"):
			names.append(file.get_basename())
	return names


func load_model(path: String) -> bool:
	var document := GLTFDocument.new()
	var state := GLTFState.new()
	if document.append_from_file(path, state) != OK:
		return false
	if model:
		model.queue_free()
	model = document.generate_scene(state)
	model.rotation.y = PI
	add_child(model)
	skeleton = model.find_children("*", "Skeleton3D", true, false)[0]
	for node: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		for i in node.mesh.get_surface_count():
			prepare_material(node.mesh.surface_get_material(i))
	ankle_height = skeleton.get_bone_global_rest(bone("foot.L")).origin.y
	return true


func prepare_material(material: BaseMaterial3D) -> void:
	match material.resource_name:
		"Cheveux", "Sourcils", "Cils":
			material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
			material.alpha_scissor_threshold = 0.4
			material.alpha_antialiasing_mode = BaseMaterial3D.ALPHA_ANTIALIASING_ALPHA_TO_COVERAGE
			material.cull_mode = BaseMaterial3D.CULL_DISABLED
		"Yeux":
			material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		"Peau":
			material.roughness = 0.6


func bone(title: String) -> int:
	return skeleton.find_bone(title)


## Tourne un os autour de son articulation, avec une rotation exprimée dans le repère du squelette.
func turn(title: String, rotation_in_skeleton: Quaternion) -> void:
	var index := bone(title)
	var parent := skeleton.get_bone_parent(index)
	var frame := skeleton.get_bone_global_rest(parent).basis.get_rotation_quaternion() if parent >= 0 else Quaternion.IDENTITY
	var rest := skeleton.get_bone_rest(index).basis.get_rotation_quaternion()
	skeleton.set_bone_pose_rotation(index, frame.inverse() * rotation_in_skeleton * frame * rest)


func animate(delta: float, speed: float, on_floor: bool) -> void:
	if skeleton == null:
		return
	var blend := 1.0 - exp(-10.0 * delta)
	moving = lerpf(moving, clampf(speed / 1.5, 0.0, 1.0), blend)
	run = lerpf(run, clampf((speed - 2.5) / (RUN_SPEED - 2.5), 0.0, 1.0), blend)
	air = lerpf(air, 0.0 if on_floor else 1.0, blend)
	phase = fmod(phase + TAU * speed * delta / lerpf(WALK_STRIDE, RUN_STRIDE, run), TAU)
	var breath := sin(Time.get_ticks_msec() / 1000.0 * 1.6)

	var x := Vector3.RIGHT
	for side: String in ["L", "R"]:
		var p := phase if side == "L" else phase + PI
		# Angle positif = vers l'avant pour la cuisse, flexion pour le genou et le coude
		var thigh := sin(p) * lerpf(0.42, 0.85, run) * moving + 0.15 * run
		var knee := (0.08 + maxf(0.0, cos(p)) * lerpf(0.95, 1.75, run) + 0.25 * run) * moving
		var ankle := (thigh - knee) * 0.5 - 0.25 * maxf(0.0, -sin(p)) * moving
		thigh = lerpf(thigh, 0.5 if side == "L" else 0.1, air)
		knee = lerpf(knee, 0.8 if side == "L" else 0.5, air)
		turn("upperleg01." + side, Quaternion(x, -thigh))
		turn("lowerleg01." + side, Quaternion(x, knee))
		turn("foot." + side, Quaternion(x, ankle))

		# Les bras sont livrés écartés : on les ramène le long du corps
		var out := 1.0 if side == "L" else -1.0
		var shoulder := skeleton.get_bone_global_rest(bone("upperarm01." + side)).origin
		var wrist := skeleton.get_bone_global_rest(bone("wrist." + side)).origin
		var spread := atan2(absf(wrist.x - shoulder.x), shoulder.y - wrist.y)
		var lower := Quaternion(Vector3.BACK, -out * (spread - 0.14))
		var swing := -sin(p) * lerpf(0.35, 0.8, run) * moving
		var elbow := 0.15 + (0.15 + 0.1 * -sin(p)) * moving + 1.2 * run
		turn("upperarm01." + side, Quaternion(x, -swing) * lower)
		turn("lowerarm01." + side, Quaternion(lower.inverse() * x, -elbow))

		for finger in range(2, 6):
			for joint in range(1, 4):
				var title := "finger%d-%d.%s" % [finger, joint, side]
				if bone(title) >= 0:
					turn(title, Quaternion(Vector3.BACK, -out * 0.3))

	turn("spine03", Quaternion(x, 0.02 + 0.10 * run + 0.008 * breath) * Quaternion(Vector3.UP, sin(phase) * 0.08 * moving))
	turn("neck01", Quaternion(x, -0.06 * run) * Quaternion(Vector3.UP, -sin(phase) * 0.06 * moving))

	# Le pied le plus bas reste au sol
	var lowest := minf(skeleton.get_bone_global_pose(bone("foot.L")).origin.y, skeleton.get_bone_global_pose(bone("foot.R")).origin.y)
	model.position.y = (ankle_height - lowest) * (1.0 - air)
