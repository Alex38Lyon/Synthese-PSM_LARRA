#!/usr/bin/env python3

"""
MARKDOWN TO PDF
===============

Conversion de fichiers Markdown (style GitHub) vers PDF.

Architecture :
    markdown-it-py : Markdown vers HTML
    mdit-py-plugins : Extensions Markdown
    Pygments : Coloration syntaxique
    Playwright : Automatisation du navigateur
    Chromium : Rendu HTML et génération PDF

Fonctionnalités :
    - Titres et paragraphes Markdown
    - Gras, italique, texte barre
    - Tableaux
    - Listes et listes de tâches
    - Citations
    - Liens automatiques
    - HTML intégré
    - Images PNG, JPG, GIF, SVG, WebP
    - Images locales avec chemins relatifs
    - Images distantes
    - Coloration syntaxique
    - Pagination
    - En-têtes et pieds de page personnalisables
    - CSS personnalisé
    - Conversion individuelle ou par lot

Installation :
    pip install markdown-it-py mdit-py-plugins
    pip install linkify-it-py pygments playwright
    playwright install chromium

Python minimum recommandé : 3.10

Utilisation :
    python markdown_to_pdf.py README.md
    python markdown_to_pdf.py README.md -o README.pdf
    python markdown_to_pdf.py README.md --title "Documentation"
    python markdown_to_pdf.py ./documentation --recursive

Intégration :
    from markdown_to_pdf import convert_file
    convert_file("README.md", "README.pdf")
"""

import argparse
import logging
import re
import sys
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from markdown_it import MarkdownIt
from mdit_py_plugins.tasklists import tasklists_plugin

# from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name

import Lib.global_data as globalDat
from Lib.general_fonctions import Colors, safe_relpath

log = logging.getLogger("Logger")


