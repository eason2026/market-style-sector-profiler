# -*- coding: utf-8 -*-
"""Sector rotation engine — pure computation, NO LLM near numbers.

Dimensions (non-redundant by construction + verified by correlation matrix):
  1. sector strength   : 31 SW L1 industries, interval return + excess vs CSI All-Share
  2. rotation pace     : cross-sectional dispersion (sigma / range / Top5-Bottom5)
  3. momentum carry    : first-half Top5 vs Bottom5, second-half return diff
  4. phase quadrants   : first-half vs second-half median-split -> 强势延续/强势反转/弱势反弹/弱势延续
  5. redundancy check  : corr matrix of [first_half, second_half, interval, PE, PB]

Data: akshare SW industry daily (swsresearch.com, ~0.6s/industry, lags live ~2-4 days).
Benchmark: CSI All-Share (sh000985) via Tencent gtimg (same free path as style skill).
"""
import os
import sys
import argparse
import hashlib
import requests
import pandas as pd
import numpy as np

from fetch_sw import get_sw_l1_info, get_sw_daily

# ---- thresholds (module constants; tune + rerun selftest if changed) --------
SIGMA_BALANCED = 3.0      # industry return std < 3pp -> 普涨普跌
SIGMA_ACTIVE = 6.0        # std >= 6pp -> 快速轮动/剧烈分化
MOM_SIGNAL = 3.0          # Top5-Bottom5 second-half diff >= 3pp -> 延续/反转
CORR_REDUNDANT = 0.7

MARKET_ENV = [
    (5.0, "强势上行"), (0.0, "温和上行"), (-5.0, "弱势下行"), (-np.inf, "深度调整"),
]


def _gtimg_benchmark(code: str = "sh000985", start: str = "", end: str = "") -> pd.DataFrame:
    """CSI All-Share daily via Tencent gtimg (free; same proven path as style skill)."""
    s = (pd.Timestamp(start) - pd.Timedelta(days=95)).strftime("%Y-%m-%d")
    e = (pd.Timestamp(end) + pd.Timedelta(days=15)).strftime("%Y-%m-%d")
    url = (f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
           f"?param={code},day,{s},{e},800,qfq")
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    j = r.json()
    d = j.get("data", {}).get(code, {})
    rows = d.get("qfqday") or d.get("day") or []
    if not rows:
        raise ValueError(f"benchmark {code} no rows: {str(j)[:120]}")
    df = pd.DataFrame(rows, columns=["date", "open", "close", "high", "low", "volume"])
    df["date"] = pd.to_datetime(df["date"])
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    return df[["date", "close"]].dropna()


def _interval_ret(df: pd.DataFrame, start: str, end: str) -> dict:
    s = df[df["date"] >= pd.Timestamp(start)]
    w = df[df["date"] <= pd.Timestamp(end)]
    if s.empty or w.empty:
        raise ValueError(f"no trading days in [{start},{end}] for this series")
    first, last = s.iloc[0], w.iloc[-1]
    return {"first_date": first["date"].strftime("%Y-%m-%d"),
            "last_date": last["date"].strftime("%Y-%m-%d"),
            "first_close": round(float(first["close"]), 2),
            "last_close": round(float(last["close"]), 2),
            "ret": float(last["close"] / first["close"] - 1.0)}


def classify_pace(sigma: float) -> str:
    if sigma < SIGMA_BALANCED:
        return "普涨普跌"
    if sigma < SIGMA_ACTIVE:
        return "结构化行情"
    return "快速轮动/剧烈分化"


