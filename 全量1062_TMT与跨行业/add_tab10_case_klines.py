"""Generate 6 weekly K-line comparison charts (3 Retention cases + 3 Giveback Trap cases)
and inject Tab 10 ('10. 典型案例周K复盘') into TMT科技池股价相关性分析.html.
"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
from add_tab9_time_reversal import load_series, detect_major_waves

HTML_OUT = BASE_DIR / "TMT科技池股价相关性分析.html"

CASES = [
    {
        "wave_id": "W3",
        "kind": "retain",
        "badge": "不回吐案例 1",
        "title": "W3 · 2023-11 至 2024-03：雪球/微盘流动性危机 → 春季修复",
        "primary": ("801950.SI", "煤炭", "#7c3aed"),
        "secondary": ("801780.SI", "银行", "#0f766e"),
        "contrast": ("801120.SI", "食品饮料(对比)", "#94a3b8"),
        "takeaway": "硬科技暴跌 -34.6% → 反弹 +32.6%。煤炭跌期 +10.0%、反弹期续涨 +5.9%（净 +16.5%）；银行跌期 +3.6%、反弹期续涨 +3.8%（净 +7.5%）。高股息成为险资与长钱增量底仓，彻底不回吐。",
    },
    {
        "wave_id": "W7",
        "kind": "retain",
        "badge": "不回吐案例 2",
        "title": "W7 · 2025-02 至 2025-07：关税扰动调整 → 温和修复（银行续涨 vs 食饮全吐）",
        "primary": ("801780.SI", "银行", "#0f766e"),
        "secondary": ("000922.CSI", "中证红利", "#2563eb"),
        "contrast": ("801120.SI", "食品饮料(回吐127%)", "#ea580c"),
        "takeaway": "硬科技跌 -12.9% → 反弹 +16.0%。银行跌期 +3.8% → 反弹期大涨 +12.6%（净 +16.9%）；红利跌期 +2.4% → 反弹期 +3.2%（净 +5.6%）。但同期食品饮料跌期 +5.4% 后反弹期倒跌 -6.9%（回吐 127%）。",
    },
    {
        "wave_id": "W9",
        "kind": "retain",
        "badge": "不回吐案例 3",
        "title": "W9 · 2026-06 至 2026-09：2026 盛夏硬科技主跌浪 → 秋季反抽",
        "primary": ("801950.SI", "煤炭", "#7c3aed"),
        "secondary": ("801780.SI", "银行", "#0f766e"),
        "contrast": ("801120.SI", "食品饮料(回吐55%)", "#ea580c"),
        "takeaway": "硬科技 5 周暴跌 -34.9% → 7 周反弹 +28.5%。煤炭（+12.9% → +2.7%，净 +16.0%）与银行（+9.4% → +0.9%，净 +10.3%）稳稳守住利润；食品饮料跌期大涨 +12.3% 但反弹期回吐 -6.8%（吐 55%）。",
    },
    {
        "wave_id": "W1",
        "kind": "giveback",
        "badge": "回吐陷阱 1",
        "title": "W1 · 2023-04 至 2023-07：中特估短线见顶 → AI 光模块主升浪（集体全吐）",
        "primary": ("801780.SI", "银行(回吐140%)", "#dc2626"),
        "secondary": ("000922.CSI", "中证红利(回吐193%)", "#ea580c"),
        "contrast": ("801950.SI", "煤炭(回吐317%)", "#7c3aed"),
        "takeaway": "硬科技跌 -15.6% → 反攻 +17.0%。2023 上半年是存量博弈 + AI 首发主升浪，跌期收红的银行(+4.6%)、红利(+3.3%)、煤炭(+2.5%)在硬科技反攻时全被抽血倒亏，完整波段净收益全为负。",
    },
    {
        "wave_id": "W8",
        "kind": "giveback",
        "badge": "回吐陷阱 2",
        "title": "W8 · 2025-10 至 2026-02：年底银行避险 → 跨年硬科技猛攻 +36%（银行吐光）",
        "primary": ("801780.SI", "银行(回吐107%)", "#dc2626"),
        "secondary": ("801950.SI", "煤炭(不回吐+12.2%)", "#0f766e"),
        "contrast": ("000922.CSI", "中证红利(+3.8%)", "#2563eb"),
        "takeaway": "硬科技跌 -12.3% → 跨年猛涨 +36.0%。强如银行在跌期大涨 +8.1% 后，面对硬科技单边暴力反攻同样被抽血倒跌 -8.7%（回吐 107%）；同期煤炭因商品周期独立支撑继续涨 +4.7% 未回吐。",
    },
    {
        "wave_id": "W2",
        "kind": "giveback",
        "badge": "回吐陷阱 3",
        "title": "W2 · 2023-07 至 2023-11：非银政策脉冲“一日游” → 硬科技反弹后吐 82%",
        "primary": ("801790.SI", "非银金融(回吐82%)", "#dc2626"),
        "secondary": ("801780.SI", "银行(-3.5%)", "#64748b"),
        "contrast": ("801950.SI", "煤炭(后程+11.1%)", "#0f766e"),
        "takeaway": "硬科技跌 -18.8% → 反弹 +17.5%。7 月底政策催化下非银逆势涨 +5.2%（全场唯一红），但缺乏持续盈利支撑，硬科技企稳反弹后非银倒跌 -4.3%（回吐 82%），印证非银只适合做短线切换。",
    },
]


def draw_weekly_candles(ax, nav_slice: pd.Series, title: str, p_pos: int, t_pos: int, r_pos: int,
                        down_pct: float, reb_pct: float, overlay_series=None):
    """Draw A-share style weekly K-line candle bodies (Red=Up, Green=Down) from PrevClose to Close."""
    vals = nav_slice.values
    n = len(vals)
    xs = np.arange(n)

    # Background shading for drawdown & rebound windows
    ax.axvspan(p_pos, t_pos, color="#fee2e2", alpha=0.55, label="硬科技下跌期")
    ax.axvspan(t_pos, r_pos, color="#dcfce7", alpha=0.50, label="硬科技反弹期")

    # Draw weekly candle bodies (open_i = vals[i-1], close_i = vals[i])
    width = 0.56
    for i in range(1, n):
        o, c = vals[i - 1], vals[i]
        is_up = c >= o
        color = "#dc2626" if is_up else "#16a34a"  # A-share convention: Red Up, Green Down
        bottom = min(o, c)
        height = max(abs(c - o), 0.25)
        ax.add_patch(Rectangle((i - width / 2, bottom), width, height, facecolor=color, edgecolor=color, linewidth=0.8, alpha=0.88, zorder=3))
        # Thin connecting wick
        ax.plot([i, i], [bottom - 0.15, bottom + height + 0.15], color=color, linewidth=0.9, zorder=2)

    # Close trend line
    ax.plot(xs, vals, color="#0f172a", linewidth=1.35, alpha=0.85, zorder=4)

    # Optional comparison lines (normalized to 100 at p_pos)
    if overlay_series:
        for lbl, o_vals, col, ls in overlay_series:
            ax.plot(xs, o_vals, color=col, linewidth=1.8, linestyle=ls, marker="o", markersize=2.8, label=lbl, zorder=5)

    # Mark Peak, Trough, Rebound Peak
    ax.axvline(p_pos, color="#dc2626", linestyle="--", linewidth=0.9, alpha=0.7)
    ax.axvline(t_pos, color="#0f766e", linestyle="--", linewidth=0.9, alpha=0.7)
    ax.axvline(r_pos, color="#2563eb", linestyle=":", linewidth=0.9, alpha=0.7)

    ax.axhline(100.0, color="#94a3b8", linestyle=":", linewidth=0.8)
    ax.set_title(f"{title}   [跌期 {down_pct:+.1f}%  →  反弹期 {reb_pct:+.1f}%]", fontsize=10.5, fontweight="bold", loc="left", pad=6)
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.set_ylabel("净值(起点=100)", fontsize=9)
    ax.legend(loc="upper left", fontsize=8, frameon=True, framealpha=0.9, ncol=3)


def main():
    hard_eq, _, _, cands = load_series()
    waves, _, _ = detect_major_waves(hard_eq, cands)
    wave_map = {w["wave_id"]: w for w in waves}
    cand_map = {c[0]: (c[1], c[3]) for c in cands}

    hard_nav = (1.0 + hard_eq.fillna(0.0)).cumprod() * 100.0
    dates = hard_nav.index
    date_to_idx = {d.strftime("%Y-%m-%d"): i for i, d in enumerate(dates)}

    plt.rcParams.update({"font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"], "axes.unicode_minus": False})

    case_cards_meta = []
    for cs in CASES:
        wid = cs["wave_id"]
        w = wave_map[wid]
        p_str, t_str = w["down_period"].split(" → ")
        _, r_str = w["reb_period"].split(" → ")
        p_i, t_i, r_i = date_to_idx[p_str], date_to_idx[t_str], date_to_idx[r_str]

        # Include 2 weeks before peak and up to 2 weeks after rebound peak for visual context
        s_i = max(0, p_i - 2)
        e_i = min(len(dates) - 1, r_i + 2)
        p_pos, t_pos, r_pos = p_i - s_i, t_i - s_i, r_i - s_i

        # Normalize hard-tech to 100 at p_i
        h_slice = hard_nav.iloc[s_i : e_i + 1] / hard_nav.iloc[p_i] * 100.0

        # Primary sector K-line + secondary & contrast overlay lines
        p_code, p_lbl, _ = cs["primary"]
        s_code, s_lbl, s_col = cs["secondary"]
        c_code, c_lbl, c_col = cs["contrast"]

        def norm_slice(code):
            ser = cand_map[code][1]
            nv = (1.0 + ser.fillna(0.0)).cumprod() * 100.0
            sl = nv.iloc[s_i : e_i + 1] / nv.iloc[p_i] * 100.0
            d_r = float((nv.iloc[t_i] / nv.iloc[p_i] - 1.0) * 100.0)
            r_r = float((nv.iloc[r_i] / nv.iloc[t_i] - 1.0) * 100.0)
            return sl, d_r, r_r

        p_sl, p_d, p_r = norm_slice(p_code)
        s_sl, s_d, s_r = norm_slice(s_code)
        c_sl, c_d, c_r = norm_slice(c_code)

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12.0, 6.8), dpi=155, sharex=True)
        draw_weekly_candles(ax1, h_slice, f"硬科技（M1~M3）周K实体（红涨绿跌）", p_pos, t_pos, r_pos, w["hard_down"], w["hard_reb"])
        overlays = [
            (f"{s_lbl} ({s_d:+.1f}%→{s_r:+.1f}%)", s_sl.values, s_col, "-"),
            (f"{c_lbl} ({c_d:+.1f}%→{c_r:+.1f}%)", c_sl.values, c_col, "--"),
        ]
        draw_weekly_candles(ax2, p_sl, f"主角板块周K：{p_lbl}（叠加对比线）", p_pos, t_pos, r_pos, p_d, p_r, overlay_series=overlays)

        # Clean x-axis date ticks
        sub_dates = dates[s_i : e_i + 1]
        step = max(1, len(sub_dates) // 10)
        tick_pos = list(range(0, len(sub_dates), step))
        for special in (p_pos, t_pos, r_pos):
            if special not in tick_pos:
                tick_pos.append(special)
        tick_pos = sorted(set(tick_pos))
        ax2.set_xticks(tick_pos)
        ax2.set_xticklabels([sub_dates[idx].strftime("%y-%m-%d") for idx in tick_pos], rotation=28, ha="right", fontsize=8.5)

        fig.suptitle(cs["title"], fontsize=12.5, fontweight="bold", x=0.015, ha="left", y=0.985)
        plt.tight_layout(rect=[0, 0, 1, 0.96])
        img_name = f"case_kline_{wid}.png"
        fig.savefig(BASE_DIR / img_name)
        plt.close(fig)
        print(f"Saved {img_name}")

        case_cards_meta.append({
            "wid": wid, "kind": cs["kind"], "badge": cs["badge"], "title": cs["title"],
            "img": img_name, "takeaway": cs["takeaway"],
            "down_period": w["down_period"], "reb_period": w["reb_period"],
            "hard_down": w["hard_down"], "hard_reb": w["hard_reb"],
            "p_lbl": p_lbl, "p_d": round(p_d, 1), "p_r": round(p_r, 1),
            "s_lbl": s_lbl, "s_d": round(s_d, 1), "s_r": round(s_r, 1),
            "c_lbl": c_lbl, "c_d": round(c_d, 1), "c_r": round(c_r, 1),
        })

    # Inject Tab 10 into HTML dashboard
    html = HTML_OUT.read_text(encoding="utf-8")
    if 'data-tab="t10"' not in html:
        tab10_btn = '<button class="tab-btn" data-tab="t10">10. 典型案例周K复盘（6大场景）</button>'
        html = html.replace(
            '<button class="tab-btn" data-tab="t9">9. 时间维度与涨幅回吐检验</button>',
            '<button class="tab-btn" data-tab="t9">9. 时间维度与涨幅回吐检验</button>\n    ' + tab10_btn,
        )

        pills_html = "\n        ".join(
            f'<button class="pill {"active" if i==0 else ""}" data-kcase="{c["wid"]}">'
            f'{"🟢 " if c["kind"]=="retain" else "🔴 "}{c["badge"]}：{c["wid"]}</button>'
            for i, c in enumerate(case_cards_meta)
        )
        tab10_section = f"""
  <!-- TAB 10 -->
  <section id="t10" class="panel">
    <div class="card">
      <h2>典型波段案例周K对比复盘（红涨绿跌 · 淡红背景=硬科技下跌期，淡绿背景=硬科技反弹期）</h2>
      <p class="desc">精选 3 个「真防御不回吐」案例（🟢）与 3 个「大幅回吐陷阱」案例（🔴），直观对比硬科技与对冲板块的周K节奏。点击按钮切换案例，或点击「全部平铺」一次浏览 6 张图。</p>
      <div class="filter-bar">
        {pills_html}
        <button class="pill" data-kcase="ALL" style="margin-left:auto;border-color:#1e40af;color:#1e40af;font-weight:600;">全部 6 个案例平铺</button>
      </div>
      <div id="t10-stage"></div>
    </div>
  </section>"""

        tab10_js = f"""
