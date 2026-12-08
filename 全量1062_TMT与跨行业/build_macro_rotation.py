"""Compute M1-M8 cumulative performance, momentum (4W/12W/YTD), drawdown from 52W high,
and M4 vs M1/M2/M3 relative strength ratios + 4-year percentiles.
Generates high-DPI chart and adds Tab 5 to tmt_correlation_2023_2026_full_1062.html.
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
HTML_OUT = BASE_DIR / "tmt_correlation_2023_2026_full_1062.html"
CHART_2026 = BASE_DIR / "macro_m1_m8_2026_ytd.png"
CHART_RS = BASE_DIR / "macro_m4_vs_hardware_rs.png"


def main():
    data = json.loads((DATA_DIR / "analysis_full_results.json").read_text(encoding="utf-8"))
    df = pd.read_csv(DATA_DIR / "wind_weekly_1062_close.csv", index_col=0, parse_dates=True).sort_index()
    stock_codes = [s["code"] for s in data["stock_index"]]
    px = df[[c for c in stock_codes if c in df.columns]].copy()
    for c in px.columns:
        px[c] = pd.to_numeric(px[c], errors="coerce")
        px.loc[px[c] <= 0, c] = np.nan

    # Same holiday cleaning as main analysis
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

    cl_by_id = {c["id"]: c for c in data["clusters"]}
    macro_groups = data["macro"]["groups"]

    # Build equal-weight weekly return & cumulative NAV (base=100 at 2023-01-06)
    nav_full = {}
    nav_2026 = {}
    ret_map = {}

    pool_ret = ret_w.mean(axis=1)
    ret_map["ALL"] = pool_ret

    for m in macro_groups:
        codes = [x["code"] for fid in m["sub_ids"] for x in cl_by_id[fid]["members"] if x["core"]]
        ret_map[m["id"]] = ret_w[codes].mean(axis=1)

    # Also compute M4 sub-clusters
    m4_subs = ["F7", "F12", "F6", "F10", "F14"]
    sub_ret_map = {}
    for fid in m4_subs:
        codes = [x["code"] for x in cl_by_id[fid]["members"] if x["core"]]
        sub_ret_map[fid] = ret_w[codes].mean(axis=1)

    dates = ret_w.index
    idx_2026_start = dates[dates.year == 2026][0]
    pre_2026_dates = dates[dates < idx_2026_start]
    base_2026_date = pre_2026_dates[-1]

    for k, ser in ret_map.items():
        nav = (1.0 + ser.fillna(0.0)).cumprod() * 100.0
        nav_full[k] = nav
        nav_2026[k] = nav.loc[base_2026_date:] / nav.loc[base_2026_date] * 100.0

    def calc_stats(ser, nav_f, nav_26):
        latest = nav_f.iloc[-1]
        ytd = (nav_26.iloc[-1] / 100.0 - 1.0) * 100.0
        r4w = (nav_f.iloc[-1] / nav_f.iloc[-5] - 1.0) * 100.0
        r12w = (nav_f.iloc[-1] / nav_f.iloc[-13] - 1.0) * 100.0
        r23_26 = (latest / 100.0 - 1.0) * 100.0
        peak52 = nav_f.iloc[-52:].max()
        dd52 = (latest / peak52 - 1.0) * 100.0
        return {
            "ret_23_26": round(float(r23_26), 1),
            "ytd_2026": round(float(ytd), 1),
            "ret_4w": round(float(r4w), 1),
            "ret_12w": round(float(r12w), 1),
            "dd_52w": round(float(dd52), 1),
            "latest_nav_2026": round(float(nav_26.iloc[-1]), 2),
        }

    pool_st = calc_stats(ret_map["ALL"], nav_full["ALL"], nav_2026["ALL"])
    macro_perf = []
    for m in macro_groups:
        st = calc_stats(ret_map[m["id"]], nav_full[m["id"]], nav_2026[m["id"]])
        st["id"] = m["id"]
        st["name"] = m["name"]
        st["core_size"] = m["core_size"]
        st["excess_ytd"] = round(st["ytd_2026"] - pool_st["ytd_2026"], 1)
        st["excess_4w"] = round(st["ret_4w"] - pool_st["ret_4w"], 1)
        st["excess_12w"] = round(st["ret_12w"] - pool_st["ret_12w"], 1)
        macro_perf.append(st)

    m4_sub_perf = []
    for fid in m4_subs:
        ser = sub_ret_map[fid]
        nf = (1.0 + ser.fillna(0.0)).cumprod() * 100.0
        n26 = nf.loc[base_2026_date:] / nf.loc[base_2026_date] * 100.0
        st = calc_stats(ser, nf, n26)
        st["id"] = fid
        st["name"] = cl_by_id[fid]["name"]
        st["size"] = cl_by_id[fid]["size"]
        st["excess_ytd"] = round(st["ytd_2026"] - pool_st["ytd_2026"], 1)
        m4_sub_perf.append(st)

    # Relative strength ratios: M4 / M1, M4 / M2, M4 / M3, M4 / HardTech(M1+M2+M3 avg)
    hard_ret = (ret_map["M1"] + ret_map["M2"] + ret_map["M3"]) / 3.0
    hard_nav = (1.0 + hard_ret.fillna(0.0)).cumprod() * 100.0
    rs_pairs = [
        ("M4 / M1 (AI软件 vs 海外算力)", nav_full["M4"] / nav_full["M1"]),
        ("M4 / M2 (AI软件 vs 国产半导体设备制造)", nav_full["M4"] / nav_full["M2"]),
        ("M4 / M3 (AI软件 vs 半导体设计芯片)", nav_full["M4"] / nav_full["M3"]),
        ("M4 / M1~M3均值 (AI软件 vs 硬科技整体)", nav_full["M4"] / hard_nav),
    ]
    rs_stats = []
    for label, ratio in rs_pairs:
        cur = float(ratio.iloc[-1])
        pct_4y = float((ratio <= cur).mean() * 100.0)
        pct_26 = float((ratio.loc[base_2026_date:] <= cur).mean() * 100.0)
        chg_4w = (cur / float(ratio.iloc[-5]) - 1.0) * 100.0
        chg_12w = (cur / float(ratio.iloc[-13]) - 1.0) * 100.0
        rs_stats.append({
            "label": label,
            "pct_4y": round(pct_4y, 1),
            "pct_26": round(pct_26, 1),
            "chg_4w": round(chg_4w, 1),
            "chg_12w": round(chg_12w, 1),
            "series": ratio,
        })

    # Print clean summary
    print(f"Latest week date: {dates[-1].strftime('%Y-%m-%d')} | 2026 base: {base_2026_date.strftime('%Y-%m-%d')}")
    print(f"全TMT等权: 23-26={pool_st['ret_23_26']:+.1f}%, 26YTD={pool_st['ytd_2026']:+.1f}%, 4W={pool_st['ret_4w']:+.1f}%, 12W={pool_st['ret_12w']:+.1f}%, 距52W高点={pool_st['dd_52w']:+.1f}%")
    print("\n=== M1-M8 PERFORMANCE & MOMENTUM ===")
    for s in macro_perf:
        print(f"  {s['id']} {s['name']:<16} | 23-26:{s['ret_23_26']:+6.1f}% | 26YTD:{s['ytd_2026']:+6.1f}% (超额{s['excess_ytd']:+5.1f}%) | "
              f"12W:{s['ret_12w']:+5.1f}% | 4W:{s['ret_4w']:+5.1f}% | 距52W高点:{s['dd_52w']:+5.1f}%")
    print("\n=== M4 SUB-CLUSTERS PERFORMANCE ===")
    for s in m4_sub_perf:
        print(f"  {s['id']} {s['name']:<16} (n={s['size']:>2}) | 23-26:{s['ret_23_26']:+6.1f}% | 26YTD:{s['ytd_2026']:+6.1f}% | "
              f"12W:{s['ret_12w']:+5.1f}% | 4W:{s['ret_4w']:+5.1f}% | 距52W高点:{s['dd_52w']:+5.1f}%")
    print("\n=== M4 vs HARDWARE RELATIVE STRENGTH (PERCENTILES) ===")
    for r in rs_stats:
        print(f"  {r['label']:<34} | 4年分位:{r['pct_4y']:5.1f}% | 26年分位:{r['pct_26']:5.1f}% | 近4周比值:{r['chg_4w']:+5.1f}% | 近12周比值:{r['chg_12w']:+5.1f}%")

    # ── Plot Charts ──────────────────────────────────────────────────────────
    plt.rcParams.update({"font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"], "axes.unicode_minus": False})

    # Chart 1: 2026 YTD M1-M8 cumulative curves
    fig, ax = plt.subplots(figsize=(12.5, 6.0), dpi=160)
    palette = {
        "M1": "#dc2626", "M2": "#ea580c", "M3": "#d97706", "M4": "#0f766e",
        "M5": "#7c3aed", "M6": "#2563eb", "M7": "#db2777", "M8": "#94a3b8",
    }
    for m in macro_groups:
        mid = m["id"]
        lw = 2.6 if mid in ("M1", "M2", "M3", "M4") else 1.5
        ls = "--" if mid == "M8" else "-"
        st = next(x for x in macro_perf if x["id"] == mid)
        ax.plot(nav_2026[mid].index, nav_2026[mid].values, color=palette[mid], linewidth=lw, linestyle=ls,
                label=f"{mid} {m['name']} ({st['ytd_2026']:+.1f}% | 近4周 {st['ret_4w']:+.1f}%)")
    ax.plot(nav_2026["ALL"].index, nav_2026["ALL"].values, color="#0f172a", linewidth=1.8, linestyle=":",
            label=f"全TMT等权 ({pool_st['ytd_2026']:+.1f}%)")
    ax.axhline(100, color="#cbd5e1", linewidth=1)
    ax.set_title(f"2026 年以来 8 大 TMT 阵营等权净值走势（截至 {dates[-1].strftime('%Y-%m-%d')}，年初=100）", fontsize=14, fontweight="bold", loc="left", pad=12)
    ax.set_ylabel("净值（2025年末 = 100）")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.legend(loc="upper left", fontsize=8.5, frameon=True, framealpha=0.92, ncol=2)
    plt.tight_layout()
    fig.savefig(CHART_2026)
    plt.close(fig)

    # Chart 2: 2023-2026 M4 vs M1/M2/M3 Relative Strength Ratio (normalized 2023-01=1.0)
    fig, ax = plt.subplots(figsize=(12.5, 5.2), dpi=160)
    rs_colors = ["#dc2626", "#ea580c", "#d97706", "#0f766e"]
    for idx, r in enumerate(rs_stats):
        ser = r["series"] / r["series"].iloc[0]
        lw = 2.6 if idx == 3 else 1.7
        ax.plot(ser.index, ser.values, color=rs_colors[idx], linewidth=lw,
                label=f"{r['label']}  [4年分位 {r['pct_4y']:.0f}% | 近4周 {r['chg_4w']:+.1f}% | 近12周 {r['chg_12w']:+.1f}%]")
    ax.axhline(1.0, color="#94a3b8", linestyle="--", linewidth=1)
    ax.set_title("2023–2026「软 vs 硬」相对强弱比值走势（M4 AI软件 ÷ M1/M2/M3 硬科技，向下=硬科技占优，向上=软件占优）", fontsize=12.5, fontweight="bold", loc="left", pad=10)
    ax.set_ylabel("相对强弱比值（2023年初 = 1.0）")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.legend(loc="upper right", fontsize=8.5, frameon=True, framealpha=0.92)
    plt.tight_layout()
    fig.savefig(CHART_RS)
    plt.close(fig)

    # ── Inject Tab 5 into HTML dashboard ─────────────────────────────────────
    html = HTML_OUT.read_text(encoding="utf-8")
    if 'data-tab="t5"' not in html:
        html = html.replace(
            '<button class="tab-btn" data-tab="t4">4. 全量 1,062 只个股查询器</button>',
            '<button class="tab-btn" data-tab="t4">4. 全量 1,062 只个股查询器</button>\n    <button class="tab-btn" data-tab="t5">5. 8大阵营走势与高低切监控</button>',
        )
        # Build Tab 5 HTML block
        m_rows_html = "".join(
            f"<tr><td><span class='m-id'>{s['id']}</span><b>{s['name']}</b></td>"
            f"<td class='num'>{s['core_size']}</td>"
            f"<td class='num {'pos-val' if s['ret_23_26']>0 else 'neg-val'}'>{s['ret_23_26']:+.1f}%</td>"
            f"<td class='num {'pos-val' if s['ytd_2026']>0 else 'neg-val'}'>{s['ytd_2026']:+.1f}%</td>"
            f"<td class='num'>{s['excess_ytd']:+.1f}%</td>"
            f"<td class='num {'pos-val' if s['ret_12w']>0 else 'neg-val'}'>{s['ret_12w']:+.1f}%</td>"
            f"<td class='num {'pos-val' if s['ret_4w']>0 else 'neg-val'}'>{s['ret_4w']:+.1f}%</td>"
            f"<td class='num'>{s['dd_52w']:+.1f}%</td></tr>"
            for s in macro_perf
        )
        sub_rows_html = "".join(
            f"<tr><td><span class='cl-id'>{s['id']}</span><b>{s['name']}</b></td>"
            f"<td class='num'>{s['size']}</td>"
            f"<td class='num'>{s['ret_23_26']:+.1f}%</td>"
            f"<td class='num {'pos-val' if s['ytd_2026']>0 else 'neg-val'}'>{s['ytd_2026']:+.1f}%</td>"
            f"<td class='num'>{s['excess_ytd']:+.1f}%</td>"
            f"<td class='num {'pos-val' if s['ret_12w']>0 else 'neg-val'}'>{s['ret_12w']:+.1f}%</td>"
            f"<td class='num {'pos-val' if s['ret_4w']>0 else 'neg-val'}'>{s['ret_4w']:+.1f}%</td>"
            f"<td class='num'>{s['dd_52w']:+.1f}%</td></tr>"
            for s in m4_sub_perf
        )
        rs_rows_html = "".join(
            f"<tr><td><b>{r['label']}</b></td>"
            f"<td class='num'><b>{r['pct_4y']:.1f}%</b></td>"
            f"<td class='num'>{r['pct_26']:.1f}%</td>"
            f"<td class='num {'pos-val' if r['chg_12w']>0 else 'neg-val'}'>{r['chg_12w']:+.1f}%</td>"
            f"<td class='num {'pos-val' if r['chg_4w']>0 else 'neg-val'}'>{r['chg_4w']:+.1f}%</td></tr>"
            for r in rs_stats
        )
        tab5_html = f"""
  <!-- TAB 5 -->
  <section id="t5" class="panel">
    <div class="card">
      <h2>8 大阵营 2026 年以来走势与动量位置（截至 {dates[-1].strftime('%Y-%m-%d')}，全TMT等权 YTD {pool_st['ytd_2026']:+.1f}%）</h2>
      <p class="desc">用于辅助判断「高低切」切换窗口：高位置+高拥挤+近4周转弱 → 资金流出；低位置+相对强弱处于历史低分位且拐头 → 承接窗口。</p>
      <img src="macro_m1_m8_2026_ytd.png" style="width:100%;max-width:1180px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:14px;" alt="2026 YTD M1-M8">
      <div class="scroll-box">
        <table>
          <thead><tr><th>大阵营</th><th class="num">核心股数</th><th class="num">23-26累计</th><th class="num">2026 YTD</th><th class="num">相对全TMT超额</th><th class="num">近12周</th><th class="num">近4周</th><th class="num">距52周高点</th></tr></thead>
          <tbody>{m_rows_html}</tbody>
        </table>
      </div>
    </div>
    <div class="card">
      <h2>「软 vs 硬」相对强弱比值（M4 AI软件 ÷ M1/M2/M3 硬科技，2023–2026 历史分位）</h2>
      <img src="macro_m4_vs_hardware_rs.png" style="width:100%;max-width:1180px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:14px;" alt="M4 vs Hardware RS">
      <div class="two-col">
        <div>
          <h3 style="margin:0 0 6px;font-size:13.5px;">M4 相对硬科技比值分位与近期动量</h3>
          <table><thead><tr><th>比值组合</th><th class="num">4年历史分位</th><th class="num">26年内分位</th><th class="num">近12周比值</th><th class="num">近4周比值</th></tr></thead><tbody>{rs_rows_html}</tbody></table>
        </div>
        <div>
          <h3 style="margin:0 0 6px;font-size:13.5px;">M4 内部 5 个细分小组表现拆解</h3>
          <table><thead><tr><th>M4 细分小组</th><th class="num">股数</th><th class="num">23-26</th><th class="num">26YTD</th><th class="num">超额</th><th class="num">12W</th><th class="num">4W</th><th class="num">距高点</th></tr></thead><tbody>{sub_rows_html}</tbody></table>
        </div>
      </div>
    </div>
  </section>
</div>"""
        html = html.replace("\n</div>\n<script>", "\n" + tab5_html + "\n<script>")
        HTML_OUT.write_text(html, encoding="utf-8")
        print("Added Tab 5 to HTML dashboard successfully!")


if __name__ == "__main__":
    main()
