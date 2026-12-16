// Pierre calculée, commune aux murs de quai et aux façades sans photo.
vec3 stone(sampler2D noise_map, vec2 p) {
	// Rangées de blocs décalées d'un demi-bloc
	vec2 block = p / vec2(0.9, 0.42);
	float row = floor(block.y);
	block.x += 0.5 * mod(row, 2.0);
	vec2 cell = vec2(floor(block.x), row);
	vec2 edge = min(fract(block), 1.0 - fract(block)) * vec2(0.9, 0.42);
	float width = fwidth(p.y) + fwidth(p.x);
	float joint = mix(smoothstep(0.008, 0.03 + width, min(edge.x, edge.y)), 0.85, smoothstep(0.1, 0.4, width));
	float tint = fract(sin(dot(cell, vec2(12.99, 78.23))) * 43758.5);
	float noise = texture(noise_map, p / 2.5).r;
	return vec3(0.42, 0.39, 0.33) * mix(0.8, 1.1, tint) * mix(0.75, 1.2, noise) * mix(0.55, 1.0, joint);
}
