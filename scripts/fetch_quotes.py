import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests

STOCKS = {
    "01177": "中國生物製藥",
    "00700": "騰訊控股",
    "09988": "阿里巴巴-W",
    "00697": "首程控股",
    "06693": "赤峰黃金",
}

HKT = timezone(timedelta(hours=8))

def fetch_via_tencent(codes):
    result = {}
    q_list = ",".join(f"r_hk{c}" for c in codes)
    url = f"https://qt.gtimg.cn/q={q_list}"
    headers = {"User-Agent": "Mozilla/5.0"}
    r = requests.get(url, headers=headers, timeout=15)
    r.raise_for_status()
    for line in r.text.strip().splitlines():
        if "=" not in line:
            continue
        left, right = line.split("=", 1)
        code = left.split("r_hk")[-1].strip().zfill(5)
        parts = right.strip().strip('";').split("~")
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

def fetch_all():
    codes = list(STOCKS.keys())
    quotes = fetch_via_tencent(codes)
    out = {
        "updated_at": datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT"),
        "stocks": {
            code: {"name": STOCKS[code], **quotes[code]}
            for code in codes
            if code in quotes
        },
    }
    Path("data").mkdir(parents=True, exist_ok=True)
    Path("data/quotes.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved data/quotes.json ({len(out['stocks'])}/{len(codes)} stocks)")

if __name__ == "__main__":
    fetch_all()
