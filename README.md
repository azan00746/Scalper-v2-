# eBay Store Scraper

Scrapes eBay search results, visits each listing page, extracts seller/store info,
filters by **sold-today count ≥ 20**, deduplicates by seller, and exports to **Excel**.

---

## Pipeline

| Step | What happens |
|------|-------------|
| 1 | You provide a keyword |
| 2 | Crawler paginates through eBay search results |
| 3 | Item URLs are extracted from each page |
| 4 | Each item page is visited (with concurrency) |
| 5 | Extracts: sold-today count, seller name, store URL, thumbnail |
| 6 | Discards stores with sold-today < 20 |
| 7 | Deduplicates — one row per unique seller |
| 8 | Saves results to `output/ebay_<keyword>_<timestamp>.xlsx` |

---

## Quick Start

```bash
# Interactive mode
python run.py

# Pass keyword directly
python run.py wireless earbuds
python run.py "phone cases"
```

---

## Config (top of `scraper.py`)

| Variable | Default | Description |
|----------|---------|-------------|
| `SOLD_THRESHOLD` | 20 | Minimum sold-today to keep |
| `MAX_PAGES` | 10 | Max search result pages |
| `CONCURRENCY` | 3 | Parallel item-page fetches |
| `HEADLESS` | True | Set False to watch browser |

---

## Output Columns

| Column | Description |
|--------|-------------|
| `item_url` | URL of the best listing for that seller |
| `seller_name` | eBay seller username |
| `store_url` | Direct link to the store (`/str/...`) |
| `thumbnail` | Image URL of the item |
| `sold_today` | Number sold (used for filtering) |

Results are saved in the `output/` folder.

---

## Requirements

```
requests
beautifulsoup4
playwright
pandas
openpyxl
fake-useragent
```

Install:
```bash
pip install requests beautifulsoup4 playwright pandas openpyxl fake-useragent
playwright install chromium
```
