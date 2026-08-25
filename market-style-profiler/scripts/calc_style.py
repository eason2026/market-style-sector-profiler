# -*- coding: utf-8 -*-
"""Market style engine — pure computation, NO LLM anywhere near numbers.

Five non-redundant style dimensions (free Tencent gtimg data, probed 2026-08-25):
  size     大小盘    strong=沪深300      weak=国证2000
  value    价值/成长 strong=国证价值      weak=国证成长
  div      红利      strong=中证红利      weak=中证全指
  quality  质量      strong=深证质量      weak=中证全指
  momentum 动量(自算) 前段Top2 vs Bottom2 后段收益差 -> 延续/反转

Redundancy guard: Pearson corr matrix over each dimension's daily spread series;
|rho| >= 0.7 pairs are flagged as measuring the same style (this is how
"dimensions must not overlap" is enforced with data, not vibes).

Run standalone:  python calc_style.py --start 2026-06-01 --end 2026-07-31 --cache <dir>
"""
import os
import sys
import argparse
import hashlib
import pandas as pd
import numpy as np

from fetch_index import get_index

# ---- index universe (all probed OK on gtimg 2026-08-25) --------------------
INDEXES = {
    "沪深300":   ("sh000300", "size_strong"),
    "中证500":   ("sh000905", "mom_pool"),
    "中证1000":  ("sh000852", "mom_pool"),
    "国证2000":  ("sz399303", "size_weak"),
    "中证全指":  ("sh000985", "market"),
    "国证价值":  ("sz399371", "value_strong"),
    "国证成长":  ("sz399370", "value_weak"),
    "中证红利":  ("sh000922", "div_strong"),
    "深证质量":  ("sz399378", "quality_strong"),
}

DIMS = [
    {"key": "size",    "name": "大小盘",   "strong": "沪深300",  "weak": "国证2000",
     "strong_label": "大盘", "weak_label": "小盘"},
    {"key": "value",   "name": "价值/成长", "strong": "国证价值",  "weak": "国证成长",
     "strong_label": "价值", "weak_label": "成长"},
    {"key": "div",     "name": "红利",     "strong": "中证红利",  "weak": "中证全指",
     "strong_label": "红利", "weak_label": "全市场"},
    {"key": "quality", "name": "质量",     "strong": "深证质量",  "weak": "中证全指",
     "strong_label": "质量", "weak_label": "全市场"},
]

MOMENTUM_POOL = ["沪深300", "中证500", "中证1000", "国证2000",
                 "国证价值", "国证成长", "中证红利", "深证质量"]

# thresholds (pp = percentage points) — keep as module constants, easy to tune
SPREAD_BALANCED = 3.0      # |spread| < 3  -> 均衡
SPREAD_STRONG = 8.0        # |spread| >= 8 -> 强占优/剧烈分化
MOM_SIGNAL = 3.0           # |momentum| >= 3 -> 延续/反转

MARKET_ENV = [
    (5.0, "强势上行"), (0.0, "温和上行"), (-5.0, "弱势下行"), (-np.inf, "深度调整"),
]


def interval_return(df: pd.DataFrame, start: str, end: str) -> dict:
    """First-close -> last-close return over [start, end] with full verify fields."""
    s = df[df["date"] >= pd.Timestamp(start)]
    if s.empty:
        raise ValueError(f"no trading day >= {start}")
    w = df[df["date"] <= pd.Timestamp(end)]
    if w.empty:
        raise ValueError(f"no trading day <= {end}")
    first = s.iloc[0]
    last = w.iloc[-1]
    ret = last["close"] / first["close"] - 1.0
    return {
        "first_date": first["date"].strftime("%Y-%m-%d"),
        "first_close": round(float(first["close"]), 2),
        "last_date": last["date"].strftime("%Y-%m-%d"),
        "last_close": round(float(last["close"]), 2),
        "ret": float(ret),
    }


def classify_spread(spread_pp: float, dim: dict) -> str:
    """Tag a dimension spread. All logic data-driven, no LLM."""
    if abs(spread_pp) < SPREAD_BALANCED:
        return "均衡"
    if spread_pp >= SPREAD_STRONG:
        return f"{dim['strong_label']}强占优"
    if spread_pp >= SPREAD_BALANCED:
        return f"{dim['strong_label']}占优"
    if spread_pp <= -SPREAD_STRONG:
        return f"{dim['weak_label']}强占优"
    return f"{dim['weak_label']}占优"


