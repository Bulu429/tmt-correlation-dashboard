"""Add Tab 7 (Hard-Tech Pullback Scenarios: < -2%, moderate -3%~-2%, pure rotation, 2026 YTD)
to tmt_correlation_2023_2026_full_1062.html.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
HTML_OUT = BASE_DIR / "tmt_correlation_2023_2026_full_1062.html"

SW_NAMES = {
    "801010.SI": "农林牧渔", "801030.SI": "基础化工", "801040.SI": "钢铁",
    "801050.SI": "有色金属", "801110.SI": "家用电器", "801120.SI": "食品饮料",
    "801130.SI": "纺织服饰", "801140.SI": "轻工制造", "801150.SI": "医药生物",
    "801160.SI": "公用事业", "801170.SI": "交通运输", "801180.SI": "房地产",
    "801200.SI": "商贸零售", "801210.SI": "社会服务", "801230.SI": "综合",
    "801710.SI": "建筑材料", "801720.SI": "建筑装饰", "801730.SI": "电力设备",
    "801740.SI": "国防军工", "801760.SI": "传媒",     "801780.SI": "银行",
    "801790.SI": "非银金融", "801880.SI": "汽车",     "801890.SI": "机械设备",
    "801950.SI": "煤炭",     "801960.SI": "石油石化", "801970.SI": "环保",
    "801980.SI": "美容护理",
    "000922.CSI": "中证红利", "000300.SH": "沪深300", "000852.SH": "中证1000",
}


def main():
    data = json.loads((DATA_DIR / "analysis_full_results.json").read_text(encoding="utf-8"))
    df_tmt = pd.read_csv(DATA_DIR / "wind_weekly_1062_close.csv", index_col=0, parse_dates=True).sort_index()
    df_orig_idx = pd.read_csv(BASE_DIR.parent / "correlation_2023_2026/data/wind_weekly_close.csv", index_col=0, parse_dates=True).sort_index()
    df_sw = pd.read_csv(DATA_DIR / "wind_weekly_sw_indices.csv", index_col=0, parse_dates=True).sort_index()

    stock_codes = [s["code"] for s in data["stock_index"]]
    px = df_tmt[[c for c in stock_codes if c in df_tmt.columns]].apply(pd.to_numeric, errors="coerce")
    px[px <= 0] = np.nan

    a_cols = [c for c in px.columns if not c.endswith(".HK")]
    a_diff = px[a_cols].diff()
    active_a = px[a_cols].notna() & px[a_cols].shift(1).notna()
    zf = ((a_diff == 0) & active_a).sum(axis=1) / active_a.sum(axis=1).replace(0, np.nan)
    hols = zf[zf > 0.80].index.tolist()

    px_c = px.drop(index=hols)
    ret_tmt = px_c.pct_change(fill_method=None)
    for c in ret_tmt.columns:
        fv = px_c[c].first_valid_index()
        if fv is not None and fv > pd.Timestamp("2023-02-01"):
            vd = ret_tmt[c].dropna().index
            if len(vd) > 2:
                ret_tmt.loc[vd[:2], c] = np.nan
    ret_tmt = ret_tmt.iloc[1:].clip(-0.60, 1.20)

    all_a = pd.to_numeric(df_orig_idx["881001.WI"], errors="coerce").drop(index=hols).pct_change().iloc[1:]
    ret_sw = df_sw.apply(pd.to_numeric, errors="coerce").drop(index=hols).pct_change().iloc[1:]

    cl_by_id = {c["id"]: c for c in data["clusters"]}
    macro_groups = data["macro"]["groups"]
    m_raw = {}
    for m in macro_groups:
        codes = [x["code"] for fid in m["sub_ids"] for x in cl_by_id[fid]["members"] if x["core"]]
        m_raw[m["id"]] = ret_tmt[codes].mean(axis=1)

    hard = (m_raw["M1"] + m_raw["M2"] + m_raw["M3"]) / 3.0
    dates = ret_tmt.index
    base_26 = dates[dates < dates[dates.year == 2026][0]][-1]

    # Build candidate series: 31 SW/style + M4..M8
    cands = [(c, SW_NAMES[c], "非TMT行业" if c.endswith(".SI") else "风格宽基", ret_sw[c]) for c in SW_NAMES if c in ret_sw.columns]
    for m in macro_groups:
        if m["id"] in ("M4", "M5", "M6", "M7", "M8"):
            cands.append((m["id"], f"{m['id']} {m['name']}", "TMT内部", m_raw[m["id"]]))

    # Downside beta (on all weeks where hard < 0)
    down_all = hard < 0
    x_down = hard[down_all].values
    xm = x_down.mean()
    vx = float(np.sum((x_down - xm) ** 2))

    scenarios = {
        "lt_neg2": {
            "title": "情景 A：硬科技周跌 > 2%（全部周）",
            "mask": hard < -0.02,
        },
        "mod_2_3": {
            "title": "情景 B：硬科技温和回调（-3% ≤ 跌幅 < -2%）",
            "mask": (hard >= -0.03) & (hard < -0.02),
        },
        "pure_rot": {
            "title": "情景 C：纯风格切换（硬科技 < -2% 且 万得全A > -0.5%）",
            "mask": (hard < -0.02) & (all_a > -0.005),
        },
        "y2026_lt2": {
            "title": "情景 D：2026 年内硬科技周跌 > 2%",
            "mask": (hard < -0.02) & (hard.index.year == 2026),
        },
    }

    payload = {}
    for skey, sinfo in scenarios.items():
        mask = sinfo["mask"]
        n_w = int(mask.sum())
        hard_mean = round(float(hard[mask].mean() * 100.0), 2) if n_w else 0.0
        alla_mean = round(float(all_a[mask].mean() * 100.0), 2) if n_w else 0.0
        rows = []
        for code, name, kind, ser in cands:
            sub = ser[mask].dropna()
            if len(sub) == 0:
                continue
            y_down = ser[down_all].values
            beta_down = float(np.sum((x_down - xm) * (y_down - y_down.mean())) / vx)
            nav = (1.0 + ser.fillna(0.0)).cumprod() * 100.0
            ytd = float((nav.iloc[-1] / nav.loc[base_26] - 1.0) * 100.0)
            r4w = float((nav.iloc[-1] / nav.iloc[-5] - 1.0) * 100.0)
            rows.append({
                "code": code, "name": name, "kind": kind,
                "mean": round(float(sub.mean() * 100.0), 2),
                "median": round(float(sub.median() * 100.0), 2),
                "win": round(float((sub > 0).mean() * 100.0), 1),
                "beat": round(float((sub > hard.loc[sub.index]).mean() * 100.0), 1),
                "beta_down": round(beta_down, 2),
                "ytd": round(ytd, 1),
                "r4w": round(r4w, 1),
            })
        rows.sort(key=lambda x: x["mean"], reverse=True)
        payload[skey] = {
            "title": sinfo["title"],
            "n_weeks": n_w,
            "hard_mean": hard_mean,
            "alla_mean": alla_mean,
            "rows": rows,
        }
        print(f"\n=== {sinfo['title']} | n={n_w}周 | 硬科技均:{hard_mean:+.2f}% | 全A均:{alla_mean:+.2f}% ===")
        for r in rows[:8]:
            print(f"  {r['name']:<16} ({r['kind']}) | 均:{r['mean']:+5.2f}% 中位:{r['median']:+5.2f}% | 上涨胜率:{r['win']:4.1f}% | 下行β:{r['beta_down']:+.2f} | 26YTD:{r['ytd']:+5.1f}%")

    # Inject Tab 7 into HTML
    html = HTML_OUT.read_text(encoding="utf-8")
    tab7_btn = '<button class="tab-btn" data-tab="t7">7. 硬科技回调情景检验（跌&gt;2%）</button>'
    tab7_section = """
  <!-- TAB 7 -->
  <section id="t7" class="panel">
    <div class="card">
      <h2>硬科技回调情景检验：到底什么在涨？（全市场 28 行业 + 风格宽基 + TMT 内部 M4–M8）</h2>
      <div class="filter-bar">
        <button class="pill active" data-sc="lt_neg2">情景 A：硬科技跌 &gt; 2%（全部）</button>
        <button class="pill" data-sc="mod_2_3">情景 B：温和回调（-3% ~ -2%）</button>
        <button class="pill" data-sc="pure_rot">情景 C：纯风格切换（硬&lt;-2% 且 全A&gt;-0.5%）</button>
        <button class="pill" data-sc="y2026_lt2">情景 D：仅看 2026 年内（硬&lt;-2%）</button>
      </div>
      <div id="t7-summary" class="callout"></div>
      <div class="scroll-box" style="max-height:600px;">
        <table>
          <thead>
            <tr>
              <th>排名</th><th>行业 / 阵营</th><th>类别</th>
              <th class="num">情景周均收益</th><th class="num">周中位收益</th>
              <th class="num">上涨胜率(收红)</th><th class="num">跑赢硬科技胜率</th>
              <th class="num">下行 Beta (β⁻)</th><th class="num">2026 YTD</th><th class="num">近4周</th>
            </tr>
          </thead>
          <tbody id="t7-body"></tbody>
        </table>
      </div>
    </div>
  </section>"""

    tab7_js = f"""
