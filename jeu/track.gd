class_name Track
extends Node3D
## Voie ferrée de Saint-Paul à Fleurieux : courbe, rails, traverses, caténaire, ponts et tunnels.
## Les données viennent de data/rail/voie.json (tools/rail/prepare_voie.py).
## Voie 0 : voie principale. Voie 1 : voie de croisement, confondue avec la première là où elle n'existe pas.

const RAIL_TOP := 0.42  # au-dessus du sol mesuré, qui varie de 30 cm sous la voie
const GAUGE := 1.435
const CHUNK := 20  # segments de 5 m par maillage
const WIRE := 5.6  # hauteur du fil de contact au-dessus du rail
const MIN_OFFSET := 2.5  # écart à partir duquel la seconde voie est dessinée
const RAILS_VISIBLE := 900.0
const DETAILS_VISIBLE := 350.0

var step := 5.0
var mains := PackedVector3Array()  # dessus du rail, dans l'axe de la voie 0
var sides := PackedVector3Array()  # vers la droite en allant vers Fleurieux
var offsets := PackedFloat32Array()
var tunnels: Array = []
var vaults: Array = []  # hauteur de voûte de chaque tunnel
var bridges: Array = []
var platforms: Array = []  # abscisse des gares
var length := 0.0
var tools := {}  # matériau : SurfaceTool du morceau en cours
var materials := {
	"ballast": flat_material(Color(0.36, 0.33, 0.30)),
	"rail": flat_material(Color(0.42, 0.36, 0.32), 0.45, 0.7),
	"beton": flat_material(Color(0.55, 0.54, 0.51)),
	"pierre": flat_material(Color(0.47, 0.43, 0.37)),
	"tunnel": flat_material(Color(0.10, 0.095, 0.09)),
	"noir": flat_material(Color(0.01, 0.01, 0.01), 1.0),
	"acier": flat_material(Color(0.40, 0.43, 0.42), 0.6, 0.4),
	"lampe": light_material(Color(1.0, 0.85, 0.6), 2.0),
}


static func flat_material(color: Color, roughness := 0.95, metallic := 0.0) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.roughness = roughness
	material.metallic = metallic
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	return material


static func light_material(color: Color, energy: float) -> StandardMaterial3D:
	var material := flat_material(color)
	material.emission_enabled = true
	material.emission = color
	material.emission_energy_multiplier = energy
	return material


## Grain projeté sur les trois axes : ces maillages n'ont pas de coordonnées de texture.
static func roughen(material: StandardMaterial3D, city: City, scale_: float) -> void:
	material.albedo_texture = city.grain
	material.albedo_color *= 1.9  # le grain est gris moyen
	material.uv1_triplanar = true
	material.uv1_world_triplanar = true
	material.uv1_scale = Vector3.ONE * scale_


func setup(data: Dictionary, city: City) -> void:
	step = data.pas
	tunnels = data.tunnels
	vaults = data.voutes
	bridges = data.ponts
	platforms = data.gares.map(func(station: Dictionary) -> float: return station.s)
	for p: Array in data.points:
		mains.append(city.to_local_position(p[0], p[1], p[2]) + Vector3.UP * RAIL_TOP)
		offsets.append(p[3])
	for i in mains.size():
		var along := mains[mini(i + 1, mains.size() - 1)] - mains[maxi(i - 1, 0)]
		sides.append(Vector3(-along.z, 0, along.x).normalized())
	length = (mains.size() - 1) * step
	materials.noir.cull_mode = BaseMaterial3D.CULL_BACK
	materials.noir.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	roughen(materials.ballast, city, 3.0)
	roughen(materials.pierre, city, 0.8)
	roughen(materials.beton, city, 0.8)
	for first in range(0, mains.size() - 1, CHUNK):
		build_chunk(first, mini(first + CHUNK, mains.size() - 1))
	for pier: Array in data.piles:
		build_pier(int(pier[0] / step), city.to_local_position(0, 0, pier[1]).y)
	flush(0.0)


func build_pier(i: int, low: float) -> void:
	var center := corner(i, 0)
	var top := center.y - 1.4
	center.y = (top + low - 1.0) / 2
	box("pierre", center, sides[i] * 2.0, Vector3.UP * (top - low + 1.0) / 2, sides[i].cross(Vector3.UP) * 0.9)


func vault_at(s: float) -> float:
	for k in tunnels.size():
		if s > tunnels[k][0] - step and s < tunnels[k][1] + step:
			return vaults[k]
	return 6.2


## Point du dessus du rail, dans l'axe de la voie demandée.
func point(s: float, way := 0) -> Vector3:
	var at := clampf(s / step, 0.0, mains.size() - 1.001)
	var i := int(at)
	return corner(i, way).lerp(corner(i + 1, way), at - i)


func corner(i: int, way: int) -> Vector3:
	return mains[i] + sides[i] * offsets[i] * way


func right(s: float) -> Vector3:
	return sides[clampi(roundi(s / step), 0, sides.size() - 1)]