// TAB 10: Case Study K-line Charts
const T10_CASES = {json.dumps(case_cards_meta, ensure_ascii=False)};
function renderT10Card(c) {{
  const bBg = c.kind === 'retain' ? '#dcfce7;color:#166534' : '#fee2e2;color:#991b1b';
  return `<div style="border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px;margin-bottom:16px;background:#fff;">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
      <div><span style="padding:2px 9px;border-radius:999px;font-size:11.5px;font-weight:700;background:${{bBg}};margin-right:8px;">${{c.badge}}</span><b style="font-size:14.5px;">${{c.title}}</b></div>
      <span style="font-size:11.5px;color:#64748b;">下跌：${{c.down_period}} ｜ 反弹：${{c.reb_period}}</span>
    </div>
    <div class="callout" style="margin-bottom:10px;">${{c.takeaway}}</div>
    <img src="${{c.img}}" style="width:100%;max-width:1180px;border:1px solid #e2e8f0;border-radius:8px;" alt="${{c.title}}">
  </div>`;
}}
function renderT10(wid) {{
  const list = wid === 'ALL' ? T10_CASES : T10_CASES.filter(x => x.wid === wid);
  document.getElementById('t10-stage').innerHTML = list.map(renderT10Card).join('');
}}
document.querySelectorAll('[data-kcase]').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('[data-kcase]').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  renderT10(b.dataset.kcase);
}}));
renderT10('W3');
"""

        html = html.replace("\n</div>\n<script>", "\n" + tab10_section + "\n</div>\n<script>")
        html = html.replace("\n</script>", "\n" + tab10_js + "\n</script>")

        # Add jump button in Tab 0 Conclusion 7 + nav table row
        html = html.replace(
            '<button class="jump-btn" onclick="switchTab(\'t9\')">→ Tab 9：时间维度回吐与10大波段复盘</button>',
            '<button class="jump-btn" onclick="switchTab(\'t9\')">→ Tab 9：时间维度回吐与10大波段复盘</button>\n          <button class="jump-btn" onclick="switchTab(\'t10\')">→ Tab 10：6大典型案例周K图</button>',
            1,
        )
        t10_nav = '          <tr><td><b>Tab 10 · 典型案例周K复盘</b></td><td>3个不回吐 + 3个大幅回吐的真实波段双栏周K对比图</td><td>直观复盘历史实盘节奏，区分真防御与一日游陷阱</td><td><button class="jump-btn" onclick="switchTab(\'t10\')">打开 Tab 10</button></td></tr>\n        </tbody>'
        html = html.replace(
            '<td><button class="jump-btn" onclick="switchTab(\'t9\')">打开 Tab 9</button></td></tr>\n        </tbody>',
            '<td><button class="jump-btn" onclick="switchTab(\'t9\')">打开 Tab 9</button></td></tr>\n' + t10_nav,
            1,
        )
        HTML_OUT.write_text(html, encoding="utf-8")
        print(f"Injected Tab 10 into {HTML_OUT} ({len(html)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
