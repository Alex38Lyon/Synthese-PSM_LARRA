"""
!#############################################################################################
!#                                                                                           #
!#                      generate.py fonctions for  pyThWall.py                               #
!#                                                                                           #
!#############################################################################################

Alex 2026 12 21

"""

import math
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from alive_progress import alive_bar  # https://github.com/rsalmei/alive-progress

try:
    import torch
    from torch import nn

except ImportError:
    torch = None
    nn = None

import Lib.global_data as globalDat
from Lib.general import *

log = logging.getLogger("Logger")


###############################################################################################################################
@dataclass
class SplayRecord:
    shot_index: int
    station_idx: int
    station_name: str
    sx: float
    sy: float
    px: float
    py: float
    ux: float
    uy: float
    length: float


###############################################################################################################################
@dataclass
class WallContour:
    points: np.ndarray  # (K, 2)
    is_closed: bool
    segments: list[tuple]  # ("line", p_end) ou ("bezier", c1, c2, p_end)


###############################################################################################################################
@dataclass
class Segment:
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def length(self) -> float:
        return math.hypot(self.x2 - self.x1, self.y2 - self.y1)

    @property
    def ux(self) -> float:
        return (self.x2 - self.x1) / max(self.length, 1e-9)

    @property
    def uy(self) -> float:
        return (self.y2 - self.y1) / max(self.length, 1e-9)


###############################################################################################################################
@dataclass
class Station:
    x: float
    y: float
    name: str


###############################################################################################################################
@dataclass
class XVIData:
    stations: list[Station]
    shots: list[Segment]


###############################################################################################################################
class ResidualBlock(nn.Module):
    ###############################################################################################################################
    def __init__(self, hidden: int, dropout: float = 0.1):
        super().__init__()
        self.block = nn.Sequential(nn.LayerNorm(hidden), nn.SiLU(), nn.Linear(hidden, hidden), nn.LayerNorm(hidden), nn.SiLU(), nn.Dropout(dropout), nn.Linear(hidden, hidden))

    ###############################################################################################################################
    def forward(self, x):
        return x + self.block(x)


###############################################################################################################################
class WallMLP(nn.Module):
    """Réseau résiduel multi-têtes avec agrégation du voisinage topographique.

    Prédit pour chaque visée station-paroi :
    - `offset` (2) : correction normalisée (delta_par, delta_perp) vers le contour th2
    - `tangent` (2) : vecteur unitaire tangent au mur dans le repère local
    - `wall_logit` (1) : probabilité d'appartenance à un contour `line wall`
    """

    ###############################################################################################################################
    def __init__(self, input_size: int = len(globalDat.FEATURE_NAMES), hidden: int = 128, dropout: float = 0.1):

        super().__init__()
        self.input_proj = nn.Sequential(nn.Linear(input_size, hidden), nn.LayerNorm(hidden), nn.SiLU())
        self.neighbor_fuse = nn.Sequential(nn.Linear(hidden * 2, hidden), nn.LayerNorm(hidden), nn.SiLU())
        self.blocks = nn.ModuleList([ResidualBlock(hidden, dropout=dropout), ResidualBlock(hidden, dropout=dropout), ResidualBlock(hidden, dropout=dropout)])
        self.head_norm = nn.LayerNorm(hidden)
        self.offset_head = nn.Linear(hidden, 2)
        self.tangent_head = nn.Linear(hidden, 2)
        self.wall_head = nn.Linear(hidden, 1)

    ###############################################################################################################################
    def forward(self, x, neighbor_idx=None):

        h = self.input_proj(x)
        if neighbor_idx is not None and len(x) > 0:
            # Agrégation des embeddings des 3 voisins (prev, next, spatial).
            neigh_emb = h[neighbor_idx].mean(dim=1)
            h = h + self.neighbor_fuse(torch.cat([h, neigh_emb], dim=-1))

        for blk in self.blocks:
            h = blk(h)

        h = self.head_norm(h)

        offset = 1.5 * torch.tanh(self.offset_head(h))
        t_raw = self.tangent_head(h)
        t_par = t_raw[:, 0:1]
        t_perp = torch.nn.functional.softplus(t_raw[:, 1:2]) + 1e-4
        tangent = torch.nn.functional.normalize(torch.cat([t_par, t_perp], dim=1), dim=1)
        wall_logit = self.wall_head(h).squeeze(-1)

        return offset, tangent, wall_logit


###############################################################################################################################
def require_torch():
    if torch is None:
        raise RuntimeError(f"{Colors.ERROR}PyTorch absent. Installer avec : {Colors.WHITE}pip install torch")


###############################################################################################################################
def load_model(model_path: Path):

    require_torch()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    try:
        checkpoint = torch.load(model_path, map_location=device, weights_only=False)

    except TypeError:
        checkpoint = torch.load(model_path, map_location=device)

    if checkpoint.get("version") != "v3":
        raise RuntimeError(f"Le modèle {model_path} n'est pas un modèle V3 (version détectée : {checkpoint.get('version', 'v1')}). Réentraîner avec `train`.")

    model = WallMLP(input_size=checkpoint["input_size"], hidden=checkpoint["hidden"], dropout=0.0).to(device)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()

    return model, checkpoint, device


###############################################################################################################################
def read_text(path: Path) -> str:

    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)

        except UnicodeDecodeError:
            continue

    raise ValueError(f"{Colors.ERROR}Impossible de lire le fichier : {Colors.ENDC}{path}")


###############################################################################################################################
def extract_tcl_block(text: str, start_re: re.Pattern, label: str) -> str:
    """Extrait un bloc Tcl en respectant les accolades imbriquées."""

    match = start_re.search(text)
    if not match:
        raise ValueError(f"{Colors.ERROR}Bloc '{Colors.ENDC}{label}{Colors.ERROR}' introuvable")

    opening = match.end() - 1
    depth = 0
    in_string = False
    escaped = False
    for pos in range(opening, len(text)):
        char = text[pos]
        if in_string:
            if escaped:
                escaped = False

            elif char == "\\":
                escaped = True

            elif char == '"':
                in_string = False

            continue

        if char == '"':
            in_string = True

        elif char == "{":
            depth += 1

        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[opening + 1 : pos]

    raise ValueError(f"{Colors.ERROR}Bloc '{Colors.ENDC}{label}{Colors.ERROR}' non terminé : {Colors.WHITE}accolade fermante manquante")


###############################################################################################################################
def parse_xvi_data(path: Path) -> XVIData:
    """
    Lit les données XVIstations et XVIshots.

    Formats XVIshots pris en charge :
      - 4 valeurs : visée station-station ou station-paroi.
      - 12 valeurs : habillage GDHB.

    Pour les habillages GDHB :
      - Les 4 premières valeurs définissent les deux stations de référence.
      - Les 8 valeurs suivantes définissent 4 points du contour.
      - Chaque point du contour est associé à la station de référence
        la plus proche.
      - Chaque association produit une visée station-paroi.

    Retourne :
      XVIData(stations, shots)
    """

    text = read_text(path)
    stations_block = extract_tcl_block(text, globalDat.XVI_STATIONS_START_RE, "XVIstations {...}")
    shots_block = extract_tcl_block(text, globalDat.XVI_SHOTS_START_RE, "XVIshots {...}")

    # Lecture des stations
    stations: list[Station] = []
    for line in stations_block.splitlines():
        match = re.match(
            rf"^\s*\{{?\s*({globalDat.FLOAT})\s+"
            rf"({globalDat.FLOAT})\s+(.+?)\s*\}}?\s*$",
            line,
        )
        if match:
            name = match.group(3).strip().strip('"')
            if name:
                stations.append(Station(float(match.group(1)), float(match.group(2)), name))

    # Lecture des visées et des habillages
    shots: list[Segment] = []
    for line in shots_block.splitlines():
        values = [float(v) for v in globalDat.NUMBER_RE.findall(line)]
        if len(values) == 4:  # Format classique : 4 valeurs
            seg = Segment(*values[:4])
            if seg.length > 1e-6:
                shots.append(seg)

        elif len(values) == 12:  # Format GDHB : 12 valeurs
            station1 = (values[0], values[1])
            station2 = (values[2], values[3])
            wall_points = [(values[4], values[5]), (values[6], values[7]), (values[8], values[9]), (values[10], values[11])]
            MIN_WALL_LENGTH = 0.10

            # 1. Création de la visée station-station
            station_segment = Segment(station1[0], station1[1], station2[0], station2[1])

            if station_segment.length > 1e-6:
                shots.append(station_segment)

            # 2. Création des visées station-paroi
            for wx, wy in wall_points:
                # Distances aux deux stations
                d1 = (wx - station1[0]) ** 2 + (wy - station1[1]) ** 2
                d2 = (wx - station2[0]) ** 2 + (wy - station2[1]) ** 2

                if d1 <= d2:
                    sx, sy = station1
                    ox, oy = station2
                else:
                    sx, sy = station2
                    ox, oy = station1

                # Vecteur station -> paroi
                dx = wx - sx
                dy = wy - sy
                length = math.hypot(dx, dy)

                # Station exactement sur la paroi : Création d'une visée fictive de 10 cm.
                if length < 1e-6:
                    dx = sx - ox
                    dy = sy - oy
                    direction_length = math.hypot(dx, dy)

                    if direction_length < 1e-9:
                        dx, dy = 1.0, 0.0

                    else:
                        dx /= direction_length
                        dy /= direction_length

                    wx = sx + dx * MIN_WALL_LENGTH
                    wy = sy + dy * MIN_WALL_LENGTH

                seg = Segment(sx, sy, wx, wy)
                shots.append(seg)

        elif len(values) >= 4:  # Autres formats non pris en charge
            seg = Segment(*values[:4])  # Conservation du comportement historique :utiliser les quatre premières valeurs.

            if seg.length > 1e-6:
                shots.append(seg)

    if not stations:
        raise ValueError(f"Aucune station exploitable dans : {Colors.ENDC}{path.name}")

    if not shots:
        raise ValueError(f"Aucune visée exploitable dans : {Colors.ENDC}{path.name}")

    return XVIData(stations, shots)


