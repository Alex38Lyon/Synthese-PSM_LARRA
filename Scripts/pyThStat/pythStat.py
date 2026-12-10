"""
!########################################################################################################################################
!#                                                        	                                                                            #
!#                                Script pour calculer les statistiques des entités jonctionnées                                        #
!#                                      d'un fichier database (.sql) produit par Therion                                                #
!#                                         By Alexandre PONT  alexandre.pont@yahoo.fr                                                   #
!#                                                                                                                                      #
!# Utilisation:                                                                                                                         #
!#       Exporter le fichier sql avec therion, commande therion.thconfig : export database -o Outputs/database.sql                      #
!#       Commande : python pyThStat.py ./chemin/fichier.sql                                                                             #
!#           ou : python pyThStat.py  pour ouvrir une fenêtre                                                                           #
!#       Résultat : fichiers dans le dossier crée du fichier source                                                                     #
!########################################################################################################################################

To do :
    - Ajouter un tableau de détail de l'année dans le rapport de sortie
    - Supprimer colonne 'avancement dessin'


"""

import argparse
import os
import re
import sqlite3
import sys
import tkinter as tk
import traceback
from collections import defaultdict
from datetime import datetime
from tkinter import filedialog

import matplotlib.pyplot as plt  # type: ignore
import numpy as np
import pandas as pd
from alive_progress import alive_bar  # https://github.com/rsalmei/alive-progress

import Lib.global_data as globalDat
from Lib import markdown_to_pdf
from Lib.general_fonctions import Colors, cle_tri, colored_help, format_french_number, messageErreur, safe_relpath, setup_logger, valeur_numerique
from Lib.sql import (
    sql_altitude_max_reseau,
    sql_altitude_min_reseau,
    sql_base_name,
    sql_centerline_length,
    sql_init_table,
    sql_init_table_suite,
    sql_liste_entree,
    sql_liste_entree_reseau,
    sql_liste_free_reseau,
    sql_liste_reseau,
    sql_liste_totaux_reseau,
    sql_maps_length,
    sql_optimisation,
    sql_parents_survey,
    sql_reseau,
    sql_result_length,
    sql_result_length_dpl,
    sql_result_length_srf,
    sql_serie_vides,
    sql_shot_full_name,
    sql_station_arrivee,
    sql_station_depart,
)


#####################################################################################################################################
#                              Fonction pour importer un fichier SQL dans une base de données SQLite                                #
#####################################################################################################################################
def importation_sql_data(fichier_sql):
    """
    Fonction pour importer un fichier SQL dans une base de données SQLite

    Args:
        fichier_sql (_type_): _description_
    """

    try:
        #####################################################################################################################################
        # Phase 1
        # Si la base de données existe, supprimez-la pour forcer l'écriture
        #####################################################################################################################################
        log.info(
            f"{Colors.UNDERLINE}Phase 1:{Colors.ENDC}{Colors.INFO} Importation de la base de données Therion {Colors.ENDC}{safe_relpath(input_file_name, 2)}{Colors.INFO} dans: {Colors.ENDC}{safe_relpath(imported_database, 0)}"
        )
        if os.path.exists(imported_database):
            # print("Suppression de la Bd existante: " + imported_database)
            os.remove(imported_database)

        connection = sqlite3.connect(imported_database)
        cursor = connection.cursor()

        # Lecture du fichier SQL et exécution des commandes
        with open(fichier_sql, encoding="utf-8") as sql_file:
            sql_script = sql_file.read()

        # Séparation du script en commandes individuelles
        sql_script = re.sub(r", nan", ", 0", sql_script, flags=re.IGNORECASE)
        commandes = [cmd.strip() + ";\n" for cmd in sql_script.split(";\n") if cmd.strip()]

        # Exécution des commandes avec une barre de progression
        with alive_bar(len(commandes), title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20) as bar:
            for commande in commandes:
                cursor.execute(commande)
                bar()

        connection.commit()
        connection.close()

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la requête importation_sql_data code:{Colors.ENDC} {e}")
        sys.exit(1)  # Arrête le programme en cas d'erreur


#####################################################################################################################################
#                                    Fonction pour construire les tables _JONCTION, _SERIE, _VISEE_FLAG et _RESEAU                      #
#####################################################################################################################################
def construction_tables(cursor):
    """
    Fonction pour construire les tables spécifiques _JONCTION, _SERIE, _VISEE_FLAG et _RESEAU
    """

    # Principales requêtes

    # conn = sqlite3.connect(database)  # Connexion à la base de données SQLite
    # cursor = conn.cursor()
    # print(f"{Colors.GREEN}{Colors.BOLD}Construction des tables dans {imported_database}{Colors.ENDC}")

    try:
        #####################################################################################################################################
        # Phase 2
        # Création des tables spécifiques
        #####################################################################################################################################
        log.info(f"{Colors.UNDERLINE}Phase 2:{Colors.ENDC}{Colors.INFO} Création des nouvelles tables, indexation")

        Current_Serie_ID, Next_Station_ID = sql_init_table(cursor)
        conn.commit()

        shot_equates_station(cursor)
        issue_shot(cursor)
        duplicate_shot(cursor)

        result, results = sql_init_table_suite(cursor)
        conn.commit()

        marquage_visee_station_habillage(cursor)

        # print(result)
        if len(result) == 0:
            cursor.execute("CREATE INDEX INDEX_SHOT_FROM_ID ON SHOT(FROM_ID)")
            cursor.execute("CREATE INDEX INDEX_SHOT_TO_ID ON SHOT(TO_ID)")
            cursor.execute("CREATE INDEX INDEX_SHOT_FLAG_SHOT_ID ON SHOT_FLAG(SHOT_ID)")
            cursor.execute("CREATE INDEX INDEX_STATION_ID ON STATION(ID)")
            cursor.execute("CREATE INDEX INDEX_VISEE_FLAG_SHOT_ID ON _VISEE_FLAG(SHOT_ID)")
            cursor.execute("CREATE INDEX INDEX_STATION_FLAG_STATION_ID ON STATION_FLAG(STATION_ID)")

        cursor.execute("VACUUM")
        conn.commit()

        #####################################################################################################################################
        # Phase 3
        # A partir des entrées, remplir les tables des jonctions et des séries
        #####################################################################################################################################
        log.info(
            f"{Colors.UNDERLINE}Phase 3:{Colors.ENDC}{Colors.INFO} Remplissage des tables d'après les {Colors.ENDC}{len(results)}{Colors.INFO} entrée(s){Colors.ENDC}"
        )  # type: ignore

        results = sql_liste_entree(cursor)
        for row in results:  # type: ignore
            # if row[0]==28548:
            #     print("debug point")

            cursor.execute(
                """
                        INSERT INTO _SERIE (  
                                SERIE_DEP_ID,
                                STATION_DEP_ID, 
                                SERIE_ARR_ID , 
                                STATION_ARR_ID, 
                                SERIE_NBRE_SHOT, 
                                SERIE_LENGHT,
                                SERIE_LENGHT_SURFACE,
                                SERIE_LENGHT_DUPLICATE,
                                DIRECTION, 
                                STATION_ENT_ID,
                                RESEAU_ID) 
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (0, row[0], 0, row[0], -1, 0, 0, 0, 0, row[0], 0),
            )
            Current_Serie_ID = cursor.lastrowid

            cursor.execute(
                """
                        UPDATE _JONCTION SET  
                                SERIE_ID = ?,
                                SERIE_ENT = ?,
                                STATION_ENT = ?,
                                SERIE_JONC = ?,
                                STATION_JONC = ?,
                                STATION_TYPE = ?,
                                SERIE_RANG = ?,
                                ENTREE_ID = ?,  
                                RESEAU_ID = ?
                        WHERE STATION_ID = ? 
                        """,
                (Current_Serie_ID, 0, row[0], 0, 0, "ent", 0, row[0], 0, row[0]),
            )

            cursor.execute(f"""
                           UPDATE _VISEE_FLAG SET 
                                SERIE_ID = {Current_Serie_ID}, 
                                ENTREE_ID = {row[0]},
                                RESEAU_ID = {0}
                            WHERE SHOT_ID = {Current_Serie_ID}
                            """)
        conn.commit()

        # print(f"Création Série: {Current_Serie_ID} depuis la station d'entrée Station_ID: {row[0]}")

        #####################################################################################################################################
        # Phase 4
        # A partir des série vides, itération pour remplir les tables des _JONCTION et des _SERIE
        #####################################################################################################################################
        log.info(
            f"{Colors.UNDERLINE}Phase 4:{Colors.ENDC}{Colors.INFO} Remplissage des tables d'après les séries vides jonctionnées aux{Colors.ENDC} {Current_Serie_ID}{Colors.INFO} entrée(s){Colors.ENDC}"
        )

        results = sql_serie_vides(cursor)
        Count = 1
        New_Serie_ID = cursor.lastrowid
        Current_Station_ID_Old = 0
        Current_Station_ID = 0

        cursor.execute("SELECT COUNT(*) AS nbre FROM _JONCTION WHERE STATION_TYPE IS NULL")
        _compteur = cursor.fetchall()
        compteur_ttl = int(_compteur[0][0])
        globalDat.avt_compteur = 0

        with alive_bar(compteur_ttl, title=f"{Colors.YELLOW}Progression{Colors.ENDC}", length=20) as bar:
            while len(results) > 0:  # type: ignore
                # print(f"{Colors.GREEN}{Colors.BOLD}Phase 4.{Count}: Remplissage des tables _JONCTION et _SERIE itération: {Count}, séries créée(s): {New_Serie_ID} ajoutée(s): {New_Serie_ID-New_Serie_IDOld} à traiter: {len(results)}{Colors.ENDC}")            # type: ignore
                bar.text(f"{Colors.YELLOW}itération(s): {Colors.ENDC}{Count}{Colors.YELLOW}, série(s) créée(s): {Colors.ENDC}{New_Serie_ID}{Colors.YELLOW}")  # type: ignore

                cursor.execute("SELECT COUNT(*) AS nbre FROM _JONCTION WHERE STATION_TYPE IS NULL")
                _compteur = cursor.fetchall()
                compteur = int(_compteur[0][0])

                if (compteur_ttl - compteur) > globalDat.avt_compteur:
                    ajout = compteur_ttl - compteur - globalDat.avt_compteur
                    bar(ajout)
                    globalDat.avt_compteur = compteur_ttl - compteur

                for row in results:  # type: ignore
                    # Suivi de la série
                    Current_Serie_ID = int(row[0])
                    Current_Station_ID_Old = int(Current_Station_ID)  # type: ignore
                    Current_Station_ID = int(row[2])
                    # Current_Nre_Shot = int(row[5])
                    # Current_Serie_Lenght = 0.0 + float(row[6])
                    # Current_Serie_Lenght_Surface = 0.0 + float(row[7])
                    # Current_Serie_Lenght_Duplicate = 0.0 + float(row[8])
                    Current_Ent = int(row[10])
                    Direction = int(row[9])
                    # print(f"Serie courante {Current_Serie_ID}  Station_ID: {Current_Station_ID} results: {results}")
                    Fin_Serie = False
                    while Fin_Serie is False:
                        if Direction == 1:
                            Next_Station_ID = sql_station_depart(Current_Station_ID, cursor)

                        elif Direction == -1:
                            Current_Station_ID = int(row[4])
                            Next_Station_ID = sql_station_arrivee(Current_Station_ID, cursor)

                        elif Direction == 0:
                            Next_Station_ID_1 = sql_station_depart(Current_Station_ID, cursor)
                            Next_Station_ID_2 = sql_station_arrivee(Current_Station_ID, cursor)
                            if len(Next_Station_ID_1) == 0 and len(Next_Station_ID_2) == 0:  # type: ignore
                                # Entrée sans départ et sans d'arrivée : fin de la série
                                cursor.execute(f"UPDATE _SERIE SET SERIE_NBRE_SHOT = 0  WHERE SERIE_ID = {Current_Serie_ID};")
                                cursor.execute(f"UPDATE _JONCTION SET SERIE_ENT = -1  WHERE STATION_ID = {Current_Station_ID};")
                                conn.commit()
                                Next_Station_ID = Next_Station_ID_1

                            elif len(Next_Station_ID_1) == 1 and len(Next_Station_ID_2) == 0:  # type: ignore
                                # Un départ pas d'arrivée
                                Next_Station_ID = Next_Station_ID_1
                                Direction = 1
                                cursor.execute(f"UPDATE _SERIE SET DIRECTION = 1  WHERE SERIE_ID = {Current_Serie_ID};")
                                conn.commit()

                            elif len(Next_Station_ID_1) == 0 and len(Next_Station_ID_2) == 1:  # type: ignore
                                # Une arrivée pas de départ
                                Next_Station_ID = Next_Station_ID_2
                                Direction = -1
                                cursor.execute(f"UPDATE _SERIE SET DIRECTION = -1  WHERE SERIE_ID = {Current_Serie_ID};")
                                conn.commit()

                            else:
                                # A gérer nouvelles séries
                                nouvelles_series(Current_Station_ID, Current_Station_ID_Old, Current_Serie_ID, 1, Current_Ent, cursor)  # type: ignore
                                # print (f"\033[34m\tA traiter création nouvelles séries inverses depuis l'entrée {Current_Station_ID} - {Next_Station_ID_2}, {Next_Station_ID_1}{Colors.ENDC}")
                                nouvelles_series(Current_Station_ID, Current_Station_ID_Old, Current_Serie_ID, -1, Current_Ent, cursor)
                                Direction = 1
                                Next_Station_ID = Next_Station_ID_1

                        if len(Next_Station_ID) == 0:  # type: ignore
                            Next_Station_ID_1 = sql_station_depart(Current_Station_ID, cursor)  # type: ignore
                            Next_Station_ID_2 = sql_station_arrivee(Current_Station_ID, cursor)  # type: ignore
                            # print(f"\033[34m\tA gérer, fin de la Série: {Current_Serie_ID} à la Station_ID: {Current_Station_ID} nbre: {Current_Nre_Shot} Next station: {Next_Station_ID}, départs directs {len(Next_Station_ID_1)}, départs inverses {len(Next_Station_ID_2)}{Colors.ENDC}") # type: ignore
                            # cursor.execute(f"UPDATE _SERIE SET SERIE_DEP_ID = {Current_Serie_ID}  WHERE SERIE_ID = {Current_Serie_ID};") # type: ignore
                            # cursor.execute(f"UPDATE _SERIE SET STATION_DEP_ID = {Current_Station_ID}  WHERE SERIE_ID = {Current_Serie_ID};") # type: ignore
                            # cursor.execute(f"UPDATE _SERIE SET SERIE_NBRE_SHOT = 0  WHERE SERIE_ID = {Current_Serie_ID};") # type: ignore
                            cursor.execute(f"DELETE FROM _SERIE WHERE SERIE_ID = {Current_Serie_ID};")
                            conn.commit()  # type: ignore
                            Fin_Serie = True

                        elif len(Next_Station_ID) == 1:  # type: ignore
                            suivi_serie(Current_Serie_ID, bar, cursor)
                            Fin_Serie = True

                        else:
                            # print(f"Station_ID {Current_Station_ID} de la Serie {Current_Serie_ID}, départs à gérer: {len(Next_Station_ID)}, Next station: {Next_Station_ID}") # type: ignore
                            suivi_serie(Current_Serie_ID, bar, cursor)
                            # Création de X nouvelles séries et mise à jour de la table des jonctions
                            # nouvelles_series(Current_Station_ID, Current_Station_ID_Old, Current_Serie_ID, 1, Current_Ent)
                            Fin_Serie = True
                    # Exécution de la requête SQL

                resultsOld = results
                results = sql_serie_vides(cursor)  # type: ignore
                # New_Serie_IDOld = New_Serie_ID
                New_Serie_ID = cursor.lastrowid  # type: ignore
                if resultsOld == results:
                    # print(f"Erreur sortie itération qté: {len(resultsOld)} - {resultsOld} - {results}")
                    messageErreur(
                        f"Erreur sortie itération {Colors.ENDC}{Count}{Colors.ERROR}, séries restantes: {Colors.ENDC}{resultsOld}{Colors.ERROR} - {Colors.ENDC}{results}"
                    )  # type: ignore
                    break

                Count += 1

            cursor.execute("SELECT COUNT(*) AS nbre FROM _JONCTION WHERE STATION_TYPE IS NULL")
            _compteur = cursor.fetchall()
            compteur = int(_compteur[0][0])

            if (compteur_ttl) > globalDat.avt_compteur:
                ajout = compteur_ttl - globalDat.avt_compteur
                bar(ajout)
                globalDat.avt_compteur = compteur_ttl

        orphelines_shot(cursor)
        jonction_reseau(cursor)
        name_reseau(cursor)

        if compteur > 0:
            globalDat.warning_count += 1
            log.warning(
                f"Phase 4: Fin du remplissage des tables,{Colors.WARNING} attention {Colors.ENDC}{compteur}{Colors.WARNING} station(s) non comptabilisé(s)"
            )
        # else :
        #     print(f"{Colors.GREEN}{Colors.BOLD}Phase 4: Fin du remplissage des tables voir {imported_database}{Colors.ENDC}")

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution d'une de la fonction construction_tables, code:{Colors.ENDC} {e}")


#####################################################################################################################################
#         Création des séries entres les visées orphelines -> visées d'une visées entre 2 points marqués                            #
#####################################################################################################################################
def orphelines_shot(cursor):

    try:
        cursor.execute("""
                        -- Visées orphelines
                        SELECT 
                            _VISEE_FLAG.SHOT_ID,
                            _VISEE_FLAG.SERIE_ID,
                            _VISEE_FLAG.ENTREE_ID,
                            SHOT_FLAG.FLAG,
                            SHOT.FROM_ID,
                            -- STATION_FROM.NAME,
                            JONCTION_FROM.SERIE_ID,
                            JONCTION_FROM.STATION_TYPE,
                            JONCTION_FROM.ENTREE_ID,
                            SHOT.TO_ID,
                            -- STATION_TO.NAME,
                            JONCTION_TO.SERIE_ID,
                            JONCTION_TO.STATION_TYPE,
                            JONCTION_TO.ENTREE_ID,
                            SHOT.LENGTH
                            --sum (SHOT.LENGTH)
                        FROM _VISEE_FLAG
                        JOIN SHOT ON SHOT.ID = _VISEE_FLAG.SHOT_ID
                        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                        JOIN STATION AS STATION_FROM ON SHOT.FROM_ID = STATION_FROM.ID
                        JOIN STATION AS STATION_TO ON SHOT.TO_ID = STATION_TO.ID
                        JOIN _JONCTION AS JONCTION_FROM ON SHOT.FROM_ID = JONCTION_FROM.ID
                        JOIN _JONCTION AS JONCTION_TO ON SHOT.TO_ID = JONCTION_TO.ID
                        WHERE _VISEE_FLAG.SERIE_ID is NULL and  JONCTION_TO.SERIE_ID is not null and JONCTION_FROM.SERIE_ID is not null
                    """)
        conn.commit()
        orphelines = cursor.fetchall()

        log.info(f"Intégrations des visées orphelines (entre 2 stations existantes), nbre: {Colors.ENDC}{len(orphelines)}")

        for row in orphelines:
            _SERIE_LENGHT = 0
            _SERIE_LENGHT_SURFACE = 0
            _SERIE_LENGHT_DUPLICATE = 0

            if row[3] == "dpl":
                _SERIE_LENGHT_DUPLICATE = row[12]
            elif row[3] == "srf":
                _SERIE_LENGHT_SURFACE = row[12]
            else:
                _SERIE_LENGHT = row[12]

            cursor.execute(
                """
                INSERT INTO _SERIE (  
                        SERIE_DEP_ID,
                        STATION_DEP_ID, 
                        SERIE_ARR_ID , 
                        STATION_ARR_ID, 
                        SERIE_NBRE_SHOT, 
                        SERIE_LENGHT,
                        SERIE_LENGHT_SURFACE,
                        SERIE_LENGHT_DUPLICATE,
                        DIRECTION,
                        STATION_ENT_ID)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (row[5], row[4], row[9], row[8], 1, _SERIE_LENGHT, _SERIE_LENGHT_SURFACE, _SERIE_LENGHT_DUPLICATE, 1, row[7]),
            )
            _Current_Serie_ID = cursor.lastrowid

            cursor.execute(f"""
                           UPDATE _VISEE_FLAG SET 
                                SERIE_ID = {_Current_Serie_ID}, 
                                ENTREE_ID = {row[7]},
                                SERIE_RANG  = {1}  
                            WHERE SHOT_ID = {row[0]}
                            """)

            if row[7] != row[11]:
                cursor.execute("INSERT INTO _RESEAU (STATION_JONC, ENT_1, ENT_2) VALUES (?, ?, ?)", (row[8], row[7], row[11]))
                # print (f"{Colors.BLUE}\t Jonction des entrées à la Station_ID: {row[8]} entre: {row[7]} et: {row[11]}{Colors.ENDC}")

            conn.commit()

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la requête orphelines_shot code:{Colors.ENDC} {e}")


