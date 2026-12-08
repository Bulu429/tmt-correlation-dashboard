# TMT 股价相关性与跨行业对冲研究（2023–2026）

基于 Wind 官方复权周频数据（2023-01 至 2026-12，共 200 个有效交易周），覆盖 **1,062 只全量 TMT 标的**（核心科技池 321 只 + 全 A 申万电子/通信/计算机非 ST 741 只）及 **31 个非 TMT 申万一级行业与宽基风格指数**。

## 在线看板入口（GitHub Pages）

- **主力看板（全量 1,062 TMT · Tab 0–8 完整版）**：https://bulu429.github.io/tmt-correlation-dashboard/
- **核心 321 科技池（14 集群版）**：https://bulu429.github.io/tmt-correlation-dashboard/%E6%A0%B8%E5%BF%83321%E6%B1%A0/tmt_correlation_2023_2026.html

## 目录结构

- `全量1062_TMT与跨行业/`：1,062 只全量 TMT + 31 个非 TMT 行业跨市场对冲看板（含核心结论页、8 大阵营↔24 细分两级视图、全 A 去 Beta 对冲、跌 >2% 回调情景检验、动态市值加权对比）、分析脚本、图表与 CSV 结论表
- `核心321池/`：原日频 TMT 看板 321 只科技池（含 2026 日频校验）14 集群看板、分析脚本与 Markdown 报告

> 注：仓库已通过 `.gitignore` 排除原始 Wind 行情底表（`.xlsx` / `wind_*.csv`），仅保留分析脚本、图表、结论报告与聚合 CSV 明细。
