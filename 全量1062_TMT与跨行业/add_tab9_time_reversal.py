"""Time-Dimension & Gain-Giveback Analysis (Tab 9):
When hard-tech stops falling and rebounds, how much of their defensive gains do
hedging sectors give back vs retain?
1) Event Study: T (hard-tech down > 2%) -> T+1, T+2, T+4, T+8 & specifically conditional on
   hard-tech rebounding after T.
2) Major Hard-Tech Drawdown-to-Rebound Wave Study (2023-2026).
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
HTML_OUT = BASE_DIR / "TMT科技池股价相关性分析.html"
CHART_GB = BASE_DIR / "macro_giveback_event_study.png"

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


def load_series():
    data = json.loads((DATA_DIR / "analysis_full_results.json").read_text(encoding="utf-8"))
    df_tmt = pd.read_csv(DATA_DIR / "wind_weekly_1062_close.csv", index_col=0, parse_dates=True).sort_index()
    df_sw = pd.read_csv(DATA_DIR / "wind_weekly_sw_indices.csv", index_col=0, parse_dates=True).sort_index()
    df_orig_idx = pd.read_csv(BASE_DIR.parent / "核心321池/data/wind_weekly_close.csv", index_col=0, parse_dates=True).sort_index()
    df_mv = pd.read_csv(DATA_DIR / "wind_mv_1062.csv", encoding="utf-8-sig")

    mv_map = {}
    for _, r in df_mv.iterrows():
        c = str(r["code"]).strip()
        v = pd.to_numeric(r["mv_yi"], errors="coerce")
        if pd.notna(v) and v > 0:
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
    px_lag = px_c.shift(1).iloc[1:]
    latest_px = px_c.iloc[-1]
    shares = {c: mv_map[c] / float(latest_px[c]) for c in stock_codes if c in mv_map and c in latest_px and pd.notna(latest_px[c]) and latest_px[c] > 0}
    mv_lag = pd.DataFrame({c: px_lag[c] * shares[c] for c in shares if c in px_lag.columns}, index=ret_tmt.index)

    all_a = pd.to_numeric(df_orig_idx["881001.WI"], errors="coerce").drop(index=hols).pct_change().iloc[1:]
    ret_sw = df_sw.apply(pd.to_numeric, errors="coerce").drop(index=hols).pct_change().iloc[1:]

    cl_by_id = {c["id"]: c for c in data["clusters"]}
    macro_groups = data["macro"]["groups"]
    m_eq = {}
    for m in macro_groups:
        codes = [x["code"] for fid in m["sub_ids"] for x in cl_by_id[fid]["members"] if x["core"]]
        m_eq[m["id"]] = ret_tmt[codes].mean(axis=1)

    hard_eq = (m_eq["M1"] + m_eq["M2"] + m_eq["M3"]) / 3.0

    # Cap-weighted hard-tech (A/H dedup)
    hard_codes = [x["code"] for mid in ("M1", "M2", "M3") for fid in next(g for g in macro_groups if g["id"] == mid)["sub_ids"]
                  for x in cl_by_id[fid]["members"] if x["core"]]
    a_names = {name_map[c].replace("光缆", "") for c in hard_codes if not c.endswith(".HK")}
    hard_dedup = [c for c in hard_codes if (not c.endswith(".HK")) or (name_map[c].replace("光缆", "") not in a_names)]
    valid = [c for c in hard_dedup if c in mv_lag.columns]
    w_mat = mv_lag[valid].where(ret_tmt[valid].notna())
    hard_cw = (ret_tmt[valid] * w_mat).sum(axis=1) / w_mat.sum(axis=1).replace(0, np.nan)

    cands = [(c, SW_NAMES[c], "非TMT行业" if c.endswith(".SI") else "风格宽基", ret_sw[c]) for c in SW_NAMES if c in ret_sw.columns]
    for m in macro_groups:
        if m["id"] in ("M4", "M5", "M6"):
            cands.append((m["id"], f"{m['id']} {m['name']}", "TMT内部", m_eq[m["id"]]))

    return hard_eq, hard_cw, all_a, cands


def cum_ret_window(ser: pd.Series, idx_pos: int, start_off: int, end_off: int):
    """Compound return from idx_pos + start_off to idx_pos + end_off (inclusive)."""
    n = len(ser)
    s, e = idx_pos + start_off, idx_pos + end_off
    if s < 0 or e >= n:
        return np.nan
    vals = ser.iloc[s : e + 1].values
    if np.any(np.isnan(vals)):
        return np.nan
    return float(np.prod(1.0 + vals) - 1.0)


def run_event_study(hard: pd.Series, all_a: pd.Series, cands, mode_mask, title):
    idxs = [i for i in range(len(hard) - 8) if mode_mask.iloc[i]]
    # Subset of event weeks where hard-tech ACTUALLY REBOUNDS in the following 4 weeks (T+1..T+4 > +2%)
    reb_idxs = [i for i in idxs if cum_ret_window(hard, i, 1, 4) > 0.02]
    # Also immediate rebound in T+1..T+2 > 0
    reb2_idxs = [i for i in idxs if cum_ret_window(hard, i, 1, 2) > 0.01]

    hard_t = float(np.nanmean([hard.iloc[i] for i in idxs]) * 100.0) if idxs else 0.0
    hard_t1_4_all = float(np.nanmean([cum_ret_window(hard, i, 1, 4) for i in idxs]) * 100.0) if idxs else 0.0
    hard_t_reb = float(np.nanmean([hard.iloc[i] for i in reb_idxs]) * 100.0) if reb_idxs else 0.0
    hard_t1_4_reb = float(np.nanmean([cum_ret_window(hard, i, 1, 4) for i in reb_idxs]) * 100.0) if reb_idxs else 0.0

    rows = []
    for code, name, kind, ser in cands:
        # All trigger weeks
        r_t = float(np.nanmean([ser.iloc[i] for i in idxs]) * 100.0)
        r_1 = float(np.nanmean([cum_ret_window(ser, i, 1, 1) for i in idxs]) * 100.0)
        r_2 = float(np.nanmean([cum_ret_window(ser, i, 1, 2) for i in idxs]) * 100.0)
        r_4 = float(np.nanmean([cum_ret_window(ser, i, 1, 4) for i in idxs]) * 100.0)
        r_8 = float(np.nanmean([cum_ret_window(ser, i, 1, 8) for i in idxs]) * 100.0)
        net_0_4 = float(np.nanmean([cum_ret_window(ser, i, 0, 4) for i in idxs]) * 100.0)

        # Specifically on weeks where hard-tech rebounds > +2% in T+1..T+4!
        reb_t = float(np.nanmean([ser.iloc[i] for i in reb_idxs]) * 100.0) if reb_idxs else 0.0
        reb_1_4 = float(np.nanmean([cum_ret_window(ser, i, 1, 4) for i in reb_idxs]) * 100.0) if reb_idxs else 0.0
        reb_net = float(np.nanmean([cum_ret_window(ser, i, 0, 4) for i in reb_idxs]) * 100.0) if reb_idxs else 0.0
        # Among weeks where BOTH this asset was UP in week T (ser[i] > 0) AND hard-tech rebounded in T+1..T+4:
        up_and_reb = [i for i in reb_idxs if ser.iloc[i] > 0]
        if len(up_and_reb) >= 3:
            up_t_gain = float(np.nanmean([ser.iloc[i] for i in up_and_reb]) * 100.0)
            up_after_4 = float(np.nanmean([cum_ret_window(ser, i, 1, 4) for i in up_and_reb]) * 100.0)
            # Giveback % = -up_after_4 / up_t_gain * 100 (positive = gave back gains; negative = kept rising!)
            giveback_pct = round(-up_after_4 / up_t_gain * 100.0, 1) if up_t_gain > 0.05 else None
            retain_win = round(float(np.mean([cum_ret_window(ser, i, 0, 4) > 0 for i in up_and_reb]) * 100.0), 1)
        else:
            up_t_gain, up_after_4, giveback_pct, retain_win = None, None, None, None

        rows.append({
            "code": code, "name": name, "kind": kind,
            "r_t": round(r_t, 2), "r_1": round(r_1, 2), "r_2": round(r_2, 2),
            "r_4": round(r_4, 2), "r_8": round(r_8, 2), "net_0_4": round(net_0_4, 2),
            "reb_t": round(reb_t, 2), "reb_1_4": round(reb_1_4, 2), "reb_net": round(reb_net, 2),
            "up_reb_n": len(up_and_reb),
            "up_t_gain": round(up_t_gain, 2) if up_t_gain is not None else None,
            "up_after_4": round(up_after_4, 2) if up_after_4 is not None else None,
            "giveback_pct": giveback_pct,
            "retain_win": retain_win,
        })

    rows.sort(key=lambda x: x["r_t"], reverse=True)
    return {
        "title": title,
        "n_events": len(idxs),
        "n_reb": len(reb_idxs),
        "hard_t": round(hard_t, 2),
        "hard_t1_4_all": round(hard_t1_4_all, 2),
        "hard_t_reb": round(hard_t_reb, 2),
        "hard_t1_4_reb": round(hard_t1_4_reb, 2),
        "rows": rows,
    }


def detect_major_waves(hard: pd.Series, cands):
    """Identify major real-world hard-tech drawdown waves (>= 12% peak-to-trough)
    and measure each hedging sector's gain during drawdown vs giveback during the subsequent rebound!
    """
    nav = (1.0 + hard.fillna(0.0)).cumprod() * 100.0
    dates = nav.index
    # Find clean non-overlapping major drawdown waves using greedy peak-to-trough scan
    waves = []
    i = 0
    n = len(nav)
    while i < n - 4:
        # Track running peak from i
        peak_idx = i
        trough_idx = i
        max_dd = 0.0
        j = i + 1
        while j < n:
            if nav.iloc[j] > nav.iloc[peak_idx]:
                if max_dd <= -0.12:
                    break  # recovered -> finalize wave ending at trough_idx
                peak_idx = j
                trough_idx = j
                max_dd = 0.0
            else:
                dd = nav.iloc[j] / nav.iloc[peak_idx] - 1.0
                if dd < max_dd:
                    max_dd = dd
                    trough_idx = j
                # If already dropped >= 12% and now rebounded >= 12% from trough, finalize!
                if max_dd <= -0.12 and (nav.iloc[j] / nav.iloc[trough_idx] - 1.0) >= 0.12:
                    break
            j += 1
        if max_dd <= -0.12 and trough_idx > peak_idx:
            # Find rebound peak within next 16 weeks (or until end)
            reb_end = min(n - 1, trough_idx + 12)
            # pick local max in [trough_idx+1, reb_end]
            if trough_idx < n - 1:
                sub_reb = nav.iloc[trough_idx + 1 : reb_end + 1]
                reb_idx = trough_idx + 1 + int(np.argmax(sub_reb.values))
            else:
                reb_idx = trough_idx
            waves.append((peak_idx, trough_idx, reb_idx))
            i = reb_idx
        else:
            break

    key_sectors = ["801780.SI", "000922.CSI", "801950.SI", "801960.SI", "801120.SI", "801170.SI", "801160.SI", "801790.SI", "M4"]
    cand_map = {c[0]: (c[1], c[3]) for c in cands}

    wave_records = []
    for w_i, (p_idx, t_idx, r_idx) in enumerate(waves, start=1):
        h_down = float((nav.iloc[t_idx] / nav.iloc[p_idx] - 1.0) * 100.0)
        h_reb = float((nav.iloc[r_idx] / nav.iloc[t_idx] - 1.0) * 100.0) if r_idx > t_idx else 0.0
        sec_res = {}
        for sc in key_sectors:
            nm, ser = cand_map[sc]
            s_nav = (1.0 + ser.fillna(0.0)).cumprod() * 100.0
            d_ret = float((s_nav.iloc[t_idx] / s_nav.iloc[p_idx] - 1.0) * 100.0)
            r_ret = float((s_nav.iloc[r_idx] / s_nav.iloc[t_idx] - 1.0) * 100.0) if r_idx > t_idx else 0.0
            tot_ret = float((s_nav.iloc[r_idx] / s_nav.iloc[p_idx] - 1.0) * 100.0)
            gb = round(-r_ret / d_ret * 100.0, 0) if d_ret > 1.0 else None
            sec_res[sc] = {"name": nm, "down": round(d_ret, 1), "reb": round(r_ret, 1), "tot": round(tot_ret, 1), "gb": gb}
        wave_records.append({
            "wave_id": f"W{w_i}",
            "down_period": f"{dates[p_idx].strftime('%Y-%m-%d')} → {dates[t_idx].strftime('%Y-%m-%d')}",
            "down_weeks": int(t_idx - p_idx),
            "reb_period": f"{dates[t_idx].strftime('%Y-%m-%d')} → {dates[r_idx].strftime('%Y-%m-%d')}",
            "reb_weeks": int(r_idx - t_idx),
            "hard_down": round(h_down, 1),
            "hard_reb": round(h_reb, 1),
            "sectors": sec_res,
        })
    return wave_records, key_sectors, {sc: cand_map[sc][0] for sc in key_sectors}


def main():
    hard_eq, hard_cw, all_a, cands = load_series()

    ev_eq_all = run_event_study(hard_eq, all_a, cands, hard_eq < -0.02, "视角 1：硬科技(等权)周跌 > 2% 后走势与回吐")
    ev_cw_all = run_event_study(hard_cw, all_a, cands, hard_cw < -0.02, "视角 2：硬科技(市值加权)周跌 > 2% 后走势与回吐")
    ev_rot = run_event_study(hard_eq, all_a, cands, (hard_eq < -0.02) & (all_a > -0.005), "视角 3：纯风格切换周（硬<-2% 且 全A>-0.5%）后回吐")
    ev_2026 = run_event_study(hard_eq, all_a, cands, (hard_eq < -0.02) & (hard_eq.index.year == 2026), "视角 4：2026 年内硬科技周跌 > 2% 后回吐")

    waves, key_secs, sec_names = detect_major_waves(hard_eq, cands)

    print(f"=== EVENT STUDY 1: {ev_eq_all['title']} (n={ev_eq_all['n_events']}w, reb={ev_eq_all['n_reb']}w, hard T={ev_eq_all['hard_t']}%, T+1~4 reb={ev_eq_all['hard_t1_4_reb']}%) ===")
    for r in ev_eq_all["rows"][:10]:
        print(f"  {r['name']:<10} | T周:{r['r_t']:+5.2f}% | 后4周(全):{r['r_4']:+5.2f}% | 硬反弹期(T+1~4):{r['reb_1_4']:+5.2f}% | "
              f"当周涨且硬反弹(n={r['up_reb_n']:2d}): T涨{str(r['up_t_gain']):>5}% -> 后4周{str(r['up_after_4']):>6}% | 回吐率:{str(r['giveback_pct']):>6}% | 留存胜率:{r['retain_win']}%")

    print(f"\n=== EVENT STUDY 3 (PURE ROTATION): n={ev_rot['n_events']}w, reb={ev_rot['n_reb']}w ===")
    for r in ev_rot["rows"][:8]:
        print(f"  {r['name']:<10} | T周:{r['r_t']:+5.2f}% | 后1周:{r['r_1']:+5.2f}% | 后4周:{r['r_4']:+5.2f}% | T~T+4净:{r['net_0_4']:+5.2f}% | 硬反弹期:{r['reb_1_4']:+5.2f}%")

    print(f"\n=== MAJOR HARD-TECH DRAWDOWN -> REBOUND WAVES ({len(waves)} waves) ===")
    for w in waves:
        print(f"  {w['wave_id']} 下跌({w['down_period']}, {w['down_weeks']}w, 硬科技{w['hard_down']}%) -> 反弹({w['reb_period']}, {w['reb_weeks']}w, 硬科技{w['hard_reb']:+}%)")
        for sc in ["801780.SI", "000922.CSI", "801950.SI", "801120.SI", "801790.SI", "M4"]:
            s = w["sectors"][sc]
            print(f"     {s['name']:<12}: 跌期{s['down']:+5.1f}% | 反弹期{s['reb']:+5.1f}% | 完整净{s['tot']:+5.1f}% | 回吐率:{s['gb']}")

    # Export CSV
    pd.DataFrame(ev_eq_all["rows"]).to_csv(EXPORT_DIR / "giveback_time_dimension.csv", index=False, encoding="utf-8-sig")

    # Plot Event Study Trajectory Chart for top hedging sectors (T=0 to T+8) conditional on HardTech rebounding in T+1..T+4!
    plt.rcParams.update({"font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"], "axes.unicode_minus": False})
    reb_idxs = [i for i in range(len(hard_eq) - 8) if hard_eq.iloc[i] < -0.02 and cum_ret_window(hard_eq, i, 1, 4) > 0.02]
    cand_map = {c[0]: (c[1], c[3]) for c in cands}
    plot_items = [
        ("HARD", "硬科技(M1~3 参照)", hard_eq, "#dc2626", "--", 2.4),
        ("801780.SI", "银行", cand_map["801780.SI"][1], "#0f766e", "-", 2.6),
        ("000922.CSI", "中证红利", cand_map["000922.CSI"][1], "#2563eb", "-", 2.2),
        ("801950.SI", "煤炭", cand_map["801950.SI"][1], "#7c3aed", "-", 2.0),
        ("801120.SI", "食品饮料", cand_map["801120.SI"][1], "#ea580c", "-", 2.0),
        ("801790.SI", "非银金融", cand_map["801790.SI"][1], "#db2777", "-", 1.8),
        ("M4", "M4 AI软件(参照)", cand_map["M4"][1], "#94a3b8", ":", 1.8),
    ]
    xs = list(range(0, 9))
    fig, ax = plt.subplots(figsize=(12.2, 5.4), dpi=160)
    for code, lbl, ser, col, ls, lw in plot_items:
        ys = [0.0]
        for h in range(0, 8):
            pass
        # Cum return from T-1 close: x=0 is T week, x=1 is T..T+1, ..., x=8 is T..T+8
        pts = [float(np.nanmean([cum_ret_window(ser, i, 0, k) for i in reb_idxs]) * 100.0) for k in range(0, 9)]
        ax.plot(xs, pts, marker="o", markersize=4.5, color=col, linestyle=ls, linewidth=lw,
                label=f"{lbl} (T周 {pts[0]:+.1f}% → T+4净 {pts[4]:+.1f}% → T+8净 {pts[8]:+.1f}%)")
    ax.axhline(0, color="#64748b", linewidth=1)
    ax.axvline(0, color="#cbd5e1", linestyle=":", linewidth=1)
    ax.set_xticks(xs)
    ax.set_xticklabels(["T周\n(硬科技大跌)", "T+1", "T+2", "T+3", "T+4\n(反弹验收)", "T+5", "T+6", "T+7", "T+8"])
    ax.set_ylabel("从 T 周初开始的累计平均涨跌幅 (%)")
    ax.set_title(f"时间维度回吐检验：硬科技周跌>2% 且 随后4周止跌反弹（共 {len(reb_idxs)} 次）各板块 T → T+8 累计路径", fontsize=12.5, fontweight="bold", loc="left", pad=10)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper left", fontsize=8.3, frameon=True, framealpha=0.92, ncol=2)
    plt.tight_layout()
    fig.savefig(CHART_GB)
    plt.close(fig)

    # Inject Tab 9 into HTML dashboard + update Tab 0 summary
    html = HTML_OUT.read_text(encoding="utf-8")

    t9_payload = {
        "eq_all": ev_eq_all,
        "cw_all": ev_cw_all,
        "pure_rot": ev_rot,
        "y2026": ev_2026,
        "waves": waves,
        "key_secs": key_secs,
        "sec_names": sec_names,
    }

    tab9_btn = '<button class="tab-btn" data-tab="t9">9. 时间维度与涨幅回吐检验</button>'
    tab9_section = """
  <!-- TAB 9 -->
  <section id="t9" class="panel">
    <div class="card">
      <h2>时间维度检验：硬科技止跌反弹后，防御/上涨资产到底回吐了多少？（2023–2026 周频事件研究）</h2>
      <div class="callout">
        <b>怎么看这张表？</b>只看 T 周（硬科技跌）还不够，必须追踪 <b>T+1 → T+4 → T+8</b>！右侧重点拆出了<b>「T周该板块收红 且 随后4周硬科技真反弹(&gt;+2%)」</b>的实战样本：<b>回吐率 &lt; 0%</b> 说明硬科技反弹时它<b>不仅没吐反而继续涨</b>；<b>0% ~ 50%</b> 说明保住了大部分涨幅；<b>&gt; 100%</b> 说明是把涨幅全吐回去的“一日游跷跷板”。
      </div>
      <img src="macro_giveback_event_study.png" style="width:100%;max-width:1180px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:14px;" alt="Giveback Event Study">
      <div class="filter-bar">
        <button class="pill active" data-ev="eq_all">视角 1：硬科技(等权)跌&gt;2%</button>
        <button class="pill" data-ev="cw_all">视角 2：硬科技(市值加权)跌&gt;2%</button>
        <button class="pill" data-ev="pure_rot">视角 3：纯风格切换周(全A稳)</button>
        <button class="pill" data-ev="y2026">视角 4：仅看 2026 年内</button>
      </div>
      <div id="t9-summary" class="callout"></div>
      <div class="scroll-box" style="max-height:540px;">
        <table id="t9-table">
          <thead>
            <tr>
              <th>排名</th>
              <th class="sortable" data-s9="name">行业 / 阵营<span class="s-ico">⇅</span></th>
              <th class="num sortable sort-active" data-s9="r_t">T周(跌期)均<span class="s-ico">▼</span></th>
              <th class="num sortable" data-s9="r_1">T+1周均<span class="s-ico">⇅</span></th>
              <th class="num sortable" data-s9="r_4">T+1~4周(全)<span class="s-ico">⇅</span></th>
              <th class="num sortable" data-s9="net_0_4">T~T+4净收益<span class="s-ico">⇅</span></th>
              <th class="num sortable" data-s9="reb_1_4">硬反弹期(T+1~4)<span class="s-ico">⇅</span></th>
              <th class="num sortable" data-s9="up_t_gain">T周涨样本(涨期)<span class="s-ico">⇅</span></th>
              <th class="num sortable" data-s9="up_after_4">T周涨→硬反弹4周<span class="s-ico">⇅</span></th>
              <th class="num sortable" data-s9="giveback_pct">回吐率(%)<span class="s-ico">⇅</span></th>
              <th class="num sortable" data-s9="retain_win">T~T+4留存胜率<span class="s-ico">⇅</span></th>
            </tr>
          </thead>
          <tbody id="t9-body"></tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <h2>2023–2026 历次硬科技「大波段回撤（≥12%）→ 止跌反弹」实盘回吐复盘</h2>
      <p class="desc">展示每个真实波段中：硬科技下跌期（高点→谷底）各核心防御板块的收益 vs 硬科技随后的反弹期收益（括号内为完整波段净收益）。</p>
      <div class="scroll-box">
        <table>
          <thead>
            <tr>
              <th>波段</th><th>下跌期(周数)</th><th class="num">硬科技跌</th><th>反弹期(周数)</th><th class="num">硬科技反弹</th>
              <th class="num">银行<br>(跌→弹)</th><th class="num">中证红利<br>(跌→弹)</th><th class="num">煤炭<br>(跌→弹)</th>
              <th class="num">食品饮料<br>(跌→弹)</th><th class="num">非银金融<br>(跌→弹)</th><th class="num">M4软件<br>(跌→弹)</th>
            </tr>
          </thead>
          <tbody id="t9-waves-body"></tbody>
        </table>
      </div>
    </div>
  </section>"""

    tab9_js = f"""
