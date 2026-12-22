"""
!#############################################################################################
!#                                                                                           #
!#                      debug.py fonctions for  pyThWall.py                                  #
!#                                                                                           #
!#############################################################################################

Alex 2026 12 17

"""

import matplotlib.pyplot as plt

from Lib.generate import *


###############################################################################################################################
def plot_xvi_data_old(
    data: XVIData,
    title: str = "Visualisation des données XVI",
    show_station_names: bool = True,
    show_station_indices: bool = False,
    show_shot_indices: bool = False,
    station_size: int = 20,
    wall_color: str = "tab:blue",
    station_color: str = "red",
    figsize: tuple = (14, 10),
    grid: bool = True,
    equal_aspect: bool = True,
    save_path: str | None = None,
) -> None:
    """
    Visualise les stations et les visées d'un objet XVIData.

    Les visées sont représentées en fonction de leurs extrémités :
      - station-station : trait vert ;
      - station-paroi   : trait bleu ;
      - autres          : trait gris.

    Parameters
    ----------
    data : XVIData
        Données XVI à visualiser.
    title : str
        Titre du graphique.
    show_station_names : bool
        Affiche le nom des stations.
    show_station_indices : bool
        Affiche l'indice des stations.
    show_shot_indices : bool
        Affiche l'indice des visées.
    station_size : int
        Taille des marqueurs des stations.
    wall_color : str
        Couleur des visées station-paroi.
    station_color : str
        Couleur des stations.
    figsize : tuple
        Dimensions de la figure.
    grid : bool
        Affiche la grille.
    equal_aspect : bool
        Respecte les proportions géométriques.
    save_path : str | None
        Chemin facultatif pour enregistrer le graphique.
    """

    if not isinstance(data, XVIData):
        raise TypeError("data doit être une instance de XVIData")

    fig, ax = plt.subplots(figsize=figsize)  # noqa: RUF059

    # ------------------------------------------------------------------
    # Préparation des stations
    # ------------------------------------------------------------------

    station_coords = {(station.x, station.y) for station in data.stations}

    # ------------------------------------------------------------------
    # Tracé des visées
    # ------------------------------------------------------------------

    count_station_station = 0
    count_station_wall = 0
    count_other = 0

    for index, shot in enumerate(data.shots):
        p1 = (shot.x1, shot.y1)
        p2 = (shot.x2, shot.y2)

        p1_is_station = p1 in station_coords
        p2_is_station = p2 in station_coords

        if p1_is_station and p2_is_station:
            color = "tab:green"
            count_station_station += 1

        elif p1_is_station or p2_is_station:
            color = wall_color
            count_station_wall += 1

        else:
            color = "gray"
            count_other += 1

        ax.plot([shot.x1, shot.x2], [shot.y1, shot.y2], color=color, linewidth=0.8, alpha=0.75, zorder=1)

        if show_shot_indices:
            xm = (shot.x1 + shot.x2) / 2
            ym = (shot.y1 + shot.y2) / 2

            ax.text(xm, ym, str(index), fontsize=6, color="black", alpha=0.7)

    # ------------------------------------------------------------------
    # Tracé des stations
    # ------------------------------------------------------------------

    if data.stations:
        sx = [s.x for s in data.stations]
        sy = [s.y for s in data.stations]

        ax.scatter(sx, sy, s=station_size, color=station_color, edgecolors="black", linewidths=0.4, zorder=3, label="Stations")

        for index, station in enumerate(data.stations):
            if show_station_names or show_station_indices:
                if show_station_names and show_station_indices:
                    label = f"{index}: {station.name}"
                elif show_station_indices:
                    label = str(index)
                else:
                    label = station.name

                ax.annotate(label, (station.x, station.y), xytext=(4, 4), textcoords="offset points", fontsize=7, color=station_color, zorder=4)

    # ------------------------------------------------------------------
    # Mise en forme
    # ------------------------------------------------------------------

    ax.set_title(title)
    ax.set_xlabel("X")
    ax.set_ylabel("Y")

    if equal_aspect:
        ax.set_aspect("equal", adjustable="datalim")

    if grid:
        ax.grid(True, linestyle="--", alpha=0.35)

    ax.legend(
        handles=[
            plt.Line2D([0], [0], color="tab:green", label="Station - Station"),
            plt.Line2D([0], [0], color=wall_color, label="Station - Paroi"),
            plt.Line2D([0], [0], color="gray", label="Autres"),
            plt.Line2D([0], [0], marker="o", color="w", markerfacecolor=station_color, markeredgecolor="black", label="Stations"),
        ],
        loc="best",
    )

    # ------------------------------------------------------------------
    # Informations statistiques
    # ------------------------------------------------------------------

    info = f"Stations : {len(data.stations)}\nVisées : {len(data.shots)}\nStation-Station : {count_station_station}\nStation-Paroi : {count_station_wall}\nAutres : {count_other}"

    ax.text(0.01, 0.99, info, transform=ax.transAxes, verticalalignment="top", horizontalalignment="left", fontsize=9, bbox=dict(boxstyle="round", facecolor="white", alpha=0.85))  # noqa: C408

    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, dpi=200, bbox_inches="tight")

    plt.show()


