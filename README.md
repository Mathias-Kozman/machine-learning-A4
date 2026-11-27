# Argentina Market Stress Early-Warning System

> Can capital flight out of the Argentine peso warn of a stock market crash within the next month?

**Project status:** in development. This README describes the objective and planned design; no performance results are reported yet.

## Table of Contents

- [Overview](#overview)
- [Economic Rationale](#economic-rationale)
- [Signals](#signals)
- [How It Works](#how-it-works)
- [Evaluation Principles](#evaluation-principles)
- [Data Sources](#data-sources)
- [Roadmap](#roadmap)
- [Limitations](#limitations)
- [Disclaimer](#disclaimer)

## Overview

This project aims to build an early-warning system for crashes in the Argentine stock market (Merval index, measured in US dollars).

Each trading day, the model will read currency, banking, commodity, public-interest and global market indicators, then estimate the **probability of a crash within the next 20 trading days**. For example: *"Crash risk in the next 20 days: 70%"* (illustrative output).

The warnings will then be compared with the crashes that actually occurred. Results will be presented in a Python web application.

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

Galicia (`GGAL.BA` / `GGAL`) provides the first estimate and YPF (`YPFD.BA` / `YPF`) a cross-check. ADR ratios and their history must be verified before use.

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

## Evaluation Principles

The following principles are intended to keep the evaluation credible:

- **Define the target first:** fix what counts as a "crash" (drawdown threshold over 20 trading days) before reviewing model results.
- **No look-ahead bias:** each prediction uses only information available on that date, including publication delays. This also applies to the scaling of Google Trends data.
- **Time-based validation:** use walk-forward testing, with a gap of at least 20 trading days between training and test periods.
- **Meaningful benchmarks:** compare models with and without currency stress signals, alongside simple baselines.
- **Decision-oriented metrics:** report precision-recall performance, probability calibration, crashes detected, false alarms and warning lead time.
- **Circularity check:** the CCL rate affects both the features and the USD-denominated target. Test robustness with an alternative market measure.
- **Same-day moves are not forecasts:** a warning counts only if it was active before the crash began.

## Data Sources

| Data | Purpose | Source |
| --- | --- | --- |
| Merval index (`^MERV`) | Target, converted to USD | [Yahoo Finance](https://finance.yahoo.com/quote/%5EMERV/) |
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

**Python access:** [`yfinance`](https://github.com/ranaroussi/yfinance) is planned for Yahoo Finance data. [`pytrends`](https://github.com/GeneralMills/pytrends) can be tried for Google Trends, but it has been archived since April 2025. Save extracted data locally and keep manual CSV export as a fallback.

## Roadmap

- [ ] Define the crash target and success criteria
- [ ] Build the data collection and cleaning pipeline
- [ ] Compute the implied CCL rate and the USD-denominated Merval
- [ ] Engineer features and explore past crash episodes
- [ ] Train and evaluate baseline and machine learning models
- [ ] Build the Python web application
- [ ] Document results, limitations and setup instructions

## Limitations

- Major crashes are rare, which limits the statistical strength of any conclusion.
- Exchange rate regimes have changed over time, so past relationships may not hold.
- Some crashes are triggered by sudden events that leave little or no prior signal.
- Public data sources may be delayed, revised or become unavailable.

## Disclaimer

This is a machine learning project developed around a startup scenario. Its outputs are for research and demonstration purposes only and **do not constitute investment advice**.
