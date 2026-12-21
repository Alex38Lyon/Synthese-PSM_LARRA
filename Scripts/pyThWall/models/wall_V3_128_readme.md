# Informations du modèle pyThWall

**Modèle :** `wall_V3_128.pt`

---

## 1. IDENTIFICATION

| Information | Valeur |
|:--|:--|
| Fichier | wall_V3_128.pt |
| Chemin | models\wall_V3_128.pt |
| Nom du modèle | wall_V3_128 |
| Version | v3 |
| Date de création | 2026-12-20T23:46:13+01:00 |
**Commentaire :**

- Modèle de génération automatique des parois Therion, version 2026.12.19
- Entraînement du modèle avec les données : C:\Users\alexa\Desktop\pyThWall\donnees, vers le fichier modèle : models\wall_V3_128.pt
- Paramètres, epochs : 400, learning_rate : 0.0015, hidden : 128, tolerance : 0.02, validation_ratio :0.2
- Époque 0001/0400 | train=1.0889 (chamfer=0.5099) | val=0.7731 (chamfer=0.2956)
- Époque 0020/0400 | train=0.5156 (chamfer=0.2034) | val=0.4720 (chamfer=0.1256)
- Époque 0040/0400 | train=0.4636 (chamfer=0.1925) | val=0.4984 (chamfer=0.1314)
- Époque 0060/0400 | train=0.4380 (chamfer=0.1807) | val=0.5104 (chamfer=0.1279)
- Époque 0080/0400 | train=0.3692 (chamfer=0.1609) | val=0.5622 (chamfer=0.1267)
- Époque 0100/0400 | train=0.3266 (chamfer=0.1505) | val=0.6237 (chamfer=0.1333)
- Époque 0120/0400 | train=0.2926 (chamfer=0.1431) | val=0.7315 (chamfer=0.1327)
- Époque 0140/0400 | train=0.2888 (chamfer=0.1413) | val=0.7163 (chamfer=0.1294)
- Époque 0160/0400 | train=0.2640 (chamfer=0.1372) | val=0.7765 (chamfer=0.1310)
- Époque 0180/0400 | train=0.2470 (chamfer=0.1300) | val=0.8250 (chamfer=0.1301)
- Époque 0200/0400 | train=0.2408 (chamfer=0.1277) | val=0.8727 (chamfer=0.1317)
- Époque 0220/0400 | train=0.2299 (chamfer=0.1250) | val=0.8862 (chamfer=0.1308)
- Époque 0240/0400 | train=0.2267 (chamfer=0.1224) | val=0.9198 (chamfer=0.1304)
- Époque 0260/0400 | train=0.2141 (chamfer=0.1188) | val=1.0034 (chamfer=0.1323)
- Époque 0280/0400 | train=0.2096 (chamfer=0.1160) | val=1.0337 (chamfer=0.1321)
- Époque 0300/0400 | train=0.2050 (chamfer=0.1142) | val=1.0712 (chamfer=0.1331)
- Époque 0320/0400 | train=0.2005 (chamfer=0.1123) | val=1.0990 (chamfer=0.1316)
- Époque 0340/0400 | train=0.1988 (chamfer=0.1119) | val=1.1217 (chamfer=0.1322)
- Époque 0360/0400 | train=0.1975 (chamfer=0.1114) | val=1.1362 (chamfer=0.1325)
- Époque 0380/0400 | train=0.1976 (chamfer=0.1114) | val=1.1441 (chamfer=0.1326)
- Époque 0400/0400 | train=0.1968 (chamfer=0.1110) | val=1.1440 (chamfer=0.1325)
- Fin de l’entraînement en :16(m)42(s)

## 2. ARCHITECTURE DU RÉSEAU

| Information | Valeur |
|:--|:--|
| Taille des entrées | 28 |
| Neurones couche cachée | 128 |
| Nombre de caractéristiques | 28 |

**Caractéristiques utilisées :**

