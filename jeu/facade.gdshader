shader_type spatial;
// Façades calculées : enduit, soubassement, fenêtres, volets et rez-de-chaussée, sans image.
// Faces arrière masquées : l'envers d'un mur mitoyen traverserait celui du voisin, presque au même plan.
// Mesures fournies par tools/blender/facades.py (UV en mètres, UV2 : travée et égout, COLOR : teinte).

uniform sampler2D grain : filter_linear_mipmap, repeat_enable;

const float STOREY = 3.1;  // mêmes valeurs dans facades.py
const float GROUND_STOREY = 1.2;
const vec3 STONE = vec3(0.60, 0.54, 0.43);

// Part du pixel couverte par l'intervalle [low, high] ; period : répétition, pour se fondre en moyenne au loin
float band(float x, float low, float high, float size, float period) {
	float inside = clamp((x - low) / size + 0.5, 0.0, 1.0) * clamp((high - x) / size + 0.5, 0.0, 1.0);
	return mix(inside, (high - low) / period, smoothstep(0.35, 0.9, size / period));
}

float random(vec2 p) {
	p = fract(p * vec2(0.1031, 0.1137));
	p += dot(p, p.yx + 33.33);
	return fract((p.x + p.y) * p.x * 7.13);
}

vec3 shutter_color(float pick) {
	if (pick < 0.30) return vec3(0.30, 0.36, 0.38);
	if (pick < 0.55) return vec3(0.20, 0.27, 0.21);
	if (pick < 0.75) return vec3(0.24, 0.14, 0.08);
	return vec3(0.52, 0.50, 0.45);
}

void fragment() {
	float u = UV.x;
	float v = 1.0 - UV.y;  // glTF retourne l'axe vertical
	float bay = UV2.x;
	float eave = max(1.0 - UV2.y, 0.1);
	float floors = max(1.0, round(eave / STOREY - (GROUND_STOREY - 1.0)));
	float storey = eave / (floors + GROUND_STOREY - 1.0);
	vec3 tint = pow(COLOR.rgb, vec3(2.2));
	vec2 seed = round(COLOR.rg * 255.0) + round(COLOR.b * 255.0) * vec2(3.0, 7.0);
	float style = random(seed);
	float style2 = random(seed + 17.0);
	vec2 size = max(fwidth(UV), vec2(0.004));

	float stain = texture(grain, vec2(u, v) / 7.0).r;
	float fine = texture(grain, vec2(u, v) / 1.3).r;
	vec3 color = tint * mix(0.86, 1.08, stain) * mix(0.94, 1.05, fine);
	color *= mix(0.80, 1.0, smoothstep(0.0, 2.5, v));  // salissures au pied du mur
	float roughness = 0.95;

	float ground = GROUND_STOREY * storey;
	bool street_level = v < ground;
	float level = street_level ? 0.0 : 1.0 + floor((v - ground) / storey);
	float y = street_level ? v : mod(v - ground, storey);
	if (bay > 0.5 && v > 0.0 && level < floors) {
		float column = floor(u / bay);
		float x = u - (column + 0.5) * bay;
		float pick = random(seed + vec2(column, level) * vec2(13.0, 29.0));
		vec3 trim = mix(tint, STONE * 1.15, 0.65);
		float half_width = 0.5 * min(mix(0.95, 1.2, style2), bay * 0.5);
		float low = street_level ? 1.0 : mix(0.55, 0.9, style2);
		float high = min(low + 2.05, storey * (street_level ? GROUND_STOREY : 1.0) - 0.4);
		bool shop = false;
		if (street_level) {
			// Une porte, et des vitrines dans les immeubles hauts
			bool door = column == floor(style2 * 3.0);
			shop = !door && floors >= 4.0 && style > 0.35;
			if (shop) {
				half_width = 0.5 * bay - 0.28;
				low = 0.6;
				high = ground - 0.95;
			} else if (door) {
				low = 0.0;
				high = 2.45;
			}
			color = mix(color, mix(tint, STONE, 0.5) * mix(0.8, 1.05, stain), style2 > 0.45 ? 0.85 : 0.0);
			float sign_band = shop ? band(y, ground - 0.85, ground - 0.35, size.y, storey) * band(x, -half_width, half_width, size.x, bay) : 0.0;
			color = mix(color, shutter_color(fract(pick * 7.0)) * 0.9, sign_band);
			if (door) {
				float leaf = band(x, -half_width, half_width, size.x, bay) * band(y, 0.0, high, size.y, storey);
				float panels = band(abs(x), 0.07, half_width - 0.08, size.x, 0.5 * bay) * band(fract(y / 0.8), 0.1, 0.92, size.y / 0.8, 1.0);
				float frame = band(x, -half_width - 0.16, half_width + 0.16, size.x, bay) * band(y, 0.0, high + 0.18, size.y, storey);
				color = mix(color, trim, frame);
				color = mix(color, shutter_color(style2 * 0.75) * mix(0.35, 0.6, panels), leaf);
				half_width = 0.0;
			}
		}
		if (half_width > 0.0) {
			float surround = band(x, -half_width - 0.14, half_width + 0.14, size.x, bay) * band(y, low - 0.14, high + 0.16, size.y, storey);
			color = mix(color, trim, surround);
			if (!shop && floors < 6.0 && style < 0.6 && bay > 4.2 * half_width) {
				float wing = half_width * 0.95;
				float shutters = band(abs(x), half_width + 0.03, half_width + wing, size.x, 0.5 * bay) * band(y, low, high, size.y, storey);
				float slats = mix(0.82, 1.0, band(fract(y / 0.09), 0.25, 1.0, size.y / 0.09, 1.0));
				color = mix(color, shutter_color(fract(style * 5.0)) * slats, shutters);
			}
			float opening = band(x, -half_width, half_width, size.x, bay) * band(y, low, high, size.y, storey);
			float inner = band(x, -half_width + 0.07, half_width - 0.07, size.x, bay) * band(y, low + 0.08, high - 0.07, size.y, storey);
			float panes = 1.0 - band(abs(x), 0.0, 0.035, size.x, 0.5 * bay);
			panes *= shop ? 1.0 - band(y, high - 0.55, high - 0.48, size.y, storey) : 1.0 - band(fract((y - low) / (high - low) * 3.0), 0.0, 0.05, size.y * 1.5, 1.0);
			vec3 glass = mix(vec3(0.025, 0.035, 0.045), vec3(0.30, 0.28, 0.25), shop ? 0.08 : step(0.55, pick) * 0.55 * smoothstep(0.1, 0.45, abs(x) / half_width));
			color = mix(color, shop ? shutter_color(fract(pick * 7.0)) * 0.7 : vec3(0.55, 0.54, 0.50), opening);
			color = mix(color, glass, inner * panes);
			roughness = mix(roughness, 0.18, inner * panes * 0.8);
		}
	}
	if (bay > 0.5) {
		float top = ground + (floors - 1.0) * storey;
		float course = band(v, ground - 0.12, ground + 0.10, size.y, 4.0 * storey) * step(2.0, floors);
		course = max(course, band(v, top - 0.28, top, size.y, 4.0 * storey));
		color = mix(color, mix(tint, STONE * 1.2, 0.6), course * 0.8);
	}
	color = mix(color, STONE * 0.75 * mix(0.8, 1.1, fine), band(v, -50.0, 0.5, size.y, 1000.0) * 0.8);  // soubassement
	ALBEDO = color;
	ROUGHNESS = roughness;
	SPECULAR = 0.3;
}
