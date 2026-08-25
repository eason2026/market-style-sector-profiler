---
name: sector-rotation-profiler
description: 行业轮动识别。触发:判断行业轮动/看哪个行业强/行业强弱排名/轮动节奏。纯计算不调LLM。
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux, macos]
metadata:
  hermes:
    tags: [market, sector, rotation, quant, ashare, analysis]
    related_skills: [market-style-profiler, wind-mcp-skill]
---

# 行业轮动识别（Sector Rotation Profiler）

> 给一个区间（如 2026-06-01 ~ 2026-07-31），量化识别行业轮动：31 个申万一级行业区间强弱排名、轮动节奏（快速轮动/结构化/普涨普跌）、行业动量延续/反转、四相位分类、估值相关检测，输出 HTML 看板 + CSV 底稿。**全部数值由 Python 计算，LLM 不碰任何数字。**

与 `market-style-profiler`（市场风格）互补：风格回答"选什么类型的股票"，行业回答"选哪个行业"。两套独立 skill，数据源各自免费自包含，结论可互相印证。

## 做什么 / 不做什么

| 做什么 | 不做什么 |
|---|---|
| 31 个申万一级行业区间收益排名 + 相对中证全指超额 | 不做个股推荐，不预测行业未来 |
| 轮动节奏判定（σ/极差/剪刀差 → 快速轮动/结构化/普涨普跌） | 不用 Wind 等付费源（akshare 申万官网，免费） |
| 行业动量延续/反转（前段 Top5 vs Bottom5 后段表现） | 不碰资金流/北向/龙虎榜（免费源拿不到或不可靠） |
| 四相位分类（强势延续/强势反转/弱势反弹/弱势延续） | 不编造数字，取数失败如实报错 |
| 估值相关检测（前段/后段/区间收益 vs PE/PB） | 行业估值用申万官网快照，不做时间序列估值 |

**核心铁律**：
1. 所有数值只来自 `scripts/calc_rotation.py` 的 stdout verify 表和输出文件，**禁止口算/心算任何涨跌幅/剪刀差/σ**。
2. 阈值是模块常量（`SIGMA_BALANCED=3.0`、`SIGMA_ACTIVE=6.0`、`MOM_SIGNAL=3.0`、`CORR_REDUNDANT=0.7`），改后必须重跑 `--selftest`；**改图表布局/标签同理**——报告生成带文字越界自检（只查主动标注 ax.texts，刻度标签天然在坐标轴外不算），selftest 断言零越界，防"图示遮挡"回归。
3. **申万官网数据比实时晚 2-4 个交易日**——报告必须标注数据截至日；区间末日超出部分自动截断，不得用其他源补数混口径。
4. 缓存纪律：raw 日期戳永不覆盖，merged 只按日期合并新增。

## 触发条件

用户说"看行业轮动""哪个行业强""行业强弱排名""轮动节奏""行业动量延续还是反转"等，且给出（或可推断）一个日期区间。

## 执行步骤

1. 确认区间起止（`--start` / `--end`，YYYY-MM-DD）。
2. 运行一条命令（见下）。首次运行联网拉 31 个行业日线（akshare 申万官网，~0.6s/个，共约 20s），之后走缓存秒开。
3. 读 `[verify]` 核对表：确认数据截至日、行业数=31、Top/Bottom 行业合理。
4. 交付：HTML 报告路径（可 open_preview 展示）+ 数据底稿 + 一句话结论（**直接引用 headline**）。

## 标准命令

```bash
python <SKILL_DIR>/scripts/request_sector_rotation.py --start 2026-06-01 --end 2026-07-31 --outdir <输出目录>
python <SKILL_DIR>/scripts/request_sector_rotation.py --selftest    # 自检（拉锚点区间断言，联网 ~30s）
python <SKILL_DIR>/scripts/request_sector_rotation.py --start ... --end ... --skip-cache
```

SKILL_DIR = `<HERMES_SKILLS_DIR>/sector-rotation-profiler`

## 输出

| 文件 | 内容 |
|---|---|
| `sector_rotation_<start>_<end>_<ts>.html` | 看板：结论横幅 → 4 指标卡 → 行业排行图 → 四象限图 → 相位统计 → 冗余热力图 → 31 行业明细 → 口径声明 |
| `data/01_industry_detail.csv` | 31 行业：区间收益/超额/前段/后段/相位/PE/PB |
| `data/02_rotation_summary.csv` | 轮动节奏/σ/极差/剪刀差/动量/市场环境/相位分布/headline |
| `data/03_corr.csv` | 冗余相关矩阵（前段/后段/区间/PE/PB） |
| `data/04_summary.json` | 机器可读摘要 |

## 错误处理

| 错误 | Agent 行为 |
|---|---|
| akshare 导入失败 | 报错并提示 `pip install akshare`（Python 环境已装 akshare 1.18.81）；不降级不编造 |
| 个别行业取数失败 | 打印 warn 继续，行业数 <20 时终止并报错 |
| 区间内交易日 <10 | 报"区间过短无法判定轮动"，建议 ≥20 个交易日 |
| 申万数据未覆盖区间末日 | 自动截断到数据截至日，verify 表 + 报告页脚双重标注 |
| swsresearch 网络不可达 | 如实报告（2026-08-25 实测可用）；重试一次 |

## Pitfalls

- **申万数据延迟**：数据截至日 ≠ 今天（2026-08-25 实测截至 08-21）。用户查"最近一周"时要说明截断。
- **不要混数据源**：申万行业指数 ≠ 腾讯/东财行业板块，口径不同，禁止混用补数。
- **行业代码带 .SI 后缀**：`sw_index_first_info` 返回 `801010.SI`，`index_hist_sw` 要 `801010`，fetch_sw.py 已处理，别自己传后缀。
- **"维度不重复"同款教训**：前段 vs 后段收益强负相关（本区间 -0.78）= 动量反转的证据，不是维度故障；PE vs PB 高相关是估值固有冗余，解读估值只取其一。
- **akshare 函数名会随版本变**：本 skill 用 `sw_index_first_info` / `index_hist_sw`（akshare 1.18.81 实测）；升级 akshare 后先跑 selftest，函数没了按报错找新版替代。

## 依赖

- Python 3.10+，`akshare`（1.18.81 实测）+ `pandas` `numpy` `matplotlib` `requests`
- 网络：`swsresearch.com`（申万官网，经 akshare）+ `web.ifzq.gtimg.cn`（中证全指基准）
- 无 API key、无积分

## 阈值参数（附录，标注日期，用前重确认）

| 参数 | 值 | 语义 | 标注 |
|---|---|---|---|
| SIGMA_BALANCED | 3.0pp | 行业收益 σ<3 判普涨普跌 | 2026-08-25 定 |
| SIGMA_ACTIVE | 6.0pp | σ≥6 判快速轮动/剧烈分化 | 2026-08-25 定 |
| MOM_SIGNAL | 3.0pp | 前段Top5-后段 vs Bottom5-后段 \|差\|≥3 判延续/反转 | 2026-08-25 定 |
| CORR_REDUNDANT | 0.7 | \|ρ\|≥0.7 判冗余 | 2026-08-25 定 |
| 行业分类 | 申万一级 31 个 | 代码表见 references/sw-industry-codes.md | 2026-08-25 实测 |