# ============================================================
# CSS PAR DEFAUT
# ============================================================
def get_default_css(page_size=globalDat.PAGE_SIZE, font_family=globalDat.FONT):
    """
    Retourne le CSS de mise en page.

    page_size :
        A4, A3, A5, Letter, Legal...

    font_family :
        Police principale du document.

    Le réglage des marges est effectué par Chromium
    au moment de la génération du PDF.
    """

    css = f"""
    @page {{
        size: {page_size};
    }}

    * {{
        box-sizing: border-box;
    }}

    body {{
        font-family: {font_family};
        font-size: 10pt;
        line-height: 1.55;
        color: #24292f;
        overflow-wrap: break-word;
        margin: 0;
    }}

    /* ------------------------------------------
       TITRES
    ------------------------------------------ */

    h1, h2, h3, h4, h5, h6 {{
        color: #1f2328;
        font-weight: 600;
        line-height: 1.25;
        break-after: avoid;
    }}

    h1 {{
        font-size: 25pt;
        border-bottom: 1px solid #d1d9e0;
        padding-bottom: 8px;
    }}

    h2 {{
        font-size: 19pt;
        border-bottom: 1px solid #d1d9e0;
        padding-bottom: 6px;
        margin-top: 25px;
    }}

    h3 {{ font-size: 15pt; }}
    h4 {{ font-size: 12pt; }}
    h5 {{ font-size: 11pt; }}
    h6 {{ font-size: 10pt; }}

    /* ------------------------------------------
       PARAGRAPHES
    ------------------------------------------ */

    p {{
        margin: 0 0 12px 0;
    }}

    /* ------------------------------------------
       IMAGES
    ------------------------------------------ */

    img {{
        max-width: 100%;
        height: auto;
        object-fit: contain;
    }}

    figure {{
        text-align: center;
        margin: 16px 0;
        break-inside: avoid;
    }}

    /* Images GitHub avec alignement HTML */

    p[align="center"],
    div[align="center"] {{
        text-align: center;
    }}

    p[align="right"],
    div[align="right"] {{
        text-align: right;
    }}

    p[align="left"],
    div[align="left"] {{
        text-align: left;
    }}

    /* ------------------------------------------
       LIENS
    ------------------------------------------ */

    a {{
        color: #0969da;
        text-decoration: none;
        overflow-wrap: anywhere;
    }}

    /* ------------------------------------------
       TABLEAUX
    ------------------------------------------ */

    table {{
        border-collapse: collapse;
        width: 100%;
        margin: 15px 0;
        font-size: 9pt;
        break-inside: auto;
    }}

    thead {{
        display: table-header-group;
    }}

    tr {{
        break-inside: avoid;
    }}

    th, td {{
        border: 1px solid #d1d9e0;
        padding: 7px 9px;
        text-align: left;
        vertical-align: top;
    }}

    th {{
        background-color: #f6f8fa;
        font-weight: 600;
    }}

    tr:nth-child(even) {{
        background-color: #f6f8fa;
    }}

    /* Alignement des colonnes Markdown */

    th[style*="text-align:center"],
    td[style*="text-align:center"] {{
        text-align: center;
    }}

    th[style*="text-align:right"],
    td[style*="text-align:right"] {{
        text-align: right;
    }}

    /* ------------------------------------------
       CODE
    ------------------------------------------ */

    pre {{
        white-space: pre-wrap;
        overflow-wrap: anywhere;
        word-break: normal;
        padding: 12px;
        border-radius: 5px;
        background-color: #f6f8fa;
        font-size: 8pt;
        line-height: 1.4;
        break-inside: avoid;
    }}

    pre code {{
        font-family: Consolas, "Courier New", monospace;
        background: transparent;
        padding: 0;
    }}

    code {{
        font-family: Consolas, "Courier New", monospace;
        background-color: #eff1f3;
        padding: 2px 4px;
        border-radius: 3px;
        font-size: 0.9em;
    }}

    /* ------------------------------------------
       COLORATION PYGMENTS
    ------------------------------------------ */

    .highlight {{
        background-color: #f6f8fa;
        border-radius: 5px;
        padding: 12px;
        overflow-wrap: anywhere;
    }}

    .highlight pre {{
        padding: 0;
        margin: 0;
        background: transparent;
    }}

    .highlight code {{
        background: transparent;
        padding: 0;
    }}

    /* ------------------------------------------
       CITATIONS
    ------------------------------------------ */

    blockquote {{
        border-left: 4px solid #d1d9e0;
        color: #59636e;
        margin: 12px 0;
        padding: 4px 15px;
        background-color: #f6f8fa;
    }}

    /* ------------------------------------------
       LISTES
    ------------------------------------------ */

    ul, ol {{
        padding-left: 25px;
    }}

    li {{
        margin-bottom: 4px;
    }}

    /* ------------------------------------------
       LISTES DE TACHES
    ------------------------------------------ */

    .task-list-item {{
        list-style-type: none;
    }}

    .task-list-item input {{
        margin-right: 6px;
    }}

    input[type="checkbox"] {{
        margin-right: 6px;
    }}

    /* ------------------------------------------
       SEPARATEURS
    ------------------------------------------ */

    hr {{
        border: none;
        border-top: 1px solid #d1d9e0;
        margin: 20px 0;
    }}

    /* ------------------------------------------
       ELEMENTS A NE PAS COUPER
    ------------------------------------------ */

    img, figure {{
        break-inside: avoid;
    }}

    /* ------------------------------------------
       ELEMENTS HTML
    ------------------------------------------ */

    details {{
        margin: 10px 0;
        padding: 8px;
        border: 1px solid #d1d9e0;
        border-radius: 5px;
    }}

    summary {{
        font-weight: bold;
        cursor: pointer;
    }}

    """

    # CSS de coloration syntaxique Pygments
    formatter = HtmlFormatter(style="friendly")
    css += formatter.get_style_defs(".highlight")

    return css


# ============================================================
# COLORATION SYNTAXIQUE
# ============================================================
def syntax_highlighter(code, language, attrs=""):
    """
    Coloration syntaxique des blocs de code.

    Compatible avec le callback highlight de markdown-it-py.

    Paramètres :
        code     : Code source
        language : Langage du code
        attrs    : Attributs supplémentaires

    Retour :
        HTML avec coloration syntaxique.
    """

    try:
        lexer = get_lexer_by_name(language or "text")

    except Exception:  # noqa: BLE001
        lexer = TextLexer()

    formatter = HtmlFormatter(style="friendly", nowrap=True)
    highlighted = highlight(code, lexer, formatter)

    return '<pre class="highlight"><code>' + highlighted + "</code></pre>"


# ============================================================
# INITIALISATION DU PARSEUR MARKDOWN
# ============================================================
def create_markdown_parser():
    """
    Initialise le moteur Markdown.

    Extensions :
        - Tableaux
        - Texte barré
        - HTML intégré
        - Liens automatiques
        - Listes de tâches

    Le moteur utilise les règles Markdown standard
    de markdown-it-py avec ses extensions usuelles.
    """

    md = MarkdownIt("default", {"html": True, "linkify": True, "typographer": False, "breaks": False, "highlight": syntax_highlighter})

    # Listes de tâches GitHub
    md.use(tasklists_plugin, enabled=True)

    return md