func inside(s: float, spans: Array) -> bool:
	return spans.any(func(span: Array) -> bool: return s > span[0] and s < span[1])


## Abscisse la plus proche d'un point, à step près.
func nearest(place: Vector3) -> float:
	var best := INF
	var found := 0
	for i in mains.size():
		var d := mains[i].distance_squared_to(place)
		if d < best:
			best = d
			found = i
	return found * step


func quad(material: String, a: Vector3, b: Vector3, c: Vector3, d: Vector3) -> void:
	if material not in tools:
		tools[material] = SurfaceTool.new()
		tools[material].begin(Mesh.PRIMITIVE_TRIANGLES)
	var tool: SurfaceTool = tools[material]
	tool.set_normal((c - a).cross(b - a).normalized())
	for v: Vector3 in [a, b, c, a, c, d]:
		tool.add_vertex(v)


## Relie deux profils ouverts de même taille.
func loft(material: String, from: Array, to: Array) -> void:
	for i in from.size() - 1:
		quad(material, from[i], to[i], to[i + 1], from[i + 1])


func box(material: String, center: Vector3, x: Vector3, y: Vector3, z: Vector3) -> void:
	for axes: Array in [[x, y, z], [y, z, x], [z, x, y]]:
		for sign: float in [1.0, -1.0]:
			var n: Vector3 = axes[0] * sign
			var u: Vector3 = axes[1] * sign
			var v: Vector3 = axes[2]
			quad(material, center + n - u - v, center + n - u + v, center + n + u + v, center + n + u - v)


func flush(visible_range: float, parent: Node3D = self, shadows := true) -> MeshInstance3D:
	var mesh := ArrayMesh.new()
	for name: String in tools:
		tools[name].set_material(materials[name])
		tools[name].commit(mesh)
	tools.clear()
	var node := MeshInstance3D.new()
	node.mesh = mesh
	if visible_range > 0:
		node.visibility_range_end = visible_range
	if not shadows:
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(node)
	return node


## Profil (écart latéral, hauteur) placé au point i de la voie.
func profile(i: int, way: int, shape: Array) -> Array:
	var origin := corner(i, way)
	return shape.map(func(p: Vector2) -> Vector3: return origin + sides[i] * p.x + Vector3.UP * p.y)


func build_chunk(first: int, last: int) -> void:
	const BALLAST: Array[Vector2] = [Vector2(-2.9, -1.0), Vector2(-1.7, -0.18), Vector2(1.7, -0.18), Vector2(2.9, -1.0)]
	const DECK: Array[Vector2] = [Vector2(-2.6, 0.75), Vector2(-2.6, -1.5), Vector2(2.6, -1.5), Vector2(2.6, 0.75)]
	const VAULT: Array[Vector2] = [Vector2(-2.7, -0.5), Vector2(-2.7, 3.6), Vector2(-2.0, 5.3), Vector2(-0.9, 6.2),
		Vector2(0.9, 6.2), Vector2(2.0, 5.3), Vector2(2.7, 3.6), Vector2(2.7, -0.5)]
	var half := GAUGE / 2
	var sleepers: Array[Transform3D] = []
	var decks := false
	for i in range(first, last):
		var s := i * step
		var covered := inside(s + step / 2, tunnels)
		var ways := [0, 1] if minf(absf(offsets[i]), absf(offsets[i + 1])) > 0.05 else [0]
		for way: int in ways:
			loft("ballast", profile(i, way, BALLAST), profile(i + 1, way, BALLAST))
			for rail: float in [-half, half]:
				var shape: Array[Vector2] = [Vector2(rail - 0.035, -0.17), Vector2(rail - 0.035, 0), Vector2(rail + 0.035, 0), Vector2(rail + 0.035, -0.17)]
				loft("rail", profile(i, way, shape), profile(i + 1, way, shape))
			if inside(s, bridges) or inside(s + step, bridges):
				loft("beton", profile(i, way, DECK), profile(i + 1, way, DECK))
				decks = true
			var a := corner(i, way)
			var b := corner(i + 1, way)
			if not covered:
				var wire := Vector3.UP * WIRE
				box("acier", (a + b) / 2 + wire, (b - a) / 2, Vector3.UP * 0.012, sides[i] * 0.012)
				box("acier", (a + b) / 2 + wire + Vector3.UP * 1.2, (b - a) / 2, Vector3.UP * 0.012, sides[i] * 0.012)
			for k in 8:
				var along := (b - a).normalized()
				sleepers.append(Transform3D(Basis(sides[i], Vector3.UP, along.cross(Vector3.UP)).orthonormalized(),
					a.lerp(b, (k + 0.5) / 8.0) - Vector3.UP * 0.26))
		if covered:
			# La voûte s'élargit là où il y a deux voies
			var top := vault_at(s)
			var wide := func(j: int) -> Array:
				return VAULT.map(func(p: Vector2) -> Vector3:
					var shift := offsets[j] if signf(p.x) == signf(offsets[j]) else 0.0
					return mains[j] + sides[j] * (p.x + shift) + Vector3.UP * minf(p.y, top))
			loft("tunnel", wide.call(i), wide.call(i + 1))
			if i % 4 == 0:
				box("lampe", mains[i] + sides[i] * (minf(offsets[i], 0.0) - 2.6) + Vector3.UP * 3.0, sides[i] * 0.06,
					Vector3.UP * 0.1, sides[i].cross(Vector3.UP) * 0.3)
		elif i % 10 == 5 and not near_platform(s):
			pole(i)
		for span: Array in tunnels:
			if s <= span[0] and s + step > span[0]:
				portal(i, -1)
			if s <= span[1] and s + step > span[1]:
				portal(i + 1, 1)
	flush(RAILS_VISIBLE * 2 if decks else RAILS_VISIBLE)
	var grid := MultiMesh.new()
	grid.transform_format = MultiMesh.TRANSFORM_3D
	var beam := BoxMesh.new()
	beam.size = Vector3(2.5, 0.2, 0.26)
	beam.material = materials.beton
	grid.mesh = beam
	grid.instance_count = sleepers.size()
	for i in sleepers.size():
		grid.set_instance_transform(i, sleepers[i])
	var node := MultiMeshInstance3D.new()
	node.multimesh = grid
	node.visibility_range_end = DETAILS_VISIBLE
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(node)


