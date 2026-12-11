"""
!#############################################################################################
!#                                                                                           #
!#                       General sql request for pythStat.py                                 #
!#                                                                                           #
!#############################################################################################

Alex 2026 11 10
"""

import logging
import sqlite3

import Lib.global_data as globalDat
from Lib.general_fonctions import Colors, messageErreur

log = logging.getLogger("Logger")


#####################################################################################################################################
#           Requête : création des tables                                                                                           #
#####################################################################################################################################
def sql_init_table(cursor):
    cursor.execute("DROP TABLE IF EXISTS _JONCTION")  # Créer et initialiser une nouvelle table de jonctions
    cursor.execute("""
            CREATE TABLE _JONCTION (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                STATION_ID INTEGER, 
                SERIE_ID INTEGER,
                SERIE_RANG INTEGER,
                SERIE_ENT INTEGER,
                STATION_ENT INTEGER,
                SERIE_JONC INTEGER,
                STATION_JONC INTEGER,
                STATION_TYPE varchar(4),
                ENTREE_ID INTEGER,
                RESEAU_ID INTEGER
                )
            """)
    cursor.execute("select STATION.ID from STATION")

    results = cursor.fetchall()

    Next_Station_ID = cursor.fetchall()  # Pour forcer le type
    cursor.executemany("INSERT INTO _JONCTION (STATION_ID) VALUES (?)", results)

    cursor.execute("DROP TABLE IF EXISTS _SERIE")  # Créer et initialiser une nouvelle table des Series
    cursor.execute("""
            CREATE TABLE _SERIE (
                SERIE_ID INTEGER PRIMARY KEY AUTOINCREMENT,
                SERIE_DEP_ID INTEGER,
                STATION_DEP_ID INTEGER,
                SERIE_ARR_ID INTEGER,
                STATION_ARR_ID INTEGER,
                SERIE_NBRE_SHOT INTEGER,
                SERIE_LENGHT REAL,
                SERIE_LENGHT_SURFACE REAL,
                SERIE_LENGHT_DUPLICATE REAL,
                DIRECTION INTEGER,
                STATION_ENT_ID INTEGER,
                RESEAU_ID INTEGER)
            """)
    Current_Serie_ID = cursor.lastrowid

    cursor.execute("DROP TABLE IF EXISTS _RESEAU")
    cursor.execute("""
            CREATE TABLE _RESEAU (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                RESEAU_ID INTEGER,
                STATION_JONC INTEGER,
                ENT_1 INTEGER,
                ENT_2 INTEGER,
                RESEAU_NAME,
                RESEAU_SURVEY_ID)
            """)
    return Current_Serie_ID, Next_Station_ID


#####################################################################################################################################
#           Requête : création des tables suite                                                                                     #
#####################################################################################################################################
def sql_init_table_suite(cursor):

    cursor.execute("DROP TABLE IF EXISTS _VISEE_FLAG")  # Créer et initialiser une nouvelle table _VISEE_FLAG (suivi des visées lues)
    cursor.execute("""
            CREATE TABLE _VISEE_FLAG (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                SHOT_ID INTEGER,
                SERIE_ID INTEGER,
                ENTREE_ID INTEGER,
                RESEAU_ID INTEGER,
                SERIE_RANG INTEGER
                )
            """)
    cursor.execute("select SHOT.ID from SHOT")
    results = cursor.fetchall()
    cursor.executemany("INSERT INTO _VISEE_FLAG (SHOT_ID) VALUES (?)", results)  # type: ignore

    log.info("Création de l'index des tables principales et optimisation de la mémoire")

    cursor.execute("CREATE INDEX INDEX_JONCTION_STATION_ID ON _JONCTION(STATION_ID)")
    cursor.execute("PRAGMA index_list(SHOT)")

    return cursor.fetchall(), results


#####################################################################################################################################
#           Requête : parents d'une survey                                                                                          #
#####################################################################################################################################
def sql_parents_survey(ID, cursor):

    sql_query = f"""
        WITH RECURSIVE PARENTS AS (
            SELECT ID, PARENT_ID, NAME, TITLE
            FROM SURVEY
            WHERE ID = {ID}

            UNION ALL

            SELECT SURVEY.ID, SURVEY.PARENT_ID, SURVEY.NAME, SURVEY.TITLE
            FROM SURVEY AS SURVEY
            INNER JOIN PARENTS AS PARENTS ON SURVEY.ID = PARENTS.PARENT_ID
            WHERE PARENTS.PARENT_ID <> 0
        )
        SELECT ID AS SURVEY_ID, NAME, TITLE
        FROM PARENTS
        WHERE ID <> {ID}; 
        """

    try:
        cursor.execute(sql_query)
        result_ent = cursor.fetchall()

        if len(result_ent) == 0:
            messageErreur(f"Attention aucun parents à l'ID {Colors.ENDC}{ID}")

        return result_ent

    except sqlite3.Error as e:
        messageErreur(f"Lors de l'exécution de la requête (sql_parents_survey):{Colors.ENDC} {e}")
        return None