# ============================================================
# MARKDOWN VERS HTML
# ============================================================
def markdown_to_html(markdown_text, base_dir=None, title="Documentation"):
    """
    Convertit du texte Markdown en document HTML.

    Paramètres :
        markdown_text : Contenu Markdown
        base_dir      : Répertoire des ressources
        title         : Titre HTML

    Retour :
        Document HTML complet.
    """

    if base_dir is None:
        base_dir = Path.cwd()

    base_dir = Path(base_dir).resolve()

    # Création du parseur
    md = create_markdown_parser()

    # Conversion Markdown vers HTML
    content_html = md.render(markdown_text)

    # URL de base des ressources locales
    base_url = base_dir.as_uri() + "/"

    html = f"""<!DOCTYPE html>
<html lang="fr">

<head>
    <meta charset="UTF-8">

    <meta name="viewport"
          content="width=device-width, initial-scale=1">

    <base href="{escape(base_url, quote=True)}">

    <title>{escape(str(title))}</title>
</head>

<body>

{content_html}

</body>
</html>
"""

    return html


# ============================================================
# INJECTION DE LA BALISE BASE
# ============================================================
def ensure_base_url(html_content, base_dir):
    """
    Ajoute une balise HTML base pour résoudre les ressources
    relatives à partir du répertoire source.

    Ne duplique pas une balise base déjà présente.
    """

    base_url = Path(base_dir).resolve().as_uri() + "/"

    if re.search(r"<base\b", html_content, flags=re.IGNORECASE):
        return html_content

    base_tag = '<base href="' + escape(base_url, quote=True) + '">'

    head_match = re.search(r"<head(?:\s[^>]*)?>", html_content, flags=re.IGNORECASE)

    if head_match:
        position = head_match.end()

        return html_content[:position] + base_tag + html_content[position:]

    return "<!DOCTYPE html><html><head>" + base_tag + "</head><body>" + html_content + "</body></html>"


# ============================================================
# ATTENTE DU CHARGEMENT DES IMAGES
# ============================================================
def wait_for_images(page, timeout=15000):
    """
    Attend le chargement des images du document.

    Les images manquantes ne bloquent pas définitivement
    la génération du PDF.

    Retour :
        Liste des images non chargées.
    """

    try:
        page.evaluate(
            """
            async (timeout) => {

                const images = Array.from(
                    document.images
                );

                await Promise.all(
                    images.map(img => {

                        if (img.complete) {
                            return Promise.resolve();
                        }

                        return Promise.race([

                            new Promise(resolve => {

                                img.addEventListener(
                                    'load',
                                    resolve,
                                    { once: true }
                                );

                                img.addEventListener(
                                    'error',
                                    resolve,
                                    { once: true }
                                );

                            }),

                            new Promise(resolve =>
                                setTimeout(resolve, timeout)
                            )

                        ]);

                    })
                );

            }
            """,
            timeout,
        )

    except Exception:  # noqa: BLE001
        globalDat.warning_count += 1
        log.warning("Impossible de vérifier toutes les images.")

    images = page.evaluate(
        """
        () => Array.from(document.images).map(img => ({
            src: img.src,
            loaded: img.complete && img.naturalWidth > 0
        }))
        """
    )

    missing = [img["src"] for img in images if not img["loaded"]]

    for src in missing:
        globalDat.warning_count += 1
        log.warning(f"Image non chargée : {Colors.ENDC}{src}")

    return missing