1. `log_longueur_splay`
2. `log_ratio_len_station`
3. `rang_longueur_station`
4. `log_ratio_len_global`
5. `degre_station_ss`
6. `nb_splays_station`
7. `log_len_moy_ss`
8. `log_len_max_ss`
9. `align_max_abs_ss`
10. `align_min_abs_ss`
11. `align_max_signed_ss`
12. `perp_moy_ss`
13. `angle_coude_ss`
14. `align_bissectrice_ss`
15. `dist_norm_graphe_ss`
16. `dtheta_prev`
17. `dtheta_next`
18. `log_ratio_prev`
19. `log_ratio_next`
20. `log_corde_prev`
21. `log_corde_next`
22. `tangente_locale_par`
23. `tangente_locale_perp`
24. `concavite_radiale_locale`
25. `log_dist_plus_proche_splay`
26. `log_dist_splay_autre_station`
27. `ratio_dist_propre_vs_autre_station`
28. `densite_locale_splays`
| Nombre total de paramètres | 138,629 |

## 3. NORMALISATION DES DONNÉES

| Information | Valeur |
|:--|:--|
| Nombre de moyennes | 28 |
| Nombre d'écarts-types | 28 |

## 4. PARAMÈTRES D'APPRENTISSAGE

| Information | Valeur |
|:--|:--|
| Nombre d'époques | 400 |
| Learning rate | 0.0015 |
| Ratio validation | 0.2 |
| Meilleure loss | 0.47059308127923444 |

## 5. DONNÉES UTILISÉES

| Information | Valeur |
|:--|:--|
| Cavités apprentissage | 44 |
| Cavités validation | 11 |
| Total cavités | 55 |

**Cavités d'apprentissage**

- Chuandong_1
- Dadong
- Dahebiandong
- Explo_01_1977_07_01
- Explo_02_2009_08_01
- Explo_02_2012_08_01
- Explo_02_2013_06_01
- Explo_07_2020_08_10
- Explo_07_2022_08_09B
- Explo_08_2013_06_14
- Explo_08_2020_08_13
- Explo_10_2013_07_29
- Explo_10_2020_10_01
- Explo_12_2021_08_10
- Explo_20_2001_07_31A
- Explo_22_2021_02_20
- Fond_Mirolda_02
- GL04_Puits_Entree
- GL04_Puits_Fond
- GL102_Riviere_02
- GS63
- Guanyindong
- Heidong_1
- Limingdong2B
- Limingdong_3
- Limingdong_3_2
- Longzhendong
- Qiaotouyindong
- Qiaotouyindong_2
- Qiaotouyindong_4
- Qiaotouyindong_5
- Tham_Mangkone_03
- Tham_Mangkone_07
- Tobozo_10
- Tobozo_211
- Tobozo_213
- Tobozo_2131
- Tobozo_31
- Tobozo_7
- Tobozo_8
- Tobozo_9
- Yanzidong_2
- Yemaodong
- Yindong

**Cavités de validation**

- Explo_03_2016_08_12
- Explo_30_2026_11_09
- Fond_Mirolda_01
- Ganhaizidong_1
- Heidong_3
- Limingdong
- Tham_wat_pha
- Tobozo_21
- Tobozo_24
- Yanzidong
- Z510_Fond_2025

## 6. RAPPORT DES DONNÉES

| Nombre de paires | 55 |

### Paire 1

| Information | Valeur |
|:--|:--|
| xvi | Chuandong_1-Plan.xvi |
| th2 | Chuandong_1-Plan.th2 |
| cavity | Chuandong_1 |
| station_station | 32 |
| station_paroi | 179 |
| paroi_etiquetes | 115 |
| walls | 2 |

### Paire 2

| Information | Valeur |
|:--|:--|
| xvi | Dadong-Plan.xvi |
| th2 | Dadong-Plan.th2 |
| cavity | Dadong |
| station_station | 70 |
| station_paroi | 593 |
| paroi_etiquetes | 573 |
| walls | 10 |

### Paire 3

| Information | Valeur |
|:--|:--|
| xvi | Dahebiandong-Plan.xvi |
| th2 | Dahebiandong-Plan.th2 |
| cavity | Dahebiandong |
| station_station | 26 |
| station_paroi | 365 |
| paroi_etiquetes | 349 |
| walls | 2 |

### Paire 4

| Information | Valeur |
|:--|:--|
| xvi | Explo_01_1977_07_01-Plan.xvi |
| th2 | Explo_01_1977_07_01-Plan.th2 |
| cavity | Explo_01_1977_07_01 |
| station_station | 67 |
| station_paroi | 268 |
| paroi_etiquetes | 247 |
| walls | 3 |

### Paire 5

