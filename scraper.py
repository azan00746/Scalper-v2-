# -*- coding: utf-8 -*-
"""
eBay Scraper v3 -- Anti-Detection via Homepage Warm-Up
Steps:
  1. Keyword input
  2. Warm up session (load homepage -> use search bar -> paginate)
  3. Extract item URLs  (selector: a[href*="/itm/"])
  4. Visit each item page (same browser session)
  5. Extract: sold count, seller name, store URL, thumbnail
  6. Filter: sold >= SOLD_THRESHOLD
  7. Deduplicate by seller
  8. Export to styled Excel
"""

import asyncio
import json
import re
import sys
import random
import os
from datetime import datetime
from pathlib import Path

import pandas as pd
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout

os.environ.setdefault("PYTHONUTF8", "1")

# ─── CONFIG ───────────────────────────────────────────────────────────────────
SOLD_THRESHOLD = 1            # min sold count to keep
MAX_PAGES      = 50            # max search result pages
CONCURRENCY    = 2             # parallel item fetches (keep low!)
HEADLESS       = True          # False = watch the browser
EBAY_DOMAIN    = "www.ebay.co.uk"
SCAN_STORES    = True          # Scan seller stores for other SOLD TODAY items
MAX_STORE_ITEMS = 100         # Max items to check per store scan
OUTPUT_DIR     = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)
# ─────────────────────────────────────────────────────────────────────────────

NEXT_PAGE_URL_WITH_KEYWORD = "https://{domain}/sch/i.html?_nkw={query}&_pgn={page}&_ipg=60&_cid={category}"
NEXT_PAGE_URL_CATEGORY_ONLY = "https://{domain}/sch/i.html?_nkw=&_pgn={page}&_ipg=60&_cid={category}"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


# ─── Logging ──────────────────────────────────────────────────────────────────
LOG_SUBSCRIBERS = []

def log(msg, level="INFO"):
    ts = datetime.now().strftime("%H:%M:%S")
    tags = {"INFO": "[i]", "OK": "[OK]", "WARN": "[!]", "ERR": "[X]", "STEP": ">>>"}
    formatted_msg = f"[{ts}] {tags.get(level,'   ')} {msg}"
    print(formatted_msg, flush=True)
    for sub in LOG_SUBSCRIBERS:
        try:
            sub(formatted_msg, level)
        except Exception:
            pass


async def rdelay(a=1.0, b=2.5):
    await asyncio.sleep(random.uniform(a, b))


# ─── Browser setup ────────────────────────────────────────────────────────────
async def build_browser(pw):
    """Launch real Chrome with stealth. Falls back to Chromium."""
    from playwright_stealth import Stealth
    stealth = Stealth()

    launch_args = [
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-blink-features=AutomationControlled",
        "--window-size=1366,768",
    ]
    try:
        browser = await pw.chromium.launch(
            channel="chrome", headless=HEADLESS, args=launch_args
        )
        log("Browser: real Chrome", "INFO")
    except Exception:
        browser = await pw.chromium.launch(headless=HEADLESS, args=launch_args)
        log("Browser: bundled Chromium", "INFO")

    ctx = await browser.new_context(
        user_agent=UA,
        viewport={"width": 1366, "height": 768},
        locale="en-GB",
        extra_http_headers={"Accept-Language": "en-GB,en;q=0.9"},
    )
    return browser, ctx, stealth


async def new_stealth_page(ctx, stealth):
    page = await ctx.new_page()
    await stealth.apply_stealth_async(page)
    return page


