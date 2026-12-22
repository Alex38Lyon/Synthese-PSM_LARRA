#!/usr/bin/env python3
# -*- coding: utf-8 -*-  # noqa: UP009
"""
pyThWall.py : Construction automatique des contours d'habillage pour fichiers th2

Commandes :
    scan                Recherche, contrôle et copie de couples .xvi, .th2
    inspect             Analyse stations, visées, cavités et walls de couples .xvi th2
    visualize           Créer un graphique qui superpose .xvi, .th2 et prédictions éventuelles
    train               Entraîner le modèle géométrique (validation par cavité)
    info                Voir et enregistrer les d'informations d'un fichier modèle
    generate            Générer des lignes wall Th2 continues depuis un fichier XVI
    diagnose            Tester un modèle et comparer les statistiques)
    all                 Tout le flux, analyser, entraîner, générer et diagnostiquer

Exemples :
    python pyThWall.py inspect --data-dir donnees
    python pyThWall.py train --data-dir donnees --epochs 200
    python pyThWall.py generate --xvi nouveau.xvi --model models/wall_v3.pt
    python pyThWall.py visualize --xvi donnees/cavite_01.xvi --model models/wall_v3.pt
    python pyThWall.py all --data-dir donnees --xvi donnees/exemple.xvi
    python pyThWall.py diagnose --help
    python pyThWall.py scan --help

To do :
    - tester différents paramètres de modèles
    - tester différents paramètres de generate --WALL_THRESHOLD


"""

from __future__ import annotations

import argparse
import ast
import math
import re
import sys
import tkinter as tk
import traceback
from datetime import datetime
from pathlib import Path
from tkinter import filedialog

import numpy as np
from alive_progress import alive_bar  # https://github.com/rsalmei/alive-progress
from scipy.spatial import cKDTree

try:
    import torch
    from torch import nn

except ImportError:
    torch = None
    nn = None

import Lib.global_data as globalDat
from Lib.debug import *
from Lib.general import *
from Lib.generate import *
from Lib.train import *


###############################################################################################################################
def info_model(model_path: Path):
    """
    Affiche les informations détaillées d'un modèle pyThWall
    et génère un rapport Markdown dans le même dossier.

    Le rapport est enregistré sous :
        <nom_du_modele>_readme.md

    Args:
        model_path (Path): Chemin vers le fichier checkpoint .pth
    """

    ###########################################################################################################################
    # Vérification du fichier
    ###########################################################################################################################
    model_path = Path(model_path)

    if not model_path.exists():
        raise FileNotFoundError(f"Modèle introuvable : {model_path}")

    checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)

    if not isinstance(checkpoint, dict):
        raise ValueError("Format de checkpoint non reconnu.")  # noqa: TRY004

    readme_path = model_path.parent / f"{model_path.stem}_readme.md"
    markdown = []

    ###########################################################################################################################
    # Fonctions d'affichage
    ###########################################################################################################################
    def section(title):
        print(f"{Colors.CYAN}{'─' * 75}")
        print(f" {title}")
        print(f"{'─' * 75}{Colors.ENDC}")
        markdown.append(f"\n## {title}\n")

    ###########################################################################################################################
    def display(label, value, unit=""):
        if value is None:
            value = "Non renseigné"

        print(f"{Colors.GREEN}{label:<27} : {Colors.ENDC}{value}{unit}")
        markdown.append(f"| {label} | {value}{unit} |")

    ###########################################################################################################################
    def markdown_table_start():
        markdown.append("| Information | Valeur |")
        markdown.append("|:--|:--|")

    ###########################################################################################################################
    def markdown_list(title, values):
        if not values:
            return

        markdown.append(f"\n**{title}**\n")

        for value in values:
            markdown.append(f"- {value}")

    ###########################################################################################################################
    # En-tête
    ###########################################################################################################################
    print(f"\n{Colors.GREEN}{'=' * 75}")
    print("                 INFORMATIONS DU MODÈLE pyThWall")
    print(f"{'=' * 75}{Colors.ENDC}")

    markdown.append("# Informations du modèle pyThWall\n")
    markdown.append(f"**Modèle :** `{model_path.name}`\n")
    markdown.append("---")

    ###########################################################################################################################
    # 1. Identification
    ###########################################################################################################################
    section("1. IDENTIFICATION")
    markdown_table_start()

    display("Fichier", model_path.name)
    display("Chemin", safe_relpath(model_path.resolve()))
    display("Nom du modèle", checkpoint.get("model_name", model_path.stem))
    display("Version", checkpoint.get("version"))
    display("Date de création", checkpoint.get("created_at"))

    comment = checkpoint.get("comment")
    print(f"{Colors.GREEN}{'Commentaire':<27} : {Colors.ENDC}")
    markdown.append("**Commentaire :**\n")

    # Normalisation : si comment est une chaîne qui représente une liste, on la parse
    if isinstance(comment, str):
        try:
            parsed = ast.literal_eval(comment)
            if isinstance(parsed, (list, tuple)):
                comment = list(parsed)

        except (ValueError, SyntaxError):
            pass  # ce n'est pas une liste sérialisée, on garde la chaîne

    if isinstance(comment, (list, tuple)):
        for item in comment:
            item = re.sub(r"\x1b\[[0-9;]*m", "", str(item))
            print(f"     - {item}")
            markdown.append(f"- {item}")

    elif comment is not None:
        comment = re.sub(r"\x1b\[[0-9;]*m", "", str(comment))
        print(f"     {comment}")
        markdown.append(comment)

    else:
        print("     Non renseigné")
        markdown.append("Non renseigné")

    ###########################################################################################################################
    # 2. Architecture
    ###########################################################################################################################
    section("2. ARCHITECTURE DU RÉSEAU")
    markdown_table_start()
    display("Taille des entrées", checkpoint.get("input_size"))
    display("Neurones couche cachée", checkpoint.get("hidden"))
    feature_names = checkpoint.get("feature_names", [])
    display("Nombre de caractéristiques", len(feature_names))

    if feature_names:
        print(f"{Colors.BLUE}Caractéristiques utilisées :")
        markdown.append("\n**Caractéristiques utilisées :**\n")
        for i, name in enumerate(feature_names, 1):
            print(f"{Colors.GREEN}{i:02d}. {Colors.ENDC}{name}")
            markdown.append(f"{i}. `{name}`")

    state_dict = checkpoint.get("state_dict", {})
    if state_dict:
        total_params = sum(tensor.numel() for tensor in state_dict.values() if isinstance(tensor, torch.Tensor))
        display("Nombre total de paramètres", f"{total_params:,}")

    ###########################################################################################################################
    # 3. Normalisation
    ###########################################################################################################################
    section("3. NORMALISATION DES DONNÉES")
    markdown_table_start()
    mean = checkpoint.get("mean")
    std = checkpoint.get("std")
    if mean is not None:
        display("Nombre de moyennes", len(mean))

    if std is not None:
        display("Nombre d'écarts-types", len(std))

    ###########################################################################################################################
    # 4. Paramètres d'apprentissage
    ###########################################################################################################################
    section("4. PARAMÈTRES D'APPRENTISSAGE")
    markdown_table_start()
    training = checkpoint.get("training", {})
    display("Nombre d'époques", training.get("epochs"))
    display("Learning rate", training.get("learning_rate"))
    display("Ratio validation", training.get("validation_ratio"))
    display("Meilleure loss", training.get("best_loss", checkpoint.get("best_loss")))

    ###########################################################################################################################
    # 5. Données utilisées
    ###########################################################################################################################
    section("5. DONNÉES UTILISÉES")
    markdown_table_start()
    train_cavs = checkpoint.get("cavities_train", [])
    val_cavs = checkpoint.get("cavities_val", [])
    display("Cavités apprentissage", len(train_cavs))
    display("Cavités validation", len(val_cavs))
    display("Total cavités", len(set(train_cavs) | set(val_cavs)))

    if train_cavs:
        print(f"{Colors.BLUE}Cavités d'apprentissage :")
        markdown_list("Cavités d'apprentissage", train_cavs)

        for cavity in train_cavs:
            print(f"{Colors.ENDC}    - {cavity}")

    if val_cavs:
        print(f"{Colors.BLUE}Cavités de validation :")
        markdown_list("Cavités de validation", val_cavs)

        for cavity in val_cavs:
            print(f"{Colors.ENDC}    - {cavity}")

    ###########################################################################################################################
    # 6. Rapport des données
    ###########################################################################################################################
    section("6. RAPPORT DES DONNÉES")
    report = checkpoint.get("training_pairs", [])
    if isinstance(report, (list, tuple)):
        display("Nombre de paires", len(report))

        for i, pair in enumerate(report, 1):
            print(f"{Colors.BLUE}Paire {i} :")
            markdown.append(f"\n### Paire {i}\n")

            if isinstance(pair, dict):
                markdown_table_start()

                for key, value in pair.items():
                    print(f"{Colors.GREEN}{key:<25} : {Colors.ENDC}{value}")
                    markdown.append(f"| {key} | {value} |")

            else:
                print(f"{Colors.GREEN}{pair}")
                markdown.append(f"- {pair}")

    elif isinstance(report, dict):
        markdown_table_start()

        for key, value in report.items():
            print(f"{Colors.GREEN}{key:<27} : {Colors.ENDC}{value}")
            markdown.append(f"| {key} | {value} |")

    ###########################################################################################################################
    # 7. Environnement logiciel
    ###########################################################################################################################
    section("7. ENVIRONNEMENT LOGICIEL")
    markdown_table_start()
    environment = checkpoint.get("environment", {})
    display("Python", environment.get("python"))
    display("PyTorch", environment.get("pytorch"))
    display("Plateforme", environment.get("platform"))

    ###########################################################################################################################
    # Conclusion
    ###########################################################################################################################
    section("FIN DES INFORMATIONS")
    print(f"Modèle : {model_path.name}")
    print(f"{Colors.GREEN}Lecture du checkpoint terminée{Colors.ENDC}")
    markdown.append("\n---\n")
    markdown.append("## Fin des informations\n")
    markdown.append(f"- **Modèle :** `{model_path.name}`")
    markdown.append("- Lecture du checkpoint terminée")

    ###########################################################################################################################
    # Enregistrement Markdown
    ###########################################################################################################################
    readme_content = "\n".join(markdown)
    readme_path.write_text(readme_content, encoding="utf-8")
    log.info(f"Rapport Markdown enregistré :{Colors.ENDC}{readme_path}")