#####################################################################################################################################
#           Requête : Longueur totale des maps {ID}                                                                                 #
#####################################################################################################################################
def sql_maps_length(ID, cursor):
    sql_query = f"""
                -- Requête pour obtenir les Longueurs de profondeurs par Maps
                SELECT
                    SURVEY.ID,
                    -- SURVEY.PARENT_ID,
                    -- SURVEY.NAME,
                    -- SURVEY.FULL_NAME,
                    SURVEY.TITLE as Survey_Title,
                    MAPS.TITLE as Maps_Title,
                    --- MAPS.PROJID,
                    MAPS.length,
                    MAPS.DEPTH
                FROM SURVEY
                LEFT JOIN MAPS
                    ON MAPS.SURVEY_ID = SURVEY.ID
                WHERE MAPS.PROJID == '1' and SURVEY_ID =='{ID}'
                ORDER BY MAPS.LENGTH DESC; 
                 """

    try:
        cursor.execute(sql_query)
        result_ent = cursor.fetchall()

        if len(result_ent) == 0:
            # globalDat.error_count += 1
            log.debug(f"Attention aucune longueur dans la table des Maps pour SURVEY_ID {Colors.ENDC}{ID}")
            return None

        else:
            log.debug(f"Table des Maps SURVEY_ID : {Colors.ENDC}{ID}{Colors.DEBUG}, longueur: {Colors.ENDC}{(result_ent)}")

        return result_ent

    except sqlite3.Error as e:
        messageErreur(f"Lors de l'exécution de la requête (sql_maps_length):{Colors.ENDC} {e}")
        return None


#####################################################################################################################################
#           Requête : Longueur totale des centerlines                                                                               #
#####################################################################################################################################
def sql_centerline_length(cursor):
    sql_query = """
                Select 
                       round(sum(LENGTH), 2) as Lg,
                       round(sum(DUPLICATE_LENGTH),2) as Duplicate,
                       round(sum(SURFACE_LENGTH),2) as Surface
                       -- round(sum(LENGTH) + sum(DUPLICATE_LENGTH), 2)  as Total
                from CENTRELINE length 
                 """

    try:
        cursor.execute(sql_query)
        result_ent = cursor.fetchall()

        if len(result_ent) == 0:
            messageErreur("Attention aucune longueur dans le table des CENTRELINE")

        else:
            log.info(f"Table des CENTRELINE, longueur: {Colors.ENDC}{(result_ent)}")

        return result_ent

    except sqlite3.Error as e:
        messageErreur(f"Lors de l'exécution de la requête (sql_centerline_length):{Colors.ENDC} {e}")
        return None


#####################################################################################################################################
#           Requête : Table des entrées  (Liste des entrées avec coordonnées)                                                       #
#####################################################################################################################################
def sql_liste_entree(cursor):
    sql_query = """
                    select 
                        STATION.ID, 
                        STATION.NAME, 
                        /*SURVEY.NAME, SURVEY.PARENT_ID, SURVEY.FULL_NAME, SURVEY.TITLE,*/ 
                        round(STATION.X, 1), 
                        round(STATION.Y, 1), 
                        round(STATION.Z, 1) 
                        /*, STATION_FLAG.FLAG , count(STATION.NAME) AS Nombre_Occurrences */
                    from STATION 
                    join STATION_FLAG on STATION_FLAG.STATION_ID = STATION.ID
                    join SURVEY on SURVEY.ID = STATION.SURVEY_ID
                    where STATION_FLAG.FLAG='ent' or STATION_FLAG.FLAG='fix' --and STATION.ID = 28548
                    group by STATION.NAME , STATION.Y, STATION.Z 
                    order by STATION.NAME ASC 
                """

    try:
        cursor.execute(sql_query)
        result_ent = cursor.fetchall()
        # cursor.execute(sql_query)
        # result_fix = cursor.fetchall()
        if len(result_ent) == 0:
            globalDat.warning_count += 1
            log.warning("Attention aucune entrée ou point fix comptabilisé")

        else:
            log.info(f"Table des STATION entrée et fix, nbre: {Colors.ENDC}{len(result_ent)}")

        return result_ent

    except sqlite3.Error as e:
        messageErreur(f"Lors de l'exécution de la requête 4 (sql_liste_entree):{Colors.ENDC} {e}")

        return None


