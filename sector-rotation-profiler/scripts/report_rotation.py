# -*- coding: utf-8 -*-
"""Single-file HTML dashboard for the sector rotation report.

Light theme, Chinese font, base64-embedded matplotlib charts.
Layout: 结论横幅 -> 节奏/动量卡片 -> 行业排行图 -> 四象限图 -> 冗余热力图 -> 明细表 -> 口径声明.
"""
import io
import base64
import os
import html as html_mod
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False

SKILL_VERSION = "1.0.0"
RED = "#c0392b"      # up (China convention)
GREEN = "#27ae60"    # down
BLUE = "#1f77b4"
GRAY = "#95a5a6"
PHASE_COLORS = {"强势延续": "#c0392b", "强势反转": "#e67e22", "弱势反弹": "#27ae60", "弱势延续": "#7f8c8d"}

# ---- text-overflow self check (label clipping / occlusion regression guard) ----
# every chart is scanned right before save; violations are printed AND collected so
# selftest can assert zero overflow. This turns "chart labels overlap/clipped" into
# a reproducible check instead of a visual inspection.
OVERFLOW_ISSUES: list = []


def _reset_overflow() -> None:
    OVERFLOW_ISSUES.clear()


def _overflow_issues() -> list:
    return list(OVERFLOW_ISSUES)


def _check_text_overflow(fig, label: str) -> None:
    """Collect texts whose window bbox escapes their axes bbox (clipping/overlap)."""
    try:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
    except Exception:
        return
    for ax in fig.axes:
        ax_bbox = ax.get_window_extent(renderer)
        # only check manually-placed annotation texts (ax.texts); tick labels sit
        # legitimately OUTSIDE the axes bbox and are not an occlusion risk.
        for t in ax.texts:
            bb = t.get_window_extent(renderer)
            pts = [(bb.x0, bb.y0), (bb.x1, bb.y0), (bb.x0, bb.y1), (bb.x1, bb.y1)]
            if not all(ax_bbox.contains(x, y) for x, y in pts):
                msg = f"[overflow] 图[{label}] 文字越界: '{t.get_text()}' (axes 标题 '{ax.get_title()}')"
                print(msg)
                OVERFLOW_ISSUES.append(msg)


