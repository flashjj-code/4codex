from __future__ import annotations

import argparse

from .analyze_reviews import analyze
from .build_dashboard import build as build_dashboard
from .build_report import build as build_report
from .build_summary import build as build_summary
from .crawl_reviews import crawl
from .utils import ensure_dirs, log_event


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", default="product_inventory.csv")
    ap.add_argument("--start-date", default="2025-04-27")
    ap.add_argument("--end-date", default="2026-04-27")
    ap.add_argument("--max-pages", type=int, default=10)
    ap.add_argument("--max-reviews", type=int, default=100)
    ap.add_argument("--sleep", type=float, default=1.5)
    ap.add_argument("--no-crawl", action="store_true")
    ap.add_argument("--product-id", type=int, default=None)
    args = ap.parse_args()

    ensure_dirs()
    if not args.no_crawl:
        crawl(
            inventory_path=args.inventory,
            start_date=args.start_date,
            max_pages=args.max_pages,
            max_reviews=args.max_reviews,
            sleep_s=args.sleep,
            product_id=args.product_id,
        )
    else:
        log_event("pipeline", "INFO", "Skip crawling due to --no-crawl")

    analyze("data/raw/injinji_reviews_raw.csv", args.start_date, args.end_date)
    build_summary(args.inventory, "data/raw/injinji_reviews_raw.csv", "data/processed/injinji_reviews_cleaned.csv")
    build_dashboard("data/processed/injinji_reviews_cleaned.csv")
    build_report("data/processed/injinji_reviews_cleaned.csv")
    log_event("pipeline", "INFO", "Pipeline completed")


if __name__ == "__main__":
    main()
