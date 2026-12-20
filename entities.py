"""Detect companies mentioned in articles using a small curated list (no network, no ML).
Heuristic: names can be ambiguous (e.g. 'Apple', 'Meta'); results are 'possible mentions'. Verify symbols."""
import re

# name -> Yahoo Finance symbol. Short all-caps names are matched case-sensitively.
COMPANIES = {
    "Apple": "AAPL", "Microsoft": "MSFT", "Alphabet": "GOOGL", "Google": "GOOGL", "Amazon": "AMZN", "Meta Platforms": "META",
    "Nvidia": "NVDA", "Tesla": "TSLA", "Netflix": "NFLX", "AMD": "AMD", "Intel": "INTC", "Qualcomm": "QCOM",
    "TSMC": "TSM", "Broadcom": "AVGO", "Oracle": "ORCL", "Salesforce": "CRM", "Adobe": "ADBE", "IBM": "IBM",
    "JPMorgan": "JPM", "Goldman Sachs": "GS", "Morgan Stanley": "MS", "Bank of America": "BAC", "Visa": "V",
    "Mastercard": "MA", "Walmart": "WMT", "Costco": "COST", "Coca-Cola": "KO", "PepsiCo": "PEP", "Disney": "DIS",
    "Boeing": "BA", "Exxon Mobil": "XOM", "Chevron": "CVX", "Pfizer": "PFE", "Johnson & Johnson": "JNJ", "Eli Lilly": "LLY",
    "Reliance": "RELIANCE.NS", "TCS": "TCS.NS", "Tata Consultancy": "TCS.NS", "Infosys": "INFY.NS", "HDFC Bank": "HDFCBANK.NS",
    "ICICI Bank": "ICICIBANK.NS", "State Bank of India": "SBIN.NS", "SBI": "SBIN.NS", "Wipro": "WIPRO.NS",
    "Tata Steel": "TATASTEEL.NS", "Bharti Airtel": "BHARTIARTL.NS", "Larsen & Toubro": "LT.NS", "Maruti Suzuki": "MARUTI.NS",
    "Bajaj Finance": "BAJFINANCE.NS", "HCL Technologies": "HCLTECH.NS", "Sun Pharma": "SUNPHARMA.NS",
    "Hindustan Unilever": "HINDUNILVR.NS", "Asian Paints": "ASIANPAINT.NS", "Axis Bank": "AXISBANK.NS",
    "Kotak Mahindra": "KOTAKBANK.NS", "Adani Enterprises": "ADANIENT.NS", "ITC": "ITC.NS",
}
_CASHTAG = re.compile(r"\$([A-Z]{1,5})\b")


def _pattern(name: str) -> re.Pattern:
    flags = 0 if (len(name) <= 4 and name.isupper()) else re.IGNORECASE
    return re.compile(rf"(?<![\w]){re.escape(name)}(?![\w])", flags)


_PATTERNS = {n: _pattern(n) for n in COMPANIES}


def detect(articles: list[dict], top: int = 8) -> list[dict]:
    """[{name, symbol, mentions, articles}] by article count then mentions. One row per symbol."""
    by_sym: dict[str, dict] = {}
    for a in articles:
        text = f"{a.get('title', '')}. {a.get('description', '')}"
        hits: dict[str, tuple[str, int]] = {}
        for name, pat in _PATTERNS.items():
            n = len(pat.findall(text))
            if n:
                sym = COMPANIES[name]
                prev = hits.get(sym)
                hits[sym] = (prev[0] if prev else name, (prev[1] if prev else 0) + n)
        for tag in _CASHTAG.findall(text):
            if tag not in hits:
                hits[tag] = (tag, 1)
        for sym, (name, n) in hits.items():
            row = by_sym.setdefault(sym, dict(name=name, symbol=sym, mentions=0, articles=0))
            row["mentions"] += n
            row["articles"] += 1
    return sorted(by_sym.values(), key=lambda r: (-r["articles"], -r["mentions"], r["name"]))[:top]
