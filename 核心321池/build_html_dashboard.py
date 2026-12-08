"""Build interactive offline HTML dashboard for TMT 2023-2026 Correlation Analysis."""
import json
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
HTML_OUT = BASE_DIR / "tmt_correlation_2023_2026.html"

CLUSTER_NAMES = {
    "C1":  "AI应用·软件与SaaS",
    "C2":  "PCB上游·覆铜板/玻纤/铜箔",
    "C3":  "国产半导体·设备与材料",
    "C4":  "国产半导体·制造/封测/功率",
    "C5":  "国产算力·服务器/交换机/芯片",
    "C6":  "港股科技·互联网与AI云",
    "C7":  "海外算力·光通信/光模块",
    "C8":  "信创生态·操作系统/安防/端侧",
    "C9":  "AI电力·电网设备与燃机",
    "C10": "存储芯片·模组与设计",
    "C11": "海外算力·PCB板厂与钻针",
    "C12": "被动元件·MLCC/面板/材料",
    "C13": "模拟芯片与精密光学",
    "C14": "数据中心·电源/液冷/连接器",
}

CLUSTER_CAMP = {
    "C1": "AI应用/软件", "C6": "AI应用/软件", "C8": "AI应用/软件",
    "C2": "海外算力硬科技", "C7": "海外算力硬科技", "C11": "海外算力硬科技", "C12": "海外算力硬科技", "C14": "海外算力硬科技",
    "C3": "国产半导体/算力", "C4": "国产半导体/算力", "C5": "国产半导体/算力", "C10": "国产半导体/算力", "C13": "国产半导体/算力",
    "C9": "独立分支(AI电力)",
}


