class_name Ambiance
extends Node3D
## Soleil, ciel et brume.

const HORIZON := Color(0.72, 0.80, 0.88)

var environment := Environment.new()
var sun := DirectionalLight3D.new()


func _ready() -> void:
	sun.rotation_degrees = Vector3(-38, 40, 0)
	sun.light_color = Color(1, 0.94, 0.85)
	sun.light_angular_distance = 0.5
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 1200
	add_child(sun)

	var sky := ProceduralSkyMaterial.new()
	sky.sky_top_color = Color(0.22, 0.42, 0.72)
	sky.sky_horizon_color = HORIZON
	sky.ground_horizon_color = HORIZON
	sky.ground_bottom_color = Color(0.60, 0.68, 0.75)
	environment.sky = Sky.new()
	environment.sky.sky_material = sky
	environment.background_mode = Environment.BG_SKY
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	environment.ambient_light_color = Color(0.80, 0.80, 0.80)  # un ciel seul rend les ombres trop bleues
	environment.ambient_light_sky_contribution = 0.35
	environment.ambient_light_energy = 0.6
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	environment.tonemap_white = 1.6
	environment.ssao_enabled = true
	environment.ssao_radius = 3.0
	environment.fog_enabled = true
	environment.fog_density = 0.00003
	environment.fog_light_color = HORIZON
	environment.fog_sky_affect = 0.0
	var world := WorldEnvironment.new()
	world.environment = environment
	add_child(world)


## Sous terre : ni soleil, ni ciel, ni brume, seulement les lampes et une faible lumière uniforme.
func set_underground(under: bool) -> void:
	sun.visible = not under
	environment.background_mode = Environment.BG_COLOR if under else Environment.BG_SKY
	environment.background_color = Color.BLACK
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR if under else Environment.AMBIENT_SOURCE_SKY
	environment.ambient_light_energy = 0.45 if under else 0.6
	environment.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED if under else Environment.REFLECTION_SOURCE_BG
	environment.fog_enabled = not under
