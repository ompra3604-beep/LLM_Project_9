import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from langchain_config import stream_compare
from src.analytics import market as mk
from src.ingestion.news_service import NewsError
from src.rag import citations
from src.services.pipeline import fetch_articles
from src.ui.theme import PLOT_CFG, article_card, hero, style_fig
from src.utils.logger import get_logger, log_event, timed

log = get_logger()
ss, cfg = st.session_state, st.session_state["cfg"]
hero("⚖️ Compare", "Two companies or topics side by side · news volume, tone, price and an AI comparison")


def ctx(prefix, arts):
    return "\n\n".join(f"[{prefix}{i}] {a['title']} | {a['source']} | {a['published_at']}\n{a['description']}"
                       for i, a in enumerate(arts, 1))


def stats(arts):
    n = len(arts)
    tones = [a["tone"] for a in arts]
    sc = [a["tone_score"] for a in arts]
    return dict(n=n, publishers=len({a["source"] for a in arts}), avg=sum(sc) / n if n else None,
                pos=tones.count("Positive") / n * 100 if n else 0, neg=tones.count("Negative") / n * 100 if n else 0)


with st.form("cmp", border=False):
    c = st.columns([2, 1.2, 2, 1.2, 1], vertical_alignment="bottom")
    a_name = c[0].text_input("Subject A", value="Reliance Industries")
    a_tk = c[1].text_input("Ticker A (optional)", value="RELIANCE.NS").strip().upper()
    b_name = c[2].text_input("Subject B", value="Tata Consultancy Services")
    b_tk = c[3].text_input("Ticker B (optional)", value="TCS.NS").strip().upper()
    go_btn = c[4].form_submit_button("⚖️ Compare", type="primary", width="stretch")

if go_btn:
    a_name, b_name = a_name.strip(), b_name.strip()
    if not a_name or not b_name or a_name.lower() == b_name.lower():
        st.warning("Enter two different subjects.")
    else:
        try:
            with st.status("Comparing…", expanded=True) as status:
                st.write("📰 Fetching news for both…")
                arts_a, arts_b = fetch_articles(a_name, cfg), fetch_articles(b_name, cfg)
                if not arts_a or not arts_b:
                    status.update(label="Not enough news", state="error")
                    st.info(f"No articles for {'A' if not arts_a else 'B'}. Try a broader name.")
                    st.stop()
                st.write("🧠 Writing comparison…")
                ph, text = st.empty(), ""
                with timed(log, "compare", model=cfg["model"], a=len(arts_a), b=len(arts_b)):
                    for ch in stream_compare(a_name, b_name, ctx("A", arts_a), ctx("B", arts_b), cfg["model"], cfg["temperature"]):
                        text += ch
                        ph.markdown(text + "▌")
                ph.empty()
                ss["compare"] = dict(a=a_name, b=b_name, ta=a_tk, tb=b_tk, arts_a=arts_a, arts_b=arts_b, text=text)
                status.update(label="Done", state="complete", expanded=False)
        except NewsError as e:
            st.error(str(e))
        except Exception as e:
            log_event(log, "compare", "warning", status="error", err=type(e).__name__)
            st.error(f"Comparison failed ({type(e).__name__}). Check GROQ_API_KEY, model name and quota.")

r = ss.get("compare")
if not r:
    st.info("Enter two subjects (and optional tickers for price comparison), then press **Compare**.")
    st.stop()

sa, sb = stats(r["arts_a"]), stats(r["arts_b"])
m = st.columns(4)
for col, label, key, fmt in ((m[0], "Articles", "n", "{:.0f}"), (m[1], "Publishers", "publishers", "{:.0f}"),
                              (m[2], "Avg tone", "avg", "{:+.2f}"), (m[3], "Positive share", "pos", "{:.0f}%")):
    va, vb = sa[key], sb[key]
    col.metric(f"{label}: {r['a'][:14]}", fmt.format(va) if va is not None else "n/a")
    col.metric(f"{label}: {r['b'][:14]}", fmt.format(vb) if vb is not None else "n/a")

t_ai, t_tone, t_price, t_news = st.tabs(["🧠 AI comparison", "🎭 Tone", "📈 Price", "📰 Articles"])
with t_ai:
    st.markdown(r["text"])
    ca, ba, wa = citations.check(r["text"], set(range(1, len(r["arts_a"]) + 1)), "A")
    cb, bb, wb = citations.check(r["text"], set(range(1, len(r["arts_b"]) + 1)), "B")
    if ba or bb:
        st.warning("Invalid citation(s): " + ", ".join([f"A{x}" for x in ba] + [f"B{x}" for x in bb]))
    st.download_button("⬇️ Comparison (Markdown)", f"# {r['a']} vs {r['b']}\n\n{r['text']}\n\n_Not investment advice._\n",
                       "comparison.md", "text/markdown")
    st.markdown('<div class="disclaimer">Based only on the retrieved articles. Interpretation, not investment advice.</div>',
                unsafe_allow_html=True)
with t_tone:
    f = go.Figure()
    for nm, s, col in ((r["a"], sa, "#6C63FF"), (r["b"], sb, "#06B6D4")):
        arts = r["arts_a"] if nm == r["a"] else r["arts_b"]
        f.add_trace(go.Bar(name=nm, x=["Positive", "Neutral", "Negative"],
                           y=[sum(1 for a in arts if a["tone"] == t) for t in ("Positive", "Neutral", "Negative")], marker_color=col))
    f.update_layout(barmode="group", title="Tone distribution")
    st.plotly_chart(style_fig(f, 340), width="stretch", config=PLOT_CFG)
    st.caption("General-purpose lexicon baseline, not finance-tuned; describes wording, not outlook.")
with t_price:
    tks = [t for t in (r["ta"], r["tb"]) if t]
    if len(tks) < 2:
        st.info("Enter both tickers to compare prices.")
    else:
        per = st.selectbox("Period", ["1mo", "3mo", "6mo", "1y", "2y"], index=2)
        closes, rows = {}, []
        for t in tks:
            try:
                d = mk.fetch_prices(t, per)
                closes[t] = d["Close"]
                mt = mk.metrics(d)
                rows.append({"Ticker": t, "Return": mt["total_return"], "Volatility": mt["ann_vol"], "Max drawdown": mt["max_drawdown"]})
            except Exception as e:
                log_event(log, "market_data", "warning", status="error", symbol=t, err=type(e).__name__)
                st.warning(f"{t}: {e if isinstance(e, ValueError) else 'price data unavailable'}")
        if len(closes) == 2:
            n = mk.normalize(closes)
            fig = go.Figure([go.Scatter(x=n.index, y=n[t], name=t) for t in n.columns])
            fig.update_layout(title="Rebased to 100")
            st.plotly_chart(style_fig(fig, 380), width="stretch", config=PLOT_CFG)
            st.dataframe(pd.DataFrame(rows).style.format({"Return": "{:+.1%}", "Volatility": "{:.1%}", "Max drawdown": "{:+.1%}"}, na_rep="n/a"),
                         hide_index=True, width="stretch")
with t_news:
    c1, c2 = st.columns(2)
    for col, nm, arts in ((c1, r["a"], r["arts_a"]), (c2, r["b"], r["arts_b"])):
        col.markdown(f"**{nm}**")
        for i, a in enumerate(arts[:8], 1):
            col.markdown(article_card(i, a), unsafe_allow_html=True)
