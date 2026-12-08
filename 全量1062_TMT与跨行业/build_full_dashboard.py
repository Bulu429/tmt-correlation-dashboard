"""Build 2-level (8 Macro Groups <-> 24 Sub-Clusters) interactive offline HTML dashboard
for Full-TMT (1,062 stocks, 100% Wind weekly adjusted close 2023-2026).
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
HTML_OUT = BASE_DIR / "tmt_correlation_2023_2026_full_1062.html"

CLUSTER_META = {
    "F1":  ("互联网金融·券商IT",         "M5", "新增独立赛道"),
    "F2":  ("国产半导体·前道设备与部件", "M2", "原池核心集群"),
    "F3":  ("北交所·科技专精特新小盘",   "M8", "新增独立赛道"),
    "F4":  ("中小PCB板厂·二三线印制板",  "M1", "新增细分拆分"),
    "F5":  ("国产半导体·制造/封测/功率", "M2", "原池核心集群"),
    "F6":  ("网安/医疗IT/传统政企软件",  "M4", "新增细分拆分"),
    "F7":  ("AI应用·办公/营销/垂类SaaS", "M4", "原池核心集群"),
    "F8":  ("面板与LED光学显示",         "M6", "新增独立赛道"),
    "F9":  ("光刻胶/掩膜版/光刻机材料",  "M2", "新增细分拆分"),
    "F10": ("银行IT/数字货币/信创支付",  "M4", "新增独立赛道"),
    "F11": ("覆铜板/玻纤/MLCC被动元件",  "M1", "原池核心集群"),
    "F12": ("算力租赁/IDC云服务",        "M4", "新增细分拆分"),
    "F13": ("商业航天/卫星互联网/军工通信", "M7", "新增独立赛道"),
    "F14": ("中小盘政务IT/智慧城市软件", "M4", "新增独立赛道"),
    "F15": ("国产算力芯片/SoC/交换机",   "M3", "原池核心集群"),
    "F16": ("海外AI算力·光模块/一线PCB", "M1", "原池核心集群"),
    "F17": ("AI电力设备与果链精密制造",  "M6", "原池核心集群"),
    "F18": ("模拟芯片与电源管理IC",      "M3", "原池强化扩容"),
    "F19": ("存储芯片·模组与设计",       "M3", "原池核心集群"),
    "F20": ("华为概念/消费电子题材情绪", "M8", "新增独立赛道"),
    "F21": ("端侧AI/智驾/物联网/港股云", "M6", "原池强化扩容"),
    "F22": ("特气/碳化硅衬底/激光装备",  "M2", "原池强化扩容"),
    "F23": ("小盘消费电子零组件/光电",   "M8", "新增独立赛道"),
    "F24": ("小盘通信运维/低价TMT题材",  "M8", "新增独立赛道"),
}

MACRO_DEFS = [
    ("M1", "海外算力硬科技",           "AI CapEx 硬件主线：一线光模块/PCB、覆铜板/玻纤/被动件、中小PCB板厂",          ["F16", "F11", "F4"],               "core"),
    ("M2", "国产半导体·设备制造材料",   "自主可控制造链：前道设备、晶圆代工/封测/功率、光刻胶/掩膜版、特气/衬底",       ["F2", "F5", "F9", "F22"],          "core"),
    ("M3", "半导体设计·周期与算力芯片", "芯片设计周期：存储模组/设计、模拟/电源IC、国产算力芯片/SoC/交换机",           ["F19", "F18", "F15"],              "core"),
    ("M4", "AI 应用与政企软件",         "纯软件与算力应用：AI SaaS、算力租赁IDC、网安医疗IT、银行IT、中小政务软件",     ["F7", "F12", "F6", "F10", "F14"],  "core"),
    ("M5", "互联网金融 / 券商 IT",      "独立高弹性风格：与市场成交额/牛市情绪强绑定的金融终端与券商软件",             ["F1"],                             "theme"),
    ("M6", "消费电子 / 光电 / 端侧智驾","终端硬件与显示：面板LED、端侧AI/智驾/物联网/港股云、AI电力与果链精密制造",     ["F8", "F21", "F17"],               "core"),
    ("M7", "商业航天 / 卫星军工通信",   "独立主题赛道：卫星互联网、军工通信与航天电子",                               ["F13"],                            "theme"),
    ("M8", "交易风格与非抱团长尾池",    "非基本面主线：北交所专精特新、华为/消费电子情绪票、低相关小盘长尾（建议单列）", ["F3", "F20", "F23", "F24"],        "style"),
]


def compute_macro_analytics(data):
    # Reconstruct cleaned weekly returns & residuals from Wind CSV to get EXACT 8x8 macro correlations
    df = pd.read_csv(DATA_DIR / "wind_weekly_1062_close.csv", index_col=0, parse_dates=True).sort_index()
    stock_codes = [s["code"] for s in data["stock_index"]]
    px = df[[c for c in stock_codes if c in df.columns]].copy()
    for c in px.columns:
        px[c] = pd.to_numeric(px[c], errors="coerce")
        px.loc[px[c] <= 0, c] = np.nan

    a_cols = [c for c in px.columns if not c.endswith(".HK")]
    a_diff = px[a_cols].diff()
    active_a = px[a_cols].notna() & px[a_cols].shift(1).notna()
    zero_frac = ((a_diff == 0) & active_a).sum(axis=1) / active_a.sum(axis=1).replace(0, np.nan)
    holiday_weeks = zero_frac[zero_frac > 0.80].index.tolist()
    px_clean = px.drop(index=holiday_weeks)
    ret_w = px_clean.pct_change(fill_method=None)
    for c in ret_w.columns:
        fv = px_clean[c].first_valid_index()
        if fv is not None and fv > pd.Timestamp("2023-02-01"):
            vd = ret_w[c].dropna().index
            if len(vd) > 2:
                ret_w.loc[vd[:2], c] = np.nan
    ret_w = ret_w.iloc[1:].clip(lower=-0.60, upper=1.20)

    pool_ret = ret_w.mean(axis=1)
    resid_w = pd.DataFrame(index=ret_w.index, columns=ret_w.columns, dtype=float)
    for c in ret_w.columns:
        y = ret_w[c]
        mask = y.notna() & pool_ret.notna()
        if int(mask.sum()) < 15:
            continue
        xv, yv = pool_ret[mask].values, y[mask].values
        xm, ym = xv.mean(), yv.mean()
        beta = float(np.sum((xv - xm) * (yv - ym)) / np.sum((xv - xm) ** 2))
        resid_w.loc[mask, c] = yv - (ym - beta * xm + beta * xv)

    cl_by_id = {c["id"]: c for c in data["clusters"]}
    macro_list = []
    macro_raw_series = {}
    macro_res_series = {}

    for mid, mname, mdesc, sub_ids, mkind in MACRO_DEFS:
        core_members = []
        short_cnt = 0
        in321_cnt = 0
        for fid in sub_ids:
            cl = cl_by_id[fid]
            for m in cl["members"]:
                if m["core"]:
                    core_members.append(m["code"])
                    if m["in321"]:
                        in321_cnt += 1
                else:
                    short_cnt += 1
        # Equal-weighted macro group raw & residual return series
        macro_raw_series[mid] = ret_w[core_members].mean(axis=1)
        macro_res_series[mid] = resid_w[core_members].mean(axis=1)

        # Intra-macro mean residual & raw correlation (sample pairwise)
        sub_res_mat = resid_w[core_members].corr(min_periods=60).values
        sub_raw_mat = ret_w[core_members].corr(min_periods=60).values
        iu = np.triu_indices(len(core_members), k=1)
        mean_res = float(np.nanmean(sub_res_mat[iu]))
        mean_raw = float(np.nanmean(sub_raw_mat[iu]))

        # Top representative stocks across sub-clusters
        reps = []
        for fid in sub_ids:
            for m in cl_by_id[fid]["members"][:3]:
                reps.append({"name": m["name"], "in321": m["in321"], "fid": fid})

        macro_list.append({
            "id": mid, "name": mname, "desc": mdesc, "kind": mkind,
            "sub_ids": sub_ids,
            "core_size": len(core_members), "short_size": short_cnt,
            "in_321_cnt": in321_cnt, "in_321_pct": round(in321_cnt / len(core_members) * 100, 1),
            "mean_res_r": round(mean_res, 4), "mean_raw_r": round(mean_raw, 4),
            "reps": reps[:10],
        })

    m_ids = [m["id"] for m in macro_list]
    m_raw_df = pd.DataFrame(macro_raw_series)[m_ids]
    m_res_df = pd.DataFrame(macro_res_series)[m_ids]
    m_corr_raw = m_raw_df.corr()
    m_corr_res = m_res_df.corr()
    years = [2023, 2024, 2025, 2026]
    m_yr_res = {y: m_res_df[m_res_df.index.year == y].corr() for y in years}

    macro_pairs = []
    for i in range(len(m_ids)):
        for j in range(i + 1, len(m_ids)):
            a, b = m_ids[i], m_ids[j]
            rr = float(m_corr_res.loc[a, b])
            rw = float(m_corr_raw.loc[a, b])
            yv = {str(y): round(float(m_yr_res[y].loc[a, b]), 3) for y in years}
            neg_yrs = sum(1 for v in yv.values() if v < -0.10)
            macro_pairs.append({
                "m1": a, "m2": b, "res_r": round(rr, 4), "raw_r": round(rw, 4),
                "yearly": yv, "neg_years": neg_yrs,
            })
    macro_pairs.sort(key=lambda x: x["res_r"])

    print("=== 8 MACRO GROUPS SUMMARY ===")
    for m in macro_list:
        print(f"  {m['id']} {m['name']} (core={m['core_size']}, subs={m['sub_ids']}) | res={m['mean_res_r']:.3f} raw={m['mean_raw_r']:.3f}")
    print("\n=== TOP MACRO NEGATIVE SEESAW PAIRS (8x8) ===")
    m_name_map = {m["id"]: m["name"] for m in macro_list}
    for p in macro_pairs[:10]:
        print(f"  {p['m1']}({m_name_map[p['m1']]}) <-> {p['m2']}({m_name_map[p['m2']]}) | "
              f"res={p['res_r']:.3f} raw={p['raw_r']:.3f} | {p['neg_years']}/4年负 | {p['yearly']}")

    # Export 8-macro CSVs
    pd.DataFrame([
        {"大阵营ID": m["id"], "大阵营名称": m["name"], "包含细分集群": ",".join(m["sub_ids"]),
         "核心标的数": m["core_size"], "次新数": m["short_size"], "原321占比%": m["in_321_pct"],
         "组内残差r": m["mean_res_r"], "组内原始r": m["mean_raw_r"], "定位说明": m["desc"]}
        for m in macro_list
    ]).to_csv(EXPORT_DIR / "macro_8_summary.csv", index=False, encoding="utf-8-sig")
    m_corr_res.round(4).to_csv(EXPORT_DIR / "macro_8_corr_residual.csv", encoding="utf-8-sig")
    m_corr_raw.round(4).to_csv(EXPORT_DIR / "macro_8_corr_raw.csv", encoding="utf-8-sig")

    return {
        "groups": macro_list,
        "matrix": {
            "ids": m_ids,
            "names": [m["name"] for m in macro_list],
            "res": [[round(float(m_corr_res.loc[r, c]), 3) for c in m_ids] for r in m_ids],
            "raw": [[round(float(m_corr_raw.loc[r, c]), 3) for c in m_ids] for r in m_ids],
        },
        "pairs": macro_pairs,
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>全量 TMT（1,062只）2023–2026 股价相关性看板（8大阵营 ↔ 24细分）</title>
<style>
  :root {
    --bg: #f5f7fb; --card: #fff; --border: #e2e8f0; --text: #0f172a; --muted: #64748b;
    --primary: #1e40af; --primary-soft: #eff6ff; --pos: #dc2626; --neg: #0f766e; --amber: #b45309;
    --shadow: 0 1px 3px rgba(15,23,42,.06);
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); font-size: 13px; line-height: 1.5; }
  .wrap { max-width: 1500px; margin: 0 auto; padding: 18px 22px 48px; }
  header { background: linear-gradient(135deg, #0f172a 0%, #1e3a5f 100%); color: #fff; border-radius: 14px; padding: 20px 26px; margin-bottom: 16px; }
  header h1 { margin: 0 0 6px; font-size: 21px; }
  header .sub { color: #cbd5e1; font-size: 12px; display: flex; flex-wrap: wrap; gap: 14px; }
  .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; margin-bottom: 16px; }
  .kpi { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; box-shadow: var(--shadow); }
  .kpi .lbl { font-size: 11px; color: var(--muted); }
  .kpi .val { font-size: 20px; font-weight: 700; margin: 2px 0; }
  .kpi .hint { font-size: 11px; color: var(--muted); }
  .tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; border-bottom: 2px solid var(--border); padding-bottom: 10px; }
  .tab-btn { border: 1px solid var(--border); background: #fff; padding: 7px 15px; border-radius: 8px; cursor: pointer; font-weight: 600; font-size: 13px; }
  .tab-btn.active { background: var(--primary); color: #fff; border-color: var(--primary); }
  .panel { display: none; }
  .panel.active { display: block; }
  .card { background: #fff; border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px; margin-bottom: 14px; box-shadow: var(--shadow); }
  .card h2 { margin: 0 0 6px; font-size: 15.5px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .desc { color: var(--muted); font-size: 12px; margin: 0 0 12px; }
  .filter-bar { display: flex; gap: 7px; flex-wrap: wrap; align-items: center; margin-bottom: 12px; }
  .pill { border: 1px solid var(--border); background: #fff; padding: 5px 12px; border-radius: 999px; cursor: pointer; font-size: 12px; font-weight: 500; }
  .pill.active { background: #0f172a; color: #fff; border-color: #0f172a; }
  .macro-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 13px; }
  .cluster-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(305px, 1fr)); gap: 12px; }
  .m-card { border: 1.5px solid var(--border); border-radius: 11px; padding: 14px 16px; cursor: pointer; transition: .15s; background: #fff; }
  .m-card:hover { border-color: var(--primary); transform: translateY(-1px); box-shadow: 0 4px 12px rgba(30,64,175,.08); }
  .m-card.selected { border-color: var(--primary); box-shadow: 0 0 0 2.5px rgba(30,64,175,.2); background: #fafcff; }
  .m-card.style-card { background: #fafafa; border-style: dashed; }
  .cl-card { border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; cursor: pointer; transition: .15s; background: #fff; }
  .cl-card:hover { border-color: var(--primary); }
  .cl-card.selected { border-color: var(--primary); box-shadow: 0 0 0 2px rgba(30,64,175,.18); }
  .cl-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 6px; margin-bottom: 6px; }
  .m-id { display: inline-block; font-size: 11.5px; font-weight: 700; padding: 2px 8px; border-radius: 5px; background: #0f172a; color: #fff; margin-right: 6px; }
  .cl-id { display: inline-block; font-size: 11px; font-weight: 700; padding: 1px 6px; border-radius: 4px; background: var(--primary-soft); color: var(--primary); margin-right: 5px; }
  .cl-title { font-weight: 700; font-size: 14px; }
  .sub-pills { display: flex; flex-wrap: wrap; gap: 5px; margin: 7px 0; }
  .sub-pill { font-size: 11px; padding: 2px 7px; border-radius: 5px; background: #eff6ff; color: #1e40af; border: 1px solid #bfdbfe; font-weight: 600; }
  .tag-new { font-size: 10.5px; padding: 1px 7px; border-radius: 999px; background: #dcfce7; color: #166534; font-weight: 600; white-space: nowrap; }
  .tag-split { font-size: 10.5px; padding: 1px 7px; border-radius: 999px; background: #fef3c7; color: #92400e; font-weight: 600; white-space: nowrap; }
  .tag-core { font-size: 10.5px; padding: 1px 7px; border-radius: 999px; background: #e0e7ff; color: #3730a3; font-weight: 600; white-space: nowrap; }
  .tag-style { font-size: 10.5px; padding: 1px 7px; border-radius: 999px; background: #f1f5f9; color: #475569; font-weight: 600; white-space: nowrap; }
  .cl-metrics { display: flex; gap: 11px; flex-wrap: wrap; font-size: 11.5px; color: var(--muted); margin-bottom: 6px; }
  .cl-metrics b { color: var(--text); }
  .cl-reps span { display: inline-block; background: #f1f5f9; padding: 1px 5px; border-radius: 4px; margin: 2px 3px 2px 0; font-size: 11.5px; }
  .cl-reps span.in321 { background: #eff6ff; color: #1e40af; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th, td { padding: 7px 9px; border-bottom: 1px solid var(--border); text-align: left; }
  th { background: #f8fafc; font-weight: 600; position: sticky; top: 0; z-index: 1; }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
  .pos-val { color: var(--pos); font-weight: 600; }
  .neg-val { color: var(--neg); font-weight: 700; }
  .scroll-box { max-height: 480px; overflow: auto; border: 1px solid var(--border); border-radius: 8px; }
  .hm-wrap { overflow: auto; border: 1px solid var(--border); border-radius: 8px; }
  .hm-table { border-collapse: collapse; font-size: 11.5px; }
  .hm-table.compact { font-size: 10.5px; }
  .hm-table th, .hm-table td { border: 1px solid #e2e8f0; padding: 6px 8px; text-align: center; min-width: 58px; }
  .hm-table.compact th, .hm-table.compact td { padding: 4px 5px; min-width: 40px; }
  .hm-table th.row-hdr { text-align: left; white-space: nowrap; background: #f8fafc; position: sticky; left: 0; z-index: 2; min-width: 190px; }
  .stab-4 { background: #ccfbf1; color: #0f766e; padding: 2px 6px; border-radius: 999px; font-size: 11px; font-weight: 600; }
  .stab-3 { background: #e0f2fe; color: #0369a1; padding: 2px 6px; border-radius: 999px; font-size: 11px; font-weight: 600; }
  .stab-low { background: #f1f5f9; color: #64748b; padding: 2px 6px; border-radius: 999px; font-size: 11px; }
  .two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  @media (max-width: 960px) { .two-col { grid-template-columns: 1fr; } }
  input[type="text"] { padding: 7px 11px; border: 1px solid #cbd5e1; border-radius: 8px; font-size: 13px; min-width: 280px; }
  .qtag { background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 6px; padding: 3px 8px; font-size: 11.5px; cursor: pointer; display: inline-block; margin: 2px; }
  .qtag:hover { background: var(--primary-soft); border-color: var(--primary); color: var(--primary); }
  .callout { background: #f8fafc; border-left: 4px solid var(--primary); padding: 9px 13px; border-radius: 6px; font-size: 12px; margin-bottom: 12px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>全量 TMT（1,062 只）2023–2026 股价相关性看板 · 8 大阵营 ↔ 24 细分两级视图</h1>
    <div class="sub">
      <span>数据源：100% Wind 官方复权周频（2023-01 至 2026-12，200 周）</span>
      <span>结构：默认收拢为 <b>8 大投研阵营</b>（一屏总览），点击任意大阵营下钻至 <b>24 个细分集群</b> 与个股明细</span>
      <span id="gen-time"></span>
    </div>
  </header>

  <div class="kpi-grid" id="kpi-grid"></div>

  <div class="tabs">
    <button class="tab-btn active" data-tab="t1">1. 强相关分组（8大阵营 ↔ 24细分）</button>
    <button class="tab-btn" data-tab="t2">2. 负相关跷跷板组（大阵营 / 细分 / 个股）</button>
    <button class="tab-btn" data-tab="t3">3. 相关性热力图（8×8 一屏 / 24×24 细分）</button>
    <button class="tab-btn" data-tab="t4">4. 全量 1,062 只个股查询器</button>
  </div>

  <!-- TAB 1 -->
  <section id="t1" class="panel active">
    <div class="card">
      <div class="filter-bar" style="margin-bottom:8px;">
        <button class="pill active" data-v1="macro">8 大投研阵营（推荐 · 点击下钻细分）</button>
        <button class="pill" data-v1="flat">24 个细分集群（平铺全览）</button>
      </div>
      <div id="v1-macro-wrap">
        <p class="desc">将 24 个细分集群按产业链与相关性收敛为 <b>7 个核心投研大组 + 1 个风格长尾池（M8）</b>。点击任意大阵营卡片，下方立即展开它包含的细分小组（F*）与个股明细。</p>
        <div class="macro-grid" id="macro-grid"></div>
      </div>
      <div id="v1-flat-wrap" style="display:none;">
        <p class="desc">F1–F24 按「组内平均残差相关性」从高到低排序（蓝色标签 = 原 321 科技池；灰色 = 申万扩容）。</p>
        <div class="filter-bar" id="type-filters"></div>
        <div class="cluster-grid" id="cl-grid"></div>
      </div>
    </div>

    <!-- Drill-down subclusters when in Macro mode -->
    <div class="card" id="macro-drill-card" style="display:none;">
      <h2 id="md-title"></h2>
      <p class="desc" id="md-desc"></p>
      <div class="cluster-grid" id="md-subgrid"></div>
    </div>

    <!-- Stock member table -->
    <div class="card" id="cl-detail" style="display:none;">
      <h2 id="cl-detail-title"></h2>
      <p class="desc" id="cl-detail-desc"></p>
      <div class="scroll-box">
        <table>
          <thead><tr><th>代码</th><th>名称</th><th>申万一级</th><th>来源</th><th>原池二级</th><th class="num">有效周</th><th class="num">残差中心度</th><th class="num">原始中心度</th><th class="num">Beta</th><th class="num">R²</th></tr></thead>
          <tbody id="cl-detail-body"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 2 -->
  <section id="t2" class="panel">
    <div class="card">
      <h2>阵营 / 集群级负相关跷跷板（剔除全 TMT Beta 残差）</h2>
      <div class="filter-bar">
        <button class="pill active" data-s2="macro">8 大阵营跷跷板（全部负相关对）</button>
        <button class="pill" data-s2="sub">24 细分集群跷跷板（r_res ≤ -0.25）</button>
      </div>
      <div class="scroll-box">
        <table>
          <thead><tr><th>阵营 / 集群 A</th><th>阵营 / 集群 B</th><th class="num">残差r(周)</th><th class="num">原始r(周)</th><th class="num">2023</th><th class="num">2024</th><th class="num">2025</th><th class="num">2026</th><th>跨年稳定性</th></tr></thead>
          <tbody id="neg-cl-body"></tbody>
        </table>
      </div>
    </div>
    <div class="card">
      <h2>个股级 Top 100 最强负相关 / 正相关配对（493,521 对核心股票中筛选）</h2>
      <div class="filter-bar">
        <button class="pill active" data-pm="neg_res">Top 100 负相关（残差跷跷板）</button>
        <button class="pill" data-pm="pos_raw">Top 100 强正相关（原始收益）</button>
        <button class="pill" data-pm="pos_res">Top 100 强正相关（残差同频）</button>
        <label style="margin-left:auto;font-size:12px;"><input type="checkbox" id="chk-ah" checked> 隐藏同公司 A/H</label>
        <label style="font-size:12px;"><input type="checkbox" id="chk-stab"> 仅看 ≥3年稳定负相关</label>
      </div>
      <div class="scroll-box">
        <table>
          <thead><tr><th>标的 1</th><th>大阵营 / 细分</th><th>标的 2</th><th>大阵营 / 细分</th><th class="num">重叠周</th><th class="num">残差r</th><th class="num">原始r</th><th class="num">2023</th><th class="num">2024</th><th class="num">2025</th><th class="num">2026</th></tr></thead>
          <tbody id="pair-body"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 3 -->
  <section id="t3" class="panel">
    <div class="card">
      <h2>相关性矩阵热力图（红 = 正相关抱团，青绿 = 负相关跷跷板）</h2>
      <div class="filter-bar">
        <button class="pill active" data-hm="m_res">8 × 8 大阵营 · 残差相关（推荐一屏看清）</button>
        <button class="pill" data-hm="m_raw">8 × 8 大阵营 · 原始相关</button>
        <button class="pill" data-hm="f_res">24 × 24 细分集群 · 残差相关</button>
        <button class="pill" data-hm="f_raw">24 × 24 细分集群 · 原始相关</button>
      </div>
      <div class="hm-wrap" id="hm-box"></div>
    </div>
  </section>

  <!-- TAB 4 -->
  <section id="t4" class="panel">
    <div class="card">
      <h2>全量 1,062 只 TMT 个股相关性查询器</h2>
      <div class="filter-bar">
        <input type="text" id="q-input" placeholder="输入名称或代码，如 中际旭创 / 中微公司 / 指南针 / 京东方A / 优刻得..." list="dl-all">
        <datalist id="dl-all"></datalist>
        <div id="q-tags"></div>
      </div>
      <div id="q-meta" class="callout" style="display:none;"></div>
      <div class="two-col" id="q-tables" style="display:none;">
        <div>
          <h3 style="margin:0 0 6px;font-size:13.5px;color:var(--pos);">Top 12 最强正相关同伙（残差口径）</h3>
          <div class="scroll-box"><table><thead><tr><th>代码</th><th>名称</th><th>大阵营</th><th>细分</th><th class="num">残差r</th><th class="num">原始r</th><th class="num">周</th></tr></thead><tbody id="q-pos"></tbody></table></div>
        </div>
        <div>
          <h3 style="margin:0 0 6px;font-size:13.5px;color:var(--neg);">Top 12 最强负相关跷跷板（残差对冲）</h3>
          <div class="scroll-box"><table><thead><tr><th>代码</th><th>名称</th><th>大阵营</th><th>细分</th><th class="num">残差r</th><th class="num">原始r</th><th class="num">周</th></tr></thead><tbody id="q-neg"></tbody></table></div>
        </div>
      </div>
    </div>
  </section>
</div>
<script>
const DATA = __DATA_JSON__;
document.getElementById('gen-time').textContent = '生成时间：' + DATA.generated_at;

const clById = Object.fromEntries(DATA.clusters.map(c => [c.id, c]));
const macroById = Object.fromEntries(DATA.macro.groups.map(m => [m.id, m]));
const fToMacro = {};
DATA.macro.groups.forEach(m => m.sub_ids.forEach(fid => { fToMacro[fid] = m.id; }));

const topMacroNeg = DATA.macro.pairs[0];
const kpis = [
  { lbl: '两级分组架构', val: '8 大阵营 / 24 细分', hint: '7 核心投研大组 + 1 风格长尾池（M8）' },
  { lbl: '全量 TMT 样本', val: '1,062 只', hint: '原科技池 321 + 申万电子/通信/计算机 741' },
  { lbl: '全 TMT Beta 解释度', val: (DATA.pool_factor.avg_r2 * 100).toFixed(1) + '%', hint: '等权全TMT与万得全A相关 ' + DATA.pool_factor.benchmark_corr['881001.WI'] },
  { lbl: '最强 8 大阵营跷跷板', val: topMacroNeg.res_r.toFixed(3), hint: `${topMacroNeg.m1} ${macroById[topMacroNeg.m1].name} ↔ ${topMacroNeg.m2} ${macroById[topMacroNeg.m2].name}` },
  { lbl: '最强细分抱团组', val: 'F1 +0.474', hint: '互联网金融·券商IT（M5），次之 F2 半导体设备 +0.452' },
  { lbl: '显著负相关股票对', val: DATA.dist_stats.residual.lt_neg0_25.toLocaleString() + ' 对', hint: 'r_res ≤ -0.25（其中 ' + DATA.dist_stats.residual.lt_neg0_35 + ' 对 ≤ -0.35）' },
];
document.getElementById('kpi-grid').innerHTML = kpis.map(k => `<div class="kpi"><div class="lbl">${k.lbl}</div><div class="val">${k.val}</div><div class="hint">${k.hint}</div></div>`).join('');

document.querySelectorAll('.tab-btn').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('.tab-btn').forEach(x => x.classList.remove('active'));
  document.querySelectorAll('.panel').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  document.getElementById(b.dataset.tab).classList.add('active');
}));

function fmtR(v) {
  if (v == null || Number.isNaN(v)) return '-';
  const cls = v <= -0.15 ? 'neg-val' : (v >= 0.30 ? 'pos-val' : '');
  return `<span class="${cls}">${v>0?'+':''}${v.toFixed(3)}</span>`;
}
function tagCls(t) { return t === '新增独立赛道' ? 'tag-new' : (t === '新增细分拆分' ? 'tag-split' : 'tag-core'); }

// TAB 1: Two-level view
let v1Mode = 'macro', selMacroId = 'M1', selSubId = 'F16', activeFlatF = '全部';

document.querySelectorAll('[data-v1]').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('[data-v1]').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  v1Mode = b.dataset.v1;
  document.getElementById('v1-macro-wrap').style.display = v1Mode === 'macro' ? 'block' : 'none';
  document.getElementById('v1-flat-wrap').style.display = v1Mode === 'flat' ? 'block' : 'none';
  document.getElementById('macro-drill-card').style.display = v1Mode === 'macro' ? 'block' : 'none';
  if (v1Mode === 'flat') { renderFlatFilters(); renderFlatGrid(); }
}));

function renderMacroGrid() {
  document.getElementById('macro-grid').innerHTML = DATA.macro.groups.map(m => {
    const kindBadge = m.kind === 'style' ? '<span class="tag-style">风格/长尾单列</span>'
                    : (m.kind === 'theme' ? '<span class="tag-new">独立主题</span>' : '<span class="tag-core">核心主线</span>');
    return `<div class="m-card ${m.id===selMacroId?'selected':''} ${m.kind==='style'?'style-card':''}" data-mid="${m.id}">
      <div class="cl-head">
        <div><span class="m-id">${m.id}</span><span class="cl-title">${m.name}</span></div>
        ${kindBadge}
      </div>
      <div style="font-size:11.5px;color:var(--muted);margin-bottom:6px;">${m.desc}</div>
      <div class="cl-metrics">
        <span>标的: <b>${m.core_size}</b>${m.short_size?'+'+m.short_size:''}</span>
        <span>原321池: <b>${m.in_321_cnt}</b>(${m.in_321_pct}%)</span>
        <span>组内残差r: <b class="pos-val">+${m.mean_res_r.toFixed(3)}</b></span>
        <span>原始r: <b>+${m.mean_raw_r.toFixed(3)}</b></span>
      </div>
      <div class="sub-pills">
        ${m.sub_ids.map(fid => `<span class="sub-pill">${fid} ${clById[fid].name} (${clById[fid].size})</span>`).join('')}
      </div>
      <div class="cl-reps">${m.reps.map(r => `<span class="${r.in321?'in321':''}">${r.name}</span>`).join('')}</div>
    </div>`;
  }).join('');
  document.querySelectorAll('.m-card').forEach(el => el.addEventListener('click', () => selectMacro(el.dataset.mid)));
}

function selectMacro(mid) {
  selMacroId = mid;
  renderMacroGrid();
  const m = macroById[mid];
  const card = document.getElementById('macro-drill-card');
  card.style.display = 'block';
  document.getElementById('md-title').innerHTML = `<span class="m-id">${m.id}</span>${m.name} · 包含 ${m.sub_ids.length} 个细分集群（点击下方子组查看个股明细）`;
  document.getElementById('md-desc').textContent = m.desc;
  document.getElementById('md-subgrid').innerHTML = m.sub_ids.map(fid => renderSubCardHtml(clById[fid])).join('');
  document.querySelectorAll('#md-subgrid .cl-card').forEach(el => el.addEventListener('click', () => showSubDetail(el.dataset.id)));
  if (!m.sub_ids.includes(selSubId)) selSubId = m.sub_ids[0];
  showSubDetail(selSubId);
}

function renderSubCardHtml(cl) {
  return `<div class="cl-card ${cl.id===selSubId?'selected':''}" data-id="${cl.id}">
    <div class="cl-head">
      <div><span class="cl-id">${cl.id}</span><span class="cl-title" style="font-size:13px;">${cl.name}</span></div>
      <span class="${tagCls(cl.origin_tag)}">${cl.origin_tag}</span>
    </div>
    <div class="cl-metrics">
      <span>成员: <b>${cl.size}</b>${cl.short_size?'+'+cl.short_size:''}</span>
      <span>原321: <b>${cl.in_321_cnt}</b>(${cl.in_321_pct}%)</span>
      <span>残差r: <b class="pos-val">+${cl.mean_res_r.toFixed(3)}</b></span>
      <span>原始r: <b>+${cl.mean_raw_r.toFixed(3)}</b></span>
    </div>
    <div class="cl-reps">${cl.members.slice(0,8).map(m => `<span class="${m.in321?'in321':''}">${m.name}</span>`).join('')}</div>
  </div>`;
}

function showSubDetail(fid) {
  selSubId = fid;
  if (v1Mode === 'macro') {
    document.querySelectorAll('#md-subgrid .cl-card').forEach(el => el.classList.toggle('selected', el.dataset.id === fid));
  } else {
    document.querySelectorAll('#cl-grid .cl-card').forEach(el => el.classList.toggle('selected', el.dataset.id === fid));
  }
  const cl = clById[fid]; if (!cl) return;
  const mid = fToMacro[fid];
  document.getElementById('cl-detail').style.display = 'block';
  document.getElementById('cl-detail-title').innerHTML = `<span class="m-id">${mid}</span><span class="cl-id">${cl.id}</span>${cl.name}（核心 ${cl.size} 只 + 次新 ${cl.short_size} 只，原科技池占 ${cl.in_321_cnt} 只）`;
  document.getElementById('cl-detail-desc').textContent = `所属大阵营：${mid} ${macroById[mid].name} ｜ 组内残差r +${cl.mean_res_r.toFixed(3)} ｜ 原始r +${cl.mean_raw_r.toFixed(3)} ｜ 申万构成：${Object.entries(cl.sw_dist).map(e=>e[0]+'('+e[1]+')').join(' / ')}`;
  document.getElementById('cl-detail-body').innerHTML = cl.members.map(m => `
    <tr>
      <td>${m.code}</td><td><b>${m.name}</b></td><td>${m.sw}</td>
      <td>${m.in321?'<span style="color:var(--primary);font-weight:600;">原321池</span>':'申万扩容'}</td>
      <td>${m.l2 || '-'}</td><td class="num">${m.w}</td>
      <td class="num pos-val">${m.cr!=null?m.cr.toFixed(3):'-'}</td><td class="num">${m.cw!=null?m.cw.toFixed(3):'-'}</td>
      <td class="num">${m.beta!=null?m.beta.toFixed(2):'-'}</td><td class="num">${m.r2!=null?(m.r2*100).toFixed(1)+'%':'-'}</td>
    </tr>
  `).join('');
}

const flatFilters = ['全部', '新增独立赛道', '新增细分拆分', '原池核心集群', '原池强化扩容'];
function renderFlatFilters() {
  document.getElementById('type-filters').innerHTML = flatFilters.map(f => `<button class="pill ${f===activeFlatF?'active':''}" data-f="${f}">${f}</button>`).join('');
  document.querySelectorAll('#type-filters .pill').forEach(b => b.addEventListener('click', () => { activeFlatF = b.dataset.f; renderFlatFilters(); renderFlatGrid(); }));
}
function renderFlatGrid() {
  const list = DATA.clusters.filter(c => activeFlatF === '全部' || c.origin_tag === activeFlatF);
  document.getElementById('cl-grid').innerHTML = list.map(cl => renderSubCardHtml(cl)).join('');
  document.querySelectorAll('#cl-grid .cl-card').forEach(el => el.addEventListener('click', () => showSubDetail(el.dataset.id)));
}

selectMacro('M1');

// TAB 2: Seesaw (Macro vs Sub)
let s2Mode = 'macro';
function renderNegClusters() {
  if (s2Mode === 'macro') {
    const arr = DATA.macro.pairs.filter(p => p.res_r < -0.05);
    document.getElementById('neg-cl-body').innerHTML = arr.map(p => {
      const sCls = p.neg_years === 4 ? 'stab-4' : (p.neg_years === 3 ? 'stab-3' : 'stab-low');
      return `<tr>
        <td><span class="m-id">${p.m1}</span><b>${macroById[p.m1].name}</b> (${macroById[p.m1].core_size})</td>
        <td><span class="m-id">${p.m2}</span><b>${macroById[p.m2].name}</b> (${macroById[p.m2].core_size})</td>
        <td class="num">${fmtR(p.res_r)}</td><td class="num">${fmtR(p.raw_r)}</td>
        <td class="num">${fmtR(p.yearly['2023'])}</td><td class="num">${fmtR(p.yearly['2024'])}</td>
        <td class="num">${fmtR(p.yearly['2025'])}</td><td class="num">${fmtR(p.yearly['2026'])}</td>
        <td><span class="${sCls}">${p.neg_years}/4年负</span></td>
      </tr>`;
    }).join('');
  } else {
    document.getElementById('neg-cl-body').innerHTML = DATA.neg_cluster_pairs.slice(0, 60).map(p => {
      const sCls = p.neg_years === 4 ? 'stab-4' : (p.neg_years === 3 ? 'stab-3' : 'stab-low');
      return `<tr>
        <td><span class="cl-id">${p.c1}</span><b>${clById[p.c1].name}</b> <span style="color:var(--muted);">(${fToMacro[p.c1]})</span></td>
        <td><span class="cl-id">${p.c2}</span><b>${clById[p.c2].name}</b> <span style="color:var(--muted);">(${fToMacro[p.c2]})</span></td>
        <td class="num">${fmtR(p.res_r)}</td><td class="num">${fmtR(p.raw_r)}</td>
        <td class="num">${fmtR(p.yearly['2023'])}</td><td class="num">${fmtR(p.yearly['2024'])}</td>
        <td class="num">${fmtR(p.yearly['2025'])}</td><td class="num">${fmtR(p.yearly['2026'])}</td>
        <td><span class="${sCls}">${p.neg_years}/4年负</span></td>
      </tr>`;
    }).join('');
  }
}
document.querySelectorAll('[data-s2]').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('[data-s2]').forEach(x => x.classList.remove('active'));
  b.classList.add('active'); s2Mode = b.dataset.s2; renderNegClusters();
}));
renderNegClusters();

let pm = 'neg_res';
function renderPairs() {
  const hideAH = document.getElementById('chk-ah').checked;
  const stab = document.getElementById('chk-stab').checked;
  let arr = pm === 'neg_res' ? DATA.top_neg_res_pairs : (pm === 'pos_raw' ? DATA.top_pos_raw_pairs : DATA.top_pos_res_pairs);
  if (hideAH) arr = arr.filter(x => !x.same_ah);
  if (stab && pm === 'neg_res') arr = arr.filter(x => x.neg_yrs >= 3);
  document.getElementById('pair-body').innerHTML = arr.map(p => `
    <tr>
      <td><b>${p.n1}</b> <span style="color:var(--muted);font-size:11px;">${p.c1}</span></td>
      <td><span class="m-id" style="font-size:10px;padding:1px 5px;">${fToMacro[p.cl1]||'-'}</span><span class="cl-id">${p.cl1}</span></td>
      <td><b>${p.n2}</b> <span style="color:var(--muted);font-size:11px;">${p.c2}</span></td>
      <td><span class="m-id" style="font-size:10px;padding:1px 5px;">${fToMacro[p.cl2]||'-'}</span><span class="cl-id">${p.cl2}</span></td>
      <td class="num">${p.ov}</td><td class="num">${fmtR(p.res_r)}</td><td class="num">${fmtR(p.raw_r)}</td>
      <td class="num">${fmtR(p.yr_res['2023'])}</td><td class="num">${fmtR(p.yr_res['2024'])}</td>
      <td class="num">${fmtR(p.yr_res['2025'])}</td><td class="num">${fmtR(p.yr_res['2026'])}</td>
    </tr>
  `).join('');
}
document.querySelectorAll('[data-pm]').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('[data-pm]').forEach(x => x.classList.remove('active'));
  b.classList.add('active'); pm = b.dataset.pm; renderPairs();
}));
document.getElementById('chk-ah').addEventListener('change', renderPairs);
document.getElementById('chk-stab').addEventListener('change', renderPairs);
renderPairs();

// TAB 3: Heatmap (8x8 default, 24x24 toggle)
function hmCol(v, isRaw) {
  if (v >= 0.999) return { bg: '#f1f5f9', fg: '#94a3b8' };
  if (isRaw) {
    const t = Math.max(0, Math.min(1, (v - 0.30) / 0.55));
    return { bg: `rgb(${Math.round(255-t*35)},${Math.round(250-t*170)},${Math.round(245-t*185)})`, fg: t>0.55?'#fff':'#0f172a' };
  }
  if (v >= 0) {
    const t = Math.min(1, v / 0.50);
    return { bg: `rgb(255,${Math.round(245-t*165)},${Math.round(245-t*175)})`, fg: t>0.6?'#fff':'#0f172a' };
  }
  const t = Math.min(1, Math.abs(v) / 0.65);
  return { bg: `rgb(${Math.round(240-t*215)},${Math.round(253-t*125)},${Math.round(250-t*130)})`, fg: t>0.55?'#fff':'#0f172a' };
}
function renderHM(mode) {
  const isMacro = mode.startsWith('m_');
  const isRaw = mode.endsWith('_raw');
  const src = isMacro ? DATA.macro.matrix : DATA.cluster_matrix;
  const mat = isRaw ? src.raw : src.res;
  let h = `<table class="hm-table ${isMacro?'':'compact'}"><thead><tr><th class="row-hdr">${isMacro?'8 大投研阵营':'24 细分集群'}</th>`
        + src.ids.map((id,i)=>`<th title="${id} ${src.names[i]}">${id}${isMacro?'<br><span style="font-weight:400;font-size:10px;color:#64748b;">'+src.names[i].slice(0,4)+'</span>':''}</th>`).join('') + '</tr></thead><tbody>';
  mat.forEach((row, i) => {
    h += `<tr><th class="row-hdr">${src.ids[i]} ${src.names[i]}</th>`;
    row.forEach((v, j) => {
      const c = hmCol(v, isRaw);
      h += `<td style="background:${c.bg};color:${c.fg};" title="${src.ids[i]} ${src.names[i]} × ${src.ids[j]} ${src.names[j]} = ${v.toFixed(3)}">${i===j?'1.00':v.toFixed(2)}</td>`;
    });
    h += '</tr>';
  });
  document.getElementById('hm-box').innerHTML = h + '</tbody></table>';
}
document.querySelectorAll('[data-hm]').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('[data-hm]').forEach(x => x.classList.remove('active'));
  b.classList.add('active'); renderHM(b.dataset.hm);
}));
renderHM('m_res');

// TAB 4: Lookup
document.getElementById('dl-all').innerHTML = DATA.stock_index.map(s => `<option value="${s.name} (${s.code})"></option>`).join('');
const qEx = ['中际旭创', '中微公司', '指南针', '京东方A', '容大感光', '优刻得-W', '通宇通讯', '长亮科技', '江波龙', '德赛西威'];
document.getElementById('q-tags').innerHTML = qEx.map(n => `<span class="qtag" data-q="${n}">${n}</span>`).join('');
document.querySelectorAll('.qtag').forEach(el => el.addEventListener('click', () => { document.getElementById('q-input').value = el.dataset.q; doQ(el.dataset.q); }));
function doQ(q) {
  const t = (q||'').trim().toLowerCase(); if (!t) return;
  const hit = DATA.stock_index.find(s => `${s.name} (${s.code})`.toLowerCase()===t || s.code.toLowerCase()===t || s.name.toLowerCase()===t)
           || DATA.stock_index.find(s => s.name.toLowerCase().includes(t) || s.code.toLowerCase().includes(t));
  if (!hit) return;
  const mid = fToMacro[hit.cl];
  const m = document.getElementById('q-meta'); m.style.display = 'block';
  m.innerHTML = `<b>${hit.name} (${hit.code})</b> ｜ 申万：${hit.sw} ｜ 来源：${hit.in321?'原321科技池':'申万扩容'} ｜ 大阵营：${mid?`<span class="m-id">${mid}</span><b>${macroById[mid].name}</b>`:'样本不足'} ｜ 细分：<span class="cl-id">${hit.cl}</span><b>${clById[hit.cl]?clById[hit.cl].name:'样本不足'}</b> ｜ 有效周：${hit.w} ｜ Beta：${hit.beta!=null?hit.beta.toFixed(2):'-'} ｜ R²：${hit.r2!=null?(hit.r2*100).toFixed(1)+'%':'-'}`;
  const peers = DATA.stock_peers[hit.code];
  const tb = document.getElementById('q-tables');
  if (!peers) { tb.style.display = 'none'; return; }
  tb.style.display = 'grid';
  const rfn = arr => arr.map(p => {
    const pm = fToMacro[p[3]] || '-';
    return `<tr><td>${p[0]}</td><td><b>${p[1]}</b></td><td><span class="m-id" style="font-size:10px;padding:1px 5px;">${pm}</span></td><td><span class="cl-id">${p[3]}</span></td><td class="num">${fmtR(p[4])}</td><td class="num">${fmtR(p[5])}</td><td class="num">${p[6]}</td></tr>`;
  }).join('');
  document.getElementById('q-pos').innerHTML = rfn(peers.pos);
  document.getElementById('q-neg').innerHTML = rfn(peers.neg);
}
document.getElementById('q-input').addEventListener('input', e => doQ(e.target.value));
doQ('中际旭创');
</script>
</body>
</html>
"""


def main():
    data = json.loads((DATA_DIR / "analysis_full_results.json").read_text(encoding="utf-8"))
    for cl in data["clusters"]:
        nm, mid, tag = CLUSTER_META[cl["id"]]
        cl["name"] = nm
        cl["macro_id"] = mid
        cl["origin_tag"] = tag
    data["cluster_matrix"]["names"] = [CLUSTER_META[cid][0] for cid in data["cluster_matrix"]["ids"]]
    data["macro"] = compute_macro_analytics(data)
    (DATA_DIR / "analysis_full_results.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    html = HTML_TEMPLATE.replace("__DATA_JSON__", json.dumps(data, ensure_ascii=False))
    HTML_OUT.write_text(html, encoding="utf-8")
    print(f"Updated 2-level HTML dashboard: {HTML_OUT} ({len(html) / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