// TAB 7: Downside Scenarios
const T7_DATA = {json.dumps(payload, ensure_ascii=False)};
function renderT7(skey) {{
  const sc = T7_DATA[skey];
  if (!sc) return;
  const posCnt = sc.rows.filter(r => r.mean > 0).length;
  document.getElementById('t7-summary').innerHTML =
    `<b>${{sc.title}}</b> ｜ 命中周数：<b>${{sc.n_weeks}} 周</b> ｜ 期间硬科技(M1~3)周均：<b>${{sc.hard_mean > 0 ? '+' : ''}}${{sc.hard_mean.toFixed(2)}}%</b> ｜ 同期万得全A周均：<b>${{sc.alla_mean > 0 ? '+' : ''}}${{sc.alla_mean.toFixed(2)}}%</b> ｜ 平均收益为正的行业/阵营：<b>${{posCnt}} / ${{sc.rows.length}}</b> 个`;
  document.getElementById('t7-body').innerHTML = sc.rows.map((r, i) => {{
    const bg = r.mean > 0 ? 'background:#f0fdf4;' : (r.kind === 'TMT内部' ? 'background:#fffbeb;' : '');
    const mCls = r.mean > 0 ? 'pos-val' : 'neg-val';
    return `<tr style="${{bg}}">
      <td>${{i + 1}}</td>
      <td><b>${{r.name}}</b> <span style="color:#64748b;font-size:10.5px;">${{r.code}}</span></td>
      <td>${{r.kind}}</td>
      <td class="num ${{mCls}}">${{r.mean > 0 ? '+' : ''}}${{r.mean.toFixed(2)}}%</td>
      <td class="num">${{r.median > 0 ? '+' : ''}}${{r.median.toFixed(2)}}%</td>
      <td class="num"><b>${{r.win.toFixed(1)}}%</b></td>
      <td class="num">${{r.beat.toFixed(1)}}%</td>
      <td class="num">${{r.beta_down > 0 ? '+' : ''}}${{r.beta_down.toFixed(2)}}</td>
      <td class="num ${{r.ytd > 0 ? 'pos-val' : 'neg-val'}}">${{r.ytd > 0 ? '+' : ''}}${{r.ytd.toFixed(1)}}%</td>
      <td class="num ${{r.r4w > 0 ? 'pos-val' : 'neg-val'}}">${{r.r4w > 0 ? '+' : ''}}${{r.r4w.toFixed(1)}}%</td>
    </tr>`;
  }}).join('');
}}
document.querySelectorAll('[data-sc]').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('[data-sc]').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  renderT7(b.dataset.sc);
}}));
renderT7('lt_neg2');
"""

    if 'data-tab="t7"' not in html:
        html = html.replace(
            '<button class="tab-btn" data-tab="t6">6. 跨行业对冲（全A去Beta · TMT vs 非TMT）</button>',
            '<button class="tab-btn" data-tab="t6">6. 跨行业对冲（全A去Beta · TMT vs 非TMT）</button>\n    ' + tab7_btn,
        )
        html = html.replace("\n</div>\n<script>", "\n" + tab7_section + "\n</div>\n<script>")
        html = html.replace("\n</script>", "\n" + tab7_js + "\n</script>")
        HTML_OUT.write_text(html, encoding="utf-8")
        print("\nInjected Tab 7 into HTML dashboard successfully!")


if __name__ == "__main__":
    main()