def apply_clean_names(data):
    for cl in data["clusters"]:
        cid = cl["id"]
        cl["name"] = CLUSTER_NAMES.get(cid, cl["name"])
        cl["camp"] = CLUSTER_CAMP.get(cid, cl["dom_l1"])
    data["cluster_matrix"]["names"] = [CLUSTER_NAMES.get(cid, cid) for cid in data["cluster_matrix"]["ids"]]
    for p in data["neg_cluster_pairs"]:
        p["c1_name"] = CLUSTER_NAMES.get(p["c1"], p["c1_name"])
        p["c2_name"] = CLUSTER_NAMES.get(p["c2"], p["c2_name"])
    for p in data["pos_cluster_pairs"]:
        p["c1_name"] = CLUSTER_NAMES.get(p["c1"], p["c1_name"])
        p["c2_name"] = CLUSTER_NAMES.get(p["c2"], p["c2_name"])
    for s in data["stock_index"]:
        if s["cl"] in CLUSTER_NAMES:
            s["cl_name"] = CLUSTER_NAMES[s["cl"]]

    # Sync updated names into CSV exports
    df_sc = pd.read_csv(EXPORT_DIR / "stock_clusters.csv", encoding="utf-8-sig")
    df_sc["所属强相关组名"] = df_sc["所属强相关组ID"].map(CLUSTER_NAMES).fillna(df_sc["所属强相关组名"])
    df_sc.to_csv(EXPORT_DIR / "stock_clusters.csv", index=False, encoding="utf-8-sig")

    df_cs = pd.read_csv(EXPORT_DIR / "cluster_summary.csv", encoding="utf-8-sig")
    df_cs["组名"] = df_cs["组ID"].map(CLUSTER_NAMES).fillna(df_cs["组名"])
    df_cs.insert(2, "所属阵营", df_cs["组ID"].map(CLUSTER_CAMP))
    df_cs.to_csv(EXPORT_DIR / "cluster_summary.csv", index=False, encoding="utf-8-sig")

    (DATA_DIR / "analysis_results.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>TMT 科技池 2023–2026 股价相关性分析看板</title>
<style>
  :root {
    --bg: #f5f7fb;
    --card: #ffffff;
    --border: #e2e8f0;
    --text: #0f172a;
    --muted: #64748b;
    --primary: #1e40af;
    --primary-soft: #eff6ff;
    --pos: #dc2626;
    --pos-soft: #fef2f2;
    --neg: #0f766e;
    --neg-soft: #f0fdfa;
    --amber: #b45309;
    --amber-soft: #fffbeb;
    --shadow: 0 1px 3px rgba(15,23,42,.06), 0 1px 2px rgba(15,23,42,.04);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif;
    background: var(--bg); color: var(--text); font-size: 13.5px; line-height: 1.5;
  }
  .wrap { max-width: 1460px; margin: 0 auto; padding: 20px 24px 48px; }
  header {
    background: linear-gradient(135deg, #0f172a 0%, #1e3a5f 100%);
    color: #fff; border-radius: 14px; padding: 22px 28px; margin-bottom: 18px;
    box-shadow: 0 6px 20px rgba(15,23,42,.15);
  }
  header h1 { margin: 0 0 6px; font-size: 22px; font-weight: 700; letter-spacing: .3px; }
  header .sub { color: #cbd5e1; font-size: 12.5px; display: flex; flex-wrap: wrap; gap: 16px; }
  .kpi-grid {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr)); gap: 12px; margin-bottom: 18px;
  }
  .kpi {
    background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px;
    box-shadow: var(--shadow);
  }
  .kpi .lbl { font-size: 11.5px; color: var(--muted); margin-bottom: 4px; }
  .kpi .val { font-size: 21px; font-weight: 700; color: var(--text); }
  .kpi .hint { font-size: 11px; color: var(--muted); margin-top: 3px; }
  .tabs {
    display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; border-bottom: 2px solid var(--border); padding-bottom: 10px;
  }
  .tab-btn {
    border: 1px solid var(--border); background: var(--card); color: var(--text);
    padding: 8px 16px; border-radius: 8px; cursor: pointer; font-weight: 600; font-size: 13px;
    transition: all .15s;
  }
  .tab-btn:hover { border-color: var(--primary); color: var(--primary); }
  .tab-btn.active { background: var(--primary); color: #fff; border-color: var(--primary); }
  .panel { display: none; }
  .panel.active { display: block; }
  .card {
    background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 18px 20px;
    margin-bottom: 16px; box-shadow: var(--shadow);
  }
  .card h2 { margin: 0 0 8px; font-size: 16px; font-weight: 700; }
  .card .desc { color: var(--muted); font-size: 12.5px; margin: 0 0 14px; }
  .filter-bar { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 14px; }
  .pill {
    border: 1px solid var(--border); background: #fff; color: var(--text);
    padding: 5px 12px; border-radius: 999px; cursor: pointer; font-size: 12px; font-weight: 500;
  }
  .pill.active { background: #0f172a; color: #fff; border-color: #0f172a; }
  .cluster-grid {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px;
  }
  .cl-card {
    border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; background: #fff;
    cursor: pointer; transition: all .15s; position: relative;
  }
  .cl-card:hover { border-color: var(--primary); transform: translateY(-1px); box-shadow: 0 4px 12px rgba(30,64,175,.08); }
  .cl-card.selected { border-color: var(--primary); box-shadow: 0 0 0 2px rgba(30,64,175,.18); }
  .cl-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; margin-bottom: 8px; }
  .cl-id {
    display: inline-block; font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 5px;
    background: var(--primary-soft); color: var(--primary); margin-right: 6px;
  }
  .cl-title { font-weight: 700; font-size: 14px; }
  .camp-badge {
    font-size: 10.5px; padding: 2px 8px; border-radius: 999px; white-space: nowrap; font-weight: 600;
  }
  .camp-oversea { background: #fff7ed; color: #c2410c; }
  .camp-domestic { background: #eff6ff; color: #1d4ed8; }
  .camp-aiapp { background: #faf5ff; color: #7e22ce; }
  .camp-other { background: #f0fdf4; color: #15803d; }
  .cl-metrics { display: flex; gap: 14px; font-size: 12px; margin-bottom: 8px; color: var(--muted); }
  .cl-metrics b { color: var(--text); }
  .cl-reps { font-size: 12px; color: #334155; }
  .cl-reps span { display: inline-block; background: #f1f5f9; padding: 1px 6px; border-radius: 4px; margin: 2px 4px 2px 0; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }
  th { background: #f8fafc; font-weight: 600; color: #334155; position: sticky; top: 0; z-index: 1; }
  tr:hover td { background: #f8fafc; }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
  .pos-val { color: var(--pos); font-weight: 600; }
  .neg-val { color: var(--neg); font-weight: 700; }
  .badge-stab {
    display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 11px; font-weight: 600;
  }
  .stab-4 { background: #ccfbf1; color: #0f766e; }
  .stab-3 { background: #e0f2fe; color: #0369a1; }
  .stab-low { background: #f1f5f9; color: #64748b; }
  .scroll-box { max-height: 520px; overflow: auto; border: 1px solid var(--border); border-radius: 8px; }
  .hm-wrap { overflow: auto; border: 1px solid var(--border); border-radius: 8px; }
  .hm-table { border-collapse: collapse; font-size: 11.5px; }
  .hm-table th, .hm-table td { border: 1px solid #e2e8f0; padding: 5px 6px; text-align: center; min-width: 52px; }
  .hm-table th.row-hdr { text-align: left; white-space: nowrap; background: #f8fafc; position: sticky; left: 0; z-index: 2; min-width: 170px; }
  .hm-table th.col-hdr { background: #f8fafc; font-size: 11px; max-width: 72px; word-break: break-all; }
  .search-box {
    display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 14px;
  }
  input[type="text"] {
    padding: 8px 12px; border: 1px solid #cbd5e1; border-radius: 8px; font-size: 13.5px; min-width: 280px;
  }
  input[type="text"]:focus { outline: none; border-color: var(--primary); box-shadow: 0 0 0 2px rgba(30,64,175,.15); }
  .two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  @media (max-width: 960px) { .two-col { grid-template-columns: 1fr; } }
  .quick-tags { display: flex; gap: 6px; flex-wrap: wrap; }
  .qtag {
    background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 6px; padding: 3px 9px;
    font-size: 12px; cursor: pointer;
  }
  .qtag:hover { background: var(--primary-soft); border-color: var(--primary); color: var(--primary); }
  .callout {
    background: #f8fafc; border-left: 4px solid var(--primary); padding: 10px 14px; border-radius: 6px;
    font-size: 12.5px; color: #334155; margin-bottom: 14px;
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>TMT 科技池（2023–2026）股价相关性与聚类分组看板</h1>
    <div class="sub">
      <span>数据源：Wind 官方复权行情（2023-01 至 2026-12 周频为主 + 2026 日频校验）</span>
      <span>样本池：321 只科技池个股（283 核心聚类 + 31 次新归属 + 7 样本不足）</span>
      <span id="gen-time"></span>
    </div>
  </header>

  <div class="kpi-grid" id="kpi-grid"></div>

  <div class="tabs">
    <button class="tab-btn active" data-tab="tab-clusters">1. 强相关集群（14个团伙）</button>
    <button class="tab-btn" data-tab="tab-seesaw">2. 负相关跷跷板组（残差对立）</button>
    <button class="tab-btn" data-tab="tab-heatmap">3. 集群 / 子行业相关性热力图</button>
    <button class="tab-btn" data-tab="tab-lookup">4. 个股相关性查询器（321只）</button>
  </div>

  <!-- TAB 1: STRONG CLUSTERS -->
  <section id="tab-clusters" class="panel active">
    <div class="card">
      <h2>强相关同涨同跌集群（纯股价相关性层次聚类，未使用行业标签）</h2>
      <p class="desc">基于 283 只核心标的（≥100有效周）的剔除科技池 Beta 残差相关性做 Ward 层次聚类（K=14），31 只次新股（20–99周）按最高残差相关度归入对应集群。点击任意集群卡片展开全部成员明细。</p>
      <div class="filter-bar" id="camp-filters"></div>
      <div class="cluster-grid" id="cluster-grid"></div>
    </div>
    <div class="card" id="cluster-detail-card" style="display:none;">
      <h2 id="cl-detail-title"></h2>
      <p class="desc" id="cl-detail-desc"></p>
      <div class="scroll-box">
        <table>
          <thead>
            <tr>
              <th>代码</th><th>名称</th><th>一级</th><th>二级</th><th>三级</th>
              <th>样本</th><th class="num">有效周</th><th class="num">组内残差中心度</th>
              <th class="num">组内原始中心度</th><th class="num">对科技池Beta</th><th class="num">池因子R²</th>
            </tr>
          </thead>
          <tbody id="cl-detail-tbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 2: SEESAW / NEGATIVE -->
  <section id="tab-seesaw" class="panel">
    <div class="card">
      <h2>集群级「负相关跷跷板阵营」（剔除科技池 Beta 后的结构性对立）</h2>
      <div class="callout">
        <b>为什么必须看残差口径？</b>在原始周收益率下，38,503 对核心科技股平均相关性高达 <b>+0.363</b>，没有任何一对 ≤ -0.10（因为大盘与科技 Beta 共同解释了 38% 的方差）。剔除等权科技池因子后，板块内部的资金跷跷板清晰浮现，且 <b>2023/2024/2025/2026 连续四年稳定为负</b>！
      </div>
      <div class="scroll-box">
        <table>
          <thead>
            <tr>
              <th>阵营 A（集群）</th><th>阵营 B（集群）</th>
              <th class="num">残差相关(23-26周)</th><th class="num">原始相关(23-26周)</th><th class="num">2026日频校验</th>
              <th class="num">2023</th><th class="num">2024</th><th class="num">2025</th><th class="num">2026</th>
              <th>跨年稳定性</th>
            </tr>
          </thead>
          <tbody id="neg-cluster-tbody"></tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <h2>个股级最强负相关 / 强正相关股票对（重叠 ≥ 120 周）</h2>
      <div class="filter-bar">
        <button class="pill active" data-pairmode="neg_res">Top 80 负相关（残差跷跷板）</button>
        <button class="pill" data-pairmode="pos_res">Top 80 强正相关（残差同频）</button>
        <button class="pill" data-pairmode="pos_raw">Top 80 强正相关（原始收益）</button>
        <button class="pill" data-pairmode="neg_raw">Top 50 最低原始相关</button>
        <label style="margin-left:auto;font-size:12px;"><input type="checkbox" id="chk-hide-ah" checked> 隐藏同公司 A/H 股配对</label>
        <label style="font-size:12px;"><input type="checkbox" id="chk-stable-only"> 仅看 ≥3年稳定负相关</label>
      </div>
      <div class="scroll-box">
        <table>
          <thead>
            <tr>
              <th>标的 1</th><th>所属组 / 二级</th><th>标的 2</th><th>所属组 / 二级</th>
              <th class="num">重叠周</th><th class="num">残差r(周)</th><th class="num">原始r(周)</th><th class="num">26日频r</th>
              <th class="num">2023</th><th class="num">2024</th><th class="num">2025</th><th class="num">2026</th>
            </tr>
          </thead>
          <tbody id="pair-tbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 3: HEATMAP -->
  <section id="tab-heatmap" class="panel">
    <div class="card">
      <h2>相关性矩阵热力图（红 = 强正相关同涨跌，青绿 = 负相关跷跷板）</h2>
      <div class="filter-bar">
        <button class="pill active" data-hm="cl_res">14个集群 · 残差相关(23-26周)</button>
        <button class="pill" data-hm="cl_raw">14个集群 · 原始相关(23-26周)</button>
        <button class="pill" data-hm="cl_res_d26">14个集群 · 2026日频残差校验</button>
        <button class="pill" data-hm="l2_res">二级子行业(L2) · 残差相关</button>
        <button class="pill" data-hm="l2_raw">二级子行业(L2) · 原始相关</button>
      </div>
      <div class="hm-wrap" id="hm-container"></div>
    </div>
  </section>

  <!-- TAB 4: STOCK LOOKUP -->
  <section id="tab-lookup" class="panel">
    <div class="card">
      <h2>个股相关性查询器（支持 321 只科技池任意标的）</h2>
      <div class="search-box">
        <input type="text" id="stock-search" placeholder="输入股票名称或代码，如 中际旭创 / 688012 / 寒武纪 / 0981.HK..." list="stock-datalist">
        <datalist id="stock-datalist"></datalist>
        <div class="quick-tags" id="quick-tags"></div>
      </div>
      <div id="lookup-meta" class="callout" style="display:none;"></div>
      <div class="two-col" id="lookup-tables" style="display:none;">
        <div>
          <h3 style="margin:0 0 8px;font-size:14px;color:var(--pos);">Top 15 最强正相关同伙（残差口径优先）</h3>
          <div class="scroll-box">
            <table>
              <thead><tr><th>代码</th><th>名称</th><th>二级</th><th>集群</th><th class="num">残差r</th><th class="num">原始r</th><th class="num">26日r</th><th class="num">周数</th></tr></thead>
              <tbody id="lookup-pos"></tbody>
            </table>
          </div>
        </div>
        <div>
          <h3 style="margin:0 0 8px;font-size:14px;color:var(--neg);">Top 15 最强负相关跷跷板（残差对冲标的）</h3>
          <div class="scroll-box">
            <table>
              <thead><tr><th>代码</th><th>名称</th><th>二级</th><th>集群</th><th class="num">残差r</th><th class="num">原始r</th><th class="num">26日r</th><th class="num">周数</th></tr></thead>
              <tbody id="lookup-neg"></tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  </section>
</div>

<script>
const DATA = __DATA_JSON__;

document.getElementById('gen-time').textContent = '生成时间：' + DATA.generated_at;

// KPIs
const kpis = [
  { lbl: '科技池样本覆盖', val: DATA.universe_counts.core_ge100w + ' + ' + DATA.universe_counts.short_20_99w, hint: '283 核心(≥100周) + 31 次新(20-99周)，7只<20周' },
  { lbl: '有效交易周 / 日校验', val: DATA.weekly_periods + ' 周 / ' + DATA.daily_2026_periods + ' 日', hint: DATA.date_range_weekly[0] + ' 至 ' + DATA.date_range_weekly[1] },
  { lbl: '科技池 Beta 解释度', val: (DATA.pool_factor.avg_r2_weekly * 100).toFixed(1) + '%', hint: '等权池与科创50相关 ' + DATA.pool_factor.benchmark_corr['000688.SH'] },
  { lbl: '原始周相关均值', val: '+' + DATA.dist_stats.raw.mean.toFixed(3), hint: '仅 ' + DATA.dist_stats.raw.lt_0 + ' 对<0，0对≤-0.10（强Beta共振）' },
  { lbl: '显著负相关对(残差)', val: DATA.dist_stats.residual.lt_neg0_25 + ' 对', hint: 'r_res ≤ -0.25（其中 ' + DATA.dist_stats.residual.lt_neg0_30 + ' 对 ≤ -0.30）' },
  { lbl: '2026周频 vs 日频一致性', val: 'r = ' + DATA.pool_factor.weekly_vs_daily26_consistency.toFixed(3), hint: '跨频率结构高度稳健' },
];
document.getElementById('kpi-grid').innerHTML = kpis.map(k => `
  <div class="kpi"><div class="lbl">${k.lbl}</div><div class="val">${k.val}</div><div class="hint">${k.hint}</div></div>
`).join('');

// Tabs
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(btn.dataset.tab).classList.add('active');
  });
});

// Camp badge helper
function campClass(camp) {
  if (camp.includes('海外')) return 'camp-oversea';
  if (camp.includes('国产')) return 'camp-domestic';
  if (camp.includes('应用')) return 'camp-aiapp';
  return 'camp-other';
}

// TAB 1: Clusters
const camps = ['全部', '海外算力硬科技', '国产半导体/算力', 'AI应用/软件', '独立分支(AI电力)'];
let activeCamp = '全部';
let selectedClusterId = null;

function renderCampFilters() {
  document.getElementById('camp-filters').innerHTML = camps.map(c =>
    `<button class="pill ${c === activeCamp ? 'active' : ''}" data-camp="${c}">${c}</button>`
  ).join('');
  document.querySelectorAll('#camp-filters .pill').forEach(b => {
    b.addEventListener('click', () => { activeCamp = b.dataset.camp; renderCampFilters(); renderClusters(); });
  });
}

function renderClusters() {
  const list = DATA.clusters.filter(c => activeCamp === '全部' || c.camp === activeCamp);
  document.getElementById('cluster-grid').innerHTML = list.map(cl => `
    <div class="cl-card ${cl.id === selectedClusterId ? 'selected' : ''}" data-cid="${cl.id}">
      <div class="cl-head">
        <div><span class="cl-id">${cl.id}</span><span class="cl-title">${cl.name}</span></div>
        <span class="camp-badge ${campClass(cl.camp)}">${cl.camp}</span>
      </div>
      <div class="cl-metrics">
        <span>成员: <b>${cl.size}</b>${cl.short_size ? '+' + cl.short_size + '次新' : ''}</span>
        <span>残差r: <b class="pos-val">+${cl.mean_res_r.toFixed(3)}</b></span>
        <span>原始r: <b>+${cl.mean_raw_r.toFixed(3)}</b></span>
      </div>
      <div class="cl-reps">
        ${cl.members.slice(0, 8).map(m => `<span>${m.name}</span>`).join('')}
        ${cl.members.length > 8 ? `<span style="background:none;color:var(--muted);">+${cl.members.length - 8}只…</span>` : ''}
      </div>
    </div>
  `).join('');
  document.querySelectorAll('.cl-card').forEach(el => {
    el.addEventListener('click', () => showClusterDetail(el.dataset.cid));
  });
}

function showClusterDetail(cid) {
  selectedClusterId = cid;
  renderClusters();
  const cl = DATA.clusters.find(x => x.id === cid);
  if (!cl) return;
  const card = document.getElementById('cluster-detail-card');
  card.style.display = 'block';
  document.getElementById('cl-detail-title').textContent = `${cl.id} · ${cl.name}（核心 ${cl.size} 只 + 次新归属 ${cl.short_size} 只）`;
  document.getElementById('cl-detail-desc').textContent =
    `所属阵营：${cl.camp} ｜ 组内平均残差相关 +${cl.mean_res_r.toFixed(3)} ｜ 组内平均原始相关 +${cl.mean_raw_r.toFixed(3)} ｜ 主要二级行业：${cl.l2_top.map(x => x[0] + '(' + x[1] + ')').join(' / ')}`;
  document.getElementById('cl-detail-tbody').innerHTML = cl.members.map(m => `
    <tr>
      <td>${m.code}</td><td><b>${m.name}</b></td><td>${m.l1}</td><td>${m.l2 || '-'}</td><td>${m.l3 || '-'}</td>
      <td>${m.is_core ? '核心' : '<span style="color:var(--amber);">次新归属</span>'}</td>
      <td class="num">${m.weeks}</td>
      <td class="num pos-val">${m.cent_res != null ? m.cent_res.toFixed(3) : '-'}</td>
      <td class="num">${m.cent_raw != null ? m.cent_raw.toFixed(3) : '-'}</td>
      <td class="num">${m.beta != null ? m.beta.toFixed(2) : '-'}</td>
      <td class="num">${m.r2 != null ? (m.r2 * 100).toFixed(1) + '%' : '-'}</td>
    </tr>
  `).join('');
  card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}
renderCampFilters();
renderClusters();
showClusterDetail('C3');

// TAB 2: Seesaw & Pairs
function fmtR(v) {
  if (v == null || Number.isNaN(v)) return '-';
  const cls = v <= -0.15 ? 'neg-val' : (v >= 0.35 ? 'pos-val' : '');
  return `<span class="${cls}">${v > 0 ? '+' : ''}${v.toFixed(3)}</span>`;
}
document.getElementById('neg-cluster-tbody').innerHTML = DATA.neg_cluster_pairs.map(p => {
  const stabCls = p.neg_years === 4 ? 'stab-4' : (p.neg_years === 3 ? 'stab-3' : 'stab-low');
  return `<tr>
    <td><span class="cl-id">${p.c1}</span><b>${p.c1_name}</b> (${p.c1_size})</td>
    <td><span class="cl-id">${p.c2}</span><b>${p.c2_name}</b> (${p.c2_size})</td>
    <td class="num">${fmtR(p.res_r)}</td>
    <td class="num">${fmtR(p.raw_r)}</td>
    <td class="num">${fmtR(p.res_r_d26)}</td>
    <td class="num">${fmtR(p.yearly_res_r['2023'])}</td>
    <td class="num">${fmtR(p.yearly_res_r['2024'])}</td>
    <td class="num">${fmtR(p.yearly_res_r['2025'])}</td>
    <td class="num">${fmtR(p.yearly_res_r['2026'])}</td>
    <td><span class="badge-stab ${stabCls}">${p.neg_years}/4 年负相关</span></td>
  </tr>`;
}).join('');

let pairMode = 'neg_res';
function renderPairs() {
  const hideAH = document.getElementById('chk-hide-ah').checked;
  const stableOnly = document.getElementById('chk-stable-only').checked;
  const srcMap = {
    neg_res: DATA.top_neg_res_pairs,
    pos_res: DATA.top_pos_res_pairs,
    pos_raw: DATA.top_pos_raw_pairs,
    neg_raw: DATA.top_neg_raw_pairs,
  };
  let list = srcMap[pairMode] || [];
  if (hideAH) list = list.filter(p => !p.same_company_ah);
  if (stableOnly && (pairMode === 'neg_res' || pairMode === 'neg_raw')) list = list.filter(p => p.neg_yrs >= 3);
  document.getElementById('pair-tbody').innerHTML = list.map(p => `
    <tr>
      <td><b>${p.n1}</b> <span style="color:var(--muted);font-size:11px;">${p.c1}</span></td>
      <td><span class="cl-id">${p.cl1}</span>${p.l2_1 || p.l1_1}</td>
      <td><b>${p.n2}</b> <span style="color:var(--muted);font-size:11px;">${p.c2}</span></td>
      <td><span class="cl-id">${p.cl2}</span>${p.l2_2 || p.l1_2}</td>
      <td class="num">${p.overlap_w}</td>
      <td class="num">${fmtR(p.res_r)}</td>
      <td class="num">${fmtR(p.raw_r)}</td>
      <td class="num">${fmtR(pairMode === 'pos_raw' || pairMode === 'neg_raw' ? p.raw_r_d26 : p.res_r_d26)}</td>
      <td class="num">${fmtR(p.yr_res['2023'])}</td>
      <td class="num">${fmtR(p.yr_res['2024'])}</td>
      <td class="num">${fmtR(p.yr_res['2025'])}</td>
      <td class="num">${fmtR(p.yr_res['2026'])}</td>
    </tr>
  `).join('');
}
document.querySelectorAll('[data-pairmode]').forEach(b => {
  b.addEventListener('click', () => {
    document.querySelectorAll('[data-pairmode]').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    pairMode = b.dataset.pairmode;
    renderPairs();
  });
});
document.getElementById('chk-hide-ah').addEventListener('change', renderPairs);
document.getElementById('chk-stable-only').addEventListener('change', renderPairs);
renderPairs();

// TAB 3: Heatmap
function hmColor(val, isRaw) {
  if (val >= 0.999) return { bg: '#f1f5f9', fg: '#94a3b8' };
  if (isRaw) {
    // 0.2 -> 0.9 scale
    const t = Math.max(0, Math.min(1, (val - 0.25) / 0.6));
    const r = Math.round(255 - t * 35);
    const g = Math.round(250 - t * 170);
    const b = Math.round(245 - t * 185);
    return { bg: `rgb(${r},${g},${b})`, fg: t > 0.55 ? '#fff' : '#0f172a' };
  }
  if (val >= 0) {
    const t = Math.min(1, val / 0.55);
    const r = 255;
    const g = Math.round(245 - t * 165);
    const b = Math.round(245 - t * 175);
    return { bg: `rgb(${r},${g},${b})`, fg: t > 0.6 ? '#fff' : '#0f172a' };
  } else {
    const t = Math.min(1, Math.abs(val) / 0.50);
    const r = Math.round(240 - t * 215);
    const g = Math.round(253 - t * 125);
    const b = Math.round(250 - t * 130);
    return { bg: `rgb(${r},${g},${b})`, fg: t > 0.58 ? '#fff' : '#0f172a' };
  }
}

function renderHeatmap(mode) {
  let labels, shortLabels, mat, isRaw = false;
  if (mode.startsWith('cl_')) {
    const cm = DATA.cluster_matrix;
    labels = cm.ids.map((id, i) => `${id} ${cm.names[i]}`);
    shortLabels = cm.ids;
    mat = mode === 'cl_res' ? cm.res : (mode === 'cl_raw' ? cm.raw : cm.res_d26);
    isRaw = (mode === 'cl_raw');
  } else {
    const lm = DATA.l2_matrix;
    labels = lm.names.map((n, i) => `${n} (${lm.counts[i]})`);
    shortLabels = lm.names;
    mat = mode === 'l2_res' ? lm.res : lm.raw;
    isRaw = (mode === 'l2_raw');
  }
  let html = '<table class="hm-table"><thead><tr><th class="row-hdr">组 / 子行业</th>';
  shortLabels.forEach((s, i) => { html += `<th class="col-hdr" title="${labels[i]}">${s}</th>`; });
  html += '</tr></thead><tbody>';
  mat.forEach((row, i) => {
    html += `<tr><th class="row-hdr">${labels[i]}</th>`;
    row.forEach((v, j) => {
      const c = hmColor(v, isRaw);
      html += `<td style="background:${c.bg};color:${c.fg};" title="${labels[i]} × ${labels[j]} = ${v.toFixed(3)}">${i === j ? '1.00' : v.toFixed(2)}</td>`;
    });
    html += '</tr>';
  });
  html += '</tbody></table>';
  document.getElementById('hm-container').innerHTML = html;
}
document.querySelectorAll('[data-hm]').forEach(b => {
  b.addEventListener('click', () => {
    document.querySelectorAll('[data-hm]').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    renderHeatmap(b.dataset.hm);
  });
});
renderHeatmap('cl_res');

// TAB 4: Stock Lookup
const dl = document.getElementById('stock-datalist');
dl.innerHTML = DATA.stock_index.map(s => `<option value="${s.name} (${s.code})"></option>`).join('');

const quickExamples = ['中际旭创', '沪电股份', '中微公司', '中芯国际', '寒武纪', '金山办公', '江波龙', '快手-W', '中国西电', '英维克'];
document.getElementById('quick-tags').innerHTML = quickExamples.map(n => `<span class="qtag" data-q="${n}">${n}</span>`).join('');
document.querySelectorAll('.qtag').forEach(el => {
  el.addEventListener('click', () => {
    document.getElementById('stock-search').value = el.dataset.q;
    doLookup(el.dataset.q);
  });
});

function doLookup(q) {
  const t = (q || '').trim().toLowerCase();
  if (!t) return;
  const hit = DATA.stock_index.find(s =>
    `${s.name} (${s.code})`.toLowerCase() === t ||
    s.code.toLowerCase() === t ||
    s.name.toLowerCase() === t
  ) || DATA.stock_index.find(s => s.name.toLowerCase().includes(t) || s.code.toLowerCase().includes(t));
  if (!hit) return;

  const metaEl = document.getElementById('lookup-meta');
  metaEl.style.display = 'block';
  metaEl.innerHTML = `<b>${hit.name} (${hit.code})</b> ｜ 分类：${hit.l1} / ${hit.l2 || '-'} / ${hit.l3 || '-'} ｜ 所属强相关集群：<span class="cl-id">${hit.cl}</span><b>${hit.cl_name}</b> ｜ 有效周数：<b>${hit.weeks}</b> ｜ 对科技池 Beta：<b>${hit.beta != null ? hit.beta.toFixed(2) : '-'}</b> ｜ 池因子 R²：<b>${hit.r2 != null ? (hit.r2 * 100).toFixed(1) + '%' : '-'}</b>`;

  const peers = DATA.stock_peers[hit.code];
  const tbl = document.getElementById('lookup-tables');
  if (!peers) {
    tbl.style.display = 'none';
    metaEl.innerHTML += '<br><span style="color:var(--amber);">该标的上市时间较短（有效周数 < 20），暂不参与配对相关性排序。</span>';
    return;
  }
  tbl.style.display = 'grid';
  const rowFn = arr => arr.map(p => `
    <tr>
      <td>${p.code}</td><td><b>${p.name}</b></td><td>${p.l2 || p.l1}</td><td><span class="cl-id">${p.cl}</span></td>
      <td class="num">${fmtR(p.res_r)}</td><td class="num">${fmtR(p.raw_r)}</td>
      <td class="num">${fmtR(p.res_d26)}</td><td class="num">${p.ov}</td>
    </tr>
  `).join('');
  document.getElementById('lookup-pos').innerHTML = rowFn(peers.pos_res);
  document.getElementById('lookup-neg').innerHTML = rowFn(peers.neg_res);
}
document.getElementById('stock-search').addEventListener('input', e => doLookup(e.target.value));
doLookup('中际旭创');
</script>
</body>
</html>
"""


def main():
    data = json.loads((DATA_DIR / "analysis_results.json").read_text(encoding="utf-8"))
    data = apply_clean_names(data)
    html = HTML_TEMPLATE.replace("__DATA_JSON__", json.dumps(data, ensure_ascii=False))
    HTML_OUT.write_text(html, encoding="utf-8")
    print(f"Built HTML dashboard: {HTML_OUT} ({len(html) / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