#####################################################################################################################################
#         Fonction pour joindre les reseaux                                                                                         #
#####################################################################################################################################
def jonction_reseau(cursor):

    try:
        cursor.execute("""
                        --Recherche des doublons dans les jonctions réseau
                        SELECT   
                            ID
                            --GROUP_CONCAT(_RESEAU.ID) as DUPP_SHOT 
                        FROM _RESEAU 
                        GROUP BY _RESEAU.ENT_1, _RESEAU.ENT_2, _RESEAU.STATION_JONC
                        HAVING COUNT(_RESEAU.ENT_1)>1 AND COUNT(_RESEAU.ENT_2)>1 AND COUNT(_RESEAU.STATION_JONC)>1 
                    """)
        conn.commit()
        doublons = cursor.fetchall()

        # print(f"Table des RESEAUX doublons nbre: {len(doublons)}")
        for row in doublons:
            cursor.execute(f"DELETE FROM _RESEAU WHERE _RESEAU.ID = {row[0]}")
        conn.commit()

        index_reseau = 0

        while True:
            index_reseau += 1
            cursor.execute("""
                            -- Liste des entrée dans la table _RESEAU 
                            SELECT 
                                _RESEAU.ENT_1 AS ENT,
                                _RESEAU.RESEAU_ID,
                                STATION.NAME,
                                STATION.Z
                            FROM _RESEAU 
                            JOIN STATION ON _RESEAU.ENT_1 = STATION.ID 
                            WHERE _RESEAU.RESEAU_ID IS NULL
                            UNION --ALL
                            SELECT 
                                _RESEAU.ENT_2 AS ENT,
                                _RESEAU.RESEAU_ID,
                                STATION.NAME,
                                STATION.Z
                            FROM _RESEAU
                            JOIN STATION ON _RESEAU.ENT_2 = STATION.ID 
                            WHERE _RESEAU.RESEAU_ID IS NULL
                            ORDER BY STATION.Z DESC 
                        """)
            conn.commit()
            entrees = cursor.fetchall()

            if len(entrees) == 0:
                break  # Sortie boucle while si plus d'entrées à traiter...

            cursor.execute(f"UPDATE _RESEAU SET RESEAU_ID = {index_reseau}  WHERE _RESEAU.ENT_1 = {entrees[0][0]} ")
            cursor.execute(f"UPDATE _RESEAU SET RESEAU_ID = {index_reseau}  WHERE _RESEAU.ENT_2 = {entrees[0][0]} ")
            conn.commit()

            liste_entrees_reseau = []
            liste_entrees_reseau.append(entrees[0][0])

            nbre_entree_reseau_old = 0
            nbre_entree_reseau = len(liste_entrees_reseau)

            while nbre_entree_reseau_old != nbre_entree_reseau:
                nbre_entree_reseau_old = nbre_entree_reseau
                for row in liste_entrees_reseau:
                    cursor.execute(f"""
                        -- Recherche entrée jonctionnées
                        SELECT _RESEAU.ENT_1 FROM _RESEAU WHERE _RESEAU.ENT_2 = {row} -- AND _RESEAU.RESEAU_ID IS NULL
                        UNION 
                        SELECT _RESEAU.ENT_2 FROM _RESEAU WHERE _RESEAU.ENT_1 = {row} -- AND _RESEAU.RESEAU_ID IS NULL
                        """)
                    jonction = cursor.fetchall()

                    for row2 in jonction:  # type: ignore
                        if row2[0] not in liste_entrees_reseau:
                            # print(f"Jonction de l'entrée: {row2[0]} au reseau ID: {index_reseau}")
                            cursor.execute(f"UPDATE _RESEAU SET RESEAU_ID = {index_reseau}  WHERE _RESEAU.ENT_1 = {row2[0]} ")
                            cursor.execute(f"UPDATE _RESEAU SET RESEAU_ID = {index_reseau}  WHERE _RESEAU.ENT_2 = {row2[0]} ")
                            liste_entrees_reseau.append(row2[0])
                    conn.commit()
                nbre_entree_reseau = len(liste_entrees_reseau)
                for row2 in liste_entrees_reseau:
                    cursor.execute(f"UPDATE _JONCTION SET RESEAU_ID = {index_reseau}  WHERE _JONCTION.ENTREE_ID = {row2} ")
                    cursor.execute(f"UPDATE _SERIE SET RESEAU_ID = {index_reseau}  WHERE _SERIE.STATION_ENT_ID = {row2} ")
                    cursor.execute(f"UPDATE _VISEE_FLAG SET RESEAU_ID = {index_reseau}  WHERE _VISEE_FLAG.ENTREE_ID = {row2} ")
                conn.commit()

            log.info(
                f"Réseau: {Colors.ENDC}{index_reseau}{Colors.INFO}, entrées jonctionnées: {Colors.ENDC}{len(liste_entrees_reseau)}{Colors.INFO}, {Colors.ENDC}{liste_entrees_reseau}"
            )

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la fonction Jonction_RESEAU, code:{Colors.ENDC} {e}")


#####################################################################################################################################
#         Fonction pour nommer les réseaux d'après les survey name                                                                                        #
#####################################################################################################################################
def name_reseau(cursor):

    try:
        cursor.execute("""
            SELECT
                _RESEAU.ID AS _ID,
                _RESEAU.RESEAU_ID AS _RESEAU_ID,
                _RESEAU.ENT_1,
                _RESEAU.ENT_2,
                STATION_ENT_1.NAME  AS S1_NAME,
                STATION_ENT_2.NAME  AS S2_NAME,
                SURVEY_ENT_1.NAME AS SURVEY_NAME_ENT_1,
                SURVEY_ENT_1.FULL_NAME AS SURVEY_FULL_NAME_ENT_1,
                SURVEY_ENT_1.ID AS SURVEY_ID_ENT_1,
                SURVEY_ENT_1.TITLE AS SURVEY_TITLE_NAME_ENT_1,
                SURVEY_ENT_2.NAME AS SURVEY_NAME_ENT_2,
                SURVEY_ENT_2.FULL_NAME AS SURVEY_FULL_NAME_ENT_2,
                SURVEY_ENT_2.ID AS SURVEY_ID_ENT_2,
                SURVEY_ENT_2.TITLE AS SURVEY_TITLE_NAME_ENT_2
            FROM _RESEAU AS _RESEAU
            INNER JOIN STATION AS STATION_ENT_1 ON _RESEAU.ENT_1      = STATION_ENT_1.ID
            LEFT  JOIN STATION AS STATION_ENT_2 ON _RESEAU.ENT_2      = STATION_ENT_2.ID
            INNER JOIN SURVEY  AS SURVEY_ENT_1  ON STATION_ENT_1.SURVEY_ID = SURVEY_ENT_1.ID
            INNER JOIN SURVEY  AS SURVEY_ENT_2  ON STATION_ENT_2.SURVEY_ID = SURVEY_ENT_2.ID
            ORDER BY _RESEAU_ID;
        """)

        conn.commit()
        name_reseau = cursor.fetchall()

        for row in name_reseau:
            log.debug(
                f"{Colors.BLUE}Réseau ID {Colors.ENDC}{row[0]}{Colors.BLUE}, ENT_1 full name : {Colors.ENDC}{row[7]}{Colors.BLUE}, Survey ID {Colors.ENDC}{row[8]}{Colors.BLUE}, ENT_2 full name : {Colors.ENDC}{row[11]}{Colors.BLUE}, Survey ID {Colors.ENDC}{row[12]}{Colors.BLUE}"
            )

            parent_ent_01 = sql_parents_survey(row[8], cursor)
            parent_ent_02 = sql_parents_survey(row[12], cursor)

            # IDs communs aux deux listes, en parcourant depuis la racine vers l'enfant
            ids_01 = [row[0] for row in parent_ent_01]  # type: ignore
            ids_02 = [row[0] for row in parent_ent_02]  # type: ignore

            # Ancêtres communs = intersection
            communs = set(ids_01) & set(ids_02)

            # Premier parent commun = celui le plus proche des enfants
            # → dans les listes ordonnées enfant→racine, c'est le commun le plus "à gauche"
            premier_commun = next(row for row in parent_ent_01 if row[0] in communs)  # type: ignore
            log.debug(f"{Colors.BLUE}Premier commun : {Colors.ENDC}{premier_commun}")

            cursor.execute("UPDATE _RESEAU SET RESEAU_SURVEY_ID = ?, RESEAU_NAME = ? WHERE RESEAU_ID = ?", (premier_commun[0], premier_commun[2], row[1]))
            conn.commit()

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la fonction name_RESEAU, code:{Colors.ENDC} {e}")


