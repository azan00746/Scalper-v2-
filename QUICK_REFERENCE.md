# Quick Reference - Store Scanning Feature

## 🚀 Quick Start

Run the scraper as usual:
```bash
python run.py
```

When prompted:
```
Enable store scanning? (y/n, default is y): y
```

That's it! The scraper will now find and include items from seller stores.

## 📝 What Happens Behind the Scenes

1. **Initial Search** → Find items with "SOLD TODAY" badge
2. **Store Detection** → Extract each seller's store URL  
3. **Store Scan** → Visit each store and find other "SOLD TODAY" items
4. **Results Collection** → Add all found items
5. **Final Export** → Excel/CSV with all unique items

## ⚙️ Configuration

| Setting | File | Default | Purpose |
|---------|------|---------|---------|
| `SCAN_STORES` | `scraper.py` | `True` | Enable/disable feature |
| `MAX_STORE_ITEMS` | `scraper.py` | `100` | Items to check per store |
| `CONCURRENCY` | `scraper.py` | `2` | Parallel item fetches |
| `HEADLESS` | `scraper.py` | `True` | Show browser or not |

### Modify in scraper.py:
```python
# ─── CONFIG ───────────────────────────────────────────────────────────────────
SOLD_THRESHOLD = 1            # min sold count to keep
MAX_PAGES      = 50            # max search result pages
CONCURRENCY    = 2             # parallel item fetches (keep low!)
HEADLESS       = True          # False = watch the browser
EBAY_DOMAIN    = "www.ebay.co.uk"
SCAN_STORES    = True          # ← Store scanning on/off
MAX_STORE_ITEMS = 100         # ← Items per store
```

## 📊 Example Output Comparison

### Without Store Scanning
```
Search for "wireless earbuds"
Found 3 items with SOLD TODAY
Results: 3 items exported
```

### With Store Scanning
```
Search for "wireless earbuds"
Found 3 items with SOLD TODAY
  └─ Scanning "ElectroShop" store → Found 2 more items
  └─ Scanning "TechMall" store → Found 1 more item
  └─ Scanning "GadgetHub" store → Found 0 items
Results: 6 items exported
```

## 🔍 Log Messages

Look for these log messages while it's running:

```
[HH:MM:SS] >>> Visiting X item pages...
[HH:MM:SS] [i]     🏪 Scanning store for other SOLD TODAY items...
[HH:MM:SS] [i]       Found Y items in store, checking for SOLD TODAY badges...
[HH:MM:SS] [OK]      ✓ Found Z items with SOLD TODAY in store
[HH:MM:SS] [OK]     Added Z items from store scan
```

## ⚡ Performance

- **With Store Scanning**: 5-10x slower (thorough results)
- **Without Store Scanning**: Original speed (quick results)

## 🛠️ Troubleshooting

| Problem | Solution |
|---------|----------|
| Script timeout | Reduce `MAX_STORE_ITEMS` to 50 |
| Too slow | Set `SCAN_STORES = False` |
| Getting blocked | Increase `rdelay()` values in code |
| Want to watch | Set `HEADLESS = False` |

## 📁 Files Changed

- ✏️ `scraper.py` - Added store scanning logic
- ✏️ `run.py` - Added user prompt for feature
- 📄 `STORE_SCANNING_FEATURE.md` - Full documentation
- 📄 `FEATURE_IMPLEMENTATION.md` - Technical details
- 📄 `QUICK_REFERENCE.md` - This file

## 🎯 Key Benefits

1. ✅ Find more relevant products from high-performing stores
2. ✅ Understand seller inventory patterns
3. ✅ Get comprehensive market research
4. ✅ All deduplication is automatic

## 🚨 Important Notes

- The feature is **enabled by default**
- You can **toggle it at runtime** via the prompt in `run.py`
- Or **permanently enable/disable** by modifying `SCAN_STORES` in `scraper.py`
- All items are **automatically deduplicated** in the final export
- Duplicate prevention per store ensures no wasted scanning

---

**Version**: 2.1 | **Feature**: Store Scanning | **Status**: Ready for Use