# ============================================================
# HTML VERS PDF AVEC CHROMIUM
# ============================================================
def html_to_pdf(
    html_content,
    output_pdf,
    base_dir=None,
    css=None,
    page_size=globalDat.PAGE_SIZE,
    margin=globalDat.MARGIN,
    page_numbers=True,
    font_family=globalDat.FONT,
    timeout=globalDat.TIMEOUT,
):
    """
    Convertit un document HTML en PDF avec Chromium.

    Paramètres :
        html_content : Document HTML
        output_pdf   : Fichier PDF de destination
        base_dir     : Répertoire des ressources locales
        css          : CSS personnalisé
        page_size    : Format de page
        margin       : Marges du document
        page_numbers : Numérotation des pages
        font_family  : Police principale
        timeout      : Délai maximal de chargement en ms

    Retour :
        Path : Chemin du PDF créé.
    """

    output_pdf = Path(output_pdf).resolve()
    output_pdf.parent.mkdir(parents=True, exist_ok=True)

    if base_dir is None:
        base_dir = Path.cwd()

    base_dir = Path(base_dir).resolve()

    if not base_dir.is_dir():
        raise NotADirectoryError(base_dir)

    # CSS par défaut
    if css is None:
        css = get_default_css(page_size=page_size, font_family=font_family)

    # Injection de l'URL de base
    html_content = ensure_base_url(html_content, base_dir)

    log.debug(f"Écriture du fichier : {Colors.ENDC}{safe_relpath(output_pdf)}")
    log.debug(f"Répertoire des ressources : {Colors.ENDC}{base_dir}")
    log.debug(f"Taille HTML : {Colors.ENDC}{len(html_content)}{Colors.DEBUG} caractères")
    temporary_html = None

    try:
        # Le fichier temporaire est créé dans le dossier
        # source afin de faciliter l'accès aux images locales.
        with NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".html", prefix="_markdown_pdf_", dir=base_dir, delete=False) as temp:
            temp.write(html_content)

            temporary_html = Path(temp.name)

        log.debug("Initialisation de Chromium...")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)

            try:
                page = browser.new_page(viewport={"width": 1200, "height": 1600}, device_scale_factor=1)

                # Mode impression
                page.emulate_media(media="print")

                # Chargement HTML
                log.debug("Chargement du document HTML...")
                page.goto(temporary_html.as_uri(), wait_until="load", timeout=timeout)
                # Injection du CSS
                log.debug("Application du CSS...")
                page.add_style_tag(content=css)

                # Attente des polices
                try:
                    page.evaluate("document.fonts.ready")

                except Exception:  # noqa: BLE001
                    globalDat.warning_count += 1
                    log.warning("Chargement des polices incomplet.")

                # Attente des images
                log.debug("Chargement des images...")

                wait_for_images(page)

                # Génération PDF
                log.debug("Génération du PDF...")

                page.pdf(
                    path=str(output_pdf),
                    format=page_size,
                    print_background=True,
                    prefer_css_page_size=True,
                    display_header_footer=page_numbers,
                    header_template="<div></div>",
                    footer_template="""
                        <div style="
                            width: 100%;
                            text-align: right;
                            font-family: Arial, sans-serif;
                            font-size: 8px;
                            color: #6e7781;
                            padding-right: 10mm;
                        ">
                            Page
                            <span class="pageNumber"></span>
                            /
                            <span class="totalPages"></span>
                        </div>
                    """,
                    margin={"top": margin, "bottom": margin, "left": margin, "right": margin},
                )

                log.debug("Génération terminée.")

            finally:
                browser.close()

        # Vérification du PDF
        if not output_pdf.exists():
            raise RuntimeError(f"PDF non créé : {Colors.ENDC}{output_pdf}")

        size = output_pdf.stat().st_size

        if size == 0:
            raise RuntimeError("Le fichier PDF est vide.")

        log.info(f"PDF créé avec succès : {Colors.ENDC}{safe_relpath(output_pdf)}{Colors.INFO} ({Colors.ENDC}{size}{Colors.INFO} octets)")

        return output_pdf

    except Exception:
        log.exception("Erreur pendant la génération du PDF.")

        raise

    finally:
        # Nettoyage du fichier temporaire
        if temporary_html is not None:
            try:
                temporary_html.unlink(missing_ok=True)

            except OSError:
                globalDat.warning_count += 1
                log.warning(f"Impossible de supprimer le fichier temporaire : {Colors.ENDC}{temporary_html}")


