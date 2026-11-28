"""Modèles, validation walk-forward et mesures."""
from __future__ import annotations

import json
import warnings
from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_sample_weight

from . import config
from .features import FEATURE_GROUPS, FEATURE_SETS, SET_LABELS, make_target, usable_features

# scikit-learn 1.6 avec un SciPy récent (Python 3.10+) : avertissement sans effet
warnings.filterwarnings("ignore", message="Unknown solver options: iprint")

MODELS = {
    "logistic": "Régression logistique",
    "forest": "Random Forest",
    "boosting": "Gradient boosting",
}
BASELINES = {"base_rate": "Fréquence historique", "volatility": "Volatilité seule"}
EPS = 1e-6


def make_model(kind: str):
    imputer = SimpleImputer(strategy="median", keep_empty_features=True)
    if kind in ("logistic", "volatility"):
        return make_pipeline(imputer, StandardScaler(),
                             LogisticRegression(C=0.05, max_iter=5000))
    if kind == "forest":
        return make_pipeline(imputer, RandomForestClassifier(
            n_estimators=200, max_depth=4, min_samples_leaf=60,
            max_features="sqrt", random_state=config.RANDOM_STATE, n_jobs=-1))
    if kind == "boosting":
        return make_pipeline(imputer, HistGradientBoostingClassifier(
            max_depth=2, learning_rate=0.03, max_iter=150, min_samples_leaf=80,
            l2_regularization=5.0, early_stopping=False,
            random_state=config.RANDOM_STATE))
    raise ValueError(kind)


def fit_model(kind: str, X: pd.DataFrame, y: np.ndarray):
    model = make_model(kind)
    weights = compute_sample_weight("balanced", y)
    last_step = model.steps[-1][0]
    model.fit(X, y, **{f"{last_step}__sample_weight": weights})
    return model


def logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p))


def prior_correction(p, base_rate: float):
    """Annule l'effet des poids équilibrés sur les probabilités."""
    base_rate = float(np.clip(base_rate, EPS, 1 - EPS))
    z = logit(p) + np.log(base_rate / (1 - base_rate))
    return 1 / (1 + np.exp(-z))


class Calibrator:
    """Calibration de Platt apprise sur des prédictions hors échantillon PASSÉES.

    Sans assez d'historique, ou si la relation passée est inversée, on se limite
    à corriger le déséquilibre des classes. L'ordre des scores est conservé,
    pour ne pas fausser la comparaison entre modèles.
    """

    def __init__(self, raw=(), y=(), base_rate=0.5):
        raw, y = np.asarray(raw, float), np.asarray(y, float)
        self.base_rate = base_rate
        self.platt = None
        if len(y) >= 250 and y.sum() >= 20 and (1 - y).sum() >= 20:
            platt = LogisticRegression(C=1.0)
            platt.fit(logit(raw).reshape(-1, 1), y.astype(int))
            if platt.coef_[0, 0] > 0:
                self.platt = platt

    def __call__(self, raw):
        raw = np.asarray(raw, float)
        if self.platt is not None:
            return self.platt.predict_proba(logit(raw).reshape(-1, 1))[:, 1]
        return prior_correction(raw, self.base_rate)


def train_indices(y: np.ndarray, test_start: int, horizon: int = config.HORIZON) -> np.ndarray:
    """Lignes dont la cible était entièrement connue avant la période testée (purge)."""
    index = np.arange(max(test_start - horizon, 0))
    return index[~np.isnan(y[index])]


def make_folds(dates: pd.DatetimeIndex, y: np.ndarray) -> list[tuple[int, int]]:
    """Une période de test par année civile ; la période finale est à part."""
    holdout = pd.Timestamp(config.HOLDOUT_START)
    keys = [(d.year, d >= holdout) for d in dates]
    folds, start = [], 0
    for i in range(1, len(keys) + 1):
        if i == len(keys) or keys[i] != keys[start]:
            train = train_indices(y, start)
            positives = y[train].sum() if len(train) else 0
            if (len(train) >= config.MIN_TRAIN_DAYS
                    and positives >= config.MIN_TRAIN_POSITIVES
                    and len(train) - positives >= config.MIN_TRAIN_POSITIVES):
                folds.append((start, i))
            start = i
    return folds


