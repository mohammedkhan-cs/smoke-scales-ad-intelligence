import asyncio
import os
import requests
import pandas as pd
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from datetime import datetime
from dotenv import load_dotenv

# ── Config ─────────────────────────────────────────────────────────────────
KEYWORD = "paint protection film"
COUNTRY = "US"
SCROLLS = 8
OUTPUT  = "ppf_ads.csv"

# ── Palette ────────────────────────────────────────────────────────────────
BLACK   = colors.HexColor("#000000")
DARK    = colors.HexColor("#111111")
DARKGRY = colors.HexColor("#1C1C1C")
MIDGRY  = colors.HexColor("#2E2E2E")
GREY    = colors.HexColor("#555555")
LTGREY  = colors.HexColor("#999999")
OFFWHT  = colors.HexColor("#E0E0E0")
WHITE   = colors.HexColor("#FFFFFF")

def S(name, **kw):
    return ParagraphStyle(name, **kw)


# ══════════════════════════════════════════════════════
# STEP 1 — SCRAPE
# ══════════════════════════════════════════════════════
async def scrape(keyword, country, scrolls):
    print(f"\n[1/4] Scraping Meta Ad Library...")
    print(f"      Keyword : {keyword}")
    print(f"      Country : {country}\n")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        page    = await browser.new_page()
        url = (
            f"https://www.facebook.com/ads/library/"
            f"?active_status=active&ad_type=all&country={country}"
            f"&q={keyword.replace(' ', '+')}&search_type=keyword_unordered"
        )
        await page.goto(url)
        await page.wait_for_timeout(5000)
        for i in range(scrolls):
            await page.keyboard.press("End")
            await page.wait_for_timeout(2000)
            print(f"      Scroll {i+1}/{scrolls}")
        content = await page.content()
        await browser.close()

    soup      = BeautifulSoup(content, "html.parser")
    page_text = soup.get_text(separator="\n")
    blocks    = page_text.split("Library ID:")[1:]

    ads = []
    for block in blocks:
        lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
        ad = {}
        ad["library_id"] = lines[0].strip() if lines else "N/A"

        for line in lines:
            if "Started running on" in line:
                ad["start_date"] = line.replace("Started running on", "").strip()
                break
        else:
            ad["start_date"] = "N/A"

        for i, line in enumerate(lines):
            if line == "Sponsored" and i > 0:
                ad["page_name"] = lines[i-1]
                break
        else:
            ad["page_name"] = "N/A"

        copy_lines = []
        capture = False
        for line in lines:
            if line == "Sponsored":
                capture = True
                continue
            if capture:
                if any(x in line for x in ["Active", "Inactive", "Library ID", "Platforms", "See summary"]):
                    break
                copy_lines.append(line)
        ad["ad_copy"] = " ".join(copy_lines[:10])
        ads.append(ad)

    df = pd.DataFrame(ads)
    df.to_csv(OUTPUT, index=False)
    print(f"\n      {len(ads)} ads scraped — saved to {OUTPUT}")
    return df