###############################################################################################################################
def print_pair_report(result: dict):

    data, counts = result["data"], result["counts"]

    log.info(f"{Colors.BLUE}Fichier xvi               : {Colors.ENDC}{result['xvi'].name}")
    log.info(f"Fichier th2               : {Colors.ENDC}{result['th2'].name}")
    log.info(f"Stations                  : {Colors.ENDC}{len(data.stations)}")
    log.info(f"Visées XVI                : {Colors.ENDC}{len(data.shots)}")
    log.info(f"    Station - station     : {Colors.ENDC}{counts['station_station']}")
    log.info(f"    Station - paroi       : {Colors.ENDC}{counts['station_paroi']}")
    log.info(f"    Non classées          : {Colors.ENDC}{counts['non_classees']}")
    log.info(f"Points de paroi distincts : {Colors.ENDC}{len(result['wall_points'])}")
    log.info(f"Lignes wall dans th2      : {Colors.ENDC}{len(result['walls'])}")

    if counts["non_classees"]:
        log.warning("  ATTENTION : visées sans extrémité reconnue comme station ; vérifier la tolérance.")

    if result.get("th2") is not None and result["th2"].exists() and not result["walls"]:
        log.warning(f"  ATTENTION : aucune ligne 'line wall' détectée dans : {Colors.ENDC}{result['th2'].name}")


###############################################################################################################################
def recherche_data(data_source: Path, data_destination: Path, minStation: int = 10) -> None:
    """
    Recherche récursivement dans `data_source` les paires de fichiers ayant la même
    racine (même nom) et se terminant par `.xvi` et `.th2`, dont le nom ne contient
    aucune des chaînes de `FILTRE_NOMS`.
    Les fichiers correspondants sont copiés dans `data_destination`.
    """

    log.info(f"Scan du dossier : {Colors.ENDC}{safe_relpath(data_source)}")

    caviteCopiee = 0
    caviteIgnoree = 0

    # S'assurer que le dossier de destination existe
    # data_destination.mkdir(parents=True, exist_ok=True)
    os.makedirs(data_destination, exist_ok=True)
    dataSource = Path(data_source)
    dataDestination = Path(data_destination)

    # Dictionnaire pour stocker les groupes par nom de fichier de base (sans extension)
    # Clé : nom de base (stem), Valeur : dictionnaire des chemins trouvés pour chaque extension
    paires_fichiers: dict[str, dict[str, Path]] = {}

    # 1. Parcours récursif de tous les fichiers du dossier source
    fichiers = list(dataSource.rglob("*"))
    with alive_bar(len(fichiers), title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20, enrich_print=False, bar="filling", spinner="arrows_in") as bar:
        for chemin_fichier in fichiers:
            if not chemin_fichier.is_file():
                bar()
                continue

            extension = chemin_fichier.suffix.lower()
            if extension not in {".xvi", ".th2"}:
                bar()
                continue

            nom_base = chemin_fichier.stem
            nom_minuscule = nom_base.lower()
            if any(filtre in nom_minuscule for filtre in globalDat.FILTRE_NOMS):
                bar()
                continue

            if nom_base not in paires_fichiers:
                paires_fichiers[nom_base] = {}

            paires_fichiers[nom_base][extension] = chemin_fichier
            bar()

    # 3. Traiter et copier uniquement les paires complètes (.xvi ET .th2)
    fichiers = list(paires_fichiers.items())
    with alive_bar(len(fichiers), title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20, enrich_print=False, bar="filling", spinner="arrows_in") as bar:
        for nom_base, extensions in fichiers:
            if ".xvi" in extensions and ".th2" in extensions:
                src_xvi = extensions[".xvi"]
                dest_xvi = dataDestination / src_xvi.name
                src_th2 = extensions[".th2"]
                dest_th2 = dataDestination / src_th2.name
                try:
                    result = analyse_pair(src_xvi, src_th2, 0.02)
                    data, counts = result["data"], result["counts"]
                    if len(data.stations) > minStation and len(data.shots) > minStation and len(result["walls"]) >= 2 and counts["station_paroi"] > counts["station_station"]:
                        log.info(f"{Colors.BLUE}Cavité copiée")
                        print_pair_report(result)
                        if controle_xvi_th2_walls(src_xvi, src_th2, 0.02):
                            # Copies
                            dest_th2.write_bytes(src_th2.read_bytes())
                            dest_xvi.write_bytes(src_xvi.read_bytes())
                            caviteCopiee += 1
                            visualize_pair(result, dest_xvi.parent, show=False)

                        else:
                            log.warning(
                                f"Cavité non copiée{Colors.WARNING} : {Colors.ENDC}{nom_base}{Colors.WARNING}, "
                                f"stations : {Colors.ENDC}{len(data.stations)}{Colors.WARNING}, "
                                f"shots : {Colors.ENDC}{len(data.shots)}{Colors.WARNING}, "
                                f"walls : {Colors.ENDC}{len(result['walls'])}{Colors.WARNING}, "
                                f"station_paroi : {Colors.ENDC}{counts['station_paroi']}{Colors.WARNING}, "
                                f"station_station : {Colors.ENDC}{counts['station_station']}{Colors.WARNING}"
                            )
                            # print_pair_report(result){Colors.ENDC}
                            caviteIgnoree += 1

                    else:
                        log.warning(
                            f"Cavité non copiée{Colors.WARNING} : {Colors.ENDC}{nom_base}{Colors.WARNING}, "
                            f"stations : {Colors.ENDC}{len(data.stations)}{Colors.WARNING}, "
                            f"shots : {Colors.ENDC}{len(data.shots)}{Colors.WARNING}, "
                            f"walls : {Colors.ENDC}{len(result['walls'])}{Colors.WARNING}, "
                            f"station_paroi : {Colors.ENDC}{counts['station_paroi']}{Colors.WARNING}, "
                            f"station_station : {Colors.ENDC}{counts['station_station']}{Colors.WARNING}"
                        )
                        # print_pair_report(result){Colors.ENDC}
                        caviteIgnoree += 1

                except ValueError as e:
                    log.warning(f"{e}")
                    caviteIgnoree += 1
                    bar()
                    continue

                except Exception as e:  # noqa: BLE001
                    log.error(f"Recherche fichier : {Colors.ENDC}{type(e).__name__}{Colors.ERROR}: {Colors.ENDC}{e}")
                    caviteIgnoree += 1
                    bar()
                    continue
            bar()

    log.info(
        f"Recherche dans le dossier {Colors.ENDC}{safe_relpath(dataSource)}{Colors.INFO}, {Colors.ENDC}{caviteCopiee}{Colors.INFO} paire(s) validés et {Colors.ENDC}{caviteIgnoree}{Colors.INFO} paire(s) ignorées"
    )


###############################################################################################################################
def inspect_data(data_dir: Path, tolerance: float = 0.02):
    """Diagnostic complet des couples XVI/TH2 et du regroupement par cavité."""

    pairs = discover_pairs(data_dir)
    if not pairs:
        raise RuntimeError(f"Aucun couple .xvi/.th2 trouvé dans {Colors.ENDC}{data_dir}")

    totals = {k: 0 for k in ("couples", "stations", "shots", "station_station", "station_paroi", "non_classees", "points_paroi", "walls")}
    cavities = set()

    with alive_bar(len(pairs), title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20, enrich_print=False, bar="filling", spinner="arrows_in") as bar:
        for xvi, th2 in pairs:
            try:
                cav = extract_cavity_id(xvi, data_dir)
                cavities.add(cav)
                result = analyse_pair(xvi, th2, tolerance)
                log.info(f"{Colors.BLUE}Cavité détectée{Colors.INFO}           : {Colors.ENDC}{cav}")
                print_pair_report(result)
                controle_xvi_th2_walls(xvi, th2, tolerance)
                totals["couples"] += 1
                totals["stations"] += len(result["data"].stations)
                totals["shots"] += len(result["data"].shots)
                totals["station_station"] += result["counts"]["station_station"]
                totals["station_paroi"] += result["counts"]["station_paroi"]
                totals["non_classees"] += result["counts"]["non_classees"]
                totals["points_paroi"] += len(result["wall_points"])
                totals["walls"] += len(result["walls"])
                bar()

            except Exception as exc:  # noqa: BLE001
                log.error(f"[ERREUR] {Colors.ENDC}{xvi.name}{Colors.ERROR}: {Colors.ENDC}{exc}", file=sys.stderr)
                bar()

    log.info(f"{Colors.BLUE}--- Bilan global du corpus XVI / TH2 ---")
    for label, key in [
        ("Couples analysés", "couples"),
        ("Stations", "stations"),
        ("Visées", "shots"),
        ("Visées station-station", "station_station"),
        ("Visées station-paroi", "station_paroi"),
        ("Visées non classées", "non_classees"),
        ("Points de paroi distincts", "points_paroi"),
        ("Lignes wall TH2", "walls"),
    ]:
        log.info(f"{label:30s}{Colors.INFO}: {Colors.ENDC}{totals[key]}{Colors.INFO}")

    log.info(f"{'Cavités distinctes':30s}{Colors.INFO}: {Colors.ENDC}{len(cavities)}")
    log.info(f"Tolérance de reconnaissance des stations : {Colors.ENDC}{tolerance:g}{Colors.INFO} unité(s) XVI")
    log.info("Cette commande ne lance pas l'apprentissage neuronal.")


