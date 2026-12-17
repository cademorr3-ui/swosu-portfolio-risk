"""Builds docs/SWOSU Portfolio Risk - Methodology and Testing.docx (python-docx). Run: python3 docs/make_methodology.py"""
import json, os, datetime, collections
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BLUE = RGBColor(0x00, 0x3C, 0x71)
GRAY = RGBColor(0x56, 0x60, 0x6B)

idx = json.load(open(os.path.join(ROOT, "index.json")))
kinds = collections.Counter(l.split("\t")[2] for l in idx["list"].strip().split("\n"))
total = sum(kinds.values())
asof = datetime.datetime.fromisoformat(idx["asOf"]).strftime("%B %-d, %Y")
n = lambda x: f"{x:,}"

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
for side in ("left_margin", "right_margin"):
    setattr(sec, side, Inches(1))
sec.top_margin = sec.bottom_margin = Inches(0.9)

st = doc.styles
st["Normal"].font.name = "Calibri"
st["Normal"].font.size = Pt(11)
st["Normal"].paragraph_format.space_after = Pt(6)
st["Normal"].paragraph_format.line_spacing = 1.15
for name, size, before in (("Title", 26, 0), ("Heading 1", 16, 18), ("Heading 2", 12.5, 12)):
    s = st[name]
    s.font.name = "Calibri"
    s.font.size = Pt(size)
    s.font.bold = True
    s.font.color.rgb = BLUE
    s.paragraph_format.space_before = Pt(before)
    s.paragraph_format.space_after = Pt(6)
    s.paragraph_format.keep_with_next = True
    rpr = s.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    rf = OxmlElement("w:rFonts") if rf is None else rf
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), "Calibri")
    if rf.getparent() is None:
        rpr.append(rf)
# Title style has a bottom border by default in some templates; keep it clean
st["Title"].paragraph_format.space_after = Pt(2)


def rule(p, color="003C71", size=12):
    ppr = p._p.get_or_add_pPr()
    b = OxmlElement("w:pBdr")
    e = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", str(size)), ("w:space", "6"), ("w:color", color)):
        e.set(qn(k), v)
    b.append(e)
    ppr.append(b)


def para(text, bold_lead=None, style=None, italic=False, color=None, size=None):
    p = doc.add_paragraph(style=style)
    if bold_lead:
        r = p.add_run(bold_lead + " ")
        r.bold = True
    r = p.add_run(text)
    r.italic = italic
    if color:
        r.font.color.rgb = color
    if size:
        r.font.size = Pt(size)
    return p


def bullets(items):
    for it in items:
        if isinstance(it, tuple):
            para(it[1], bold_lead=it[0], style="List Bullet")
        else:
            para(it, style="List Bullet")


def shade(cell, hexcolor):
    tcpr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), hexcolor)
    tcpr.append(sh)


def table(header, rows, widths):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(h)
        r.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        r.font.size = Pt(10)
        shade(c, "003C71")
    for k, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            r = cells[i].paragraphs[0].add_run(str(v))
            r.font.size = Pt(10)
            if k % 2:
                shade(cells[i], "F1F4F7")
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Inches(w)
        trpr = row._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit")
        trpr.append(cs)
    # repeat header row
    h = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    h.append(th)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


# ---------- Cover ----------
p = para("SWOSU Investment Group", color=GRAY, size=12)
p.paragraph_format.space_after = Pt(0)
doc.add_paragraph("Portfolio Risk App: Methodology and Testing", style="Title")
p = para(f"How the app's data and risk figures are produced, how each part is tested, and why each method was chosen. Data as of {asof}.", color=GRAY)
rule(p)

doc.add_heading("Summary", level=1)
para("The Portfolio Risk app measures how much risk the group's portfolio carries and compares it with the group's own comfort range. "
     "It does this with standard, published methods that a reader can check by hand: volatility from daily returns, beta against the S&P 500, "
     "parametric value at risk, maximum drawdown, the Sharpe ratio, each holding's share of total risk, and historical stress scenarios.")
para(f"The data covers {n(total)} tickers from Yahoo Finance: {n(kinds['S'])} stocks, {n(kinds['E'])} ETFs, {n(kinds['M'])} mutual funds "
     f"(including every bond fund and listed private credit funds) and {n(kinds['C'])} money-market funds, each with up to three years of daily prices.")
para("Every stage is tested before anything reaches the group:")
bullets([
    ("Data checks.", "The download script refuses to publish if fewer than 900 tickers come back or the S&P 500 benchmark (SPY) is missing, so good data is never replaced by bad."),
    ("Calculation checks.", "A separate program recomputed every figure for a sample portfolio and matched the app exactly."),
    ("Page checks.", "Each version is loaded in a real browser with the full data set, at desktop and phone widths, before it is published."),
])

