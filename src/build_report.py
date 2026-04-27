from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .utils import log_event, split_multi_label


def to_pct(v: float) -> str:
    return f"{v * 100:.1f}%"


def top_counts(valid: pd.DataFrame, col: str, n: int) -> list[tuple[str, int]]:
    vals = []
    for c in valid.get(col, pd.Series(dtype=str)).fillna("unknown"):
        vals.extend(split_multi_label(str(c)))
    if not vals:
        return []
    vc = pd.Series(vals).value_counts().head(n)
    return list(vc.items())


def build(cleaned_csv: str) -> Path:
    cln = pd.read_csv(cleaned_csv, dtype=str).fillna("unknown") if Path(cleaned_csv).exists() else pd.DataFrame()
    out = Path("reports/injinji_customer_reviews_report.md")
    if cln.empty:
        out.write_text("# Injinji Customer Reviews Report\n\n无可用数据。", encoding="utf-8")
        log_event("report", "WARNING", "No cleaned data, wrote empty report")
        return out

    cln["strict_valid"] = cln["strict_valid"].astype(str).str.lower().eq("true")
    cln["rating_num"] = pd.to_numeric(cln["rating_num"], errors="coerce")
    valid = cln[cln["strict_valid"]].copy()

    total_raw = len(cln)
    total_valid = len(valid)
    pos_ratio = (valid["sentiment"] == "positive").mean() if total_valid else 0.0
    negmix_ratio = valid["sentiment"].isin(["negative", "mixed"]).mean() if total_valid else 0.0
    avg_rating = valid["rating_num"].mean() if total_valid else 0.0

    series_stats = valid.groupby("series").agg(valid_reviews=("series", "size"), average_rating=("rating_num", "mean")).reset_index() if total_valid else pd.DataFrame()
    length_stats = valid.groupby("length").agg(valid_reviews=("length", "size"), average_rating=("rating_num", "mean")).reset_index() if total_valid else pd.DataFrame()
    product_stats = valid.groupby(["product_name", "product_id"]).agg(valid_reviews=("product_id", "size"), average_rating=("rating_num", "mean")).reset_index() if total_valid else pd.DataFrame()

    brands = top_counts(valid, "competitor_brands_mentioned", 10)
    praise = top_counts(valid, "praise_topics", 10)
    pain = top_counts(valid, "pain_topics", 10)

    lines = []
    lines.append("# Injinji Customer Reviews Report")
    lines.append("")
    lines.append("## 1. 结论前置")
    lines.append(f"- 官网评论 strict_valid 样本数：**{total_valid}**（时间窗：2025-04-27 至 2026-04-27）。")
    lines.append(f"- 正向比例（positive_ratio）：**{to_pct(pos_ratio)}**；负向+混合比例：**{to_pct(negmix_ratio)}**；平均评分：**{avg_rating:.2f}**。")
    lines.append("- 以下结论均基于官网公开评论样本；推测部分会单独标注。")

    lines.append("\n## 2. 数据采集概况")
    lines.append(f"- raw 评论记录数：{total_raw}。")
    lines.append(f"- strict_valid（过去12个月且可解析日期）记录数：{total_valid}。")
    lines.append("- 无日期评论保留在 raw/cleaned，但不计入 strict_valid。")

    lines.append("\n## 3. 产品系列维度分析")
    if series_stats.empty:
        lines.append("- 样本不足，无法形成 series 对比。")
    else:
        for _, r in series_stats.iterrows():
            lines.append(f"- {r['series']}: valid_reviews={int(r['valid_reviews'])}, average_rating={r['average_rating']:.2f}。")

    lines.append("\n## 4. 产品长度维度分析")
    if length_stats.empty:
        lines.append("- 样本不足，无法形成 length 对比。")
    else:
        for _, r in length_stats.iterrows():
            lines.append(f"- {r['length']}: valid_reviews={int(r['valid_reviews'])}, average_rating={r['average_rating']:.2f}。")
    unique_lengths = valid["length"].nunique() if total_valid else 0
    if unique_lengths <= 1 and (not valid.empty) and valid["length"].iloc[0] == "No-Show":
        lines.append("- 当前样本基本仅覆盖 No-Show，不能比较 Mini-Crew、Crew、Over the Calf。")

    lines.append("\n## 5. 产品维度分析")
    if product_stats.empty:
        lines.append("- 样本不足，无法形成 product 对比。")
    else:
        for _, r in product_stats.iterrows():
            lines.append(f"- {r['product_name']} (ID {r['product_id']}): valid_reviews={int(r['valid_reviews'])}, average_rating={r['average_rating']:.2f}。")

    lines.append("\n## 6. 竞争品牌提及分析")
    if not brands:
        lines.append("- 样本中未出现竞争品牌名。")
    else:
        for b, c in brands:
            lines.append(f"- {b}: {c}")

    lines.append("\n## 7. 优点主题和痛点主题分析")
    lines.append("- 优点主题 Top：")
    if praise:
        for t, c in praise:
            lines.append(f"  - {t}: {c}")
    else:
        lines.append("  - unknown")
    lines.append("- 痛点主题 Top：")
    if pain:
        for t, c in pain:
            lines.append(f"  - {t}: {c}")
    else:
        lines.append("  - unknown")

    lines.append("\n## 8. 对 Injinji 旗舰店客服、选品、商品详情页优化的建议")
    lines.append("- 官网评论样本结论：围绕高频痛点更新 FAQ 与尺码建议。")
    lines.append("- 推测：若“穿脱困难/脚趾贴合”高频，可在详情页增加穿戴演示图与尺码对照。")

    lines.append("\n## 9. 样本局限性和下一步采集计划")
    lines.append("- 仅采集公开 AJAX 评论区域，未覆盖站外渠道。")
    lines.append("- 若后续加入更多 product_id，可进行系列/长度更充分比较。")
    lines.append("- 如遇 403/429/验证码，应停止并人工复核。")

    out.write_text("\n".join(lines), encoding="utf-8")
    log_event("report", "INFO", f"Wrote report: {out}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cleaned-csv", default="data/processed/injinji_reviews_cleaned.csv")
    args = ap.parse_args()
    build(args.cleaned_csv)


if __name__ == "__main__":
    main()
