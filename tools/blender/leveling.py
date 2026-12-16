"""Relief préparé pour le jeu : bruit du LiDAR lissé, chaussées aplanies.

Le résultat est une altitude par sommet du terrain maillé : sol, rues, ponts et bâtiments partagent
ainsi la même surface. Les profils de rue sont calculés une fois pour toute la zone et les calculs
par tuile ont une portée inférieure au débord du MNT : deux tuiles voisines restent jointives.
"""
import math

import numpy as np

import roads
import terrain

# Lissage du MNT
MEDIAN_SIZE = 2.5  # m
GAUSS_SIGMA = 1.5  # m
KEEP_BELOW, KEEP_ABOVE = 0.3, 0.6  # m : un écart plus fort est un vrai relief (mur, quai), laissé tel quel
WATER_MARGIN = 8.0  # m autour de l'eau sans lissage

# Chaussées
PROFILE_STEP = 2.0  # m entre deux altitudes le long de l'axe
PROFILE_WINDOW = 25.0  # m : longueur sur laquelle l'altitude est moyennée
BLEND = 3.0  # m de raccord entre la chaussée et le terrain
MNT_MARGIN = 100.0  # m de débord du MNT autour d'une tuile (tools/ign/fetch_ign_tiles.py)
WALL_LOW, WALL_HIGH = 1.0, 2.0  # m d'écart avec la rue : au-delà, le point est de l'autre côté d'un mur


class StreetProfile:
    """Altitude lissée le long de l'axe d'une rue."""

    def __init__(self, section):
        self.section = section
        self.s = np.concatenate([[0.0], np.cumsum(section.lengths)])  # abscisse des sommets
        count = max(1, math.ceil(self.s[-1] / PROFILE_STEP))
        self.along = np.linspace(0.0, self.s[-1], count + 1)
        self.z = None

    def measure_points(self):
        """Points (axe, travers, 2) : la médiane en travers écarte voitures, bordures et pieds de mur."""
        points = np.array(self.section.points)
        axis = np.column_stack([np.interp(self.along, self.s, points[:, k]) for k in (0, 1)])
        segment = np.clip(np.searchsorted(self.s, self.along, side="right") - 1, 0, len(points) - 2)
        direction = (points[segment + 1] - points[segment]) / np.array(self.section.lengths)[segment, None]
        normal = np.column_stack([-direction[:, 1], direction[:, 0]])
        offsets = np.linspace(-0.35, 0.35, 5) * self.section.width
        return axis[:, None, :] + normal[:, None, :] * offsets[None, :, None]


def smooth_profile(along, z):
    """Régression linéaire locale : lisse les bosses sans aplatir les pentes, y compris aux extrémités."""
    known = np.isfinite(z)
    if not known.any():
        return None
    z = np.interp(along, along[known], z[known])
    result = np.empty_like(z)
    for i, s in enumerate(along):
        d = along - s
        weight = np.maximum(0.0, 1.0 - np.abs(d) / PROFILE_WINDOW)
        total, first, second = weight.sum(), (weight * d).sum(), (weight * d * d).sum()
        determinant = total * second - first * first
        mean, slope = (weight * z).sum(), (weight * d * z).sum()
        result[i] = (second * mean - first * slope) / determinant if determinant > 1e-9 else mean / total
    return result


def street_profiles(streets, manifest: dict, elevation_of) -> list:
    """Profils des rues carrossables. Les rues d'un même carrefour s'y rejoignent à la même altitude."""
    profiles = [StreetProfile(s) for s in streets if not s.is_path]
    if not profiles:
        return []
    points = [p.measure_points() for p in profiles]
    flat = np.concatenate([p.reshape(-1, 2) for p in points])
    heights = np.full(len(flat), np.nan)
    for filename, info in manifest.items():  # tuile par tuile : toutes ne tiennent pas en mémoire
        b = info["tile_bounds"]
        low, high = (b["xmin"], b["ymin"]), (b["xmax"], b["ymax"])
        wanted = ((flat >= low) & (flat < high)).all(axis=1)
        # Débord du MNT : au bord d'une zone, la rue doit suivre le même profil que dans la zone voisine
        wanted |= np.isnan(heights) & ((flat >= np.subtract(low, MNT_MARGIN)) & (flat < np.add(high, MNT_MARGIN))).all(axis=1)
        elevation = elevation_of(filename) if wanted.any() else None
        if elevation is not None:
            heights[wanted] = elevation.sample(flat[wanted, 0], flat[wanted, 1])

    start, kept, ends = 0, [], {}
    for profile, p in zip(profiles, points):
        across = heights[start:start + p[..., 0].size].reshape(p.shape[:2])
        start += across.size
        profile.z = smooth_profile(profile.along, np.median(across, axis=1))
        if profile.z is not None:
            kept.append(profile)
            for node, end in zip(profile.section.nodes, (0, -1)):
                ends.setdefault(node, []).append(profile.z[end])
    for profile in kept:
        length = profile.along[-1]
        reach = min(length, PROFILE_WINDOW)
        first, last = (np.mean(ends[n]) - profile.z[e] for n, e in zip(profile.section.nodes, (0, -1)))
        profile.z = (profile.z + first * np.maximum(0.0, 1.0 - profile.along / reach)
                     + last * np.maximum(0.0, 1.0 - (length - profile.along) / reach))
    return kept


