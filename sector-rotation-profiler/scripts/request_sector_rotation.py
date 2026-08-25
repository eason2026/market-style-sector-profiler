# -*- coding: utf-8 -*-
"""Sector rotation profiler — single entry point.

Usage:
    python request_sector_rotation.py --start 2026-06-01 --end 2026-07-31 [--outdir <dir>]
    python request_sector_rotation.py --selftest

Pipeline: fetch (akshare SW industry, free) -> compute (pure pandas) -> HTML + CSV backing.
"""
import os
import sys
import argparse
import csv
import json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from calc_rotation import compute
import report_rotation as rr
from report_rotation import write_report

SELFTEST_START = "2026-06-01"
SELFTEST_END = "2026-07-31"
# anchors probed 2026-08-25 (swsresearch via akshare); tolerance in pp
ANCHOR_TOP = ("非银金融", 4.48)
ANCHOR_BOTTOM = ("通信", -21.61)
TOL = 0.5


def write_csv_backing(results: dict, outdir: str) -> list:
    os.makedirs(outdir, exist_ok=True)
    files = []

    p1 = os.path.join(outdir, "01_industry_detail.csv")
    with open(p1, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["行业", "区间收益%", "超额%", "前段收益%", "后段收益%", "相位", "TTM PE", "PB"])
        for i in sorted(results["industries"], key=lambda x: -x["ret"]):
            w.writerow([i["name"], f"{i['ret']:+.2f}", f"{i['excess']:+.2f}",
                        f"{i['first_ret']:+.2f}", f"{i['second_ret']:+.2f}", i["phase"],
                        f"{i['pe']:.1f}" if i["pe"] else "-", f"{i['pb']:.2f}" if i["pb"] else "-"])
    files.append(p1)

    p2 = os.path.join(outdir, "02_rotation_summary.csv")
    with open(p2, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["指标", "值"])
        w.writerow(["区间", f"{results['start']} ~ {results['eff_end']}"])
        w.writerow(["数据截至", results["data_until"]])
        w.writerow(["轮动节奏", results["pace_tag"]])
        w.writerow(["行业收益σ(pp)", f"{results['sigma']:.2f}"])
        w.writerow(["行业极差(pp)", f"{results['range_pp']:.2f}"])
        w.writerow(["Top5-Bottom5剪刀差(pp)", f"{results['topbot_gap']:+.2f}"])
        w.writerow(["行业动量", f"{results['momentum']['tag']} ({results['momentum']['spread_pp']:+.2f}pp)"])
        w.writerow(["市场环境", f"{results['market_env']} (中证全指 {results['bench']['ret_pp']:+.2f}%)"])
        for k, v in results["phases"].items():
            w.writerow([f"相位-{k}", f"{v['n']}个行业, 平均{v['avg_ret']:+.2f}%"])
        w.writerow(["headline", results["headline"]])
    files.append(p2)

    p3 = os.path.join(outdir, "03_corr.csv")
    with open(p3, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        labels = {"first_ret": "前段收益", "second_ret": "后段收益", "ret": "区间收益", "pe": "TTM PE", "pb": "PB"}
        corr = results["corr"]
        w.writerow(["变量"] + [labels.get(c, c) for c in corr.columns])
        for k in corr.index:
            w.writerow([labels.get(k, k)] + [f"{v:.3f}" for v in corr.loc[k].tolist()])
    files.append(p3)

    p4 = os.path.join(outdir, "04_summary.json")
    with open(p4, "w", encoding="utf-8") as f:
        json.dump({
            "start": results["start"], "end": results["end"], "eff_end": results["eff_end"],
            "data_until": results["data_until"], "n_industries": results["n_industries"],
            "sha256": results["sha256"], "pace_tag": results["pace_tag"],
            "sigma": round(results["sigma"], 2), "range_pp": round(results["range_pp"], 2),
            "topbot_gap": round(results["topbot_gap"], 2),
            "momentum": {"spread_pp": round(results["momentum"]["spread_pp"], 2), "tag": results["momentum"]["tag"]},
            "market_env": results["market_env"], "bench_ret_pp": round(results["bench"]["ret_pp"], 2),
            "top": results["industries"][0], "bottom": results["industries"][-1],
            "headline": results["headline"],
            "redundant_pairs": [[a, b, v] for a, b, v in results["redundant_pairs"]],
        }, f, ensure_ascii=False, indent=2)
    files.append(p4)
    return files


def run_selftest():
    cache = os.path.join(HERE, "cache")
    try:
        res = compute(SELFTEST_START, SELFTEST_END, cache)
    except Exception as e:
        print(f"[selftest] FAIL: {type(e).__name__}: {e}")
        sys.exit(1)
    fails = []
    if res["n_industries"] != 31:
        fails.append(f"行业数期望31 实得{res['n_industries']}")
    top = res["industries"][0]
    bot = res["industries"][-1]
    if top["name"] != ANCHOR_TOP[0] or abs(top["ret"] - ANCHOR_TOP[1]) > TOL:
        fails.append(f"最强行业期望 {ANCHOR_TOP} 实得 {top['name']} {top['ret']:+.2f}%")
    if bot["name"] != ANCHOR_BOTTOM[0] or abs(bot["ret"] - ANCHOR_BOTTOM[1]) > TOL:
        fails.append(f"最弱行业期望 {ANCHOR_BOTTOM} 实得 {bot['name']} {bot['ret']:+.2f}%")
    if res["pace_tag"] != "快速轮动/剧烈分化":
        fails.append(f"节奏判定期望 快速轮动/剧烈分化 实得 {res['pace_tag']}")
    if res["momentum"]["tag"] != "反转":
        fails.append(f"动量期望 反转 实得 {res['momentum']['tag']}")
    if not any(a == "前段收益" and b == "后段收益" for a, b, _ in res["redundant_pairs"]):
        fails.append("冗余检测未触发前段/后段负相关")
    # render the report and assert ZERO text overflow (label clipping regression guard)
    rr._reset_overflow()
    try:
        rr.build_html(res)
    except Exception as e:
        fails.append(f"报告渲染异常: {type(e).__name__}: {e}")
    issues = rr._overflow_issues()
    if issues:
        fails.append(f"图表文字越界 {len(issues)} 处（遮挡回归）: {issues[0]}")
    if fails:
        print("[selftest] FAIL:")
        for x in fails:
            print("  -", x)
        sys.exit(1)
    print(f"[selftest] OK: 31 行业，最强 {top['name']} {top['ret']:+.2f}%，最弱 {bot['name']} {bot['ret']:+.2f}%，"
          f"节奏 {res['pace_tag']}，动量 {res['momentum']['tag']}，冗余检测触发")


def main():
    ap = argparse.ArgumentParser(description="行业轮动识别（申万一级31行业，免费akshare源，纯计算）")
    ap.add_argument("--start", help="区间起始 YYYY-MM-DD")
    ap.add_argument("--end", help="区间结束 YYYY-MM-DD")
    ap.add_argument("--outdir", default=os.path.join(os.path.dirname(HERE), "reports"))
    ap.add_argument("--cache", default=os.path.join(HERE, "cache"))
    ap.add_argument("--skip-cache", action="store_true")
    ap.add_argument("--selftest", action="store_true")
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
