# Injinji 官网 Customer Reviews 采集与分析项目

## 1) 安装依赖
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2) 运行采集 + 分析全流程
```bash
python -m src.pipeline \
  --inventory product_inventory.csv \
  --start-date 2025-04-27 \
  --end-date 2026-04-27 \
  --max-pages 10 \
  --max-reviews 100 \
  --sleep 1.5
```

## 3) 只用已有 raw 数据分析（跳过抓取）
```bash
python -m src.pipeline --no-crawl
```

## 4) 添加新产品
编辑 `product_inventory.csv` 新增一行，至少填写：
- product_name
- product_url
- product_id（必须能从公开页面源码或评论链接可靠确认）
- series
- length
- cushioning_weight

其余字段可填 `unknown`。

## 5) 403 / 429 / 验证码 / 接口失效处理
- 脚本检测到 `403`、`429`、验证码/Cloudflare/登录提示后会立即停止该产品采集并写入 `collection_log`。
- 不会尝试绕过访问限制。
- 排查时可查看缓存：`data/html_cache/{product_id}_p{page}.html`。
- 可运行：
```bash
python -m src.diagnostics data/html_cache/2692_p1.html
```

## 6) 数据字段说明
### `product_inventory.csv`
- product_name, product_url, product_id, series, length, cushioning_weight
- site_rating, site_review_count, priority, notes

### `data/raw/injinji_reviews_raw.csv`
- source_url, product_name, product_id, series, length, cushioning_weight
- ajax_url, page
- review_date, rating, review_title, review_body, reviewer_name
- verified_purchase, helpful_votes, raw_review_text

### `data/processed/injinji_reviews_cleaned.csv`
在 raw 字段基础上新增：
- review_date_parsed, review_date_iso
- rating_num
- strict_valid（是否在 2025-04-27 至 2026-04-27 且有可解析日期）
- sentiment
- praise_topics, pain_topics
- competitor_brands_mentioned
- extracted_quote_positive, extracted_quote_negative

## 7) 合规声明
本项目仅采集公开网页可访问内容；不绕过登录、验证码、付费墙或反爬限制；遇到限制即停止并记录。