#####################################################################################################################################
#         Fonction pour joindre les equates dans la table des SHOT                                                                  #          #
#####################################################################################################################################
def shot_equates_station(cursor):
    # Requête 8: recherche des equates

    try:
        cursor.execute("""
                        -- Requête 8, recherche des equates --
                        SELECT   
                            -- STATION.ID,
                            -- STATION.NAME,
                            GROUP_CONCAT(STATION.ID) as ID_Group 
                            -- GROUP_CONCAT(STATION.X) as X_Group,
                            -- GROUP_CONCAT(STATION.Y) as Y_Group,
                            -- GROUP_CONCAT(STATION.Z) as Z_Group, 
                            -- COUNT(STATION.X) AS Qte_X, 
                            -- COUNT(STATION.Y) AS Qte_Y, 
                            -- COUNT(STATION.Z) AS Qte_Z
                        FROM STATION 
                        WHERE STATION.NAME <> '.' AND STATION.NAME <> '-'
                        -- INNER JOIN STATION AS STATION_Bis ON STATION.X = STATION_Bis.X AND STATION.Y = STATION_Bis.Y AND STATION.Z = STATION_Bis.Z
                        --WHERE  STATION.X = STATION_BIS.X
                        GROUP BY STATION.X, STATION.Y, STATION.Z
                        HAVING COUNT(STATION.X)>1 AND COUNT(STATION.Y)>1 AND COUNT(STATION.Y)>1
                    """)
        equate = cursor.fetchall()

        log.info(f"Jonction de SHOT equates, nbre: {Colors.ENDC}{len(equate)}")
        for row in equate:
            sous_valeurs = row[0].split(",")
            # print(f": {sous_valeurs[0]} = ", end="")
            for val in range(1, len(sous_valeurs)):
                # print(f"{sous_valeurs[val]},", end=" ")
                cursor.execute(f"SELECT SHOT.ID FROM SHOT WHERE SHOT.FROM_ID = {sous_valeurs[val]}")
                filtre = cursor.fetchall()

                for row in filtre:
                    cursor.execute(f"UPDATE SHOT SET FROM_ID = {sous_valeurs[0]} WHERE ID = {row[0]};")

                cursor.execute(f"SELECT SHOT.ID FROM SHOT WHERE SHOT.TO_ID = {sous_valeurs[val]}")
                filtre = cursor.fetchall()

                for row in filtre:
                    cursor.execute(f"UPDATE SHOT SET TO_ID = {sous_valeurs[0]} WHERE ID = {row[0]};")

                cursor.execute("UPDATE _JONCTION SET STATION_TYPE = ? WHERE id = ?", ("equ", sous_valeurs[val]))
                cursor.execute("UPDATE _JONCTION SET STATION_JONC = ? WHERE id = ?", (sous_valeurs[0], sous_valeurs[val]))
            # print("  ", end="")
        conn.commit()

        # print("")

        # if len(equate) == 0 : print(f"Aucun 'equate'")

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la requête 8 (sql_8_equates) code:{Colors.ENDC} {e}")


#####################################################################################################################################
#         Fonction pour supprimer les visées en double (même départs arrivée lg, az et pente)                                       #
#####################################################################################################################################
def duplicate_shot(cursor):
    # Requête 10, recherche des doublons de visées

    try:
        cursor.execute("""
                    -- Requête 10, recherche des doublons de visées --
                    SELECT   
                        SHOT.FROM_ID,
                        SHOT.TO_ID, 
                        SHOT.LENGTH,
                        -- SHOT.BEARING, 
                        -- SHOT.GRADIENT, 
                        GROUP_CONCAT(SHOT.ID) as DUPP_SHOT 
                    FROM SHOT 
                    GROUP BY SHOT.FROM_ID, SHOT.TO_ID --, SHOT.BEARING, SHOT.GRADIENT, SHOT.LENGTH
                    HAVING COUNT(SHOT.FROM_ID)>1 AND COUNT(SHOT.TO_ID)>1 --AND COUNT(SHOT.BEARING)>1 AND COUNT(SHOT.GRADIENT)>1 AND COUNT(SHOT.LENGTH)>1
                    """)
        duplicate = cursor.fetchall()

        _total_length_err = 0.0

        for row in duplicate:
            sous_valeurs = row[3].split(",")
            cursor.execute(f"""
                        SELECT 
                            SHOT.ID, 
                            SHOT_FLAG.FLAG,
                            round(SHOT.LENGTH, 2) 
                        FROM SHOT 
                        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                        WHERE  SHOT.ID = {int(sous_valeurs[0])}
                    """)
            shot_flag = cursor.fetchall()
            # print("\t " + str(shot_flag))

            cursor.execute(f"""
                        SELECT 
                            SHOT.ID, 
                            SHOT_FLAG.FLAG,
                            round(SHOT.LENGTH, 2) 
                        FROM SHOT 
                        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                        WHERE  SHOT.ID = {int(sous_valeurs[1])}
                    """)
            shot_flag2 = cursor.fetchall()
            # print("\t " + str(shot_flag2))
            # _total_length += int(row[2])

            if shot_flag[0][1] is None and shot_flag2[0][1] == "dpl":
                cursor.execute("SELECT COUNT(*) AS nombre_enregistrements FROM STATION")
                Current_Station_ID = cursor.fetchall()
                _Current_Station_ID = int(Current_Station_ID[0][0]) + 1
                cursor.execute(f"INSERT INTO STATION (ID, NAME) VALUES ({_Current_Station_ID}, 'isu')")
                cursor.execute(f"UPDATE SHOT SET TO_ID = {_Current_Station_ID} WHERE SHOT.ID = {shot_flag2[0][0]}")
                cursor.execute(f"INSERT INTO _JONCTION (STATION_ID) VALUES ({_Current_Station_ID})")

            elif shot_flag2[0][1] is None and shot_flag[0][1] == "dpl":
                cursor.execute("SELECT COUNT(*) AS nombre_enregistrements FROM STATION")
                Current_Station_ID = cursor.fetchall()
                _Current_Station_ID = int(Current_Station_ID[0][0]) + 1
                cursor.execute(f"INSERT INTO STATION (ID, NAME) VALUES ({_Current_Station_ID}, 'isu')")
                cursor.execute(f"UPDATE SHOT SET TO_ID = {_Current_Station_ID} WHERE SHOT.ID = {shot_flag[0][0]}")
                cursor.execute(f"INSERT INTO _JONCTION (STATION_ID) VALUES ({_Current_Station_ID})")

            else:
                _total_length_err += float(shot_flag2[0][2])
                cursor.execute("SELECT COUNT(*) AS nombre_enregistrements FROM STATION")
                Current_Station_ID = cursor.fetchall()
                _Current_Station_ID = int(Current_Station_ID[0][0]) + 1
                cursor.execute(f"INSERT INTO STATION (ID, NAME) VALUES ({_Current_Station_ID}, 'isu')")
                cursor.execute(f"UPDATE SHOT SET TO_ID = {_Current_Station_ID} WHERE SHOT.ID = {shot_flag2[0][0]}")
                cursor.execute(f"INSERT INTO _JONCTION (STATION_ID) VALUES ({_Current_Station_ID})")

                globalDat.warning_count += 1
                log.warning(
                    f"Table des SHOT, visées en double à traiter à la source : {Colors.ENDC}{shot_flag}{Colors.WARNING}, {Colors.ENDC}{shot_flag2}"
                    + f"{Colors.WARNING}, station crée : {Colors.ENDC}{_Current_Station_ID}"
                    + f"{Colors.WARNING}, long. en double : {Colors.ENDC}{'{:.2f}'.format(_total_length_err)}{Colors.WARNING} m"  # noqa: UP032
                    + f"{Colors.WARNING}\nFull name : {Colors.ENDC}{sql_shot_full_name(shot_flag[0][0], cursor)}"
                    + f"{Colors.WARNING}, and : {Colors.ENDC}{sql_shot_full_name(shot_flag2[0][0], cursor)}"
                )

            conn.commit()

            # for val in range (1, len(sous_valeurs)) :
            #     cursor.execute(f"DELETE FROM SHOT WHERE SHOT.ID = {sous_valeurs[val]}")
            #     filtre = cursor.fetchall()

        if len(duplicate) > 0:
            log.info(f"Table des SHOT, visées dupliquées traités, nbre: {Colors.ENDC}{len(duplicate)}")
            # print(f"Visées dupliqués supprimés {duplicate}")

        else:
            log.info("Table des SHOT, aucune visée dupliquée")

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la requête (duplicate_SHOT) code:{Colors.ENDC} {e}")


#####################################################################################################################################
#         Fonction pour supprimer les visées en de longueur null sur elle même (même départ et arrivée et longueur nulle            #
#####################################################################################################################################
def issue_shot(cursor):

    try:
        cursor.execute("""
                        SELECT   
                            SHOT.ID
                            --SHOT.FROM_ID,
                            --SHOT.TO_ID, 
                            --SHOT.LENGTH 
                        FROM SHOT 
                        WHERE SHOT.FROM_ID =  SHOT.TO_ID AND SHOT.LENGTH = 0
                    """)
        issue = cursor.fetchall()

        for row in issue:
            cursor.execute(f"DELETE FROM SHOT WHERE ID = {row[0]}")
            # cursor.execute(f"UPDATE SHOT SET LENGTH = 0.01 WHERE ID = {row[0]}")
        conn.commit()

        if len(issue) > 0:
            globalDat.warning_count += 1
            log.warning(f"Table des SHOT, visée(s) bloquante(s), même départ et arrivée, longueur nulle supprimée(s), nbre: {Colors.ENDC}{len(issue)}")
            # print(f"Visée(s) bloquante(s) supprimée(s) {issue}")
        else:
            log.info("Table des SHOT, aucune visée bloquante")

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la requête (Issue_shot) code:{Colors.ENDC} {e}")


#####################################################################################################################################
#         Fonction pour marquer les stations d'habillage                                                                            #
#####################################################################################################################################
def marquage_visee_station_habillage(cursor):

    try:
        cursor.execute("""
                       SELECT 
                            STATION.ID AS STATION_ID,
                            SHOT.ID	AS SHOT_ID
                        FROM STATION 
                        JOIN SHOT ON SHOT.TO_ID = STATION.ID
                        WHERE STATION.NAME = '.' or STATION.NAME = '-'
                       """)

        filtre = cursor.fetchall()
        log.info(f"Marquage des visées et des stations d'habillage, nbre: {Colors.ENDC}{len(filtre)}")
        for row in filtre:
            cursor.execute(f"UPDATE _JONCTION SET STATION_TYPE = 'hab' WHERE STATION_ID = {row[0]}")
            cursor.execute(f"UPDATE _VISEE_FLAG SET SERIE_ID = -1 WHERE SHOT_ID = {row[1]}")
        conn.commit()

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la requête (marquage_station_habillage):{Colors.ENDC} {e}")