def _fig_to_b64(fig, label: str = "") -> str:
    _check_text_overflow(fig, label)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _ranking_fig(results: dict) -> str:
    """Top10 / Bottom10 industry bar chart (red up / green down, China convention).

    Label sits OUTSIDE the bar end with explicit xlim margin so it can never be
    clipped or overlap the axis; text width ~5pp at 8pt -> 6.5pp margin.
    """
    df = pd.DataFrame(results["industries"]).sort_values("ret")
    tail10 = df.head(10).iloc[::-1]      # worst 10, ascending display
    top10 = df.tail(10).iloc[::-1]
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.8))
    for ax, sub, title in ((axes[0], tail10, "最弱 10 行业"), (axes[1], top10, "最强 10 行业")):
        vals = sub["ret"].tolist()
        colors = [GREEN if v < 0 else RED for v in vals]
        ax.barh(sub["name"], vals, color=colors, height=0.62)
        for i, (v, ex) in enumerate(zip(vals, sub["excess"])):
            ax.text(v + (0.35 if v >= 0 else -0.35), i, f"{v:+.1f}% ({ex:+.1f}pp)",
                    va="center", ha="left" if v >= 0 else "right", fontsize=8)
        xmin = min(0, min(vals)) - 6.5     # room for left-side labels
        xmax = max(0, max(vals)) + 6.5     # room for right-side labels
        ax.set_xlim(xmin, xmax)
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.axvline(0, color="gray", linewidth=0.7)
        ax.grid(axis="x", alpha=0.3, linewidth=0.5)
        ax.tick_params(labelsize=8.5)
    fig.suptitle(f"行业区间表现（相对中证全指超额，基准 {results['bench']['ret_pp']:+.2f}%）",
                 fontsize=12, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    return _fig_to_b64(fig, "行业排行")


def _quadrant_fig(results: dict) -> str:
    """Scatter: first-half return vs second-half return, colored by phase quadrant."""
    df = pd.DataFrame(results["industries"])
    med_f, med_s = df["first_ret"].median(), df["second_ret"].median()
    fig, ax = plt.subplots(figsize=(8.4, 6.2))
    for phase, grp in df.groupby("phase"):
        ax.scatter(grp["first_ret"], grp["second_ret"], s=42,
                   color=PHASE_COLORS[phase], alpha=0.85, label=f"{phase} ({len(grp)})",
                   edgecolors="white", linewidths=0.5)
        for _, r in grp.iterrows():
            ax.annotate(r["name"], (r["first_ret"], r["second_ret"]),
                        fontsize=7, xytext=(3, 3), textcoords="offset points")
    ax.axhline(med_s, color="gray", linestyle="--", linewidth=0.7)
    ax.axvline(med_f, color="gray", linestyle="--", linewidth=0.7)
    ax.set_xlabel(f"前段收益 %  (中位 {med_f:.1f})")
    ax.set_ylabel(f"后段收益 %  (中位 {med_s:.1f})")
    ax.set_title("行业轮动相位（中位数四分法）", fontsize=11.5, fontweight="bold")
    ax.legend(fontsize=8.5, loc="best")
    ax.grid(alpha=0.3, linewidth=0.5)
    fig.tight_layout()
    return _fig_to_b64(fig, "轮动相位")


def _corr_fig(results: dict) -> str:
    corr = results["corr"].astype(float)
    labels = {"first_ret": "前段收益", "second_ret": "后段收益", "ret": "区间收益", "pe": "TTM PE", "pb": "PB"}
    names = [labels.get(c, c) for c in corr.columns]
    fig, ax = plt.subplots(figsize=(6.4, 5.0))
    im = ax.imshow(corr.values, cmap="RdYlBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(names)))
    ax.set_yticks(range(len(names)))
    ax.set_xticklabels(names, fontsize=9)
    ax.set_yticklabels(names, fontsize=9)
    for i in range(corr.shape[0]):
        for j in range(corr.shape[1]):
            v = corr.iloc[i, j]
            ax.text(j, i, f"{v:+.2f}", ha="center", va="center", fontsize=8.5,
                    color="white" if abs(v) > 0.6 else "black")
    fig.colorbar(im, ax=ax, shrink=0.85, label="Pearson ρ")
    ax.set_title("维度冗余检测（|ρ|≥0.7 判冗余）", fontsize=10.5, fontweight="bold")
    fig.tight_layout()
    return _fig_to_b64(fig, "冗余热力图")


def _metric_cards(results: dict) -> str:
    r = results
    mom = r["momentum"]
    cards = [
        ("轮动节奏", r["pace_tag"], f"行业收益σ={r['sigma']:.2f}pp"),
        ("强弱剪刀差", f"{r['topbot_gap']:+.2f}pp", f"Top5均值 vs Bottom5均值"),
        ("行业极差", f"{r['range_pp']:.2f}pp", f"最强 {r['industries'][0]['name']} vs 最弱 {r['industries'][-1]['name']}"),
        ("行业动量", mom["tag"], f"前段Top5后段 {mom['spread_pp']:+.2f}pp 跑赢/输 Bottom5"),
    ]
    html = ""
    for title, val, sub in cards:
        html += (f'<div class="card"><div class="m-title">{title}</div>'
                 f'<div class="m-val">{html_mod.escape(val)}</div>'
                 f'<div class="m-sub">{html_mod.escape(sub)}</div></div>')
    return html


def build_html(results: dict) -> str:
    r = results
    ph = r["phases"]
    phase_rows = "".join(
        f"<tr><td>{k}</td><td>{v['n']} 个行业</td><td class='num {('up' if v['avg_ret']>=0 else 'down')}'>{v['avg_ret']:+.2f}%</td></tr>"
        for k, v in sorted(ph.items(), key=lambda kv: -kv[1]["n"])
    )

    ind_rows = "".join(
        f"<tr><td>{html_mod.escape(i['name'])}</td>"
        f"<td class='num {('up' if i['ret']>=0 else 'down')}'>{i['ret']:+.2f}%</td>"
        f"<td class='num {('up' if i['excess']>=0 else 'down')}'>{i['excess']:+.2f}%</td>"
        f"<td class='num {('up' if i['first_ret']>=0 else 'down')}'>{i['first_ret']:+.2f}%</td>"
        f"<td class='num {('up' if i['second_ret']>=0 else 'down')}'>{i['second_ret']:+.2f}%</td>"
        f"<td>{i['phase']}</td>"
        f"<td class='mono'>{i['pe']:.1f}</td><td class='mono'>{i['pb']:.2f}</td></tr>"
        for i in sorted(r["industries"], key=lambda x: -x["ret"])
    )

    redundancy = ""
    if r["redundant_pairs"]:
        items = "".join(f"<li><b>{a}</b> 与 <b>{b}</b>：ρ={v:+.2f}</li>" for a, b, v in r["redundant_pairs"])
        redundancy = (f'<div class="warn"><b>⚠️ 相关性提醒：</b><ul>{items}</ul>'
                      f'<div style="margin-top:4px">前段 vs 后段强负相关 = 动量反转的证据；PE vs PB 高相关是估值指标固有冗余，解读估值只取其一。</div></div>')
    else:
        redundancy = '<div class="ok">✅ 关键变量无 |ρ|≥0.7 高相关，维度正交性良好</div>'

    bench = r["bench"]["ret_pp"]
    env_color = "#c0392b" if bench < 0 else "#27ae60"

    page = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>行业轮动识别 {r['start']} ~ {r['eff_end']}</title>
<style>
  body {{ font-family:"Microsoft YaHei", sans-serif; background:#f5f6f8; color:#222; margin:0; padding:20px; }}
  .wrap {{ max-width:1100px; margin:0 auto; }}
  h1 {{ font-size:22px; margin:6px 0 2px; }}
  .meta {{ color:#888; font-size:12px; margin-bottom:14px; }}
  .banner {{ background:linear-gradient(135deg,#2c3e50,#34495e); color:#fff; border-radius:10px; padding:18px 22px; margin-bottom:16px; }}
  .banner .env {{ font-size:13px; opacity:.85; margin-top:6px; }}
  .banner .env b {{ color:{env_color}; }}
  .cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:12px; margin-bottom:16px; }}
  .card {{ background:#fff; border-radius:10px; padding:14px 16px; box-shadow:0 1px 3px rgba(0,0,0,.08); }}
  .m-title {{ font-size:12px; color:#888; }}
  .m-val {{ font-size:19px; font-weight:bold; margin:4px 0; }}
  .m-sub {{ font-size:11px; color:#999; }}
  .warn {{ background:#fdf2e9; border-left:4px solid #e67e22; border-radius:6px; padding:10px 14px; margin-bottom:16px; font-size:13px; }}
  .warn ul {{ margin:6px 0 0 18px; padding:0; }}
  .ok {{ background:#eafaf1; border-left:4px solid #27ae60; border-radius:6px; padding:10px 14px; margin-bottom:16px; font-size:13px; }}
  .panel {{ background:#fff; border-radius:10px; padding:14px 18px; margin-bottom:16px; box-shadow:0 1px 3px rgba(0,0,0,.08); }}
  .panel h2 {{ font-size:15px; margin:0 0 10px; }}
  .panel img {{ max-width:100%; height:auto; }}
  table.data {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  table.data th {{ background:#f0f1f3; text-align:left; padding:6px 8px; }}
  table.data td {{ padding:4px 8px; border-bottom:1px solid #f0f1f3; }}
  .num {{ text-align:right; font-variant-numeric:tabular-nums; }}
  .up {{ color:{RED}; }} .down {{ color:{GREEN}; }}
  .mono {{ font-family:Consolas,monospace; font-size:12px; }}
  .foot {{ color:#999; font-size:11px; margin-top:18px; line-height:1.7; }}
  .footnote {{ color:#b03a2e; font-size:12px; background:#fdf2f2; border-radius:6px; padding:8px 12px; margin-top:8px; }}
</style></head><body><div class="wrap">
  <h1>🔄 行业轮动识别报告</h1>
  <div class="meta">区间 {r['start']} 至 {r['eff_end']} · {r['n_industries']} 个申万一级行业 · {r['n_days']} 个交易日 · 生成于 {r['generated_at']} · skill v{SKILL_VERSION} · SHA256 {r['sha256']}</div>

  <div class="banner">
    <div style="font-size:17px;font-weight:bold;">{html_mod.escape(r['headline'])}</div>
    <div class="env">轮动节奏：<b>{html_mod.escape(r['pace_tag'])}</b> · 行业动量：<b>{html_mod.escape(r['momentum']['tag'])}</b> · 市场：<b>{html_mod.escape(r['market_env'])}</b>（中证全指 {bench:+.2f}%）</div>
  </div>

  <div class="cards">{_metric_cards(r)}</div>

  <div class="panel"><h2>行业区间表现排行（红涨绿跌，标注相对全指超额）</h2><img src="data:image/png;base64,{_ranking_fig(r)}" alt="ranking"></div>
  <div class="panel"><h2>行业轮动相位（前段 vs 后段，中位数四分法）</h2><img src="data:image/png;base64,{_quadrant_fig(r)}" alt="quadrant"></div>
  <div class="panel"><h2>相位分布统计</h2>
    <table class="data"><tr><th>相位</th><th>行业数</th><th>平均区间收益</th></tr>{phase_rows}</table>
  </div>
  <div class="panel"><h2>维度冗余检测（相关性热力图）</h2><img src="data:image/png;base64,{_corr_fig(r)}" alt="corr"></div>
  {redundancy}

  <div class="panel"><h2>申万一级行业明细（31 个）</h2>
    <table class="data"><tr><th>行业</th><th>区间收益</th><th>超额</th><th>前段</th><th>后段</th><th>相位</th><th>TTM PE</th><th>PB</th></tr>{ind_rows}</table>
  </div>

  <div class="footnote">数据口径：申万宏源官网行业指数日线（经 akshare，免费），区间收益 = 区间内首个交易日收盘 → 末个交易日收盘。⚠️ 申万官网数据比实时行情晚 2-4 个交易日（本报告数据截至 {r['data_until']}），区间末日超出部分自动截断。基准中证全指为腾讯 gtimg 免费源。行业估值（PE/PB）为申万官网快照。正式引用前建议与 Wind 核对。</div>
  <div class="foot">本报告由 sector-rotation-profiler skill v{SKILL_VERSION} 生成 · 所有数值由 Python 计算（calc_rotation.py）· 阈值：节奏 σ&lt;3pp 普涨普跌 / 3-6pp 结构化 / ≥6pp 快速轮动；动量 |差|≥3pp 判延续/反转；冗余 |ρ|≥0.7</div>
</div></body></html>"""
    return page


def write_report(results: dict, outdir: str) -> str:
    os.makedirs(outdir, exist_ok=True)
    ts = pd.Timestamp.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(outdir, f"sector_rotation_{results['start']}_{results['end']}_{ts}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_html(results))
    return path
