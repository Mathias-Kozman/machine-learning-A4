"""Indice Merval en pesos, lu sur les pages historiques de Rava Bursátil.

Yahoo ne renvoie plus qu'une cotation pour ^MERV (16/10/2026). Le 19/10/2026,
MSCI a repris l'indice avec une nouvelle base : le dernier cours de l'ancien
S&P Merval (environ 2 848 945 points) y vaut 100 000 points. Certaines pages
de Rava sont à l'ancienne échelle, d'autres à la nouvelle : on les raccorde.

Une page par mois. Un mois terminé n'est téléchargé qu'une fois.
"""
from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from urllib.robotparser import RobotFileParser

import numpy as np
import pandas as pd
import requests

from . import config

COLUMNS = ["date", "close", "variation", "high", "low"]
DATE = re.compile(r"^\d{2}/\d{2}/\d{4}$")
NUMBER = re.compile(r"^(\d{1,3}(\.\d{3})+|\d+)(,\d+)?$")
PERCENT = re.compile(r"^[+-]?\d+(,\d+)?\s*%$")


class _Texts(HTMLParser):
    """Morceaux de texte de la page, dans l'ordre, sans scripts ni styles."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.texts, self._hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._hidden += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._hidden:
            self._hidden -= 1

    def handle_data(self, data):
        text = data.replace("−", "-").strip()
        if text and not self._hidden:
            self.texts.append(text)


def to_number(text: str) -> float:
    """« 2.940.100 » -> 2940100 ; « -1,2% » -> -1.2 ; « - » -> NaN."""
    text = text.replace("%", "").strip()
    if text in ("", "-"):
        return np.nan
    return float(text.replace(".", "").replace(",", "."))


def parse_month(html: str, year: int, month: int) -> pd.DataFrame:
    """Colonnes de la page : Fecha, Cierre, Variacion, Apertura, Maximo, Minimo."""
    reader = _Texts()
    reader.feed(html)
    texts, rows = reader.texts, []
    for position, text in enumerate(texts):
        if not DATE.match(text):
            continue
        cells = texts[position + 1:position + 6] + [""] * 5
        close, variation, _, high, low = cells[:5]
        if not (NUMBER.match(close) and (variation == "-" or PERCENT.match(variation))):
            continue  # une date citée ailleurs que dans le tableau
        day = datetime.strptime(text, "%d/%m/%Y")
        if (day.year, day.month) != (year, month):
            continue
        rows.append({"date": day, "close": to_number(close),
                     "variation": to_number(variation),
                     "high": to_number(high) if NUMBER.match(high) else np.nan,
                     "low": to_number(low) if NUMBER.match(low) else np.nan})
    return pd.DataFrame(rows, columns=COLUMNS)


def keep_trading_days(frame: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    """Retire week-ends, jours fériés recopiés et séance du jour."""
    frame = frame.sort_values("date").drop_duplicates("date", keep="last")
    flat = ((frame["variation"] == 0) & (frame["high"] == frame["close"])
            & (frame["low"] == frame["close"]))
    keep = ((frame["date"].dt.dayofweek < 5) & ~flat
            & (frame["close"] > 0) & (frame["date"] < today))
    return frame[keep].reset_index(drop=True)


def drop_typos(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Retire une cotation isolée aberrante, que le changement de base n'explique pas."""
    values = frame["close"].to_numpy(dtype=float)
    factor = config.MERVAL_REBASE_FACTOR
    bad = []
    for i in range(1, len(values) - 1):
        before, after = values[i] / values[i - 1], values[i] / values[i + 1]
        isolated = ((before > 3 and after > 3) or (before < 1 / 3 and after < 1 / 3))
        rebased = any(0.55 < before * f < 1.45 for f in (factor, 1 / factor))
        if isolated and not rebased and 1 / 3 < values[i + 1] / values[i - 1] < 3:
            bad.append(i)
    dates = [f"{frame['date'].iloc[i]:%Y-%m-%d}" for i in bad]
    return frame.drop(frame.index[bad]).reset_index(drop=True), dates


