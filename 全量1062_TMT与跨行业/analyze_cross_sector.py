"""Cross-Sector Market-Neutral Correlation Analysis (Benchmark: Wind All-A 881001.WI).
Compares TMT M1-M8 against 28 non-TMT SW L1 industries + CSI Dividend / CSI 300 / CSI 1000.
Also injects Tab 6 directly into tmt_correlation_2023_2026_full_1062.html.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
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


def regress_resid(y: pd.Series, x: pd.Series):
    m = y.notna() & x.notna()
    xv, yv = x[m].values, y[m].values
    xm, ym = xv.mean(), yv.mean()
    beta = float(np.sum((xv - xm) * (yv - ym)) / np.sum((xv - xm) ** 2))
    eps = pd.Series(np.nan, index=y.index)
    eps.loc[m] = yv - (ym - beta * xm + beta * xv)
    return eps, round(beta, 3)


def main():
    data = json.loads((DATA_DIR / "analysis_full_results.json").read_text(encoding="utf-8"))
    df_tmt = pd.read_csv(DATA_DIR / "wind_weekly_1062_close.csv", index_col=0, parse_dates=True).sort_index()
    df_orig_idx = pd.read_csv(BASE_DIR.parent / "correlation_2023_2026/data/wind_weekly_close.csv", index_col=0, parse_dates=True).sort_index()
    df_sw = pd.read_csv(DATA_DIR / "wind_weekly_sw_indices.csv", index_col=0, parse_dates=True).sort_index()

    stock_codes = [s["code"] for s in data["stock_index"]]
    px = df_tmt[[c for c in stock_codes if c in df_tmt.columns]].apply(pd.to_numeric, errors="coerce")
    px[px <= 0] = np.nan

    # Drop A-share full-week holidays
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
    m_ids = [m["id"] for m in macro_groups]
    m_names = {m["id"]: m["name"] for m in macro_groups}

    # Build M1-M8 raw returns & All-A residuals
    m_raw = {}
    m_res_a = {}
    m_beta_a = {}
    for m in macro_groups:
        codes = [x["code"] for fid in m["sub_ids"] for x in cl_by_id[fid]["members"] if x["core"]]
        ser = ret_tmt[codes].mean(axis=1)
        m_raw[m["id"]] = ser
        m_res_a[m["id"]], m_beta_a[m["id"]] = regress_resid(ser, all_a)

    hard_raw = (m_raw["M1"] + m_raw["M2"] + m_raw["M3"]) / 3.0
    hard_res_a, hard_beta_a = regress_resid(hard_raw, all_a)

    # Build SW/style raw returns & All-A residuals
    sw_codes = [c for c in SW_NAMES.keys() if c in ret_sw.columns]
    sw_res_a = {}
    sw_beta_a = {}
    for c in sw_codes:
        sw_res_a[c], sw_beta_a[c] = regress_resid(ret_sw[c], all_a)

    # 1. M1-M8 internal correlation matrix (All-A neutral)
    m_res_df = pd.DataFrame(m_res_a)[m_ids]
    m_internal_all_a = m_res_df.corr()

    print("=== 1. TMT M1-M8 INTERNAL CORRELATION (ALL-A 881001.WI MARKET-NEUTRAL) ===")
    print(m_internal_all_a.round(3).to_string())

    # 2. Cross-sector correlation: M1-M8 + HardTech vs 31 non-TMT indices
    dates = ret_tmt.index
    base_26 = dates[dates < dates[dates.year == 2026][0]][-1]
    hard_down_mask = hard_raw < -0.03  # 49 weeks of hard-tech drawdown > 3%
    hard_under_mask = hard_res_a < -0.015  # weeks where hard-tech underperforms All-A by > 1.5%
    years = [2023, 2024, 2025, 2026]

    rows = []
    # Include M4 as reference row too!
    candidates = [(c, SW_NAMES[c], ret_sw[c], sw_res_a[c], sw_beta_a[c], "非TMT行业" if c.endswith(".SI") else "风格宽基") for c in sw_codes]
    candidates.append(("M4_REF", "M4 AI软件(参照)", m_raw["M4"], m_res_a["M4"], m_beta_a["M4"], "TMT内部参照"))

    for code, name, raw_s, res_s, beta_a, kind in candidates:
        r_res_hard = float(res_s.corr(hard_res_a))
        r_raw_hard = float(raw_s.corr(hard_raw))
        r_m1 = float(res_s.corr(m_res_a["M1"]))
        r_m2 = float(res_s.corr(m_res_a["M2"]))
        r_m3 = float(res_s.corr(m_res_a["M3"]))
        r_m4 = float(res_s.corr(m_res_a["M4"]))
        r_all_m = {mid: round(float(res_s.corr(m_res_a[mid])), 3) for mid in m_ids}
        r_raw_m = {mid: round(float(raw_s.corr(m_raw[mid])), 3) for mid in m_ids}

        yr_res = {str(y): round(float(res_s[res_s.index.year == y].corr(hard_res_a[hard_res_a.index.year == y])), 3) for y in years}
        neg_yrs = sum(1 for v in yr_res.values() if v < -0.15)

        # Conditional performance during HardTech crash weeks (<-3%)
        down_mean = float(raw_s[hard_down_mask].mean() * 100.0)
        down_win = float((raw_s[hard_down_mask] > 0).mean() * 100.0)
        down_beat = float((raw_s[hard_down_mask] > hard_raw[hard_down_mask]).mean() * 100.0)

        # Conditional performance during HardTech underperformance weeks (hard_res_a < -1.5%)
        under_mean = float(raw_s[hard_under_mask].mean() * 100.0)
        under_win = float((raw_s[hard_under_mask] > 0).mean() * 100.0)

        # 2026 YTD, 12W, 4W
        nav = (1.0 + raw_s.fillna(0.0)).cumprod() * 100.0
        ytd = float((nav.iloc[-1] / nav.loc[base_26] - 1.0) * 100.0)
        r12w = float((nav.iloc[-1] / nav.iloc[-13] - 1.0) * 100.0)
        r4w = float((nav.iloc[-1] / nav.iloc[-5] - 1.0) * 100.0)

        rows.append({
            "code": code, "name": name, "kind": kind, "beta_all_a": beta_a,
            "res_hard": round(r_res_hard, 3), "raw_hard": round(r_raw_hard, 3),
            "res_m1": round(r_m1, 3), "res_m2": round(r_m2, 3), "res_m3": round(r_m3, 3), "res_m4": round(r_m4, 3),
            "res_by_m": r_all_m, "raw_by_m": r_raw_m,
            "yr_res_hard": yr_res, "neg_yrs": neg_yrs,
            "down_mean": round(down_mean, 2), "down_win": round(down_win, 1), "down_beat": round(down_beat, 1),
            "under_mean": round(under_mean, 2), "under_win": round(under_win, 1),
            "ytd_2026": round(ytd, 1), "r12w": round(r12w, 1), "r4w": round(r4w, 1),
        })

    rows.sort(key=lambda x: x["res_hard"])

    print(f"\n=== 2. TOP TRUE NEGATIVE-CORRELATED SECTORS vs HARD-TECH (M1~M3), ALL-A NEUTRAL (n_down={int(hard_down_mask.sum())}w) ===")
    for r in rows[:15]:
        print(f"  {r['name']:<10} ({r['code']:<10}) | 去全A残差:{r['res_hard']:+.3f} (M1:{r['res_m1']:+.2f} M2:{r['res_m2']:+.2f} M3:{r['res_m3']:+.2f}) | "
              f"原始:{r['raw_hard']:+.3f} | {r['neg_yrs']}/4年负 | 硬跌>3%周均:{r['down_mean']:+5.2f}% 胜率:{r['down_win']:4.1f}% | "
              f"26YTD:{r['ytd_2026']:+5.1f}% 4W:{r['r4w']:+5.1f}%")

    print("\n=== 3. MOST POSITIVE-CORRELATED NON-TMT SECTORS vs HARD-TECH (同涨同跌) ===")
    for r in rows[-6:][::-1]:
        print(f"  {r['name']:<10} ({r['code']:<10}) | 去全A残差:{r['res_hard']:+.3f} | 原始:{r['raw_hard']:+.3f} | 硬跌>3%周均:{r['down_mean']:+5.2f}% 胜率:{r['down_win']:4.1f}% | 26YTD:{r['ytd_2026']:+5.1f}%")

    # Save CSV
    pd.DataFrame([{
        "代码": r["code"], "行业/指数": r["name"], "类别": r["kind"], "对全ABeta": r["beta_all_a"],
        "去全A残差_vs硬科技": r["res_hard"], "原始相关_vs硬科技": r["raw_hard"],
        "vs_M1海外算力": r["res_m1"], "vs_M2国产设备制造": r["res_m2"], "vs_M3设计芯片": r["res_m3"], "vs_M4软件": r["res_m4"],
        "2023": r["yr_res_hard"]["2023"], "2024": r["yr_res_hard"]["2024"],
        "2025": r["yr_res_hard"]["2025"], "2026": r["yr_res_hard"]["2026"], "负相关年数": r["neg_yrs"],
        "硬科技大跌周均收益%": r["down_mean"], "硬科技大跌周上涨胜率%": r["down_win"],
        "2026_YTD%": r["ytd_2026"], "近12周%": r["r12w"], "近4周%": r["r4w"],
    } for r in rows]).to_csv(EXPORT_DIR / "cross_sector_all_a_neutral.csv", index=False, encoding="utf-8-sig")

    # Inject Tab 6 into HTML dashboard
    html = HTML_OUT.read_text(encoding="utf-8")

    def hm_cell(v):
        if v >= 0:
            t = min(1.0, v / 0.55)
            bg = f"rgb(255,{round(245-t*165)},{round(245-t*175)})"
            fg = "#fff" if t > 0.6 else "#0f172a"
        else:
            t = min(1.0, abs(v) / 0.65)
            bg = f"rgb({round(240-t*215)},{round(253-t*125)},{round(250-t*130)})"
            fg = "#fff" if t > 0.55 else "#0f172a"
        return f"<td style='background:{bg};color:{fg};'>{v:+.2f}</td>"

    # Build 8x8 internal All-A table
    m_int_hdr = "".join(f"<th>{mid}<br><span style='font-weight:400;font-size:10px;color:#64748b;'>{m_names[mid][:4]}</span></th>" for mid in m_ids)
    m_int_rows = ""
    for r_id in m_ids:
        cells = "".join(
            "<td style='background:#f1f5f9;color:#94a3b8;'>1.00</td>" if r_id == c_id else hm_cell(float(m_internal_all_a.loc[r_id, c_id]))
            for c_id in m_ids
        )
        m_int_rows += f"<tr><th class='row-hdr'>{r_id} {m_names[r_id]} (β={m_beta_a[r_id]:.2f})</th>{cells}</tr>"

    # Build main cross-sector ranking table
    cs_rows_html = ""
    for r in rows:
        s_cls = "stab-4" if r["neg_yrs"] == 4 else ("stab-3" if r["neg_yrs"] == 3 else "stab-low")
        row_bg = " style='background:#fffbeb;'" if r["code"] == "M4_REF" else ""
        cs_rows_html += (
            f"<tr{row_bg}><td><b>{r['name']}</b> <span style='color:#64748b;font-size:10.5px;'>{r['code']}</span></td>"
            f"<td>{r['kind']}</td><td class='num'>{r['beta_all_a']:.2f}</td>"
            f"<td class='num {'neg-val' if r['res_hard']<=-0.2 else ('pos-val' if r['res_hard']>=0.2 else '')}'>{r['res_hard']:+.3f}</td>"
            f"<td class='num'>{r['raw_hard']:+.3f}</td>"
            f"{hm_cell(r['res_m1'])}{hm_cell(r['res_m2'])}{hm_cell(r['res_m3'])}{hm_cell(r['res_m4'])}"
            f"<td class='num'>{r['yr_res_hard']['2023']:+.2f}</td><td class='num'>{r['yr_res_hard']['2024']:+.2f}</td>"
            f"<td class='num'>{r['yr_res_hard']['2025']:+.2f}</td><td class='num'>{r['yr_res_hard']['2026']:+.2f}</td>"
            f"<td><span class='{s_cls}'>{r['neg_yrs']}/4年负</span></td>"
            f"<td class='num {'pos-val' if r['down_mean']>0 else 'neg-val'}'>{r['down_mean']:+.2f}%</td>"
            f"<td class='num'><b>{r['down_win']:.1f}%</b></td>"
            f"<td class='num {'pos-val' if r['ytd_2026']>0 else 'neg-val'}'>{r['ytd_2026']:+.1f}%</td>"
            f"<td class='num {'pos-val' if r['r4w']>0 else 'neg-val'}'>{r['r4w']:+.1f}%</td></tr>"
        )

    tab6_html = f"""
  <!-- TAB 6 -->
  <section id="t6" class="panel">
    <div class="card">
      <h2>全市场跨行业对冲排行（剔除「万得全A 881001.WI」Beta · 2023–2026 周频）</h2>
      <div class="callout">
        <b>为什么用「万得全A」做基准？</b>剔除外部全市场大盘 Beta，彻底消除“池内均值约束”，测出的是<b>真正的跨行业负相关对冲能力</b>。右侧同时给出过去 4 年 <b>49 个硬科技大跌周（M1~M3 &lt; -3%）</b>中各行业的<b>真实平均周收益</b>与<b>上涨胜率</b>（黄底为 TMT 内部 M4 软件参照）。
      </div>
      <div class="scroll-box" style="max-height:600px;">
        <table class="hm-table" style="width:100%;font-size:11.5px;">
          <thead>
            <tr>
              <th class="row-hdr">行业 / 风格指数</th><th>类别</th><th class="num">全A β</th>
              <th class="num">去全A残差<br>(vs硬科技)</th><th class="num">原始相关<br>(vs硬科技)</th>
              <th>vs M1<br>海外算力</th><th>vs M2<br>设备制造</th><th>vs M3<br>设计芯片</th><th>vs M4<br>AI软件</th>
              <th class="num">2023</th><th class="num">2024</th><th class="num">2025</th><th class="num">2026</th><th>稳定性</th>
              <th class="num">硬跌&gt;3%周<br>均收益</th><th class="num">硬跌&gt;3%周<br>上涨胜率</th>
              <th class="num">26 YTD</th><th class="num">近4周</th>
            </tr>
          </thead>
          <tbody>{cs_rows_html}</tbody>
        </table>
      </div>
    </div>
    <div class="card">
      <h2>TMT 8 大阵营内部真实相关性矩阵（剔除「万得全A」Beta，无池内均值约束）</h2>
      <p class="desc">剔除大盘 Beta 后，M1/M2 与 M4 接近零相关（+0.04 ~ +0.08，相互独立），而非人工约束下的 -0.7；真正与 M1/2/3 形成跨市场负相关对冲的是上方表格里的银行、煤炭、公用事业、红利、石油石化、交运等低 Beta 防御/价值行业。</p>
      <div class="hm-wrap">
        <table class="hm-table">
          <thead><tr><th class="row-hdr">8 大阵营（对全A β）</th>{m_int_hdr}</tr></thead>
          <tbody>{m_int_rows}</tbody>
        </table>
      </div>
    </div>
  </section>"""

    if 'data-tab="t6"' not in html:
        html = html.replace(
            '<button class="tab-btn" data-tab="t5">5. 8大阵营走势与高低切监控</button>',
            '<button class="tab-btn" data-tab="t5">5. 8大阵营走势与高低切监控</button>\n    <button class="tab-btn" data-tab="t6">6. 跨行业对冲（全A去Beta · TMT vs 非TMT）</button>',
        )
        html = html.replace("\n</div>\n<script>", "\n" + tab6_html + "\n</div>\n<script>")
        HTML_OUT.write_text(html, encoding="utf-8")
        print("Injected Tab 6 into HTML dashboard successfully!")


if __name__ == "__main__":
    main()