###############################################################################################################################
def parse_th2_point(th2_path: Path):
    th2_stations = {}
    pattern_th2 = re.compile(
        rf"^\s*point\s+({globalDat.FLOAT})\s+"
        rf"({globalDat.FLOAT})\s+station\s+-name\s+(\S+)"
    )

    with Path(th2_path).open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            match = pattern_th2.match(line)
            if match:
                x = float(match.group(1))
                y = float(match.group(2))
                name = match.group(3).strip('"')
                th2_stations[name] = (x, y)

    return th2_stations


###############################################################################################################################
def classify_shots(data: XVIData, tolerance: float = 0.02):
    """Classe les visées selon la présence d'une station à chaque extrémité."""

    coords = np.asarray([(st.x, st.y) for st in data.stations], dtype=float)

    ###############################################################################################################################
    def station_at(x: float, y: float):

        distances = np.linalg.norm(coords - np.asarray([x, y]), axis=1)
        idx = int(np.argmin(distances))
        if distances[idx] <= tolerance:
            return idx, data.stations[idx], float(distances[idx])

        return None, None, float(distances[idx])

    rows = []
    for index, shot in enumerate(data.shots, start=1):
        idx1, start, d1 = station_at(shot.x1, shot.y1)
        idx2, end, d2 = station_at(shot.x2, shot.y2)
        if start is not None and end is not None:
            kind, wall_point = "station-station", None

        elif start is not None:
            kind, wall_point = "station-paroi", (shot.x2, shot.y2)

        elif end is not None:
            kind, wall_point = "paroi-station", (shot.x1, shot.y1)

        else:
            kind, wall_point = "non-classee", None

        rows.append(
            {
                "index": index,
                "segment": shot,
                "kind": kind,
                "station_depart": start.name if start else None,
                "station_arrivee": end.name if end else None,
                "station_depart_idx": idx1,
                "station_arrivee_idx": idx2,
                "point_paroi": wall_point,
                "distance_station_depart": d1,
                "distance_station_arrivee": d2,
            }
        )

    counts = {
        "station_station": sum(r["kind"] == "station-station" for r in rows),
        "station_paroi": sum(r["kind"] in ("station-paroi", "paroi-station") for r in rows),
        "non_classees": sum(r["kind"] == "non-classee" for r in rows),
    }
    wall_points, seen = [], set()
    for row in rows:
        point = row["point_paroi"]
        if point is not None:
            key = (round(point[0], 4), round(point[1], 4))
            if key not in seen:
                seen.add(key)
                wall_points.append(point)

    return rows, counts, wall_points


###############################################################################################################################
def _point_to_segments_dist(points: np.ndarray, seg_starts: np.ndarray, seg_ends: np.ndarray) -> np.ndarray:
    """Distance minimale de chaque point (N, 2) à un ensemble de segments (E, 2)."""

    if len(seg_starts) == 0:
        return np.zeros(len(points), dtype=np.float32)

    ab = seg_ends - seg_starts  # (E, 2)
    ab2 = np.sum(ab * ab, axis=1) + 1e-12  # (E,)
    ap = points[:, None, :] - seg_starts[None, :, :]  # (N, E, 2)
    t = np.sum(ap * ab[None, :, :], axis=2) / ab2[None, :]
    t = np.clip(t, 0.0, 1.0)
    proj = seg_starts[None, :, :] + t[:, :, None] * ab[None, :, :]
    dists = np.linalg.norm(points[:, None, :] - proj, axis=2)

    return dists.min(axis=1).astype(np.float32)


###############################################################################################################################
def build_topographic_graph(data: XVIData, rows: list[dict] | None = None, tolerance: float = 0.02):
    """Construit le graphe station-station et la liste structurée des visées paroi."""

    if rows is None:
        rows, _, _ = classify_shots(data, tolerance)

    n_stations = len(data.stations)
    station_coords = np.asarray([(st.x, st.y) for st in data.stations], dtype=np.float64)

    ss_adj: list[list[tuple[int, float, float, float]]] = [[] for _ in range(n_stations)]
    ss_edges: list[tuple[int, int, Segment]] = []
    splays: list[SplayRecord] = []

    for row in rows:
        seg: Segment = row["segment"]
        kind = row["kind"]
        if kind == "station-station":
            u = row["station_depart_idx"]
            v = row["station_arrivee_idx"]
            if u is not None and v is not None and u != v:
                length = seg.length
                ux, uy = seg.ux, seg.uy
                ss_adj[u].append((v, ux, uy, length))
                ss_adj[v].append((u, -ux, -uy, length))
                ss_edges.append((u, v, seg))

        elif kind in ("station-paroi", "paroi-station"):
            if kind == "station-paroi":
                st_idx = row["station_depart_idx"]
                st = data.stations[st_idx]
                px, py = seg.x2, seg.y2

            else:
                st_idx = row["station_arrivee_idx"]
                st = data.stations[st_idx]
                px, py = seg.x1, seg.y1

            dx, dy = px - st.x, py - st.y
            length = math.hypot(dx, dy)
            if length > 1e-6:
                splays.append(
                    SplayRecord(shot_index=row["index"], station_idx=st_idx, station_name=st.name, sx=st.x, sy=st.y, px=px, py=py, ux=dx / length, uy=dy / length, length=length)
                )

    splay_lengths = np.asarray([s.length for s in splays], dtype=np.float64)
    ss_lengths = np.asarray([e[2].length for e in ss_edges], dtype=np.float64)
    if len(splay_lengths) > 0:
        scale_ref = float(np.median(splay_lengths))

    elif len(ss_lengths) > 0:
        scale_ref = float(np.median(ss_lengths)) * 0.5

    else:
        scale_ref = 1.0

    scale_ref = max(scale_ref, 1e-3)
    graph = {"station_coords": station_coords, "ss_adj": ss_adj, "ss_edges": ss_edges, "scale_ref": scale_ref}

    return splays, graph


