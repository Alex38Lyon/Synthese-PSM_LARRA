"""
!#############################################################################################
!#                                                                                           #
!#                      train.py fonctions for  pyThWall.py                                  #
!#                                                                                           #
!#############################################################################################

Alex 2026 12 21

"""

from __future__ import annotations

import platform
from datetime import datetime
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
from Lib.generate import *


###############################################################################################################################
def discover_pairs(data_dir: Path) -> list[tuple[Path, Path]]:
    """Découvre tous les couples .xvi/.th2 (racine et sous-dossiers)."""

    pairs = []
    for xvi in sorted(data_dir.rglob("*.xvi")):
        th2 = xvi.with_suffix(".th2")
        if th2.exists():
            pairs.append((xvi, th2))

    return pairs


###############################################################################################################################
def resample_polyline(wall: np.ndarray, step: float) -> np.ndarray:
    """Rééchantillonne une polyligne th2 à pas quasi-constant pour géométrie continue."""

    if len(wall) < 2:
        return wall

    step = max(step, 1e-3)
    out = [wall[0]]
    for k in range(len(wall) - 1):
        a, b = wall[k], wall[k + 1]
        seg_len = float(np.linalg.norm(b - a))
        if seg_len <= 1e-7:
            continue

        n_sub = max(1, int(math.ceil(seg_len / step)))
        for s in range(1, n_sub + 1):
            alpha = s / n_sub
            out.append((1.0 - alpha) * a + alpha * b)

    return np.asarray(out, dtype=np.float64)


###############################################################################################################################
def walls_to_continuous_geometry(walls: list[np.ndarray], step: float):
    """Extrait segments continus, points denses et tangentes locales des murs th2."""

    seg_a, seg_b, seg_tangents = [], [], []
    dense_pts, dense_tangents = [], []

    for wall in walls:
        dense = resample_polyline(wall, step=step)
        if len(dense) < 2:
            continue

        diffs = np.diff(dense, axis=0)
        lens = np.linalg.norm(diffs, axis=1)
        valid = lens > 1e-7
        if not np.any(valid):
            continue

        a = dense[:-1][valid]
        b = dense[1:][valid]
        tang = diffs[valid] / lens[valid, None]

        seg_a.append(a)
        seg_b.append(b)
        seg_tangents.append(tang)

        mid = 0.5 * (a + b)
        dense_pts.append(mid)
        dense_tangents.append(tang)

    if not seg_a:
        empty2 = np.empty((0, 2), dtype=np.float64)
        return empty2, empty2, empty2, empty2, empty2

    return (
        np.concatenate(seg_a, axis=0),
        np.concatenate(seg_b, axis=0),
        np.concatenate(seg_tangents, axis=0),
        np.concatenate(dense_pts, axis=0),
        np.concatenate(dense_tangents, axis=0),
    )


