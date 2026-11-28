"""Téléchargement des données à chaque lancement. Chaque source est indépendante.

Si une source ne répond pas, sa dernière copie téléchargée est réutilisée et
signalée comme telle. L'état de chaque source est écrit dans status.json et
affiché par l'application.
"""
from __future__ import annotations

import json
import time
import warnings
from datetime import date, datetime

import pandas as pd
import requests

from . import config, rava

# Uniquement des caractères ASCII : certains serveurs rejettent les autres
HEADERS = {"User-Agent": "merval-alert/1.0 (projet etudiant)"}


def get_json(url: str, params: dict | None = None, tries: int = 5):
    last = None
    for attempt in range(tries):
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=60)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as error:
            last = error
            if attempt < tries - 1:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"échec sur {url} : {last}")


def clean_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Dates sans fuseau, triées et uniques ; colonnes numériques."""
    frame = frame.copy()
    frame["date"] = pd.to_datetime(frame["date"]).dt.normalize().astype("datetime64[ns]")
    for column in frame.columns.drop("date"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["date"]).dropna(how="all", subset=frame.columns.drop("date"))
    return frame.drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)


# --- Yahoo Finance ----------------------------------------------------------
def download_yahoo(ticker: str, **period) -> tuple[pd.DataFrame, str]:
    """Une requête Yahoo, avec trois essais. Renvoie (cours, dernière erreur)."""
    import yfinance as yf

    last_error = "réponse vide"
    for attempt in range(3):
        try:
            # auto_adjust=False : "Close" n'est pas corrigé des dividendes
            history = yf.Ticker(ticker).history(auto_adjust=False, **period)
        except Exception as error:  # yfinance lève des erreurs de types variés
            history, last_error = None, str(error)
        if history is not None and not history.empty:
            index = history.index
            if getattr(index, "tz", None) is not None:
                index = index.tz_localize(None)  # garde la date locale de la bourse
            frame = clean_frame(pd.DataFrame({"date": index,
                                              "close": history["Close"].to_numpy()}))
            # la séance du jour peut être incomplète : on ne garde que les jours clos
            keep = ((frame["close"] > 0)
                    & (frame["date"] >= pd.Timestamp(config.START_DATE))
                    & (frame["date"] < pd.Timestamp.today().normalize()))
            return frame[keep].reset_index(drop=True), ""
        if attempt < 2:
            time.sleep(3 * (attempt + 1))
    return pd.DataFrame(columns=["date", "close"]), last_error


def fetch_yahoo(ticker: str) -> pd.DataFrame:
    frame, error = download_yahoo(ticker, start=config.START_DATE)
    if len(frame) < config.MIN_YAHOO_ROWS:
        # réponse courte : on redemande tout l'historique et on garde le plus long
        full, full_error = download_yahoo(ticker, period="max")
        if len(full) > len(frame):
            frame = full
        error = error or full_error
    if frame.empty:
        raise RuntimeError(f"Yahoo n'a renvoyé aucune donnée pour {ticker} ({error})")
    return frame


# --- Dollar blue et officiel ------------------------------------------------
def parse_bluelytics(payload: list) -> pd.DataFrame:
    rows = pd.DataFrame(payload)
    rows["source"] = rows["source"].str.lower()
    rows = rows[rows["source"].isin(["blue", "oficial"])]
    table = rows.pivot_table(index="date", columns="source", values="value_sell", aggfunc="last")
    table = table.rename(columns={"oficial": "official"}).reset_index()
    return clean_frame(table[["date", "official", "blue"]])


def fetch_fx() -> pd.DataFrame:
    try:
        return parse_bluelytics(get_json("https://api.bluelytics.com.ar/v2/evolution.json"))
    except Exception as first_error:  # source de secours
        print(f"   Bluelytics indisponible ({first_error}); essai d'ArgentinaDatos")
        base = "https://api.argentinadatos.com/v1/cotizaciones/dolares/"
        series = []
        for name, column in (("oficial", "official"), ("blue", "blue")):
            rows = pd.DataFrame(get_json(base + name))
            series.append(rows.set_index("fecha")["venta"].rename(column))
        return clean_frame(pd.concat(series, axis=1).rename_axis("date").reset_index())


# --- Banque centrale (BCRA, API v4.0) ---------------------------------------
def bcra_series(variable_id: int) -> pd.Series:
    rows, offset = [], 0
    while True:
        payload = get_json(
            f"{config.BCRA_URL}/{variable_id}",
            {"desde": config.START_DATE, "hasta": date.today().isoformat(),
             "limit": 3000, "offset": offset},
        )
        page = [row for result in payload["results"] for row in result["detalle"]]
        rows += page
        if len(page) < 3000:
            break
        offset += len(page)
    if not rows:
        raise RuntimeError(f"série BCRA {variable_id} vide")
    frame = pd.DataFrame(rows)
    return frame.drop_duplicates("fecha").set_index("fecha")["valor"]


def deposits_label(variable_id: int) -> str:
    """Contrôle que la série demandée est bien celle des dépôts privés en USD."""
    results = get_json(config.BCRA_URL, {"idVariable": variable_id})["results"]
    entry = next((e for e in results if e.get("idVariable") == variable_id), None)
    if entry is None:
        raise RuntimeError(f"série {variable_id} introuvable dans le catalogue")
    label, unit = str(entry.get("descripcion", "")), str(entry.get("unidadExpresion", ""))
    if "privado" not in label.lower() or "USD" not in unit:
        raise RuntimeError(f"la série {variable_id} a changé : « {label} » ({unit})")
    return " ".join(label.split())


def fetch_bcra() -> tuple[pd.DataFrame, str]:
    """Réserves et dépôts sont indépendants : l'échec de l'un garde l'autre."""
    columns, notes, failed = {}, [], False
    try:
        columns["reserves"] = bcra_series(config.BCRA_RESERVES_ID)
    except Exception as error:
        notes.append(f"réserves absentes : {error}")
        failed = True
    try:
        label = deposits_label(config.BCRA_USD_DEPOSITS_ID)
        columns["usd_deposits"] = bcra_series(config.BCRA_USD_DEPOSITS_ID)
        notes.append(f"dépôts = série {config.BCRA_USD_DEPOSITS_ID} « {label} »")
    except Exception as error:
        notes.append(f"dépôts en dollars absents : {error}")
        failed = True
    try:
        columns["official"] = bcra_series(config.BCRA_OFFICIAL_ID)
        notes.append(f"officiel = série {config.BCRA_OFFICIAL_ID} (mayorista A 3500)")
    except Exception as error:
        notes.append(f"dollar officiel BCRA absent : {error}")
        failed = True
    if not columns:
        raise RuntimeError(" ; ".join(notes))
    frame = pd.DataFrame(columns).rename_axis("date").reset_index()
    note = ("INCOMPLET : " if failed else "") + " ; ".join(notes)
    return clean_frame(frame), note