###############################################################################################################################
def graph_features(data: XVIData, rows: list[dict] | None = None, tolerance: float = 0.02):
    """Calcule les descripteurs topographiques et géométriques par visée station-paroi.

    Retourne `(features, splays, neighbor_idx, graph)` :
    - `features`: (N_splays, 28) float32
    - `splays`: liste de `SplayRecord`
    - `neighbor_idx`: (N_splays, 3) int64 [splay_prev, splay_next, splay_spatial_proche]
    - `graph`: dictionnaire du graphe topographique station-station
    """

    splays, graph = build_topographic_graph(data, rows, tolerance)
    n = len(splays)
    if n == 0:
        return (np.empty((0, len(globalDat.FEATURE_NAMES)), dtype=np.float32), splays, np.empty((0, 3), dtype=np.int64), graph)

    scale_ref = graph["scale_ref"]
    ss_adj = graph["ss_adj"]
    ss_edges = graph["ss_edges"]
    station_coords = graph["station_coords"]

    splay_pts = np.asarray([(s.px, s.py) for s in splays], dtype=np.float64)
    splay_st = np.asarray([s.station_idx for s in splays], dtype=np.int64)
    splay_lens = np.asarray([s.length for s in splays], dtype=np.float64)

    # Regroupement et tri polaire des splays par station.
    station_splays: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for idx, sp in enumerate(splays):
        theta = math.atan2(sp.uy, sp.ux)
        station_splays[sp.station_idx].append((theta, idx))

    prev_splay = np.arange(n, dtype=np.int64)
    next_splay = np.arange(n, dtype=np.int64)
    dtheta_prev = np.full(n, 1.0, dtype=np.float64)
    dtheta_next = np.full(n, 1.0, dtype=np.float64)
    station_mean_len = np.zeros(n, dtype=np.float64)
    station_rank_len = np.full(n, 0.5, dtype=np.float64)
    station_splay_count = np.ones(n, dtype=np.int64)

    for st_idx, items in station_splays.items():  # noqa: PERF102
        items.sort(key=lambda it: it[0])
        m = len(items)
        lens_st = np.asarray([splays[idx].length for _, idx in items])
        mean_l = float(np.mean(lens_st))
        order = np.argsort(np.argsort(lens_st))
        for pos, (theta, idx) in enumerate(items):
            station_mean_len[idx] = mean_l
            station_splay_count[idx] = m
            station_rank_len[idx] = float(order[pos]) / max(m - 1, 1)
            if m >= 2:
                th_p, idx_p = items[(pos - 1) % m]
                th_n, idx_n = items[(pos + 1) % m]
                prev_splay[idx] = idx_p
                next_splay[idx] = idx_n
                dp = (theta - th_p) % (2.0 * math.pi)
                dn = (th_n - theta) % (2.0 * math.pi)
                dtheta_prev[idx] = (dp if dp > 1e-6 else 2.0 * math.pi) / math.pi
                dtheta_next[idx] = (dn if dn > 1e-6 else 2.0 * math.pi) / math.pi

    # Distance de chaque point de paroi aux arêtes station-station.
    if ss_edges:
        ss_a = np.asarray([(e[2].x1, e[2].y1) for e in ss_edges], dtype=np.float64)
        ss_b = np.asarray([(e[2].x2, e[2].y2) for e in ss_edges], dtype=np.float64)
        dist_ss_graph = _point_to_segments_dist(splay_pts, ss_a, ss_b)

    else:
        dist_ss_graph = splay_lens.astype(np.float32)

    # Distances inter-splays et distance minimale vers une autre station.
    pair_d = np.linalg.norm(splay_pts[:, None, :] - splay_pts[None, :, :], axis=2)
    np.fill_diagonal(pair_d, np.inf)
    nn_any_idx = np.argmin(pair_d, axis=1)
    nn_any_dist = pair_d[np.arange(n), nn_any_idx]
    if n == 1:
        nn_any_idx[0] = 0
        nn_any_dist[0] = scale_ref

    same_st_mask = splay_st[:, None] == splay_st[None, :]
    pair_other_d = np.where(same_st_mask, np.inf, pair_d)
    nn_other_idx = np.argmin(pair_other_d, axis=1)
    nn_other_dist = pair_other_d[np.arange(n), nn_other_idx]
    has_other = np.isfinite(nn_other_dist)
    nn_other_dist = np.where(has_other, nn_other_dist, nn_any_dist)
    nn_spatial_neighbor = np.where(has_other, nn_other_idx, nn_any_idx)

    # Densité locale dans un rayon de 0.8 * scale_ref.
    local_density = np.sum(pair_d <= 0.8 * scale_ref, axis=1) / max(min(n, 12), 1)

    # Distance minimale à une autre station du levé.
    st_dists = np.linalg.norm(splay_pts[:, None, :] - station_coords[None, :, :], axis=2)
    min_any_station_dist = st_dists.min(axis=1)

    feats = np.zeros((n, len(globalDat.FEATURE_NAMES)), dtype=np.float32)
    for i, sp in enumerate(splays):
        u = np.array([sp.ux, sp.uy], dtype=np.float64)
        nvec = np.array([-sp.uy, sp.ux], dtype=np.float64)

        inc_edges = ss_adj[sp.station_idx]
        deg_ss = len(inc_edges)
        if deg_ss > 0:
            edge_dirs = np.asarray([(e[1], e[2]) for e in inc_edges], dtype=np.float64)
            edge_lens = np.asarray([e[3] for e in inc_edges], dtype=np.float64)
            dots = edge_dirs @ u
            abs_dots = np.abs(dots)
            abs_cross = np.abs(edge_dirs @ nvec)
            mean_ss_l = float(np.mean(edge_lens))
            max_ss_l = float(np.max(edge_lens))
            max_abs_dot = float(np.max(abs_dots))
            min_abs_dot = float(np.min(abs_dots))
            max_signed_dot = float(np.max(dots))
            mean_perp = float(np.mean(abs_cross))
            if deg_ss >= 2:
                # Angle de coude entre les deux plus grandes directions incidentes.
                dmat = edge_dirs @ edge_dirs.T
                np.fill_diagonal(dmat, 1.0)
                bend = float(np.min(dmat))
                bisect = np.mean(edge_dirs, axis=0)
                bnorm = float(np.linalg.norm(bisect))
                align_bis = float((bisect @ u) / bnorm) if bnorm > 1e-6 else 0.0

            else:
                bend = 1.0
                align_bis = float(dots[0])

        else:
            mean_ss_l = max_ss_l = 0.0
            max_abs_dot = min_abs_dot = max_signed_dot = mean_perp = 0.0
            bend = 0.0
            align_bis = 0.0

        ip = int(prev_splay[i])
        inext = int(next_splay[i])
        sp_p, sp_n = splays[ip], splays[inext]
        chord_p = math.hypot(sp.px - sp_p.px, sp.py - sp_p.py)
        chord_n = math.hypot(sp_n.px - sp.px, sp_n.py - sp.py)

        # Tangente brute estimée entre splay précédent et suivant autour de la station.
        if ip != i and inext != i and ip != inext:
            cvec = np.array([sp_n.px - sp_p.px, sp_n.py - sp_p.py], dtype=np.float64)
            cnorm = float(np.linalg.norm(cvec))
            if cnorm > 1e-6:
                cunit = cvec / cnorm
                if float(cunit @ nvec) < 0:
                    cunit = -cunit
                t_par = float(cunit @ u)
                t_perp = float(cunit @ nvec)

            else:
                t_par, t_perp = 0.0, 1.0

            concavity = ((sp_p.length + sp_n.length) * 0.5 - sp.length) / max(scale_ref, 1e-6)

        else:
            t_par, t_perp, concavity = 0.0, 1.0, 0.0

        feats[i] = [
            math.log1p(sp.length / scale_ref),
            math.log((sp.length + 1e-4) / (station_mean_len[i] + 1e-4)),
            station_rank_len[i],
            math.log((sp.length + 1e-4) / (scale_ref + 1e-4)),
            min(deg_ss, 6) / 6.0,
            min(station_splay_count[i], 24) / 24.0,
            math.log1p(mean_ss_l / scale_ref),
            math.log1p(max_ss_l / scale_ref),
            max_abs_dot,
            min_abs_dot,
            max_signed_dot,
            mean_perp,
            bend,
            align_bis,
            float(dist_ss_graph[i]) / max(sp.length, 1e-4),
            min(dtheta_prev[i], 2.0),
            min(dtheta_next[i], 2.0),
            math.log((sp_p.length + 1e-4) / (sp.length + 1e-4)),
            math.log((sp_n.length + 1e-4) / (sp.length + 1e-4)),
            math.log1p(chord_p / scale_ref),
            math.log1p(chord_n / scale_ref),
            t_par,
            t_perp,
            float(np.clip(concavity, -3.0, 3.0)),
            math.log1p(float(nn_any_dist[i]) / scale_ref),
            math.log1p(float(nn_other_dist[i]) / scale_ref),
            float(min_any_station_dist[i]) / max(sp.length, 1e-4),
            min(float(local_density[i]), 2.0),
        ]

    neighbor_idx = np.stack([prev_splay, next_splay, nn_spatial_neighbor], axis=1).astype(np.int64)

    return feats, splays, neighbor_idx, graph