def walk_forward(data: pd.DataFrame, features: list[str], kind: str,
                 target: str = "target") -> pd.DataFrame:
    """Probabilités strictement hors échantillon (réentraînement annuel)."""
    y = data[target].to_numpy(float)
    X = data[features]
    raw = np.full(len(data), np.nan)
    prob = np.full(len(data), np.nan)
    for start, end in make_folds(data.index, y):
        train = train_indices(y, start)
        base_rate = y[train].mean()
        if kind == "base_rate":
            raw[start:end] = base_rate
            prob[start:end] = base_rate
            continue
        model = fit_model(kind, X.iloc[train], y[train].astype(int))
        raw[start:end] = model.predict_proba(X.iloc[start:end])[:, 1]
        past = train_indices(y, start)
        past = past[~np.isnan(raw[past])]
        prob[start:end] = Calibrator(raw[past], y[past], base_rate)(raw[start:end])
    return pd.DataFrame({"raw": raw, "prob": prob}, index=data.index)


def split_masks(data: pd.DataFrame, prob: pd.Series, target: str = "target"):
    """Développement (cibles terminées avant la période finale) et test final."""
    holdout = pd.Timestamp(config.HOLDOUT_START)
    position = int(data.index.searchsorted(holdout))
    known = data[target].notna() & prob.notna()
    development = known & (np.arange(len(data)) < position - config.HORIZON)
    final = known & (data.index >= holdout)
    return development.to_numpy(), final.to_numpy()


def day_metrics(y: np.ndarray, p: np.ndarray) -> dict:
    out = {"days": int(len(y)), "positive_days": int(y.sum()),
           "base_rate": float(y.mean()) if len(y) else None,
           "pr_auc": None, "roc_auc": None, "brier": None}
    if len(y):
        out["brier"] = float(brier_score_loss(y, p, pos_label=1))
    if len(y) and 0 < y.sum() < len(y):
        out["pr_auc"] = float(average_precision_score(y, p))
        out["roc_auc"] = float(roc_auc_score(y, p))
    return out


def clusters(flags: np.ndarray, max_gap: int) -> list[tuple[int, int]]:
    """Regroupe les positions vraies séparées d'au plus max_gap séances."""
    positions = np.flatnonzero(flags)
    if not len(positions):
        return []
    groups, start, previous = [], positions[0], positions[0]
    for p in positions[1:]:
        if p - previous > max_gap + 1:
            groups.append((int(start), int(previous)))
            start = p
        previous = p
    groups.append((int(start), int(previous)))
    return groups


def crash_episodes(data: pd.DataFrame, target: str = "target",
                   price: str = "merval_usd") -> list[dict]:
    """Un épisode = des jours positifs proches. Le krach débute à leur plus haut."""
    flags = (data[target] == 1).to_numpy()
    values = data[price].to_numpy(float)
    episodes = []
    for first, last in clusters(flags, config.HORIZON):
        members = np.arange(first, last + 1)[flags[first : last + 1]]
        peak = int(members[np.argmax(values[members])])
        low_end = min(last + config.HORIZON + 1, len(values))
        trough = peak + int(np.argmin(values[peak:low_end]))
        episodes.append({"first": first, "last": last, "peak": peak, "trough": trough,
                         "peak_date": data.index[peak], "trough_date": data.index[trough],
                         "drop": float(values[trough] / values[peak] - 1)})
    return episodes


