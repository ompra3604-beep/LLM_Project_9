import streamlit as st

from src.analytics import market as mk
from src.reporting import briefing, export
from datetime import datetime
from src.services.pipeline import save_record
from src.storage import reports
from src.storage import watchlist as wl
from src.ui.theme import hero

ss = st.session_state
hero("⭐ Watchlist & Library", "Save tickers, topics and research · one click to reopen, chart or export")
t_watch, t_saved = st.tabs(["⭐ Watchlist", "💾 Saved reports"])


@st.cache_data(ttl=900, show_spinner=False)
def snapshot(t: str):
    d = mk.fetch_prices(t, "1mo")
    m = mk.metrics(d)
    return m["last"], m["total_return"]


with t_watch:
    with st.form("add", border=False):
        c = st.columns([1, 3, 1], vertical_alignment="bottom")
        kind = c[0].selectbox("Type", ["ticker", "topic"])
        value = c[1].text_input("Value", placeholder="e.g. RELIANCE.NS or Semiconductor industry")
        if c[2].form_submit_button("➕ Add", type="primary", width="stretch"):
            if wl.add(kind, value):
                st.rerun()
            else:
                st.warning("Enter a value that is not already on the list.")
    items = wl.load()
    if not items:
        st.info("Your watchlist is empty. Add a ticker or topic above.")
    for it in items:
        k, v = it["kind"], it["value"]
        c = st.columns([3, 2, 1.3, 1.3, 0.8], vertical_alignment="center")
        c[0].markdown(f"{'📈' if k == 'ticker' else '🗞️'} **{v}**")
        if k == "ticker":
            try:
                last, ret = snapshot(v)
                c[1].markdown(f"{last:,.2f} · 1M {ret:+.1%}")
            except Exception:
                c[1].caption("price n/a")
            if c[3].button("Chart", key=f"c_{v}", width="stretch"):
                ss["m_ticker"] = v
                st.switch_page("pages/markets.py")
        else:
            c[1].caption("topic")
        if c[2].button("Research", key=f"r_{k}_{v}", width="stretch"):
            ss["prefill_query"] = v.split(".")[0] if k == "ticker" else v
            st.switch_page("pages/research.py")
        if c[4].button("🗑️", key=f"d_{k}_{v}", help="Remove"):
            wl.remove(k, v)
            st.rerun()
    st.caption("Stored locally in data/watchlist.json (git-ignored). Prices are 1-month snapshots, cached 15 min.")
    if items:
        st.divider()
        b1, b2 = st.columns([1, 2], vertical_alignment="center")
        if b1.button("📰 Generate briefing now", type="primary", width="stretch"):
            try:
                with st.spinner(f"Collecting news and prices for {len(items)} item(s)…"):
                    doc = briefing.render_html(briefing.build_sections(items), datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"))
                ss["briefing_html"] = doc
            except Exception as e:
                st.error(f"Briefing failed ({type(e).__name__}). Check NEWS_API_KEY and quota.")
        b2.caption("One page per watchlist item: latest price, news count, average tone and top headlines. "
                   "For a daily automatic copy, schedule `scripts/daily_briefing.py` (see README).")
        if ss.get("briefing_html"):
            st.download_button("⬇️ Download briefing (HTML)", ss["briefing_html"], "briefing.html", "text/html")
            with st.expander("Preview", expanded=True):
                st.html(ss["briefing_html"]) if hasattr(st, "html") else st.caption("Download to view.")

with t_saved:
    saved = reports.list_saved()
    if not saved:
        st.info("No saved reports yet. Open a research result and use **Export → 💾 Save to library**.")
    for s in saved:
        c = st.columns([3.2, 1.2, 1.2, 1.2, 0.8], vertical_alignment="center")
        c[0].markdown(f"**{s['query']}**  \n<small>{s['saved_at'].replace('T', ' ')} · {s['n']} articles · "
                      f"{s['model'] or 'n/a'}{'' if s['has_report'] else ' · no report'}</small>", unsafe_allow_html=True)
        rec = reports.load(s["id"])
        if rec is None:
            c[1].caption("unreadable")
            continue
        if c[1].button("Open", key=f"o_{s['id']}", width="stretch"):
            save_record(rec)
            st.switch_page("pages/research.py")
        try:
            c[2].download_button("PDF", export.to_pdf(rec), f"{s['id']}.pdf", "application/pdf", key=f"p_{s['id']}", width="stretch")
            c[3].download_button("Excel", export.to_xlsx(rec), f"{s['id']}.xlsx",
                                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                 key=f"x_{s['id']}", width="stretch")
        except Exception:
            c[2].caption("export failed")
        if c[4].button("🗑️", key=f"ds_{s['id']}", help="Delete saved report"):
            reports.delete(s["id"])
            st.rerun()
    st.caption("Saved locally in data/saved/. Check your news provider's terms before keeping article text long-term.")
