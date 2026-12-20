# EquityIntel AI - multi-page research workspace. Run: streamlit run app.py
import sys
from datetime import date, timedelta
from pathlib import Path

import streamlit as st

# Make `config` and `src` importable on any host (Streamlit Cloud, Docker, IDEs), and fail with a
# readable message if part of the project was not uploaded to the repository.
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
_REQUIRED = ["config.py", "langchain_config.py", "src/__init__.py", "src/analytics/__init__.py",
             "src/analytics/live.py", "src/utils/logger.py", "pages/research.py", "requirements.txt"]
_absent = [f for f in _REQUIRED if not (ROOT / f).exists()]
if _absent:
    st.error("**Deployment problem:** these project files are missing from the repository: "
             + ", ".join(f"`{f}`" for f in _absent)
             + ". Upload the **whole project folder** (including `src/`, `pages/` and `.streamlit/`) "
               "to GitHub, then reboot the app.")
    st.stop()

from config import DEVELOPER_NAME, DEVELOPER_TITLE, get_settings
from uuid import uuid4

from src.analytics import live
from src.storage import settings as store
from src.utils import health
from src.ui.theme import credit_footer, inject_css, ticker_strip
from src.utils.logger import get_logger, log_event, set_context

st.set_page_config(page_title="EquityIntel AI", page_icon="📈", layout="wide")
inject_css()

settings = get_settings()
if settings.missing():
    st.error("Missing configuration in `.env`: " + ", ".join(settings.missing()))
    st.stop()

from src.utils import auth

if not auth.require_login():
    st.stop()

ss = st.session_state
log = get_logger()
if "sid" not in ss:
    ss["sid"], ss["run_no"] = uuid4().hex[:8], 0
    set_context(f"{ss['sid']}-0")
    log_event(log, "session_start")
ss["run_no"] += 1
set_context(f"{ss['sid']}-{ss['run_no']}")  # every rerun/user action gets its own id
ss.setdefault("history", [])
ss.setdefault("current", None)

