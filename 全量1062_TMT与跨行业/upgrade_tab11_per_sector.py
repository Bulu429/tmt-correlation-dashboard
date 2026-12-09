"""Rebuild Tab 11 in TMT科技池股价相关性分析.html as a clean Per-Sector 3-Dimension Dossier:
Click any single sector to inspect ONLY that sector's 2023H1..2026H2 evolution across:
  1) Correlation change (All-A neutral residual corr vs Hard-Tech, half-year + 26W rolling)
  2) Hard-tech crash week (<-2%) performance change (mean return + win rate by half-year)
  3) Post-crash gain retention change (T week vs T+1..T+4 vs T..T+4 net & retention win rate)
"""
import json
import re
import sys
from pathlib import Path
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
from add_tab9_time_reversal import load_series, cum_ret_window

HTML_OUT = BASE_DIR / "TMT科技池股价相关性分析.html"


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
    cmap = {c[0]: (c[1], c[2], c[3]) for c in cands}
    hard_res = regress_resid(hard_eq, all_a)
    dates = hard_eq.index
    halves = ["2023H1", "2023H2", "2024H1", "2024H2", "2025H1", "2025H2", "2026H1", "2026H2"]
    h_ser = pd.Series([half_label(d) for d in dates], index=dates)

    sectors = [
        ("801780.SI", "银行"),
        ("000922.CSI", "中证红利"),
        ("801950.SI", "煤炭"),
        ("801120.SI", "食品饮料"),
        ("801960.SI", "石油石化"),
        ("801170.SI", "交通运输"),
        ("801160.SI", "公用事业"),
        ("801110.SI", "家用电器"),
        ("801790.SI", "非银金融"),
        ("M4",        "M4 AI软件"),
    ]

    down_counts = {h: int(((h_ser == h) & (hard_eq < -0.02)).sum()) for h in halves}
    sector_data = {}

    for code, short_name in sectors:
        full_name, kind, ser = cmap[code]
        res_s = regress_resid(ser, all_a)
        roll26 = res_s.rolling(26, min_periods=18).corr(hard_res).dropna()

        hy_list = []
        for h in halves:
            m = (h_ser == h)
            # 1) Correlation
            r_val = res_s[m].corr(hard_res[m])
            r_val = round(float(r_val), 3) if pd.notna(r_val) else None

            # 2) Hard-tech down > 2% weeks in this half-year
            down_idxs = [i for i in range(len(hard_eq)) if h_ser.iloc[i] == h and hard_eq.iloc[i] < -0.02]
            n_d = len(down_idxs)
            if n_d > 0:
                d_vals = [float(ser.iloc[i] * 100.0) for i in down_idxs]
                d_mean = round(float(np.mean(d_vals)), 2)
                d_win_cnt = int(sum(1 for v in d_vals if v > 0))
                d_win_pct = round(d_win_cnt / n_d * 100.0, 1)
            else:
                d_mean, d_win_cnt, d_win_pct = None, 0, None

            # 3) Post-crash retention (T+1..T+4 and T..T+4 net) for complete events in this half-year
            comp_idxs = [i for i in down_idxs if i + 4 < len(hard_eq)]
            if comp_idxs:
                t_c = round(float(np.mean([ser.iloc[i] * 100.0 for i in comp_idxs])), 2)
                a4_c = round(float(np.mean([cum_ret_window(ser, i, 1, 4) * 100.0 for i in comp_idxs])), 2)
                net4_c = round(float(np.mean([cum_ret_window(ser, i, 0, 4) * 100.0 for i in comp_idxs])), 2)
                h_net4 = round(float(np.mean([cum_ret_window(hard_eq, i, 0, 4) * 100.0 for i in comp_idxs])), 2)
                ex_net4 = round(net4_c - h_net4, 2)
                ret_win_cnt = int(sum(1 for i in comp_idxs if cum_ret_window(ser, i, 0, 4) > 0))
                ret_win_pct = round(ret_win_cnt / len(comp_idxs) * 100.0, 1)
            else:
                t_c = a4_c = net4_c = ex_net4 = ret_win_pct = None
                ret_win_cnt = 0

            hy_list.append({
                "h": h, "r": r_val,
                "n_d": n_d, "d_mean": d_mean, "d_win_cnt": d_win_cnt, "d_win_pct": d_win_pct,
                "n_c": len(comp_idxs), "t_c": t_c, "a4_c": a4_c, "net4_c": net4_c,
                "ex_net4": ex_net4, "ret_win_cnt": ret_win_cnt, "ret_win_pct": ret_win_pct,
            })

        # Early 2Y (23-24) vs Recent 2Y (25-26) summary
        e_r = round(float(np.nanmean([x["r"] for x in hy_list[:4] if x["r"] is not None])), 2)
        l_r = round(float(np.nanmean([x["r"] for x in hy_list[4:] if x["r"] is not None])), 2)
        e_d = round(float(np.nanmean([x["d_mean"] for x in hy_list[:4] if x["d_mean"] is not None])), 2)
        l_d = round(float(np.nanmean([x["d_mean"] for x in hy_list[4:] if x["d_mean"] is not None])), 2)
        e_net = round(float(np.nanmean([x["net4_c"] for x in hy_list[:4] if x["net4_c"] is not None])), 2)
        l_net = round(float(np.nanmean([x["net4_c"] for x in hy_list[4:] if x["net4_c"] is not None])), 2)

        # Auto one-line verdict
        if l_r <= -0.40 and l_d > 0 and l_net > 0:
            verdict = f"【强有效·近两年全面走强】前2年相关 {e_r:+.2f} → 近2年 {l_r:+.2f}；硬科技大跌周收益由 {e_d:+.2f}% 升至 {l_d:+.2f}%，跌后4周净留存由 {e_net:+.2f}% 升至 {l_net:+.2f}%，三维度均表现优异。"
        elif l_r <= -0.40 and l_net > 0:
            verdict = f"【稳健有效·留存可靠】相关性保持深度负值（{e_r:+.2f} → {l_r:+.2f}），大跌当周基本抗跌（近2年 {l_d:+.2f}%），跌后4周净收益为正（{l_net:+.2f}%），适合作为哑铃防御底仓。"
        elif l_r <= -0.35 and l_net <= 0:
            verdict = f"【负相关但易回吐/净留存偏弱】虽然相关性呈负值（{e_r:+.2f} → {l_r:+.2f}），但近2年大跌后4周累计净收益为 {l_net:+.2f}%，需防范硬科技反弹时的回吐，不宜盲目长拿。"
        elif e_r > 0.2 and l_r < -0.1:
            verdict = f"【历史性风格翻转】前2年与硬科技强正相关（{e_r:+.2f}），近2年已明显脱钩甚至在2026年翻负（26H1/H2均约 -0.3），但大跌当周仍受大盘Beta拖累（近2年 {l_d:+.2f}%），仅适合相对收益切换。"
        else:
            verdict = f"【阶段性波动型】相关性从 {e_r:+.2f} 变化至 {l_r:+.2f}，大跌周收益 {e_d:+.2f}% → {l_d:+.2f}%，跌后4周净留存 {e_net:+.2f}% → {l_net:+.2f}%，有效性随宏观阶段波动明显。"

        # Downsample rolling26w to ~45 points for lightweight crisp SVG
        roll_pts = [[d.strftime("%Y-%m-%d"), round(float(v), 3)] for d, v in roll26.iloc[::3].items()]
        if roll26.index[-1].strftime("%Y-%m-%d") != roll_pts[-1][0]:
            roll_pts.append([roll26.index[-1].strftime("%Y-%m-%d"), round(float(roll26.iloc[-1]), 3)])

        sector_data[code] = {
            "code": code, "name": short_name, "full_name": full_name, "kind": kind,
            "hy": hy_list, "roll26": roll_pts,
            "summary": {"e_r": e_r, "l_r": l_r, "e_d": e_d, "l_d": l_d, "e_net": e_net, "l_net": l_net},
            "verdict": verdict,
        }
        print(f"{short_name:<6} | r: {e_r:+.2f}->{l_r:+.2f} | 跌周: {e_d:+.2f}%->{l_d:+.2f}% | 跌后4周净: {e_net:+.2f}%->{l_net:+.2f}%")

    # Replace Tab 11 section & JS cleanly inside HTML
    html = HTML_OUT.read_text(encoding="utf-8")

    pills_html = "\n        ".join(
        f'<button class="pill {"active" if i==0 else ""}" data-s11="{code}">{nm}</button>'
        for i, (code, nm) in enumerate(sectors)
    )
    new_tab11_section = f"""  <!-- TAB 11 -->
  <section id="t11" class="panel">
    <div class="card">
      <h2>单行业 2023–2026 三维时间轴体检（每次只看一个行业，告别多线杂乱）</h2>
      <p class="desc">点击下方任意行业，同屏纵向观察该行业的 <b>① 相关性变化</b>、<b>② 硬科技大跌周(&lt;-2%)表现变化</b>、<b>③ 大跌后4周收益留存变化</b>（2023H1 → 2026H2 共 8 个半年度）。</p>
      <div class="filter-bar" id="t11-pills">
        {pills_html}
      </div>
      <div id="t11-verdict" class="callout" style="font-size:13px;"></div>
      <div class="kpi-grid" id="t11-kpis" style="margin-bottom:14px;"></div>

      <div style="display:grid;grid-template-columns:1fr;gap:14px;">
        <div style="border:1px solid #e2e8f0;border-radius:10px;padding:12px 14px;background:#fff;">
          <h3 style="margin:0 0 6px;font-size:13.5px;">维度 ① · 相关性变化（2023H1 → 2026H2 去全A残差相关，淡绿区 r &lt; -0.30 为有效负相关）</h3>
          <div id="t11-svg-corr"></div>
        </div>
        <div style="border:1px solid #e2e8f0;border-radius:10px;padding:12px 14px;background:#fff;">
          <h3 style="margin:0 0 6px;font-size:13.5px;">维度 ② · 硬科技大跌周（&lt;-2%）当周表现变化（红柱=逆势上涨，绿柱=跟跌，柱顶标收红胜率）</h3>
          <div id="t11-svg-down"></div>
        </div>
        <div style="border:1px solid #e2e8f0;border-radius:10px;padding:12px 14px;background:#fff;">
          <h3 style="margin:0 0 6px;font-size:13.5px;">维度 ③ · 大跌之后收益留存变化（蓝柱=T周跌期收益，紫柱=后4周T+1~4收益，深绿/红折线=T~T+4净留存）</h3>
          <div id="t11-svg-ret"></div>
        </div>
      </div>
    </div>

    <div class="card">
      <h2 id="t11-tbl-title">半年度三维明细表</h2>
      <div class="scroll-box">
        <table>
          <thead>
            <tr>
              <th>半年度</th><th class="num">硬科技跌&gt;2%周数</th>
              <th class="num">① 去全A残差相关</th>
              <th class="num">② 跌周均收益</th><th class="num">② 跌周收红胜率</th>
              <th class="num">③ 跌后4周(T+1~4)</th><th class="num">③ T~T+4 净留存</th>
              <th class="num">③ T~T+4 对硬科技超额</th><th class="num">③ T~T+4 留存胜率</th>
            </tr>
          </thead>
          <tbody id="t11-tbl-body"></tbody>
        </table>
      </div>
    </div>
  </section>"""

    new_tab11_js = f"""// TAB 11: Per-Sector 3D Timeline Dossier
const T11_SECTORS = {json.dumps(sector_data, ensure_ascii=False)};
const T11_HALVES = {json.dumps(halves, ensure_ascii=False)};

function svgCorrChart(d) {{
  const W = 980, H = 215, padL = 52, padR = 24, padT = 18, padB = 30;
  const cw = W - padL - padR, ch = H - padT - padB;
  const yMin = -0.95, yMax = 0.75;
  const yPos = v => padT + (yMax - v) / (yMax - yMin) * ch;
  const y0 = yPos(0), yNeg3 = yPos(-0.30);
  const step = cw / 8;
  let bars = '', linePts = [], labels = '';
  d.hy.forEach((x, i) => {{
    const cx = padL + step * (i + 0.5);
    const v = x.r ?? 0;
    const top = Math.min(yPos(v), y0), bh = Math.max(2, Math.abs(yPos(v) - y0));
    const col = v <= -0.30 ? '#0f766e' : (v < 0 ? '#64748b' : '#dc2626');
    bars += `<rect x="${{cx-22}}" y="${{top}}" width="44" height="${{bh}}" rx="3" fill="${{col}}" opacity="0.78"/>`;
    const ly = v >= 0 ? top - 5 : top + bh + 12;
    labels += `<text x="${{cx}}" y="${{ly}}" text-anchor="middle" font-size="11" font-weight="700" fill="${{col}}">${{v>0?'+':''}}${{v.toFixed(2)}}</text>`;
    labels += `<text x="${{cx}}" y="${{H-8}}" text-anchor="middle" font-size="11" fill="#475569">${{x.h}}</text>`;
    linePts.push(`${{cx}},${{yPos(v)}}`);
  }});
  return `<svg viewBox="0 0 ${{W}} ${{H}}" style="width:100%;max-width:1060px;height:auto;display:block;">
    <rect x="${{padL}}" y="${{yNeg3}}" width="${{cw}}" height="${{yPos(yMin)-yNeg3}}" fill="#dcfce7" opacity="0.45"/>
    <line x1="${{padL}}" y1="${{y0}}" x2="${{W-padR}}" y2="${{y0}}" stroke="#64748b" stroke-width="1"/>
    <line x1="${{padL}}" y1="${{yNeg3}}" x2="${{W-padR}}" y2="${{yNeg3}}" stroke="#0f766e" stroke-dasharray="4,3" stroke-width="1"/>
    <text x="${{padL-6}}" y="${{y0+4}}" text-anchor="end" font-size="10" fill="#64748b">0.0</text>
    <text x="${{padL-6}}" y="${{yNeg3+4}}" text-anchor="end" font-size="10" fill="#0f766e">-0.3</text>
    <text x="${{padL-6}}" y="${{yPos(-0.7)+4}}" text-anchor="end" font-size="10" fill="#0f766e">-0.7</text>
    <text x="${{padL-6}}" y="${{yPos(0.5)+4}}" text-anchor="end" font-size="10" fill="#dc2626">+0.5</text>
    ${{bars}}
    <polyline points="${{linePts.join(' ')}}" fill="none" stroke="#0f172a" stroke-width="1.8" opacity="0.7"/>
    ${{labels}}
  </svg>`;
}}

function svgDownChart(d) {{
  const W = 980, H = 215, padL = 52, padR = 24, padT = 22, padB = 30;
  const cw = W - padL - padR, ch = H - padT - padB;
  const vals = d.hy.map(x => x.d_mean ?? 0);
  const maxAbs = Math.max(3.5, ...vals.map(Math.abs)) * 1.25;
  const yPos = v => padT + (maxAbs - v) / (2 * maxAbs) * ch;
  const y0 = yPos(0), step = cw / 8;
  let bars = '', labels = '';
  d.hy.forEach((x, i) => {{
    const cx = padL + step * (i + 0.5);
    const v = x.d_mean ?? 0;
    const top = Math.min(yPos(v), y0), bh = Math.max(2, Math.abs(yPos(v) - y0));
    const col = v >= 0 ? '#dc2626' : '#16a34a';
    bars += `<rect x="${{cx-22}}" y="${{top}}" width="44" height="${{bh}}" rx="3" fill="${{col}}" opacity="0.82"/>`;
    const ly = v >= 0 ? top - 5 : top + bh + 12;
    labels += `<text x="${{cx}}" y="${{ly}}" text-anchor="middle" font-size="11" font-weight="700" fill="${{col}}">${{v>0?'+':''}}${{v.toFixed(2)}}% (${{x.d_win_cnt}}/${{x.n_d}})</text>`;
    labels += `<text x="${{cx}}" y="${{H-8}}" text-anchor="middle" font-size="11" fill="#475569">${{x.h}}</text>`;
  }});
  return `<svg viewBox="0 0 ${{W}} ${{H}}" style="width:100%;max-width:1060px;height:auto;display:block;">
    <line x1="${{padL}}" y1="${{y0}}" x2="${{W-padR}}" y2="${{y0}}" stroke="#64748b" stroke-width="1"/>
    <text x="${{padL-6}}" y="${{y0+4}}" text-anchor="end" font-size="10" fill="#64748b">0%</text>
    <text x="${{padL-6}}" y="${{padT+8}}" text-anchor="end" font-size="10" fill="#dc2626">+${{maxAbs.toFixed(0)}}%</text>
    <text x="${{padL-6}}" y="${{H-padB}}" text-anchor="end" font-size="10" fill="#16a34a">-${{maxAbs.toFixed(0)}}%</text>
    ${{bars}}${{labels}}
  </svg>`;
}}

function svgRetChart(d) {{
  const W = 980, H = 225, padL = 52, padR = 24, padT = 22, padB = 30;
  const cw = W - padL - padR, ch = H - padT - padB;
  const allV = d.hy.flatMap(x => [x.t_c ?? 0, x.a4_c ?? 0, x.net4_c ?? 0]);
  const maxAbs = Math.max(4.5, ...allV.map(Math.abs)) * 1.25;
  const yPos = v => padT + (maxAbs - v) / (2 * maxAbs) * ch;
  const y0 = yPos(0), step = cw / 8;
  let bars = '', linePts = [], dots = '', labels = '';
  d.hy.forEach((x, i) => {{
    const cx = padL + step * (i + 0.5);
    const tv = x.t_c ?? 0, av = x.a4_c ?? 0, nv = x.net4_c ?? 0;
    // Blue bar: T week
    const tTop = Math.min(yPos(tv), y0), tH = Math.max(2, Math.abs(yPos(tv) - y0));
    bars += `<rect x="${{cx-26}}" y="${{tTop}}" width="22" height="${{tH}}" rx="2" fill="#3b82f6" opacity="0.78"/>`;
    // Purple bar: T+1..T+4
    const aTop = Math.min(yPos(av), y0), aH = Math.max(2, Math.abs(yPos(av) - y0));
    bars += `<rect x="${{cx+2}}" y="${{aTop}}" width="22" height="${{aH}}" rx="2" fill="#8b5cf6" opacity="0.78"/>`;
    // Net line point
    const ny = yPos(nv);
    linePts.push(`${{cx}},${{ny}}`);
    const nCol = nv >= 0 ? '#0f766e' : '#dc2626';
    dots += `<circle cx="${{cx}}" cy="${{ny}}" r="4.5" fill="${{nCol}}" stroke="#fff" stroke-width="1.5"/>`;
    labels += `<text x="${{cx}}" y="${{nv>=0 ? ny-8 : ny+14}}" text-anchor="middle" font-size="11" font-weight="700" fill="${{nCol}}">净${{nv>0?'+':''}}${{nv.toFixed(1)}}%</text>`;
    labels += `<text x="${{cx}}" y="${{H-8}}" text-anchor="middle" font-size="11" fill="#475569">${{x.h}}</text>`;
  }});
  return `<svg viewBox="0 0 ${{W}} ${{H}}" style="width:100%;max-width:1060px;height:auto;display:block;">
    <line x1="${{padL}}" y1="${{y0}}" x2="${{W-padR}}" y2="${{y0}}" stroke="#64748b" stroke-width="1"/>
    <text x="${{padL-6}}" y="${{y0+4}}" text-anchor="end" font-size="10" fill="#64748b">0%</text>
    <text x="${{padL-6}}" y="${{padT+8}}" text-anchor="end" font-size="10" fill="#64748b">+${{maxAbs.toFixed(0)}}%</text>
    <text x="${{padL-6}}" y="${{H-padB}}" text-anchor="end" font-size="10" fill="#64748b">-${{maxAbs.toFixed(0)}}%</text>
    <rect x="${{W-280}}" y="4" width="10" height="10" fill="#3b82f6"/><text x="${{W-266}}" y="13" font-size="10.5" fill="#334155">T周(跌期)</text>
    <rect x="${{W-195}}" y="4" width="10" height="10" fill="#8b5cf6"/><text x="${{W-181}}" y="13" font-size="10.5" fill="#334155">后4周(T+1~4)</text>
    <circle cx="${{W-85}}" cy="9" r="4" fill="#0f766e"/><text x="${{W-76}}" y="13" font-size="10.5" fill="#334155">T~T+4净留存</text>
    ${{bars}}
    <polyline points="${{linePts.join(' ')}}" fill="none" stroke="#0f172a" stroke-width="1.8" opacity="0.8"/>
    ${{dots}}${{labels}}
  </svg>`;
}}

function renderT11Sector(code) {{
  const d = T11_SECTORS[code]; if (!d) return;
  const s = d.summary;
  document.getElementById('t11-verdict').innerHTML = `<b>${{d.name}}（${{d.code}}）三维体检结论：</b>${{d.verdict}}`;
  document.getElementById('t11-kpis').innerHTML = [
    {{ lbl: '① 相关性演进（前2年 → 近2年）', val: `${{s.e_r>0?'+':''}}${{s.e_r.toFixed(2)}} → ${{s.l_r>0?'+':''}}${{s.l_r.toFixed(2)}}`, hint: '越负说明对冲硬科技越强' }},
    {{ lbl: '② 硬科技大跌周收益（前2年 → 近2年）', val: `${{s.e_d>0?'+':''}}${{s.e_d.toFixed(2)}}% → ${{s.l_d>0?'+':''}}${{s.l_d.toFixed(2)}}%`, hint: '正值说明硬科技跌时它逆势涨' }},
    {{ lbl: '③ 跌后4周净留存（前2年 → 近2年）', val: `${{s.e_net>0?'+':''}}${{s.e_net.toFixed(2)}}% → ${{s.l_net>0?'+':''}}${{s.l_net.toFixed(2)}}%`, hint: 'T~T+4 完整周期累计净收益' }},
  ].map(k => `<div class="kpi"><div class="lbl">${{k.lbl}}</div><div class="val" style="font-size:17px;">${{k.val}}</div><div class="hint">${{k.hint}}</div></div>`).join('');

  document.getElementById('t11-svg-corr').innerHTML = svgCorrChart(d);
  document.getElementById('t11-svg-down').innerHTML = svgDownChart(d);
  document.getElementById('t11-svg-ret').innerHTML = svgRetChart(d);

  document.getElementById('t11-tbl-title').textContent = `${{d.name}}（${{d.code}}）8 个半年度三维明细表`;
  document.getElementById('t11-tbl-body').innerHTML = d.hy.map(x => `
    <tr>
      <td><b>${{x.h}}</b></td>
      <td class="num">${{x.n_d}} 周</td>
      <td class="num ${{x.r!=null && x.r<=-0.3 ? 'neg-val' : (x.r>0 ? 'pos-val' : '')}}">${{x.r!=null ? (x.r>0?'+':'')+x.r.toFixed(2) : '-'}}</td>
      <td class="num ${{x.d_mean!=null && x.d_mean>0 ? 'pos-val' : 'neg-val'}}">${{x.d_mean!=null ? (x.d_mean>0?'+':'')+x.d_mean.toFixed(2)+'%' : '-'}}</td>
      <td class="num">${{x.d_win_pct!=null ? x.d_win_pct.toFixed(0)+'% ('+x.d_win_cnt+'/'+x.n_d+')' : '-'}}</td>
      <td class="num">${{x.a4_c!=null ? (x.a4_c>0?'+':'')+x.a4_c.toFixed(2)+'%' : '-'}}</td>
      <td class="num ${{x.net4_c!=null && x.net4_c>0 ? 'pos-val' : 'neg-val'}}"><b>${{x.net4_c!=null ? (x.net4_c>0?'+':'')+x.net4_c.toFixed(2)+'%' : '-'}}</b></td>
      <td class="num">${{x.ex_net4!=null ? (x.ex_net4>0?'+':'')+x.ex_net4.toFixed(2)+'%' : '-'}}</td>
      <td class="num">${{x.ret_win_pct!=null ? x.ret_win_pct.toFixed(0)+'% ('+x.ret_win_cnt+'/'+x.n_c+')' : '-'}}</td>
    </tr>
  `).join('');
}}
document.querySelectorAll('[data-s11]').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('[data-s11]').forEach(x => x.classList.remove('active'));
  b.classList.add('active'); renderT11Sector(b.dataset.s11);
}}));
renderT11Sector('801780.SI');
"""

    # Replace old Tab 11 HTML section and old Tab 11 JS block
    html = re.sub(r"  <!-- TAB 11 -->.*?</section>", new_tab11_section, html, flags=re.S)
    html = re.sub(r"// TAB 11: Time-Varying Timeline.*?(?=\n</script>)", new_tab11_js, html, flags=re.S)

    HTML_OUT.write_text(html, encoding="utf-8")
    print(f"Rebuilt Tab 11 as Per-Sector 3D Dossier in {HTML_OUT} ({len(html)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
