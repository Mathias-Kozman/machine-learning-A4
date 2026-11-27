from typing import List, Optional
import numpy as np
import pandas as pd

from src.config import END_DATE, PROCESSED_DIR, RAW_DIR, START_DATE


def _pick_equity_column(df: pd.DataFrame) -> Optional[str]:
    """Choisit la première série actions disponible et non vide."""
    candidates = ["merval", "merval_ba", "argt_etf", "ggal", "ypf"]
    for col in candidates:
        if col in df.columns and df[col].notna().sum() > 10:
            return col
    return None


def build_master_dataset(
    start_date: str = START_DATE,
    end_date: str = END_DATE,
) -> pd.DataFrame:
    """Fusionne les sources brutes sur un calendrier quotidien et génère le dataset consolidé."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    start_ts = pd.to_datetime(start_date)
    end_ts = pd.to_datetime(end_date)

    panel = pd.DataFrame({
        "date": pd.date_range(start=start_ts, end=end_ts, freq="D")
    })

    # (nom_fichier, appliquer_ffill)
    sources = [
        ("fx_bluelytics.parquet", True),
        ("market_series.parquet", True),
        ("nasa_power_pampa.parquet", True),
        ("google_trends_ar.parquet", False),
    ]

    for filename, should_ffill in sources:
        path = RAW_DIR / filename
        if not path.exists():
            print(f"[WARN] Fichier manquant : {path}")
            continue

        df = pd.read_parquet(path)
        if "date" not in df.columns or df.empty:
            print(f"[WARN] Fichier vide ou sans colonne 'date' : {path}")
            continue

        df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.tz_localize(None)
        df = df.dropna(subset=["date"])
        df = df[(df["date"] >= start_ts) & (df["date"] <= end_ts)]
        df = df.sort_values("date").drop_duplicates(subset=["date"], keep="last")

        value_cols: List[str] = [c for c in df.columns if c != "date"]
        if not value_cols:
            continue

        panel = pd.merge(panel, df[["date"] + value_cols], on="date", how="left")

        if should_ffill:
            panel[value_cols] = panel[value_cols].ffill()

    # --- 1. Variables de change (FX & brèche) ---
    if "fx_blue_sell" in panel.columns and "fx_oficial_sell" in panel.columns:
        denom = panel["fx_oficial_sell"].replace(0, np.nan)
        panel["fx_brecha_pct"] = ((panel["fx_blue_sell"] - denom) / denom) * 100.0
        panel["fx_blue_ret_5d"] = panel["fx_blue_sell"].pct_change(5)
        panel["fx_blue_ret_20d"] = panel["fx_blue_sell"].pct_change(20)

    # --- 2. Variables actions / crash (avec repli sur ARGT / GGAL / YPF si ^MERV absent) ---
    eq_col = _pick_equity_column(panel)
    if eq_col is not None:
        panel["eq_proxy_col"] = eq_col
        panel["eq_ret_1d"] = panel[eq_col].pct_change()
        panel["eq_ret_20d"] = panel[eq_col].pct_change(20)
        rolling_max = panel[eq_col].cummax().replace(0, np.nan)
        panel["eq_drawdown"] = (panel[eq_col] - rolling_max) / rolling_max

        # Alias pratiques si l'on attend le préfixe merval_*
        if "merval_ret_1d" not in panel.columns:
            panel["merval_ret_1d"] = panel["eq_ret_1d"]
        if "merval_ret_20d" not in panel.columns:
            panel["merval_ret_20d"] = panel["eq_ret_20d"]
        if "merval_drawdown" not in panel.columns:
            panel["merval_drawdown"] = panel["eq_drawdown"]

    # --- 3. Variables météo (Pampa) ---
    if "pampa_precip_mm" in panel.columns:
        panel["pampa_precip_30d"] = panel["pampa_precip_mm"].rolling(30, min_periods=1).sum()
        panel["pampa_precip_90d"] = panel["pampa_precip_mm"].rolling(90, min_periods=1).sum()

    if "pampa_temp_c" in panel.columns:
        panel["pampa_temp_7d"] = panel["pampa_temp_c"].rolling(7, min_periods=1).mean()

    panel = panel.sort_values("date").reset_index(drop=True)

    parquet_out = PROCESSED_DIR / "master_panel.parquet"
    csv_out = PROCESSED_DIR / "master_panel.csv"

    panel.to_parquet(parquet_out, index=False)
    panel.to_csv(csv_out, index=False)

    print(
        f"[OK] Dataset consolidé généré -> {parquet_out} "
        f"({panel.shape[0]} lignes, {panel.shape[1]} colonnes)"
    )
    return panel