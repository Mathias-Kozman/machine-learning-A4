# Guide de lancement

## 1. Préparer VS Code (une seule fois)

1.  Gardez de préférence Python 3.9.6 (version de référence). Les
    résultats de `RAPPORT.md` \[blocked\] ont été obtenus sous Python
    3.14, qui fonctionne aussi.
2.  Dans VS Code, installez l'extension Python de Microsoft.
3.  Dézippez le projet, puis **Fichier \> Ouvrir le dossier** et
    choisissez `merval-alert`.
4.  Recommandé : `Ctrl + Shift + P` \> `Python: Create Environment` \>
    `Venv` \> `Python 3.9.6`. Les bibliothèques resteront ainsi isolées
    de vos autres projets.
5.  Sinon : `Ctrl + Shift + P` \> `Python: Select Interpreter` \>
    `Python 3.9.6`.

## 2. Lancer

Ouvrez `main.py` et cliquez sur **Run** (le bouton « Run Python File »).
La touche `F5` fonctionne aussi, avec la configuration « Lancer Merval
Alert ».

`main.py` fait tout, dans l'ordre :

1.  Au premier lancement, il installe les bibliothèques de
    `requirements.txt` dans l'interpréteur choisi (quelques minutes,
    Internet nécessaire).
2.  Il télécharge les données (au premier lancement, la lecture des
    pages mensuelles de Rava pour le Merval prend quelques minutes de
    plus).
3.  Il entraîne et évalue les modèles (quelques minutes).
4.  Il ouvre l'application dans le navigateur (<http://localhost:8501>).

Au premier lancement, Streamlit peut demander une adresse e-mail dans le
terminal : appuyez simplement sur Entrée pour passer.

**Pour arrêter :** `Ctrl + C` dans le terminal de VS Code.

## 3. D'où viennent les données ?

Aucune donnée n'est fournie avec le projet. Elles sont retéléchargées à
chaque Run, et aussi avec le bouton « Actualiser les données » de
l'application.

Seule exception : un mois terminé de l'historique du Merval n'est lu
qu'une fois (dossier `data/raw/rava_merval`). Le mois en cours et le
précédent sont relus à chaque fois.

### Merval

Pourquoi pas Yahoo pour le Merval ?

Le 19/10/2026, MSCI a repris l'indice, avec une nouvelle base de 100 000
points. Au 27/11/2026, Yahoo ne renvoyait plus qu'une cotation pour
`^MERV`.

Le Merval vient donc des pages historiques de Rava, à partir de 2013.
L'ancienne échelle est raccordée avec le facteur 28,489452 (2 848 945,20
points = 100 000).

Le programme lit `robots.txt`, attend une seconde entre deux pages et
s'identifie. La lecture dépend de la mise en page du site.

Citez Rava comme source ; les conditions de réutilisation ne sont pas
précisées dans sa mention légale.

### Dollar officiel et banque centrale

Le dollar officiel vient de l'API de la BCRA, série 5 (« Com. A 3500 »,
taux de gros). Les réserves viennent de la série 1 et les dépôts en
dollars de la série 108.

Les variations des séries BCRA sont écrêtées à ±10 % sur 5 jours et ±20
% sur 20 jours, pour limiter l'effet des valeurs aberrantes.

### Conservation et disponibilité des données

Les fichiers créés dans `data/` sont la copie du dernier téléchargement.
Si une source ne répond pas, sa copie précédente est réutilisée et
l'application l'affiche.

Au tout premier lancement, il n'y a pas de copie : Merval et les deux
cours Galicia sont indispensables, les autres sources peuvent manquer.

La séance du jour n'est pas utilisée, car elle peut être incomplète.

## 4. Après chaque lancement : à vérifier

Le programme a tourné de bout en bout sur les vraies données le
28/11/2026, avec toutes les sources, y compris le lecteur de Rava.

Refaites ces contrôles après chaque nouveau lancement, avant de montrer
un résultat :

-   **Sources :** page « Méthode et limites », tableau en bas. Chaque
    source doit être `ok`, avec une dernière date récente.
-   **Banque centrale :** la remarque de la source `bcra` doit indiquer
    la série 108, « Depósitos del sector privado no financiero ».
    `status.json` doit afficher « officiel = série 5 ».
-   **CCL :** le terminal affiche le désaccord médian entre Galicia et
    YPF. Il devrait être de quelques pour cent au plus (0,6 % le
    28/11/2026). Un message `ATTENTION` signale un CCL suspect.
-   **Merval :** le terminal affiche sa corrélation quotidienne avec
    `GGAL.BA`, qui doit être nettement positive (alerte sous 0,50 ; 0,87
    le 28/11/2026). La remarque de la source `merval` donne la date des
    raccords d'échelle.
-   **Merval en dollars :** page « Signaux ». Un saut brutal d'un
    facteur 10 ou plus, ou une période vide, indique un problème de
    données. En base MSCI, le niveau est d'environ 60 dollars fin 2026,
    contre plus de 1 000 à l'ancienne échelle.
-   **Google Trends :** Google limite souvent les requêtes automatiques,
    et la bibliothèque `pytrends` n'est plus maintenue. Si les sources
    `trends_...` sont absentes, le modèle tourne sans ces signaux :
    dites-le dans votre présentation. Vous pouvez réessayer plus tard.

