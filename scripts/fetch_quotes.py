import json
import urllib.request
from datetime import datetime, timedelta, timezone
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
CCASS_BASE_URL = "https://raw.githubusercontent.com/gtong814/hk-ccass-dashboard2/main/data"


def _pick_float(d, keys):
    if not isinstance(d, dict):
        return None
    for k in keys:
        if k in d and d[k] is not None:
            v = d[k]
            if isinstance(v, str):
                v = v.replace("%", "").replace(",", "").strip()
            try:
                num = float(v)
                if num > 0:
                    return round(num, 2)
            except (TypeError, ValueError):
                pass
    return None


def _sum_top5_from_brokers(brokers):
    if not isinstance(brokers, list) or not brokers:
        return None
    pcts = []
    for b in brokers:
        if isinstance(b, dict):
            v = b.get("latest_pct", b.get("pct"))
            if isinstance(v, str):
                v = v.replace("%", "").replace(",", "").strip()
            try:
                num = float(v)
                if num > 0:
                    pcts.append(num)
            except (TypeError, ValueError):
                pass
    if not pcts:
        return None
    pcts.sort(reverse=True)
    return round(sum(pcts[:5]), 2)


def _fetch_json(url):
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))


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
        parts = right.strip().strip(";").split("~")
        if len(parts) < 33:
            continue
        try:
            price = float(parts[3])
            prev_close = float(parts[4])
            chg = price - prev_close
            chg_pct = (chg / prev_close * 100.0) if prev_close else 0.0
            sign = "+" if chg >= 0 else ""
            result[code] = {
                "price": round(price, 3),
                "prev_close": round(prev_close, 3),
                "priceChgText": f"{sign}{chg:.3f} ({sign}{chg_pct:.2f}%)",
            }
        except (ValueError, ZeroDivisionError):
            continue
    return result


def fetch_ccass_summary(code_5digit, latest_cache):
    code_5digit = str(code_5digit).zfill(5)
    out = {"top5_pct": None, "top10_pct": None, "ccass_date": None, "row": None}

    rows = latest_cache.get("rows") if isinstance(latest_cache, dict) else None
    if isinstance(rows, list):
        for r in rows:
            if isinstance(r, dict) and str(r.get("code", "")).zfill(5) == code_5digit:
                out["row"] = r
                break

    try:
        stock_data = _fetch_json(f"{CCASS_BASE_URL}/stocks/{code_5digit}.json")
        src = stock_data.get("summary") or stock_data.get("ccass") or stock_data
        out["top5_pct"] = _pick_float(src, ["top5_pct", "top5", "cr5", "top5Pct", "concentration5", "top_5_pct"])
        if out["top5_pct"] is None:
            out["top5_pct"] = _sum_top5_from_brokers(stock_data.get("brokers"))
        out["top10_pct"] = _pick_float(src, ["top10_pct", "top10", "cr10", "top10Pct", "concentration10", "top_10_pct"])
        dt = src.get("date") or src.get("ccass_date") or stock_data.get("updated_at")
        if isinstance(dt, str) and len(dt) >= 10:
            out["ccass_date"] = dt[:10]
    except Exception:
        pass

    row = out["row"] or {}
    if out["top5_pct"] is None:
        out["top5_pct"] = _pick_float(row, ["top5_pct", "top5", "cr5", "top5Pct"])
    if out["top10_pct"] is None:
        out["top10_pct"] = _pick_float(row, ["top10_pct", "cr10", "top10Pct"])
    if out["ccass_date"] is None:
        dt = latest_cache.get("updated_at") if isinstance(latest_cache, dict) else None
        if isinstance(dt, str) and len(dt) >= 10:
            out["ccass_date"] = dt[:10]

    return out


def main():
    now_hkt = datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT")
    quotes = fetch_via_tencent(list(STOCKS.keys()))

    try:
        latest_cache = _fetch_json(f"{CCASS_BASE_URL}/latest.json")
    except Exception:
        latest_cache = {}

    stocks_out = {}
    north_5d_total = 0.0
    foreign_5d_total = 0.0
    dual_inflow_count = 0
    resonance_count = 0

    for code, default_name in STOCKS.items():
        q = quotes.get(code, {})
        ccass = fetch_ccass_summary(code, latest_cache)
        row = ccass["row"] or {}

        north_m = round(float(row["southNet"]) / 1e4, 2) if isinstance(row.get("southNet"), (int, float)) else None
        foreign_m = round(float(row["instNet"]) / 1e4, 2) if isinstance(row.get("instNet"), (int, float)) else None



        if north_m is not None:
            north_5d_total += north_m
        if foreign_m is not None:
            foreign_5d_total += foreign_m

        dual_inflow = bool((north_m or 0) > 0 and (foreign_m or 0) > 0)
        if dual_inflow:
            dual_inflow_count += 1

        resonance = bool(row.get("flags", {}).get("resonance")) if isinstance(row.get("flags"), dict) else False
        if resonance:
            resonance_count += 1

        rs_val = row.get("mrs")
        stocks_out[code] = {
            "name": row.get("name") or default_name,
            "price": q.get("price"),
            "prev_close": q.get("prev_close"),
            "priceChgText": q.get("priceChgText"),
            "north_flow_5d": north_m,
            "north_flow_20d": None,
            "foreign_flow_5d": foreign_m,
            "foreign_flow_20d": None,
            "main_pct": row.get("mainPct"),
            "top10_pct": ccass["top10_pct"] if ccass["top10_pct"] is not None else row.get("cr10"),
            "top5_pct": ccass["top5_pct"],
            "ccass_date": ccass["ccass_date"],
            "flow_source": "hk-ccass-dashboard2/rows",
            "signal": "多頭持有" if (rs_val or 0) > 0 else "底部修復觀察",
            "rs_val": rs_val,
            "macro_bull": bool((rs_val or 0) > 0),
            "dual_inflow": dual_inflow,
            "resonance": resonance,
        }

    payload = {
        "updated_at": now_hkt,
        "summary": {
            "north_flow_5d_total": round(north_5d_total, 2),
            "foreign_flow_5d_total": round(foreign_5d_total, 2),
            "dual_inflow_count": dual_inflow_count,
            "resonance_count": resonance_count,
        },
        "stocks": stocks_out,
    }

    out_path = Path("data/quotes.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Updated {out_path} at {now_hkt}")


if __name__ == "__main__":
    main()
