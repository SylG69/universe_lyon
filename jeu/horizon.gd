class_name Horizon
extends Node3D
## Relief lointain (tools/ign/fetch_horizon.py) autour des tuiles. Sous une tuile, un morceau
## séparé n'apparaît que si elle est déchargée.

const BLOCK := 80  # mailles de 25 m par maillage
const SUNK := 8.0  # sous les tuiles, le relief lointain est abaissé pour rester caché aux raccords

var city: City
var patches := {}  # case de la grille de tuiles: MeshInstance3D
var columns: int
var rows: int
var points := PackedVector3Array()
var normals := PackedVector3Array()
var uvs := PackedVector2Array()
var material := StandardMaterial3D.new()


func setup(for_city: City) -> bool:
	city = for_city
	var folder := city.data_dir + "/horizon"
	if not FileAccess.file_exists(folder + "/horizon.json"):
		print("Pas de relief lointain : lancer tools/ign/fetch_horizon.py")
		return false
	var info: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(folder + "/horizon.json"))
	var heights := FileAccess.get_file_as_bytes(folder + "/relief.bin").to_float32_array()
	columns = info.colonnes
	rows = info.lignes
	var image := Image.load_from_file(folder + "/photo.jpg")
	image.generate_mipmaps()
	material.albedo_texture = ImageTexture.create_from_image(image)
	material.roughness = 0.95
	material.metallic_specular = 0.2
	var step: float = info.pas
	var covered := PackedByteArray()
	for j in rows:
		for i in columns:
			var p := city.to_local_position(info.extent[0] + (i + 0.5) * step, info.extent[3] - (j + 0.5) * step, heights[j * columns + i])
			covered.append(1 if city.covers(p) else 0)
			points.append(p)
			uvs.append(Vector2((i + 0.5) / columns, (j + 0.5) / rows))
	for j in rows:
		for i in columns:
			var at := j * columns
			var slope_x := (points[at + maxi(i - 1, 0)].y - points[at + mini(i + 1, columns - 1)].y) / (2 * step)
			var slope_z := (points[maxi(j - 1, 0) * columns + i].y - points[mini(j + 1, rows - 1) * columns + i].y) / (2 * step)
			normals.append(Vector3(slope_x, 1, slope_z).normalized())
	for k in points.size():
		if covered[k]:
			points[k].y -= SUNK
	var cells := {}  # morceau: indices des mailles
	for j in rows - 1:
		for i in columns - 1:
			var k := j * columns + i
			var hidden := covered[k] + covered[k + 1] + covered[k + columns] + covered[k + columns + 1] == 4
			var key: Variant = City.cell_at(points[k]) if hidden else "%d_%d" % [i / BLOCK, j / BLOCK]
			if key not in cells:
				cells[key] = PackedInt32Array()
			cells[key].append(k)
	for key: Variant in cells:
		var node := make_mesh(cells[key])
		if key is Vector2i:
			patches[key] = node
	return true


func make_mesh(cells: PackedInt32Array) -> MeshInstance3D:
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	var ranks := {}
	var vertices := PackedVector3Array()
	var used_normals := PackedVector3Array()
	var used_uvs := PackedVector2Array()
	var indices := PackedInt32Array()
	for k in cells:
		for corner: int in [k, k + 1, k + columns + 1, k, k + columns + 1, k + columns]:
			if corner not in ranks:
				ranks[corner] = vertices.size()
				vertices.append(points[corner])
				used_normals.append(normals[corner])
				used_uvs.append(uvs[corner])
			indices.append(ranks[corner])
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = used_normals
	arrays[Mesh.ARRAY_TEX_UV] = used_uvs
	arrays[Mesh.ARRAY_INDEX] = indices
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	mesh.surface_set_material(0, material)
	var node := MeshInstance3D.new()
	node.mesh = mesh
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(node)
	return node


func _process(_delta: float) -> void:
	for cell: Vector2i in patches:
		patches[cell].visible = not city.grid[cell].loaded
