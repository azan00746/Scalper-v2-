# -*- coding: utf-8 -*-
"""
debug_warmup.py  --  Session warm-up approach: homepage first, then search.
Run: python debug_warmup.py
"""
import asyncio, os, random
os.environ["PYTHONUTF8"] = "1"

async def debug():
    from playwright.async_api import async_playwright
    from playwright_stealth import Stealth

    stealth = Stealth()

    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(
                channel="chrome", headless=False,
                args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
            )
            print("Using real Chrome")
        except Exception:
            browser = await pw.chromium.launch(
                headless=False,
                args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
            )
            print("Using Chromium")

        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="en-GB",
            viewport={"width": 1366, "height": 768},
            extra_http_headers={"Accept-Language": "en-GB,en;q=0.9"},
        )

        page = await ctx.new_page()
        await stealth.apply_stealth_async(page)

        # STEP 1: Warm up via homepage
        print("Step 1: Loading eBay homepage...")
        await page.goto("https://www.ebay.co.uk/", wait_until="domcontentloaded", timeout=40000)
        await asyncio.sleep(random.uniform(2, 4))

        hp_title = await page.title()
        print(f"  Homepage title: {hp_title}")

        # STEP 2: Use eBay's own search bar (simulate real user)
        print("Step 2: Searching via search bar...")
        search_box = await page.query_selector('input#gh-ac')
        if search_box:
            await search_box.click()
            await asyncio.sleep(0.5)
            await page.keyboard.type("memory card", delay=80)
            await asyncio.sleep(0.5)
            await page.keyboard.press("Enter")
            print("  Pressed Enter on search box")
        else:
            # Fall back to direct URL
            print("  Search box not found, navigating directly...")
            await page.goto(
                "https://www.ebay.co.uk/sch/i.html?_nkw=memory+card&_ipg=10",
                wait_until="domcontentloaded", timeout=40000
            )

        await asyncio.sleep(random.uniform(3, 5))

        title = await page.title()
        print(f"\nSearch result page title: {title}")

        body_snippet = await page.evaluate("() => document.body.innerText.substring(0, 400)")
        print(f"\nBody snippet:\n{body_snippet}")

        itm_count = await page.eval_on_selector_all('a[href*="/itm/"]', "els => els.length")
        print(f"\n/itm/ links found: {itm_count}")

        if itm_count > 0:
            samples = await page.eval_on_selector_all(
                'a[href*="/itm/"]',
                "els => els.slice(0,3).map(e => ({href: e.href.split('?')[0], cls: e.className}))"
            )
            for s in samples:
                print(f"  cls='{s['cls']}'  {s['href']}")

        input("\nPress ENTER to close...")
        await browser.close()

asyncio.run(debug())
