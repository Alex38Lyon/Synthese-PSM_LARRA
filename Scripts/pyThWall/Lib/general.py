"""
!#############################################################################################
!#                                                                                           #
!#                      general.py fonctions for  pyThWall.py                                #
!#                                                                                           #
!#############################################################################################

Alex 2026 12 17

"""

import logging
import os
import re
import sys
import textwrap
import unicodedata
from datetime import datetime
from pathlib import Path

import Lib.global_data as globalDat

log = logging.getLogger("Logger")

#################################################################################################
# Couleurs ANSI par niveau de log
#################################################################################################
COLOR_CODES = {
    logging.DEBUG: "\033[94m",  # Bleu
    logging.INFO: "\033[92m",  # Vert
    logging.WARNING: "\033[95m",  # MAGENTA
    logging.ERROR: "\033[91m",  # Rouge
    logging.CRITICAL: "\033[1;91m",  # Rouge vif
}
RESET = "\033[0m"


#################################################################################################
# Codes de couleur ANSI
class Colors:
    BLACK = "\033[90m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN = "\033[96m"
    WHITE = "\033[97m"

    ERROR = "\033[91m"
    WARNING = "\033[95m"
    HEADER = "\033[1;94m"
    DEBUG = "\033[94m"  # Bleu
    INFO = "\033[92m"  # Vert
    CRITICAL = ("\033[1;91m",)  # Rouge vif

    ENDC = "\033[0m"
    BOLD = "\033[95m\033[43m"  # '\033[1m'
    BOLD2 = "\033[97m\033[43m"
    UNDERLINE = "\033[4m"


#################################################################################################
# Coloration des messages d'aide d'arg                                                          #
#################################################################################################
def colored_help(parser):
    """
    Affiche l'aide colorée pour les arguments de la ligne de commande.

    Args:
        parser (argparse.ArgumentParser): Le parseur d'arguments.
    Returns:
        None

    """
    # Captures the help output
    help_text = parser.format_help()

    # Coloration des différentes parties
    colored_help_text = (
        help_text.replace("usage:", f"{Colors.ERROR}usage:{Colors.ENDC}")
        .replace("options:", f"{Colors.GREEN}options:{Colors.ENDC}")
        .replace("positional arguments:", f"{Colors.BLUE}positional arguments:{Colors.ENDC}")
        .replace("--help", f"{Colors.GREEN}--help{Colors.ENDC}")
        # .replace("elp:", f"{Colors.BLUE}elp{Colors.ENDC}")
    )

    # Imprimer le texte coloré
    print(colored_help_text)
    sys.exit(1)


#################################################################################################
# Mise au format des noms                                                                       #
#################################################################################################
def sanitize_filename(thName):
    """
    Cleans a string to make it compatible with filenames on Windows, Linux, and macOS.
    Replaces special and accented characters with compatible characters.
    Replaces parentheses with underscores and enforces proper casing.

    Args:
        thName (str): The filename to clean.

    Returns:
        str: The cleaned and compatible string.

    """
    # Unicode normalization to replace accented characters with their non-accented equivalents
    thName = unicodedata.normalize("NFKD", thName).encode("ASCII", "ignore").decode("ASCII")

    # Replace parentheses with underscores
    thName = thName.replace("(", "_").replace(")", "_")

    # Replace illegal characters with an underscore
    thName = re.sub(r'[<>:"/\\|?*\']', "_", thName)  # Illegal on Windows
    thName = re.sub(r"\s+", "_", thName)  # Spaces to underscores
    thName = re.sub(r"[^a-zA-Z0-9._-]", "_", thName)  # Keep only allowed chars

    # Convert to lowercase, then capitalize the first letter
    # thName = thName.lower().capitalize()
    # thName = thName.capitalize()

    # Suppression des underscores en début et fin
    thName = thName.strip("_")

    return thName or "default_filename"  # Avoid empty result


#################################################################################################
# Supprime les codes ANSI (pour l'écriture dans les fichiers)
#################################################################################################
def strip_ansi_codes(text):
    ansi_escape = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
    return ansi_escape.sub("", text)


#################################################################################################
# Formatter pour la console avec couleurs
#################################################################################################
class ConsoleFormatter(logging.Formatter):
    def format(self, record):
        color = COLOR_CODES.get(record.levelno, "")
        message = super().format(record)
        return f"{color}{message}{RESET}"


#################################################################################################
# Formatter pour le fichier avec "!!!" sur les erreurs
#################################################################################################
class FileFormatter(logging.Formatter):
    def format(self, record):
        clean_msg = strip_ansi_codes(record.getMessage())
        prefix = "!!! " if record.levelno >= logging.ERROR else ""
        record_copy = logging.LogRecord(
            name=record.name,
            level=record.levelno,
            pathname=record.pathname,
            lineno=record.lineno,
            msg=f"{prefix}{clean_msg}",
            args=(),
            exc_info=record.exc_info,
            func=record.funcName,
            sinfo=record.stack_info,
        )
        return super().format(record_copy)


#################################################################################################
# Fonction pour limiter la taille des logs
#################################################################################################
def clean_log_file(log_file, max_bytes=5 * 1024 * 1024, target_bytes=4 * 1024 * 1024):
    """
    Nettoie le fichier de log au démarrage.
    Conserve uniquement les messages les plus récents.
    """

    if not os.path.exists(log_file):
        return

    size = os.path.getsize(log_file)

    if size <= max_bytes:
        return

    with open(log_file, "rb") as f:
        f.seek(size - target_bytes)
        f.readline()  # Ignore la ligne éventuellement incomplète
        remaining = f.read()

    with open(log_file, "wb") as f:
        f.write(remaining)


#################################################################################################
# Fonction de configuration du logger
#################################################################################################
def setup_logger(logfile="app.log", debug_log=False):

    # Nettoyage uniquement au démarrage
    clean_log_file(logfile, max_bytes=6 * 1024 * 1024, target_bytes=3 * 1024 * 1024)

    logger = logging.getLogger("Logger")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    min_level = logging.DEBUG if debug_log else logging.INFO

    # Console stderr handler — affichage à l'écran avec couleurs
    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(min_level)
    stderr_formatter = ConsoleFormatter("%(levelname)s: %(message)s")
    stderr_handler.setFormatter(stderr_formatter)
    logger.addHandler(stderr_handler)

    # File handler — fichier de log
    file_handler = logging.FileHandler(logfile, encoding="utf-8")
    file_handler.setLevel(min_level)
    file_formatter = FileFormatter("[%(asctime)s] %(levelname)s | %(message)s")
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    return logger


#################################################################################################
# fonction pour réduire l'affichage des chemins long                                            #
#################################################################################################
def safe_relpath(path, base_dir=None, max_depth=3, max_name_len=50, prefix="~"):
    """
    Retourne un chemin lisible et sûr pour affichage (logs / UI).

    - Compatible Windows / Linux / macOS
    - Tronque la profondeur du chemin
    - Tronque le nom de fichier si trop long
    - Ne lève jamais d'exception
    """

    try:
        path = Path(path).expanduser().resolve()

    except Exception:  # noqa: BLE001
        return str(path)

    try:
        base = Path(base_dir).expanduser().resolve() if base_dir else Path.cwd().resolve()

    except Exception:  # noqa: BLE001
        base = None

    name = path.name or str(path)
    if len(name) > max_name_len:
        stem = path.stem[: max(1, max_name_len - 6)]
        name = f"{stem}...{path.suffix}"

    try:
        if base:
            rel = path.relative_to(base)
            parts = list(rel.parts)

        else:
            raise ValueError

    except Exception:  # noqa: BLE001
        parts = list(path.parts)

    if not parts:
        parts = ["."]

    if isinstance(max_depth, int) and max_depth > 0 and len(parts) > max_depth:
        parts = parts[-max_depth:]
        parts.insert(0, prefix)

    if parts and parts[-1] not in (".", os.sep):
        parts[-1] = name

    try:
        return os.path.join(*parts)

    except Exception:  # noqa: BLE001
        return name


#################################################################################################
# fonction gérer les messages d'erreur                                                          #
#################################################################################################
def messageErreur(messageErreur):

    globalDat.message_error_list.append(messageErreur)
    log.error(messageErreur)
    globalDat.error_count += 1


#####################################################################################################################################
#              Valeur numérique                                                                                                           #
#####################################################################################################################################
def valeur_numerique(valeur):
    """Convertit une valeur en nombre, ou renvoie None si elle est invalide."""

    if valeur is None:
        return None

    valeur = str(valeur).strip().replace(" ", "").replace(",", ".")

    if not valeur or valeur == "-":
        return None

    try:
        return float(valeur)

    except ValueError:
        return None


#####################################################################################################################################
#              Clé de tri                                                                                                           #
#####################################################################################################################################
def cle_tri(element):
    valeur = element[3]

    if valeur is None:
        return float("-inf")

    valeur = str(valeur).strip()

    if not valeur or valeur == "-":
        return float("-inf")

    try:
        return float(valeur)

    except ValueError:
        globalDat.warning_count += 1
        log.warning(f"Valeur non numérique pour le tri : {Colors.ENDC}{valeur}{Colors.WARNING} (élément={Colors.ENDC}{element}{Colors.WARNING})")
        return float("-inf")


#####################################################################################################################################
#         Nombres au format 'french'                                                                                                #
#####################################################################################################################################
def format_french_number(value):
    """Formate un nombre en style français ou retourne la valeur si ce n'est pas un nombre"""

    try:
        # Essayer de convertir en float si ce n'est pas déjà un nombre
        if not isinstance(value, (int, float)):
            # Si c'est une chaîne qui ressemble à un nombre, on la convertit
            if isinstance(value, str):
                # Nettoyer la chaîne (enlever espaces, virgules, etc.)
                cleaned = value.replace(" ", "").replace(",", ".")
                if cleaned.replace("-", "").replace(".", "").isdigit():
                    value = float(cleaned)

                else:
                    return value

            else:
                return value

        # Formatage du nombre
        if isinstance(value, float) and (value != value or abs(value) == float("inf")):  # noqa: PLR0124
            return value  # NaN ou infini

        sign = "-" if value < 0 else ""
        val_abs = abs(value)
        formatted = f"{val_abs:,.2f}".replace(",", " ").replace(".", ",")

        return f"{sign}{formatted}"

    except (ValueError, TypeError, AttributeError):
        # Retourner la valeur originale en cas d'erreur
        return value


#####################################################################################################################################
#         Durée formatée pour l'affichage                                                                                           #
#####################################################################################################################################
def duree_formatee(start: datetime):
    duree = datetime.now() - start  # noqa: DTZ005
    jours = duree.days
    heures, secondes = divmod(duree.seconds, 3600)  # 3600 secondes dans une heure
    minutes, secondes = divmod(secondes, 60)  # 60 secondes dans une minute

    if jours > 0:
        return f"{jours:02d}{Colors.ENDC}(j){Colors.ENDC}{heures:02d}{Colors.ENDC}(h){Colors.ENDC}{minutes:02d}{Colors.ENDC}(m){Colors.ENDC}{secondes:02d}{Colors.ENDC}(s)"

    elif duree.seconds > 3600:
        return f"{heures:02d}{Colors.ENDC}(h){Colors.ENDC}{minutes:02d}{Colors.ENDC}(m){Colors.ENDC}{secondes:02d}{Colors.ENDC}(s)"

    elif duree.seconds > 60:
        return f"{minutes:02d}{Colors.ENDC}(m){Colors.ENDC}{secondes:02d}{Colors.ENDC}(s)"

    else:
        return f"{secondes:02d}{Colors.ENDC}(s)"


#####################################################################################################################################
#         Longueur visible d'une chaîne (sans codes ANSI)                                                                           #
#####################################################################################################################################
def visible_len(s: str) -> int:
    return len(globalDat.ANSI_RE.sub("", s))


#####################################################################################################################################
#         wrap_ansi                                                                                                                 #
#####################################################################################################################################
def wrap_ansi(text: str, width: int) -> list[str]:
    """Découpe `text` en lignes de largeur visible <= `width`,
    sans casser les codes ANSI, et réapplique le style à chaque ligne."""

    plain = globalDat.ANSI_RE.sub("", text)
    chunks = textwrap.wrap(plain, width=width, break_long_words=False, break_on_hyphens=False)

    return chunks


#####################################################################################################################################
#         on reconstruit : préfixe en BOLD, contenu en BOLD2                                                                        #
#####################################################################################################################################
def colorize_mode(line: str, first: bool, mode_prefix, indent) -> str:
    """on reconstruit : préfixe en BOLD, contenu en BOLD2"""
    if first:
        return f"{Colors.BOLD}{mode_prefix}{Colors.BOLD2}{line[len(mode_prefix) :]}{Colors.BOLD}"

    return f"{Colors.BOLD}║{indent}{Colors.BOLD2}{line[len(indent) :]}{Colors.BOLD}"