#####################################################################################################################################
#         Fonction pour suivre une série jusqu'au prochain départ ou une jonction                                                   #
#####################################################################################################################################
def suivi_serie(_Current_Serie_ID, bar, cursor):

    try:
        cursor.execute(f"SELECT * FROM _SERIE WHERE SERIE_ID = {_Current_Serie_ID}")
        _Serie = cursor.fetchall()

        # if _Current_Serie_ID == 2 or _Current_Serie_ID == 3:
        #         print("Debug, a suivre")

        _Current_Next_Station = 0
        _Current_Shot = 0
        _Current_Nre_Shot = int(_Serie[0][5])  # type: ignore
        _Current_Serie_Lenght = float(_Serie[0][6])  # type: ignore
        _Current_Serie_Lenght_Surface = float(_Serie[0][7])  # type: ignore
        _Current_Serie_Lenght_Duplicate = float(_Serie[0][8])  # type: ignore
        _Direction = int(_Serie[0][9])
        _Current_Ent = int(_Serie[0][10])

        if _Direction == 0:
            # print(f"\033[34mA gérer séries sans direction station série: {_Current_Serie_ID}{Colors.ENDC}") # type: ignore
            _Current_Station_ID = int(_Serie[0][2])
            Next_Station_ID_1 = sql_station_depart(_Current_Station_ID, cursor)
            Next_Station_ID_2 = sql_station_arrivee(_Current_Station_ID, cursor)
            if len(Next_Station_ID_1) == 0 and len(Next_Station_ID_2) == 0:  # type: ignore
                # Pas de départ fin  et pas d'arrivée : fin de la série
                # Next_Station_ID = Next_Station_ID_1
                cursor.execute(f"UPDATE _SERIE SET SERIE_NBRE_SHOT = 0  WHERE SERIE_ID = {_Current_Serie_ID};")
                conn.commit()
                return
            elif len(Next_Station_ID_1) == 1 and len(Next_Station_ID_2) == 0:  # type: ignore
                # Un départ pas d'arrivée
                # Next_Station_ID = Next_Station_ID_1
                # Direction = 1
                cursor.execute(f"UPDATE _SERIE SET DIRECTION = 1  WHERE SERIE_ID = {_Current_Serie_ID};")
                conn.commit()
            elif len(Next_Station_ID_1) == 0 and len(Next_Station_ID_2) == 1:  # type: ignore
                # Une arrivée pas de départ
                # Next_Station_ID = Next_Station_ID_2
                _Serie[0][4] = _Serie[0][2]
                # Direction = -1
                cursor.execute(f"UPDATE _SERIE SET DIRECTION = -1  WHERE SERIE_ID = {_Current_Serie_ID};")
                conn.commit()
            else:
                # A gérer nouvelles séries
                # nouvelles_series(_Current_Station_ID, _Current_Station_ID_Old, _Current_Serie_ID, 1, _Current_Ent) # type: ignore
                # print (f"\033[34m\tA vérifier dans suivi_serie nouvelles séries inverses depuis {_Current_Station_ID} - {Next_Station_ID_2}, {Next_Station_ID_1}{Colors.ENDC}")
                # nouvelles_series(_Current_Station_ID, _Current_Station_ID_Old, _Current_Serie_ID, -1, _Current_Ent)
                return

        elif _Direction == -1:
            _Current_Station_ID = int(_Serie[0][4])
            _Next_Station_ID = sql_station_arrivee(_Current_Station_ID, cursor)  # type: ignore
            _Current_Nre_Shot = 0
            # print(f"Début suivi serie inverse {_Current_Serie_ID}  Station_ID: {_Current_Station_ID} Nre: {_Current_Nre_Shot} Next station: {_Next_Station_ID}") # type: ignore

            _ID_Suite = 0
            _Force = False
            if len(_Next_Station_ID) > 1:  # type: ignore
                while int(_Next_Station_ID[_ID_Suite][0]) != int(_Serie[0][2]):  # type: ignore
                    _ID_Suite += 1
                    if _ID_Suite >= len(_Next_Station_ID):  # type: ignore
                        # print(f"\033[34mA vérifier, pas de suite trouvée à la serie inverse: {_Current_Serie_ID} station:{_Current_Station_ID}, shot: {_Current_Shot}{Colors.ENDC}")
                        # globalDat.error_count  += 1
                        return

            while (len(_Next_Station_ID) == 1) or (_Force == False):  # type: ignore
                # if _Current_Station_ID == 12074:
                #     print("Debug, a suivre")

                _Force = True
                _Current_Nre_Shot += 1
                _Current_Serie_Lenght += _Next_Station_ID[_ID_Suite][1]  # type: ignore
                _Current_Serie_Lenght_Surface += _Next_Station_ID[_ID_Suite][2]  # type: ignore
                _Current_Serie_Lenght_Duplicate += _Next_Station_ID[_ID_Suite][3]  # type: ignore
                _Current_Shot = _Next_Station_ID[_ID_Suite][4]  # type: ignore
                _Current_Next_Station = int(_Next_Station_ID[_ID_Suite][0])  # type: ignore
                _Current_Old_Station = int(_Current_Station_ID)
                test_jonction(_Current_Next_Station, _Current_Serie_ID, _Current_Ent, cursor)  # type: ignore

                cursor.execute(f"""
                            UPDATE _SERIE SET 
                                    SERIE_DEP_ID = {_Current_Serie_ID}, 
                                    STATION_DEP_ID = {_Current_Next_Station},
                                    SERIE_NBRE_Shot = {_Current_Nre_Shot},
                                    SERIE_LENGHT = {_Current_Serie_Lenght},
                                    SERIE_LENGHT_SURFACE = {_Current_Serie_Lenght_Surface},
                                    SERIE_LENGHT_DUPLICATE = {_Current_Serie_Lenght_Duplicate}    
                                WHERE SERIE_ID = {_Current_Serie_ID};
                            """)

                cursor.execute(f"""
                            UPDATE _JONCTION SET 
                                    STATION_TYPE = 'inv',
                                    ENTREE_ID = {_Current_Ent},
                                    SERIE_RANG = {_Current_Nre_Shot},
                                    SERIE_ID = {_Current_Serie_ID}
                                WHERE STATION_ID = {_Current_Station_ID}
                                """)

                cursor.execute(f"""
                            UPDATE _VISEE_FLAG SET 
                                SERIE_ID = {_Current_Serie_ID}, 
                                ENTREE_ID = {_Current_Ent}, 
                                SERIE_RANG  = {_Current_Nre_Shot} 
                            WHERE SHOT_ID = {_Current_Shot}
                            """)

                # print(f"Suivi serie inverse {_Current_Serie_ID}  Station_ID: {_Current_Station_ID} Nre: {_Current_Nre_Shot}, long: {_Current_Serie_Lenght:.2f}, Next station: {_Next_Station_ID}")
                conn.commit()
                depart = sql_station_depart(_Current_Station_ID, cursor)

                if len(depart) >= 1:  # type: ignore
                    # print(f'Départ direct à gérer station: {_Current_Station_ID} série: {_Current_Serie_ID}, nbre shot: {_Current_Nre_Shot},  long: {_Current_Serie_Lenght:.2f}, Arrivée(s) {depart}')
                    nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, 1, _Current_Ent, cursor)  # type: ignore

                _Current_Station_ID = int(_Next_Station_ID[_ID_Suite][0])  # type: ignore
                _Next_Station_ID = sql_station_arrivee(_Current_Next_Station, cursor)
                _ID_Suite = 0

            cursor.execute(f"""
                            UPDATE _SERIE SET 
                                    SERIE_DEP_ID = {_Current_Serie_ID}, 
                                    STATION_DEP_ID = {_Current_Next_Station}, 
                                    SERIE_NBRE_Shot = {_Current_Nre_Shot},
                                    SERIE_LENGHT = {_Current_Serie_Lenght},
                                    SERIE_LENGHT_SURFACE = {_Current_Serie_Lenght_Surface},
                                    SERIE_LENGHT_DUPLICATE = {_Current_Serie_Lenght_Duplicate}    
                                WHERE SERIE_ID = {_Current_Serie_ID};
                            """)

            # if _Current_Station_ID == 5047 :
            #     print("debug point")

            cursor.execute(f"""
                            UPDATE _JONCTION SET 
                                    STATION_TYPE = 'arv',
                                    ENTREE_ID = {_Current_Ent},
                                    SERIE_RANG = {_Current_Nre_Shot},
                                    SERIE_ID = {_Current_Serie_ID}
                                WHERE STATION_ID = {_Current_Station_ID}
                                """)

            cursor.execute(f"""
                        UPDATE _VISEE_FLAG SET 
                           SERIE_ID = {_Current_Serie_ID}, 
                           ENTREE_ID = {_Current_Ent}, 
                           SERIE_RANG  = {_Current_Nre_Shot} 
                           WHERE SHOT_ID = {_Current_Shot}
                        """)

            conn.commit()

            if _Current_Nre_Shot > 1:
                globalDat.avt_compteur = globalDat.avt_compteur + _Current_Nre_Shot - 1
                bar(_Current_Nre_Shot - 1)

            # _Current_Next_Station = int(_Next_Station_ID[0][0])  # type: ignore
            depart = sql_station_depart(_Current_Station_ID, cursor)  # type: ignore
            if len(_Next_Station_ID) == 0:  # type: ignore
                # fin de la série
                # print (f"Fin de la série inverse: {_Current_Serie_ID} (pas de suite) station: {_Current_Station_ID}, nbre de shot: {_Current_Nre_Shot}, long: {_Current_Serie_Lenght:.2f}")
                nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, 1, _Current_Ent, cursor)  # type: ignore
                if len(depart) >= 1:  # type: ignore
                    nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, -1, _Current_Ent, cursor)  # type: ignore
            else:
                nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, -1, _Current_Ent, cursor)  # type: ignore
                # print (f"Fin de la série inverse: {_Current_Serie_ID} station: {_Current_Station_ID}, nbre de shot: {_Current_Nre_Shot}, long: {_Current_Serie_Lenght:.2f}")
                if len(depart) >= 1:  # type: ignore
                    nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, 1, _Current_Ent, cursor)  # type: ignore
        elif _Direction == 1:
            _Current_Station_ID = int(_Serie[0][2])
            _Next_Station_ID = sql_station_depart(_Current_Station_ID, cursor)
            _Current_Nre_Shot = 0
            # print(f"Début suivi serie directe {_Current_Serie_ID}  Station_ID: {_Current_Station_ID} Nre: {_Current_Nre_Shot} Next station: {_Next_Station_ID}")

            _ID_Suite = 0
            _Force = False
            if len(_Next_Station_ID) > 1:  # type: ignore
                while int(_Next_Station_ID[_ID_Suite][0]) != int(_Serie[0][4]):  # type: ignore
                    _ID_Suite += 1
                    if _ID_Suite >= len(_Next_Station_ID):  # type: ignore
                        # print(f"\033[34mA vérifier, pas de suite trouvée à la serie directe: {_Current_Serie_ID}, Station: {_Current_Station_ID}, shot: {_Current_Shot}{Colors.ENDC}")
                        # globalDat.error_count  += 1
                        return

            while (len(_Next_Station_ID) == 1) or (_Force == False):  # type: ignore
                # if _Current_Station_ID == 12074:
                #         print("Debug, a suivre")
                _Force = True
                _Current_Nre_Shot += 1
                _Current_Serie_Lenght += _Next_Station_ID[0][1]  # type: ignore
                _Current_Serie_Lenght_Surface += _Next_Station_ID[_ID_Suite][2]  # type: ignore
                _Current_Serie_Lenght_Duplicate += _Next_Station_ID[_ID_Suite][3]  # type: ignore
                _Current_Shot = _Next_Station_ID[_ID_Suite][4]  # type: ignore
                _Current_Next_Station = int(_Next_Station_ID[0][0])  # type: ignore
                _Current_Old_Station = int(_Current_Station_ID)
                test_jonction(_Current_Next_Station, _Current_Serie_ID, _Current_Ent, cursor)  # type: ignore

                cursor.execute(f"""
                            UPDATE _SERIE SET 
                                    SERIE_DEP_ID = {_Current_Serie_ID}, 
                                    STATION_DEP_ID = {_Current_Next_Station},
                                    SERIE_NBRE_Shot = {_Current_Nre_Shot},
                                    SERIE_LENGHT = {_Current_Serie_Lenght},
                                    SERIE_LENGHT_SURFACE = {_Current_Serie_Lenght_Surface},
                                    SERIE_LENGHT_DUPLICATE = {_Current_Serie_Lenght_Duplicate}    
                                WHERE SERIE_ID = {_Current_Serie_ID};
                            """)

                # if _Current_Station_ID == 5035 :
                #     print("debug point")

                cursor.execute(f"""
                            UPDATE _JONCTION SET 
                                STATION_TYPE = 'dir',
                                ENTREE_ID = {_Current_Ent},
                                SERIE_RANG = {_Current_Nre_Shot},
                                SERIE_ID = {_Current_Serie_ID}
                            WHERE STATION_ID = {_Current_Station_ID}
                                """)

                cursor.execute(f"""
                            UPDATE _VISEE_FLAG SET 
                                SERIE_ID = {_Current_Serie_ID}, 
                                ENTREE_ID = {_Current_Ent},
                                SERIE_RANG  = {_Current_Nre_Shot} 
                            WHERE SHOT_ID = {_Current_Shot}
                                """)

                conn.commit()
                # print(f"Suivi serie directe {_Current_Serie_ID}  Station_ID: {_Current_Station_ID} Nre: {_Current_Nre_Shot} Next station: {_Next_Station_ID}")

                arrivee = sql_station_arrivee(_Current_Station_ID, cursor)

                if len(arrivee) >= 1:  # type: ignore
                    # print(f'Arrivée à gérer station: {_Current_Station_ID} série: {_Current_Serie_ID}, nbre shot: {_Current_Nre_Shot},  long: {_Current_Serie_Lenght:.2f}, Arrivée(s) {arrivee}')
                    nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, -1, _Current_Ent, cursor)  # type: ignore

                _Current_Station_ID = int(_Next_Station_ID[0][0])  # type: ignore
                _Next_Station_ID = sql_station_depart(_Current_Next_Station, cursor)
                _ID_Suite = 0

            cursor.execute(f"""
                            UPDATE _SERIE SET 
                                SERIE_DEP_ID = {_Current_Serie_ID}, 
                                STATION_DEP_ID = {_Current_Next_Station},
                                SERIE_NBRE_Shot = {_Current_Nre_Shot},
                                SERIE_LENGHT = {_Current_Serie_Lenght},
                                SERIE_LENGHT_SURFACE = {_Current_Serie_Lenght_Surface},
                                SERIE_LENGHT_DUPLICATE = {_Current_Serie_Lenght_Duplicate}    
                            WHERE SERIE_ID = {_Current_Serie_ID};
                            """)  # type: ignore

            cursor.execute(f"""
                            UPDATE _JONCTION SET 
                                STATION_TYPE = 'end',
                                ENTREE_ID = {_Current_Ent},
                                SERIE_RANG = {_Current_Nre_Shot},
                                SERIE_ID = {_Current_Serie_ID}
                            WHERE STATION_ID = {_Current_Station_ID}
                            """)

            cursor.execute(f"""
                           UPDATE _VISEE_FLAG SET 
                                SERIE_ID = {_Current_Serie_ID},
                                ENTREE_ID = {_Current_Ent},
                                SERIE_RANG  = {_Current_Nre_Shot}     
                            WHERE SHOT_ID = {_Current_Shot}
                            """)

            conn.commit()

            if _Current_Nre_Shot > 1:
                globalDat.avt_compteur = globalDat.avt_compteur + _Current_Nre_Shot - 1
                bar(_Current_Nre_Shot - 1)

            arrivee = sql_station_arrivee(_Current_Next_Station, cursor)  # type: ignore
            if len(_Next_Station_ID) == 0:  # type: ignore
                # fin de la série
                # print (f"Fin de la série directe: {_Current_Serie_ID} (pas de suite) à la station: {_Current_Station_ID}, nbre de shot: {_Current_Nre_Shot}, long: {_Current_Serie_Lenght:.2f}")
                nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, -1, _Current_Ent, cursor)  # type: ignore
                if len(arrivee) >= 1:  # type: ignore
                    nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, 1, _Current_Ent, cursor)  # type: ignore
            else:
                nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, 1, _Current_Ent, cursor)  # type: ignore
                # print (f"Fin de la série directe: {_Current_Serie_ID} station: {_Current_Station_ID}, nbre de shot: {_Current_Nre_Shot}, long: {_Current_Serie_Lenght:.2f}")
                if len(arrivee) >= 1:  # type: ignore
                    nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, -1, _Current_Ent, cursor)  # type: ignore

    except sqlite3.Error as e:
        messageErreur(
            f"Erreur lors de l'exécution de la requête de lecture de la série{Colors.ENDC} {_Current_Serie_ID}{Colors.ERROR}, suivi_serie:{Colors.ENDC} {e}"
        )
        return

    return


#####################################################################################################################################
#         Fonction pour créer les nouvelles séries à une station                                                                    #
#####################################################################################################################################
def nouvelles_series(_Current_Station_ID, _Current_Old_Station, _Current_Serie_ID, _DIRECTION, _STATION_ENT_ID, cursor):

    try:
        if _DIRECTION == 1:
            _Next_Station = sql_station_depart(_Current_Station_ID, cursor)
            # cursor.execute(f"""
            #     SELECT SHOT.TO_ID as TO_ID_RESULT
            #     FROM SHOT
            #     WHERE SHOT.FROM_ID = {_Current_Station_ID}
            #     -- AND ( SELECT SHOT.TO_ID FROM SHOT WHERE SHOT.FROM_ID = TO_ID_RESULT)
            #     """)
            # _Next_Station = cursor.fetchall()
        elif _DIRECTION == -1:
            _Next_Station = sql_station_arrivee(_Current_Station_ID, cursor)
            # cursor.execute(f"""
            #     SELECT SHOT.FROM_ID as FROM_ID_RESULT
            #     FROM SHOT
            #     WHERE SHOT.TO_ID = {_Current_Station_ID}
            #     -- AND ( SELECT SHOT.FROM_ID FROM SHOT WHERE SHOT.TO_ID = FROM_ID_RESULT )
            #     """)
            # _Next_Station = cursor.fetchall()

        if _Next_Station is None:  # type: ignore
            globalDat.warning_count += 1
            log.warning(f"Pas de série crées à la station: {Colors.ENDC}{_Current_Station_ID}")
            return
        #  boucle sur liste _Next_Station
        for Depart in _Next_Station:  # type: ignore
            if _Current_Old_Station != Depart[0]:  # type: ignore
                cursor.execute(f"UPDATE _JONCTION SET SERIE_JONC = {_Current_Serie_ID}  WHERE STATION_ID = {_Current_Station_ID};")
                cursor.execute(f"UPDATE _JONCTION SET ENTREE_ID = {_STATION_ENT_ID}  WHERE STATION_ID = {_Current_Station_ID};")
                cursor.execute(f"UPDATE _JONCTION SET STATION_JONC = {Depart[0]}  WHERE STATION_ID = {_Current_Station_ID};")
                cursor.execute("UPDATE _JONCTION SET STATION_TYPE = ? WHERE id = ?", ("jon", _Current_Station_ID))
                if _DIRECTION == 1:
                    cursor.execute(
                        """
                            INSERT INTO _SERIE (  
                                SERIE_DEP_ID,
                                STATION_DEP_ID, 
                                SERIE_ARR_ID , 
                                STATION_ARR_ID, 
                                SERIE_NBRE_SHOT, 
                                SERIE_LENGHT,
                                SERIE_LENGHT_SURFACE,
                                SERIE_LENGHT_DUPLICATE,
                                DIRECTION, 
                                STATION_ENT_ID) 
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (_Current_Serie_ID, _Current_Station_ID, -1, Depart[0], -1, 0.0, 0.0, 0.0, 1, _STATION_ENT_ID),
                    )
                    conn.commit()
                    # print(f"Création Série directe: {cursor.lastrowid} depuis la station: {_Current_Station_ID} vers {Depart[0]} ")
                elif _DIRECTION == -1:
                    cursor.execute(
                        """
                        INSERT INTO _SERIE (  
                            SERIE_DEP_ID,
                            STATION_DEP_ID, 
                            SERIE_ARR_ID , 
                            STATION_ARR_ID, 
                            SERIE_NBRE_SHOT, 
                            SERIE_LENGHT,
                            SERIE_LENGHT_SURFACE,
                            SERIE_LENGHT_DUPLICATE,
                            DIRECTION, 
                            STATION_ENT_ID) 
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (-1, Depart[0], _Current_Serie_ID, _Current_Station_ID, -1, 0.0, 0.0, 0.0, -1, _STATION_ENT_ID),
                    )
                    conn.commit()

                    # print(f"Création Série inv.: {cursor.lastrowid} depuis {Depart[0]} vers la station: {_Current_Station_ID}")

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de la requête (nouvelle_serie):{Colors.ENDC} {e}")

    return