# ─── STEP 2 & 3: Warm-up + crawl search pages ─────────────────────────────────
async def crawl_search(ctx, stealth, keyword: str, category: str = "", url: str = "", max_pages: int = MAX_PAGES) -> list:
    if url:
        search_info = f"URL"
    elif keyword:
        search_info = f"'{keyword}'"
    else:
        search_info = f"all items in category"
    log(f"Starting search: {search_info}", "STEP")
    item_urls = []
    page = await new_stealth_page(ctx, stealth)

    # ── Warm up: load homepage first ──────────────────────────────────────
    log("Warming up via eBay homepage...")
    await page.goto(f"https://{EBAY_DOMAIN}/", wait_until="domcontentloaded", timeout=30_000)
    await rdelay(2, 3)

    # ── Page 1: Load the search/category page
    if url:
        # Direct URL provided
        log("  Loading direct URL", "OK")
        target_url = url if url.startswith("http") else f"https://{EBAY_DOMAIN}{url}"
        await page.goto(target_url, wait_until="domcontentloaded", timeout=30_000, referer=f"https://{EBAY_DOMAIN}/")
    elif keyword:
        # Search with keyword
        search_box = await page.query_selector("input#gh-ac")
        if search_box:
            await search_box.click()
            await rdelay(0.3, 0.7)
            await page.keyboard.type(keyword, delay=random.randint(60, 120))
            await rdelay(0.3, 0.6)
            await page.keyboard.press("Enter")
            log("  Submitted search via search bar", "OK")
            # Wait for search results to fully load
            try:
                await page.wait_for_load_state("domcontentloaded", timeout=20_000)
            except Exception:
                pass
            # Also wait for at least one item link to appear
            try:
                await page.wait_for_selector('a[href*="/itm/"]', timeout=15_000)
            except Exception:
                log("  No /itm/ links appeared after search — trying direct URL", "WARN")
                await page.goto(
                    NEXT_PAGE_URL_WITH_KEYWORD.format(domain=EBAY_DOMAIN, query=keyword.replace(" ", "+"), page=1, category=category),
                    wait_until="domcontentloaded", timeout=30_000
                )
        else:
            log("  Search bar not found, using direct URL", "WARN")
            await page.goto(
                NEXT_PAGE_URL_WITH_KEYWORD.format(domain=EBAY_DOMAIN, query=keyword.replace(" ", "+"), page=1, category=category),
                wait_until="domcontentloaded", timeout=30_000
            )
    else:
        # Category browsing - stay on the homepage and click a category link if available,
        # or navigate directly with proper referrer
        log("  Browsing category directly (no keyword)", "OK")
        await page.goto(
            NEXT_PAGE_URL_CATEGORY_ONLY.format(domain=EBAY_DOMAIN, page=1, category=category),
            wait_until="domcontentloaded", timeout=30_000,
            referer=f"https://{EBAY_DOMAIN}/"
        )
    
    # Wait a bit and scroll to load lazy-loaded items (with error handling)
    await rdelay(2, 3)
    
    # Try to scroll with error handling
    try:
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await rdelay(1.5, 2.5)
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await rdelay(1.5, 2.5)
        await page.evaluate("window.scrollTo(0, 0)")  # Scroll back to top to see items
        await rdelay(0.5, 1)
    except Exception as e:
        log(f"  Scroll error (continuing anyway): {str(e)[:50]}", "WARN")
    urls = await _extract_itm_links(page)
    log(f"  Page 1: {len(urls)} items", "OK")
    item_urls.extend(urls)

    # ── Pages 2..max_pages: click Next or use URL ──────────────────────────
    for page_num in range(2, max_pages + 1):
        if len(urls) == 0:
            break
        next_btn = await page.query_selector("a.pagination__next")
        if not next_btn:
            log("  No next page.", "INFO")
            break

        log(f"  Loading page {page_num}...")
        try:
            await next_btn.click()
            await page.wait_for_load_state("domcontentloaded", timeout=30_000)
            await rdelay(2.0, 3.5)
        except PlaywrightTimeout:
            log(f"  Timeout on page {page_num}", "WARN")
            break

        urls = await _extract_itm_links(page)
        log(f"  Page {page_num}: {len(urls)} items", "OK")
        item_urls.extend(urls)

    await page.close()
    item_urls = list(dict.fromkeys(item_urls))
    log(f"Total unique items: {len(item_urls)}", "OK")
    return item_urls


async def _extract_itm_links(page) -> list:
    """Extract and clean /itm/ hrefs from the current search results page."""
    try:
        # Try multiple selectors to find items
        hrefs = []
        
        # Primary selector
        try:
            hrefs = await page.eval_on_selector_all(
                'a[href*="/itm/"]',
                "els => els.map(e => e.href)"
            )
        except Exception:
            pass
        
        # Fallback selectors
        if not hrefs:
            try:
                hrefs = await page.eval_on_selector_all(
                    'div[data-component-type="s-search-result"] a',
                    "els => els.filter(e => e.href.includes('/itm/')).map(e => e.href)"
                )
            except Exception:
                pass
        
        if not hrefs:
            try:
                hrefs = await page.eval_on_selector_all(
                    'a.s-item__link',
                    "els => els.map(e => e.href)"
                )
            except Exception:
                pass
        
        cleaned = list(dict.fromkeys(h.split("?")[0] for h in hrefs if h and "/itm/" in h))
        if cleaned:
            log(f"    (Extracted {len(cleaned)} unique item URLs)", "INFO")
        return cleaned
    except Exception as e:
        log(f"    Error extracting items: {e}", "WARN")
        return []


