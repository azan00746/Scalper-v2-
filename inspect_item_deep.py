# -*- coding: utf-8 -*-
"""
inspect_item_deep.py
Connects to the already-open browser OR opens fresh, waits fully,
scrolls the page, then dumps ALL useful selector data from the item page.
Run: python inspect_item_deep.py
"""

import asyncio
import json

ITEM_URL = "https://www.ebay.co.uk/itm/287185909298"

async def inspect():
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        ctx = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="en-GB",
            viewport={"width": 1366, "height": 900},
        )
        await ctx.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"
        )

        page = await ctx.new_page()
        print(f"Loading: {ITEM_URL}")
        await page.goto(ITEM_URL, wait_until="networkidle", timeout=60_000)
        print("Page loaded. Scrolling to trigger lazy loads...")

        # Scroll down slowly to trigger lazy-loaded elements
        for y in range(0, 4000, 300):
            await page.evaluate(f"window.scrollTo(0, {y})")
            await asyncio.sleep(0.2)
        await page.evaluate("window.scrollTo(0, 0)")
        await asyncio.sleep(2)

        print("Extracting data...")

        result = await page.evaluate("""
        () => {
          const safe = v => (v == null ? '' : String(v));

          const r = {};

          // ── 1. ALL data-testid attributes on page ────────────────────────
          r['all_testids'] = Array.from(document.querySelectorAll('[data-testid]'))
            .map(el => ({
              testid: el.getAttribute('data-testid'),
              tag: el.tagName,
              text: safe(el.innerText).trim().substring(0, 80),
              href: el.getAttribute('href') || null,
              cls: safe(el.className).substring(0, 60),
            }));

          // ── 2. ALL links containing /str/ or /usr/ ───────────────────────
          r['store_usr_links'] = Array.from(document.querySelectorAll('a'))
            .filter(a => a.href && (a.href.includes('/str/') || a.href.includes('/usr/')))
            .map(a => ({text: safe(a.innerText).trim().substring(0,60), href: a.href}));

          // ── 3. Sold/watchers text anywhere ───────────────────────────────
          r['sold_watcher_text'] = safe(document.body.innerText)
            .match(/[\\d,]+\\s+(sold|watching|watcher)/gi);

          // ── 4. Image candidates ──────────────────────────────────────────
          r['images'] = Array.from(document.querySelectorAll('img'))
            .filter(i => i.src && i.src.includes('ebayimg'))
            .slice(0,5)
            .map(i => ({src: i.src, cls: safe(i.className), id: i.id, w: i.naturalWidth}));

          // ── 5. All elements whose class contains "seller" / "store" ──────
          r['seller_store_classes'] = Array.from(document.querySelectorAll('*'))
            .filter(el => {
              const c = safe(el.className);
              return c.includes('seller') || c.includes('store') || c.includes('merchant');
            })
            .slice(0,15)
            .map(el => ({
              tag: el.tagName,
              cls: safe(el.className).substring(0, 80),
              text: safe(el.innerText).trim().substring(0, 100),
            }));

          // ── 6. Right-column / item info panel text ───────────────────────
          const rightCol = document.querySelector('#RightSummaryPanel') ||
                           document.querySelector('[data-testid="vim-pc-right-panel"]');
          r['right_col_text'] = rightCol ? safe(rightCol.innerText).substring(0, 2000) : null;

          // ── 7. Seller section by common selectors ─────────────────────────
          ['.ux-seller-section', '#si-fb', '#seller-info', '[data-testid="str-title"]'].forEach(sel => {
            const el = document.querySelector(sel);
            if (el) r['found_' + sel] = el.outerHTML.substring(0, 800);
          });

          // ── 8. ALL anchor hrefs (for finding /usr/ pattern) ───────────────
          r['all_usr_links'] = Array.from(document.querySelectorAll('a[href*="/usr/"], a[href*="ebay.co.uk/usr"]'))
            .map(a => ({text: safe(a.innerText).trim().substring(0,50), href: a.href}));

          return r;
        }
        """)

        print("\n=== DATA-TESTID ATTRIBUTES (filtered to seller/store/sold/image) ===")
        relevant = [x for x in result.get('all_testids', [])
                    if any(k in (x.get('testid','') + x.get('text','') + x.get('cls','')).lower()
                           for k in ['seller','store','sold','watch','img','image','merchant','feedback'])]
        print(json.dumps(relevant, indent=2, ensure_ascii=False))

        print("\n=== STORE/USER LINKS ===")
        print(json.dumps(result.get('store_usr_links', []), indent=2, ensure_ascii=False))

        print("\n=== SOLD/WATCHER TEXT ===")
        print(json.dumps(result.get('sold_watcher_text'), indent=2, ensure_ascii=False))

        print("\n=== IMAGES ===")
        print(json.dumps(result.get('images', []), indent=2, ensure_ascii=False))

        print("\n=== SELLER/STORE CLASS ELEMENTS ===")
        print(json.dumps(result.get('seller_store_classes', []), indent=2, ensure_ascii=False))

        print("\n=== RIGHT COLUMN TEXT ===")
        print(result.get('right_col_text') or '(not found)')

        input("\nBrowser is open — press ENTER to close...")
        await browser.close()

asyncio.run(inspect())