**Signaux exclus du modèle (ils restent téléchargés et affichés) :**

-   les recherches « comprar dólares », car elles valent 0 avant 2019 ;
-   l'écart du dollar blue, car Bluelytics arrondit les cours au peso.

## 5. Période finale

Attention à la période finale (depuis 2024) : si vous modifiez les
signaux ou les modèles après avoir vu ses résultats, elle n'est plus un
test neutre. Dites-le dans votre présentation.

Les corrections du 28/11/2026 (série 5, retrait de l'écart blue et de «
comprar dólares », écrêtage) ont été faites après avoir vu une première
fois les résultats de la période finale. Ce sont des corrections de
qualité des données, pas des réglages du modèle, mais la période finale
n'est plus parfaitement neutre.

## 6. Problèmes fréquents

Les commandes se tapent dans le terminal de VS Code.

  ------------------------------------------------------------------------------------------
  Problème                                            Solution
  --------------------------------------------------- --------------------------------------
  Yahoo n'a renvoyé aucune donnée                     `python -m pip install -U yfinance`,
                                                      puis relancez plus tard

  `aucune cotation lue sur https://www.rava.com...`   La mise en page de Rava n'est pas
                                                      celle attendue. Envoyez
                                                      `data/raw/rava_debug.html`

  `robots.txt` de Rava interdit ou erreur 403         Le site refuse les programmes.
                                                      N'essayez pas de contourner le blocage
                                                      : il faut une autre source

  Historique insuffisant                              Le message liste les trois sources
                                                      nécessaires avec leur nombre de
                                                      cotations. Mettez à jour yfinance,
                                                      puis relancez. Si une source reste
                                                      courte, envoyez `data/raw/status.json`
                                                      et le fichier CSV de cette source

  502 Bad Gateway (BCRA)                              Panne du côté du serveur : relancez
                                                      plus tard ou cliquez sur « Actualiser
                                                      les données ». En attendant, le projet
                                                      tourne sans ces signaux

  `ModuleNotFoundError`                               Vérifiez l'interpréteur choisi en bas
                                                      à droite, puis relancez `main.py`

  L'installation échoue                               Créez un environnement neuf (étape
                                                      1.4), puis relancez

  Erreur de certificat sur une source                 `python -m pip install -U certifi` ;
                                                      ne désactivez pas la vérification

  Port 8501 déjà utilisé                              Streamlit en choisit un autre : lisez
                                                      l'adresse dans le terminal

  F5 ne démarre pas                                   Utilisez le bouton « Run Python File »

  Streamlit demande une adresse e-mail                Appuyez simplement sur Entrée
  ------------------------------------------------------------------------------------------

## 7. Où se trouve quoi ?

  -----------------------------------------------------------------------
  Fichier                             Rôle
  ----------------------------------- -----------------------------------
  `main.py`                           Le fichier à lancer

  `merval_alert/pipeline.py`          Enchaîne les étapes

  `merval_alert/config.py`            Réglages : nom de la startup, seuil
                                      de krach, dates, délais, série BCRA

  `merval_alert/collect.py`           Téléchargement des données

  `merval_alert/rava.py`              Historique du Merval (Rava) et
                                      raccord d'échelle

  `merval_alert/features.py`          CCL, signaux, cible

  `merval_alert/model.py`             Modèles et évaluation

  `app/streamlit_app.py`              Application web

  `RAPPORT.md`                        Rapport complet : données, modèle,
                                      résultats, limites
  -----------------------------------------------------------------------

Le nom « Merval Alert » est provisoire : changez `APP_NAME` dans
`config.py`.

## 8. Pour la soutenance : questions probables

-   **Pourquoi pas l'accuracy ?** Les krachs sont rares : ne jamais
    alerter donnerait un bon score.
-   **Comment évitez-vous la fuite d'information ?** Délais de
    publication, validation dans le temps, purge de 20 séances. Les
    signaux du jour t n'utilisent que des données disponibles ce
    jour-là.
-   **Qu'est-ce qui prouve l'apport des signaux de change ?** Rien pour
    l'instant. B fait mieux que A sur la période finale (intervalle à 90
    % de +0,007 à +0,123), mais moins bien sur la période de
    développement (de −0,069 à −0,001), et ce gain disparaît sur ARGT.
    L'apport n'est donc pas démontré (voir RAPPORT.md, §10).
-   **Votre modèle fait-il mieux que le hasard ?** Non : PR-AUC de 0,129
    contre 0,128 sur 2024-2026. « 7 krachs sur 7 détectés » est
    trompeur, car le modèle est en alerte 76 % du temps.
-   **Combien de données avez-vous ?** 3 239 séances × 43 colonnes
    (environ 139 000 valeurs), de juillet 2013 à novembre 2026. Le prof
    n'impose pas de taille : c'est la qualité qui compte, d'où les
    contrôles du §4.
-   **Les délais de publication sont-ils exacts ?** Non, ce sont des
    hypothèses, réglables dans `config.py`.
-   **Pourquoi pas de SHAP ?** L'explication remplace chaque groupe de
    signaux par sa médiane passée. C'est plus simple, mais approximatif.
