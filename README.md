# Smoke Scales Ad Intelligence

A competitor ad intelligence tool for the paint protection film (PPF) industry. Scrapes live ad data from the Meta Ad Library, analyzes copy angles and market gaps, and generates a clean one-page PDF report you can use as a sales pitch asset.

---

## What It Does

1. **Scrapes** every active PPF ad running on Facebook and Instagram via the Meta Ad Library
2. **Analyzes** copy angles, top spenders, how long ads have been running, and what angles are oversaturated vs. underused
3. **Generates** a single-page PDF report showing competitor intel and a data-backed ad formula

---

## Sample Output

The report includes:
- Total ads scraped + unique advertisers in the market
- Top advertisers ranked by number of active ads
- Proven copy angles ranked by market saturation
- Gap analysis — what no competitors are doing (your edge)
- A 5-step winning ad formula built from the data

---

## Tech Stack

- **Python 3**
- **Playwright** — browser automation to load and scroll the Meta Ad Library
- **BeautifulSoup** — HTML parsing and data extraction
- **Pandas** — data structuring and analysis
- **ReportLab** — PDF generation

---

## Setup

**1. Clone the repo**
```bash
git clone https://github.com/mohammedkhan-cs/smoke-scales-ad-intelligence.git
cd smoke-scales-ad-intelligence
```

**2. Install dependencies**
```bash
pip3 install playwright beautifulsoup4 pandas reportlab
python3 -m playwright install chromium
```

**3. Run**
```bash
python3 scraper.py
```

A browser window will open, scroll through the Meta Ad Library, then close. Your PDF report and CSV data file will be saved in the project folder.

---

## Configuration

At the top of `scraper.py` you can change:

```python
KEYWORD = "paint protection film"   # search term
COUNTRY = "US"                      # country code
SCROLLS = 8                         # how many times to scroll (more = more ads)
```

Swap in any keyword and country to run intel on any market.

---

## Output Files

| File | Description |
|---|---|
| `smoke_scales_report_YYYYMMDD.pdf` | One-page visual intelligence report |
| `ppf_ads.csv` | Raw ad data — page name, copy, start date, library ID |

---

## Use Case

Built as a sales tool for pitching digital marketing services to PPF shops. Walk into any shop with a printed report showing:
- Which competitors are running ads
- Exactly what they're saying
- What gap in the market you can exploit

---

## Author

**Mohammed** — [github.com/mohammedkhan-cs](https://github.com/mohammedkhan-cs)