| Information | Valeur |
|:--|:--|
| xvi | Explo_02_2009_08_01-Plan.xvi |
| th2 | Explo_02_2009_08_01-Plan.th2 |
| cavity | Explo_02_2009_08_01 |
| station_station | 140 |
| station_paroi | 560 |
| paroi_etiquetes | 536 |
| walls | 3 |

### Paire 6

| Information | Valeur |
|:--|:--|
| xvi | Explo_02_2012_08_01-Plan.xvi |
| th2 | Explo_02_2012_08_01-Plan.th2 |
| cavity | Explo_02_2012_08_01 |
| station_station | 99 |
| station_paroi | 396 |
| paroi_etiquetes | 257 |
| walls | 5 |

### Paire 7

| Information | Valeur |
|:--|:--|
| xvi | Explo_02_2013_06_01-Plan.xvi |
| th2 | Explo_02_2013_06_01-Plan.th2 |
| cavity | Explo_02_2013_06_01 |
| station_station | 36 |
| station_paroi | 144 |
| paroi_etiquetes | 106 |
| walls | 6 |

### Paire 8

| Information | Valeur |
|:--|:--|
| xvi | Explo_03_2016_08_12-Plan.xvi |
| th2 | Explo_03_2016_08_12-Plan.th2 |
| cavity | Explo_03_2016_08_12 |
| station_station | 31 |
| station_paroi | 124 |
| paroi_etiquetes | 96 |
| walls | 4 |

### Paire 9

| Information | Valeur |
|:--|:--|
| xvi | Explo_07_2020_08_10-Plan.xvi |
| th2 | Explo_07_2020_08_10-Plan.th2 |
| cavity | Explo_07_2020_08_10 |
| station_station | 44 |
| station_paroi | 176 |
| paroi_etiquetes | 148 |
| walls | 7 |

### Paire 10

| Information | Valeur |
|:--|:--|
| xvi | Explo_07_2022_08_09B-Plan.xvi |
| th2 | Explo_07_2022_08_09B-Plan.th2 |
| cavity | Explo_07_2022_08_09B |
| station_station | 70 |
| station_paroi | 696 |
| paroi_etiquetes | 309 |
| walls | 5 |

### Paire 11

| Information | Valeur |
|:--|:--|
| xvi | Explo_08_2013_06_14-Plan.xvi |
| th2 | Explo_08_2013_06_14-Plan.th2 |
| cavity | Explo_08_2013_06_14 |
| station_station | 21 |
| station_paroi | 84 |
| paroi_etiquetes | 68 |
| walls | 3 |

### Paire 12

| Information | Valeur |
|:--|:--|
| xvi | Explo_08_2020_08_13-Plan.xvi |
| th2 | Explo_08_2020_08_13-Plan.th2 |
| cavity | Explo_08_2020_08_13 |
| station_station | 37 |
| station_paroi | 148 |
| paroi_etiquetes | 129 |
| walls | 3 |

### Paire 13

| Information | Valeur |
|:--|:--|
| xvi | Explo_10_2013_07_29-Plan.xvi |
| th2 | Explo_10_2013_07_29-Plan.th2 |
| cavity | Explo_10_2013_07_29 |
| station_station | 22 |
| station_paroi | 44 |
| paroi_etiquetes | 36 |
| walls | 3 |

### Paire 14

| Information | Valeur |
|:--|:--|
| xvi | Explo_10_2020_10_01-Plan.xvi |
| th2 | Explo_10_2020_10_01-Plan.th2 |
| cavity | Explo_10_2020_10_01 |
| station_station | 36 |
| station_paroi | 144 |
| paroi_etiquetes | 119 |
| walls | 3 |

### Paire 15

| Information | Valeur |
|:--|:--|
| xvi | Explo_12_2021_08_10-Plan.xvi |
| th2 | Explo_12_2021_08_10-Plan.th2 |
| cavity | Explo_12_2021_08_10 |
| station_station | 29 |
| station_paroi | 116 |
| paroi_etiquetes | 97 |
| walls | 2 |

### Paire 16

| Information | Valeur |
|:--|:--|
| xvi | Explo_20_2001_07_31A-Plan.xvi |
| th2 | Explo_20_2001_07_31A-Plan.th2 |
| cavity | Explo_20_2001_07_31A |
| station_station | 21 |
| station_paroi | 84 |
| paroi_etiquetes | 69 |
| walls | 4 |

### Paire 17

