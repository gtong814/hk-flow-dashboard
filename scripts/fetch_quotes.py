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

RADAR_FLOWS_URL = "https://gtong814.github.io/hk-breakout-resonance-dashboard/data/radar_flows.json"
CCASS_SUMMARY_URL = "https://gtong814.github.io/hk-ccass-alert/data/history_summary.json"
LATEST_CCASS_URL = "https://gtong814.github.io/hk-ccass-dashboard2/data/latest.json"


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


def safe_get_json(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        print(f"[WARN] 無法讀取 {url}: {e}")
    return None


def _pick_num(d, keys):
    if not isinstance(d, dict):
        return None
    for k in keys:
        v = d.get(k)
        if isinstance(v, (int, float)):
            return v
    return None


def _extract_stock_map(payload):
    if not isinstance(payload, dict):
        return {}
    stocks = payload.get("stocks")
    if isinstance(stocks, dict):
        return stocks
    data = payload.get("data")
    if isinstance(data, dict):
        return data
    if isinstance(data, list):
        out = {}
        for row in data:
            if isinstance(row, dict):
                raw_code = str(row.get("code") or row.get("symbol") or "").replace(".HK", "").zfill(5)
                if raw_code.isdigit():
                    out[raw_code] = row
        return out
    return {}


def fetch_external_flows(codes):
    flows = {
        c: {
            "north_flow_5d": None,
            "north_flow_20d": None,
            "foreign_flow_5d": None,
            "foreign_flow_20d": None,
        }
        for c in codes
    }

    sources = [
        safe_get_json(RADAR_FLOWS_URL),
        safe_get_json(CCASS_SUMMARY_URL),
        safe_get_json(LATEST_CCASS_URL),
    ]

    for payload in sources:
        items = _extract_stock_map(payload)
        if not items:
            continue
        for c in codes:
            item = items.get(c) or items.get(f"{c}.HK") or items.get(c.lstrip("0"))
            if not isinstance(item, dict):
                continue
            if flows[c]["north_flow_5d"] is None:
                flows[c]["north_flow_5d"] = _pick_num(
                    item, ["north_flow_5d", "flow_5d", "sb_flow_5d", "sb_chg_5d", "southbound_5d"]
                )
            if flows[c]["north_flow_20d"] is None:
                flows[c]["north_flow_20d"] = _pick_num(
                    item, ["north_flow_20d", "flow_20d", "sb_flow_20d", "sb_chg_20d", "southbound_20d"]
                )
            if flows[c]["foreign_flow_5d"] is None:
                flows[c]["foreign_flow_5d"] = _pick_num(
                    item, ["foreign_flow_5d", "fg_flow_5d", "foreign_chg_5d"]
                )
            if flows[c]["foreign_flow_20d"] is None:
                flows[c]["foreign_flow_20d"] = _pick_num(
                    item, ["foreign_flow_20d", "fg_flow_20d", "foreign_chg_20d"]
                )

    return flows


def fetch_all():
    codes = list(STOCKS.keys())
    quotes = fetch_via_tencent(codes)
    flows = fetch_external_flows(codes)

    stocks_out = {}
    for code in codes:
        if code not in quotes:
            continue
        stocks_out[code] = {
            "name": STOCKS[code],
            **quotes[code],
            **flows.get(code, {}),
        }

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
