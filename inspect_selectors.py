# -*- coding: utf-8 -*-
"""
inspect_selectors.py
Visits the provided eBay item page and search page, then prints
the real selector information so we can update scraper.py.
Run: python inspect_selectors.py
"""

import asyncio
import json

ITEM_URL   = "https://www.ebay.co.uk/itm/287185909298"
SEARCH_URL = "https://www.ebay.co.uk/sch/i.html?_nkw=wireless+earbuds&_ipg=10"

async def inspect():
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)   # visible so CAPTCHA can pass
        ctx = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="en-GB",
        )
        await ctx.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"
        )

        page = await ctx.new_page()

        # ── ITEM PAGE ──────────────────────────────────────────────────────
        print("\n=== ITEM PAGE ===")
        await page.goto(ITEM_URL, wait_until="domcontentloaded", timeout=40_000)
        await asyncio.sleep(4)

        item_js = """
        () => {
          const r = {};

          // seller candidates
          const selCandidates = [
            'span.mbg-nw',
            'a[data-testid="str-title"]',
            'span[data-testid="ux-seller-section__item--seller"]',
            '.ux-seller-section a',
            'div[data-testid="ux-seller-section"] a',
          ];
          selCandidates.forEach(s => {
            const el = document.querySelector(s);
            if (el) r['sel_'+s] = {text: el.innerText?.trim(), href: el.href};
          });

          // store/user links
          const storeLinks = Array.from(document.querySelectorAll('a'))
            .filter(a => a.href && (a.href.includes('/str/') || a.href.includes('/usr/')))
            .slice(0,8)
            .map(a => ({text: a.innerText.trim().substring(0,60), href: a.href}));
          r['store_links'] = storeLinks;

          // sold text
          r['sold_text'] = document.body.innerText.match(/[\\d,]+\\s+sold/gi);

          // main product image
          const imgCandidates = [
            'div.ux-image-carousel-item img',
            'img#icImg',
            'div[data-testid="ux-image-grid"] img',
            'img[src*="ebayimg"]',
          ];
          imgCandidates.forEach(s => {
            const el = document.querySelector(s);
            if (el) r['img_'+s] = el.src || el.getAttribute('data-src');
          });

          // seller section HTML
          const ss = document.querySelector('.ux-seller-section') ||
                     document.querySelector('[data-testid="ux-seller-section"]');
          r['seller_section_html'] = ss ? ss.outerHTML.substring(0, 2000) : null;

          return r;
        }
        """
        item_data = await page.evaluate(item_js)
        print(json.dumps(item_data, indent=2, ensure_ascii=False))

        # ── SEARCH PAGE ────────────────────────────────────────────────────
        print("\n=== SEARCH PAGE ===")
        await page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=40_000)
        await asyncio.sleep(3)

        search_js = """
        () => {
          // item links
          const allLinks = Array.from(document.querySelectorAll('a'))
            .filter(a => a.href && a.href.includes('/itm/'))
            .slice(0, 5)
            .map(a => ({
              href: a.href.split('?')[0],
              cls: a.className,
              parentCls: a.parentElement?.className,
              grandparentCls: a.parentElement?.parentElement?.className,
            }));

          // next-page
          const nextBtn = document.querySelector('a.pagination__next') ||
                          document.querySelector('[aria-label="Next page"]') ||
                          document.querySelector('a[aria-label*="Next"]');
          const nextInfo = nextBtn ? {cls: nextBtn.className, href: nextBtn.href} : null;

          return {allLinks, nextInfo};
        }
        """
        search_data = await page.evaluate(search_js)
        print(json.dumps(search_data, indent=2, ensure_ascii=False))

        await browser.close()

asyncio.run(inspect())