def harmonize_scale(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Ramène toute la série à l'échelle de la cotation la plus récente.

    À chaque rupture d'échelle, on applique le facteur officiel : la vraie
    variation du jour de la rupture est ainsi conservée.
    """
    factor = config.MERVAL_REBASE_FACTOR
    values = frame["close"].to_numpy(dtype=float)
    multiplier = np.ones(len(values))
    breaks = []
    for i in range(len(values) - 2, -1, -1):
        ratio = values[i + 1] / values[i]
        multiplier[i] = multiplier[i + 1]
        if 1 / 3 < ratio < 3:  # variation de marché
            continue
        when = f"{frame['date'].iloc[i + 1]:%Y-%m-%d}"
        if 0.55 < ratio * factor < 1.45:      # nouvelle base après l'ancienne
            multiplier[i] /= factor
        elif 0.55 < ratio / factor < 1.45:    # ancienne après la nouvelle
            multiplier[i] *= factor
        else:
            raise RuntimeError(f"saut inexplicable du Merval au {when} : "
                               f"{values[i]:,.0f} puis {values[i + 1]:,.0f}")
        breaks.append(when)
    result = frame[["date"]].copy()
    result["close"] = values * multiplier
    return result, sorted(breaks)


def check_robots(session: requests.Session) -> None:
    """Arrête la collecte si le site interdit ces pages aux programmes."""
    response = session.get(config.RAVA_ROBOTS_URL, timeout=30)
    if response.status_code == 404:
        return  # pas de règles publiées
    response.raise_for_status()
    rules = RobotFileParser()
    rules.parse(response.text.splitlines())
    sample = config.RAVA_URL.format(year=date.today().year, month=1)
    if not rules.can_fetch(session.headers["User-Agent"], sample):
        raise RuntimeError("le fichier robots.txt de Rava interdit ces pages aux programmes")


def download_page(session: requests.Session, url: str, tries: int = 4):
    """Texte de la page, ou None si elle n'existe pas."""
    last = None
    for attempt in range(tries):
        try:
            response = session.get(url, timeout=30)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            response.encoding = "utf-8"
            return response.text
        except requests.RequestException as error:
            last = error
            status = getattr(error.response, "status_code", None)
            if status in (401, 403):
                break  # accès refusé : on n'insiste pas
            if attempt < tries - 1:
                time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"échec sur {url} : {last}")


def read_cache(path):
    return pd.read_csv(path, parse_dates=["date"]) if path.exists() else None


def is_final(path, year: int, month: int) -> bool:
    """Copie faite au moins une semaine après la fin du mois."""
    if not path.exists():
        return False
    next_month = date(year + month // 12, month % 12 + 1, 1)
    return date.fromtimestamp(path.stat().st_mtime) >= next_month + timedelta(days=7)


def fetch_merval(cache_dir, user_agent: str) -> tuple[pd.DataFrame, str]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    first_year, first_month = config.RAVA_START
    months = [(y, m) for y in range(first_year, today.year + 1) for m in range(1, 13)
              if (first_year, first_month) <= (y, m) <= (today.year, today.month)]
    to_fetch = [(y, m) for y, m in months
                if not is_final(cache_dir / f"{y}-{m:02d}.csv", y, m)]
    if len(to_fetch) > 3:
        print(f"   {len(to_fetch)} pages mensuelles à lire sur rava.com : environ "
              f"{max(1, round(len(to_fetch) * 1.3 / 60))} min, la première fois seulement")

    session = requests.Session()
    session.headers["User-Agent"] = user_agent
    stale, pages, tables = [], 0, []
    for year, month in months:
        path = cache_dir / f"{year}-{month:02d}.csv"
        cached = read_cache(path)
        if (year, month) not in to_fetch:
            tables.append(cached)
            continue
        current = (year, month) == (today.year, today.month)
        url = config.RAVA_URL.format(year=year, month=month)
        try:
            if pages == 0:
                check_robots(session)
            else:
                time.sleep(config.RAVA_PAUSE_SECONDS)  # on ménage le site
            pages += 1
            html = download_page(session, url)
            table = (pd.DataFrame(columns=COLUMNS) if html is None
                     else parse_month(html, year, month))
            # les tout premiers mois peuvent précéder le début de l'historique
            leading = year == first_year and month < 12 and not tables and html is None
            if table.empty and not current and not leading:
                if html is not None:
                    debug = cache_dir.parent / "rava_debug.html"
                    debug.write_text(html, encoding="utf-8")
                    raise RuntimeError(f"aucune cotation lue sur {url} (page enregistrée "
                                       f"dans data/raw/{debug.name})")
                raise RuntimeError(f"page introuvable : {url}")
        except (requests.RequestException, RuntimeError) as error:
            if cached is None:
                raise RuntimeError(str(error)) from error
            stale.append(f"{year}-{month:02d}")
            tables.append(cached)
            continue
        if not table.empty:
            table.to_csv(path, index=False)
            tables.append(table)
        if month == 12:
            print(f"   {year} lu")

    tables = [t for t in tables if t is not None and not t.empty]
    if not tables:
        raise RuntimeError("aucune cotation du Merval lue sur Rava")
    rows = pd.concat(tables, ignore_index=True)
    rows["date"] = pd.to_datetime(rows["date"]).astype("datetime64[ns]")
    rows, typos = drop_typos(keep_trading_days(rows, pd.Timestamp(today)))
    series, breaks = harmonize_scale(rows)

    notes = ["Rava Bursátil (pages mensuelles), échelle de la base MSCI"]
    if breaks:
        notes.append(f"raccord(s) d'échelle au {', '.join(breaks)}")
    if typos:
        notes.append(f"cotation(s) aberrante(s) écartée(s) : {', '.join(typos[:5])}")
    if stale:
        notes.insert(0, f"INCOMPLET : ancienne copie pour {', '.join(stale[-3:])}")
    return series, " ; ".join(notes)
