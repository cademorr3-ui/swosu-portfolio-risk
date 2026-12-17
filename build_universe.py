#!/usr/bin/env python3
"""Build the market data for the SWOSU Portfolio Risk page from Yahoo Finance.

Writes, next to this script:
  index.json       search list (ticker, name, kind) for every ticker, plus the trading dates
  data/N.json      statistics and 3 years of daily returns per ticker, split into NSHARD files by a hash of the ticker
  profiles.json    cached sector / category / fundamentals (not published; saves re-fetching them every run)

Usage: python3 build_universe.py [--full] [EXTRA TICKERS ...]
Covers every US stock on Yahoo Finance (screener, split into market-cap bands), every US-listed stock and ETF (Nasdaq Trader
symbol directory), the S&P 500, the TOP_FUNDS largest mutual funds by assets, money-market funds, every ticker already in the
data (so tickers added on request stay), and any extra tickers given.

Normal runs are incremental: prices for tickers already in the data come from Yahoo's multi-ticker spark endpoint (20 per
request), and only new tickers, or ones with a suspicious drop (a likely dividend or distribution), get a full adjusted history.
--full re-downloads every history and every profile.
"""
import json, os, re, sys, time, datetime, statistics, html, bisect
import urllib.request, urllib.parse, urllib.error, http.cookiejar
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0"}
BENCH = "SPY"
ETFS = """SPY VOO IVV VTI QQQ QQQM DIA IWM IJH IJR VUG VTV SCHD VIG VYM RSP MDY VXUS VEA VWO EFA EEM IEFA IEMG
ITOT SCHB SCHX SCHG SCHV SCHA SCHF SCHE SPLG SPYG SPYV SPDW SPEM IWB IWF IWD IWO IWN IWR IWS IWP IWV VV VO VB VBR VBK VOT VOE
MGK MGV MGC VT ACWI IXUS VGK VPL EWJ EWZ EWC EWU EWG FXI MCHI INDA KWEB DGRO DVY SDY NOBL HDV SPHD SPYD JEPI JEPQ DIVO QYLD XYLD
USMV SPLV MTUM QUAL VLUE SIZE COWZ AVUV AVDV AVUS DFAC DFAS DFAI DFUS DGRW FNDX VONG VONV VTWO VXF VTEB BSV BIV BLV VGSH VGIT VGLT
VMBS VTIP SCHZ SCHP SCHO SCHR SGOV BIL SHV SHY IEI IEF TLH TLT EDV GOVT MBB VCSH VCIT VCLT IGSB IGIB IGLB USIG JNK SJNK HYG USHY
EMB VWOB BNDX IAGG MUB SUB HYD TFI JPST MINT NEAR FLOT ICSH BND AGG LQD TIP BNDW FBND JAAA
GLD IAU GLDM SGOL SLV PPLT DBC PDBC GSG USO UNG DBA CPER VNQ SCHH XLRE IYR REET VNQI
XLK XLF XLE XLV XLY XLP XLI XLU XLB XLC VGT VFH VDE VHT VCR VDC VIS VPU VAW VOX FTEC FHLC FENY
SMH SOXX XBI IBB IHI KRE KBE XHB ITB XRT XME XOP OIH GDX GDXJ IGV SKYY HACK CIBR BOTZ ROBO ICLN TAN LIT URA PAVE ITA XAR JETS
ARKK ARKG ARKW TQQQ SQQQ SSO UPRO SPXL SH PSQ IBIT FBTC ETHA""".split()
MUTUAL_FUNDS = """VFIAX VFINX FXAIX SWPPX VTSAX VTSMX FSKAX FZROX SWTSX VTIAX VGTSX FTIHX FZILX SWISX VBTLX VBMFX FXNAX FZILX SWAGX
VIGAX VVIAX VIMAX VSMAX VSIAX VSGAX VMGMX VMVAX VEXAX FSMAX FSMDX FSSNX FSPGX FLCOX VEMAX VTMGX VEUSX VPADX VFWAX VGSLX FSRNX
VWELX VWIAX VBIAX VSCGX VASGX VSMGX VASIX VWINX VTINX VTTVX VTWNX VTTHX VTHRX VTIVX VFORX VTTSX VFIFX VFFVX VLXVX
VWUSX VPMCX VPMAX VHCAX VGHCX VGHAX VGENX VDIGX VDADX VEIPX VHDYX VQNPX VWNDX VWNFX VUVLX VCVLX
VFSTX VFSUX VBIRX VSGBX VFITX VFIUX VUSTX VUSUX VWESX VWETX VWEHX VWEAX VIPSX VAIPX VWITX VWIUX VMLTX VWSTX VWALX
FCNTX FBGRX FDGRX FMAGX FLPSX FBALX FPURX FDEQX FDVLX FEQIX FEQTX FOCPX FGRIX FSELX FSPHX FBIOX FSCSX FDLSX FLVCX FMCSX FTRNX
FDIKX FFFHX FFFGX FFTHX FFFFX FFFEX FTBFX FTHRX FIPDX FSHBX FGOVX FAGIX FHIGX FSRRX FSPSX FPADX FSGGX
AGTHX GFAFX AIVSX AMCPX ANCFX ANWPX CWGIX AEPGX ABALX AMECX CAIBX AWSHX NEWFX SMCWX ABNDX AHITX AFTEX BFAFX
DODGX DODFX DODIX DODBX DODWX PRGFX TRBCX PRWCX PRNHX PRDGX PRBLX PRHSX PRMTX PRGTX POAGX PRIDX TRRBX TRRCX TRRDX
PIMIX PTTRX PTTAX PONAX PONPX PIGIX PHIYX MWTRX MWTIX MWCRX OAKMX OAKIX OAKBX FMIHX FMIJX HACAX JAGIX JANSX MFEGX MEIAX
TWCUX TWGTX TWCGX TWVLX LSBRX LSGRX SEQUX GSRAX PARMX PRBLX PRPFX FCVSX FSHCX FIVFX FSMVX WFSPX CSRSX""".split()
MONEY_MARKETS = """SPAXX FDRXX FZFXX FZDXX SPRXX FGTXX FTEXX FMPXX VMFXX VMRXX VUSXX VMSXX VCTXX VYFXX SWVXX SNVXX SNSXX SNOXX SWTXX
SUTXX TTTXX TFDXX GOFXX JTSXX MVRXX FRGXX DGCXX OGVXX PRRXX TRRXX""".split()

