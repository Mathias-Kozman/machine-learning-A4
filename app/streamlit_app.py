"""Application web, ouverte par main.py."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from merval_alert import config, model, pipeline  # noqa: E402
from merval_alert.features import FEATURE_GROUPS, SET_LABELS  # noqa: E402

LABELS = {
    "mkt_ret_5": "Merval USD, rendement 5 séances", "mkt_ret_20": "Merval USD, rendement 20 séances",
    "mkt_vol_20": "Merval USD, volatilité annualisée", "mkt_vol_ratio": "Volatilité 10 j / 60 j",
    "mkt_drawdown_120": "Baisse depuis le sommet de 120 séances",
    "vix_level": "VIX", "vix_chg_5": "VIX, variation 5 séances",
    "tnx_chg_20": "Taux US 10 ans, variation 20 séances", "eem_ret_20": "ETF émergents, 20 séances",
    "ccl_ret_5": "CCL, variation 5 séances", "ccl_ret_20": "CCL, variation 20 séances",
    "ccl_vol_20": "CCL, volatilité annualisée", "ccl_disagreement": "Désaccord Galicia / YPF",
    "gap_blue": "Écart blue / officiel", "gap_blue_chg_20": "Écart blue, variation 20 séances",
    "gap_ccl": "Écart CCL / officiel", "gap_ccl_chg_20": "Écart CCL, variation 20 séances",
    "res_chg_5": "Réserves, variation 5 publications", "res_chg_20": "Réserves, variation 20 publications",
    "dep_chg_5": "Dépôts en USD, variation 5 publications",
    "dep_chg_20": "Dépôts en USD, variation 20 publications",
    "trend_comprar_dolares_level": "« comprar dólares » / moyenne 52 semaines",
    "trend_comprar_dolares_chg": "« comprar dólares », accélération",
    "trend_corralito_level": "« corralito » / moyenne 52 semaines",
    "trend_corralito_chg": "« corralito », accélération",
    "soy_ret_20": "Soja, 20 séances", "soy_ret_60": "Soja, 60 séances",
    "rain_anom_30": "Pluie 30 j, écart à la normale (mm)",
    "rain_anom_90": "Pluie 90 j, écart à la normale (mm)",
}
BLUE, RED, GREY = "#1f4e79", "#c0392b", "#7f8c8d"

st.set_page_config(page_title=config.APP_NAME, page_icon="📉", layout="wide")


def number(value, digits=2):
    return "—" if value is None or pd.isna(value) else f"{value:.{digits}f}"


def percent(value, digits=0):
    return "—" if value is None or pd.isna(value) else f"{value:.{digits}%}"


@st.cache_data
def load(folder: str, stamp: float):
    folder = Path(folder)
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    predictions = pd.read_csv(folder / "predictions.csv", parse_dates=["date"], index_col="date")
    predictions["period"] = predictions["period"].fillna("")
    signals = pd.read_csv(folder / "signals.csv", parse_dates=["date"], index_col="date")
    scores = pd.read_csv(folder / "scores.csv")
    status_file = folder / "status.json"
    status = json.loads(status_file.read_text(encoding="utf-8")) if status_file.exists() else {}
    return report, predictions, signals, scores, status


def log_ticks(values):
    """Graduations lisibles (1, 2, 5, 10...) pour une échelle logarithmique."""
    low, high = np.nanmin(values), np.nanmax(values)
    steps = [m * 10.0 ** e for e in range(-3, 9) for m in (1, 2, 5)]
    ticks = [t for t in steps if low <= t <= high]
    return dict(tickmode="array", tickvals=ticks, ticktext=[f"{t:,.10g}" for t in ticks])


def shade_crashes(figure, predictions):
    for episode in model.crash_episodes(predictions):
        figure.add_vrect(x0=episode["peak_date"], x1=episode["trough_date"],
                         fillcolor=RED, opacity=0.12, line_width=0)


# --- Données ----------------------------------------------------------------
folder = config.PATHS["artifacts"]
st.sidebar.title(config.APP_NAME)
st.sidebar.caption("Alerte précoce sur les krachs du Merval en dollars")

if st.sidebar.button("Actualiser les données"):
    try:
        with st.spinner("Téléchargement et calcul en cours (quelques minutes)..."):
            pipeline.run()
        st.cache_data.clear()
        st.rerun()
    except (RuntimeError, ValueError) as error:
        st.sidebar.error(f"Actualisation impossible : {error}")

if not (folder / "report.json").exists():
    st.title(config.APP_NAME)
    st.warning("Aucun résultat pour l'instant. Lancez main.py ou cliquez sur "
               "« Actualiser les données ».")
    st.stop()

report, predictions, signals, scores, status = load(
    str(folder), (folder / "report.json").stat().st_mtime)
page = st.sidebar.radio("Page", ["Présentation", "Aujourd'hui", "Signaux", "Historique",
                                 "Simulateur d'alerte", "Méthode et limites"])
st.sidebar.divider()
st.sidebar.caption(f"Données jusqu'au {report['data_end']}\n\nModèle calculé le "
                   f"{report['trained_at'][:16].replace('T', ' à ')}")
st.sidebar.caption("Outil de recherche. Ne constitue pas un conseil en investissement.")

degraded = [f"{name} ({s['state']})" for name, s in status.get("sources", {}).items()
            if s["state"] != "ok" or s.get("note", "").startswith("INCOMPLET")]
if degraded:
    st.warning("Sources en échec ou incomplètes au dernier téléchargement : "
               f"{', '.join(degraded)}. Détails en bas de « Méthode et limites ».")

selected = report["selected"]
latest = report["latest"]
horizon, crash = report["horizon"], report["crash_threshold"]

# --- Présentation -----------------------------------------------------------
if page == "Présentation":
    st.title(config.APP_NAME)
    st.subheader("Surveiller la fuite vers le dollar pour anticiper les krachs argentins")
    one, two, three = st.columns(3)
    one.markdown("#### Le problème\nEn Argentine, une panique sur le peso peut s'accompagner "
                 "d'un effondrement des actions. En août 2019, les deux ont chuté le même jour. "
                 "Les indicateurs de stress sont dispersés entre plusieurs sources.")
    two.markdown("#### Notre produit\nUn score de risque de krach à 20 séances, les signaux qui "
                 "le font bouger et l'historique complet des alertes, réussies comme ratées.")
    three.markdown("#### Pour qui\nClients visés : gérants de fonds émergents, trésoriers "
                   "d'entreprises exposées à l'Argentine, analystes risque.")
    st.divider()
    st.subheader("Ce que les tests montrent aujourd'hui")
    final = report["evaluation"]["final"]
    if final["episodes"]:
        a, b, c = st.columns(3)
        a.metric("Krachs annoncés (période finale)", f"{final['detected']} / {final['episodes']}")
        b.metric("Fausses alertes par an", number(final["false_alarms_per_year"], 1))
        c.metric("Avance médiane (séances)", number(final["median_lead"], 0))
    else:
        st.info("Aucun krach sur la période finale : aucune preuve à présenter sur cette période.")
    for message in report["warnings"]:
        st.warning(message)
    gain = report["comparison"]["final"]
    if gain["interval_90"] and gain["interval_90"][0] > 0:
        st.write("Les signaux de fuite des capitaux améliorent le modèle sur la période finale.")
    else:
        st.write("L'apport des signaux de fuite des capitaux **n'est pas démontré** sur la "
                 "période finale. Détails dans « Méthode et limites ».")
    st.divider()
    st.subheader("Offre envisagée (hypothèses à valider auprès de clients)")
    st.table(pd.DataFrame(
        [["Découverte", "Score hebdomadaire et historique"],
         ["Professionnel", "Score quotidien, signaux détaillés, alertes"],
         ["Entreprise", "Accès par API et seuil personnalisé"]],
        columns=["Formule", "Contenu"]).set_index("Formule"))
    st.caption("Les alertes automatiques et l'API ne sont pas encore développées. "
               "Aucun tarif n'est fixé.")

# --- Aujourd'hui ------------------------------------------------------------
elif page == "Aujourd'hui":
    st.title("Risque de krach")
    st.write(f"Probabilité estimée que le Merval en dollars passe **{crash:.0%} sous son niveau "
             f"du {latest['date']}** au cours des **{horizon} séances** suivantes.")
    age = (date.today() - date.fromisoformat(latest["date"])).days
    if age > 5:
        st.warning(f"Ce score date d'il y a {age} jours. Relancez la mise à jour des données.")
    for message in report["warnings"]:
        st.warning(message)

    left, middle, right = st.columns(3)
    left.metric("Probabilité", percent(latest["probability"]))
    middle.metric("Seuil d'alerte", percent(latest["threshold"]))
    right.metric("Fréquence historique", percent(latest["base_rate"]))
    if latest["alert"]:
        st.error("**ALERTE** : le score dépasse le seuil.")
    else:
        st.success("Pas d'alerte : le score est sous le seuil. Cela ne garantit pas l'absence de krach.")
    st.progress(min(max(latest["probability"], 0.0), 1.0))

    final = report["evaluation"]["final"]
    if final["episodes"]:
        st.caption(f"Fiabilité sur la période finale : {final['detected']} krach(s) annoncé(s) "
                   f"sur {final['episodes']}, {final['false_alarms']} fausse(s) alerte(s).")

    st.subheader("Ce qui pèse sur le score du jour")
    drivers = pd.DataFrame(latest["drivers"]).iloc[::-1]
    figure = go.Figure(go.Bar(
        x=drivers["effect"] * 100, y=drivers["group"], orientation="h",
        marker_color=[RED if v > 0 else BLUE for v in drivers["effect"]]))
    figure.update_layout(height=340, margin=dict(l=0, r=0, t=10, b=0),
                         xaxis_title="Effet sur la probabilité (points)")
    st.plotly_chart(figure, use_container_width=True)
    st.caption("Rouge : le groupe fait monter le score. Calcul : écart avec le score obtenu si "
               "ces signaux étaient à leur valeur médiane passée. Les effets ne s'additionnent pas "
               "et décrivent le modèle, pas une cause économique.")

    st.subheader("Douze derniers mois")
    recent = predictions[predictions.index >= predictions.index.max() - pd.Timedelta(days=365)]
    figure = go.Figure(go.Scatter(x=recent.index, y=recent["prob"], name="Score", line_color=BLUE))
    figure.add_hline(y=report["threshold"], line_dash="dash", line_color=RED)
    figure.update_layout(height=280, yaxis_tickformat=".0%", margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(figure, use_container_width=True)

# --- Signaux ----------------------------------------------------------------
elif page == "Signaux":
    st.title("Signaux surveillés")
    raw_views = {"Taux CCL (pesos par dollar)": "ccl", "Réserves (millions USD)": "res_level",
                 "Dépôts en dollars": "dep_level", "Merval en dollars": "merval_usd",
                 "Recherches « comprar dólares »": "trend_comprar_dolares_index"}
    present = {k: v for k, v in raw_views.items() if v in signals and signals[v].notna().any()}
    columns = [c for group in FEATURE_GROUPS.values() for c in group
               if c in signals and signals[c].notna().any()]
    options = list(present.values()) + columns
    titles = {**{v: k for k, v in present.items()}, **LABELS}
    column = st.selectbox("Signal", options, format_func=lambda c: titles.get(c, c))

    figure = go.Figure(go.Scatter(x=signals.index, y=signals[column], line_color=BLUE))
    shade_crashes(figure, predictions)
    figure.update_layout(height=420, margin=dict(l=0, r=0, t=10, b=0))
    if column == "ccl":
        figure.update_yaxes(type="log", **log_ticks(signals[column]))
    st.plotly_chart(figure, use_container_width=True)
    st.caption(f"Zones rouges : krachs (du plus haut au creux). Dernière valeur disponible : "
               f"{signals[column].last_valid_index():%Y-%m-%d}.")

    st.subheader("Autour du début des krachs")
    values = signals[column].to_numpy(float)
    paths = []
    for episode in model.crash_episodes(predictions):
        peak = episode["peak"]
        if peak >= 60 and peak + 20 < len(values):
            paths.append(values[peak - 60 : peak + 21])
    if column not in LABELS:
        st.info("Vue réservée aux variations et aux écarts : comparer des niveaux "
                "qui changent d'échelle au fil des années n'aurait pas de sens.")
    elif paths:
        typical = pd.DataFrame(paths).median(axis=0)
        offsets = np.arange(-60, 21)
        figure = go.Figure(go.Scatter(x=offsets, y=typical, name="Médiane des krachs", line_color=RED))
        figure.add_hline(y=float(np.nanmedian(values)), line_dash="dash", line_color=GREY,
                         annotation_text="médiane de toute la période")
        figure.add_vline(x=0, line_color=GREY)
        figure.update_layout(height=320, xaxis_title="Séances avant / après le début du krach",
                             margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(figure, use_container_width=True)
        st.caption(f"{len(paths)} épisode(s). Vue exploratoire : peu d'épisodes, "
                   "et leur date n'est connue qu'après coup.")
    else:
        st.info("Pas assez d'épisodes complets pour cette vue.")

# --- Historique -------------------------------------------------------------
elif page == "Historique":
    st.title("Les alertes précédaient-elles les krachs ?")
    st.write("Tous les scores sont **hors échantillon** : chaque année est prédite par un modèle "
             "entraîné uniquement sur le passé.")
    shown = predictions.dropna(subset=["prob"])
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06,
                           subplot_titles=("Merval en dollars, base MSCI (échelle log)", "Score de risque"))
    figure.add_trace(go.Scatter(x=shown.index, y=shown["merval_usd"], line_color=BLUE,
                                name="Merval USD"), row=1, col=1)
    figure.add_trace(go.Scatter(x=shown.index, y=shown["prob"], line_color=RED,
                                name="Score"), row=2, col=1)
    figure.add_hline(y=report["threshold"], line_dash="dash", line_color=GREY, row=2, col=1)
    shade_crashes(figure, shown)
    if shown.index.max() >= pd.Timestamp(report["holdout_start"]):
        figure.add_vline(x=report["holdout_start"], line_color=GREY, line_width=2)
    figure.update_yaxes(type="log", row=1, col=1, **log_ticks(shown["merval_usd"]))
    figure.update_yaxes(tickformat=".0%", row=2, col=1)
    figure.update_layout(height=620, showlegend=False, margin=dict(l=0, r=0, t=30, b=0))
    st.plotly_chart(figure, use_container_width=True)
    st.caption(f"Trait vertical : début de la période finale ({report['holdout_start']}).")

    for key, title in (("development", "Période de développement (a servi aux choix)"),
                       ("final", "Période finale (aucun choix fait dessus)")):
        result = report["evaluation"][key]
        st.subheader(title)
        a, b, c, d = st.columns(4)
        a.metric("Krachs annoncés", f"{result['detected']} / {result['episodes']}")
        b.metric("Fausses alertes par an", number(result["false_alarms_per_year"], 1))
        c.metric("Avance médiane (séances)", number(result["median_lead"], 0))
        d.metric("Jours en alerte", percent(result["alert_share"]))
        if result["table"]:
            table = pd.DataFrame(result["table"])
            table["baisse"] = table["baisse"].map(lambda v: f"{v:.0%}")
            table["detecte"] = table["detecte"].map({True: "oui", False: "NON"})
            table["avance_seances"] = table["avance_seances"].map(
                lambda v: "—" if pd.isna(v) else f"{v:.0f}")
            table.columns = ["Début", "Creux", "Baisse", "Annoncé", "Avance (séances)"]
            st.dataframe(table, hide_index=True, width="stretch")

# --- Simulateur -------------------------------------------------------------
elif page == "Simulateur d'alerte":
    st.title("Choisir sa sensibilité")
    st.write("Un seuil bas détecte plus de krachs, mais déclenche plus de fausses alertes.")
    choice = st.radio("Période", ["Développement", "Finale"], horizontal=True)
    key = "development" if choice == "Développement" else "final"
    mask = (predictions["period"] == key).to_numpy()
    if not mask.any():
        st.info("Aucune donnée évaluable sur cette période.")
        st.stop()
    values = predictions["prob"].to_numpy(float)
    top = float(np.ceil(np.nanmax(values[mask]) * 100) / 100)
    start = float(min(round(report["threshold"], 2), top))
    threshold = st.slider("Seuil d'alerte", 0.0, max(top, 0.02), start, 0.01)
    result = model.event_metrics(predictions, values, mask, threshold)
    a, b, c, d = st.columns(4)
    a.metric("Krachs annoncés", f"{result['detected']} / {result['episodes']}")
    b.metric("Fausses alertes par an", number(result["false_alarms_per_year"], 1))
    c.metric("Jours d'alerte justifiés", percent(result["precision_days"]))
    d.metric("Jours en alerte", percent(result["alert_share"]))

    grid = np.linspace(0.01, max(top, 0.02), 30)
    curve = [model.event_metrics(predictions, values, mask, t) for t in grid]
    figure = make_subplots(rows=1, cols=2, subplot_titles=("Part des krachs annoncés",
                                                           "Fausses alertes par an"))
    figure.add_trace(go.Scatter(x=grid, y=[r["recall_episodes"] for r in curve],
                                line_color=BLUE), row=1, col=1)
    figure.add_trace(go.Scatter(x=grid, y=[r["false_alarms_per_year"] for r in curve],
                                line_color=RED), row=1, col=2)
    for col in (1, 2):
        figure.add_vline(x=threshold, line_dash="dash", line_color=GREY, row=1, col=col)
    figure.update_xaxes(tickformat=".0%", title="Seuil")
    figure.update_yaxes(tickformat=".0%", row=1, col=1)
    figure.update_layout(height=340, showlegend=False, margin=dict(l=0, r=0, t=30, b=0))
    st.plotly_chart(figure, use_container_width=True)
    st.warning("Exploration seulement. Choisir le seuil d'après la période finale rendrait "
               f"son évaluation optimiste. Le seuil officiel ({report['threshold']:.0%}) "
               "a été fixé sur le développement.")

# --- Méthode ----------------------------------------------------------------
else:
    st.title("Méthode et limites")
    st.subheader("La question : les signaux de fuite des capitaux améliorent-ils l'alerte ?")
    rows = []
    for key, title in (("development", "Développement"), ("final", "Finale")):
        c = report["comparison"][key]
        interval = c["interval_90"]
        rows.append({"Période": title, "PR-AUC sans (A)": number(c["pr_auc_a"], 3),
                     "PR-AUC avec (B)": number(c["pr_auc_b"], 3),
                     "Écart B - A": number(c["difference"], 3),
                     "Intervalle à 90 %": "—" if not interval else
                     f"{interval[0]:+.3f} à {interval[1]:+.3f}"})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    final = report["comparison"]["final"]
    if final["difference"] is None:
        st.info("**Pas de conclusion** : la période finale ne permet pas la comparaison.")
    elif final["interval_90"] and final["interval_90"][0] > 0:
        st.success("Sur la période finale, ajouter les signaux améliore le classement des jours "
                   "à risque, et l'intervalle reste positif.")
    elif final["interval_90"] and final["interval_90"][1] < 0:
        st.error("Sur la période finale, ajouter les signaux dégrade le modèle.")
    else:
        st.warning("**Non démontré** : sur la période finale, l'écart n'est pas distinguable de zéro.")

    st.subheader("Tous les modèles")
    table = scores.copy()
    table["Modèle"] = table["model"].map({**model.MODELS, **model.BASELINES})
    table["Signaux"] = table["set"].map(SET_LABELS).fillna("référence")
    table["Période"] = table["period"].map({"development": "Développement", "final": "Finale"})
    st.dataframe(table[["Période", "Modèle", "Signaux", "pr_auc", "roc_auc", "brier",
                        "base_rate", "n_features"]].rename(columns={
        "pr_auc": "PR-AUC", "roc_auc": "ROC-AUC", "brier": "Brier",
        "base_rate": "PR-AUC du hasard", "n_features": "Nb signaux"}),
        hide_index=True, width="stretch")
    st.write(f"Modèle retenu sur le développement : **{selected['model_label']}**, "
             f"signaux **{selected['set_label']}**.")

    st.subheader("Calibration : quand le score dit 30 %, que se passe-t-il ?")
    evaluated = predictions[predictions["period"].isin(["development", "final"])]
    bins = pd.cut(evaluated["prob"], [0, .05, .1, .2, .3, .5, .7, 1], include_lowest=True)
    calibration = evaluated.groupby(bins, observed=True).agg(
        annonce=("prob", "mean"), observe=("target", "mean"), jours=("target", "size"))
    figure = go.Figure(go.Scatter(x=calibration["annonce"], y=calibration["observe"],
                                  mode="lines+markers", text=calibration["jours"],
                                  hovertemplate="annoncé %{x:.0%}<br>observé %{y:.0%}<br>%{text} jours"))
    limit = float(max(calibration[["annonce", "observe"]].max().max(), 0.1))
    figure.add_shape(type="line", x0=0, y0=0, x1=limit, y1=limit, line=dict(dash="dash", color=GREY))
    figure.update_layout(height=340, xaxis_title="Probabilité annoncée",
                         yaxis_title="Fréquence observée", xaxis_tickformat=".0%",
                         yaxis_tickformat=".0%", margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(figure, use_container_width=True)

    st.subheader("Stabilité dans le temps (modèle retenu, A contre B)")
    for key, title in (("by_regime", "Par régime de change"), ("by_year", "Par année")):
        st.write(f"**{title}**")
        table = pd.DataFrame(report[key]).rename(columns={
            "periode": "Période", "annee": "Année", "jours": "Jours",
            "jours_positifs": "Jours positifs", "pr_auc_A": "PR-AUC A", "pr_auc_B": "PR-AUC B"})
        for name in ("PR-AUC A", "PR-AUC B"):
            table[name] = table[name].map(lambda v: number(v, 3))
        st.dataframe(table, hide_index=True, width="stretch")

    st.subheader("Robustesse : cible sans CCL (ETF ARGT)")
    st.write("Le CCL sert à la fois de signal et à convertir le Merval en dollars. "
             "On répète A contre B en prédisant l'ETF ARGT, coté directement en dollars. "
             "ARGT contient aussi des entreprises très internationales : ce test reste imparfait.")
    robustness = report.get("robustness_argt")
    if robustness:
        rows = [{"Période": {"development": "Développement", "final": "Finale"}[p],
                 "PR-AUC A": number(v["A"]["pr_auc"], 3), "PR-AUC B": number(v["B"]["pr_auc"], 3),
                 "Hasard": number(v["A"]["base_rate"], 3)} for p, v in robustness.items()]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.info("Données ARGT indisponibles.")

    st.subheader("Définitions et garde-fous")
    st.markdown(f"""