#####################################################################################################################################
#              Requête : Table des séries vides                                                                                     #
#####################################################################################################################################
def sql_serie_vides(cursor):
    sql_query5 = """
                 SELECT *                          
                    FROM _SERIE
                 WHERE _SERIE.SERIE_NBRE_SHOT = -1"""

    try:
        cursor.execute(sql_query5)  # Exécution de la requête SQL
        retour = cursor.fetchall()
        # if len(retour) == 0 :
        #     print(f"Aucune séries vides {len(retour)}")
        return retour

    except sqlite3.Error as e:
        messageErreur(f"Lors de l'exécution de la requête (sql_serie_vides): {Colors.ENDC}{e}")
        return None


#####################################################################################################################################
#              Requête : Table des séries vides                                                                                     #
#####################################################################################################################################
def sql_shot_full_name(station, cursor):
    try:
        sql_query = f"""
                        SELECT
                            s.ID              AS shot_id,
                            st_from.NAME      AS from_name, 
                            st_to.NAME        AS to_name, 
                            sv.FULL_NAME      AS survey_full_name
                        FROM SHOT s
                        JOIN CENTRELINE c
                            ON c.ID = s.CENTRELINE_ID
                        JOIN SURVEY sv
                            ON sv.ID = c.SURVEY_ID
                        JOIN STATION st_from
                            ON st_from.ID = s.FROM_ID 
                        JOIN STATION st_to
                            ON st_to.ID = s.TO_ID 	
                        WHERE s.ID = {station};
                    """

        cursor.execute(sql_query)  # Exécution de la requête SQL
        retour = cursor.fetchall()

        if len(retour) == 0:
            globalDat.warning_count += 1
            log.warning(f"Aucune information sur la station ID (sql_shot_full_name){Colors.ENDC}{station}")
            return ""

        return f"{retour[0][1]} {retour[0][2]} @ {retour[0][3]}"

    except sqlite3.Error as e:
        messageErreur(f"Lors de l'exécution de la requête (sql_shot_full_name): {Colors.ENDC}{e}")
        return ""


#####################################################################################################################################
#               Requête: From_To (recherche si il y a un départ dans le sens From vers To depuis la station Current_Station_ID)     #
#####################################################################################################################################
def sql_station_depart(station, cursor):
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
                            -- SHOT_FLAG.FLAG as Type_Flag
                            SHOT.ID 
                        FROM SHOT  
                        JOIN _JONCTION ON SHOT.TO_ID = _JONCTION.STATION_ID
                        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                        WHERE SHOT.FROM_ID =  {station} AND _JONCTION.STATION_TYPE IS NULL
                        -- AND ( SELECT SHOT.TO_ID FROM SHOT WHERE SHOT.FROM_ID = TO_ID_RESULT)
            """)
        retour = cursor.fetchall()
        # if len(retour) == 0 : print(f"Aucun départ depuis la station: {station}")
        return retour

    except sqlite3.Error as e:
        messageErreur(f"Lors de l'exécution de la requête (sql_station_depart), code:{Colors.ENDC} {e}")
        return None


#####################################################################################################################################
#              Requête : To_From (recherche si il y a un départ dans le sens To vers From depuis la station Current_Station_ID)     #
#####################################################################################################################################
def sql_station_arrivee(station, cursor):
    try:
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
                        JOIN _JONCTION ON SHOT.FROM_ID = _JONCTION.STATION_ID
                        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                        WHERE SHOT.TO_ID = {station} AND _JONCTION.STATION_TYPE IS NULL
                        --AND ( SELECT _JONCTION.STATION_TYPE FROM _JONCTION WHERE SHOT.TO_ID = FROM_ID_RESULT 
                    """)
        retour = cursor.fetchall()
        # if len(retour) == 0 print(f"Aucune arrivée depuis  la station: {station}")
        return retour

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la requête 7 (sql_station_arrivee) code:{Colors.ENDC} {e}")
        return None


