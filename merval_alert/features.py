"""CCL, signaux et cible.

Règle : la ligne du jour t n'utilise que des informations disponibles le soir
du jour t. Les signaux sont calculés à la fréquence d'origine, puis datés de
leur jour de disponibilité avant d'être rattachés aux séances argentines.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config

FEATURE_GROUPS = {
    "Marché local": ["mkt_ret_5", "mkt_ret_20", "mkt_vol_20", "mkt_vol_ratio", "mkt_drawdown_120"],
    "Contexte mondial": ["vix_level", "vix_chg_5", "tnx_chg_20", "eem_ret_20"],
    "Taux CCL": ["ccl_ret_5", "ccl_ret_20", "ccl_vol_20", "ccl_disagreement"],
    # gap_blue retiré : Bluelytics arrondit le blue au peso
    "Écarts de change": ["gap_ccl", "gap_ccl_chg_20"],
    "Banque centrale": ["res_chg_5", "res_chg_20", "dep_chg_5", "dep_chg_20"],
    # « comprar dólares » retiré : vaut 0 la plupart du temps avant 2019
    "Panique publique": ["trend_corralito_level", "trend_corralito_chg"],
    "Soja et pluie": ["soy_ret_20", "soy_ret_60", "rain_anom_30", "rain_anom_90"],
}
_A = ["Marché local", "Contexte mondial"]
_B = _A + ["Taux CCL", "Écarts de change", "Banque centrale", "Panique publique"]
FEATURE_SETS = {"A": _A, "B": _B, "C": _B + ["Soja et pluie"]}
SET_LABELS = {"A": "A : marché local + monde",
              "B": "B : A + fuite des capitaux",
              "C": "C : B + soja et pluie"}


def load_raw(raw_dir) -> dict[str, pd.DataFrame]:
    tables = {}
    for file in sorted(raw_dir.glob("*.csv")):
        frame = pd.read_csv(file, parse_dates=["date"])
        frame["date"] = frame["date"].astype("datetime64[ns]")
        tables[file.stem] = frame.sort_values("date").drop_duplicates("date", keep="last")
    return tables


def attach(calendar: pd.DatetimeIndex, features: pd.DataFrame, max_age_days: int) -> pd.DataFrame:
    """Dernière valeur disponible à chaque séance, jamais plus vieille que max_age_days."""
    left = pd.DataFrame({"date": calendar.astype("datetime64[ns]")})
    right = features.rename_axis("available").reset_index()
    right["available"] = right["available"].astype("datetime64[ns]")
    right = right.sort_values("available").drop_duplicates("available", keep="last")
    merged = pd.merge_asof(left, right, left_on="date", right_on="available",
                           direction="backward", tolerance=pd.Timedelta(days=max_age_days))
    return merged.drop(columns="available").set_index("date")


def series_of(raw: dict, name: str, column: str = "close") -> pd.Series | None:
    if name not in raw or column not in raw[name]:
        return None
    series = raw[name].set_index("date")[column].dropna()
    return series if len(series) else None


def compute_ccl(raw: dict, calendar: pd.DatetimeIndex) -> pd.DataFrame:
    """CCL de Galicia, recoupé avec celui d'YPF quand il existe."""
    ggal_local = series_of(raw, "yahoo_ggal_ba")
    ggal_adr = series_of(raw, "yahoo_ggal")
    ggal = (ggal_local * config.GGAL_ADR_RATIO / ggal_adr).dropna()
    out = pd.DataFrame(index=calendar)
    # un cours manquant (férié américain) : dernier CCL connu, 7 jours au plus
    out["ccl_ggal"] = attach(calendar, ggal.to_frame("x"), 7)["x"]

    ypf_local, ypf_adr = series_of(raw, "yahoo_ypf_ba"), series_of(raw, "yahoo_ypf")
    if ypf_local is not None and ypf_adr is not None:
        unscaled = (ypf_local / ypf_adr).dropna()
        unscaled = attach(calendar, unscaled.to_frame("x"), 7)["x"]
        # recalage à une puissance de 10 près (ratio ADR, divisions d'actions).
        # La médiane des 21 dernières séances ignore une cotation aberrante.
        exponent = np.log10(out["ccl_ggal"] / unscaled)
        power = np.round(exponent.rolling(21, min_periods=1).median())
        out["ccl_ypf"] = unscaled * np.power(10.0, power)
        out["ypf_factor"] = np.power(10.0, power)
    else:
        out["ccl_ypf"] = np.nan
        out["ypf_factor"] = np.nan

    # Consensus causal : moyenne si accord à 10 % près, sinon la valeur la plus
    # proche du CCL de la veille (protège des cotations aberrantes).
    ccl, previous = [], np.nan
    for g, y in zip(out["ccl_ggal"].to_numpy(), out["ccl_ypf"].to_numpy()):
        if np.isfinite(g) and np.isfinite(y):
            if abs(np.log(g / y)) <= np.log(1.10) or not np.isfinite(previous):
                value = float(np.sqrt(g * y))
            else:
                value = min((g, y), key=lambda v: abs(np.log(v / previous)))
        else:
            value = g if np.isfinite(g) else y
        ccl.append(value)
        if np.isfinite(value):
            previous = value
    out["ccl"] = ccl
    return out


