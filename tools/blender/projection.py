"""Conversion Lambert CC46 (EPSG:3946) vers Lambert 93 (EPSG:2154), sans dépendance à PROJ."""
import numpy as np

A, F = 6378137.0, 1 / 298.257222101  # ellipsoïde GRS80, commun aux deux projections
E = np.sqrt(2 * F - F * F)


class Lambert:
    def __init__(self, lat0, lat1, lat2, lon0, x0, y0):
        lat0, lat1, lat2 = np.radians([lat0, lat1, lat2])

        def m(lat):
            return np.cos(lat) / np.sqrt(1 - (E * np.sin(lat)) ** 2)

        self.n = np.log(m(lat1) / m(lat2)) / np.log(self._t(lat1) / self._t(lat2))
        self.c = A * m(lat1) / (self.n * self._t(lat1) ** self.n)
        self.r0 = self.c * self._t(lat0) ** self.n
        self.lon0, self.x0, self.y0 = np.radians(lon0), x0, y0

    @staticmethod
    def _t(lat):
        s = E * np.sin(lat)
        return np.tan(np.pi / 4 - lat / 2) / ((1 - s) / (1 + s)) ** (E / 2)

    def forward(self, lon, lat):
        r, theta = self.c * self._t(lat) ** self.n, self.n * (lon - self.lon0)
        return self.x0 + r * np.sin(theta), self.y0 + self.r0 - r * np.cos(theta)

    def inverse(self, x, y):
        dx, dy = x - self.x0, self.r0 - (y - self.y0)
        t = (np.hypot(dx, dy) / self.c) ** (1 / self.n)
        lat = np.pi / 2 - 2 * np.arctan(t)
        for _ in range(8):
            s = E * np.sin(lat)
            lat = np.pi / 2 - 2 * np.arctan(t * ((1 - s) / (1 + s)) ** (E / 2))
        return np.arctan2(dx, dy) / self.n + self.lon0, lat


LAMBERT_93 = Lambert(46.5, 44.0, 49.0, 3.0, 700000.0, 6600000.0)
CC46 = Lambert(46.0, 45.25, 46.75, 3.0, 1700000.0, 5200000.0)


def cc46_to_lambert93(x, y):
    return LAMBERT_93.forward(*CC46.inverse(np.asarray(x, dtype=float), np.asarray(y, dtype=float)))
