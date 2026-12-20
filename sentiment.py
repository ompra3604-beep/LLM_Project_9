"""News tone baseline using VADER (general-purpose lexicon, NOT finance-tuned).
Shown as news tone, never as a buy/sell signal."""
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

_an = SentimentIntensityAnalyzer()


def label(score: float) -> str:
    return "Positive" if score >= 0.05 else "Negative" if score <= -0.05 else "Neutral"


def score_text(text: str) -> float:
    return _an.polarity_scores(text or "")["compound"]


def annotate(articles: list[dict]) -> list[dict]:
    for a in articles:
        s = score_text(f"{a['title']}. {a.get('description', '')}")
        a["tone_score"] = round(s, 3)
        a["tone"] = label(s)
    return articles
