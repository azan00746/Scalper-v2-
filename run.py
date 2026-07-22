# -*- coding: utf-8 -*-
"""
run.py -- Interactive launcher for the eBay scraper
Run:  python run.py
      python run.py wireless earbuds
"""

import asyncio
import sys
import os

# Tell Python to use UTF-8 for all I/O (safe approach, no stream wrapping)
os.environ.setdefault("PYTHONUTF8", "1")

import scraper
from scraper import main, SOLD_THRESHOLD, MAX_PAGES, SCAN_STORES, MAX_STORE_ITEMS

BANNER = """
+-------------------------------------------------------+
|           eBay Store Scraper  v2.1                    |
|   Find high-selling stores + scan stores for more    |
+-------------------------------------------------------+
|  Min sold threshold   : {threshold:<5}                        |
|  Max search pages     : {max_pages:<5}                        |
|  Store scanning       : {scan_stores:<5}                        |
+-------------------------------------------------------+
""".format(threshold=SOLD_THRESHOLD, max_pages=MAX_PAGES, scan_stores="ON" if SCAN_STORES else "OFF")


if __name__ == "__main__":
    print(BANNER)

    url = input("  Paste eBay URL (e.g., https://www.ebay.co.uk/sch/i.html?...): ").strip()
    if not url or "ebay" not in url.lower():
        print("  Invalid eBay URL. Exiting.")
        sys.exit(1)

    pages_input = input(f"  How many pages do you want to scrape? (default is {MAX_PAGES}): ").strip()
    if not pages_input:
        num_pages = MAX_PAGES
    else:
        try:
            num_pages = int(pages_input)
            if num_pages <= 0:
                print("  Please enter a positive integer. Exiting.")
                sys.exit(1)
        except ValueError:
            print("  Invalid number of pages. Exiting.")
            sys.exit(1)

    # Ask about store scanning
    scan_stores_input = input(f"  Enable store scanning? (y/n, default is {'y' if SCAN_STORES else 'n'}): ").strip().lower()
    enable_store_scanning = SCAN_STORES
    if scan_stores_input:
        enable_store_scanning = scan_stores_input == 'y'
    
    # Temporarily override the scraper setting
    scraper.SCAN_STORES = enable_store_scanning

    print(f"  ✓ Using URL: {url[:80]}...")
    print(f"  ✓ Pages to scrape: {num_pages}")
    print(f"  ✓ Store scanning: {'ENABLED (will find other items in stores)' if enable_store_scanning else 'DISABLED'}\n")

    asyncio.run(main("", "", url, num_pages))
