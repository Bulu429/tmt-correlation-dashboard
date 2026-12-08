"""Dynamic Market-Cap-Weighted vs Equal-Weighted Analysis for M1-M8 (2023-2026, 100% Wind).
Adds Tab 8 to tmt_correlation_2023_2026_full_1062.html and exports CSV comparison.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
HTML_OUT = BASE_DIR / "tmt_correlation_2023_2026_full_1062.html"
CHART_CAPW = BASE_DIR / "macro_capw_vs_eqw_2026.png"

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
    df_mv = pd.read_csv(DATA_DIR / "wind_mv_1062.csv", encoding="utf-8-sig")

    mv_map = {}
    for _, r in df_mv.iterrows():
        c = str(r["code"]).strip()
        v = pd.to_numeric(r["mv_yi"], errors="coerce")
        if pd.notna(v) and v > 0:
            # Convert HKD market cap to approximate CNY (0.92) for consistent RMB weighting
            mv_map[c] = float(v) * (0.92 if c.endswith(".HK") else 1.0)

    stock_codes = [s["code"] for s in data["stock_index"]]
    name_map = {s["code"]: s["name"] for s in data["stock_index"]}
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
    px_lag = px_c.shift(1).iloc[1:]  # lagged price at t-1 for zero look-ahead cap weights

    # Reconstruct constant synthetic shares (q_i = MV_latest / P_latest)
    latest_px = px_c.iloc[-1]
    shares = {}
    for c in stock_codes:
        if c in mv_map and c in latest_px and pd.notna(latest_px[c]) and latest_px[c] > 0:
            shares[c] = mv_map[c] / float(latest_px[c])

    # Dynamic lagged market-cap matrix: MV_est(t-1) = shares_i * P_i(t-1)
    mv_lag = pd.DataFrame({c: px_lag[c] * shares[c] for c in shares if c in px_lag.columns}, index=ret_tmt.index)

    all_a = pd.to_numeric(df_orig_idx["881001.WI"], errors="coerce").drop(index=hols).pct_change().iloc[1:]
    ret_sw = df_sw.apply(pd.to_numeric, errors="coerce").drop(index=hols).pct_change().iloc[1:]

    cl_by_id = {c["id"]: c for c in data["clusters"]}
    macro_groups = data["macro"]["groups"]
    m_ids = [m["id"] for m in macro_groups]
    m_names = {m["id"]: m["name"] for m in macro_groups}

    def dedup_ah(codes):
        """If same company has both A-share and HK-share in same group, keep A-share to avoid double-counting total MV."""
        a_names = {name_map[c].replace("光缆", "") for c in codes if not c.endswith(".HK")}
        return [c for c in codes if (not c.endswith(".HK")) or (name_map[c].replace("光缆", "") not in a_names)]

    def cap_weighted_ret(codes):
        valid = [c for c in dedup_ah(codes) if c in mv_lag.columns and c in ret_tmt.columns]
        r_mat = ret_tmt[valid]
        w_mat = mv_lag[valid].where(r_mat.notna())
        w_sum = w_mat.sum(axis=1).replace(0, np.nan)
        return (r_mat * w_mat).sum(axis=1) / w_sum

    m_eq, m_cw = {}, {}
    m_eq_res_a, m_cw_res_a = {}, {}
    m_mv_total, m_top3 = {}, {}
    all_core_codes = []

    for m in macro_groups:
        mid = m["id"]
        codes = [x["code"] for fid in m["sub_ids"] for x in cl_by_id[fid]["members"] if x["core"]]
        all_core_codes.extend(codes)
        m_eq[mid] = ret_tmt[codes].mean(axis=1)
        m_cw[mid] = cap_weighted_ret(codes)
        m_eq_res_a[mid], _ = regress_resid(m_eq[mid], all_a)
        m_cw_res_a[mid], _ = regress_resid(m_cw[mid], all_a)

        d_codes = dedup_ah(codes)
        mvs = sorted([(c, mv_map.get(c, 0.0)) for c in d_codes], key=lambda x: -x[1])
        tot = sum(v for _, v in mvs)
        m_mv_total[mid] = round(tot, 0)
        m_top3[mid] = "、".join(f"{name_map[c]}({v/tot*100:.0f}%)" for c, v in mvs[:3] if tot > 0)

    pool_eq = ret_tmt[all_core_codes].mean(axis=1)
    pool_cw = cap_weighted_ret(all_core_codes)

    hard_eq = (m_eq["M1"] + m_eq["M2"] + m_eq["M3"]) / 3.0
    # True market-cap-weighted HardTech (M1+M2+M3 combined by real MV)
    hard_codes = [x["code"] for mid in ("M1", "M2", "M3") for fid in next(g for g in macro_groups if g["id"] == mid)["sub_ids"]
                  for x in cl_by_id[fid]["members"] if x["core"]]
    hard_cw = cap_weighted_ret(hard_codes)
    hard_cw_res_a, hard_cw_beta = regress_resid(hard_cw, all_a)

    dates = ret_tmt.index
    base_26 = dates[dates < dates[dates.year == 2026][0]][-1]

    def stats(ser):
        nav = (1.0 + ser.fillna(0.0)).cumprod() * 100.0
        return {
            "r23_26": round(float(nav.iloc[-1] - 100.0), 1),
            "ytd26": round(float((nav.iloc[-1] / nav.loc[base_26] - 1.0) * 100.0), 1),
            "r12w": round(float((nav.iloc[-1] / nav.iloc[-13] - 1.0) * 100.0), 1),
            "r4w": round(float((nav.iloc[-1] / nav.iloc[-5] - 1.0) * 100.0), 1),
            "dd52": round(float((nav.iloc[-1] / nav.iloc[-52:].max() - 1.0) * 100.0), 1),
            "nav26": nav.loc[base_26:] / nav.loc[base_26] * 100.0,
        }

    print("=== 1. EQUAL-WEIGHTED vs CAP-WEIGHTED M1-M8 PERFORMANCE ===")
    comp_rows = []
    for mid in m_ids:
        se = stats(m_eq[mid])
        sc = stats(m_cw[mid])
        comp_rows.append({
            "id": mid, "name": m_names[mid], "mv_yi": int(m_mv_total[mid]), "top3": m_top3[mid],
            "eq_23_26": se["r23_26"], "cw_23_26": sc["r23_26"],
            "eq_ytd": se["ytd26"], "cw_ytd": sc["ytd26"],
            "eq_12w": se["r12w"], "cw_12w": sc["r12w"],
            "eq_4w": se["r4w"], "cw_4w": sc["r4w"],
            "eq_dd52": se["dd52"], "cw_dd52": sc["dd52"],
        })
        print(f"  {mid} {m_names[mid]:<16} | 总市值:{m_mv_total[mid]:>6.0f}亿 | "
              f"23-26: 等权{se['r23_26']:+6.1f}% vs 市值{sc['r23_26']:+6.1f}% | "
              f"26YTD: 等权{se['ytd26']:+5.1f}% vs 市值{sc['ytd26']:+5.1f}% | "
              f"4W: 等权{se['r4w']:+5.1f}% vs 市值{sc['r4w']:+5.1f}% | 龙头: {m_top3[mid]}")

    pe, pc = stats(pool_eq), stats(pool_cw)
    print(f"  全TMT池              | 23-26: 等权{pe['r23_26']:+6.1f}% vs 市值{pc['r23_26']:+6.1f}% | 26YTD: 等权{pe['ytd26']:+5.1f}% vs 市值{pc['ytd26']:+5.1f}%")

    # 2. Cap-weighted M1-M8 internal correlation (All-A neutral)
    cw_res_df = pd.DataFrame(m_cw_res_a)[m_ids]
    cw_int_corr = cw_res_df.corr()
    print("\n=== 2. CAP-WEIGHTED M1-M8 INTERNAL CORR (ALL-A NEUTRAL) ===")
    print(cw_int_corr.round(3).to_string())

    # 3. Cap-weighted HardTech vs Non-TMT sectors (All-A neutral + Downside > 2% & 2026 > 2%)
    mask_cw_2 = hard_cw < -0.02
    mask_cw_26_2 = (hard_cw < -0.02) & (hard_cw.index.year == 2026)
    mask_cw_rot = (hard_cw < -0.02) & (all_a > -0.005)
    print(f"\n=== 3. CAP-WEIGHTED HARD-TECH vs NON-TMT (n_lt2={int(mask_cw_2.sum())}w, n_26_lt2={int(mask_cw_26_2.sum())}w, n_rot={int(mask_cw_rot.sum())}w) ===")
    cw_hedge_rows = []
    cands = [(c, SW_NAMES[c], "非TMT行业" if c.endswith(".SI") else "风格宽基", ret_sw[c]) for c in SW_NAMES if c in ret_sw.columns]
    cands.append(("M4_CW", "M4 AI软件(市值加权)", "TMT内部参照", m_cw["M4"]))
    cands.append(("M5_CW", "M5 券商IT(市值加权)", "TMT内部参照", m_cw["M5"]))
    cands.append(("M6_CW", "M6 消费电子端侧(市值加权)", "TMT内部参照", m_cw["M6"]))

    for code, name, kind, ser in cands:
        res_s, _ = regress_resid(ser, all_a)
        r_res = float(res_s.corr(hard_cw_res_a))
        r_raw = float(ser.corr(hard_cw))
        m2 = float(ser[mask_cw_2].mean() * 100.0)
        w2 = float((ser[mask_cw_2] > 0).mean() * 100.0)
        m26 = float(ser[mask_cw_26_2].mean() * 100.0)
        w26 = float((ser[mask_cw_26_2] > 0).mean() * 100.0)
        mrot = float(ser[mask_cw_rot].mean() * 100.0)
        wrot = float((ser[mask_cw_rot] > 0).mean() * 100.0)
        cw_hedge_rows.append({
            "code": code, "name": name, "kind": kind,
            "res_hard_cw": round(r_res, 3), "raw_hard_cw": round(r_raw, 3),
            "m2": round(m2, 2), "w2": round(w2, 1),
            "m26": round(m26, 2), "w26": round(w26, 1),
            "mrot": round(mrot, 2), "wrot": round(wrot, 1),
        })
    cw_hedge_rows.sort(key=lambda x: x["res_hard_cw"])
    for r in cw_hedge_rows[:12]:
        print(f"  {r['name']:<16} | 去全A残差:{r['res_hard_cw']:+.3f} 原始:{r['raw_hard_cw']:+.3f} | "
              f"硬跌>2%(全):{r['m2']:+5.2f}%({r['w2']:4.1f}%) | 26年跌>2%:{r['m26']:+5.2f}%({r['w26']:4.1f}%) | 纯切换:{r['mrot']:+5.2f}%({r['wrot']:4.1f}%)")
    for r in cw_hedge_rows:
        if r["code"] in ("M4_CW", "M5_CW", "M6_CW"):
            print(f"  [参照] {r['name']:<18} | 去全A残差:{r['res_hard_cw']:+.3f} 原始:{r['raw_hard_cw']:+.3f} | "
                  f"硬跌>2%(全):{r['m2']:+5.2f}%({r['w2']:4.1f}%) | 26年跌>2%:{r['m26']:+5.2f}%({r['w26']:4.1f}%)")

    # Export CSV
    pd.DataFrame(comp_rows).to_csv(EXPORT_DIR / "cap_weighted_vs_equal_weighted.csv", index=False, encoding="utf-8-sig")

    # Plot 2026 Cap-Weighted M1-M8 chart
    plt.rcParams.update({"font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"], "axes.unicode_minus": False})
    fig, ax = plt.subplots(figsize=(12.5, 5.8), dpi=160)
    palette = {"M1": "#dc2626", "M2": "#ea580c", "M3": "#d97706", "M4": "#0f766e", "M5": "#7c3aed", "M6": "#2563eb", "M7": "#db2777", "M8": "#94a3b8"}
    for mid in m_ids:
        sc = stats(m_cw[mid])
        lw = 2.6 if mid in ("M1", "M2", "M3", "M4") else 1.5
        ax.plot(sc["nav26"].index, sc["nav26"].values, color=palette[mid], linewidth=lw,
                linestyle="--" if mid == "M8" else "-",
                label=f"{mid} {m_names[mid]} (市值加权 {sc['ytd26']:+.1f}% | 近4周 {sc['r4w']:+.1f}%)")
    ax.plot(pc["nav26"].index, pc["nav26"].values, color="#0f172a", linewidth=1.8, linestyle=":",
            label=f"全TMT市值加权 ({pc['ytd26']:+.1f}%)")
    ax.axhline(100, color="#cbd5e1", linewidth=1)
    ax.set_title(f"2026 年以来 8 大 TMT 阵营「动态市值加权」净值走势（截至 {dates[-1].strftime('%Y-%m-%d')}，年初=100）", fontsize=13.5, fontweight="bold", loc="left", pad=12)
    ax.set_ylabel("净值（2025年末 = 100）")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.legend(loc="upper left", fontsize=8.3, frameon=True, framealpha=0.92, ncol=2)
    plt.tight_layout()
    fig.savefig(CHART_CAPW)
    plt.close(fig)

    # Inject Tab 8 into HTML
    html = HTML_OUT.read_text(encoding="utf-8")
    def hm_cell(v):
        if v >= 0:
            t = min(1.0, v / 0.55)
            return f"<td style='background:rgb(255,{round(245-t*165)},{round(245-t*175)});color:{'#fff' if t>0.6 else '#0f172a'};'>{v:+.2f}</td>"
        t = min(1.0, abs(v) / 0.65)
        return f"<td style='background:rgb({round(240-t*215)},{round(253-t*125)},{round(250-t*130)});color:{'#fff' if t>0.55 else '#0f172a'};'>{v:+.2f}</td>"

    comp_tr = "".join(
        f"<tr><td><span class='m-id'>{r['id']}</span><b>{r['name']}</b></td>"
        f"<td class='num'>{r['mv_yi']:,}</td>"
        f"<td class='num'>{r['eq_23_26']:+.1f}%</td><td class='num {'pos-val' if r['cw_23_26']>r['eq_23_26'] else ''}'><b>{r['cw_23_26']:+.1f}%</b></td>"
        f"<td class='num'>{r['eq_ytd']:+.1f}%</td><td class='num {'pos-val' if r['cw_ytd']>0 else 'neg-val'}'><b>{r['cw_ytd']:+.1f}%</b></td>"
        f"<td class='num'>{r['eq_4w']:+.1f}%</td><td class='num'><b>{r['cw_4w']:+.1f}%</b></td>"
        f"<td class='num'>{r['cw_dd52']:+.1f}%</td>"
        f"<td style='font-size:11px;color:#475569;'>{r['top3']}</td></tr>"
        for r in comp_rows
    )
    hedge_tr = "".join(
        f"<tr style='{'background:#fffbeb;' if r['kind']=='TMT内部参照' else ('background:#f0fdf4;' if r['m26']>0 else '')}'>"
        f"<td><b>{r['name']}</b> <span style='color:#64748b;font-size:10.5px;'>{r['code']}</span></td>"
        f"<td>{r['kind']}</td>"
        f"<td class='num {'neg-val' if r['res_hard_cw']<=-0.2 else ''}'>{r['res_hard_cw']:+.3f}</td>"
        f"<td class='num'>{r['raw_hard_cw']:+.3f}</td>"
        f"<td class='num {'pos-val' if r['m2']>0 else 'neg-val'}'>{r['m2']:+.2f}%</td><td class='num'>{r['w2']:.1f}%</td>"
        f"<td class='num {'pos-val' if r['m26']>0 else 'neg-val'}'><b>{r['m26']:+.2f}%</b></td><td class='num'><b>{r['w26']:.1f}%</b></td>"
        f"<td class='num {'pos-val' if r['mrot']>0 else 'neg-val'}'>{r['mrot']:+.2f}%</td><td class='num'>{r['wrot']:.1f}%</td></tr>"
        for r in cw_hedge_rows
    )
    m_hdr = "".join(f"<th>{mid}<br><span style='font-weight:400;font-size:10px;color:#64748b;'>{m_names[mid][:4]}</span></th>" for mid in m_ids)
    m_mat_tr = ""
    for r_id in m_ids:
        cells = "".join("<td style='background:#f1f5f9;color:#94a3b8;'>1.00</td>" if r_id == c_id else hm_cell(float(cw_int_corr.loc[r_id, c_id])) for c_id in m_ids)
        m_mat_tr += f"<tr><th class='row-hdr'>{r_id} {m_names[r_id]}</th>{cells}</tr>"

    tab8_html = f"""
  <!-- TAB 8 -->
  <section id="t8" class="panel">
    <div class="card">
      <h2>市值加权 vs 等权对比（机构龙头视角 · 上期末动态模拟市值加权，港股折算RMB且A/H去重）</h2>
      <p class="desc">对比 2023–2026 与 2026 YTD 表现：一眼看清哪些阵营是「龙头拉涨（市值加权远强于等权）」，哪些是「小盘活跃（等权强于市值加权）」。全TMT 26YTD：等权 {pe['ytd26']:+.1f}% vs 市值加权 <b>{pc['ytd26']:+.1f}%</b>。</p>
      <img src="macro_capw_vs_eqw_2026.png" style="width:100%;max-width:1180px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:14px;" alt="Cap-Weighted 2026 YTD">
      <div class="scroll-box">
        <table>
          <thead>
            <tr>
              <th>大阵营</th><th class="num">总市值(亿)</th>
              <th class="num">23-26等权</th><th class="num">23-26市值加权</th>
              <th class="num">26YTD等权</th><th class="num">26YTD市值加权</th>
              <th class="num">4W等权</th><th class="num">4W市值加权</th>
              <th class="num">市值加权距52W高点</th><th>前三大权重股(占比)</th>
            </tr>
          </thead>
          <tbody>{comp_tr}</tbody>
        </table>
      </div>
    </div>
    <div class="card">
      <h2>市值加权硬科技（M1+M2+M3合并）vs 全市场 31 行业对冲实测（全A去Beta）</h2>
      <p class="desc">硬科技(市值加权)周跌&gt;2% 共 {int(mask_cw_2.sum())} 周；2026 年内跌&gt;2% 共 {int(mask_cw_26_2.sum())} 周；纯风格切换（硬&lt;-2% 且 全A&gt;-0.5%）共 {int(mask_cw_rot.sum())} 周。</p>
      <div class="scroll-box" style="max-height:540px;">
        <table>
          <thead>
            <tr>
              <th>行业 / 阵营</th><th>类别</th><th class="num">去全A残差</th><th class="num">原始相关</th>
              <th class="num">跌&gt;2%(全)均</th><th class="num">胜率</th>
              <th class="num">26年跌&gt;2%均</th><th class="num">26胜率</th>
              <th class="num">纯切换周均</th><th class="num">切换胜率</th>
            </tr>
          </thead>
          <tbody>{hedge_tr}</tbody>
        </table>
      </div>
    </div>
    <div class="card">
      <h2>市值加权 · TMT 8 大阵营内部相关性矩阵（剔除万得全A Beta）</h2>
      <div class="hm-wrap"><table class="hm-table"><thead><tr><th class="row-hdr">8 大阵营（市值加权）</th>{m_hdr}</tr></thead><tbody>{m_mat_tr}</tbody></table></div>
    </div>
  </section>"""

    if 'data-tab="t8"' not in html:
        html = html.replace(
            '<button class="tab-btn" data-tab="t7">7. 硬科技回调情景检验（跌&gt;2%）</button>',
            '<button class="tab-btn" data-tab="t7">7. 硬科技回调情景检验（跌&gt;2%）</button>\n    <button class="tab-btn" data-tab="t8">8. 市值加权 vs 等权对比（龙头视角）</button>',
        )
        html = html.replace("\n</div>\n<script>", "\n" + tab8_html + "\n</div>\n<script>")
        HTML_OUT.write_text(html, encoding="utf-8")
        print("\nInjected Tab 8 into HTML dashboard successfully!")


if __name__ == "__main__":
    main()