# ============================================================
# CONVERSION D'UN FICHIER MARKDOWN
# ============================================================
def convert_file(
    markdown_file,
    output_pdf=None,
    title=None,
    css=None,
    page_size=globalDat.PAGE_SIZE,
    margin=globalDat.MARGIN,
    page_numbers=True,
    font_family=globalDat.FONT,
    timeout=globalDat.TIMEOUT,
):
    """
    Convertit un fichier Markdown en PDF.

    Paramètres :
        markdown_file : Fichier Markdown source
        output_pdf    : PDF de destination
        title         : Titre du document
        css           : CSS personnalisé
        page_size     : Format de page
        margin        : Marges
        page_numbers  : Numérotation des pages
        font_family   : Police principale
        timeout       : Délai de chargement

    Retour :
        Path : PDF généré.
    """

    markdown_file = Path(markdown_file).resolve()
    if not markdown_file.is_file():
        raise FileNotFoundError(f"Fichier Markdown introuvable : {Colors.ENDC}{markdown_file}")

    if output_pdf is None:
        output_pdf = markdown_file.with_suffix(".pdf")

    if title is None:
        title = markdown_file.stem

    log.debug(f"Lecture fichier markdown : {Colors.ENDC}{safe_relpath(markdown_file)}")

    # Lecture du Markdown
    markdown_text = markdown_file.read_text(encoding="utf-8-sig")

    # Conversion Markdown -> HTML
    html_content = markdown_to_html(markdown_text=markdown_text, base_dir=markdown_file.parent, title=title)

    # Conversion HTML -> PDF
    return html_to_pdf(
        html_content=html_content,
        output_pdf=output_pdf,
        base_dir=markdown_file.parent,
        css=css,
        page_size=page_size,
        margin=margin,
        page_numbers=page_numbers,
        font_family=font_family,
        timeout=timeout,
    )


# ============================================================
# CONVERSION D'UN REPERTOIRE
# ============================================================
def convert_directory(directory, pattern="*.md", recursive=False, overwrite=True, **kwargs):
    """
    Convertit plusieurs fichiers Markdown.

    Paramètres :
        directory : Répertoire source
        pattern   : Filtre des fichiers
        recursive : Inclure les sous-répertoires
        overwrite : Remplacer les PDF existants
        kwargs    : Paramètres de convert_file()

    Retour :
        list : Liste des PDF générés.
    """

    directory = Path(directory).resolve()

    if not directory.is_dir():
        raise NotADirectoryError(directory)

    if recursive:
        files = sorted(directory.rglob(pattern))
    else:
        files = sorted(directory.glob(pattern))

    generated = []

    for md_file in files:
        # Exclusion des répertoires cachés
        if any(part.startswith(".") for part in md_file.relative_to(directory).parts):
            continue

        pdf_file = md_file.with_suffix(".pdf")

        if pdf_file.exists() and not overwrite:
            log.info("PDF déjà présent : %s", pdf_file)

            continue

        try:
            result = convert_file(markdown_file=md_file, output_pdf=pdf_file, **kwargs)

            generated.append(result)

        except Exception:
            log.exception("Erreur de conversion : %s", md_file)

    return generated


# ============================================================
# INTERFACE EN LIGNE DE COMMANDE
# ============================================================
def main():
    parser = argparse.ArgumentParser(description=("Conversion Markdown GitHub vers PDF avec Chromium"))
    parser.add_argument("input", help="Fichier Markdown ou répertoire")
    parser.add_argument("-o", "--output", help="Fichier PDF de destination")
    parser.add_argument("--title", help="Titre du document")
    parser.add_argument("--page-size", default=globalDat.PAGE_SIZE, help="Format de page : A4, A3, A5, Letter...")
    parser.add_argument("--margin", default=globalDat.MARGIN, help="Marges du document : 20mm, 15mm...")
    parser.add_argument("--no-page-numbers", action="store_true", help="Désactiver les numéros de page")
    parser.add_argument("--recursive", action="store_true", help="Inclure les sous-répertoires")
    parser.add_argument("--no-overwrite", action="store_true", help="Ne pas remplacer les PDF existants")
    parser.add_argument("--verbose", action="store_true", help="Activer les informations détaillées")
    args = parser.parse_args()

    # Configuration des logs
    logging.basicConfig(level=(logging.DEBUG if args.verbose else logging.INFO), format="%(levelname)s : %(message)s")
    source = Path(args.input)
    options = {"page_size": args.page_size, "margin": args.margin, "page_numbers": not args.no_page_numbers}

    try:
        if source.is_file():
            result = convert_file(markdown_file=source, output_pdf=args.output, title=args.title, **options)
            print(f"\nPDF créé : {result}")

        elif source.is_dir():
            if args.output:
                parser.error("-o est réservé à la conversion d'un fichier individuel.")

            results = convert_directory(directory=source, recursive=args.recursive, overwrite=not args.no_overwrite, **options)

            print(f"\nPDF générés : {len(results)}")
            for result in results:
                print(f"  {result}")

        else:
            parser.error(f"Source introuvable : {source}")

    except Exception:
        log.exception("La conversion a échoué.")
        sys.exit(1)


# ============================================================
# POINT D'ENTREE
# ============================================================
if __name__ == "__main__":
    main()