###############################################################################################################################
def _merge_close_points(points: np.ndarray, tangents: np.ndarray, probs: np.ndarray, merge_dist: float):
    """Fusionne les points prédits quasi-confondus en conservant la tangente dominante."""

    order = np.argsort(-probs)
    kept_pts = []
    kept_t = []
    kept_w = []
    for idx in order:
        p = points[idx]
        t = tangents[idx]
        w = float(probs[idx])
        merged = False
        for k in range(len(kept_pts)):
            if float(np.linalg.norm(p - kept_pts[k])) <= merge_dist:
                wk = kept_w[k]
                total_w = wk + w
                kept_pts[k] = (kept_pts[k] * wk + p * w) / max(total_w, 1e-6)
                t_aligned = t if float(np.dot(t, kept_t[k])) >= 0 else -t
                t_sum = kept_t[k] * wk + t_aligned * w
                tn = float(np.linalg.norm(t_sum))
                if tn > 1e-6:
                    kept_t[k] = t_sum / tn

                kept_w[k] = total_w
                merged = True
                break

        if not merged:
            kept_pts.append(p.copy())
            kept_t.append(t.copy())
            kept_w.append(w)

    return np.asarray(kept_pts, dtype=np.float64), np.asarray(kept_t, dtype=np.float64)


###############################################################################################################################
def _chain_to_bezier_contour(pts: np.ndarray, is_closed: bool) -> WallContour:
    """Lisse légèrement une chaîne puis génère des segments ou courbes Bézier th2."""

    n = len(pts)
    if n >= 4:
        smoothed = pts.copy()
        for i in range(1, n - 1):
            smoothed[i] = 0.15 * pts[i - 1] + 0.70 * pts[i] + 0.15 * pts[i + 1]

        if is_closed:
            smoothed[0] = 0.15 * pts[-1] + 0.70 * pts[0] + 0.15 * pts[1]
            smoothed[-1] = 0.15 * pts[-2] + 0.70 * pts[-1] + 0.15 * pts[0]

        pts = smoothed

    if n == 2 and not is_closed:
        return WallContour(points=pts, is_closed=False, segments=[("line", pts[1])])

    # Tangentes unitaires de Catmull-Rom aux sommets.
    tangents = np.zeros_like(pts)
    for i in range(n):
        if is_closed:
            p_prev = pts[(i - 1) % n]
            p_next = pts[(i + 1) % n]

        elif i == 0:
            p_prev, p_next = pts[0], pts[1]

        elif i == n - 1:
            p_prev, p_next = pts[-2], pts[-1]

        else:
            p_prev, p_next = pts[i - 1], pts[i + 1]

        v = p_next - p_prev
        vn = float(np.linalg.norm(v))
        if vn > 1e-7:
            tangents[i] = v / vn

        else:
            tangents[i] = np.array([1.0, 0.0])

    segments: list[tuple] = []
    n_edges = n if is_closed else n - 1
    for i in range(n_edges):
        j = (i + 1) % n
        p0, p1 = pts[i], pts[j]
        chord = p1 - p0
        seg_len = float(np.linalg.norm(chord))
        if seg_len < 1e-6:
            continue

        chord_u = chord / seg_len
        t0 = tangents[i]
        t1 = tangents[j]
        c0 = float(np.dot(t0, chord_u))
        c1 = float(np.dot(t1, chord_u))

        # Courbe de Bézier cubique si le virage est doux (évite les boucles aux angles vifs).
        if c0 > 0.35 and c1 > 0.35 and (c0 < 0.996 or c1 < 0.996):
            handle = 0.28 * seg_len
            ctrl1 = p0 + handle * t0
            ctrl2 = p1 - handle * t1
            segments.append(("bezier", ctrl1, ctrl2, p1))

        else:
            segments.append(("line", p1))

    return WallContour(points=pts, is_closed=is_closed, segments=segments)