| Information | Valeur |
|:--|:--|
| xvi | Explo_22_2021_02_20-Plan.xvi |
| th2 | Explo_22_2021_02_20-Plan.th2 |
| cavity | Explo_22_2021_02_20 |
| station_station | 28 |
| station_paroi | 100 |
| paroi_etiquetes | 91 |
| walls | 3 |

### Paire 18

| Information | Valeur |
|:--|:--|
| xvi | Explo_30_2026_11_09-Plan.xvi |
| th2 | Explo_30_2026_11_09-Plan.th2 |
| cavity | Explo_30_2026_11_09 |
| station_station | 21 |
| station_paroi | 405 |
| paroi_etiquetes | 353 |
| walls | 2 |

### Paire 19

| Information | Valeur |
|:--|:--|
| xvi | Fond_Mirolda_01-Plan.xvi |
| th2 | Fond_Mirolda_01-Plan.th2 |
| cavity | Fond_Mirolda_01 |
| station_station | 27 |
| station_paroi | 268 |
| paroi_etiquetes | 242 |
| walls | 6 |

### Paire 20

| Information | Valeur |
|:--|:--|
| xvi | Fond_Mirolda_02-Plan.xvi |
| th2 | Fond_Mirolda_02-Plan.th2 |
| cavity | Fond_Mirolda_02 |
| station_station | 32 |
| station_paroi | 267 |
| paroi_etiquetes | 256 |
| walls | 7 |

### Paire 21

| Information | Valeur |
|:--|:--|
| xvi | Ganhaizidong_1-Plan.xvi |
| th2 | Ganhaizidong_1-Plan.th2 |
| cavity | Ganhaizidong_1 |
| station_station | 71 |
| station_paroi | 326 |
| paroi_etiquetes | 256 |
| walls | 11 |

### Paire 22

| Information | Valeur |
|:--|:--|
| xvi | GL04_Puits_Entree-Plan.xvi |
| th2 | GL04_Puits_Entree-Plan.th2 |
| cavity | GL04_Puits_Entree |
| station_station | 35 |
| station_paroi | 441 |
| paroi_etiquetes | 419 |
| walls | 3 |

### Paire 23

| Information | Valeur |
|:--|:--|
| xvi | GL04_Puits_Fond-Plan.xvi |
| th2 | GL04_Puits_Fond-Plan.th2 |
| cavity | GL04_Puits_Fond |
| station_station | 36 |
| station_paroi | 703 |
| paroi_etiquetes | 489 |
| walls | 3 |

### Paire 24

| Information | Valeur |
|:--|:--|
| xvi | GL102_Riviere_02-Plan.xvi |
| th2 | GL102_Riviere_02-Plan.th2 |
| cavity | GL102_Riviere_02 |
| station_station | 30 |
| station_paroi | 157 |
| paroi_etiquetes | 85 |
| walls | 3 |

### Paire 25

| Information | Valeur |
|:--|:--|
| xvi | GS63-Plan.xvi |
| th2 | GS63-Plan.th2 |
| cavity | GS63 |
| station_station | 31 |
| station_paroi | 417 |
| paroi_etiquetes | 405 |
| walls | 3 |

### Paire 26

| Information | Valeur |
|:--|:--|
| xvi | Guanyindong-Plan.xvi |
| th2 | Guanyindong-Plan.th2 |
| cavity | Guanyindong |
| station_station | 27 |
| station_paroi | 213 |
| paroi_etiquetes | 187 |
| walls | 6 |

### Paire 27

| Information | Valeur |
|:--|:--|
| xvi | Heidong_1-Plan.xvi |
| th2 | Heidong_1-Plan.th2 |
| cavity | Heidong_1 |
| station_station | 45 |
| station_paroi | 250 |
| paroi_etiquetes | 180 |
| walls | 4 |

### Paire 28

| Information | Valeur |
|:--|:--|
| xvi | Heidong_3-Plan.xvi |
| th2 | Heidong_3-Plan.th2 |
| cavity | Heidong_3 |
| station_station | 21 |
| station_paroi | 156 |
| paroi_etiquetes | 138 |
| walls | 2 |

### Paire 29

| Information | Valeur |
|:--|:--|
| xvi | Limingdong-Plan.xvi |
| th2 | Limingdong-Plan.th2 |
| cavity | Limingdong |
| station_station | 81 |
| station_paroi | 837 |
| paroi_etiquetes | 782 |
| walls | 20 |

