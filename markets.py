import io
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from src.analytics import market as mk
from src.utils import timefmt
from src.utils.logger import get_logger, log_event
from src.ui.theme import hero, style_fig, PLOT_CFG

log = get_logger()
ss = st.session_state
hero("📊 Markets", "Price charts, indicators and risk metrics · adjusted prices via Yahoo Finance")


@st.cache_data(ttl=900, show_spinner=False)
def prices(ticker: str, period: str) -> pd.DataFrame:
    return mk.fetch_prices(ticker, period)


def pct(x):
    return "n/a" if x is None else f"{x:+.1%}"


tab1, tab2 = st.tabs(["📈 Single stock", "⚖️ Compare"])

with tab1:
    c = st.columns([2, 1, 1, 1])
    ticker = c[0].text_input("Ticker", value=ss.pop("m_ticker", "AAPL"),
                             help="Use exchange suffixes: RELIANCE.NS (NSE), TCS.BO (BSE).").strip().upper()
    period = c[1].selectbox("Period", ["1mo", "3mo", "6mo", "1y", "2y", "5y"], index=3)
    show_sma = c[2].toggle("SMA 20/50", value=True)
    show_rsi = c[3].toggle("RSI (14)")
    cur_rec = ss.get("current")
    show_news = st.toggle("📰 Show news markers from current research", value=bool(cur_rec),
                          disabled=not cur_rec, help="Diamonds mark article dates, coloured by tone.")
    rf = st.number_input("Risk-free rate (annual, for Sharpe)", 0.0, 0.2, 0.0, 0.005, format="%.3f")
    if ticker:
        try:
            with st.spinner("Loading prices…"):
                df = prices(ticker, period)
            mt = mk.metrics(df, rf)
            m = st.columns(5)
            m[0].metric("Last close", f"{mt['last']:,.2f}" if mt["last"] else "n/a")
            m[1].metric("Period return", pct(mt["total_return"]))
            m[2].metric("Ann. volatility", "n/a" if mt["ann_vol"] is None else f"{mt['ann_vol']:.1%}")
            m[3].metric("Max drawdown", pct(mt["max_drawdown"]))
            m[4].metric("Sharpe", "n/a" if mt["sharpe"] is None else f"{mt['sharpe']:.2f}",
                        help=f"Annualised, risk-free {rf:.1%}. Historical only.")
            rows = 3 if show_rsi else 2
            fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.03,
                                row_heights=[0.6, 0.2, 0.2][:rows])
            fig.add_trace(go.Candlestick(x=df.index, open=df.Open, high=df.High, low=df.Low, close=df.Close,
                                         name=ticker), row=1, col=1)
            if show_sma:
                for n, col in ((20, "#f59e0b"), (50, "#6C63FF")):
                    s = mk.sma(df.Close, n)
                    if s.notna().any():
                        fig.add_trace(go.Scatter(x=df.index, y=s, name=f"SMA{n}", line=dict(color=col, width=1.3)), row=1, col=1)
            if show_news and cur_rec:
                pts = []
                for a in cur_rec["articles"]:
                    dt = timefmt.parse_iso(a["published_at"])
                    if dt is None:
                        continue
                    day = pd.Timestamp(dt.astimezone().date())
                    if day < df.index[0].normalize() or day > df.index[-1].normalize() + pd.Timedelta(days=1):
                        continue
                    i = min(df.index.searchsorted(day), len(df) - 1)
                    pts.append((df.index[i], float(df.High.iloc[i]) * 1.01, a))
                if pts:
                    colors = {"Positive": "#16a34a", "Neutral": "#9ca3af", "Negative": "#dc2626"}
                    fig.add_trace(go.Scatter(
                        x=[p[0] for p in pts], y=[p[1] for p in pts], mode="markers", name="News",
                        marker=dict(symbol="diamond", size=11, color=[colors[p[2].get("tone", "Neutral")] for p in pts],
                                    line=dict(width=1, color="white")),
                        text=[f"{p[2]['title'][:80]}<br>{p[2]['source']} · {p[2].get('tone', '')}" for p in pts],
                        hovertemplate="%{text}<extra></extra>"), row=1, col=1)
                else:
                    st.caption("No articles from the current research fall inside this price period.")
            fig.add_trace(go.Bar(x=df.index, y=df.Volume, name="Volume", marker_color="#9ca3af"), row=2, col=1)
            if show_rsi:
                fig.add_trace(go.Scatter(x=df.index, y=mk.rsi(df.Close), name="RSI", line=dict(color="#06B6D4")), row=3, col=1)
                fig.add_hline(y=70, line_dash="dot", row=3, col=1)
                fig.add_hline(y=30, line_dash="dot", row=3, col=1)
            fig.update_layout(height=620, xaxis_rangeslider_visible=False, margin=dict(l=0, r=0, t=10, b=0),
                              legend=dict(orientation="h"))
            st.plotly_chart(style_fig(fig, 620), width="stretch", config=PLOT_CFG)
            st.caption(f"{mt['days']} trading days · latest bar {df.index[-1]:%d %b %Y} · loaded "
                       f"{datetime.now().astimezone():%H:%M:%S %Z} · prices adjusted for splits/dividends · "
                       "metrics are historical, not predictions.")
            b = st.columns(3)
            if b[0].button(f"🔍 Research news for {ticker}", type="primary", width="stretch"):
                ss["prefill_query"] = ticker.split(".")[0]
                st.switch_page("pages/research.py")
            b[1].download_button("⬇️ Prices (CSV)", df.to_csv(), f"{ticker}_{period}.csv", "text/csv", width="stretch")
            xb = io.BytesIO()
            with pd.ExcelWriter(xb, engine="openpyxl") as xw:
                df.to_excel(xw, sheet_name="Prices (adjusted)")
                pd.DataFrame([{k: v for k, v in mt.items()}]).to_excel(xw, sheet_name="Metrics", index=False)
            b[2].download_button("📊 Excel (prices + metrics)", xb.getvalue(), f"{ticker}_{period}.xlsx",
                                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
        except Exception as e:
            log_event(log, "market_data", "warning", status="error", symbol=ticker, period=period, err=type(e).__name__)
            st.error(f"Could not load '{ticker}': {e}" if isinstance(e, ValueError)
                     else f"Market data unavailable ({type(e).__name__}). Check the symbol and your connection.")

with tab2:
    raw = st.text_input("Tickers (comma separated, 2–6)", "AAPL, MSFT, NVDA")
    per = st.selectbox("Period ", ["3mo", "6mo", "1y", "2y", "5y"], index=2, key="cper")
    tickers = list(dict.fromkeys(t.strip().upper() for t in raw.split(",") if t.strip()))[:6]
    if len(tickers) < 2:
        st.info("Enter at least two tickers.")
    else:
        closes, rows, errs = {}, [], []
        for t in tickers:
            try:
                d = prices(t, per)
                closes[t] = d["Close"]
                mt = mk.metrics(d)
                rows.append({"Ticker": t, "Return": mt["total_return"], "Volatility": mt["ann_vol"],
                             "Max drawdown": mt["max_drawdown"], "Sharpe": mt["sharpe"]})
            except Exception as e:
                errs.append(f"{t}: {e if isinstance(e, ValueError) else type(e).__name__}")
        for e in errs:
            st.warning(e)
        if len(closes) >= 2:
            norm = mk.normalize(closes)
            fig = go.Figure([go.Scatter(x=norm.index, y=norm[t], name=t) for t in norm.columns])
            fig.update_layout(title="Rebased to 100", height=430, margin=dict(l=0, r=0, t=40, b=0),
                              legend=dict(orientation="h"))
            st.plotly_chart(style_fig(fig, 430), width="stretch", config=PLOT_CFG)
            st.dataframe(pd.DataFrame(rows).style.format(
                {"Return": "{:+.1%}", "Volatility": "{:.1%}", "Max drawdown": "{:+.1%}", "Sharpe": "{:.2f}"},
                na_rep="n/a"), hide_index=True, width="stretch")
            corr = pd.DataFrame(closes).pct_change().dropna().corr()
            hm = go.Figure(go.Heatmap(z=corr.values, x=corr.columns, y=corr.index, zmin=-1, zmax=1,
                                      colorscale="RdBu", text=corr.round(2).values, texttemplate="%{text}"))
            hm.update_layout(title="Daily return correlation", height=380, margin=dict(l=0, r=0, t=40, b=0))
            st.plotly_chart(style_fig(hm, 380), width="stretch", config=PLOT_CFG)
            st.caption("Common trading dates only. Past performance does not predict future results.")