###############################################################################################################################
def controle_xvi_th2_walls(xvi_path: Path, th2_path: Path, tolerance: float = 0.02) -> bool:
    """
    Vérifie que toutes les stations du fichier XVI possèdent un point
    station correspondant dans le fichier TH2, avec une tolérance
    sur les coordonnées X et Y.

    Retourne :
        True  : toutes les stations sont conformes.
        False : au moins une station est absente ou présente un écart.
    """

    log.debug("Contrôle des stations XVI / TH2")
    log.debug(f"Fichier XVI : {Colors.ENDC}{xvi_path}")
    log.debug(f"Fichier TH2 : {Colors.ENDC}{th2_path}")
    log.debug(f"Tolérance   : {Colors.ENDC}{tolerance:.4f}")

    # Lecture des stations XVI avec le parseur existant
    xvi_data = parse_xvi_data(xvi_path)
    xvi_stations = xvi_data.stations

    # Lecture des stations TH2
    th2_stations = parse_th2_point(th2_path)

    # Comparaison des stations
    ok_count = 0
    nok_count = 0
    missing_count = 0
    mismatch_count = 0
    log.debug(f"Stations XVI :{Colors.ENDC}{len(xvi_stations)}")
    log.debug(f"Stations TH2 : {Colors.ENDC}{len(th2_stations)}")
    for station in xvi_stations:
        name = station.name
        x_xvi = station.x
        y_xvi = station.y

        if name not in th2_stations:
            nok_count += 1
            missing_count += 1
            log.warning(f"NOK Station {Colors.ENDC}{name}{Colors.WARNING} : absente du fichier TH2")
            continue

        x_th2, y_th2 = th2_stations[name]

        dx = x_th2 - x_xvi
        dy = y_th2 - y_xvi
        distance = math.hypot(dx, dy)

        if abs(dx) <= tolerance and abs(dy) <= tolerance:
            ok_count += 1

        else:
            nok_count += 1
            mismatch_count += 1
            log.warning(
                f"NOK Station {Colors.ENDC}{name}{Colors.WARNING} : XVI=({Colors.ENDC}{x_xvi:.4f}{Colors.WARNING}, {Colors.ENDC}{y_xvi:.4f}{Colors.WARNING}) | TH2=({Colors.ENDC}{x_th2:.4f}{Colors.WARNING}, {Colors.ENDC}{y_th2:.4f}{Colors.WARNING}) | DX={Colors.ENDC}{dx:+.4f}{Colors.WARNING} | DY={Colors.ENDC}{dy:+.4f}{Colors.WARNING} | Distance={Colors.ENDC}{distance:.4f}{Colors.WARNING}"
            )

    # ------------------------------------------------------------------
    # Résultat
    # ------------------------------------------------------------------
    # log.info("-" * 60)
    # log.info("Résultat du contrôle XVI / TH2")
    success = nok_count == 0

    if success:
        log.info(
            f"Résultat du contrôle XVI / TH2, Stations OK : {Colors.ENDC}{ok_count}{Colors.INFO}, Stations NOK : {Colors.ENDC}{nok_count}{Colors.INFO}, Stations absentes : {Colors.ENDC}{missing_count}{Colors.INFO}, Coordonnées NOK : {Colors.ENDC}{mismatch_count}"
        )

    else:
        log.error(
            f"Résultat du contrôle XVI / TH2, Stations OK : {Colors.ENDC}{ok_count}{Colors.ERROR}, Stations NOK : {Colors.ENDC}{nok_count}{Colors.ERROR}, Stations absentes : {Colors.ENDC}{missing_count}{Colors.ERROR}, Coordonnées NOK : {Colors.ENDC}{mismatch_count}"
        )

    return success


#################################################################################################
def visualise(
    fileXVI: Path,
    fileTH2: Path,
    show: bool = True,
    tolerance: float = 0.02,
    modelPath: Path = Path(globalDat.DEFAULT_MODEL),
    wall_threshold: float = 0.35,
    args_output: Path | None = None,
):
    th2_path = fileTH2 or fileXVI.with_suffix(".th2")
    if not th2_path.exists() and modelPath is None:
        log.warning(f"Fichier th2 introuvable : {Colors.ENDC}{safe_relpath(th2_path)}{Colors.WARNING} (fournir --th2 ou --model)")

    try:
        result = analyse_pair(fileXVI, th2_path if th2_path.exists() else None, tolerance)
        print_pair_report(result)
        prediction = None

        if modelPath is not None:
            model, checkpoint, device = load_model(modelPath)
            prediction = predict_walls(fileXVI, model, checkpoint, device, tolerance=tolerance, wall_threshold=wall_threshold)
            log.info(f"Contours prédits : {Colors.ENDC}{len(prediction['contours'])}")

        visualize_pair(result, args_output, show=not show, prediction=prediction, modelPath=modelPath)

    except ValueError as e:
        log.warning(f"{e}")

    except Exception as e:  # noqa: BLE001
        log.error(f"Visualise fichier : {Colors.ENDC}{type(e).__name__}{Colors.ERROR}: {Colors.ENDC}{e}{Colors.ERROR} (ligne {traceback.extract_tb(e.__traceback__)[-1].lineno})")
        sys.exit()