### Paire 30

| Information | Valeur |
|:--|:--|
| xvi | Limingdong2B-Plan.xvi |
| th2 | Limingdong2B-Plan.th2 |
| cavity | Limingdong2B |
| station_station | 35 |
| station_paroi | 287 |
| paroi_etiquetes | 254 |
| walls | 3 |

### Paire 31

| Information | Valeur |
|:--|:--|
| xvi | Limingdong_3-Plan.xvi |
| th2 | Limingdong_3-Plan.th2 |
| cavity | Limingdong_3 |
| station_station | 23 |
| station_paroi | 277 |
| paroi_etiquetes | 246 |
| walls | 5 |

### Paire 32

| Information | Valeur |
|:--|:--|
| xvi | Limingdong_3_2-Plan.xvi |
| th2 | Limingdong_3_2-Plan.th2 |
| cavity | Limingdong_3_2 |
| station_station | 63 |
| station_paroi | 924 |
| paroi_etiquetes | 888 |
| walls | 7 |

### Paire 33

| Information | Valeur |
|:--|:--|
| xvi | Longzhendong-Plan.xvi |
| th2 | Longzhendong-Plan.th2 |
| cavity | Longzhendong |
| station_station | 85 |
| station_paroi | 777 |
| paroi_etiquetes | 749 |
| walls | 14 |

### Paire 34

| Information | Valeur |
|:--|:--|
| xvi | Qiaotouyindong-Plan.xvi |
| th2 | Qiaotouyindong-Plan.th2 |
| cavity | Qiaotouyindong |
| station_station | 148 |
| station_paroi | 1493 |
| paroi_etiquetes | 1300 |
| walls | 17 |

### Paire 35

| Information | Valeur |
|:--|:--|
| xvi | Qiaotouyindong_2-Plan.xvi |
| th2 | Qiaotouyindong_2-Plan.th2 |
| cavity | Qiaotouyindong_2 |
| station_station | 70 |
| station_paroi | 636 |
| paroi_etiquetes | 567 |
| walls | 12 |

### Paire 36

| Information | Valeur |
|:--|:--|
| xvi | Qiaotouyindong_4-Plan.xvi |
| th2 | Qiaotouyindong_4-Plan.th2 |
| cavity | Qiaotouyindong_4 |
| station_station | 83 |
| station_paroi | 1005 |
| paroi_etiquetes | 931 |
| walls | 6 |

### Paire 37

| Information | Valeur |
|:--|:--|
| xvi | Qiaotouyindong_5-Plan.xvi |
| th2 | Qiaotouyindong_5-Plan.th2 |
| cavity | Qiaotouyindong_5 |
| station_station | 109 |
| station_paroi | 624 |
| paroi_etiquetes | 478 |
| walls | 11 |

### Paire 38

| Information | Valeur |
|:--|:--|
| xvi | Tham_Mangkone_03-Plan.xvi |
| th2 | Tham_Mangkone_03-Plan.th2 |
| cavity | Tham_Mangkone_03 |
| station_station | 13 |
| station_paroi | 118 |
| paroi_etiquetes | 102 |
| walls | 4 |

### Paire 39

| Information | Valeur |
|:--|:--|
| xvi | Tham_Mangkone_07-Plan.xvi |
| th2 | Tham_Mangkone_07-Plan.th2 |
| cavity | Tham_Mangkone_07 |
| station_station | 14 |
| station_paroi | 119 |
| paroi_etiquetes | 101 |
| walls | 2 |

### Paire 40

| Information | Valeur |
|:--|:--|
| xvi | Tham_wat_pha-Plan.xvi |
| th2 | Tham_wat_pha-Plan.th2 |
| cavity | Tham_wat_pha |
| station_station | 52 |
| station_paroi | 444 |
| paroi_etiquetes | 290 |
| walls | 3 |

### Paire 41

| Information | Valeur |
|:--|:--|
| xvi | Tobozo_10-Plan.xvi |
| th2 | Tobozo_10-Plan.th2 |
| cavity | Tobozo_10 |
| station_station | 33 |
| station_paroi | 208 |
| paroi_etiquetes | 144 |
| walls | 11 |

### Paire 42

