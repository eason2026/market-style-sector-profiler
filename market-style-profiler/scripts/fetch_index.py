# -*- coding: utf-8 -*-
"""Fetch index daily bars from Tencent gtimg (free, no auth).

Proven path: web.ifzq.gtimg.cn direct GET (same source as the local quant
workbench data layer).
Cache discipline (user data rule): raw files date-stamped, NEVER overwritten;
merged per-code files upserted by date (new rows only, no destructive rewrite).

Column order returned by gtimg: [date, open, close, high, low, volume]
  -> close is column index 2 (known gtimg pitfall #1, verified again 2026-08-25).
"""
import os
import requests
import pandas as pd

_BASE = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
_HEADERS = {"User-Agent": "Mozilla/5.0"}
_BUF_DAYS = 95          # fetch window starts this many natural days before --start
_TAIL_DAYS = 15         # ... and ends this many after --end


def fetch_index_daily(code: str, start: str, end: str, timeout: int = 10) -> pd.DataFrame:
    """Fetch daily bars [start, end] (YYYY-MM-DD) for a Tencent index code.

    Returns DataFrame[date, open, close, high, low, volume] filtered to [start, end].
    Raises ValueError if the code returns no rows (unlisted / unsupported).
    """
    s = (pd.Timestamp(start) - pd.Timedelta(days=_BUF_DAYS)).strftime("%Y-%m-%d")
    e = (pd.Timestamp(end) + pd.Timedelta(days=_TAIL_DAYS)).strftime("%Y-%m-%d")
    url = f"{_BASE}?param={code},day,{s},{e},800,qfq"
    r = requests.get(url, headers=_HEADERS, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    d = j.get("data", {}).get(code, {})
    rows = d.get("qfqday") or d.get("day") or []
    if not rows:
        raise ValueError(f"no rows for {code} in [{s},{e}]: {str(j)[:150]}")
    df = pd.DataFrame(rows, columns=["date", "open", "close", "high", "low", "volume"])
    df["date"] = pd.to_datetime(df["date"])
    for c in ("open", "close", "high", "low", "volume"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["close"])
    df = df[(df["date"] >= pd.Timestamp(start)) & (df["date"] <= pd.Timestamp(end))]
    return df[["date", "open", "close", "high", "low", "volume"]].reset_index(drop=True)


def get_index(code: str, start: str, end: str, cache_dir: str, skip_cache: bool = False) -> pd.DataFrame:
    """Fetch with cache: raw/<code>_<ts>.csv never overwritten; merged/<code>.csv upserted by date.

    Returns the [start, end] slice (computed from the merged series).
    """
    os.makedirs(os.path.join(cache_dir, "raw"), exist_ok=True)
    os.makedirs(os.path.join(cache_dir, "merged"), exist_ok=True)
    merged_path = os.path.join(cache_dir, "merged", f"{code}.csv")

    df_merged = None
    if (not skip_cache) and os.path.exists(merged_path):
        try:
            df_merged = pd.read_csv(merged_path, parse_dates=["date"])
        except Exception:
            df_merged = None

    df_new = fetch_index_daily(code, start, end)

    # raw cache: date-stamped, never overwritten
    ts = pd.Timestamp.now().strftime("%Y%m%d_%H%M%S")
    df_new.to_csv(os.path.join(cache_dir, "raw", f"{code}_{ts}.csv"), index=False)

    # merged cache: upsert by date
    if df_merged is not None and not df_merged.empty:
        key = pd.concat([df_merged, df_new]).drop_duplicates(subset="date", keep="last")
        key = key.sort_values("date").reset_index(drop=True)
        key.to_csv(merged_path, index=False)
        return key[(key["date"] >= pd.Timestamp(start)) & (key["date"] <= pd.Timestamp(end))].reset_index(drop=True)
    df_new.to_csv(merged_path, index=False)
    return df_new[(df_new["date"] >= pd.Timestamp(start)) & (df_new["date"] <= pd.Timestamp(end))].reset_index(drop=True)
