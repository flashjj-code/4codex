from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

from .utils import ensure_dirs, log_event, normalize_spaces, uniq_join

PRAISE_TOPICS = {
    "blister prevention": ["blister", "no blisters", "prevent blister"],
    "comfort": ["comfortable", "comfort", "cozy"],
    "toe separation / natural toe splay": ["toe splay", "toe separation", "toes separated", "natural toe"],
    "moisture management": ["moisture", "wick", "dry"],
    "breathability": ["breathable", "breathability", "air flow"],
    "cushioning": ["cushion", "padding", "padded"],
    "arch support": ["arch support", "arch"],
    "fit": ["fit", "snug", "true to size"],
    "trail protection": ["trail", "rocks", "protection"],
    "warmth": ["warm", "winter"],
    "odor control": ["odor", "smell", "stink"],
    "durability": ["durable", "durability", "long lasting"],
    "works with wide toe box shoes": ["wide toe box", "altra", "topo"],
    "style / color": ["color", "style", "look"],
    "customer service": ["customer service", "support", "service"],
}

PAIN_TOPICS = {
    "hard to put on / take off": ["hard to put on", "difficult to put on", "take off"],
    "toe fit issue": ["toe fit", "toe too", "toes too"],
    "too much fabric around toes": ["too much fabric", "fabric around"],
    "too thick / shoe too tight": ["too thick", "shoe too tight", "tight in my shoes"],
    "too hot": ["too hot", "hot feet"],
    "durability / holes": ["hole", "wore out", "ripped"],
    "heel wear": ["heel wear", "heel wore"],
    "toe wear": ["toe wear", "toe ripped", "toe hole"],
    "loose threads": ["loose thread", "threads"],
    "slow drying": ["slow drying", "doesn't dry", "not dry"],
    "tight calf": ["tight calf", "too tight calf"],
    "slipping": ["slip", "sliding"],
    "price": ["expensive", "price", "costly"],
    "shipping cost": ["shipping", "postage"],
    "sizing inconsistency": ["size", "sizing", "runs small", "runs large"],
    "color options": ["more colors", "color options", "color choice"],
}

BRANDS = [
    "Darn Tough", "Smartwool", "Balega", "Feetures", "Swiftwick", "Wrightsock", "Creepers",
    "Vibram", "XOSKIN", "ToeToe", "Decathlon", "Saucony", "REI", "FITS",
]

NEG_WORDS = {"but", "however", "hole", "wore", "bad", "tight", "hot", "pain", "problem", "issue", "expensive"}


def parse_date(v: str):
    if not v or v == "unknown":
        return pd.NaT
    for fmt in ["%B %d, %Y", "%b %d, %Y", "%m/%d/%Y", "%Y-%m-%d"]:
        try:
            return datetime.strptime(v.strip(), fmt)
        except ValueError:
            pass
    return pd.NaT


def detect_topics(text: str, mapping: dict[str, list[str]]) -> str:
    t = text.lower()
    hits = [topic for topic, kws in mapping.items() if any(kw in t for kw in kws)]
    return uniq_join(hits)


def detect_brands(text: str) -> str:
    hits = [b for b in BRANDS if re.search(rf"\b{re.escape(b)}\b", text, flags=re.I)]
    return uniq_join(hits)


def sentiment(row) -> str:
    txt = (str(row.get("review_body", "")) + " " + str(row.get("review_title", ""))).lower()
    rating = row.get("rating_num")
    if pd.isna(rating):
        return "unknown"
    if rating >= 5:
        return "mixed" if any(w in txt for w in NEG_WORDS) else "positive"
    if rating == 4:
        return "mixed" if any(w in txt for w in NEG_WORDS) else "positive"
    if rating == 3:
        return "negative" if any(w in txt for w in ["bad", "hole", "problem", "issue"]) else "mixed"
    if rating <= 2:
        return "negative"
    return "unknown"


def extract_quote(text: str, positive: bool) -> str:
    if not text or text == "unknown":
        return "unknown"
    sents = re.split(r"[.!?]", text)
    if positive:
        pool = [s for s in sents if any(k in s.lower() for k in ["love", "great", "comfortable", "best", "good"])]
    else:
        pool = [s for s in sents if any(k in s.lower() for k in ["but", "however", "problem", "hole", "tight", "bad"])]
    pick = normalize_spaces(pool[0] if pool else sents[0])
    words = pick.split()
    return " ".join(words[:25]) if words else "unknown"


def analyze(raw_csv: str, start_date: str, end_date: str) -> Path:
    ensure_dirs()
    df = pd.read_csv(raw_csv, dtype=str).fillna("unknown")
    if df.empty:
        out = Path("data/processed/injinji_reviews_cleaned.csv")
        df.to_csv(out, index=False)
        log_event("analyze", "WARNING", "Raw CSV is empty; wrote empty cleaned file")
        return out

    df["review_date_parsed"] = df["review_date"].map(parse_date)
    df["review_date_iso"] = df["review_date_parsed"].dt.strftime("%Y-%m-%d").fillna("unknown")
    df["rating_num"] = pd.to_numeric(df["rating"], errors="coerce")

    start_dt = pd.Timestamp(start_date)
    end_dt = pd.Timestamp(end_date)
    df["strict_valid"] = df["review_date_parsed"].between(start_dt, end_dt, inclusive="both")

    full_text = (df["review_title"].astype(str) + " " + df["review_body"].astype(str) + " " + df["raw_review_text"].astype(str)).map(normalize_spaces)
    df["sentiment"] = df.apply(sentiment, axis=1)
    df["praise_topics"] = full_text.map(lambda t: detect_topics(t, PRAISE_TOPICS))
    df["pain_topics"] = full_text.map(lambda t: detect_topics(t, PAIN_TOPICS))
    df["competitor_brands_mentioned"] = full_text.map(detect_brands)
    df["extracted_quote_positive"] = full_text.map(lambda t: extract_quote(t, positive=True))
    df["extracted_quote_negative"] = full_text.map(lambda t: extract_quote(t, positive=False))

    out = Path("data/processed/injinji_reviews_cleaned.csv")
    df.to_csv(out, index=False)
    log_event("analyze", "INFO", f"Wrote cleaned CSV: {out} rows={len(df)} strict_valid={int(df['strict_valid'].sum())}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-csv", default="data/raw/injinji_reviews_raw.csv")
    ap.add_argument("--start-date", default="2025-04-27")
    ap.add_argument("--end-date", default="2026-04-27")
    args = ap.parse_args()
    analyze(args.raw_csv, args.start_date, args.end_date)


if __name__ == "__main__":
    main()
