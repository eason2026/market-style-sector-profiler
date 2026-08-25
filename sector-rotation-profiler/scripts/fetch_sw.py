# -*- coding: utf-8 -*-
"""Fetch SW (Shenwan) L1 industry index data via akshare (free, swsresearch.com).

Probed 2026-08-25 (home network): sw_index_first_info() -> 31 L1 industries,
index_hist_sw(symbol, period="day") -> full history since 1999, ~0.6s per industry.

KNOWN LAG: swsresearch data lags live quotes by ~2-4 trading days
(e.g. on 2026-08-25 the latest row was 2026-08-21). All returns are computed on
the available data; the report stamps the data-until date.

Cache discipline (same as market-style-profiler): raw date-stamped, never
overwritten; merged upserted by date (new rows only).
"""
import os
import pandas as pd


def get_sw_l1_info() -> pd.DataFrame:
    """31 SW L1 industries with codes/names/constituent count/valuation snapshot."""
    import akshare as ak
    df = ak.sw_index_first_info()
    # code like '801010.SI' -> '801010'; keep name + valuation
    df["行业代码"] = df["行业代码"].astype(str).str.split(".").str[0]
    return df.reset_index(drop=True)


def get_sw_daily(code: str, cache_dir: str, skip_cache: bool = False) -> pd.DataFrame:
    """Full history for one SW index code (e.g. '801010'), cached merged by date."""
    import akshare as ak
    os.makedirs(os.path.join(cache_dir, "raw"), exist_ok=True)
    os.makedirs(os.path.join(cache_dir, "merged"), exist_ok=True)
    merged_path = os.path.join(cache_dir, "merged", f"{code}.csv")

    df_merged = None
    if (not skip_cache) and os.path.exists(merged_path):
        try:
            df_merged = pd.read_csv(merged_path, parse_dates=["日期"])
        except Exception:
            df_merged = None

    df_new = ak.index_hist_sw(symbol=code, period="day")
    df_new = df_new.rename(columns={"代码": "code", "日期": "date", "收盘": "close",
                                    "开盘": "open", "最高": "high", "最低": "low",
                                    "成交量": "volume", "成交额": "amount"})
    df_new["date"] = pd.to_datetime(df_new["date"])
    df_new["close"] = pd.to_numeric(df_new["close"], errors="coerce")

    # raw cache: date-stamped, never overwritten
    ts = pd.Timestamp.now().strftime("%Y%m%d_%H%M%S")
    df_new.to_csv(os.path.join(cache_dir, "raw", f"{code}_{ts}.csv"), index=False)

    if df_merged is not None and not df_merged.empty:
        key = pd.concat([df_merged, df_new]).drop_duplicates(subset="date", keep="last")
        key = key.sort_values("date").reset_index(drop=True)
        key.to_csv(merged_path, index=False)
        return key
    df_new.to_csv(merged_path, index=False)
    return df_new.reset_index(drop=True)
