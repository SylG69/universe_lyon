"""Contrôles des transports sans téléchargement. Lancement : python3 tests/test_horaires.py"""
import io
import math
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "transports"))
import fetch_horaires as h  # noqa: E402

MARDI = "20270112"
CALENDRIER = ("service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
              "S,1,1,1,1,1,0,0,20270101,20270131\nWE,0,0,0,0,0,1,1,20270101,20270131\n")


def gtfs(**tables) -> zipfile.ZipFile:
    memoire = io.BytesIO()
    with zipfile.ZipFile(memoire, "w") as archive:
        for nom, texte in tables.items():
            archive.writestr(f"{nom}.txt", "﻿" + texte)
    return zipfile.ZipFile(memoire)


class HorairesTest(unittest.TestCase):
    def test_projection_matches_official_lambert93_coordinates(self):
        # Mêmes arrêts servis par le WFS en EPSG:4171 et en EPSG:2154
        for lon, lat, x, y in ((4.82138703, 45.76210883, 841559.328, 6519688.647),
                               (4.8330193, 45.75762734, 842474.785, 6519212.029),
                               (4.83376022, 45.75657572, 842535.076, 6519096.614)):
            self.assertLess(math.dist(h.lambert93(lon, lat), (x, y)), 0.02)

    def test_calendar_and_exceptions(self):
        archive = gtfs(calendar=CALENDRIER, calendar_dates="service_id,date,exception_type\n"
                                                           f"AJOUT,{MARDI},1\nS,20270119,2\n")
        self.assertEqual(h.services_actifs(archive, MARDI), {"S", "AJOUT"})
        self.assertEqual(h.services_actifs(archive, "20270119"), set())
        self.assertEqual(h.services_actifs(archive, "20270116"), {"WE"})
        self.assertEqual(h.validite(archive), ["20270101", "20270131"])

    def test_night_trips_frequencies_and_buses(self):
        archive = gtfs(
            calendar=CALENDRIER,
            routes="route_id,route_short_name,route_type\nrD,D,1\nrBus,C20,3\n",
            trips="route_id,service_id,trip_id,trip_headsign,direction_id\n"
                  "rD,S,jour,Vaise,0\nrD,S,nuit,Vaise,0\nrD,S,freq,Vaise,1\nrD,WE,dimanche,Vaise,0\nrBus,S,bus,X,0\n",
            stop_times="trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                       "jour,8:04:00,8:04:00,c,10\njour,8:00:00,8:00:00,a,1\njour,,,b,2\n"
                       "nuit,24:58:00,24:58:00,a,1\nnuit,25:00:00,25:00:00,b,2\nnuit,25:02:00,25:02:00,c,10\n"
                       "freq,0:00:00,0:00:00,c,1\nfreq,0:04:00,0:04:00,a,2\n"
                       "dimanche,9:00:00,9:00:00,a,1\ndimanche,9:04:00,9:04:00,c,2\n"
                       "bus,8:00:00,8:00:00,a,1\nbus,8:04:00,8:04:00,c,2\n",
            frequencies="trip_id,start_time,end_time,headway_secs\nfreq,07:00:00,07:30:00,600\n")
        lignes = h.horaires_urbains(archive, MARDI)
        self.assertEqual(set(lignes), {"D"})
        aller, retour = lignes["D"]["directions"]["0"], lignes["D"]["directions"]["1"]
        self.assertEqual(len(aller), 1)  # l'heure interpolée rend les deux courses identiques
        self.assertEqual(h.departs_arret(aller, "a"), [28800, 89880])
        self.assertEqual(h.departs_arret(aller, "b"), [28920, 90000])
        self.assertEqual(h.departs_arret(aller, "c"), [])  # terminus
        self.assertEqual(h.departs_arret(retour, "c"), [25200, 25800, 26400])

    def test_trains_keep_stations_and_skip_coaches(self):
        archive = gtfs(
            calendar_dates=f"service_id,date,exception_type\nS,{MARDI},1\n",
            routes="route_id,route_short_name,route_type\nr,C1,2\n",
            trips="route_id,service_id,trip_id,trip_headsign\nr,S,t,1234\nr,S,car,99\n",
            stops="stop_id,stop_name,stop_lat,stop_lon\nStopArea:OCE87723197,Lyon Part Dieu,45.760596,4.859409\n"
                  "StopPoint:OCETrain TER-87723197,Lyon Part Dieu,45.760596,4.859409\n"
                  "StopPoint:OCECar TER-87723197,Lyon Part Dieu,45.760596,4.859409\n"
                  "StopPoint:OCETrain TER-1,Ailleurs,45,4\n",
            stop_times="trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                       "t,08:00:00,08:00:00,StopPoint:OCETrain TER-1,0\n"
                       "t,09:00:00,09:00:00,StopPoint:OCETrain TER-87723197,1\n"
                       "car,08:00:00,08:00:00,StopPoint:OCECar TER-87723197,0\n"
                       "car,09:00:00,09:00:00,StopPoint:OCETrain TER-1,1\n")
        gares = h.horaires_gares(archive, MARDI)
        self.assertEqual(gares["87723197"]["passages"],
                         [[32400, None, "Train TER", "1234", "C1", "Ailleurs", "Lyon Part Dieu"]])

    def test_network_order_direction_and_stray_stops(self):
        def point(nom, ident, lon, desserte):
            return {"properties": {"id": ident, "nom": nom, "desserte": desserte},
                    "geometry": {"coordinates": [lon, 45.76]}}

        def sens(nom, origine, code="NOM"):
            return {"properties": {"ligne": "F2", "type_trace": code, "famille_transport": "FUN", "sens": nom,
                                   "couleur_hex": "#000000", "nom_trace": nom, "code_trace": nom,
                                   "nom_origine": origine},
                    "geometry": {"coordinates": [[[4.82, 45.76], [4.83, 45.76]]]}}

        lignes, arrets = h.reseau_tcl(
            [sens("Aller", "Vieux Lyon"), sens("Retour", "Fourviere"), sens("Aller", "Fourviere", "TVX")],
            [point("Vieux Lyon Cat.", 1, 4.83, "F2:A,F2:R"), point("Fourvière", 2, 4.82, "F2:A,F2:R,C20:A"),
             point("Loin", 3, 4.85, "F2:A"), point("Bus", 4, 4.82, "C20:A")],
            [point("Accès", 9, 4.821, "2,77")])
        self.assertEqual(lignes["F2"]["sens"]["Aller"]["arrets"], ["1", "2"])  # tracé publié à l'envers
        self.assertEqual(lignes["F2"]["sens"]["Retour"]["arrets"], ["2", "1"])
        self.assertEqual(lignes["F2"]["sens"]["Aller"]["arrets_hors_trace"], ["3"])
        self.assertNotIn("4", arrets)
        self.assertEqual(len(arrets["2"]["acces"]), 1)


if __name__ == "__main__":
    unittest.main()