def market_env(ret_pp: float) -> str:
    for thr, label in MARKET_ENV:
        if ret_pp >= thr:
            return label
    return "深度调整"


def compute(start: str, end: str, cache_dir: str, skip_cache: bool = False) -> dict:
    """Full pipeline -> results dict consumed by report_html. Prints verify table."""
    ts = pd.Timestamp.now()
    # ---- fetch all ------------------------------------------------------
    bars = {}
    for name, (code, _role) in INDEXES.items():
        bars[name] = get_index(code, start, end, cache_dir, skip_cache=skip_cache)

    # trading days within range (from 沪深300, same as all SH/SZ indexes)
    trade_days = bars["沪深300"]["date"].dt.strftime("%Y-%m-%d").tolist()
    n_days = len(trade_days)
    if n_days < 10:
        raise ValueError(f"区间内仅 {n_days} 个交易日(<10)，区间过短无法判定风格")

    # ---- per-index interval returns -------------------------------------
    rets = {name: interval_return(df, start, end) for name, df in bars.items()}
    ret_pp = {name: r["ret"] * 100 for name, r in rets.items()}

    # ---- dimension spreads ----------------------------------------------
    dims_out = []
    for dim in DIMS:
        sr, wr = ret_pp[dim["strong"]], ret_pp[dim["weak"]]
        spread = sr - wr
        dims_out.append({
            **dim,
            "strong_ret": sr, "weak_ret": wr,
            "spread": spread,
            "tag": classify_spread(spread, dim),
        })
    dims_out.sort(key=lambda d: abs(d["spread"]), reverse=True)

    # ---- momentum (time-series style momentum inside the window) ---------
    mid_idx = n_days // 2
    mid_date = trade_days[mid_idx]
    mom_rows = []
    for name in MOMENTUM_POOL:
        df = bars[name]
        first_half = interval_return(df[df["date"] <= pd.Timestamp(mid_date)], start, end)
        second_half = interval_return(df[df["date"] >= pd.Timestamp(mid_date)], start, end)
        mom_rows.append({"index": name, "first_ret": first_half["ret"] * 100,
                         "second_ret": second_half["ret"] * 100})
    mom_df = pd.DataFrame(mom_rows).sort_values("first_ret", ascending=False).reset_index(drop=True)
    top2 = mom_df.head(2)["second_ret"].mean()
    bot2 = mom_df.tail(2)["second_ret"].mean()
    momentum_pp = top2 - bot2
    if momentum_pp >= MOM_SIGNAL:
        mom_tag = "延续"
    elif momentum_pp <= -MOM_SIGNAL:
        mom_tag = "反转"
    else:
        mom_tag = "无延续信号"

    # ---- redundancy check (cross-sectional dims only) --------------------
    # daily spread series per dim, inner-joined on date
    spread_series = {}
    for dim in DIMS:
        a = bars[dim["strong"]][["date", "close"]].rename(columns={"close": "a"})
        b = bars[dim["weak"]][["date", "close"]].rename(columns={"close": "b"})
        m = pd.merge(a, b, on="date", how="inner").sort_values("date")
        m["ret_a"] = m["a"].pct_change()
        m["ret_b"] = m["b"].pct_change()
        spread_series[dim["key"]] = (m["ret_a"] - m["ret_b"]).dropna().reset_index(drop=True)

    keys = list(spread_series.keys())
    corr_df = pd.DataFrame(index=keys, columns=keys, dtype=float)
    for i in keys:
        for j in keys:
            if len(spread_series[i]) == len(spread_series[j]):
                corr_df.loc[i, j] = float(np.corrcoef(spread_series[i], spread_series[j])[0, 1])
            else:
                corr_df.loc[i, j] = np.nan
    redundant_pairs = []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            rho = corr_df.loc[keys[i], keys[j]]
            if not np.isnan(rho) and abs(rho) >= 0.7:
                nm = {d["key"]: d["name"] for d in DIMS}
                redundant_pairs.append((nm[keys[i]], nm[keys[j]], round(float(rho), 2)))

    # ---- market environment + headline ------------------------------------
    all_ret = ret_pp["中证全指"]
    env = market_env(all_ret)
    top1, top2dim = dims_out[0], dims_out[1]
    headline = (f"{start} 至 {end}，市场呈【{top1['strong_label'] if top1['spread'] >= 0 else top1['weak_label']}"
                f"】【{top2dim['strong_label'] if top2dim['spread'] >= 0 else top2dim['weak_label']}】风格，"
                f"{env}（中证全指 {all_ret:+.2f}%）；最大剪刀差为{top1['name']}：{top1['strong']} {top1['strong_ret']:+.2f}%"
                f" vs {top1['weak']} {top1['weak_ret']:+.2f}%，剪刀差 {top1['spread']:+.2f}pp；"
                f"动量维度显示风格{mom_tag}。")

    # normalized series (base 100 at first close in range) for the trend charts
    series = {}
    for name, df in bars.items():
        df = df.sort_values("date")
        base = df["close"].iloc[0]
        series[name] = {
            "dates": df["date"].dt.strftime("%m-%d").tolist(),
            "norm": [round(float(c) / float(base) * 100, 2) for c in df["close"]],
        }

    results = {
        "start": start, "end": end,
        "series": series,
        "generated_at": ts.strftime("%Y-%m-%d %H:%M:%S"),
        "n_days": n_days,
        "trade_days": trade_days,
        "mid_date": mid_date,
        "rets": rets,
        "ret_pp": ret_pp,
        "dims": dims_out,
        "momentum": {"rows": mom_df.to_dict("records"), "spread_pp": momentum_pp, "tag": mom_tag},
        "corr": corr_df.round(3),
        "redundant_pairs": redundant_pairs,
        "market_env": env,
        "all_ret": all_ret,
        "headline": headline,
    }

    # ---- verify table (human-checkable on stdout) -------------------------
    print("=" * 78)
    print(f"[verify] 区间 {start} -> {end}  交易日 {n_days}  中点 {mid_date}")
    print("-" * 78)
    print(f"{'指数':<8}{'代码':<12}{'首日收盘':>10}{'末日收盘':>10}{'区间收益':>10}")
    for name, r in sorted(rets.items(), key=lambda kv: kv[1]["ret"]):
        code = INDEXES[name][0]
        print(f"{name:<8}{code:<12}{r['first_close']:>10.2f}{r['last_close']:>10.2f}{r['ret'] * 100:>+9.2f}%")
    print("-" * 78)
    for d in dims_out:
        print(f"[verify] 维度 {d['name']:<6} {d['strong']} {d['strong_ret']:+.2f}% vs {d['weak']} {d['weak_ret']:+.2f}%"
              f"  剪刀差 {d['spread']:+.2f}pp  判定: {d['tag']}")
    print("-" * 78)
    print(f"[verify] 动量(前段Top2-后段 vs Bottom2-后段): {momentum_pp:+.2f}pp  -> {mom_tag}")
    print(f"[verify] 冗余检测(维度日剪刀差相关矩阵):")
    print(corr_df.to_string())
    if redundant_pairs:
        for a, b, rho in redundant_pairs:
            print(f"[verify] ⚠️ 高冗余: {a} 与 {b} 相关 {rho:+.2f} (|rho|>=0.7, 可能测量同一风格)")
    else:
        print("[verify] 无高冗余维度对 (|rho|>=0.7)")
    print("-" * 78)
    print(f"[verify] 市场环境: {env} (中证全指 {all_ret:+.2f}%)")
    print(f"[verify] 综合结论: {headline}")
    print("=" * 78)

    # input fingerprint for traceability
    concat = "".join(f"{k}:{bars[k].to_csv(index=False)}" for k in sorted(bars))
    results["sha256"] = hashlib.sha256(concat.encode("utf-8")).hexdigest()[:16]
    return results


def main():
    ap = argparse.ArgumentParser(description="Market style engine (pure computation)")
    ap.add_argument("--start", required=True, help="YYYY-MM-DD")
    ap.add_argument("--end", required=True, help="YYYY-MM-DD")
    ap.add_argument("--cache", default=os.path.join(os.path.dirname(__file__), "cache"))
    ap.add_argument("--skip-cache", action="store_true")
    args = ap.parse_args()
    compute(args.start, args.end, args.cache, skip_cache=args.skip_cache)


if __name__ == "__main__":
    main()