# ---------- Data ----------
doc.add_heading("1. Where the data comes from", level=1)
para("All prices and fund details come from Yahoo Finance. Yahoo was chosen because it is free, it covers stocks, ETFs, mutual funds, "
     "money-market funds and interval funds in one place, and its price history is adjusted for dividends and splits, which risk "
     "measures need. Paid sources such as Bloomberg or Morningstar Direct are more complete but are not available to the group.")
doc.add_heading("What is covered and why", level=2)
table(["Group", "How tickers are found", "Why"], [
    ["US stocks", "Yahoo's stock screener, split into seven market-cap bands, plus the Nasdaq Trader symbol directory", "The screener returns at most 10,000 results per search, so splitting by size reaches all ~20,000 US stocks, including OTC"],
    ["ETFs", "Nasdaq Trader directory (every exchange-listed ETF) plus a hand-picked core list", "Exchange listings are the official, complete record"],
    ["Mutual funds", "The 10,000 largest share classes by assets", "Covers nearly all money held in mutual funds while keeping the data small enough to load quickly"],
    ["Bond funds", "Every fund in Yahoo's 37 bond categories (Treasury, corporate, high yield, municipal, bank loan, international and others)", "Bond funds are the main tool for lowering risk, so all of them are included, not only the largest"],
    ["Private credit", "A curated list of interval and tender-offer funds (e.g. VFLEX, CCLFX, CRDIX, CADUX)", "Yahoo gives most of these no category, so they are labelled by hand to be treated correctly"],
    ["Money-market funds", "A curated list of 30 major funds", "Counted as cash: their price is held at $1"],
    ["Anything else", "Any ticker a member adds is fetched at the next refresh", "Nothing on Yahoo is out of reach"],
], [1.2, 2.6, 2.7])

doc.add_heading("How the data is kept current", level=2)
bullets([
    ("Full history once.", "A new ticker gets three years (753 trading days) of dividend-adjusted daily closes."),
    ("Recent prices after that.", "Later updates download only the last few days, 20 tickers per request. A full refresh of all 34,000+ tickers would take hours and be slowed by Yahoo; the incremental update takes minutes."),
    ("Guard against distributions.", "If a fund, or a stock that pays dividends, falls 3% or more in a day, the script re-downloads its adjusted history, because the drop may be a dividend or capital-gain distribution rather than a real loss."),
    ("Thinly traded stocks.", "Small stocks that skip trading days are measured from their last real trade, not treated as missing."),
    ("Monthly full refresh.", "Each update also re-downloads full history for a rotating 1/30th of all tickers, so every ticker is fully refreshed once a month."),
    ("Throttling.", "Yahoo slows down large bursts of requests. Failed downloads are retried slowly, and a ticker that still fails keeps its previous history instead of dropping out of the app."),
    ("Fund details.", "Expense ratios, categories, sectors and yields are cached and refreshed every 30 days, since they change slowly."),
    ("When it runs.", "Saving the portfolio in the app records a refresh request. Claude refreshes on request; an automatic cloud refresh is set up and will be turned on once its network access to Yahoo is allowed."),
])

# ---------- Measures ----------
doc.add_heading("2. How each risk figure is calculated", level=1)
para("All figures use daily returns over the chosen look-back period (the last 3 years by default, or the last 1 year), weighted by today's allocations. "
     "Three years was chosen as the default because it includes a full market cycle with the 2022 rate shock, a sharp sell-off and a recovery; one year "
     "shows current conditions. Holdings with no price data are left out and flagged.")
table(["Measure", "How it is calculated", "Why this method"], [
    ["Volatility", "Standard deviation of daily portfolio returns × √252", "The most widely used measure of risk; annualising with 252 trading days is the industry convention"],
    ["Risk score (0–100)", "Annual volatility × 4, capped at 100. Bands: Conservative 0–15, Moderate 15–50, Aggressive 50–85, Very Aggressive 85–100", "Modelled on Morningstar's Portfolio Risk Score, which advisors already use. It turns volatility into one number the group can compare with its comfort range (45–60). The S&P 500 scores about 64"],
    ["1-day value at risk, 95%", "1.645 × daily volatility × portfolio value", "Parametric VaR is simple and transparent. It answers: on 1 day in 20, the loss should be at least this much"],
    ["Beta", "Covariance of portfolio and SPY returns ÷ variance of SPY returns", "Shows how strongly the portfolio follows the market; also drives the stress tests"],
    ["Maximum drawdown", "Largest fall from a peak to a later low in the cumulative return", "Captures the worst experience an investor actually lived through, which volatility alone hides"],
    ["Sharpe ratio", "(Annualised return − 4%) ÷ annual volatility", "Measures return per unit of risk; 4% approximates the current Treasury bill rate"],
    ["Risk share", "Weight × covariance(holding, portfolio) ÷ portfolio variance", "Euler risk decomposition: the shares add up to 100%, so it shows which holdings really drive risk, not just which are largest"],
    ["Correlation", "Pearson correlation of daily returns for the largest holdings", "Shows which holdings move together and add little diversification"],
], [1.25, 2.55, 2.7])

