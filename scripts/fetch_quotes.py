import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import pandas as pd
import requests
import yfinance as yf

try:
    from signal_engine import evaluate_channel_signals
except ImportError:
    from scripts.signal_engine import evaluate_channel_signals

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

CCASS_BASE_RAW = (
    "https://raw.githubusercontent.com/gtong814/hk-ccass-dashboard2/refs/heads/main/data"
)
CCASS_LATEST_RAW_URL = f"{CCASS_BASE_RAW}/latest.json"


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


def _to_float_or_none(val):
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.replace("%", "").replace(",", "").strip()
        if not cleaned:
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def fetch_ccass_rows_flows(codes):
    flows = {
        c: {
            "north_flow_5d": None,
            "north_flow_20d": None,
            "foreign_flow_5d": None,
            "foreign_flow_20d": None,
            "main_pct": None,
            "top10_pct": None,
            "top5_pct": None,
            "ccass_date": None,
            "flow_source": None,
        }
        for c in codes
    }

    payload = safe_get_json(CCASS_LATEST_RAW_URL)
    rows = payload.get("rows") if isinstance(payload, dict) else []
    latest_date = payload.get("updated_at") if isinstance(payload, dict) else None

    row_map = {}
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict):
                continue
            raw_code = str(row.get("code") or "").replace(".HK", "").strip().zfill(5)
            if raw_code:
                row_map[raw_code] = row

    for c in codes:
        row = row_map.get(c)
        if row:
            south_net = _to_float_or_none(row.get("southNet"))
            inst_net = _to_float_or_none(row.get("instNet"))
            main_pct = _to_float_or_none(row.get("mainPct"))
            cr10 = _to_float_or_none(row.get("cr10"))

            flows[c]["north_flow_5d"] = round(south_net / 10000, 2) if south_net is not None else None
            flows[c]["foreign_flow_5d"] = round(inst_net / 10000, 2) if inst_net is not None else None
            flows[c]["main_pct"] = round(main_pct, 2) if main_pct is not None else None
            flows[c]["top10_pct"] = round(cr10, 2) if cr10 is not None else None
            flows[c]["ccass_date"] = str(latest_date)[:10] if latest_date else None
            flows[c]["flow_source"] = "hk-ccass-dashboard2/rows"

        stock_ccass = safe_get_json(f"{CCASS_BASE_RAW}/stocks/{c}.json")
        if isinstance(stock_ccass, dict):
            top5 = _to_float_or_none(stock_ccass.get("top5") or stock_ccass.get("cr5"))
            top10 = _to_float_or_none(stock_ccass.get("top10") or stock_ccass.get("cr10"))
            if top5 is not None:
                flows[c]["top5_pct"] = round(top5, 2)
            if top10 is not None and flows[c]["top10_pct"] is None:
                flows[c]["top10_pct"] = round(top10, 2)
            if stock_ccass.get("date"):
                flows[c]["ccass_date"] = str(stock_ccass.get("date"))[:10]

    return flows


def fetch_signals_via_yfinance(codes):
    signals = {
        c: {
            "signal": "數據不足",
            "rs_val": None,
            "macro_bull": False,
            "ema_f2": None,
            "ema_s1": None,
            "ema_s2": None,
        }
        for c in codes
    }

    yf_tickers = [f"{int(c):04d}.HK" for c in codes]
    try:
        data = yf.download(
            tickers=yf_tickers,
            period="1y",
            interval="1d",
            group_by="ticker",
            auto_adjust=True,
            threads=True,
            progress=False,
        )
    except Exception as e:
        print(f"[WARN] yfinance 下載失敗: {e}")
        return signals

    if data is None or data.empty:
        return signals

    is_multi = isinstance(data.columns, pd.MultiIndex)
    for code, ticker in zip(codes, yf_tickers):
        try:
            if is_multi:
                if ticker not in data.columns.get_level_values(0):
                    continue
                df = data[ticker].copy()
            else:
                df = data.copy()

            df = df.dropna(subset=["Close"])
            if len(df) < 110:
                continue

            # 確保欄位齊全且按日期升序
            needed = ["Open", "High", "Low", "Close", "Volume"]
            if not all(col in df.columns for col in needed):
                continue
            df = df.sort_index()[needed]
            info = evaluate_channel_signals(df)
            signals[code] = {
                "signal": info.get("signal"),
                "rs_val": info.get("rs_val"),
                "macro_bull": info.get("macro_bull"),
                "ema_f2": info.get("ema_f2"),
                "ema_s1": info.get("ema_s1"),
                "ema_s2": info.get("ema_s2"),
            }
        except Exception as e:
            print(f"[WARN] 計算 {code} 訊號失敗: {e}")

    return signals


def fetch_all():
    codes = list(STOCKS.keys())
    quotes = fetch_via_tencent(codes)
    flows = fetch_ccass_rows_flows(codes)
    signals = fetch_signals_via_yfinance(codes)

    stocks_out = {}
    for code in codes:
        if code not in quotes:
            continue
        sig = signals.get(code, {})
        flow = flows.get(code, {})
        dual_inflow = bool(
            (flow.get("north_flow_5d") or 0) > 0
            and (flow.get("foreign_flow_5d") or 0) > 0
        )
        signal_label = sig.get("signal") or "數據不足"
        is_actionable = any(k in signal_label for k in ("買", "衍浪", "企穩"))
        resonance = dual_inflow and is_actionable

        stocks_out[code] = {
            "name": STOCKS[code],
            **quotes[code],
            **flow,
            **sig,
            "dual_inflow": dual_inflow,
            "resonance": resonance,
        }

    north_vals = [v["north_flow_5d"] for v in stocks_out.values() if v.get("north_flow_5d") is not None]
    foreign_vals = [v["foreign_flow_5d"] for v in stocks_out.values() if v.get("foreign_flow_5d") is not None]
    dual_inflow_count = sum(1 for v in stocks_out.values() if v.get("dual_inflow"))
    resonance_count = sum(1 for v in stocks_out.values() if v.get("resonance"))

    out = {
        "updated_at": datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT"),
        "summary": {
            "north_flow_5d_total": round(sum(north_vals), 2) if north_vals else None,
            "foreign_flow_5d_total": round(sum(foreign_vals), 2) if foreign_vals else None,
            "dual_inflow_count": dual_inflow_count,
            "resonance_count": resonance_count,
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
