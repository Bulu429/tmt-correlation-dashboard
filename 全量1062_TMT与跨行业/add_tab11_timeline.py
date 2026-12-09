"""Add Tab 11 ('11. 2023-2026 时变有效性时间轴') to TMT科技池股价相关性分析.html:
1) 26-week rolling All-A market-neutral correlation vs Hard-Tech (2023-2026).
2) 8 Half-Year (2023H1..2026H2) Regime Heatmap (toggle: Residual Corr vs Hard-Down>2% Weekly Return)
   + Front-2Y (23-24) vs Recent-2Y (25-26) drift diagnosis.
3) 2023-2026 Cumulative Relative Strength Timeline (Sector / Hard-Tech) with major drawdown shading.
"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
from add_tab9_time_reversal import load_series, detect_major_waves

HTML_OUT = BASE_DIR / "TMT科技池股价相关性分析.html"
CHART_ROLL = BASE_DIR / "timeline_rolling26w_corr.png"
CHART_RS = BASE_DIR / "timeline_2023_2026_rs_vs_hard.png"


def regress_resid(y: pd.Series, x: pd.Series):
    m = y.notna() & x.notna()
    xv, yv = x[m].values, y[m].values
    xm, ym = xv.mean(), yv.mean()
    beta = float(np.sum((xv - xm) * (yv - ym)) / np.sum((xv - xm) ** 2))
    eps = pd.Series(np.nan, index=y.index)
    eps.loc[m] = yv - (ym - beta * xm + beta * xv)
    return eps


def half_label(ts: pd.Timestamp) -> str:
    return f"{ts.year}H{1 if ts.month <= 6 else 2}"


def main():
    hard_eq, _, all_a, cands = load_series()
    waves, _, _ = detect_major_waves(hard_eq, cands)
    cmap = {c[0]: (c[1], c[2], c[3]) for c in cands}

    hard_res = regress_resid(hard_eq, all_a)
    dates = hard_eq.index
    halves = ["2023H1", "2023H2", "2024H1", "2024H2", "2025H1", "2025H2", "2026H1", "2026H2"]
    h_series = pd.Series([half_label(d) for d in dates], index=dates)

    # Track 15 key sectors (top hedges + key cyclical/growth contrasts + M4/M5)
    track_codes = [
        "801780.SI", "000922.CSI", "801950.SI", "801120.SI", "801170.SI",
        "801960.SI", "801160.SI", "801110.SI", "801040.SI", "801790.SI",
        "801010.SI", "801150.SI", "801050.SI", "M4", "M5",
    ]

    # 1. Compute 8 Half-Year metrics for each sector
    hy_rows = []
    roll_map = {}
    hard_down_counts = {h: int(((h_series == h) & (hard_eq < -0.02)).sum()) for h in halves}
    print("Hard-tech down > 2% week counts by half-year:", hard_down_counts)

    for code in track_codes:
        nm, kind, ser = cmap[code]
        res_s = regress_resid(ser, all_a)
        roll_map[code] = res_s.rolling(26, min_periods=18).corr(hard_res)

        hy_corr = {}
        hy_down = {}
        for h in halves:
            m = (h_series == h)
            sub_r = res_s[m].corr(hard_res[m])
            hy_corr[h] = round(float(sub_r), 2) if pd.notna(sub_r) else None
            md = m & (hard_eq < -0.02)
            hy_down[h] = round(float(ser[md].mean() * 100.0), 2) if md.sum() > 0 else None

        early_corr = float(np.nanmean([hy_corr[h] for h in halves[:4] if hy_corr[h] is not None]))
        late_corr = float(np.nanmean([hy_corr[h] for h in halves[4:] if hy_corr[h] is not None]))
        delta_corr = late_corr - early_corr

        early_down = float(np.nanmean([hy_down[h] for h in halves[:4] if hy_down[h] is not None]))
        late_down = float(np.nanmean([hy_down[h] for h in halves[4:] if hy_down[h] is not None]))

        # Drift tag
        if early_corr <= -0.35 and late_corr <= -0.35:
            tag = "常青稳定有效"
            tag_cls = "stab-4"
        elif late_corr <= -0.35 and delta_corr <= -0.15:
            tag = "近年显著增强"
            tag_cls = "stab-3"
        elif early_corr <= -0.30 and late_corr > -0.25:
            tag = "近年衰减/失效"
            tag_cls = "tag-warn"
        elif late_corr >= 0.0:
            tag = "非负相关/同向"
            tag_cls = "stab-low"
        else:
            tag = "中等偏稳"
            tag_cls = "stab-low"

        hy_rows.append({
            "code": code, "name": nm, "kind": kind,
            "hy_corr": hy_corr, "hy_down": hy_down,
            "early_corr": round(early_corr, 2), "late_corr": round(late_corr, 2), "delta_corr": round(delta_corr, 2),
            "early_down": round(early_down, 2), "late_down": round(late_down, 2),
            "tag": tag, "tag_cls": tag_cls,
        })

    print("\n=== HALF-YEAR DRIFT SUMMARY (23-24 vs 25-26) ===")
    for r in hy_rows:
        seq = " ".join(f"{r['hy_corr'][h]:+.2f}" for h in halves)
        print(f"  {r['name']:<12} | {seq} | 前2年:{r['early_corr']:+.2f} -> 近2年:{r['late_corr']:+.2f} (Δ{r['delta_corr']:+.2f}) | 跌周均:{r['early_down']:+.2f}%->{r['late_down']:+.2f}% | {r['tag']}")

    # 2. Plot Chart 1: 26-week rolling correlation timeline
    plt.rcParams.update({"font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"], "axes.unicode_minus": False})
    fig, ax = plt.subplots(figsize=(12.5, 5.6), dpi=160)
    plot_roll = [
        ("801780.SI", "银行", "#0f766e", "-", 2.5),
        ("000922.CSI", "中证红利", "#2563eb", "-", 2.2),
        ("801950.SI", "煤炭", "#7c3aed", "-", 2.0),
        ("801120.SI", "食品饮料", "#ea580c", "-", 2.0),
        ("801170.SI", "交通运输", "#0891b2", "--", 1.7),
        ("801790.SI", "非银金融", "#db2777", "--", 1.6),
        ("M4", "M4 AI软件(参照)", "#94a3b8", ":", 2.0),
    ]
    ax.axhspan(-1.0, -0.30, color="#dcfce7", alpha=0.40, label="有效负相关对冲区 (r < -0.30)")
    ax.axhline(0, color="#64748b", linewidth=1.0)
    ax.axhline(-0.30, color="#0f766e", linestyle="--", linewidth=0.9, alpha=0.7)
    for code, lbl, col, ls, lw in plot_roll:
        s = roll_map[code].dropna()
        ax.plot(s.index, s.values, color=col, linestyle=ls, linewidth=lw,
                label=f"{lbl} (最新26周 {s.iloc[-1]:+.2f})")
    ax.set_ylim(-0.92, 0.55)
    ax.set_title("2023–2026「26周滚动」去全A残差相关性时间轴（越往下 = 当期对冲硬科技越有效）", fontsize=12.5, fontweight="bold", loc="left", pad=10)
    ax.set_ylabel("26 周滚动残差相关性 (vs 硬科技)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.legend(loc="upper left", fontsize=8.2, frameon=True, framealpha=0.92, ncol=2)
    plt.tight_layout()
    fig.savefig(CHART_ROLL)
    plt.close(fig)

    # 3. Plot Chart 2: 2023-2026 Cumulative Relative Strength (Sector / Hard-Tech) with 10 Drawdown Shadings
    hard_nav = (1.0 + hard_eq.fillna(0.0)).cumprod() * 100.0
    fig, ax = plt.subplots(figsize=(12.5, 5.4), dpi=160)
    # Shade all 10 major hard-tech drawdown periods
    for idx_w, w in enumerate(waves):
        p_str, t_str = w["down_period"].split(" → ")
        ax.axvspan(pd.Timestamp(p_str), pd.Timestamp(t_str), color="#fee2e2", alpha=0.55,
                   label="硬科技大回撤期(W1-W10)" if idx_w == 0 else None)
    plot_rs = [
        ("801780.SI", "银行 ÷ 硬科技", "#0f766e", "-", 2.5),
        ("801950.SI", "煤炭 ÷ 硬科技", "#7c3aed", "-", 2.1),
        ("000922.CSI", "中证红利 ÷ 硬科技", "#2563eb", "-", 2.0),
        ("801120.SI", "食品饮料 ÷ 硬科技", "#ea580c", "--", 1.8),
        ("M4", "M4 AI软件 ÷ 硬科技", "#94a3b8", ":", 1.8),
    ]
    for code, lbl, col, ls, lw in plot_rs:
        s_nav = (1.0 + cmap[code][2].fillna(0.0)).cumprod() * 100.0
        ratio = s_nav / hard_nav * 100.0
        ax.plot(ratio.index, ratio.values, color=col, linestyle=ls, linewidth=lw,
                label=f"{lbl} (当前 {ratio.iloc[-1]:.1f})")
    ax.axhline(100, color="#64748b", linestyle=":", linewidth=0.9)
    ax.set_title("2023–2026 各板块「相对硬科技」比值全景时间轴（红框=硬科技大跌期；向上=跑赢硬科技）", fontsize=12.5, fontweight="bold", loc="left", pad=10)
    ax.set_ylabel("相对强弱比值 (2023年初 = 100)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.legend(loc="upper right", fontsize=8.3, frameon=True, framealpha=0.92, ncol=2)
    plt.tight_layout()
    fig.savefig(CHART_RS)
    plt.close(fig)

    # 4. Inject Tab 11 into HTML dashboard
    html = HTML_OUT.read_text(encoding="utf-8")
    if 'data-tab="t11"' not in html:
        html = html.replace(
            '<button class="tab-btn" data-tab="t10">10. 典型案例周K复盘（6大场景）</button>',
            '<button class="tab-btn" data-tab="t10">10. 典型案例周K复盘（6大场景）</button>\n    <button class="tab-btn" data-tab="t11">11. 时变有效性时间轴（2023–2026）</button>',
        )
        html = html.replace(
            "</style>",
            "  .tag-warn { background:#fee2e2; color:#991b1b; padding:2px 6px; border-radius:999px; font-size:11px; font-weight:600; }\n</style>",
            1,
        )

        t11_payload = {"halves": halves, "down_counts": hard_down_counts, "rows": hy_rows}
        tab11_section = """
  <!-- TAB 11 -->
  <section id="t11" class="panel">
    <div class="card">
      <h2>2023–2026 时变有效性检验：哪些对冲「4年常青」、哪些「以前有效最近失效」？</h2>
      <div class="callout">
        <b>如何排查“过时规律”？</b>把 4 年切成连续 <b>26 周滚动窗口</b> 与 <b>8 个半年度（2023H1 → 2026H2）</b>：越往下（绿色区 r &lt; -0.30）说明当期对冲硬科技越有效；如果某行业前两年很绿、近两年变白或变红，说明它的对冲属性正在<b>衰减失效</b>。
      </div>
      <img src="timeline_rolling26w_corr.png" style="width:100%;max-width:1180px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:14px;" alt="26W Rolling Correlation">
      <div class="filter-bar">
        <button class="pill active" data-t11m="corr">半年度 · 去全A残差相关性（青绿=有效负相关）</button>
        <button class="pill" data-t11m="down">半年度 · 硬科技跌&gt;2%周平均收益（红=逆势收涨）</button>
      </div>
      <div class="hm-wrap" id="t11-hm-box"></div>
    </div>

    <div class="card">
      <h2>2023–2026 相对硬科技全景比值时间轴（叠加 W1–W10 历次硬科技大跌阴影）</h2>
      <p class="desc">观察每次淡红阴影（硬科技大跌期）中各曲线是否明显抬升，以及阴影结束后曲线是稳住还是迅速回落。</p>
      <img src="timeline_2023_2026_rs_vs_hard.png" style="width:100%;max-width:1180px;border:1px solid #e2e8f0;border-radius:8px;" alt="Relative Strength Timeline">
    </div>
  </section>"""

        tab11_js = f"""