#####################################################################################################################################
#         Fonction pour tester si la station a déjà été lue                                                                         #
#####################################################################################################################################
def test_jonction(station, serie, entree, cursor):
    try:
        cursor.execute(f"""
                        -- Requête 6: Détection des départs depuis une station (visée directe)
                        SELECT 
                            SHOT.TO_ID as TO_ID_RESULT, 
                            --_JONCTION.STATION_TYPE, 
                            SHOT.LENGTH, 
                            CASE 
                                WHEN SHOT_FLAG.FLAG  = 'srf' THEN SHOT.LENGTH
                                ELSE 0
                            END AS LENGTH_SRF,	
                            CASE 
                                WHEN SHOT_FLAG.FLAG  = 'dpl' THEN SHOT.LENGTH
                                ELSE 0
                            END AS LENGTH_DPL,
                            SHOT.ID	
                            -- SHOT_FLAG.FLAG as Type_Flag 
                        FROM SHOT  
                        --JOIN _JONCTION ON SHOT.TO_ID = _JONCTION.STATION_ID
                        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                        WHERE SHOT.FROM_ID =  {station} -- AND _JONCTION.STATION_TYPE IS NULL
                        -- AND ( SELECT SHOT.TO_ID FROM SHOT WHERE SHOT.FROM_ID = TO_ID_RESULT)
                        """)
        depart = cursor.fetchall()

        cursor.execute(f"""
                        -- Requête 7: Détection des arrivées depuis une station (Visée inverse)
                        SELECT 
                            SHOT.FROM_ID as FROM_ID_RESULT, 
                            --_JONCTION.STATION_TYPE, 
                            SHOT.LENGTH, 
                            CASE 
                                WHEN SHOT_FLAG.FLAG  = 'srf' THEN SHOT.LENGTH 
                                ELSE 0
                            END AS LENGTH_SRF,	
                            CASE 
                                WHEN SHOT_FLAG.FLAG  = 'dpl' THEN SHOT.LENGTH
                                ELSE 0
                            END AS LENGTH_DPL,
                            SHOT.ID	
                            -- SHOT_FLAG.FLAG  
                        FROM SHOT 
                        --JOIN _JONCTION ON SHOT.FROM_ID = _JONCTION.STATION_ID
                        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                        WHERE SHOT.TO_ID = {station} --AND _JONCTION.STATION_TYPE IS NULL
                        --AND ( SELECT _JONCTION.STATION_TYPE FROM _JONCTION WHERE SHOT.TO_ID = FROM_ID_RESULT 
                    """)
        arrivee = cursor.fetchall()

        total = arrivee + depart  # type: ignore
        for row in total:  # type: ignore
            cursor.execute(f"SELECT _JONCTION.STATION_TYPE FROM _JONCTION WHERE _JONCTION.STATION_ID = {row[0]}")

            retour = cursor.fetchall()
            val = str(retour[0])

            if val != "(None,)":
                cursor.execute("UPDATE _JONCTION SET STATION_TYPE = ? WHERE id = ?", ("jon", row[0]))
                cursor.execute(f"SELECT _JONCTION.ENTREE_ID FROM _JONCTION WHERE _JONCTION.STATION_ID = {row[0]}")
                retour = cursor.fetchall()
                cursor.execute(f"SELECT _JONCTION.SERIE_ID FROM _JONCTION WHERE _JONCTION.STATION_ID = {row[0]}")
                _serie = cursor.fetchall()
                # print (f"Jonction à proximité de la Station_ID: {row[0]}, retour: {str(val)}, serie {serie} - {_serie[0][0]},  entrée {entree} - {retour[0][0]}")
                if (retour[0][0] != entree) and (retour[0][0] != None):
                    log.info(
                        f"Jonction à la Station_ID: {Colors.ENDC}{row[0]:>6}{Colors.INFO} entre les entrées {Colors.ENDC}{entree:>6}{Colors.INFO} et {Colors.ENDC}{retour[0][0]:>6}{Colors.YELLOW}"
                    )
                    cursor.execute("INSERT INTO _RESEAU ( STATION_JONC, ENT_1, ENT_2) VALUES (?, ?, ?)", (row[0], entree, retour[0][0]))
                    conn.commit()
                # if _serie[0][0] != serie and (_serie[0][0] != None):
                # print (f"\033[34m\tJonction à la Station_ID: {row[0]} entre les series {serie} et {_serie[0][0]}{Colors.ENDC}")

        cursor.execute(f"SELECT _JONCTION.STATION_TYPE FROM _JONCTION WHERE _JONCTION.STATION_ID = {station}")
        retour = cursor.fetchall()
        val = str(retour[0])

        if val == "(None,)":
            # print (f"Pas de jonction à la Station_ID: {station}, retour: {val}")
            return False

        else:
            cursor.execute("UPDATE _JONCTION SET STATION_TYPE = ? WHERE id = ?", ("jon", station))
            cursor.execute(f"SELECT _JONCTION.ENTREE_ID FROM _JONCTION WHERE _JONCTION.STATION_ID = {station}")
            retour = cursor.fetchall()
            cursor.execute(f"SELECT _JONCTION.SERIE_ID FROM _JONCTION WHERE _JONCTION.STATION_ID = {station}")
            _serie = cursor.fetchall()
            # print (f"Jonction à proximité de la Station_ID: {row[0]}, retour: {str(val)}, serie {serie} - {_serie[0][0]},  entrée {entree} - {retour[0][0]}")
            if retour[0][0] != entree:
                log.info(
                    f"Jonction à la Station_ID: {Colors.ENDC}{station:>6}{Colors.INFO} entre les entrées {Colors.ENDC}{entree:>6}{Colors.INFO} et {Colors.ENDC}{retour[0][0]:>6}{Colors.YELLOW}"
                )

            if _serie[0][0] != serie:
                log.info(
                    f"Jonction à la Station_ID: {Colors.ENDC}{station:>6}{Colors.INFO} entre les séries {Colors.ENDC}{serie:>6}{Colors.INFO} et {Colors.ENDC}{_serie[0][0]:>6}{Colors.YELLOW}"
                )

            return True

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la requêtes (test_jonction): {Colors.ENDC}{e}")

    return


#####################################################################################################################################
#         Fonction pour exécuter une requête et sauvegarder les résultats dans un fichier texte                                     #
#####################################################################################################################################
def calcul_stats(output_file_csv, output_file_md, cursor, filename="None"):
    output_file_ligne_md = []
    output_file_ligne_md.append("-------------\n")
    output_file_ligne_csv = []

    try:
        #####################################################################################################################################
        # Phase 5
        # Enregistrement des résultats dans un fichier
        #####################################################################################################################################
        log.info(
            f"{Colors.UNDERLINE}Phase 5:{Colors.ENDC}{Colors.INFO} Écriture des statistiques dans le fichier: {Colors.ENDC}{safe_relpath(output_file_md, 2)}.md"
        )

        ###############################################################################################################
        #  Général
        ###############################################################################################################
        results = sql_centerline_length(cursor)
        cursor.execute("SELECT COUNT(*) AS nbre FROM _JONCTION WHERE STATION_TYPE IS NULL")
        _compteur = cursor.fetchall()
        compteur = int(_compteur[0][0])
        results2 = bilan_reseaux(cursor)
        results3 = bilan_annee(cursor)
        rose(output_file_name_rose)
        shot_lengths_histogram(output_file_name_histo)

        base_name = sql_base_name(cursor)

        findetraitement = datetime.now()  # noqa: DTZ005

        duree = findetraitement - maintenant
        jours, secondes = divmod(duree.seconds, 86400)  # 86400 secondes dans une journée  # noqa: RUF059
        heures, secondes = divmod(secondes, 3600)  # 3600 secondes dans une heure
        minutes, secondes = divmod(secondes, 60)  # 60 secondes dans une minute

        if duree.seconds > 3600:
            duree_formatee = f"{heures:02} (h) {minutes:02} (m) {secondes:02} (s)"

        elif duree.seconds > 60:
            duree_formatee = f"{minutes:02} (m) {secondes:02} (s)"

        else:
            duree_formatee = f"{secondes:02} (s)"

        ###############################################################################################################
        #  Fichiers type markdown
        ###############################################################################################################

        ###################### Titre #####################
        output_file_ligne_md.append(f"# Statistiques de `{base_name}`\n")
        output_file_ligne_md.append("--------------\n\n")
        output_file_ligne_md.append(
            f"### Développement total\n\n"
            f"- Développement topographié :           \t`{format_french_number(results[0][0])} (m)`  \n"  # type: ignore
            f"- Développement topographie dupliqués : \t`{format_french_number(results[0][1])} (m)`  \n"  # type: ignore
            f"- Développement topographie de surface :\t`{format_french_number(results[0][2])} (m)`  \n"  # type: ignore
            f"- *Soit un grand total de :*            \t**`{format_french_number(results[0][0] + results[0][1] + results[0][2])} (m)`**  \n"  # type: ignore
            f"Mise à jour :                           \t`{findetraitement.strftime('%d %m %Y')}`  \n"  # type: ignore
        )

        if compteur > 0:  # type: ignore
            output_file_ligne_md.append(f"> [!WARNING] `{compteur}` station(s) non comptabilisée(s) et raccordée(s)\n\n")

        else:
            output_file_ligne_md.append("Toutes les stations sont comptabilisées et raccordées\n\n")

        ###################### Développement total par réseau ######################
        output_file_ligne_md.append("\n--------------\n")

        if results2[0][0] != None:  # type: ignore
            output_file_ligne_md.append("### Développement total par réseau\n")

            headers = [
                " Réseau ",
                " Entrée(s) ",
                " Nbre ",
                " Dev. (m) ",
                " Prof. (m) ",
                " Dupl. (m) ",
                " Surf. (m)",
                " Visées ",
                " ID Stat. ",
                " Alt. min (m) ",
                " ID Stat. ",
                " Alt. max (m) ",
                " Avt. dessin (%) ",
            ]
            output_file_ligne_md.append("| " + " | ".join(headers) + " |\n")
            output_file_ligne_md.append("|" + "|".join(["------------"] * len(headers)) + "|\n")

            vals = results2[1]

            #####################################################################################################################################
            def fmt(v, idx):
                if v is None:
                    return ""

                return format_french_number(v) if idx in (3, 4, 5, 6, 9, 11) else str(v).replace(" ", "")

            first = fmt(vals[0], 0) if vals[0] is not None else " "
            reste = " | ".join(f"**{fmt(v, i + 1)}**" for i, v in enumerate(vals[1:]))
            output_file_ligne_md.append(f"| {first}" + (f" | {reste}" if reste else "") + " |\n")

            for row in results2[2:]:  # type: ignore
                clean_row = (str(v).strip() if v is not None else "" for v in row)
                _row = [format_french_number(v) if idx in (3, 4, 5, 6, 9, 11, 12) else v for idx, v in enumerate(clean_row)]

                formatted_row = [str(v) for v in _row]
                output_file_ligne_md.append("| " + " | ".join(formatted_row) + " |\n")

        ###################### Développement total topographié par année(s) ######################
        if results3[0][0] != None:  # type: ignore
            output_file_ligne_md.append("\n\n--------------\n")
            output_file_ligne_md.append("\n### Développement total topographié par année(s)\n")
            headers = [" Année ", "Dev. (m)", "Cumul (m)", "Dupl. (m)", "Cumul (m)", "Surf. (m)", "Cumul (m)"]

            output_file_ligne_md.append("| " + " | ".join(headers) + " |\n")
            output_file_ligne_md.append("|" + "|".join(["---"] * len(headers)) + "|\n")

            for row in results3[1:]:  # type: ignore
                if row[1].strip() != "0.00" or row[3].strip() != "0.00" or row[5].strip() != "0.00":
                    _row = [format_french_number(v) if idx in (1, 2, 3, 4, 5, 6) else str(v) for idx, v in enumerate(row)]
                    formatted_row = [str(v) for v in _row]
                    output_file_ligne_md.append("| " + " | ".join(formatted_row) + " |\n")

        ###################### Graphiques ######################
        output_file_ligne_md.append("\n\n--------------\n")
        output_file_ligne_md.append(
            "### Graphiques\n\n"
            f"""
<h2 align="center">Diagramme des directions</h2>
<p align="center">
<img src="./{input_file[:-4]}_Stats/{input_file[:-4]}_rose.png" alt="Répartition des directions" width="100%">
</p>
"""
            f"""
<h2 align="center">Développement par années</h2>
<p align="center">
<img src="./{input_file[:-4]}_Stats/{input_file[:-4]}_year.png" alt="Développement par années" width="100%">
</p>
"""
            f"""
<h2 align="center">Développement cumulé</h2>
<p align="center">
<img src="./{input_file[:-4]}_Stats/{input_file[:-4]}_year_Cum.png" alt="Développement cumulé" width="100%">
</p>
"""
        )

        ###################### Mise à jour ######################
        output_file_ligne_md.append("\n\n--------------\n")

        output_file_ligne_md.extend(
            [
                "### Mise à jour\n",
                "|                   |      |\n",
                "| :---------------- | :--- |\n",
                # f"| {titre[2].strip()[2:].replace(':', '|')} |\n",
                # f"| {titre[3].strip()[2:].replace(':', '|')} |\n",
                f"| {titre[4].strip()[2:].replace(':', '|')} |\n",
                f"| {titre[5].strip()[2:].replace(':', '|')} |\n",
                f"| {titre[6].strip()[2:].replace(':', '|')} |\n",
                # f"| {titre[7].strip()[2:].replace(":", "|")}\n",
                # f"--------------\n\n",
            ]
        )

        if globalDat.error_count == 0:
            output_file_ligne_md.append("| Durée calcul |" + duree_formatee + " sans erreur |\n")

        else:
            for index, row in enumerate(globalDat.message_error_list, start=1):
                output_file_ligne_md.append(f"| Erreur {index} | {row} |\n")
            output_file_ligne_md.append("| Durée calcul |" + duree_formatee + " avec erreur(s): " + str(globalDat.error_count) + " |\n")

        output_file_ligne_md.append("\n--------------\n")

        with open(output_file_md + ".md", "w", encoding="utf-8") as file:
            file.writelines(output_file_ligne_md)

        ###############################################################################################################
        #  Fichiers type csv
        ###############################################################################################################
        output_file_ligne_csv = []

        for i in range(9):
            output_file_ligne_csv.append(titre[i].ljust(118) + "*\n")

        output_file_ligne_csv.append(
            "**Développement total centerline (m):**\tdéveloppement: %s,\tdupliqué: %s,\tsurface: %s\n"  # noqa: UP031,
            % (
                str("{:.2f}".format(results[0][0]).ljust(globalDat._largeurCol)),  # type: ignore  # noqa: UP032
                str("{:.2f}".format(results[0][1]).ljust(globalDat._largeurCol)),  # type: ignore  # noqa: UP032
                str("{:.2f}".format(results[0][2]).ljust(globalDat._largeurCol)),  # type: ignore  # noqa: UP032
            )
        )

        if compteur > 0:  # type: ignore
            output_file_ligne_csv.append(f"Attention, {compteur} station(s) non comptabilisée(s) et raccordée(s)\n\n")
        else:
            output_file_ligne_csv.append("Toutes les stations sont comptabilisées et raccordées\n\n")

        if results2[0][0] != None:  # type: ignore
            output_file_ligne_csv.append("Développement total par réseaux\n")
            for row in results2:  # type: ignore
                formatted_row = "\t".join(map(str, row))
                output_file_ligne_csv.append("\t" + formatted_row + "\n")

        if results3[0][0] != None:  # type: ignore
            output_file_ligne_csv.append("\nDéveloppement total topographié par année(s)\n")
            for row in results3:  # type: ignore
                if row[1].strip() != "0.00" or row[3].strip() != "0.00" or row[5].strip() != "0.00":
                    formatted_row = "\t".join(map(str, row))
                    output_file_ligne_csv.append("\t" + formatted_row + "\n")

        if globalDat.error_count == 0:
            output_file_ligne_csv[7] = "*       Durée calcul : " + duree_formatee + " sans erreur"
            output_file_ligne_csv[7] = output_file_ligne_csv[7].ljust(118) + "*\n"

        else:
            output_file_ligne_csv[7] = "*       Durée calcul : " + duree_formatee + " avec erreur(s): " + str(globalDat.error_count)
            output_file_ligne_csv[7] = output_file_ligne_csv[7].ljust(118) + "*\n"

        with open(output_file_csv + ".csv", "w", encoding="utf-8") as file:
            file.writelines(output_file_ligne_csv)

        if globalDat.error_count == 0:
            log.info(
                f"Phase 5: Fin de traitement en {Colors.ENDC}"
                + duree_formatee
                + f"{Colors.INFO}, résultats enregistrés dans {Colors.ENDC}{safe_relpath(output_file_csv, 2)}"
            )

        else:
            globalDat.warning_count += 1
            log.warning(
                f"Phase 5: Fin de traitement en {Colors.ENDC}"
                + duree_formatee
                + f",{Colors.WARNING} avec {Colors.ENDC}{globalDat.error_count}{Colors.WARNING} erreur(s), {Colors.WARNING}résultats enregistrés dans {Colors.ENDC}{safe_relpath(output_file_csv, 2)}"
            )

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution des requêtes calcul_stats:{Colors.ENDC} {e}")
        output_file_ligne_md.append(f"!!! Erreur lors de l'exécution des requêtes calcul_stats: {e}\n")
        output_file_ligne_csv.append(f"Erreur lors de l'exécution des requêtes calcul_stats: {e}\n")

        with open(output_file_md + ".md", "w", encoding="utf-8") as file:
            file.writelines(output_file_ligne_md)

        with open(output_file_csv + ".csv", "w", encoding="utf-8") as file:
            file.writelines(output_file_ligne_csv)

        return

    except Exception as e:  # noqa: BLE001
        detail = traceback.format_exc()
        messageErreur(f"Erreur lors de l'exécution de calcul_stats, code : {Colors.ENDC}{e}")
        log.debug(detail)
        output_file_ligne_md.append("!! Erreur lors de l'exécution de calcul_stats. Consulter le journal pour le détail\n")
        output_file_ligne_csv.append("Erreur lors de l'exécution de calcul_stats. Consulter le journal pour le détail\n")

        with open(output_file_md + ".md", "w", encoding="utf-8") as file:
            file.writelines(output_file_ligne_md)

        with open(output_file_csv + ".csv", "w", encoding="utf-8") as file:
            file.writelines(output_file_ligne_csv)

        return

    return