###############################################################################################################################
def plot_xvi_data(
    data: XVIData,
    splay_u: np.ndarray | None = None,
    splay_n: np.ndarray | None = None,
    title: str = "Visualisation des données XVI",
    show_station_names: bool = False,
    show_station_indices: bool = False,
    show_shot_indices: bool = False,
    show_splay_u: bool = True,
    show_splay_n: bool = True,
    splay_scale: float = 1.0,
    splay_stride: int = 1,
    station_size: int = 20,
    wall_color: str = "tab:blue",
    station_color: str = "red",
    splay_u_color: str = "orange",
    splay_n_color: str = "purple",
    figsize: tuple = (14, 10),
    grid: bool = True,
    equal_aspect: bool = True,
    save_path: str | None = None,
) -> None:

    if not isinstance(data, XVIData):
        raise TypeError("data doit être une instance de XVIData")

    # ------------------------------------------------------------------
    # Vérification des tableaux de vecteurs
    # ------------------------------------------------------------------

    n_shots = len(data.shots)

    if splay_u is not None:
        splay_u = np.asarray(splay_u, dtype=float)

    if splay_u.ndim != 2 or splay_u.shape[1] != 2:
        raise ValueError(f"splay_u doit avoir la forme (N, 2), forme reçue : {splay_u.shape}")

    if splay_n is not None:
        splay_n = np.asarray(splay_n, dtype=float)

    if splay_n.ndim != 2 or splay_n.shape[1] != 2:
        raise ValueError(f"splay_n doit avoir la forme (N, 2), forme reçue : {splay_n.shape}")

    # ------------------------------------------------------------------
    # Création du graphique
    # ------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=figsize)  # noqa: RUF059
    station_coords = np.array([(s.x, s.y) for s in data.stations], dtype=float)
    count_station_station = 0
    count_station_wall = 0
    count_other = 0

    # ------------------------------------------------------------------
    # Tracé des visées
    # ------------------------------------------------------------------
    for index, shot in enumerate(data.shots):
        p1 = np.array([shot.x1, shot.y1])
        p2 = np.array([shot.x2, shot.y2])

        if len(station_coords):
            d1 = np.linalg.norm(station_coords - p1, axis=1)
            d2 = np.linalg.norm(station_coords - p2, axis=1)
            p1_is_station = np.min(d1) < 0.02
            p2_is_station = np.min(d2) < 0.02

        else:
            p1_is_station = False
            p2_is_station = False

        if p1_is_station and p2_is_station:
            color = "tab:green"
            count_station_station += 1

        elif p1_is_station or p2_is_station:
            color = wall_color
            count_station_wall += 1

        else:
            color = "gray"
            count_other += 1

        ax.plot([shot.x1, shot.x2], [shot.y1, shot.y2], color=color, linewidth=0.8, alpha=0.75, zorder=1)

        if show_shot_indices:
            ax.text((shot.x1 + shot.x2) / 2, (shot.y1 + shot.y2) / 2, str(index), fontsize=6)

    # ------------------------------------------------------------------
    # Tracé des vecteurs splay_u et splay_n
    # ------------------------------------------------------------------
    n_splay = max(len(splay_u) if splay_u is not None else 0, len(splay_n) if splay_n is not None else 0)
    n_plot = min(n_shots, n_splay)

    for index in range(0, n_plot, splay_stride):
        shot = data.shots[index]

        # Point d'application : milieu de la visée
        x = (shot.x1 + shot.x2) / 2
        y = (shot.y1 + shot.y2) / 2

        # Vecteur unitaire
        if splay_u is not None and show_splay_u:
            ux, uy = splay_u[index]

            if np.all(np.isfinite([ux, uy])):
                ax.quiver(x, y, ux * splay_scale, uy * splay_scale, angles="xy", scale_units="xy", scale=1, color=splay_u_color, width=0.003, headwidth=4, zorder=5)

        # Vecteur normal
        if splay_n is not None and show_splay_n:
            nx, ny = splay_n[index]

            if np.all(np.isfinite([nx, ny])):
                ax.quiver(x, y, nx * splay_scale, ny * splay_scale, angles="xy", scale_units="xy", scale=1, color=splay_n_color, width=0.003, headwidth=4, zorder=5)

    # ------------------------------------------------------------------
    # Tracé des stations
    # ------------------------------------------------------------------
    if data.stations:
        sx = [s.x for s in data.stations]
        sy = [s.y for s in data.stations]
        ax.scatter(sx, sy, s=station_size, color=station_color, edgecolors="black", linewidths=0.4, zorder=6, label="Stations")

        for index, station in enumerate(data.stations):
            if show_station_names or show_station_indices:
                if show_station_names and show_station_indices:
                    label = f"{index}: {station.name}"

                elif show_station_indices:
                    label = str(index)

                else:
                    label = station.name

                ax.annotate(label, (station.x, station.y), xytext=(4, 4), textcoords="offset points", fontsize=7, color=station_color, zorder=7)

    # ------------------------------------------------------------------
    # Légende
    # ------------------------------------------------------------------
    legend_handles = [
        plt.Line2D([0], [0], color="tab:green", label="Station - Station"),
        plt.Line2D([0], [0], color=wall_color, label="Station - Paroi"),
        plt.Line2D([0], [0], color="gray", label="Autres"),
        plt.Line2D([0], [0], marker="o", color="w", markerfacecolor=station_color, markeredgecolor="black", label="Stations"),
    ]

    if splay_u is not None and show_splay_u:
        legend_handles.append(plt.Line2D([0], [0], color=splay_u_color, label=f"Splay U {len(splay_u)}"))

    if splay_n is not None and show_splay_n:
        legend_handles.append(plt.Line2D([0], [0], color=splay_n_color, label=f"Splay N {len(splay_n)}"))

    ax.legend(handles=legend_handles, loc="best")

    # ------------------------------------------------------------------
    # Informations
    # ------------------------------------------------------------------

    info = f"Stations : {len(data.stations)}\nVisées : {n_shots}\nStation-Station : {count_station_station}\nStation-Paroi : {count_station_wall}\nAutres : {count_other}"

    ax.text(0.01, 0.99, info, transform=ax.transAxes, verticalalignment="top", fontsize=9, bbox=dict(boxstyle="round", facecolor="white", alpha=0.85))  # noqa: C408

    # ------------------------------------------------------------------
    # Mise en forme
    # ------------------------------------------------------------------

    ax.set_title(title)
    ax.set_xlabel("X")
    ax.set_ylabel("Y")

    if equal_aspect:
        ax.set_aspect("equal", adjustable="datalim")

    if grid:
        ax.grid(True, linestyle="--", alpha=0.35)

    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, dpi=200, bbox_inches="tight")

    plt.show()
