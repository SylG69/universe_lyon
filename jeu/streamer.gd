class_name Streamer
extends Node
## File d'attente de chargement en arrière-plan. Une demande remplace la précédente de même objet et
## même sujet. Les collisions passent en premier, puis le plus proche du joueur.

const PARALLEL := 3
const APPLY_BUDGET_USEC := 3000  # temps par image consacré à installer ce qui vient d'arriver

var focus := Vector3.ZERO
var waiting := {}  # [objet, sujet]: {path, apply, urgent}
var running := {}  # chemin: [objet, sujet]
var budget := APPLY_BUDGET_USEC


func request(path: String, tile: CityTile, subject: String, apply: Callable, urgent := false) -> void:
	waiting[[tile, subject]] = {"path": path, "apply": apply, "urgent": urgent}


func cancel(tile: CityTile, subject: String) -> void:
	waiting.erase([tile, subject])


func is_idle() -> bool:
	return waiting.is_empty() and running.is_empty()


func _process(_delta: float) -> void:
	var start := Time.get_ticks_usec()
	for path: String in running.keys():
		var status := ResourceLoader.load_threaded_get_status(path)
		if status == ResourceLoader.THREAD_LOAD_IN_PROGRESS:
			continue
		if Time.get_ticks_usec() - start > budget:
			return
		var key: Array = running[path]
		running.erase(path)
		var job: Dictionary = waiting.get(key, {})
		var resource := ResourceLoader.load_threaded_get(path) if status == ResourceLoader.THREAD_LOAD_LOADED else null
		if resource == null:
			push_error("Chargement impossible : " + path)
		# Entre-temps le joueur a pu s'éloigner et la demande changer : on jette alors le résultat
		if job.get("path", "") == path:
			waiting.erase(key)
			if resource:
				job.apply.call(resource)
	while running.size() < PARALLEL:
		var best: Array = []
		var best_score := INF
		for key: Array in waiting:
			if waiting[key].path in running:
				continue
			var score: float = key[0].distance_to(focus) + (0.0 if waiting[key].urgent else 10000.0 if key[1] != "tuile" else 5000.0)
			if score < best_score:
				best_score = score
				best = key
		if best.is_empty():
			return
		var path: String = waiting[best].path
		if ResourceLoader.load_threaded_request(path, "", false, ResourceLoader.CACHE_MODE_IGNORE) != OK:
			push_error("Chargement impossible : " + path)
			waiting.erase(best)
			continue
		running[path] = best
