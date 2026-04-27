from __future__ import annotations

import argparse
import hashlib
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
import requests
from bs4 import BeautifulSoup

from .utils import ensure_dirs, log_event, normalize_spaces

BASE_AJAX = "https://www.injinji.com/review/product/listAjax/id/{product_id}/?p={page}"
ANTI_BOT_TOKENS = ["captcha", "cloudflare", "attention required", "cf-chl", "please verify"]


@dataclass
class ReviewRecord:
    source_url: str
    product_name: str
    product_id: int
    series: str
    length: str
    cushioning_weight: str
    ajax_url: str
    page: int
    review_date: str
    rating: str
    review_title: str
    review_body: str
    reviewer_name: str
    verified_purchase: str
    helpful_votes: str
    raw_review_text: str


def parse_rating_from_node(node) -> str:
    candidates = []
    for el in node.select(".rating-result span, .rating-box .rating, [style*='width']"):
        style = el.get("style", "")
        m = re.search(r"(\d{1,3})\s*%", style)
        if m:
            pct = int(m.group(1))
            return str(max(1, min(5, round(pct / 20))))
    txt = node.get_text(" ", strip=True)
    m = re.search(r"(\d(?:\.\d)?)\s*(?:out of|/|stars?)\s*5", txt, flags=re.I)
    if m:
        return str(round(float(m.group(1))))
    m2 = re.search(r"(\d)\s*star", txt, flags=re.I)
    if m2:
        return m2.group(1)
    return "unknown"


def parse_review_date(node) -> str:
    selectors = [
        ".review-date",
        "time",
        ".date",
        "[itemprop='datePublished']",
        ".review-details .date",
    ]
    for sel in selectors:
        el = node.select_one(sel)
        if el:
            return normalize_spaces(el.get_text(" ", strip=True)) or "unknown"
    txt = node.get_text(" ", strip=True)
    m = re.search(r"([A-Z][a-z]{2,9}\s+\d{1,2},\s+\d{4})", txt)
    return m.group(1) if m else "unknown"


def parse_reviewer(node) -> str:
    for sel in [".review-author", ".review-by", ".nickname", "[itemprop='author']", ".author"]:
        el = node.select_one(sel)
        if el:
            t = normalize_spaces(el.get_text(" ", strip=True))
            t = re.sub(r"^by\s+", "", t, flags=re.I)
            return t or "unknown"
    txt = node.get_text(" ", strip=True)
    m = re.search(r"by\s+([A-Za-z0-9_\-\. ]{2,40})", txt, flags=re.I)
    return normalize_spaces(m.group(1)) if m else "unknown"


def parse_title_body(node) -> Tuple[str, str]:
    title = "unknown"
    body = "unknown"
    for sel in [".review-title", ".summary", "h3", "h4", "strong"]:
        el = node.select_one(sel)
        if el:
            t = normalize_spaces(el.get_text(" ", strip=True))
            if len(t) > 2:
                title = t
                break
    for sel in [".review-content", ".description", ".detail", ".content", "p"]:
        el = node.select_one(sel)
        if el:
            b = normalize_spaces(el.get_text(" ", strip=True))
            if len(b) > 8:
                body = b
                break
    if body == "unknown":
        raw = normalize_spaces(node.get_text(" ", strip=True))
        body = raw if raw else "unknown"
    return title, body


def extract_review_blocks(soup: BeautifulSoup):
    selectors = [
        ".review-item",
        ".review-items li",
        "li.review",
        ".reviews .item",
        ".review-list .item",
        "[itemprop='review']",
    ]
    for sel in selectors:
        nodes = soup.select(sel)
        if len(nodes) >= 1:
            return nodes
    # fallback: look for repeated blocks containing rating/date cues
    all_li = soup.select("li")
    candidates = [n for n in all_li if re.search(r"star|rating|review", n.get_text(" ", strip=True), re.I)]
    return candidates


def parse_reviews(html: str, product: Dict, ajax_url: str, page: int) -> List[ReviewRecord]:
    soup = BeautifulSoup(html, "html.parser")
    blocks = extract_review_blocks(soup)
    records: List[ReviewRecord] = []
    for node in blocks:
        raw_text = normalize_spaces(node.get_text(" ", strip=True))
        if len(raw_text) < 15:
            continue
        title, body = parse_title_body(node)
        record = ReviewRecord(
            source_url=product["product_url"],
            product_name=product["product_name"],
            product_id=int(product["product_id"]),
            series=product.get("series", "unknown"),
            length=product.get("length", "unknown"),
            cushioning_weight=product.get("cushioning_weight", "unknown"),
            ajax_url=ajax_url,
            page=page,
            review_date=parse_review_date(node),
            rating=parse_rating_from_node(node),
            review_title=title,
            review_body=body,
            reviewer_name=parse_reviewer(node),
            verified_purchase="unknown",
            helpful_votes="unknown",
            raw_review_text=raw_text,
        )
        records.append(record)
    return records


