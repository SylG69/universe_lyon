shader_type spatial;
// Sol : photo aérienne, avec du grain de près et de la pierre sur les murs de quai,
// où une photo prise du dessus ne montre que des traînées.

#include "res://stone.gdshaderinc"

uniform sampler2D photo : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D grain : filter_linear_mipmap, repeat_enable;

varying vec3 world_position;
varying vec3 world_normal;

void vertex() {
	world_position = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	world_normal = (MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz;
}

void fragment() {
	vec3 color = texture(photo, UV).rgb;
	// Les ombres de la photo sont bleues : on les ramène vers le gris
	float light = dot(color, vec3(0.3, 0.55, 0.15));
	float blue = clamp((color.b - color.r) * 6.0, 0.0, 1.0);
	color = mix(color, vec3(light) * vec3(1.06, 1.0, 0.92), blue * 0.85);

	float range = length(VERTEX);
	float detail = texture(grain, world_position.xz / 1.3).r * 0.6 + texture(grain, world_position.zx / 0.37).r * 0.4;
	color *= mix(mix(0.72, 1.28, detail), 1.0, smoothstep(6.0, 45.0, range));

	vec3 normal = normalize(world_normal);
	float along = abs(normal.x) > abs(normal.z) ? world_position.z : world_position.x;
	float wall = 1.0 - smoothstep(0.50, 0.66, normal.y);
	ALBEDO = mix(color, stone(grain, vec2(along, world_position.y)), wall);
	ROUGHNESS = 0.95;
	SPECULAR = 0.2;
}
