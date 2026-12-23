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
    "02318": "中國平安",
    "00020": "商湯-W",
}

HKT = timezone(timedelta(hours=8))
HEADERS = {"User-Agent": "Mozilla/5.0"}

def fetch_via_tencent(codes):
    result = {}
    q_list = ",".join(f"r_hk{c}" for c in codes)
    url = f"https://qt.gtimg.cn/q={q_list}"
    r = requests.get(url, headers=HEADERS, timeout=15)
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


def fetch_capital_flows(codes):
    """
    抓取北水（南向港股通）與外資（代理口徑／主力資金）5日及20日淨流入。
    單位：萬港元（若無資料則回傳 None，避免影響報價更新）。
    """
    flows = {
        c: {
            "north_flow_5d": None,
            "north_flow_20d": None,
            "foreign_flow_5d": None,
            "foreign_flow_20d": None,
        }
        for c in codes
    }

    # --- 1. 這裡可填入你的北水 (HKEX / CCASS / Eastmoney) API ---
    # 範例：若你已經有 local JSON 或爬蟲函式，直接填入數值（萬港元）
    # try:
    #     for code in codes:
    #         r = requests.get(f"YOUR_NORTH_FLOW_API?code={code}", headers=HEADERS, timeout=10)
    #         data = r.json()
    #         flows[code]["north_flow_5d"] = data.get("net_5d")
    #         flows[code]["north_flow_20d"] = data.get("net_20d")
    # except Exception as e:
    #     print(f"[WARN] 北水資料抓取失敗: {e}")

    # --- 2. 這裡可填入你的外資 (CCASS 外資託管行變動) API ---
    # try:
    #     for code in codes:
    #         r = requests.get(f"YOUR_FOREIGN_FLOW_API?code={code}", headers=HEADERS, timeout=10)
    #         data = r.json()
    #         flows[code]["foreign_flow_5d"] = data.get("net_5d")
    #         flows[code]["foreign_flow_20d"] = data.get("net_20d")
    # except Exception as e:
    #     print(f"[WARN] 外資資料抓取失敗: {e}")

    return flows


def fetch_all():
    codes = list(STOCKS.keys())
    quotes = fetch_via_tencent(codes)
    flows = fetch_capital_flows(codes)

    stocks_out = {}
    for code in codes:
        if code not in quotes:
            continue
        stock_data = {
            "name": STOCKS[code],
            **quotes[code],
            **flows.get(code, {}),
        }
        stocks_out[code] = stock_data

    # 彙總大市層級（只加總有數值的項目）
    north_5d_vals = [v["north_flow_5d"] for v in stocks_out.values() if v.get("north_flow_5d") is not None]
    foreign_5d_vals = [v["foreign_flow_5d"] for v in stocks_out.values() if v.get("foreign_flow_5d") is not None]
    dual_inflow_count = sum(
        1 for v in stocks_out.values()
        if (v.get("north_flow_5d") or 0) > 0 and (v.get("foreign_flow_5d") or 0) > 0
    )

    out = {
        "updated_at": datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT"),
        "summary": {
            "north_flow_5d_total": round(sum(north_5d_vals), 2) if north_5d_vals else None,
            "foreign_flow_5d_total": round(sum(foreign_5d_vals), 2) if foreign_5d_vals else None,
            "dual_inflow_count": dual_inflow_count,
        },
        "stocks": stocks_out,
    }

    Path("data").mkdir(parents=True, exist_ok=True)
    Path("data/quotes.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved data/quotes.json ({len(out['stocks'])}/{len(codes)} stocks)")


if __name__ == "__main__":
    fetch_all()