def is_access_blocked(resp: requests.Response) -> Optional[str]:
    if resp.status_code in (403, 429):
        return f"HTTP {resp.status_code}"
    lower = resp.text.lower()
    for tok in ANTI_BOT_TOKENS:
        if tok in lower:
            return f"anti-bot marker: {tok}"
    if "login" in lower and "review" not in lower and len(resp.text) < 5000:
        return "possible login gate"
    return None


def parse_date_loose(v: str) -> Optional[datetime]:
    if not v or v == "unknown":
        return None
    for fmt in ["%B %d, %Y", "%b %d, %Y", "%m/%d/%Y", "%Y-%m-%d"]:
        try:
            return datetime.strptime(v.strip(), fmt)
        except ValueError:
            pass
    return None


def crawl(inventory_path: str, start_date: str, max_pages: int, max_reviews: int, sleep_s: float, product_id: Optional[int]) -> Path:
    ensure_dirs()
    inv = pd.read_csv(inventory_path, dtype=str).fillna("unknown")
    if product_id is not None:
        inv = inv[inv["product_id"].astype(str) == str(product_id)]
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    out_rows = []
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; injinji-reviews-research/1.0)"})

    for _, prod in inv.iterrows():
        pid = int(prod["product_id"])
        log_event("crawl", "INFO", f"Start product_id={pid} name={prod['product_name']}")
        seen_hashes = set()
        consecutive_no_new = 0
        total_for_product = 0

        for page in range(1, max_pages + 1):
            ajax_url = BASE_AJAX.format(product_id=pid, page=page)
            time.sleep(sleep_s)
            try:
                resp = session.get(ajax_url, timeout=30)
            except requests.RequestException as e:
                log_event("crawl", "ERROR", f"Request failed {ajax_url}: {e}")
                break

            cache_path = Path(f"data/html_cache/{pid}_p{page}.html")
            cache_path.write_text(resp.text, encoding="utf-8")
            log_event("crawl", "INFO", f"Cached {cache_path}")

            blocked_reason = is_access_blocked(resp)
            if blocked_reason:
                log_event("crawl", "ERROR", f"Stop due to access restriction at {ajax_url}: {blocked_reason}")
                break
            if resp.status_code >= 400:
                log_event("crawl", "ERROR", f"HTTP error {resp.status_code} at {ajax_url}")
                break

            reviews = parse_reviews(resp.text, prod.to_dict(), ajax_url, page)
            if not reviews:
                log_event("crawl", "INFO", f"No review blocks at product_id={pid} page={page}; stop product")
                break

            new_count = 0
            page_dates = []
            for r in reviews:
                h = hashlib.md5(f"{r.reviewer_name}|{r.review_title}|{r.review_body}".encode("utf-8")).hexdigest()
                if h in seen_hashes:
                    continue
                seen_hashes.add(h)
                new_count += 1
                total_for_product += 1
                out_rows.append(r.__dict__)
                dt = parse_date_loose(r.review_date)
                if dt:
                    page_dates.append(dt)
                if total_for_product >= max_reviews:
                    log_event("crawl", "INFO", f"Reached max_reviews={max_reviews} for product_id={pid}")
                    break
            if total_for_product >= max_reviews:
                break

            if new_count == 0:
                consecutive_no_new += 1
            else:
                consecutive_no_new = 0

            if consecutive_no_new >= 2:
                log_event("crawl", "INFO", f"Two consecutive pages no new reviews for product_id={pid}; stop")
                break

            if page_dates and all(d < start_dt for d in page_dates):
                log_event("crawl", "INFO", f"All parsed dates in page {page} older than {start_date}; stop product_id={pid}")
                break

        log_event("crawl", "INFO", f"Finished product_id={pid}, collected={total_for_product}")

    out_path = Path("data/raw/injinji_reviews_raw.csv")
    cols = [
        "source_url",
        "product_name",
        "product_id",
        "series",
        "length",
        "cushioning_weight",
        "ajax_url",
        "page",
        "review_date",
        "rating",
        "review_title",
        "review_body",
        "reviewer_name",
        "verified_purchase",
        "helpful_votes",
        "raw_review_text",
    ]
    pd.DataFrame(out_rows, columns=cols).fillna("unknown").to_csv(out_path, index=False)
    log_event("crawl", "INFO", f"Wrote raw CSV: {out_path} rows={len(out_rows)}")
    return out_path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", default="product_inventory.csv")
    ap.add_argument("--start-date", default="2025-04-27")
    ap.add_argument("--max-pages", type=int, default=10)
    ap.add_argument("--max-reviews", type=int, default=100)
    ap.add_argument("--sleep", type=float, default=1.5)
    ap.add_argument("--product-id", type=int, default=None)
    args = ap.parse_args()

    crawl(
        inventory_path=args.inventory,
        start_date=args.start_date,
        max_pages=args.max_pages,
        max_reviews=args.max_reviews,
        sleep_s=args.sleep,
        product_id=args.product_id,
    )


if __name__ == "__main__":
    main()