def rain_anomalies(rain: pd.Series) -> pd.DataFrame:
    """Écart de la pluie cumulée à la moyenne des mêmes dates des années PASSÉES."""
    daily = rain.asfreq("D")
    result = pd.DataFrame(index=daily.index)
    for window in (30, 90):
        total = daily.rolling(window, min_periods=int(window * 0.8)).mean() * window
        day = total.index.dayofyear.to_numpy()
        past_mean = total.groupby(day).transform(
            lambda s: s.expanding(min_periods=5).mean().shift(1))
        result[f"rain_anom_{window}"] = total - past_mean
    return result


WARMUP_DAYS = 120  # amorçage des fenêtres glissantes


def describe_required(raw: dict) -> str:
    lines = []
    for name in config.REQUIRED_SOURCES:
        series = series_of(raw, name)
        if series is None:
            lines.append(f"  {name} : aucune donnée")
        else:
            lines.append(f"  {name} : {len(series)} cotations, du "
                         f"{series.index.min():%Y-%m-%d} au {series.index.max():%Y-%m-%d}")
    return "\n".join(lines)


def build_dataset(raw: dict) -> pd.DataFrame:
    for name in config.REQUIRED_SOURCES:
        if series_of(raw, name) is None:
            raise ValueError(f"source indispensable absente : {name}")
    merval = series_of(raw, "merval")
    calendar = pd.DatetimeIndex(merval.index, name="date").astype("datetime64[ns]")

    data = compute_ccl(raw, calendar)
    data["merval_ars"] = merval.to_numpy()
    data["merval_usd"] = data["merval_ars"] / data["ccl"]
    data = data[data["merval_usd"].notna()].copy()
    needed = WARMUP_DAYS + config.MIN_TRAIN_DAYS
    if len(data) <= needed:
        raise ValueError(
            f"Historique insuffisant : le Merval en dollars n'a que {len(data)} séances "
            f"exploitables, il en faut plus de {needed}. Les trois sources nécessaires :\n"
            f"{describe_required(raw)}")
    calendar = data.index

    # Marché local
    price = data["merval_usd"]
    returns = np.log(price).diff()
    data["mkt_ret_5"] = np.log(price).diff(5)
    data["mkt_ret_20"] = np.log(price).diff(20)
    data["mkt_vol_20"] = returns.rolling(20).std() * np.sqrt(252)
    data["mkt_vol_ratio"] = returns.rolling(10).std() / returns.rolling(60).std()
    data["mkt_drawdown_120"] = price / price.rolling(120, min_periods=60).max() - 1

    # CCL
    log_ccl = np.log(data["ccl"])
    data["ccl_ret_5"] = log_ccl.diff(5)
    data["ccl_ret_20"] = log_ccl.diff(20)
    data["ccl_vol_20"] = log_ccl.diff().rolling(20).std() * np.sqrt(252)
    data["ccl_disagreement"] = np.log(data["ccl_ggal"] / data["ccl_ypf"]).abs()

    def add(frame: pd.DataFrame, max_age: int) -> None:
        joined = attach(calendar, frame, max_age)
        for column in joined.columns:
            data[column] = joined[column].to_numpy()

    # Contexte mondial et soja (mêmes soirs de cotation)
    vix, tnx, eem, soy = (series_of(raw, f"yahoo_{n}") for n in ("vix", "tnx", "eem", "soy"))
    if vix is not None:
        add(pd.DataFrame({"vix_level": vix, "vix_chg_5": np.log(vix).diff(5)}), 7)
    if tnx is not None:
        add(pd.DataFrame({"tnx_chg_20": tnx.diff(20)}), 7)
    if eem is not None:
        add(pd.DataFrame({"eem_ret_20": np.log(eem).diff(20)}), 7)
    if soy is not None:
        add(pd.DataFrame({"soy_ret_20": np.log(soy).diff(20),
                          "soy_ret_60": np.log(soy).diff(60)}), 7)
    argt = series_of(raw, "yahoo_argt")
    if argt is not None:
        add(argt.to_frame("argt_price"), 7)

    # Dollar blue / officiel
    # Officiel : série BCRA précise ; Bluelytics (arrondi au peso) seulement en secours
    official = series_of(raw, "bcra", "official")
    if official is None:
        official = series_of(raw, "fx", "official")
    blue = series_of(raw, "fx", "blue")
    if official is not None:
        shift = pd.offsets.BDay(config.LAG_FX_BDAYS)
        fx = pd.DataFrame({"official": official})
        if blue is not None:
            fx["blue"] = blue
        fx.index = fx.index + shift
        add(fx, 10)
        # écart CCL : le CCL est décalé autant que l'officiel, pour comparer
        # deux cours de la même date (sinon une dévaluation crée un faux saut)
        data["gap_ccl"] = data["ccl"].shift(config.LAG_FX_BDAYS) / data["official"] - 1
        data["gap_ccl_chg_20"] = data["gap_ccl"].diff(20)
        if blue is not None:
            data["gap_blue"] = data["blue"] / data["official"] - 1
            data["gap_blue_chg_20"] = data["gap_blue"].diff(20)

    # Banque centrale
    for column, prefix in (("reserves", "res"), ("usd_deposits", "dep")):
        series = series_of(raw, "bcra", column)
        if series is None:
            continue
        series = series[series > 0]
        frame = pd.DataFrame({f"{prefix}_chg_5": np.log(series).diff(5),
                              f"{prefix}_chg_20": np.log(series).diff(20),
                              f"{prefix}_level": series})
        frame[f"{prefix}_chg_5"] = frame[f"{prefix}_chg_5"].clip(-config.BCRA_CLIP_5, config.BCRA_CLIP_5)
        frame[f"{prefix}_chg_20"] = frame[f"{prefix}_chg_20"].clip(-config.BCRA_CLIP_20, config.BCRA_CLIP_20)
        frame.index = frame.index + pd.offsets.BDay(config.LAG_BCRA_BDAYS)
        add(frame, 12)

    # Pluie
    rain = series_of(raw, "rain", "rain_mm")
    if rain is not None:
        frame = rain_anomalies(rain)
        frame.index = frame.index + pd.Timedelta(days=config.LAG_RAIN_DAYS)
        add(frame, 12)

    # Google Trends
    for key in config.TREND_TERMS:
        series = series_of(raw, f"trends_{key}", "value")
        if series is None:
            continue
        usual = series.shift(1).rolling(52, min_periods=26).mean()
        recent = series.shift(1).rolling(4, min_periods=4).mean()
        frame = pd.DataFrame({
            f"trend_{key}_level": np.log((series + 1) / (usual + 1)),
            f"trend_{key}_chg": np.log((series + 1) / (recent + 1)),
            f"trend_{key}_index": series})
        frame.index = frame.index + pd.Timedelta(days=config.LAG_TRENDS_DAYS)
        add(frame, 21)

    for columns in FEATURE_GROUPS.values():
        for column in columns:
            if column not in data:
                data[column] = np.nan
    data = data.replace([np.inf, -np.inf], np.nan)

    data["target"] = make_target(data["merval_usd"])
    return data.iloc[WARMUP_DAYS:].copy()


def make_target(price: pd.Series, horizon: int = config.HORIZON,
                threshold: float = config.CRASH_THRESHOLD) -> pd.Series:
    """1 si le prix passe sous (1 - seuil) x prix(t) entre t+1 et t+horizon.

    Les `horizon` dernières séances restent inconnues (NaN).
    """
    values = price.to_numpy(dtype=float)
    target = np.full(len(values), np.nan)
    for i in range(len(values) - horizon):
        worst = values[i + 1 : i + 1 + horizon].min() / values[i] - 1
        target[i] = float(worst <= -threshold + 1e-12)
    return pd.Series(target, index=price.index)


def usable_features(data: pd.DataFrame, set_name: str) -> list[str]:
    """Colonnes du jeu de signaux qui contiennent assez de données."""
    columns = [c for g in FEATURE_SETS[set_name] for c in FEATURE_GROUPS[g]]
    return [c for c in columns if data[c].notna().mean() > 0.05]
