# A-share Market Style & Sector Rotation Profilers

**English** | [中文](README.zh.md)

Two free, pure-computation open-source tools that turn "what style is the market in right now / how is money rotating across sectors" into a single command — producing a reproducible HTML dashboard + CSV backing data.

| Tool | Question it answers | Core capability |
|---|---|---|
| [market-style-profiler](market-style-profiler/) | What is the market style? | Five-dimension style profile (large/small cap, value/growth, dividend, quality, momentum — all computed in-house) + redundancy check (\|ρ\|≥0.7 flagged) |
| [sector-rotation-profiler](sector-rotation-profiler/) | How is money rotating across sectors? | 31 SW level-1 sector strength ranking + rotation pace + momentum continuation/reversal + four-phase classification |

Style answers "what kind of stocks to pick", sectors answer "which sector to pick" — the two reports come from independent data sources (Tencent gtimg / SW official site), so they can cross-check each other.

## Quick start

```bash
# market style (any window)
python market-style-profiler/scripts/request_market_style.py --start 2026-06-01 --end 2026-07-31 --outdir ./reports

# sector rotation (any window)
python sector-rotation-profiler/scripts/request_sector_rotation.py --start 2026-06-01 --end 2026-07-31 --outdir ./reports

# self-test (pulls an anchor window from the network and asserts key values)
python market-style-profiler/scripts/request_market_style.py --selftest
python sector-rotation-profiler/scripts/request_sector_rotation.py --selftest
```

Requirements: Python 3.10+ (pandas / numpy / matplotlib / requests / akshare); network access to Tencent gtimg and the SW official site. No API key, no credits.

## Sample output (2026-06-01 ~ 2026-07-31)

> The window was dominated by **large-cap + dividend** style with a deep correction (CSI All Share −10.12%); the largest scissors spread was large-vs-small cap +10.97pp (CSI 300 −5.29% vs CNI 2000 −16.26%); the momentum dimension shows a violent style reversal.
>
> Sector level: fast rotation / sharp divergence (σ = 6.47pp), strongest non-bank financials +4.48%, weakest telecom −21.61%; electronics +21.3% early → −28.3% late, defensive sectors (banks / non-bank financials / pharma) strengthened against the trend.

Full sample reports (single-file HTML, open directly in a browser):
- `market-style-profiler/samples/sample_report_2026-06-01_2026-07-31.html`
- `sector-rotation-profiler/samples/sample_report_2026-06-01_2026-07-31.html`

## Design notes

- **Pure computation, zero LLM**: every number is computed by Python and printed with a verify check table — auditable and reproducible
- **Non-redundancy is decided by the data**: a hard correlation check across dimensions; high-redundancy pairs are flagged for merging (e.g. dividend ≈ value, ρ = 0.95)
- **Transparent data freshness**: SW official data lags real time by 2–4 days; reports force a data-as-of date and never mix sources to fill gaps
- **Cache discipline**: raw snapshots are date-stamped and never overwritten; new dates are merged in

## Directory layout

```
market-style-profiler/          market style profiler
  scripts/request_market_style.py   entry (--start/--end/--outdir/--selftest)
  scripts/calc_style.py             core computation (verify table)
  scripts/report_html.py            HTML dashboard
  scripts/fetch_index.py            Tencent gtimg fetch + cache
sector-rotation-profiler/       sector rotation profiler
  scripts/request_sector_rotation.py entry
  scripts/calc_rotation.py          core computation
  scripts/report_rotation.py        HTML dashboard
  scripts/fetch_sw.py               akshare SW fetch + cache
```

## Notes on definitions

- Free data sources differ from market terminals on some indices (e.g. CNI 2000 measured ~2.8pp apart); verify against a terminal such as Wind before formal citation
- Data sources measured on 2026-08-25; after changing network environment run `--selftest` first
- Sector valuation (PE/PB) is the current SW snapshot, not a within-window valuation series

## License

MIT — see each subdirectory's LICENSE file.
