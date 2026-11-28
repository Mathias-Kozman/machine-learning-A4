"""Configuration centrale. Tous les choix du projet sont ici."""
from pathlib import Path

APP_NAME = "Merval Alert"  # nom provisoire de la startup : à remplacer

ROOT = Path(__file__).resolve().parent.parent
PATHS = {
    "raw": ROOT / "data" / "raw",              # téléchargements
    "processed": ROOT / "data" / "processed",  # table des signaux
    "artifacts": ROOT / "artifacts",           # résultats lus par l'application
}


# --- Collecte ---------------------------------------------------------------
START_DATE = "2010-01-01"
RAIN_START_DATE = "2001-01-01"  # plus ancien pour calculer la normale saisonnière

YAHOO_TICKERS = {
    "ggal_ba": "GGAL.BA",
    "ggal": "GGAL",
    "ypf_ba": "YPFD.BA",
    "ypf": "YPF",
    "soy": "ZS=F",
    "vix": "^VIX",
    "tnx": "^TNX",
    "eem": "EEM",
    "argt": "ARGT",  # ETF coté en dollars : test de robustesse sans CCL
}
REQUIRED_SOURCES = ["merval", "yahoo_ggal_ba", "yahoo_ggal"]
# En dessous, l'historique Yahoo est considéré comme tronqué (environ 4 ans)
MIN_YAHOO_ROWS = 1000

# Merval en pesos : Yahoo (^MERV) ne fournit plus l'historique depuis la reprise
# de l'indice par MSCI le 19/10/2026. On lit les pages mensuelles de Rava.
RAVA_URL = "https://www.rava.com/cotizaciones/historico/merval/{year}/{month:02d}/"
RAVA_ROBOTS_URL = "https://www.rava.com/robots.txt"
RAVA_START = (2013, 1)      # début de l'historique proposé par Rava
RAVA_PAUSE_SECONDS = 1.0    # pause entre deux pages
# Clôture S&P Merval du 16/10/2026 = 100 000 points de la base MSCI
MERVAL_REBASE_FACTOR = 2_848_945.20 / 100_000

GGAL_ADR_RATIO = 10  # actions locales par ADR Galicia
# Le ratio YPF dépend de l'ajustement des divisions d'actions chez Yahoo
# (division 10 pour 1 en août 2026). Il est recalé chaque jour, à une
# puissance de 10 près, sur le CCL de Galicia (voir features.compute_ccl).

BCRA_URL = "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias"
BCRA_RESERVES_ID = 1
# Dépôts du secteur privé non financier en devises, en millions de USD (quotidien).
# Libellé vérifié dans le catalogue de l'API le 27/11/2026.
BCRA_USD_DEPOSITS_ID = 108
# Dollar officiel précis (Bluelytics est arrondi au peso). Catalogue vérifié le 28/11/2026.
BCRA_OFFICIAL_ID = 5   # Tipo de cambio mayorista de referencia (Com. A 3500)
# Écrêtage des variations BCRA (en log) : limite l'effet des prêts FMI et de l'amnistie 2024
BCRA_CLIP_5 = 0.10     # environ ±10 % sur 5 séances
BCRA_CLIP_20 = 0.20    # environ ±20 % sur 20 séances

RAIN_POINTS = {  # zone du soja (Pampa) : (latitude, longitude)
    "Pergamino": (-33.89, -60.57),
    "Venado Tuerto": (-33.75, -61.97),
    "Rio Cuarto": (-33.12, -64.35),
    "Marcos Juarez": (-32.70, -62.11),
}

TREND_TERMS = {"comprar_dolares": "comprar dólares", "corralito": "corralito"}

# --- Délais de disponibilité (hypothèses prudentes) -------------------------
LAG_FX_BDAYS = 1       # dollar blue / officiel
LAG_BCRA_BDAYS = 3     # réserves et dépôts
LAG_RAIN_DAYS = 7      # NASA POWER
LAG_TRENDS_DAYS = 8    # semaine datée par son premier jour

# --- Cible ------------------------------------------------------------------
HORIZON = 20           # séances
CRASH_THRESHOLD = 0.15  # baisse de 15 % sous le niveau du jour

# --- Évaluation -------------------------------------------------------------
HOLDOUT_START = "2024-01-01"  # période finale : aucun choix n'est fait dessus
MIN_TRAIN_DAYS = 750
MIN_TRAIN_POSITIVES = 20
RANDOM_STATE = 42

REGIMES = [  # (début, libellé)
    ("1900-01-01", "Contrôles 2011-2015"),
    ("2015-12-17", "Change libre 2015-2019"),
    ("2019-09-01", "Contrôles 2019-2025"),
    ("2025-04-14", "Depuis la levée d'avril 2025"),
]
