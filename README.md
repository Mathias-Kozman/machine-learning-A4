# machine-learning-A4
Here's the idea in plain terms:

The story behind it. In Argentina, people don't trust their own currency, the peso. It has lost value again and again because of high inflation and repeated crises. So whenever Argentines get nervous, they do the same thing: they rush to swap their pesos for US dollars, the "safe" money.

Capital flight is that rush. Money "flies away" from the peso and from Argentina: people buy dollars, pull their dollar savings out of the banks, or move money abroad. It's like passengers rushing for the lifeboats; the more people run, the more obvious it is that something is wrong.

Currency stress is what that rush does to the peso. So many people sell pesos for dollars that the peso weakens fast, and the government struggles to hold it up.

Why this predicts a stock crash. Panic about the peso usually comes before, or together with, panic in the stock market. When investors fear a devaluation, a default or a bad election result, they dump their Argentine shares too. In August 2019 the peso and the stock market collapsed on the same day. Your project asks whether you can see the panic building in the currency data a few days or weeks before the stock market crashes.

What each "signal" means, simply:

The blue dollar gap. Argentina often caps how many dollars people can buy at the official rate, so a black-market dollar (the "blue dollar") appears. If the official rate says 1 dollar = 1,000 pesos but on the street it's 1,500, that 50% gap is a fear thermometer. The wider the gap, the more people are desperate for dollars.
Your own "real" exchange rate (CCL). Some Argentine companies trade both in Buenos Aires (in pesos) and in New York (in dollars). Dividing one price by the other tells you how many pesos the market really pays for one dollar, whatever the official rate claims. You compute it yourselves from stock prices, which is the creative touch.
Dollars leaving the banks. If people withdraw their dollar savings, they fear the banks will freeze accounts, as happened in 2001. This is a bank-run warning.
Central bank reserves. The central bank holds a pile of dollars to defend the peso. If that pile shrinks quickly, it is running out of ammunition, and markets know a collapse may follow.
Soybean prices and drought. Soy is how Argentina earns most of its dollars from the rest of the world. A drought or low soy prices means fewer dollars coming in, which means more stress.
Google searches like "comprar dólares" ("buy dollars") are a direct measure of public panic.

In one sentence: By watching how much Argentines are rushing into dollars, can we warn that the stock market will crash within the next month?

The model sees these signals each day and outputs something like "crash risk in the next 20 days: 70%". You then check whether those warnings actually came before the real crashes.

| Data | What it's for | Link |
|---|---|---|
| Merval index (target) | Argentine stock index, converted to USD | https://finance.yahoo.com/quote/%5EMERV/ |
| Galicia bank, Buenos Aires vs New York | Compute the implied "CCL" dollar rate | https://finance.yahoo.com/quote/GGAL.BA/ · https://finance.yahoo.com/quote/GGAL/ |
| YPF, Buenos Aires vs New York | Second CCL pair, to cross-check | https://finance.yahoo.com/quote/YPFD.BA/ · https://finance.yahoo.com/quote/YPF/ |
| Blue dollar vs official dollar | Parallel-market gap ("brecha") | API docs: https://bluelytics.com.ar/#!/api · Latest quotes: https://api.bluelytics.com.ar/v2/latest |
| Blue dollar history (backup source) | Daily history since 2018 | https://www.rava.com/cotizaciones/historico/dolar-blue |
| Central bank reserves and bank deposits (daily) | Reserves and dollar-deposit outflows | Page: https://www.bcra.gob.ar/informacion-diaria-reservas-internacionales/ · All series (TXT): https://www.bcra.gob.ar/archivos/Pdfs/PublicacionesEstadisticas/din3_ser.txt |
| Central bank API | Programmatic access to the same series | Catalog: https://www.bcra.gob.ar/en/central-bank-api-catalog/ · Docs (PDF): https://www.bcra.gob.ar/archivos/Catalogo/Content/files/pdf/principales-variables-v3.pdf |
| Soybean futures | Argentina's main source of dollars | https://finance.yahoo.com/quote/ZS%3DF/ |
| Rainfall in the Pampas | Drought indicator | https://power.larc.nasa.gov/ |
| Google Trends ("comprar dólares", "corralito") | Public panic indicator | https://trends.google.com/trends/explore?geo=AR |
| Global context: VIX, US 10-year rate, emerging-market ETF | Global risk appetite | https://finance.yahoo.com/quote/%5EVIX/ · https://finance.yahoo.com/quote/%5ETNX/ · https://finance.yahoo.com/quote/EEM/ |

Python access: `yfinance` for the Yahoo tickers (`^MERV`, `GGAL.BA`, `GGAL`, `YPFD.BA`, `YPF`, `ZS=F`, `^VIX`, `^TNX`, `EEM`) and `pytrends` for Google Trends.