###############################################################################################################################
def build_targets(splays: list[SplayRecord], walls: list[np.ndarray], scale_ref: float):
    """Associe géométriquement chaque mesure station-paroi aux contours continus th2.

    Contrairement à la V1 :
    - Ne se limite pas au sommet th2 le plus proche : projette sur les segments
      continus rééchantillonnés des courbes `line wall`.
    - Exprime le déplacement local (delta_par, delta_perp) et la tangente locale
      du mur (t_par, t_perp) dans le repère de la visée.
    - Détermine `is_wall` pour distinguer les mesures de paroi réelle des visées
      intérieures (plafond, sol, détails) non reprises par `line wall`.
    - Fournit le nuage dense des contours th2 et un masque de couverture autour
      des mesures XVI pour la perte géométrique de Chamfer.
    """

    n = len(splays)
    step = max(0.08 * scale_ref, 0.02)
    seg_a, seg_b, seg_t, th2_pts, th2_tangents = walls_to_continuous_geometry(walls, step=step)

    if n == 0 or len(seg_a) == 0:
        return {
            "target_offsets": np.zeros((n, 2), dtype=np.float32),
            "target_tangents": np.tile([0.0, 1.0], (n, 1)).astype(np.float32),
            "target_is_wall": np.zeros(n, dtype=np.float32),
            "target_points": np.zeros((n, 2), dtype=np.float32),
            "th2_points": th2_pts.astype(np.float32),
            "th2_tangents": th2_tangents.astype(np.float32),
            "th2_covered_mask": np.zeros(len(th2_pts), dtype=bool),
            "valid_count": 0,
        }

    splay_pts = np.asarray([(s.px, s.py) for s in splays], dtype=np.float64)
    splay_u = np.asarray([(s.ux, s.uy) for s in splays], dtype=np.float64)
    splay_n = np.stack([-splay_u[:, 1], splay_u[:, 0]], axis=1)
    splay_lens = np.asarray([s.length for s in splays], dtype=np.float64)
    local_scales = np.maximum(splay_lens, 0.25 * scale_ref)

    # Projection par blocs mémoire sur tous les segments continus th2.
    ab = seg_b - seg_a
    ab2 = np.sum(ab * ab, axis=1) + 1e-12
    best_dist = np.full(n, np.inf, dtype=np.float64)
    best_proj = np.zeros((n, 2), dtype=np.float64)
    best_tang = np.zeros((n, 2), dtype=np.float64)

    chunk = 256
    for start in range(0, n, chunk):
        end = min(n, start + chunk)
        pts_c = splay_pts[start:end]
        ap = pts_c[:, None, :] - seg_a[None, :, :]
        t = np.clip(np.sum(ap * ab[None, :, :], axis=2) / ab2[None, :], 0.0, 1.0)
        proj = seg_a[None, :, :] + t[:, :, None] * ab[None, :, :]
        dists = np.linalg.norm(pts_c[:, None, :] - proj, axis=2)
        idx_min = np.argmin(dists, axis=1)
        row_ids = np.arange(end - start)
        best_dist[start:end] = dists[row_ids, idx_min]
        best_proj[start:end] = proj[row_ids, idx_min]
        best_tang[start:end] = seg_t[idx_min]

    # Décalage et tangente dans le repère local de chaque visée.
    delta = best_proj - splay_pts
    delta_par = np.sum(delta * splay_u, axis=1) / local_scales
    delta_perp = np.sum(delta * splay_n, axis=1) / local_scales

    # Orientation canonique de la tangente : composante positive selon n_i.
    t_par = np.sum(best_tang * splay_u, axis=1)
    t_perp = np.sum(best_tang * splay_n, axis=1)
    flip = t_perp < 0
    t_par = np.where(flip, -t_par, t_par)
    t_perp = np.where(flip, -t_perp, t_perp)
    t_norm = np.hypot(t_par, t_perp) + 1e-9
    t_par /= t_norm
    t_perp /= t_norm

    # Seuil adaptatif à l'échelle du levé pour distinguer paroi vs tir intérieur.
    # max_wall_dist = np.maximum(0.45 * scale_ref, 0.60 * splay_lens)
    max_wall_dist = np.maximum(0.70 * scale_ref, 0.85 * splay_lens)  # [New]

    is_wall = (best_dist <= max_wall_dist).astype(np.float32)
    target_offsets = np.stack([delta_par, delta_perp], axis=1).astype(np.float32)
    target_offsets = np.clip(target_offsets, -1.5, 1.5)
    target_tangents = np.stack([t_par, t_perp], axis=1).astype(np.float32)

    # Masque des portions du contour th2 situées à portée des mesures XVI.
    wall_splay_pts = splay_pts[is_wall > 0.5]
    if len(wall_splay_pts) > 0 and len(th2_pts) > 0:
        cov_radius = max(1.1 * scale_ref, float(np.quantile(splay_lens, 0.75)))
        th2_covered = np.zeros(len(th2_pts), dtype=bool)
        for start in range(0, len(th2_pts), 512):
            end = min(len(th2_pts), start + 512)
            d_th2 = np.linalg.norm(th2_pts[start:end, None, :] - wall_splay_pts[None, :, :], axis=2)
            th2_covered[start:end] = d_th2.min(axis=1) <= cov_radius

    else:
        th2_covered = np.zeros(len(th2_pts), dtype=bool)

    return {
        "target_offsets": target_offsets,
        "target_tangents": target_tangents,
        "target_is_wall": is_wall,
        "target_points": best_proj.astype(np.float32),
        "th2_points": th2_pts.astype(np.float32),
        "th2_tangents": th2_tangents.astype(np.float32),
        "th2_covered_mask": th2_covered,
        "valid_count": int(is_wall.sum()),
    }


