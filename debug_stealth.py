# -*- coding: utf-8 -*-
"""
debug_stealth.py  --  Tests full stealth bypass against eBay.
Run: python debug_stealth.py
"""
import asyncio, json, os
os.environ["PYTHONUTF8"] = "1"

async def debug():
    from playwright.async_api import async_playwright
    from playwright_stealth import Stealth

    stealth = Stealth()

    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(
                channel="chrome",
                headless=False,
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                ],
            )
            print("Using real Chrome")
        except Exception as e:
            print(f"Chrome not available ({e}), using Chromium")
            browser = await pw.chromium.launch(
                headless=False,
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                ],
            )

        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="en-GB",
            viewport={"width": 1366, "height": 768},
            extra_http_headers={
                "Accept-Language": "en-GB,en;q=0.9",
            },
        )

        page = await ctx.new_page()

        # Apply stealth BEFORE navigation (v2 API)
        await stealth.apply_stealth_async(page)

        url = "https://www.ebay.co.uk/sch/i.html?_nkw=memory+card&_ipg=10"
        print(f"Loading (with stealth): {url}")
        await page.goto(url, wait_until="networkidle", timeout=60000)
        await asyncio.sleep(3)

        title = await page.title()
        print(f"Page title: {title}")

        # Check if we got blocked
        body_snippet = await page.evaluate("() => document.body.innerText.substring(0, 300)")
        print(f"\nBody snippet:\n{body_snippet}")

        # Count /itm/ links
        itm_links = await page.eval_on_selector_all(
            'a[href*="/itm/"]',
            "els => els.slice(0,5).map(e => ({href: e.href, cls: e.className}))"
        )
        print(f"\n/itm/ links found: {len(itm_links)}")
        for l in itm_links:
            print(f"  cls='{l['cls']}'  {l['href'][:80]}")

        # Check navigator.webdriver
        wd = await page.evaluate("() => navigator.webdriver")
        print(f"\nnavigator.webdriver = {wd}  (should be undefined/None)")

        input("\nPress ENTER to close...")
        await browser.close()

asyncio.run(debug())