#####################################################################################################################################
#                Bilan table série                                                                                                  #
#####################################################################################################################################
def sql_bilan_serie(cursor):
    try:
        cursor.execute("""
                        -- Bilan table série
                        select 
                            --STATION.NAME,
                            -- sum(_SERIE.SERIE_LENGHT) as Total,
                            round(sum(_SERIE.SERIE_LENGHT) - sum(_SERIE.SERIE_LENGHT_SURFACE)- sum(_SERIE.SERIE_LENGHT_DUPLICATE), 2) as Long,
                            round(sum(_SERIE.SERIE_LENGHT_DUPLICATE),2) as Duplicate, 
                            round(sum(_SERIE.SERIE_LENGHT_SURFACE),2) as Surface, 
                            sum(_SERIE.SERIE_NBRE_SHOT) as Nbre_Shot,
                            COUNT(*) AS Nbre_serie
                        FROM _SERIE	
                        JOIN STATION ON _SERIE.STATION_ENT_ID = STATION.ID
                        """)
        retour = cursor.fetchall()
        return retour

    except sqlite3.Error as e:
        messageErreur(f"Erreur lors de l'exécution de la requête 11 (sql_bilan_serie):{Colors.ENDC} {e}")
        return None


#####################################################################################################################################
#            Optimisation, création des indexes                                                                                     #
#####################################################################################################################################
def sql_optimisation(cursor):
    """
    Création des index d’optimisation pour les requêtes de synthèse Therion.
    Compatible SQLite / PostgreSQL / MySQL.

    Parameters
    ----------
    cursor : DB cursor
        Curseur SQL actif
    verbose : bool
        Affiche les index créés
    """

    try:
        indexes = [
            # _SERIE
            (
                "idx_serie_reseau",
                """
                CREATE INDEX IF NOT EXISTS idx_serie_reseau
                ON _SERIE (RESEAU_ID)
            """,
            ),
            (
                "idx_serie_station",
                """
                CREATE INDEX IF NOT EXISTS idx_serie_station
                ON _SERIE (STATION_ENT_ID)
            """,
            ),
            (
                "idx_serie_reseau_station",
                """
                CREATE INDEX IF NOT EXISTS idx_serie_reseau_station
                ON _SERIE (RESEAU_ID, STATION_ENT_ID)
            """,
            ),
            # STATION
            (
                "idx_station_survey",
                """
                CREATE INDEX IF NOT EXISTS idx_station_survey
                ON STATION (SURVEY_ID)
            """,
            ),
            # SURVEY
            (
                "idx_survey_parent",
                """
                CREATE INDEX IF NOT EXISTS idx_survey_parent
                ON SURVEY (PARENT_ID)
            """,
            ),
        ]

        for name, sql in indexes:
            cursor.execute(sql)

        return

    except Exception as e:  # noqa: BLE001
        messageErreur(f"Erreur lors de l'exécution de la requête (sql_optimisation):{Colors.ENDC} {e}")
        return


#####################################################################################################################################
#                 Nom de base de la base de donnée                                                                                  #
#####################################################################################################################################
def sql_base_name(cursor):
    try:
        cursor.execute("""
            SELECT 
                SURVEY.TITLE
            FROM SURVEY
            WHERE PARENT_ID = 1
        """)
        result = cursor.fetchall()

        return str(result[0][0])

    except sqlite3.Error as e:
        messageErreur(f"Exécution de la requête (sql_base_name):{Colors.ENDC} {e}")
        return None

    except Exception as e:  # noqa: BLE001
        messageErreur(f"Exécution de sql_base_name:{Colors.ENDC} {e}")

    return None


#####################################################################################################################################
#                 Développement d'un reseau                                                                                         #
#####################################################################################################################################
def sql_result_length(row, cursor):
    cursor.execute(f"""
        select 
            COALESCE(round(sum(SHOT.length), 2), 0) as ttl,
            count(_VISEE_FLAG.ID) as count,
            STATION_TO.NAME as To_Name	
        from _VISEE_FLAG 
        JOIN SHOT ON SHOT.ID = _VISEE_FLAG.SHOT_ID
        JOIN STATION AS STATION_TO ON SHOT.TO_ID = STATION_TO.ID
        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
        WHERE To_Name!='.' AND To_Name!='-' AND SHOT_FLAG.FLAG is null and _VISEE_FLAG.RESEAU_ID ={row[0]}
    """)

    return cursor.fetchall()


#####################################################################################################################################
#                 Développement dupliqué d'un reseau                                                                                #
#####################################################################################################################################
def sql_result_length_dpl(row, cursor):
    cursor.execute(f"""
        select 
            COALESCE(round(sum(SHOT.length), 2), 0) as ttl,
            count(_VISEE_FLAG.ID) as count,
            STATION_TO.NAME as To_Name	
        from _VISEE_FLAG 
        JOIN SHOT ON SHOT.ID = _VISEE_FLAG.SHOT_ID
        JOIN STATION AS STATION_TO ON SHOT.TO_ID = STATION_TO.ID
        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
        WHERE To_Name!='.' AND To_Name!='-' AND SHOT_FLAG.FLAG ='dpl' and _VISEE_FLAG.RESEAU_ID ={row[0]}
    """)
    return cursor.fetchall()


