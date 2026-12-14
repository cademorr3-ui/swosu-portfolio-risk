#!/usr/bin/env python3
"""Build the stock universe for the SWOSU Portfolio Risk page from Yahoo Finance.

Writes, next to this script:
  universe.json  statistics per ticker (sector, market cap, P/E, beta, size/style, ...)
  returns.json   3 years of daily returns per ticker, aligned to SPY trading days

Usage: python3 build_universe.py [EXTRA TICKERS ...]
Covers the S&P 500 (list from Wikipedia), a set of common ETFs, and any extra tickers given.
"""
import json, os, re, sys, time, datetime, statistics, html, bisect
import urllib.request, urllib.parse, http.cookiejar
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0"}
BENCH = "SPY"
ETFS = """SPY VOO IVV VTI QQQ DIA IWM IJH IJR VUG VTV SCHD VIG VYM RSP MDY VXUS VEA VWO EFA EEM IEFA
BND AGG TLT IEF SHY LQD HYG TIP MUB BNDX VCIT GLD IAU SLV DBC USO VNQ XLK XLF XLE XLV XLY XLP XLI XLU
XLB XLRE XLC SMH SOXX ARKK""".split()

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
    meta = d["meta"]
    tz = datetime.timezone(datetime.timedelta(seconds=meta.get("gmtoffset", 0)))
    closes = (d["indicators"].get("adjclose") or [{}])[0].get("adjclose") or d["indicators"]["quote"][0]["close"]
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
    syms = list(dict.fromkeys([BENCH] + sp500() + ETFS + extra))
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
        if not qq or len(series) < 30:
            missing.append(s)
            continue
        ap, ks, fd, fp, sd = (ss.get(k) or {} for k in ("assetProfile", "defaultKeyStatistics", "financialData", "fundProfile", "summaryDetail"))
        name = qq.get("longName") or qq.get("shortName") or s
        kind = qq.get("quoteType")
        rec = {"n": name, "p": qq.get("regularMarketPrice"), "pc": qq.get("regularMarketPreviousClose"),
               "cap": qq.get("marketCap") or raw(sd, "totalAssets"), "pe": qq.get("trailingPE"), "fpe": qq.get("forwardPE"),
               "pb": qq.get("priceToBook"), "dy": raw(sd, "dividendYield") or raw(sd, "yield"),
               "beta": raw(ks, "beta") or raw(ks, "beta3Year"), "hi": qq.get("fiftyTwoWeekHigh"), "lo": qq.get("fiftyTwoWeekLow"),
               "rg": raw(fd, "revenueGrowth"), "eg": raw(fd, "earningsGrowth"), "pm": raw(fd, "profitMargins")}
        if kind == "ETF" or kind == "MUTUALFUND":
            cat = fp.get("categoryName") or ""
            rec["cls"], rec["sec"], rec["size"], rec["style"] = classify_fund(cat, name)
            rec["ind"] = cat or "Fund"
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