func near_platform(s: float) -> bool:
	return platforms.any(func(center: float) -> bool: return absf(center - s) < 40.0)


## Poteau de caténaire, du côté opposé à la seconde voie, avec une console par voie.
func pole(i: int) -> void:
	var out := -1.0 if offsets[i] >= 0 else 1.0
	var foot := mains[i] + sides[i] * out * 3.0
	var along := sides[i].cross(Vector3.UP)
	box("acier", foot + Vector3.UP * 3.0, sides[i] * 0.11, Vector3.UP * 4.4, along * 0.11)
	var reach := absf(offsets[i]) + 3.0 if absf(offsets[i]) > MIN_OFFSET else 3.0
	box("acier", foot - sides[i] * out * reach / 2 + Vector3.UP * (WIRE + 1.2), sides[i] * reach / 2, Vector3.UP * 0.04, along * 0.04)
	box("acier", foot - sides[i] * out * reach / 2 + Vector3.UP * (WIRE + 0.25), sides[i] * reach / 2, Vector3.UP * 0.03, along * 0.03)


## Entrée de tunnel en pierre. Le fond noir n'est visible que de l'extérieur : le relief couvre l'ouverture.
func portal(i: int, outward: int) -> void:
	var along := (mains[mini(i + 1, mains.size() - 1)] - mains[maxi(i - 1, 0)]).normalized() * outward
	var origin := mains[i] + along * 2.0
	var left := minf(offsets[i], 0.0) - 2.7
	var right_edge := maxf(offsets[i], 0.0) + 2.7
	var top := vault_at(i * step)
	var wall := top + 1.4
	var at := func(x: float, y: float, depth: float) -> Vector3: return origin + sides[i] * x + Vector3.UP * y - along * depth
	var arch: Array[Vector2] = []
	var middle := (left + right_edge) / 2
	for k in 13:
		var angle := PI - PI * k / 12.0
		arch.append(Vector2(middle + cos(angle) * (right_edge - left) / 2, top - 2.8 + sin(angle) * 2.8))
	arch.push_front(Vector2(left, -0.6))
	arch.append(Vector2(right_edge, -0.6))
	for k in arch.size() - 1:
		var a := arch[k]
		var b := arch[k + 1]
		# Façade au-dessus de l'arc, puis épaisseur de la voûte
		quad("pierre", at.call(a.x, a.y, 0), at.call(b.x, b.y, 0), at.call(b.x, wall, 0), at.call(a.x, wall, 0))
		quad("pierre", at.call(a.x, a.y, 0), at.call(b.x, b.y, 0), at.call(b.x, b.y, 1.0), at.call(a.x, a.y, 1.0))
		# Fond, en éventail depuis le bas
		var hub := Vector2(middle, 1.0)
		var from: Vector2 = a if outward < 0 else b
		var to: Vector2 = b if outward < 0 else a
		quad("noir", at.call(hub.x, hub.y, 1.0), at.call(from.x, from.y, 1.0), at.call(to.x, to.y, 1.0), at.call(to.x, to.y, 1.0))
	for edge: Array in [[left - 4.0, left], [right_edge, right_edge + 4.0]]:
		quad("pierre", at.call(edge[0], -1.0, 0), at.call(edge[1], -1.0, 0), at.call(edge[1], wall, 0), at.call(edge[0], wall, 0))
	box("beton", at.call(middle, wall + 0.1, 0.3), sides[i] * ((right_edge - left) / 2 + 4.3), Vector3.UP * 0.25, along * 0.6)
