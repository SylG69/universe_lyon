class_name Water
extends Node
## Reflets de l'eau : une seconde caméra, symétrique sous la surface, filme la ville.
## Ne marche que parce que toute l'eau de la zone est au même niveau.

const WATER_LAYER := 2
const FAR := 1500.0  # au-delà, l'eau reflète une image figée
const REFLECTION_SCALE := 0.5  # part de la définition de l'écran

var level := 0.0
var material := ShaderMaterial.new()
var viewport := SubViewport.new()
var camera := Camera3D.new()
var bounds := {}  # maillage d'eau: AABB


func setup(environment: Environment) -> void:
	process_priority = 100  # après les déplacements de la caméra du joueur
	material.shader = load("res://water.gdshader")
	# Les couleurs restent linéaires : l'image finale applique la tonalité une seule fois
	var plain: Environment = environment.duplicate()
	plain.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	plain.ssao_enabled = false
	camera.environment = plain
	camera.cull_mask = 0xFFFFF & ~WATER_LAYER
	viewport.use_hdr_2d = true
	viewport.add_child(camera)
	add_child(viewport)
	material.set_shader_parameter("reflection", viewport.get_texture())
	material.set_shader_parameter("waves", make_waves())


func add_mesh(mesh: MeshInstance3D) -> void:
	mesh.material_override = material
	mesh.layers = WATER_LAYER
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	level = mesh.global_position.y + mesh.get_aabb().position.y
	bounds[mesh] = mesh.global_transform * mesh.get_aabb()
	mesh.tree_exiting.connect(func() -> void: bounds.erase(mesh))


func make_waves() -> NoiseTexture2D:
	var noise := FastNoiseLite.new()
	noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	noise.frequency = 0.012
	noise.fractal_octaves = 5
	var texture := NoiseTexture2D.new()
	texture.width = 512
	texture.height = 512
	texture.seamless = true
	texture.as_normal_map = true
	texture.bump_strength = 6.0
	texture.generate_mipmaps = true
	texture.noise = noise
	return texture


func _process(_delta: float) -> void:
	var source := get_viewport().get_camera_3d()
	if source == null:
		return
	var planes := source.get_frustum()
	var visible := bounds.values().any(func(box: AABB) -> bool:
		return box.grow(FAR).has_point(source.global_position) and in_frustum(box, planes))
	viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS if visible else SubViewport.UPDATE_DISABLED
	if not visible:
		return
	var size := Vector2i(Vector2(get_window().size) * REFLECTION_SCALE).max(Vector2i(2, 2))
	if viewport.size != size:
		viewport.size = size
	camera.fov = source.fov
	camera.keep_aspect = source.keep_aspect
	camera.near = source.near
	camera.far = source.far
	# Symétrie par rapport au plan d'eau. L'axe vertical est retourné pour garder un repère
	# direct : l'image est donc à l'envers, le shader la lit avec 1 - y.
	var t := source.global_transform
	var mirror := func(v: Vector3) -> Vector3: return Vector3(v.x, -v.y, v.z)
	camera.global_transform = Transform3D(
		Basis(mirror.call(t.basis.x), -mirror.call(t.basis.y), mirror.call(t.basis.z)),
		Vector3(t.origin.x, 2.0 * level - t.origin.y, t.origin.z))


func in_frustum(box: AABB, planes: Array[Plane]) -> bool:
	for plane in planes:
		if plane.distance_to(box.get_support(-plane.normal)) > 0.0:
			return false
	return true
