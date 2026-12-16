class_name Timetable
extends RefCounted
## Position des trains selon l'heure : entre deux arrêts, un train accélère, roule puis freine
## pour arriver à l'heure de la fiche. Temps en secondes depuis minuit.

const ACCELERATION := 0.8
const TOP_SPEED := 27.8  # 100 km/h, vitesse maximale de la ligne
const DWELL := 30.0  # arrêt minimal en gare
const BEFORE := 300.0  # présence à quai avant le départ de l'origine, et après le terminus
const DAY := 86400.0


class Run:
	## Un train du jour. stops : [rang de gare, arrivée, départ] avec les heures réellement tenues.
	var number: String
	var direction: int  # 1 vers Fleurieux
	var stops: Array = []
	var leaves_world: bool  # continue au-delà de la voie construite
	var enters_world: bool


var stations: Array = []
var runs: Array[Run] = []
var track_end: float


func setup(data: Dictionary, length: float) -> void:
	stations = data.gares
	track_end = length
	var ranks := {}
	for i in stations.size():
		ranks[stations[i].nom] = i
	for train: Dictionary in data.trains:
		var run := Run.new()
		run.number = train.numero
		var first: int = ranks[train.arrets[0][0]]
		var last: int = ranks[train.arrets[-1][0]]
		run.direction = 1 if last > first else -1
		run.leaves_world = last == stations.size() - 1
		run.enters_world = first == stations.size() - 1
		var previous := 0.0
		for stop: Array in train.arrets:
			var arrival: float = stop[1] * 60.0
			var departure: float = stop[2] * 60.0
			while arrival < previous - DAY / 2:  # après minuit
				arrival += DAY
				departure += DAY
			if run.stops:
				var before: Array = run.stops[-1]
				arrival = maxf(arrival, before[2] + shortest(distance(before[0], ranks[stop[0]])))
			departure = maxf(departure, arrival + DWELL)
			run.stops.append([ranks[stop[0]], arrival, departure])
			previous = departure
		runs.append(run)


func distance(a: int, b: int) -> float:
	return absf(stations[a].s - stations[b].s)


static func shortest(d: float) -> float:
	var ramp := TOP_SPEED * TOP_SPEED / ACCELERATION
	return d / TOP_SPEED + TOP_SPEED / ACCELERATION if d > ramp else 2 * sqrt(d / ACCELERATION)


## Distance parcourue t secondes après le départ, pour un trajet de longueur d en duration secondes.
static func travelled(d: float, duration: float, t: float) -> float:
	var a := ACCELERATION
	var speed := (a * duration - sqrt(maxf(a * a * duration * duration - 4 * a * d, 0.0))) / 2
	var ramp := speed / a
	if t < ramp:
		return a * t * t / 2
	if t > duration - ramp:
		return d - a * (duration - t) * (duration - t) / 2
	return speed * (t - ramp / 2)


## {s, stop} à cette heure : stop est le rang de l'arrêt si le train est à quai, sinon -1. Vide hors service.
func locate(run: Run, time: float) -> Dictionary:
	if time < run.stops[0][1] - BEFORE:
		time += DAY
	var count := run.stops.size()
	# Arrivée depuis L'Arbresle, ou départ vers L'Arbresle : hors de la partie construite
	if time < run.stops[0][1]:
		if run.enters_world:
			var left: float = run.stops[0][1] - time
			var away := ACCELERATION * left * left / 2
			var from: float = stations[run.stops[0][0]].s
			return {"s": from + away, "stop": -1} if from + away < track_end - Train.HALF else {}
		return {"s": stations[run.stops[0][0]].s, "stop": 0}
	for i in count:
		var s: float = stations[run.stops[i][0]].s
		if time <= run.stops[i][2]:
			return {"s": s, "stop": i}
		if i + 1 < count and time < run.stops[i + 1][1]:
			var next: float = stations[run.stops[i + 1][0]].s
			return {"s": s + run.direction * travelled(absf(next - s), run.stops[i + 1][1] - run.stops[i][2], time - run.stops[i][2]), "stop": -1}
	var since: float = time - run.stops[-1][2]
	var end: float = stations[run.stops[-1][0]].s
	if run.leaves_world:
		var gone := ACCELERATION * since * since / 2
		return {"s": end + gone, "stop": -1} if end + gone < track_end - Train.HALF else {}
	return {"s": end, "stop": count - 1} if since < BEFORE else {}


## Secondes avant le départ de l'arrêt stop.
func until_departure(run: Run, stop: int, time: float) -> float:
	return fposmod(run.stops[stop][2] - time + DAY / 2, DAY) - DAY / 2


## Prochains départs d'une gare : [secondes avant l'arrivée, train, rang de l'arrêt], du plus proche au plus lointain.
func next_departures(station: int, time: float, direction := 0) -> Array:
	var found := []
	for run in runs:
		if direction and run.direction != direction:
			continue
		for i in run.stops.size():
			if run.stops[i][0] == station and (i < run.stops.size() - 1):
				var wait := fposmod(run.stops[i][2] - time, DAY)
				found.append([maxf(wait - (run.stops[i][2] - run.stops[i][1]), 0.0), run, i, wait])
	found.sort_custom(func(a: Array, b: Array) -> bool: return a[3] < b[3])
	return found


static func clock(time: float) -> String:
	var minutes := int(fposmod(time, DAY) / 60)
	return "%02d:%02d" % [minutes / 60, minutes % 60]