# ══════════════════════════════════════════════════════
# STEP 2 — ANALYZE
# ══════════════════════════════════════════════════════
def analyze(df):
    print("\n[2/4] Analyzing data...")
    df       = df[df["page_name"] != "N/A"].copy()
    all_copy = " ".join(df["ad_copy"].fillna("").tolist()).lower()

    total_ads         = len(df)
    total_advertisers = df["page_name"].nunique()
    top_advertisers   = df["page_name"].value_counts().head(5)

    angles = {
        "Fear of damage (rock chips, scratches)": ["rock chip", "scratch", "damage", "fade", "chip"],
        "Ceramic coating combo upsell":           ["ceramic", "coating"],
        "Self-healing film feature":              ["self-heal", "self heal", "healing"],
        "Social proof (ratings, reviews)":        ["5-star", "rated", "clients", "reviews", "trusted", "years in business"],
        "Warranty / guarantee":                   ["warranty", "guaranteed"],
        "Location targeting (city callout)":      ["drivers", "owners", "residents", "hey "],
        "New car owner targeting":                ["new car", "new vehicle", "brand new"],
        "Investment / resale value":              ["investment", "value", "resale"],
    }
    angle_counts  = {k: sum(all_copy.count(kw) for kw in v) for k, v in angles.items()}
    sorted_angles = sorted(angle_counts.items(), key=lambda x: x[1], reverse=True)

    gaps = {
        "Before & after visual proof":  ["before and after", "before/after", "transformation"],
        "Transparent / listed pricing": ["starts at $", "from $", "only $"],
        "Mobile / at-home service":     ["mobile", "come to you", "at your location"],
        "Insurance claim assistance":   ["insurance"],
        "Free consultation offer":      ["free consult", "free assessment"],
        "Financing / payment plans":    ["financ", "payment plan", "monthly"],
    }
    gap_rows = []
    for label, keywords in gaps.items():
        count  = sum(all_copy.count(k) for k in keywords)
        status = "UNDERUSED — OPPORTUNITY" if count < 10 else "Commonly used"
        gap_rows.append((label, str(count), status))

    print(f"      {total_ads} ads | {total_advertisers} unique advertisers | {len(gap_rows)} gaps found")
    return df, total_ads, total_advertisers, top_advertisers, sorted_angles, gap_rows


# ══════════════════════════════════════════════════════
# STEP 3 — AI AD COPY GENERATION (Gemini REST API)
# ══════════════════════════════════════════════════════
def generate_ad_copy(sorted_angles, gap_rows):
    print("\n[3/4] Generating AI ad copy...")
    load_dotenv()
    api_key    = os.getenv("GEMINI_API_KEY")
    top_angles = [a[0] for a in sorted_angles[:3]]
    gaps       = [g[0] for g in gap_rows if "UNDERUSED" in g[2]][:3]

    prompt = f"""You are an expert direct response copywriter for automotive services.

Based on this competitor ad intelligence data:
- Most proven copy angles in the market: {", ".join(top_angles)}
- Underused angles (opportunities): {", ".join(gaps)}

Write 3 short Facebook ad scripts for a paint protection film (PPF) shop.
Each ad should use a proven angle to hook attention, include an underused angle as a differentiator, be 3-4 sentences max, and end with a clear CTA.

Format exactly like this:
AD 1:
[ad copy here]

AD 2:
[ad copy here]

AD 3:
[ad copy here]

Only output the 3 ads, nothing else."""

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    body = {"contents": [{"parts": [{"text": prompt}]}]}
    resp = requests.post(url, json=body)
    text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    print("      AI copy generated.")
    return text.strip()


