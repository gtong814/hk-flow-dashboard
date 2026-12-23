import pandas as pd
import numpy as np

def evaluate_channel_signals(df: pd.DataFrame) -> dict:
    """
    df 需包含欄位: ['Open', 'High', 'Low', 'Close', 'Volume']，按日期升序排列
    回傳最新一個交易日的訊號狀態與數值，供輸出 JSON 或 HTML 表格使用
    """
    if len(df) < 110:
        return {"signal": "數據不足", "rs_val": 0.0, "macro_bull": False}

    close = df['Close']
    open_p = df['Open']
    low = df['Low']
    vol = df['Volume']

    # 雙通道 EMA
    ema_f1 = close.ewm(span=10, adjust=False).mean()
    ema_f2 = close.ewm(span=20, adjust=False).mean()
    ema_s1 = close.ewm(span=50, adjust=False).mean()
    ema_s2 = close.ewm(span=100, adjust=False).mean()

    # 副圖動能 (RS 近似值)
    sma20 = close.rolling(20).mean()
    rs_val = ((close - sma20) / sma20) * 10
    vol_ma20 = vol.rolling(20).mean()

    # 最新一日 (i = -1) 與前一日 (i = -2)
    macro_bull = (ema_s1.iloc[-1] > ema_s2.iloc[-1]) and (ema_s2.iloc[-1] >= ema_s2.iloc[-6])
    short_bull = ema_f1.iloc[-1] > ema_f2.iloc[-1]
    green_candle = close.iloc[-1] > open_p.iloc[-1]
    vol_surge = vol.iloc[-1] > vol_ma20.iloc[-1] * 1.2
    rs_now = round(float(rs_val.iloc[-1]), 3)
    rs_bull = (rs_now > 0.0) and (rs_val.iloc[-1] > rs_val.iloc[-2])

    # 判斷三大訊號
    cond_buy = (
        (ema_f1.iloc[-2] <= ema_f2.iloc[-2]) and short_bull and
        (close.iloc[-1] > ema_s1.iloc[-1]) and vol_surge and rs_bull and green_candle
    )
    cond_wave = (
        macro_bull and short_bull and
        (low.iloc[-1] <= ema_f2.iloc[-1] * 1.01) and (close.iloc[-1] > ema_f1.iloc[-1]) and
        green_candle and (rs_now > 0.05) and not cond_buy
    )
    cond_stabilize = (
        macro_bull and (close.iloc[-2] < ema_f2.iloc[-2]) and
        (close.iloc[-1] > ema_f2.iloc[-1]) and green_candle and (rs_now > 0.0) and
        not cond_buy and not cond_wave
    )

    if cond_buy:
        sig = "買 (趨勢啟動)"
    elif cond_wave:
        sig = "衍浪 (主升續強)"
    elif cond_stabilize:
        sig = "企穩 (回測止跌)"
    elif macro_bull and short_bull:
        sig = "多頭持有"
    elif not macro_bull and rs_now > 0:
        sig = "底部修復觀察" # 類似 00697.HK 目前 1.345 / RS 0.127 的狀態
    else:
        sig = "空頭/觀望"

    return {
        "close": round(float(close.iloc[-1]), 3),
        "pct_chg": round(float((close.iloc[-1] / close.iloc[-2] - 1) * 100), 2),
        "signal": sig,
        "rs_val": rs_now,
        "macro_bull": bool(macro_bull),
        "ema_f2": round(float(ema_f2.iloc[-1]), 3),
        "ema_s1": round(float(ema_s1.iloc[-1]), 3),
        "ema_s2": round(float(ema_s2.iloc[-1]), 3),
    }