- **Krach** : le prix passe {crash:.0%} sous son niveau du jour dans les {horizon} séances suivantes.
- **Épisode** : jours positifs proches regroupés ; il débute au plus haut précédant la chute.
- **Krach annoncé** : au moins une alerte entre {horizon} séances avant ce début et ce début inclus.
- **Fausse alerte** : série d'alertes dont aucun jour n'est suivi d'un krach.
- **Validation** : walk-forward annuel, avec {horizon} séances retirées avant chaque test.
- **A** contient le passé du Merval en dollars, qui dépend lui-même du CCL.
""")
    st.subheader("Limites")
    st.markdown("""
- Les krachs sont rares : les conclusions reposent sur peu d'épisodes.
- Les délais de publication sont des hypothèses ; les séries révisées sont utilisées dans leur version actuelle.
- Google Trends est un échantillon ré-échelonné : deux téléchargements peuvent différer.
- Les régimes de change ont changé : une relation passée peut disparaître.
- La période finale n'est « neuve » qu'une fois : modifier le modèle après l'avoir vue la contamine.
""")
    st.subheader("Sources de données")
    if status:
        st.caption(f"Dernière collecte : {status.get('collected_at', '?')}")
        st.dataframe(pd.DataFrame([
            {"Source": name, "État": s.get("state"), "Dernière date": s.get("last_date", "—"),
             "Remarque": s.get("note", "")} for name, s in status["sources"].items()]),
            hide_index=True, width="stretch")
