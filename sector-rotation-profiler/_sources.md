# sector-rotation-profiler · 来源与决策记录

> REQ-20260825-行业轮动识别 · Build 日期：2026-08-25

## 需求来源

在完成 market-style-profiler（市场风格识别）后提出："还想做一个行业轮动的判断，你看是单独做还是加到这个 skill 里面"。clarify 确认：**单独新 skill**（需求方方法论"独立优先→共享后建"）+ **申万一级 31 个行业**（机构标准口径，免费源实测优先）。

## Vet 表

| 字段 | 值 |
|------|-----|
| 决策 | 自研（greenfield），独立 skill，不并入 market-style-profiler |
| 决策日期 | 2026-08-25 |
| 决策人 | 需求方（clarify：单独新skill + 申万一级31个） |
| 推荐理由 | 风格（选什么类型）与行业（选哪个行业）概念正交、触发词不同、演进路径不同；共享点仅"缓存纪律/报告模式"这类代码模式，数据源完全不同（gtimg vs swsresearch），不值得强行合并 |
| KPI 目标 | 单命令端到端 ≤60s（首次取数 ~25s）；--selftest 全绿 |

## 候选对比

| 候选 | 来源 | 结论 | 原因 |
|------|------|------|------|
| 并入 market-style-profiler 双模式 | 本会话 | reject | 触发/数据/报告形态都不同；合并使 SKILL.md 导航变重 |
| 腾讯 gtimg 申万代码 | 探针实测 | reject | sh801010/sz801010 全部 MISS，申万不走 gtimg |
| 中证全指一级 10 个行业（csindex） | 本地量化工作台已知 | reject（作为降级备选） | 需求方选申万一级；10 个行业太粗 |
| 东财行业板块 | 本地量化工作台已知 | reject | 本地网络实测东财接口不可达 |
| akshare 申万官网（swsresearch） | 探针实测 | **adopt** | 31 行业全量 0.6s/个，1999 年至今，免费稳定 |

## Adapt 摘要

| 组件 | 说明 |
|------|------|
| SKILL.md | v1.0 · 四维 + 冗余检测 + 阈值附录（标注日期） |
| 入口脚本 | scripts/request_sector_rotation.py（argparse + --selftest + CSV/JSON 底稿） |
| 取数 | scripts/fetch_sw.py（akshare 申万，raw 日期戳 + merged upsert；.SI 后缀处理） |
| 核心计算 | scripts/calc_rotation.py（强度/节奏/动量/四象限/相关矩阵/headline，纯 pandas） |
| 报告 | scripts/report_rotation.py（浅色单文件 HTML，base64 图，口径声明页脚） |
| 参考 | references/sw-industry-codes.md（31 行业代码 + 实测记录 2026-08-25） |

## Prove 证据

| 验证项 | 状态 | 证据 |
|--------|------|------|
| 数据源探针 | ✅ | sw_index_first_info 31 行；index_hist_sw 0.6s/行业；gtimg 申万代码全 MISS |
| --selftest | ✅ | 31 行业；最强非银金融 +4.48%、最弱通信 -21.61%（±0.5pp 锚点）；节奏=快速轮动/剧烈分化；动量=反转；冗余检测触发前段/后段 -0.78 |
| 端到端 | ✅ | 2026-06-01~07-31 生成 HTML 261KB（3 图内嵌）+ 4 CSV/JSON 底稿 |
| 与风格 skill 互证 | ✅ | 行业层"快速轮动/强势反转（电子+21.3%→-28.3%）"与风格层"大盘价值红利占优/动量反转"完全一致 |
| 数据延迟处理 | ✅ | 申万截至 08-21，自动截断 + verify/页脚双重标注 |
| 手动验收 | ✅ | 人工验收通过（2026-08-25） |

## 压测记录

| 摩擦点 | 来源 | 硬化措施 |
|--------|------|----------|
| akshare 旧函数名（sw_index_spot 不存在） | 探针 | 实测 1.18.81 用 sw_index_first_info / index_hist_sw；SKILL.md 记录"升级后先 selftest" |
| 申万数据延迟 2-4 天 | 探针 | eff_end 自动截断 + 报告页脚强制标注数据截至日 + 禁止混源补数 |
| 行业代码 .SI 后缀 | 探针 | fetch_sw.py 统一 split(".")[0] |
| 中证全指基准需跨源 | 设计 | 内置 gtimg 最小取数（与风格 skill 同源同口径），不依赖跨 skill import |

## 阈值决策记录（参数化 = 标日期 + 用前重确认）

| 参数 | 值 | 理由 | 日期 |
|------|-----|------|------|
| SIGMA_BALANCED | 3.0pp | 行业横截面 σ<3pp 视为普涨普跌 | 2026-08-25 |
| SIGMA_ACTIVE | 6.0pp | 本区间 σ=6.47pp 即判快速轮动（与风格 skill 的 8pp 强分化阈值呼应） | 2026-08-25 |
| MOM_SIGNAL | 3.0pp | 与风格 skill 动量阈值一致 | 2026-08-25 |
| CORR_REDUNDANT | 0.7 | 与风格 skill 一致 | 2026-08-25 |

## Factory 合规自评（2026-08-25 补记）

> 与 market-style-profiler 同批构建，**按通用 skill-builder 六步流程，非 skill-factory v1.6 流程**（factory 声明覆盖投行/PE/信贷/保险四域，量化分析类当时判断不匹配）。逐项对照：

| Factory 工序 | 状态 | 说明 |
|---|---|---|
| Step 0/1 需求采集 | ✅ | clarify 确认架构（单独 skill）/行业口径（申万一级）；6 字段实质齐备 |
| Step 2 模板匹配 | ⚠️ | 对应 E 工具/测算类骨架，未加载 skeleton-e-tool.md 目录清单 |
| Step 3 生成 | ⚠️ | 未用 code-agent；write_file 逐个写；文件清单齐全 |
| Step 4 质检 | ⚠️ | ① py_compile+selftest ✅（含文字越界回归断言）③ 人工验收 ✅；② qa-checklist LLM 语义审查未走 |
| Step 5 验收 | ⚠️ | 真实数据跑通+验收 ✅；friction 未回灌 factory 公共索引（仅记本文件） |
| Step 6 装库 | ✅ | 写入 Hermes skills + 交付包 <交付目录>\（未同步投行技能库） |

**本 skill 独有摩擦（已记本文件，未回灌 factory friction-index）**：akshare 旧函数名变更、申万数据延迟 2-4 天、.SI 后缀、图表文字越界回归（ax.texts 检测、tick labels 天然在外不算）——若后续要回灌，前三条跨域通用性较强。