def smooth_raster(z, pixel: float):
    """Médiane puis gaussienne ; les ruptures franches gardent leurs altitudes d'origine."""
    radius = max(1, round(MEDIAN_SIZE / pixel / 2))
    size = 2 * radius + 1
    padded = np.pad(z.astype(np.float32), radius, mode="edge")
    median = np.empty_like(z)
    for start in range(0, len(z), 100):  # par bandes, pour la mémoire
        band = padded[start:start + 100 + 2 * radius]
        windows = np.lib.stride_tricks.sliding_window_view(band, (size, size))
        median[start:start + 100] = np.median(windows.reshape(*windows.shape[:2], -1), axis=-1)

    reach = math.ceil(3 * GAUSS_SIGMA / pixel)
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) * pixel / GAUSS_SIGMA) ** 2)
    kernel /= kernel.sum()
    smooth = median
    for axis in (0, 1):
        width = [(reach, reach) if a == axis else (0, 0) for a in (0, 1)]
        windows = np.lib.stride_tricks.sliding_window_view(np.pad(smooth, width, mode="edge"), len(kernel), axis=axis)
        smooth = windows @ kernel
    change = smooth - z
    weight = np.clip((KEEP_ABOVE - np.abs(change)) / (KEEP_ABOVE - KEEP_BELOW), 0.0, 1.0)
    return np.where(np.isfinite(change), z + weight * change, z)


def street_influence(profile, gx, gy):
    """
    Retourne (zone de la grille, poids, priorité, altitude de la rue) ; None si la rue est ailleurs.
    Le poids vaut 1 sur la chaussée et une maille autour, puis décroît sur BLEND mètres. La priorité départage
    les rues d'un carrefour : sur l'axe de l'une, le bout des autres ne doit pas faire de marche.
    """
    section = profile.section
    step = terrain.TERRAIN_STEP
    core = section.width / 2 + step
    reach = core + BLEND
    points = np.array(section.points)

    def window(low, high):
        col = [np.clip(math.floor((low[0] - gx[0, 0]) / step), 0, gx.shape[1]),
               np.clip(math.ceil((high[0] - gx[0, 0]) / step) + 1, 0, gx.shape[1])]
        row = [np.clip(math.floor((low[1] - gy[0, 0]) / step), 0, gx.shape[0]),
               np.clip(math.ceil((high[1] - gy[0, 0]) / step) + 1, 0, gx.shape[0])]
        return row, col

    (r0, r1), (c0, c1) = window(points.min(axis=0) - reach, points.max(axis=0) + reach)
    if r0 >= r1 or c0 >= c1:
        return None
    distance = np.full((r1 - r0, c1 - c0), np.inf)
    abscissa = np.zeros_like(distance)
    for p, q, s, length in zip(points, points[1:], profile.s, section.lengths):
        (i0, i1), (j0, j1) = window(np.minimum(p, q) - reach, np.maximum(p, q) + reach)
        if i0 >= i1 or j0 >= j1:
            continue
        x, y = gx[i0:i1, j0:j1] - p[0], gy[i0:i1, j0:j1] - p[1]
        dx, dy = (q - p) / length
        t = np.clip(x * dx + y * dy, 0.0, length)
        d = np.hypot(x - t * dx, y - t * dy)
        area = (slice(i0 - r0, i1 - r0), slice(j0 - c0, j1 - c0))
        closer = d < distance[area]
        distance[area] = np.where(closer, d, distance[area])
        abscissa[area] = np.where(closer, s + t, abscissa[area])
    weight = np.clip((reach - distance) / BLEND, 0.0, 1.0)
    return (slice(r0, r1), slice(c0, c1)), weight, 1.0 / (distance ** 2 + 0.1), np.interp(abscissa, profile.along, profile.z)


def prepare(elevation, bodies, profiles):
    """Retourne le relief lissé et aplani, une altitude par sommet du maillage."""
    step = terrain.TERRAIN_STEP
    rows, cols = elevation.z.shape
    xs = sorted((elevation.x0, elevation.x0 + (cols - 1) * elevation.dx))
    ys = sorted((elevation.y0, elevation.y0 + (rows - 1) * elevation.dy))
    gx, gy = np.meshgrid(*[np.arange(math.ceil(low / step), math.floor(high / step) + 1) * step for low, high in (xs, ys)])

    raw = elevation.sample(gx, gy)
    smooth = terrain.Elevation.from_grid(
        smooth_raster(elevation.z, abs(elevation.dx)), elevation.x0, elevation.y0, elevation.dx, elevation.dy)
    z = smooth.sample(gx, gy)
    wet, shore = np.zeros(z.shape, dtype=bool), np.full(z.shape, -np.inf)
    for water, level, bank_cells in bodies:
        inside = terrain.inside_polygons(water, gx, gy)
        if not inside.any():
            continue
        z = np.where(terrain.dilate(inside, math.ceil(WATER_MARGIN / step)), raw, z)
        near = terrain.dilate(inside, bank_cells)
        limit = level + terrain.WATER_TOLERANCE
        wet |= near & (raw < limit)
        shore[near] = np.maximum(shore[near], limit + 0.01)

    total, weighted, strongest = np.zeros(z.shape), np.zeros(z.shape), np.zeros(z.shape)
    for profile in profiles:
        found = street_influence(profile, gx, gy)
        if found is None:
            continue
        area, weight, priority, height = found
        gap = np.abs(np.nan_to_num(height - raw[area], nan=np.inf))
        weight = weight * np.clip((WALL_HIGH - gap) / (WALL_HIGH - WALL_LOW), 0.0, 1.0)
        total[area] += weight * priority
        weighted[area] += weight * priority * height
        strongest[area] = np.maximum(strongest[area], weight)
    street = np.divide(weighted, total, out=np.zeros_like(z), where=total > 0)
    # Une rue ne doit ni combler la rivière, ni passer sous son niveau et se faire inonder
    level = np.maximum(z + strongest * (street - z), shore)
    z = np.where((total > 0) & ~wet, level, z)
    return terrain.Elevation.from_grid(z, float(gx[0, 0]), float(gy[0, 0]), step, step)
