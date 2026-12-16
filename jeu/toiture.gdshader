shader_type spatial;
render_mode cull_disabled;
// Toitures calculées, sans image : tuile canal, tuile plate, ardoise, zinc ou terrasse.
// Mesures fournies par tools/blender/facades.py (UV en mètres vers le faîte, UV2 : type, COLOR : teinte).

uniform sampler2D grain : filter_linear_mipmap, repeat_enable;

const int CANAL = 0;  // mêmes numéros que dans facades.py
const int PLATE = 1;
const int SLATE = 2;
const int ZINC = 3;

float random(vec2 p) {
	p = fract(p * vec2(0.1031, 0.1137));
	p += dot(p, p.yx + 33.33);
	return fract((p.x + p.y) * p.x * 7.13);
}

// Couverture en rangs : size, dimensions d'un élément ; shift, décalage d'un rang sur l'autre
vec3 courses(vec3 tint, vec2 p, vec2 size, float shift, float round_shape, float contrast, vec2 pixel) {
	vec2 cell = p / size;
	float row = floor(cell.y);
	cell.x += shift * mod(row, 2.0);
	vec2 inside = fract(cell);
	float near = 1.0 - smoothstep(0.25, 0.8, max(pixel.x / size.x, pixel.y / size.y));  // au loin : teinte moyenne
	float profile = mix(step(0.06, inside.x), 0.45 + 0.55 * sin(3.14159 * inside.x), round_shape);
	float overlap = smoothstep(0.0, 0.18, inside.y);  // ombre sous le rang supérieur
	float variation = mix(1.0 - contrast, 1.0 + contrast, random(vec2(floor(cell.x), row)));
	return tint * mix(mix(0.80, 0.72, round_shape), mix(0.55, 1.0, profile) * mix(0.6, 1.0, overlap) * variation, near);
}

void fragment() {
	vec2 p = vec2(UV.x, 1.0 - UV.y);  // glTF retourne l'axe vertical
	vec2 pixel = max(fwidth(p), vec2(0.001));
	vec3 tint = pow(COLOR.rgb, vec3(2.2));
	int kind = int(round(UV2.x));
	float stain = texture(grain, p / 9.0).r;
	float fine = texture(grain, p / 1.7).r;
	vec3 color;
	float roughness = 0.9;
	if (kind == CANAL) {
		color = courses(tint * 1.25, p, vec2(0.21, 0.36), 0.0, 1.0, 0.22, pixel);
	} else if (kind == PLATE) {
		color = courses(tint * 1.15, p, vec2(0.24, 0.33), 0.5, 0.0, 0.14, pixel);
	} else if (kind == SLATE) {
		color = courses(tint * 1.1, p, vec2(0.22, 0.16), 0.5, 0.0, 0.10, pixel);
		roughness = 0.6;
	} else if (kind == ZINC) {
		float seam = abs(fract(p.x / 0.65) - 0.5) * 0.65;
		float near = 1.0 - smoothstep(0.1, 0.5, pixel.x);
		color = tint * mix(1.0, mix(0.65, 1.0, smoothstep(0.012, 0.03 + pixel.x, seam)), near);
		roughness = 0.5;
	} else {
		color = tint * mix(0.75, 1.1, fine);
	}
	ALBEDO = color * mix(0.78, 1.12, stain) * mix(0.93, 1.05, fine);
	ROUGHNESS = roughness;
	SPECULAR = 0.25;
}
