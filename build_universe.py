#!/usr/bin/env python3
"""Build the stock universe for the SWOSU Portfolio Risk page from Yahoo Finance.

Writes, next to this script:
  universe.json  statistics per ticker (sector, market cap, P/E, beta, size/style, ...)
  returns.json   3 years of daily returns per ticker, aligned to SPY trading days

Usage: python3 build_universe.py [EXTRA TICKERS ...]
Covers the S&P 500 (list from Wikipedia), popular ETFs, mutual funds and money-market funds, and any extra tickers given.
"""
import json, os, re, sys, time, datetime, statistics, html, bisect
import urllib.request, urllib.parse, http.cookiejar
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

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def get(url, tries=3):
    for i in range(tries):
        try:
            with opener.open(urllib.request.Request(url, headers=UA), timeout=25) as r:
                return r.read()
        except Exception as e:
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
        data = json.loads(get(f"https://query1.finance.yahoo.com/v7/finance/quote?symbols={urllib.parse.quote(part)}&crumb={c}"))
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
BONDW = ("Bond", "Treasury", "Government", "Corporate", "Muni", "Inflation", "High Yield", "Ultrashort", "Short-Term", "Long-Term", "Intermediate")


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


def main():
    t0 = time.time()
    extra = [s.upper() for s in sys.argv[1:]]
    syms = list(dict.fromkeys([BENCH] + sp500() + ETFS + MUTUAL_FUNDS + MONEY_MARKETS + extra))
    print(f"{len(syms)} tickers", flush=True)
    c = crumb()
    q = quotes(syms, c)
    print(f"quotes: {len(q)} ({time.time()-t0:.0f}s)", flush=True)
    with ThreadPoolExecutor(8) as ex:
        sm = dict(zip(syms, ex.map(lambda s: summary(s, c), syms)))
    print(f"statistics done ({time.time()-t0:.0f}s)", flush=True)
    with ThreadPoolExecutor(8) as ex:
        ch = dict(zip(syms, ex.map(chart, syms)))
    print(f"price history done ({time.time()-t0:.0f}s)", flush=True)
    if not ch.get(BENCH):
        sys.exit("No SPY history; nothing written.")
    dates = sorted(ch[BENCH])

    uni, rets, missing = {}, {}, []
    for s in syms:
        qq, ss, series = q.get(s), sm.get(s) or {}, ch.get(s) or {}
        kind = (qq or {}).get("quoteType")
        if kind == "MONEYMARKET" and qq:
            series = series or {dates[-1]: 1.0}
        elif not qq or len(series) < 30:
            missing.append(s)
            continue
        ap, ks, fd, fp, sd = (ss.get(k) or {} for k in ("assetProfile", "defaultKeyStatistics", "financialData", "fundProfile", "summaryDetail"))
        name = qq.get("longName") or qq.get("shortName") or s
        rec = {"n": name, "p": qq.get("regularMarketPrice"), "pc": qq.get("regularMarketPreviousClose"),
               "cap": qq.get("marketCap") or raw(sd, "totalAssets"), "pe": qq.get("trailingPE"), "fpe": qq.get("forwardPE"),
               "pb": qq.get("priceToBook"), "dy": raw(sd, "dividendYield") or raw(sd, "yield"),
               "beta": raw(ks, "beta") or raw(ks, "beta3Year"), "hi": qq.get("fiftyTwoWeekHigh"), "lo": qq.get("fiftyTwoWeekLow"),
               "rg": raw(fd, "revenueGrowth"), "eg": raw(fd, "earningsGrowth"), "pm": raw(fd, "profitMargins")}
        if kind == "MONEYMARKET":
            rec.update(cls="Cash", sec="Cash", ind="Money market fund", k="Money market", dy=raw(sd, "yield") or rec.get("dy"), cap=None)
            rec["er"] = raw(fp.get("feesExpensesInvestment") or {}, "annualReportExpenseRatio")
        elif kind == "ETF" or kind == "MUTUALFUND":
            cat = fp.get("categoryName") or ""
            rec["cls"], rec["sec"], rec["size"], rec["style"] = classify_fund(cat, name)
            rec["ind"] = cat or "Fund"
            rec["k"] = "ETF" if kind == "ETF" else "Mutual fund"
            rec["er"] = raw(fp.get("feesExpensesInvestment") or {}, "annualReportExpenseRatio") or raw(ks, "annualReportExpenseRatio")
        else:
            rec["cls"], rec["sec"], rec["ind"] = "Equity", ap.get("sector") or "Other", ap.get("industry") or ""
        uni[s] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in rec.items() if v not in (None, "")}
        r, last = [], None
        for d in dates:
            v = series.get(d)
            r.append(0 if v is None or last is None or not last else round((v / last - 1) * 10000))
            if v is not None:
                last = v
        rets[s] = r

    # Stock size and style: market cap for size; value/growth from P/E, P/B, dividend yield and revenue growth ranks.
    stocks = [u for u in uni.values() if u["cls"] == "Equity"]
    med_pe = statistics.median([u["fpe"] for u in stocks if (u.get("fpe") or 0) > 0] or [20])
    def val(u, key, default):
        v = u.get(key)
        return default if v is None or (key in ("fpe", "pb") and v <= 0) else v
    def ranker(key, default):
        vals = sorted(val(u, key, default) for u in stocks)
        n = max(1, len(vals) - 1)
        return lambda u: bisect.bisect_left(vals, val(u, key, default)) / n
    rpe, rpb, rdy, rrg = ranker("fpe", med_pe), ranker("pb", 3), ranker("dy", 0), ranker("rg", 0)
    for u in stocks:
        g = (rpe(u) + rpb(u) + rrg(u) + (1 - rdy(u))) / 4
        u["style"] = "Value" if g < 0.4 else "Growth" if g > 0.6 else "Blend"
        cap = u.get("cap") or 0
        u["size"] = "Large" if cap >= 15e9 else "Mid" if cap >= 3e9 else "Small"

    asof = datetime.datetime.now().astimezone().isoformat(timespec="minutes")
    with open(os.path.join(HERE, "universe.json"), "w") as f:
        json.dump({"asOf": asof, "source": "Yahoo Finance", "bench": BENCH, "t": uni}, f, separators=(",", ":"))
    with open(os.path.join(HERE, "returns.json"), "w") as f:
        json.dump({"asOf": asof, "dates": dates, "r": rets}, f, separators=(",", ":"))
    print(f"Wrote {len(uni)} tickers, {len(dates)} days in {time.time()-t0:.0f}s. Missing: {' '.join(missing) or 'none'}")


if __name__ == "__main__":
    main()