# Private credit and private-markets funds (interval and tender-offer funds, and listed credit funds). Yahoo gives most of
# them no category, so they are labelled here. Funds that only report a monthly price have too little history and are skipped.
PRIVATE_CREDIT = """VFLEX CCLFX CELFX CLDFX CRDIX CRDFX CRDMX CGCCX CRDLX CRDTX NICHX TAKNX TAKAX TAKMX TAKLX TAKYX TAKIX TAKUX
PFLEX PFASX PFFLX PFALX PFAIX CADUX CADCX CADZX CADSX CADFX CADEX CADWX TMAYX TMACX TMARX TARBX CRDEX FTPCX FTCAX FBLUX FBPAX
ARDC""".split()
PRIVATE_MARKETS = """AMSIX AMSAX AMSDX XHLIX XHLDX XHSIX XHSRX XHSYX XHIYX XHIIX XSPIX XPMIX XPMSX XPMDX STRUX STPEX""".split()
BOND_CATEGORIES = """Intermediate Core Bond|Intermediate Core-Plus Bond|Short-Term Bond|Ultrashort Bond|Long-Term Bond|Intermediate Government
Short Government|Long Government|Inflation-Protected Bond|Short-Term Inflation-Protected Bond|High Yield Bond|Bank Loan|Multisector Bond
Nontraditional Bond|Global Bond|Global Bond-USD Hedged|Emerging Markets Bond|Emerging-Markets Local-Currency Bond|Corporate Bond
Preferred Stock|Securitized Bond - Diversified|Securitized Bond - Focused|Muni National Interm|Muni National Short|Muni National Long
High Yield Muni|Muni Single State Interm|Muni Single State Short|Muni Single State Long|Muni California Intermediate|Muni California Long
Muni New York Intermediate|Muni New York Long|Muni Massachusetts|Muni Minnesota|Muni New Jersey|Muni Ohio|Muni Pennsylvania
Miscellaneous Fixed Income|Private Debt""".replace("\n", "|").split("|")

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def get(url, tries=3):
    for i in range(tries):
        try:
            with opener.open(urllib.request.Request(url, headers=UA), timeout=25) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404 or i == tries - 1:
                raise
            time.sleep((10 if e.code == 429 else 1.5) * (i + 1))
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))


