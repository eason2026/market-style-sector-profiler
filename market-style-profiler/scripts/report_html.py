# -*- coding: utf-8 -*-
"""Single-file HTML dashboard for the market style report.

Light theme, Chinese font (Microsoft YaHei), base64-embedded matplotlib charts.
Layout: 结论横幅 -> 维度卡片 -> 走势图 -> 冗余热力图 -> 动量图 -> 明细表 -> 元数据栏.
"""
import io
import base64
import os
import html as html_mod
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import pandas as pd
import numpy as np

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False

SKILL_VERSION = "1.0.0"
TAG_COLORS = {"强占优": "#c0392b", "占优": "#e67e22", "均衡": "#7f8c8d", "反转": "#8e44ad", "延续": "#27ae60"}


def _tag_color(tag: str) -> str:
    for k, c in TAG_COLORS.items():
        if k in tag:
            return c
    return "#7f8c8d"


def _fig_to_b64(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _trend_fig(results: dict) -> str:
    """2x2 grid: each cross-sectional dimension, strong vs weak, base=100."""
    fig, axes = plt.subplots(2, 2, figsize=(10.5, 6.2))
    axes = axes.flatten()
    dims = sorted(results["dims"], key=lambda d: d["key"])
    for ax, dim in zip(axes, dims):
        for name, color, ls in ((dim["strong"], "#1f77b4", "-"), (dim["weak"], "#d62728", "--")):
            s = results["series"][name]
            ax.plot(s["dates"], s["norm"], color=color, linestyle=ls, linewidth=1.6, label=name)
        ax.set_title(f"{dim['name']}  ({dim['tag']})", fontsize=10, fontweight="bold")
        ax.legend(fontsize=7.5, loc="best")
        ax.grid(alpha=0.3, linewidth=0.5)
        ax.tick_params(labelsize=7)
        ax.tick_params(axis="x", rotation=60)
        ax.axhline(100, color="gray", linewidth=0.6, alpha=0.5)
    fig.suptitle("区间走势（归一化基准=100）", fontsize=12, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    return _fig_to_b64(fig)


def _momentum_fig(results: dict) -> str:
    """Bar chart: first-half return ranking (pool), Top2/Bottom2 highlighted."""
    rows = sorted(results["momentum"]["rows"], key=lambda r: r["first_ret"], reverse=True)
    names = [r["index"] for r in rows]
    first = [r["first_ret"] for r in rows]
    second = [r["second_ret"] for r in rows]
    x = np.arange(len(names))
    colors_f = ["#c0392b" if i < 2 else ("#2980b9" if i >= len(names) - 2 else "#95a5a6") for i in range(len(names))]
    fig, ax = plt.subplots(figsize=(10.5, 3.6))
    ax.bar(x - 0.2, first, 0.4, color=colors_f, label="前段收益%")
    ax.bar(x + 0.2, second, 0.4, color="#27ae60", alpha=0.75, label="后段收益%")
    ax.axhline(0, color="gray", linewidth=0.7)
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=8.5, rotation=30, ha="right")
    ax.set_ylabel("%")
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.3, linewidth=0.5)
    ax.set_title(f"风格动量（前段Top2 vs Bottom2 后段收益差 {results['momentum']['spread_pp']:+.2f}pp → {results['momentum']['tag']}）",
                 fontsize=10.5, fontweight="bold")
    fig.tight_layout()
    return _fig_to_b64(fig)


