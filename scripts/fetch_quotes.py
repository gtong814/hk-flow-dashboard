import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import yfinance as yf

STOCKS = {
    "01177": "中國生物製藥",
    "00700": "騰訊控股",
    "09988": "阿里巴巴-W",
    "00697": "首程控股",
    "06693": "赤峰黃金",
}

HKT = timezone(timedelta(hours=8))

def fetch_all():
    out = {
        "updated_at": datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT"),
        "stocks": {}
    }
    for code, name in STOCKS.items():
        ticker = f"{code}.HK"
        try:
            t = yf.Ticker(ticker)
            hist = t.history(period="5d", interval="1d")
            closes = hist["Close"].dropna()
            if len(closes) >= 2:
                prev_close = float(closes.iloc[-2])
                last_price = float(closes.iloc[-1])
            elif len(closes) == 1:
                info = t.fast_info
                prev_close = float(info.get("previousClose") or closes.iloc[-1])
                last_price = float(closes.iloc[-1])
            else:
                print(f"[SKIP] {ticker}: no close data")
                continue

            chg = last_price - prev_close
            pct = (chg / prev_close * 100) if prev_close else 0.0
            sign = "+" if chg >= 0 else ""
            out["stocks"][code] = {
                "name": name,
                "price": round(last_price, 3),
                "prev_close": round(prev_close, 3),
                "priceChgText": f"{sign}{chg:.3f} ({sign}{pct:.2f}%)"
            }
            print(f"[OK] {code} {name}: {last_price:.3f} ({sign}{pct:.2f}%)")
        except Exception as e:
            print(f"[WARN] {ticker}: {e}")

    Path("data").mkdir(parents=True, exist_ok=True)
    Path("data/quotes.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print(f"Saved data/quotes.json ({len(out['stocks'])} stocks)")

if __name__ == "__main__":
    fetch_all()