def event_metrics(data: pd.DataFrame, prob: np.ndarray, mask: np.ndarray,
                  threshold: float, target: str = "target") -> dict:
    """Mesures utiles au client, sur les lignes de `mask`.

    Détecté = alerte active au moins une séance entre (début - 20) et le début
    du krach. Une alerte qui commence pendant la chute ne compte pas.
    """
    alert = np.nan_to_num(prob, nan=-1.0) >= threshold
    alert &= mask
    detected, leads, rows = 0, [], []
    for episode in crash_episodes(data, target):
        peak = episode["peak"]
        if not mask[peak]:
            continue
        window = np.arange(max(peak - config.HORIZON, 0), peak + 1)
        window = window[mask[window]]
        hits = window[alert[window]]
        found = len(hits) > 0
        lead = int(peak - hits[0]) if found else None
        detected += found
        if found:
            leads.append(lead)
        rows.append({"debut": str(episode["peak_date"].date()),
                     "creux": str(episode["trough_date"].date()),
                     "baisse": episode["drop"], "detecte": bool(found), "avance_seances": lead})
    y = data[target].to_numpy(float)
    false_alarms = sum(
        1 for first, last in clusters(alert, 5)
        if not np.any(y[first : last + 1][alert[first : last + 1]] == 1))
    years = mask.sum() / 252
    alert_days = int(alert.sum())
    return {
        "episodes": len(rows), "detected": int(detected),
        "recall_episodes": detected / len(rows) if rows else None,
        "median_lead": float(np.median(leads)) if leads else None,
        "false_alarms": int(false_alarms),
        "false_alarms_per_year": float(false_alarms / years) if years else None,
        "precision_days": float(np.mean(y[alert] == 1)) if alert_days else None,
        "alert_share": float(alert_days / mask.sum()) if mask.sum() else None,
        "table": rows,
    }


def choose_threshold(y: np.ndarray, p: np.ndarray) -> float:
    """Seuil qui maximise le score F1 sur la période de développement."""
    best, best_score = 0.5, -1.0
    for threshold in np.unique(np.quantile(p, np.linspace(0.40, 0.99, 60))):
        alert = p >= threshold
        true_positive = np.sum(alert & (y == 1))
        score = 2 * true_positive / max(alert.sum() + (y == 1).sum(), 1)
        if score > best_score:
            best, best_score = float(threshold), float(score)
    return best


def bootstrap_difference(y, p_new, p_old, block: int = 60, rounds: int = 1000):
    """Intervalle à 90 % de l'écart de PR-AUC, par blocs de séances consécutives."""
    n = len(y)
    if n < 2 * block or not 0 < y.sum() < n:
        return None
    rng = np.random.default_rng(config.RANDOM_STATE)
    values = []
    for _ in range(rounds):
        starts = rng.integers(0, n - block + 1, size=int(np.ceil(n / block)))
        index = np.concatenate([np.arange(s, s + block) for s in starts])[:n]
        if 0 < y[index].sum() < n:
            values.append(average_precision_score(y[index], p_new[index])
                          - average_precision_score(y[index], p_old[index]))
    if len(values) < rounds / 2:
        return None
    return [float(np.quantile(values, 0.05)), float(np.quantile(values, 0.95))]


def regime_of(dates: pd.DatetimeIndex) -> np.ndarray:
    labels = np.empty(len(dates), dtype=object)
    for start, label in config.REGIMES:
        labels[dates >= pd.Timestamp(start)] = label
    return labels


def explain_latest(model, X_train: pd.DataFrame, latest: pd.DataFrame,
                   calibrator: Calibrator, set_name: str) -> list[dict]:
    """Effet d'un groupe : probabilité du jour moins celle obtenue en
    remplaçant les signaux du groupe par leur valeur médiane passée."""
    current = float(calibrator(model.predict_proba(latest)[:, 1])[0])
    medians = X_train.median()
    effects = []
    for group in FEATURE_SETS[set_name]:
        columns = [c for c in FEATURE_GROUPS[group] if c in latest.columns]
        if not columns:
            continue
        neutral = latest.copy()
        for column in columns:
            neutral[column] = medians[column]
        other = float(calibrator(model.predict_proba(neutral)[:, 1])[0])
        effects.append({"group": group, "effect": current - other})
    return sorted(effects, key=lambda e: abs(e["effect"]), reverse=True)