| Information | Valeur |
|:--|:--|
| xvi | Tobozo_21-Plan.xvi |
| th2 | Tobozo_21-Plan.th2 |
| cavity | Tobozo_21 |
| station_station | 24 |
| station_paroi | 150 |
| paroi_etiquetes | 114 |
| walls | 9 |

### Paire 43

| Information | Valeur |
|:--|:--|
| xvi | Tobozo_211-Plan.xvi |
| th2 | Tobozo_211-Plan.th2 |
| cavity | Tobozo_211 |
| station_station | 61 |
| station_paroi | 372 |
| paroi_etiquetes | 263 |
| walls | 11 |

### Paire 44

| Information | Valeur |
|:--|:--|
| xvi | Tobozo_213-Plan.xvi |
| th2 | Tobozo_213-Plan.th2 |
| cavity | Tobozo_213 |
| station_station | 22 |
| station_paroi | 138 |
| paroi_etiquetes | 88 |
| walls | 4 |

### Paire 45

| Information | Valeur |
|:--|:--|
| xvi | Tobozo_2131-Plan.xvi |
| th2 | Tobozo_2131-Plan.th2 |
| cavity | Tobozo_2131 |
| station_station | 23 |
| station_paroi | 144 |
| paroi_etiquetes | 98 |
| walls | 3 |

### Paire 46

| Information | Valeur |
|:--|:--|
| xvi | Tobozo_24-Plan.xvi |
| th2 | Tobozo_24-Plan.th2 |
| cavity | Tobozo_24 |
| station_station | 34 |
| station_paroi | 209 |
| paroi_etiquetes | 162 |
| walls | 11 |

### Paire 47

| Information | Valeur |
|:--|:--|
| xvi | Tobozo_31-Plan.xvi |
| th2 | Tobozo_31-Plan.th2 |
| cavity | Tobozo_31 |
| station_station | 23 |
| station_paroi | 144 |
| paroi_etiquetes | 98 |
| walls | 4 |

### Paire 48

| Information | Valeur |
|:--|:--|
| xvi | Tobozo_7-Plan.xvi |
| th2 | Tobozo_7-Plan.th2 |
| cavity | Tobozo_7 |
| station_station | 20 |
| station_paroi | 126 |
| paroi_etiquetes | 60 |
| walls | 6 |

### Paire 49

| Information | Valeur |
|:--|:--|
| xvi | Tobozo_8-Plan.xvi |
| th2 | Tobozo_8-Plan.th2 |
| cavity | Tobozo_8 |
| station_station | 26 |
| station_paroi | 162 |
| paroi_etiquetes | 125 |
| walls | 7 |

### Paire 50

| Information | Valeur |
|:--|:--|
| xvi | Tobozo_9-Plan.xvi |
| th2 | Tobozo_9-Plan.th2 |
| cavity | Tobozo_9 |
| station_station | 50 |
| station_paroi | 306 |
| paroi_etiquetes | 201 |
| walls | 4 |

### Paire 51

| Information | Valeur |
|:--|:--|
| xvi | Yanzidong-Plan.xvi |
| th2 | Yanzidong-Plan.th2 |
| cavity | Yanzidong |
| station_station | 22 |
| station_paroi | 164 |
| paroi_etiquetes | 151 |
| walls | 6 |

### Paire 52

| Information | Valeur |
|:--|:--|
| xvi | Yanzidong_2-Plan.xvi |
| th2 | Yanzidong_2-Plan.th2 |
| cavity | Yanzidong_2 |
| station_station | 52 |
| station_paroi | 597 |
| paroi_etiquetes | 545 |
| walls | 10 |

### Paire 53

| Information | Valeur |
|:--|:--|
| xvi | Yemaodong-Plan.xvi |
| th2 | Yemaodong-Plan.th2 |
| cavity | Yemaodong |
| station_station | 26 |
| station_paroi | 315 |
| paroi_etiquetes | 297 |
| walls | 6 |

### Paire 54

| Information | Valeur |
|:--|:--|
| xvi | Yindong-Plan.xvi |
| th2 | Yindong-Plan.th2 |
| cavity | Yindong |
| station_station | 76 |
| station_paroi | 752 |
| paroi_etiquetes | 682 |
| walls | 8 |

### Paire 55

| Information | Valeur |
|:--|:--|
| xvi | Z510_Fond_2025-Plan.xvi |
| th2 | Z510_Fond_2025-Plan.th2 |
| cavity | Z510_Fond_2025 |
| station_station | 39 |
| station_paroi | 343 |
| paroi_etiquetes | 303 |
| walls | 2 |