# --- Pluie (NASA POWER) -----------------------------------------------------
def parse_power(payload: dict) -> pd.Series:
    values = payload["properties"]["parameter"]["PRECTOTCORR"]
    series = pd.Series(values, dtype="float64")
    series.index = pd.to_datetime(series.index, format="%Y%m%d")
    return series.where(series >= 0)  # -999 = valeur manquante


def fetch_rain() -> pd.DataFrame:
    points = []
    for name, (latitude, longitude) in config.RAIN_POINTS.items():
        payload = get_json(
            "https://power.larc.nasa.gov/api/temporal/daily/point",
            {"parameters": "PRECTOTCORR", "community": "AG",
             "latitude": latitude, "longitude": longitude,
             "start": config.RAIN_START_DATE.replace("-", ""),
             "end": date.today().strftime("%Y%m%d"), "format": "JSON"},
        )
        points.append(parse_power(payload).rename(name))
    mean = pd.concat(points, axis=1).mean(axis=1)
    return clean_frame(mean.rename("rain_mm").rename_axis("date").reset_index())


# --- Google Trends ----------------------------------------------------------
def stitch_windows(windows: list[pd.Series]) -> pd.Series:
    """Raccorde des fenêtres qui se chevauchent, chacune notée de 0 à 100.

    Chaque fenêtre est remise à l'échelle de la précédente avec leur seule
    période commune. Les signaux calculés ensuite sont des rapports.
    """
    windows = sorted(windows, key=lambda s: s.index.min())
    result = windows[0].astype(float)
    for window in windows[1:]:
        if window.index.max() <= result.index.max():
            continue
        common = result.index.intersection(window.index)
        old_sum, new_sum = result.loc[common].sum(), window.loc[common].sum()
        if len(common) < 8 or old_sum <= 0 or new_sum <= 0:
            raise ValueError("fenêtres Google Trends sans chevauchement exploitable (8 semaines min.)")
        extra = window[window.index > result.index.max()] * (old_sum / new_sum)
        result = pd.concat([result, extra])
    return result


