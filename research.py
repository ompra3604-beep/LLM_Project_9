import re
from collections import Counter
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from src.analytics import entities
from src.reporting import export
from src.storage import reports
from src.utils import health
from src.utils.logger import get_logger, log_event, q_repr, set_context
from src.utils.timefmt import local_str
from src.ingestion.news_service import NewsError, summarize_articles
from src.services.pipeline import fetch_articles, new_record, run_report, save_record
from src.ui.theme import ACCENT, article_card, hero, style_fig, PLOT_CFG

GUIDE_ERROR = ("Unable to complete the request. Check API keys, model availability, API limits, "
               "and your internet connection.")
log = get_logger()
ss, cfg = st.session_state, st.session_state["cfg"]
hero("🔍 Equity Research News Tool", "Retrieve and summarize recent news using Groq · every claim cites a source")

EXAMPLES = ["Artificial intelligence investments", "Electric vehicle market", "Semiconductor industry",
            "Reliance Industries", "Global supply chain disruptions"]
if "prefill_query" in ss:
    ss["query_box"] = ss.pop("prefill_query")
    ss["autorun"] = True

st.write("**Try an example:**")
for c, ex in zip(st.columns(len(EXAMPLES)), EXAMPLES):
    if c.button(ex, width="stretch", key=f"ex_{ex}"):
        ss["query_box"] = ex

with st.form("search", border=False):
    c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
    query = c1.text_input("Research Query", key="query_box",
                          placeholder="Enter a company, industry, or market topic")
    go = c2.form_submit_button("Get News", type="primary", width="stretch")
go = go or ss.pop("autorun", False)

if go:
    q = query.strip()
    if not q:
        st.warning("Please enter a research query.")
    else:
        try:
            with st.status("Researching…", expanded=True) as status:
                st.write("📰 Retrieving news articles...")
                articles = fetch_articles(q, cfg)
                if not articles:
                    status.update(label="No articles found", state="error")
                    ss["current"] = None
                    st.warning("No relevant news articles found.")
                    st.caption("Try a broader query or another date range.")
                else:
                    st.write(f"✅ {len(articles)} usable articles · 🧠 Generating news summary... (`{cfg['model']}`)")
                    rec = new_record(q, articles, cfg["model"])
                    run_report(rec, cfg, st.empty())
                    save_record(rec)
                    status.update(label=f"Done in {rec['secs']}s", state="complete", expanded=False)
                    st.rerun()
        except NewsError as e:
            st.error(GUIDE_ERROR + f" Details: {e}")
        except Exception as e:
            log_event(log, "research_failed", "warning", err=type(e).__name__)
            st.error(GUIDE_ERROR + f" Details: {health.classify(e)}")

cur = ss["current"]
if not cur:
    st.info("Pick an example or enter a topic above, then press **Research**. "
            "Afterwards, use **Ask AI** to question the articles, or **Markets** for price charts.")
    st.stop()

arts = cur["articles"]
df = pd.DataFrame(arts)
df["published"] = pd.to_datetime(df["published_at"], errors="coerce", utc=True)
span = df["published"].dropna()
avg_tone = df["tone_score"].mean()

m = st.columns(4)
m[0].metric("Articles", len(arts))
m[1].metric("Publishers", df["source"].nunique())
m[2].metric("Avg news tone", f"{avg_tone:+.2f}", help="VADER baseline, range -1 to +1. Not a trading signal.")
m[3].metric("Coverage span", f"{(span.max() - span.min()).days + 1} days" if len(span) else "n/a")

cos = entities.detect(arts)
if cos:
    st.caption("🏷️ Possible companies mentioned (curated list, verify symbols) · click to open the chart")
    for col, co in zip(st.columns(min(len(cos), 6)), cos[:6]):
        if col.button(f"{co['name']} · {co['symbol']} ({co['articles']})", key=f"co_{co['symbol']}", width="stretch"):
            ss["m_ticker"] = co["symbol"]
            st.switch_page("pages/markets.py")

t_rep, t_news, t_tone, t_ins, t_exp = st.tabs(["📝 Report", "📰 Articles", "🎭 Tone", "📊 Insights", "⬇️ Export"])

with t_rep:
    st.caption(f"Query: **{cur['query']}** · model `{cur['model']}` · articles retrieved "
               f"{local_str(cur.get('fetched_at'))}" + (f" · report generated {local_str(cur.get('report_at'))}" if cur.get("report_at") else ""))
    if cur["report"]:
        st.write("### News Summary")
        st.markdown(cur["report"])
        with st.expander("View Retrieved Articles"):
            st.text(summarize_articles(arts))
    else:
        st.info("No report generated yet for this search.")
        if st.button("🧠 Generate report", type="primary"):
            run_report(cur, cfg, st.empty())
            st.rerun()
    b1, b2 = st.columns(2)
    if b1.button("💬 Ask follow-up questions", type="primary", width="stretch"):
        st.switch_page("pages/ask.py")
    if b2.button("📊 See price chart (enter ticker)", width="stretch"):
        st.switch_page("pages/markets.py")
    st.markdown('<div class="disclaimer">Generated from retrieved articles only. Implications are '
                'interpretation, not investment advice. Verify before acting.</div>', unsafe_allow_html=True)

with t_news:
    f1, f2, f3 = st.columns(3)
    needle = f1.text_input("Filter within results", placeholder="keyword in title/description")
    pick = f2.multiselect("Publishers", sorted(df["source"].unique()))
    tones = f3.multiselect("Tone", ["Positive", "Neutral", "Negative"])
    shown = [(i, a) for i, a in enumerate(arts, 1)
             if (not needle or needle.lower() in (a["title"] + a["description"]).lower())
             and (not pick or a["source"] in pick) and (not tones or a["tone"] in tones)]
    st.caption(f"Showing {len(shown)} of {len(arts)}")
    for i, a in shown:
        st.markdown(article_card(i, a), unsafe_allow_html=True)

