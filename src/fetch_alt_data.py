import time
from typing import Dict, List, Optional
import pandas as pd
import requests
from urllib3.util.retry import Retry
from pytrends.request import TrendReq

from src.config import (
    END_DATE,
    PAMPA_COORDS,
    RAW_DIR,
    START_DATE,
    TRENDS_GEO,
    TRENDS_KEYWORDS,
)

# Patch global pour compatibilité pytrends / urllib3 récents (method_whitelist -> allowed_methods)
_ORIG_RETRY_INIT = Retry.__init__


def _patched_retry_init(self, *args, **kwargs):
    if "method_whitelist" in kwargs:
        allowed = kwargs.pop("method_whitelist")
        kwargs.setdefault("allowed_methods", allowed)
    return _ORIG_RETRY_INIT(self, *args, **kwargs)


Retry.__init__ = _patched_retry_init


def fetch_nasa_power_weather(
    start_date: str = START_DATE,
    end_date: str = END_DATE,
) -> pd.DataFrame:
    """Récupère les données météo quotidiennes (précipitations, températures) via NASA POWER."""
    url = "https://power.larc.nasa.gov/api/temporal/daily/point"
    params = {
        "parameters": ",".join(PAMPA_COORDS["parameters"]),
        "community": PAMPA_COORDS["community"],
        "longitude": PAMPA_COORDS["lon"],
        "latitude": PAMPA_COORDS["lat"],
        "start": start_date.replace("-", ""),
        "end": end_date.replace("-", ""),
        "format": "JSON",
    }

    resp = requests.get(url, params=params, timeout=45)
    resp.raise_for_status()
    payload = resp.json()

    param_dict = payload.get("properties", {}).get("parameter", {})
    if not param_dict:
        raise ValueError("Réponse NASA POWER vide ou inattendue.")

    weather_df = pd.DataFrame(param_dict)
    weather_df.index = pd.to_datetime(weather_df.index, format="%Y%m%d", errors="coerce")
    weather_df.index.name = "date"
    weather_df = weather_df.reset_index()

    for col in PAMPA_COORDS["parameters"]:
        if col in weather_df.columns:
            weather_df[col] = pd.to_numeric(weather_df[col], errors="coerce")
            weather_df.loc[weather_df[col] <= -900, col] = pd.NA

    weather_df = weather_df.rename(
        columns={
            "PRECTOTCORR": "pampa_precip_mm",
            "T2M": "pampa_temp_c",
            "T2M_MAX": "pampa_temp_max_c",
        }
    ).sort_values("date").reset_index(drop=True)

    out_path = RAW_DIR / "nasa_power_pampa.parquet"
    weather_df.to_parquet(out_path, index=False)
    print(f"[OK] Météo NASA POWER sauvegardée -> {out_path} ({len(weather_df)} lignes)")
    return weather_df


def _build_trend_req() -> TrendReq:
    """Instancie TrendReq pour l'Argentine."""
    return TrendReq(hl="es-AR", tz=180, retries=2, backoff_factor=1.5)


def fetch_google_trends(
    keywords: List[str] = TRENDS_KEYWORDS,
    geo: str = TRENDS_GEO,
    start_date: str = START_DATE,
    end_date: str = END_DATE,
    sleep_seconds: float = 4.0,
) -> pd.DataFrame:
    """Récupère l'intérêt de recherche Google Trends en Argentine (avec repli gracieux)."""
    timeframe = f"{start_date} {end_date}"
    merged: Optional[pd.DataFrame] = None

    try:
        pytrends = _build_trend_req()
        for idx, kw in enumerate(keywords):
            try:
                pytrends.build_payload([kw], cat=0, timeframe=timeframe, geo=geo, gprop="")
                df_kw = pytrends.interest_over_time()
                if df_kw is not None and not df_kw.empty:
                    col_name = f"gt_{kw.replace(' ', '_')}"
                    series = df_kw[kw].rename(col_name)
                    sub = series.reset_index().rename(columns={"index": "date"})
                    sub["date"] = pd.to_datetime(sub["date"], errors="coerce").dt.tz_localize(None)
                    sub = sub.dropna(subset=["date"])
                    merged = sub if merged is None else pd.merge(merged, sub, on="date", how="outer")
            except Exception as kw_err:
                print(f"[WARN] Google Trends ignoré pour '{kw}' : {kw_err}")

            if idx < len(keywords) - 1:
                time.sleep(sleep_seconds)
    except Exception as init_err:
        print(f"[WARN] Initialisation Google Trends impossible ({init_err}) — poursuite sans GT.")

    if merged is None or merged.empty:
        merged = pd.DataFrame({"date": pd.to_datetime([start_date, end_date])})

    merged = merged.sort_values("date").drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)
    out_path = RAW_DIR / "google_trends_ar.parquet"
    merged.to_parquet(out_path, index=False)
    print(f"[OK] Google Trends sauvegardé -> {out_path} ({len(merged)} lignes)")
    return merged


def run_alt_data(
    start_date: str = START_DATE,
    end_date: str = END_DATE,
) -> Dict[str, pd.DataFrame]:
    """Exécute la collecte des données alternatives (NASA POWER + Google Trends)."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    weather_df = fetch_nasa_power_weather(start_date=start_date, end_date=end_date)
    trends_df = fetch_google_trends(start_date=start_date, end_date=end_date)
    return {"weather": weather_df, "trends": trends_df}