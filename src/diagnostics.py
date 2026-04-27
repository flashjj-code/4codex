from __future__ import annotations

import argparse
from pathlib import Path

from bs4 import BeautifulSoup


def main() -> None:
    ap = argparse.ArgumentParser(description="Inspect cached AJAX html structure")
    ap.add_argument("html_path")
    args = ap.parse_args()

    p = Path(args.html_path)
    html = p.read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(html, "html.parser")
    print(f"file={p} bytes={len(html)}")
    print("top-level markers:")
    for sel in [".review-item", ".review-items li", "li.review", ".toolbar", ".pages", "form"]:
        print(sel, len(soup.select(sel)))
    print("text preview:")
    print(soup.get_text(" ", strip=True)[:1000])


if __name__ == "__main__":
    main()
