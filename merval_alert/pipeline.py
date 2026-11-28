"""Chaîne complète : téléchargement -> signaux -> modèles."""
from __future__ import annotations

import shutil

import numpy as np
import pandas as pd

from . import collect, config, features, model


def ccl_warnings(dataset) -> list[str]:
    """Sans contrôle des changes (2016-2018), CCL et taux officiel sont proches."""
    if "official" not in dataset:
        return []
    free = dataset.loc["2016-03-01":"2018-03-31"]
    ratio = (free["ccl"] / free["official"]).median()
    if ratio == ratio and not 0.9 <= ratio <= 1.15:
        return [f"CCL suspect : CCL / officiel = {ratio:.2f} sur 2016-2018 (attendu proche "
                "de 1). Vérifiez les ratios ADR et les cours Yahoo."]
    return []


def freshness_warnings(raw) -> list[str]:
    """Signale un Merval arrêté alors que Galicia continue de coter."""
    merval = raw["merval"]["date"].max()
    galicia = raw["yahoo_ggal"]["date"].max()
    if (galicia - merval).days > 5:
        return [f"La série Merval s'arrête au {merval:%Y-%m-%d}, alors que Galicia "
                f"va jusqu'au {galicia:%Y-%m-%d}. Le score n'est pas à jour."]
    return []


def quality_warnings(raw) -> list[str]:
    """Contrôles de la série Merval : trous, et accord avec l'action Galicia."""
    merval = raw["merval"].set_index("date")["close"]
    galicia = raw["yahoo_ggal_ba"].set_index("date")["close"]
    warnings = []
    gaps = merval.index.to_series().diff().dt.days
    if gaps.max() > 20:
        warnings.append(f"Trou de {gaps.max():.0f} jours dans la série Merval, "
                        f"avant le {gaps.idxmax():%Y-%m-%d}.")
    both = np.log(pd.concat([merval, galicia], axis=1, join="inner")).diff().dropna()
    correlation = both.corr().iloc[0, 1]
    print(f"   corrélation quotidienne Merval / GGAL.BA : {correlation:.2f}")
    if not correlation >= 0.5:
        warnings.append(f"Série Merval suspecte : corrélation de {correlation:.2f} seulement "
                        "avec GGAL.BA, sa principale valeur bancaire.")
    return warnings


def run() -> dict:
    folders = config.PATHS

    print("\n[1/3] Téléchargement des données")
    collect.collect_all(folders["raw"])

    print("\n[2/3] Signaux")
    raw = features.load_raw(folders["raw"])
    dataset = features.build_dataset(raw)
    folders["processed"].mkdir(parents=True, exist_ok=True)
    dataset.to_csv(folders["processed"] / "dataset.csv", index_label="date")
    print(f"   {len(dataset)} séances, du {dataset.index[0].date()} au {dataset.index[-1].date()}")
    factors = dataset["ypf_factor"].dropna()
    if len(factors):
        print(f"   facteur(s) de recalage du CCL YPF : {factors.value_counts().to_dict()}")
    gap = dataset["ccl_disagreement"].median()
    print(f"   désaccord médian entre les deux CCL : {gap:.1%}" if gap == gap
          else "   CCL YPF indisponible : pas de recoupement")

    print("\n[3/3] Modèles (quelques minutes)")
    report = model.run_training(dataset, folders["artifacts"],
                                extra_warnings=tuple(freshness_warnings(raw)
                                                     + quality_warnings(raw)
                                                     + ccl_warnings(dataset)))
    shutil.copy(folders["raw"] / "status.json", folders["artifacts"] / "status.json")

    latest = report["latest"]
    print(f"\nScore au {latest['date']} : {latest['probability']:.0%} "
          f"(seuil d'alerte {latest['threshold']:.0%})")
    for message in report["warnings"]:
        print(f"ATTENTION : {message}")
    return report