#####################################################################################################################################
#                 Développement surface d'un reseau                                                                                 #
#####################################################################################################################################
def sql_result_length_srf(row, cursor):
    cursor.execute(f"""
        select 
            COALESCE(round(sum(SHOT.length), 2), 0) as ttl,
            count(_VISEE_FLAG.ID) as count,
            STATION_TO.NAME as To_Name	
        from _VISEE_FLAG 
        JOIN SHOT ON SHOT.ID = _VISEE_FLAG.SHOT_ID
        JOIN STATION AS STATION_TO ON SHOT.TO_ID = STATION_TO.ID
        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
        WHERE To_Name!='.' AND To_Name!='-' AND SHOT_FLAG.FLAG ='srf' and _VISEE_FLAG.RESEAU_ID ={row[0]}
    """)
    return cursor.fetchall()


#####################################################################################################################################
#                 Nom d'un réseau                                                                                                   #
#####################################################################################################################################
def sql_reseau(row, cursor):
    cursor.execute(f""" 
                    SELECT DISTINCT
                        _RESEAU.RESEAU_NAME,
                        _RESEAU.RESEAU_SURVEY_ID
                    FROM _RESEAU
                    WHERE _RESEAU.RESEAU_ID ={row[0]};
                """)
    return cursor.fetchall()


#####################################################################################################################################
#                 Liste les entrées d'un réseau                                                                                     #
#####################################################################################################################################
def sql_liste_entree_reseau(row, cursor):
    cursor.execute(f""" 
        -- Liste des entrée dans la table _RESEAU 
        SELECT 
            --_RESEAU.ENT_1 AS ENT_ID,
            --_RESEAU.RESEAU_ID,
            STATION.NAME,
            SURVEY.NAME AS Survey_Name,
            SURVEY.TITLE AS Survey_Title 
            --STATION.Z
        FROM _RESEAU 
        JOIN STATION ON _RESEAU.ENT_1 = STATION.ID
        JOIN SURVEY ON STATION.SURVEY_ID = SURVEY.ID
        WHERE RESEAU_ID = {row[0]}
        UNION --ALL
        SELECT 
            --_RESEAU.ENT_2 AS ENT_ID,
            --_RESEAU.RESEAU_ID,
            STATION.NAME,
            SURVEY.NAME AS Survey_Name,
            SURVEY.TITLE AS Survey_Title 
            --STATION.Z
        FROM _RESEAU
        JOIN STATION ON _RESEAU.ENT_2 = STATION.ID
        JOIN SURVEY ON STATION.SURVEY_ID = SURVEY.ID 
        WHERE RESEAU_ID =  {row[0]}
        GROUP BY STATION.NAME
        ORDER BY STATION.NAME 
        --ORDER BY STATION.Z DESC
    """)
    return cursor.fetchall()


#####################################################################################################################################
#                 Requête pour rechercher le point bas d'un réseau / entrée                                                         #
#####################################################################################################################################
def sql_altitude_min_reseau(row, cursor, entree=False):
    if row == "NULL":
        filtre = "WHERE _JONCTION.RESEAU_ID = NULL"

    elif row == "None":
        filtre = ""

    else:
        filtre = f"WHERE _JONCTION.RESEAU_ID = {row[0]}"

    if entree:
        filtre = f"WHERE _JONCTION.ENTREE_ID = {row[0]}"

    cursor.execute(f""" 
        -- Requête pour rechercher le point bas d'un réseau / entrée
        SELECT
            STATION.name,
            STATION.Z as Min
        from STATION 
        join (
            select Min(STATION.Z) as Val_Min
            from STATION
            join _JONCTION on STATION.ID = _JONCTION.STATION_ID
            {filtre}
        ) min on STATION.Z = min.Val_Min
        LIMIT 1
    """)
    return cursor.fetchall()