#####################################################################################################################################
#            diagramme de "rose"                                                                                                    #
#####################################################################################################################################
def rose(graph_name, bins=72):
    """
    Plot a Rose diagram of the entire database

    Args:
            conn (sqlite_db): database sqlite
            graph_name (str): path and name of the graph to save
            bins (int, optional): bins for the plot. Defaults to 72.
    """

    # Extract the right data
    df = pd.read_sql_query("select * from SHOT;", conn)

    # Built the histogram
    # h, e = np.histogram(df["BEARING"] * np.pi/180., weights = df["LENGTH"], bins = bins)
    # Pour enlever les visées verticales (et donc de bearing systématiquement à 0°...)
    h, e = np.histogram(df["BEARING"] * np.pi / 180.0, weights=df["LENGTH"] * (90 - np.abs(df["GRADIENT"])) / 100, bins=bins)

    # Plot the rose diagram
    ax = plt.subplot(111, projection="polar")
    ax.set_theta_zero_location("N")  # type: ignore
    ax.set_theta_direction(-1)  # type: ignore
    ax.bar(e[:-1], h, align="edge", width=e[1] - e[0])

    # Save the rose diagram
    plt.savefig(graph_name + ".pdf")
    plt.savefig(graph_name + ".png")
    # Close the graph
    plt.close(plt.figure(1))


#####################################################################################################################################
#            diagramme de longueurs de visées                                                                                       #
#####################################################################################################################################
def shot_lengths_histogram(graph_name, bins=72, log=None):
    """
    Plot the histogram of the lengths of the shots for the entire database

    Args:
            conn (sqlite_db): database sqlite
            graph_name (str): path and name of the graph to save
            bins (int, optional): bins for the plot. Defaults to 72.
            log (str, optional): set it to 'log' to use a y-logscale. Defaults to None.
    """

    # Extract the right data
    df = pd.read_sql_query("select * from SHOT;", conn)

    # plot the histogram
    plt.hist(df["LENGTH"], bins=bins)
    plt.xlabel("Longueur de visée (m)")
    plt.ylabel("Nombre")
    plt.xlim(0, 50)

    # If log y-scale, set it
    if log:
        plt.yscale("log")

    # save
    plt.savefig(graph_name + ".pdf")
    plt.savefig(graph_name + ".png")
    plt.close(plt.figure(1))


#####################################################################################################################################
#            diagrammes par années                                                                                                  #
#####################################################################################################################################
def plot_explo_years(graph_name, rangeyear=[1959, datetime.now().year], systems=None):  # noqa: B006, B008, DTZ005
    """
    Args:
            conn (sqlite_db): database sqlite
            graph_name (str): path and name of the graph to save
            rangeyear (np.array of integers, optional): 2 elements numpy array that gives the range of the years to analyse. Defaults to [1959, datetime.date.today().year].
            systems (list of str, optional): list of specific systems to plot if needed. Defaults to None.
    """

    # define colors to use; You may add colors if needed
    colores = ["tab:blue", "tab:red", "tab:green", "tab:orange", "tab:purple", "tab:marron", "tab:olive", "tab:pink", "tab:cyan"]

    if systems:
        # Initiate variables
        # somme = pd.DataFrame(columns = ['System', 'Year', 'Longueur'])
        Sy = []
        Yr = []
        Lg = []
        # Loop on the systems and the years
        for system in systems:
            for date in range(rangeyear[0], rangeyear[1] + 1):
                # Define SQL query
                lquery = (
                    "select sum(LENGTH) from CENTRELINE where SURVEY_ID in (select ID from SURVEY where FULL_NAME LIKE '%s%s%s') and TOPO_DATE between '%s-01-01' and '%s-12-31';"  # noqa: UP031
                    % (chr(37), str(system), chr(37), str(date), str(date))
                )
                junk = pd.read_sql_query(lquery, conn)
                # Update the DataFrame line to line; DEPRECIATED since pandas 2.0
                # somme = somme.append({'System' : system,
                # 				  'Year' : int(date),
                # 			 	  'Longueur' : junk.to_numpy()[0][0]}, ignore_index = True)
                Sy.append(system)
                Yr.append(int(date))
                Lg.append(junk.to_numpy()[0][0])
                # print(junk)
        somme = pd.DataFrame(list(zip(Sy, Yr, Lg)), columns=["System", "Year", "Longueur"])
        print(max(somme["Longueur"]))

        # plot the histogram since the first survey
        fig = plt.figure(1)
        ax1 = fig.add_subplot(111)

        fig2 = plt.figure(2)
        ax2 = fig2.add_subplot(111)

        # Extract the values for the first system
        sommesys = somme[somme["System"] == systems[0]]
        # Change None values to 0
        sommeplot = sommesys.fillna(0)
        # Remove the column with the names of the systems
        del sommeplot["System"]
        print(sommeplot)

        ax1.bar(sommeplot["Year"], sommeplot["Longueur"], width=0.5, color=colores[0], label=systems[0])
        ax2.bar(sommeplot["Year"], np.cumsum(sommeplot["Longueur"]) / 1000, width=0.5, color=colores[0], label=systems[0])

        # Skip the loop on systems if there is only one system requested --> stacked barplot not needed
        if len(systems) > 1:
            # Check if the number of colors is enough for the number of systems
            if len(systems) > len(colores):
                raise NameError(
                    f"{Colors.RED}ERROR:Number of colors lower than the number of systems!\n\tedit the code to add colors in the list, or lower the number of systems to plot"
                )
            # Copy the length column in an other column to trace of it
            sommeplot[systems[0]] = sommeplot["Longueur"]

            for system in systems[1:]:
                # Extract the length for the system
                temp = somme[somme["System"] == system]
                # Replace NaN values by 0 to avoid None values in the sums
                tempplot = temp.fillna(0)
                # Reset the indexes to permit the sum of the length per year
                tempplot.reset_index(inplace=True)

                del tempplot["System"]
                # Update the barplot
                ax1.bar(tempplot["Year"], tempplot["Longueur"], bottom=sommeplot["Longueur"], width=0.5, color=colores[systems.index(system)], label=system)

                # Print the cumulative barplot
                ax2.bar(
                    tempplot["Year"],
                    np.cumsum(tempplot["Longueur"]) / 1000,
                    bottom=np.cumsum(sommeplot["Longueur"]) / 1000,
                    width=0.5,
                    color=colores[systems.index(system)],
                    label=system,
                )

                # Do the sum of the length, and write it in the length column
                sommeplot["Longueur"] = sommeplot["Longueur"] + tempplot["Longueur"]
                # Copy the length of the system in a new column
                sommeplot[systems[systems.index(system)]] = tempplot["Longueur"]

        # Plot mean line
        ax1.axhline(y=somme["Longueur"].mean(), color="red", linestyle="--", label="Moy. annuelle")
        ax1.set_xlabel("Année")
        ax1.set_ylabel("Longueur topographiée (m)")
        ax1.legend(loc="best")
        # Save the histogram
        fig.savefig(graph_name + "_Reseau.pdf")
        plt.close(plt.figure(1))

        # plot the cumulative histogram since the first survey
        ax2.set_xlabel("Année")
        ax2.set_ylabel("Longueur topographiée cumulée (km)")
        ax2.legend(loc="best")
        # Save the cumulative histogram
        fig2.savefig(graph_name + "Cum_Reseau.pdf")
        plt.close(plt.figure(1))

    else:
        # somme = pd.DataFrame(columns = ['Year', 'Longueur'])
        Yr = []
        Lg = []
        for date in range(rangeyear[0], rangeyear[1]):
            lquery = (
                "select sum(LENGTH) from CENTRELINE where TOPO_DATE between '%s-01-01' and '%s-12-31';"  # noqa: UP031
                % (str(date), str(date))
            )
            junk = pd.read_sql_query(lquery, conn)
            ## Depreciated depuis Pandas 2.0
            # somme = somme.append({'Year' : int(date),
            # 				 	  'Longueur' : junk.to_numpy()[0][0]}, ignore_index = True)
            Yr.append(int(date))
            Lg.append(junk.to_numpy()[0][0])

        somme = pd.DataFrame(list(zip(Yr, Lg)), columns=["Year", "Longueur"])

        # plot the histogram since the first survey
        plt.bar(somme["Year"], somme["Longueur"], width=0.5)
        # plot mean
        plt.axhline(y=somme["Longueur"].mean(), color="red", linestyle="--", label="Moy. annuelle")
        plt.xlabel("Année")
        plt.ylabel("Longueur topographiée (m)")
        # Save the histogram
        plt.savefig(graph_name + ".pdf")
        plt.savefig(graph_name + ".png")
        plt.close(plt.figure(1))

        # plot the cumulative histogram since the first survey
        plt.bar(somme["Year"], np.cumsum(somme["Longueur"].fillna(0)) / 1000, width=0.5)
        plt.xlabel("Année")
        plt.ylabel("Longueur topographiée cumulée (km)")
        # Save the cumulative histogram
        plt.savefig(graph_name + "_Cum.pdf")
        plt.savefig(graph_name + "_Cum.png")
        plt.close(plt.figure(1))