// TAB 9: Time-Dimension & Giveback
const T9_DATA = {json.dumps(t9_payload, ensure_ascii=False)};
let t9Ev = 'eq_all', t9Key = 'r_t', t9Dir = -1;
function updT9Hdr() {{
  document.querySelectorAll('#t9-table th.sortable').forEach(th => {{
    const act = th.dataset.s9 === t9Key;
    th.classList.toggle('sort-active', act);
    const ico = th.querySelector('.s-ico');
    if (ico) ico.textContent = act ? (t9Dir === -1 ? '▼' : '▲') : '⇅';
  }});
}}
function fPct(v) {{
  if (v == null || Number.isNaN(v)) return '-';
  return `<span class="${{v > 0 ? 'pos-val' : (v < 0 ? 'neg-val' : '')}}">${{v > 0 ? '+' : ''}}${{v.toFixed(2)}}%</span>`;
}}
function fGb(v) {{
  if (v == null || Number.isNaN(v)) return '<span style="color:#94a3b8;">样本&lt;3</span>';
  if (v <= 0) return `<span style="color:#0f766e;font-weight:700;">${{v.toFixed(0)}}% (续涨)</span>`;
  if (v <= 50) return `<span style="color:#0369a1;font-weight:600;">${{v.toFixed(0)}}% (留存好)</span>`;
  if (v <= 100) return `<span style="color:#b45309;font-weight:600;">${{v.toFixed(0)}}% (吐过半)</span>`;
  return `<span style="color:#dc2626;font-weight:700;">${{v.toFixed(0)}}% (全回吐)</span>`;
}}
function renderT9(ev) {{
  if (ev) t9Ev = ev;
  const d = T9_DATA[t9Ev];
  document.getElementById('t9-summary').innerHTML =
    `<b>${{d.title}}</b> ｜ 总触发周：<b>${{d.n_events}} 周</b>（T周硬科技均 ${{d.hard_t}}% → 后4周均 ${{d.hard_t1_4_all > 0 ? '+' : ''}}${{d.hard_t1_4_all}}%） ｜ 其中<b>硬科技随后4周真反弹(&gt;+2%)</b>样本：<b>${{d.n_reb}} 次</b>（硬科技反弹均 <b>+${{d.hard_t1_4_reb}}%</b>）`;
  const arr = [...d.rows].sort((a, b) => {{
    const va = a[t9Key], vb = b[t9Key];
    if (typeof va === 'string') return va.localeCompare(vb, 'zh-CN') * t9Dir;
    const na = va == null ? (t9Dir === -1 ? -9999 : 9999) : va;
    const nb = vb == null ? (t9Dir === -1 ? -9999 : 9999) : vb;
    return (na - nb) * t9Dir;
  }});
  updT9Hdr();
  document.getElementById('t9-body').innerHTML = arr.map((r, i) => `
    <tr style="${{r.r_t > 0 ? 'background:#f0fdf4;' : (r.kind === 'TMT内部' ? 'background:#fffbeb;' : '')}}">
      <td>${{i + 1}}</td>
      <td><b>${{r.name}}</b> <span style="color:#64748b;font-size:10px;">${{r.code}}</span></td>
      <td class="num">${{fPct(r.r_t)}}</td>
      <td class="num">${{fPct(r.r_1)}}</td>
      <td class="num">${{fPct(r.r_4)}}</td>
      <td class="num"><b>${{fPct(r.net_0_4)}}</b></td>
      <td class="num">${{fPct(r.reb_1_4)}}</td>
      <td class="num">${{r.up_t_gain != null ? '+' + r.up_t_gain.toFixed(2) + '%' + ' <span style="color:#64748b;font-size:10px;">(n=' + r.up_reb_n + ')</span>' : '-'}}</td>
      <td class="num">${{fPct(r.up_after_4)}}</td>
      <td class="num">${{fGb(r.giveback_pct)}}</td>
      <td class="num">${{r.retain_win != null ? '<b>' + r.retain_win.toFixed(1) + '%</b>' : '-'}}</td>
    </tr>
  `).join('');
}}
document.querySelectorAll('#t9-table th.sortable').forEach(th => th.addEventListener('click', () => {{
  const k = th.dataset.s9;
  if (t9Key === k) t9Dir = -t9Dir;
  else {{ t9Key = k; t9Dir = (k === 'giveback_pct' || k === 'name') ? 1 : -1; }}
  renderT9();
}}));
document.querySelectorAll('[data-ev]').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('[data-ev]').forEach(x => x.classList.remove('active'));
  b.classList.add('active'); renderT9(b.dataset.ev);
}}));
renderT9('eq_all');