# ------------------------------------------------ shared sidebar settings
with st.sidebar:
    pg = st.navigation(
        {
            "Markets": [
                st.Page("pages/live.py", title="Live Market", icon="⚡"),
                st.Page("pages/markets.py", title="Charts", icon="📊"),
                st.Page("pages/portfolio.py", title="Portfolio", icon="💼"),
                st.Page("pages/watchlist.py", title="Watchlist", icon="⭐"),
            ],
            "Research": [
                st.Page("pages/research.py", title="Research", icon="🔍", default=True),
                st.Page("pages/ask.py", title="Ask AI", icon="💬"),
                st.Page("pages/documents.py", title="Documents", icon="📄"),
                st.Page("pages/compare.py", title="Compare", icon="⚖️"),
            ],
            "System": [st.Page("pages/logs.py", title="Activity Log", icon="📜")],
        }
    )
    with st.expander("🔌 Connections", expanded=False):
        st.caption(f"Groq model: `{settings.groq_model}` · keys are read from `.env`")
        if st.button("Initialize Groq", type="primary", width="stretch",
                     help="Connect with your key, list available models and send one tiny test request."):
            with st.spinner("Connecting to Groq…"):
                res = health.check_groq(ss.get("groq_pick"))
            ss["groq_status"] = res
            if res["models"]:
                ss["groq_models"] = res["models"]
            log_event(log, "groq_init", "info" if res["ok"] else "warning", status="ok" if res["ok"] else "error",
                      models=len(res["models"]), ms=res["ms"])
        if st.button("Test NewsAPI", width="stretch", help="Sends one minimal request (uses 1 of your daily requests)."):
            with st.spinner("Contacting NewsAPI…"):
                ss["news_status"] = health.check_news()
            log_event(log, "news_init", "info" if ss["news_status"]["ok"] else "warning",
                      status="ok" if ss["news_status"]["ok"] else "error")
        for key, label in (("groq_status", "Groq"), ("news_status", "NewsAPI")):
            if r_ := ss.get(key):
                (st.success if r_["ok"] else st.error)(f"**{label}:** {r_['message']}")
        if ss.get("groq_models"):
            st.caption(f"{len(ss['groq_models'])} chat models available to your key.")

    with st.expander("⚙️ Research settings", expanded=False):
        models = list(dict.fromkeys([settings.groq_model, *(ss.get("groq_models") or health.DEFAULT_MODELS)]))
        saved = store.load()  # remembered from the last session
        SORTS = ["Newest", "Relevance", "Popularity"]
        model = st.selectbox("Model", models, index=models.index(saved["model"]) if saved.get("model") in models else 0,
                             help="Press Initialize Groq (Connections) to load the models your key can use. Remembered between sessions.", key="groq_pick")
        temperature = st.slider("Temperature", 0.0, 1.0, min(1.0, saved.get("temperature", settings.temperature)), 0.1,
                                help="Lower = more factual.")
        n_articles = st.slider("Articles to analyse", 3, 30, min(30, max(3, saved.get("n_articles", settings.page_size))))
        sort_label = st.radio("Sort by", SORTS, horizontal=True,
                              index=SORTS.index(saved["sort_label"]) if saved.get("sort_label") in SORTS else 0)
        use_dates = st.toggle("Limit date range")
        dates = None
        if use_dates:
            t = date.today()
            dates = st.date_input("Date range", (t - timedelta(days=7), t), max_value=t,
                                  help="Free NewsAPI plans only cover about a month.")
        exact = st.toggle("Exact phrase match", value=saved.get("exact", False), help="Wraps the query in quotes.")
        use_cache = st.toggle("Reuse recent news (10 min)", value=saved.get("use_cache", True),
                              help="Repeat searches reuse results instead of spending NewsAPI quota.")
        now = dict(model=model, temperature=temperature, n_articles=n_articles, sort_label=sort_label, exact=exact,
                   use_cache=use_cache)
        if now != {k: saved.get(k) for k in now}:
            try:
                store.save({**saved, **now})
                st.caption("💾 Settings saved")
            except OSError:
                pass
    ss["cfg"] = dict(
        model=model, temperature=temperature, n_articles=n_articles, dates=dates, exact=exact, use_cache=use_cache,
        sort_by={"Newest": "publishedAt", "Relevance": "relevancy", "Popularity": "popularity"}[sort_label],
    )

    if st.button("❓ Quick tour", width="stretch"):
        ss["show_tour"] = True
    st.markdown("**🕘 History**")
    if ss["history"]:
        for i, h in enumerate(reversed(ss["history"][-8:])):
            if st.button(f"{h['query'][:26]} · {h['ts']}", key=f"h{i}", width="stretch"):
                ss["current"] = h
        if st.button("Clear history", width="stretch"):
            ss["history"], ss["current"] = [], None
            st.rerun()
    else:
        st.caption("Your searches appear here.")
    st.divider()
    st.caption(f"Developed by **{DEVELOPER_NAME}**  \n{DEVELOPER_TITLE}")

@st.dialog("Welcome to EquityIntel AI 👋", width="large")
def tour():
    st.markdown("""
**What you can do here**
- ⚡ **Live Market** · auto-refreshing quotes, indices, intraday charts and price alerts
- 🔍 **Research** · news search → cited report, tone analysis, companies mentioned, exports (PDF/Excel/HTML)
- 💬 **Ask AI** · ask follow-up questions about the articles; answers cite sources `[S1]`
- 📄 **Documents** · upload a PDF (annual report, filing) and ask questions with page citations
- ⚖️ **Compare** · two companies side by side · 💼 **Portfolio** · live profit/loss
- ⭐ **Watchlist** · saved tickers, saved reports and a one-click briefing

**Good to know**
- Prices come from Yahoo Finance and can be **delayed up to ~15 minutes**.
- Tone scores describe wording only. Nothing here is investment advice.
- Hover any chart and click the 📷 icon to save it as a PNG. The **Activity Log** shows what the app did.
""")
    if st.button("Got it, let's go", type="primary", width="stretch"):
        try:
            store.save({**store.load(), "tour_done": True})
        except OSError:
            pass
        ss["show_tour"] = False
        st.rerun()


if ss.pop("show_tour", False) or (not store.load().get("tour_done") and not ss.get("tour_seen")):
    ss["tour_seen"] = True
    tour()


@st.cache_data(ttl=60, show_spinner=False)
def strip_quotes():
    return live.get_quotes(list(live.INDICES.values()))


try:  # scrolling market strip on every page; hidden if data is unavailable
    _q = strip_quotes()
    _html = ticker_strip([(n, _q.get(s)) for n, s in live.INDICES.items()])
    if _html:
        st.markdown(_html, unsafe_allow_html=True)
except Exception:
    pass

credit_footer(DEVELOPER_NAME, DEVELOPER_TITLE)
log_event(log, "page_view", "debug", page=pg.title)
pg.run()
