# -*- coding: utf-8 -*-
"""
debug_links.py  --  Shows exactly what links are on the search results page after warm-up.
"""
import asyncio, os, json
os.environ["PYTHONUTF8"] = "1"

async def run():
    from playwright.async_api import async_playwright
    from playwright_stealth import Stealth
    stealth = Stealth()

    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(channel="chrome", headless=False,
                args=["--no-sandbox","--disable-blink-features=AutomationControlled"])
        except Exception:
            browser = await pw.chromium.launch(headless=False,
                args=["--no-sandbox","--disable-blink-features=AutomationControlled"])

        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="en-GB", viewport={"width":1366,"height":768},
            extra_http_headers={"Accept-Language":"en-GB,en;q=0.9"},
        )
        page = await ctx.new_page()
        await stealth.apply_stealth_async(page)

        # Warm up
        print("Loading homepage...")
        await page.goto("https://www.ebay.co.uk/", wait_until="domcontentloaded", timeout=40000)
        await asyncio.sleep(3)

        # Search
        sb = await page.query_selector("input#gh-ac")
        if sb:
            await sb.click()
            await asyncio.sleep(0.4)
            await page.keyboard.type("memory card", delay=80)
            await asyncio.sleep(0.4)
            await page.keyboard.press("Enter")
            print("Search submitted")
        await asyncio.sleep(4)

        title = await page.title()
        print(f"Title: {title}")
        print(f"URL:   {page.url}")

        # Dump ALL hrefs
        data = await page.evaluate("""
        () => {
          const itm = Array.from(document.querySelectorAll('a'))
            .filter(a => a.href && a.href.includes('/itm/'))
            .slice(0,5).map(a=>({href:a.href.split('?')[0], cls:a.className}));

          const allSample = Array.from(document.querySelectorAll('a'))
            .filter(a => a.href && a.href.startsWith('http'))
            .slice(0,20).map(a=>({href:a.href.split('?')[0].substring(0,80), cls:a.className.substring(0,40)}));

          const bodySnip = document.body.innerText.substring(0,600);
          return {itm, allSample, bodySnip};
        }
        """)

        print(f"\n/itm/ links ({len(data['itm'])}):")
        for l in data['itm']: print(f"  {l}")

        print(f"\nAll link sample:")
        for l in data['allSample']: print(f"  {l['href']}  cls={l['cls']}")

        print(f"\nBody:\n{data['bodySnip']}")

        input("\nPress ENTER to close...")
        await browser.close()

asyncio.run(run())