###############################################################################################################################
def extract_cavity_id(xvi_path: Path, data_dir: Path) -> str:
    """Déduit un identifiant de cavité pour empêcher toute fuite train/val.

    - Si le fichier est dans un sous-répertoire de `data_dir`, le nom du
      sous-répertoire de premier niveau identifie la cavité.
    - Sinon, regroupe les découpages d'une même cavité (ex: `grotteA_plan.xvi`
      et `grotteA_suite.xvi`, ou `cavite_01_a.xvi` et `cavite_01_b.xvi`) sans
      fusionner `cavite_01.xvi` et `cavite_02.xvi`.
    """

    try:
        rel = xvi_path.resolve().relative_to(data_dir.resolve())
        if len(rel.parts) > 1:
            return rel.parts[0]

    except ValueError:
        pass

    stem = xvi_path.stem
    m = re.match(r"^(.+?)[_-](?:scrap\d*|part\d*|sec(?:teur)?\d*|plan|elev|ext|coupe|suite|[a-zA-Z]|\d+)$", stem, re.IGNORECASE)
    if m:
        prefix = m.group(1)
        if prefix.lower() not in globalDat.GENERIC_PREFIXES:
            return prefix

    return stem


###############################################################################################################################
def prepare_dataset(data_dir: Path, tolerance: float = 0.02, verbose: bool = True):

    pairs = discover_pairs(data_dir)
    if not pairs:
        raise RuntimeError(f"{Colors.ERROR}Aucun couple .xvi/.th2 trouvé dans {Colors.ENDC}{data_dir}")

    surveys = []
    report = []
    i = 0
    with alive_bar(len(pairs), title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20, enrich_print=False, bar="filling", spinner="arrows_in") as bar:
        for xvi, th2 in pairs:
            cavity_id = extract_cavity_id(xvi, data_dir)
            try:
                data = parse_xvi_data(xvi)
                rows, counts, _ = classify_shots(data, tolerance)
                walls = parse_th2_walls(th2)
                features, splays, neighbor_idx, graph = graph_features(data, rows, tolerance)

                if len(splays) == 0:
                    if verbose:
                        log.warning(f"[IGNORE] {Colors.ENDC}{xvi.name}{Colors.WARNING} ({Colors.ENDC}{cavity_id}{Colors.WARNING}): {Colors.ENDC}aucune visée station-paroi")

                    bar()
                    continue

                if len(walls) == 0:
                    if verbose:
                        log.warning(
                            f"[IGNORE] {Colors.ENDC}{xvi.name}{Colors.WARNING} ({Colors.ENDC}{cavity_id}{Colors.WARNING}): aucun bloc 'line wall' dans {Colors.ENDC}{th2.name}"
                        )

                    bar()
                    continue

                targets = build_targets(splays, walls, graph["scale_ref"])
                if targets["valid_count"] < 2:
                    if verbose:
                        log.warning(
                            f"[IGNORE] {Colors.ENDC}{xvi.name}{Colors.WARNING} ({Colors.ENDC}{cavity_id}{Colors.WARNING}): trop peu de points associés aux murs ({Colors.ENDC}{targets['valid_count']}{Colors.WARNING})"
                        )

                    bar()
                    continue

                splay_pts = np.asarray([(s.px, s.py) for s in splays], dtype=np.float32)
                splay_u = np.asarray([(s.ux, s.uy) for s in splays], dtype=np.float32)
                splay_n = np.stack([-splay_u[:, 1], splay_u[:, 0]], axis=1).astype(np.float32)
                splay_lens = np.asarray([s.length for s in splays], dtype=np.float32)
                local_scales = np.maximum(splay_lens, 0.25 * graph["scale_ref"]).astype(np.float32)

                survey_item = {
                    "xvi_name": xvi.name,
                    "th2_name": th2.name,
                    "cavity_id": cavity_id,
                    "features": features,
                    "neighbor_idx": neighbor_idx,
                    "splay_pts": splay_pts,
                    "splay_u": splay_u,
                    "splay_n": splay_n,
                    "local_scales": local_scales,
                    "scale_ref": float(graph["scale_ref"]),
                    "target_offsets": targets["target_offsets"],
                    "target_tangents": targets["target_tangents"],
                    "target_is_wall": targets["target_is_wall"],
                    "th2_points": targets["th2_points"],
                    "th2_tangents": targets["th2_tangents"],
                    "th2_covered_mask": targets["th2_covered_mask"],
                    "n_splays": len(splays),
                    "n_wall_splays": targets["valid_count"],
                    "n_walls": len(walls),
                }
                surveys.append(survey_item)
                report.append(
                    {
                        "xvi": xvi.name,
                        "th2": th2.name,
                        "cavity": cavity_id,
                        "station_station": counts["station_station"],
                        "station_paroi": len(splays),
                        "paroi_etiquetes": targets["valid_count"],
                        "walls": len(walls),
                    }
                )
                if verbose:
                    i += 1
                    log.info(
                        f"[{Colors.ENDC}{i:04d}{Colors.INFO}] Cavité={Colors.ENDC}{cavity_id}{Colors.INFO} : {Colors.ENDC}{counts['station_station']}{Colors.INFO} st-st, {Colors.ENDC}{len(splays)}{Colors.INFO} st-paroi, {Colors.ENDC}{targets['valid_count']}{Colors.INFO} sur paroi, {Colors.ENDC}{len(walls)}{Colors.INFO} walls"
                    )

                bar()

            except Exception as exc:  # noqa: BLE001
                log.error(f"[ERREUR] {Colors.ENDC}{xvi.name}{Colors.ERROR}: {Colors.ENDC}{exc}{Colors.ERROR}", file=sys.stderr)
                bar()

    if not surveys:
        raise RuntimeError(f"{Colors.ERROR}Aucun levé exploitable pour l'apprentissage V3. Vérifier la tolérance des stations, les visées station-paroi et les lignes `line wall`.")

    return surveys, report


