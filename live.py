from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analytics import live
from src.storage import watchlist as wl
from src.utils.logger import get_logger, log_event
from src.ui.theme import DOWN, UP, hero, style_fig, PLOT_CFG

log = get_logger()
ss = st.session_state
ss.setdefault("alerts", [])
hero("⚡ Live Market", "Auto-refreshing quotes, indices and intraday charts · alerts while this page is open")

watch = [i["value"] for i in wl.load() if i["kind"] == "ticker"] or live.DEFAULT_WATCH


@st.cache_data(ttl=10, show_spinner=False)
def cached_quotes(syms: tuple):
    return live.get_quotes(list(syms))


@st.cache_data(ttl=60, show_spinner=False)
def cached_spark(syms: tuple):
    return live.sparklines(list(syms))


@st.cache_data(ttl=10, show_spinner=False)
def cached_intraday(sym: str, period: str, interval: str):
    return live.intraday(sym, period, interval)


# ------------------------------------------------------------------ controls
c = st.columns([1.2, 1.2, 1, 2])
auto = c[0].toggle("🔄 Auto-refresh", value=True)
every = c[1].selectbox("Every", ["15s", "30s", "60s"], index=1, label_visibility="collapsed", disabled=not auto)
if c[2].button("Refresh now", width="stretch"):
    st.cache_data.clear()
focus_choices = list(dict.fromkeys(watch + list(live.INDICES.values())))
sel = c[3].selectbox("Focus symbol", focus_choices, help="Pick from your watchlist/indices or type below.")
custom = st.text_input("…or any symbol", placeholder="e.g. TSLA, HDFCBANK.NS, BTC-USD").strip().upper()
focus = custom or sel
tf_label = st.segmented_control("Timeframe", list(live.TIMEFRAMES), default="1D · 1m")
kind = st.segmented_control("Chart", ["Candles", "Line", "Area"], default="Candles")
period, interval = live.TIMEFRAMES[tf_label or "1D · 1m"]

with st.expander("🔔 Price alerts (active while this page is open)"):
    with st.form("alert", border=False):
        a = st.columns([2, 1.3, 1.5, 1], vertical_alignment="bottom")
        a_sym = a[0].text_input("Symbol", value=focus).strip().upper()
        a_side = a[1].selectbox("When price is", ["above", "below"])
        a_px = a[2].number_input("Price", min_value=0.0, value=0.0, format="%.2f")
        if a[3].form_submit_button("Add alert", width="stretch") and a_sym and a_px > 0:
            ss["alerts"].append(dict(sym=a_sym, side=a_side, px=a_px, fired=False))
            log_event(log, "alert_added", symbol=a_sym, side=a_side, level=a_px)
    if ss["alerts"] and st.button("Clear alerts"):
        ss["alerts"] = []
        st.rerun()


def pct_html(q):
    if not q or q["pct"] is None:
        return "n/a"
    return f'<span class="{"up" if q["pct"] >= 0 else "down"}">{q["pct"]:+.2f}%</span>'