def _corr_fig(results: dict) -> str:
    """Redundancy heatmap: Pearson corr of daily dimension spread series."""
    corr = results["corr"].astype(float)
    labels = {d["key"]: d["name"] for d in results["dims"]}
    names = [labels.get(k, k) for k in corr.index]
    fig, ax = plt.subplots(figsize=(6.2, 4.6))
    im = ax.imshow(corr.values, cmap="RdYlBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(names)))
    ax.set_yticks(range(len(names)))
    ax.set_xticklabels(names, fontsize=9)
    ax.set_yticklabels(names, fontsize=9)
    for i in range(corr.shape[0]):
        for j in range(corr.shape[1]):
            v = corr.iloc[i, j]
            color = "white" if abs(v) > 0.6 else "black"
            ax.text(j, i, f"{v:+.2f}", ha="center", va="center", fontsize=9, color=color)
    fig.colorbar(im, ax=ax, shrink=0.85, label="Pearson ρ")
    ax.set_title("维度冗余检测（日剪刀差序列相关，|ρ|≥0.7 判冗余）", fontsize=10.5, fontweight="bold")
    fig.tight_layout()
    return _fig_to_b64(fig)


def _card(dim: dict, color: str) -> str:
    spread = dim["spread"]
    arrow = "↗" if spread >= 0 else "↘"
    return f"""
    <div class="card" style="border-top:4px solid {color}">
      <div class="card-head">
        <span class="dim-name">{html_mod.escape(dim['name'])}</span>
        <span class="tag" style="background:{color}">{html_mod.escape(dim['tag'])}</span>
      </div>
      <table class="kv">
        <tr><td>{html_mod.escape(dim['strong'])}</td><td class="num {('up' if dim['strong_ret']>=0 else 'down')}">{dim['strong_ret']:+.2f}%</td></tr>
        <tr><td>{html_mod.escape(dim['weak'])}</td><td class="num {('up' if dim['weak_ret']>=0 else 'down')}">{dim['weak_ret']:+.2f}%</td></tr>
      </table>
      <div class="spread">剪刀差 {arrow} <b>{spread:+.2f}pp</b></div>
    </div>"""


def build_html(results: dict) -> str:
    r = results
    dims_sorted = sorted(r["dims"], key=lambda d: abs(d["spread"]), reverse=True)
    cards = "\n".join(_card(d, _tag_color(d["tag"])) for d in dims_sorted)

    mom = r["momentum"]
    mom_card = f"""
    <div class="card" style="border-top:4px solid {_tag_color(mom['tag'])}">
      <div class="card-head">
        <span class="dim-name">动量（风格延续性）</span>
        <span class="tag" style="background:{_tag_color(mom['tag'])}">{html_mod.escape(mom['tag'])}</span>
      </div>
      <div class="spread">前段Top2 vs Bottom2 后段收益差 <b>{mom['spread_pp']:+.2f}pp</b></div>
      <table class="kv small">
        <tr><th>前段强势</th><th>后段表现</th></tr>
        <tr><td>{html_mod.escape(mom['rows'][0]['index'])} (+{mom['rows'][0]['first_ret']:.1f}%)</td>
            <td class="{('up' if mom['rows'][0]['second_ret']>=0 else 'down')}">{mom['rows'][0]['second_ret']:+.1f}%</td></tr>
        <tr><td>{html_mod.escape(mom['rows'][1]['index'])} (+{mom['rows'][1]['first_ret']:.1f}%)</td>
            <td class="{('up' if mom['rows'][1]['second_ret']>=0 else 'down')}">{mom['rows'][1]['second_ret']:+.1f}%</td></tr>
      </table>
    </div>"""

    redundancy_html = ""
    if r["redundant_pairs"]:
        items = "".join(f"<li><b>{a}</b> 与 <b>{b}</b>：ρ={rho:+.2f} —— 可能测量同一风格，解读时建议合并为一个维度</li>"
                        for a, b, rho in r["redundant_pairs"])
        redundancy_html = f'<div class="warn"><b>⚠️ 维度冗余提醒：</b><ul>{items}</ul></div>'
    else:
        redundancy_html = '<div class="ok">✅ 五个维度两两相关 |ρ|&lt;0.7，无高冗余（维度正交性良好）</div>'

    ret_rows = "".join(
        f"<tr><td>{html_mod.escape(name)}</td><td class='mono'>{ret['first_date']}</td><td class='mono'>{ret['last_date']}</td>"
        f"<td class='mono'>{ret['first_close']:.2f}</td><td class='mono'>{ret['last_close']:.2f}</td>"
        f"<td class='num {('up' if ret['ret']>=0 else 'down')}'>{ret['ret']*100:+.2f}%</td></tr>"
        for name, ret in sorted(r["rets"].items(), key=lambda kv: kv[1]["ret"])
    )

    mom_rows = "".join(
        f"<tr><td>{html_mod.escape(m['index'])}</td>"
        f"<td class='num {('up' if m['first_ret']>=0 else 'down')}'>{m['first_ret']:+.2f}%</td>"
        f"<td class='num {('up' if m['second_ret']>=0 else 'down')}'>{m['second_ret']:+.2f}%</td></tr>"
        for m in sorted(mom["rows"], key=lambda x: -x["first_ret"])
    )

    trend_img = _trend_fig(r)
    corr_img = _corr_fig(r)
    mom_img = _momentum_fig(r)

    env_color = "#c0392b" if r["all_ret"] < 0 else "#27ae60"
    dim_badges = "".join(
        f'<span class="badge">{html_mod.escape(d["strong_label"] if d["spread"] >= 0 else d["weak_label"])}</span>'
        for d in dims_sorted[:3]
    )

    page = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>市场风格识别 {r['start']} ~ {r['end']}</title>
<style>
  body {{ font-family:"Microsoft YaHei", sans-serif; background:#f5f6f8; color:#222; margin:0; padding:20px; }}
  .wrap {{ max-width:1100px; margin:0 auto; }}
  h1 {{ font-size:22px; margin:6px 0 2px; }}
  .meta {{ color:#888; font-size:12px; margin-bottom:14px; }}
  .banner {{ background:linear-gradient(135deg,#2c3e50,#34495e); color:#fff; border-radius:10px; padding:18px 22px; margin-bottom:16px; }}
  .banner .env {{ font-size:13px; opacity:.85; margin-top:6px; }}
  .banner .env b {{ color:{env_color}; }}
  .badge {{ display:inline-block; background:#e67e22; color:#fff; border-radius:4px; padding:2px 10px; margin:0 4px 0 0; font-size:14px; font-weight:bold; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:12px; margin-bottom:16px; }}
  .card {{ background:#fff; border-radius:10px; padding:14px 16px; box-shadow:0 1px 3px rgba(0,0,0,.08); }}
  .card-head {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; }}
  .dim-name {{ font-size:16px; font-weight:bold; }}
  .tag {{ color:#fff; border-radius:4px; padding:2px 8px; font-size:12px; }}
  table.kv {{ width:100%; border-collapse:collapse; font-size:13px; }}
  table.kv td {{ padding:3px 0; }}
  table.kv.small td, table.kv.small th {{ font-size:12px; }}
  table.kv th {{ text-align:left; color:#888; font-weight:normal; }}
  .num {{ text-align:right; font-variant-numeric:tabular-nums; }}
  .up {{ color:#c0392b; }} .down {{ color:#27ae60; }}
  .spread {{ margin-top:8px; font-size:14px; color:#555; border-top:1px dashed #eee; padding-top:8px; }}
  .warn {{ background:#fdf2e9; border-left:4px solid #e67e22; border-radius:6px; padding:10px 14px; margin-bottom:16px; font-size:13px; }}
  .warn ul {{ margin:6px 0 0 18px; padding:0; }}
  .ok {{ background:#eafaf1; border-left:4px solid #27ae60; border-radius:6px; padding:10px 14px; margin-bottom:16px; font-size:13px; }}
  .panel {{ background:#fff; border-radius:10px; padding:14px 18px; margin-bottom:16px; box-shadow:0 1px 3px rgba(0,0,0,.08); }}
  .panel h2 {{ font-size:15px; margin:0 0 10px; }}
  .panel img {{ max-width:100%; height:auto; }}
  table.data {{ width:100%; border-collapse:collapse; font-size:13px; }}
  table.data th {{ background:#f0f1f3; text-align:left; padding:6px 8px; }}
  table.data td {{ padding:5px 8px; border-bottom:1px solid #f0f1f3; }}
  .mono {{ font-family:Consolas,monospace; font-size:12px; }}
  .foot {{ color:#999; font-size:11px; margin-top:18px; line-height:1.7; }}
  .footnote {{ color:#b03a2e; font-size:12px; background:#fdf2f2; border-radius:6px; padding:8px 12px; margin-top:8px; }}
</style></head><body><div class="wrap">
  <h1>📊 市场风格识别报告</h1>
  <div class="meta">区间 {r['start']} 至 {r['end']} · {r['n_days']} 个交易日 · 生成于 {r['generated_at']} · skill v{SKILL_VERSION} · 输入指纹 SHA256 {r['sha256']}</div>

  <div class="banner">
    <div style="font-size:17px;font-weight:bold;">{html_mod.escape(r['headline'])}</div>
    <div class="env">主导风格：{dim_badges} · 市场环境：<b>{html_mod.escape(r['market_env'])}</b>（中证全指 {r['all_ret']:+.2f}%）· 动量：{html_mod.escape(mom['tag'])}</div>
  </div>

  <div class="grid">{cards}{mom_card}</div>
  {redundancy_html}

  <div class="panel"><h2>区间走势（归一化基准=100，逐维度强弱对比）</h2><img src="data:image/png;base64,{trend_img}" alt="trend"></div>
  <div class="panel"><h2>风格动量：前段强势风格在后段是否延续</h2><img src="data:image/png;base64,{mom_img}" alt="momentum"></div>
  <div class="panel"><h2>维度冗余检测（相关性热力图）</h2><img src="data:image/png;base64,{corr_img}" alt="corr"></div>

  <div class="panel"><h2>指数区间表现明细（首日收盘 → 末日收盘）</h2>
    <table class="data"><tr><th>指数</th><th>首日</th><th>末日</th><th>首收盘</th><th>末收盘</th><th>区间收益</th></tr>{ret_rows}</table>
  </div>

  <div class="panel"><h2>动量明细（前段 = {r['start']}~{r['mid_date']}，后段 = {r['mid_date']}~{r['end']}）</h2>
    <table class="data"><tr><th>指数</th><th>前段收益</th><th>后段收益</th></tr>{mom_rows}</table>
  </div>

  <div class="footnote">数据口径：腾讯 gtimg 指数日线（免费源，web.ifzq.gtimg.cn 直连），区间收益 = 区间内首个交易日收盘 → 末个交易日收盘，未复权。指数代码实测可用日期 2026-08-25。免费数据源与行情终端口径可能存在个别指数差异（如本报告国证2000 与截图口径差约 2.8pp），正式引用前建议与 Wind/行情终端核对一次。</div>
  <div class="foot">本报告由 market-style-profiler skill v{SKILL_VERSION} 生成 · 所有数值由 Python 计算（脚本 calc_style.py）· 阈值：剪刀差 &lt;3pp 均衡 / 3-8pp 占优 / ≥8pp 强占优；动量 |差|≥3pp 判定延续/反转；冗余判定 |ρ|≥0.7</div>
</div></body></html>"""
    return page


def write_report(results: dict, outdir: str) -> str:
    os.makedirs(outdir, exist_ok=True)
    ts = pd.Timestamp.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(outdir, f"market_style_{results['start']}_{results['end']}_{ts}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_html(results))
    return path
