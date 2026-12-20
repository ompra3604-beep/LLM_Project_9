"""Market data + deterministic metrics. Prices are split/dividend-adjusted (yfinance auto_adjust)."""
import numpy as np
import pandas as pd

TRADING_DAYS = 252


def fetch_prices(ticker: str, period: str = "1y") -> pd.DataFrame:
    import yfinance as yf

    df = yf.Ticker(ticker.strip().upper()).history(period=period, auto_adjust=True)
    if df is None or df.empty:
        raise ValueError(f"No price data for '{ticker}'. Check the symbol (e.g. AAPL, RELIANCE.NS).")
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    out = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    return out.where(~((dn == 0) & (up > 0)), 100.0)  # all gains, no losses -> RSI 100


def metrics(df: pd.DataFrame, risk_free: float = 0.0) -> dict:
    """Return None for any metric that cannot be computed (never invent values)."""
    c = df["Close"].dropna()
    out = dict(last=None, total_return=None, ann_vol=None, max_drawdown=None, sharpe=None, days=len(c))
    if len(c) < 2:
        return out
    r = c.pct_change().dropna()
    out["last"] = float(c.iloc[-1])
    out["total_return"] = float(c.iloc[-1] / c.iloc[0] - 1)
    out["ann_vol"] = float(r.std(ddof=1) * np.sqrt(TRADING_DAYS)) if len(r) > 1 else None
    out["max_drawdown"] = float((c / c.cummax() - 1).min())
    if out["ann_vol"]:
        out["sharpe"] = float((r.mean() * TRADING_DAYS - risk_free) / out["ann_vol"])
    return out


def normalize(closes: dict[str, pd.Series]) -> pd.DataFrame:
    """Rebase every series to 100 at the first date where all have data."""
    df = pd.DataFrame(closes).dropna()
    return df / df.iloc[0] * 100 if len(df) else df
