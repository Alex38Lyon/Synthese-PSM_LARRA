"""
!#############################################################################################!
!#                                                        	                                 #!
!#                            global_data.py pour pyThWall.py                                #!
!#                                                        	                                 #!
!#############################################################################################!
"""

import re

Version = "2026.12.21"

log_file = "pyThWall_log.log"
debug_log = False
error_count = 0
_LIGNE = 126

DEFAULT_DATA = "Temp_wall/donnees"
DEFAULT_MODEL = "models/wall.pt"
DEFAULT_OUTPUT = "Temp_wall/outputs"
FLOAT = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
NUMBER_RE = re.compile(FLOAT)
COORD_LINE_RE = re.compile(rf"^\s*{FLOAT}(?:\s+{FLOAT})+\s*(?:#.*)?$")
XVI_SHOTS_START_RE = re.compile(r"set\s+XVIshots\s*\{", re.IGNORECASE)
XVI_STATIONS_START_RE = re.compile(r"set\s+XVIstations\s*\{", re.IGNORECASE)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
FILTRE_NOMS = {"coupe", "extended", "elevation"}
POLYLINE_METRIC_KEYS = ("n_contours_ref", "n_contours_gen", "len_ref", "len_gen", "precision_med", "precision_p95", "recall_med", "recall_p95", "chamfer", "coverage_ratio")

GENERIC_PREFIXES = {
    "cavite",
    "cavity",
    "grotte",
    "aven",
    "scialet",
    "trou",
    "gouffre",
    "cave",
    "reseau",
    "network",
    "survey",
    "scrap",
    "plan",
    "test",
    "exemple",
    "sample",
    "data",
    "fichier",
    "lev",
    "topo",
}

FEATURE_NAMES = [
    "log_longueur_splay",
    "log_ratio_len_station",
    "rang_longueur_station",
    "log_ratio_len_global",
    "degre_station_ss",
    "nb_splays_station",
    "log_len_moy_ss",
    "log_len_max_ss",
    "align_max_abs_ss",
    "align_min_abs_ss",
    "align_max_signed_ss",
    "perp_moy_ss",
    "angle_coude_ss",
    "align_bissectrice_ss",
    "dist_norm_graphe_ss",
    "dtheta_prev",
    "dtheta_next",
    "log_ratio_prev",
    "log_ratio_next",
    "log_corde_prev",
    "log_corde_next",
    "tangente_locale_par",
    "tangente_locale_perp",
    "concavite_radiale_locale",
    "log_dist_plus_proche_splay",
    "log_dist_splay_autre_station",
    "ratio_dist_propre_vs_autre_station",
    "densite_locale_splays",
]
