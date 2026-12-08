"""
TMT 相关性研究 v2（alpha派版）
================================
相对原版的三处重做：
  1) 因子设定：从「单因子等权池」改为「市场 + 规模」的阶梯（M1/M2/M3），
     检验所谓「跷跷板」是否只是大小盘风格。
  2) 评价口径：从相关系数改为组合实现结果（多头波动/回撤、多空价差波动/换手）。
  3) 聚类结构：全区间轮廓系数扫描 + 块自助法稳定性（ARI），不再硬给 24 个赛道。

输入沿用上级目录两份报告的 Wind 周收盘价 CSV（同源、同口径），不做任何行情重拉。
"""
import json, math, sys, time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
P1062 = ROOT / "全量1062_TMT与跨行业"
P321 = ROOT / "核心321池"
EXP = BASE / "exports"
EXP.mkdir(parents=True, exist_ok=True)

ANN = math.sqrt(52.0)


# ---------------------------------------------------------------- 数据
def load(csv, uni):
    df = pd.read_csv(csv, index_col=0, parse_dates=True).sort_index()
    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
        df.loc[df[c] <= 0, c] = np.nan
    u = json.loads(Path(uni).read_text(encoding="utf-8"))
    codes = [s["code"] for s in u["stocks"]]
    icodes = [x["code"] for x in u["indices"]]
    meta = {s["code"]: s for s in u["stocks"]}
    px = df[[c for c in codes if c in df.columns]].copy()
    ipx = df[[c for c in icodes if c in df.columns]].copy()

    a = [c for c in px.columns if not c.endswith(".HK")]
    diff = px[a].diff()
    active = px[a].notna() & px[a].shift(1).notna()
    zero_frac = ((diff == 0) & active).sum(axis=1) / active.sum(axis=1).replace(0, np.nan)
    holidays = zero_frac[zero_frac > 0.80].index.tolist()

    pxc, ipxc = px.drop(index=holidays), ipx.drop(index=holidays)
    ret = pxc.pct_change(fill_method=None)
    iret = ipxc.pct_change(fill_method=None)
    for c in ret.columns:
        fv = pxc[c].first_valid_index()
        if fv is not None and fv > pd.Timestamp("2023-02-01"):
            vd = ret[c].dropna().index
            if len(vd) > 2:
                ret.loc[vd[:2], c] = np.nan
    ret = ret.iloc[1:].clip(lower=-0.60, upper=1.20)
    iret = iret.iloc[1:]
    return ret, iret, meta, codes, holidays


def cluster_members(clusters, key):
    return {cl["id"]: [m["code"] for m in cl["members"] if m.get(key, True)] for cl in clusters}


def ew(df, cols):
    cols = [c for c in cols if c in df.columns]
    if not cols:
        return pd.Series(np.nan, index=df.index)
    return df[cols].mean(axis=1)


def ols_resid(y, X):
    """y: (T,), X: (T,k) 含截距。返回残差 (T,) 与系数。"""
    m = np.isfinite(y) & np.isfinite(X).all(axis=1)
    if m.sum() < 30:
        return None, None
    yy, xx = y[m], X[m]
    beta, *_ = np.linalg.lstsq(xx, yy, rcond=None)
    eps = yy - xx @ beta
    out = np.full(len(y), np.nan)
    out[m] = eps
    return out, beta