# ─── STEP 4 & 5: Item page data extraction ────────────────────────────────────
def _parse_json_ld(html: str) -> dict:
    """Parse eBay's embedded JSON-LD structured data for reliable field extraction."""
    out = {}
    for m in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html, re.DOTALL | re.IGNORECASE
    ):
        try:
            d = json.loads(m.group(1))
            if not isinstance(d, dict):
                continue
            if d.get("@type") == "Product":
                out["name"] = d.get("name")
                img = d.get("image")
                out["thumbnail"] = (img[0] if isinstance(img, list) and img else img) or None
                seller = d.get("offers", {})
                if isinstance(seller, dict):
                    s = seller.get("seller", {})
                    out["seller_name"] = s.get("name") if isinstance(s, dict) else None
        except Exception:
            pass
    return out


async def extract_item(ctx, stealth, url: str) -> dict | None:
    page = await new_stealth_page(ctx, stealth)
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await rdelay(0.8, 1.8)

        title = await page.title()
        if "went wrong" in title.lower() or title.strip() == "":
            log(f"  Blocked/error page: {url}", "WARN")
            return None

        # Check for floating thumbnail badge with "SOLD TODAY" text specifically
        # (filters out "IN X BASKETS" and other badge types)
        sold_today = 0
        found_sold_today_badge = False
        
        try:
            # Try multiple selectors to find the badge
            badge_selectors = [
                'div.ux-image-carousel-item span.badge-overlay',
                'div.ux-image-carousel-item .badge-overlay',
                'div.ux-image-carousel-item [class*="badge"]',
                '.ux-image-carousel-item .BOLD',  # eBay sometimes uses BOLD class
                'div[data-testid*="image"] [class*="badge"]',
                'span:has-text("SOLD TODAY")',
                'div.ux-image-carousel-item span',
            ]
            
            badge_element = None
            badge_text = ""
            
            for selector in badge_selectors:
                try:
                    badge_element = await page.query_selector(selector)
                    if badge_element:
                        try:
                            badge_text = await badge_element.inner_text()
                            if badge_text.strip():
                                log(f"    Selector '{selector}' found: '{badge_text.strip()}'", "INFO")
                                break
                        except:
                            pass
                except:
                    pass
            
            if badge_element and badge_text:
                # Check if it contains "SOLD TODAY"
                if "SOLD TODAY" in badge_text.upper():
                    match = re.search(r'(\d+)', badge_text)
                    if match:
                        sold_today = int(match.group(1))
                        found_sold_today_badge = True
                        log(f"    ✓ 'SOLD TODAY' badge: {sold_today}", "OK")
                else:
                    log(f"    ✗ Badge found but NOT 'SOLD TODAY' (has: '{badge_text.strip()}')", "WARN")
            else:
                log(f"    ✗ No badge element found", "WARN")
            
        except Exception as e:
            log(f"  Badge error: {str(e)[:80]}", "WARN")
        
        # Strict filter: ONLY items with explicit "SOLD TODAY" badge AND >= 10
        if not found_sold_today_badge:
            log(f"  Filtered: does not have 'SOLD TODAY' badge", "WARN")
            await page.close()
            return None
        
        if sold_today < 1:
            log(f"  Filtered: SOLD TODAY shows {sold_today} (need >= 1)", "WARN")
            await page.close()
            return None

        await page.evaluate("window.scrollTo(0, 600)")
        await asyncio.sleep(0.6)

        html = await page.content()
        data = {
            "item_url":    url,
            "seller_name": None,
            "store_url":   None,
            "thumbnail":   None,
            "sold_today":  sold_today,
        }

        # JSON-LD (most reliable)
        jld = _parse_json_ld(html)
        data["seller_name"] = jld.get("seller_name")
        data["thumbnail"]   = jld.get("thumbnail")

        # DOM fallbacks for seller name
        if not data["seller_name"]:
            for sel in [
                'span.mbg-nw',
                'a[data-testid="str-title"]',
                'a[href*="/usr/"]',
                '.x-sellercard-atf__info__about-seller a',
            ]:
                el = await page.query_selector(sel)
                if el:
                    t = (await el.inner_text()).strip()
                    if t:
                        data["seller_name"] = t
                        break

        # Store URL
        for sel in ['a[href*="/str/"]', 'a[data-testid="str-title"]']:
            el = await page.query_selector(sel)
            if el:
                href = await el.get_attribute("href") or ""
                if href:
                    data["store_url"] = href if href.startswith("http") else f"https://{EBAY_DOMAIN}{href}"
                    break
        if not data["store_url"]:
            el = await page.query_selector('a[href*="/usr/"]')
            if el:
                href = await el.get_attribute("href") or ""
                data["store_url"] = href if href.startswith("http") else f"https://{EBAY_DOMAIN}{href}"

        if data["store_url"]:
            seller = data.get("seller_name") or "Unknown Seller"
            log(f"New store detected: {seller} URL: {data['store_url']}", "STORE")

        # Thumbnail DOM fallback
        if not data["thumbnail"]:
            for sel in [
                'div.ux-image-carousel-item.active img',
                'div.ux-image-carousel-item img',
                '#icImg',
                'img[src*="ebayimg"]',
            ]:
                el = await page.query_selector(sel)
                if el:
                    src = await el.get_attribute("src") or await el.get_attribute("data-src") or ""
                    if "ebayimg" in src:
                        data["thumbnail"] = src
                        break

        return data

    except PlaywrightTimeout:
        log(f"  Timeout: {url}", "WARN")
        return None
    except Exception as e:
        log(f"  Error ({url[:60]}): {e}", "ERR")
        return None
    finally:
        await page.close()


