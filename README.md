# NewsReasearchIntel AI - Equity Research News Tool

> Developed by **Om Prakash**, Data Science & AI Engineer

Source-grounded equity news research workspace. Built from the guide *"LLM Project: Building a News Research Tool Using Groq"*
(Phases 1-7) and extended with live market data, document Q&A, portfolio tracking, exports and logging.

## Technologies
Python 3.10+ · **Streamlit** (UI) · **LangChain** (LCEL) + **Groq** `ChatGroq` (LLM) · **NewsAPI** (articles) ·
Yahoo Finance via `yfinance` (prices, delayed) · `plotly` (charts) · `vaderSentiment` (news tone) · `scikit-learn` (passage retrieval) ·
`pypdf` (document upload) · `reportlab` / `openpyxl` (PDF / Excel export) · `python-dotenv`.

## Setup
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```
`requirements.txt` includes the six guide libraries (`langchain`, `langchain-core`, `langchain-groq`, `streamlit`, `newsapi-python`, `python-dotenv`) plus the extras above.

## API configuration
Edit `.env` (git-ignored; `.env.example` is the committed template):
```
GROQ_API_KEY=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
       # https://console.groq.com/keys
NEWS_API_KEY=490a2890d6b24680bf2484a0704493c7
         # https://newsapi.org/
GROQ_MODEL=llama-3.3-70b-versatile    # pick a model available to your Groq account (console.groq.com/docs/models)
```
Optional: `LLM_TEMPERATURE`, `NEWS_PAGE_SIZE`, `LOG_LEVEL`, `LOG_QUERIES=false`, `APP_PASSWORD` (adds a passcode login).
In the app open the sidebar **🔌 Connections** and press **Initialize Groq** (connects, lists the models your key can use and sends one tiny test request) or **Test NewsAPI**.

## Usage
```bash
python -m streamlit run app.py        # full app (opens on Research)
python -m streamlit run app_basic.py  # the guide's Task 4.2 app, verbatim
python -m pytest                      # unit tests + guide-compliance checklist
```
Enter a topic in **Research Query**, press **Get News**: you get a cited five-section summary ("News Summary") and
**View Retrieved Articles**. Try the guide's sample queries: *Artificial intelligence investments*, *Electric vehicle market*,
*Semiconductor industry*, *Reliance Industries*, *Global supply chain disruptions*. An empty query shows a validation warning; a query with
no results shows "No relevant news articles found."; failures show the guide's error message plus a specific reason.

## Workflow
User query → Streamlit input → NewsAPI retrieval → article metadata processing → LangChain prompt → Groq-hosted LLM → Streamlit summary and sources.
The guide-compatible interface lives in `langchain_config.py` (`groq`, `newsapi`, `get_news_articles`, `summarize_articles`,
`get_summary`, `template`, `prompt`, `llm_chain`); the app adds source IDs `[S1]`, streaming, tone scoring and citation checks.

## Screenshots
> Captured with **synthetic demo data** (stubbed news, prices and AI text) to show the layout. They are not real market data or real model output.

| Live Market | Research report |
|---|---|
| ![Live Market](docs/screenshots/01_live_market.png) | ![Research](docs/screenshots/02_research_report.png) |
| **Tone analysis** | **Export options** |
| ![Tone](docs/screenshots/03_tone.png) | ![Export](docs/screenshots/04_export.png) |
| **Ask AI** | **Markets** |
| ![Ask AI](docs/screenshots/05_ask_ai.png) | ![Markets](docs/screenshots/06_markets.png) |
| **Saved reports library** | |
| ![Library](docs/screenshots/07_library.png) | |


## Pages
| Page | What it does |
|---|---|
| 🔍 Research (home) | The guide's tool + date/sort/exact filters, streamed cited report, article cards with tone, companies mentioned, tone/publisher charts, exports |
| 💬 Ask AI | Chat over the retrieved articles (cited, invalid-citation check, optional fresh-news search, transcript export) |
| 📄 Documents | Upload PDF/TXT/MD (15 MB, 200 pages) and ask questions; answers cite `[D#]` with file and page. Text PDFs only (no OCR); files stay in memory |
| ⚖️ Compare | Two subjects: news volume, tone, price and an AI comparison |
| ⚡ Live Market | Index ticker, auto-refresh quotes, intraday charts, sparklines, price alerts |
| 📊 Charts | Candles, SMA/RSI, risk metrics, comparison, news markers |
| 💼 Portfolio | Holdings, live P/L, allocation (per-currency totals, never converted) |
| ⭐ Watchlist & Library | Saved tickers/topics, saved reports, one-click briefing |
| 📜 Activity Log | Timestamped, redacted event log with filters, stats and downloads |

## Exports, saving and logging
- **Export:** PDF, Excel, HTML, Markdown, CSV, JSON (Research); CSV/Excel for prices, quotes and portfolio; chat transcripts. Chart camera icon = 2x PNG.
- **Saved locally (git-ignored `data/`):** model/temperature settings, watchlist, portfolio, saved reports. There is no trained ML model to save (tone uses the fixed VADER lexicon).
- **Logs:** `logs/app.log`, `ISO timestamp | LEVEL | session-run id | event=… key=value`, rotating, keys redacted. `LOG_QUERIES=false` hides search text.
- **News cache:** repeat searches reuse results for 10 minutes to protect NewsAPI quota (toggle in settings).
- **Briefing:** Watchlist → "Generate briefing now", or schedule `python scripts/daily_briefing.py` (Windows Task Scheduler → Daily → Start a program: `python`, arguments `scripts\daily_briefing.py`, start in the project folder).
- **Retrieval check:** `python scripts/eval_retrieval.py` scores article search on a 12-question set.

## Limitations
- NewsAPI descriptions can be incomplete and freshness/history depend on your plan (free: ~1 month, 100 requests/day). Verify important claims against the original articles.
- Yahoo Finance prices are usually delayed up to ~15 min: near-real-time, not tick-by-tick. Alerts work only while the Live Market page is open.
- Tone is a general-purpose lexicon baseline (not finance-tuned); company detection uses a curated list and can miss or mis-match names.
- Reports and answers are generated by an LLM from the retrieved text only and can still be wrong. **Not investment advice.**
- Live Groq / NewsAPI / Yahoo calls could not be exercised in the build environment (network allowlist); unit tests and UI runs used stubs. Verify your model name and account limits on first run.

## Deployment (Task 6.4)
Remove local data (`data/`, `logs/`), install `requirements.txt` in a clean environment, and provide keys through your platform's secret manager
(e.g. Streamlit Community Cloud *Secrets*, which are exposed as environment variables) instead of a committed `.env`. Set `APP_PASSWORD` if the
app is reachable by others. Confirm your Groq and NewsAPI plans permit your intended deployment and usage (NewsAPI's free plan is for development).
**Never commit API keys.** Docker is not required.

## Layout
`app.py` (navigation, settings, login) · `app_basic.py` (guide app) · `langchain_config.py` · `config.py` · `pages/` ·
`src/ingestion` (NewsAPI + cache) · `src/analytics` (sentiment, market, live, portfolio, entities) · `src/rag` (retrieval, documents, citations) ·
`src/reporting` (exports, briefing) · `src/storage` · `src/services` · `src/ui` · `src/utils` (logger, health, auth, time) · `scripts/` · `tests/`
