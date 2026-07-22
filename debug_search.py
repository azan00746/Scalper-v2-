# -*- coding: utf-8 -*-
"""
debug_search.py  --  Dumps raw link info from the search page to diagnose selector issues.
Run: python debug_search.py
"""
import asyncio, json, os
os.environ["PYTHONUTF8"] = "1"

async def debug():
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(channel="chrome", headless=False)
        except Exception:
            browser = await pw.chromium.launch(headless=False)

        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="en-GB",
        )
        await ctx.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"
        )

        page = await ctx.new_page()
        url = "https://www.ebay.co.uk/sch/i.html?_nkw=memory+card&_ipg=10"
        print(f"Loading: {url}")
        await page.goto(url, wait_until="networkidle", timeout=40000)
        await asyncio.sleep(3)

        title = await page.title()
        print(f"Page title: {title}")

        result = await page.evaluate("""
        () => {
          // ALL anchor hrefs on the page - first 30
          const allLinks = Array.from(document.querySelectorAll('a'))
            .map(a => ({href: a.href, cls: a.className}))
            .filter(a => a.href && a.href.length > 10)
            .slice(0, 40);

          // Body text snippet (first 500 chars)
          const bodySnip = document.body.innerText.substring(0, 500);

          // Any element with /itm/ in its href
          const itmLinks = Array.from(document.querySelectorAll('a'))
            .filter(a => a.href && a.href.includes('/itm/'))
            .slice(0, 10)
            .map(a => ({href: a.href, cls: a.className}));

          return { allLinks, bodySnip, itmLinks };
        }
        """)

        print("\n=== BODY TEXT SNIPPET ===")
        print(result["bodySnip"])

        print(f"\n=== /itm/ LINKS ({len(result['itmLinks'])} found) ===")
        for l in result["itmLinks"]:
            print(f"  cls='{l['cls']}'  href={l['href'][:80]}")

        print(f"\n=== ALL LINKS (first 40) ===")
        for l in result["allLinks"]:
            print(f"  cls='{l['cls'][:40]}'  href={l['href'][:70]}")

        input("\nPress ENTER to close browser...")
        await browser.close()

asyncio.run(debug())