def sp500():
    """S&P 500 list from Wikipedia; falls back to sp500.txt (saved on each successful fetch) if Wikipedia can't be reached."""
    cache = os.path.join(HERE, "sp500.txt")
    try:
        syms = _sp500_wiki()
        if len(syms) >= 480:
            with open(cache, "w") as f:
                f.write("\n".join(syms) + "\n")
            return syms
    except Exception as e:
        print(f"Wikipedia unavailable ({e}); using sp500.txt", flush=True)
    with open(cache) as f:
        return [l.strip() for l in f if l.strip()]


def _sp500_wiki():
    page = get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies").decode("utf-8", "replace")
    table = page.split('id="constituents"', 1)[1].split("</table>", 1)[0]
    syms = []
    for row in table.split("<tr")[2:]:
        m = re.search(r"<td[^>]*>\s*<a[^>]*>([^<]+)</a>", row)
        if m:
            syms.append(html.unescape(m.group(1)).strip().replace(".", "-"))
    return syms


NOT_COMMON = re.compile(r"\b(Warrants?|Rights?|Units?|Preferred|Depositary Shares? Representing|Notes? due|Debentures?|Subordinated|Trust Preferred)\b|%", re.I)


def us_listed():
    """Every US-listed stock and ETF (Nasdaq Trader symbol directory); falls back to listed.txt if it can't be reached."""
    cache = os.path.join(HERE, "listed.txt")
    try:
        syms = []
        for f, sym_col in (("nasdaqlisted", "Symbol"), ("otherlisted", "ACT Symbol")):
            lines = get(f"https://www.nasdaqtrader.com/dynamic/SymDir/{f}.txt").decode("utf-8", "replace").splitlines()
            head = lines[0].split("|")
            for line in lines[1:]:
                r = dict(zip(head, line.split("|")))
                sym = r.get(sym_col, "")
                if not sym or r.get("Test Issue") == "Y" or "$" in sym:
                    continue
                if r.get("ETF") != "Y" and NOT_COMMON.search(r.get("Security Name", "")):
                    continue
                syms.append(sym.replace(".", "-"))
        if len(syms) >= 8000:
            with open(cache, "w") as fh:
                fh.write("\n".join(syms) + "\n")
            return syms
    except Exception as e:
        print(f"Nasdaq symbol directory unavailable ({e}); using listed.txt", flush=True)
    with open(cache) as fh:
        return [l.strip() for l in fh if l.strip()]


def crumb():
    try:
        opener.open(urllib.request.Request("https://fc.yahoo.com", headers=UA), timeout=15)
    except Exception:
        pass  # fc.yahoo.com answers 404 but sets the cookie
    return get("https://query1.finance.yahoo.com/v1/test/getcrumb").decode().strip()


def raw(d, k):
    v = (d or {}).get(k)
    return v.get("raw") if isinstance(v, dict) else v


def quotes(syms, c):
    out = {}
    for i in range(0, len(syms), 50):
        part = ",".join(syms[i:i + 50])
        try:
            data = json.loads(get(f"https://query1.finance.yahoo.com/v7/finance/quote?symbols={urllib.parse.quote(part)}&crumb={c}"))
        except Exception as e:
            print(f"quote batch {i // 50} failed: {e}", flush=True)
            continue
        for q in data["quoteResponse"]["result"]:
            out[q["symbol"]] = q
    return out