// TAB 11: Time-Varying Timeline
const T11_DATA = {json.dumps(t11_payload, ensure_ascii=False)};
function t11CellCorr(v) {{
  if (v == null) return '<td>-</td>';
  if (v >= 0) {{
    const t = Math.min(1, v / 0.50);
    return `<td style="background:rgb(255,${{Math.round(245-t*155)}},${{Math.round(245-t*165)}});color:${{t>0.6?'#fff':'#0f172a'}};">${{v>0?'+':''}}${{v.toFixed(2)}}</td>`;
  }}
  const t = Math.min(1, Math.abs(v) / 0.70);
  return `<td style="background:rgb(${{Math.round(240-t*215)}},${{Math.round(253-t*125)}},${{Math.round(250-t*130)}});color:${{t>0.55?'#fff':'#0f172a'}};">${{v.toFixed(2)}}</td>`;
}}
function t11CellDown(v) {{
  if (v == null) return '<td>-</td>';
  if (v > 0) {{
    const t = Math.min(1, v / 3.0);
    return `<td style="background:rgb(255,${{Math.round(242-t*140)}},${{Math.round(242-t*150)}});color:${{t>0.65?'#fff':'#991b1b'}};font-weight:600;">+${{v.toFixed(2)}}%</td>`;
  }}
  const t = Math.min(1, Math.abs(v) / 4.5);
  return `<td style="background:rgb(${{Math.round(240-t*170)}},${{Math.round(250-t*90)}},${{Math.round(245-t*90)}});color:${{t>0.65?'#fff':'#0f172a'}};">${{v.toFixed(2)}}%</td>`;
}}
function renderT11(mode) {{
  const hs = T11_DATA.halves;
  const hdrs = hs.map(h => `<th>${{h}}<br><span style="font-weight:400;font-size:10px;color:#64748b;">(${{T11_DATA.down_counts[h]}}跌周)</span></th>`).join('');
  let html = `<table class="hm-table" style="width:100%;"><thead><tr><th class="row-hdr">行业 / 阵营</th>${{hdrs}}<th>前2年(23-24)</th><th>近2年(25-26)</th><th>漂移诊断</th></tr></thead><tbody>`;
  T11_DATA.rows.forEach(r => {{
    const cells = hs.map(h => mode === 'corr' ? t11CellCorr(r.hy_corr[h]) : t11CellDown(r.hy_down[h])).join('');
    const eVal = mode === 'corr' ? (r.early_corr > 0 ? '+' : '') + r.early_corr.toFixed(2) : (r.early_down > 0 ? '+' : '') + r.early_down.toFixed(2) + '%';
    const lVal = mode === 'corr' ? (r.late_corr > 0 ? '+' : '') + r.late_corr.toFixed(2) : (r.late_down > 0 ? '+' : '') + r.late_down.toFixed(2) + '%';
    html += `<tr><th class="row-hdr"><b>${{r.name}}</b> <span style="color:#64748b;font-size:10px;">${{r.code}}</span></th>${{cells}}<td class="num">${{eVal}}</td><td class="num"><b>${{lVal}}</b></td><td><span class="${{r.tag_cls}}">${{r.tag}}</span></td></tr>`;
  }});
  document.getElementById('t11-hm-box').innerHTML = html + '</tbody></table>';
}}
document.querySelectorAll('[data-t11m]').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('[data-t11m]').forEach(x => x.classList.remove('active'));
  b.classList.add('active'); renderT11(b.dataset.t11m);
}}));
renderT11('corr');
"""
        html = html.replace("\n</div>\n<script>", "\n" + tab11_section + "\n</div>\n<script>")
        html = html.replace("\n</script>", "\n" + tab11_js + "\n</script>")

        # Add Tab 11 row to Tab 0 nav table
        t11_nav = '          <tr><td><b>Tab 11 · 时变有效性时间轴</b></td><td>2023–2026 26周滚动相关 + 8个半年度演进热力图，排查过时/新晋规律</td><td>识别“4年常青” vs “近年增强” vs “近年失效”的对冲资产</td><td><button class="jump-btn" onclick="switchTab(\'t11\')">打开 Tab 11</button></td></tr>\n        </tbody>'
        html = html.replace(
            '<td><button class="jump-btn" onclick="switchTab(\'t10\')">打开 Tab 10</button></td></tr>\n        </tbody>',
            '<td><button class="jump-btn" onclick="switchTab(\'t10\')">打开 Tab 10</button></td></tr>\n' + t11_nav,
            1,
        )
        HTML_OUT.write_text(html, encoding="utf-8")
        print(f"\nInjected Tab 11 into {HTML_OUT} ({len(html)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
