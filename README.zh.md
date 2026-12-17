# A股市场风格与行业轮动识别

[English](README.md) | **中文**

两个免费、纯计算的开源工具，把"这段时间市场是什么风格 / 资金在行业间怎么轮动"变成一条命令，输出可复现的 HTML 看板 + CSV 底稿。

| 工具 | 回答的问题 | 核心能力 |
|---|---|---|
| [market-style-profiler](market-style-profiler/) | 市场是什么风格？ | 五维风格画像（大小盘 / 价值成长 / 红利 / 质量 / 动量自算）+ 维度冗余检测（\|ρ\|≥0.7 自动标红） |
| [sector-rotation-profiler](sector-rotation-profiler/) | 资金在行业间怎么轮动？ | 31 个申万一级行业强弱排名 + 轮动节奏 + 动量延续/反转 + 四相位分类 |

风格回答"选什么类型的股票"，行业回答"选哪个行业"——两份报告基于独立数据源（腾讯 gtimg / 申万官网），结论可互相印证。

## 快速开始

```bash
# 市场风格（任意区间）
python market-style-profiler/scripts/request_market_style.py --start 2026-06-01 --end 2026-07-31 --outdir ./reports

# 行业轮动（任意区间）
python sector-rotation-profiler/scripts/request_sector_rotation.py --start 2026-06-01 --end 2026-07-31 --outdir ./reports

# 自检（联网拉锚点区间并断言关键值）
python market-style-profiler/scripts/request_market_style.py --selftest
python sector-rotation-profiler/scripts/request_sector_rotation.py --selftest
```

依赖：Python 3.10+（pandas / numpy / matplotlib / requests / akshare），网络可达腾讯 gtimg 与申万官网。零 API key、零积分。

## 效果示例（2026-06-01 ~ 2026-07-31）

> 区间呈【大盘】【红利】风格占优，深度调整（中证全指 -10.12%）；最大剪刀差为大小盘 +10.97pp（沪深300 -5.29% vs 国证2000 -16.26%）；动量维度显示风格剧烈反转。
>
> 行业层：快速轮动/剧烈分化（σ=6.47pp），最强非银金融 +4.48%、最弱通信 -21.61%；电子前段 +21.3% → 后段 -28.3%，防御行业（银行/非银/医药）逆势走强。

完整示例报告（单文件 HTML，浏览器直接打开）：
- `market-style-profiler/samples/sample_report_2026-06-01_2026-07-31.html`
- `sector-rotation-profiler/samples/sample_report_2026-06-01_2026-07-31.html`

## 设计要点

- **纯计算，零 LLM**：所有数值由 Python 计算并打印 verify 核对表，可审计可复现
- **维度不重复是数据说了算**：维度间相关性矩阵硬检测，高冗余对自动标红提示合并（如红利≈价值 ρ=0.95）
- **数据新鲜度透明**：申万官网数据比实时晚 2-4 天，报告强制标注数据截至日，不混源补数
- **缓存纪律**：原始数据日期戳永不覆盖，只按日期合并新增

## 目录结构

```
market-style-profiler/          市场风格识别
  scripts/request_market_style.py   入口（--start/--end/--outdir/--selftest）
  scripts/calc_style.py             核心计算（verify 表）
  scripts/report_html.py            HTML 看板
  scripts/fetch_index.py            腾讯 gtimg 取数 + 缓存
sector-rotation-profiler/       行业轮动识别
  scripts/request_sector_rotation.py 入口
  scripts/calc_rotation.py          核心计算
  scripts/report_rotation.py        HTML 看板
  scripts/fetch_sw.py               akshare 申万取数 + 缓存
```

## 已知口径说明

- 免费数据源与行情终端在个别指数存在差异（如国证2000 实测差约 2.8pp），正式引用前建议与 Wind 等终端核对一次
- 数据源实测日期 2026-08-25；换网络环境后先跑 `--selftest` 验证
- 行业估值（PE/PB）为申万官网当前快照，非区间内估值序列

## License

MIT — 详见各子目录 LICENSE 文件。
