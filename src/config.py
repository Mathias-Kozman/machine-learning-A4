from pathlib import Path
from datetime import date

# Racine du projet
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

# Fenêtre temporelle par défaut
START_DATE = "2015-01-01"
END_DATE = date.today().isoformat()

# Endpoints Bluelytics
BLUELYLICTS_CSV_URL = "https://api.bluelytics.com.ar/v2/evolution.csv"
BLUELYLICTS_JSON_URL = "https://api.bluelytics.com.ar/v2/evolution.json"
BLUELYLICTS_LATEST_URL = "https://api.bluelytics.com.ar/v2/latest"

# Tickers Yahoo Finance (marchés argentins, matières premières, risque global)
MARKET_TICKERS = {
    "merval": "^MERV",         # S&P Merval (peut être indisponible selon le flux YF)
    "merval_ba": "MERV.BA",    # Alternative Buenos Aires si disponible
    "argt_etf": "ARGT",        # Global X MSCI Argentina ETF (très fiable)
    "ggal": "GGAL",            # Grupo Financiero Galicia (ADR très liquide)
    "ypf": "YPF",              # YPF S.A. (ADR)
    "usd_ars_yf": "ARS=X",     # USD/ARS spot (référence)
    "soybeans": "ZS=F",        # Soja
    "corn": "ZC=F",            # Maïs
    "wheat": "ZW=F",           # Blé
    "wti_oil": "CL=F",         # Pétrole WTI
    "vix": "^VIX",             # Volatilité implicite US
    "us10y": "^TNX",           # Taux US 10 ans (x10)
}

# Coordonnées représentatives de la zone agricole noyau (Pampa humide / Santa Fe - Córdoba)
PAMPA_COORDS = {
    "lat": -33.0,
    "lon": -61.5,
    "parameters": ["PRECTOTCORR", "T2M", "T2M_MAX"],
    "community": "AG",
}

# Requêtes Google Trends (Argentine)
TRENDS_KEYWORDS = [
    "dolar blue",
    "cepo cambiario",
    "inflacion argentina",
    "riesgo pais",
    "corrida bancaria",
]
TRENDS_GEO = "AR"

# En-têtes HTTP pour limiter les blocages anti-bot
HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/csv, */*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
    "Referer": "https://bluelytics.com.ar/",
}