###############################################################################################################################
def segments_intersect(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> bool:
    """Vérifie une intersection stricte entre deux segments [a, b] et [c, d]."""

    if max(a[0], b[0]) < min(c[0], d[0]) - 1e-7 or max(c[0], d[0]) < min(a[0], b[0]) - 1e-7 or max(a[1], b[1]) < min(c[1], d[1]) - 1e-7 or max(c[1], d[1]) < min(a[1], b[1]) - 1e-7:
        return False

    ###############################################################################################################################
    def cross(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    d1 = cross(c, d, a)
    d2 = cross(c, d, b)
    d3 = cross(a, b, c)
    d4 = cross(a, b, d)
    eps = 1e-8

    return ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and ((d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps))


###############################################################################################################################
def _reverse_open_contour(contour: WallContour) -> WallContour:
    """Inverse l'orientation d'un contour ouvert (lignes et courbes de Bézier cubiques)."""
    pts_rev = contour.points[::-1].copy()
    segs_rev: list[tuple] = []
    for idx in range(len(contour.segments) - 1, -1, -1):
        prev_pt = contour.points[idx].copy()
        seg = contour.segments[idx]
        if seg[0] == "line":
            segs_rev.append(("line", prev_pt))

        elif seg[0] == "bezier":
            _, c1, c2, _ = seg
            segs_rev.append(("bezier", c2.copy(), c1.copy(), prev_pt))

    return WallContour(points=pts_rev, is_closed=False, segments=segs_rev)


###############################################################################################################################
def _merge_touching_contours(contours: list[WallContour], join_tol: float, ss_segs: list[tuple[np.ndarray, np.ndarray]]) -> list[WallContour]:
    """Fusionne les contours ouverts ayant le même départ/arrivée (ou très proches) et ferme les boucles."""
    open_list = [c for c in contours if not c.is_closed and len(c.points) >= 2]
    closed_list = [c for c in contours if c.is_closed and len(c.points) >= 3]

    changed = True
    while changed:
        changed = False
        for i in range(len(open_list)):
            if changed:
                break

            a = open_list[i]
            for j in range(i + 1, len(open_list)):
                b = open_list[j]
                # 4 cas possibles : fin->début, fin->fin, début->fin, début->début
                endpoints = [(a.points[-1], b.points[0]), (a.points[-1], b.points[-1]), (a.points[0], b.points[-1]), (a.points[0], b.points[0])]
                dists = [float(np.linalg.norm(p - q)) for p, q in endpoints]
                match = int(np.argmin(dists))
                d_min = dists[match]
                if d_min > join_tol:
                    continue

                p_join, q_join = endpoints[match]
                if d_min > 1e-6 and any(segments_intersect(p_join, q_join, sa, sb) for sa, sb in ss_segs):
                    continue

                if match == 0:
                    first, second = a, b

                elif match == 1:
                    first, second = a, _reverse_open_contour(b)

                elif match == 2:
                    first, second = b, a

                else:
                    first, second = _reverse_open_contour(b), a

                if d_min <= 1e-6:
                    merged_pts = np.vstack((first.points, second.points[1:]))
                    merged_segs = list(first.segments) + list(second.segments)

                else:
                    merged_pts = np.vstack((first.points, second.points))
                    merged_segs = list(first.segments) + [("line", second.points[0].copy())] + list(second.segments)

                open_list[i] = WallContour(points=merged_pts, is_closed=False, segments=merged_segs)
                open_list.pop(j)
                changed = True
                break

    # Fermeture éventuelle des contours ouverts dont départ et arrivée coïncident.
    final_contours: list[WallContour] = list(closed_list)
    for c in open_list:
        d_loop = float(np.linalg.norm(c.points[0] - c.points[-1]))
        if len(c.points) >= 4 and d_loop <= join_tol:  # noqa: SIM102
            if d_loop == 0.0 or not any(segments_intersect(c.points[-1], c.points[0], sa, sb) for sa, sb in ss_segs):
                if d_loop <= 1e-6 and len(c.points) >= 4:
                    pts_c = c.points[:-1].copy()
                    segs_c = list(c.segments)
                    last_seg = segs_c[-1]
                    if last_seg[0] == "line":
                        segs_c[-1] = ("line", pts_c[0].copy())

                    else:
                        segs_c[-1] = ("bezier", last_seg[1], last_seg[2], pts_c[0].copy())

                    final_contours.append(WallContour(points=pts_c, is_closed=True, segments=segs_c))

                else:
                    segs_c = list(c.segments) + [("line", c.points[0].copy())]
                    final_contours.append(WallContour(points=c.points.copy(), is_closed=True, segments=segs_c))

                continue

        final_contours.append(c)

    return final_contours


###############################################################################################################################
def reconstruct_wall_contours(points: np.ndarray, tangents: np.ndarray, probs: np.ndarray, ss_edges: list[tuple[int, int, Segment]], scale_ref: float) -> list[WallContour]:
    """Assemble les points prédits en contours continus sans traverser les visées station-station ni créer d'auto-intersections."""

    if len(points) < 2:
        return []

    pts, tangs = _merge_close_points(points, tangents, probs, merge_dist=0.10 * scale_ref)
    m = len(pts)
    if m < 2:
        return []

    dmat = np.linalg.norm(pts[:, None, :] - pts[None, :, :], axis=2)
    np.fill_diagonal(dmat, np.inf)
    nn_dists = dmat.min(axis=1)
    nn_med = float(np.median(nn_dists[np.isfinite(nn_dists)])) if np.any(np.isfinite(nn_dists)) else scale_ref
    max_link_dist = max(1.8 * scale_ref, 3.0 * nn_med)
    ss_segs = [(np.array([e[2].x1, e[2].y1]), np.array([e[2].x2, e[2].y2])) for e in ss_edges]

    # Passe 1 : arêtes candidates compatibles géométriquement.
    candidates = []
    for a in range(m):
        for b in range(a + 1, m):
            dist = float(dmat[a, b])
            if dist > max_link_dist or dist < 1e-6:
                continue

            pa, pb = pts[a], pts[b]
            if any(segments_intersect(pa, pb, sa, sb) for sa, sb in ss_segs):
                continue

            dir_u = (pb - pa) / dist
            align_a = abs(float(np.dot(dir_u, tangs[a])))
            align_b = abs(float(np.dot(dir_u, tangs[b])))
            align = 0.5 * (align_a + align_b)

            if align < 0.15 and dist > 1.0 * scale_ref:
                continue

            cost = (dist / max(scale_ref, 1e-4)) * (1.0 + 1.5 * (1.0 - align))
            candidates.append((cost, dist, a, b))

    candidates.sort(key=lambda item: item[0])

    # Chaînage glouton de degré <= 2 avec contrôle angulaire et anti-auto-intersection.
    adj: list[list[int]] = [[] for _ in range(m)]
    accepted_edges: list[tuple[int, int]] = []
    parent = list(range(m))
    comp_size = [1] * m

    ###############################################################################################################################
    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]

        return x

    ###############################################################################################################################
    def turn_ok(node: int, other: int, min_cos: float = -0.65) -> bool:
        if not adj[node]:
            return True

        prev = adj[node][0]
        v_in = pts[node] - pts[prev]
        v_out = pts[other] - pts[node]
        n1, n2 = float(np.linalg.norm(v_in)), float(np.linalg.norm(v_out))
        if n1 < 1e-7 or n2 < 1e-7:
            return False

        return float(np.dot(v_in / n1, v_out / n2)) > min_cos

    ###############################################################################################################################
    def wall_intersects(a: int, b: int) -> bool:
        pa, pb = pts[a], pts[b]
        for u, v in accepted_edges:
            if u in (a, b) or v in (a, b):
                continue

            if segments_intersect(pa, pb, pts[u], pts[v]):
                return True

        return False

    ###############################################################################################################################
    def try_add_edge(a: int, b: int, dist: float, max_close_dist: float, min_loop_size: int = 5, min_cos: float = -0.65) -> bool:
        if len(adj[a]) >= 2 or len(adj[b]) >= 2:
            return False

        ra, rb = find(a), find(b)
        if ra == rb:  # noqa: SIM102
            if comp_size[ra] < min_loop_size or dist > max_close_dist:
                return False

        if not (turn_ok(a, b, min_cos=min_cos) and turn_ok(b, a, min_cos=min_cos)):
            return False

        if wall_intersects(a, b):
            return False

        if ra != rb:
            parent[rb] = ra
            comp_size[ra] += comp_size[rb]

        adj[a].append(b)
        adj[b].append(a)
        accepted_edges.append((a, b))
        return True

    for _, dist, a, b in candidates:
        try_add_edge(a, b, dist, max_close_dist=0.85 * max_link_dist, min_loop_size=5, min_cos=-0.65)

    # Passe 2 : raccordement des extrémités libres (degré == 1) avec tolérance accrue sur distance et angle.
    endpoints = [i for i in range(m) if len(adj[i]) == 1]
    max_bridge_dist = 2.2 * max_link_dist
    bridge_candidates = []
    for idx_a in range(len(endpoints)):
        a = endpoints[idx_a]
        for idx_b in range(idx_a + 1, len(endpoints)):
            b = endpoints[idx_b]
            dist = float(dmat[a, b])
            if dist > max_bridge_dist or dist < 1e-6:
                continue

            pa, pb = pts[a], pts[b]
            if any(segments_intersect(pa, pb, sa, sb) for sa, sb in ss_segs):
                continue

            dir_u = (pb - pa) / dist
            align = 0.5 * (abs(float(np.dot(dir_u, tangs[a]))) + abs(float(np.dot(dir_u, tangs[b]))))
            cost = (dist / max(scale_ref, 1e-4)) * (1.0 + 0.4 * (1.0 - align))
            bridge_candidates.append((cost, dist, a, b))

    bridge_candidates.sort(key=lambda item: item[0])
    for _, dist, a, b in bridge_candidates:
        try_add_edge(a, b, dist, max_close_dist=1.5 * max_link_dist, min_loop_size=4, min_cos=-0.85)

    visited = [False] * m
    raw_chains: list[tuple[list[int], bool]] = []

    ###############################################################################################################################
    def trace_chain(start: int) -> list[int]:
        order = [start]
        visited[start] = True
        curr = start
        prev = -1
        while True:
            nxt = None
            for nb in adj[curr]:
                if nb != prev and not visited[nb]:
                    nxt = nb
                    break

            if nxt is None:
                break

            visited[nxt] = True
            order.append(nxt)
            prev, curr = curr, nxt

        return order

    # Extraction des chaînes ouvertes puis fermées.
    for i in range(m):
        if not visited[i] and len(adj[i]) == 1:
            chain_idx = trace_chain(i)
            if len(chain_idx) >= 2:
                raw_chains.append((chain_idx, False))

    for i in range(m):
        if not visited[i] and len(adj[i]) == 2:
            chain_idx = trace_chain(i)
            if len(chain_idx) >= 3:
                raw_chains.append((chain_idx, True))

    # Passe 3 : raccordement en T des extrémités libres sur un sommet proche d'une autre chaîne.
    vertex_loc: dict[int, tuple[int, int]] = {}
    for c_idx, (c_nodes, _) in enumerate(raw_chains):
        for pos, node in enumerate(c_nodes):
            vertex_loc[node] = (c_idx, pos)

    snap_max_dist = 0.90 * max_link_dist
    pending_snaps: list[tuple[int, bool, int, int]] = []  # (chain_idx, at_start, target_chain_idx, target_pos)
    for c_idx, (c_nodes, is_closed) in enumerate(raw_chains):
        if is_closed or len(c_nodes) < 2:
            continue

        for at_start in (True, False):
            end_node = c_nodes[0] if at_start else c_nodes[-1]
            neighbor_node = c_nodes[1] if at_start else c_nodes[-2]
            v_in = pts[end_node] - pts[neighbor_node]
            n_in = float(np.linalg.norm(v_in))
            if n_in < 1e-7:
                continue

            best_target = None
            best_dist = snap_max_dist
            for cand_node in vertex_loc:  # noqa: PLC0206
                t_cidx, t_pos = vertex_loc[cand_node]
                if t_cidx == c_idx:
                    continue

                dist = float(dmat[end_node, cand_node])
                if dist > best_dist or dist < 1e-6:
                    continue

                v_out = pts[cand_node] - pts[end_node]
                if float(np.dot(v_in / n_in, v_out / dist)) <= -0.85:
                    continue

                if any(segments_intersect(pts[end_node], pts[cand_node], sa, sb) for sa, sb in ss_segs):
                    continue

                if wall_intersects(end_node, cand_node):
                    continue

                best_dist = dist
                best_target = (cand_node, t_cidx, t_pos)

            if best_target is not None:
                cand_node, t_cidx, t_pos = best_target
                if at_start:
                    c_nodes.insert(0, cand_node)
                    # Décalage des positions enregistrées pour cette chaîne
                    for p, n_id in enumerate(c_nodes):
                        vertex_loc[n_id] = (c_idx, p)
                else:
                    c_nodes.append(cand_node)
                    vertex_loc[cand_node] = (c_idx, len(c_nodes) - 1)
                accepted_edges.append((end_node, cand_node))
                pending_snaps.append((c_idx, at_start, t_cidx, t_pos))

    # Conversion en contours lissés + Bézier
    contours = [_chain_to_bezier_contour(pts[c_nodes], is_closed=is_closed) for c_nodes, is_closed in raw_chains]

    # Resynchronisation exacte des extrémités raccordées en T après le lissage Catmull-Rom
    for c_idx, at_start, t_cidx, t_pos in pending_snaps:
        target_pt = contours[t_cidx].points[t_pos].copy()
        if at_start:
            contours[c_idx].points[0] = target_pt

        else:
            contours[c_idx].points[-1] = target_pt
            last_seg = contours[c_idx].segments[-1]
            if last_seg[0] == "line":
                contours[c_idx].segments[-1] = ("line", target_pt)

            else:
                contours[c_idx].segments[-1] = ("bezier", last_seg[1], last_seg[2], target_pt)

    # Passe 4 : fusion garantie de tous les contours ouverts partageant le même départ/arrivée.
    return _merge_touching_contours(contours, join_tol=0.15 * scale_ref, ss_segs=ss_segs)


###############################################################################################################################
def predict_walls(xvi_path: Path, model, checkpoint: dict, device, tolerance: float = 0.02, wall_threshold: float = 0.35):
    """Prédit les points de paroi corrigés et reconstruit les contours th2."""

    data = parse_xvi_data(xvi_path)
    rows, counts, _ = classify_shots(data, tolerance)
    features, splays, neighbor_idx, graph = graph_features(data, rows, tolerance)

    if len(splays) == 0:
        return {
            "data": data,
            "rows": rows,
            "counts": counts,
            "splays": splays,
            "pred_points": np.empty((0, 2), dtype=np.float64),
            "raw_points": np.empty((0, 2), dtype=np.float64),
            "wall_probs": np.empty(0, dtype=np.float64),
            "contours": [],
        }

    xn = (features - checkpoint["mean"]) / checkpoint["std"]

    with torch.no_grad():
        tx = torch.tensor(xn, dtype=torch.float32, device=device)
        tn = torch.tensor(neighbor_idx, dtype=torch.long, device=device)
        pred_offsets, pred_local_t, wall_logits = model(tx, tn)
        pred_offsets_np = pred_offsets.cpu().numpy()
        pred_local_t_np = pred_local_t.cpu().numpy()
        wall_probs = torch.sigmoid(wall_logits).cpu().numpy()

    scale_ref = graph["scale_ref"]
    raw_pts = np.asarray([(s.px, s.py) for s in splays], dtype=np.float64)
    splay_u = np.asarray([(s.ux, s.uy) for s in splays], dtype=np.float64)
    splay_n = np.stack([-splay_u[:, 1], splay_u[:, 0]], axis=1)
    splay_lens = np.asarray([s.length for s in splays], dtype=np.float64)
    local_scales = np.maximum(splay_lens, 0.25 * scale_ref)

    pred_pts = raw_pts + local_scales[:, None] * (pred_offsets_np[:, 0:1] * splay_u + pred_offsets_np[:, 1:2] * splay_n)
    global_t = pred_local_t_np[:, 0:1] * splay_u + pred_local_t_np[:, 1:2] * splay_n
    gt_norm = np.linalg.norm(global_t, axis=1, keepdims=True) + 1e-9
    global_t = global_t / gt_norm

    keep = wall_probs >= wall_threshold
    if int(keep.sum()) < min(4, len(splays)):
        top_k = max(2, len(splays) // 2)
        order = np.argsort(-wall_probs)[:top_k]
        keep = np.zeros(len(splays), dtype=bool)
        keep[order] = True

    contours = reconstruct_wall_contours(points=pred_pts[keep], tangents=global_t[keep], probs=wall_probs[keep], ss_edges=graph["ss_edges"], scale_ref=scale_ref)

    return {
        "data": data,
        "rows": rows,
        "counts": counts,
        "splays": splays,
        "pred_points": pred_pts[keep],
        "raw_points": raw_pts[keep],
        "wall_probs": wall_probs,
        "contours": contours,
    }


###############################################################################################################################
def write_generated_th2(xvi_path: Path, output_path: Path, prediction: dict):
    """Écrit des blocs `line wall` multi-points avec courbes Bézier th2."""

    contours: list[WallContour] = prediction["contours"]
    xvi_stations = parse_xvi_data(xvi_path).stations
    lines = ["encoding  utf-8"]
    X_Min = 0
    Y_Min = 0
    X_Max = 0
    Y_Max = 0

    # lines.append(f"##XTHERION## xth_me_area_adjust {X_Min} {Y_Min} {X_Max} {Y_Max}")
    lines.append("##XTHERION## xth_me_area_zoom_to 50")
    lines.append(f"##XTHERION## xth_me_image_insert  {{{xvi_stations[0].x} 1.0 1.0}} {{{xvi_stations[0].y} {xvi_stations[0].name}}} {xvi_path.name} 0 {{}} ")
    lines.append("")
    lines.append("")
    lines.append(f"# Généré automatiquement par pyThWall.py version : {globalDat.Version}")
    lines.append(f"# Source XVI : {xvi_path.name}")
    lines.append(f"# Visées station-paroi : {len(prediction['splays'])} | Points retenus : {len(prediction['pred_points'])} | Lignes wall générées : {len(contours)}")
    lines.append("")
    lines.append("")
    lines.append(f'scrap SP-{xvi_path.stem} -projection plan -station-names "" "@{xvi_path.stem}"')

    # th2_stations = parse_th2_point(xvi_path.with_suffix(".th2"))
    for xvi_station in xvi_stations:
        X_Min = min(X_Min, xvi_station.x)
        Y_Min = min(Y_Min, xvi_station.y)
        X_Max = max(X_Max, xvi_station.x)
        Y_Max = max(Y_Max, xvi_station.y)
        lines.append(f"point {xvi_station.x} {xvi_station.y} station -name {xvi_station.name}")

    for idx, contour in enumerate(contours, start=1):
        has_bezier = any(seg[0] == "bezier" for seg in contour.segments)
        lines.append(f"# Contour généré {idx} ({len(contour.points)} sommets)")
        lines.append("line wall")
        p0 = contour.points[0]
        lines.append(f"  {p0[0]:.2f} {p0[1]:.2f}")
        X_Min = min(X_Min, p0[0])
        Y_Min = min(Y_Min, p0[1])
        X_Max = max(X_Max, p0[0])
        Y_Max = max(Y_Max, p0[1])
        for seg in contour.segments:
            if seg[0] == "line":
                p_end = seg[1]
                lines.append(f"  {p_end[0]:.2f} {p_end[1]:.2f}")

            elif seg[0] == "bezier":
                _, c1, c2, p_end = seg
                lines.append(f"  {c1[0]:.2f} {c1[1]:.2f} {c2[0]:.2f} {c2[1]:.2f} {p_end[0]:.2f} {p_end[1]:.2f}")

        if contour.is_closed:
            lines.append("  close on")

        lines.append(f"  smooth {'on' if has_bezier else 'off'}")
        lines.append("endline")
        lines.append("")

    lines.append("endscrap")

    lines.insert(1, f"##XTHERION## xth_me_area_adjust {X_Min * 1.2:.4f} {Y_Min * 1.2:.4f} {X_Max * 1.2:.4f} {Y_Max * 1.2:.4f}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")

    log.info(f"Fichier .th2 généré : {Colors.ENDC}{safe_relpath(output_path)}{Colors.INFO} ({Colors.ENDC}{len(contours)}{Colors.INFO} lignes wall)")
    shutil.copy(xvi_path, output_path.parent / xvi_path.name)
    shutil.copy(xvi_path.with_suffix(".th2"), output_path.parent / xvi_path.with_suffix(".th2").name)


###############################################################################################################################
def parse_th2_walls(path: Path, merge_tolerance: float = 1e-5) -> list[np.ndarray]:
    """Extrait et fusionne les géométries continues des blocs `line wall ... endline`.

    - Filtrage strict des lignes purement numériques.
    - Prise en compte des sous-types (`line wall:subtype`).
    - Exclusion des murs invisibles (`subtype invisible`, `unsurveyed`, `presumed`).
    - Exclusion des lignes ayant l'attribut `-outline none`.
    - Exclusion des scraps de type section (`-projection none`).
    - Exclusion des scraps de type coupe (`-projection extended`).
    - Gestion de `close on`.
    - Échantillonnage adaptatif des courbes de Bézier.
    - Fusion des lignes de même type ayant des extrémités communes.
    """

    text = read_text(path)
    walls: list[tuple[str, np.ndarray]] = []  # Chaque mur est stocké avec son sous-type.
    in_wall = False
    in_scrap = False
    is_invisible = False
    is_outline_none = False
    is_excluded_scrap = False
    close_line = False
    current: list[tuple[float, float]] = []
    previous: np.ndarray | None = None
    current_type = ""

    ###########################################################################################################################
    def finish():
        nonlocal current, previous, current_type
        nonlocal is_invisible, is_outline_none, close_line

        if not is_invisible and not is_outline_none and len(current) >= 2:
            if close_line:
                current.append(current[0])

            arr = np.asarray(current, dtype=float)
            keep = np.ones(len(arr), dtype=bool)
            keep[1:] = np.linalg.norm(np.diff(arr, axis=0), axis=1) > 1e-7
            arr = arr[keep]

            if len(arr) >= 2:
                walls.append((current_type, arr))

        current = []
        previous = None
        is_invisible = False
        is_outline_none = False
        close_line = False
        current_type = ""

    ###########################################################################################################################
    def merge_walls(items: list[tuple[str, np.ndarray]]) -> list[tuple[str, np.ndarray]]:
        """Fusionne récursivement les murs de même type raccordés."""

        result = []
        for wall_type in dict.fromkeys(t for t, _ in items):
            segments = [arr.copy() for t, arr in items if t == wall_type]
            changed = True

            while changed:
                changed = False
                for i in range(len(segments)):
                    if changed:
                        break

                    a = segments[i]
                    for j in range(i + 1, len(segments)):
                        b = segments[j]
                        # Distances entre les quatre extrémités.
                        d = [
                            np.linalg.norm(a[-1] - b[0]),  # fin -> début
                            np.linalg.norm(a[-1] - b[-1]),  # fin -> fin
                            np.linalg.norm(a[0] - b[-1]),  # début -> fin
                            np.linalg.norm(a[0] - b[0]),  # début -> début
                        ]
                        match = int(np.argmin(d))
                        if d[match] > merge_tolerance:
                            continue

                        # Orientation et raccordement.
                        if match == 0:
                            merged = np.vstack((a, b[1:]))

                        elif match == 1:
                            b = b[::-1]
                            merged = np.vstack((a, b[1:]))

                        elif match == 2:
                            merged = np.vstack((b, a[1:]))

                        else:
                            b = b[::-1]
                            merged = np.vstack((b, a[1:]))

                        # Suppression des éventuels doublons.
                        keep = np.ones(len(merged), dtype=bool)
                        keep[1:] = np.linalg.norm(np.diff(merged, axis=0), axis=1) > 1e-7
                        segments[i] = merged[keep]
                        segments.pop(j)

                        changed = True
                        break

            result.extend((wall_type, arr) for arr in segments)

        return result

    ###########################################################################################################################
    for raw in text.splitlines():
        line = raw.strip()
        low = line.lower()

        if not line or line.startswith("#"):
            continue

        # Début d'un scrap.
        if re.match(r"^scrap\b", low):
            if in_wall:
                finish()
                in_wall = False

            in_scrap = True
            is_excluded_scrap = bool(re.search(r"-projection\s+(?:none|extended)\b", low))
            continue

        # Fin d'un scrap.
        if re.match(r"^endscrap\b", low):
            if in_wall:
                finish()
                in_wall = False

            in_scrap = False
            is_excluded_scrap = False
            continue

        # Détection des projections.
        if in_scrap:
            projection = re.search(r"-projection\s+(\S+)", low)

            if projection and projection.group(1) in ("none", "extended"):
                is_excluded_scrap = True

            if is_excluded_scrap:
                continue

        # Détection des blocs line wall.
        if re.match(r"^line\s+wall(?:\b|:)", low):
            if in_wall:
                finish()

            in_wall = True
            subtype = re.match(r"^line\s+wall(?::([^\s]+))?", low)
            current_type = subtype.group(1) if subtype and subtype.group(1) else ""
            is_invisible = bool(re.search(r"(?:-subtype\s+|:)(?:invisible|unsurveyed|presumed)\b", low))
            is_outline_none = bool(re.search(r"-outline\s+none\b", low))
            close_line = False
            continue

        # Fin du bloc.
        if in_wall and low == "endline":
            finish()
            in_wall = False
            continue

        if not in_wall:
            continue

        # Attributs du bloc.
        if re.match(r"^-subtype\s+(?:invisible|unsurveyed|presumed)\b", low):
            is_invisible = True
            continue

        if re.search(r"^-outline\s+none\b", low):
            is_outline_none = True
            continue

        if re.match(r"^close\s+on\b", low):
            close_line = True
            continue

        if is_invisible or is_outline_none:
            continue

        # Lecture des coordonnées.
        if not globalDat.COORD_LINE_RE.match(line):
            continue

        values = [float(v) for v in globalDat.NUMBER_RE.findall(line)]

        # Point simple.
        if len(values) == 2:
            point = np.array(values, dtype=float)
            current.append((float(point[0]), float(point[1])))
            previous = point

        # Courbe de Bézier cubique.
        elif len(values) == 6 and previous is not None:
            c1 = np.array(values[0:2], dtype=float)
            c2 = np.array(values[2:4], dtype=float)
            end = np.array(values[4:6], dtype=float)
            chord = float(np.linalg.norm(end - previous))
            arc_est = float(np.linalg.norm(c1 - previous) + np.linalg.norm(c2 - c1) + np.linalg.norm(end - c2))
            n_samples = max(8, min(32, int(max(chord, arc_est) * 2.0) + 4))
            curve = sample_cubic(previous, c1, c2, end, count=n_samples)
            current.extend((float(p[0]), float(p[1])) for p in curve[1:])
            previous = end

        # Plusieurs points sur une même ligne.
        elif len(values) >= 4 and len(values) % 2 == 0:
            for x, y in zip(values[0::2], values[1::2]):
                current.append((float(x), float(y)))
                previous = np.array([x, y], dtype=float)

    # Finalisation.
    if in_wall:
        finish()

    merged_walls = merge_walls(walls)  # Fusion des lignes raccordées.

    return [arr for _, arr in merged_walls]


###############################################################################################################################
def analyse_pair(xvi_path: Path, th2_path: Path | None, tolerance: float = 0.02):

    data = parse_xvi_data(xvi_path)
    rows, counts, wall_points = classify_shots(data, tolerance)
    walls = parse_th2_walls(th2_path) if (th2_path is not None and th2_path.exists()) else []

    return {"xvi": xvi_path, "th2": th2_path, "data": data, "rows": rows, "counts": counts, "wall_points": wall_points, "walls": walls}


###############################################################################################################################
def sample_cubic(p0: np.ndarray, p1: np.ndarray, p2: np.ndarray, p3: np.ndarray, count: int = 12) -> np.ndarray:

    t = np.linspace(0.0, 1.0, count)
    omt = 1.0 - t
    pts = (omt[:, None] ** 3) * p0
    pts += (3 * omt[:, None] ** 2 * t[:, None]) * p1
    pts += (3 * omt[:, None] * t[:, None] ** 2) * p2
    pts += (t[:, None] ** 3) * p3

    return pts


###############################################################################################################################
def contours_to_polylines(contours: list[WallContour]) -> list[np.ndarray]:
    """Convertit des `WallContour` (avec Bézier) en polylignes échantillonnées."""

    polys = []
    for c in contours:
        if len(c.points) < 2:
            continue
        pts = [c.points[0]]
        prev = c.points[0]
        for seg in c.segments:
            if seg[0] == "line":
                p_end = seg[1]
                pts.append(p_end)
                prev = p_end

            elif seg[0] == "bezier":
                _, c1, c2, p_end = seg
                curve = sample_cubic(prev, c1, c2, p_end, count=14)
                pts.extend(curve[1:])
                prev = p_end

        polys.append(np.asarray(pts, dtype=np.float64))

    return polys


###############################################################################################################################
def visualize_pair(result: dict, output: Path | None = None, show: bool = True, prediction: dict | None = None, modelPath: Path | None = None, metrics: dict | None = None):
    """Superpose stations, visées XVI, murs th2, contours prédits et, si fourni, un encart de métriques."""

    try:
        import matplotlib.pyplot as plt

    except ImportError as exc:
        raise RuntimeError("Matplotlib est nécessaire : pip install matplotlib") from exc

    data, counts = result["data"], result["counts"]
    fig, ax = plt.subplots(figsize=(13, 9))

    for i, wall in enumerate(result["walls"]):
        ax.plot(wall[:, 0], wall[:, 1], color="#666666", linewidth=1.8, alpha=0.85, label=f"Walls dans th2 ({len(result['walls'])})" if i == 0 else "_nolegend_")

    labels_seen = set()
    for row in result["rows"]:
        seg, kind = row["segment"], row["kind"]
        if kind == "station-station":
            color, lw, label = "#1769aa", 1.3, f"Visées station-station ({len(data.stations)})"

        elif kind in ("station-paroi", "paroi-station"):
            color, lw, label = "#e07a18", 0.9, f"Visées station-paroi ({len(data.shots)})"

        else:
            color, lw, label = "#c62828", 0.9, f"Visées non classées ({counts['non_classees']})"

        ax.plot([seg.x1, seg.x2], [seg.y1, seg.y2], color=color, linewidth=lw, alpha=0.65, label=label if label not in labels_seen else "_nolegend_")
        labels_seen.add(label)

    sx, sy = [st.x for st in data.stations], [st.y for st in data.stations]
    ax.scatter(sx, sy, s=36, marker="o", color="#1769aa", edgecolors="white", linewidths=0.6, zorder=5, label=f"Stations ({len(data.stations)})")
    for st in data.stations:
        ax.annotate(st.name, (st.x, st.y), xytext=(4, 4), textcoords="offset points", fontsize=8, color="#174a70")

    if result["wall_points"]:
        px, py = zip(*result["wall_points"])
        ax.scatter(px, py, s=22, marker="x", color="#e07a18", linewidths=1.3, zorder=6, label=f"Points de paroi XVI ({counts['station_paroi']})")

    if prediction is not None:
        pred_polys = contours_to_polylines(prediction["contours"])
        for i, poly in enumerate(pred_polys):
            ax.plot(poly[:, 0], poly[:, 1], color="#2e7d32", linewidth=2.2, alpha=0.95, zorder=7, label=f"Walls prédits ({len(pred_polys)})" if i == 0 else "_nolegend_")

        pred_pts = prediction["pred_points"]
        raw_pts = prediction["raw_points"]
        if len(pred_pts) > 0:
            ax.scatter(pred_pts[:, 0], pred_pts[:, 1], s=18, marker="o", color="#2e7d32", alpha=0.85, zorder=8, label=f"Points contour ({len(pred_pts)})")
            for j in range(len(pred_pts)):
                ax.plot([raw_pts[j, 0], pred_pts[j, 0]], [raw_pts[j, 1], pred_pts[j, 1]], color="#2e7d32", linestyle="--", linewidth=0.7, alpha=0.45)

    if metrics is not None:
        n_ref = metrics.get("n_contours_ref", 0)
        n_gen = metrics.get("n_contours_gen", 0)
        len_ref = metrics.get("len_ref", float("nan"))
        len_gen = metrics.get("len_gen", float("nan"))
        len_ratio = (100.0 * len_gen / len_ref) if (np.isfinite(len_ref) and len_ref > 0 and np.isfinite(len_gen)) else float("nan")
        prec_med = metrics.get("precision_med", float("nan"))
        prec_p95 = metrics.get("precision_p95", float("nan"))
        rec_med = metrics.get("recall_med", float("nan"))
        rec_p95 = metrics.get("recall_p95", float("nan"))
        chamfer = metrics.get("chamfer", float("nan"))
        cov = 100.0 * metrics.get("coverage_ratio", 0.0)

        encart_lines = [
            "Métriques reconstruction :",
            f"  Contours  : {n_gen} / {n_ref}",
            f"  Longueur  : {len_gen:.1f} / {len_ref:.1f} ({len_ratio:.1f}%)",
            f"  Précision : méd={prec_med:.2f} | P95={prec_p95:.2f}",
            f"  Rappel    : méd={rec_med:.2f} | P95={rec_p95:.2f}",
            f"  Chamfer   : {chamfer:.2f}",
            f"  Couverture: {cov:.1f}%",
        ]
        ax.text(
            0.015,
            0.985,
            "\n".join(encart_lines),
            transform=ax.transAxes,
            fontsize=8.5,
            family="monospace",
            verticalalignment="top",
            horizontalalignment="left",
            zorder=10,
            bbox={"boxstyle": "round,pad=0.5", "facecolor": "white", "edgecolor": "#555555", "alpha": 0.90},
        )

    model_name = f", modèle : {modelPath.name}" if modelPath is not None else ""
    ax.set_title(f"Analyse XVI/TH2{model_name}, fichiers : {result['xvi'].name[:-4]}")
    ax.set_xlabel("X")
    ax.set_ylabel("Y")
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(True, linestyle=":", alpha=0.4)
    ax.legend(loc="upper right" if metrics is not None else "best", fontsize=8)
    fig.tight_layout()

    if output is not None:
        log.debug(f"output: {Colors.ENDC}{output}{Colors.DEBUG}, filename : {Colors.ENDC}{output.name}{Colors.DEBUG}, is_dir() : {Colors.ENDC}{output.is_dir()}")

        if output.is_dir():
            chemin_complet = output / f"{Path(result['xvi'].name).stem}.png"

        else:
            chemin_complet = output

        chemin_complet.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(chemin_complet, dpi=150, bbox_inches="tight")
        log.info(f"Graphique enregistré : {Colors.ENDC}{safe_relpath(chemin_complet)}")

    if show:
        plt.show()

    else:
        plt.close(fig)


#################################################################################################
def generate(fileXVI: Path, tolerance: float = 0.02, modelPath: Path = Path(globalDat.DEFAULT_MODEL), wall_threshold: float = 0.35, argsOutput: Path | None = None):

    #################################################################################################
    def produce(
        fileXVI: Path, show: bool = True, tolerance: float = 0.02, modelPath: Path = Path(globalDat.DEFAULT_MODEL), wall_threshold: float = 0.35, argsOutput: Path | None = None
    ):

        model, checkpoint, device = load_model(modelPath)
        prediction = predict_walls(fileXVI, model, checkpoint, device, tolerance=tolerance, wall_threshold=wall_threshold)
        # arg_output = Path(os.path.join(args.output, args.xvi.with_suffix(""), "_generes.th2"))
        arg_output = Path(argsOutput) / (fileXVI.stem + "_generes.th2")
        write_generated_th2(fileXVI, arg_output, prediction)

        if show:
            th2_ref = fileXVI.with_suffix(".th2")
            result = analyse_pair(fileXVI, th2_ref if th2_ref.exists() else None, tolerance)
            visualize_pair(result, argsOutput, show=False, prediction=prediction, modelPath=modelPath)

    if fileXVI.is_dir():
        log.info(f"Dossier choisi : {Colors.ENDC}{safe_relpath(fileXVI)}{Colors.INFO}, modèle : {Colors.ENDC}{modelPath}")
        dossier_path = Path(fileXVI)
        fichiers_xvi = list(dossier_path.rglob("*.xvi"))
        if not fichiers_xvi:
            log.warning(f"Aucun fichier .xvi trouvé dans le dossier : {safe_relpath(dossier_path)}")
            return

        log.info(f"Traitement de {Colors.ENDC}{len(fichiers_xvi)}{Colors.INFO} fichier(s) .xvi trouvé(s) dans le dossier.")

        with alive_bar(len(fichiers_xvi), title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20, enrich_print=False, bar="filling", spinner="arrows_in") as bar:
            for xvi_file in fichiers_xvi:
                produce(xvi_file, True, tolerance, modelPath, wall_threshold, argsOutput)
                bar()

    else:
        log.info(f"Fichier XVI choisi : {Colors.ENDC}{safe_relpath(fileXVI)}{Colors.INFO}, modèle : {Colors.ENDC}{modelPath}")
        produce(fileXVI, False, tolerance, modelPath, wall_threshold, argsOutput)
