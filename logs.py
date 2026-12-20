from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import streamlit as st

from src.ui.theme import ACCENT, DOWN, PLOT_CFG, hero, style_fig
from src.utils import logparse
from src.utils.logger import LOG_FILE, get_logger, log_event

log = get_logger()
ss = st.session_state
hero("📜 Activity Log", "Timestamped record of searches, answers, exports and errors · secrets are redacted")

c = st.columns([2, 2, 1.2, 1.2])
window = c[0].segmented_control("Time window", ["15 min", "1 hour", "24 hours", "All"], default="1 hour")
levels = c[1].multiselect("Levels", ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], default=["INFO", "WARNING", "ERROR", "CRITICAL"])
live_tail = c[2].toggle("Live tail", help="Refresh every 5 seconds")
mine = c[3].toggle("This session only", help=f"Session {ss.get('sid', '-')}")


def view():
    df = logparse.read_logs(LOG_FILE)
    if df.empty:
        st.info(f"No log entries yet. Logs are written to `{LOG_FILE}` as you use the app.")
        return
    d = df
    cut = {"15 min": 15, "1 hour": 60, "24 hours": 1440}.get(window or "All")
    if cut:
        d = d[d["time"] >= datetime.now(timezone.utc) - timedelta(minutes=cut)]
    if levels:
        d = d[d["level"].isin(levels)]
    if mine and ss.get("sid"):
        d = d[d["rid"].str.startswith(ss["sid"])]
    f1, f2 = st.columns(2)
    evs = f1.multiselect("Events", sorted(df["event"].replace("", "(plain)").unique()))
    text = f2.text_input("Search text", placeholder="symbol, model, error name…")
    if evs:
        d = d[d["event"].replace("", "(plain)").isin(evs)]
    if text:
        d = d[d["message"].str.contains(text, case=False, regex=False)]

    m = st.columns(5)
    m[0].metric("Entries", len(d))
    m[1].metric("Warnings", int((d["level"] == "WARNING").sum()))
    m[2].metric("Errors", int(d["level"].isin(["ERROR", "CRITICAL"]).sum()))
    for col, ev, label in ((m[3], "news_fetch", "News fetch (avg)"), (m[4], "report_generate", "Report (avg)")):
        v = d[(d["event"] == ev) & (d["status"] == "ok")]["dur_ms"].mean()
        col.metric(label, "n/a" if pd.isna(v) else f"{v:,.0f} ms")

    t_log, t_stats = st.tabs(["🧾 Entries", "📈 Stats"])
    with t_log:
        show = d.assign(time=d["time"].dt.tz_convert(datetime.now().astimezone().tzinfo).dt.strftime("%Y-%m-%d %H:%M:%S"))
        sty = show[["time", "level", "rid", "event", "status", "dur_ms", "message"]].head(500).style.map(
            lambda v: f"color:{DOWN};font-weight:600" if v in ("ERROR", "CRITICAL", "WARNING", "error") else "",
            subset=["level", "status"])
        st.dataframe(sty, hide_index=True, width="stretch", height=430,
                     column_config={"time": "Time (local)", "rid": "Session-run", "dur_ms": st.column_config.NumberColumn("ms", format="%d")})
        st.caption(f"Showing newest {min(500, len(d))} of {len(d)} matching entries · times in your local timezone")
    with t_stats:
        s1, s2 = st.columns(2)
        by = d.groupby(["event", "level"]).size().reset_index(name="count")
        if len(by):
            f = px.bar(by, x="count", y="event", color="level", orientation="h", title="Events by level",
                       color_discrete_map={"INFO": ACCENT, "DEBUG": "#9ca3af", "WARNING": "#f59e0b", "ERROR": DOWN, "CRITICAL": "#7f1d1d"})
            s1.plotly_chart(style_fig(f, 340), width="stretch", config=PLOT_CFG)
        lat = d[d["dur_ms"].notna()].groupby("event")["dur_ms"].agg(["mean", "max", "count"]).reset_index()
        if len(lat):
            g = px.bar(lat, x="mean", y="event", orientation="h", title="Average latency (ms)", color_discrete_sequence=["#06B6D4"])
            s2.plotly_chart(style_fig(g, 340), width="stretch", config=PLOT_CFG)
            st.dataframe(lat.rename(columns={"mean": "avg ms", "max": "max ms", "count": "calls"}).round(0),
                         hide_index=True, width="stretch")
    return d


d = st.fragment(run_every=5 if live_tail else None)(view)()

st.divider()
b = st.columns([1, 1, 1, 3])
try:
    raw = LOG_FILE.read_text(encoding="utf-8", errors="replace")[-2_000_000:]
except OSError:
    raw = ""
b[0].download_button("⬇️ Raw log (.log)", raw, "equityintel.log", "text/plain", width="stretch", disabled=not raw)
b[1].download_button("⬇️ Filtered (CSV)", "" if d is None else d.to_csv(index=False), "log_filtered.csv", "text/csv",
                     width="stretch", disabled=d is None or d.empty)
with b[2].popover("🗑️ Clear logs", width="stretch"):
    st.warning("Deletes all log files. This cannot be undone.")
    if st.button("Yes, clear", type="primary"):
        log_event(log, "logs_cleared", "warning")
        for p in logparse.log_files(LOG_FILE):
            try:
                p.write_text("") if p == LOG_FILE else p.unlink()
            except OSError:
                pass
        st.rerun()
b[3].caption(f"File: `{LOG_FILE}` · rotates at 2 MB (5 backups) · set LOG_LEVEL=DEBUG in .env for more detail, "
             "LOG_QUERIES=false to keep search text out of logs.")
