# Prompt Log

This log records the high-stakes interactions in which we used an LLM (Claude) during the project. Each entry gives:
- the prompt we actually sent;
- the constraints it contained, or lacked;
- what the AI produced;
- how we checked it;
- what we would change in the prompt.

Required: 4 to 6 entries in total, at least 1 per student.

| # | Author | Decision at stake |
|---|---|---|
| 1 | Enzo Ma | Topic choice and dataset availability |
| 2 | Enzo Ma | Audit of the pipeline against the grading brief (leakage, reproducibility) |
| 3 | _[classmate]_ | _[e.g. CCL computation / data collection]_ |
| 4 | _[classmate]_ | _[e.g. target definition, validation split, metric choice]_ |

---

## Entry 1: Choosing the topic and checking the data exists
**Author:** Enzo Ma · **Date:** 20/11/2026 · **Tool:** Claude

### Iteration 1: bare prompt (as sent)
> "What I want you to do is help us advance easily in the project. [...] we wanted to go with some kind of idea related to casinos in Macau or Jockey races in Hong Kong. Question is: what is the problematic and do we have the dataset available online (it must be big enough too). Find us several subjects and problematic first."

**Constraints given:** project brief PDFs attached; finance-related; original; dataset must be public and large.
**Constraints missing:** a minimum number of rows or events; a requirement to verify every dataset claim against its source.

**Output:** five project ideas (parimutuel market efficiency, Harville pricing, odds movements, Macau casino stock volatility, problem-gambler detection), with a recommendation for horse racing.

**Verification:** the AI downloaded the public HKJC racing archive and counted its rows (about 274,000 runs).
- One size figure, for the Kaggle dataset, was given from memory and flagged as unverified.
- The Macau option was judged too small: monthly casino revenue gives only about 200–290 data points.

### Iteration 2: refined prompt (as sent)
> "We finally changed our mind, we want to predict the next market crash. However, in order to be more creative, we wanted to make it specific to a region and be creative with our features [...] the more creative we are, the harder it'll be to find them. Can you find a specific problematic to make sure it is creative and that we have the right data (for example: venezuela market crash depending on their trades and resources changes)."

**Constraints added:**
- one specific region;
- creative features;
- explicit trade-off between creativity and data availability.

**Output:** Argentina (Merval in USD) was recommended over Venezuela, Egypt and Taiwan, because Argentina has the most crash episodes and free daily data:
- blue-dollar gap;
- implied CCL exchange rate;
- central bank (BCRA) reserves and deposits;
- soybean prices and rainfall;
- Google Trends.

Proposed target: a fall of X% or more within 20 trading days. The output warned about two leakage risks:
- **overlapping labels**, which require purged walk-forward validation;
- **publication delays**, so each feature must be aligned on the day it was published.

**Verification and decision:**
- We kept Argentina.
- The claim that Yahoo had `^MERV` history was flagged by the AI as unchecked. It later proved wrong (see AI_AUDIT, entry 1).

**What we would add to the prompt next time:** "Only propose data sources you have verified to return at least 10 years of daily history; mark anything unverified."

---

## Entry 2: Auditing the finished pipeline against the grading brief
**Author:** Enzo Ma · **Date:** 05/12/2026 · **Tool:** Claude

### Prompt (as sent, with the brief and governance PDFs attached)
> "I want you to check that the project is complete (if not, tell me what I am missing). [...] here are the real instructions he gave us: [...]"

**Constraints given (schema):**
- the official rubric (Lab 5 brief and governance policy);
- the teacher's oral-defense instructions;
- the repository itself;
- an earlier request to run it and report how.

**Constraints missing:** we did not list the leakage checks we wanted. The AI chose them itself: scaler and imputer inside each fold, purge gap, threshold chosen on the development period, publication lags, and normalization of external series.

**Output:**
- **Missing deliverables:** governance files, English PDF report, `src/` layout, fully pinned dependencies.
- **Methodology gaps:** no deep learning model justified by a paper, no ensemble, no hyperparameter tuning, no EDA notebook.
- **Two findings:**
  - The committed results do not match the current code (see AI_AUDIT, entry 2).
  - Google Trends values are scaled 0–100 on about 5-year download windows, which leaks some future information (see AI_AUDIT, entry 3).

**Verification:** the AI re-ran the training on the committed raw data in a clean environment (pinned `requirements.txt`, Python 3.13). The results differed from the committed `report.json`. We traced the cause to the central bank clipping added after the last run.

**What we would add to the prompt next time:** an explicit leakage checklist for the AI to tick, and "re-run the pipeline and diff the metrics against the committed artifacts".

---

## Entry 3: _[title]_
**Author:** _[name]_ · **Date:** _[date]_ · **Tool:** _[ChatGPT / Claude / Copilot]_

### Prompt (as sent, copied word for word)
> _[paste the real prompt]_

**Constraints given:** _[schema, data types, assumptions, leakage boundaries]_
**Constraints missing:** _[what the prompt did not specify]_
**Output:** _[what the AI produced]_
**Verification:** _[how you checked it: test, plot, rerun, documentation]_
**What we would add to the prompt next time:** _[...]_

---

## Entry 4: _[title]_
_(same template)_