# ─── Scrape store for other SOLD TODAY items ─────────────────────────────────
async def scrape_store_for_sold_today_items(ctx, stealth, store_url: str, max_store_items: int = 100) -> list:
    """Scan a seller's store for items with SOLD TODAY badge"""
    if not store_url:
        return []
    
    log(f"    🏪 Scanning store for other SOLD TODAY items...", "INFO")
    page = await new_stealth_page(ctx, stealth)
    found_items = []
    scanned_count = 0
    
    try:
        await page.goto(store_url, wait_until="domcontentloaded", timeout=30_000)
        await rdelay(1.5, 2.5)
        
        # Scroll to load lazy-loaded items
        try:
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await rdelay(1.5, 2.0)
            await page.evaluate("window.scrollTo(0, 0)")
            await rdelay(0.5, 1.0)
        except Exception:
            pass
        
        # Extract all item links from the store
        item_links = await _extract_itm_links(page)
        log(f"      Found {len(item_links)} items in store, checking for SOLD TODAY badges...", "INFO")
        
        # For each item, check if it has SOLD TODAY badge (limit to avoid too many requests)
        for item_url in item_links[:max_store_items]:
            scanned_count += 1
            try:
                item_data = await extract_item(ctx, stealth, item_url)
                if item_data:
                    # Mark as store-found item
                    item_data["source"] = "store_scan"
                    found_items.append(item_data)
            except Exception as e:
                log(f"      Error checking item: {str(e)[:40]}", "WARN")
                continue
        
        if found_items:
            log(f"      ✓ Found {len(found_items)} items with SOLD TODAY in store", "OK")
        
    except PlaywrightTimeout:
        log(f"      Timeout scanning store", "WARN")
    except Exception as e:
        log(f"      Error scanning store: {str(e)[:60]}", "WARN")
    finally:
        await page.close()
    
    return found_items


# ─── Concurrent item fetcher (with store scanning) ───────────────────────────
async def fetch_all(ctx, stealth, urls: list, scan_stores: bool = True) -> list:
    results = []
    scanned_stores = set()  # Track which stores we've already scanned
    sem = asyncio.Semaphore(CONCURRENCY)
    total = len(urls)

    async def one(url, idx):
        async with sem:
            log(f"  [{idx}/{total}] {url}")
            r = await extract_item(ctx, stealth, url)
            if r:
                # Mark as initial search result
                r["source"] = "initial_search"
                results.append(r)
                
                # If item has SOLD TODAY badge and we should scan stores
                if scan_stores and r.get("store_url") and r.get("store_url") not in scanned_stores:
                    store_url = r.get("store_url")
                    scanned_stores.add(store_url)
                    
                    # Scan the store for other SOLD TODAY items
                    store_items = await scrape_store_for_sold_today_items(ctx, stealth, store_url)
                    if store_items:
                        results.extend(store_items)
                        log(f"    Added {len(store_items)} items from store scan", "OK")

    await asyncio.gather(*[one(u, i + 1) for i, u in enumerate(urls)])
    return results


