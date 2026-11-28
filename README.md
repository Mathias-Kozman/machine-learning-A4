# Argentina Market Stress Early-Warning System

> Can capital flight out of the Argentine peso warn of a stock market crash within the next month?

**Project status:** working prototype. Validated end-to-end on live data on 28 November 2026 (run under Python 3.14; reference version 3.9.6). Results are documented in `RAPPORT.md` [blocked] (in French). The selected model does not beat a random baseline yet.

**French setup guide:** `GUIDE_FR.md` [blocked].

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [Results](#results)
3. [Overview](#overview)
4. [Economic Rationale](#economic-rationale)
5. [Signals](#signals)
6. [How It Works](#how-it-works)
7. [Evaluation](#evaluation)
8. [Data Sources](#data-sources)
9. [Project Structure](#project-structure)
10. [Roadmap](#roadmap)
11. [Limitations](#limitations)
12. [Disclaimer](#disclaimer)

---

## Quick Start

Requires Python 3.9.6 (reference version; Python 3.14 also works) and an Internet connection.

1. Open the `merval-alert` folder in VS Code (with Microsoft's Python extension).
2. Recommended: `Python: Create Environment` > `Venv` > `Python 3.9.6`.
3. Open `main.py` and click **Run**.

`main.py` installs missing libraries, downloads the data, trains the models and opens the web app. From a terminal, `python main.py` does the same.

No dataset is shipped with the project. Data are downloaded on every run, or with the app's refresh button. If a source fails, its previous download is reused and flagged in the app.

## Results

Full report (in French): `RAPPORT.md` [blocked]. Figures below come from the run of 28 November 2026.

### Dataset

- 3,239 trading days × 43 columns, from 2013-07-05 to 2026-11-27.
- 409 crash days (12.7%), 29 crash episodes, 22 of them evaluated (15 in development, 7 in the final holdout).
- Data quality checks: official rate from BCRA series 5, CCL/official ratio of 1.002 over 2016-2018, median Galicia/YPF CCL disagreement of 0.6%, daily correlation Merval/GGAL.BA of 0.87.

### Model

- Selected model: logistic regression on set A (local market + global context), alert threshold 7.7%.
- PR-AUC: 0.151 vs. 0.152 for the random baseline (development), 0.129 vs. 0.128 (final holdout 2024-2026). The model does not beat a random baseline.
- "7 out of 7 crashes detected" on the final holdout is misleading: the model is on alert 76% of the time (57% in development).

### Capital-flight signals (B minus A)

| Period | PR-AUC A | PR-AUC B | B − A | 90% interval |
|---|---:|---:|---:|---:|
| Development (before 2024) | 0.151 | 0.118 | −0.034 | [−0.069, −0.001] |
| Final holdout (2024-2026) | 0.129 | 0.178 | +0.049 | [+0.007, +0.123] |

B is worse than A before 2024 and better after, and this gain disappears with the ARGT target (both sets below the random baseline). The added value of capital-flight signals is not demonstrated.

## Overview

This project is an early-warning system for crashes in the Argentine stock market (Merval index, measured in US dollars).

On each update, the model reads currency, banking, commodity, public-interest and global market indicators, then estimates the probability of a crash within the next 20 trading days. For example: *"Crash risk in the next 20 days: 70%"* (illustrative output).

A crash means the USD Merval falls at least 15% below its level on the prediction date at some point in the following 20 sessions. Warnings are compared with past crashes in a Streamlit web application.

## Economic Rationale

Repeated crises and high inflation have weakened Argentines' trust in the peso. In periods of uncertainty, many seek safety in US dollars.

- **Capital flight** is this rush away from the peso: buying dollars, withdrawing dollar deposits from banks, or moving money abroad.
- **Currency stress** is the resulting pressure on the peso: it can weaken quickly while the authorities struggle to defend it.
- **Link with equities:** investors who fear a devaluation, a default or an adverse election outcome may also sell Argentine shares. In August 2019, the peso and the stock market collapsed on the same day.

Currency panic may precede or coincide with equity market panic. Our hypothesis is that it often builds early enough to be detected days or weeks before a crash. The project is designed to test this hypothesis, not to assume it.

## Signals

| Signal | What it measures | Why it matters |
|---|---|---|
| Blue dollar gap | Premium of the parallel ("blue") dollar over the official rate | A widening gap points to stronger demand for dollars outside the official market. Excluded from model features: Bluelytics rounds quotes to the peso |
| Implied CCL exchange rate | Peso price of a dollar implied by dual-listed shares | A market-based rate, computed independently of the official quote |
| Dollar deposits | Withdrawals of US dollar savings from banks | May reveal fear of account restrictions, as seen during the 2001 crisis |
| Central bank reserves | Dollars held by the central bank (BCRA) | A rapid fall may reduce its capacity to defend the peso |
| Soybean prices and rainfall | Pressure on a major source of export dollars | Low prices or drought can reduce dollar inflows |
| Search interest | Google searches such as "comprar dólares" (buy dollars) and "corralito" (deposit freeze) | A proxy for public concern. "comprar dólares" is excluded from model features (zero values before 2019) |
| Global context | VIX, US 10-year yield, emerging-market ETF | Separates local stress from changes in global risk appetite |

For a 1,000 ARS official rate and a 1,500 ARS blue rate, the gap is 50%:

```text
Blue gap = (blue rate / official rate) - 1
```

> **Regime change:** most currency controls were lifted in April 2025, and the blue dollar gap narrowed sharply. Its predictive value must therefore be assessed separately before and after this change.

### Implied CCL Rate

Some Argentine companies trade both in Buenos Aires (in pesos) and in New York (in US dollars, through ADRs). Comparing the two prices gives an implied exchange rate:

```text
CCL = (local share price in ARS × local shares per ADR) / ADR price in USD
```

Galicia (`GGAL.BA` / `GGAL`, 10 shares per ADR) is the reference and YPF (`YPFD.BA` / `YPF`) the cross-check. Since YPF's 10-for-1 split of August 2026, one YPF ADS represents 10 shares instead of 1. Historical prices may or may not be split-adjusted by the data provider, so the YPF series is rescaled by the nearest power of ten against Galicia, using past and current quotes only. The cross-check therefore tests day-to-day agreement, not the order of magnitude.

When both rates agree within 10%, their geometric mean is used; otherwise the one closest to the previous value is kept.

The CCL rate is also used to convert the Merval into US dollars:

```text
Merval (USD) = Merval (ARS) / CCL
```

## How It Works

```mermaid
flowchart LR
    A[Data collection] --> B[Cleaning and alignment]
    B --> C[Feature engineering]
    C --> D[Crash probability model]
    D --> E[Out-of-sample evaluation]
    E --> F[Python web application]
```

## Evaluation

- **No look-ahead:** signals are dated by availability. Assumed lags: 1 business day (FX), 3 business days (BCRA), 7 days (rainfall), 8 days after the week start (Google Trends).
- **Walk-forward validation:** one test fold per year, with 20 sessions purged before each fold.
- **Final holdout:** from 2024 onward. Model and alert threshold are selected on earlier data only.
- **Models:** logistic regression, random forest and gradient boosting, with historical-frequency and volatility-only baselines. Probabilities are calibrated on past out-of-sample predictions when enough history exists.
- **Core experiment:** A (local market + global context, 9 features) vs. B (A + CCL, FX gaps, central bank, search interest, 21 features) vs. C (B + soybeans and rainfall, 25 features). The B minus A difference in PR-AUC is reported with a 90% block-bootstrap interval.
- **Event metrics:** crashes detected, false alarms per year and warning lead time. An alert that starts after the fall begins does not count.
- **Robustness:** A vs. B is repeated on the USD-listed ARGT ETF, whose target does not depend on the CCL.

## Data Sources

| Data | Purpose | Source |
|---|---|---|
| Merval index (S&P Merval, then MSCI Merval) | Target, converted to USD | Rava history |
| Galicia (`GGAL.BA`, `GGAL`) | Implied CCL rate | Buenos Aires · New York |
| YPF (`YPFD.BA`, `YPF`) | CCL cross-check | Buenos Aires · New York |
| Blue dollar | Parallel market gap (dashboard only) | Bluelytics API docs · Latest quotes |
| Blue dollar history | Backup source, daily since 2018 | Rava |
| Reserves and bank deposits (daily) | Reserve pressure and dollar-deposit outflows | BCRA daily information · All series (TXT) |
| Reserves, deposits and official exchange rate | API catalog · v4.0 manual (PDF) | BCRA API |
| Soybean futures (`ZS=F`) | Commodity export pressure | Yahoo Finance |
| Rainfall in the Pampas | Drought indicator | NASA POWER |
| Search interest | Public concern indicator | Google Trends (Argentina) |
| VIX, US 10-year yield, EM ETF (`^VIX`, `^TNX`, `EEM`) | Global risk context | VIX · US 10-year · EEM |

The pipeline also downloads the `ARGT` ETF for the robustness check. If Bluelytics is unavailable, it tries ArgentinaDatos. Central bank data come from the v4.0 API: series 1 (international reserves), series 5 (official wholesale rate, "Com. A 3500") and series 108 (private non-financial sector deposits, in USD millions). BCRA changes are clipped to ±10% over 5 days and ±20% over 20 days. The TXT file is listed for reference only.

**Merval source:** MSCI took over the index on 19 October 2026 with a new base of 100,000 points, and on 27 November 2026 Yahoo Finance returned a single quote for `^MERV`. The series is therefore read from Rava's monthly pages, from 2013 onward. Pages on the old scale are chained with the factor 28.489452 (2,848,945.20 old points = 100,000), which keeps daily returns unchanged apart from rounding. This reader depends on the page layout.

**Python access:** `yfinance` is used for Yahoo Finance and `pytrends` for Google Trends. `pytrends` has been archived since April 2025 and Google often limits automated requests; the model runs without these signals if they cannot be downloaded.

## Project Structure

```text
main.py         entry point: run this file
merval_alert/  config, data collection, features, models, pipeline
app/            Streamlit application
RAPPORT.md      full results report (in French)
GUIDE_FR.md     setup guide (in French)
```

## Roadmap

- Define the crash target
- Build the data pipeline, CCL computation and features
- Train and evaluate baseline and machine learning models
- Build the Python web application
- Validate live data collection (including the Rava Merval history) and the selected BCRA series
- Analyse and document real-data results
- Improve the model (event study of capital-flight signals around past crashes)
- Confirm publication lags
- Validate the product offer with potential customers

## Limitations

- The selected model does not beat a random baseline, and the added value of capital-flight signals is not demonstrated.
- Major crashes are rare (22 evaluated episodes), which limits the statistical strength of any conclusion.
- Exchange rate regimes have changed over time, so past relationships may not hold.
- Some crashes are triggered by sudden events that leave little or no prior signal.
- Data-quality fixes (BCRA series 5, removal of the blue gap and "comprar dólares", clipping) were made after a first look at the final holdout, so it is no longer a perfectly neutral test.
- Public data sources may be delayed, revised or become unavailable. Revised series are used as published today.
- Publication lags are assumptions.

## Disclaimer

This is a machine learning project developed around a startup scenario. Its outputs are for research and demonstration purposes only and do not constitute investment advice.
