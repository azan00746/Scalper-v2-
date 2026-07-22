# -*- coding: utf-8 -*-
"""Debug script to check what's on a category page."""

import asyncio
import os
from pathlib import Path
from playwright.async_api import async_playwright

os.environ.setdefault("PYTHONUTF8", "1")

EBAY_DOMAIN = "www.ebay.co.uk"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

async def debug_page(category_id):
    """Debug: visit a category page and inspect it."""
    try:
        from playwright_stealth import Stealth
        stealth = Stealth()
    except:
        stealth = None
    
    async with async_playwright() as pw:
        # Try real Chrome first
        try:
            browser = await pw.chromium.launch(channel="chrome", headless=True, args=["--no-sandbox"])
        except:
            browser = await pw.chromium.launch(headless=True, args=["--no-sandbox"])
        
        ctx = await browser.new_context(
            user_agent=UA,
            viewport={"width": 1366, "height": 768},
            extra_http_headers={"Accept-Language": "en-GB,en;q=0.9"},
        )
        page = await ctx.new_page()
        
        if stealth:
            await stealth.apply_stealth_async(page)
        
        # Warm up with homepage first
        print("Warming up with homepage...")
        await page.goto(f"https://{EBAY_DOMAIN}/", wait_until="domcontentloaded", timeout=30_000)
        await asyncio.sleep(2)
        
        url = f"https://{EBAY_DOMAIN}/sch/i.html?_nkw=&_pgn=1&_ipg=60&_cid={category_id}"
        print(f"\nLoading category search page: {url}")
        await page.goto(url, wait_until="domcontentloaded", timeout=30_000, referer=f"https://{EBAY_DOMAIN}/")
        await asyncio.sleep(3)
        
        # Wait for page to stabilize
        try:
            await page.wait_for_load_state("networkidle", timeout=10_000)
        except:
            pass
        
        # Scroll to load items
        print("Scrolling to load items...")
        try:
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(2)
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(2)
            await page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(1)
        except Exception as e:
            print(f"Scroll error (non-fatal): {e}")
        
        # Check for error page
        title = await page.title()
        print(f"Page title: {title}")
        
        if "error" in title.lower():
            print("❌ eBay returned an error page!")
        
        # Check for items with multiple selectors
        selectors = [
            'a[href*="/itm/"]',
            'div[data-component-type="s-search-result"]',
            'a.s-item__link',
            '.s-item',
            'h2 a',
            'span[role="heading"]',
            'div.s-item',
            'article',
            'iframe',
            'button',
        ]
        
        print("\n=== SELECTOR RESULTS ===")
        for sel in selectors:
            try:
                count = await page.eval_on_selector_all(sel, "els => els.length")
                if count > 0:
                    print(f"  ✓ {sel}: {count} elements")
                else:
                    print(f"    {sel}: 0 elements")
            except:
                pass
        
        # Try extracting item links
        print("\n=== ITEM LINK EXTRACTION ===")
        try:
            hrefs = await page.eval_on_selector_all(
                'a[href*="/itm/"]',
                "els => els.map(e => ({ href: e.href, text: e.innerText.substring(0, 50) }))"
            )
            print(f"  Found {len(hrefs)} item links")
            for i, item in enumerate(hrefs[:5]):
                print(f"    {i+1}. {item['href'][:60]}...")
        except Exception as e:
            print(f"  Error: {e}")
        
        # Show first 2000 chars of body content
        body_text = await page.evaluate("() => document.body.innerText.substring(0, 1000)")
        print(f"\nPage body text (first 1000 chars):\n{body_text[:500]}")
        
        # Save HTML for inspection
        try:
            html = await page.content()
            # Use UTF-8 encoding to avoid encoding errors
            Path("debug_page.html").write_text(html, encoding="utf-8")
            print(f"\n✓ Saved page HTML to debug_page.html ({len(html)} bytes)")
        except Exception as e:
            print(f"Could not save HTML: {e}")
        
        await browser.close()

if __name__ == "__main__":
    # Test with Watches (category 281, subcategory 31387)
    asyncio.run(debug_page("31387"))
