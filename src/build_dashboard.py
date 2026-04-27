from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import plotly.express as px
from plotly.subplots import make_subplots

from .utils import log_event, split_multi_label


def metric_table(valid: pd.DataFrame, key: str) -> pd.DataFrame:
    if valid.empty:
        return pd.DataFrame(columns=[key, "positive_ratio", "review_count", "negative_or_mixed_ratio"])
    g = valid.groupby(key)
    out = pd.DataFrame({
        key: g.size().index,
        "review_count": g.size().values,
        "positive_ratio": (g["sentiment"].apply(lambda s: (s == "positive").mean()).values),
        "negative_or_mixed_ratio": (g["sentiment"].apply(lambda s: s.isin(["negative", "mixed"]).mean()).values),
    })
    return out


def explode_top(valid: pd.DataFrame, col: str, n: int) -> pd.DataFrame:
    vals = []
    for c in valid.get(col, pd.Series(dtype=str)).fillna("unknown"):
        vals.extend(split_multi_label(str(c)))
    if not vals:
        return pd.DataFrame({col: [], "count": []})
    vc = pd.Series(vals).value_counts().head(n).reset_index()
    vc.columns = [col, "count"]
    return vc


def build(cleaned_csv: str) -> Path:
    cln = pd.read_csv(cleaned_csv, dtype=str).fillna("unknown") if Path(cleaned_csv).exists() else pd.DataFrame()
    if cln.empty:
        out = Path("reports/injinji_customer_reviews_dashboard.html")
        out.write_text("<html><body><h1>No data available</h1></body></html>", encoding="utf-8")
        log_event("dashboard", "WARNING", "No cleaned data, wrote empty dashboard")
        return out

    cln["strict_valid"] = cln["strict_valid"].astype(str).str.lower().eq("true")
    valid = cln[cln["strict_valid"]].copy()

    series_df = metric_table(valid, "series")
    length_df = metric_table(valid, "length")
    brand_df = explode_top(valid, "competitor_brands_mentioned", 10)
    praise_df = explode_top(valid, "praise_topics", 15)
    pain_df = explode_top(valid, "pain_topics", 15)

    figs = []
    figs.append(px.bar(series_df, x="series", y=["positive_ratio", "negative_or_mixed_ratio"], barmode="group", title="Series 对比：口碑与负面比例"))
    figs.append(px.bar(series_df, x="series", y="review_count", title="Series 对比：评论量"))
    figs.append(px.bar(length_df, x="length", y=["positive_ratio", "negative_or_mixed_ratio"], barmode="group", title="Length 对比：口碑与负面比例"))
    figs.append(px.bar(length_df, x="length", y="review_count", title="Length 对比：评论量"))
    figs.append(px.bar(brand_df, x="competitor_brands_mentioned", y="count", title="竞争品牌提及 Top 10"))
    figs.append(px.bar(praise_df, x="praise_topics", y="count", title="优点主题 Top 15"))
    figs.append(px.bar(pain_df, x="pain_topics", y="count", title="痛点主题 Top 15"))

    html_parts = ["<html><head><meta charset='utf-8'><title>Injinji Reviews Dashboard</title></head><body>"]
    html_parts.append("<h1>Injinji Customer Reviews Dashboard</h1>")
    for fig in figs:
        html_parts.append(fig.to_html(include_plotlyjs="cdn", full_html=False))
    html_parts.append("</body></html>")

    out = Path("reports/injinji_customer_reviews_dashboard.html")
    out.write_text("\n".join(html_parts), encoding="utf-8")
    log_event("dashboard", "INFO", f"Wrote dashboard: {out}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cleaned-csv", default="data/processed/injinji_reviews_cleaned.csv")
    args = ap.parse_args()
    build(args.cleaned_csv)


if __name__ == "__main__":
    main()