## 7. ENVIRONNEMENT LOGICIEL

| Information | Valeur |
|:--|:--|
| Python | 3.15.3 |
| PyTorch | 2.14.1+cu132 |
| Plateforme | Windows-11-10.0.26300-SP0 |

## FIN DES INFORMATIONS


---

## Fin des informations

- **Modèle :** `wall_V3_128.pt`
- Lecture du checkpoint terminée
---

## Bilan statistique global du diagnostic

Comparaison entre la reconstruction Oracle (sans modèle neuronal) et la reconstruction produite par le modèle.

### 1. Reconstruction Oracle (sans modèle neuronal)

**Fichiers évalués :** 55

| Variable | Moyenne | Médiane | Min (fichier) | Max (fichier) |
|:--|--:|--:|:--|:--|
| Contours réf. | 5.89 | 4.00 | 2.00 (Chuandong_1-Plan) | 20.00 (Limingdong-Plan) |
| Contours gén. | 15.75 | 11.00 | 2.00 (Chuandong_1-Plan) | 117.00 (Explo_02_2009_08_01-Plan) |
| Longueur réf. | 26193.4 | 11870.4 | 1642.3 (Tobozo_2131-Plan) | 135653.5 (Limingdong-Plan) |
| Longueur gén. | 18095.9 | 4677.4 | 52.6 (Tobozo_9-Plan) | 115477.6 (Limingdong-Plan) |
| Précision méd. | 3.541 | 2.062 | 0.081 (Tobozo_9-Plan) | 16.326 (Limingdong2B-Plan) |
| Précision P95 | 23.267 | 12.900 | 1.145 (Tobozo_9-Plan) | 130.133 (Limingdong_3-Plan) |
| Rappel méd. | 15.624 | 10.295 | 0.930 (Explo_30_2026_11_09-Plan) | 95.393 (Qiaotouyindong_5-Plan) |
| Rappel P95 | 217.724 | 137.588 | 5.836 (Explo_30_2026_11_09-Plan) | 2736.677 (Ganhaizidong_1-Plan) |
| Chamfer | 26.617 | 19.685 | 1.577 (Explo_30_2026_11_09-Plan) | 187.869 (Ganhaizidong_1-Plan) |
| Couverture (%) | 61.0 | 73.3 | 8.8 (Tobozo_9-Plan) | 99.1 (Tham_Mangkone_03-Plan) |

### 2. Reconstruction Modèle (`wall_V3_128.pt`)

**Fichiers évalués :** 55

| Variable | Moyenne | Médiane | Min (fichier) | Max (fichier) |
|:--|--:|--:|:--|:--|
| Contours réf. | 5.89 | 4.00 | 2.00 (Chuandong_1-Plan) | 20.00 (Limingdong-Plan) |
| Contours gén. | 34.35 | 24.00 | 6.00 (Explo_10_2013_07_29-Plan) | 125.00 (Explo_02_2009_08_01-Plan) |
| Longueur réf. | 26193.4 | 11870.4 | 1642.3 (Tobozo_2131-Plan) | 135653.5 (Limingdong-Plan) |
| Longueur gén. | 27338.2 | 7204.7 | 187.8 (Tobozo_213-Plan) | 168243.7 (Limingdong_3_2-Plan) |
| Précision méd. | 22.927 | 11.051 | 0.973 (Tobozo_2131-Plan) | 96.518 (Chuandong_1-Plan) |
| Précision P95 | 212.403 | 80.124 | 3.828 (Tobozo_2131-Plan) | 1808.284 (GL04_Puits_Fond-Plan) |
| Rappel méd. | 20.397 | 11.835 | 2.059 (Tobozo_2131-Plan) | 83.860 (Explo_07_2022_08_09B-Plan) |
| Rappel P95 | 125.336 | 77.654 | 6.621 (Tobozo_2131-Plan) | 605.106 (Qiaotouyindong_5-Plan) |
| Chamfer | 42.961 | 25.122 | 2.643 (Tobozo_2131-Plan) | 180.814 (Chuandong_1-Plan) |
| Couverture (%) | 55.9 | 58.5 | 2.9 (Explo_07_2022_08_09B-Plan) | 88.0 (Limingdong_3_2-Plan) |

---