def robustness_argt(data: pd.DataFrame, kind: str) -> dict | None:
    """Même expérience avec une cible sans CCL : l'ETF ARGT coté en dollars."""
    if "argt_price" not in data or data["argt_price"].notna().sum() < 1500:
        return None
    work = data[data["argt_price"].notna()].copy()
    work["target_argt"] = make_target(work["argt_price"])
    result = {}
    for name in ("A", "B"):
        features = usable_features(work, name)
        prob = walk_forward(work, features, kind, "target_argt")["prob"]
        for period, mask in zip(("development", "final"),
                                split_masks(work, prob, "target_argt")):
            y = work["target_argt"].to_numpy()[mask]
            result.setdefault(period, {})[name] = day_metrics(y, prob.to_numpy()[mask])
    return result


def run_training(data: pd.DataFrame, artifacts_dir, quiet: bool = False,
                 extra_warnings: tuple = ()) -> dict:
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    say = (lambda *a: None) if quiet else print
    data = data.sort_index()
    y_all = data["target"].to_numpy(float)
    if not make_folds(data.index, y_all):
        raise RuntimeError("Historique insuffisant (ou trop peu de krachs) pour évaluer un modèle.")

    runs = [("base_rate", "A"), ("volatility", "A")]
    runs += [(kind, name) for kind in MODELS for name in FEATURE_SETS]
    predictions, raw_scores, scores = {}, {}, []
    for kind, name in runs:
        features = ["mkt_vol_20"] if kind == "volatility" else usable_features(data, name)
        say(f"-> {kind} / {name if kind in MODELS else 'référence'}")
        result = walk_forward(data, features, kind)
        prob = result["prob"]
        key = f"{kind}_{name}" if kind in MODELS else kind
        predictions[key], raw_scores[key] = prob, result["raw"].to_numpy()
        development, final = split_masks(data, prob)
        for period, mask in (("development", development), ("final", final)):
            row = day_metrics(y_all[mask], prob.to_numpy()[mask])
            row.update(key=key, model=kind, set=name if kind in MODELS else "-",
                       period=period, n_features=0 if kind == "base_rate" else len(features))
            scores.append(row)
    scores = pd.DataFrame(scores)

    # Le choix du modèle se fait UNIQUEMENT sur le développement.
    development_scores = scores[(scores.period == "development") & scores.model.isin(list(MODELS))]
    development_scores = development_scores.dropna(subset=["pr_auc"])
    if development_scores.empty:
        raise RuntimeError("Aucun krach dans la période de développement : impossible de choisir un modèle.")
    best = development_scores.sort_values("pr_auc", ascending=False).iloc[0]
    kind, set_name, key = best["model"], best["set"], best["key"]
    prob = predictions[key]
    development, final = split_masks(data, prob)
    threshold = choose_threshold(y_all[development], prob.to_numpy()[development])
    say(f"Modèle retenu : {MODELS[kind]}, signaux {set_name}, seuil {threshold:.0%}")

    def score_of(model_key, period):
        row = scores[(scores.key == model_key) & (scores.period == period)].iloc[0]
        return None if pd.isna(row["pr_auc"]) else float(row["pr_auc"])

    # La question du projet : B fait-il mieux que A, à modèle identique ?
    comparison = {}
    for period, mask in (("development", development), ("final", final)):
        a, b = predictions[f"{kind}_A"].to_numpy(), predictions[f"{kind}_B"].to_numpy()
        pr_a, pr_b = score_of(f"{kind}_A", period), score_of(f"{kind}_B", period)
        interval = bootstrap_difference(y_all[mask], b[mask], a[mask])
        comparison[period] = {
            "pr_auc_a": pr_a, "pr_auc_b": pr_b,
            "difference": None if pr_a is None or pr_b is None else pr_b - pr_a,
            "interval_90": interval}

    evaluation = {}
    for period, mask in (("development", development), ("final", final)):
        evaluation[period] = {
            **day_metrics(y_all[mask], prob.to_numpy()[mask]),
            **event_metrics(data, prob.to_numpy(), mask, threshold),
            "volatility_pr_auc": score_of("volatility", period)}

    out_of_sample = development | final
    regimes = regime_of(data.index)
    by_regime = []
    for _, label in config.REGIMES:
        mask = out_of_sample & (regimes == label)
        if mask.sum() == 0:
            continue
        row = {"periode": label, "jours": int(mask.sum()), "jours_positifs": int(y_all[mask].sum())}
        for name in ("A", "B"):
            p = predictions[f"{kind}_{name}"].to_numpy()[mask]
            row[f"pr_auc_{name}"] = day_metrics(y_all[mask], p)["pr_auc"]
        by_regime.append(row)

    by_year = []
    for year in sorted(set(data.index[out_of_sample].year)):
        mask = out_of_sample & (data.index.year == year)
        row = {"annee": int(year), "jours": int(mask.sum()), "jours_positifs": int(y_all[mask].sum())}
        for name in ("A", "B"):
            p = predictions[f"{kind}_{name}"].to_numpy()[mask]
            row[f"pr_auc_{name}"] = day_metrics(y_all[mask], p)["pr_auc"]
        by_year.append(row)

    say("-> test de robustesse (ETF ARGT)")
    robustness = robustness_argt(data, kind)

    # Score du jour : entraînement sur toutes les cibles connues.
    features = usable_features(data, set_name)
    train = np.flatnonzero(~np.isnan(y_all))
    model = fit_model(kind, data[features].iloc[train], y_all[train].astype(int))
    past = train[~np.isnan(raw_scores[key][train])]
    calibrator = Calibrator(raw_scores[key][past], y_all[past], y_all[train].mean())
    latest_row = data[features].iloc[[-1]]
    latest_prob = float(calibrator(model.predict_proba(latest_row)[:, 1])[0])
    missing_today = [c for c in features if pd.isna(latest_row[c].iloc[0])]

    final_pr = evaluation["final"]["pr_auc"]
    # sans aucune compétence, la PR-AUC vaut la fréquence des jours positifs
    reference = [v for v in (evaluation["final"]["base_rate"],
                             evaluation["final"]["volatility_pr_auc"]) if v is not None]
    warnings_list = list(extra_warnings)
    if final_pr is None:
        warnings_list.append("Aucun krach dans la période finale : le modèle ne peut pas y être jugé.")
    elif reference and final_pr <= max(reference):
        warnings_list.append("Sur la période finale, le modèle ne bat pas les références simples. "
                             "Son score ne doit pas servir à décider.")
    if missing_today:
        warnings_list.append(f"{len(missing_today)} signal(aux) indisponible(s) pour le dernier jour.")

    latest = {
        "date": str(data.index[-1].date()), "probability": latest_prob,
        "threshold": threshold, "alert": bool(latest_prob >= threshold),
        "base_rate": float(y_all[train].mean()),
        "drivers": explain_latest(model, data[features].iloc[train], latest_row,
                                  calibrator, set_name),
        "missing_features": missing_today,
    }
    report = {
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "data_start": str(data.index[0].date()), "data_end": str(data.index[-1].date()),
        "horizon": config.HORIZON, "crash_threshold": config.CRASH_THRESHOLD,
        "holdout_start": config.HOLDOUT_START,
        "selected": {"model": kind, "model_label": MODELS[kind], "set": set_name,
                     "set_label": SET_LABELS[set_name], "key": key, "features": features},
        "threshold": threshold, "evaluation": evaluation, "comparison": comparison,
        "by_regime": by_regime, "by_year": by_year, "robustness_argt": robustness,
        "warnings": warnings_list, "latest": latest,
    }

    table = data[["merval_usd", "target"]].copy()
    table["prob"] = prob
    table["period"] = np.where(final, "final", np.where(development, "development", ""))
    pending = (data.index >= pd.Timestamp(config.HOLDOUT_START)) & data["target"].isna() & prob.notna()
    table.loc[pending, "period"] = "en attente"
    table.to_csv(artifacts_dir / "predictions.csv", index_label="date")
    scores.to_csv(artifacts_dir / "scores.csv", index=False)
    data.to_csv(artifacts_dir / "signals.csv", index_label="date")
    (artifacts_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    return report