doc.add_heading("Style box and allocation", level=2)
bullets([
    ("Size.", "Large is a market cap of $15 billion or more, mid $3–15 billion, small under $3 billion; these match common index definitions."),
    ("Style.", "Each stock is ranked against all US stocks worth $2 billion or more on forward P/E, price-to-book, revenue growth and dividend yield (inverted). The average rank sets value (bottom 40%), blend or growth (top 40%). Using several measures avoids one odd figure deciding a stock's style."),
    ("Funds.", "Funds take their size, style and asset class from their Morningstar category, as reported by Yahoo."),
    ("Asset classes.", "Stocks, stock and mixed funds, bonds (including private credit), commodities and cash (including money-market funds)."),
])

doc.add_heading("Stress tests", level=2)
para("Each scenario repeats a past market move. Stocks and stock funds lose the market move × their own beta (limited to 0–2.5), "
     "bonds and commodities take that period's actual move, and technology holdings take an extra loss in the tech sell-off.")
table(["Scenario", "Stocks", "Bonds", "Gold and commodities", "Extra for technology"], [
    ["2008 financial crisis", "−51%", "+6%", "+4%", "–"],
    ["2020 Covid crash", "−34%", "+3%", "−4%", "–"],
    ["2022 rate shock", "−25%", "−17%", "−2%", "−10%"],
    ["Tech sell-off", "−10%", "+2%", "+2%", "−20%"],
    ["Market correction", "−10%", "+1%", "+2%", "–"],
], [1.8, 1.0, 1.0, 1.5, 1.2])
para("Why: historical scenarios are easy to explain and show losses in dollars the group can picture. Beta scaling lets each portfolio's "
     "own mix decide the result instead of assuming every stock falls the same amount.")

doc.add_heading("Private credit and private-markets funds", level=2)
para("Interval funds such as VFLEX report appraised values that move smoothly, so their measured volatility and beta look far lower than their "
     "real risk. The app therefore:")
bullets([
    "treats private credit as bonds for allocation, but in stress tests applies half of the stock market's fall, close to how high-yield credit behaved in 2008 and 2020;",
    "applies 80% of the stock market's fall to private-markets (private equity) funds;",
    "shows a risk flag whenever one is held, explaining the smoothing and that these funds can limit withdrawals;",
    "skips funds that only report a price once a month (for example AMSIX), because there are too few prices to measure risk.",
])

doc.add_heading("Risk flags", level=2)
table(["Flag", "Rule", "Why"], [
    ["Outside comfort range", "Risk score above or below the group's range", "The group's own target is the main test"],
    ["Sector concentration", "One sector over 30% of the portfolio (broad funds excluded)", "Holdings in one sector tend to fall together"],
    ["Single-position limit", "Any holding over 15%", "A common policy limit for student-managed funds"],
    ["Outsized risk", "Risk share over 1.5 × weight and over 8%", "Finds small positions that drive a large part of the risk"],
    ["Move together", "Correlation above 0.85 between two of the largest holdings", "Such pairs add little diversification"],
    ["Low bonds", "Bonds under 15% while above the comfort range", "Little cushion if stocks fall"],
    ["Low cash", "Cash under 3%", "Rebalancing may need forced sales"],
], [1.6, 2.5, 2.4])

# ---------- Testing ----------
doc.add_heading("3. How everything is tested", level=1)
doc.add_heading("Data tests (every refresh)", level=2)
table(["Test", "What it checks", "Why"], [
    ["Minimum coverage", "At least 900 tickers and the SPY benchmark must come back, or nothing is written", "A partial Yahoo outage must never replace good data with bad"],
    ["Missing-ticker report", "Every requested ticker without data is listed by name", "Gaps are visible, not silent. Twice the report showed large stocks (e.g. Boeing, Pfizer) missing because Yahoo slowed requests; this led to the slow retry and keep-previous-data safeguards"],
    ["History length", "A ticker needs at least 30 days of prices", "Too few prices give meaningless volatility and beta"],
    ["Distribution check", "Drops of 3%+ in income-paying holdings trigger a full adjusted re-download", "Prevents dividends from being counted as losses"],
    ["Publish guard", "The scheduled refresh checks the exit status, the ticker count (30,000+), all 128 data files and SPY before publishing", "Same reason as minimum coverage, applied to the automatic task"],
], [1.5, 2.6, 2.4])