#####################################################################################################################################
#                 Requête pour rechercher le point haut d'un réseau / entrée                                                        #
#####################################################################################################################################
def sql_altitude_max_reseau(row, cursor, entree=False):
    if row == "NULL":
        filtre = "WHERE _JONCTION.RESEAU_ID = NULL"

    elif row == "None":
        filtre = ""

    else:
        filtre = f"WHERE _JONCTION.RESEAU_ID = {row[0]}"

    if entree:
        filtre = f"WHERE _JONCTION.ENTREE_ID = {row[0]}"

    cursor.execute(f""" 
        -- Requête pour rechercher le point haut  d'un réseau / entrée
        SELECT
            STATION.name,
            STATION.Z as Max
        from STATION 
        join (
            select Max(STATION.Z) as Val_Max
            from STATION
            join _JONCTION on STATION.ID = _JONCTION.STATION_ID
            {filtre}
        ) max on STATION.Z = max.Val_Max
        LIMIT 1
    """)
    return cursor.fetchall()


#####################################################################################################################################
#                 Requête pour lister les réseaux                                                                                   #
#####################################################################################################################################
def sql_liste_reseau(cursor):
    cursor.execute("""
        -- Bilan table série By Réseaux
        select 
            --SURVEY_RESEAU.TITLE as Réseau,
            --SURVEY_RESEAU.NAME,
            --SURVEY_RESEAU.ID,
            RESEAU_ID,
            --STATION.NAME as Nom,
            -- sum(_SERIE.SERIE_LENGHT) as Total,
            round(sum(_SERIE.SERIE_LENGHT) - sum(_SERIE.SERIE_LENGHT_SURFACE)- sum(_SERIE.SERIE_LENGHT_DUPLICATE), 2) as Long,
            round(sum(_SERIE.SERIE_LENGHT_DUPLICATE),2) as Duplicate, 
            round(sum(_SERIE.SERIE_LENGHT_SURFACE),2) as Surface, 
            sum(_SERIE.SERIE_NBRE_SHOT) as Nbre_Shot,
            SURVEY_JONCTION.ID
            --COUNT(*) AS Nbre_serie
            --round(max(STATION.Z),2) as Max_Z,
            --round(min(STATION.Z),2) as Min_Z,
            --max(STATION.Z) - min(STATION.Z) as Delta_Z
        FROM _SERIE	
        JOIN STATION ON _SERIE.STATION_ENT_ID = STATION.ID
        JOIN SURVEY AS SURVEY_JONCTION ON STATION.SURVEY_ID = SURVEY_JONCTION.ID
        JOIN SURVEY AS SURVEY_RESEAU ON SURVEY_JONCTION.PARENT_ID = SURVEY_RESEAU.ID
        WHERE RESEAU_ID is not NULL and RESEAU_ID !=0
        GROUP BY _SERIE.RESEAU_ID
        ORDER BY Long DESC
    """)
    return cursor.fetchall()


#####################################################################################################################################
#                 Requête Liste des visées non raccordées                                                                           #
#####################################################################################################################################
def sql_liste_free_reseau(cursor, code="NULL"):

    if code == "NULL" or code == "dpl" or code == "srf":
        filtre = f"and SHOT_FLAG.FLAG is '{code}'"

    elif code == "None":
        filtre = " "

    cursor.execute(f"""
        SELECT 
            sum (SHOT.LENGTH) as Long
        FROM _VISEE_FLAG
        JOIN SHOT ON SHOT.ID = _VISEE_FLAG.SHOT_ID
        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
        JOIN STATION AS STATION_FROM ON SHOT.FROM_ID = STATION_FROM.ID
        JOIN STATION AS STATION_TO ON SHOT.TO_ID = STATION_TO.ID
        JOIN _JONCTION AS JONCTION_FROM ON SHOT.FROM_ID = JONCTION_FROM.ID
        JOIN _JONCTION AS JONCTION_TO ON SHOT.TO_ID = JONCTION_TO.ID
        WHERE _VISEE_FLAG.SERIE_ID is NULL {filtre}
    """)
    return cursor.fetchall()


#####################################################################################################################################
#                 Requête totaux des réseaux                                                                                        #
#####################################################################################################################################
def sql_liste_totaux_reseau(cursor, code="NULL"):

    if code == "NULL" or code == "dpl" or code == "srf":
        filtre = "WHERE To_Name!='.' AND To_Name!='-' AND SHOT_FLAG.FLAG is not 'srf' AND SHOT_FLAG.FLAG is not 'dpl'"

    elif code == "dpl":
        filtre = "WHERE To_Name!='.' AND To_Name!='-' AND SHOT_FLAG.FLAG ='dpl'"

    elif code == "srf":
        filtre = "WHERE To_Name!='.' AND To_Name!='-' AND SHOT_FLAG.FLAG ='srf'"

    cursor.execute(f"""
            select 
                COALESCE(round(sum(SHOT.length), 2), 0) as ttl,
                count(_VISEE_FLAG.ID) as count,
                STATION_TO.NAME as To_Name	
            from _VISEE_FLAG 
            JOIN SHOT ON SHOT.ID = _VISEE_FLAG.SHOT_ID
            JOIN STATION AS STATION_TO ON SHOT.TO_ID = STATION_TO.ID
            LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
            {filtre}
        """)
    return cursor.fetchall()