###############################################################################################################################
def split_by_cavity(cavity_ids: list[str], validation_ratio: float = 0.2):
    """Sépare les indices des fichiers par cavité entière."""

    unique_cavities = sorted(set(cavity_ids))
    rng = np.random.default_rng(42)
    shuffled = list(unique_cavities)
    rng.shuffle(shuffled)

    if len(shuffled) <= 1:
        return list(range(len(cavity_ids))), [], shuffled, []

    n_val = max(1, int(round(len(shuffled) * validation_ratio)))  # noqa: RUF046
    if n_val >= len(shuffled):
        n_val = len(shuffled) - 1

    val_cavs = set(shuffled[:n_val])
    train_cavs = [c for c in shuffled if c not in val_cavs]
    train_idx = [i for i, c in enumerate(cavity_ids) if c not in val_cavs]
    val_idx = [i for i, c in enumerate(cavity_ids) if c in val_cavs]

    return train_idx, val_idx, sorted(train_cavs), sorted(val_cavs)


###############################################################################################################################
def _survey_to_tensors(survey: dict, mean: np.ndarray, std: np.ndarray, device):

    xn = (survey["features"] - mean) / std

    return {
        "x": torch.tensor(xn, dtype=torch.float32, device=device),
        "neighbor_idx": torch.tensor(survey["neighbor_idx"], dtype=torch.long, device=device),
        "splay_pts": torch.tensor(survey["splay_pts"], dtype=torch.float32, device=device),
        "splay_u": torch.tensor(survey["splay_u"], dtype=torch.float32, device=device),
        "splay_n": torch.tensor(survey["splay_n"], dtype=torch.float32, device=device),
        "local_scales": torch.tensor(survey["local_scales"], dtype=torch.float32, device=device),
        "target_offsets": torch.tensor(survey["target_offsets"], dtype=torch.float32, device=device),
        "target_tangents": torch.tensor(survey["target_tangents"], dtype=torch.float32, device=device),
        "target_is_wall": torch.tensor(survey["target_is_wall"], dtype=torch.float32, device=device),
        "th2_points": torch.tensor(survey["th2_points"], dtype=torch.float32, device=device),
        "th2_tangents": torch.tensor(survey["th2_tangents"], dtype=torch.float32, device=device),
        "th2_covered_mask": torch.tensor(survey["th2_covered_mask"], dtype=torch.bool, device=device),
        "scale_ref": survey["scale_ref"],
    }


###############################################################################################################################
def _forward_survey(model: WallMLP, st: dict):

    pred_offsets, pred_local_t, wall_logits = model(st["x"], st["neighbor_idx"])
    disp = st["local_scales"][:, None] * (pred_offsets[:, 0:1] * st["splay_u"] + pred_offsets[:, 1:2] * st["splay_n"])
    pred_pts = st["splay_pts"] + disp
    pred_global_t = pred_local_t[:, 0:1] * st["splay_u"] + pred_local_t[:, 1:2] * st["splay_n"]
    pred_global_t = torch.nn.functional.normalize(pred_global_t, dim=1)

    return _chunked_geometric_loss(
        pred_pts=pred_pts,
        pred_global_tangents=pred_global_t,
        pred_offsets=pred_offsets,
        pred_local_tangents=pred_local_t,
        wall_logits=wall_logits,
        target_offsets=st["target_offsets"],
        target_local_tangents=st["target_tangents"],
        gt_is_wall=st["target_is_wall"],
        th2_pts=st["th2_points"],
        th2_tangents=st["th2_tangents"],
        th2_covered_mask=st["th2_covered_mask"],
        scale_ref=st["scale_ref"],
    )