with t_tone:
    st.caption("News tone from a general-purpose VADER baseline (not finance-tuned). "
               "It describes wording, not whether to buy or sell.")
    c1, c2 = st.columns(2)
    cnt = df["tone"].value_counts().reindex(["Positive", "Neutral", "Negative"], fill_value=0).reset_index()
    cnt.columns = ["Tone", "Articles"]
    f = px.bar(cnt, x="Tone", y="Articles", color="Tone", title="Tone distribution",
               color_discrete_map={"Positive": "#16a34a", "Neutral": "#9ca3af", "Negative": "#dc2626"})
    f.update_layout(showlegend=False, height=340, margin=dict(l=0, r=0, t=40, b=0))
    c1.plotly_chart(style_fig(f, 340), width="stretch", config=PLOT_CFG)
    daily = df.dropna(subset=["published"]).assign(day=lambda d: d["published"].dt.date) \
              .groupby("day")["tone_score"].mean().reset_index()
    if len(daily) > 1:
        f2_ = px.line(daily, x="day", y="tone_score", markers=True, title="Average tone by day")
        f2_.add_hline(y=0, line_dash="dot")
        f2_.update_layout(height=340, margin=dict(l=0, r=0, t=40, b=0), yaxis_title="tone", xaxis_title=None)
        c2.plotly_chart(style_fig(f2_, 340), width="stretch", config=PLOT_CFG)
    else:
        c2.info("Need at least two days of coverage for a trend.")
    if (df["tone"] == "Positive").any() and (df["tone"] == "Negative").any():
        st.warning("Mixed tone: both positive and negative articles. Read the articles, not just the average.")
    st.dataframe(df[["title", "source", "tone", "tone_score"]].sort_values("tone_score"),
                 hide_index=True, width="stretch")

with t_ins:
    i1, i2 = st.columns(2)
    counts = Counter(df["source"]).most_common(10)
    fig = px.bar(pd.DataFrame(counts, columns=["Publisher", "Articles"]), x="Articles", y="Publisher",
                 orientation="h", title="Publisher distribution", color_discrete_sequence=[ACCENT])
    fig.update_layout(yaxis=dict(autorange="reversed"), height=360, margin=dict(l=0, r=0, t=40, b=0))
    i1.plotly_chart(style_fig(fig, 360), width="stretch", config=PLOT_CFG)
    vol = df.dropna(subset=["published"]).assign(day=lambda d: d["published"].dt.date) \
            .groupby("day").size().reset_index(name="Articles")
    if len(vol):
        fig2 = px.bar(vol, x="day", y="Articles", title="News volume by day", color_discrete_sequence=["#06B6D4"])
        fig2.update_layout(height=360, margin=dict(l=0, r=0, t=40, b=0), xaxis_title=None)
        i2.plotly_chart(style_fig(fig2, 360), width="stretch", config=PLOT_CFG)
    top = counts[0] if counts else None
    if top and len(df) >= 5 and top[1] / len(df) > 0.4:
        st.warning(f"Publisher concentration: {top[0]} supplies {top[1]}/{len(df)} articles. Coverage may be biased.")

with t_exp:
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", cur["query"])[:30].strip("_") or "report"
    md = (f"# Research report: {cur['query']}\n\nGenerated {datetime.now():%Y-%m-%d %H:%M} · model {cur['model']}\n\n"
          f"{cur['report'] or '_No report generated._'}\n\n---\n## Retrieved sources\n\n"
          + summarize_articles(arts) + "\n\n_Not investment advice._\n")
    def _log_dl(fmt):
        set_context(f"{ss['sid']}-{ss['run_no']}")  # callbacks run before the script re-sets the context
        log_event(log, "export_download", fmt=fmt, query=q_repr(cur["query"]))

    st.markdown("**Download the research**")
    g = st.columns(3)
    try:
        g[0].download_button("📄 PDF report", export.to_pdf(cur), f"{safe}.pdf", "application/pdf", width="stretch",
                             on_click=_log_dl, args=("pdf",))
        g[1].download_button("📊 Excel workbook", export.to_xlsx(cur), f"{safe}.xlsx",
                             "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch",
                             on_click=_log_dl, args=("xlsx",))
    except Exception as e:  # keep other exports usable if one fails
        st.error(f"PDF/Excel export failed ({type(e).__name__}).")
    g[2].download_button("🌐 HTML page", export.to_html(cur), f"{safe}.html", "text/html", width="stretch", on_click=_log_dl, args=("html",))
    g2 = st.columns(3)
    g2[0].download_button("📝 Markdown", md, f"{safe}.md", "text/markdown", width="stretch", on_click=_log_dl, args=("md",))
    g2[1].download_button("🧾 Articles + tone (CSV)", df.drop(columns=["published"]).to_csv(index=False),
                          f"{safe}_articles.csv", "text/csv", width="stretch",
                          on_click=_log_dl, args=("csv",))
    g2[2].download_button("🧩 JSON (full record)", export.to_json(cur), f"{safe}.json", "application/json", width="stretch",
                          on_click=_log_dl, args=("json",))
    st.divider()
    s1, s2 = st.columns([1, 2], vertical_alignment="center")
    if s1.button("💾 Save to library", type="primary", width="stretch"):
        try:
            reports.save(cur)
            st.toast("Saved to your library (Watchlist → Saved reports).", icon="💾")
        except Exception as e:
            st.error(f"Could not save ({type(e).__name__}).")
    s2.caption("📸 Charts: hover a chart and click the camera icon to download it as a high-resolution PNG. "
               "Saved reports are stored locally in data/saved/.")