#####################################################################################################################################
#                 Détection des départs depuis une station (visée directe)                                                          #
#####################################################################################################################################
def sql_departs_from_station(cursor, station):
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
    return cursor.fetchall()


#####################################################################################################################################
#                 Détection des arrivées depuis une station (Visée inverse)                                                         #
#####################################################################################################################################
def sql_arrivees_from_station(cursor, station):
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
    return cursor.fetchall()


#####################################################################################################################################
#                 Détail des explorations des 12 derniers mois                                                                      #
#####################################################################################################################################
def sql_detail_annee(cursor):
    cursor.execute("""
                SELECT 
                    -- Détail des 12 derniers mois	
                    MAX(CENTRELINE.TOPO_DATE) AS TOPO_DATE,
                    COALESCE(
                        MAX(CENTRELINE.EXPLO_DATE),
                        MAX(CENTRELINE.TOPO_DATE)
                    ) AS EXPLO_DATE,
                    SURVEY.TITLE,
                    (SELECT COUNT(*)
                    FROM STATION
                    WHERE STATION.SURVEY_ID = SURVEY.ID) AS NB_SHOTS,
                    SUM(CENTRELINE.LENGTH) AS LENGTH,
                    SUM(CENTRELINE.DUPLICATE_LENGTH) AS DUPLICATE_LENGTH,
                    SUM(CENTRELINE.SURFACE_LENGTH) AS SURFACE_LENGTH
                FROM CENTRELINE
                JOIN SURVEY ON CENTRELINE.SURVEY_ID = SURVEY.ID
                WHERE DATE(CENTRELINE.TOPO_DATE)
                    BETWEEN DATE('now', '-12 months') AND DATE('now')
                GROUP BY CENTRELINE.SURVEY_ID
                ORDER BY TOPO_DATE;
                """)
    return cursor.fetchall()


#####################################################################################################################################
#                Visées orphelines                                                                                                  #
#####################################################################################################################################
def sql_visses_orphelines(cursor):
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
    return cursor.fetchall()


#####################################################################################################################################
#               Recherche des doublons dans les jonctions réseau                                                                    #
#####################################################################################################################################
def sql_doublons_jonctions_reseau(cursor):
    cursor.execute("""
                    --Recherche des doublons dans les jonctions réseau
                    SELECT   
                        ID
                        --GROUP_CONCAT(_RESEAU.ID) as DUPP_SHOT 
                    FROM _RESEAU 
                    GROUP BY _RESEAU.ENT_1, _RESEAU.ENT_2, _RESEAU.STATION_JONC
                    HAVING COUNT(_RESEAU.ENT_1)>1 AND COUNT(_RESEAU.ENT_2)>1 AND COUNT(_RESEAU.STATION_JONC)>1 
                """)
    return cursor.fetchall()


#####################################################################################################################################
#               Liste des entrée dans la table _RESEAU                                                                              #
#####################################################################################################################################
def sql_liste_entrees_reseau(cursor):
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
    return cursor.fetchall()


#####################################################################################################################################
#                Recherche entrée jonctionnées                                                                                      #
#####################################################################################################################################
def sql_recherche_entrees_jonction(cursor, row):
    cursor.execute(f"""
        -- Recherche entrée jonctionnées
        SELECT _RESEAU.ENT_1 FROM _RESEAU WHERE _RESEAU.ENT_2 = {row} -- AND _RESEAU.RESEAU_ID IS NULL
        UNION 
        SELECT _RESEAU.ENT_2 FROM _RESEAU WHERE _RESEAU.ENT_1 = {row} -- AND _RESEAU.RESEAU_ID IS NULL
        """)
    return cursor.fetchall()


#####################################################################################################################################
#                Recherche nom réseau                                                                                               #
#####################################################################################################################################
def sql_recherche_nom_reseau(cursor):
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
    return cursor.fetchall()


#####################################################################################################################################
#                Requête 8, recherche des equates                                                                                   #
#####################################################################################################################################
def sql_recherche_equates(cursor):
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
    return cursor.fetchall()


#####################################################################################################################################
#                Requête 10, recherche des doublons de visées                                                                       #
#####################################################################################################################################
def sql_recherche_doublons(cursor):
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
    return cursor.fetchall()