###############################################################################################################################
def _chunked_geometric_loss(
    pred_pts: torch.Tensor,  # type: ignore
    pred_global_tangents: torch.Tensor,  # type: ignore
    pred_offsets: torch.Tensor,  # type: ignore
    pred_local_tangents: torch.Tensor,  # type: ignore
    wall_logits: torch.Tensor,  # type: ignore
    target_offsets: torch.Tensor,  # type: ignore
    target_local_tangents: torch.Tensor,  # type: ignore
    gt_is_wall: torch.Tensor,  # type: ignore
    th2_pts: torch.Tensor,  # type: ignore
    th2_tangents: torch.Tensor,  # type: ignore
    th2_covered_mask: torch.Tensor,  # type: ignore
    scale_ref: float,
):
    """Perte géométrique combinée :
    1. Chamfer bidirectionnel (précision vers contour th2 + couverture th2).
    2. Alignement directionnel des tangentes locales sur le contour réel.
    3. Ancrage local SmoothL1 des décalages normalisés.
    4. Classification paroi extérieure vs tir intérieur (BCE).
    """

    bce_loss = torch.nn.functional.binary_cross_entropy_with_logits(wall_logits, gt_is_wall)
    wall_mask = gt_is_wall > 0.5

    if not wall_mask.any():
        return bce_loss, {"total": float(bce_loss.detach().cpu()), "chamfer": 0.0, "tangent": 0.0, "offset": 0.0, "bce": float(bce_loss.detach().cpu())}

    # 1. Ancrage local sur les visées associées à un mur.
    offset_loss = torch.nn.functional.smooth_l1_loss(pred_offsets[wall_mask], target_offsets[wall_mask])

    # 2. Chamfer avant + alignement de tangente sur la géométrie th2 continue.
    p_wall = pred_pts[wall_mask]
    t_wall = pred_global_tangents[wall_mask]
    n_pw = len(p_wall)
    chunk = 512

    if len(th2_pts) > 0:
        fwd_dists = []
        tang_losses = []
        for s in range(0, n_pw, chunk):
            e = min(n_pw, s + chunk)
            d2 = torch.cdist(p_wall[s:e], th2_pts) ** 2
            min_d2, nn_idx = d2.min(dim=1)
            dist_norm = torch.sqrt(min_d2 + 1e-8) / max(scale_ref, 1e-4)
            fwd_dists.append(torch.nn.functional.smooth_l1_loss(dist_norm, torch.zeros_like(dist_norm), reduction="none"))
            matched_t = th2_tangents[nn_idx]
            cos_sim = torch.abs((t_wall[s:e] * matched_t).sum(dim=1))
            tang_losses.append(1.0 - cos_sim)

        fwd_chamfer = torch.cat(fwd_dists).mean()
        geom_tangent_loss = torch.cat(tang_losses).mean()

    else:
        fwd_chamfer = pred_pts.new_tensor(0.0)
        geom_tangent_loss = (1.0 - torch.abs((pred_local_tangents[wall_mask] * target_local_tangents[wall_mask]).sum(dim=1))).mean()

    # 3. Chamfer arrière : couverture des portions mesurées du contour th2.
    cov_pts = th2_pts[th2_covered_mask]
    if len(cov_pts) > 0:
        bwd_dists = []
        n_cov = len(cov_pts)
        for s in range(0, n_cov, chunk):
            e = min(n_cov, s + chunk)
            d2 = torch.cdist(cov_pts[s:e], p_wall) ** 2
            min_d2 = d2.min(dim=1).values
            dist_norm = torch.sqrt(min_d2 + 1e-8) / max(scale_ref, 1e-4)
            bwd_dists.append(torch.nn.functional.smooth_l1_loss(dist_norm, torch.zeros_like(dist_norm), reduction="none"))

        bwd_chamfer = torch.cat(bwd_dists).mean()

    else:
        bwd_chamfer = pred_pts.new_tensor(0.0)

    chamfer_loss = 0.5 * (fwd_chamfer + bwd_chamfer)
    total = 1.20 * chamfer_loss + 0.70 * offset_loss + 0.50 * geom_tangent_loss + 0.45 * bce_loss
    metrics = {
        "total": float(total.detach().cpu()),
        "chamfer": float(chamfer_loss.detach().cpu()),
        "tangent": float(geom_tangent_loss.detach().cpu()),
        "offset": float(offset_loss.detach().cpu()),
        "bce": float(bce_loss.detach().cpu()),
    }

    return total, metrics


