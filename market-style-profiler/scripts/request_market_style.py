# -*- coding: utf-8 -*-
"""Market style profiler — single entry point.

Usage:
    python request_market_style.py --start 2026-06-01 --end 2026-07-31 [--outdir <dir>]
    python request_market_style.py --selftest          # offline-independent? NO: needs network to fetch

Pipeline: fetch (Tencent gtimg, free) -> compute (pure pandas) -> HTML report + CSV backing sheets.
All numbers come from Python; the agent never hand-computes anything.
"""
import os
import sys
import argparse
import csv
import json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from calc_style import compute, INDEXES
from report_html import write_report

SELFTEST_START = "2026-06-01"
SELFTEST_END = "2026-07-31"
# anchor values probed 2026-08-25 (Tencent gtimg); tolerance in percentage points
SELFTEST_ANCHORS = {
    "沪深300": -5.29, "中证红利": -2.74, "中证全指": -10.12,
    "国证价值": -1.63, "国证成长": -8.71, "深证质量": -6.23,
}
TOL = 0.15


def write_csv_backing(results: dict, outdir: str) -> list:
    """CSV backing sheets: index detail, dimension spreads, corr matrix, momentum."""
    os.makedirs(outdir, exist_ok=True)
    files = []

    # 1. index detail
    p1 = os.path.join(outdir, "01_index_detail.csv")
    with open(p1, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["指数", "代码", "首日", "末日", "首收盘", "末收盘", "区间收益%", "角色"])
        for name, ret in sorted(results["rets"].items(), key=lambda kv: kv[1]["ret"]):
            w.writerow([name, INDEXES[name][0], ret["first_date"], ret["last_date"],
                        f"{ret['first_close']:.2f}", f"{ret['last_close']:.2f}",
                        f"{ret['ret']*100:+.2f}", INDEXES[name][1]])
    files.append(p1)

    # 2. dimension spreads
    p2 = os.path.join(outdir, "02_dimension_spreads.csv")
    with open(p2, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["维度", "强风格", "弱风格", "强收益%", "弱收益%", "剪刀差pp", "判定"])
        for d in results["dims"]:
            w.writerow([d["name"], d["strong"], d["weak"], f"{d['strong_ret']:+.2f}",
                        f"{d['weak_ret']:+.2f}", f"{d['spread']:+.2f}", d["tag"]])
    files.append(p2)

    # 3. corr matrix
    p3 = os.path.join(outdir, "03_dimension_corr.csv")
    with open(p3, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        corr = results["corr"]
        names = {d["key"]: d["name"] for d in results["dims"]}
        w.writerow(["维度"] + [names.get(k, k) for k in corr.columns])
        for k in corr.index:
            w.writerow([names.get(k, k)] + [f"{v:.3f}" for v in corr.loc[k].tolist()])
    files.append(p3)

    # 4. momentum
    p4 = os.path.join(outdir, "04_momentum.csv")
    with open(p4, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["指数", "前段收益%", "后段收益%", "区间中点", results["mid_date"]])
        for m in sorted(results["momentum"]["rows"], key=lambda x: -x["first_ret"]):
            w.writerow([m["index"], f"{m['first_ret']:+.2f}", f"{m['second_ret']:+.2f}", "", ""])
        w.writerow(["动量判定", results["momentum"]["tag"], f"{results['momentum']['spread_pp']:+.2f}", "", ""])
    files.append(p4)

    # 5. summary json (machine-readable)
    p5 = os.path.join(outdir, "05_summary.json")
    with open(p5, "w", encoding="utf-8") as f:
        json.dump({
            "start": results["start"], "end": results["end"],
            "n_days": results["n_days"], "sha256": results["sha256"],
            "market_env": results["market_env"], "all_ret_pp": round(results["all_ret"], 2),
            "headline": results["headline"],
            "dims": [{"name": d["name"], "spread_pp": round(d["spread"], 2), "tag": d["tag"]} for d in results["dims"]],
            "momentum": {"spread_pp": round(results["momentum"]["spread_pp"], 2), "tag": results["momentum"]["tag"]},
            "redundant_pairs": [[a, b, rho] for a, b, rho in results["redundant_pairs"]],
        }, f, ensure_ascii=False, indent=2)
    files.append(p5)
    return files


def run_selftest():
    """Fetch the anchor window and assert anchor values. Exit != 0 on failure."""
    print(f"[selftest] 拉取区间 {SELFTEST_START}~{SELFTEST_END} 并断言锚点值 ...")
    cache = os.path.join(HERE, "cache")
    try:
        res = compute(SELFTEST_START, SELFTEST_END, cache)
    except Exception as e:
        print(f"[selftest] FAIL: 取数/计算异常 {type(e).__name__}: {e}")
        sys.exit(1)
    fails = []
    for name, anchor in SELFTEST_ANCHORS.items():
        got = res["ret_pp"][name]
        if abs(got - anchor) > TOL:
            fails.append(f"{name}: 期望 {anchor:+.2f}% 实得 {got:+.2f}%")
    # redundancy detector must fire on this window (value/div ~0.95, size/quality ~0.90)
    if len(res["redundant_pairs"]) < 1:
        fails.append("冗余检测未触发（期望 value/div 或 size/quality 高相关）")
    if res["n_days"] != 44:
        fails.append(f"交易日数期望 44 实得 {res['n_days']}")
    if fails:
        print("[selftest] FAIL:")
        for x in fails:
            print("  -", x)
        sys.exit(1)
    print(f"[selftest] OK: 6 个锚点指数全部命中(±{TOL}pp)，冗余检测触发 {len(res['redundant_pairs'])} 对，交易日 {res['n_days']}")


def main():
    ap = argparse.ArgumentParser(description="市场风格识别（免费腾讯gtimg数据，纯计算）")
    ap.add_argument("--start", help="区间起始 YYYY-MM-DD")
    ap.add_argument("--end", help="区间结束 YYYY-MM-DD")
    ap.add_argument("--outdir", default=os.path.join(os.path.dirname(HERE), "reports"),
                    help="HTML/CSV 输出目录")
    ap.add_argument("--cache", default=os.path.join(HERE, "cache"))
    ap.add_argument("--skip-cache", action="store_true", help="忽略merged缓存强制重新拉取")
    ap.add_argument("--selftest", action="store_true", help="自检：拉锚点区间并断言关键值")
    args = ap.parse_args()

    if args.selftest:
        run_selftest()
        return

    if not (args.start and args.end):
        ap.error("需要 --start 与 --end（或 --selftest）")

    results = compute(args.start, args.end, args.cache, skip_cache=args.skip_cache)
    html_path = write_report(results, args.outdir)
    csv_files = write_csv_backing(results, os.path.join(args.outdir, "data"))
    print(f"\n[输出] HTML 报告: {html_path}")
    for f in csv_files:
        print(f"[输出] CSV 底稿: {f}")


if __name__ == "__main__":
    main()