#####################################################################################################################################
#                 Bilan topo par années                                                                                             #
#####################################################################################################################################
def bilan_annee(cursor):
    try:
        retour = []

        cursor.execute("""
            select strftime('%Y', TOPO_DATE) as annee
            from CENTRELINE 
            Where TOPO_DATE is not NULL
            order by TOPO_DATE
        """)
        result = cursor.fetchall()

        entetes = ["Année", "Dev.(m)", "Cumul (m)", "Dupl.(m)", "Cumul (m)", "Surf.(m)", "Cumul (m)"]
        cumul = 0.0
        cumul_dpl = 0.0
        cumul_srf = 0.0

        for i in range(6):
            entetes[i] = entetes[i].ljust(globalDat._largeurCol)

        retour.append(entetes)

        # topo sans année
        cursor.execute("""
            select 
                COALESCE( sum(LENGTH), 0), 
                COALESCE (sum(DUPLICATE_LENGTH), 0),
                COALESCE( sum(SURFACE_LENGTH), 0) 
            from CENTRELINE 
            where TOPO_DATE IS NULL 
        """)
        bilan_annee = cursor.fetchall()

        if (len(bilan_annee) >= 1) and ((float(bilan_annee[0][0]) > 0.0) or (float(bilan_annee[0][1]) > 0.0) or (float(bilan_annee[0][2]) > 0.0)):
            ligne = [" - ", " - ", " - ", " - ", " - ", " - ", " - "]

            cumul += bilan_annee[0][0]
            cumul_dpl += bilan_annee[0][1]
            cumul_srf += bilan_annee[0][2]
            ligne[0] = "-"
            ligne[1] = str("{:.2f}".format(bilan_annee[0][0]))  # noqa: UP032
            ligne[2] = str("{:.2f}".format(cumul))  # noqa: UP032
            ligne[3] = str("{:.2f}".format(bilan_annee[0][1]))  # noqa: UP032
            ligne[4] = str("{:.2f}".format(cumul_dpl))  # noqa: UP032
            ligne[5] = str("{:.2f}".format(bilan_annee[0][2]))  # noqa: UP032
            ligne[6] = str("{:.2f}".format(cumul_srf))  # noqa: UP032

            for i in range(6):
                ligne[i] = ligne[i].ljust(globalDat._largeurCol)
            retour.append(ligne)

        #            années standard
        debut = int(result[0][0])
        fin = int(result[len(result) - 1][0])

        plot_explo_years(output_file_name_year, [debut, fin])

        for annee in range(debut, fin + 1, 1):
            cursor.execute(f"""
                select 
                    COALESCE (sum(LENGTH), 0), 
                    COALESCE (sum(DUPLICATE_LENGTH), 0), 
                    COALESCE (sum(SURFACE_LENGTH), 0)
                from CENTRELINE 
                where TOPO_DATE between '{annee}-01-01' and '{annee}-12-31';
            """)
            bilan_annee = cursor.fetchall()

            ligne = [" - ", " - ", " - ", " - ", " - ", " - ", " - "]
            cumul += bilan_annee[0][0]
            cumul_dpl += bilan_annee[0][1]
            cumul_srf += bilan_annee[0][2]
            ligne[0] = str(f"{annee:.0f}")
            ligne[1] = str(f"{bilan_annee[0][0]:.2f}")
            ligne[2] = str(f"{cumul:.2f}")
            ligne[3] = str(f"{bilan_annee[0][1]:.2f}")
            ligne[4] = str(f"{cumul_dpl:.2f}")
            ligne[5] = str(f"{bilan_annee[0][2]:.2f}")
            ligne[6] = str(f"{cumul_srf:.2f}")

            for i in range(6):
                ligne[i] = ligne[i].ljust(globalDat._largeurCol)

            retour.append(ligne)

        return retour  # type: ignore

    except sqlite3.Error as e:
        messageErreur(f"Exécution de la requête (sql_bilan_annee):{Colors.ENDC} {e}")
        return None

    except Exception as e:  # noqa: BLE001
        messageErreur(f"Exécution de sql_bilan_annee:{Colors.ENDC} {e}")

    return None


#####################################################################################################################################
#                 Bilan table série By Réseaux                                                                                      #
#####################################################################################################################################
def bilan_reseaux(cursor):
    retour_totaux = []
    retour_reseaux = []
    retour_visee = []
    retour_sans = []
    retour = []
    liste_entree = []
    maps_length = []

    try:
        ###############################################################################################################
        #  Liste des réseaux
        ###############################################################################################################
        result = sql_liste_reseau(cursor)

        if len(result) > 0:
            for row in result:
                ligne = [" - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - "]

                result_shot = 0
                liste_entree = []

                _result_length = sql_result_length(row, cursor)
                result_length = float(_result_length[0][0])  # type: ignore
                result_shot = int(_result_length[0][1])  # type: ignore

                _result_length_dpl = sql_result_length_dpl(row, cursor)
                result_length_dpl = float(_result_length_dpl[0][0])
                result_shot += int(_result_length_dpl[0][1])

                _result_length_srf = sql_result_length_srf(row, cursor)
                result_length_srf = float(_result_length_srf[0][0])
                result_shot += int(_result_length_srf[0][1])

                reseau = sql_reseau(row, cursor)

                maps_length = sql_maps_length(reseau[0][1], cursor)
                if maps_length is not None:
                    maps_length_pcent = maps_length[0][3] / result_length * 100

                else:
                    maps_length_pcent = 0.0

                _reseau = ", ".join(str(item[0]).strip() for item in reseau if item[0] is not None and str(item[0]).strip())

                if not _reseau:
                    _reseau = f"Réseau {row[0]}"

                elif _reseau == "None":
                    _reseau = ""

                liste_entree = sql_liste_entree_reseau(row, cursor)
                _liste_ent = ", ".join("" if entree[2] is None or str(entree[2]).strip() == "None" else str(entree[2]).strip() for entree in liste_entree)

                if len(_liste_ent) > globalDat._largeurColTete:
                    globalDat._largeurColTete = len(_liste_ent) + 2

                ligne[0] = str(_reseau)
                ligne[1] = str(_liste_ent.ljust(globalDat._largeurColTete))  # Liste Entrées
                ligne[2] = str(len(liste_entree))  # Nre Entrées
                ligne[3] = str(f"{result_length:.2f}")  # Dev.
                ligne[5] = str(f"{result_length_dpl:.2f}")  # Dupl.
                ligne[6] = str(f"{result_length_srf:.2f}")  # Surf.
                ligne[7] = str(result_shot)  # Visées

                altitude_min = sql_altitude_min_reseau(row, cursor)
                ligne[8] = str(altitude_min[0][0])
                ligne[9] = str(f"{altitude_min[0][1]:.2f}")

                altitude_max = sql_altitude_max_reseau(row, cursor)
                ligne[10] = str(altitude_max[0][0])
                ligne[11] = str(f"{altitude_max[0][1]:.2f}")
                ligne[4] = str(f"{altitude_max[0][1] - altitude_min[0][1]:.2f}")
                ligne[12] = f"{maps_length_pcent:.0f}%"

                for i in range(11):
                    ligne[i + 1] = ligne[i + 1].ljust(globalDat._largeurCol)

                retour_reseaux.append(ligne)

        ###############################################################################################################
        #  Liste des visées non raccordées
        ###############################################################################################################
        result_long = sql_liste_free_reseau(cursor, code="NULL")
        if result_long[0][0] is None:
            _result_long = 0.0

        else:
            _result_long = result_long[0][0]

        result_dpl = sql_liste_free_reseau(cursor, code="dpl")
        if result_dpl[0][0] is None:
            _result_dpl = 0.0

        else:
            _result_dpl = result_dpl[0][0]

        result_srf = sql_liste_free_reseau(cursor, code="srf")
        if result_srf[0][0] is None:
            _result_srf = 0.0

        else:
            _result_srf = result_srf[0][0]

        result_count = sql_liste_free_reseau(cursor, "None")
        if result_count[0][0] is None:
            _result_count = 0.0

        else:
            _result_count = result_count[0][0]

        ligne = [" - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - "]
        _liste_ent = "Visée(s) non raccordées"
        _liste_ent = _liste_ent.ljust(globalDat._largeurColTete)
        ligne[0] = " "
        ligne[1] = str(_liste_ent)
        ligne[2] = "0"
        ligne[3] = str(f"{_result_long:.2f}")
        ligne[5] = str(f"{_result_dpl:.2f}")
        ligne[6] = str(f"{_result_srf:.2f}")
        ligne[7] = str(_result_count)

        altitude_min = sql_altitude_min_reseau("NULL", cursor)
        if len(altitude_min) == 0:
            _altitude_min = 0.0
            _altitude_min_name = "None"

        else:
            _altitude_min = altitude_min[0][1]
            _altitude_min_name = str(altitude_min[0][0])

        ligne[8] = str(_altitude_min_name)
        ligne[9] = str(f"{_altitude_min:.2f}")

        altitude_max = sql_altitude_max_reseau("NULL", cursor)
        if len(altitude_max) == 0:
            _altitude_max = 0.0
            _altitude_max_name = "None"

        else:
            _altitude_max = altitude_max[0][1]
            _altitude_max_name = str(altitude_max[0][0])

        ligne[8] = str(_altitude_max_name)
        ligne[9] = str(f"{_altitude_max:.2f}")
        ligne[4] = "-"  # "{:.2f}".format(altitude_max[0][1] - altitude_min[0][1])
        ligne[12] = "-"

        for i in range(11):
            ligne[i + 1] = ligne[i + 1].ljust(globalDat._largeurCol)

        if _result_long != 0 or _result_dpl != 0 or _result_srf != 0 or _result_count != 0:
            retour_visee.append(ligne)

        ###############################################################################################################
        #  Totaux
        ###############################################################################################################
        result_shot = 0

        _result_length = sql_liste_totaux_reseau(cursor, "NULL")
        result_length = float(_result_length[0][0])
        result_shot = int(_result_length[0][1])

        _result_length_dpl = sql_liste_totaux_reseau(cursor, "dpl")
        result_length_dpl = float(_result_length_dpl[0][0])
        result_shot += int(_result_length_dpl[0][1])

        _result_length_srf = sql_liste_totaux_reseau(cursor, "srf")
        result_length_srf = float(_result_length_srf[0][0])
        result_shot += int(_result_length_srf[0][1])

        cursor.execute("""
            -- Bilan table _VISEE_FLAG By entrées
            select 
                ENTREE_ID
                --STATION.NAME
            FROM _VISEE_FLAG	
            JOIN STATION ON _VISEE_FLAG.ENTREE_ID = STATION.ID
            WHERE SERIE_ID >0
            GROUP BY _VISEE_FLAG.ENTREE_ID
        """)
        _result_entrees = cursor.fetchall()

        _total_entrees_topo = len(_result_entrees)

        cursor.execute("""
            SELECT
                SURVEY.ID
                -- SURVEY.PARENT_ID
            FROM SURVEY
            WHERE SURVEY.PARENT_ID =='1';
        """)
        ID = cursor.fetchall()
        maps_length = sql_maps_length(ID[0][0], cursor)

        if maps_length is not None:
            maps_length_pcent = maps_length[0][3] / result_length * 100

        else:
            maps_length_pcent = 0.0

        result2 = sql_liste_entree(cursor)
        _total_entrees_non_topo = len(result2) - _total_entrees_topo  # type: ignore

        if _result_length[0][1] != None:
            ligne = [" - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - "]

            ligne[0] = " "
            ligne[1] = str("Totaux".ljust(globalDat._largeurColTete))  # Liste Entrées
            ligne[2] = str(f"{len(result2):.0f}")  # type: ignore    # Nre Ent.
            ligne[3] = str(f"{result_length:.2f}")  # Dev.
            ligne[5] = str(f"{result_length_dpl:.2f}")  # Dupl.
            ligne[6] = str(f"{result_length_srf:.2f}")  # Surf.
            ligne[7] = str(result_shot)  # Visées

            altitude_min = sql_altitude_min_reseau("None", cursor)
            ligne[8] = str(altitude_min[0][0])
            ligne[9] = str(altitude_min[0][1])

            altitude_max = sql_altitude_max_reseau("None", cursor)
            ligne[10] = str(altitude_max[0][0])
            ligne[11] = str(f"{altitude_max[0][1]:.2f}")
            ligne[4] = str(f"{(altitude_max[0][1] - altitude_min[0][1]):.2f}")
            ligne[12] = f"{maps_length_pcent:.0f}%"

            for i in range(11):
                ligne[i + 1] = ligne[i + 1].ljust(globalDat._largeurCol)

            retour_totaux.append(ligne)

        else:
            _total_entrees_non_topo = 0
            _total_entrees_topo = 0

        ###############################################################################################################
        #  Liste des entrées uniques
        ###############################################################################################################
        cursor.execute("""
            -- Bilan table _VISEE_FLAG By entrées
            select 
                ENTREE_ID,
                STATION.NAME,
                STATION.SURVEY_ID,
                SURVEY.NAME AS Survey_Name,
                SURVEY.TITLE AS Survey_Title 
            FROM _VISEE_FLAG	
            JOIN STATION ON _VISEE_FLAG.ENTREE_ID = STATION.ID
            JOIN SURVEY ON STATION.SURVEY_ID = SURVEY.ID
            WHERE RESEAU_ID ==0 or RESEAU_ID is null and SERIE_ID >0
            GROUP BY _VISEE_FLAG.ENTREE_ID
        """)
        result = cursor.fetchall()

        for row in result:
            ligne = [" - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - "]
            result_shot = 0
            survey = []

            survey = sql_parents_survey(row[2], cursor)

            if len(survey) == 0:  # type: ignore
                _survey = " "

            elif len(survey) >= 3:  # type: ignore
                _survey = survey[len(survey) - 3][2]  # type: ignore

            else:
                print(survey)
                _survey = survey[len(survey) - 1][2]  # type: ignore

            cursor.execute(f"""
                select 
                    COALESCE(round(sum(SHOT.length), 2), 0) as ttl,
                    count(_VISEE_FLAG.ID) as count,
                    STATION_TO.NAME as To_Name	
                from _VISEE_FLAG 
                JOIN SHOT ON SHOT.ID = _VISEE_FLAG.SHOT_ID
                JOIN STATION AS STATION_TO ON SHOT.TO_ID = STATION_TO.ID
                LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                WHERE To_Name!='.' AND To_Name!='-' AND SHOT_FLAG.FLAG is null and _VISEE_FLAG.ENTREE_ID ={row[0]}
            """)
            _result_length = cursor.fetchall()

            result_length = float(_result_length[0][0])
            result_shot = int(_result_length[0][1])

            cursor.execute(f"""
                select 
                    COALESCE(round(sum(SHOT.length), 2), 0) as ttl,
                    count(_VISEE_FLAG.ID) as count,
                    STATION_TO.NAME as To_Name	
                from _VISEE_FLAG 
                JOIN SHOT ON SHOT.ID = _VISEE_FLAG.SHOT_ID
                JOIN STATION AS STATION_TO ON SHOT.TO_ID = STATION_TO.ID
                LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                WHERE To_Name!='.' AND To_Name!='-' AND SHOT_FLAG.FLAG ='dpl' and _VISEE_FLAG.ENTREE_ID ={row[0]}
            """)
            _result_length_dpl = cursor.fetchall()

            result_length_dpl = float(_result_length_dpl[0][0])
            result_shot += int(_result_length_dpl[0][1])

            cursor.execute(f"""
                select 
                    COALESCE(round(sum(SHOT.length), 2), 0) as ttl,
                    count(_VISEE_FLAG.ID) as count,
                    STATION_TO.NAME as To_Name	
                from _VISEE_FLAG 
                JOIN SHOT ON SHOT.ID = _VISEE_FLAG.SHOT_ID
                JOIN STATION AS STATION_TO ON SHOT.TO_ID = STATION_TO.ID
                LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                WHERE To_Name!='.' AND To_Name!='-' AND SHOT_FLAG.FLAG ='srf' and _VISEE_FLAG.ENTREE_ID ={row[0]}
            """)
            _result_length_srf = cursor.fetchall()

            result_length_srf = float(_result_length_srf[0][0])
            result_shot += int(_result_length_srf[0][1])

            maps_length = sql_maps_length(row[0], cursor)
            if maps_length is not None and result_length != 0.0:
                maps_length_pcent = maps_length[0][3] / result_length * 100

            else:
                maps_length_pcent = 0.0

            if result_length_srf == 0.0 and result_length == 0.0 and result_length_dpl == 0.0:
                _total_entrees_non_topo += 1

            else:
                ligne[0] = str(_survey)
                ligne[1] = str(row[4]).ljust(globalDat._largeurColTete)
                ligne[2] = "1"
                ligne[3] = str(f"{result_length:.2f}")  # Dev.
                ligne[5] = str(f"{result_length_dpl:.2f}")  # Dupl.
                ligne[6] = str(f"{result_length_srf:.2f}")  # Surf.
                ligne[7] = str(result_shot)  # Visées

                altitude_min = sql_altitude_min_reseau(row, cursor, entree=True)
                ligne[8] = str(altitude_min[0][0])
                ligne[9] = str(f"{altitude_min[0][1]:.2f}")

                altitude_max = sql_altitude_max_reseau(row, cursor, entree=True)
                ligne[10] = str(altitude_max[0][0])
                ligne[11] = str(f"{altitude_max[0][1]:.2f}")
                ligne[4] = str(f"{(altitude_max[0][1] - altitude_min[0][1]):.2f}")
                ligne[12] = f"{maps_length_pcent:.0f}%"  # type: ignore

                for i in range(11):
                    ligne[i + 1] = ligne[i + 1].ljust(globalDat._largeurCol)

                retour_reseaux.append(ligne)

        ###############################################################################################################
        #  Entrées sans topo
        ###############################################################################################################
        ligne = [" - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - ", " - "]

        if _total_entrees_non_topo >= 1:
            ligne[0] = " "
            ligne[1] = str("Entrée(s) sans topographie".ljust(globalDat._largeurColTete))
            ligne[2] = str(_total_entrees_non_topo)
            ligne[3] = " - "
            ligne[4] = " - "
            ligne[5] = " - "
            ligne[6] = " - "
            ligne[7] = " - "
            ligne[8] = " - "
            ligne[9] = " - "
            ligne[10] = " - "
            ligne[11] = " - "
            ligne[12] = " - "

            for i in range(11):
                ligne[i + 1] = ligne[i + 1].ljust(globalDat._largeurCol)

            retour_sans.append(ligne)

        ###############################################################################################################
        #  Tri et résultats
        ###############################################################################################################
        _corps_retour = []
        lignes_isolees = []
        groupes_tries = []
        COLONNES_TOTAL = (2, 3, 4, 5, 6, 7)  # Colonnes numériques à additionner dans les sous-totaux
        groupes = defaultdict(list)
        entetes = [
            "Réseaux",
            "Entrée(s)",
            "Nbre",
            "Dev.(m)",
            "Prof.(m)",
            "Dupl.(m)",
            "Surf.(m)",
            "Visées",
            "ID Sta.",
            "Alt. min(m)",
            "ID Sta.",
            "Alt. max(m)",
            "Avt. dessin (%)",
        ]
        entetes[0] = entetes[0].ljust(globalDat._largeurColTete)

        for i in range(10):
            entetes[i + 1] = entetes[i + 1].ljust(globalDat._largeurCol)

        for element in retour_reseaux:
            reseau = element[0]

            if reseau is not None and str(reseau).strip():
                groupes[str(reseau).strip()].append(element)

            else:
                lignes_isolees.append(element)

        # Ajouter les lignes sans réseau à la fin, triées par développement
        _corps_retour.extend(sorted(lignes_isolees, key=cle_tri, reverse=True))

        for reseau, lignes in groupes.items():
            lignes_triees = sorted(lignes, key=cle_tri, reverse=True)

            # Une seule ligne : aucun sous-total à calculer
            if len(lignes_triees) == 1:
                valeur_tri = valeur_numerique(lignes_triees[0][3])
                groupes_tries.append({"reseau": reseau, "total": None, "lignes": lignes_triees, "valeur_tri": valeur_tri})
                continue

            # Plusieurs lignes : calcul du sous-total
            sous_total = list(lignes_triees[0])

            for colonne in COLONNES_TOTAL:
                total = sum(valeur_numerique(ligne[colonne]) or 0 for ligne in lignes_triees)
                sous_total[colonne] = str(total)

            sous_total[0] = "*" + str(sous_total[0]) + "*"
            sous_total[1] = "*-*"
            sous_total[2] = f"*{sous_total[2][:-2]}*"
            sous_total[4] = f"*{format_french_number(sous_total[4])}*"
            sous_total[5] = f"*{format_french_number(sous_total[5])}*"
            sous_total[6] = f"*{format_french_number(sous_total[6])}*"
            sous_total[7] = f"*{sous_total[7][:-2]}*"
            sous_total[8] = " "
            sous_total[9] = " "
            sous_total[10] = " "
            sous_total[11] = " "
            sous_total[12] = " "

            valeur_tri = valeur_numerique(sous_total[3])
            groupes_tries.append({"reseau": reseau, "total": sous_total, "lignes": lignes_triees, "valeur_tri": valeur_tri})

        # Trier les groupes selon leur développement total décroissant
        groupes_tries.sort(key=lambda groupe: groupe["valeur_tri"] if groupe["valeur_tri"] is not None else float("-inf"), reverse=True)

        # Construire le résultat final : détails puis sous-total si nécessaire
        for groupe in groupes_tries:
            _corps_retour.extend(groupe["lignes"])

            if groupe["total"] is not None:
                groupe["total"][3] = f"*{format_french_number(groupe['total'][3])}*"
                _corps_retour.append(groupe["total"])

        if len(retour_visee) > 0:
            retour += retour_visee

        if len(retour_sans) > 0:
            retour += retour_sans

        # Tri indépendant des lignes de retour
        _corps_retour2 = sorted(retour, key=cle_tri, reverse=True)

        # Résultat final
        _retour = [entetes] + retour_totaux + _corps_retour + _corps_retour2

        # print("\nRetour")
        # print("\n".join(f"[{i:03}] {str(ligne).replace(' ', '')}" for i, ligne in enumerate(_retour)))

        return _retour  # type: ignore

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la requête (Bilan_reseaux):{Colors.ENDC} {e}")
        return retour