###############################################################################################################################
def train_model(data_dir: Path, model_path: Path, epochs: int = 200, learning_rate: float = 0.0015, hidden: int = 128, tolerance: float = 0.02, validation_ratio: float = 0.2):
    """
    Entraîne le réseau de neurones WallMLP à partir des données topographiques XVI et des contours de parois Therion (th2).

    Le processus d'apprentissage comprend les étapes suivantes :
    1. Préparation du jeu de données :
        - Analyse des couples de fichiers XVI / th2.
        - Extraction des caractéristiques topographiques et des mesures station-paroi.
        - Association des mesures aux contours de référence en fonction de la tolérance géométrique.

    2. Séparation des données :
        - Répartition des cavités en deux ensembles indépendants.
        - Ensemble d'apprentissage utilisé pour ajuster les poids du réseau.
        - Ensemble de validation utilisé pour évaluer la capacité de généralisation du modèle.
        - La séparation est réalisée par cavité afin d'éviter qu'une même cavité soit présente dans les deux ensembles.

    3. Normalisation :
        - Calcul de la moyenne et de l'écart-type des caractéristiques sur les seules données d'apprentissage.
        - Normalisation des données d'apprentissage et de validation à partir de ces statistiques.

    4. Construction et apprentissage du réseau :
        - Création du réseau WallMLP avec une couche cachée configurable.
        - Optimisation des poids avec AdamW.
        - Diminution progressive du taux d'apprentissage avec CosineAnnealingLR.
        - Limitation des gradients pour stabiliser l'apprentissage.
        - Mélange aléatoire de l'ordre des relevés à chaque époque.

    5. Évaluation et sauvegarde :
        - Calcul des erreurs d'apprentissage et de validation à chaque époque.
        - Suivi notamment de la distance de Chamfer entre les contours prédits et les contours de référence.
        - Conservation des poids correspondant à la meilleure erreur de validation.
        - Sauvegarde du modèle, des paramètres de normalisation et des informations sur les cavités utilisées.

    PARAMÈTRES :
    data_dir : Path
        Répertoire contenant les données nécessaires à l'apprentissage (fichiers XVI et th2).

    model_path : Path
        Chemin complet du fichier dans lequel sera sauvegardé le modèle entraîné.
        Le répertoire parent est créé automatiquement s'il n'existe pas.

    epochs : int, défaut = 200
        Nombre maximal d'époques d'apprentissage.
        Une époque correspond à un passage complet sur les relevés d'apprentissage.
        Chaque relevé entraîne une mise à jour des poids du réseau.
        Une valeur trop faible peut conduire à un sous-apprentissage.
        Une valeur trop élevée peut favoriser le surapprentissage et augmenter le temps de calcul.

    learning_rate : float, défaut = 0.0015
        Taux d'apprentissage initial utilisé par l'optimiseur AdamW.
        Il détermine l'amplitude des corrections appliquées aux poids du réseau.
        Une valeur trop faible ralentit l'apprentissage.
        Une valeur trop élevée peut provoquer des oscillations ou une instabilité.
        Le taux d'apprentissage diminue progressivement au cours des époques
        grâce au scheduler CosineAnnealingLR.

    hidden : int, défaut = 128
        Nombre de neurones dans la couche cachée du réseau WallMLP.
        Détermine la capacité du réseau à apprendre les relations entre les
        caractéristiques topographiques et la géométrie des parois.
        Une valeur faible limite la complexité des relations apprises.
        Une valeur élevée augmente la capacité du modèle, mais aussi le risque
        de surapprentissage et le coût de calcul.

    tolerance : float, défaut = 0.02
        Tolérance géométrique utilisée lors de la préparation du jeu de données.
        Elle intervient dans les règles d'association entre les mesures
        station-paroi extraites des fichiers XVI et les contours th2 de référence.
        Une tolérance trop faible peut entraîner le rejet de correspondances pertinentes.
        Une tolérance trop élevée peut accepter des correspondances géométriques incorrectes.
        Son unité et son interprétation exacte dépendent de l'implémentation
        de prepare_dataset().

    validation_ratio : float, défaut = 0.2
        Proportion des cavités réservées à la validation.
        La séparation est effectuée par cavité et non par mesure individuelle.
        Par exemple, une valeur de 0.2 réserve environ 20 % des cavités
        pour évaluer la capacité du réseau à traiter des cavités inconnues.
        Le reste est utilisé pour l'apprentissage.
        Une valeur trop élevée réduit les données disponibles pour l'apprentissage.
        Une valeur trop faible rend l'évaluation moins représentative.

    RETOUR :

    Path
        Chemin du fichier contenant le modèle entraîné et ses métadonnées :
        - state_dict : poids du réseau de neurones.
        - mean / std : paramètres de normalisation des caractéristiques.
        - input_size : nombre de caractéristiques d'entrée.
        - hidden : taille de la couche cachée.
        - feature_names : noms des caractéristiques utilisées.
        - best_loss : meilleure erreur de validation obtenue.
        - cavities_train : cavités utilisées pour l'apprentissage.
        - cavities_val : cavités utilisées pour la validation.
        - training_pairs : rapport des couples XVI / th2 exploités.

    REMARQUES :
    - Si une seule cavité est disponible, une validation indépendante par cavité
        est impossible. Le programme utilise alors l'erreur d'apprentissage
        pour sélectionner le meilleur modèle.

    - Les résultats de validation dépendent du nombre et de la diversité des
        cavités disponibles.

    - Les paramètres epochs, learning_rate et hidden concernent l'apprentissage
        et l'architecture du réseau.

    - Les paramètres tolerance et validation_ratio concernent respectivement
        la préparation des données et leur séparation.

    EXEMPLE :

    train_model(
        data_dir=Path("donnees"),
        model_path=Path("models/wall_model_v3.pth"),
        epochs=300,
        learning_rate=0.001,
        hidden=128,
        tolerance=0.02,
        validation_ratio=0.2
    )

    AFFICHAGE :
        - train	:         Erreur globale sur les données d'apprentissage
        - chamfer : (train)	Distance de Chamfer sur les données d'apprentissage
        - val :	          Erreur globale sur les données de validation
        - chamfer (val) : 	Distance de Chamfer sur les données de validation

    """
    startTime = datetime.now()  # noqa: DTZ005
    comment = []
    comment.append(f"Modèle de génération automatique des parois Therion, version {globalDat.Version}")
    comment.append(f"Entraînement du modèle avec les données : {safe_relpath(data_dir)}, vers le fichier modèle : {model_path}")
    comment.append(f"Paramètres, epochs : {epochs}, learning_rate : {learning_rate}, hidden : {hidden}, tolerance : {tolerance}, validation_ratio :{validation_ratio}")
    log.info(
        "Entraînement du modèle avec : %s%s%s, fichier modèle : %s%s%s, epochs : %s%s%s, learning_rate : %s%s%s, hidden : %s%s%s, tolerance : %s%s%s, validation_ratio : %s%s",
        Colors.ENDC,
        safe_relpath(data_dir),
        Colors.GREEN,
        Colors.ENDC,
        model_path,
        Colors.GREEN,
        Colors.ENDC,
        epochs,
        Colors.GREEN,
        Colors.ENDC,
        learning_rate,
        Colors.GREEN,
        Colors.ENDC,
        hidden,
        Colors.GREEN,
        Colors.ENDC,
        tolerance,
        Colors.GREEN,
        Colors.ENDC,
        validation_ratio,
    )

    require_torch()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    log.info(f"Processeur utilisé : {Colors.ENDC}{device}")
    surveys, report = prepare_dataset(data_dir, tolerance=tolerance, verbose=True)
    cavity_ids = [s["cavity_id"] for s in surveys]
    train_idx, val_idx, train_cavs, val_cavs = split_by_cavity(cavity_ids, validation_ratio=validation_ratio)
    log.info(f"Cavités d'apprentissage validés : ({Colors.ENDC}{len(train_cavs):04d}{Colors.INFO})")

    if val_cavs:
        log.info(f"Cavités de validation validés : ({Colors.ENDC}{len(val_cavs):04d}{Colors.INFO})")

    else:
        log.warning("ATTENTION : une seule cavité détectée ; validation indépendante par cavité impossible.")

    train_surveys = [surveys[i] for i in train_idx]
    val_surveys = [surveys[i] for i in val_idx]
    train_X = np.concatenate([s["features"] for s in train_surveys], axis=0)
    mean = train_X.mean(axis=0)
    std = train_X.std(axis=0)
    std[std < 1e-6] = 1.0
    train_tensors = [_survey_to_tensors(s, mean, std, device) for s in train_surveys]
    val_tensors = [_survey_to_tensors(s, mean, std, device) for s in val_surveys]

    model = WallMLP(input_size=train_X.shape[1], hidden=hidden, dropout=0.1).to(device)

    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=1e-4)

    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(epochs, 1))
    best_loss = float("inf")
    best_state = None

    rng = np.random.default_rng(42)
    _epochs = range(1, epochs + 1)

    with alive_bar(len(_epochs), title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20, enrich_print=False, bar="filling", spinner="arrows_in") as bar:
        for epoch in _epochs:
            model.train()
            order = rng.permutation(len(train_tensors))
            tr_losses = []
            tr_chamfer = []
            for idx in order:
                optimizer.zero_grad()
                loss, m = _forward_survey(model, train_tensors[int(idx)])
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
                optimizer.step()
                tr_losses.append(m["total"])
                tr_chamfer.append(m["chamfer"])

            scheduler.step()

            train_loss = float(np.mean(tr_losses))
            train_cham = float(np.mean(tr_chamfer))

            model.eval()
            if val_tensors:
                v_losses = []
                v_chamfer = []
                with torch.no_grad():
                    for vt in val_tensors:
                        _, m = _forward_survey(model, vt)
                        v_losses.append(m["total"])
                        v_chamfer.append(m["chamfer"])

                val_loss = float(np.mean(v_losses))
                val_cham = float(np.mean(v_chamfer))
                score = val_loss

            else:
                val_loss = float("nan")
                val_cham = float("nan")
                score = train_loss

            if score < best_loss:
                best_loss = score
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

            if epoch == 1 or epoch % 20 == 0 or epoch == epochs:
                if np.isfinite(val_loss):
                    val_txt = f"{Colors.ENDC}{val_loss:.4f}{Colors.INFO} (chamfer={Colors.ENDC}{val_cham:.4f}{Colors.INFO})"

                else:
                    val_txt = "non disponible"

                comment.append(f"Époque {epoch:04d}/{epochs:04d} | train={train_loss:.4f} (chamfer={train_cham:.4f}) | val={val_txt}")
                log.info(
                    f"Époque {Colors.ENDC}{epoch:04d}{Colors.INFO}/{Colors.ENDC}{epochs:04d}{Colors.INFO} | train={Colors.ENDC}{train_loss:.4f}{Colors.INFO} (chamfer={Colors.ENDC}{train_cham:.4f}{Colors.INFO}) | val={Colors.ENDC}{val_txt}"
                )

            bar()

    if best_state is not None:
        model.load_state_dict(best_state)

    total_splays = sum(s["n_splays"] for s in surveys)
    total_wall_splays = sum(s["n_wall_splays"] for s in surveys)
    comment.append(f"Fin de l’entraînement en :{strip_ansi_codes(duree_formatee(startTime))}")

    model_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "version": "v3",
            "model_name": model_path.stem,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "comment": (f"{comment}"),
            "state_dict": model.state_dict(),
            "input_size": int(train_X.shape[1]),
            "hidden": int(hidden),
            "feature_names": globalDat.FEATURE_NAMES,
            "mean": mean,
            "std": std,
            "training": {"epochs": int(epochs), "learning_rate": float(learning_rate), "validation_ratio": float(validation_ratio), "best_loss": float(best_loss)},
            "cavities_train": train_cavs,
            "cavities_val": val_cavs,
            "training_pairs": report,
            "environment": {"python": platform.python_version(), "pytorch": torch.__version__, "platform": platform.platform()},
        },
        model_path,
    )

    log.info(f"Modèle enregistré : {Colors.ENDC}{model_path}")
    log.info(f"Couples exploités : {Colors.ENDC}{len(surveys)}{Colors.INFO} | Cavités : {Colors.ENDC}{len(set(cavity_ids))}")
    log.info(f"Mesures station-paroi : {Colors.ENDC}{total_splays}{Colors.INFO} (dont {Colors.ENDC}{total_wall_splays}{Colors.INFO} sur contours wall)")

    return model_path