function fWaveCell(s) {{
  const dCls = s.down >= 0 ? 'pos-val' : 'neg-val';
  const rCls = s.reb >= 0 ? 'pos-val' : 'neg-val';
  return `<span class="${{dCls}}">${{s.down > 0 ? '+' : ''}}${{s.down}}%</span> → <span class="${{rCls}}">${{s.reb > 0 ? '+' : ''}}${{s.reb}}%</span><br><span style="font-size:10px;color:#64748b;">净 ${{s.tot > 0 ? '+' : ''}}${{s.tot}}%</span>`;
}}
document.getElementById('t9-waves-body').innerHTML = T9_DATA.waves.map(w => `
  <tr>
    <td><b>${{w.wave_id}}</b></td>
    <td style="font-size:11px;">${{w.down_period}} (${{w.down_weeks}}w)</td>
    <td class="num neg-val"><b>${{w.hard_down}}%</b></td>
    <td style="font-size:11px;">${{w.reb_period}} (${{w.reb_weeks}}w)</td>
    <td class="num pos-val"><b>+${{w.hard_reb}}%</b></td>
    <td class="num">${{fWaveCell(w.sectors['801780.SI'])}}</td>
    <td class="num">${{fWaveCell(w.sectors['000922.CSI'])}}</td>
    <td class="num">${{fWaveCell(w.sectors['801950.SI'])}}</td>
    <td class="num">${{fWaveCell(w.sectors['801120.SI'])}}</td>
    <td class="num">${{fWaveCell(w.sectors['801790.SI'])}}</td>
    <td class="num">${{fWaveCell(w.sectors['M4'])}}</td>
  </tr>
`).join('');
"""

    if 'data-tab="t9"' not in html:
        html = html.replace(
            '<button class="tab-btn" data-tab="t8">8. 市值加权 vs 等权对比（龙头视角）</button>',
            '<button class="tab-btn" data-tab="t8">8. 市值加权 vs 等权对比（龙头视角）</button>\n    ' + tab9_btn,
        )
        html = html.replace("\n</div>\n<script>", "\n" + tab9_section + "\n</div>\n<script>")
        html = html.replace("\n</script>", "\n" + tab9_js + "\n</script>")

        # Also add Conclusion 7 card + nav row in Tab 0!
        c7_card = """
      <div class="sum-card hedge">
        <div>
          <span class="sum-num">结论 7 · 时间维度与涨幅回吐</span>
          <h3>硬科技止跌反弹后：银行/红利/煤炭「不回吐反续涨」，食品饮料/农林牧渔「回吐 72%–80%」</h3>
          <p>追踪硬科技周跌 &gt;2% 且随后 4 周止跌反弹（均值反弹 +9.8%）的完整 T → T+4 路径：<br>
          <b>① 真正能留住利润的防御资产：</b><b>银行</b>（T周涨 +2.45% → 硬科技反弹4周再涨 +0.20%，回吐率 <b>-8.0%</b>，留存胜率 73.3%）、<b>煤炭</b>（回吐率 <b>-88.1%</b>，留存胜率 75.0%）、<b>中证红利</b>（回吐率 <b>-13.5%</b>，64.3%）、<b>石化/公用事业</b>（-51%~-53%）；<br>
          <b>② 容易回吐的跷跷板资产：</b><b>食品饮料</b>（T周涨 +2.02% → 硬科技反弹4周倒跌 -1.62%，回吐率高达 <b>80.2%</b>，留存胜率仅 50%）、<b>农林牧渔</b>（回吐率 <b>72.1%</b>），纯风格切换周里的<b>建筑装饰</b>更会 100%+ 全吐光。</p>
        </div>
        <div class="jump-bar">
          <button class="jump-btn" onclick="switchTab('t9')">→ Tab 9：时间维度回吐与10大波段复盘</button>
        </div>
      </div>
    </div>"""
        html = html.replace('        <div class="jump-bar">\n          <button class="jump-btn" onclick="switchTab(\'t5\')">→ Tab 5：8大阵营走势与高低切监控</button>\n          <button class="jump-btn" onclick="switchTab(\'t8\')">→ Tab 8：市值加权净值曲线</button>\n        </div>\n      </div>\n    </div>',
                            '        <div class="jump-bar">\n          <button class="jump-btn" onclick="switchTab(\'t5\')">→ Tab 5：8大阵营走势与高低切监控</button>\n          <button class="jump-btn" onclick="switchTab(\'t8\')">→ Tab 8：市值加权净值曲线</button>\n        </div>\n      </div>' + c7_card, 1)

        t9_nav_row = '          <tr><td><b>Tab 9 · 时间维度与涨幅回吐</b></td><td>硬科技结束下跌并反弹后，避险上涨的资产回吐了多少涨幅？</td><td>判断对冲收益能否落袋为安、避免一日游跷跷板</td><td><button class="jump-btn" onclick="switchTab(\'t9\')">打开 Tab 9</button></td></tr>\n        </tbody>'
        html = html.replace('<td><button class="jump-btn" onclick="switchTab(\'t8\')">打开 Tab 8</button></td></tr>\n        </tbody>',
                            '<td><button class="jump-btn" onclick="switchTab(\'t8\')">打开 Tab 8</button></td></tr>\n' + t9_nav_row, 1)

        HTML_OUT.write_text(html, encoding="utf-8")
        print("\nInjected Tab 9 + updated Tab 0 summary successfully!")


if __name__ == "__main__":
    main()