#####################################################################################################################################
#                Recherche le flag d'une visée                                                                                      #
#####################################################################################################################################
def sql_shot_flag(cursor, sous_valeurs):
    cursor.execute(f"""
                SELECT 
                    SHOT.ID, 
                    SHOT_FLAG.FLAG,
                    round(SHOT.LENGTH, 2) 
                FROM SHOT 
                LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
                WHERE  SHOT.ID = {int(sous_valeurs)}
            """)
    return cursor.fetchall()


#####################################################################################################################################
#                Recherche des visées en erreur                                                                                     #
#####################################################################################################################################
def sql_shot_issues(cursor):
    cursor.execute("""
                    SELECT   
                        SHOT.ID
                        --SHOT.FROM_ID,
                        --SHOT.TO_ID, 
                        --SHOT.LENGTH 
                    FROM SHOT 
                    WHERE SHOT.FROM_ID =  SHOT.TO_ID AND SHOT.LENGTH = 0
                """)
    return cursor.fetchall()


#####################################################################################################################################
#                Filtre pour marquer les stations d'habillage                                                                       #
#####################################################################################################################################
def sql_station_filtre(cursor):
    cursor.execute("""
                    SELECT 
                        STATION.ID AS STATION_ID,
                        SHOT.ID	AS SHOT_ID
                    FROM STATION 
                    JOIN SHOT ON SHOT.TO_ID = STATION.ID
                    WHERE STATION.NAME = '.' or STATION.NAME = '-'
                    """)
    return cursor.fetchall()


#####################################################################################################################################
#                 Bilan topo par années                                                                                             #
#####################################################################################################################################
def sql_bilan_annee(cursor):
    cursor.execute("""
        select strftime('%Y', TOPO_DATE) as annee
        from CENTRELINE 
        Where TOPO_DATE is not NULL
        order by TOPO_DATE
    """)
    return cursor.fetchall()


#####################################################################################################################################
#                 topo sans année                                                                                                   #
#####################################################################################################################################
def sql_bilan_sans_annee(cursor):
    cursor.execute("""
        select 
            COALESCE( sum(LENGTH), 0), 
            COALESCE (sum(DUPLICATE_LENGTH), 0),
            COALESCE( sum(SURFACE_LENGTH), 0) 
        from CENTRELINE 
        where TOPO_DATE IS NULL 
    """)
    return cursor.fetchall()


#####################################################################################################################################
#                 bilan annee                                                                                                       #
#####################################################################################################################################
def sql_bilan_total_annee(cursor, annee):
    cursor.execute(f"""
        select 
            COALESCE (sum(LENGTH), 0), 
            COALESCE (sum(DUPLICATE_LENGTH), 0), 
            COALESCE (sum(SURFACE_LENGTH), 0)
        from CENTRELINE 
        where TOPO_DATE between '{annee}-01-01' and '{annee}-12-31';
    """)
    return cursor.fetchall()


#####################################################################################################################################
#                Bilan table _VISEE_FLAG By entrées                                                                                 #
#####################################################################################################################################
def sql_bilan_table_visee_flag(cursor):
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
    return cursor.fetchall()


#####################################################################################################################################
#               Survey ID                                                                                                           #
#####################################################################################################################################
def sql_survey_id(cursor):
    cursor.execute("""
        SELECT
            SURVEY.ID
            -- SURVEY.PARENT_ID
        FROM SURVEY
        WHERE SURVEY.PARENT_ID =='1';
    """)
    return cursor.fetchall()


#####################################################################################################################################
#               Bilan table _VISEE_FLAG By entrées                                                                                  #
#####################################################################################################################################
def sql_entrees_uniques(cursor):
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
    return cursor.fetchall()


#####################################################################################################################################
#               Total des lengths                                                                                                   #
#####################################################################################################################################
def sql_total_length(cursor, row, flag_type="is null"):
    cursor.execute(f"""
        select 
            COALESCE(round(sum(SHOT.length), 2), 0) as ttl,
            count(_VISEE_FLAG.ID) as count,
            STATION_TO.NAME as To_Name	
        from _VISEE_FLAG 
        JOIN SHOT ON SHOT.ID = _VISEE_FLAG.SHOT_ID
        JOIN STATION AS STATION_TO ON SHOT.TO_ID = STATION_TO.ID
        LEFT JOIN SHOT_FLAG ON SHOT.ID = SHOT_FLAG.SHOT_ID
        WHERE To_Name!='.' AND To_Name!='-' AND SHOT_FLAG.FLAG {flag_type} and _VISEE_FLAG.ENTREE_ID ={row[0]}
    """)
    return cursor.fetchall()
