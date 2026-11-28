# Rapport : dataset et modèle

> **Question du projet :** la fuite des capitaux hors du peso argentin permet-elle d'anticiper un krach de la bourse argentine dans le mois qui suit ?

Ce document explique et justifie **notre dataset** (sources, features, construction) et **notre modèle actuel** (choix, fonctionnement, performances), puis présente ses **limites** et des **pistes d'amélioration**. Les chiffres viennent de l'exécution du 28/11/2026 (`data/processed/dataset.csv`, `artifacts/scores.csv`, `artifacts/report.json`).

## Sommaire

1. [Le problème](#1-le-problème)
2. [Les sources de données](#2-les-sources-de-données)
3. [La cible : qu'est-ce qu'un krach ?](#3-la-cible--quest-ce-quun-krach-)
4. [Les features](#4-les-features)
5. [Construction du dataset](#5-construction-du-dataset)
6. [Contrôles qualité et corrections](#6-contrôles-qualité-et-corrections)
7. [Le dataset final en chiffres](#7-le-dataset-final-en-chiffres)
8. [Le modèle](#8-le-modèle)
9. [Méthode d'évaluation](#9-méthode-dévaluation)
10. [Résultats](#10-résultats)
11. [Le modèle est-il pertinent ?](#11-le-modèle-est-il-pertinent-)
12. [Limites](#12-limites)
13. [Pistes d'amélioration](#13-pistes-damélioration)

---

## 1. Le problème

Chaque jour de bourse *t*, le modèle estime la **probabilité qu'un krach commence dans les 20 séances suivantes** (environ un mois).

- **Type de problème :** classification binaire sur série temporelle (krach = 1, pas de krach = 0).
- **Unité d'observation :** une séance de la bourse de Buenos Aires.
- **Règle fondamentale :** la ligne du jour *t* n'utilise que des informations **réellement disponibles le soir du jour *t***. Sans cette règle, le modèle « verrait le futur » et ses scores seraient faux.

**Pourquoi la fuite des capitaux ?** Après des décennies de crises et d'inflation, les Argentins se protègent en achetant des dollars dès qu'ils ont peur. Cette ruée vers le dollar fait baisser le peso et peut accompagner, ou précéder, une chute des actions (en août 2019, le peso et la bourse se sont effondrés le même jour). **Notre hypothèse est que cette pression se voit parfois quelques jours ou semaines avant un krach. Le projet sert à la tester, pas à la supposer vraie.**

---

## 2. Les sources de données

Toutes les sources sont **publiques et gratuites**. Elles sont retéléchargées à chaque lancement de `main.py`.

| Donnée | Ce qu'elle mesure | Source | Début | Utilisée pour |
|---|---|---|---|---|
| Indice Merval (pesos) | La bourse argentine | Rava Bursátil (pages mensuelles) | 2013 | Cible + marché local |
| Galicia `GGAL.BA` / `GGAL` | Même action à Buenos Aires (pesos) et New York (USD) | Yahoo Finance | 2010 | Calcul du dollar CCL |
| YPF `YPFD.BA` / `YPF` | Idem, deuxième entreprise | Yahoo Finance | 2010 | Vérification du CCL |
| Dollar officiel | Taux « mayorista de referencia » (Com. A 3500) | API BCRA v4.0, série 5 | 2002 | Écart CCL / officiel |
| Réserves internationales | Dollars détenus par la banque centrale | API BCRA v4.0, série 1 | 2010 | Banque centrale |
| Dépôts privés en dollars | Épargne en USD dans les banques | API BCRA v4.0, série 108 | 2010 | Banque centrale |
| VIX, taux US 10 ans, ETF émergents | Stress et appétit pour le risque mondiaux | Yahoo (`^VIX`, `^TNX`, `EEM`) | 2010 | Contexte mondial |
| Soja (`ZS=F`) | Prix de la première exportation argentine | Yahoo Finance | 2010 | Soja et pluie |
| Pluie (Pampa, 4 points) | Risque de sécheresse sur les récoltes | NASA POWER | 2001 | Soja et pluie |
| Recherches « corralito » | Peur d'un gel des dépôts | Google Trends (pytrends) | 2009 | Panique publique |
| ETF `ARGT` | Actions argentines cotées en dollars à New York | Yahoo Finance | 2011 | Test de robustesse |
| Dollar blue | Dollar du marché noir | Bluelytics | 2011 | Téléchargé, **non utilisé** (voir §6) |

**Pourquoi Rava pour le Merval ?** Le 19/10/2026, MSCI a repris l'indice avec une nouvelle base (100 000 points = 2 848 945,20 anciens points), et Yahoo ne fournit plus l'historique de `^MERV`. Le programme lit donc les pages historiques de Rava et raccorde les deux échelles avec le facteur officiel 28,489452, ce qui conserve les rendements quotidiens. Il respecte le `robots.txt` du site et fait une pause d'une seconde entre deux pages.

---

## 3. La cible : qu'est-ce qu'un krach ?

**Définition :** `target = 1` si, au cours des **20 séances suivantes**, le Merval en dollars passe **au moins 15 % sous son niveau du jour**.

```text
target(t) = 1  si  min(prix(t+1), ..., prix(t+20)) ≤ 0,85 × prix(t)
```

**Pourquoi le Merval en dollars ?** L'inflation argentine dépasse souvent 50 % par an : en pesos, l'indice monte « mécaniquement » et une vraie perte peut passer inaperçue. On le convertit avec le dollar CCL (voir §4.3) :

```text
Merval (USD) = Merval (pesos) / CCL
```

**Pourquoi −15 % sur 20 séances ?**
- **20 séances** = environ un mois : assez long pour agir (réduire son exposition), assez court pour rester une alerte.
- **−15 %** : la bourse argentine est très volatile (souvent plus de 30 % par an). Un seuil de −5 ou −10 % serait atteint trop souvent pour parler de krach ; −15 % correspond à une perte grave pour un investisseur.

**Conséquence :** les **20 dernières séances** du dataset n'ont pas encore de cible (on ne connaît pas la suite). Elles restent vides (`NaN`) et ne servent jamais à l'entraînement.

---

## 4. Les features

Les 25 features sont réparties en **7 groupes**. Pour chacune : comment on l'obtient et pourquoi elle pourrait annoncer un krach. Les rendements et variations sont en **logarithme** (une hausse et une baisse de même ampleur sont symétriques). Les volatilités sont annualisées (× √252).

### 4.1 Marché local (5 features)

| Feature | Calcul | Pourquoi |
|---|---|---|
| `mkt_ret_5`, `mkt_ret_20` | Rendement du Merval USD sur 5 et 20 séances | Une baisse récente peut annoncer une baisse plus forte (dynamique de vente) |
| `mkt_vol_20` | Volatilité des rendements quotidiens sur 20 séances | Les krachs arrivent surtout quand le marché est déjà nerveux |
| `mkt_vol_ratio` | Volatilité sur 10 séances ÷ volatilité sur 60 | Détecte une nervosité **qui s'accélère** |
| `mkt_drawdown_120` | Prix ÷ plus haut des 120 dernières séances − 1 | Mesure à quel point le marché est déjà « tombé » |

### 4.2 Contexte mondial (4 features)

| Feature | Calcul | Pourquoi |
|---|---|---|
| `vix_level` | Niveau du VIX (« indice de la peur ») | En période de panique mondiale, les investisseurs fuient les marchés risqués comme l'Argentine |
| `vix_chg_5` | Variation du VIX sur 5 séances | Une montée soudaine de la peur mondiale |
| `tnx_chg_20` | Variation du taux US à 10 ans sur 20 séances (en points) | Des taux américains plus hauts attirent les capitaux hors des pays émergents |
| `eem_ret_20` | Rendement de l'ETF des marchés émergents sur 20 séances | Distingue une crise argentine d'une crise de tous les émergents |

### 4.3 Taux CCL (4 features)

Le **CCL** (« contado con liquidación ») est le prix du dollar **fixé par le marché**. Une entreprise argentine cotée à la fois à Buenos Aires (en pesos) et à New York (en dollars) permet de le calculer :

```text
CCL = (cours GGAL.BA en pesos × 10 actions par ADR) / cours GGAL en dollars
```

Le même calcul avec YPF sert de **vérification**. Quand les deux CCL s'accordent à 10 % près, on prend leur moyenne géométrique ; sinon, celui qui est le plus proche de la valeur de la veille. Le ratio d'YPF (modifié par la division d'actions d'août 2026) est recalé automatiquement par puissance de 10.

| Feature | Calcul | Pourquoi |
|---|---|---|
| `ccl_ret_5`, `ccl_ret_20` | Hausse du CCL sur 5 et 20 séances | Si le dollar de marché s'envole, c'est que les gens fuient le peso |
| `ccl_vol_20` | Volatilité du CCL sur 20 séances | Un marché des changes agité signale une perte de confiance |
| `ccl_disagreement` | Écart absolu entre CCL Galicia et CCL YPF | Un désaccord inhabituel peut signaler un marché désorganisé ou des restrictions |

### 4.4 Écarts de change (2 features)

| Feature | Calcul | Pourquoi |
|---|---|---|
| `gap_ccl` | CCL ÷ dollar officiel − 1 (la « brecha ») | **Le thermomètre central de la fuite des capitaux.** Proche de 0 % sans contrôle des changes (2016-2019), il a atteint environ 200 % en octobre 2023. Plus il est grand, plus le marché pense que le peso officiel est surévalué |
| `gap_ccl_chg_20` | Variation de la brecha sur 20 séances | Une brecha qui **s'élargit vite** signale une pression qui monte |

Le CCL est décalé d'un jour pour être comparé à l'officiel **de la même date** (l'officiel est lui-même décalé d'un jour, voir §5). Sinon, une dévaluation créerait un faux saut.

### 4.5 Banque centrale (4 features)

| Feature | Calcul | Pourquoi |
|---|---|---|
| `res_chg_5`, `res_chg_20` | Variation des réserves sur 5 et 20 séances, **écrêtée** | Des réserves qui fondent réduisent la capacité de la BCRA à défendre le peso |
| `dep_chg_5`, `dep_chg_20` | Variation des dépôts privés en dollars sur 5 et 20 séances, **écrêtée** | Des retraits massifs traduisent la peur d'un gel des comptes (souvenir du « corralito » de 2001) |

L'écrêtage (§6) limite ces variations à environ ±10 % sur 5 séances et ±20 % sur 20 séances.

### 4.6 Panique publique (2 features)

| Feature | Calcul | Pourquoi |
|---|---|---|
| `trend_corralito_level` | log de l'intérêt de la semaine ÷ moyenne des 52 semaines précédentes | Les recherches « corralito » mesurent la peur d'un gel des dépôts dans la population |
| `trend_corralito_chg` | log de l'intérêt de la semaine ÷ moyenne des 4 semaines précédentes | Détecte une **poussée soudaine** d'inquiétude |

Google Trends renvoie un indice de 0 à 100 par fenêtre de 5 ans maximum : les fenêtres sont raccordées sur leurs semaines communes. Comme le niveau absolu dépend de ce raccord, on n'utilise que des **rapports** à la moyenne passée.

### 4.7 Soja et pluie (4 features)

| Feature | Calcul | Pourquoi |
|---|---|---|
| `soy_ret_20`, `soy_ret_60` | Rendement du soja sur 20 et 60 séances | Le soja est la première source de dollars du pays : une chute des prix réduit les entrées de devises |
| `rain_anom_30`, `rain_anom_90` | Pluie cumulée sur 30 / 90 jours − moyenne des mêmes dates **des années passées** | Une sécheresse (comme en 2022-2023) détruit les récoltes et donc les exportations |

La « normale » de pluie n'utilise que les années **antérieures** (au moins 5), pour ne pas utiliser le futur.

### 4.8 Les trois jeux de features

L'expérience centrale compare trois jeux, à modèle identique :

| Jeu | Groupes | Nombre de features | Question testée |
|---|---|---|---|
| **A** | Marché local + Contexte mondial | 9 | Référence : ce que dit déjà le marché |
| **B** | A + CCL + Écarts de change + Banque centrale + Panique publique | 21 | **La fuite des capitaux apporte-t-elle quelque chose en plus ?** |
| **C** | B + Soja et pluie | 25 | Les dollars de l'export ajoutent-ils de l'information ? |

---

## 5. Construction du dataset

Le dataset est produit par `merval_alert/features.py`, en 6 étapes.

1. **Calendrier.** Une ligne par séance de cotation du Merval. Les week-ends, jours fériés recopiés et la séance du jour (incomplète) sont retirés.
2. **Merval en dollars.** Calcul du CCL (§4.3), puis Merval USD = Merval pesos ÷ CCL.
3. **Calcul de chaque feature à la fréquence d'origine** de sa source (quotidienne, hebdomadaire pour Google Trends), avant tout alignement.
4. **Datation par disponibilité.** Chaque donnée est décalée du délai après lequel elle est réellement publiée :

   | Source | Délai supposé | Raison |
   |---|---|---|
   | Marchés (Yahoo, Rava) | 0 | Connus le soir même |
   | Dollar officiel / blue | 1 jour ouvré | Publication le lendemain |
   | BCRA (réserves, dépôts) | 3 jours ouvrés | Données provisoires publiées avec retard |
   | Pluie (NASA POWER) | 7 jours | Délai de traitement des données satellite |
   | Google Trends | 8 jours | Une semaine est datée par son premier jour |

5. **Rattachement aux séances.** Pour chaque séance, on prend la **dernière valeur disponible** (`merge_asof` vers le passé), avec un âge maximal (7 à 21 jours selon la source). Au-delà, la valeur reste vide plutôt que d'être recopiée indéfiniment.
6. **Cible et amorçage.** La cible est calculée (§3). Les **120 premières séances** sont retirées, car les fenêtres glissantes (jusqu'à 120 jours) n'y sont pas encore complètes. C'est pourquoi le dataset commence le 05/07/2013 alors que le Merval de Rava commence en janvier 2013.

**Pourquoi des variations plutôt que des niveaux ?** Les niveaux changent d'échelle avec l'inflation et les régimes (un dollar à 5 pesos en 2013, à plus de 1 000 en 2025). Les variations restent comparables d'une époque à l'autre.

**Valeurs manquantes.** Elles sont laissées vides dans le dataset. Le modèle les remplace par la **médiane de la période d'entraînement** (§8). Dans le dataset final, toutes les features utilisées sont remplies à plus de 99 %.

---

## 6. Contrôles qualité et corrections

### 6.1 Contrôles automatiques (exécution du 28/11/2026)

| Contrôle | Résultat | Attendu |
|---|---|---|
| Désaccord médian CCL Galicia / YPF | 0,6 % | Quelques % au plus |
| Corrélation quotidienne Merval / `GGAL.BA` | 0,87 | > 0,50 |
| CCL ÷ officiel, médiane 2016-2018 (sans contrôle des changes) | 1,002 | Proche de 1 |
| Facteur de recalage YPF | 10 sur les 3 239 séances | Constant |
| Sources téléchargées | 15/15 « ok » | Aucune copie ancienne |

### 6.2 Trois corrections après inspection des données

Une première version du dataset a été inspectée colonne par colonne. Trois défauts ont été corrigés :

| Problème constaté | Preuve | Correction |
|---|---|---|
| **Dollar officiel et blue arrondis au peso** (source Bluelytics) | 100 % de valeurs entières chaque année. Quand le dollar valait 5 à 16 pesos (2013-2016), cela faisait jusqu'à 10 % d'erreur : en mars 2016, l'officiel sautait de 15 à 16 d'un jour à l'autre | Officiel pris dans l'**API BCRA (série 5)**, précise et quotidienne. Aucune source précise n'existant pour le blue, `gap_blue` et `gap_blue_chg_20` sont **retirés du modèle** (`gap_ccl` mesure la même chose avec des données exactes) |
| **Google Trends « comprar dólares » vide avant 2019** | Valeur 0 de 55 % à 100 % du temps de 2013 à 2018 : trop peu de recherches pour Google | Features `trend_comprar_dolares_*` **retirées du modèle**. « Corralito » (aucun zéro) est conservé |
| **Sauts mécaniques à la banque centrale** | Réserves +59 % en 5 jours en avril 2025 (versement du FMI), 21 épisodes au-dessus de 10 % ; dépôts +26 % fin septembre 2024 (amnistie fiscale) | **Écrêtage** des variations à environ ±10 % (5 séances) et ±20 % (20 séances) |

**Pourquoi l'écrêtage plutôt que supprimer les sauts un par un ?** Certains sauts sont clairement mécaniques (prêts du FMI de 2018, 2019, 2022, 2025), d'autres sont ambigus. Choisir à la main lesquels effacer serait arbitraire. L'écrêtage applique la **même règle à tous les jours**, n'utilise aucune information future, et garde un vrai signal fort (par exemple la fuite des dépôts de septembre 2019, −15 %) au plafond, tout en empêchant un prêt du FMI d'écraser l'échelle. C'est important pour la régression logistique, sensible aux valeurs extrêmes.

**Après correction :** 0 % de valeurs entières pour l'officiel de 2013 à 2022 ; en mars 2016, la brecha CCL varie entre −1 % et +2 %, comme attendu sans contrôle des changes.

> **Transparence :** ces corrections ont été faites **après** avoir vu une première fois les résultats du test final. Elles ont été décidées pour des raisons de qualité des données (arrondi, zéros, sauts mécaniques), pas pour améliorer les scores. D'ailleurs, le modèle retenu (jeu A) n'utilise aucune des colonnes corrigées.

---

## 7. Le dataset final en chiffres

| Élément | Valeur |
|---|---|
| Fichier | `data/processed/dataset.csv` |
| Période | 05/07/2013 → 27/11/2026 |
| Taille | **3 239 séances × 43 colonnes**, soit environ 139 000 valeurs |
| Features utilisées par le modèle | 9 (jeu A), 21 (jeu B) ou 25 (jeu C) |
| Séances avec cible connue | 3 219 (les 20 dernières sont en attente) |
| Séances de krach | **409 (12,7 %)** |
| Épisodes de krach | **29** sur 2013-2026, dont **22** dans la période évaluée (2017-2026) |

**Pourquoi 43 colonnes alors que le modèle en utilise au plus 25 ?** Les autres colonnes sont gardées pour la transparence et l'application : colonnes intermédiaires (`merval_ars`, `merval_usd`, `ccl_ggal`, `ccl_ypf`, `ypf_factor`, `ccl`, `official`, `blue`, `res_level`, `dep_level`, `trend_*_index`, `argt_price`), colonnes écartées pour qualité (`gap_blue`, `gap_blue_chg_20`, `trend_comprar_dolares_*`) et la cible `target`.

**Pourquoi « seulement » 3 239 lignes ?** En données quotidiennes sur un seul pays, une ligne = une séance : 13 ans de bourse donnent environ 3 200 lignes. Il n'y a pas de taille minimale imposée : c'est la **qualité** des données qui compte, d'où les contrôles du §6. La vraie limite statistique n'est pas le nombre de lignes mais le **nombre d'épisodes de krach** (22 évalués), car des jours voisins d'un même krach se ressemblent beaucoup.

### D'où viennent les krachs ?

Comme la cible est le Merval **en dollars**, un krach peut venir d'une chute des actions **ou** d'une envolée du dollar. Sur les 22 épisodes évalués :

| Cause principale | Épisodes | Exemples |
|---|---|---|
| **Chute des actions** (Merval en pesos qui baisse) | 13 | Covid février 2020 (actions −46 %), 2023, la plupart des krachs de 2025-2026 |
| **Envolée du dollar** (CCL qui monte) | 8 | Avril 2018 (CCL +97 %), avril 2022 (actions −0,6 % seulement), mai 2024 (actions **en hausse** de 3,9 %, CCL +27 %) |
| Les deux à parts égales | 1 | Primaires d'août 2019 (actions −45 %, CCL +45 %) |

**Conséquence :** dans environ un tiers des cas, le krach **est** une crise du peso. Pour ces épisodes, la question « la fuite des capitaux annonce-t-elle le krach ? » est en partie circulaire. Nous gardons quand même cette cible : un investisseur qui compte en dollars perd de l'argent dans les deux cas, et c'est ce risque qu'il veut anticiper. Le test de robustesse sur l'ETF ARGT (§10.5) utilise une cible qui ne dépend pas du CCL.

---

## 8. Le modèle

### 8.1 Les modèles comparés

Plutôt que de choisir un modèle à l'avance, le projet en compare **trois**, chacun sur les jeux A, B et C (9 combinaisons), plus **deux références simples** :

| Modèle | Principe en une phrase | Réglages (volontairement prudents) |
|---|---|---|
| **Régression logistique** | Une somme pondérée des features, transformée en probabilité entre 0 et 1 | Régularisation forte (`C = 0,05`), features standardisées |
| **Random Forest** | Moyenne de 200 petits arbres de décision, chacun entraîné sur un échantillon différent | Profondeur 4, au moins 60 séances par feuille |
| **Gradient Boosting** | Des arbres ajoutés un à un, chacun corrigeant les erreurs des précédents | Profondeur 2, apprentissage lent (0,03), 150 arbres, au moins 80 séances par feuille |
| *Référence 1 : fréquence historique* | Prédit pour tous les jours la part de krachs observée dans le passé | — |
| *Référence 2 : volatilité seule* | Régression logistique avec une seule feature, `mkt_vol_20` | — |

**Pourquoi des réglages aussi prudents ?** Avec une vingtaine d'épisodes de krach, un modèle complexe apprendrait par cœur les particularités de chaque crise (sur-apprentissage). Des arbres peu profonds et une forte régularisation l'en empêchent. C'est aussi pourquoi **les réseaux de neurones ont été écartés** : ils demandent beaucoup plus de données.

**Pourquoi des références ?** Un modèle n'est utile que s'il fait mieux que des règles triviales. Si la volatilité seule fait aussi bien, les autres features n'apportent rien.

### 8.2 Le modèle retenu : régression logistique, jeu A

Il a obtenu la meilleure note (PR-AUC) sur la **période de développement** (avant 2024), seul critère de choix autorisé.

**Comment il fonctionne :**
1. Les valeurs manquantes sont remplacées par la médiane de la période d'entraînement.
2. Chaque feature est standardisée (moyenne 0, écart-type 1), pour que les coefficients soient comparables.
3. Le modèle calcule un score = somme des features × leurs coefficients, puis le transforme en probabilité.
4. **Classes déséquilibrées :** les krachs ne représentent que 12,7 % des jours. Pendant l'entraînement, chaque jour de krach reçoit un poids plus élevé (`class_weight = balanced`), sinon le modèle apprendrait à toujours prédire « pas de krach ».
5. **Calibration :** ces poids gonflent les probabilités. Elles sont donc recalibrées (méthode de Platt) sur les prédictions **passées** hors échantillon, pour qu'une probabilité de 20 % corresponde à environ 20 % de krachs réels.

**Seuil d'alerte :** une alerte est déclenchée quand la probabilité dépasse **7,7 %**. Ce seuil maximise le score F1 sur la période de développement.

**Remarque importante :** le jeu A **n'utilise aucun signal de fuite des capitaux**. Le modèle retenu ne répond donc pas, à lui seul, à la question du projet : c'est la comparaison A contre B (§10.3) qui y répond.

---

## 9. Méthode d'évaluation

### 9.1 Validation « walk-forward » (dans le temps)

On ne mélange **jamais** les jours au hasard : en finance, ce serait laisser le modèle apprendre sur le futur.

- Le modèle est **réentraîné chaque année** sur tout le passé, puis testé sur l'année civile suivante.
- **Purge de 20 séances :** les 20 dernières séances avant chaque année testée sont retirées de l'entraînement, car leur cible dépend de prix situés dans l'année testée.
- Une année n'est testée que si l'entraînement contient au moins 750 séances et 20 jours de krach. La première année testée est donc **2017**.

### 9.2 Deux périodes

| Période | Dates | Rôle | Séances | Jours de krach | Épisodes |
|---|---|---|---|---|---|
| **Développement** | 2017 → fin 2023 | Choisir le modèle et le seuil | 1 681 | 256 (15,2 %) | 15 |
| **Test final** | 2024 → 2026 | Juger le modèle, **aucun choix fait dessus** | 670 | 86 (12,8 %) | 7 |

### 9.3 Les métriques

- **L'accuracy n'est pas utilisée :** un modèle qui ne prédit jamais de krach aurait 87 % de bonnes réponses.
- **PR-AUC (métrique principale) :** mesure si les jours de krach reçoivent des probabilités plus élevées que les autres, en se concentrant sur la classe rare. **Un modèle au hasard obtient la fréquence des krachs** (0,152 en développement, 0,128 en test final). Il faut faire nettement mieux.
- **ROC-AUC :** même idée, sur toutes les classes. Hasard = 0,50.
- **Score de Brier :** erreur moyenne des probabilités (plus bas = mieux). Il vérifie que les probabilités annoncées sont fiables.
- **Métriques « client » :** krachs détectés (alerte active dans les 20 séances avant le début du krach ; une alerte qui démarre pendant la chute ne compte pas), avance de l'alerte, fausses alertes par an, part des jours en alerte.

---

## 10. Résultats

### 10.1 Tous les modèles (PR-AUC)

| Modèle | Développement | Test final |
|---|---|---|
| *Hasard (fréquence des krachs)* | *0,152* | *0,128* |
| *Référence : fréquence historique* | 0,128 | 0,119 |
| *Référence : volatilité seule* | 0,137 | 0,079 |
| **Logistique A (retenu)** | **0,151** | **0,129** |
| Logistique B | 0,118 | 0,178 |
| Logistique C | 0,114 | 0,179 |
| Random Forest A | 0,140 | 0,118 |
| Random Forest B | 0,147 | 0,139 |
| Random Forest C | 0,142 | 0,147 |
| Boosting A | 0,134 | 0,102 |
| Boosting B | 0,148 | 0,143 |
| Boosting C | 0,126 | 0,165 |

### 10.2 Le modèle retenu en détail

| Mesure | Développement | Test final |
|---|---|---|
| PR-AUC (hasard) | 0,151 (0,152) | 0,129 (0,128) |
| ROC-AUC (hasard = 0,50) | 0,52 | 0,53 |
| Brier (référence « fréquence historique ») | 0,141 (0,133) | 0,114 (0,113) |
| Krachs détectés | 10 / 15 | 7 / 7 |
| Fausses alertes par an | 3,7 | 2,3 |
| Part des jours en alerte | **57 %** | **76 %** |
| Précision (part des jours d'alerte réellement suivis d'un krach) | 18 % | 14 % |

### 10.3 La question du projet : B fait-il mieux que A ?

À modèle identique (régression logistique) :

| Période | A | B | Écart B − A | Intervalle à 90 % de l'écart |
|---|---|---|---|---|
| Développement | 0,151 | 0,118 | **−0,034** | [−0,069 ; −0,001] |
| Test final | 0,129 | 0,178 | **+0,049** | [+0,007 ; +0,123] |

L'intervalle est obtenu par bootstrap par blocs de 60 séances (`artifacts/report.json`, champ `comparison`). **Les deux intervalles excluent zéro, mais dans des sens opposés** : A fait mieux que B en développement, B fait mieux que A en test final. Les deux différences sont donc « réelles » sur leur période, mais **le sens s'inverse d'une période à l'autre**. Il n'y a donc pas de gagnant stable. On ne peut pas conclure que la fuite des capitaux aide (ni qu'elle nuit) de façon générale. De plus, l'intervalle de développement touche presque zéro (−0,001).

### 10.4 Stabilité dans le temps (PR-AUC, régression logistique)

Le « hasard » d'une année est la part de jours de krach de cette année. Il change beaucoup d'une année à l'autre, ce qui oblige à comparer chaque score à son propre hasard.

| Année | Jours de krach | Hasard | A | B |
|---|---|---|---|---|
| 2017 | 0 / 246 | — | — | — |
| 2018 | 76 / 243 | 0,31 | 0,36 | 0,36 |
| 2019 | 57 / 244 | 0,23 | **0,16** | **0,16** |
| 2020 | 56 / 241 | 0,23 | 0,39 | 0,43 |
| 2021 | 8 / 242 | 0,03 | 0,02 | 0,02 |
| 2022 | 27 / 242 | 0,11 | 0,12 | 0,18 |
| 2023 | 32 / 223 | 0,14 | 0,20 | 0,32 |
| 2024 | 3 / 244 | 0,01 | 0,01 | 0,01 |
| 2025 | 63 / 224 | 0,28 | 0,30 | 0,32 |
| 2026 | 20 / 202 | 0,10 | 0,13 | 0,16 |

- **2017** n'a aucun jour de krach, donc on ne peut pas calculer de score.
- **En 2019**, l'année des primaires d'août, les deux jeux font **moins bien que le hasard**. C'est pourtant la crise la plus liée à la fuite des capitaux.
- **2020 (Covid) et 2023** tirent les moyennes vers le haut. Les autres années, les scores restent proches du hasard.
- **B est au niveau de A ou au-dessus presque chaque année.** Pourtant, sur toute la période de développement, il fait moins bien (§10.3). Cela suggère que B **classe bien les jours à l'intérieur d'une année**, mais que ses probabilités ne sont **pas comparables d'une année à l'autre**. C'est une hypothèse, que nous n'avons pas vérifiée.

**Par régime de change :**

| Période | Jours de krach | Hasard | A | B |
|---|---|---|---|---|
| Change libre 2015-2019 | 130 / 651 | 0,20 | **0,24** | 0,16 |
| Contrôles 2019-2025 | 156 / 1 341 | 0,12 | 0,10 | 0,11 |
| Depuis la levée d'avril 2025 | 56 / 359 | 0,16 | 0,16 | **0,20** |

Les résultats changent selon le régime. Pendant le change libre, seul A dépasse un peu le hasard. Pendant les contrôles, **ni A ni B ne battent le hasard**. Depuis la levée d'avril 2025, B prend l'avantage, mais sur 359 séances seulement.

### 10.5 Test de robustesse sur l'ETF ARGT

Même expérience avec une cible calculée sur ARGT (coté en dollars, donc sans CCL). Sur le test final, le modèle A obtient une PR-AUC de 0,030 pour un hasard à 0,046, et une ROC-AUC de 0,26 : **moins bien que le hasard**. Le modèle B fait à peine mieux (PR-AUC 0,034, ROC-AUC 0,35), mais reste aussi sous le hasard. C'est la même chose en développement : A obtient 0,059 et B 0,054, pour un hasard de 0,064. **L'avantage de B sur le test final ne se retrouve donc pas avec une cible qui ne dépend pas du CCL.**

### 10.6 Le score du jour

Au 27/11/2026, le modèle donne une **probabilité de krach de 28 %** (seuil 7,7 %, fréquence historique 12,7 %), donc une alerte. Elle vient surtout du groupe « Marché local » (+13 points) et du « Contexte mondial » (+6 points), ce qui correspond à la chute en cours depuis octobre 2026. **Vu les résultats ci-dessus, ce score ne doit pas servir à décider.**

---

## 11. Le modèle est-il pertinent ?

**Réponse honnête : non, pas en l'état.**

1. **Il ne bat pas le hasard.** Sa PR-AUC est égale à la fréquence des krachs sur les deux périodes, sa ROC-AUC est proche de 0,50, et ses probabilités sont légèrement moins fiables que la simple fréquence historique (Brier).
2. **Le « 7 krachs détectés sur 7 » est trompeur.** Le modèle est en alerte 76 % du temps : une alarme qui sonne presque toujours finit forcément par sonner avant un krach. L'avance médiane de 20 séances (le maximum possible) montre que l'alerte était souvent **déjà allumée** bien avant. Pour un client, une telle alerte est inutilisable.
3. **L'apport de la fuite des capitaux n'est pas démontré.**
   - Le jeu B fait **nettement moins bien** que A en développement, puis **nettement mieux** en test final. Les deux intervalles à 90 % excluent zéro (§10.3), donc le sens de l'écart s'inverse vraiment.
   - Le gain de B en test final peut s'expliquer en partie par la cible. Certains krachs de cette période sont des envolées du dollar, par exemple celui de mai 2024 (§7). Les features CCL voient forcément ce type de krach.
   - Ce gain disparaît avec la cible ARGT (§10.5), qui ne dépend pas du CCL.
4. **On ne peut pas « choisir après coup » le meilleur modèle du test final** (Logistique C, 0,179). Ce serait utiliser le test pour décider, ce qui fausse l'évaluation.

**Ce qui est solide, en revanche, c'est la méthode :** pas de fuite d'information (délais de publication, walk-forward, purge), une période de test réservée, des références simples, des métriques adaptées aux classes rares et des contrôles qualité des données. **Un résultat négatif obtenu avec une méthode rigoureuse est un vrai résultat** : avec ces données publiques et cette définition du krach, nous ne pouvons pas prouver que la fuite des capitaux annonce les krachs argentins un mois à l'avance.

**Explications probables :**
- beaucoup de krachs sont déclenchés par des **événements soudains** (résultats d'élections, annonces politiques, Covid) qui ne laissent pas de signal préalable ;
- **peu d'épisodes** (15 en développement) pour apprendre ;
- les **régimes de change** ont changé plusieurs fois (contrôles 2011-2015, change libre 2016-2019, contrôles 2019-2025, levée en avril 2025) : une relation apprise dans un régime ne vaut pas forcément dans le suivant ;
- dans un tiers des cas, la crise du peso **est** le krach (§7), elle ne le précède pas ;
- un seuil d'alerte trop bas (7,7 %), choisi par le F1, qui pousse à alerter presque tout le temps.

---

## 12. Limites

### Données
- **Peu d'événements :** 22 épisodes de krach évalués ; toute conclusion statistique est fragile.
- **Délais de publication supposés :** 1, 3, 7 et 8 jours sont des hypothèses prudentes, non vérifiées une à une (réglables dans `config.py`).
- **Séries révisées :** les données de la BCRA sont utilisées telles que publiées aujourd'hui, pas telles qu'elles étaient connues à l'époque.
- **Écrêtage :** il réduit l'effet des sauts mécaniques sans les supprimer (un prêt du FMI reste au plafond pendant quelques semaines).
- **Dollar blue non utilisé :** aucune source gratuite et précise trouvée.
- **Google Trends :** indice relatif, fenêtres raccordées, bibliothèque `pytrends` archivée depuis avril 2025 ; Google peut bloquer les requêtes.
- **Dépendance aux sites :** la lecture du Merval dépend de la mise en page de Rava ; le raccord d'échelle MSCI repose sur un facteur unique.
- **CCL :** il repose sur deux entreprises (Galicia, YPF). Un événement propre à l'une d'elles peut le fausser, même si le recoupement limite ce risque.

### Cible
- Le seuil (−15 %) et l'horizon (20 séances) sont des **choix** ; d'autres valeurs donneraient d'autres épisodes.
- Un tiers des krachs sont des **crises du peso** plutôt que des chutes d'actions (§7).
- Les jours **pendant** une chute déjà commencée sont aussi étiquetés 1, alors qu'une alerte précoce doit prévenir **avant**.

### Évaluation
- **Le test final n'est plus totalement « vierge » :** les corrections du §6 ont été faites après une première lecture de ses résultats (pour des raisons de qualité, et sans effet sur le modèle retenu).
- **Environnement :** les résultats de ce rapport ont été obtenus sous Python 3.14, alors que le projet a été prévu pour Python 3.9.6. Une exécution sous une autre version peut donner des chiffres très légèrement différents, sans changer les conclusions.

---

## 13. Pistes d'amélioration

Toute amélioration doit être choisie **uniquement sur la période de développement**, et le rapport devra indiquer que le test final a déjà été consulté.

1. **Étude d'événement avant toute modélisation.** Comparer chaque feature dans les 20 séances précédant chaque krach à sa valeur des jours normaux. Si aucun signal ne bouge, aucun modèle ne pourra prédire ; si certains bougent, ils guident le choix des features.
2. **Moins de features, choisies pour des raisons économiques.** 21 features pour 15 épisodes, c'est trop : un petit jeu (par exemple `gap_ccl_chg_20`, `ccl_ret_20`, `res_chg_20`, `dep_chg_20`, `mkt_vol_20`) réduirait le sur-apprentissage.
3. **Un seuil d'alerte réaliste.** Le choisir sous contrainte (par exemple « en alerte au plus 20 % du temps » ou « au plus 2 fausses alertes par an ») plutôt qu'en maximisant le F1.
4. **Tenir compte des régimes de change.** Ajouter une variable « contrôle des changes actif » (0/1), ou la combiner avec la brecha, qui n'a pas le même sens avec et sans contrôle.
5. **Mieux cibler l'alerte précoce.** Retirer de l'entraînement les jours où la chute a déjà commencé, ou prédire seulement le **début** des krachs.
6. **Tester d'autres définitions du krach** (−10 % sur 10 séances, −20 % sur 40 séances) et présenter **tous** les résultats, pas seulement le meilleur.
7. **Séparer les deux types de krach** (chute des actions / envolée du dollar) pour vérifier si la fuite des capitaux annonce au moins les premiers.
8. **Élargir les données si nécessaire :** d'autres pays émergents ayant connu des crises de change (Turquie, Brésil…) pour avoir plus d'épisodes.
9. **Explications plus fines :** remplacer l'explication actuelle (chaque groupe remis à sa médiane) par des valeurs SHAP.
10. **Reproductibilité :** figer une copie datée du dataset utilisée pour les résultats du rapport, car les sources sont retéléchargées à chaque lancement.

---