def pytrends_series(term: str) -> pd.Series:
    from pytrends.request import TrendReq

    client = TrendReq(hl="es-AR", tz=180)
    windows, start = [], pd.Timestamp(config.START_DATE)
    today = pd.Timestamp.today().normalize()
    while start < today:
        end = min(start + pd.DateOffset(years=4, months=11), today)
        for attempt in range(3):
            try:
                client.build_payload([term], geo="AR",
                                     timeframe=f"{start:%Y-%m-%d} {end:%Y-%m-%d}")
                with warnings.catch_warnings():  # avertissement interne à pytrends
                    warnings.simplefilter("ignore", FutureWarning)
                    data = client.interest_over_time()
                break
            except Exception:  # Google limite souvent le nombre de requêtes
                if attempt == 2:
                    raise
                time.sleep(20 * (attempt + 1))
        if data.empty:
            raise RuntimeError("réponse vide de Google Trends")
        if "isPartial" in data:
            data = data[~data["isPartial"].astype(str).str.lower().eq("true")]
        windows.append(data[term])
        if end >= today:
            break
        start = end - pd.DateOffset(years=1)
        time.sleep(5)
    return stitch_windows(windows)


def fetch_trends(term: str) -> tuple[pd.DataFrame, str]:
    series = pytrends_series(term)
    steps = series.index.to_series().diff().dt.days.dropna()
    if not steps.empty and steps.median() != 7:
        raise ValueError("Google Trends n'a pas renvoyé de données hebdomadaires")
    frame = series.rename("value").rename_axis("date").reset_index()
    return clean_frame(frame), "pytrends, fenêtres raccordées"


# --- Orchestration ----------------------------------------------------------
def collect_all(raw_dir) -> dict:
    raw_dir.mkdir(parents=True, exist_ok=True)
    jobs = {"merval": lambda: rava.fetch_merval(raw_dir / "rava_merval",
                                                HEADERS["User-Agent"])}
    jobs.update({f"yahoo_{key}": (lambda t=ticker: (fetch_yahoo(t), t))
                 for key, ticker in config.YAHOO_TICKERS.items()})
    jobs["fx"] = lambda: (fetch_fx(), "dollar blue et officiel")
    jobs["bcra"] = fetch_bcra
    jobs["rain"] = lambda: (fetch_rain(), "NASA POWER, moyenne de 4 points")
    for key, term in config.TREND_TERMS.items():
        jobs[f"trends_{key}"] = (lambda t=term: fetch_trends(t))

    status = {}
    for name, job in jobs.items():
        target = raw_dir / f"{name}.csv"
        print(f"-> {name}")
        try:
            frame, note = job()
            if frame.empty:
                raise RuntimeError("table vide")
            if target.exists():
                previous = len(pd.read_csv(target, usecols=["date"]))
                if len(frame) < 0.5 * previous:
                    raise RuntimeError(f"réponse tronquée : {len(frame)} lignes, "
                                       f"contre {previous} au téléchargement précédent")
            frame.to_csv(target, index=False)
            state = "ok"
        except Exception as error:
            note = str(error)[:300]
            state = "ancienne copie" if target.exists() else "absent"
            print(f"   {state} : {note}")
        entry = {"state": state, "note": note}
        if target.exists() and state != "absent":
            dates = pd.read_csv(target, usecols=["date"])["date"].astype(str).str[:10]
            entry.update(rows=len(dates), first_date=dates.iloc[0], last_date=dates.iloc[-1])
            print(f"   {len(dates)} lignes, du {dates.iloc[0]} au {dates.iloc[-1]}")
        status[name] = entry

    report = {"collected_at": datetime.now().isoformat(timespec="seconds"), "sources": status}
    (raw_dir / "status.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    missing = [s for s in config.REQUIRED_SOURCES if status[s]["state"] == "absent"]
    if missing:
        raise RuntimeError(
            f"Sources indispensables absentes : {', '.join(missing)}. Lisez le message sous "
            "chaque source ci-dessus et vérifiez la connexion. Pour Yahoo, mettez yfinance "
            "à jour : python -m pip install -U yfinance")
    return report