def summary(sym, c):
    mods = "assetProfile,defaultKeyStatistics,financialData,fundProfile,summaryDetail"
    try:
        d = json.loads(get(f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{urllib.parse.quote(sym)}?modules={mods}&crumb={c}"))
        return d["quoteSummary"]["result"][0]
    except Exception:
        return {}


def chart(sym):
    try:
        d = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=3y&interval=1d"))["chart"]["result"][0]
    except Exception:
        return {}
    try:
        return _series(d)
    except Exception:
        return {}


def _series(d):
    meta = d["meta"]
    tz = datetime.timezone(datetime.timedelta(seconds=meta.get("gmtoffset", 0)))
    closes = (d["indicators"].get("adjclose") or [{}])[0].get("adjclose") or (d["indicators"].get("quote") or [{}])[0].get("close") or []
    s = {}
    for t, c in zip(d.get("timestamp") or [], closes):
        if c is not None:
            s[datetime.datetime.fromtimestamp(t, tz).strftime("%Y-%m-%d")] = c
    if meta.get("regularMarketPrice") and meta.get("regularMarketTime"):
        s[datetime.datetime.fromtimestamp(meta["regularMarketTime"], tz).strftime("%Y-%m-%d")] = meta["regularMarketPrice"]
    return s


SECTOR_WORDS = [("Technology", "Technology"), ("Communication", "Communication Services"), ("Financial", "Financial Services"),
                ("Health", "Healthcare"), ("Energy", "Energy"), ("Natural Resources", "Basic Materials"), ("Real Estate", "Real Estate"),
                ("Utilities", "Utilities"), ("Industrials", "Industrials"), ("Consumer Cyclical", "Consumer Cyclical"),
                ("Consumer Defensive", "Consumer Defensive")]
INTL = ("Foreign", "Emerging", "World", "Global", "International", "Europe", "China", "Japan", "India", "Pacific", "Latin")
BONDW = ("Bond", "Treasury", "Government", "Corporate", "Muni", "Inflation", "High Yield", "Ultrashort", "Short-Term", "Long-Term", "Intermediate",
         "Bank Loan", "Preferred", "Fixed Income", "Private Debt", "Securitized")


def classify_fund(cat, name):
    cat = cat or ""
    text = cat + " " + (name or "")
    if any(w in cat for w in BONDW) or "Bond" in (name or ""):
        return "Bond", "Fixed income", "—", "—"
    if any(w in text for w in ("Commodit", "Precious Metal", "Gold", "Silver", "Oil")):
        return "Commodity", "Commodities", "—", "—"
    if "Allocation" in cat or "Target" in cat or "Retirement" in text or "Balanced" in text:
        return "ETF", "Allocation", "Large", "Blend"
    m = re.search(r"(Large|Mid-Cap|Mid|Small)[ -]?(Value|Blend|Growth)", cat)
    size, style = (m.group(1).replace("-Cap", ""), m.group(2)) if m else ("Large", "Blend")
    if any(w in cat for w in INTL):
        return "ETF", "International", size, style
    for w, s in SECTOR_WORDS:
        if w in cat:
            return "ETF", s, size, style
    return "ETF", "Diversified", size, style


NSHARD = 128
FULL_DAYS = 753          # about 3 years of trading days
TOP_FUNDS = 10000        # largest mutual fund share classes by assets
PROFILE_MAX_AGE = 30     # days before a cached profile is refreshed
PROFILE_REFRESH_CAP = 2000
EQUITY_BANDS = [  # Yahoo's screener returns at most 10,000 rows per query, so stocks are fetched in market-cap bands
    [{"operator": "gte", "operands": ["intradaymarketcap", 10e9]}],
    [{"operator": "btwn", "operands": ["intradaymarketcap", 2e9, 10e9]}],
    [{"operator": "btwn", "operands": ["intradaymarketcap", 5e8, 2e9]}],
    [{"operator": "btwn", "operands": ["intradaymarketcap", 1e8, 5e8]}],
    [{"operator": "btwn", "operands": ["intradaymarketcap", 2.5e7, 1e8]}],
    [{"operator": "btwn", "operands": ["intradaymarketcap", 5e6, 2.5e7]}],
    [{"operator": "lt", "operands": ["intradaymarketcap", 5e6]}],
]


def shard(t):
    h = 0
    for ch in t:
        h = (h * 31 + ord(ch)) % 1000003
    return h % NSHARD


def screener(c, qt, operands, sort_field, limit=None):
    out, off = [], 0
    while True:
        body = {"offset": off, "size": 250, "sortField": sort_field, "sortType": "DESC", "quoteType": qt,
                "query": {"operator": "and", "operands": [{"operator": "eq", "operands": ["region", "us"]}] + operands},
                "userId": "", "userIdType": "guid"}
        url = f"https://query2.finance.yahoo.com/v1/finance/screener?crumb={c}&formatted=false&lang=en-US&region=US"
        for i in range(4):
            try:
                req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={**UA, "Content-Type": "application/json"})
                with opener.open(req, timeout=60) as r:
                    res = json.loads(r.read())["finance"]["result"][0]
                break
            except Exception:
                if i == 3:
                    raise
                time.sleep(5 * (i + 1))
        qs = res.get("quotes") or []
        out += [q["symbol"] for q in qs if q.get("symbol")]
        off += 250
        total = res.get("total") or 0
        if not qs or off >= min(total, 10000) or (limit and len(out) >= limit):
            return (out[:limit] if limit else out), total


def screened(c):
    """All US stocks plus the largest mutual funds from Yahoo's screener; falls back to screener.txt."""
    cache = os.path.join(HERE, "screener.txt")
    try:
        syms = []
        for ops in EQUITY_BANDS:
            got, total = screener(c, "EQUITY", ops, "intradaymarketcap")
            if total > 10000:
                print(f"warning: a market-cap band has {total} stocks; only 10,000 are reachable", flush=True)
            syms += got
        nstocks = len(syms)
        funds, _ = screener(c, "MUTUALFUND", [], "fundnetassets", TOP_FUNDS)
        bonds = []
        for cat in BOND_CATEGORIES:   # every bond fund, not only the largest
            got, _ = screener(c, "MUTUALFUND", [{"operator": "eq", "operands": ["categoryname", cat]}], "fundnetassets")
            bonds += got
        funds = list(dict.fromkeys(funds + bonds))
        syms += funds
        print(f"screener: {nstocks} stocks, {len(funds)} mutual funds ({len(bonds)} bond funds)", flush=True)
        if len(syms) >= 15000:
            with open(cache, "w") as f:
                f.write("\n".join(syms) + "\n")
            return syms
    except Exception as e:
        print(f"Yahoo screener unavailable ({e}); using screener.txt", flush=True)
    try:
        with open(cache) as f:
            return [l.strip() for l in f if l.strip()]
    except OSError:
        return []


def spark(syms, rng):
    """Unadjusted daily closes for up to 20 tickers per request."""
    url = "https://query1.finance.yahoo.com/v7/finance/spark?symbols=" + urllib.parse.quote(",".join(syms)) + f"&range={rng}&interval=1d"
    try:
        d = json.loads(get(url))
    except Exception:
        return {}
    out = {}
    for r in (d.get("spark") or {}).get("result") or []:
        try:
            out[r["symbol"]] = _series(r["response"][0])
        except Exception:
            pass
    return out


def profile(ss):
    ap, ks, fd, fp, sd = (ss.get(k) or {} for k in ("assetProfile", "defaultKeyStatistics", "financialData", "fundProfile", "summaryDetail"))
    p = {"sec": ap.get("sector"), "ind": ap.get("industry"), "cat": fp.get("categoryName"),
         "er": raw(fp.get("feesExpensesInvestment") or {}, "annualReportExpenseRatio") or raw(ks, "annualReportExpenseRatio"),
         "beta": raw(ks, "beta") or raw(ks, "beta3Year"), "rg": raw(fd, "revenueGrowth"), "eg": raw(fd, "earningsGrowth"),
         "pm": raw(fd, "profitMargins"), "fy": raw(sd, "yield"), "dy": raw(sd, "dividendYield"), "assets": raw(sd, "totalAssets")}
    return {k: v for k, v in p.items() if v not in (None, "")}


def load_previous():
    """Dates, returns, statistics and profiles from the last run (also reads the older universe.json + returns/ layout)."""
    dates, rets, stats = [], {}, {}
    try:
        with open(os.path.join(HERE, "index.json")) as f:
            dates = json.load(f)["dates"]
        ddir = os.path.join(HERE, "data")
        for name in os.listdir(ddir):
            if name.endswith(".json"):
                with open(os.path.join(ddir, name)) as f:
                    for t, v in json.load(f)["t"].items():
                        rets[t] = v.pop("r", None)
                        stats[t] = v
    except (OSError, ValueError, KeyError):
        try:
            with open(os.path.join(HERE, "universe.json")) as f:
                u = json.load(f)
            dates, stats = u["dates"], u["t"]
            rdir = os.path.join(HERE, "returns")
            for name in os.listdir(rdir):
                with open(os.path.join(rdir, name)) as f:
                    rets.update(json.load(f)["r"])
        except (OSError, ValueError, KeyError):
            pass
    rets = {t: r for t, r in rets.items() if r and len(r) == len(dates)}
    try:
        with open(os.path.join(HERE, "profiles.json")) as f:
            profs = json.load(f)
    except (OSError, ValueError):
        profs = {}
        day = (dates or ["2000-01-01"])[-1]
        for t, u in stats.items():  # seed from the older layout
            p = {k: u[k] for k in ("sec", "ind", "beta", "rg", "eg", "pm", "er") if k in u}
            if u.get("k") in ("ETF", "Mutual fund"):
                p.pop("sec", None)
                p.pop("ind", None)
                if u.get("ind") and u["ind"] != "Fund":
                    p["cat"] = u["ind"]
                if u.get("dy") is not None:
                    p["fy"] = u["dy"]
            elif u.get("dy") is not None:
                p["dy"] = u["dy"]
            p["_d"] = day
            profs[t] = p
    return dates, rets, stats, profs


def to_returns(series, dates, start=0, last=None):
    """Daily returns in basis points for dates[start:], given closes by date; `last` is the close before dates[start]."""
    r = []
    for d in dates[start:]:
        v = series.get(d)
        r.append(0 if v is None or last is None or not last else round((v / last - 1) * 10000))
        if v is not None:
            last = v
    return r


def main():
    t0 = time.time()
    args = sys.argv[1:]
    full = "--full" in args
    extra = [s.upper() for s in args if not s.startswith("--")]
    log = lambda m: print(f"{m} ({time.time() - t0:.0f}s)", flush=True)

    prev_dates, prev_r, prev_stats, profs = ([], {}, {}, {}) if full else load_previous()
    if full:
        _, _, prev_stats, profs = load_previous()
        prev_stats = {t: v for t, v in prev_stats.items()}
    c = crumb()
    syms = list(dict.fromkeys([BENCH] + sp500() + ETFS + MUTUAL_FUNDS + MONEY_MARKETS + PRIVATE_CREDIT + PRIVATE_MARKETS + us_listed() + screened(c) + extra + list(prev_stats)))
    log(f"{len(syms)} tickers")
    q = quotes(syms, c)
    log(f"quotes: {len(q)}")
    syms = [s for s in syms if s in q]

    today = datetime.date.today().isoformat()
    def stale(s):
        p = profs.get(s)
        return full or p is None or p.get("_d", "2000-01-01") < (datetime.date.today() - datetime.timedelta(days=PROFILE_MAX_AGE)).isoformat()
    need = [s for s in syms if s not in profs or full]
    need += sorted((s for s in syms if s in profs and not full and stale(s)), key=lambda s: profs[s].get("_d", ""))[:PROFILE_REFRESH_CAP]
    with ThreadPoolExecutor(6) as ex:
        for s, ss in zip(need, ex.map(lambda s: summary(s, c), need)):
            if ss:
                profs[s] = {**profile(ss), "_d": today}
    log(f"profiles fetched: {len(need)}")

    spy = chart(BENCH)
    if len(spy) < 200:
        sys.exit("No SPY history; nothing written.")
    dates = sorted(spy)[-FULL_DAYS:]

    # Incremental prices: re-derive the last two known days onward from spark closes.
    rets, full_hist = {}, []
    groups = {}
    for s in syms:
        r = prev_r.get(s)
        # a rotating 1/30th of tickers gets a full adjusted history each run, so stray gaps or later adjustments heal within a month
        rotate = shard(s) % 30 == datetime.date.today().toordinal() % 30
        if full or rotate or not r or not prev_dates or len(prev_dates) < 3 or prev_dates[-2] not in dates or q[s].get("quoteType") == "MONEYMARKET":
            full_hist.append(s)
            continue
        i = dates.index(prev_dates[-2])           # recompute from here; dates[i-1] is the anchor close
        gap = len(dates) - i
        rng = "5d" if gap <= 3 else "1mo" if gap <= 18 else "3mo" if gap <= 58 else None
        if rng is None or i == 0:
            full_hist.append(s)
            continue
        groups.setdefault(rng, []).append(s)
    all_grouped = [s for g in groups.values() for s in g]
    i = dates.index(prev_dates[-2]) if groups else 0
    def pays(s):   # a 3%+ drop in a fund, or in a stock that pays dividends, may be a distribution
        return q[s].get("quoteType") in ("ETF", "MUTUALFUND") or (q[s].get("trailingAnnualDividendRate") or 0) > 0
    order = ["5d", "1mo", "3mo"]
    while groups:
        retry = {}
        for rng, ss in groups.items():
            batches = [ss[k:k + 20] for k in range(0, len(ss), 20)]
            got = {}
            with ThreadPoolExecutor(8) as ex:
                for part in ex.map(lambda b: spark(b, rng), batches):
                    got.update(part)
            for s in ss:
                series = got.get(s)
                if series is None:
                    continue                       # no answer: full history below
                before = [d for d in series if d <= dates[i - 1]]
                if before:
                    anchor = series[max(before)]   # latest close on or before the anchor day (thinly traded stocks skip days)
                elif not any(d >= dates[i] for d in series):
                    rets[s] = [dict(zip(prev_dates, prev_r[s])).get(d, 0) for d in dates[:i]] + [0] * (len(dates) - i)
                    continue                       # no trades in the window at all
                else:
                    if rng != order[-1]:
                        retry.setdefault(order[order.index(rng) + 1], []).append(s)
                    continue
                new = to_returns(series, dates, i, anchor)
                if min(new or [0]) <= -300 and pays(s):
                    continue
                old = dict(zip(prev_dates, prev_r[s]))
                rets[s] = [old.get(d, 0) for d in dates[:i]] + new
            log(f"spark {rng}: {len(ss)} tickers, {sum(1 for s in ss if s in rets)} updated")
        groups = retry
    full_hist += [s for s in all_grouped if s not in rets]
    def fetch_all(syms, workers):
        with ThreadPoolExecutor(workers) as ex:
            for s, series in zip(syms, ex.map(chart, syms)):
                if q[s].get("quoteType") == "MONEYMARKET":
                    rets[s] = [0] * len(dates)
                elif len(series) >= 30:
                    rets[s] = to_returns(series, dates)
    fetch_all(full_hist, 8)
    log(f"full histories: {len(full_hist)}")
    # Yahoo throttles bursts: retry failures slowly, then keep a ticker's previous history rather than drop it.
    retry = [s for s in full_hist if s not in rets and (s in prev_r or len(s) <= 5)]
    if retry:
        time.sleep(30)
        fetch_all(retry, 2)
        kept = 0
        for s in retry:
            if s not in rets and s in prev_r and prev_dates:
                old = dict(zip(prev_dates, prev_r[s]))
                rets[s] = [old.get(d, 0) for d in dates]
                kept += 1
        log(f"retried {len(retry)}: {sum(1 for s in retry if s in rets) - kept} fetched, {kept} kept from the previous data")

    uni, missing = {}, []
    for s in syms:
        qq, p = q[s], profs.get(s) or {}
        if s not in rets:
            missing.append(s)
            continue
        kind = qq.get("quoteType")
        name = qq.get("longName") or qq.get("shortName") or s
        rec = {"n": name, "p": qq.get("regularMarketPrice"), "pc": qq.get("regularMarketPreviousClose"),
               "cap": qq.get("marketCap") or qq.get("netAssets") or p.get("assets"), "pe": qq.get("trailingPE"), "fpe": qq.get("forwardPE"),
               "pb": qq.get("priceToBook"), "dy": p.get("dy") or p.get("fy") or qq.get("trailingAnnualDividendYield"),
               "beta": p.get("beta"), "hi": qq.get("fiftyTwoWeekHigh"), "lo": qq.get("fiftyTwoWeekLow"),
               "rg": p.get("rg"), "eg": p.get("eg"), "pm": p.get("pm")}
        if kind == "MONEYMARKET":
            rec.update(cls="Cash", sec="Cash", ind="Money market fund", k="Money market", dy=p.get("fy") or rec["dy"], cap=None, er=p.get("er"))
        elif kind in ("ETF", "MUTUALFUND"):
            cat = p.get("cat") or ""
            rec["cls"], rec["sec"], rec["size"], rec["style"] = classify_fund(cat, name)
            rec["ind"] = cat or "Fund"
            rec["k"] = "ETF" if kind == "ETF" else "Mutual fund"
            rec["er"] = p.get("er")
            rec["dy"] = p.get("fy") or rec["dy"]
        else:
            rec["cls"], rec["sec"], rec["ind"] = "Equity", p.get("sec") or "Other", p.get("ind") or ""
        if s in PRIVATE_CREDIT:
            rec.update(cls="Bond", sec="Private credit", size="—", style="—", ind=p.get("cat") or "Private credit")
            rec.setdefault("k", "Closed-end fund")
        elif s in PRIVATE_MARKETS:
            rec.update(cls="ETF", sec="Private markets", size="Large", style="Blend", ind=p.get("cat") or "Private markets")
        uni[s] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in rec.items() if v not in (None, "")}

    # Stock size and style: market cap for size; value/growth from P/E, P/B, dividend yield and revenue growth, ranked against stocks of $2B+.
    stocks = [u for u in uni.values() if u["cls"] == "Equity"]
    pool = [u for u in stocks if (u.get("cap") or 0) >= 2e9] or stocks
    med_pe = statistics.median([u["fpe"] for u in pool if (u.get("fpe") or 0) > 0] or [20])
    def val(u, key, default):
        v = u.get(key)
        return default if v is None or (key in ("fpe", "pb") and v <= 0) else v
    def ranker(key, default):
        vals = sorted(val(u, key, default) for u in pool)
        n = max(1, len(vals) - 1)
        return lambda u: min(1, bisect.bisect_left(vals, val(u, key, default)) / n)
    rpe, rpb, rdy, rrg = ranker("fpe", med_pe), ranker("pb", 3), ranker("dy", 0), ranker("rg", 0)
    for u in stocks:
        g = (rpe(u) + rpb(u) + rrg(u) + (1 - rdy(u))) / 4
        u["style"] = "Value" if g < 0.4 else "Growth" if g > 0.6 else "Blend"
        cap = u.get("cap") or 0
        u["size"] = "Large" if cap >= 15e9 else "Mid" if cap >= 3e9 else "Small"

    if len(uni) < 900 or BENCH not in uni:
        sys.exit(f"Only {len(uni)} tickers came back; nothing written.")
    asof = datetime.datetime.now().astimezone().isoformat(timespec="minutes")
    ddir = os.path.join(HERE, "data")
    os.makedirs(ddir, exist_ok=True)
    shards = {}
    for t, u in uni.items():
        shards.setdefault(shard(t), {})[t] = {**u, "r": rets[t]}
    for name in os.listdir(ddir):
        if name.endswith(".json") and int(name[:-5]) not in shards:
            os.remove(os.path.join(ddir, name))
    for k, part in shards.items():
        with open(os.path.join(ddir, f"{k}.json"), "w") as f:
            json.dump({"asOf": asof, "t": part}, f, separators=(",", ":"))
    kinds = {"Money market": "C", "Mutual fund": "M", "ETF": "E"}
    lines = "\n".join(f"{t}\t{u['n'][:70].replace(chr(9), ' ').replace(chr(10), ' ')}\t{kinds.get(u.get('k'), 'S')}" for t, u in sorted(uni.items()))
    with open(os.path.join(HERE, "index.json"), "w") as f:
        json.dump({"asOf": asof, "source": "Yahoo Finance", "bench": BENCH, "shards": NSHARD, "dates": dates, "list": lines}, f, separators=(",", ":"))
    with open(os.path.join(HERE, "profiles.json"), "w") as f:
        json.dump({t: p for t, p in profs.items() if t in uni}, f, separators=(",", ":"))
    for old in ("universe.json",):
        if os.path.exists(os.path.join(HERE, old)):
            os.remove(os.path.join(HERE, old))
    if os.path.isdir(os.path.join(HERE, "returns")):
        for name in os.listdir(os.path.join(HERE, "returns")):
            os.remove(os.path.join(HERE, "returns", name))
        os.rmdir(os.path.join(HERE, "returns"))
    log(f"Wrote {len(uni)} tickers in {len(shards)} files, {len(dates)} days. Missing {len(missing)}: {' '.join(missing[:30])}{' ...' if len(missing) > 30 else ''}")


if __name__ == "__main__":
    main()