# ─── STEP 6 & 7: Filter + Deduplicate ────────────────────────────────────────
def filter_dedupe(records: list) -> dict:
    """Filter records and separate by source (initial search vs store scan)"""
    if not records:
        return {"initial": pd.DataFrame(), "store": pd.DataFrame()}
    
    df = pd.DataFrame(records)
    log(f"Total scraped: {len(df)}", "INFO")
    
    # Separate by source
    initial_items = df[df["source"] == "initial_search"].copy() if "source" in df.columns else df.copy()
    store_items = df[df["source"] == "store_scan"].copy() if "source" in df.columns else pd.DataFrame()
    
    # Filter by sold threshold
    initial_items = initial_items[initial_items["sold_today"] >= SOLD_THRESHOLD].copy()
    store_items = store_items[store_items["sold_today"] >= SOLD_THRESHOLD].copy()
    
    log(f"After filter (>= {SOLD_THRESHOLD} sold):", "INFO")
    log(f"  Initial search items: {len(initial_items)}", "OK")
    log(f"  Store scan items: {len(store_items)}", "OK")
    
    # Deduplicate by seller (keep highest sold_today per seller)
    if not initial_items.empty:
        initial_items = (
            initial_items.sort_values("sold_today", ascending=False)
              .drop_duplicates(subset=["seller_name"])
              .reset_index(drop=True)
        )
    
    if not store_items.empty:
        store_items = (
            store_items.sort_values("sold_today", ascending=False)
              .drop_duplicates(subset=["seller_name"])
              .reset_index(drop=True)
        )
    
    log(f"After deduplication by seller:", "INFO")
    log(f"  Unique initial search stores: {len(initial_items)}", "OK")
    log(f"  Unique store scan items: {len(store_items)}", "OK")
    
    return {"initial": initial_items, "store": store_items}


# ─── STEP 8: Excel export ─────────────────────────────────────────────────────
def save_excel(df_dict: dict, keyword: str) -> Path:
    """Save both initial search and store scan results to separate sheets"""
    from openpyxl.styles import Font, PatternFill, Alignment
    
    initial_df = df_dict.get("initial", pd.DataFrame())
    store_df = df_dict.get("store", pd.DataFrame())
    
    safe = re.sub(r"[^\w\s-]", "", keyword).strip().replace(" ", "_")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = OUTPUT_DIR / f"ebay_{safe}_{ts}.xlsx"

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        # Sheet 1: Initial Search Results
        if not initial_df.empty:
            initial_df_export = initial_df.reindex(columns=["sold_today", "seller_name", "store_url", "item_url", "thumbnail"])
            initial_df_export.to_excel(writer, index=False, sheet_name="Initial Search")
            ws = writer.sheets["Initial Search"]
            _style_worksheet(ws)
        
        # Sheet 2: Store Scan Results
        if not store_df.empty:
            store_df_export = store_df.reindex(columns=["sold_today", "seller_name", "store_url", "item_url", "thumbnail"])
            store_df_export.to_excel(writer, index=False, sheet_name="Store Scan Results")
            ws = writer.sheets["Store Scan Results"]
            _style_worksheet(ws)
        
        # Sheet 3: Summary
        summary_ws = writer.book.create_sheet("Summary", 0)
        summary_ws['A1'] = 'eBay Scraper Results Summary'
        summary_ws['A1'].font = Font(bold=True, size=14)
        summary_ws['A3'] = 'Search Date:'
        summary_ws['B3'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        summary_ws['A4'] = 'Initial Search Items:'
        summary_ws['B4'] = len(initial_df)
        summary_ws['A5'] = 'Store Scan Items:'
        summary_ws['B5'] = len(store_df)
        summary_ws['A6'] = 'Total Items:'
        summary_ws['B6'] = len(initial_df) + len(store_df)
        
        for col in ['A', 'B']:
            summary_ws.column_dimensions[col].width = 25

    log(f"Saved Excel -> {path}", "OK")
    log(f"  Sheet 1: Initial Search ({len(initial_df)} items)", "INFO")
    log(f"  Sheet 2: Store Scan Results ({len(store_df)} items)", "INFO")
    log(f"  Sheet 3: Summary", "INFO")
    return path


def _style_worksheet(ws):
    """Apply styling to worksheet"""
    from openpyxl.styles import Font, PatternFill, Alignment
    
    for col in ws.columns:
        w = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(w + 4, 80)
    
    hdr_fill = PatternFill("solid", fgColor="1F4E79")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center")
    
    alt = PatternFill("solid", fgColor="EBF5FB")
    link_font = Font(color="0563C1", underline="single")
    for i, row in enumerate(ws.iter_rows(min_row=2), 2):
        is_alt = (i % 2 == 0)
        for cell in row:
            if is_alt:
                cell.fill = alt
            if isinstance(cell.value, str) and cell.value.startswith("http"):
                cell.hyperlink = cell.value
                cell.font = link_font


def add_hyperlink(paragraph, url, text):
    import docx
    part = paragraph.part
    r_id = part.relate_to(url, docx.opc.constants.RELATIONSHIP_TYPE.HYPERLINK, is_external=True)

    hyperlink = docx.oxml.shared.OxmlElement('w:hyperlink')
    hyperlink.set(docx.oxml.shared.qn('r:id'), r_id)

    new_run = docx.oxml.shared.OxmlElement('w:r')
    rPr = docx.oxml.shared.OxmlElement('w:rPr')

    c = docx.oxml.shared.OxmlElement('w:color')
    c.set(docx.oxml.shared.qn('w:val'), '0563C1')
    rPr.append(c)

    u = docx.oxml.shared.OxmlElement('w:underline')
    u.set(docx.oxml.shared.qn('w:val'), 'single')
    rPr.append(u)

    new_run.append(rPr)

    text_node = docx.oxml.shared.OxmlElement('w:t')
    text_node.text = text
    new_run.append(text_node)

    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)
    return hyperlink


