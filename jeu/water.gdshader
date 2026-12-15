shader_type spatial;
// Les reflets viennent de la caméra symétrique (water.gd), pas du ciel ni du SSR
render_mode ambient_light_disabled;

uniform sampler2D reflection : repeat_disable, filter_linear;
uniform sampler2D waves : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D depth_texture : hint_depth_texture, repeat_disable, filter_nearest;
uniform vec3 water_color : source_color = vec3(0.20, 0.27, 0.21); // la Saône est verte et trouble
uniform float wave_strength = 0.16;
uniform float flow_speed = 0.35; // m/s, vers le sud

varying vec3 world_position;

void vertex() {
	world_position = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

vec2 slope(vec2 p, float size, vec2 speed) {
	return texture(waves, (p - speed * TIME) / size).xy * 2.0 - 1.0;
}

void fragment() {
	vec2 p = world_position.xz;
	vec2 flow = vec2(0.15, 1.0) * flow_speed;
	// Trois tailles de vagues, qui glissent dans des directions différentes
	vec2 tilt = slope(p, 47.0, flow) * 0.35
			+ slope(p.yx, 17.0, flow.yx + vec2(0.3, -0.2)) * 0.35
			+ slope(p, 5.3, flow + vec2(-0.25, 0.3)) * 0.30;
	// Des zones calmes et des zones ridées, comme sous le vent
	float breeze = texture(waves, p / 310.0 + TIME * 0.002).x;
	tilt *= wave_strength * mix(0.5, 1.5, smoothstep(0.35, 0.65, breeze));
	vec3 normal = normalize(vec3(tilt.x, 1.0, tilt.y));
	NORMAL = normalize((VIEW_MATRIX * vec4(normal, 0.0)).xyz);

	vec3 to_camera = CAMERA_POSITION_WORLD - world_position;
	float range = length(to_camera);
	vec3 view = to_camera / range;
	vec2 ahead = normalize(view.xz + vec2(1e-5));
	vec2 side = vec2(-ahead.y, ahead.x);
	// Une pente vers la caméra déplace surtout le reflet en hauteur
	vec2 shift = vec2(dot(tilt, side) * view.y, dot(tilt, ahead)) * PROJECTION_MATRIX[1][1] * 0.6;
	vec2 uv = vec2(SCREEN_UV.x, 1.0 - SCREEN_UV.y) + shift;
	// Au loin les vagues sont plus petites qu'un pixel : on étale le reflet en hauteur
	float spread = wave_strength * 0.10 * smoothstep(15.0, 250.0, range);
	vec3 mirror = vec3(0.0);
	for (int i = -3; i <= 3; i++) {
		mirror += texture(reflection, clamp(uv + vec2(0.0, float(i) * spread / 3.0), 0.002, 0.998)).rgb;
	}
	mirror /= 7.0;

	float facing = clamp(dot(normal, view), 0.0, 1.0);
	float fresnel = 0.02 + 0.98 * pow(1.0 - facing, 5.0);

	// Fondu de quelques centimètres contre les berges, pour éviter une ligne nette
	float depth = texture(depth_texture, SCREEN_UV).r;
	vec4 ground = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, depth, 1.0);
	float thickness = VERTEX.z - ground.z / ground.w;
	ALPHA = smoothstep(0.0, 0.5, thickness);

	ALBEDO = water_color * (1.0 - fresnel);
	EMISSION = mirror * fresnel + water_color * 0.18 * (1.0 - fresnel);
	ROUGHNESS = 0.12;
	SPECULAR = 0.3;
}
