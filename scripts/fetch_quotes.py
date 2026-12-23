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

CCASS_LATEST_RAW_URL = (
    "https://raw.githubusercontent.com/gtong814/hk-ccass-dashboard2/refs/heads/main/data/latest.json"
)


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


def fetch_ccass_rows_flows(codes):
    flows = {
        c: {
            "north_flow_5d": None,
            "north_flow_20d": None,
            "foreign_flow_5d": None,
            "foreign_flow_20d": None,
            "main_pct": None,
            "flow_source": None,
        }
        for c in codes
    }

    try:
        r = requests.get(CCASS_LATEST_RAW_URL, headers=HEADERS, timeout=20)
        r.raise_for_status()
        payload = r.json()
        rows = payload.get("rows") if isinstance(payload, dict) else []
        if not isinstance(rows, list):
            return flows

        row_map = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            raw_code = str(row.get("code") or "").replace(".HK", "").strip().zfill(5)
            if raw_code:
                row_map[raw_code] = row

        for c in codes:
            row = row_map.get(c)
            if not row:
                continue
            south_net = row.get("southNet")
            inst_net = row.get("instNet")
            main_pct = row.get("mainPct")

            # 轉成「萬」為單位（若原本已是較小數值則保留）
            north_wan = round(float(south_net) / 10000, 2) if isinstance(south_net, (int, float)) else None
            foreign_wan = round(float(inst_net) / 10000, 2) if isinstance(inst_net, (int, float)) else None

            flows[c] = {
                "north_flow_5d": north_wan,
                "north_flow_20d": None,
                "foreign_flow_5d": foreign_wan,
                "foreign_flow_20d": None,
                "main_pct": round(float(main_pct), 2) if isinstance(main_pct, (int, float)) else None,
                "flow_source": "hk-ccass-dashboard2/rows",
            }
    except Exception as e:
        print(f"[WARN] 讀取 CCASS rows 失敗: {e}")

    return flows


def fetch_all():
    codes = list(STOCKS.keys())
    quotes = fetch_via_tencent(codes)
    flows = fetch_ccass_rows_flows(codes)

    stocks_out = {}
    for code in codes:
        if code not in quotes:
            continue
        stocks_out[code] = {
            "name": STOCKS[code],
            **quotes[code],
            **flows.get(code, {}),
        }

    north_vals = [v["north_flow_5d"] for v in stocks_out.values() if v.get("north_flow_5d") is not None]
    foreign_vals = [v["foreign_flow_5d"] for v in stocks_out.values() if v.get("foreign_flow_5d") is not None]
    dual_inflow_count = sum(
        1 for v in stocks_out.values()
        if (v.get("north_flow_5d") or 0) > 0 and (v.get("foreign_flow_5d") or 0) > 0
    )

    out = {
        "updated_at": datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT"),
        "summary": {
            "north_flow_5d_total": round(sum(north_vals), 2) if north_vals else None,
            "foreign_flow_5d_total": round(sum(foreign_vals), 2) if foreign_vals else None,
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
