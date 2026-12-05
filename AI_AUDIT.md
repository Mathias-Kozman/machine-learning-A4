# AI Audit: Flaws Caught in AI Outputs

Each entry documents a concrete flaw in an AI output (code, data advice or analysis), with:
- how we caught it;
- its root cause;
- the fix;
- how we verified the fix.

Required: at least 4 entries, at least 1 per student.

| # | Flaw | Caught by | Status |
|---|---|---|---|
| 1 | Unverified data source recommended (`^MERV` on Yahoo Finance) | _[name]_ | Fixed |
| 2 | Committed results not reproducible from current code | Enzo Ma | Fix in progress |
| 3 | Look-ahead in Google Trends normalization | _[name]_ | To check |
| 4 | Blue dollar feature based on rounded quotes | _[name]_ | Fixed |
| 5 | "comprar dólares" series is zero before 2019 | _[name]_ | Fixed |

---

## 1. Unverified data source: `^MERV` on Yahoo Finance
**Caught by:** _[name]_ · **AI output:** recommendation to download the Merval target from Yahoo Finance (`^MERV`).
- **Flaw:** the AI recommended the ticker without checking its history. After MSCI took over the index (19/10/2026, new base of 100,000 points), Yahoo returned a single quote for `^MERV` on 27/11/2026.
- **How we caught it:** the target series was nearly empty after download.
- **Root cause:** the AI stated that a data source was available without verifying it.
- **Fix:** the Merval is read from Rava's monthly history pages (`merval_alert/rava.py`). The old scale is chained with the factor 28.489452, which leaves daily returns unchanged.
- **Verification:** automatic checks in the pipeline:
  - daily correlation of 0.87 between the Merval and `GGAL.BA`;
  - gaps in the series flagged if longer than 20 days.

## 2. Committed results not reproducible from the current code
**Caught by:** Enzo Ma (audit run with Claude, see PROMPT_LOG entry 2)
- **Flaw:** the code clips central bank features to ±10% over 5 days and ±20% over 20 days. But the committed `data/processed/dataset.csv` contains values up to ±47%, so it was built before the clipping was added. Retraining the current code on the committed raw data selects a different model:

  | | Committed `report.json` and README | Re-run with current code |
  |---|---|---|
  | Selected model | Logistic regression, set A | Random forest, set B |
  | Latest probability | 28% | 19% |

- **Root cause:** after the code changed, the results files were not regenerated.
- **Fix:**
  - re-run the full pipeline;
  - regenerate `artifacts/` and `data/processed/`;
  - update the figures in the README and the report;
  - add a frozen-data mode so anyone can reproduce the exact metrics.
- **Verification:** _[after the fix: run twice from the frozen data and confirm identical `scores.csv`]_

## 3. Look-ahead in Google Trends normalization
**Caught by:** _[name, after checking it yourself]_
- **Flaw:** Google Trends scales each downloaded window from 0 to 100 relative to the peak inside that window. Our windows last about 5 years, so a 2014 value is partly scaled by search peaks up to 5 years later.
- **Mitigation already in place:** features are ratios to the series' own past average, and windows are stitched backwards onto the earliest window. Some look-ahead remains through rounding to integers and the +1 smoothing in the ratio.
- **Fix to test:** _[either download shorter windows, or re-run model B without the two Trends features and report the PR-AUC difference]_
- **Verification:** _[result of that test]_

## 4. Blue dollar feature based on rounded quotes
**Caught by:** _[name]_
- **Flaw:** the AI suggested using the Bluelytics blue-dollar gap as a feature. Bluelytics rounds quotes to the peso.
- **Fix:** `gap_blue` was removed from the model features (kept in the dashboard only). The official rate now comes from BCRA series 5 instead of Bluelytics.
- **Verification:** _[how you saw the rounding: plot, value counts, ...]_

## 5. "comprar dólares" is zero before 2019
**Caught by:** _[name]_
- **Flaw:** _[the suggested Google Trends term has zero values for most weeks before 2019, so the feature carries no information over most of the training period]_
- **Fix:** the term was removed from the model features; "corralito" is kept.
- **Verification:** _[share of zero weeks before and after 2019]_

---

## Template
**Caught by:** _[name]_
- **Flaw:**
- **How we caught it:**
- **Root cause:**
- **Fix:**
- **Verification:**