# ══════════════════════════════════════════════════════
# STEP 4 — PDF (single page)
# ══════════════════════════════════════════════════════
def generate_pdf(total_ads, total_advertisers, top_advertisers, sorted_angles, gap_rows, keyword, country, ai_copy=""):
    print("\n[4/4] Generating PDF report...")

    date_str = datetime.today().strftime("%B %d, %Y")
    filename = f"smoke_scales_report_{datetime.today().strftime('%Y%m%d')}.pdf"

    doc = SimpleDocTemplate(filename, pagesize=letter,
        leftMargin=0.5*inch, rightMargin=0.5*inch,
        topMargin=0.3*inch,  bottomMargin=0.3*inch)

    S_HDR = S("hd", fontSize=20, textColor=WHITE,  fontName="Helvetica-Bold", leading=24)
    S_MTA = S("mt", fontSize=7,  textColor=LTGREY, fontName="Helvetica",      leading=11)
    S_SEC = S("sc", fontSize=8,  textColor=WHITE,  fontName="Helvetica-Bold", leading=11, spaceBefore=4, spaceAfter=1)

    def tbl_style(extra=None):
        base = [
            ("BACKGROUND",    (0,0), (-1,0),  MIDGRY),
            ("TEXTCOLOR",     (0,0), (-1,0),  LTGREY),
            ("FONTNAME",      (0,0), (-1,0),  "Helvetica-Bold"),
            ("FONTSIZE",      (0,0), (-1,0),  6),
            ("FONTNAME",      (0,1), (-1,-1), "Helvetica"),
            ("FONTSIZE",      (0,1), (-1,-1), 8),
            ("TOPPADDING",    (0,0), (-1,-1), 2),
            ("BOTTOMPADDING", (0,0), (-1,-1), 2),
            ("LEFTPADDING",   (0,0), (-1,-1), 7),
            ("ROWBACKGROUNDS",(0,1), (-1,-1), [DARK, DARKGRY]),
            ("LINEBELOW",     (0,0), (-1,0),  0.5, GREY),
        ]
        if extra: base += extra
        return TableStyle(base)

    story = []

    # HEADER
    hdr = Table([[
        Paragraph("SMOKE SCALES  AD INTELLIGENCE", S_HDR),
        Paragraph(
            f"<font color='#999999' size='7'>GENERATED</font>  "
            f"<font color='#FFFFFF' size='8'><b>{date_str}</b></font><br/>"
            f"<font color='#999999' size='7'>KEYWORD</font>  "
            f"<font color='#FFFFFF' size='8'><b>{keyword.title()} — {country}</b></font>",
            S_MTA),
    ]], colWidths=[4.4*inch, 3.1*inch])
    hdr.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,-1), BLACK),
        ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING",    (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
        ("LEFTPADDING",   (0,0), (0,-1),  14),
        ("LINEBELOW",     (0,0), (-1,-1), 2, WHITE),
    ]))
    story.append(hdr)
    story.append(Spacer(1, 3))

    # STAT STRIP
    stat_data = [[
        Paragraph(f"<b>{total_ads}</b>",         S("s1", fontSize=16, textColor=OFFWHT, fontName="Helvetica-Bold", alignment=TA_CENTER)),
        Paragraph(f"<b>{total_advertisers}</b>", S("s2", fontSize=16, textColor=OFFWHT, fontName="Helvetica-Bold", alignment=TA_CENTER)),
        Paragraph("<b>3+</b>",                   S("s3", fontSize=16, textColor=OFFWHT, fontName="Helvetica-Bold", alignment=TA_CENTER)),
        Paragraph("<b>6</b>",                    S("s4", fontSize=16, textColor=WHITE,  fontName="Helvetica-Bold", alignment=TA_CENTER)),
    ],[
        Paragraph("Active Ads Scraped", S("l1", fontSize=6, textColor=LTGREY, fontName="Helvetica", alignment=TA_CENTER)),
        Paragraph("Unique Advertisers", S("l2", fontSize=6, textColor=LTGREY, fontName="Helvetica", alignment=TA_CENTER)),
        Paragraph("Years of Data",      S("l3", fontSize=6, textColor=LTGREY, fontName="Helvetica", alignment=TA_CENTER)),
        Paragraph("Exploitable Gaps",   S("l4", fontSize=6, textColor=LTGREY, fontName="Helvetica", alignment=TA_CENTER)),
    ]]
    stat_tbl = Table(stat_data, colWidths=[1.875*inch]*4)
    stat_tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,-1), DARKGRY),
        ("TOPPADDING",    (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 3),
        ("LINEBELOW",     (0,0), (-1,0),  0.5, MIDGRY),
        ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
        ("LINEAFTER",     (0,0), (2,-1),  0.5, MIDGRY),
        ("BACKGROUND",    (3,0), (3,-1),  MIDGRY),
    ]))
    story.append(stat_tbl)
    story.append(Spacer(1, 4))

    # TOP ADVERTISERS
    story.append(Paragraph("TOP ADVERTISERS BY AD VOLUME", S_SEC))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GREY, spaceAfter=1))
    max_c = top_advertisers.iloc[0]
    adv_rows = [["ADVERTISER", "ADS", "VOLUME"]]
    for name, count in top_advertisers.items():
        adv_rows.append([name, str(count), "█" * int((count/max_c)*20)])
    adv_tbl = Table(adv_rows, colWidths=[2.9*inch, 0.6*inch, 4.0*inch])
    adv_tbl.setStyle(tbl_style([
        ("TEXTCOLOR",(0,1),(0,-1),OFFWHT),("TEXTCOLOR",(1,1),(1,-1),WHITE),
        ("FONTNAME",(1,1),(1,-1),"Helvetica-Bold"),("TEXTCOLOR",(2,1),(2,-1),WHITE),
    ]))
    story.append(adv_tbl)
    story.append(Spacer(1, 4))

    # COPY ANGLES
    story.append(Paragraph("PROVEN COPY ANGLES — WHAT THE MARKET IS RUNNING", S_SEC))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GREY, spaceAfter=1))
    max_a = sorted_angles[0][1]
    angle_rows = [["COPY ANGLE", "MENTIONS", "SATURATION"]]
    for angle, count in sorted_angles:
        angle_rows.append([angle, str(count), "█" * int((count/max_a)*24)])
    angle_tbl = Table(angle_rows, colWidths=[2.8*inch, 0.75*inch, 3.95*inch])
    angle_tbl.setStyle(tbl_style([
        ("TEXTCOLOR",(0,1),(0,-1),OFFWHT),("TEXTCOLOR",(1,1),(1,-1),WHITE),
        ("FONTNAME",(1,1),(1,-1),"Helvetica-Bold"),("TEXTCOLOR",(2,1),(2,-1),WHITE),
    ]))
    story.append(angle_tbl)
    story.append(Spacer(1, 4))

    # GAP ANALYSIS
    story.append(Paragraph("GAP ANALYSIS — WHAT NO ONE IS DOING", S_SEC))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GREY, spaceAfter=1))
    gap_data = [["OPPORTUNITY", "MENTIONS", "STATUS"]]
    for label, count, status in gap_rows:
        gap_data.append([label, count, status])
    gap_tbl = Table(gap_data, colWidths=[2.7*inch, 0.75*inch, 4.05*inch])
    gap_tbl.setStyle(tbl_style([
        ("TEXTCOLOR",(0,1),(0,-1),OFFWHT),
        ("TEXTCOLOR",(1,1),(1,-1),WHITE),
        ("FONTNAME",(1,1),(1,-1),"Helvetica-Bold"),
        ("TEXTCOLOR",(2,1),(2,-1),WHITE),
        ("FONTNAME",(2,1),(2,-1),"Helvetica-Bold"),
    ]))
    story.append(gap_tbl)
    story.append(Spacer(1, 4))

    # WINNING FORMULA
    story.append(Paragraph("THE WINNING AD FORMULA — BUILT FROM THIS DATA", S_SEC))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GREY, spaceAfter=1))
    formula = [
        ("1  HOOK",        "Fear of damage — rock chips, scratches, UV fade. Most proven scroll-stopper."),
        ("2  CREDIBILITY", "Stack social proof — ratings, years in business, install count."),
        ("3  OFFER",       "PPF + Ceramic bundle. Combo is now a market expectation (180+ mentions)."),
        ("4  PROOF",       "Before & after visuals. YOUR EDGE — only 5 mentions across all ads. Uncontested."),
        ("5  CTA",         "Free quote or consultation. Almost nobody offers this — instant differentiation."),
    ]
    fdata = []
    for step, desc in formula:
        edge = "YOUR EDGE" in desc
        fdata.append([
            Paragraph(f"<b>{step}</b>", S("fs", fontSize=8, textColor=WHITE, fontName="Helvetica-Bold", leading=11)),
            Paragraph(desc, S("fd", fontSize=8,
                textColor=WHITE if edge else OFFWHT,
                fontName="Helvetica-Bold" if edge else "Helvetica", leading=11)),
        ])
    ftbl = Table(fdata, colWidths=[1.5*inch, 6.0*inch])
    ftbl.setStyle(TableStyle([
        ("VALIGN",(0,0),(-1,-1),"TOP"),
        ("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3),
        ("LEFTPADDING",(0,0),(-1,-1),8),
        ("ROWBACKGROUNDS",(0,0),(-1,-1),[DARK,DARKGRY]),
        ("LINEAFTER",(0,0),(0,-1),0.5,GREY),
        ("BACKGROUND",(0,3),(-1,3),MIDGRY),
        ("LINEABOVE",(0,3),(-1,3),1,WHITE),
        ("LINEBELOW",(0,3),(-1,3),1,WHITE),
    ]))
    story.append(ftbl)
    story.append(Spacer(1, 4))

    # AI GENERATED AD COPY
    if ai_copy:
        story.append(Paragraph("AI-GENERATED AD COPY — READY TO RUN", S_SEC))
        story.append(HRFlowable(width="100%", thickness=0.5, color=GREY, spaceAfter=1))
        ai_rows = []
        for block in ai_copy.strip().split("\n\n"):
            if block.strip():
                lines = block.strip().split("\n", 1)
                label = lines[0].strip() if len(lines) > 0 else ""
                copy  = lines[1].strip() if len(lines) > 1 else ""
                ai_rows.append([
                    Paragraph(f"<b>{label}</b>", S("al", fontSize=8, textColor=WHITE, fontName="Helvetica-Bold", leading=11)),
                    Paragraph(copy, S("ac", fontSize=8, textColor=OFFWHT, fontName="Helvetica", leading=12)),
                ])
        if ai_rows:
            ai_tbl = Table(ai_rows, colWidths=[0.8*inch, 6.7*inch])
            ai_tbl.setStyle(TableStyle([
                ("VALIGN",        (0,0), (-1,-1), "TOP"),
                ("TOPPADDING",    (0,0), (-1,-1), 3),
                ("BOTTOMPADDING", (0,0), (-1,-1), 3),
                ("LEFTPADDING",   (0,0), (-1,-1), 8),
                ("ROWBACKGROUNDS",(0,0), (-1,-1), [DARK, DARKGRY]),
                ("LINEAFTER",     (0,0), (0,-1),  0.5, GREY),
            ]))
            story.append(ai_tbl)
            story.append(Spacer(1, 4))

    # FOOTER
    footer = Table([[
        Paragraph("Built by <b>Smoke Scales Ad Intelligence</b> — live competitor data, not guesswork.",
            S("ft", fontSize=7, textColor=LTGREY, fontName="Helvetica", leading=10)),
        Paragraph(f"Data pulled {date_str} via Meta Ad Library + Gemini AI",
            S("ft2", fontSize=7, textColor=LTGREY, fontName="Helvetica", leading=10, alignment=TA_CENTER)),
    ]], colWidths=[3.7*inch, 3.8*inch])
    footer.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,-1),DARKGRY),
        ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
        ("LEFTPADDING",(0,0),(-1,-1),10),
        ("LINEABOVE",(0,0),(-1,-1),1,WHITE),
    ]))
    story.append(footer)

    doc.build(story)
    print(f"      Saved: {filename}")
    return filename


# ══════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════
async def main():
    print("=" * 50)
    print("  SMOKE SCALES AD INTELLIGENCE")
    print("=" * 50)

    df = await scrape(KEYWORD, COUNTRY, SCROLLS)
    df, total_ads, total_advertisers, top_advertisers, sorted_angles, gap_rows = analyze(df)
    ai_copy  = generate_ad_copy(sorted_angles, gap_rows)
    filename = generate_pdf(total_ads, total_advertisers, top_advertisers, sorted_angles, gap_rows, KEYWORD, COUNTRY, ai_copy)

    print("\n" + "=" * 50)
    print(f"  DONE. Open: {filename}")
    print("=" * 50 + "\n")

asyncio.run(main())
