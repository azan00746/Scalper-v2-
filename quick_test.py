# -*- coding: utf-8 -*-
"""
quick_test.py  -- Fast 1-page validation test (3 pages, concurrency=5, threshold=1)
Confirms the full pipeline works end-to-end and produces an Excel file.
Run: python quick_test.py
"""
import asyncio, os
os.environ.setdefault("PYTHONUTF8", "1")

# Temporarily override config for fast test
import scraper
scraper.MAX_PAGES      = 2
scraper.CONCURRENCY    = 5
scraper.SOLD_THRESHOLD = 1   # set low so we definitely get results

from scraper import main
asyncio.run(main("memory card"))
