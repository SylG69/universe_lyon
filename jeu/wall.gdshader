shader_type spatial;
render_mode cull_disabled;
// Façades sans photo utilisable : pierre projetée selon l'orientation du mur, sans coordonnées de texture.

#include "res://stone.gdshaderinc"

uniform sampler2D grain : filter_linear_mipmap, repeat_enable;
uniform vec3 wall_color : source_color = vec3(0.95, 0.88, 0.74);

varying vec3 world_position;
varying vec3 world_normal;

void vertex() {
	world_position = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	world_normal = (MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz;
}

void fragment() {
	vec3 normal = normalize(world_normal);
	// Direction horizontale du mur : les blocs gardent leur taille sur une façade oblique
	vec2 side = length(normal.xz) > 0.01 ? normalize(vec2(-normal.z, normal.x)) : vec2(1.0, 0.0);
	float height = abs(normal.y) > 0.7 ? dot(world_position.xz, vec2(-side.y, side.x)) : world_position.y;
	ALBEDO = stone(grain, vec2(dot(world_position.xz, side), height)) * wall_color * 1.7;
	ROUGHNESS = 0.95;
	SPECULAR = 0.2;
}