def board():
    alert_syms = [a["sym"] for a in ss["alerts"]]
    syms = tuple(dict.fromkeys([*live.INDICES.values(), *watch, *alert_syms, focus]))
    with st.spinner("Updating quotes…") if "quotes_loaded" not in ss else st.empty():
        quotes = cached_quotes(syms)
    ss["quotes_loaded"] = True
    got = sum(1 for q in quotes.values() if q)
    if got == 0:
        st.error("No market data returned. Check your internet connection or try again in a minute.")
        return

    # ---- indices & commodities
    st.markdown("#### 🌍 Indices & commodities")
    names = list(live.INDICES.items())
    for row in (names[:4], names[4:]):
        for col, (name, sym) in zip(st.columns(4), row):
            q = quotes.get(sym)
            if q and q["pct"] is not None:
                col.metric(name, f"{q['last']:,.2f}", f"{q['pct']:+.2f}%")
            else:
                col.metric(name, "n/a")

    # ---- focus chart with live status
    st.markdown(f"#### 📈 {focus}")
    try:
        df = cached_intraday(focus, period, interval)
        age = live.staleness_minutes(df)
        is_live = age is not None and age <= live.LIVE_MAX_AGE_MIN
        q = quotes.get(focus)
        head = st.columns([2, 2, 3])
        if q:
            head[0].metric("Last", f"{q['last']:,.2f} {q['currency']}",
                           None if q["pct"] is None else f"{q['change']:+.2f} ({q['pct']:+.2f}%)")
        head[1].markdown(
            ('<span class="status"><span class="live-dot"></span>LIVE (delayed ≤15 min)</span>' if is_live else
             '<span class="status">⏸ Market closed · showing last session</span>')
            + f"<br><small>Last bar {age:.0f} min ago · refreshed {datetime.now().astimezone():%H:%M:%S %Z}</small>"
            if age is not None else "", unsafe_allow_html=True)
        plot = df.copy()
        plot.index = plot.index.tz_localize(None) if plot.index.tz is None else plot.index.tz_convert(plot.index.tz).tz_localize(None)
        fig = go.Figure()
        up = plot["Close"].iloc[-1] >= plot["Close"].iloc[0]
        color = UP if up else DOWN
        if kind == "Line":
            fig.add_trace(go.Scatter(x=plot.index, y=plot.Close, line=dict(color=color, width=2), name="Price"))
        elif kind == "Area":
            fig.add_trace(go.Scatter(x=plot.index, y=plot.Close, fill="tozeroy", line=dict(color=color, width=2),
                                     fillcolor=f"rgba({'22,163,74' if up else '220,38,38'},.15)", name="Price"))
            fig.update_yaxes(range=[plot.Close.min() * 0.995, plot.Close.max() * 1.005])
        else:
            fig.add_trace(go.Candlestick(x=plot.index, open=plot.Open, high=plot.High, low=plot.Low,
                                         close=plot.Close, name=focus))
        fig.add_hline(y=float(plot.Close.iloc[-1]), line_dash="dot", line_color=color,
                      annotation_text=f"{plot.Close.iloc[-1]:,.2f}", annotation_position="right")
        fig.update_layout(xaxis_rangeslider_visible=False)
        if period != "1d":
            fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
        st.plotly_chart(style_fig(fig, 460), width="stretch", config=PLOT_CFG)
        vol = go.Figure(go.Bar(x=plot.index, y=plot.Volume, marker_color="#9ca3af"))
        vol.update_layout(title="Volume", showlegend=False)
        if period != "1d":
            vol.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
        st.plotly_chart(style_fig(vol, 160), width="stretch", config=PLOT_CFG)
    except Exception as e:
        log_event(log, "intraday", "warning", status="error", symbol=focus, period=period, interval=interval, err=type(e).__name__)
        st.warning(str(e) if isinstance(e, ValueError) else f"Chart unavailable ({type(e).__name__}).")

    # ---- watchlist board
    st.markdown("#### ⭐ Watchlist board")
    rows = [dict(Symbol=s, Price=q["last"], Change=q["change"], **{"Change %": q["pct"]},
                 **{"Day range": q["pos"]}, Volume=q["volume"])
            for s in watch if (q := quotes.get(s))]
    if rows:
        spk = cached_spark(tuple(r["Symbol"] for r in rows))
        for r_ in rows:
            r_["Today"] = spk.get(r_["Symbol"])
        tbl = pd.DataFrame(rows).sort_values("Change %", ascending=False)
        colr = lambda v: "" if pd.isna(v) else f"color: {UP if v >= 0 else DOWN}; font-weight:600"
        st.dataframe(
            tbl.style.map(colr, subset=["Change", "Change %"]), hide_index=True, width="stretch",
            column_config={
                "Price": st.column_config.NumberColumn(format="%.2f"),
                "Change": st.column_config.NumberColumn(format="%+.2f"),
                "Change %": st.column_config.NumberColumn(format="%+.2f%%"),
                "Day range": st.column_config.ProgressColumn("Low → High", min_value=0, max_value=100, format="%.0f%%",
                                                             help="Where the price sits in today's range"),
                "Volume": st.column_config.NumberColumn(format="%,.0f"),
                "Today": st.column_config.LineChartColumn("Today (5m)", help="Intraday trend"),
            })
        st.download_button("⬇️ Quotes snapshot (CSV)", tbl.drop(columns=["Today"]).to_csv(index=False),
                           f"quotes_{datetime.now():%Y%m%d_%H%M%S}.csv", "text/csv", key="dl_quotes")
        mv = tbl.assign(Dir=lambda d: d["Change %"].apply(lambda v: "Up" if v >= 0 else "Down"))
        f = px.bar(mv.sort_values("Change %"), x="Change %", y="Symbol", orientation="h", color="Dir",
                   color_discrete_map={"Up": UP, "Down": DOWN}, title="Movers")
        f.update_layout(showlegend=False)
        st.plotly_chart(style_fig(f, 90 + 38 * len(mv)), width="stretch", config=PLOT_CFG)
    else:
        st.info("No quotes for your watchlist symbols yet.")

    # ---- alerts
    for al in ss["alerts"]:
        q = quotes.get(al["sym"])
        if q and not al["fired"] and ((al["side"] == "above" and q["last"] >= al["px"]) or
                                      (al["side"] == "below" and q["last"] <= al["px"])):
            al["fired"] = True
            log_event(log, "alert_triggered", symbol=al["sym"], side=al["side"], level=al["px"], price=round(q["last"], 4))
            st.toast(f"🔔 {al['sym']} is {al['side']} {al['px']:,.2f} (now {q['last']:,.2f})", icon="🔔")
    if ss["alerts"]:
        st.markdown("#### 🔔 Alerts")
        st.dataframe(pd.DataFrame([dict(Symbol=a["sym"], Condition=f"{a['side']} {a['px']:,.2f}",
                                        Status="✅ Triggered" if a["fired"] else "⏳ Watching")
                                   for a in ss["alerts"]]), hide_index=True, width="stretch")

    st.caption("Source: Yahoo Finance via yfinance. Quotes are typically delayed up to ~15 minutes depending on the "
               "exchange, so this is near-real-time, not tick-by-tick. Not for trading decisions or investment advice.")


st.fragment(run_every=int(every[:-1]) if auto else None)(board)()