#####################################################################################################################################
#####################################################################################################################################
#                                                                                                                                   #
#                                                           Main                                                                    #
#                                                                                                                                   #
#####################################################################################################################################
#####################################################################################################################################
if __name__ == "__main__":
    # globalDat._largeurColTete = 40
    # globalDat._largeurCol = 20
    # globalDat.avt_compteur = 0
    # globalDat.error_count = 0
    # globalDat.warning_count = 0
    visee_suprimmees = [0.0, 0.0, 0.0, 0]  # Lg, Lg dpl, Lg surf
    input_file_name = ""
    outputs_path = "./Test/"
    inputs_path = "./Test/"

    # if not os.path.exists(outputs_path): os.makedirs(outputs_path)

    if os.name == "posix":
        os.system("clear")  # Linux, MacOS

    elif os.name == "nt":
        os.system("cls")  # Windows

    else:
        print("\n" * 100)

    maintenant = datetime.now()  # noqa: DTZ005

    #################################################################################################
    # Parse arguments                                                                               #
    #################################################################################################
    parser = argparse.ArgumentParser(
        description=f"{Colors.HEADER}Calcul des statistiques par entrées d'une BD Therion", formatter_class=argparse.RawTextHelpFormatter
    )
    parser.print_help = colored_help.__get__(parser)
    parser.add_argument(
        "--option",
        default="sync",
        choices=["sync", "update", "test"],
        help=(
            "Options d'execution de pyThStat.py\nsync\t-> Synchronisation des données depuis une nouvelle base de données (défaut)\n"
            "update\t-> Mise à jour des statistiques de la base de données\n"
        ),
    )

    parser.add_argument("--file", help="Chemin vers le fichier SQL d'entrée (par défaut : fenêtre de choix)")
    parser.epilog = f"{Colors.HEADER}Pour générer fichier sql, commande therion dans .thconfig -> {Colors.ENDC}export database -o Outputs/database.sql"

    # Analyser les arguments de ligne de commande
    args = parser.parse_args()

    if not args.file:  # Si aucun fichier n'est fourni en ligne de commande, ouvrir une fenêtre Tkinter pour sélectionner un fichier
        # input_file = "rabbit.sql"                        # Erreur car pas de point fix ou d'entrée python
        # input_file_name = inputs_path + input_file

        root = tk.Tk()
        root.withdraw()  # Cacher la fenêtre principale de Tkinter
        input_file_name = filedialog.askopenfilename(title="Sélectionnez le fichier SQL", filetypes=(("Fichiers SQL", "*.sql"), ("Tous les fichiers", "*.*")))

        if not input_file_name:
            print(f"{Colors.ERROR}Aucun fichier sélectionné. Le programme va se terminer.")
            sys.exit()

        outputs_path = os.path.dirname(input_file_name) + "/"
        input_file = os.path.basename(input_file_name)

    else:  # Si le fichier est fourni en ligne de commande
        input_file_name = args.file
        # print("Le paramètre fourni est:", input_file_name)
        if os.path.isfile(input_file_name) is False:
            print(f"{Colors.ERROR}Erreur : fichier {Colors.ENDC}{input_file_name}{Colors.ERROR} inexistant{Colors.ENDC}")
            print(f"{Colors.ERROR}Commande : {Colors.ENDC}python pyThStat.py -file votre_fichier_therion.sql")
            sys.exit()

        else:
            outputs_path = os.path.dirname(input_file_name) + "/"
            input_file = os.path.basename(input_file_name)
            if os.name == "posix":
                os.system("clear")  # Linux, MacOS

            elif os.name == "nt":
                os.system("cls")  # Windows

            else:
                print("\n" * 100)

    # outputfolder = outputs_path + "Stats_" + input_file[:-4] + "_" + maintenant.strftime("%Y-%m-%d") + "/"
    outputfolder = outputs_path + input_file[:-4] + "_Stats" + "/"

    if not os.path.exists(outputfolder):
        os.makedirs(outputfolder)

    output_file_name_log = outputfolder + input_file[:-4] + "_log.log"
    output_file_name = outputfolder + input_file[:-4] + "_stats"
    output_file_name_rose = outputfolder + input_file[:-4] + "_rose"
    output_file_name_histo = outputfolder + input_file[:-4] + "_histo"
    output_file_name_year = outputfolder + input_file[:-4] + "_year"
    output_file_name_readme = outputfolder + input_file[:-4] + "_readme"
    imported_database = outputfolder + input_file[:-4] + "_stats.db"

    output_file_md = os.path.join(os.path.dirname(input_file_name), globalDat.outputFilename)

    log = setup_logger(output_file_name_log, globalDat.debug_log)

    #################################################################################################
    # titre                                                                                         #
    #################################################################################################

    ligne = "═" * 116
    _titre = [
        f"{Colors.BOLD}╔{ligne}╗{Colors.BOLD2}",
        f"{Colors.BOLD}║ Calcul des statistiques par entrées d'une BD {Colors.BOLD2}Therion ",
        f"{Colors.BOLD}║       Script pyThStat.py par : {Colors.BOLD2}alexandre_pont@yahoo.fr  ",
        f"{Colors.BOLD}║       Version : {Colors.BOLD2}{globalDat.Version}  ",
        f"{Colors.BOLD}║       Fichier source : {Colors.BOLD2}{safe_relpath(input_file_name)}  ",
        f"{Colors.BOLD}║       Dossier destination : {Colors.BOLD2}{safe_relpath(outputfolder)}  ",
        f"{Colors.BOLD}║       Date : {Colors.BOLD2}{maintenant.strftime('%Y-%m-%d %Hh%Mm%Ss')}  ",
        f"{Colors.BOLD}║       Mode : {Colors.BOLD2}{args.option}",
        f"{Colors.BOLD}╚{ligne}╝{Colors.BOLD2}",
    ]

    log.info(_titre[0])
    for i in range(7):
        log.info(_titre[i + 1].ljust(137) + f"{Colors.BOLD}║{Colors.BOLD2}")

    log.info(_titre[8])

    titre = [ligne.replace(f"{Colors.BOLD}", "").replace(f"{Colors.BOLD2}", "") for ligne in _titre]

    if args.option == "sync":
        importation_sql_data(input_file_name)
        conn = sqlite3.connect(imported_database)  # Connexion à la base de données SQLite
        cursor = conn.cursor()
        construction_tables(cursor)
        sql_optimisation(cursor)
        calcul_stats(output_file_name, output_file_md, cursor, input_file[:-4])
        markdown_to_pdf.convert_file(
            markdown_file=output_file_md + ".md",
            output_pdf=output_file_name_readme + ".pdf",
            page_size=globalDat.PAGE_SIZE,
            margin=globalDat.MARGIN,
            page_numbers=True,
        )

    elif args.option == "update":
        conn = sqlite3.connect(imported_database)  # Connexion à la base de données SQLite
        cursor = conn.cursor()
        calcul_stats(output_file_name, output_file_md, cursor, input_file[:-4])
        markdown_to_pdf.convert_file(
            markdown_file=output_file_md + ".md",
            output_pdf=output_file_name_readme + ".pdf",
            page_size=globalDat.PAGE_SIZE,
            margin=globalDat.MARGIN,
            page_numbers=True,
        )
        # log.debug(f"Fichiers MD et PDF créés : {Colors.ENDC}{safe_relpath(result)}")

    elif args.option == "test":
        conn = sqlite3.connect(imported_database)  # Connexion à la base de données SQLite
        cursor = conn.cursor()
        value = sql_shot_full_name("16883", cursor)
        print(value)

    conn.close()

    duree = datetime.now() - maintenant  # noqa: DTZ005
    jours, secondes = divmod(duree.seconds, 86400)  # 86400 secondes dans une journée
    heures, secondes = divmod(secondes, 3600)  # 3600 secondes dans une heure
    minutes, secondes = divmod(secondes, 60)  # 60 secondes dans une minute

    if duree.seconds > 3600:
        duree_formatee = f"{heures:02d}{Colors.ENDC}(h){Colors.ENDC}{minutes:02d}{Colors.ENDC}(m){Colors.ENDC}{secondes:02d}{Colors.ENDC}(s)"

    elif duree.seconds > 60:
        duree_formatee = f"{minutes:02d}{Colors.ENDC}(m){Colors.ENDC}{secondes:02d}{Colors.ENDC}(s)"

    else:
        duree_formatee = f"{secondes:02d}{Colors.ENDC}(s)"

    if globalDat.warning_count != 0:
        log.warning(f"Execution terminée avec {Colors.ENDC}{globalDat.warning_count}{Colors.WARNING} warning, vérifier le log")

    if globalDat.error_count == 0:
        log.info(f"Execution terminée sans erreur en {Colors.ENDC}{duree_formatee}{Colors.INFO}")

    else:
        log.warning(
            f"Execution terminée avec {Colors.ENDC}{globalDat.error_count}{Colors.WARNING} erreurs en {Colors.ENDC}{duree_formatee}{Colors.WARNING}, vérifier le log"
        )
