import io

import pandas as pd
import plotly.express as px
import streamlit as st

from src.analytics import live
from src.analytics import portfolio as pf
from src.storage import portfolio as store
from src.ui.theme import DOWN, PLOT_CFG, UP, hero, style_fig
from src.utils.logger import get_logger

log = get_logger()
ss = st.session_state
hero("💼 Portfolio", "Track holdings, live profit/loss and allocation · stored locally on your computer")

saved = store.load()
base = pd.DataFrame(saved or [dict(symbol="", qty=None, cost=None)]).rename(columns=str)
st.markdown("**Holdings** · add rows at the bottom; use exchange suffixes (RELIANCE.NS, TCS.BO)")
edited = st.data_editor(
    base, num_rows="dynamic", width="stretch", key="pf_editor", hide_index=True,
    column_config={"symbol": st.column_config.TextColumn("Symbol", help="e.g. AAPL, INFY.NS", max_chars=15),
                   "qty": st.column_config.NumberColumn("Quantity", min_value=0.0, format="%.4g"),
                   "cost": st.column_config.NumberColumn("Avg buy price", min_value=0.0, format="%.2f")})
rows = edited.to_dict("records")
c = st.columns([1, 1, 3])
if c[0].button("💾 Save holdings", type="primary", width="stretch"):
    skipped = store.save(rows)
    st.toast(f"Saved{f' ({skipped} invalid row(s) skipped)' if skipped else ''}.", icon="💾")
    st.rerun()
auto = c[1].toggle("🔄 Live", value=True, help="Refresh prices every 30 seconds")
c[2].caption("Rows with a blank symbol, non-positive quantity or invalid price are ignored.")

holdings, skipped = pf.clean(rows)
if not holdings:
    st.info("Add at least one holding (symbol, quantity, average buy price) to see live profit/loss.")
    st.stop()


@st.cache_data(ttl=10, show_spinner=False)
def cached_quotes(syms: tuple):
    return live.get_quotes(list(syms))


def board():
    quotes = cached_quotes(tuple(h["symbol"] for h in holdings))
    out, totals = pf.compute(holdings, quotes)
    missing = [r["symbol"] for r in out if r["value"] is None]
    if missing:
        st.warning("No price for: " + ", ".join(missing) + ". They are excluded from totals.")
    if not totals:
        st.error("No prices available. Check symbols and your connection.")
        return
    for cur, t in totals.items():
        st.markdown(f"##### {cur}")
        m = st.columns(4)
        m[0].metric("Value", f"{t['value']:,.2f}")
        m[1].metric("Invested", f"{t['basis']:,.2f}")
        m[2].metric("Total P/L", f"{t['pnl']:+,.2f}", None if t["pnl_pct"] is None else f"{t['pnl_pct']:+.2f}%")
        m[3].metric("Today", f"{t['day_pnl']:+,.2f}")
    df = pd.DataFrame(out)
    show = df[df["value"].notna()][["symbol", "qty", "cost", "price", "currency", "value", "pnl", "pnl_pct", "day_pnl", "weight"]]
    colr = lambda v: "" if pd.isna(v) else f"color: {UP if v >= 0 else DOWN}; font-weight:600"  # noqa: E731
    st.dataframe(show.style.map(colr, subset=["pnl", "pnl_pct", "day_pnl"]), hide_index=True, width="stretch",
                 column_config={"symbol": "Symbol", "currency": "Ccy", "qty": st.column_config.NumberColumn("Qty", format="%.4g"),
                                "cost": st.column_config.NumberColumn("Avg buy", format="%.2f"),
                                "price": st.column_config.NumberColumn("Price", format="%.2f"),
                                "value": st.column_config.NumberColumn("Value", format="%,.2f"),
                                "pnl": st.column_config.NumberColumn("P/L", format="%+,.2f"),
                                "pnl_pct": st.column_config.NumberColumn("P/L %", format="%+.2f%%"),
                                "day_pnl": st.column_config.NumberColumn("Today", format="%+,.2f"),
                                "weight": st.column_config.ProgressColumn("Weight", min_value=0, max_value=100, format="%.0f%%")})
    c1, c2 = st.columns(2)
    cur = c1.selectbox("Allocation currency", list(totals)) if len(totals) > 1 else next(iter(totals))
    sub = show[show["currency"] == cur]
    if len(sub):
        f = px.pie(sub, names="symbol", values="value", hole=0.55, title=f"Allocation ({cur})")
        c1.plotly_chart(style_fig(f, 340), width="stretch", config=PLOT_CFG)
        g = px.bar(sub.sort_values("pnl"), x="pnl", y="symbol", orientation="h", title=f"P/L by holding ({cur})",
                   color=sub.sort_values("pnl")["pnl"].ge(0).map({True: "Gain", False: "Loss"}),
                   color_discrete_map={"Gain": UP, "Loss": DOWN})
        g.update_layout(showlegend=False)
        c2.plotly_chart(style_fig(g, 340), width="stretch", config=PLOT_CFG)
    xb = io.BytesIO()
    with pd.ExcelWriter(xb, engine="openpyxl") as xw:
        show.to_excel(xw, index=False, sheet_name="Holdings")
        pd.DataFrame([{"currency": k, **v} for k, v in totals.items()]).to_excel(xw, index=False, sheet_name="Totals")
    d = st.columns(3)
    d[0].download_button("⬇️ Holdings (CSV)", show.to_csv(index=False), "portfolio.csv", "text/csv", width="stretch")
    d[1].download_button("📊 Excel", xb.getvalue(), "portfolio.xlsx",
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
    st.caption("Prices from Yahoo Finance (often delayed ~15 min). Totals are per currency and are never converted or "
               "summed across currencies. Excludes fees and taxes. Not investment advice.")


st.fragment(run_every=30 if auto else None)(board)()