# ---------------------------------------------------------------- 主流程
def main():
    t0 = time.time()
    r6, ir6, m6, c6, hol6 = load(P1062 / "data" / "wind_weekly_1062_close.csv",
                                 P1062 / "data" / "universe_full.json")
    r3, ir3, m3, c3, hol3 = load(P321 / "data" / "wind_weekly_close.csv",
                                 P321 / "data" / "universe.json")
    d6 = json.loads((P1062 / "data" / "analysis_full_results.json").read_text(encoding="utf-8"))

    core6 = [c for c in c6 if c in r6.columns and r6[c].notna().sum() >= 100]
    core3 = [c for c in c3 if c in r3.columns and r3[c].notna().sum() >= 100]

    # ---- 因子 -------------------------------------------------------
    market = ir6["881001.WI"].reindex(r6.index)
    growth = (ir6["399006.SZ"].reindex(r6.index) + ir6["000688.SH"].reindex(r6.index)) / 2
    pool6 = r6.mean(axis=1)

    mv = pd.read_csv(P1062 / "data" / "wind_mv_1062.csv")
    norm = lambda s: s.split(".")[0].lstrip("0")
    mvdict = {norm(c): v for c, v in zip(mv["code"], mv["mv_yi"])}
    mvser = pd.Series({c: mvdict.get(norm(c), np.nan) for c in core6}, dtype=float)

    # 规模因子：小市值三分位 − 大市值三分位（等权，周频）
    q1, q2 = mvser.quantile(1 / 3), mvser.quantile(2 / 3)
    small = mvser[mvser <= q1].index.tolist()
    large = mvser[mvser >= q2].index.tolist()
    smb = ew(r6, small) - ew(r6, large)

    # 点内稳健版规模因子：滚动 52 周波动率三分位（无前视）
    vol_roll = r6[core6].rolling(52, min_periods=30).std()
    smb_vol = []
    for t in vol_roll.index:
        v = vol_roll.loc[t].dropna()
        if len(v) < 200:
            smb_vol.append(np.nan); continue
        lo, hi = v.quantile(1 / 3), v.quantile(2 / 3)
        hi_names = v[v >= hi].index.tolist()
        lo_names = v[v <= lo].index.tolist()
        smb_vol.append(float(r6.loc[t, hi_names].mean() - r6.loc[t, lo_names].mean()))
    smb_vol = pd.Series(smb_vol, index=r6.index)

    factors = {
        "M1_tmt_pool": pool6,
        "M2_market": market,
        "M3_market_smb": None,   # 两列，单独处理
    }

    # ---- 各口径残差 -------------------------------------------------
    specs = {
        "M0_raw": None,                                   # 不回归，直接用收益
        "M1_tmt_pool": [pool6],
        "M2_market": [market],
        "M3_market_smb": [market, smb],
        "M3g_market_growth": [market, growth],
    }

    resid, betas = {}, {}
    for name, facs in specs.items():
        if facs is None:
            resid[name] = r6[core6].copy()
            betas[name] = {}
            continue
        X = np.column_stack([np.ones(len(r6))] + [f.values for f in facs])
        out = {}
        bb = {}
        for c in core6:
            eps, beta = ols_resid(r6[c].values, X)
            if eps is None:
                continue
            out[c] = eps
            bb[c] = dict(zip(["alpha"] + [f"M{i+1}" for i in range(len(facs))], beta))
        resid[name] = pd.DataFrame(out, index=r6.index)
        betas[name] = bb
        print(f"  spec {name}: {len(out)} stocks, {time.time()-t0:.1f}s")

    # ---- 原始 24 组（沿用原报告成员，保证可比） ----------------------
    members = cluster_members(d6["clusters"], "core")
    fids = [cl["id"] for cl in d6["clusters"]]
    fnames = {cl["id"]: cl["name"] for cl in d6["clusters"]}
    # 用重做版命名（原报告名称是人工命名，这里保留以便对照）
    members = {k: [c for c in v if c in core6] for k, v in members.items()}

    # ---- 集群层面：各口径相关矩阵 -----------------------------------
    cl_corr = {}
    for name in specs:
        ser = {k: ew(resid[name], v) for k, v in members.items()}
        dfc = pd.DataFrame(ser)[fids]
        cl_corr[name] = dfc.corr()
    print(f"cluster matrices done {time.time()-t0:.1f}s")

    # 集群 beta（M3）
    cl_beta = {}
    for k, v in members.items():
        bs = [betas["M3_market_smb"][c] for c in v if c in betas["M3_market_smb"]]
        if not bs:
            continue
        cl_beta[k] = {
            "mkt": float(np.mean([b["M1"] for b in bs])),
            "smb": float(np.mean([b["M2"] for b in bs])),
            "n": len(bs),
        }

    # ---- 组合层面 ---------------------------------------------------
    def basket(name, k):
        return ew(resid[name], members[k])

    def mdd(s):
        nav = (1 + s.fillna(0)).cumprod()
        return float((nav / nav.cummax() - 1).min())

    def ann_vol(s):
        return float(s.std() * ANN)

    def stats_long(a, b, w):
        p = w * a + (1 - w) * b
        return dict(vol=ann_vol(p), mdd=mdd(p), beta_mkt=float(p.cov(market) / market.var()),
                    corr_pool=float(p.corr(pool6)))

    def stats_ls(a, b):
        s = 0.5 * (a - b)
        mu = float(s.mean() * 52)
        sd = ann_vol(s)
        nav = (1 + s.fillna(0)).cumprod()
        turn = float((0.5 * (a - b)).abs().mean() * 2 * 52)  # 粗略双边换手（相对净值1）
        return dict(vol=sd, mean=mu, ir=(mu / sd if sd else np.nan), mdd=mdd(s), turnover=turn)

    pairs = [(p["c1"], p["c2"]) for p in d6["neg_cluster_pairs"][:12]]
    pair_rows = []
    for a, b in pairs:
        A_raw, B_raw = ew(r6, members[a]), ew(r6, members[b])
        row = {
            "a": a, "b": b, "name_a": fnames[a], "name_b": fnames[b],
            "beta_mkt_a": cl_beta[a]["mkt"], "beta_mkt_b": cl_beta[b]["mkt"],
            "beta_smb_a": cl_beta[a]["smb"], "beta_smb_b": cl_beta[b]["smb"],
            "r_raw": float(A_raw.corr(B_raw)),
        }
        for name in ["M1_tmt_pool", "M2_market", "M3_market_smb"]:
            row["r_" + name] = float(cl_corr[name].loc[a, b])
        lo = stats_long(A_raw, B_raw, 0.5)
        row.update({
            "vol_a": ann_vol(A_raw), "vol_b": ann_vol(B_raw),
            "vol_50": lo["vol"], "mdd_a": mdd(A_raw), "mdd_b": mdd(B_raw), "mdd_50": lo["mdd"],
            "beta_50": lo["beta_mkt"], "corr_pool_50": lo["corr_pool"],
        })
        row.update({"ls_" + k: v for k, v in stats_ls(A_raw, B_raw).items()})
        pair_rows.append(row)
    print(f"pairs done {time.time()-t0:.1f}s")

    # 权重扫描：以 F16（海外AI算力）为核心仓，逐组加入
    core_fund = "F16"
    sweep = {}
    for k in fids:
        if k == core_fund:
            continue
        A, B = ew(r6, members[core_fund]), ew(r6, members[k])
        sweep[k] = [{"w": w, **{kk: round(vv, 4) for kk, vv in stats_long(A, B, 1 - w).items()}}
                    for w in [0, 0.2, 0.4, 0.6, 0.8, 1.0]]
    print(f"sweep done {time.time()-t0:.1f}s")

    # ---- 聚类结构：全区间轮廓 + 自助稳定性 ---------------------------
    R = resid["M3_market_smb"][core6]
    C = R.corr(min_periods=60)
    keep = [c for c in core6 if C[c].notna().sum() >= 100]
    C = C.loc[keep, keep]
    mat = C.values.copy()
    np.fill_diagonal(mat, 1.0)
    mat = np.clip(np.nan_to_num(mat, nan=0.0), -1, 1)
    D = np.sqrt(np.clip(2 * (1 - mat), 0, 4))
    np.fill_diagonal(D, 0)
    Z = linkage(squareform(D, checks=False), method="ward")
    print(f"linkage done {time.time()-t0:.1f}s")

    def silhouette(Dm, labels):
        n = len(labels)
        uniq = np.unique(labels)
        s = np.zeros(n)
        for i in range(n):
            same = labels == labels[i]
            same[i] = False
            if same.sum() == 0:
                continue
            a = Dm[i, same].mean()
            b = min(Dm[i, labels == u].mean() for u in uniq if u != labels[i])
            s[i] = (b - a) / max(a, b) if max(a, b) > 0 else 0.0
        return float(s.mean())

    sil = {}
    for k in range(6, 41):
        lab = fcluster(Z, t=k, criterion="maxclust")
        sil[k] = silhouette(D, lab)
    best_k = max(sil, key=sil.get)
    print(f"silhouette scan done {time.time()-t0:.1f}s best K={best_k} ({sil[best_k]:.4f})")

    # 自助稳定性（块自助，block=4 周）
    def ari(a, b):
        a, b = np.asarray(a), np.asarray(b)
        n = len(a)
        ua, ub = np.unique(a), np.unique(b)
        M = np.zeros((len(ua), len(ub)))
        for i, x in enumerate(ua):
            for j, y in enumerate(ub):
                M[i, j] = np.sum((a == x) & (b == y))
        comb = lambda x: x * (x - 1) / 2
        idx = comb(M).sum()
        sa, sb = comb(M.sum(1)).sum(), comb(M.sum(0)).sum()
        total = comb(n)
        exp = sa * sb / total if total else 0
        mx = 0.5 * (sa + sb)
        return float((idx - exp) / (mx - exp)) if mx != exp else 0.0

    rng = np.random.default_rng(20261208)
    nT = len(R)
    nblk = nT // 4
    stab_k = [best_k, 16, 20, 24, 28]
    stab = {k: [] for k in stab_k}
    base_lab = {k: fcluster(Z, t=k, criterion="maxclust") for k in stab_k}

    t1 = time.time()
    for rep in range(60):
        starts = rng.integers(0, nT - 3, size=nblk)
        idx = np.concatenate([np.arange(s, s + 4) for s in starts])
        sub = R.iloc[idx]
        Ds = np.sqrt(np.clip(2 * (1 - sub.corr().values), 0, 4))
        np.fill_diagonal(Ds, 0)
        Ds = np.nan_to_num(Ds, nan=1.414)
        Zs = linkage(squareform(Ds, checks=False), method="ward")
        for k in stab_k:
            stab[k].append(ari(base_lab[k], fcluster(Zs, t=k, criterion="maxclust")))
    print(f"bootstrap done {time.time()-t1:.1f}s ({time.time()-t0:.1f} total)")

    # 分组质量：组内 vs 组间
    lab_best = base_lab[best_k]
    intra = []
    for u in np.unique(lab_best):
        ii = np.where(lab_best == u)[0]
        if len(ii) > 1:
            sub = mat[np.ix_(ii, ii)]
            intra.append(float(sub[np.triu_indices(len(ii), 1)].mean()))
    between = float(mat[lab_best[:, None] != lab_best[None, :]].mean())

    # ---- 规模解释度：残差相关与规模差的关系 -------------------------
    mv_cl = {k: float(np.nanmedian([mvser.get(c, np.nan) for c in v])) for k, v in members.items()}
    L = np.log10([mv_cl[k] for k in fids])
    iu = np.triu_indices(len(fids), 1)
    r_m1 = cl_corr["M1_tmt_pool"].values[iu]
    r_m3 = cl_corr["M3_market_smb"].values[iu]
    gap = np.abs(L[:, None] - L[None, :])[iu]
    size_link = {"corr_M1_sizegap": float(np.corrcoef(r_m1, gap)[0, 1]),
                 "corr_M3_sizegap": float(np.corrcoef(r_m3, gap)[0, 1])}

    # ---- 有效下注数（ENB）------------------------------------------
    def enb(cols):
        sub = C.loc[cols, cols].values
        sub = np.nan_to_num(sub, nan=0.0)
        np.fill_diagonal(sub, 1.0)
        w = np.linalg.eigvalsh(sub)[::-1]
        return float(w.sum() ** 2 / (w ** 2).sum())

    ai = [c for c in members["F16"] if c in C.index]
    ai20 = sorted(ai, key=lambda c: -mvser.get(c, 0))[:20]
    spread5 = []
    for k in ["F16", "F5", "F14", "F12", "F3"]:
        spread5 += [c for c in members[k][:4] if c in C.index]
    enb_res = {"ai_top20": enb(ai20), "five_cluster_20": enb(spread5)}

    # ---- 输出 -------------------------------------------------------
    out = {
        "meta": {
            "generated": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
            "period": [str(r6.index[0].date()), str(r6.index[-1].date())],
            "weeks": int(len(r6)), "core": len(core6),
            "holidays": [str(d.date()) for d in hol6],
        },
        "factor_stats": {
            "corr_market_smb": float(market.corr(smb)),
            "corr_smb_smbvol": float(smb.corr(smb_vol)),
            "vol_market": ann_vol(market), "vol_smb": ann_vol(smb),
            "vol_pool": ann_vol(pool6),
            "n_small": len(small), "n_large": len(large),
        },
        "size_link": size_link,
        "clusters": [
            {"id": k, "name": fnames[k], "n": len(members[k]),
             "mv": mv_cl[k], **cl_beta.get(k, {})} for k in fids
        ],
        "pairs": pair_rows,
        "pair_matrix": {
            "ids": fids,
            **{name: [[round(float(cl_corr[name].loc[a, b]), 3) for b in fids] for a in fids]
               for name in ["M0_raw", "M1_tmt_pool", "M2_market", "M3_market_smb"]},
        },
        "sweep": sweep,
        "cluster_quality": {
            "silhouette": {str(k): round(v, 4) for k, v in sil.items()},
            "best_k": int(best_k), "best_sil": round(sil[best_k], 4),
            "stability": {str(k): {"mean": round(float(np.mean(v)), 3),
                                   "median": round(float(np.median(v)), 3),
                                   "min": round(float(np.min(v)), 3)} for k, v in stab.items()},
            "intra_mean": round(float(np.mean(intra)), 3),
            "between_mean": round(between, 3),
            "k_sizes": {str(k): sorted(Counter(base_lab[k]).values(), reverse=True)
                        for k in stab_k},
        },
        "enb": enb_res,
        "series": {
            "dates": [str(d.date()) for d in r6.index],
            "market": [None if not np.isfinite(v) else round(float(v), 5) for v in market],
            "smb": [None if not np.isfinite(v) else round(float(v), 5) for v in smb],
            "pool": [None if not np.isfinite(v) else round(float(v), 5) for v in pool6],
            "cluster_m1": {k: [None if not np.isfinite(v) else round(float(v), 5) for v in basket("M1_tmt_pool", k)] for k in fids},
        },
    }
    (EXP / "v2_results.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")

    # CSV 导出
    pd.DataFrame([{
        "组ID": r["id"], "组名": r["name"], "成员": r["n"], "中位市值(亿)": round(r["mv"], 1),
        "对市场beta": round(r.get("mkt", np.nan), 3), "对规模beta": round(r.get("smb", np.nan), 3),
    } for r in out["clusters"]]).to_csv(EXP / "cluster_betas.csv", index=False, encoding="utf-8-sig")

    pd.DataFrame([{
        "A": r["a"], "B": r["b"], "原始r": round(r["r_raw"], 3),
        "M1残差r": round(r["r_M1_tmt_pool"], 3), "M2残差r": round(r["r_M2_market"], 3),
        "M3残差r": round(r["r_M3_market_smb"], 3),
        "多头50/50波动": round(r["vol_50"], 4), "多头50/50回撤": round(r["mdd_50"], 4),
        "多空价差波动": round(r["ls_vol"], 4), "多空IR": round(r["ls_ir"], 3),
        "A对规模beta": round(r["beta_smb_a"], 2), "B对规模beta": round(r["beta_smb_b"], 2),
    } for r in pair_rows]).to_csv(EXP / "pair_ladder.csv", index=False, encoding="utf-8-sig")

    print("\n===== SUMMARY =====")
    print("factor corr(market, smb):", round(float(market.corr(smb)), 3),
          "| corr(smb_mv, smb_vol):", round(float(smb.corr(smb_vol)), 3))
    print("size link:", {k: round(v, 3) for k, v in size_link.items()})
    print(f"silhouette best K={best_k} ({sil[best_k]:.4f}); intra {np.mean(intra):.3f} vs between {between:.3f}")
    print("stability:", {k: round(float(np.mean(v)), 3) for k, v in stab.items()})
    print("ENB:", {k: round(v, 1) for k, v in enb_res.items()})
    for r in pair_rows:
        print(f"  {r['a']}-{r['b']}: raw {r['r_raw']:+.3f} | M1 {r['r_M1_tmt_pool']:+.3f} | "
              f"M2 {r['r_M2_market']:+.3f} | M3 {r['r_M3_market_smb']:+.3f} | "
              f"LS vol {r['ls_vol']:.2%} IR {r['ls_ir']:+.2f}")


if __name__ == "__main__":
    main()