doc.add_heading("Calculation tests", level=2)
para("The app's figures were recomputed by a separate Python program, written independently of the app's JavaScript, for a sample portfolio "
     "($250,000; 18% AAPL, 15% VTI, 14% MSFT, 12% NVDA, 12% BND, 10% VXUS, 6% TSLA, 5% GLD, 8% cash) over the 3-year window. Every figure matched:")
table(["Figure", "App", "Independent check"], [
    ["Volatility (annual)", "16.8%", "16.8%"],
    ["Risk score", "67", "67"],
    ["Beta vs S&P 500", "0.96", "0.96"],
    ["Maximum drawdown", "−18.7%", "−18.7%"],
    ["Sharpe ratio", "0.78", "0.78"],
    ["1-day VaR, 95%", "$4,358", "$4,358"],
    ["Risk shares (8 holdings)", "19.8%, 13.1%, 14.9%, 28.8%, 0.5%, 7.0%, 14.2%, 1.8%", "Same; they add up to exactly 100%"],
    ["S&P 500 (SPY) volatility and drawdown", "16.1%, −18.8%", "16.1%, −18.8%"],
], [2.0, 2.3, 2.2])
para("The first check differed by a few dollars in VaR. The cause was found and is intended: the app leaves out the first day of the window, whose return is always "
     "zero because there is no previous close. Once the check did the same, every figure matched.", italic=True, color=GRAY)
bullets([
    ("Benchmark sense check.", "The S&P 500's three-year volatility of 16.1% sits within its usual long-run range of about 15–20%."),
    ("Incremental against full download.", "Stored returns for 59 randomly chosen tickers (stocks, ETFs and mutual funds) were compared with freshly downloaded full histories over 750 days. "
     "54 matched on every day. The other 5 differed on one or two days: late-arriving prices for thinly traded OTC stocks (fixed automatically, since each update recalculates the last two days), "
     "one missing mutual-fund day and one ETF whose history was later adjusted for a distribution. As a result, each update now also re-downloads full history for a rotating 1/30th of all tickers, "
     "so every ticker is fully refreshed once a month and such gaps heal on their own."),
    ("Matching file lookup.", "The data is split into 128 files by a hash of the ticker. The same hash is used in the download script (Python) and the app (JavaScript); a test set confirmed every ticker is found in the file where the app looks for it."),
    ("Private credit.", "With 4% of the sample moved into VFLEX, the app measured its volatility at only 2.2% and beta at 0.03 (the smoothing problem), applied half the stock market's fall in stress tests (the 2008 loss went from −47.0% to −48.0%) and showed the private credit warning."),
    ("Cash handling.", "Money-market funds and uninvested cash add zero volatility and take no loss in stress tests, and count toward the cash flag."),
])

doc.add_heading("Page tests (every new version)", level=2)
bullets([
    ("Script check.", "The app's code is compiled before publishing to catch syntax errors, because one error would blank the page."),
    ("Browser test.", "The page is loaded in Google Chrome against the full data set, and the rendered text (score, holdings, stress tests, flags) is read back and checked."),
    ("Layout.", "Screenshots at desktop and phone widths confirm nothing overflows and every section is readable."),
    ("Saving and refresh requests.", "Saving and undo write the portfolio to the group's shared database and record a refresh request listing any tickers without data; the status line shows the request until fresh data arrives."),
])

# ---------- Limits ----------
doc.add_heading("4. Known limitations", level=1)
bullets([
    ("History-based.", "Every figure assumes the past three years (or one year) are a fair guide to the future. Regime changes can make them wrong."),
    ("Normal-distribution VaR.", "Parametric VaR understates losses on extreme days, since real returns have fatter tails. Maximum drawdown and the stress tests partly cover this."),
    ("Today's weights.", "Figures apply today's allocations to the whole period; they are not the group's actual past performance."),
    ("Yahoo data.", "Yahoo can be late or wrong for small or thinly traded securities and has no price history for some private funds."),
    ("Approximate scenarios.", "Stress-test moves are rounded historical figures, and beta scaling is linear; real crashes are not."),
    ("Not advice.", "The app is for education and discussion, not investment advice."),
])

# footer with page numbers
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = fp.add_run("SWOSU Investment Group · Portfolio Risk App: Methodology and Testing · page ")
r.font.size = Pt(9); r.font.color.rgb = GRAY
r2 = fp.add_run()
for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
    if tag:
        e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), tag); r2._r.append(e)
    else:
        e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = text; r2._r.append(e)
r2.font.size = Pt(9); r2.font.color.rgb = GRAY

out = os.path.join(HERE, "SWOSU Portfolio Risk - Methodology and Testing.docx")
doc.save(out)
print(out)
