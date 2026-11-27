import time
from io import StringIO
from typing import Dict, List, Optional
import pandas as pd
import requests
import yfinance as yf

from src.config import (
    BLUELYLICTS_CSV_URL,
    BLUELYLICTS_JSON_URL,
    END_DATE,
    HTTP_HEADERS,
    MARKET_TICKERS,
    RAW_DIR,
    START_DATE,
)


def _request_with_retry(
    url: str,
    params: Optional[dict] = None,
    retries: int = 3,
    pause: float = 1.5,
) -> requests.Response:
    last_exc: Optional[Exception] = None
    session = requests.Session()
    session.headers.update(HTTP_HEADERS)

    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, params=params, timeout=25)
            if resp.status_code == 403:
                resp = requests.get(
                    url,
                    params=params,
                    headers={"User-Agent": "curl/8.5.0", "Accept": "*/*"},
                    timeout=25,
                )
            resp.raise_for_status()
            return resp
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(pause * attempt)
    raise RuntimeError(f"Échec de requête vers {url} après {retries} tentatives : {last_exc}")


def fetch_bluelytics_fx(start_date: str = START_DATE, end_date: str = END_DATE) -> pd.DataFrame:
    """Récupère l'historique officiel vs blue dollar depuis Bluelytics (CSV puis JSON)."""
    df_long: Optional[pd.DataFrame] = None

    try:
        resp = _request_with_retry(BLUELYLICTS_CSV_URL)
        raw_csv = resp.text
        df_long = pd.read_csv(StringIO(raw_csv))
        (RAW_DIR / "bluelytics_evolution.csv").write_text(raw_csv, encoding="utf-8")
        df_long = df_long.rename(columns={"day": "date", "type": "source"})
    except Exception as csv_err:
        print(f"[WARN] Bluelytics CSV indisponible ({csv_err}), tentative JSON...")
        resp = _request_with_retry(BLUELYLICTS_JSON_URL)
        (RAW_DIR / "bluelytics_evolution.json").write_text(resp.text, encoding="utf-8")
        data = resp.json()
        df_long = pd.DataFrame(data)

    if df_long is None or df_long.empty:
        raise ValueError("Aucune donnée retournée par Bluelytics.")

    df_long["date"] = pd.to_datetime(df_long["date"], errors="coerce")
    df_long["source"] = df_long["source"].astype(str).str.strip().str.lower()
    df_long["value_buy"] = pd.to_numeric(df_long["value_buy"], errors="coerce")
    df_long["value_sell"] = pd.to_numeric(df_long["value_sell"], errors="coerce")
    df_long["value_mid"] = df_long[["value_buy", "value_sell"]].mean(axis=1)

    df_long = df_long.dropna(subset=["date", "source"])
    df_long = df_long[
        (df_long["date"] >= pd.to_datetime(start_date))
        & (df_long["date"] <= pd.to_datetime(end_date))
    ]

    pivoted = df_long.pivot_table(
        index="date",
        columns="source",
        values=["value_buy", "value_sell", "value_mid"],
        aggfunc="last",
    )
    pivoted.columns = [f"fx_{src}_{metric.replace('value_', '')}" for metric, src in pivoted.columns]
    pivoted = pivoted.sort_index().reset_index()

    if "fx_blue_sell" in pivoted.columns and "fx_oficial_sell" in pivoted.columns:
        pivoted["fx_brecha_pct"] = (
            (pivoted["fx_blue_sell"] - pivoted["fx_oficial_sell"]) / pivoted["fx_oficial_sell"]
        ) * 100.0

    out_path = RAW_DIR / "fx_bluelytics.parquet"
    pivoted.to_parquet(out_path, index=False)
    print(f"[OK] Bluelytics FX sauvegardé -> {out_path} ({len(pivoted)} lignes)")
    return pivoted


def fetch_market_series(start_date: str = START_DATE, end_date: str = END_DATE) -> pd.DataFrame:
    """Télécharge les séries de marché et matières premières via Yahoo Finance."""
    frames: List[pd.DataFrame] = []

    for col_name, ticker in MARKET_TICKERS.items():
        try:
            hist = yf.download(
                ticker,
                start=start_date,
                end=end_date,
                auto_adjust=True,
                progress=False,
            )
            if hist is None or hist.empty:
                print(f"[WARN] Aucune donnée pour {ticker} ({col_name})")
                continue

            if isinstance(hist.columns, pd.MultiIndex):
                close_series = hist["Close"].iloc[:, 0]
            else:
                close_series = hist["Close"]

            sub = pd.DataFrame({
                "date": pd.to_datetime(close_series.index).tz_localize(None),
                col_name: pd.to_numeric(close_series.values, errors="coerce"),
            }).dropna()
            frames.append(sub)
        except Exception as exc:
            print(f"[WARN] Erreur téléchargement {ticker} ({col_name}) : {exc}")

    if not frames:
        raise ValueError("Aucune série de marché n'a pu être récupérée.")

    market_df = frames[0]
    for sub in frames[1:]:
        market_df = pd.merge(market_df, sub, on="date", how="outer")

    if "us10y" in market_df.columns:
        market_df["us10y_pct"] = market_df["us10y"] / 10.0

    market_df = market_df.sort_values("date").reset_index(drop=True)
    out_path = RAW_DIR / "market_series.parquet"
    market_df.to_parquet(out_path, index=False)
    print(f"[OK] Séries marché sauvegardées -> {out_path} ({len(market_df)} lignes)")
    return market_df


def run_market_and_macro(start_date: str = START_DATE, end_date: str = END_DATE) -> Dict[str, pd.DataFrame]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    fx_df = fetch_bluelytics_fx(start_date=start_date, end_date=end_date)
    market_df = fetch_market_series(start_date=start_date, end_date=end_date)
    return {"fx": fx_df, "market": market_df}