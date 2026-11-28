# Argentina Market Stress Early-Warning System

> Can capital flight out of the Argentine peso warn of a stock market crash within the next month?

**Project status:** working prototype for Python 3.9.6. An end-to-end run on live downloads still needs to be validated, and **no performance results are reported yet**.

French setup guide: [GUIDE_FR.md](GUIDE_FR.md).

## Table of Contents

- [Quick Start](#quick-start)
- [Overview](#overview)
- [Economic Rationale](#economic-rationale)
- [Signals](#signals)
- [How It Works](#how-it-works)
- [Evaluation](#evaluation)
- [Data Sources](#data-sources)
- [Project Structure](#project-structure)
- [Roadmap](#roadmap)
- [Limitations](#limitations)
- [Disclaimer](#disclaimer)

## Quick Start

Requires **Python 3.9.6** (tested version) and an Internet connection.

1. Open the `merval-alert` folder in VS Code (with Microsoft's Python extension).
2. Recommended: **Python: Create Environment** > Venv > Python 3.9.6.
3. Open `main.py` and click **Run**.

`main.py` installs missing libraries, downloads the data, trains the models and opens the web app. From a terminal, `python main.py` does the same.

**No dataset is shipped with the project.** Data are downloaded on every run, or with the app's refresh button. If a source fails, its previous download is reused and flagged in the app.

## Overview

This project is an early-warning system for crashes in the Argentine stock market (Merval index, measured in US dollars).

On each update, the model reads currency, banking, commodity, public-interest and global market indicators, then estimates the **probability of a crash within the next 20 trading days**. For example: *"Crash risk in the next 20 days: 70%"* (illustrative output).

A **crash** means the USD Merval falls at least 15% below its level on the prediction date at some point in the following 20 sessions. Warnings are compared with past crashes in a Streamlit web application.

## Economic Rationale

Repeated crises and high inflation have weakened Argentines' trust in the peso. In periods of uncertainty, many seek safety in US dollars.

- **Capital flight** is this rush away from the peso: buying dollars, withdrawing dollar deposits from banks, or moving money abroad.
- **Currency stress** is the resulting pressure on the peso: it can weaken quickly while the authorities struggle to defend it.
- **Link with equities:** investors who fear a devaluation, a default or an adverse election outcome may also sell Argentine shares. In August 2019, the peso and the stock market collapsed on the same day.

Currency panic may precede or coincide with equity market panic. **Our hypothesis is that it often builds early enough to be detected days or weeks before a crash.** The project is designed to test this hypothesis, not to assume it.

## Signals

| Signal | What it measures | Why it matters |
| --- | --- | --- |
| **Blue dollar gap** | Premium of the parallel ("blue") dollar over the official rate | A widening gap points to stronger demand for dollars outside the official market |
| **Implied CCL exchange rate** | Peso price of a dollar implied by dual-listed shares | A market-based rate, computed independently of the official quote |
| **Dollar deposits** | Withdrawals of US dollar savings from banks | May reveal fear of account restrictions, as seen during the 2001 crisis |
| **Central bank reserves** | Dollars held by the central bank (BCRA) | A rapid fall may reduce its capacity to defend the peso |
| **Soybean prices and rainfall** | Pressure on a major source of export dollars | Low prices or drought can reduce dollar inflows |
| **Search interest** | Google searches such as "comprar dólares" (buy dollars) and "corralito" (deposit freeze) | A proxy for public concern |
| **Global context** | VIX, US 10-year yield, emerging-market ETF | Separates local stress from changes in global risk appetite |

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

Galicia (`GGAL.BA` / `GGAL`, 10 shares per ADR) is the reference and YPF (`YPFD.BA` / `YPF`) the cross-check. Since YPF's 10-for-1 split of August 2026, one YPF ADS represents [10 shares instead of 1](https://www.riotimesonline.com/ypf-executes-10-for-1-stock-split-as-ceo-marin-aims-for-global-top-20/). Historical prices may or may not be split-adjusted by the data provider, so the YPF series is rescaled by the nearest power of ten against Galicia, using past and current quotes only. The cross-check therefore tests day-to-day agreement, not the order of magnitude.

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
- **Core experiment:** A (local market + global context) vs. B (A + CCL, FX gaps, central bank, search interest) vs. C (B + soybeans and rainfall). The B minus A difference in PR-AUC is reported with a 90% block-bootstrap interval.
- **Event metrics:** crashes detected, false alarms per year and warning lead time. An alert that starts after the fall begins does not count.
- **Robustness:** A vs. B is repeated on the USD-listed ARGT ETF, whose target does not depend on the CCL.

## Data Sources

| Data | Purpose | Source |
| --- | --- | --- |
| Merval index (S&P Merval, then MSCI Merval) | Target, converted to USD | [Rava history](https://www.rava.com/cotizaciones/historico/merval/) |
| Galicia (`GGAL.BA`, `GGAL`) | Implied CCL rate | [Buenos Aires](https://finance.yahoo.com/quote/GGAL.BA/) · [New York](https://finance.yahoo.com/quote/GGAL/) |
| YPF (`YPFD.BA`, `YPF`) | CCL cross-check | [Buenos Aires](https://finance.yahoo.com/quote/YPFD.BA/) · [New York](https://finance.yahoo.com/quote/YPF/) |
| Blue and official dollar | Parallel market gap | [Bluelytics API docs](https://bluelytics.com.ar/#!/api) · [Latest quotes](https://api.bluelytics.com.ar/v2/latest) |
| Blue dollar history | Backup source, daily since 2018 | [Rava](https://www.rava.com/cotizaciones/historico/dolar-blue) |
| Reserves and bank deposits (daily) | Reserve pressure and dollar-deposit outflows | [BCRA daily information](https://www.bcra.gob.ar/informacion-diaria-reservas-internacionales/) · [All series (TXT)](https://www.bcra.gob.ar/archivos/Pdfs/PublicacionesEstadisticas/din3_ser.txt) |
| BCRA API | Programmatic access to central bank series | [API catalog](https://www.bcra.gob.ar/en/central-bank-api-catalog/) · [v4.0 manual (PDF)](https://www.bcra.gob.ar/archivos/Catalogo/Content/files/pdf/principales-variables-v4.pdf) |
| Soybean futures (`ZS=F`) | Commodity export pressure | [Yahoo Finance](https://finance.yahoo.com/quote/ZS%3DF/) |
| Rainfall in the Pampas | Drought indicator | [NASA POWER](https://power.larc.nasa.gov/) |
| Search interest | Public concern indicator | [Google Trends (Argentina)](https://trends.google.com/trends/explore?geo=AR) |
| VIX, US 10-year yield, EM ETF (`^VIX`, `^TNX`, `EEM`) | Global risk context | [VIX](https://finance.yahoo.com/quote/%5EVIX/) · [US 10-year](https://finance.yahoo.com/quote/%5ETNX/) · [EEM](https://finance.yahoo.com/quote/EEM/) |

The pipeline also downloads the `ARGT` ETF for the robustness check. If Bluelytics is unavailable, it tries [ArgentinaDatos](https://api.argentinadatos.com/v1/cotizaciones/dolares/blue). Central bank data come from the v4.0 API: series 1 (international reserves) and series 108 (private non-financial sector deposits, in USD millions). The TXT file is listed for reference only.

**Merval source:** MSCI took over the index on 19 October 2026 with a new base of 100,000 points, and on 27 November 2026 Yahoo Finance returned a single quote for `^MERV`. The series is therefore read from Rava's monthly pages, from 2013 onward. Pages on the old scale are chained with the factor 28.489452 (2,848,945.20 old points = 100,000), which keeps daily returns unchanged apart from rounding. This reader depends on the page layout.

**Python access:** [`yfinance`](https://github.com/ranaroussi/yfinance) is used for Yahoo Finance and [`pytrends`](https://github.com/GeneralMills/pytrends) for Google Trends. `pytrends` has been archived since April 2025 and Google often limits automated requests; the model runs without these signals if they cannot be downloaded.

## Project Structure

```text
main.py         entry point: run this file
merval_alert/   config, data collection, features, models, pipeline
app/            Streamlit application
```

## Roadmap

- [x] Define the crash target
- [x] Build the data pipeline, CCL computation and features
- [x] Train and evaluate baseline and machine learning models
- [x] Build the Python web application
- [ ] Validate live data collection (including the Rava Merval history) and the selected BCRA series
- [ ] Analyse and document real-data results
- [ ] Confirm publication lags
- [ ] Validate the product offer with potential customers

## Limitations

- Major crashes are rare, which limits the statistical strength of any conclusion.
- Exchange rate regimes have changed over time, so past relationships may not hold.
- Some crashes are triggered by sudden events that leave little or no prior signal.
- Public data sources may be delayed, revised or become unavailable. Revised series are used as published today.
- Publication lags are assumptions.

## Disclaimer

This is a machine learning project developed around a startup scenario. Its outputs are for research and demonstration purposes only and **do not constitute investment advice**.
