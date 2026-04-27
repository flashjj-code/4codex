from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .utils import LOG_PATH, ensure_dirs, log_event, split_multi_label


def safe_ratio(a: float, b: float) -> float:
    return float(a / b) if b else 0.0


def top_topics(series: pd.Series, n: int = 5) -> str:
    vals = []
    for cell in series.fillna("unknown"):
        vals.extend(split_multi_label(str(cell)))
    if not vals:
        return "unknown"
    vc = pd.Series(vals).value_counts().head(n)
    return "|".join([f"{k} ({v})" for k, v in vc.items()]) if not vc.empty else "unknown"


def representative_quote(df: pd.DataFrame, sentiment: str) -> str:
    s = df[df["sentiment"] == sentiment]
    if s.empty:
        return "unknown"
    col = "extracted_quote_positive" if sentiment == "positive" else "extracted_quote_negative"
    v = s[col].dropna()
    return v.iloc[0] if not v.empty else "unknown"


def aggregate(df_valid: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    if df_valid.empty:
        return pd.DataFrame(columns=keys + ["valid_reviews", "average_rating", "positive_ratio", "review_count", "negative_or_mixed_ratio", "top_praise_topics", "top_pain_topics", "representative_positive_quote", "representative_negative_quote"])
    rows = []
    for gkeys, g in df_valid.groupby(keys, dropna=False):
        if not isinstance(gkeys, tuple):
            gkeys = (gkeys,)
        valid_reviews = len(g)
        pos = (g["sentiment"] == "positive").sum()
        neg_mix = g["sentiment"].isin(["negative", "mixed"]).sum()
        rows.append(
            {**{k: v for k, v in zip(keys, gkeys)},
             "valid_reviews": valid_reviews,
             "average_rating": round(pd.to_numeric(g["rating_num"], errors="coerce").mean(), 3),
             "positive_ratio": round(safe_ratio(pos, valid_reviews), 4),
             "review_count": valid_reviews,
             "negative_or_mixed_ratio": round(safe_ratio(neg_mix, valid_reviews), 4),
             "top_praise_topics": top_topics(g["praise_topics"]),
             "top_pain_topics": top_topics(g["pain_topics"]),
             "representative_positive_quote": representative_quote(g, "positive"),
             "representative_negative_quote": representative_quote(g, "negative"),
             }
        )
    return pd.DataFrame(rows)


def build(inventory_csv: str, raw_csv: str, cleaned_csv: str) -> Path:
    ensure_dirs()
    inv = pd.read_csv(inventory_csv, dtype=str).fillna("unknown")
    raw = pd.read_csv(raw_csv, dtype=str).fillna("unknown") if Path(raw_csv).exists() else pd.DataFrame()
    cln = pd.read_csv(cleaned_csv, dtype=str).fillna("unknown") if Path(cleaned_csv).exists() else pd.DataFrame()

    if not cln.empty:
        cln["strict_valid"] = cln["strict_valid"].astype(str).str.lower().eq("true")
        cln["rating_num"] = pd.to_numeric(cln["rating_num"], errors="coerce")

    valid = cln[cln["strict_valid"]] if (not cln.empty and "strict_valid" in cln.columns) else pd.DataFrame(columns=cln.columns)
    series_summary = aggregate(valid, ["series"]) if not valid.empty else pd.DataFrame()
    length_summary = aggregate(valid, ["length"]) if not valid.empty else pd.DataFrame()
    product_summary = aggregate(valid, ["product_name", "product_id", "series", "length"]) if not valid.empty else pd.DataFrame()

    def explode_count(col: str, topn: int) -> pd.DataFrame:
        if valid.empty or col not in valid.columns:
            return pd.DataFrame(columns=[col, "count"])
        vals = []
        for c in valid[col].fillna("unknown"):
            vals.extend(split_multi_label(str(c)))
        if not vals:
            return pd.DataFrame(columns=[col, "count"])
        vc = pd.Series(vals).value_counts().head(topn).reset_index()
        vc.columns = [col, "count"]
        return vc

    competitor = explode_count("competitor_brands_mentioned", 50)
    praise = explode_count("praise_topics", 100)
    pain = explode_count("pain_topics", 100)
    log_df = pd.read_csv(LOG_PATH, dtype=str).fillna("unknown") if LOG_PATH.exists() else pd.DataFrame(columns=["ts_utc", "step", "level", "message"])

    out = Path("reports/injinji_customer_reviews_summary.xlsx")
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        inv.to_excel(xw, sheet_name="product_inventory", index=False)
        raw.to_excel(xw, sheet_name="raw_reviews", index=False)
        cln.to_excel(xw, sheet_name="cleaned_reviews", index=False)
        series_summary.to_excel(xw, sheet_name="series_summary", index=False)
        length_summary.to_excel(xw, sheet_name="length_summary", index=False)
        product_summary.to_excel(xw, sheet_name="product_summary", index=False)
        competitor.to_excel(xw, sheet_name="competitor_brands", index=False)
        praise.to_excel(xw, sheet_name="praise_topics", index=False)
        pain.to_excel(xw, sheet_name="pain_topics", index=False)
        log_df.to_excel(xw, sheet_name="collection_log", index=False)

    log_event("summary", "INFO", f"Wrote summary workbook: {out}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", default="product_inventory.csv")
    ap.add_argument("--raw-csv", default="data/raw/injinji_reviews_raw.csv")
    ap.add_argument("--cleaned-csv", default="data/processed/injinji_reviews_cleaned.csv")
    args = ap.parse_args()
    build(args.inventory, args.raw_csv, args.cleaned_csv)


if __name__ == "__main__":
    main()
