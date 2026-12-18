import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests
import yfinance as yf

STOCKS = {
    "01177": "中國生物製藥",
    "00700": "騰訊控股",
    "09988": "阿里巴巴-W",
    "00697": "首程控股",
    "06693": "赤峰黃金",
}

HKT = timezone(timedelta(hours=8))

def fetch_via_tencent(codes):
    """後備來源：騰訊港股報價接口"""
    result = {}
    q_list = ",".join(f"r_hk{c}" for c in codes)
    url = f"https://qt.gtimg.cn/q={q_list}"
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    for line in r.text.strip().splitlines():
        if "=" not in line:
            continue
        left, right = line.split("=", 1)
        code = left.split("r_hk")[-1].strip()
        raw = right.strip().strip('";')
        parts = raw.split("~")
        if len(parts) < 33:
            continue
        try:
            price = float(parts[3])
            prev_close = float(parts[4])
            if price > 0 and prev_close > 0:
                chg = price - prev_close
                pct = chg / prev_close * 100
                sign = "+" if chg >= 0 else ""
                result[code] = {
                    "price": round(price, 3),
                    "prev_close": round(prev_close, 3),
                    "priceChgText": f"{sign}{chg:.3f} ({sign}{pct:.2f}%)",
                }
        except ValueError:
            continue
    return result

def fetch_via_yahoo_chart(code):
    """第二來源：Yahoo Finance chart API"""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{code}.HK?range=5d&interval=1d"
    headers = {"User-Agent": "Mozilla/5.0"}
    r = requests.get(url, headers=headers, timeout=10)
    r.raise_for_status()
    data = r.json()
    res = (data.get("chart", {}).get("result") or [None])[0]
    if not res:
        return None
    meta = res.get("meta", {})
    price = meta.get("regularMarketPrice")
    prev_close = meta.get("chartPreviousClose") or meta.get("previousClose")
    if price and prev_close:
        price = float(price)
        prev_close = float(prev_close)
        chg = price - prev_close
        pct = chg / prev_close * 100
        sign = "+" if chg >= 0 else ""
        return {
            "price": round(price, 3),
            "prev_close": round(prev_close, 3),
            "priceChgText": f"{sign}{chg:.3f} ({sign}{pct:.2f}%)",
        }
    return None

def fetch_via_yfinance(code):
    """第一來源：yfinance"""
    t = yf.Ticker(f"{code}.HK")
    hist = t.history(period="5d", interval="1d")
    closes = hist["Close"].dropna()
    if len(closes) >= 2:
        prev_close = float(closes.iloc[-2])
        last_price = float(closes.iloc[-1])
        chg = last_price - prev_close
        pct = chg / prev_close * 100 if prev_close else 0.0
        sign = "+" if chg >= 0 else ""
        return {
            "price": round(last_price, 3),
            "prev_close": round(prev_close, 3),
            "priceChgText": f"{sign}{chg:.3f} ({sign}{pct:.2f}%)",
        }
    return None

def fetch_all():
    out = {
        "updated_at": datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT"),
        "stocks": {},
    }
    codes = list(STOCKS.keys())

    for code, name in STOCKS.items():
        quote = None
        for fn in (fetch_via_yfinance, fetch_via_yahoo_chart):
            try:
                quote = fn(code)
                if quote:
                    break
            except Exception as e:
                print(f"[WARN] {code} {fn.__name__}: {e}")
        if quote:
            out["stocks"][code] = {"name": name, **quote}

    missing = [c for c in codes if c not in out["stocks"]]
    if missing:
        try:
            tx = fetch_via_tencent(missing)
            for code in missing:
                if code in tx:
                    out["stocks"][code] = {"name": STOCKS[code], **tx[code]}
        except Exception as e:
            print(f"[WARN] tencent fallback: {e}")

    Path("data").mkdir(parents=True, exist_ok=True)
    Path("data/quotes.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved data/quotes.json ({len(out['stocks'])}/{len(codes)} stocks)")

if __name__ == "__main__":
    fetch_all()