def save_csv(df_dict: dict, keyword: str) -> Path:
    """Save all items to CSV (combined from both sources)"""
    initial_df = df_dict.get("initial", pd.DataFrame())
    store_df = df_dict.get("store", pd.DataFrame())
    
    # Combine both dataframes
    combined_df = pd.concat([initial_df, store_df], ignore_index=True)
    
    if combined_df.empty:
        log("No items to export to CSV", "WARN")
        return None
    
    safe = re.sub(r"[^\w\s-]", "", keyword).strip().replace(" ", "_")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = OUTPUT_DIR / f"ebay_{safe}_{ts}.csv"
    combined_df = combined_df.reindex(columns=["sold_today", "seller_name", "store_url", "item_url", "thumbnail"])
    combined_df.to_csv(path, index=False, encoding="utf-8")
    log(f"Saved CSV -> {path}", "OK")
    return path


def save_docx(df_dict: dict, keyword: str) -> Path:
    """Save results to DOCX with separate sections for initial and store items"""
    import docx
    
    initial_df = df_dict.get("initial", pd.DataFrame())
    store_df = df_dict.get("store", pd.DataFrame())
    
    safe = re.sub(r"[^\w\s-]", "", keyword).strip().replace(" ", "_")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = OUTPUT_DIR / f"ebay_{safe}_{ts}.docx"

    doc = docx.Document()
    
    # Title
    title = doc.add_heading('eBay Scraper Results', 0)
    title.alignment = 1
    
    # Metadata info
    p = doc.add_paragraph()
    p.add_run(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    p.add_run(f"Context: {keyword[:100]}...\n")
    p.add_run(f"Total Items Found: {len(initial_df) + len(store_df)}\n")
    
    # Initial Search Results
    if not initial_df.empty:
        doc.add_heading('Initial Search Results', level=1)
        p = doc.add_paragraph()
        p.add_run(f"Items found in initial search: {len(initial_df)}\n")
        
        table = doc.add_table(rows=1, cols=5)
        table.style = 'Light Shading Accent 1'
        hdr_cells = table.rows[0].cells
        hdr_cells[0].text = 'Sold Today'
        hdr_cells[1].text = 'Seller Name'
        hdr_cells[2].text = 'Store Link'
        hdr_cells[3].text = 'Item Link'
        hdr_cells[4].text = 'Thumbnail'
        
        for _, row in initial_df.iterrows():
            row_cells = table.add_row().cells
            row_cells[0].text = str(row.get('sold_today', '0'))
            row_cells[1].text = str(row.get('seller_name', 'N/A'))
            
            store_url = row.get('store_url', '')
            if isinstance(store_url, str) and store_url.startswith('http'):
                p_store = row_cells[2].paragraphs[0]
                add_hyperlink(p_store, store_url, "Visit Store")
            else:
                row_cells[2].text = 'N/A'
                
            item_url = row.get('item_url', '')
            if isinstance(item_url, str) and item_url.startswith('http'):
                p_item = row_cells[3].paragraphs[0]
                add_hyperlink(p_item, item_url, "View Item")
            else:
                row_cells[3].text = 'N/A'
                
            row_cells[4].text = str(row.get('thumbnail', ''))
    
    # Store Scan Results
    if not store_df.empty:
        doc.add_heading('Store Scan Results', level=1)
        p = doc.add_paragraph()
        p.add_run(f"Items found during store scans: {len(store_df)}\n")
        p.add_run(f"These are additional items found in the stores of high-performing sellers.\n")
        
        table = doc.add_table(rows=1, cols=5)
        table.style = 'Light Shading Accent 1'
        hdr_cells = table.rows[0].cells
        hdr_cells[0].text = 'Sold Today'
        hdr_cells[1].text = 'Seller Name'
        hdr_cells[2].text = 'Store Link'
        hdr_cells[3].text = 'Item Link'
        hdr_cells[4].text = 'Thumbnail'
        
        for _, row in store_df.iterrows():
            row_cells = table.add_row().cells
            row_cells[0].text = str(row.get('sold_today', '0'))
            row_cells[1].text = str(row.get('seller_name', 'N/A'))
            
            store_url = row.get('store_url', '')
            if isinstance(store_url, str) and store_url.startswith('http'):
                p_store = row_cells[2].paragraphs[0]
                add_hyperlink(p_store, store_url, "Visit Store")
            else:
                row_cells[2].text = 'N/A'
                
            item_url = row.get('item_url', '')
            if isinstance(item_url, str) and item_url.startswith('http'):
                p_item = row_cells[3].paragraphs[0]
                add_hyperlink(p_item, item_url, "View Item")
            else:
                row_cells[3].text = 'N/A'
                
            row_cells[4].text = str(row.get('thumbnail', ''))
            
    doc.save(path)
    log(f"Saved DOCX -> {path}", "OK")
    return path


# ─── MAIN ─────────────────────────────────────────────────────────────────────
async def main(
    keyword: str,
    category: str = "",
    url: str = "",
    max_pages: int = MAX_PAGES
):
    log("=" * 55)
    if url:
        search_info = f"URL: {url[:50]}..."
    elif not keyword:
        search_info = f"Category browse"
    else:
        search_info = f"'{keyword}' in category"
    log(f"eBay Scraper v3  |  {search_info}  |  domain: {EBAY_DOMAIN}", "STEP")
    if not url:
        log(f"Category ID: {category}  |  Threshold: {SOLD_THRESHOLD} sold  |  Max pages: {max_pages}", "INFO")
    else:
        log(f"Threshold: {SOLD_THRESHOLD} sold  |  Max pages: {max_pages}", "INFO")
    log("=" * 55)

    async with async_playwright() as pw:
        browser, ctx, stealth = await build_browser(pw)

        # Steps 2 & 3
        urls = await crawl_search(ctx, stealth, keyword, category, url, max_pages)
        if not urls:
            log("No items found. Try a different keyword or URL.", "ERR")
            await browser.close()
            return
        # Steps 4 & 5
        log(f"Visiting {len(urls)} item pages...", "STEP")
        records = await fetch_all(ctx, stealth, urls, scan_stores=SCAN_STORES)

        await browser.close()

    # Steps 6 & 7
    df_dict = filter_dedupe(records)
    initial_items = df_dict.get("initial", pd.DataFrame())
    store_items = df_dict.get("store", pd.DataFrame())
    
    if initial_items.empty and store_items.empty:
        log(f"No items reached threshold of {SOLD_THRESHOLD}. Try lowering the threshold.", "WARN")
        return None

    # Step 8
    excel_path = save_excel(df_dict, keyword or "browse")
    csv_path = save_csv(df_dict, keyword or "browse")
    docx_path = save_docx(df_dict, keyword or "browse")
    
    log("Done!", "OK")
    total_items = len(initial_items) + len(store_items)
    log(f"Exported {total_items} total items ({len(initial_items)} initial + {len(store_items)} from stores).", "SUCCESS")
    
    return {
        "xlsx": excel_path.name,
        "csv": csv_path.name,
        "docx": docx_path.name
    }
