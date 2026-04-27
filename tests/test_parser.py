from src.crawl_reviews import parse_reviews


def test_parse_reviews_magento_like():
    html = """
    <ol class='review-items'>
      <li class='review-item'>
        <div class='review-title'>Great socks</div>
        <div class='rating-result'><span style='width:100%'></span></div>
        <div class='review-content'>Very comfortable and no blisters.</div>
        <span class='review-author'>by Alice</span>
        <span class='review-date'>April 20, 2026</span>
      </li>
    </ol>
    """
    product = {
        "product_url": "https://example.com/p.html",
        "product_name": "P",
        "product_id": "1",
        "series": "S",
        "length": "No-Show",
        "cushioning_weight": "Lightweight",
    }
    rows = parse_reviews(html, product, "https://example.com/ajax", 1)
    assert len(rows) == 1
    assert rows[0].rating == "5"
    assert rows[0].review_title == "Great socks"
    assert rows[0].reviewer_name.lower() == "alice"
