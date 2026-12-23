import json
import urllib.request

CCASS_BASE_URL = "https://raw.githubusercontent.com/gtong814/hk-ccass-dashboard2/main/data"

def _pick_float(d, keys):
    """從 dict 入面依序搵第一個有效數值（支援巢狀或字串百分比）"""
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

def fetch_ccass_summary(code_5digit):
    """從 hk-ccass-dashboard2 抓取單股 CCASS 集中度與日期"""
    result = {"top5_pct": None, "top10_pct": None, "ccass_date": None}
    urls = [
        f"{CCASS_BASE_URL}/stocks/{code_5digit}.json",
        f"{CCASS_BASE_URL}/latest.json",
    ]
    for url in urls:
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            continue

        # 處理單股 JSON
        if f"/stocks/{code_5digit}.json" in url:
            src = data.get("summary") or data.get("ccass") or data
            result["top5_pct"] = _pick_float(src, ["top5_pct", "top5", "cr5", "top5Pct", "concentration5", "top_5_pct"])
            result["top10_pct"] = _pick_float(src, ["top10_pct", "top10", "cr10", "top10Pct", "concentration10", "top_10_pct"])
            dt = src.get("date") or src.get("ccass_date") or data.get("date") or data.get("updated_at")
            if isinstance(dt, str) and len(dt) >= 10:
                result["ccass_date"] = dt[:10]
            if result["top5_pct"] is not None:
                return result

        # 若單股 JSON 缺欄位，退回從 latest.json 搵
        if "latest.json" in url:
            stocks_node = data.get("stocks") or data.get("data") or data
            entry = None
            if isinstance(stocks_node, dict):
                entry = stocks_node.get(code_5digit) or stocks_node.get(f"{code_5digit}.HK") or stocks_node.get(code_5digit.lstrip("0"))
            elif isinstance(stocks_node, list):
                for row in stocks_node:
                    if isinstance(row, dict):
                        rc = str(row.get("code") or row.get("ticker") or "").replace(".HK", "").replace(".hk", "").zfill(5)
                        if rc == code_5digit:
                            entry = row
                            break
            if isinstance(entry, dict):
                if result["top5_pct"] is None:
                    result["top5_pct"] = _pick_float(entry, ["top5_pct", "top5", "cr5", "top5Pct", "concentration5", "top_5_pct"])
                if result["top10_pct"] is None:
                    result["top10_pct"] = _pick_float(entry, ["top10_pct", "top10", "cr10", "top10Pct", "concentration10", "top_10_pct"])
                if result["ccass_date"] is None:
                    dt = entry.get("date") or entry.get("ccass_date") or data.get("date") or data.get("updated_at")
                    if isinstance(dt, str) and len(dt) >= 10:
                        result["ccass_date"] = dt[:10]
    return result
