shader_type spatial;
// Sol : photo aérienne, avec du grain de près et de la pierre sur les murs de quai,
// où une photo prise du dessus ne montre que des traînées.

uniform sampler2D photo : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D grain : filter_linear_mipmap, repeat_enable;

varying vec3 world_position;
varying vec3 world_normal;

void vertex() {
	world_position = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	world_normal = (MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz;
}

vec3 stone(vec2 p) {
	// Rangées de blocs décalées d'un demi-bloc
	vec2 block = p / vec2(0.9, 0.42);
	float row = floor(block.y);
	block.x += 0.5 * mod(row, 2.0);
	vec2 cell = vec2(floor(block.x), row);
	vec2 edge = min(fract(block), 1.0 - fract(block)) * vec2(0.9, 0.42);
	float width = fwidth(p.y) + fwidth(p.x);
	float joint = mix(smoothstep(0.008, 0.03 + width, min(edge.x, edge.y)), 0.85, smoothstep(0.1, 0.4, width));
	float tint = fract(sin(dot(cell, vec2(12.99, 78.23))) * 43758.5);
	float noise = texture(grain, p / 2.5).r;
	return vec3(0.42, 0.39, 0.33) * mix(0.8, 1.1, tint) * mix(0.75, 1.2, noise) * mix(0.55, 1.0, joint);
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
	ALBEDO = mix(color, stone(vec2(along, world_position.y)), wall);
	ROUGHNESS = 0.95;
	SPECULAR = 0.2;
}
