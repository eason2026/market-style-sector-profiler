---
name: market-style-profiler
description: 市场风格识别。触发:判断某区间市场风格/风格剪刀差/大小盘成长价值红利。纯计算不调LLM。
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux, macos]
metadata:
  hermes:
    tags: [market, style, quant, ashare, analysis]
    related_skills: [wind-mcp-skill]
---

# 市场风格识别（Market Style Profiler）

> 给一个区间（如 2026-06-01 ~ 2026-07-31），量化识别市场处于什么风格：每个维度的最强/最弱指数涨跌幅、剪刀差、定档判定、风格动量延续/反转、维度冗余检测，输出 HTML 看板 + CSV 底稿。**全部数值由 Python 计算，LLM 不碰任何数字。**

## 做什么 / 不做什么

| 做什么 | 不做什么 |
|---|---|
| 五维风格识别：大小盘 / 价值成长 / 红利 / 质量 / 动量(自算) | 不做个股/行业推荐，不预测未来 |
| 维度冗余检测（日剪刀差序列 Pearson 相关，\|ρ\|≥0.7 判冗余） | 不用 Wind 等付费源（本 skill 免费自包含） |
| 区间走势（归一化100）+ 风格动量延续/反转判定 | 不碰财务数据/成分股加权（那是本地量化工作台的活） |
| HTML 单文件看板 + 5 份 CSV/JSON 底稿 | 不编造任何数字，取数失败就如实报错 |

**核心铁律**：
1. 所有数值只来自 `scripts/calc_style.py` 的 stdout verify 表和输出文件，**禁止口算/心算任何涨跌幅或剪刀差**。
2. 判定阈值是模块常量（`SPREAD_BALANCED=3.0`、`SPREAD_STRONG=8.0`、`MOM_SIGNAL=3.0`、`CORR_REDUNDANT=0.7`），如要改在 `calc_style.py` 顶部改，改后必须重跑 `--selftest`。
3. 报告页脚必须保留数据口径声明（含指数代码实测日期），正式引用前建议与行情终端核对。
4. 缓存纪律：raw 文件日期戳永不覆盖，merged 只按日期合并新增，禁止删除/覆盖历史数据文件。

## 触发条件

用户说"判断这个区间市场风格""0601-0731 是什么风格""风格剪刀差""大小盘还是价值""风格延续还是反转"等，且给出（或可推断）一个日期区间。

## 执行步骤

1. 确认区间起止日期（`--start` / `--end`，格式 YYYY-MM-DD；只给月份如"0601-0731"→ 补年份，默认今年或让用户确认）。
2. 运行一条命令（见下）。首次运行会联网取 9 个指数日线（腾讯 gtimg 免费源），之后走 merged 缓存秒开。
3. 读 stdout 的 `[verify]` 核对表，确认取数日期/价格/收益合理。
4. 向用户交付：HTML 报告路径（可 open_preview 展示）+ 数据底稿路径 + 一句话结论（**直接引用 headline，不得自己重算**）。

## 标准命令

```bash
# 完整跑：区间 + 输出目录
python <SKILL_DIR>/scripts/request_market_style.py --start 2026-06-01 --end 2026-07-31 --outdir <输出目录>

# 自检（拉锚点区间并断言 6 个锚点指数收益 ±0.15pp + 冗余检测触发）
python <SKILL_DIR>/scripts/request_market_style.py --selftest

# 忽略缓存强制重拉（网络取数，9 个指数约 10-20s）
python <SKILL_DIR>/scripts/request_market_style.py --start ... --end ... --skip-cache
```

SKILL_DIR = `<HERMES_SKILLS_DIR>/market-style-profiler`

## 输出

| 文件 | 内容 |
|---|---|
| `market_style_<start>_<end>_<ts>.html` | 看板：结论横幅 → 5 维度卡片 → 走势图 → 动量图 → 冗余热力图 → 明细表 → 口径声明 |
| `data/01_index_detail.csv` | 9 个指数区间首末收盘 + 收益（utf-8-sig，Excel 直接开） |
| `data/02_dimension_spreads.csv` | 各维度强/弱收益 + 剪刀差 + 判定 |
| `data/03_dimension_corr.csv` | 维度冗余相关矩阵 |
| `data/04_momentum.csv` | 动量池前段/后段收益 + 判定 |
| `data/05_summary.json` | 机器可读摘要（headline/dims/momentum/redundant） |

## 错误处理

| 错误 | Agent 行为 |
|---|---|
| `no rows for <code>` / 网络超时 | 如实报告该指数取数失败，附错误原文；不降级不编造。重试一次；仍失败则报"免费源当前不可用" |
| `区间内仅 N 个交易日(<10)` | 告知用户区间太短，风格判定无统计意义，建议 ≥20 个交易日 |
| 非交易日起止（如周末） | 脚本自动取区间内首个/末个交易日，verify 表会显示实际首末日 |
| matplotlib 中文字体缺失（非 Windows） | 报告可能豆腐块；脚本已含 SimHei/Arial Unicode MS 回退 |

## Pitfalls

- **gtimg 列序**：`[date, open, close, high, low, volume]`，close 是第 2 列不是第 3 列（同款坑）。
- **别把"维度不重复"当拍脑袋**：截图式三维里红利≈价值（本区间 ρ=0.95）。必须看冗余热力图，|ρ|≥0.7 的维度解读时合并。
- **动量维度是区间内时间结构**（前段 vs 后段），不参与横截面冗余矩阵——这是设计，不是漏算。
- **国证2000 免费口径与行情终端有差异**（2026-08-25 实测差约 2.8pp），报告页脚已标注；正式引用前核对一次。
- 深证质量/申万绩优等深交所指数在 gtimg 用 `sz` 前缀；中证指数若 `sh` 前缀取不到（如 sh932000），换对应国证代码（sz399303）或直接接受缺失，不猜代码。

## 依赖

- Python 3.10+，`pandas` `numpy` `matplotlib` `requests`（Python 3.10+ 环境已验证）
- 网络：`web.ifzq.gtimg.cn` 直连（2026-08-25 实测可用）
- 无 API key、无积分、无外部付费源

## 阈值参数（附录，标注日期，用前重确认）

| 参数 | 值 | 语义 | 标注 |
|---|---|---|---|
| SPREAD_BALANCED | 3.0pp | \|剪刀差\|<3 判均衡 | 2026-08-25 定 |
| SPREAD_STRONG | 8.0pp | ≥8 判强占优/剧烈分化 | 2026-08-25 定 |
| MOM_SIGNAL | 3.0pp | 前段Top2-后段 vs Bottom2-后段 \|差\|≥3 判延续/反转 | 2026-08-25 定 |
| CORR_REDUNDANT | 0.7 | 维度相关 \|ρ\|≥0.7 判冗余 | 2026-08-25 定 |
| 指数代码表 | 见 `references/index-codes.md` | 9 指数实测可用 | 2026-08-25 实测 |