def compute(start: str, end: str, cache_dir: str, skip_cache: bool = False) -> dict:
    ts = pd.Timestamp.now()

    # ---- fetch ------------------------------------------------------------
    info = get_sw_l1_info()                      # 31 industries
    industries = info["行业代码"].astype(str).tolist()
    names = dict(zip(info["行业代码"].astype(str), info["行业名称"]))
    pe = dict(zip(info["行业代码"].astype(str), pd.to_numeric(info["TTM(滚动)市盈率"], errors="coerce")))
    pb = dict(zip(info["行业代码"].astype(str), pd.to_numeric(info["市净率"], errors="coerce")))

    bars, fails = {}, []
    for code in industries:
        try:
            bars[code] = get_sw_daily(code, cache_dir, skip_cache=skip_cache)
        except Exception as e:
            fails.append((code, f"{type(e).__name__}: {str(e)[:80]}"))
    if fails:
        print(f"[warn] {len(fails)} 个行业取数失败: {fails}")

    bench = _gtimg_benchmark(start=start, end=end)
    bench_ret = _interval_ret(bench, start, end)
    # data-until = min over series of max date (SW lags; cap window at available data)
    data_until = min(bars[c]["date"].max() for c in bars) if bars else pd.Timestamp(end)
    eff_end = min(pd.Timestamp(end), data_until).strftime("%Y-%m-%d")

    # ---- per-industry returns ---------------------------------------------
    rows = []
    for code in industries:
        if code not in bars:
            continue
        try:
            r = _interval_ret(bars[code], start, eff_end)
        except ValueError:
            continue
        rows.append({"code": code, "name": names[code],
                     "ret": r["ret"] * 100, "first_date": r["first_date"],
                     "last_date": r["last_date"],
                     "pe": pe.get(code), "pb": pb.get(code)})
    if len(rows) < 20:
        raise ValueError(f"仅 {len(rows)} 个行业有数据(<20)，无法判定轮动")
    df = pd.DataFrame(rows)
    df["excess"] = df["ret"] - bench_ret["ret"] * 100

    # ---- 1. sector strength -----------------------------------------------
    df = df.sort_values("ret", ascending=False).reset_index(drop=True)
    top5, bot5 = df.head(5), df.tail(5)

    # ---- 2. rotation pace ---------------------------------------------------
    sigma = float(df["ret"].std())
    rng = float(df["ret"].max() - df["ret"].min())
    topbot_gap = float(top5["ret"].mean() - bot5["ret"].mean())
    pace_tag = classify_pace(sigma)

    # ---- 3. momentum carry (first-half Top5 vs Bottom5 in second half) ------
    trade_days = sorted(bars[industries[0]]["date"].tolist())
    trade_days = [d for d in trade_days if pd.Timestamp(start) <= d <= pd.Timestamp(eff_end)]
    n_days = len(trade_days)
    if n_days < 10:
        raise ValueError(f"区间内仅 {n_days} 个交易日(<10)，区间过短无法判定轮动")
    mid_date = trade_days[n_days // 2]

    first_half, second_half = {}, {}
    for code in industries:
        if code not in bars:
            continue
        try:
            fh = _interval_ret(bars[code], start, mid_date.strftime("%Y-%m-%d"))
            sh = _interval_ret(bars[code], mid_date.strftime("%Y-%m-%d"), eff_end)
            first_half[code] = fh["ret"] * 100
            second_half[code] = sh["ret"] * 100
        except ValueError:
            continue
    df["first_ret"] = df["code"].map(first_half)
    df["second_ret"] = df["code"].map(second_half)

    fh_sorted = df.sort_values("first_ret", ascending=False)
    mom_top5 = fh_sorted.head(5)["second_ret"].mean()
    mom_bot5 = fh_sorted.tail(5)["second_ret"].mean()
    momentum_pp = mom_top5 - mom_bot5
    if momentum_pp >= MOM_SIGNAL:
        mom_tag = "延续"
    elif momentum_pp <= -MOM_SIGNAL:
        mom_tag = "反转"
    else:
        mom_tag = "无延续信号"

    # ---- 4. phase quadrants (median split) ----------------------------------
    med_f = df["first_ret"].median()
    med_s = df["second_ret"].median()
    def quadrant(r):
        f, s = r["first_ret"], r["second_ret"]
        if f >= med_f and s >= med_s:
            return "强势延续"
        if f >= med_f and s < med_s:
            return "强势反转"
        if f < med_f and s >= med_s:
            return "弱势反弹"
        return "弱势延续"
    df["phase"] = df.apply(quadrant, axis=1)
    phase_stat = df.groupby("phase").agg(n=("code", "count"),
                                         avg_ret=("ret", "mean")).round(2).to_dict("index")

    # ---- 5. redundancy check ------------------------------------------------
    corr_vars = ["first_ret", "second_ret", "ret", "pe", "pb"]
    corr_df = df[corr_vars].corr().round(3)
    redundant_pairs = []
    labels = {"first_ret": "前段收益", "second_ret": "后段收益", "ret": "区间收益", "pe": "TTM PE", "pb": "PB"}
    for i in range(len(corr_vars)):
        for j in range(i + 1, len(corr_vars)):
            v = corr_df.iloc[i, j]
            if not pd.isna(v) and abs(v) >= CORR_REDUNDANT:
                redundant_pairs.append((labels[corr_vars[i]], labels[corr_vars[j]], float(v)))

    # ---- headline ------------------------------------------------------------
    env = "深度调整"
    for thr, label in MARKET_ENV:
        if bench_ret["ret"] * 100 >= thr:
            env = label
            break
    t1, b1 = df.iloc[0], df.iloc[-1]
    headline = (f"{start} 至 {eff_end}，行业轮动呈【{pace_tag}】，最强行业 {t1['name']}({t1['ret']:+.2f}%)，"
                f"最弱 {b1['name']}({b1['ret']:+.2f}%)，Top5-Bottom5 剪刀差 {topbot_gap:+.2f}pp；"
                f"行业动量{mom_tag}；市场{env}（中证全指 {bench_ret['ret']*100:+.2f}%）。")

    results = {
        "start": start, "end": end, "eff_end": eff_end,
        "data_until": data_until.strftime("%Y-%m-%d"),
        "n_days": n_days, "mid_date": mid_date.strftime("%Y-%m-%d"),
        "n_industries": len(df),
        "generated_at": ts.strftime("%Y-%m-%d %H:%M:%S"),
        "bench": {"ret_pp": bench_ret["ret"] * 100, "first": bench_ret, "last": bench_ret},
        "industries": df.to_dict("records"),
        "top5": top5[["name", "ret", "excess"]].to_dict("records"),
        "bot5": bot5[["name", "ret", "excess"]].to_dict("records"),
        "sigma": sigma, "range_pp": rng, "topbot_gap": topbot_gap, "pace_tag": pace_tag,
        "momentum": {"spread_pp": momentum_pp, "tag": mom_tag},
        "phases": phase_stat,
        "corr": corr_df, "redundant_pairs": redundant_pairs,
        "market_env": env, "headline": headline,
    }

    # ---- verify table ---------------------------------------------------------
    print("=" * 80)
    print(f"[verify] 区间 {start} -> {eff_end}  (申万数据截至 {results['data_until']})  行业数 {len(df)}  交易日 {n_days}  中点 {mid_date:%Y-%m-%d}")
    print(f"[verify] 基准 中证全指: {bench_ret['first_date']} {bench_ret['first_close']:.2f} -> "
          f"{bench_ret['last_date']} {bench_ret['last_close']:.2f}  {bench_ret['ret']*100:+.2f}%  ({env})")
    print("-" * 80)
    print(f"{'行业':<8}{'区间收益':>10}{'超额':>9}{'前段':>9}{'后段':>9}  {'相位':<6}{'PE':>7}{'PB':>6}")
    for r in df.sort_values("ret", ascending=False).iterrows():
        r = r[1]
        pe_s = f"{r['pe']:.1f}" if pd.notna(r["pe"]) else "-"
        pb_s = f"{r['pb']:.2f}" if pd.notna(r["pb"]) else "-"
        print(f"{r['name']:<8}{r['ret']:>+9.2f}%{r['excess']:>+9.2f}%{r['first_ret']:>+9.2f}%"
              f"{r['second_ret']:>+9.2f}%  {r['phase']:<6}{pe_s:>7}{pb_s:>6}")
    print("-" * 80)
    print(f"[verify] 轮动节奏: σ={sigma:.2f}pp  极差={rng:.2f}pp  Top5-Bottom5={topbot_gap:+.2f}pp  -> {pace_tag}")
    print(f"[verify] 动量: 前段Top5后段 {mom_top5:+.2f}% vs Bottom5后段 {mom_bot5:+.2f}%  差 {momentum_pp:+.2f}pp -> {mom_tag}")
    print(f"[verify] 相位分布: {phase_stat}")
    print("[verify] 冗余检测相关矩阵:")
    print(corr_df.to_string())
    if redundant_pairs:
        for a, b, v in redundant_pairs:
            print(f"[verify] ⚠️ 高相关: {a} vs {b} = {v:+.2f} (|ρ|>=0.7)")
    print(f"[verify] 综合结论: {headline}")
    print("=" * 80)

    concat = "".join(f"{c}:{bars[c].to_csv(index=False)}" for c in sorted(bars))
    results["sha256"] = hashlib.sha256(concat.encode("utf-8")).hexdigest()[:16]
    return results


def main():
    ap = argparse.ArgumentParser(description="Sector rotation engine (pure computation)")
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--cache", default=os.path.join(os.path.dirname(__file__), "cache"))
    ap.add_argument("--skip-cache", action="store_true")
    args = ap.parse_args()
    compute(args.start, args.end, args.cache, skip_cache=args.skip_cache)


if __name__ == "__main__":
    main()