###############################################################################################################################
def _polyline_metrics(ref_walls: list[np.ndarray], gen_walls: list[np.ndarray], scale_ref: float, covered_pts: np.ndarray | None = None) -> dict:
    """Calcule des métriques géométriques continues entre deux jeux de contours .th2.
     1 . Métriques de structure et de longueur
         n_contours_ref : Nombre de polylignes continues line wall présentes dans le .th2 d’origine (après fusion des extrémités par parse_th2_walls).
         n_contours_gen : Nombre de contours reconstruits par l’algorithme (reconstruct_wall_contours).
             Idéal : proche de n_contours_ref.
             Si n_contours_gen >> n_contours_ref, les parois sont fragmentées en plusieurs tronçons séparés.

         len_ref : Longueur cumulée totale de toutes les lignes line wall du .th2 initial.
         len_gen : Longueur cumulée totale des lignes line wall reconstruites.
             Si len_gen < len_ref : il manque des portions de paroi (zones non levées, trous de chaînage, ou points is_wall rejetés).
             Si len_gen > len_ref : le contour généré fait des détours/zigzags, ou déborde là où le .th2 s’arrête.

     2. Métriques de précision (« Les traits générés tombent-ils au bon endroit ? »)
         Elles sont calculées à partir de d_gen_to_ref, qui mesure pour chaque point échantillonné du contour généré sa distance au point le plus proche du .th2 original (ref_pts).

         precision_med : Distance médiane entre le mur généré et le mur réel : 50 % du tracé généré se trouve à moins de precision_med du vrai mur.
             Mesure la justesse habituelle du tracé sans être perturbée par quelques points aberrants.

         precision_p95 : 95ᵉ centile de d_gen_to_ref (distance quasi-Hausdorff, en ignorant les 5 % pires points).
             Rôle clé : détecte les décrochages locaux / pointes aberrantes (faux raccords, points intérieurs qui tirent le mur vers le centre de la galerie).


     3. Métriques de rappel / couverture (« N’a-t-on rien oublié du .th2 original ? »)
         Elles sont calculées à partir de d_ref_to_gen, qui mesure pour chaque point du .th2 original couvert par des visées XVI (ref_eval) sa distance au point le plus proche du contour généré.

         recall_med : Distance médiane d’un vrai mur couvert jusqu’au mur généré le plus proche.
             Si precision_med est petit mais recall_med est grand : ce qui a été tracé est juste, mais une grande partie des vrais murs n’a pas été tracée (trous / bouts manquants).

         recall_p95 : 95ᵉ centile de d_ref_to_gen : donne l’ordre de grandeur des plus gros trous restants dans les zones pourtant couvertes par le levé XVI.
         coverage_ratio : Proportion (entre 0.0 et 1.0, affichée en % dans diagnose) des points du .th2 original (couverts par des splays) qui ont un mur généré à moins de 0.30 × scale_ref.
             Idéal : le plus proche possible de 1.0 (100 %).

    4. Métrique globale symétrique
         chamfer : Distance de Chamfer bidirectionnelle moyenne entre le mur généré et le mur original couvert
         Premier terme : pénalise les traits générés faux/décalés (précision)
         Second terme :  pénalise les portions de vrais murs oubliées (rappel)
             Idéal : 0.0 (en pratique, pour l’Oracle, on vise < 0.15 × scale_ref)

    """

    step = max(0.05 * scale_ref, 0.02)
    _, _, _, ref_pts, _ = walls_to_continuous_geometry(ref_walls, step=step)
    _, _, _, gen_pts, _ = walls_to_continuous_geometry(gen_walls, step=step)

    ref_eval = covered_pts if (covered_pts is not None and len(covered_pts) > 0) else ref_pts

    ###############################################################################################################################
    def _total_length(walls: list[np.ndarray]) -> float:
        return float(sum(np.linalg.norm(np.diff(w, axis=0), axis=1).sum() for w in walls if len(w) >= 2))

    if len(ref_eval) == 0 or len(gen_pts) == 0:
        return {
            "n_contours_ref": len(ref_walls),
            "n_contours_gen": len(gen_walls),
            "len_ref": _total_length(ref_walls),
            "len_gen": _total_length(gen_walls),
            "precision_med": float("nan"),
            "precision_p95": float("nan"),
            "recall_med": float("nan"),
            "recall_p95": float("nan"),
            "chamfer": float("nan"),
            "coverage_ratio": 0.0,
        }

    ###############################################################################################################################
    # Calcul par blocs pour éviter une explosion mémoire
    def _nn_dists(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
        out = np.empty(len(src), dtype=np.float64)
        for s in range(0, len(src), 512):
            e = min(len(src), s + 512)
            d = np.linalg.norm(src[s:e, None, :] - dst[None, :, :], axis=2)
            out[s:e] = d.min(axis=1)
        return out

    d_gen_to_ref = _nn_dists(gen_pts, ref_pts)
    d_ref_to_gen = _nn_dists(ref_eval, gen_pts)
    tol_cov = 0.30 * scale_ref

    return {
        "n_contours_ref": len(ref_walls),
        "n_contours_gen": len(gen_walls),
        "len_ref": _total_length(ref_walls),
        "len_gen": _total_length(gen_walls),
        "precision_med": float(np.median(d_gen_to_ref)),
        "precision_p95": float(np.quantile(d_gen_to_ref, 0.95)),
        "recall_med": float(np.median(d_ref_to_gen)),
        "recall_p95": float(np.quantile(d_ref_to_gen, 0.95)),
        "chamfer": float(0.5 * (np.mean(d_gen_to_ref) + np.mean(d_ref_to_gen))),
        "coverage_ratio": float(np.mean(d_ref_to_gen <= tol_cov)),
    }


###############################################################################################################################
def _count_self_intersections(walls: list[np.ndarray]) -> int:
    """Compte les intersections entre segments de contours générés (hors segments adjacents)."""
    segs = []
    for w_idx, w in enumerate(walls):
        for k in range(len(w) - 1):
            segs.append((w_idx, k, w[k], w[k + 1]))

    intersections = 0
    for i in range(len(segs)):
        wi, ki, a, b = segs[i]
        for j in range(i + 1, len(segs)):
            wj, kj, c, d = segs[j]
            if wi == wj and abs(ki - kj) <= 1:
                continue
            if wi == wj and ki == 0 and kj == len(walls[wi]) - 2:
                continue
            if segments_intersect(a, b, c, d):
                intersections += 1
    return intersections


###############################################################################################################################
def diagnose_pipeline(
    xvi_path: Path, th2_path: Path | None = None, model_path: Path | None = None, tolerance: float = 0.02, wall_threshold: float = 0.35, output_dir: Path | None = None
):
    """Mode diagnostique complet étape par étape sur un levé."""

    m_oracle = None
    m_pred = None

    th2_path = th2_path or xvi_path.with_suffix(".th2")
    log.info(f"{Colors.BLUE}DIAGNOSTIC fichier : {Colors.ENDC}{xvi_path.stem}")

    # 1. Parsing XVI & classification
    data = parse_xvi_data(xvi_path)
    rows, counts, _ = classify_shots(data, tolerance)
    log.info(
        f"[1/5 XVI] Stations={Colors.ENDC}{len(data.stations)}{Colors.INFO} | St-St={Colors.ENDC}{counts['station_station']}{Colors.INFO} | St-Paroi={Colors.ENDC}{counts['station_paroi']}{Colors.INFO} | Non-classees={Colors.ENDC}{counts['non_classees']}"
    )
    if counts["non_classees"] > 0:
        log.warning(f"{Colors.ENDC}{counts['non_classees']} {Colors.WARNING} visées non classées (vérifier --station-tolerance= {Colors.ENDC}{tolerance} {Colors.WARNING})")

    # 2. Graphe et descripteurs
    features, splays, neighbor_idx, graph = graph_features(data, rows, tolerance)  # noqa: RUF059
    scale_ref = graph["scale_ref"]
    has_nan = bool(np.isnan(features).any() or np.isinf(features).any()) if len(features) else False

    log.info(
        f"[2/5 GRAPHE] Splays={Colors.ENDC}{len(splays)}{Colors.INFO} | scale_ref={Colors.ENDC}{scale_ref:.3f}{Colors.INFO} | Features shape={Colors.ENDC}{features.shape}{Colors.INFO} | NaN/Inf={Colors.ENDC}{f'OUI {Colors.ERROR}(FAIL)' if has_nan else f'non {Colors.INFO}(OK)'}{Colors.INFO}"
    )
    if len(splays) == 0:
        log.error("Aucune visée station-paroi exploitable.")
        return

    # 3. Parsing TH2 & alignement de repère + cibles
    has_th2 = th2_path is not None and th2_path.exists()
    walls_ref = parse_th2_walls(th2_path) if has_th2 else []
    targets = None
    oracle_polys = []

    if has_th2 and walls_ref:
        targets = build_targets(splays, walls_ref, scale_ref)
        wall_mask = targets["target_is_wall"] > 0.5
        n_wall = int(wall_mask.sum())
        clip_rate = float(np.mean(np.abs(targets["target_offsets"][wall_mask]) >= 1.49)) if n_wall > 0 else 0.0

        # Détection d'un éventuel décalage d'origine XVI <-> TH2 (ex. xth_me_area_adjust)
        splay_pts = np.asarray([(s.px, s.py) for s in splays], dtype=np.float64)
        all_th2_pts = targets["th2_points"]
        if len(all_th2_pts) > 0:
            tree = cKDTree(all_th2_pts)
            d_raw, _ = tree.query(splay_pts)  # [NEW]
            # d_raw = np.linalg.norm(splay_pts[:, None, :] - all_th2_pts[None, :, :], axis=2).min(axis=1)
            med_raw_dist = float(np.median(d_raw))

        else:
            med_raw_dist = float("inf")

        log.info(
            f"[3/5 TH2 & CIBLES] Murs={Colors.ENDC}{len(walls_ref)}{Colors.INFO} | is_wall={Colors.ENDC}{n_wall}{Colors.INFO}/{Colors.ENDC}{len(splays)}{Colors.INFO} "
            f"({Colors.ENDC}{100.0 * n_wall / len(splays):.1f}%{Colors.INFO}) | Dist médiane brute={Colors.ENDC}{med_raw_dist:.3f}{Colors.INFO} | "
            f"Saturation clip={Colors.ENDC}{100.0 * clip_rate:.1f}%{Colors.INFO}"
        )
        if n_wall < 0.2 * len(splays) or med_raw_dist > 2.0 * scale_ref:
            log.warning("Faible correspondance XVI/TH2 -> vérifier le recalage de coordonnées (xth_me_area_adjust ?)")

        # 4. Test Oracle de reconstruction (sans modèle neuronal)
        if n_wall >= 2:
            splay_u = np.asarray([(s.ux, s.uy) for s in splays], dtype=np.float64)
            splay_n = np.stack([-splay_u[:, 1], splay_u[:, 0]], axis=1)
            if globalDat.debug_log:
                plot_xvi_data(data, splay_u, splay_n)

            gt_t_local = targets["target_tangents"]
            gt_t_global = gt_t_local[:, 0:1] * splay_u + gt_t_local[:, 1:2] * splay_n
            gt_t_global /= np.linalg.norm(gt_t_global, axis=1, keepdims=True) + 1e-9

            oracle_contours = reconstruct_wall_contours(
                points=targets["target_points"][wall_mask],
                tangents=gt_t_global[wall_mask],
                probs=np.ones(n_wall, dtype=np.float64),
                ss_edges=graph["ss_edges"],
                scale_ref=scale_ref,
            )
            oracle_polys = contours_to_polylines(oracle_contours)
            covered_pts = targets["th2_points"][targets["th2_covered_mask"]]
            m_oracle = _polyline_metrics(walls_ref, oracle_polys, scale_ref, covered_pts)
            x_oracle = _count_self_intersections(oracle_polys)
            log.info(
                f"[4/5 ORACLE RECONSTRUCTION] Contours={Colors.ENDC}{m_oracle['n_contours_gen']}{Colors.INFO}/{Colors.ENDC}{m_oracle['n_contours_ref']}{Colors.INFO} | "
                f"Chamfer={Colors.ENDC}{m_oracle['chamfer']:.3f}{Colors.INFO} ({Colors.ENDC}{m_oracle['chamfer'] / scale_ref:.2f}{Colors.INFO}*scale) | "
                f"P95={Colors.ENDC}{m_oracle['precision_p95']:.3f}{Colors.INFO} | Couv={Colors.ENDC}{100 * m_oracle['coverage_ratio']:.1f}%{Colors.INFO} | "
                f"Auto-intersections={Colors.ENDC}{x_oracle}"
            )
            oracle_prediction = {"contours": oracle_contours, "pred_points": targets["target_points"][wall_mask], "raw_points": splay_pts[wall_mask]}
            result_oracle = analyse_pair(xvi_path, th2_path if has_th2 else None, tolerance)

            png_oracle = output_dir / f"{xvi_path.stem}_oracle.png"
            visualize_pair(result_oracle, output=png_oracle, show=(output_dir is None), prediction=oracle_prediction, modelPath=Path("ORACLE"), metrics=m_oracle)

    else:
        log.warning("[3/5 & 4/5] Pas de .th2 de référence : comparaison vérité terrain et test Oracle ignorés.")

    # 5. Test modèle + comparaison .th2 généré vs initial
    if model_path is not None:
        model, checkpoint, device = load_model(model_path)
        prediction = predict_walls(xvi_path, model, checkpoint, device, tolerance=tolerance, wall_threshold=wall_threshold)
        pred_polys = contours_to_polylines(prediction["contours"])
        x_pred = _count_self_intersections(pred_polys)
        probs = prediction["wall_probs"]

        msg = f"[5/5 MODELE] Retenus={Colors.ENDC}{(probs >= wall_threshold).sum()}{Colors.INFO}/{Colors.ENDC}{len(probs)}{Colors.INFO} (prob med={Colors.ENDC}{np.median(probs):.2f}{Colors.INFO}) | Contours={Colors.ENDC}{len(pred_polys)}{Colors.INFO} | Auto-intersections={Colors.ENDC}{x_pred}{Colors.INFO}"
        if targets is not None:
            gt_w = targets["target_is_wall"] > 0.5
            pr_w = probs >= wall_threshold
            tp = int((gt_w & pr_w).sum())
            fp = int((~gt_w & pr_w).sum())
            fn = int((gt_w & ~pr_w).sum())
            f1 = (2 * tp) / max(2 * tp + fp + fn, 1)
            covered_pts = targets["th2_points"][targets["th2_covered_mask"]]
            m_pred = _polyline_metrics(walls_ref, pred_polys, scale_ref, covered_pts)
            msg += (
                f" | F1(is_wall)={Colors.ENDC}{f1:.3f}{Colors.INFO} | Chamfer={Colors.ENDC}{m_pred['chamfer']:.3f}{Colors.INFO} "
                f"({Colors.ENDC}{m_pred['chamfer'] / scale_ref:.2f}{Colors.INFO}*scale) | P95={Colors.ENDC}{m_pred['precision_p95']:.3f}{Colors.INFO} | "
                f"Couv={Colors.ENDC}{100 * m_pred['coverage_ratio']:.1f}%{Colors.INFO}"
            )

        log.info(msg)

        # out_th2 = output_dir / f"{xvi_path.stem}_diag_generes.th2"
        png_model = output_dir / f"{xvi_path.stem}_diag_generes.png"
        output_dir.mkdir(parents=True, exist_ok=True)
        result = analyse_pair(xvi_path, th2_path if has_th2 else None, tolerance)
        visualize_pair(result, png_model, show=False, prediction=prediction, modelPath=model_path, metrics=m_pred)

    return m_oracle, m_pred


###############################################################################################################################
def summarize_polyline_metrics(records: list[tuple[str, dict | None]]) -> dict[str, dict]:
    """Calcule moyenne, médiane, min (+ fichier) et max (+ fichier) pour chaque variable de _polyline_metrics.

    Args:
        records: Liste de tuples `(nom_fichier, metrics_dict)`.
    """
    valid_records = [(fname, m) for fname, m in records if m is not None]
    if not valid_records:
        return {}

    # Conserve l'ordre canonique des clés, plus d'éventuelles clés numériques additionnelles.
    keys = list(globalDat.POLYLINE_METRIC_KEYS)
    for _, m in valid_records:
        for k in m:
            if k not in keys:
                keys.append(k)

    summary: dict[str, dict] = {}
    for key in keys:
        samples: list[tuple[str, float]] = []
        for fname, m in valid_records:
            if key not in m or m[key] is None:
                continue

            val = float(m[key])
            if np.isfinite(val):
                samples.append((fname, val))

        if not samples:
            summary[key] = {"count": 0, "mean": float("nan"), "median": float("nan"), "min": {"value": float("nan"), "file": "-"}, "max": {"value": float("nan"), "file": "-"}}
            continue

        vals = np.asarray([v for _, v in samples], dtype=np.float64)
        min_file, min_val = min(samples, key=lambda item: item[1])
        max_file, max_val = max(samples, key=lambda item: item[1])

        summary[key] = {
            "count": len(samples),
            "mean": float(np.mean(vals)),
            "median": float(np.median(vals)),
            "min": {"value": float(min_val), "file": min_file},
            "max": {"value": float(max_val), "file": max_file},
        }

    return summary


###############################################################################################################################
def compute_global_diagnostic_stats(oracle_records: list[tuple[str, dict | None]], pred_records: list[tuple[str, dict | None]]) -> dict:
    """Calcule le bilan statistique global pour les reconstructions Oracle et Modèle."""
    oracle_valid = [(f, m) for f, m in oracle_records if m is not None]
    pred_valid = [(f, m) for f, m in pred_records if m is not None]

    return {
        "n_files_oracle": len(oracle_valid),
        "n_files_model": len(pred_valid),
        "oracle": summarize_polyline_metrics(oracle_valid),
        "model": summarize_polyline_metrics(pred_valid),
    }


###############################################################################################################################
def print_diagnostic_summary(global_stats: dict, model_path: Path | None = None) -> None:
    """Affiche en console le bilan comparatif Oracle et Modèle (moyenne, médiane, min/max avec fichiers)."""

    metric_display = [
        ("n_contours_ref", "Contours réf.", ".2f", 1.0),
        ("n_contours_gen", "Contours gén.", ".2f", 1.0),
        ("len_ref", "Longueur réf.", ".1f", 1.0),
        ("len_gen", "Longueur gén.", ".1f", 1.0),
        ("precision_med", "Précision méd.", ".3f", 1.0),
        ("precision_p95", "Précision P95", ".3f", 1.0),
        ("recall_med", "Rappel méd.", ".3f", 1.0),
        ("recall_p95", "Rappel P95", ".3f", 1.0),
        ("chamfer", "Chamfer", ".3f", 1.0),
        ("coverage_ratio", "Couverture (%)", ".1f", 100.0),
    ]

    ###############################################################################################################################
    def _fmt_val(val: float, fmt: str, scale: float) -> str:
        if not np.isfinite(val):
            return "nan"

        return format(val * scale, fmt)

    ###############################################################################################################################
    def _print_block(title: str, n_files: int, stats_dict: dict[str, dict]) -> None:
        log.info(f"{Colors.CYAN}{'─' * 126}{Colors.ENDC}")
        log.info(f"{Colors.BLUE}{title} {Colors.INFO}({Colors.ENDC}{n_files}{Colors.INFO} fichiers évalués){Colors.ENDC}")
        log.info(f"{Colors.CYAN}{'─' * 126}{Colors.ENDC}")

        if not stats_dict:
            log.warning("  Aucune statistique disponible.")
            return

        header = f"{'Variable':<16} | {'Moyenne':>9} | {'Médiane':>9} | {'Min (fichier)':>39} | {'Max (fichier)':>39}"
        log.info(f"{Colors.GREEN}{header}{Colors.ENDC}")
        log.info(f"{'-' * 16}-+-{'-' * 9}-+-{'-' * 9}-+-{'-' * 39}-+-{'-' * 39}")

        for key, label, fmt, scale in metric_display:
            if key not in stats_dict:
                continue

            entry = stats_dict[key]
            mean_str = _fmt_val(entry["mean"], fmt, scale)
            med_str = _fmt_val(entry["median"], fmt, scale)
            min_str = f"{Colors.ENDC}{_fmt_val(entry['min']['value'], fmt, scale)}{Colors.INFO} ({Colors.ENDC}{entry['min']['file']}{Colors.INFO})"
            max_str = f"{Colors.ENDC}{_fmt_val(entry['max']['value'], fmt, scale)}{Colors.INFO} ({Colors.ENDC}{entry['max']['file']}{Colors.INFO})"

            row = f"{label:<16} | {Colors.ENDC}{mean_str:>9}{Colors.INFO} | {Colors.ENDC}{med_str:>9}{Colors.INFO} | {min_str:>39} | {max_str:>39}"
            log.info(row)

    log.info(f"{Colors.CYAN}{'═' * 126}{Colors.ENDC}")
    log.info(f"{Colors.BLUE}{'BILAN STATISTIQUE GLOBAL DU DIAGNOSTIC':^126}{Colors.ENDC}")
    log.info(f"{Colors.CYAN}{'═' * 126}{Colors.ENDC}")

    _print_block("1. RECONSTRUCTION ORACLE, sans modèle neuronal ", global_stats.get("n_files_oracle", 0), global_stats.get("oracle", {}))
    _print_block(f"2. RECONSTRUCTION MODÈLE, {Colors.ENDC}{model_path.name}{Colors.BLUE} ", global_stats.get("n_files_model", 0), global_stats.get("model", {}))

    log.info(f"{Colors.CYAN}{'═' * 126}{Colors.ENDC}")


###############################################################################################################################
def md_diagnostic_summary(global_stats: dict, model_path: Path | None = None) -> None:
    """
    Ajoute à la fin du README du modèle le bilan comparatif Oracle et Modèle.

    Les statistiques affichées sont :
      - Moyenne
      - Médiane
      - Minimum avec le fichier correspondant
      - Maximum avec le fichier correspondant

    Le fichier utilisé est :
        <model_path.stem>_readme.md

    Aucune sortie console et aucun message dans le logger.
    """

    if model_path is None:
        return

    readme_path = model_path.parent / f"{model_path.stem}_readme.md"

    metric_display = [
        ("n_contours_ref", "Contours réf.", ".2f", 1.0),
        ("n_contours_gen", "Contours gén.", ".2f", 1.0),
        ("len_ref", "Longueur réf.", ".1f", 1.0),
        ("len_gen", "Longueur gén.", ".1f", 1.0),
        ("precision_med", "Précision méd.", ".3f", 1.0),
        ("precision_p95", "Précision P95", ".3f", 1.0),
        ("recall_med", "Rappel méd.", ".3f", 1.0),
        ("recall_p95", "Rappel P95", ".3f", 1.0),
        ("chamfer", "Chamfer", ".3f", 1.0),
        ("coverage_ratio", "Couverture (%)", ".1f", 100.0),
    ]

    ###########################################################################################################################
    def _fmt_val(val: float, fmt: str, scale: float) -> str:
        if not np.isfinite(val):
            return "nan"

        return format(val * scale, fmt)

    ###########################################################################################################################
    def _markdown_block(title: str, n_files: int, stats_dict: dict) -> list[str]:

        lines = [f"### {title}", "", f"**Fichiers évalués :** {n_files}", ""]

        if not stats_dict:
            lines.append("*Aucune statistique disponible.*")
            lines.append("")
            return lines

        lines.extend(["| Variable | Moyenne | Médiane | Min (fichier) | Max (fichier) |", "|:--|--:|--:|:--|:--|"])

        for key, label, fmt, scale in metric_display:
            if key not in stats_dict:
                continue

            entry = stats_dict[key]
            mean_str = _fmt_val(entry["mean"], fmt, scale)
            med_str = _fmt_val(entry["median"], fmt, scale)
            min_str = f"{_fmt_val(entry['min']['value'], fmt, scale)} ({entry['min']['file']})"
            max_str = f"{_fmt_val(entry['max']['value'], fmt, scale)} ({entry['max']['file']})"
            lines.append(f"| {label} | {mean_str} | {med_str} | {min_str} | {max_str} |")

        lines.append("")

        return lines

    lines = [
        "",
        "---",
        "",
        "## Bilan statistique global du diagnostic",
        "",
        "Comparaison entre la reconstruction Oracle (sans modèle neuronal) et la reconstruction produite par le modèle.",
        "",
    ]

    lines.extend(_markdown_block("1. Reconstruction Oracle (sans modèle neuronal)", global_stats.get("n_files_oracle", 0), global_stats.get("oracle", {})))
    lines.extend(_markdown_block(f"2. Reconstruction Modèle (`{model_path.name}`)", global_stats.get("n_files_model", 0), global_stats.get("model", {})))
    lines.extend(["---", ""])

    log.info(f"Ajout du rapport dans :{Colors.ENDC}{safe_relpath(readme_path)}")
    with readme_path.open("a", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


###############################################################################################################################
def main():

    oracle_records: list[tuple[str, dict | None]] = []
    pred_records: list[tuple[str, dict | None]] = []
    maintenant = datetime.now()  # noqa: DTZ005
    commande = ""

    #################################################################################################
    # parser                                                                                        #
    #################################################################################################
    parser = argparse.ArgumentParser(
        description=(
            f"{Colors.BOLD}Script pyThWall version {Colors.BOLD2}{globalDat.Version}\n"
            f"{Colors.BOLD}Apprentissage géométrique automatique d'après fichiers .xvi et génération de murs .th2{Colors.ENDC}"
        ),
        formatter_class=argparse.RawTextHelpFormatter,
        add_help=False,
    )
    parser.print_help = colored_help.__get__(parser)
    parser.add_argument("-h", "--help", action="help", help="Afficher cette aide et quitter")
    parser.epilog = (
        f"{Colors.GREEN}Exemples:\n"
        f"\t{Colors.BLUE}python{Colors.ENDC} pyThWall.py {Colors.GREEN}all {Colors.YELLOW}--model{Colors.ENDC} models/wall_V3_64.pt {Colors.YELLOW}--epochs{Colors.ENDC} 300 {Colors.YELLOW}--hidden{Colors.ENDC} 64 {Colors.YELLOW}--output{Colors.ENDC} ./Temp_wall/outputs/wall_V3_64\n"
        f"\t{Colors.BLUE}python{Colors.ENDC} pyThWall.py {Colors.GREEN}scan {Colors.YELLOW}--help"
    )

    sub = parser.add_subparsers(dest="command", required=True, help=("Fonctions disponibles, <fonction> --help pour l'aide détaillé\n\n"))

    p_scan = sub.add_parser("scan", help="Recherche, contrôle et copie de couples .xvi, .th2")
    p_scan.add_argument("--input", type=Path, required=False, help="Dossier de recherche récursive des couples .xvi .th2")
    p_scan.add_argument(
        "--output",
        type=Path,
        default=Path(globalDat.DEFAULT_DATA),
        help=f"Dossier d'enregistrement des couples validés (défaut : {Colors.YELLOW}{globalDat.DEFAULT_DATA}{Colors.ENDC})",
    )
    p_scan.add_argument("--min", type=int, required=False, default=10, help=f"Nombre de visées minimal pour pour accepter un topo (défaut {Colors.YELLOW}10{Colors.ENDC})")

    p_inspect = sub.add_parser("inspect", help="Analyse stations, visées, cavités et walls de couples .xvi th2")
    p_inspect.add_argument("--data-dir", type=Path, default=Path(globalDat.DEFAULT_DATA), help=f"Dossier de source (défaut : {Colors.YELLOW}{globalDat.DEFAULT_DATA}{Colors.ENDC})")
    p_inspect.add_argument("--station-tolerance", type=float, default=0.02, help=f"Tolérance de reconnaissance des stations (unité xvi, défaut {Colors.YELLOW}0.02{Colors.ENDC})")

    p_visualize = sub.add_parser("visualize", help="Créer un graphique qui superpose .xvi, .th2 et prédictions éventuelles")
    p_visualize.add_argument("--xvi", type=Path, required=False, help="Dossier/fichier de recherche des couples .xvi .th2")
    p_visualize.add_argument("--th2", type=Path, default=None, help="Dossier/fichier de recherche des .th2")
    p_visualize.add_argument("--model", type=Path, default=None, help="Modèle optionnel pour afficher aussi les contours prédits")
    p_visualize.add_argument("--output", type=Path, default=None, help="Dossier d'enregistrement des graphiques")
    p_visualize.add_argument("--station-tolerance", type=float, default=0.02, help=f"Tolérance de reconnaissance des stations (unité xvi, défaut {Colors.YELLOW}0.02{Colors.ENDC})")
    p_visualize.add_argument("--wall-threshold", type=float, default=0.35, help=f"Tolérance de reconnaissance des walls (unité xvi, défaut {Colors.YELLOW}0.35{Colors.ENDC})")
    p_visualize.add_argument("--no-show", action="store_true", help="Enregistrer le graphique sans ouvrir la fenêtre")

    p_train = sub.add_parser("train", help="Entraîner le modèle géométrique (validation par cavité)")
    p_train.add_argument("--data-dir", type=Path, default=Path(globalDat.DEFAULT_DATA), help=f"Dossier de source (défaut : {Colors.YELLOW}{globalDat.DEFAULT_DATA}{Colors.ENDC})")
    p_train.add_argument("--model", type=Path, default=Path(globalDat.DEFAULT_MODEL), help=f"Fichier du modèle (défaut : {Colors.YELLOW}{globalDat.DEFAULT_MODEL}{Colors.ENDC})")
    p_train.add_argument("--epochs", type=int, default=200, help=f"Nombre maximal d'époques d'apprentissage (défaut : {Colors.YELLOW}200{Colors.ENDC})")
    p_train.add_argument("--lr", type=float, default=0.0015, help=f"Taux d'apprentissage initial utilisé par l'optimiseur AdamW (défaut : {Colors.YELLOW}0.0015{Colors.ENDC})")
    p_train.add_argument("--hidden", type=int, default=128, help=f"Nombre de neurones dans la couche cachée du réseau WallMLP (défaut : {Colors.YELLOW}128{Colors.ENDC})")
    p_train.add_argument(
        "--station-tolerance", type=float, default=0.02, help=f"Tolérance géométrique utilisée lors de la préparation du jeu de données (défaut : {Colors.YELLOW}0.02{Colors.ENDC})"
    )
    p_train.add_argument("--val-ratio", type=float, default=0.2, help=f"Proportion des cavités réservées à la validation (défaut : {Colors.YELLOW}0.2{Colors.ENDC})")

    p_info = sub.add_parser("info", help="Voir et enregistrer les d'informations d'un fichier modèle")
    p_info.add_argument("--model", type=Path, default=None, help="Modèle à afficher")

    p_gen = sub.add_parser("generate", help="Générer des lignes wall Th2 continues depuis un fichier XVI")
    p_gen.add_argument("--xvi", type=Path, required=False, help="Dossier/fichier de recherche des couples .xvi .th2")
    p_gen.add_argument("--model", type=Path, default=Path(globalDat.DEFAULT_MODEL), help=f"Fichier du modèle (défaut : {Colors.YELLOW}{globalDat.DEFAULT_MODEL}{Colors.ENDC})")
    p_gen.add_argument(
        "--output",
        type=Path,
        default=Path(globalDat.DEFAULT_OUTPUT),
        help=f"Dossier d'enregistrement des fichiers produits (défaut : {Colors.YELLOW}{globalDat.DEFAULT_OUTPUT}{Colors.ENDC})",
    )
    p_gen.add_argument(
        "--station-tolerance", type=float, default=0.02, help=f"Tolérance géométrique utilisée lors de la préparation du jeu de données (défaut : {Colors.YELLOW}0.02{Colors.ENDC})"
    )
    p_gen.add_argument("--wall-threshold", type=float, default=0.35, help=f"Tolérance de reconnaissance des walls (unité xvi, défaut {Colors.YELLOW}0.35{Colors.ENDC})")
    # p_gen.add_argument("--preview", type=Path, default=True, help="Chemin optionnel d'une image de contrôle")

    p_diag = sub.add_parser("diagnose", help="Tester un modèle et comparer les statistiques)")
    p_diag.add_argument("--xvi", type=Path, required=False, help="Dossier/fichier de recherche des couples .xvi .th2")
    p_diag.add_argument("--th2", type=Path, default=None, help="Dossier/fichier de recherche des .th2")
    p_diag.add_argument("--model", type=Path, default=None, help="Modèle à utiliser")
    p_diag.add_argument("--output", type=Path, default=None, help="Dossier d'enregistrement des graphiques")
    p_diag.add_argument(
        "--station-tolerance", type=float, default=0.02, help=f"Tolérance géométrique utilisée lors de la préparation du jeu de données (défaut : {Colors.YELLOW}0.02{Colors.ENDC})"
    )
    p_diag.add_argument("--wall-threshold", type=float, default=0.35, help=f"Tolérance de reconnaissance des walls (unité xvi, défaut {Colors.YELLOW}0.35{Colors.ENDC})")

    p_all = sub.add_parser("all", help="Tout le flux, analyser, entraîner, générer et diagnostiquer")
    p_all.add_argument("--data-dir", type=Path, default=Path(globalDat.DEFAULT_DATA), help=f"Dossier de source (défaut : {Colors.YELLOW}{globalDat.DEFAULT_DATA}{Colors.ENDC})")
    p_all.add_argument("--xvi", type=Path, required=False, help="Dossier/fichier de recherche des couples .xvi .th2")
    p_all.add_argument("--model", type=Path, default=Path(globalDat.DEFAULT_MODEL), help=f"Fichier du modèle (défaut : {Colors.YELLOW}{globalDat.DEFAULT_MODEL}{Colors.ENDC})")
    p_all.add_argument("--output", type=Path, default=Path(globalDat.DEFAULT_OUTPUT))
    p_all.add_argument("--epochs", type=int, default=200, help=f"Nombre maximal d'époques d'apprentissage (défaut : {Colors.YELLOW}200{Colors.ENDC})")
    p_all.add_argument(
        "--station-tolerance", type=float, default=0.02, help=f"Tolérance géométrique utilisée lors de la préparation du jeu de données (défaut : {Colors.YELLOW}0.02{Colors.ENDC})"
    )
    p_all.add_argument("--hidden", type=int, default=128, help=f"Nombre de neurones dans la couche cachée du réseau WallMLP (défaut : {Colors.YELLOW}128{Colors.ENDC})")
    p_all.add_argument("--wall-threshold", type=float, default=0.35, help=f"Tolérance de reconnaissance des walls (unité xvi, défaut {Colors.YELLOW}0.35{Colors.ENDC})")
    p_all.add_argument("--val-ratio", type=float, default=0.2, help=f"Proportion des cavités réservées à la validation (défaut : {Colors.YELLOW}0.2{Colors.ENDC})")
    p_all.add_argument("--lr", type=float, default=0.0015, help=f"Taux d'apprentissage initial utilisé par l'optimiseur AdamW (défaut : {Colors.YELLOW}0.0015{Colors.ENDC})")

    args = parser.parse_args()

    # #################################################################################################
    # # titre                                                                                         #
    # #################################################################################################
    for _opt, _attr in (
        ("--data-dir", "data_dir"),
        ("--xvi", "xvi"),
        ("--th2", "th2"),
        ("--input", "input"),
        ("--output", "output"),
        ("--model", "model"),
        ("--hidden", "hidden"),
        ("--station-tolerance", "station_tolerance"),
        ("--wall-threshold", "wall_threshold"),
        ("--min", "min"),
        ("--epochs", "epochs"),
        ("--lr", "lr"),
        ("--val-ratio", "val_ratio"),
    ):
        _val = getattr(args, _attr, None)
        if _val is not None and _val != "":
            commande += f"{_opt} {Colors.BOLD2}{_val}{Colors.BOLD} "

    # --- Flags booléens (pas de valeur, ajoutés seulement si True) ---
    for _opt, _attr in (("--no-show", "no_show"),):
        if getattr(args, _attr, False):
            commande += f"{_opt}{Colors.BOLD} "

    ligne = "═" * globalDat._LIGNE
    INNER = globalDat._LIGNE + 1
    mode_prefix = "║       Mode : "
    mode_content = f"{args.command} {commande}".rstrip()
    avail = INNER - len(mode_prefix) - 1
    chunks = wrap_ansi(mode_content, avail) or [""]
    mode_lines = [mode_prefix + chunks[0]]
    indent = " " * len(mode_prefix)

    for c in chunks[1:]:
        mode_lines.append(indent + c)

    mode_colored = [colorize_mode(l, i == 0, mode_prefix, indent) for i, l in enumerate(mode_lines)]

    # #################################################################################################
    # # titre                                                                                         #
    # #################################################################################################
    _titre = [
        f"{Colors.BOLD}╔{ligne}╗{Colors.BOLD2}",
        f"{Colors.BOLD}║ Construction automatique des contours d'habillage pour fichiers Th2 {Colors.BOLD2}Therion ",
        f"{Colors.BOLD}║       Script pyThWall.py par : {Colors.BOLD2}alexandre_pont@yahoo.fr  ",
        f"{Colors.BOLD}║       Version : {Colors.BOLD2}{globalDat.Version}  ",
        *mode_colored,
        # f"{Colors.BOLD}║       Dossier destination : {Colors.BOLD2}{safe_relpath(outputfolder)}  ",
        f"{Colors.BOLD}║       Date : {Colors.BOLD2}{maintenant.strftime('%Y-%m-%d %Hh%Mm%Ss')}  ",
        f"{Colors.BOLD}╚{ligne}╝{Colors.BOLD2}",
    ]

    log.info(_titre[0])
    for line in _titre[1:-1]:
        pad = INNER - visible_len(line) + len(line) - visible_len(line)  # ajustement ANSI  # noqa: F841
        missing = INNER - visible_len(line)
        if missing > 0:
            line = line + " " * missing

        log.info(line + f"{Colors.BOLD}║")

    log.info(_titre[-1])

    #################################################################################################
    # inspect                                                                                       #
    #################################################################################################
    if args.command == "inspect":
        inspect_data(args.data_dir, args.station_tolerance)

    #################################################################################################
    # scan                                                                                          #
    #################################################################################################
    elif args.command == "scan":
        if not args.input:  # Si aucun fichier n'est fourni en ligne de commande, ouvrir une fenêtre Tkinter pour sélectionner un fichier
            try:
                root = tk.Tk()
                root.withdraw()  # Cacher la fenêtre principale de Tkinter
                selected_folder = filedialog.askdirectory(title="Sélectionnez le dossier à scanner")

                if not selected_folder:
                    log.error("Aucun dossier sélectionné. Le programme va se terminer.")
                    sys.exit()

            except tk.TclError:
                log.error("Fenêtre de sélection Tkinter non disponible, donner le chemin du dossier en ligne de commande")
                sys.exit()

            recherche_data(selected_folder, args.output, args.min)

        else:
            recherche_data(args.input, args.output, args.min)

    #################################################################################################
    # visualize                                                                                     #
    #################################################################################################
    elif args.command == "visualize":
        if not args.xvi:
            try:
                root = tk.Tk()
                root.withdraw()  # Cacher la fenêtre principale de Tkinter
                input_file_name = filedialog.askdirectory(title="Sélectionnez le dossier ou annulez pour choisir un fichier")

                if not input_file_name:
                    input_file_name = filedialog.askopenfilename(title="Sélectionnez le fichier .xvi", filetypes=(("Fichiers XVI", "*.xvi"), ("Tous les fichiers", "*.*")))
                    if not input_file_name:
                        log.error("Aucune sélection effectuée. Le programme va se terminer.")
                        sys.exit()

            except tk.TclError:
                log.error("Fenêtre de sélection Tkinter non disponible, donner le nom du fichier ou dossier en ligne de commande")
                sys.exit()

            args.xvi = Path(os.path.join(os.getcwd(), input_file_name))

        if args.xvi.is_dir():
            # log.info(f"Dossier choisi : {Colors.ENDC}{safe_relpath(args.xvi)}")
            dossier_path = Path(args.xvi)
            fichiers_xvi = list(dossier_path.rglob("*.xvi"))
            if not fichiers_xvi:
                log.warning(f"Aucun fichier .xvi trouvé dans le dossier : {safe_relpath(dossier_path)}")
                return

            log.info(
                f"Dossier : {Colors.ENDC}{safe_relpath(args.xvi)}{Colors.INFO}, traitement de {Colors.ENDC}{len(fichiers_xvi)}{Colors.INFO} fichier(s) .xvi trouvé(s) dans le dossier."
            )

            with alive_bar(len(fichiers_xvi), title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20, enrich_print=False, bar="filling", spinner="arrows_in") as bar:
                for xvi_file in fichiers_xvi:
                    th2_file = xvi_file.with_suffix(".th2")
                    visualise(xvi_file, th2_file, True, args.station_tolerance, args.model, args.wall_threshold, xvi_file.parent)
                    bar()

        else:
            args.th2 = args.xvi.with_suffix(".th2")
            log.info(f"Fichier XVI choisi : {Colors.ENDC}{safe_relpath(args.th2)}")
            visualise(args.xvi, args.th2, args.no_show, args.station_tolerance, args.model, args.wall_threshold, args.output)

    #################################################################################################
    # train                                                                                         #
    #################################################################################################
    elif args.command == "train":
        train_model(
            data_dir=args.data_dir,
            model_path=args.model,
            epochs=args.epochs,
            learning_rate=args.lr,
            hidden=args.hidden,
            tolerance=args.station_tolerance,
            validation_ratio=args.val_ratio,
        )

    #################################################################################################
    # generate                                                                                      #
    #################################################################################################
    elif args.command == "generate":
        if not args.xvi:
            try:
                root = tk.Tk()
                root.withdraw()  # Cacher la fenêtre principale de Tkinter
                input_file_name = filedialog.askdirectory(title="Sélectionnez le dossier ou annulez pour choisir un fichier")

                if not input_file_name:
                    input_file_name = filedialog.askopenfilename(title="Sélectionnez le fichier .xvi", filetypes=(("Fichiers XVI", "*.xvi"), ("Tous les fichiers", "*.*")))
                    if not input_file_name:
                        log.error("Aucune sélection effectuée. Le programme va se terminer.")
                        sys.exit()

            except tk.TclError:
                log.error("Fenêtre de sélection Tkinter non disponible, donner le nom du fichier ou dossier en ligne de commande")
                sys.exit()

            args.xvi = Path(os.path.join(os.getcwd(), input_file_name))

        generate(args.xvi, args.station_tolerance, args.model, args.wall_threshold, args.output)

    #################################################################################################
    # all                                                                                           #
    #################################################################################################
    elif args.command == "all":
        if not args.xvi:
            try:
                root = tk.Tk()
                root.withdraw()  # Cacher la fenêtre principale de Tkinter
                input_file_name = filedialog.askdirectory(title="Sélectionnez le dossier ou annulez pour choisir un fichier")

                if not input_file_name:
                    input_file_name = filedialog.askopenfilename(title="Sélectionnez le fichier .xvi", filetypes=(("Fichiers XVI", "*.xvi"), ("Tous les fichiers", "*.*")))
                    if not input_file_name:
                        log.error("Aucune sélection effectuée. Le programme va se terminer.")
                        sys.exit()

            except tk.TclError:
                log.error("Fenêtre de sélection Tkinter non disponible, donner le nom du fichier ou dossier en ligne de commande")
                sys.exit()

            args.data_dir = Path(os.path.join(os.getcwd(), input_file_name))
            args.xvi = Path(os.path.join(os.getcwd(), input_file_name))

        log.info(f"{Colors.BLUE} 01 : Vérification des données d'entrée : {Colors.ENDC}{args.data_dir}")
        inspect_data(args.data_dir, args.station_tolerance)

        log.info(f"{Colors.BLUE}02 : Entraînement du modèle : {Colors.ENDC}{args.model}")
        train_model(
            data_dir=args.data_dir,
            model_path=args.model,
            epochs=args.epochs,
            learning_rate=args.lr,
            hidden=args.hidden,
            tolerance=args.station_tolerance,
            validation_ratio=args.val_ratio,
        )

        log.info(f"{Colors.BLUE}03 : Génération des fichiers th2 : {Colors.ENDC}{args.model}")
        generate(args.xvi, args.station_tolerance, args.model, args.wall_threshold, args.output)

        log.info(f"{Colors.BLUE}04 : Information du modèle : {Colors.ENDC}{args.model}")
        info_model(args.model)

        dossier_path = Path(args.xvi)
        fichiers_xvi = list(dossier_path.rglob("*.xvi"))

        log.info(
            f"05 : Diagnostique des fichiers produits : {Colors.ENDC}{safe_relpath(args.xvi)}{Colors.INFO},  contenant : {Colors.ENDC}{len(fichiers_xvi)}{Colors.INFO} fichier(s) .xvi trouvé(s)"
        )
        with alive_bar(len(fichiers_xvi), title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20, enrich_print=False, bar="filling", spinner="arrows_in") as bar:
            for xvi_file in fichiers_xvi:
                th2_ref = xvi_file.with_suffix(".th2")
                m_oracle, m_pred = diagnose_pipeline(
                    xvi_path=xvi_file, th2_path=th2_ref, model_path=args.model, tolerance=args.station_tolerance, wall_threshold=args.wall_threshold, output_dir=args.output
                )
                oracle_records.append((xvi_file.stem, m_oracle))
                pred_records.append((xvi_file.stem, m_pred))
                bar()

        global_stats = compute_global_diagnostic_stats(oracle_records, pred_records)
        print_diagnostic_summary(global_stats, args.model)
        md_diagnostic_summary(global_stats, args.model)

    #################################################################################################
    # info                                                                                          #
    #################################################################################################
    elif args.command == "info":
        if not args.model:  # Si aucun fichier n'est fourni en ligne de commande, ouvrir une fenêtre Tkinter pour sélectionner un fichier
            try:
                root = tk.Tk()
                root.withdraw()  # Cacher la fenêtre principale de Tkinter
                input_file_name = filedialog.askopenfilename(title="Sélectionnez le fichier modèle .pt", filetypes=(("Fichiers PT", "*.pt"), ("Tous les fichiers", "*.*")))
                if not input_file_name:
                    log.error("Aucune sélection effectuée. Le programme va se terminer.")
                    sys.exit()

            except tk.TclError:
                log.error("Fenêtre de sélection Tkinter non disponible, donner le nom du fichier ou dossier en ligne de commande")
                sys.exit()

            info_model(input_file_name)

        else:
            info_model(args.model)

    #################################################################################################
    # diagnose                                                                                          #
    #################################################################################################
    elif args.command == "diagnose":
        if not args.xvi:  # Si aucun fichier n'est fourni en ligne de commande, ouvrir une fenêtre Tkinter pour sélectionner un fichier
            try:
                root = tk.Tk()
                root.withdraw()  # Cacher la fenêtre principale de Tkinter
                input_file_name = filedialog.askdirectory(title="Sélectionnez le dossier ou annulez pour choisir un fichier")

                if not input_file_name:
                    input_file_name = filedialog.askopenfilename(title="Sélectionnez le fichier .xvi", filetypes=(("Fichiers XVI", "*.xvi"), ("Tous les fichiers", "*.*")))
                    if not input_file_name:
                        log.error("Aucune sélection effectuée. Le programme va se terminer.")
                        sys.exit()

            except tk.TclError:
                log.error("Fenêtre de sélection Tkinter non disponible, donner le nom du fichier ou dossier en ligne de commande")
                sys.exit()

            args.xvi = Path(os.path.join(os.getcwd(), input_file_name))

        if args.xvi.is_dir():
            # log.info(f"Dossier choisi : {Colors.ENDC}{safe_relpath(args.xvi)}")
            dossier_path = Path(args.xvi)
            fichiers_xvi = list(dossier_path.rglob("*.xvi"))
            if not fichiers_xvi:
                log.warning(f"Aucun fichier .xvi trouvé dans le dossier : {safe_relpath(dossier_path)}")
                return

            log.info(
                f"Diagnostique du dossier : {Colors.ENDC}{safe_relpath(args.xvi)}{Colors.INFO},  contenant : {Colors.ENDC}{len(fichiers_xvi)}{Colors.INFO} fichier(s) .xvi trouvé(s)"
            )

            with alive_bar(len(fichiers_xvi), title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20, enrich_print=False, bar="filling", spinner="arrows_in") as bar:
                for xvi_file in fichiers_xvi:
                    m_oracle, m_pred = diagnose_pipeline(
                        xvi_path=xvi_file, th2_path=args.th2, model_path=args.model, tolerance=args.station_tolerance, wall_threshold=args.wall_threshold, output_dir=args.output
                    )
                    oracle_records.append((xvi_file.stem, m_oracle))
                    pred_records.append((xvi_file.stem, m_pred))
                    bar()

            global_stats = compute_global_diagnostic_stats(oracle_records, pred_records)
            print_diagnostic_summary(global_stats, args.model)
            # md_diagnostic_summary(global_stats, args.model)

        else:
            diagnose_pipeline(
                xvi_path=args.xvi, th2_path=args.th2, model_path=args.model, tolerance=args.station_tolerance, wall_threshold=args.wall_threshold, output_dir=args.output
            )


###############################################################################################################################
if __name__ == "__main__":
    if os.name == "posix":
        os.system("clear")  # Linux, MacOS

    elif os.name == "nt":
        os.system("cls")  # Windows

    else:
        print("\n" * 100)

    startTime = datetime.now()  # noqa: DTZ005
    output_file_name_log = os.path.join(os.getcwd(), globalDat.log_file)
    log = setup_logger(output_file_name_log, globalDat.debug_log)

    main()

    log.info(f"Execution du script pyThWall.py terminée en {Colors.ENDC}{duree_formatee(startTime)}{Colors.INFO}")
